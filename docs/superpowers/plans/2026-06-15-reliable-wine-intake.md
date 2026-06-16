# Reliable Wine Intake Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local Python CLI that detects new Last Bottle offers from the public page and Gmail API, stores/deduplicates them in SQLite, and sends simple SMTP email alerts.

**Architecture:** Use a small package with source adapters that return a shared `Offer` dataclass. Keep storage, notification, config, and CLI orchestration separate so scoring and enrichment can be added without rewriting intake.

**Tech Stack:** Python 3.11+, SQLite, `requests`, `beautifulsoup4`, `PyYAML`, `python-dotenv`, `google-api-python-client`, `google-auth-oauthlib`, `pytest`.

---

## File Structure

- Create `requirements.txt`: runtime and test dependencies.
- Create `.gitignore`: ignore local secrets, credentials, data, caches, and virtualenvs.
- Create `.env.example`: SMTP and Gmail credential path examples.
- Create `config.yaml.example`: default behavior for database, sources, and notification.
- Create `README.md`: setup, Gmail OAuth, CLI usage, and cron example.
- Create `main.py`: thin CLI entrypoint.
- Create `wine_deal_scorer/__init__.py`: package marker and version.
- Create `wine_deal_scorer/config.py`: load `.env` plus YAML config into typed dataclasses.
- Create `wine_deal_scorer/models.py`: `Offer`, `SourceResult`, and notification dataclasses.
- Create `wine_deal_scorer/utils/hashing.py`: text normalization and stable hash helpers.
- Create `wine_deal_scorer/db/schema.sql`: SQLite schema.
- Create `wine_deal_scorer/db/database.py`: initialize DB, insert/dedupe offers, mark notification, list recent.
- Create `wine_deal_scorer/sources/base.py`: source protocol and source error type.
- Create `wine_deal_scorer/sources/last_bottle.py`: fetch and parse Last Bottle public page.
- Create `wine_deal_scorer/sources/gmail_offers.py`: Gmail API auth wrapper and email parser.
- Create `wine_deal_scorer/notify/email_notifier.py`: format and send SMTP notifications.
- Create `wine_deal_scorer/app.py`: run-once orchestration.
- Create `tests/fixtures/last_bottle_offer.html`: saved minimal Last Bottle-like fixture.
- Create `tests/fixtures/gmail_last_bottle_message.json`: saved Gmail-like fixture.
- Create test files under `tests/` matching each module.

## Task 1: Project Scaffold And Config

**Files:**
- Create: `requirements.txt`
- Create: `.gitignore`
- Create: `.env.example`
- Create: `config.yaml.example`
- Create: `README.md`
- Create: `wine_deal_scorer/__init__.py`
- Create: `wine_deal_scorer/config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: Write the failing config tests**

Create `tests/test_config.py`:

```python
from pathlib import Path

from wine_deal_scorer.config import load_config


def test_load_config_reads_yaml_and_env(tmp_path, monkeypatch):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
database_path: ./data/test.sqlite3
sources:
  last_bottle:
    enabled: true
    url: "https://example.com/last-bottle"
  gmail:
    enabled: false
    query: 'from:lastbottlewines.com newer_than:7d'
notifications:
  enabled: true
  channel: email
""".strip(),
        encoding="utf-8",
    )

    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "user@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    monkeypatch.setenv("NOTIFY_EMAIL_FROM", "from@example.com")
    monkeypatch.setenv("NOTIFY_EMAIL_TO", "to@example.com")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET_PATH", "credentials/client.json")
    monkeypatch.setenv("GMAIL_TOKEN_PATH", "credentials/token.json")

    config = load_config(config_path)

    assert config.database_path == Path("./data/test.sqlite3")
    assert config.sources.last_bottle.enabled is True
    assert config.sources.last_bottle.url == "https://example.com/last-bottle"
    assert config.sources.gmail.enabled is False
    assert config.sources.gmail.query == "from:lastbottlewines.com newer_than:7d"
    assert config.notifications.enabled is True
    assert config.smtp.host == "smtp.example.com"
    assert config.smtp.port == 587
    assert config.gmail.client_secret_path == Path("credentials/client.json")
    assert config.gmail.token_path == Path("credentials/token.json")


def test_load_config_defaults_missing_sections(tmp_path, monkeypatch):
    config_path = tmp_path / "config.yaml"
    config_path.write_text("database_path: ./data/test.sqlite3\n", encoding="utf-8")

    config = load_config(config_path)

    assert config.sources.last_bottle.enabled is True
    assert config.sources.gmail.enabled is False
    assert config.notifications.enabled is False
```

- [ ] **Step 2: Run the tests to verify failure**

Run: `pytest tests/test_config.py -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'wine_deal_scorer'`.

- [ ] **Step 3: Add dependency and local-file scaffold**

Create `requirements.txt`:

```text
beautifulsoup4>=4.12,<5
google-api-python-client>=2.130,<3
google-auth-oauthlib>=1.2,<2
python-dotenv>=1.0,<2
PyYAML>=6.0,<7
requests>=2.32,<3
pytest>=8.2,<9
```

Create `.gitignore`:

```gitignore
.env
.venv/
__pycache__/
.pytest_cache/
*.pyc
data/
credentials/
```

Create `.env.example`:

```text
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
NOTIFY_EMAIL_FROM=
NOTIFY_EMAIL_TO=
GMAIL_CLIENT_SECRET_PATH=credentials/gmail_client_secret.json
GMAIL_TOKEN_PATH=credentials/gmail_token.json
```

Create `config.yaml.example`:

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

Create `wine_deal_scorer/__init__.py`:

```python
__version__ = "0.1.0"
```

Create `README.md`:

```markdown
# Wine Deal Scorer

Local-first wine deal intake for Last Bottle offers.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cp config.yaml.example config.yaml
```

## Gmail OAuth

Create a Google OAuth desktop client, download the JSON file, and save it at:

```text
credentials/gmail_client_secret.json
```

The first Gmail-enabled run opens a local OAuth flow and writes:

```text
credentials/gmail_token.json
```

Both files are ignored by git.

## Commands

```bash
python main.py run-once
python main.py list-recent
python main.py test-notification
```

## Cron

```cron
*/30 * * * * cd /Users/carlosdalmeida/wine-deal-scorer && /usr/bin/python3 main.py run-once >> logs/wine_agent.log 2>&1
```
```

- [ ] **Step 4: Implement config loader**

Create `wine_deal_scorer/config.py`:

```python
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


@dataclass(frozen=True)
class LastBottleConfig:
    enabled: bool = True
    url: str = "https://www.lastbottlewines.com/"


@dataclass(frozen=True)
class GmailSourceConfig:
    enabled: bool = False
    query: str = "from:(lastbottlewines.com OR lastbottle.com) newer_than:7d"


@dataclass(frozen=True)
class SourceConfig:
    last_bottle: LastBottleConfig
    gmail: GmailSourceConfig


@dataclass(frozen=True)
class NotificationConfig:
    enabled: bool = False
    channel: str = "email"


@dataclass(frozen=True)
class SmtpConfig:
    host: str | None
    port: int
    user: str | None
    password: str | None
    email_from: str | None
    email_to: str | None


@dataclass(frozen=True)
class GmailConfig:
    client_secret_path: Path
    token_path: Path


@dataclass(frozen=True)
class AppConfig:
    database_path: Path
    sources: SourceConfig
    notifications: NotificationConfig
    smtp: SmtpConfig
    gmail: GmailConfig


def load_config(config_path: str | Path = "config.yaml") -> AppConfig:
    load_dotenv()
    path = Path(config_path)
    data: dict[str, Any] = {}
    if path.exists():
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded

    sources = data.get("sources", {})
    last_bottle = sources.get("last_bottle", {})
    gmail_source = sources.get("gmail", {})
    notifications = data.get("notifications", {})

    return AppConfig(
        database_path=Path(data.get("database_path", "./data/wine_deals.sqlite3")),
        sources=SourceConfig(
            last_bottle=LastBottleConfig(
                enabled=bool(last_bottle.get("enabled", True)),
                url=str(last_bottle.get("url", "https://www.lastbottlewines.com/")),
            ),
            gmail=GmailSourceConfig(
                enabled=bool(gmail_source.get("enabled", False)),
                query=str(
                    gmail_source.get(
                        "query",
                        "from:(lastbottlewines.com OR lastbottle.com) newer_than:7d",
                    )
                ),
            ),
        ),
        notifications=NotificationConfig(
            enabled=bool(notifications.get("enabled", False)),
            channel=str(notifications.get("channel", "email")),
        ),
        smtp=SmtpConfig(
            host=os.getenv("SMTP_HOST"),
            port=int(os.getenv("SMTP_PORT", "587")),
            user=os.getenv("SMTP_USER"),
            password=os.getenv("SMTP_PASSWORD"),
            email_from=os.getenv("NOTIFY_EMAIL_FROM"),
            email_to=os.getenv("NOTIFY_EMAIL_TO"),
        ),
        gmail=GmailConfig(
            client_secret_path=Path(
                os.getenv("GMAIL_CLIENT_SECRET_PATH", "credentials/gmail_client_secret.json")
            ),
            token_path=Path(os.getenv("GMAIL_TOKEN_PATH", "credentials/gmail_token.json")),
        ),
    )
```

- [ ] **Step 5: Run config tests**

Run: `pytest tests/test_config.py -v`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add .gitignore .env.example README.md config.yaml.example requirements.txt wine_deal_scorer/__init__.py wine_deal_scorer/config.py tests/test_config.py
git commit -m "feat: add project config scaffold"
```

## Task 2: Models And Hashing

**Files:**
- Create: `wine_deal_scorer/models.py`
- Create: `wine_deal_scorer/utils/__init__.py`
- Create: `wine_deal_scorer/utils/hashing.py`
- Test: `tests/test_models_hashing.py`

- [ ] **Step 1: Write failing model and hashing tests**

Create `tests/test_models_hashing.py`:

```python
from datetime import UTC, datetime

from wine_deal_scorer.models import Offer
from wine_deal_scorer.utils.hashing import normalize_text, stable_hash, stable_offer_id


def test_normalize_text_collapses_case_and_spacing():
    assert normalize_text("  Château   Foo  2021\nCabernet  ") == "chateau foo 2021 cabernet"


def test_stable_hash_is_repeatable_and_short():
    assert stable_hash("abc") == stable_hash("abc")
    assert len(stable_hash("abc")) == 16


def test_stable_offer_id_uses_source_name_price_and_text():
    offer_id = stable_offer_id(
        source="last_bottle",
        wine_name="Example Cabernet",
        price=59.95,
        raw_text="A long offer description for an example Cabernet.",
    )

    assert offer_id == stable_offer_id(
        source="last_bottle",
        wine_name=" Example   Cabernet ",
        price=59.95,
        raw_text="A long offer description for an example Cabernet.",
    )


def test_offer_snippet_limits_raw_text():
    offer = Offer(
        source="gmail",
        source_offer_id="abc123",
        url="https://example.com/offer",
        detected_at=datetime(2026, 6, 15, tzinfo=UTC),
        wine_name_raw="Example Wine",
        producer_raw=None,
        vintage_raw="2021",
        region_raw=None,
        variety_raw=None,
        offer_price=49.99,
        claimed_retail_price=None,
        claimed_best_web_price=None,
        shipping_terms="Free on 2+",
        raw_text="A" * 300,
        raw_html_hash=None,
        raw_payload=None,
    )

    assert offer.display_name == "Example Wine"
    assert offer.raw_snippet.endswith("...")
    assert len(offer.raw_snippet) == 203
```

- [ ] **Step 2: Run tests to verify failure**

Run: `pytest tests/test_models_hashing.py -v`

Expected: FAIL with missing module or missing symbols.

- [ ] **Step 3: Implement models and hashing**

Create `wine_deal_scorer/utils/__init__.py`:

```python
```

Create `wine_deal_scorer/utils/hashing.py`:

```python
from __future__ import annotations

import hashlib
import re
import unicodedata


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", ascii_text).strip().lower()


def stable_hash(value: str, length: int = 16) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def stable_offer_id(
    source: str,
    wine_name: str | None,
    price: float | None,
    raw_text: str,
) -> str:
    price_text = "" if price is None else f"{price:.2f}"
    raw_prefix = normalize_text(raw_text)[:500]
    identity = "|".join([normalize_text(source), normalize_text(wine_name), price_text, raw_prefix])
    return stable_hash(identity)
```

Create `wine_deal_scorer/models.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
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

    @property
    def display_name(self) -> str:
        if self.wine_name_raw:
            return self.wine_name_raw
        return "Unknown wine offer"

    @property
    def raw_snippet(self) -> str:
        text = " ".join(self.raw_text.split())
        if len(text) <= 200:
            return text
        return f"{text[:200]}..."


@dataclass(frozen=True)
class SourceResult:
    source: str
    offers: list[Offer]


@dataclass(frozen=True)
class NotificationResult:
    sent: bool
    error: str | None = None
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_models_hashing.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add wine_deal_scorer/models.py wine_deal_scorer/utils/__init__.py wine_deal_scorer/utils/hashing.py tests/test_models_hashing.py
git commit -m "feat: add offer model and hashing helpers"
```

## Task 3: SQLite Storage

**Files:**
- Create: `wine_deal_scorer/db/__init__.py`
- Create: `wine_deal_scorer/db/schema.sql`
- Create: `wine_deal_scorer/db/database.py`
- Test: `tests/test_database.py`

- [ ] **Step 1: Write failing database tests**

Create `tests/test_database.py`:

```python
from datetime import UTC, datetime

from wine_deal_scorer.db.database import Database
from wine_deal_scorer.models import Offer


def sample_offer(source_offer_id="offer-1", source="last_bottle"):
    return Offer(
        source=source,
        source_offer_id=source_offer_id,
        url="https://example.com/offer",
        detected_at=datetime(2026, 6, 15, 12, 0, tzinfo=UTC),
        wine_name_raw="Example Cabernet",
        producer_raw="Example Producer",
        vintage_raw="2021",
        region_raw="Napa Valley",
        variety_raw="Cabernet Sauvignon",
        offer_price=59.95,
        claimed_retail_price=90.0,
        claimed_best_web_price=None,
        shipping_terms="Free on 2+",
        raw_text="Example offer text",
        raw_html_hash="hash123",
        raw_payload=None,
    )


def test_database_initializes_and_inserts_offer(tmp_path):
    db = Database(tmp_path / "wine.sqlite3")
    db.initialize()

    offer_id = db.insert_offer(sample_offer())

    assert offer_id == 1
    assert db.offer_exists("last_bottle", "offer-1") is True


def test_database_ignores_duplicate_offer(tmp_path):
    db = Database(tmp_path / "wine.sqlite3")
    db.initialize()

    first_id = db.insert_offer(sample_offer())
    second_id = db.insert_offer(sample_offer())

    assert first_id == second_id
    assert len(db.list_recent(limit=10)) == 1


def test_mark_notified_sets_timestamp(tmp_path):
    db = Database(tmp_path / "wine.sqlite3")
    db.initialize()
    offer_id = db.insert_offer(sample_offer())

    db.mark_notified(offer_id)
    stored = db.list_recent(limit=1)[0]

    assert stored["notified_at"] is not None
```

- [ ] **Step 2: Run tests to verify failure**

Run: `pytest tests/test_database.py -v`

Expected: FAIL with missing database module.

- [ ] **Step 3: Implement schema and database**

Create `wine_deal_scorer/db/__init__.py`:

```python
```

Create `wine_deal_scorer/db/schema.sql`:

```sql
CREATE TABLE IF NOT EXISTS offers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  source_offer_id TEXT NOT NULL,
  url TEXT,
  detected_at TEXT NOT NULL,
  wine_name_raw TEXT,
  producer_raw TEXT,
  vintage_raw TEXT,
  region_raw TEXT,
  variety_raw TEXT,
  offer_price REAL,
  claimed_retail_price REAL,
  claimed_best_web_price REAL,
  shipping_terms TEXT,
  raw_text TEXT NOT NULL,
  raw_html_hash TEXT,
  raw_payload TEXT,
  notified_at TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(source, source_offer_id)
);
```

Create `wine_deal_scorer/db/database.py`:

```python
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from wine_deal_scorer.models import Offer


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        schema_path = Path(__file__).with_name("schema.sql")
        with self._connect() as conn:
            conn.executescript(schema_path.read_text(encoding="utf-8"))

    def offer_exists(self, source: str, source_offer_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM offers WHERE source = ? AND source_offer_id = ?",
                (source, source_offer_id),
            ).fetchone()
        return row is not None

    def insert_offer(self, offer: Offer) -> int:
        existing = self._find_offer_id(offer.source, offer.source_offer_id)
        if existing is not None:
            return existing

        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO offers (
                  source, source_offer_id, url, detected_at, wine_name_raw,
                  producer_raw, vintage_raw, region_raw, variety_raw, offer_price,
                  claimed_retail_price, claimed_best_web_price, shipping_terms,
                  raw_text, raw_html_hash, raw_payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    offer.source,
                    offer.source_offer_id,
                    offer.url,
                    offer.detected_at.isoformat(),
                    offer.wine_name_raw,
                    offer.producer_raw,
                    offer.vintage_raw,
                    offer.region_raw,
                    offer.variety_raw,
                    offer.offer_price,
                    offer.claimed_retail_price,
                    offer.claimed_best_web_price,
                    offer.shipping_terms,
                    offer.raw_text,
                    offer.raw_html_hash,
                    offer.raw_payload,
                ),
            )
            return int(cursor.lastrowid)

    def mark_notified(self, offer_id: int) -> None:
        notified_at = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            conn.execute("UPDATE offers SET notified_at = ? WHERE id = ?", (notified_at, offer_id))

    def list_recent(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, source, source_offer_id, url, detected_at, wine_name_raw,
                       offer_price, shipping_terms, notified_at
                FROM offers
                ORDER BY detected_at DESC, id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _find_offer_id(self, source: str, source_offer_id: str) -> int | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM offers WHERE source = ? AND source_offer_id = ?",
                (source, source_offer_id),
            ).fetchone()
        return None if row is None else int(row["id"])

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_database.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add wine_deal_scorer/db tests/test_database.py
git commit -m "feat: add sqlite offer storage"
```

## Task 4: Last Bottle Source

**Files:**
- Create: `wine_deal_scorer/sources/__init__.py`
- Create: `wine_deal_scorer/sources/base.py`
- Create: `wine_deal_scorer/sources/last_bottle.py`
- Create: `tests/fixtures/last_bottle_offer.html`
- Test: `tests/test_last_bottle_source.py`

- [ ] **Step 1: Write fixture and failing parser tests**

Create `tests/fixtures/last_bottle_offer.html`:

```html
<!doctype html>
<html>
  <body>
    <main>
      <h1>2021 Example Producer Napa Valley Cabernet Sauvignon</h1>
      <div class="price">$59.95</div>
      <div class="retail">Retail: $90</div>
      <p>Free shipping on 2 or more bottles.</p>
      <a href="/products/example-producer-cabernet">View offer</a>
      <section>
        A classic Napa Cabernet with cassis, graphite, and polished tannins.
      </section>
    </main>
  </body>
</html>
```

Create `tests/test_last_bottle_source.py`:

```python
from pathlib import Path

from wine_deal_scorer.sources.last_bottle import LastBottleClient, parse_last_bottle_offer


def test_parse_last_bottle_offer_extracts_basic_fields():
    html = Path("tests/fixtures/last_bottle_offer.html").read_text(encoding="utf-8")

    offer = parse_last_bottle_offer(html, "https://www.lastbottlewines.com/")

    assert offer.source == "last_bottle"
    assert offer.wine_name_raw == "2021 Example Producer Napa Valley Cabernet Sauvignon"
    assert offer.vintage_raw == "2021"
    assert offer.offer_price == 59.95
    assert offer.claimed_retail_price == 90.0
    assert offer.shipping_terms == "Free shipping on 2 or more bottles."
    assert offer.url == "https://www.lastbottlewines.com/products/example-producer-cabernet"
    assert offer.raw_html_hash is not None


def test_last_bottle_client_fetches_with_injected_session():
    class Response:
        text = Path("tests/fixtures/last_bottle_offer.html").read_text(encoding="utf-8")

        def raise_for_status(self):
            return None

    class Session:
        def get(self, url, timeout):
            assert url == "https://www.lastbottlewines.com/"
            assert timeout == 20
            return Response()

    client = LastBottleClient(url="https://www.lastbottlewines.com/", session=Session())

    offers = client.fetch_offers()

    assert len(offers) == 1
    assert offers[0].source == "last_bottle"
```

- [ ] **Step 2: Run tests to verify failure**

Run: `pytest tests/test_last_bottle_source.py -v`

Expected: FAIL with missing source module.

- [ ] **Step 3: Implement base source and Last Bottle parser**

Create `wine_deal_scorer/sources/__init__.py`:

```python
```

Create `wine_deal_scorer/sources/base.py`:

```python
from __future__ import annotations

from typing import Protocol

from wine_deal_scorer.models import Offer


class SourceError(RuntimeError):
    pass


class OfferSource(Protocol):
    def fetch_offers(self) -> list[Offer]:
        pass
```

Create `wine_deal_scorer/sources/last_bottle.py`:

```python
from __future__ import annotations

import re
from datetime import UTC, datetime
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from wine_deal_scorer.models import Offer
from wine_deal_scorer.utils.hashing import stable_hash, stable_offer_id


PRICE_RE = re.compile(r"\$([0-9]+(?:\.[0-9]{2})?)")
VINTAGE_RE = re.compile(r"\b(19[5-9][0-9]|20[0-4][0-9])\b")


class LastBottleClient:
    def __init__(self, url: str, session: requests.Session | None = None):
        self.url = url
        self.session = session or requests.Session()

    def fetch_offers(self) -> list[Offer]:
        response = self.session.get(self.url, timeout=20)
        response.raise_for_status()
        return [parse_last_bottle_offer(response.text, self.url)]


def parse_last_bottle_offer(html: str, base_url: str) -> Offer:
    soup = BeautifulSoup(html, "html.parser")
    raw_text = soup.get_text("\n", strip=True)
    title = _first_text(soup, ["h1", "h2", ".product-title", ".offer-title"])
    prices = [float(match.group(1)) for match in PRICE_RE.finditer(raw_text)]
    offer_price = prices[0] if prices else None
    claimed_retail = _find_labeled_price(raw_text, "retail")
    shipping_terms = _find_shipping_terms(raw_text)
    url = _find_offer_url(soup, base_url)
    vintage = _find_vintage(title or raw_text)
    raw_html_hash = stable_hash(html)

    source_offer_id = stable_offer_id(
        source="last_bottle",
        wine_name=title,
        price=offer_price,
        raw_text=raw_text or html,
    )

    return Offer(
        source="last_bottle",
        source_offer_id=source_offer_id or raw_html_hash,
        url=url,
        detected_at=datetime.now(UTC),
        wine_name_raw=title,
        producer_raw=None,
        vintage_raw=vintage,
        region_raw=None,
        variety_raw=None,
        offer_price=offer_price,
        claimed_retail_price=claimed_retail,
        claimed_best_web_price=None,
        shipping_terms=shipping_terms,
        raw_text=raw_text,
        raw_html_hash=raw_html_hash,
        raw_payload=None,
    )


def _first_text(soup: BeautifulSoup, selectors: list[str]) -> str | None:
    for selector in selectors:
        element = soup.select_one(selector)
        if element:
            text = element.get_text(" ", strip=True)
            if text:
                return text
    return None


def _find_labeled_price(text: str, label: str) -> float | None:
    pattern = re.compile(rf"{label}\s*:?\s*\$([0-9]+(?:\.[0-9]{{2}})?)", re.IGNORECASE)
    match = pattern.search(text)
    return None if match is None else float(match.group(1))


def _find_shipping_terms(text: str) -> str | None:
    for line in text.splitlines():
        if "shipping" in line.lower():
            return " ".join(line.split())
    return None


def _find_offer_url(soup: BeautifulSoup, base_url: str) -> str:
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"]
        if "product" in href or "offer" in href:
            return urljoin(base_url, href)
    return base_url


def _find_vintage(text: str) -> str | None:
    match = VINTAGE_RE.search(text)
    return None if match is None else match.group(1)
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_last_bottle_source.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add wine_deal_scorer/sources tests/fixtures/last_bottle_offer.html tests/test_last_bottle_source.py
git commit -m "feat: add last bottle intake source"
```

## Task 5: Gmail Source Parser And OAuth Wrapper

**Files:**
- Create: `wine_deal_scorer/sources/gmail_offers.py`
- Create: `tests/fixtures/gmail_last_bottle_message.json`
- Test: `tests/test_gmail_offers.py`

- [ ] **Step 1: Write Gmail fixture and failing tests**

Create `tests/fixtures/gmail_last_bottle_message.json`:

```json
{
  "id": "18ff-example",
  "payload": {
    "headers": [
      {"name": "Subject", "value": "Last Bottle - 2021 Example Producer Cabernet - $59.95"},
      {"name": "From", "value": "Last Bottle <offers@lastbottlewines.com>"},
      {"name": "Date", "value": "Mon, 15 Jun 2026 12:00:00 -0400"}
    ],
    "body": {
      "data": "MjAyMSBFeGFtcGxlIFByb2R1Y2VyIE5hcGEgVmFsbGV5IENhYmVybmV0IFNhdXZpZ25vbiAkNTkuOTUKRnJlZSBzaGlwcGluZyBvbiAyKwpodHRwczovL3d3dy5sYXN0Ym90dGxld2luZXMuY29tL3Byb2R1Y3RzL2V4YW1wbGUtcHJvZHVjZXItY2FiZXJuZXQ="
    }
  },
  "snippet": "2021 Example Producer Napa Valley Cabernet Sauvignon $59.95 Free shipping on 2+"
}
```

Create `tests/test_gmail_offers.py`:

```python
import json
from pathlib import Path

from wine_deal_scorer.sources.gmail_offers import GmailOfferClient, parse_gmail_message


def test_parse_gmail_message_extracts_offer():
    message = json.loads(Path("tests/fixtures/gmail_last_bottle_message.json").read_text())

    offer = parse_gmail_message(message)

    assert offer.source == "gmail"
    assert offer.source_offer_id.startswith("18ff-example")
    assert offer.wine_name_raw == "Last Bottle - 2021 Example Producer Cabernet - $59.95"
    assert offer.offer_price == 59.95
    assert offer.shipping_terms == "Free shipping on 2+"
    assert offer.url == "https://www.lastbottlewines.com/products/example-producer-cabernet"
    assert "2021 Example Producer" in offer.raw_text


def test_gmail_client_fetches_messages_with_injected_service():
    message = json.loads(Path("tests/fixtures/gmail_last_bottle_message.json").read_text())

    class ExecuteResult:
        def __init__(self, value):
            self.value = value

        def execute(self):
            return self.value

    class MessagesResource:
        def list(self, userId, q, maxResults):
            assert userId == "me"
            assert q == "from:lastbottlewines.com newer_than:7d"
            assert maxResults == 10
            return ExecuteResult({"messages": [{"id": "18ff-example"}]})

        def get(self, userId, id, format):
            assert userId == "me"
            assert id == "18ff-example"
            assert format == "full"
            return ExecuteResult(message)

    class UsersResource:
        def messages(self):
            return MessagesResource()

    class Service:
        def users(self):
            return UsersResource()

    client = GmailOfferClient(
        query="from:lastbottlewines.com newer_than:7d",
        client_secret_path=Path("credentials/client.json"),
        token_path=Path("credentials/token.json"),
        service=Service(),
    )

    offers = client.fetch_offers()

    assert len(offers) == 1
    assert offers[0].source == "gmail"
```

- [ ] **Step 2: Run tests to verify failure**

Run: `pytest tests/test_gmail_offers.py -v`

Expected: FAIL with missing Gmail source module.

- [ ] **Step 3: Implement Gmail parser and client**

Create `wine_deal_scorer/sources/gmail_offers.py`:

```python
from __future__ import annotations

import base64
import json
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from wine_deal_scorer.models import Offer


SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
PRICE_RE = re.compile(r"\$([0-9]+(?:\.[0-9]{2})?)")
URL_RE = re.compile(r"https?://\S+")


class GmailOfferClient:
    def __init__(
        self,
        query: str,
        client_secret_path: Path,
        token_path: Path,
        service: Any | None = None,
    ):
        self.query = query
        self.client_secret_path = client_secret_path
        self.token_path = token_path
        self._service = service

    def fetch_offers(self) -> list[Offer]:
        service = self._service or self._build_service()
        result = (
            service.users()
            .messages()
            .list(userId="me", q=self.query, maxResults=10)
            .execute()
        )
        offers: list[Offer] = []
        for item in result.get("messages", []):
            message = (
                service.users()
                .messages()
                .get(userId="me", id=item["id"], format="full")
                .execute()
            )
            offers.append(parse_gmail_message(message))
        return offers

    def _build_service(self):
        creds = None
        if self.token_path.exists():
            creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.client_secret_path), SCOPES
                )
                creds = flow.run_local_server(port=0)
            self.token_path.parent.mkdir(parents=True, exist_ok=True)
            self.token_path.write_text(creds.to_json(), encoding="utf-8")
        return build("gmail", "v1", credentials=creds)


def parse_gmail_message(message: dict[str, Any]) -> Offer:
    headers = _headers_by_name(message)
    subject = headers.get("subject")
    date_header = headers.get("date")
    raw_text = _extract_body_text(message) or message.get("snippet", "")
    price = _find_price(f"{subject or ''}\n{raw_text}")
    url = _find_url(raw_text)
    shipping_terms = _find_shipping_terms(raw_text)
    detected_at = _parse_date(date_header)
    payload = json.dumps(message, sort_keys=True)
    message_id = str(message["id"])
    url_or_subject = url or subject or message_id

    return Offer(
        source="gmail",
        source_offer_id=f"{message_id}:{url_or_subject}",
        url=url,
        detected_at=detected_at,
        wine_name_raw=subject,
        producer_raw=None,
        vintage_raw=_find_vintage(subject or raw_text),
        region_raw=None,
        variety_raw=None,
        offer_price=price,
        claimed_retail_price=None,
        claimed_best_web_price=None,
        shipping_terms=shipping_terms,
        raw_text=raw_text,
        raw_html_hash=None,
        raw_payload=payload,
    )


def _headers_by_name(message: dict[str, Any]) -> dict[str, str]:
    headers = message.get("payload", {}).get("headers", [])
    return {item["name"].lower(): item["value"] for item in headers if "name" in item}


def _extract_body_text(message: dict[str, Any]) -> str:
    payload = message.get("payload", {})
    body_data = payload.get("body", {}).get("data")
    if body_data:
        return _decode_base64url(body_data)
    for part in payload.get("parts", []):
        data = part.get("body", {}).get("data")
        if data and part.get("mimeType", "").startswith("text/"):
            return _decode_base64url(data)
    return ""


def _decode_base64url(value: str) -> str:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(f"{value}{padding}").decode("utf-8", errors="replace")


def _find_price(text: str) -> float | None:
    match = PRICE_RE.search(text)
    return None if match is None else float(match.group(1))


def _find_url(text: str) -> str | None:
    match = URL_RE.search(text)
    return None if match is None else match.group(0).rstrip(").,")


def _find_shipping_terms(text: str) -> str | None:
    for line in text.splitlines():
        if "shipping" in line.lower():
            return " ".join(line.split())
    return None


def _find_vintage(text: str) -> str | None:
    match = re.search(r"\b(19[5-9][0-9]|20[0-4][0-9])\b", text)
    return None if match is None else match.group(1)


def _parse_date(value: str | None) -> datetime:
    if not value:
        return datetime.now(UTC)
    parsed = parsedate_to_datetime(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_gmail_offers.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add wine_deal_scorer/sources/gmail_offers.py tests/fixtures/gmail_last_bottle_message.json tests/test_gmail_offers.py
git commit -m "feat: add gmail offer intake"
```

## Task 6: Email Notifier

**Files:**
- Create: `wine_deal_scorer/notify/__init__.py`
- Create: `wine_deal_scorer/notify/email_notifier.py`
- Test: `tests/test_email_notifier.py`

- [ ] **Step 1: Write failing notification tests**

Create `tests/test_email_notifier.py`:

```python
from datetime import UTC, datetime

from wine_deal_scorer.config import SmtpConfig
from wine_deal_scorer.models import Offer
from wine_deal_scorer.notify.email_notifier import EmailNotifier, format_offer_email


def sample_offer():
    return Offer(
        source="last_bottle",
        source_offer_id="abc123",
        url="https://example.com/offer",
        detected_at=datetime(2026, 6, 15, 16, 30, tzinfo=UTC),
        wine_name_raw="2021 Example Cabernet",
        producer_raw=None,
        vintage_raw="2021",
        region_raw=None,
        variety_raw=None,
        offer_price=59.95,
        claimed_retail_price=90.0,
        claimed_best_web_price=None,
        shipping_terms="Free shipping on 2+",
        raw_text="A classic Napa Cabernet with cassis.",
        raw_html_hash="hash",
        raw_payload=None,
    )


def test_format_offer_email_contains_offer_summary():
    subject, body = format_offer_email(sample_offer())

    assert subject == "Wine Agent: New Last Bottle offer detected"
    assert "2021 Example Cabernet" in body
    assert "$59.95" in body
    assert "Free shipping on 2+" in body
    assert "https://example.com/offer" in body


def test_email_notifier_sends_with_injected_smtp():
    sent = {}

    class SMTP:
        def __init__(self, host, port):
            sent["host"] = host
            sent["port"] = port

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self):
            sent["tls"] = True

        def login(self, user, password):
            sent["login"] = (user, password)

        def send_message(self, message):
            sent["subject"] = message["Subject"]
            sent["to"] = message["To"]

    config = SmtpConfig(
        host="smtp.example.com",
        port=587,
        user="user@example.com",
        password="secret",
        email_from="from@example.com",
        email_to="to@example.com",
    )

    notifier = EmailNotifier(config=config, smtp_factory=SMTP)
    result = notifier.send_offer(sample_offer())

    assert result.sent is True
    assert sent["host"] == "smtp.example.com"
    assert sent["tls"] is True
    assert sent["login"] == ("user@example.com", "secret")
    assert sent["subject"] == "Wine Agent: New Last Bottle offer detected"
    assert sent["to"] == "to@example.com"
```

- [ ] **Step 2: Run tests to verify failure**

Run: `pytest tests/test_email_notifier.py -v`

Expected: FAIL with missing notification module.

- [ ] **Step 3: Implement email notifier**

Create `wine_deal_scorer/notify/__init__.py`:

```python
```

Create `wine_deal_scorer/notify/email_notifier.py`:

```python
from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Callable

from wine_deal_scorer.config import SmtpConfig
from wine_deal_scorer.models import NotificationResult, Offer


def format_offer_email(offer: Offer) -> tuple[str, str]:
    source_label = offer.source.replace("_", " ").title()
    subject = f"Wine Agent: New {source_label} offer detected"
    price = "unknown" if offer.offer_price is None else f"${offer.offer_price:.2f}"
    body = "\n".join(
        [
            f"New {source_label} offer detected",
            "",
            f"Wine: {offer.display_name}",
            f"Source: {offer.source}",
            f"Price: {price}",
            f"Shipping: {offer.shipping_terms or 'unknown'}",
            f"URL: {offer.url or 'not found'}",
            f"Detected: {offer.detected_at.isoformat()}",
            "",
            "Snippet:",
            offer.raw_snippet,
        ]
    )
    return subject, body


class EmailNotifier:
    def __init__(
        self,
        config: SmtpConfig,
        smtp_factory: Callable[[str, int], object] = smtplib.SMTP,
    ):
        self.config = config
        self.smtp_factory = smtp_factory

    def send_offer(self, offer: Offer) -> NotificationResult:
        missing = self._missing_fields()
        if missing:
            return NotificationResult(sent=False, error=f"Missing SMTP config: {', '.join(missing)}")

        subject, body = format_offer_email(offer)
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self.config.email_from
        message["To"] = self.config.email_to
        message.set_content(body)

        try:
            with self.smtp_factory(self.config.host, self.config.port) as smtp:
                smtp.starttls()
                if self.config.user and self.config.password:
                    smtp.login(self.config.user, self.config.password)
                smtp.send_message(message)
        except Exception as exc:
            return NotificationResult(sent=False, error=str(exc))
        return NotificationResult(sent=True)

    def _missing_fields(self) -> list[str]:
        required = {
            "SMTP_HOST": self.config.host,
            "NOTIFY_EMAIL_FROM": self.config.email_from,
            "NOTIFY_EMAIL_TO": self.config.email_to,
        }
        return [name for name, value in required.items() if not value]
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_email_notifier.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add wine_deal_scorer/notify tests/test_email_notifier.py
git commit -m "feat: add email notifications"
```

## Task 7: Run-Once Orchestration And CLI

**Files:**
- Create: `wine_deal_scorer/app.py`
- Create: `main.py`
- Test: `tests/test_app.py`
- Test: `tests/test_cli.py`

- [ ] **Step 1: Write failing orchestration tests**

Create `tests/test_app.py`:

```python
from datetime import UTC, datetime
from pathlib import Path

from wine_deal_scorer.app import RunSummary, run_once
from wine_deal_scorer.config import (
    AppConfig,
    GmailConfig,
    GmailSourceConfig,
    LastBottleConfig,
    NotificationConfig,
    SmtpConfig,
    SourceConfig,
)
from wine_deal_scorer.models import NotificationResult, Offer


def sample_config(tmp_path):
    return AppConfig(
        database_path=tmp_path / "wine.sqlite3",
        sources=SourceConfig(
            last_bottle=LastBottleConfig(enabled=True, url="https://example.com"),
            gmail=GmailSourceConfig(enabled=False, query="from:lastbottlewines.com"),
        ),
        notifications=NotificationConfig(enabled=True, channel="email"),
        smtp=SmtpConfig(
            host="smtp.example.com",
            port=587,
            user=None,
            password=None,
            email_from="from@example.com",
            email_to="to@example.com",
        ),
        gmail=GmailConfig(
            client_secret_path=Path("credentials/client.json"),
            token_path=Path("credentials/token.json"),
        ),
    )


def sample_offer():
    return Offer(
        source="last_bottle",
        source_offer_id="abc123",
        url="https://example.com/offer",
        detected_at=datetime(2026, 6, 15, tzinfo=UTC),
        wine_name_raw="Example Wine",
        producer_raw=None,
        vintage_raw="2021",
        region_raw=None,
        variety_raw=None,
        offer_price=59.95,
        claimed_retail_price=None,
        claimed_best_web_price=None,
        shipping_terms=None,
        raw_text="Example offer text",
        raw_html_hash="hash",
        raw_payload=None,
    )


def test_run_once_inserts_new_offer_and_sends_notification(tmp_path):
    class Source:
        def fetch_offers(self):
            return [sample_offer()]

    class Notifier:
        def __init__(self):
            self.sent = []

        def send_offer(self, offer):
            self.sent.append(offer)
            return NotificationResult(sent=True)

    notifier = Notifier()

    summary = run_once(
        config=sample_config(tmp_path),
        sources=[Source()],
        notifier=notifier,
    )

    assert summary == RunSummary(seen=1, inserted=1, duplicates=0, notified=1, errors=0)
    assert len(notifier.sent) == 1


def test_run_once_counts_duplicate_without_notification(tmp_path):
    class Source:
        def fetch_offers(self):
            return [sample_offer()]

    class Notifier:
        def __init__(self):
            self.sent = []

        def send_offer(self, offer):
            self.sent.append(offer)
            return NotificationResult(sent=True)

    config = sample_config(tmp_path)
    notifier = Notifier()
    run_once(config=config, sources=[Source()], notifier=notifier)
    summary = run_once(config=config, sources=[Source()], notifier=notifier)

    assert summary.inserted == 0
    assert summary.duplicates == 1
    assert len(notifier.sent) == 1
```

Create `tests/test_cli.py`:

```python
import subprocess
import sys


def test_cli_help_runs():
    result = subprocess.run(
        [sys.executable, "main.py", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "run-once" in result.stdout
    assert "list-recent" in result.stdout
    assert "test-notification" in result.stdout
```

- [ ] **Step 2: Run tests to verify failure**

Run: `pytest tests/test_app.py tests/test_cli.py -v`

Expected: FAIL with missing app module or missing `main.py`.

- [ ] **Step 3: Implement orchestration and CLI**

Create `wine_deal_scorer/app.py`:

```python
from __future__ import annotations

import logging
from dataclasses import dataclass

from wine_deal_scorer.config import AppConfig
from wine_deal_scorer.db.database import Database
from wine_deal_scorer.models import NotificationResult, Offer


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunSummary:
    seen: int
    inserted: int
    duplicates: int
    notified: int
    errors: int


class OfferNotifierProtocol:
    def send_offer(self, offer: Offer) -> NotificationResult:
        raise NotImplementedError


def run_once(config: AppConfig, sources: list[object], notifier: OfferNotifierProtocol | None) -> RunSummary:
    db = Database(config.database_path)
    db.initialize()

    seen = inserted = duplicates = notified = errors = 0
    for source in sources:
        try:
            offers = source.fetch_offers()
        except Exception as exc:
            logger.warning("source_fetch_failed", extra={"error": str(exc)})
            errors += 1
            continue

        for offer in offers:
            seen += 1
            if db.offer_exists(offer.source, offer.source_offer_id):
                duplicates += 1
                continue

            offer_id = db.insert_offer(offer)
            inserted += 1

            if config.notifications.enabled and notifier is not None:
                result = notifier.send_offer(offer)
                if result.sent:
                    db.mark_notified(offer_id)
                    notified += 1
                else:
                    logger.warning(
                        "notification_failed",
                        extra={"offer_id": offer_id, "error": result.error},
                    )
                    errors += 1

    return RunSummary(
        seen=seen,
        inserted=inserted,
        duplicates=duplicates,
        notified=notified,
        errors=errors,
    )
```

Create `main.py`:

```python
from __future__ import annotations

import argparse
import logging

from wine_deal_scorer.app import run_once
from wine_deal_scorer.config import load_config
from wine_deal_scorer.db.database import Database
from wine_deal_scorer.models import Offer
from wine_deal_scorer.notify.email_notifier import EmailNotifier, format_offer_email
from wine_deal_scorer.sources.gmail_offers import GmailOfferClient
from wine_deal_scorer.sources.last_bottle import LastBottleClient


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local wine deal intake monitor")
    parser.add_argument("--config", default="config.yaml")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("run-once")
    subparsers.add_parser("list-recent")
    subparsers.add_parser("test-notification")
    return parser


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    args = build_parser().parse_args()
    config = load_config(args.config)

    if args.command == "run-once":
        sources = []
        if config.sources.last_bottle.enabled:
            sources.append(LastBottleClient(config.sources.last_bottle.url))
        if config.sources.gmail.enabled:
            sources.append(
                GmailOfferClient(
                    query=config.sources.gmail.query,
                    client_secret_path=config.gmail.client_secret_path,
                    token_path=config.gmail.token_path,
                )
            )
        notifier = EmailNotifier(config.smtp) if config.notifications.enabled else None
        summary = run_once(config=config, sources=sources, notifier=notifier)
        print(
            f"seen={summary.seen} inserted={summary.inserted} "
            f"duplicates={summary.duplicates} notified={summary.notified} errors={summary.errors}"
        )
        return 1 if summary.errors and summary.inserted == 0 and summary.seen == 0 else 0

    if args.command == "list-recent":
        db = Database(config.database_path)
        db.initialize()
        for row in db.list_recent(limit=10):
            print(
                f"{row['id']} {row['detected_at']} {row['source']} "
                f"{row['wine_name_raw'] or 'Unknown wine'} {row['offer_price'] or ''}"
            )
        return 0

    if args.command == "test-notification":
        offer = Offer(
            source="test",
            source_offer_id="test-notification",
            url="https://example.com",
            detected_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
            wine_name_raw="Test Wine Offer",
            producer_raw=None,
            vintage_raw=None,
            region_raw=None,
            variety_raw=None,
            offer_price=1.23,
            claimed_retail_price=None,
            claimed_best_web_price=None,
            shipping_terms="Test shipping terms",
            raw_text="This is a test notification from Wine Deal Scorer.",
            raw_html_hash=None,
            raw_payload=None,
        )
        notifier = EmailNotifier(config.smtp)
        result = notifier.send_offer(offer)
        if result.sent:
            print("test notification sent")
            return 0
        subject, body = format_offer_email(offer)
        print(subject)
        print(body)
        print(f"not sent: {result.error}")
        return 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run orchestration and CLI tests**

Run: `pytest tests/test_app.py tests/test_cli.py -v`

Expected: PASS.

- [ ] **Step 5: Run full test suite**

Run: `pytest -v`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add wine_deal_scorer/app.py main.py tests/test_app.py tests/test_cli.py
git commit -m "feat: add run-once cli orchestration"
```

## Task 8: Final Verification And Documentation Polish

**Files:**
- Modify: `README.md`
- Modify: `docs/superpowers/plans/2026-06-15-reliable-wine-intake.md`

- [x] **Step 1: Run quality checks**

Run: `.venv/bin/python -m pytest -v`

Expected: PASS. Completed 2026-06-16 with 65 passed.

- [x] **Step 2: Run CLI smoke checks**

Run: `.venv/bin/python main.py --help`

Expected: output includes `run-once`, `list-recent`, and `test-notification`.

Run: `.venv/bin/python main.py list-recent --config config.yaml.example`

Run: `.venv/bin/python main.py --config config.yaml.example list-recent`

Expected: command exits 0 and prints no offers or prints existing local rows if the database already exists.

- [x] **Step 3: Review README setup commands**

Confirm README includes:

```markdown
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cp config.yaml.example config.yaml
python main.py run-once
```

- [x] **Step 4: Commit final verification updates if README changed**

If README changed:

```bash
git add README.md docs/superpowers/plans/2026-06-15-reliable-wine-intake.md
git commit -m "docs: polish reliable intake setup"
```

If README did not change, leave the working tree clean and do not create an empty commit.

## Self-Review

Spec coverage:

- Last Bottle page intake: Task 4.
- Gmail API OAuth intake: Task 5.
- SQLite storage and dedupe: Task 3.
- Email notifications: Task 6.
- CLI `run-once`, `list-recent`, `test-notification`: Task 7.
- Config examples and local-only secrets: Task 1.
- Tests for fixtures, dedupe, notification formatting, and mocked orchestration: Tasks 1 through 7.
- Excluded scoring, LLM evaluation, external search, CellarTracker, purchasing, and full UI: no implementation task includes those features.

Completion-marker scan:

- No unresolved markers.
- No empty implementation tasks.
- No scoring or recommendation code included.

Type consistency:

- `Offer` properties in tests match `wine_deal_scorer/models.py`.
- `Database` methods used by orchestration match Task 3.
- `NotificationResult` returned by `EmailNotifier` matches Task 2 and Task 6.
- Source adapters expose `fetch_offers()` and return `list[Offer]`.
