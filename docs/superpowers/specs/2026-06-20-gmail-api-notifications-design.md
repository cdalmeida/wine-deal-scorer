# Gmail API Notifications Design

## Objective

Replace SMTP notification delivery with Gmail API sending so the local wine deal
agent can read offers and send alerts through the same Google OAuth client. The
authenticated Gmail account is both sender and recipient by default.

This milestone changes notification delivery only. Deeper Last Bottle email
parsing remains a separate follow-up.

## Decisions

- Use Gmail API instead of SMTP.
- Request only `gmail.readonly` and `gmail.send`.
- Send notifications from the authenticated Gmail account to itself.
- Resolve the authenticated address with Gmail `users.getProfile`.
- Reuse one Gmail authentication and service-building component for intake and
  notification delivery.
- Preserve the existing retry behavior for stored offers whose notification
  failed.

## Architecture

Create a shared Gmail service module responsible for:

- OAuth scopes
- loading and refreshing the local token
- launching the desktop OAuth flow when authorization is missing
- securely replacing the local token file
- building the Gmail API service

The existing Gmail offer source and the new Gmail API notifier will depend on
this shared component rather than implementing authentication independently.

Create a `GmailApiNotifier` that:

1. obtains an authenticated Gmail service;
2. calls `users.getProfile(userId="me")` to obtain the mailbox address;
3. formats the existing wine notification subject and body;
4. constructs an RFC 2822 email with the authenticated address in both `From`
   and `To`;
5. URL-safe base64 encodes the message;
6. sends it through `users.messages.send(userId="me")`;
7. returns the existing `NotificationResult`.

The application will instantiate this notifier when notifications are enabled.
The `test-notification` command will use the same notifier and send a real test
message.

## Configuration

`config.yaml` keeps the existing notification switch:

```yaml
notifications:
  enabled: true
  channel: gmail
```

The Gmail credential paths remain in `.env`:

```text
GMAIL_CLIENT_SECRET_PATH=credentials/gmail_client_secret.json
GMAIL_TOKEN_PATH=credentials/gmail_token.json
```

SMTP host, port, username, password, sender, and recipient settings are removed
from the example environment and application configuration because Gmail API is
the supported notification channel.

## OAuth And Token Migration

The current local token was authorized with `gmail.readonly` only. Adding
`gmail.send` requires a fresh user consent flow.

The shared Gmail service will validate that loaded credentials include all
required scopes. If they do not, it will raise a clear setup error instructing
the user to remove `credentials/gmail_token.json` and run the command again.
The next run will open Google's authorization flow for both scopes and securely
write the replacement token.

The OAuth consent screen must list:

```text
https://www.googleapis.com/auth/gmail.readonly
https://www.googleapis.com/auth/gmail.send
```

No `gmail.modify`, `gmail.compose`, or Gmail add-on scopes are required.

## Error Handling

- Missing OAuth client file: return a clear setup error with the expected path.
- Token missing required scopes: instruct the user to delete the token and
  reauthorize.
- Profile lookup failure: return an unsent notification result.
- Message construction or API send failure: return an unsent notification
  result and preserve the offer for retry.
- Gmail intake failure remains isolated so Last Bottle intake can continue.

## Testing

Add unit tests for:

- shared Gmail service loading valid credentials;
- token refresh and secure token replacement;
- detection of a token missing `gmail.send`;
- Gmail notifier profile lookup;
- raw message construction and URL-safe base64 encoding;
- Gmail API `messages.send` invocation;
- API failures returning an unsent result;
- CLI `test-notification` using Gmail API;
- `run-once` selecting the Gmail notifier when notifications are enabled.

Existing Gmail parsing, database, dedupe, and orchestration tests must continue
to pass.

## Acceptance Criteria

1. No SMTP credentials or app password are needed.
2. Gmail intake continues to use read-only access.
3. Notifications use Gmail API `messages.send`.
4. Alerts are sent from the authenticated Gmail account to itself.
5. `python main.py test-notification` sends a real Gmail API test message.
6. A stale read-only token produces clear reauthorization guidance.
7. Notification failures remain retryable.
8. Tests cover shared auth, sending, errors, and CLI wiring.
