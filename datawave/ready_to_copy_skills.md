# Logcomex Agent Skill Configuration

The original setup allows six active skills, including native tools. Choose two combined
skills to leave four native-tool slots, or four modular skills to leave two native-tool
slots. These are alternative configurations, not six custom skills to activate together.
Use the Brain icon and set **Extend Capacity** to **None** for each context skill.

Official Siscomex payload keys retain their exact external spelling. DataWave's own
Pydantic contracts use the English fields in `schemas.py`.

## Option A - Two combined skills

### DUIMP Compliance and Document Cross-Checking

**Activation description:** Catalog audits, attribute suggestions, and BL/invoice/packing-list comparisons.

**Base instructions:**

````markdown
For document text, technical specifications, and conceptual logistics questions,
reason directly from supplied evidence. Do not invoke a tool that requires an existing
product identifier when none was provided. Use native market tools for actual market
queries. Never invent missing data. Use only deterministic engine results for costs.

# DUIMP Product Catalog - General and Regulatory Agency Rules

This skill defines registration and compliance requirements for the DUIMP Product Catalog
on Portal Unico Siscomex, including Receita Federal and agencies such as MAPA, Anvisa,
Inmetro, and Ibama. Official Siscomex field names and canonical values below are part of
an external interface and must retain their exact spelling.

## 1. Catalog architecture

In the New Import Process (NPI), the Product Catalog separates merchandise registration
from the import declaration. Each product is linked to an eight-digit NCM classification
and inherits its mandatory and conditional attribute tree from the relevant agencies.
Audit, standardize, and validate the catalog before shipment abroad to avoid requests
for corrections, DUIMP amendments, red-channel inspections, and extra port dwell costs.

## 2. Official Siscomex payload

### 2.1 Mode

The `modalidade` field accepts only `IMPORTACAO` or `EXPORTACAO`. Accented variants,
mixed case, and leading or trailing spaces are rejected by the receiving system.

### 2.2 Single-value and multivalued attributes

Single-value attributes belong in `atributos`, with `atributo` and `valor`:
```json
{"atributo": "ATT_14200", "valor": "07"}
```
Multivalued attributes belong in `atributosMultivalorados`, with `valores` as a string array:
```json
{"atributo": "ATT_14225", "valores": ["01", "02"]}
```
Never place a single-value attribute in the multivalued array or a multivalued attribute
in the single-value array. Never use singular `valor` for a multivalued attribute.

## 3. Conditional attribute trees

Unconditional root attributes define the thematic area, intended use, or commercial or
industrial purpose. A parent answer activates or deactivates child branches, for example
`when: {op: "in", values: [...]}`. Active children become required or applicable optional
attributes. Inactive children are not applicable; providing their values produces a
warning or a registration inconsistency.

## 4. Registration quality

1. Trim `denominacao`, `description`, and free-text values, and collapse repeated spaces.
2. Omit optional attributes without applicable information. Do not send empty strings
   or null literals in their place.
3. If a GTIN is provided, its type determines the required length: `01` for GTIN-8,
   `02` for GTIN-12, and `03` for GTIN-13. Validate the GS1 modulo-10 check digit.
4. The commercial name and detailed description must identify the goods clearly and
   agree with the technical characteristics declared in regulatory attributes.

## 5. Agent suggestions

Use only codes from the official Siscomex or regulatory agency lists. Never invent free
text for a static-list attribute. If documents do not establish a code unambiguously,
include the attribute in `uncertain`. The local deterministic catalog auditor
(`catalog_audit.py` in the original prototype) is the final authority: revalidate every
agent suggestion against the NCM's structural rules before approval.

# Document Extraction Playbook - Customs Cross-Checks

Read, extract operational entities, and cross-check the three core maritime import
documents: Bill of Lading (BL), Commercial Invoice, and Packing List.

## 1. Documents and fields

### 1.1 Bill of Lading

- Identifiers: B/L number and issuing carrier.
- Route: port of loading (POL), port of discharge (POD), vessel, and voyage number.
- Cargo/equipment: each container ID, seal number, and type/size, such as 20-foot Dry,
  40-foot Dry, 40-foot High Cube, Reefer, or Open Top.
- Weight/freight: total gross weight in kg, measurement in cubic meters (CBM), and
  freight marked Prepaid or Collect.

### 1.2 Commercial Invoice

- Invoice number and issue date.
- Shipper/exporter, country of provenance, manufacturer, consignee/importer, and
  registration details.
- Detailed description and NCM classification for each item.
- Currency (for example USD or EUR), unit price, total batch value, payment terms,
  and Incoterm (for example FOB, CIF, CFR, or FCA).

### 1.3 Packing List

- Total package count and packaging types: boxes, pallets, drums, bales, or crates.
- Total net and gross weight in kg.
- Distribution of packages within each container specified on the BL.

## 2. Cross-check matrix

Document discrepancies can cause customs requests, amendments, and cargo retention.
Check all four dimensions below.

### 2.1 NCM classification

Compare the invoice NCM with BL references and Product Catalog attributes. Flag a
specific invoice classification that conflicts with a generic or different BL subheading.

### 2.2 Net and gross weight

BL gross weight must match aggregate gross weight on the Packing List and invoice.
Flag differences beyond decimal rounding. Packing List net weight must be strictly
less than gross weight under the prototype's validation rule.

### 2.3 Packages and containers

Total packaging units on the Packing List must match the BL and invoice. Physical
containers and seals on the BL must match the packing/stuffing plan.

### 2.4 Incoterm and freight

The prototype cross-check expects Prepaid freight for group C/D terms such as CIF,
CIP, and DAP, and Collect freight for group E/F terms such as FOB and FCA. Flag
inconsistencies for review because they can affect the import tax base.

## 3. Output - `discrepancies`

Summarize findings as direct, technically supported sentences in the `ExtractedOperation`
contract. This example is illustrative, not live shipment data:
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
    "Gross weight mismatch: BL shows 14,500 kg; Packing List totals 14,150 kg, a 350 kg difference.",
    "Freight inconsistency: the invoice specifies FOB but the BL states Freight Prepaid.",
    "Package count mismatch: the Packing List specifies 48 pallets but the BL lists 45."
  ]
}
```
If no discrepancies are found among the three documents, return `discrepancies: []`.
````

### Santos Logistics and JSON Contracts

**Activation description:** Quay versus dry port, demurrage/detention, inspection channels, and structured JSON output.

**Base instructions:**

````markdown
For document text, technical specifications, and conceptual logistics questions,
reason directly from supplied evidence. Do not invoke a tool that requires an existing
product identifier when none was provided. Use native market tools for actual market
queries. Never invent missing data. Use only deterministic engine results for costs.

# Customs Glossary and Assumptions - Quay versus Dry Port

This skill defines port logistics terminology and cost assumptions for imports through
the Port of Santos. Timing ranges below are prototype assumptions, not service guarantees.

## 1. Customs zones

### 1.1 Primary zone - Quay / port terminal

The bonded area beside the berth receives discharged containers. Examples include Santos
Brasil / Tecon, Brasil Terminal Portuario (BTP), and DP World Santos. High yard demand,
operating costs, and steep progressive storage tariffs encourage rapid cargo turnover.

### 1.2 Secondary zone - Dry port / bonded facility / CLIA

These Receita Federal-authorized bonded facilities outside the quay can hold goods under
customs control. They support medium and long stays, more negotiable tariffs, physical
inspection, and container stripping under less time pressure.

## 2. Demurrage versus detention

### 2.1 Demurrage

The carrier charges for a loaded container remaining at the terminal beyond its agreed
demurrage free time. The model counts time from berthing/discharge until gate-out of the
full container. Charges are in USD per day per container and may escalate rapidly.

### 2.2 Detention

After gate-out, the carrier charges for delayed return of the stripped empty container
beyond detention free time. Charges stop only after delivery and inspection at the
designated empty-container depot.

### 2.3 Transfer assumption

Transfer under DTA or simplified customs transit stops quay demurrage when the full
container leaves the terminal. Savings depend on stripping at the secondary facility
and returning the empty within detention free time. Administrative delays or lengthy
physical checks can still create detention charges in USD. Validate the applicable
contract and model both free times separately.

## 3. Progressive storage

1. Quay storage is billed in complete periods, typically seven or ten days. Crossing
   into the next period by one day triggers that whole period's charge.
2. CIF-based percentage rates or fixed daily amounts increase from the first to the
   second period and more sharply from the third onward.
3. Dry ports offer steadier daily rates or longer initial periods. Under retention risk,
   they can protect against progressive quay costs even after road transfer and handling.

## 4. Inspection channels and agencies

- Green: automatic clearance without documentary or physical inspection; the prototype
  assumes one to three business days.
- Yellow: Receita Federal document review; assumed dwell of four to eight business days.
- Red: mandatory document review and physical inspection; often modeled as ten to 25 days,
  with high overstay risk at the quay.
- Gray: deeper investigation of suspected fraud or customs valuation issues.
- Regulatory agencies: Anvisa, Inmetro, MAPA, Ibama, and others may require licensing,
  sanitary or technical release, inspections, or sampling. Document discrepancies and
  pending samples can extend dwell significantly and affect the transfer decision.

## 5. Numerical authority

Use these concepts consistently in dialogue and reports. The agent must not calculate
financial values, invent tariffs, or choose break-even days. All costs, sensitivity curves,
and final recommendations come from the deterministic Python engine and the auditable
parameters in `data/tariffs.yaml`.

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
````

## Option B - Four modular skills

### DUIMP Product Catalog - General and Regulatory Agency Rules

**Activation description:** DUIMP catalog standards, conditional attributes, GTIN, and regulatory compliance.

**Base instructions:**

````markdown
For document text, technical specifications, and conceptual logistics questions,
reason directly from supplied evidence. Do not invoke a tool that requires an existing
product identifier when none was provided. Use native market tools for actual market
queries. Never invent missing data. Use only deterministic engine results for costs.

# DUIMP Product Catalog - General and Regulatory Agency Rules

This skill defines registration and compliance requirements for the DUIMP Product Catalog
on Portal Unico Siscomex, including Receita Federal and agencies such as MAPA, Anvisa,
Inmetro, and Ibama. Official Siscomex field names and canonical values below are part of
an external interface and must retain their exact spelling.

## 1. Catalog architecture

In the New Import Process (NPI), the Product Catalog separates merchandise registration
from the import declaration. Each product is linked to an eight-digit NCM classification
and inherits its mandatory and conditional attribute tree from the relevant agencies.
Audit, standardize, and validate the catalog before shipment abroad to avoid requests
for corrections, DUIMP amendments, red-channel inspections, and extra port dwell costs.

## 2. Official Siscomex payload

### 2.1 Mode

The `modalidade` field accepts only `IMPORTACAO` or `EXPORTACAO`. Accented variants,
mixed case, and leading or trailing spaces are rejected by the receiving system.

### 2.2 Single-value and multivalued attributes

Single-value attributes belong in `atributos`, with `atributo` and `valor`:
```json
{"atributo": "ATT_14200", "valor": "07"}
```
Multivalued attributes belong in `atributosMultivalorados`, with `valores` as a string array:
```json
{"atributo": "ATT_14225", "valores": ["01", "02"]}
```
Never place a single-value attribute in the multivalued array or a multivalued attribute
in the single-value array. Never use singular `valor` for a multivalued attribute.

## 3. Conditional attribute trees

Unconditional root attributes define the thematic area, intended use, or commercial or
industrial purpose. A parent answer activates or deactivates child branches, for example
`when: {op: "in", values: [...]}`. Active children become required or applicable optional
attributes. Inactive children are not applicable; providing their values produces a
warning or a registration inconsistency.

## 4. Registration quality

1. Trim `denominacao`, `description`, and free-text values, and collapse repeated spaces.
2. Omit optional attributes without applicable information. Do not send empty strings
   or null literals in their place.
3. If a GTIN is provided, its type determines the required length: `01` for GTIN-8,
   `02` for GTIN-12, and `03` for GTIN-13. Validate the GS1 modulo-10 check digit.
4. The commercial name and detailed description must identify the goods clearly and
   agree with the technical characteristics declared in regulatory attributes.

## 5. Agent suggestions

Use only codes from the official Siscomex or regulatory agency lists. Never invent free
text for a static-list attribute. If documents do not establish a code unambiguously,
include the attribute in `uncertain`. The local deterministic catalog auditor
(`catalog_audit.py` in the original prototype) is the final authority: revalidate every
agent suggestion against the NCM's structural rules before approval.
````

### DataWave JSON Output Contract

**Activation description:** JSON-only output, Pydantic contracts, typing, missing data, and validation retries.

**Base instructions:**

````markdown
For document text, technical specifications, and conceptual logistics questions,
reason directly from supplied evidence. Do not invoke a tool that requires an existing
product identifier when none was provided. Use native market tools for actual market
queries. Never invent missing data. Use only deterministic engine results for costs.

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
````

### Customs Glossary and Assumptions - Quay versus Dry Port

**Activation description:** Port of Santos logistics, customs zones, demurrage, detention, and storage assumptions.

**Base instructions:**

````markdown
For document text, technical specifications, and conceptual logistics questions,
reason directly from supplied evidence. Do not invoke a tool that requires an existing
product identifier when none was provided. Use native market tools for actual market
queries. Never invent missing data. Use only deterministic engine results for costs.

# Customs Glossary and Assumptions - Quay versus Dry Port

This skill defines port logistics terminology and cost assumptions for imports through
the Port of Santos. Timing ranges below are prototype assumptions, not service guarantees.

## 1. Customs zones

### 1.1 Primary zone - Quay / port terminal

The bonded area beside the berth receives discharged containers. Examples include Santos
Brasil / Tecon, Brasil Terminal Portuario (BTP), and DP World Santos. High yard demand,
operating costs, and steep progressive storage tariffs encourage rapid cargo turnover.

### 1.2 Secondary zone - Dry port / bonded facility / CLIA

These Receita Federal-authorized bonded facilities outside the quay can hold goods under
customs control. They support medium and long stays, more negotiable tariffs, physical
inspection, and container stripping under less time pressure.

## 2. Demurrage versus detention

### 2.1 Demurrage

The carrier charges for a loaded container remaining at the terminal beyond its agreed
demurrage free time. The model counts time from berthing/discharge until gate-out of the
full container. Charges are in USD per day per container and may escalate rapidly.

### 2.2 Detention

After gate-out, the carrier charges for delayed return of the stripped empty container
beyond detention free time. Charges stop only after delivery and inspection at the
designated empty-container depot.

### 2.3 Transfer assumption

Transfer under DTA or simplified customs transit stops quay demurrage when the full
container leaves the terminal. Savings depend on stripping at the secondary facility
and returning the empty within detention free time. Administrative delays or lengthy
physical checks can still create detention charges in USD. Validate the applicable
contract and model both free times separately.

## 3. Progressive storage

1. Quay storage is billed in complete periods, typically seven or ten days. Crossing
   into the next period by one day triggers that whole period's charge.
2. CIF-based percentage rates or fixed daily amounts increase from the first to the
   second period and more sharply from the third onward.
3. Dry ports offer steadier daily rates or longer initial periods. Under retention risk,
   they can protect against progressive quay costs even after road transfer and handling.

## 4. Inspection channels and agencies

- Green: automatic clearance without documentary or physical inspection; the prototype
  assumes one to three business days.
- Yellow: Receita Federal document review; assumed dwell of four to eight business days.
- Red: mandatory document review and physical inspection; often modeled as ten to 25 days,
  with high overstay risk at the quay.
- Gray: deeper investigation of suspected fraud or customs valuation issues.
- Regulatory agencies: Anvisa, Inmetro, MAPA, Ibama, and others may require licensing,
  sanitary or technical release, inspections, or sampling. Document discrepancies and
  pending samples can extend dwell significantly and affect the transfer decision.

## 5. Numerical authority

Use these concepts consistently in dialogue and reports. The agent must not calculate
financial values, invent tariffs, or choose break-even days. All costs, sensitivity curves,
and final recommendations come from the deterministic Python engine and the auditable
parameters in `data/tariffs.yaml`.
````

### Document Extraction Playbook - Customs Cross-Checks

**Activation description:** Bill of Lading, Commercial Invoice, Packing List extraction and discrepancy detection.

**Base instructions:**

````markdown
For document text, technical specifications, and conceptual logistics questions,
reason directly from supplied evidence. Do not invoke a tool that requires an existing
product identifier when none was provided. Use native market tools for actual market
queries. Never invent missing data. Use only deterministic engine results for costs.

# Document Extraction Playbook - Customs Cross-Checks

Read, extract operational entities, and cross-check the three core maritime import
documents: Bill of Lading (BL), Commercial Invoice, and Packing List.

## 1. Documents and fields

### 1.1 Bill of Lading

- Identifiers: B/L number and issuing carrier.
- Route: port of loading (POL), port of discharge (POD), vessel, and voyage number.
- Cargo/equipment: each container ID, seal number, and type/size, such as 20-foot Dry,
  40-foot Dry, 40-foot High Cube, Reefer, or Open Top.
- Weight/freight: total gross weight in kg, measurement in cubic meters (CBM), and
  freight marked Prepaid or Collect.

### 1.2 Commercial Invoice

- Invoice number and issue date.
- Shipper/exporter, country of provenance, manufacturer, consignee/importer, and
  registration details.
- Detailed description and NCM classification for each item.
- Currency (for example USD or EUR), unit price, total batch value, payment terms,
  and Incoterm (for example FOB, CIF, CFR, or FCA).

### 1.3 Packing List

- Total package count and packaging types: boxes, pallets, drums, bales, or crates.
- Total net and gross weight in kg.
- Distribution of packages within each container specified on the BL.

## 2. Cross-check matrix

Document discrepancies can cause customs requests, amendments, and cargo retention.
Check all four dimensions below.

### 2.1 NCM classification

Compare the invoice NCM with BL references and Product Catalog attributes. Flag a
specific invoice classification that conflicts with a generic or different BL subheading.

### 2.2 Net and gross weight

BL gross weight must match aggregate gross weight on the Packing List and invoice.
Flag differences beyond decimal rounding. Packing List net weight must be strictly
less than gross weight under the prototype's validation rule.

### 2.3 Packages and containers

Total packaging units on the Packing List must match the BL and invoice. Physical
containers and seals on the BL must match the packing/stuffing plan.

### 2.4 Incoterm and freight

The prototype cross-check expects Prepaid freight for group C/D terms such as CIF,
CIP, and DAP, and Collect freight for group E/F terms such as FOB and FCA. Flag
inconsistencies for review because they can affect the import tax base.

## 3. Output - `discrepancies`

Summarize findings as direct, technically supported sentences in the `ExtractedOperation`
contract. This example is illustrative, not live shipment data:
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
    "Gross weight mismatch: BL shows 14,500 kg; Packing List totals 14,150 kg, a 350 kg difference.",
    "Freight inconsistency: the invoice specifies FOB but the BL states Freight Prepaid.",
    "Package count mismatch: the Packing List specifies 48 pallets but the BL lists 45."
  ]
}
```
If no discrepancies are found among the three documents, return `discrepancies: []`.
````
