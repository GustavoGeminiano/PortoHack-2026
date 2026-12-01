# DataWave — Porto Hack Santos 2026
Simulated datasets and an interactive prototype.

## Files
- `index.html`: Complete visual prototype with four switchable scenarios.
- `mock_scenarios.json`: Complete specification of the four strategic routes.
- `main.py`: API server and pipeline integration.

## Run and test
From the repository root:
```sh
python -m pip install -r datawave/requirements.txt
python -m pytest datawave/tests -q
python -m uvicorn datawave.main:app --reload
```

Agent prompts, user interfaces, internal API fields, and configuration files use English.
Official Siscomex payload keys and canonical values retain their required spelling.
Multilingual OCR fixtures and spreadsheet input aliases remain in their source language
where needed to validate compatibility with real documents.

The bundled `datawave.db` contains five simulated rows per table. Its English schema uses
`importers`, `carriers`, `operations`, and `ai_audits`; it is a standalone demo dataset.
