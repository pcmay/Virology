# Virology App

A local Streamlit application for German hospital virology departments that reads exported PDF lab reports, parses PCR test results, and displays them in a table with viral load trend charts.

## Cursor Cloud specific instructions

### Tech Stack
- Python 3.12+, Streamlit, pdfplumber, pandas, plotly

### Running the app
```
streamlit run app.py --server.headless true --server.port 8501
```

### Running tests
```
python3 -m pytest test_parser.py -v
```

### Linting
```
ruff check .
```

### Key notes
- The app has no external database or service dependencies — it reads PDFs from a local folder.
- Test PDFs can be created programmatically (e.g. using `fpdf2`) for integration testing since the parser works on text extracted from PDFs.
- The `parser.py` module's `parse_text()` function is testable without real PDFs — pass raw text directly.
- Use `python3` (not `python`) as the interpreter command in this environment.
- Streamlit must be run with `--server.headless true` in cloud/CI environments to avoid browser-open prompts.
