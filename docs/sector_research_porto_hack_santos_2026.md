# Sector Research V3: Operational Bottlenecks and Import Decision Making in Santos
**Porto Hack Santos 2026 — Structured Field Research Guide (Google Forms / LinkedIn)**
**DataWave Team:** Adriane, Arthur, Giulia, Gustavo and Yuri
**Institutional Contact:** [Giulia Granado on LinkedIn](https://www.linkedin.com/in/giuliagranado)

---

## SUMMARY OF THIS DOCUMENT
1. [Part 1: Technical Specification and Branching Logic (For Script / Google Apps Script)](#part-1-technical-specification-and-branching-logic-for-the-generator-script)
2. [Part 2: Full Text of the Form for Respondents](#part-2-form-text-for-respondents)
3. [Part 3: Invitation Texts for Publicity (Without Emojis)](#part-3-invitation-texts-for-publicity-without-emojis)
4. [Part 4: Data Dictionary and Tag Matrix for AI and Spreadsheets](#part-4-data-dictionary-and-tag-map-for-ai-and-spreadsheets)

---

# PART 1: Technical Specification and Branching Logic (For the Generator Script)

This section documents the navigation architecture for automating Google Forms via Google Apps Script or Python (Google Forms API).

### Flow Diagram / Branching Logic

```text
[ SECTION 1: Participant Identification (Common to All) ]
    |
    v
[ SECTION 2: Operation Profile (Filter by Chair) ]
    |
    |-- Q1 = "Importer..." or "Trading..." --> Direct to SECTION 3
    |-- Q1 = "Customs Broker..." --> Direct to SECTION 4
    |-- Q1 = "Transporter..." or "Agent/Terminal..." --> Direct to SECTION 5
    |-- Q1 = "Other" --> Direct to SECTION 6
    |
    +---> [ SECTION 3: Importer View (Cash/Stock) ] ----------+
    |                                                             |
    +---> [ SECTION 4: Dispatcher Vision (Catalog/LPCO) ] ---------+--> [ SECTION 6: Decision and AI ]
    |                                                             |            |
    +---> [ SECTION 5: Operational Vision (Gate/Fleet/LCL) ] --------+ v
                                                                   [ SECTION 7: Real Experience ]
                                                                               |
                                                                               v
                                                                           [ SHIPPING ]
```

### Metadata and Field Validations for the Script:
- **Identification (Section 1):**
  - Full Name: Type `TEXT` | Mandatory: `Yes`.
  - Company / Organization: Type `TEXT` | Mandatory: `Yes`.
  - Position / Function: Type `TEXT` | Mandatory: `Yes`.
  - Contact Email: Type `TEXT` | Validation: `E-mail` | Mandatory: `Yes`.
  - Phone / WhatsApp or LinkedIn: Type `TEXT` | Mandatory: `Yes`.
- **Operational Profile (Section 2):**
  - **Q1:** Type `MULTIPLE_CHOICE` | Mandatory: `Yes` | Action: `setGoToPage` by answer choice.
  - **Q2, Q3, Q4:** Type `MULTIPLE_CHOICE` | Mandatory: `Yes`.
- **Segment-Specific Questions (Sections 3, 4 and 5):**
  - **Q5, Q6, Q7, Q8, Q9, Q10:** Type `CHECKBOX` | Validation: `At most two options selected` | Mandatory: `Yes`.
- **Overview and Technology (Section 6):**
  - **Q11, Q12, Q13:** Type `MULTIPLE_CHOICE` | Mandatory: `Yes`.
- **Closing and Real Cases (Section 7):**
  - **Q14:** Type `PARAGRAPH_TEXT` | Mandatory: `No`.

---

# PART 2: Form Text for Respondents

### Form Title
> **Operational Bottlenecks and Decision Making in Imports in Santos**

### Initial Description
> Hello!
>
> Anyone who is in the Port of Santos routine knows well: between the arrival of the ship, the registration of the DUIMP and the actual delivery of the goods, any misalignment is costly in terms of storage, demurrage and stress in the operation.
>
> We are the **DataWave** team (**Adriane, Arthur, Giulia, Gustavo and Yuri**), participants of **Porto Hack Santos 2026**. We are carrying out this survey with professionals in the sector to precisely map where the biggest headaches are for those working on the front lines of foreign trade and port logistics.
>
> This form is dynamic: after filling in your contact details, you will only answer questions linked to your specific role in the operation, taking approximately **3 to 4 minutes**.
>
> The information collected will be essential to support the technical solution that our team will present to the hackathon evaluation panel.
>
> If you want to talk to our group or follow the project, you can contact our member Giulia Granado directly on LinkedIn: https://www.linkedin.com/in/giuliagranado.
>
> Thank you very much for your partnership and your time!

---

### SECTION 1: Participant Identification
*(Registration information for sample validation and team contact)*

**Full Name:**
`[Short text - Required]`

**Company / Organization:**
`[Short text - Required]`

**Position / Function in the Operation:**
`[Short text - Required]`

**Professional Email:**
`[Short text - Required]`

**Phone/WhatsApp or LinkedIn Profile:**
`[Short text - Required]`

---

### SECTION 2: Profile of your Operation
*(Operational mapping to direct you to the right questions)*

**1. What is your company's main role in importing into Santos?**
*(Single choice — defines the next questions)*
- Direct importer / Industry (Owner of the cargo) *(Configuration in Forms: Go to Section 3)*
- Trading Company *(Configuration on Forms: Go to Section 3)*
- Customs Broker / Clearance Commissioner *(Configuration on Forms: Go to Section 4)*
- Road Carrier / Logistics Operator *(Configuration in Forms: Go to Section 5)*
- Cargo Agent / NVOCC / Dry Port Terminal *(Configuration in Forms: Go to Section 5)*
- Other: `[Text field]` *(Configuration in Forms: Go to Section 6)*

**2. What is the average annual volume of containers (TEUs) handled by Santos by your company or customers?**
*(Single choice)*
- Up to 50 containers/year (one-off or small operation)
- From 51 to 500 containers/year (Medium size)
- Above 500 containers/year (Large size / Large generator)

**3. What is the predominant segment of the goods you move?**
*(Single choice)*
- Food, Beverages and Agriculture (Subject to MAPA / Vigiagro)
- Chemical, Pharmaceutical, Cosmetics and Health (Subject to ANVISA)
- Electronics, Technology and Capital Goods
- Machines, Equipment, Metallurgy and Auto Parts
- General Consumer Goods, Textile and Retail
- Other: `[Text field]`

**4. Does your company (or most of your client portfolio) have AEO certification?**
*(Single choice)*
- Yes, AEO-Compliance (Qualified or Full Level), with benefit of tax deferral
- Yes, AEO-Security
- No, but it is in the certification process
- We do not operate as an AEO at this time
- I don't know how to inform

---

### SECTION 3: Importer and Trading View (Cash, Costs and Strategy)
*(Questions directed to cargo owners and import managers)*
*(Configuration in Forms: When finished, go to Section 6)*

**5. Thinking about COSTS AND CASH FLOW, what is the biggest brake on taking cargo straight to the quay as soon as the ship docks?**
*(Check boxes — choose up to 2 options)*
- Having to pay federal taxes and ICMS "on water" immediately upon registration of the DUIMP unbalances the company's cash flow
- The fear of demurrage at the dock is much more frightening than the closed tariff for storage at the dry port
- Lack of clarity on the real final cost (extra dock fees/SSE/THC2 against predictable dry port storage packages)
- Slowness and failures in clearing and writing off guides in the DUIMP Centralized Payment (PCCE)
- Other: `[Text field]`

**6. If your cargo gets Green Channel in early DUIMP, why do you still prefer to transfer it to the dry port?**
*(Check boxes — choose up to 2 options)*
- We use the dry port on purpose as a stock buffer, as the factory or DC does not have space to receive everything at once
- We need services that the quay does not provide (customs labeling, kit assembly, palletizing, stripping or fractionation)
- Operational security: the dry port gives more space and time to plan road transport without the risk of dock yard fines
- Other: `[Text field]`

---

### SECTION 4: Customs Broker's View (Catalog, LPCO and Bureaucracy)
*(Questions focused on tax rules, systems and consents)*
*(Configuration in Forms: When finished, go to Section 6)*

**7. In transitioning to DUIMP, what have been the biggest headaches with the Product Catalog?**
*(Check boxes — choose up to 2 options)*
- Difficulty filling out and validating specific and complex attributes required by the Federal Revenue Service via NCM
- Requirements and rejections caused by incomplete or generic descriptions in the item's prior registration
- The registered NCM cannot be corrected: if there is an error, you must deactivate the product and re-register from scratch
- Lack of governance and internal alignment between importer and broker to validate technical information
- Other: `[Text field]`

**8. In the LPCO module, where are the biggest practical bottlenecks and delays?**
*(Check boxes — choose up to 2 options)*
- Delay for regulatory agencies (Anvisa, MAPA, Inmetro) to grant licenses before the ship docks
- Timber inspection by MAPA/Vigiagro (requirement of purge or return which locks the container at the dock)
- ANVISA requirement for physical inspections or sampling in climate-controlled, rare or very expensive areas on the dock
- Systemic communication failures between the approved LPCO and the final DUIMP registration
- Other: `[Text field]`

---

### SECTION 5: Transport and Terminal Vision (Asphalt, Gates and LCL)
*(Questions focused on road traction and physical movement)*
*(Configuration in Forms: When finished, go to Section 6)*

**9. Regarding window scheduling and road transport at dock terminals, what is the main friction?**
*(Check boxes — choose up to 2 options)*
- Difficulty in obtaining compatible gate scheduling windows to remove cargo quickly
- Lack of available and synchronized trucks to remove the container within the free dock allowance after release
- Heavy no-show fines charged by terminals when the truck is delayed due to queues and traffic at the port
- Other: `[Text field]`

**10. In Consolidated/Fractional Cargo (LCL) operations, what are the biggest problems in Santos?**
*(Check boxes — choose up to 2 options)*
- Excessive delay to spawn the container and separate the batches of baby knowledge (House BL) in the enclosure
- Operational and system difficulties in linking LCL loads in the CCT Import and DUIMP environment
- Lack of real-time visibility into spawning and release status at NVOCCs and enclosures
- Other: `[Text field]`

---

### SECTION 6: Decision Flow and Technologies
*(Section common to all participants)*
*(Configuration in Forms: When finished, go to Section 7)*

**11. Knowing that the vast majority of Green Channel cargo at DUIMP already has legal permission to leave directly from the dock, why does the market still send almost everything to the dry port?**
*(Single choice)*
- Habit and risk aversion: the market prefers to maintain the routine that has been working for decades
- Insecurity in operation: the dry port works as insurance against unforeseen yard and demurrage costs
- Lack of capacity in the road infrastructure and gates to transport so many loads at once
- Requirements for physical inspection by regulatory agencies that make immediate release at the quay unfeasible
- Other: `[Text field]`

**12. Reflection question: if your operation had cash left over, full AEO certification (with deferred taxes) and trucks when needed, would you pick up 100% of the containers directly at the dock?**
*(Single choice)*
- Yes, for sure: the only reason we use the dry port today is the lack of financial strength or a truck at the right time
- No, we would continue at the dry port: we would still need the yard to buffer stock, added services or protection against demurrage
- Only in part: we would only migrate urgent loads and without the incidence of regulatory agencies, keeping the rest in the traditional flow
- Does not apply to my operation / Not sure

**13. If there was a smart solution designed for your routine in Santos, where should it focus to help more?**
*(Single choice)*
- Financial Comparator in Real Time: calculates instantly whether it is more worthwhile to withdraw directly or transfer to the premises, comparing risk of demurrage against storage
- Scheduling Orchestrator: monitors docking, identifies the DUIMP green channel and automatically schedules the truck window at the ideal gate
- Previous Catalog Validator and DUIMP: checks attributes, NCM and consenting rules before registration to avoid fines, delays and red channel
- Other: `[Text field]`

---

### SECTION 7: Actual Experience and Closing
*(Section common to all participants — Closing of form)*

**14. (Optional) Tell us in 1 or 2 sentences: what was the most expensive unforeseen event or most significant headache you've ever faced when trying to release a cargo in Santos?**
`[Long text / paragraph]`

---

# PART 3: Invitation Texts for Publicity (Without Emojis)

### Message 1: Open Post on LinkedIn```text
Real import challenges in Santos: where does your operation stop today?

Between the ship's docking, the DUIMP registration, the ICMS on water and the race against demurrage, anyone who lives the routine of foreign trade in Santos knows that every day of delay takes a toll on their pockets and on the operation.

We are the DataWave team (Adriane, Arthur, Giulia, Gustavo and Yuri), participants in Porto Hack Santos 2026. We are developing a solution focused on practical bottlenecks in decision-making, cash flow and port costs.

To build something based on the practical reality of those on the dock and in the office, we created a quick 3 to 4 minute field survey, segmented by area of ​​activity:

Survey link: [INSERT_LINK_DO_FORMULARY]

If you act as an importer, broker, transporter or port operator, your contribution is essential to enrich the project diagnosis.

Do you have questions or are you interested in exchanging ideas on the topic? Speak directly to Giulia Granado from our team: https://www.linkedin.com/in/giuliagranado

We would like to thank anyone who can participate or share with their network for their support!
```

### Message 2: Direct Invitation on LinkedIn (1 to 1 / InMail)```text
Hello, [Name]! All good?

I follow your work in foreign trade and know the daily challenges of managing costs, deadlines and logistical windows at the Port of Santos.

I'm part of the DataWave team (made up of Adriane, Arthur, Giulia, Gustavo and myself) at Porto Hack Santos 2026. We are conducting a field study to understand the real reasons that lead companies to choose between direct pickup at the dock and shipping to the dry port under the DUIMP model.

We prepared a quick 3-minute survey with specific questions for your industry:

[INSERT_LINK_OF_FORM]

Your insight into these practical bottlenecks would be very valuable to our project. If you would like to know more about our initiative, Giulia Granado from our team can be contacted at: https://www.linkedin.com/in/giuliagranado

Thank you very much for your time and collaboration!
```

### Message 3: Message for WhatsApp Groups```text
Hey guys! All good?

Our group, DataWave (Adriane, Arthur, Giulia, Gustavo and Yuri), is participating in Porto Hack Santos 2026, developing a project to undo import bottlenecks in Santos (DUIMP, cash flow, demurrage and scheduling windows).

To bring real and qualified data to the evaluation panel, we created a quick 3 to 4 minute field survey with questions directed to each role (importer, broker, transporter and operator):

[INSERT_LINK_OF_FORM]

Anyone who can contribute with their experience greatly strengthens the work! If you want to speak directly to our group, Giulia Granado's LinkedIn contact is: https://www.linkedin.com/in/giuliagranado

Thank you everyone for your support!
```

---

# PART 4: Data Dictionary and Tag Map for AI and Spreadsheets

This matrix correlates the humanized form options to the original tags for use in the Google Forms script, Deliverable 1 spreadsheet, and analysis prompts:

| Section | Question | Humanized Alternative in the Form | Project Tag / AI |
| :--- | :--- | :--- | :--- |
| **Section 1** | **Identification** | Name, Company, Position, Email and Telephone/LinkedIn | `[ID_Respondent]` |
| **Section 3** | **Q5 (Costs & Cash)** | Having to pay federal taxes and ICMS "on water" immediately upon registration of the DUIMP... | `[B1_CashFlow]` |
| | | The fear of demurrage on the docks is much more frightening than the closed fare... | `[B2_Demurrage]` |
| | | Lack of clarity on the final real cost (extra dock fees/SSE/THC2)... | `[B3_CostAsymmetry]` |
| | | Slowness and failures in compensation and write-off of guides in the PCCE... | `[B4_PCCE]` |
| **Section 3** | **Q6 (Report reason)**| We purposely use the dry port as a stock buffer... | `[C1_Inventory]` |
| | | We need services that the quay does not provide (labeling, kits, stripping)... | `[C2_Services]` |
| | | Operational security: more space to plan road transport... | `[C3_OperationalSecurity]` |
| **Section 4** | **Q7 (Catalog)** | Difficulty filling out and validating specific attributes by NCM... | `[CP1_Attributes]` |
| | | Demands and rejections due to incomplete or generic descriptions... | `[CP2_Description]` |
| | | The registered NCM cannot be corrected: inactivate and re-register from scratch... | `[CP3_NCM_Error]` |
| | | Lack of governance and internal alignment between importer and forwarder... | `[CP4_Representative]` |
| **Section 4** | **Q8 (LPCO / Consenting Parties)** | Delay for regulatory agencies (Anvisa, MAPA, Inmetro) to grant licenses... | `[LP1_AgencyDelay]` |
| | | Wood inspection by MAPA/Vigiagro (purge or return)... | `[LP2_Wood]` |
| | | ANVISA requirement for inspections in air-conditioned areas on the quay... | `[LP3_Anvisa_Physical]` |
| | | Systemic communication failures between approved LPCO and DUIMP... | `[LP4_Discrepancy]` |
| **Section 5** | **Q9 (Transport & Gate)** | Difficulty getting compatible gate scheduling windows... | `[A1_Gate]` |
| | | Lack of synchronized trucks to pick up within the free deadline... | `[A2_FleetSync]` |
| | | Heavy no-show fines when the truck is delayed due to queues at the port... | `[A3_NoShow]` |
| **Section 5** | **Q10 (LCL Load)** | Excessive time to spawn the container and separate the House BLs... | `[E1_LCL_Stripping]` |
| | | Operational and system difficulties in linking to CCT Import... | `[E2_LCL_CCT]` |
| | | Lack of real-time visibility into spawning alongside NVOCCs... | `[E3_LCL_Visibility]` |
| **Section 6** | **Q11 (Why not 92%?)**| Habit and risk aversion: maintaining the routine that has been working for decades... | `[PX1_Culture]` |
| | | Operational insecurity: insurance against yard costs and demurrage... | `[PX2_Uncertainty]` |
| | | Lack of capacity in road infrastructure and gates... | `[PX3_Infra]` |
| | | Requirements for physical inspection by regulatory agencies that prevent quick exit... | `[PX4_RegulatoryAgencies]` |
| **Section 6** | **Q12 (Golden Question)**| Yes, for sure: lack of financial or fleet strength is the only reason... | `[Counterfactual_Transfers]` |
| | | No, we would continue at the dry port: stock buffer, services or insurance... | `[Counterfactual_Retains]` |
| | | Only in part: only urgent loads and without consent... | `[Counterfactual_Partial]` |
| **Section 6** | **Q13 (AI Solution)** | Real-Time Financial Comparator (demurrage vs. storage)... | `[AI_Tradeoff]` |
| | | Scheduling Orchestrator (docking + DUIMP + automatic gate)... | `[AI_Synchronization]` |
| | | Catalog Prior Validator and DUIMP (attributes and NCM before registration)... | `[AI_Quality]` |
| **Section 7** | **Q14 (Open Report)** | Free field for reporting unforeseen events/marking costs | `[Qualitative_Account]` |
