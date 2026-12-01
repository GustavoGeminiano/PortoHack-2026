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
