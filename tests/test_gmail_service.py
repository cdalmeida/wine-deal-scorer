import json
import stat

import pytest

from wine_deal_scorer.gmail_service import (
    GMAIL_SCOPES,
    GmailAuthorizationError,
    GmailServiceProvider,
    _write_private_token,
)


class FakeCredentials:
    def __init__(
        self,
        *,
        valid=True,
        expired=False,
        refresh_token=None,
        has_required_scopes=True,
    ):
        self.valid = valid
        self.expired = expired
        self.refresh_token = refresh_token
        self.has_required_scopes = has_required_scopes
        self.refresh_requests = []

    def has_scopes(self, scopes):
        assert scopes == GMAIL_SCOPES
        return self.has_required_scopes

    def refresh(self, request):
        self.refresh_requests.append(request)
        self.valid = True

    def to_json(self):
        return json.dumps({"scopes": GMAIL_SCOPES})


def test_gmail_scopes_include_exactly_readonly_and_send():
    assert GMAIL_SCOPES == [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.send",
    ]


def test_provider_builds_and_caches_service(tmp_path):
    token_path = tmp_path / "credentials" / "gmail_token.json"
    token_path.parent.mkdir()
    token_path.write_text("{}", encoding="utf-8")
    credentials = FakeCredentials()
    built = []
    service = object()

    def build_service(name, version, *, credentials, cache_discovery):
        built.append((name, version, credentials, cache_discovery))
        return service

    provider = GmailServiceProvider(
        client_secret_path=tmp_path / "client.json",
        token_path=token_path,
        credentials_loader=lambda path: credentials,
        service_builder=build_service,
    )

    first = provider.get_service()
    second = provider.get_service()

    assert first is service
    assert second is service
    assert built == [("gmail", "v1", credentials, False)]


def test_provider_rejects_token_missing_send_scope(tmp_path):
    token_path = tmp_path / "gmail_token.json"
    token_path.write_text("{}", encoding="utf-8")
    credentials = FakeCredentials(has_required_scopes=False)
    provider = GmailServiceProvider(
        client_secret_path=tmp_path / "client.json",
        token_path=token_path,
        credentials_loader=lambda path: credentials,
    )

    with pytest.raises(
        GmailAuthorizationError,
        match=r"delete .*gmail_token\.json.*reauthorize",
    ):
        provider.get_service()


def test_provider_rejects_real_readonly_only_token(tmp_path):
    token_path = tmp_path / "gmail_token.json"
    token_path.write_text(
        json.dumps(
            {
                "token": "access-token",
                "refresh_token": "refresh-token",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": "client-id",
                "client_secret": "client-secret",
                "scopes": [GMAIL_SCOPES[0]],
                "expiry": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    provider = GmailServiceProvider(
        client_secret_path=tmp_path / "client.json",
        token_path=token_path,
        service_builder=lambda *args, **kwargs: object(),
    )

    with pytest.raises(
        GmailAuthorizationError,
        match=r"delete .*gmail_token\.json.*reauthorize",
    ):
        provider.get_service()


def test_provider_refreshes_and_rewrites_token_privately(tmp_path):
    token_path = tmp_path / "credentials" / "gmail_token.json"
    token_path.parent.mkdir()
    token_path.write_text("{}", encoding="utf-8")
    token_path.chmod(0o644)
    credentials = FakeCredentials(
        valid=False,
        expired=True,
        refresh_token="refresh-token",
    )
    request = object()
    provider = GmailServiceProvider(
        client_secret_path=tmp_path / "client.json",
        token_path=token_path,
        credentials_loader=lambda path: credentials,
        request_factory=lambda: request,
        service_builder=lambda *args, **kwargs: object(),
    )

    provider.get_service()

    assert credentials.refresh_requests == [request]
    assert json.loads(token_path.read_text(encoding="utf-8"))["scopes"] == GMAIL_SCOPES
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600


def test_provider_reports_missing_client_file_before_oauth(tmp_path):
    provider = GmailServiceProvider(
        client_secret_path=tmp_path / "missing.json",
        token_path=tmp_path / "missing-token.json",
    )

    with pytest.raises(GmailAuthorizationError, match="OAuth client file not found"):
        provider.get_service()


def test_provider_runs_local_oauth_and_writes_token_privately(tmp_path):
    client_path = tmp_path / "client.json"
    client_path.write_text("{}", encoding="utf-8")
    token_path = tmp_path / "credentials" / "gmail_token.json"
    credentials = FakeCredentials()
    flow_calls = []

    class Flow:
        def run_local_server(self, *, port):
            assert port == 0
            return credentials

    def create_flow(path, scopes):
        flow_calls.append((path, scopes))
        return Flow()

    provider = GmailServiceProvider(
        client_secret_path=client_path,
        token_path=token_path,
        flow_factory=create_flow,
        service_builder=lambda *args, **kwargs: object(),
    )

    provider.get_service()

    assert flow_calls == [(str(client_path), GMAIL_SCOPES)]
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(token_path.parent.stat().st_mode) == 0o700


def test_write_private_token_uses_owner_read_write_permissions(tmp_path):
    token_path = tmp_path / "credentials" / "gmail_token.json"

    _write_private_token(token_path, '{"token": true}')

    assert token_path.read_text(encoding="utf-8") == '{"token": true}'
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(token_path.parent.stat().st_mode) == 0o700


def test_write_private_token_replaces_permissive_existing_file(tmp_path):
    token_path = tmp_path / "credentials" / "gmail_token.json"
    token_path.parent.mkdir()
    token_path.write_text('{"token": false}', encoding="utf-8")
    token_path.chmod(0o644)
    original_inode = token_path.stat().st_ino

    _write_private_token(token_path, '{"token": true}')

    assert token_path.read_text(encoding="utf-8") == '{"token": true}'
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(token_path.parent.stat().st_mode) == 0o700
    assert token_path.stat().st_ino != original_inode
