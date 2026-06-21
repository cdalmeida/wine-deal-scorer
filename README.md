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
Gmail OAuth. Enable Gmail intake or notifications in `config.yaml` after the
OAuth client is configured.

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

The OAuth consent screen must allow both required scopes:

```text
https://www.googleapis.com/auth/gmail.readonly
https://www.googleapis.com/auth/gmail.send
```

Set `sources.gmail.enabled: true` in `config.yaml` after the OAuth client file is
in place to enable Gmail intake.

## Gmail Notifications

The app uses the same Google OAuth client for Gmail intake and notification
delivery. Alerts are sent from the authenticated Gmail account back to itself.
No SMTP credentials or Gmail app password are required.

To enable delivery, set both notification values in `config.yaml`:

```yaml
notifications:
  enabled: true
  channel: gmail
```

If `credentials/gmail_token.json` was created with only the older
`gmail.readonly` scope, preserve it as a backup and start a new authorization:

```bash
mv credentials/gmail_token.json credentials/gmail_token.readonly.backup.json
.venv/bin/python main.py test-notification
```

The browser consent flow requests `gmail.readonly` and `gmail.send`, then
recreates `credentials/gmail_token.json`. The command sends a test alert from
the authenticated Gmail account to the same account.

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
