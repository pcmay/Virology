"""Unit tests for PDF text parsing (no binary PDF required)."""

from parser import _parse_german_datetime, parse_text


def test_parse_german_datetime_slash_time():
    dt = _parse_german_datetime("09.02.2026/11:48")
    assert dt is not None
    assert dt.year == 2026 and dt.month == 2 and dt.day == 9
    assert dt.hour == 11 and dt.minute == 48


def test_hbv_like_block():
    text = """
    LABOR-BEFUND Institut f. Virologie
    Patient: Wollanek; Ottmar
    Fallnr.: 09683330468
    LaborNr.: VI418880
    Eingang: 09.02.2026/11:48
    Material: EDTA-Blut
    Ergebnisse
    Hepatitis B-Virus DNA PCR n. nachw. IU/ml
    Kein Nachweis von Hepatitis-B-Virus DNA. Die Nachweisgrenze liegt bei 3 IU/ml.
    """
    rows = parse_text(text, "dummy.pdf")
    assert len(rows) >= 1
    r = next(x for x in rows if "Hepatitis" in x.test_name or "HBV" in x.test_name.upper())
    assert r.below_lod
    assert r.unit and "IU" in r.unit


def test_numeric_value():
    text = """
    Fallnr.: 1
    Eingang: 01.01.2025
    Ergebnisse
    Cytomegalievirus DNA PCR 1.250 copies/ml
    """
    rows = parse_text(text, "x.pdf")
    assert rows
    assert rows[0].numeric_value == 1250.0
