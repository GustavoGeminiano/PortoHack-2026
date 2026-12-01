# Implementation Plan — Agent-Authored Timeline and Chat with Global Context on DataWave

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the Logcomex Agent Agent-Authored Timeline and Screen 4 Chat with Global Context in DataWave.

**Architecture:** Enhance the agent prompt and client for dynamic 5-field timeline generation and integrate session state from pipelines and spreadsheets into Screen 4 chat context.

**Tech Stack:** Python, FastAPI / HTTP Server, Pydantic, pytest.

## Global Constraints
- Absolute prohibition of emojis in code, texts, logs and messages.
- `LogcomexMCPAgent` timeout kept strictly at 300 seconds.
- 100% pass rate on the pytest test suite.

---

### Task 1: Agent-Authored Timeline in the Reporting Engine

**Files:**
- Modify: `datawave/engine/report.py`

- [ ] **Step 1: Implement the agent-authored detailed prompt in `generate_timeline_via_logcomex_agent`**
- [ ] **Step 2: Ensure that all 5 fields (`day_range`, `phase`, `quay_status`, `dry_port_status`, `details`) are generated without fixed templates**

---

### Task 2: Support Any NCM and Context in FakeAgent

**Files:**
- Modify: `datawave/agent_client.py`

- [ ] **Step 1: Add dynamic support in `FakeAgent` for generic NCMs with the full 5 fields**
- [ ] **Step 2: Implement accurate extraction and responses based on block `DATAWAVE SESSION OPERATIONAL CONTEXT`**

---

### Task 3: Global Application Context on Server and Screen 4 Chat

**Files:**
- Modify: `datawave/main.py`

- [ ] **Step 1: Implement `last_pipeline_result` and its continuous update**
- [ ] **Step 2: Implement `build_operational_context_block`**
- [ ] **Step 3: Update endpoint `/api/agent/chat` and function `reply_agent_chat` to attach operational context to the prompt**

---

### Task 4: Unit and Integration Testing

**Files:**
- Modify: `datawave/tests/test_report_pipeline.py`
- Modify: `datawave/tests/test_api.py`

- [ ] **Step 1: Add agent-authored timeline tests for multiple NCMs and generics**
- [ ] **Step 2: Add chat tests with global context and queries about route, divergences and costs**
- [ ] **Step 3: Run the full test suite and validate 100% success**
