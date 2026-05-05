"""
Lokale Streamlit-App: Virologie-PDFs aus einem Ordner einlesen, Tabelle und Verlaufsdiagramm.

Hinweis zum KIS (SAP): Direkte Ansteuerung des KIS erfolgt hier nicht. Üblicher Workflow:
PDFs im KIS markieren und speichern/exportieren, dann den Zielordner in dieser App wählen.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from parser import ParsedRow, collect_from_folder


def _rows_to_dataframe(rows: list[ParsedRow]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    records = []
    for r in rows:
        date_axis = r.sample_date or r.report_datetime
        value_plot = r.numeric_value
        if value_plot is None and r.below_lod:
            value_plot = r.lod_hint
        records.append(
            {
                "Datum": date_axis,
                "Test": r.test_name,
                "Methode": r.method or "",
                "Rohwert": r.value_raw,
                "Einheit": r.unit or "",
                "Wert (Diagramm)": value_plot,
                "Unter Nachweisgrenze": r.below_lod,
                "Fallnr.": r.fallnr or "",
                "Labor-Nr.": r.labor_nr or "",
                "Material": r.material or "",
                "Datei": r.source_file,
                "Patient (Auszug)": r.patient_hint or "",
            }
        )
    df = pd.DataFrame(records)
    if not df.empty and "Datum" in df.columns:
        df = df.sort_values(["Test", "Datum"], na_position="last")
    return df


def main() -> None:
    st.set_page_config(page_title="Virologie-Verlauf", layout="wide")
    st.title("Virologie-Befunde: Tabelle und Verlauf")
    st.caption(
        "PDFs lokal aus dem KIS exportieren und einen Ordner wählen. "
        "Die Auswertung erfolgt ausschließlich auf diesem Rechner."
    )

    default_path = str(Path.home() / "Virologie_PDFs")
    folder_str = st.text_input("Ordner mit PDF-Befunden", value=default_path)
    recursive = st.checkbox("Unterordner einbeziehen", value=False)

    col_a, col_b = st.columns(2)
    with col_a:
        fall_filter = st.text_input("Optional: Fallnummer filtern (leer = alle)", value="")
    with col_b:
        test_filter = st.text_input("Optional: Testname enthält … (z. B. CMV)", value="")

    if st.button("PDFs einlesen", type="primary"):
        p = Path(folder_str).expanduser()
        if not p.is_dir():
            st.error(f"Ordner existiert nicht oder ist kein Verzeichnis: {p}")
            return
        with st.spinner("Lese PDFs …"):
            rows = collect_from_folder(p, recursive=recursive)
        st.session_state["virology_rows"] = rows
        st.session_state["virology_folder"] = str(p)

    rows: list[ParsedRow] = st.session_state.get("virology_rows", [])
    if not rows:
        st.info("Ordnerpfad eintragen und „PDFs einlesen“ wählen.")
        return

    df = _rows_to_dataframe(rows)
    if fall_filter.strip():
        df = df[df["Fallnr."].astype(str).str.contains(fall_filter.strip(), case=False, na=False)]
    if test_filter.strip():
        df = df[df["Test"].astype(str).str.contains(test_filter.strip(), case=False, na=False)]

    st.subheader("Tabelle")
    show_cols = [c for c in df.columns if c != "Patient (Auszug)"]
    st.dataframe(df[show_cols], use_container_width=True, hide_index=True)

    plot_df = df.dropna(subset=["Datum"]).copy()
    if plot_df.empty:
        st.warning("Keine Datumsangaben gefunden — Diagramm nicht möglich.")
        return

    st.subheader("Verlauf (logarithmische Y-Achse)")
    plot_df = plot_df[plot_df["Wert (Diagramm)"].notna()]
    if plot_df.empty:
        st.warning("Keine darstellbaren Zahlenwerte (z. B. nur „n. nachw.“ ohne Grenze).")
        return

    fig = px.line(
        plot_df,
        x="Datum",
        y="Wert (Diagramm)",
        color="Test",
        markers=True,
        hover_data=["Rohwert", "Einheit", "Datei", "Unter Nachweisgrenze"],
        labels={"Wert (Diagramm)": "Konzentration (log)", "Datum": "Datum"},
    )
    fig.update_traces(mode="lines+markers")
    fig.update_yaxes(type="log", rangemode="tozero")
    fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0))
    st.plotly_chart(fig, use_container_width=True)

    st.caption(
        "Hinweis: Werte unter der Nachweisgrenze werden — falls in der Fußnote erkennbar — "
        "auf der Grenze dargestellt; ansonsten fehlen sie im Diagramm."
    )


if __name__ == "__main__":
    main()
