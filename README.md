# Virologie-Verlauf (lokal)

Kleines Programm zum Einlesen **exportierter** Virologie-PDFs aus einem Ordner und zur Anzeige von **Tabelle** und **Verlaufsdiagramm** (z. B. HBV-, CMV-, EBV-PCR).

**KIS / SAP:** Es gibt keine direkte Anbindung an das Krankenhausinformationssystem. PDFs im KIS wie gewohnt speichern oder exportieren, dann den Ordner in der App angeben.

## Voraussetzungen

- Python 3.10 oder neuer

## Installation

```bash
cd /pfad/zu/diesem/ordner
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Start

```bash
streamlit run app.py
```

Der Browser öffnet sich mit der Oberfläche. Ordner mit den PDF-Befunden eintragen und „PDFs einlesen“ wählen.

## Tests (Entwicklung)

```bash
pip install pytest
python3 -m pytest test_parser.py -v
```
