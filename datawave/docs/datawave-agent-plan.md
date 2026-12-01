# Construction Plan — DataWave Agent (Porto Hack Santos 2026)

> Working document. Complements `datawave-functional-plan.md` (the **what**) with the **how**:
> architecture, which becomes skill, connections, data, tests and construction order.
>
> Status legend: **[OK]** confirmed (print or poll) · **[TEST]** hypothesis to be validated · **[DROPPED]** not to use · **[DONE]** already delivered.

---

## 0. Executive summary

1. What the functional plan describes is a **deterministic decision engine with LLM around the edges**, not an agent that decides alone. The flow is fixed: extract → audit registration → estimate dwell time → calculate cost → recommend → explain.
2. **Local engine (Python)** does all the math, rules and recommendations. **Logcomex Agent** provides real market/shipment data, reads documents and suggests attribute values. Hackathon rule: code beyond the agent is allowed, but the agent **must** be used.
3. `chat_with_agent` **does not** accept tools or output schema: JSON format only via message text. Every response from the agent is validated by Pydantic, with retry.
4. Module A (audit and catalog standardization) already has a prototype: rules extracted from the DUIMP spreadsheet + validator + `standardize()` + 31 tests passed. With the specification of the Single Portal (Modality and multivalued), 3 of the 4 real lines of the spreadsheet are indicated by Modality spelling and are APPROVED after standardization.
5. Demo with simulated data in the operational layer (load, tariffs, free time) and real agent data where possible. Everything labeled on the panel.

---

## 1. Constraints and closed decisions

| # | Decision | Origin | Status |
|---|---|---|---|
| 1 | The DataWave Agent (Logcomex platform) must be used; additional code is allowed | User clarification | [OK] |
| 2 | Interface with the agent is **MCP**, not the platform's HTTP API | User | [OK] |
| 3 | MCP today connected to Antigravity; will be connected to the harness afterwards | User | [OK] — OAuth flow in 6.1 |
| 4 | The harness will be created by them; the LLM that reasons is that of the Logcomex agent (without external LLM) | User | [OK] |
| 5 | Cost/risk/rules engine runs **local** and is the single source of numbers | Survey (guardrail) | [OK] |
| 6 | Agent latency (9–23 s measured) is not a concern | User | [OK] |
| 7 | Demo with examples and simulated mockups, in addition to the 4 real wines in the spreadsheet | User | [OK] |
| 8 | Spreadsheet `DUIMP_Casal_Branco_1808.xlsm` is the basis for standardizing the Product Catalog | User | [OK] |
| 9 | MCP in `https://mcp.logcomex.ai/`; OAuth authentication with a browser (how to connect Gmail to an app) | User + server metadata | [OK] |
| 10 | It is possible to create capacity and context skills | User | [OK] — the callable interfaces supported by capability skills remain unconfirmed |
| 11 | Single Portal: `modalidade` = `IMPORTACAO`/`EXPORTACAO` (capital letters, without accent); `atributosMultivalorados` = array of `{atributo, valores[]}` | Specification brought by the user | [OK] — check the official documentation once |
| 12 | The agent provides and consults real market values ​​| User | [OK] — test JSON format and channel/date availability |

---

## 2. Architecture

```text
USER -> DASHBOARD (UI) -> HARNESS (code controls the workflow)
                           |
           +---------------+------------------+
           |               |                  |
      LOCAL ENGINE     AgentClient         Report templates
      A: audit         |-- LogcomexMCPAgent  (engine numbers)
      B: dwell risk    |-- FakeAgent
      C: costs             |
      D: recommendation    v
                      Logcomex MCP -> DataWave Agent -> native skills
```

**Principles**

- **The code directs the flow; the agent is called as a function.** LLM free looping only increases latency and non-determinism in a fixed pipeline.
- **`AgentClient` is an interface** with two implementations: `LogcomexMCPAgent` (when the MCP is connected to the harness) and `FakeAgent` (reproduces responses recorded in `fixtures/agent/`). So the rest of the system is built and tested today, without depending on the MCP.
- **The agent never calculates.** Every number in the report comes from the engine.
- **Every response from the agent is untrusted data until validated** (Pydantic schema + engine rules).

---

## 3. Logcomex agent role (usage visible in demo)

The agent refused (redirecting to `trust.logcomex.ai`) two requests in the tests: list fields/base structure and compose justification from JSON described as invented. Practical rule: **questions anchored in real Logcomex data**, without the words "simulated", "invented", "do not consult the base", "fields", "schema".

| # | Agent Usage | Skill involved | Entrance | Output (JSON in text) | Feed | Status |
|---|---|---|---|---|---|---|
| U1 | NCM market: volumes, origins, importers, seasonality; arrival time→clearance by channel, if applicable | Shipping Intelligence Brazil / Import Brazil | NCM + port (real) | `NCMMarket` | Module B priors, report context | [OK] according to the user (queries real market values); [TEST] JSON format and whether there is channel/dates |
| U2 | Reading BL, invoice and packing list (sample PDFs) | Supply Chain | `attachments` (base64/url, up to 10 × 25 MB) | `ExtractedOperation` + divergences | Pipeline input | [TEST] |
| U3 | Suggest attribute values ​​from label/description, **restricted** to codes from the Lists tab | Supply Chain + catalog context | Description + valid options in the text | `AttributeSuggestion` | Module A (always revalidated) | [TEST] |
| U4 | Writing the executive justification based on the engine numbers | — | Actual operation + "system" results | Text | Report | [TEST] — if you refuse, use **deterministic template** |

### 3.1 JSON Contracts (set in `schemas.py`)

```python
class ExtractedOperation(BaseModel):
    ncm: str; description: str; batch_value_usd: float; container_count: int
    incoterm: str | None; discharge_port: str | None; carrier: str | None
    origin: str | None; estimated_arrival_date: date | None
    discrepancies: list[str] = []          # BL x invoice x packing list

class NCMMarket(BaseModel):
    ncm: str; period: str
    monthly_volume: dict[str, float] | None
    top_origins: list[str] | None; top_importers: list[str] | None
    arrival_to_clearance_days: dict[str, float] | None   # by channel, or None if unavailable

class AttributeSuggestion(BaseModel):
    suggestions: dict[str, str]             # ATT_xxxxx -> official list code
    uncertain: list[str] = []              # attributes the agent could not determine
```

### 3.2 Prompt models (hypotheses; test and adjust)

- **U1:** `For NCM {ncm}, considering maritime imports discharged at Santos in the last 12 months, provide monthly volumes, main origin countries and importers, and typical arrival-to-clearance times by channel if available. Mark missing data as unavailable. Return only JSON matching {schema}.`
- **U2:** attachments + `Compare the attached BL, invoice, and packing list. Extract the fields below and list discrepancies. Return only JSON matching {schema}.`
- **U3:** `Product: {description}. Label: {text}. Choose only codes from each attribute's allowed options, or mark it uncertain: {attributes_and_options}. Return only JSON matching {schema}.`
- **U4:** `Customer operation: {summary}. Analysis results: {engine_numbers}. Write an executive justification for the customs broker using exactly these values.`

### 3.3 Layer `AgentClient` (skeleton)

```text
ask_agent(message, attachments=None, conversation_id=None) -> str
    r = chat_with_agent(agent_id, message, conversation_id, attachments)
    if r has task_id: poll get_task_status with backoff (1 -> 3 s)
    historical sketch timeout: ~120 s; current implementation: 300 s
    on timeout: cancel_task
    if response contains "trust.logcomex.ai": raise AgentRefusal (no blind retry)

ask_json(prompt, Model) -> Model
    message = prompt + Model JSON schema
    parse and validate with Pydantic
    on failure: retry up to twice with the validation error
    log steps as JSONL; optionally record fixtures for replay
```

---

## 4. Skills: what should, what can and should not become a skill

On the platform it is possible to create two types: **Capabilities** (tools/data) and **Context** (personalized knowledge). What a capability skill might call (HTTP endpoint, OpenAPI, MCP, code) is not yet confirmed; see 4.6 and pending issue P3.

### 4.1 MUST become a context skill

| Skill | Content | Why |
|---|---|---|
| **Product Catalog – MAPA Rules (wines)** | Tree structure: root "MAPA Thematic Area" (`ATT_14200`); conditional attributes; standardization conventions (see 4.4); Covered NCMs (2204.21.00, 2204.22.11, 2204.10.90); reminder that the engine is the authority | Makes the agent respond in line with the rules without repeating everything in each prompt |
| **DataWave JSON Output Agreement** | How to respond when requested by JSON (JSON only, without markdown/comment), how to mark missing field (`null`/"unavailable"), date and currency format | Replaces the absence of `output_schema`; shortens prompts |
| **Glossary and Assumptions Quay × Dry Port** | Primary/secondary zone, free time demurrage × detention, periodic storage, parameterization channels, DUIMP, customs warehouse; model assumptions | Vocabulary consistency in report and responses |
| **Document Extraction Playbook** | BL, invoice and packing list target fields, conference rules between them, `ExtractedOperation` format | Reinforces U2 with the expected standard |

### 4.2 CAN become a context skill (evaluate later)

| Skill | Note |
|---|---|
| **Santos Tariff (simulated)** | Only for the agent to answer supporting questions. **The source of truth is `tariffs.yaml` in the engine.** Label as simulated |
| **DataWave Consultant Persona** | It can be in the agent's Instructions instead of skill |
| **Executive report examples** | U4 help if the essay passes the guardrail |

### 4.3 Stays in code (implementation never becomes a prompt)

The logic continues in Python. It can be **exposed** to the agent by a capability skill (4.6), but never reimplemented in skill text.

| Item | Reason |
|---|---|
| Total cost, demurrage, storage, break-even | Must be accurate, reproducible and tested |
| Stay estimator (Monte Carlo) | Deterministic with fixed seed |
| Catalog validator (condition tree, lists, GTIN, size) | Already implemented and tested |
| Rates, free time, exchange rate, priors | Parameters in YAML with explicit `source` |
| Report template | Ensures only engine numbers appear |

### 4.4 Standardization conventions to be registered in the catalog skill

Items 1 and 6 follow the Single Portal specification informed by the user; 2–5 are **conventions observed in the spreadsheet**, not official rules:

1. `Mode` exactly `IMPORTACAO` or `EXPORTACAO` (capital letters, no accent). In the spreadsheet, 3 out of 4 lines are as `IMPORTAÇÃO`.
2. `Product name` without spaces at the ends.
3. Optional attributes with no value must be **omitted**, not sent empty (e.g.: Vintage).
4. `ATT_14211` (Denomination according to legislation) begins with the name of the product; Treatment of geographical indication requires a single rule (today: removed in DOC DO TEJO, maintained in REGIONAL TEJO).
5. `ATT_14186` (grape variety on packaging) must reflect the label; description citing a grape variety with "Not listed" is a candidate for human review.
6. Multivalued attributes go in `atributosMultivalorados` as `{atributo, valores[]}`; never on `atributos`.

### 4.5 Native skills: suggested use and adjustments

| Existing skill | Use in the project | Suggested action |
|---|---|---|
| Shipping Intelligence Brazil | U1 | Maintain |
| Import Intelligence Brazil | U1 | Maintain |
| Comexstat (ranking, table, series, panorama, price) | Market context | Maintain |
| Supply Chain | U2, U3 | Maintain |
| Price Competitiveness Analysis | Out of scope | Evaluate disable; today it is the **standard skill** (star), which can bias answers |
| LATAM Trade Intelligence V2 | Out of scope | Evaluate disable to reduce unfocused responses |

### 4.6 Capability Skills (optional; high value if viable)

If a capability skill can call an external endpoint, the **engine** can be exposed to the agent by it. The agent starts to actually orchestrate (the numbers come from his tool), which also tends to get around the refusal to write "individual" numbers in the prompt.

| Capability Skill | Calls | Input → output | Priority |
|---|---|---|---|
| `audit_catalog` | `audit_product` + `standardize` | JSON product → findings + standardized product | High |
| `compare_quay_dry_port` | Engine C/D | Operation + scenario → break-even, costs, recommendation | High |
| `estimate_dwell` | Module B | NCM, channel, profile → stay distribution | Average |

Requirements: hosted engine with HTTPS URL (tunnel or deploy) and simple authentication; contract in OpenAPI if the platform accepts it. **harness remains the main path** (code drives the flow, section 3); the "agent calls the engine" mode is the consultant/chat layer and reinforces the use of the agent in the demo.

---

## 5. Agent configuration on the platform

### 5.1 Instructions (replace the generic template)

Draft to paste into "Agent Instructions":

```
You are the DataWave Agent, foreign trade consultant for importers and brokers
in Santos. Its focus: (1) standardization and audit of the Product Catalog before shipment,
(2) reading import documents, (3) market data and shipments from Brazil.

Rules:
- Only use data from your skills; If a piece of data does not exist, respond "unavailable".
- When the user requests JSON, respond only with valid JSON in the indicated format.
- When receiving calculation results from the DataWave system, use them literally; do not recalculate.
- For attributes with a list of options, choose only codes from the list provided; if not
  know, mark as uncertain.
- Be direct; no opinion outside the scope of foreign trade.
```

### 5.2 Permissions

| Item | Current status (screenshots) | Recommendation |
|---|---|---|
| Internal data: Workflows, Companies, Products (C/E/D) | Everything connected, including D (red) | Turn off **D** on all; turn off **E** in Companies/Products if not necessary |
| Structure: create workflows, steps, custom fields | Connected | Turn off unless demo uses |
| External sources (ComexStat BR, Mexico, Colombia, Chile, Paraguay, Uruguay) | All linked (read only) | Keep BR; turn off the others if they cause unfocused responses |

### 5.3 Connectors

| Connector | Recommendation |
|---|---|
| Certificates (e-CNPJ/e-CPF, "customs systems") | **Do not upload real certificate.** If one uploads, call "Exclusive to this agent" (default shared with all agents in the company) |
| Integrations | Check whether external HTTP/MCP calls are accepted (see P2) |
| Email / Inbox | **Off** unless demo shows email input |
| WhatsApp | Disconnect |

### 5.4 Scheduled inbox mission (security)

`Automatic inbox reading` (id `6d2a0fba-24ec-48c2-8c20-02f311b24014`) reads and responds to emails **without human confirmation**. It is a prompt injection and leak vector. **Deactivate** together with inbox.

### 5.5 Agent memory

Today with 0 memories and "learns automatically during conversations". Risk: simulated demo data becoming "memory" and contaminating answers. Check the memory tab before each rehearsal and clean it if necessary.

---

## 6. Required Connections

| # | Connection | For what | Status | Pending |
|---|---|---|---|---|
| C1 | Harness ↔ MCP Logcomex (Python client, `chat_with_agent`, `get_task_status`, `cancel_task`) | U1–U4 | Postponed until the harness exists | Known OAuth flow (6.1); remains to implement and test login and renewal |
| C2 | Antigravity ↔ MCP Logcomex | Polling and recording real responses for `fixtures/agent/` | [OK] functional | — |
| C3 | Harness ↔ `FakeAgent` (fixtures) | Develop and test without MCP; demo safety net | Building | Record real responses in Antigravity |
| C4 | Siscomex Single Portal (via digital certificate) | Official catalog/attributes | **Outside MVP** | Requires valid e-CNPJ/e-CPF; without it, use the spreadsheet as a base |
| C5 | Source of exchange | USD→BRL for demurrage | Optional | Fix to YAML in the demo; Central Bank public API is optional |
| C6 | UI | Side-by-side dashboard + report | TBD | Suggestion: Streamlit (Python, same engine process) |
| C7 | Storage | Scenarios, rates, logs | Local files (JSON/YAML/JSONL) | No database in MVP |
| C8 | External LLM | — | [DISCLAIRED] | The LLM is that of the Logcomex agent |
| C9 | Platform HTTP API (keys + endpoints per prompt) | — | [DISCLAIRED] | User Decision: Use MCP |

### 6.1 MCP Logcomex: how to connect the harness

- **URL:** `https://mcp.logcomex.ai/`. The root returns JSON with `protocolVersion: 2025-06-18`, the address of the OAuth metadata and the documentation page (which is a JavaScript app, with no text readable by simple fetch).
- **OAuth metadata** (`/.well-known/oauth-authorization-server`): grants `authorization_code` and `refresh_token`; PKCE `S256`; **dynamic customer record** in `/register`; client authentication on endpoint token `none`, `client_secret_post` or `client_secret_basic` (public client works); scopes `mcp:chat:free`, `mcp:chat:agents` and `offline_access`.
- **Implementation (Python SDK v2):** `OAuthClientProvider` (one `httpx.Auth`) with (a) `TokenStorage` in **file** (tokens + `client_info`), (b) `redirect_handler` that opens the browser, (c) `callback_handler` that receives the code on a local server (`http://localhost:PORTA/callback`). Pass the httpx client to the Streamable HTTP transport. Order the three scopes; `offline_access` enables the refresh token. Fix the SDK version and check the exact signature in its documentation.
- **Operation:** login **once** before rehearsals; then the token renews itself, without a browser. Test the renewal before the demo. The SDK v2 supports previous revisions of the protocol, including the 2025-06-18 announced by the server.
- **Known Caution:** There is open report in SDK repository of client stuck on `invalid_client` when registered secret expires. Remedy: delete the saved `client_info` and register again.
- **Credits:** the platform works with credits (landing advertises 5,000 free). Confirm hackathon account limit; use `FakeAgent`/fixtures in tests.

**Available MCP Tools (8):** `chat_free`, `list_agents`, `chat_with_agent`, `get_task_status`, `cancel_task`, `list_missions`, `search_missions`, `get_mission`.

- DataWave `chat_with_agent(agent_id, message, conversation_id?, attachments?)` — `agent_id`: `c2322f9c-41e2-4bf8-8fe5-3bd93f4063d4`. Long tasks return `task_id`; status: `pending | completed | cancelled | error`.
- `list_missions` without filter and with `source=library` fails with SQL error on the Logcomex side (`ORDER BY expressions must appear in select list`); with `source=scheduled` it works. Don't depend on missions.
- Missions are schedulable prompts with `input_schema`/`output_schema`; there is no tool to execute them. Out of scope.
- `chat_free`: probably chat without agent/skills. [TEST] as an alternative for writing (U4).

---

## 7. Functional plan modules: how and where each one runs

| Module | Where | How | Status |
|---|---|---|---|
| **THE. Registration audit** | Engine + agent (U3) | `catalog_rules.json` generated from spreadsheet; deterministic validator; agent only proposes values ​​| **[DONE]** prototype, 17 tests |
| **B. Risk and dwell time** | Engine + agent (U1) | Channel probability × dwell time distribution per channel; Monte Carlo (10,000 samples, fixed seed) | Building |
| **C. Cost and break-even** | Engine | `tariffs.yaml`; scan 0–90 days; curves for the graph | Building |
| **D. Recommendation** | Engine | Lower expected cost; draw → lowest P90; shows P(D > free time) | Building |
| **AND. Dashboard and report** | UI + template (+ U4 agent) | Green/yellow/red/gray traffic light; executive summary | Building |

### 7.1 Module A — details of what exists

- 3 wine NCMs share **a single schema** of 117 attributes (identical between NCMs); 345 out of 351 lines are conditional; unconditional root: `ATT_14200`.
- Checks: mandatory absent (according to the tree), attribute not applicable, non-existent attribute, value outside the list (long lists come from the Lists tab), maximum size, boolean/numeric type, GTIN (size per type + GS1 check digit), spaces, optional empty, spelling of `Mode`, correct column (`atributos` × `atributosMultivalorados`), multivalued format, `ATT_14211` × Duplicate name and code in the batch.
- Status: `BLOCKED` (red), `WITH_WARNINGS` (yellow), `APPROVED` (green), `NO_COVERAGE` (gray, NCM no rules).
- **Specification adopted (Single Portal, brought by the user):** `modalidade` = `IMPORTACAO`|`EXPORTACAO`; `atributosMultivalorados` = `[{atributo, valores[]}]`. Derived rules: wrong spelling of Modality is ERROR; multivalued outside of `atributosMultivalorados` (or the other way around) is ERROR; `valor` instead of `valores` is WARNING. **Check the official documentation once.**
- **Premise still open:** attribute reported but not applicable is `WARNING`, not `ERROR`.
- **`standardize(produto)`:** mechanical and secure corrections (Modality spelling, spaces, NCM with dots, omission of empty options, attribute in the correct column). Returns new product + list of changes; it is idempotent and does not invent values. In the 4 real lines: before 1 WITH_WARNINGS + 3 BLOCKED (Mode); then 4 APPROVED.
- **Limit:** only MAPA and only 3 wine NCMs. Other consenting parties (Anvisa, Inmetro, ANP) do not have a rule; the system should respond "no coverage" instead of guessing.

### 7.2 Module C — cost model

```text
quay_cost(d) = quay_storage(d)
             + max(0, d - demurrage_free_time) * daily_usd * exchange_rate
dry_port_cost(d) = transfer_freight + handling + dry_port_storage(d)
                 + max(0, empty_return_day - detention_free_time)
                   * daily_detention_usd * exchange_rate
break_even_day = first d where quay_cost(d) > dry_port_cost(d)
E[cost] = sum(P(D = d) * cost(d))  # for each option
```

- **Critical premise to be validated with forwarder:** in typical contracts, demurrage counts until the full container leaves the terminal and then begins *detention* until the empty container is returned. Transferring the load **only eliminates** the charge if the empty returns within the free time. Model the two free times as separate parameters.
- Rates per track (progressive storage) → without optimizer; simple scan.
- Customs warehousing: **phase 2**; in MVP, just flag "eligible? evaluate".

### 7.3 Module B — parameters with origin

Each parameter (P(channel), average/dwell time deviation per channel, adjustment per consenter, adjustment per OEA) carries `source: agent | assumption | simulated`. The report displays the source. If U1 does not bring channel/dates, B uses **priors declared as premise**, without promising "trained model".

### 7.4 Module E — report

Deterministic template in Portuguese with conditionals (e.g.: "Recommendation: transfer to the dry port. Estimated savings: R$X per container. P(free time overflow at the dock): Y%"). U4 (agent writing) is an optional enhancement, and text numbers are checked against the engine by regex before displaying.

---

## 8. Demo data and scenarios

### 8.1 Golden rule of mocks

- **Simulated:** load, tariffs, free time, exchange rate, priors without real source. Always labeled on the dashboard ("simulated data").
- **Real:** queries to the agent about real NCM/port; the 4 wines in the spreadsheet as a clean baseline.
- Questions to the agent **never** contain the word "simulated".

### 8.2 Scenarios (`scenarios/*.json`, with expected result calculated by hand)

| # | Scenario | What does it demonstrate |
|---|---|---|
| S1 | Quay wins, green channel | "Pick up at the quay" recommendation |
| S2 | Dry Port expires, high risk of retention | Free time overflow avoided |
| S3 | Close to break-even | Sensitivity, shows P90 |
| S4 | Short free time + high exchange rate | Dollar risk |
| S5 | Registration with an error injected into a real Casal Branco line | Alert **before** boarding (absent mandatory, code not on the list, invalid GTIN, text above maximum) |
| S6 | NCM without rules | "No coverage" (gray), without guessing |

### 8.3 Parameter files

| Archive | Content |
|---|---|
| `data/tariffs.yaml` | Free time demurrage/detention, daily rates in USD, storage lanes (quay and retro), transfer freight, handling, exchange rate; `source` per item |
| `data/risk_priors.yaml` | P(channel) per group, dwell time distribution per channel, adjustments per consenting party and OEA; `source` per item |
| `catalog_rules.json` | Generated by `build_rules.py` from the DUIMP spreadsheet |

---

## 9. Repository Structure and Status

```
datawave/
├─ build_rules.py            [DONE]  DUIMP spreadsheet → catalog_rules.json
├─ catalog_rules.json        [DONE]  3 NCMs -> one 117-attribute schema
├─ catalog_audit.py          [DONE]  module A (validator + standardize)
├─ tests/
│  ├─ test_catalog_audit.py  [DONE]  31 passing tests
│  └─ fixtures/casal_branco.json [DONE]  4 actual products
├─ schemas.py                         Pydantic: Operacao, NCMMarket, AttributeSuggestion, Resultado...
├─ agent_client.py                    AgentClient + LogcomexMCPAgent + FakeAgent
├─ engine/
│  ├─ risk.py                         module B
│  ├─ cost.py                         modules C e D
│  └─ report.py                       module E (template + number checks)
├─ pipeline.py                        ordem dos passos + log por passo
├─ data/ (tariffs.yaml, risk_priors.yaml)
├─ scenarios/ (S1..S6.json + esperados)
├─ fixtures/agent/                    recorded agent responses (replay)
├─ logs/                              JSONL: input/output of each step, com trace id
└─ app.py                             painel (UI)
```

---

## 10. Tests and acceptance criteria

- **Engine:** each scenario S1–S6 reproduces the expected result (calculated by hand in a spreadsheet). Break-even matches manual calculation in at least 3 cases.
- **Catalog validator:** current green suite (31 tests); When adding NCMs, add cases.
- **MCP Connection:** OAuth login done once; the harness calls `list_agents` and `chat_with_agent` without browser interaction; token renewal tested.
- **Agent:** for U1–U4, output passes the Pydantic schema in ≥ 90% of test calls (with up to 2 retries); refusal (`trust.logcomex.ai`) handled without breaking the flow.
- **Report:** 100% of the values ​​mentioned in the text match those of the engine (automatic check).
- **Offline demo:** with `FakeAgent`, the complete flow runs without a network.

---

## 11. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| OAuth login/token expiration on demo day | Medium | Previous login with `offline_access`, tokens on file, renewal tested; `FakeAgent` as plan B |
| Consumption of account credits in the hackathon | Low/Medium | Confirm limit; use fixtures in rehearsals |
| Guardrail refuses U1/U3/U4 | Medium | Reformulate prompts anchored in real data; U4 has template fallback |
| JSON output via text only | Medium | JSON contract skill + Pydantic validation + retry |
| Agent does not bring channel/dates | Medium | Priors declared as premise, with `source` visible |
| Wrong demurrage × detention premise | High | Validate with dispatcher; separate parameters |
| Agent memory pollutes with simulated data | Bass | Check/clean before rehearsals |
| Inbox mission answers emails alone | High | Deactivate mission and inbox |
| Catalog scope limited to 3 wine NCMs | Medium | Make it explicit; "no coverage" for the remainder |
| Mock confused with real data | High (credibility) | "Dummy data" label on dashboard and report |

---

## 12. Pending issues and open questions

| # | Question | Who responds | Impact |
|---|---|---|---|
| P1 | ~~How does MCP authenticate?~~ **Solved:** OAuth 2.1 with browser, dynamic registration and refresh token (6.1). It remains to be implemented and tested | — | — |
| P2 | Does the **Integrations** tab support calling an external endpoint (or MCP)? If so, the agent could call the hosted engine | Platform / organizers | Enables more "native" use of the agent (optional) |
| P3 | Both types are possible. **New question:** what can a capability skill call (HTTP endpoint, OpenAPI, MCP, code)? | Platform | Defines whether the engine can be exposed to the agent (4.6) |
| P4 | Does the agent data include parameterization channel and dates (docking, registration, clearance)? | U1 retest (values, not structure) | Defines whether B is real statistics or prior |
| P5 | Will the demo only cover the 3 wine NCMs or will you receive more NCMs? | Team | Scope of module A |
| P6 | Does the agent accept writing based on system numbers (U4) with real framing? | Retest on `chat_with_agent` and `chat_free` | Where report text is generated |
| P7 | ~~Multivalued format~~ **Solved:** `[{atributo, valores[]}]` (check the official documentation) | — | — |
| P8 | ~~Modality Spelling~~ **Solved:** `IMPORTACAO`/`EXPORTACAO`, without accent | — | — |
| P9 | Interface (Streamlit or other) and demo delivery format | Team | Module E |

---

## 13. Build order

**Phase 0 — Agent preparation (on the platform)**
- [ ] Rewrite Instructions (section 5.1)
- [ ] Adjust permissions, turn off inbox/inbox mission/WhatsApp (5.2–5.4)
- [ ] Create the 4 mandatory context skills (4.1)
- [ ] Find out what an ability skill can call (P3) and, if possible, create `audit_catalog` (4.6)
- [ ] Evaluate disabling out-of-scope skills (4.5)

**Phase 1 — Without relying on MCP**
- [x] Module A: rules + validator + `standardize()` + tests (31)
- [ ] `schemas.py`, `AgentClient` + `FakeAgent`
- [ ] Engine C/D with `tariffs.yaml` and S1–S4 scenarios
- [ ] Scenarios S5 (injected errors) and S6 (no coverage)

**Phase 2 — Probing in Antigravity (record fixtures)**
- [ ] U1 retest (real values, without trigger words); note if there is a channel/dates
- [ ] U2 test with example BL/invoice/packing list
- [ ] U3 test (attribute suggestion restricted to list)
- [ ] U4 Test on `chat_with_agent` and `chat_free`
- [ ] Save responses to `fixtures/agent/`

**Phase 3 — Integration**
- [ ] Implement `LogcomexMCPAgent`: OAuth (single sign-on + refresh, tokens on file) + submit + polling + cancel
- [ ] Module B with priors (coming from U1 or premises with source)
- [ ] Complete pipeline with logs per step

**Phase 4 — Presentation**
- [ ] Tiled panel with traffic light and "simulated data"
- [ ] Executive report (template + number checking)
- [ ] Online and offline demo rehearsal (`FakeAgent`)

---

## 14. Demo script (5–6 min)

1. **Problem:** wrong registration generates demands; requirement exceeds free time; overflow costs in dollars.
2. **Module A (real data):** Casal Branco product approved; then the same line with injected error → red traffic light with the exact cause, **before boarding**.
3. **Documents (agent):** BL + invoice + packing list → operation extracted and divergences.
4. **Market (agent):** real data from the NCM in Santos fueling the risk.
5. **Decision (engine):** quay × dry port side by side, break-even, P(overflow) and economy per container.
6. **Report:** executive summary for the dispatcher; note of transparency about what is simulated.

---

## Appendix — Known assumptions and limits

- Catalog rules come exclusively from the `DUIMP_Casal_Branco_1808.xlsm` spreadsheet (3 wine NCMs, MAPA attributes). The system does not check whether the **NCM is correct** for the product, only whether the attributes required for that NCM are coherent.
- There is no access to the Single Portal in MVP (requires digital certificate).
- No report number is generated by the agent; if the agent writes text, the values ​​are checked against the engine.
