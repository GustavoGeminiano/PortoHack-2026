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
