# Wine Deal Scorer

Local-first wine deal intake for Last Bottle offers.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cp config.yaml.example config.yaml
python main.py run-once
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
