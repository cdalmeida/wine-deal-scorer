# Reliable Wine Intake MVP Design

## Objective

Build the first reliable intake milestone for a local-first wine deal monitor. The system will detect new offers from Last Bottle and Gmail offer emails, store them locally, deduplicate them, and send a simple email alert when a new offer is found.

This milestone intentionally excludes LLM normalization, scoring, external price/search evidence, CellarTracker personalization, auto-purchasing, and a full UI.

## Decisions

- Primary source path: Last Bottle public page plus Gmail offer emails.
- Gmail authentication: official Gmail API OAuth.
- Notification channel: email via SMTP.
- First milestone posture: reliable intake before evaluation.
- Project repository: `/Users/carlosdalmeida/wine-deal-scorer`.

## Architecture

The app will be a small Python project with a CLI entrypoint and focused modules:

- `main.py`: CLI entrypoint. Initial commands are `run-once`, `list-recent`, and `test-notification`.
- `wine_deal_scorer/config.py`: loads `.env` secrets and `config.yaml` behavior.
- `wine_deal_scorer/models.py`: shared dataclasses, beginning with `Offer`.
- `wine_deal_scorer/sources/base.py`: source protocol/interface.
- `wine_deal_scorer/sources/last_bottle.py`: fetches and parses the current Last Bottle public offer page.
- `wine_deal_scorer/sources/gmail_offers.py`: reads recent Last Bottle offer emails through Gmail API OAuth.
- `wine_deal_scorer/db/schema.sql`: SQLite tables.
- `wine_deal_scorer/db/database.py`: SQLite initialization, inserts, dedupe checks, and recent-offer queries.
- `wine_deal_scorer/notify/email_notifier.py`: formats and sends new-offer emails.
- `wine_deal_scorer/utils/hashing.py`: stable offer ID and raw content hashing.
- `tests/`: unit tests and fixtures for parsing, dedupe, notification formatting, and source behavior.

Both source adapters return the same `Offer` dataclass so storage and notification do not need source-specific branches.

## Offer Model

The first milestone uses a compact offer model:

```python
@dataclass
class Offer:
    source: str
    source_offer_id: str
    url: str | None
    detected_at: datetime
    wine_name_raw: str | None
    producer_raw: str | None
    vintage_raw: str | None
    region_raw: str | None
    variety_raw: str | None
    offer_price: float | None
    claimed_retail_price: float | None
    claimed_best_web_price: float | None
    shipping_terms: str | None
    raw_text: str
    raw_html_hash: str | None
    raw_payload: str | None
```

The model preserves raw source content so parser improvements can be made later without losing context.

## Last Bottle Intake

The Last Bottle source fetches the configured public URL, parses the current offer page with deterministic HTML/text parsing, and extracts best-effort fields:

- wine name
- producer, vintage, region, and variety when visible
- offer price
- claimed retail or best web price when visible
- shipping terms
- offer URL
- raw page text and HTML hash

The source offer ID is a stable hash of source name, normalized visible wine name, price, and a prefix of raw page text. If parsing is too thin, it falls back to source name plus raw HTML hash.

## Gmail OAuth Intake

Gmail uses the official Gmail API with read-only OAuth scope. The user provides a local OAuth client file such as `credentials/gmail_client_secret.json`. On first authorization, the app writes a local token file such as `credentials/gmail_token.json`.

Both files are local-only and ignored by git.

The Gmail source searches only recent messages from Last Bottle using a configurable query. It fetches matching message metadata and body snippets, then extracts:

- subject
- received date
- likely offer URL
- likely wine name
- price and shipping terms when visible
- raw email text or snippet

The Gmail source offer ID is based on the Gmail message ID plus parsed URL or normalized subject. Gmail failures log a warning and do not block Last Bottle intake.

## Storage And Dedupe

SQLite is the local source of truth. The initial schema includes an `offers` table with a uniqueness constraint on `(source, source_offer_id)`.

The run flow is:

1. Initialize SQLite if needed.
2. Load enabled sources from config.
3. Fetch offers from each source.
4. Skip offers already seen by `(source, source_offer_id)`.
5. Insert new offers.
6. Send a simple email notification for each new offer.
7. Mark notification success or leave it unnotified for retry if sending fails.

Duplicate offers are ignored quietly except for structured logs.

## Email Notifications

Email notification is deliberately simple in this milestone. The subject format is:

```text
Wine Agent: New Last Bottle offer detected
```

The body includes:

- source
- wine name or subject
- price when parsed
- shipping terms when parsed
- URL when available
- detected timestamp
- raw snippet preview

Notification formatting is testable without sending email. SMTP credentials come from `.env`.

## Configuration

Configuration is split between `.env` and `config.yaml`.

`.env` stores secrets and local credentials paths:

```text
SMTP_HOST=
SMTP_PORT=
SMTP_USER=
SMTP_PASSWORD=
NOTIFY_EMAIL_FROM=
NOTIFY_EMAIL_TO=
GMAIL_CLIENT_SECRET_PATH=credentials/gmail_client_secret.json
GMAIL_TOKEN_PATH=credentials/gmail_token.json
```

`config.yaml` stores behavior:

```yaml
database_path: ./data/wine_deals.sqlite3
sources:
  last_bottle:
    enabled: true
    url: "https://www.lastbottlewines.com/"
  gmail:
    enabled: true
    query: 'from:(lastbottlewines.com OR lastbottle.com) newer_than:7d'
notifications:
  enabled: true
  channel: email
```

The repo includes `.env.example`, `config.yaml.example`, and `.gitignore` entries for `data/`, `.env`, and `credentials/`.

## Error Handling

- Failed source fetch: log warning and continue with other sources.
- Failed Gmail OAuth setup or token refresh: log warning with setup guidance and continue with other sources.
- Failed database initialization: fail the command because local state is unavailable.
- Failed insert due to duplicate: treat as already seen.
- Failed email send: keep the offer stored but unnotified for later retry.
- Unexpected parser gaps: store raw content and send a notification with the fields that were parsed.

## Testing

The first implementation should include tests for:

- Last Bottle parsing from a saved HTML fixture.
- Gmail message parsing from saved fixture data.
- stable source offer ID generation.
- SQLite schema creation and dedupe behavior.
- email notification formatting.
- `run-once` orchestration with mocked sources and notifier.

Live network, Gmail API calls, and SMTP sends are not required in unit tests.

## Acceptance Criteria

The reliable-intake milestone is complete when:

1. `python main.py run-once` initializes SQLite and checks enabled sources.
2. Last Bottle and Gmail source adapters can be enabled independently.
3. New offers are inserted into SQLite.
4. Duplicate offers are ignored.
5. New offers trigger a simple email alert when notifications are enabled.
6. Gmail OAuth credentials and tokens remain local-only and ignored by git.
7. `python main.py list-recent` displays stored offers.
8. `python main.py test-notification` sends or formats a test notification.
9. Tests cover parser fixtures, dedupe, notification formatting, and mocked orchestration.
10. No scoring, LLM evaluation, external evidence search, CellarTracker analysis, purchasing, or full UI is included in this milestone.

## Future Work

After this milestone, the next design can add LLM wine normalization, web search evidence, scoring, recommendation emails, CellarTracker personalization, First Bottle, Gmail offer parsing improvements, and richer retry/audit behavior.
