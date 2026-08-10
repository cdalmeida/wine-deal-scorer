# No-Code Last Bottle Wine Agent Design

## Objective

Create the easiest practical Last Bottle recommendation workflow using an hourly
Codex heartbeat automation running GPT-5.6 Luna, Gmail, web research, and Google
Sheets. Every Last Bottle offer email will be evaluated for objective value and wine
quality, written to an append-only offer ledger, and reported to the user with a
concise recommendation.

The first version prioritizes low setup and auditability over near-real-time
execution. It does not scrape Last Bottle's website, place orders, or make claims
that a mystery wine has been definitively identified.

## Decisions

- Intake source: official Last Bottle offer emails in the user's connected Gmail.
- Execution: one hourly Codex heartbeat automation attached to the wine-agent task,
  plus a manual "check now" path in the same task.
- Execution model: `gpt-5.6-luna` at medium reasoning effort for routine intake,
  research, scoring, ledger updates, and notifications.
- Notification policy: notify the user about every newly processed offer, including
  `PASS` and incomplete results.
- Ledger: append every newly processed offer to a native Google Sheet.
- Dedupe key: Gmail message ID, with a content fingerprint as a diagnostic fallback.
- Recommendation basis: objective market value and wine quality, not personal taste.
- Research: independent web evidence; Last Bottle's claimed retail and "best web"
  prices are recorded but are not independent evidence.
- Mystery wines: a separate GPT-5.6 Luna research subagent produces
  evidence-bounded candidate identities and confidence levels.
- Purchase authority: recommendation only. The workflow never purchases wine.
- Website access: no automated Last Bottle website scanning or scraping.
- Future fast mode: Gmail push notifications and a small cloud worker, designed as
  a separate later milestone.

## Approaches Considered

### 1. Hourly connected-app monitoring

Use one Codex heartbeat automation that reads Gmail, performs web research, appends
to Google Sheets, and posts a notification. This is the selected first version
because it is the smallest no-code workflow. Its limitation is best-effort hourly
latency rather than event-triggered execution.

### 2. Extend the existing Python application

Reuse the repository's Gmail OAuth, SQLite database, and notification modules, then
add scoring and research. This could poll every few minutes but would require local
scheduling, dependency and credential maintenance, and code changes. The existing
Last Bottle page parser would be disabled because it is brittle and automated site
access is inconsistent with the site's current terms.

### 3. Gmail push plus cloud worker

Use Gmail API `watch`, Google Cloud Pub/Sub, and a small receiver to trigger the
evaluation pipeline within minutes. This is the intended future sale-day path but
is not part of the no-code first version.

## Architecture

The first version has six bounded components:

1. **Heartbeat monitor**: runs hourly in this task and orchestrates one complete
   check. The same workflow is launched manually when the user asks to check
   immediately.
2. **Gmail intake**: finds new Last Bottle messages, reads their contents, and
   returns normalized offer facts plus Gmail identifiers.
3. **Evidence researcher**: searches for independent price and quality evidence and
   retains the supporting URLs.
4. **Mystery identifier**: runs only for mystery offers and returns ranked candidate
   identities without modifying canonical disclosed facts.
5. **Scorer**: deterministically calculates subscores, confidence, penalties, final
   score, and recommendation from the evidence record.
6. **Ledger and notifier**: appends one row per offer to Google Sheets and posts a
   notification for every processed offer.

Each component communicates through a structured offer record. The scorer must not
re-read marketing prose or invent missing evidence; it uses only normalized facts
and cited research results.

## Model And Effort Routing

Use `gpt-5.6-luna` for the complete workflow to control recurring execution cost.
The hourly heartbeat and manual check path use medium reasoning effort because a
normal run combines structured extraction, multi-source web research, arithmetic,
and evidence reconciliation.

Mystery-wine inference uses a separate `gpt-5.6-luna` subagent at high reasoning
effort because clue matching and contradiction analysis are materially harder than
routine offers. Straightforward retries and dedupe operations remain part of the
medium-effort main run rather than launching additional agents.

Do not silently substitute Sol, Terra, or another model. If Luna is unavailable,
retain or create the appropriate pending state and surface the failed run. A model
change requires explicit user approval.

## End-to-End Data Flow

For each scheduled or manual run:

1. Search Gmail for recent messages from the calibrated Last Bottle sender or
   domain, excluding spam and trash.
2. Read each matching message and capture its immutable Gmail message ID, thread ID,
   received timestamp, subject, body, and source links.
3. Query the current ledger's processed-ID index for the exact Gmail message ID and
   its processing status.
4. Skip messages whose status is `complete`. Resume only the missing stages for a
   message marked `research_pending`, `ledger_pending`, or `notification_pending`;
   do not append a second row or repeat a successful notification.
5. Parse the offer into disclosed facts: wine name, producer, vintage, region,
   appellation, variety or blend, bottle format, bottle count, offer price, claimed
   retail price, claimed best-web price, shipping terms, critic claims, and raw
   clue text.
6. Determine whether the offer is a normal identified wine or a mystery wine.
7. Research independent market prices and quality evidence. Normalize prices to the
   same bottle size and distinguish in-stock, out-of-stock, auction, membership,
   and adjacent-vintage comparisons.
8. For a mystery offer, dispatch the clue record to the GPT-5.6 Luna mystery
   identifier and retain its candidate report separately.
9. Calculate the objective subscores, confidence, risk penalties, final score, and
   recommendation.
10. Append the complete result to the Google Sheet.
11. Post one compact notification, regardless of recommendation.
12. If research or notification fails after the message ID has been durably
   registered, retain the pending status and resume only that stage later. If the
   Sheet is unavailable before the ID can be registered, fail the run without an
   offer notification and retry the whole offer later; this prevents an
   untraceable duplicate notification.

## Canonical Offer Record

The workflow retains the following logical sections:

- `source`: Gmail message ID, thread ID, received time, subject, and message link.
- `disclosed_offer`: facts stated in the email, including claimed prices and scores.
- `market_evidence`: normalized comparable listings with retailer, availability,
  vintage, format, observed price, capture time, and URL.
- `quality_evidence`: critic, producer, vintage, appellation, maturity, and technical
  evidence with source URLs.
- `mystery_research`: identity status, candidates, matched clues, contradictions,
  source quality, and confidence.
- `score`: value, quality, purchase-economics, raw score, confidence, penalties,
  final score, recommendation, and explanation.
- `processing`: processed time, notification status, ledger status, retry state, and
  parse or research notes.

Canonical disclosed fields are never overwritten with inferred mystery-candidate
facts.

## Objective Score

The score answers: "How compelling is this specific offer, at this price, based on
independently verifiable value and wine quality?"

### Raw score

Calculate three `0–100` subscores:

```text
raw_score =
    0.45 * verified_value
  + 0.40 * wine_quality
  + 0.15 * purchase_economics
```

### Verified value

The verified-value subscore uses:

- 60%: discount to the median credible comparable price;
- 25%: discount to the lowest credible in-stock comparable price;
- 15%: price history and how commonly the wine appears at a discount.

Prefer exact wine, vintage, and bottle-size matches. Adjacent vintages are allowed
only as lower-confidence context. Last Bottle's claimed retail or best-web price,
duplicate pages from one retailer, mismatched formats, inaccessible membership
prices, and out-of-stock listings do not count as exact current comparisons.

### Wine quality

The wine-quality subscore uses:

- 45%: independent critic consensus;
- 25%: producer and specific cuvee track record;
- 15%: vintage and appellation reputation;
- 15%: maturity, drinking window, technical details, and age/provenance factors.

A critic score quoted by the seller counts only after verifying the original critic
and applicable vintage. Multiple independent sources outweigh one unusually high
score. Lack of a review is treated as missing evidence rather than proof of poor
quality.

### Purchase economics

The purchase-economics subscore uses:

- 50%: landed per-bottle price after unavoidable shipping or order charges;
- 30%: minimum quantity and total cash commitment;
- 20%: bottle format and other concrete economic risks.

### Confidence adjustment

The final score is pulled toward neutral when evidence is weak:

```text
final_score = clamp(
  50 + confidence * (raw_score - 50) - risk_penalties,
  0,
  100
)
```

Confidence bands are:

- `0.90–1.00 High`: exact identity and vintage, several credible price comparisons,
  and multiple independent quality sources;
- `0.70–0.89 Medium`: exact identity, at least two useful comparisons, and some
  independent quality evidence;
- `0.50–0.69 Limited`: identity known but material pricing or quality evidence is
  thin;
- below `0.50 Speculative`: mystery identity, conflicting evidence, or insufficient
  comparisons.

Risk penalties are capped at ten points and apply only to material risks not already
reflected in the subscores, such as questionable provenance for an older bottle,
hard data contradictions, or a private-label wine with no meaningful external
market. Every penalty must be explained; do not double-count one concern.

### Recommendation bands and gates

- `90–100`: `EXCEPTIONAL BUY`
- `80–89`: `BUY`
- `65–79`: `CONSIDER`
- `0–64`: `PASS`

`BUY` and `EXCEPTIONAL BUY` additionally require verified value of at least `70`,
wine quality of at least `60`, and confidence of at least `0.70`. A result that
clears the numeric band but fails a gate is downgraded to `CONSIDER` with the failed
gate stated explicitly.

## Mystery-Wine Identification

The mystery identifier is a separate subagent using `gpt-5.6-luna` with high
reasoning effort and a strict research timebox. It receives only the normalized clue
package and is not allowed to edit the ledger or canonical offer record. If Luna is
temporarily unavailable, the workflow marks mystery identification as pending
rather than silently substituting another model.

The clue package includes exact title and phrases, vintage, AVA or appellation,
variety or blend, format, ABV, stated prices, scores and critics, production count,
vineyard details, elevation, acreage, winemaker biography facts, and every proper
noun.

The subagent searches rare clue combinations first, then verifies candidates against
primary producer or distributor pages and independent secondary sources. Generic
marketing language and price-only matches carry negligible weight.

It returns:

- `identity_status`: `likely`, `possible`, `unidentified`, or `conflicted`;
- ranked candidates with canonical names and vintages;
- matched hard and distinctive clues;
- contradictions;
- independent source count and source quality;
- candidate confidence and evidence URLs;
- a short display-safe explanation.

A high-confidence likely identity requires all disclosed hard facts to match, at
least two distinctive clue matches, at least two independent sources including one
primary source, and no unresolved contradiction. Tied candidates, one-source
matches, generic marketing matches, or hard contradictions force an abstention or
`possible` result.

Mystery offers receive two distinct outputs:

1. a canonical disclosure-only score; and
2. an optional identity-informed scenario score.

The scenario never changes the canonical score. A scenario that would reverse the
recommendation is labeled `SPECULATIVE UPSIDE`, not an unconditional buy.

## Google Sheet Ledger

Create one native Google Sheet named `Last Bottle Offer Ledger`. Use an append-only
`Offers` tab and a compact `Processed IDs` tab for bounded dedupe lookups. A later
`Score Calibration` tab may hold versioned scoring constants, but the first version
can keep the approved rubric in the scheduled-task instructions.

The `Offers` tab contains:

- received and processed timestamps;
- Gmail message ID and thread ID;
- email subject and offer URL;
- disclosed producer, wine, vintage, region, appellation, variety, format, and count;
- offer price, claimed retail, claimed best-web, shipping terms, normalized landed
  price, and total commitment;
- median comparable price, lowest in-stock comparable, comparable count, and compact
  evidence links;
- critic consensus, producer evidence, vintage evidence, maturity notes, and compact
  evidence links;
- verified-value, wine-quality, purchase-economics, raw, confidence, penalties, and
  final scores;
- recommendation and explanation;
- mystery status, top candidate, candidate confidence, scenario score, and candidate
  evidence links;
- notification timestamp, processing status, and parse or research notes.

The `Processed IDs` tab contains Gmail message ID, first processed time, ledger row
reference, notification status, and ledger-write status. This keeps dedupe queries
small even when the offer history grows.

Before relying on unattended writes, run one manual proof that reads a real offer,
appends a row, re-reads it, and confirms that a repeated run skips the same Gmail
message ID.

## Notification Format

Every new offer produces one notification:

```text
[BUY — 82/100] Producer Wine Vintage — $24

Value 92 | Quality 82 | Economics 80 | Confidence High
Why: 50% below credible median; strong critic consensus; six-bottle commitment.
Market: median $48; lowest in-stock $42; 3 credible comparisons.
Action: Buy / Consider / Pass. Purchase remains manual.
Evidence: <compact links>
Ledger: <Google Sheet row or sheet link>
```

Mystery notifications show the disclosure-only score first and the candidate scenario
separately. Incomplete notifications state exactly which research or write step
failed.

## Error Handling And Retry

- Gmail unavailable: notify only when the scheduled-task runtime reports a failed
  run; do not manufacture a no-offers result.
- No new messages: complete quietly without a user notification.
- Email parsing incomplete: store raw disclosed text, score only supported fields,
  lower confidence, append the row, and notify with `INCOMPLETE` status.
- Web research unavailable: do not use claimed seller prices as a substitute. Store
  the partial row, lower confidence, and retry research on a later run.
- Mystery research failure: keep the wine unidentified and continue the canonical
  evaluation.
- Sheet append failure after the processed ID is registered: retain
  `ledger_pending`, surface the failed run, and retry without creating another ID
  or notification. If the ID cannot be registered because the Sheet is entirely
  unavailable, fail before sending the offer notification and retry later.
- Notification failure after successful append: retain `notification_pending` and
  retry once without appending a duplicate row.
- Conflicting evidence: preserve both sources, lower confidence, and explain the
  contradiction.
- Scheduled task paused or authorization expired: surface the task failure and give
  the user reconnect or resume guidance.

## Verification And Calibration

Before enabling recurring monitoring:

1. Confirm Gmail and Google Drive/Sheets connectors are authorized.
2. Run one real offer end to end and verify the extracted fields against the email.
3. Verify at least two price sources and one quality source are preserved when they
   exist.
4. Verify all displayed arithmetic, bottle-size normalization, and recommendation
   gates manually.
5. Re-run the same message and confirm no second row or notification is created.
6. Simulate a Sheet failure and verify an `INCOMPLETE` notification and later retry.
7. Test one mystery fixture with a strong match and one ambiguous fixture that must
   abstain.
8. Verify a `PASS` offer still produces a notification.
9. Review the first ten real offers manually and adjust only versioned scoring
   constants, never past stored evidence.

The ledger stores component scores and sources so future calibration can be measured
against actual market results and user decisions without rewriting prior records.

## Acceptance Criteria

The first version is complete when:

1. One scheduled hourly task and one manual check path use the same workflow.
2. New Last Bottle emails are detected through Gmail and deduplicated by message ID.
3. Every new offer is researched, scored, appended to the Google Sheet, and reported
   to the user regardless of recommendation.
4. Seller-claimed retail and best-web prices are never treated as independent comps.
5. The score follows the approved formula, confidence adjustment, penalties, and
   recommendation gates.
6. Mystery identification uses a separate evidence-bounded GPT-5.6 Luna subagent
   and cannot overwrite disclosed facts or the canonical score.
7. Partial failures produce explicit incomplete results and safe retries without
   duplicate rows or notifications.
8. No Last Bottle website scraping or automated purchasing is performed.
9. A manual end-to-end proof and dedupe rerun succeed before recurring monitoring is
   enabled.

## Future Sale-Day Milestone

Near-real-time sale-day processing is intentionally deferred. The future design will
replace hourly polling with Gmail API push notifications through Google Cloud Pub/Sub
and a small receiver. It will retain the same structured offer record, scoring
formula, Google Sheet schema, mystery-research contract, and notification format.

Marathon offers that are not emailed require a separate user-initiated path, such as
sharing the current offer text or screenshot for immediate analysis. The future
milestone will not introduce automated website scanning without explicit permission
from Last Bottle.
