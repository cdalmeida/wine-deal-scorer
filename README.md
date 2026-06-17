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

The example config enables Last Bottle only, so the first `run-once` works without
Gmail OAuth or SMTP credentials. Enable Gmail and notifications in `config.yaml`
after the matching credentials are configured.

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

Set `sources.gmail.enabled: true` in `config.yaml` after the OAuth client file is
in place.

## Email Notifications

Fill in the SMTP and notification email values in `.env`, then set
`notifications.enabled: true` in `config.yaml`.

## Commands

```bash
python main.py run-once
python main.py list-recent
python main.py test-notification
```

## Cron

```cron
*/30 * * * * cd /Users/carlosdalmeida/wine-deal-scorer && /Users/carlosdalmeida/wine-deal-scorer/.venv/bin/python main.py run-once >> logs/wine_agent.log 2>&1
```
