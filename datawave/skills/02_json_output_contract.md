# DataWave JSON Output Contract

The agent transport has no native typed output schema. Follow these conventions so
`AgentClient` can parse and validate responses with Pydantic.

## 1. Response format

When JSON is requested, return only a valid JSON object or array. Do not include an
introduction, explanation, footnote, greeting, or Markdown code fence. Start with an
opening brace or bracket and end with the matching closing character. Quote keys with
double quotes, escape characters correctly, and omit trailing commas.

## 2. Types and formatting

- Dates: ISO 8601 `YYYY-MM-DD`, such as `2026-03-15`.
- Numbers and money: JSON floats or integers, with a decimal point, such as `45200.75`.
  Do not embed currency symbols, currency codes, or thousands separators in numeric fields.
- Missing data: use `null` unless the prompt explicitly requests the string `unavailable`.
- Empty collections: use `[]`; do not omit an expected list field.

## 3. System contracts

### 3.1 `ExtractedOperation` - Document extraction (U2)

Consolidate Bill of Lading, Commercial Invoice, and Packing List data:
```json
{
  "ncm": "8481.80.95",
  "description": "Stainless steel industrial flow control valves",
  "batch_value_usd": 68500.0,
  "container_count": 1,
  "incoterm": "FOB",
  "discharge_port": "Santos",
  "carrier": "Maersk",
  "origin": "Germany",
  "estimated_arrival_date": "2026-04-10",
  "discrepancies": [
    "Invoice gross weight (14,200 kg) differs from the packing list (14,150 kg)."
  ]
}
```

### 3.2 `NCMMarket` - Market and shipment intelligence (U1)

Supply import history for risk and dwell analysis:
```json
{
  "ncm": "8481.80.95",
  "period": "Last 12 months",
  "monthly_volume": {"2025-04": 250000.0, "2025-05": 310000.0},
  "top_origins": ["Germany", "China", "United States"],
  "top_importers": ["Example Mechanical Industry S.A.", "Example Logistics Distribution Ltd."],
  "arrival_to_clearance_days": {"green": 3.2, "yellow": 6.8, "red": 15.5}
}
```
If the queried source has no clearance times by channel, set `arrival_to_clearance_days`
to `null` rather than fabricating values.

### 3.3 `AttributeSuggestion` - Product Catalog support (U3)

Identify catalog attributes from technical specifications or commercial descriptions:
```json
{
  "suggestions": {"ATT_01001": "02", "ATT_01045": "01", "ATT_01050": "A316L"},
  "uncertain": ["ATT_01088"]
}
```

## 4. Validation and retries

The local client rejects invalid JSON or schema violations and resubmits the request
with the validation error. Keep the exact required format on retries so the pipeline
can continue. The authoritative current models are in `schemas.py`.
