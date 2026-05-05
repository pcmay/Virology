"""
Extract virology PCR results from German hospital lab PDFs (e.g. Institut f. Virologie).
Designed for locally exported PDFs from a KIS; text-based extraction via pdfplumber.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator

import pdfplumber


@dataclass
class ParsedRow:
    source_file: str
    patient_hint: str | None
    fallnr: str | None
    labor_nr: str | None
    sample_date: datetime | None
    report_datetime: datetime | None
    material: str | None
    test_name: str
    method: str | None
    value_raw: str
    unit: str | None
    numeric_value: float | None
    below_lod: bool
    lod_hint: float | None
    interpretation_snippet: str | None


def _parse_german_datetime(s: str) -> datetime | None:
    s = re.sub(r"\s+", " ", (s or "").strip())
    # DD.MM.YYYY[/HH:MM] or DD.MM.YY HH:MM:SS
    m = re.match(
        r"^(\d{1,2})\.(\d{1,2})\.(\d{2,4})(?:[/\s]+(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?)?",
        s,
    )
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y < 100:
        y += 2000 if y < 70 else 1900
    h, mi, sec = 0, 0, 0
    if m.group(4) is not None:
        h, mi = int(m.group(4)), int(m.group(5))
        if m.group(6):
            sec = int(m.group(6))
    try:
        return datetime(y, mo, d, h, mi, sec)
    except ValueError:
        return None


def _parse_number_de(s: str) -> float | None:
    s = s.strip().replace(" ", "").replace("\u00a0", "")
    s = re.sub(r"^<=\s*", "<", s)
    s = re.sub(r"^<\s*", "<", s)
    below = s.startswith("<")
    core = s.lstrip("<≤").strip()
    if not core:
        return None
    # German: 1.234.567,89 or 1.250 (thousands) vs 1.25 (decimal)
    if re.search(r",\d{1,3}$", core):
        core = core.replace(".", "").replace(",", ".")
    elif core.count(".") == 1 and re.search(r"\.\d{3}$", core) is None:
        core = core.replace(",", ".")
    elif core.count(".") >= 1 and re.search(r"\.\d{3}$", core):
        core = core.replace(".", "")
    else:
        core = core.replace(",", ".")
    try:
        v = float(core)
        return v if not below else v
    except ValueError:
        return None


def _classify_value(raw: str) -> tuple[float | None, bool, float | None]:
    """
    Returns (numeric_for_plot, below_lod, lod_value_if_known).
    'n. nachw.' / nicht nachweisbar -> (None, True, None) — plot uses LOD from text if found.
    """
    t = raw.strip().lower()
    if not t:
        return None, False, None

    neg_phrases = (
        "n. nachw",
        "nicht nachw",
        "nicht nachweisbar",
        "negativ",
        "ungeeignet",
        "nicht bestimmbar",
    )
    if any(p in t for p in neg_phrases):
        return None, True, None

    m_lod = re.search(
        r"(?:nachweisgrenze|detektionsgrenze|nachweisgrenze liegt)\D*(\d+(?:[.,]\d+)?)\s*(?:iu/ml|copies/ml|ge/ml|cp/ml)?",
        t,
        re.I,
    )
    lod_hint = None
    if m_lod:
        lod_hint = _parse_number_de(m_lod.group(1))

    if t.startswith("<") or t.startswith("≤"):
        v = _parse_number_de(t)
        return (v, True, v or lod_hint)

    v = _parse_number_de(t)
    if v is not None:
        return v, False, None
    return None, False, lod_hint


def _extract_header_fields(text: str) -> dict:
    out: dict = {}
    # Patient line variants
    for pat in (
        r"Patient[:\s]+([^\n]+)",
        r"Name[:\s]+([^\n]+)",
        r"Patient\s*\n\s*([^\n]+)",
    ):
        m = re.search(pat, text, re.I)
        if m:
            out["patient_hint"] = m.group(1).strip()[:200]
            break
    m = re.search(r"Fallnr\.?\s*[:\s]*([0-9A-Za-z\-]+)", text, re.I)
    if m:
        out["fallnr"] = m.group(1).strip()
    m = re.search(r"Labor[Nn]r\.?\s*[:\s]*([A-Z0-9\-]+)", text)
    if m:
        out["labor_nr"] = m.group(1).strip()
    m = re.search(r"Eingang\s*[:\s]*([0-9./:\s]+)", text, re.I)
    if m:
        raw_e = m.group(1).strip()
        out["eingang"] = _parse_german_datetime(raw_e) or _parse_german_datetime(raw_e.split()[0])
    m = re.search(r"Material\s*[:\s]*([^\n]+)", text, re.I)
    if m:
        out["material"] = m.group(1).strip()[:120]
    # Report print time often at top: DD.MM.YY HH:MM:SS
    m = re.search(r"(\d{1,2}\.\d{1,2}\.\d{2,4})\s+(\d{1,2}:\d{2}:\d{2})", text)
    if m:
        combined = f"{m.group(1)} {m.group(2)}"
        out["report_dt"] = _parse_german_datetime(combined.replace(" ", "/"))
        if out["report_dt"] is None:
            out["report_dt"] = _parse_german_datetime(m.group(1) + "/" + m.group(2))
    return out


# One result per line: test name ... METHOD value ... UNIT
_RESULT_LINE = re.compile(
    r"^(?P<name>.+?)\s+(?P<method>PCR|Real-time\s*PCR|qPCR|NAT|TMA|Hybrid\s*Capture)\s+"
    r"(?P<val>.+?)\s+(?P<unit>IU/ml|IU/mL|Copies/ml|copies/ml|Ge/ml|ge/ml|Log\s*IU/ml)\s*$",
    re.I,
)


def _iter_result_blocks(text: str) -> Iterator[re.Match]:
    lower = text.lower()
    idx = lower.find("ergebnis")
    chunk = text[idx:] if idx >= 0 else text
    for line in chunk.splitlines():
        line = line.strip()
        if len(line) < 15:
            continue
        if re.match(r"^(kein|bei|die|gemäß|hinweis|bitte|endbefund)\b", line, re.I):
            continue
        m = _RESULT_LINE.match(line)
        if m:
            yield m


def parse_text(full: str, source_name: str) -> list[ParsedRow]:
    """Parse concatenated PDF text (all pages). Used by parse_pdf and tests."""
    rows: list[ParsedRow] = []
    header = _extract_header_fields(full)
    patient = header.get("patient_hint")
    fallnr = header.get("fallnr")
    labor_nr = header.get("labor_nr")
    material = header.get("material")
    sample_date = header.get("eingang")
    report_dt = header.get("report_dt")

    seen: set[tuple] = set()
    for m in _iter_result_blocks(full):
        name = re.sub(r"\s+", " ", m.group("name").strip())
        if len(name) < 6:
            continue
        method = (m.group("method") or "").strip() or None
        val_raw = m.group("val").strip()
        unit = m.group("unit").strip() if m.group("unit") else None
        # Skip header false positives
        if re.match(r"^(methode|ergebnis|befund|parameter)", name, re.I):
            continue

        num, below, lod = _classify_value(val_raw)
        key = (name.lower(), val_raw.lower(), str(sample_date))
        if key in seen:
            continue
        seen.add(key)

        # LOD sentence in full text for this virus name (first sentence containing name)
        interp = None
        for line in full.splitlines():
            if name[:12].lower() in line.lower() and "nachweis" in line.lower():
                interp = line.strip()[:300]
                break

        rows.append(
            ParsedRow(
                source_file=source_name,
                patient_hint=patient,
                fallnr=fallnr,
                labor_nr=labor_nr,
                sample_date=sample_date,
                report_datetime=report_dt,
                material=material,
                test_name=name,
                method=method,
                value_raw=val_raw,
                unit=unit,
                numeric_value=num,
                below_lod=below,
                lod_hint=lod,
                interpretation_snippet=interp,
            )
        )

    # Fallback: line-wise scan for "DNA" / "RNA" + PCR lines common in virology PDFs
    if not rows:
        for line in full.splitlines():
            if not re.search(r"(virus|viren|hbv|hcv|hiv|cmv|ebv|bk|jc|parvovirus|adenovirus)", line, re.I):
                continue
            if not re.search(r"PCR|NAT|copies|IU/ml|ge/ml", line, re.I):
                continue
            parts = re.split(r"\s{2,}|\t", line.strip())
            if len(parts) >= 2:
                name_guess = parts[0].strip()[:80]
                rest = " ".join(parts[1:])
                vm = re.search(r"(PCR|qPCR|NAT)", rest, re.I)
                method = vm.group(1) if vm else None
                um = re.search(
                    r"([<>≤]?\s*[\d.,]+\s*(?:E|e)?(?:[-–]\s*[\d.,]+)?|n\.?\s*nachw[^\s]*)",
                    rest,
                    re.I,
                )
                val_raw = um.group(1).strip() if um else rest[:40]
                un_m = re.search(r"(IU/ml|copies/ml|Ge/ml|Log\s*IU/ml)", rest, re.I)
                unit = un_m.group(1) if un_m else None
                num, below, lod = _classify_value(val_raw)
                rows.append(
                    ParsedRow(
                        source_file=source_name,
                        patient_hint=patient,
                        fallnr=fallnr,
                        labor_nr=labor_nr,
                        sample_date=sample_date,
                        report_datetime=report_dt,
                        material=material,
                        test_name=name_guess,
                        method=method,
                        value_raw=val_raw,
                        unit=unit,
                        numeric_value=num,
                        below_lod=below,
                        lod_hint=lod,
                        interpretation_snippet=None,
                    )
                )

    return rows


def parse_pdf(path: Path) -> list[ParsedRow]:
    try:
        with pdfplumber.open(path) as pdf:
            full = "\n".join((p.extract_text() or "") for p in pdf.pages)
    except Exception:
        return []
    return parse_text(full, path.name)


def collect_from_folder(folder: Path, recursive: bool = False) -> list[ParsedRow]:
    all_rows: list[ParsedRow] = []
    pattern = "**/*.pdf" if recursive else "*.pdf"
    for path in sorted(folder.glob(pattern)):
        if path.is_file():
            all_rows.extend(parse_pdf(path))
    return all_rows
