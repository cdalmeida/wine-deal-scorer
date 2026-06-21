from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build


GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]


class GmailAuthorizationError(RuntimeError):
    pass


class GmailServiceProvider:
    def __init__(
        self,
        client_secret_path: Path,
        token_path: Path,
        *,
        credentials_loader: Callable[[str], Any] = (
            Credentials.from_authorized_user_file
        ),
        flow_factory: Callable[..., Any] = InstalledAppFlow.from_client_secrets_file,
        request_factory: Callable[[], Any] = Request,
        service_builder: Callable[..., Any] = build,
    ):
        self.client_secret_path = client_secret_path
        self.token_path = token_path
        self.credentials_loader = credentials_loader
        self.flow_factory = flow_factory
        self.request_factory = request_factory
        self.service_builder = service_builder
        self._service: Any | None = None

    def get_service(self) -> Any:
        if self._service is None:
            credentials = self._load_credentials()
            self._service = self.service_builder(
                "gmail",
                "v1",
                credentials=credentials,
                cache_discovery=False,
            )
        return self._service

    def _load_credentials(self) -> Any:
        credentials = None
        if self.token_path.exists():
            credentials = self.credentials_loader(str(self.token_path))
            if not credentials.has_scopes(GMAIL_SCOPES):
                raise GmailAuthorizationError(
                    f"{self.token_path} is missing required Gmail scopes; "
                    f"delete {self.token_path} and run the command again to reauthorize"
                )

        if credentials is not None and credentials.valid:
            return credentials

        if (
            credentials is not None
            and credentials.expired
            and credentials.refresh_token
        ):
            credentials.refresh(self.request_factory())
        else:
            if not self.client_secret_path.exists():
                raise GmailAuthorizationError(
                    f"OAuth client file not found: {self.client_secret_path}"
                )
            flow = self.flow_factory(str(self.client_secret_path), GMAIL_SCOPES)
            credentials = flow.run_local_server(port=0)

        _write_private_token(self.token_path, credentials.to_json())
        return credentials


def _write_private_token(token_path: Path, token_json: str) -> None:
    should_chmod_parent = (
        not token_path.parent.exists() or token_path.parent.name == "credentials"
    )
    token_path.parent.mkdir(parents=True, exist_ok=True)
    if should_chmod_parent:
        _chmod_where_possible(token_path.parent, 0o700)
    fd: int | None = None
    temp_path: Path | None = None
    try:
        fd, temp_name = tempfile.mkstemp(
            dir=token_path.parent,
            prefix=f".{token_path.name}.",
            suffix=".tmp",
        )
        temp_path = Path(temp_name)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as token_file:
            fd = None
            token_file.write(token_json)
            token_file.flush()
            os.fsync(token_file.fileno())
        os.replace(temp_path, token_path)
        temp_path = None
        _chmod_where_possible(token_path, 0o600)
        _fsync_dir_where_possible(token_path.parent)
    finally:
        if fd is not None:
            os.close(fd)
        if temp_path is not None:
            _unlink_where_possible(temp_path)


def _chmod_where_possible(path: Path, mode: int) -> None:
    try:
        path.chmod(mode)
    except OSError:
        pass


def _fsync_dir_where_possible(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _unlink_where_possible(path: Path) -> None:
    try:
        path.unlink()
    except (FileNotFoundError, OSError):
        pass
