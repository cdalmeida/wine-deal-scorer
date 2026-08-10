# No-Code Last Bottle Wine Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create a Luna-powered hourly Last Bottle email monitor that researches and scores every offer, appends every result to a native Google Sheet, and notifies the user about every new offer.

**Architecture:** A Codex heartbeat automation reads new Last Bottle messages from Gmail, deduplicates by immutable Gmail message ID, gathers independent web evidence, and applies a versioned scoring contract. It writes the offer and processing state to one native Google Sheet before posting a compact notification. Mystery offers use a separate high-effort Luna subagent while ordinary runs use Luna at medium effort.

**Tech Stack:** Codex heartbeat automations, GPT-5.6 Luna, Gmail connector, Google Drive/Sheets connector, web search, YAML, pytest, `@oai/artifact-tool`, native Google Sheets conversion.

## Global Constraints

- Run the recurring workflow with `gpt-5.6-luna` at medium reasoning effort.
- Run mystery-wine inference with a separate `gpt-5.6-luna` subagent at high reasoning effort.
- Execute Tasks 1–3 and Task 7 with Luna at low effort; execute Tasks 4–6 with Luna
  at medium effort; use Luna high only for mystery inference or a failed-review fix
  that demonstrably needs deeper reasoning.
- Use Luna for implementation reviewers as well as implementers.
- Do not silently substitute Sol, Terra, or another model.
- Read only official Last Bottle offer emails; do not scrape or monitor the Last Bottle website.
- Notify the user about every new processed offer, including `PASS` and `INCOMPLETE` results.
- Append every new offer to the Google Sheet and deduplicate by Gmail message ID.
- Record Last Bottle's claimed retail and best-web prices, but never treat them as independent market evidence.
- Keep purchasing manual; never add to cart, sign in to Last Bottle, or place an order.
- Keep the user's untracked `/Users/carlosdalmeida/wine-deal-scorer/config.yaml` unchanged and uncommitted.
- Use scorecard version `1.0.0` for every first-version ledger row.
- Preserve source URLs for every price, quality, and mystery-identity claim.

## File Map

- Create `automation/last_bottle_agent_contract.yaml`: versioned models, score formula, gates, schemas, and retry states.
- Create `automation/last_bottle_heartbeat_prompt.md`: exact self-contained heartbeat/manual-run prompt.
- Create `automation/runtime_config.yaml`: non-secret Gmail query, Sheet identifiers, tab names, and automation ID.
- Create `automation/build_offer_ledger.mjs`: reproducible workbook builder used only to create the native Sheet.
- Create `automation/fixtures/{normal_offer,mystery_offer,ambiguous_mystery_offer}.yaml`: behavior fixtures.
- Create `tests/test_automation_contract.py`: contract, arithmetic, gate, and prompt-invariant tests.
- Create `docs/runbooks/last-bottle-agent.md`: operating and recovery instructions.
- Modify `.gitignore`: ignore generated `outputs/` artifacts.
- Create externally: native Google Sheet `Last Bottle Offer Ledger` with `Offers`, `Processed IDs`, and `Scorecard` tabs.
- Create externally: active heartbeat `Last Bottle Offer Monitor` attached to this task.

---

### Task 1: Versioned Automation And Scoring Contract

**Files:**
- Create: `automation/last_bottle_agent_contract.yaml`
- Create: `automation/fixtures/normal_offer.yaml`
- Create: `automation/fixtures/mystery_offer.yaml`
- Create: `automation/fixtures/ambiguous_mystery_offer.yaml`
- Create: `tests/test_automation_contract.py`

**Interfaces:**
- Consumes: approved design `docs/superpowers/specs/2026-08-10-no-code-wine-agent-design.md`.
- Produces: `load_contract(path: Path) -> dict`, `calculate_final_score(raw_score: float, confidence: float, risk_penalty: float) -> int`, and YAML keys used by the prompt and Scorecard tab.

- [ ] **Step 1: Write the failing contract tests**

Create `tests/test_automation_contract.py`:

```python
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1]
CONTRACT_PATH = ROOT / "automation" / "last_bottle_agent_contract.yaml"


def load_contract(path: Path = CONTRACT_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def calculate_final_score(raw_score: float, confidence: float, risk_penalty: float) -> int:
    value = 50 + confidence * (raw_score - 50) - risk_penalty
    return round(max(0, min(100, value)))


def test_contract_routes_all_work_to_luna():
    contract = load_contract()
    assert contract["model_routing"]["main"] == {
        "model": "gpt-5.6-luna", "reasoning_effort": "medium"
    }
    assert contract["model_routing"]["mystery"] == {
        "model": "gpt-5.6-luna", "reasoning_effort": "high"
    }
    assert contract["model_routing"]["allow_substitution"] is False


def test_score_weights_sum_to_one():
    assert sum(load_contract()["score"]["weights"].values()) == 1.0


def test_approved_example_rounds_to_buy():
    raw = 0.45 * 92 + 0.40 * 82 + 0.15 * 80
    assert calculate_final_score(raw, confidence=0.90, risk_penalty=0) == 83


def test_buy_gate_requires_value_quality_and_confidence():
    assert load_contract()["recommendations"]["buy_gates"] == {
        "verified_value_min": 70,
        "wine_quality_min": 60,
        "confidence_min": 0.70,
    }


def test_every_terminal_offer_status_is_notifiable():
    assert load_contract()["notifications"]["offer_statuses"] == [
        "EXCEPTIONAL BUY", "BUY", "CONSIDER", "PASS", "INCOMPLETE"
    ]
```

- [ ] **Step 2: Run the tests and verify the missing contract fails**

Run `.venv/bin/python -m pytest tests/test_automation_contract.py -q`.

Expected: `FileNotFoundError` for `automation/last_bottle_agent_contract.yaml`.

- [ ] **Step 3: Create the exact contract**

Create `automation/last_bottle_agent_contract.yaml`:

```yaml
version: 1.0.0
model_routing:
  main: {model: gpt-5.6-luna, reasoning_effort: medium}
  mystery: {model: gpt-5.6-luna, reasoning_effort: high}
  allow_substitution: false
score:
  weights: {verified_value: 0.45, wine_quality: 0.40, purchase_economics: 0.15}
  formula: "50 + confidence * (raw_score - 50) - risk_penalty"
  clamp: [0, 100]
  display_rounding: nearest_integer
  maximum_risk_penalty: 10
recommendations:
  bands:
    exceptional_buy: [90, 100]
    buy: [80, 89]
    consider: [65, 79]
    pass: [0, 64]
  buy_gates: {verified_value_min: 70, wine_quality_min: 60, confidence_min: 0.70}
confidence:
  high: [0.90, 1.00]
  medium: [0.70, 0.89]
  limited: [0.50, 0.69]
  speculative: [0.00, 0.49]
notifications:
  offer_statuses: ["EXCEPTIONAL BUY", "BUY", "CONSIDER", "PASS", "INCOMPLETE"]
  notify_when_no_new_messages: false
processing_states: [research_pending, ledger_pending, notification_pending, complete]
mystery_identity_states: [likely, possible, unidentified, conflicted]
```

- [ ] **Step 4: Create the behavior fixtures**

`normal_offer.yaml` contains value `92`, quality `82`, economics `80`, confidence `0.90`, penalty `0`, final `83`, and expected `BUY`. `mystery_offer.yaml` contains disclosure score `69`, scenario score `86`, two independent `example.com` evidence URLs including one marked primary, no contradictions, and label `SPECULATIVE UPSIDE`. `ambiguous_mystery_offer.yaml` contains two candidates within ten points and expects `unidentified` with no scenario recommendation.

- [ ] **Step 5: Run the contract tests and commit**

Run `.venv/bin/python -m pytest tests/test_automation_contract.py -q`; expect all pass.

```bash
git add automation/last_bottle_agent_contract.yaml automation/fixtures tests/test_automation_contract.py
git commit -m "feat: define wine agent scoring contract"
```

---

### Task 2: Reproducible Offer Ledger Workbook

**Files:**
- Create: `automation/build_offer_ledger.mjs`
- Modify: `.gitignore`
- Generate, do not commit: `outputs/019fe997-d210-7f92-889e-7816597715cf/last-bottle-offer-ledger.xlsx`

**Interfaces:**
- Consumes: `automation/last_bottle_agent_contract.yaml`.
- Produces: `buildWorkbook(contract: object) -> Workbook` and a verified workbook with exact tabs `Offers`, `Processed IDs`, and `Scorecard`.

- [ ] **Step 1: Load the bundled spreadsheet runtime**

Call `codex_app__load_workspace_dependencies`. Use only its Node executable and `node_modules` path. Create the required task-specific `node_modules` symlink without modifying the bundled directory.

- [ ] **Step 2: Write the builder with exact ledger columns**

Create `automation/build_offer_ledger.mjs` with `@oai/artifact-tool`. Use these exact headers:

```javascript
const offerHeaders = [
  "Received At", "Processed At", "Gmail Message ID", "Gmail Thread ID",
  "Subject", "Offer URL", "Producer Disclosed", "Wine Disclosed", "Vintage",
  "Region", "Appellation", "Variety / Blend", "Format", "Bottle Count",
  "Offer Price", "Claimed Retail", "Claimed Best Web", "Shipping Terms",
  "Landed Unit Price", "Total Commitment", "Median Comparable",
  "Lowest In-Stock Comparable", "Comparable Count", "Market Evidence URLs",
  "Critic Consensus", "Producer Evidence", "Vintage Evidence", "Maturity Notes",
  "Quality Evidence URLs", "Value Score", "Quality Score", "Economics Score",
  "Raw Score", "Confidence", "Confidence Band", "Risk Penalty", "Final Score",
  "Recommendation", "Recommendation Explanation", "Mystery Status",
  "Mystery Top Candidate", "Mystery Candidate Confidence", "Mystery Scenario Score",
  "Mystery Evidence URLs", "Notification At", "Processing Status", "Research Notes",
  "Scorecard Version",
];

const processedHeaders = [
  "Gmail Message ID", "First Processed At", "Offers Row",
  "Processing Status", "Notification Status", "Last Updated At",
];
```

Create all sheets before cross-sheet work. Write Scorecard key/value rows from the YAML contract, freeze first rows, and apply the native Google Sheets default: white grid, black body text, light-gray bold headers, subtle borders, typed dates/currency/scores, and bounded readable widths. Do not preformat unused rows.

- [ ] **Step 3: Add verification and export**

Inspect `Offers!A1:AV1`, `'Processed IDs'!A1:F1`, and the populated Scorecard range; scan formula errors; render every populated tab; and export only:

`/Users/carlosdalmeida/wine-deal-scorer/outputs/019fe997-d210-7f92-889e-7816597715cf/last-bottle-offer-ledger.xlsx`.

Add `outputs/` to `.gitignore`.

- [ ] **Step 4: Run, render, and inspect**

Run the builder with the loader-provided Node runtime. Inspect each PNG with `view_image`. Patch and rerun the single builder until headers are unclipped, formats are consistent, and there is no blank default sheet or formula error.

- [ ] **Step 5: Commit the builder**

```bash
git add .gitignore automation/build_offer_ledger.mjs
git commit -m "feat: build offer ledger workbook"
```

---

### Task 3: Import And Ground The Native Google Sheet

**Files:**
- Create: `automation/runtime_config.yaml`

**Interfaces:**
- Consumes: verified absolute `.xlsx` path from Task 2.
- Produces: actual `spreadsheet_id`, `spreadsheet_url`, and `sheet_id` values for all tabs.

- [ ] **Step 1: Import through native conversion**

Call `google_drive_import_spreadsheet` with the verified absolute path, title `Last Bottle Offer Ledger`, and `upload_mode: native_google_sheets`.

Expected: native conversion and returned spreadsheet ID or URL.

- [ ] **Step 2: Ground metadata and values**

Call `google_drive_get_spreadsheet_metadata`; record exact visible names, `sheetId` values, grid dimensions, and frozen rows. Read bounded ranges `Offers!A1:AV1`, `'Processed IDs'!A1:F1`, and populated `Scorecard` cells with `formattedValue,userEnteredValue,userEnteredFormat`. Confirm exact header order and no extra default tab.

- [ ] **Step 3: Verify native visual quality**

Use authenticated computer use when available. Otherwise export to `.xlsx`, render through `@oai/artifact-tool`, and inspect. Repair only proven clipping or format defects with a focused `batch_update_spreadsheet` call.

- [ ] **Step 4: Write actual non-secret runtime configuration**

Create `automation/runtime_config.yaml` with the initial Gmail query `from:(lastbottlewines.com OR lastbottle.com) newer_than:7d -in:spam -in:trash`, actual returned spreadsheet ID/URL, exact tab names and sheet IDs, `scorecard_version: 1.0.0`, and `automation_id: null`. Never guess IDs.

- [ ] **Step 5: Commit the grounded configuration**

```bash
git add automation/runtime_config.yaml
git commit -m "chore: record wine agent sheet configuration"
```

---

### Task 4: Self-Contained Heartbeat Prompt And Gmail Calibration

**Files:**
- Create: `automation/last_bottle_heartbeat_prompt.md`
- Modify: `automation/runtime_config.yaml`
- Modify: `tests/test_automation_contract.py`

**Interfaces:**
- Consumes: contract YAML, actual Sheet URL/IDs, and initial Gmail query.
- Produces: exact automation prompt and a calibrated candidate set of genuine Last Bottle message IDs.

- [ ] **Step 1: Calibrate Gmail without modifying mail**

Call `gmail_search_emails` with the configured query and `max_results: 10`. Shortlist genuine Last Bottle offers, then call `gmail_batch_read_email` for those IDs. Do not label, archive, forward, or otherwise modify messages.

If the initial query finds nothing, broaden only its sender portion while retaining `newer_than:7d -in:spam -in:trash`, inspect the exact sender of a genuine offer, and write the narrowest successful query to `runtime_config.yaml`.

- [ ] **Step 2: Write failing prompt-invariant tests**

Add tests requiring the prompt to contain the actual spreadsheet ID, calibrated Gmail query, `gpt-5.6-luna`, all terminal recommendations, the approved score formula, `Scorecard Version`, the no-scraping rule, the manual-purchase rule, and instructions to notify only after durable ledger registration.

Run `.venv/bin/python -m pytest tests/test_automation_contract.py -q`.

Expected: failure because `automation/last_bottle_heartbeat_prompt.md` is absent.

- [ ] **Step 3: Create the exact heartbeat prompt**

Write a self-contained prompt in this order:

1. role and Luna model constraints;
2. actual Gmail query and Sheet URL;
3. processed-ID dedupe and pending-state recovery;
4. disclosed-fact extraction schema;
5. independent market and quality research rules;
6. Luna-high mystery contract and abstention rules;
7. score formula, confidence adjustment, penalties, bands, and BUY gates;
8. exact `Offers` and `Processed IDs` column mappings;
9. bounded Sheets read and atomic write procedure;
10. notification format for every terminal offer status;
11. no-new-message behavior and failures;
12. bans on Last Bottle site scraping, model substitution, and purchasing.

For dedupe, search only `'Processed IDs'!A1:F5000` (30,000 cells). For a new message, find the next empty rows from bounded ID-column reads, then write the complete `Offers` and `Processed IDs` rows in one `batch_update_spreadsheet` call. Store an `Offers!` reference built from the calculated 1-based Offers row number in the ID row, and extend the basic filter through column `AV` at the calculated last used row.

Require workers to treat search results as leads, open supporting pages, prefer primary and reputable independent sources, preserve URLs, and exclude Last Bottle's claimed prices from independent comps.

- [ ] **Step 4: Run full tests and commit**

Run `.venv/bin/python -m pytest -q`; expect the full existing suite plus contract tests to pass.

```bash
git add automation/last_bottle_heartbeat_prompt.md automation/runtime_config.yaml tests/test_automation_contract.py
git commit -m "feat: define Luna heartbeat workflow"
```

---

### Task 5: Manual End-To-End Proof

**Files:**
- Modify externally: native Google Sheet `Last Bottle Offer Ledger`.

**Interfaces:**
- Consumes: one real Gmail message ID, final prompt, contract `1.0.0`, and grounded Sheet metadata.
- Produces: one verified offer row, one processed-ID row, one notification, and a duplicate no-op.

- [ ] **Step 1: Run the prompt through Luna medium**

Use the newest genuine offer from Task 4. Execute the exact prompt with `gpt-5.6-luna` at medium reasoning. If it is a mystery offer, send only its normalized clue package to a `gpt-5.6-luna` high-effort subagent and preserve the candidate report separately.

- [ ] **Step 2: Verify disclosed facts and evidence**

Compare the row with the source email. Require correct Gmail IDs, disclosed wine/vintage/format, offer price, shipping terms, at least two independent price sources when available, at least one independent quality source when available, and explicit missing-evidence notes. Confirm claimed prices appear only in disclosed columns.

- [ ] **Step 3: Verify arithmetic and gates**

Recalculate exactly:

```text
raw = 0.45 * value + 0.40 * quality + 0.15 * economics
final = round(clamp(50 + confidence * (raw - 50) - penalty, 0, 100))
```

Confirm the band and all BUY gates. Every penalty needs an explanation and total penalties cannot exceed ten.

- [ ] **Step 4: Verify both Sheet rows**

Read the exact `Offers` and `Processed IDs` rows with `get_spreadsheet_cells`. Confirm typed timestamps, numeric currency/scores, source URLs, processing `complete`, notification status, Scorecard `1.0.0`, and matching Gmail IDs.

- [ ] **Step 5: Verify notification and duplicate behavior**

Confirm one compact notification was posted even if the result is `PASS`. It must show final score, subscores, confidence, key reasoning, comparable summary, evidence links, and Sheet link. Re-run the same Gmail message; expect no second row and no second notification.

- [ ] **Step 6: Exercise fixture-only failure paths**

Run the prompt against the three fixtures without external writes. Confirm normal scores `83/100 BUY`, strong mystery stays disclosure-first with `SPECULATIVE UPSIDE`, and ambiguous mystery abstains. Simulate a Sheet-unavailable result and confirm failure occurs before an untraceable offer notification.

---

### Task 6: Create And Activate The Luna Heartbeat

**Files:**
- Modify: `automation/runtime_config.yaml`
- Create: `docs/runbooks/last-bottle-agent.md`

**Interfaces:**
- Consumes: proven prompt, current task ID, and proof results.
- Produces: active heartbeat automation ID and operator runbook.

- [ ] **Step 1: Check for an existing wine automation**

Inspect `/Users/carlosdalmeida/.codex/automations/*/automation.toml` for wine or Last Bottle prompts. Update a match instead of creating a duplicate.

- [ ] **Step 2: Create or update the heartbeat**

Use `codex_app__automation_update` with:

- name `Last Bottle Offer Monitor`;
- heartbeat attached to task `019fe997-d210-7f92-889e-7816597715cf`;
- hourly schedule at five minutes past the hour in `America/New_York`;
- model `gpt-5.6-luna`;
- reasoning effort `medium`;
- exact final prompt content;
- active status;
- default/unmuted notifications.

Do not display or hand-author a raw recurrence rule in user-facing output.

- [ ] **Step 3: View and verify the saved automation**

View the returned automation ID. Confirm name, target task, Luna model, medium effort, active status, schedule semantics, notification policy, and prompt content.

- [ ] **Step 4: Record the actual automation ID**

Replace `automation_id: null` in `runtime_config.yaml` with the returned ID.

- [ ] **Step 5: Write the runbook**

Create `docs/runbooks/last-bottle-agent.md` documenting the Sheet link and tabs; manual “check the latest Last Bottle offer now” command; pause/resume/mute/inspect operations; connector recovery; `INCOMPLETE` and mystery meanings; hourly latency; excluded scraping/purchasing; and future Gmail-push and Marathon screenshot paths.

- [ ] **Step 6: Commit configuration and runbook**

```bash
git add automation/runtime_config.yaml docs/runbooks/last-bottle-agent.md
git commit -m "docs: add wine agent operations runbook"
```

---

### Task 7: Final Verification And Handoff

**Files:**
- Verify only: all repository and external resources above.

**Interfaces:**
- Consumes: complete changes, native Sheet, and active automation.
- Produces: evidence-backed completion report and Sheet link.

- [ ] **Step 1: Run repository verification**

```bash
.venv/bin/python -m pytest -q
git diff --check 197c82b..HEAD
git status --short
```

Expected: all tests pass, no whitespace errors, and only the user's pre-existing untracked `config.yaml` remains.

- [ ] **Step 2: Re-verify the native Sheet**

Read metadata and populated ranges. Confirm all tabs, the real offer row, matching processed-ID row, Scorecard `1.0.0`, frozen headers, readable formatting, and no duplicate Gmail ID.

- [ ] **Step 3: Re-verify the heartbeat**

View the automation and confirm active Luna medium execution, current-task target, final prompt, unmuted notifications, and intended hourly local schedule.

- [ ] **Step 4: Confirm user-owned files remain untouched**

Verify `config.yaml` is still untracked and unchanged.

- [ ] **Step 5: Deliver the result**

Provide the native Sheet link, automation name/cadence, manual and duplicate proof results, test count, and runbook link. State that ordinary runs use Luna medium and mystery inference uses Luna high.
