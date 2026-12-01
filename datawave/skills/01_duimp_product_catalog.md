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
