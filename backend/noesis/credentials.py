"""OS-backed credentials. Secrets never belong in research database records."""
from __future__ import annotations

import json
import re
from typing import Any


class CredentialError(ValueError):
    """A deliberately sanitized credential-storage error."""


_SAFE_BACKEND_PREFIXES = (
    "keyring.backends.Windows",
    "keyring.backends.macOS",
    "keyring.backends.SecretService",
    "keyring.backends.kwallet",
)
_SENSITIVE_HEADER = re.compile(r"auth|cookie|token|secret|password|api[-_]?key", re.I)


def validate_public_headers(headers: dict[str, str] | None) -> dict[str, str]:
    """Allow public metadata only; credential-bearing headers use SecretStore."""
    result: dict[str, str] = {}
    for name, value in (headers or {}).items():
        if _SENSITIVE_HEADER.search(name):
            raise CredentialError("Store authentication headers in secret_headers, not custom_headers.")
        if name.lower() in {"host", "content-length", "transfer-encoding", "connection"}:
            raise CredentialError("This transport header cannot be overridden.")
        if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name) or "\r" in value or "\n" in value:
            raise CredentialError("Invalid custom HTTP header.")
        result[name] = value
    return result


def _validate_secret_headers(headers: dict[str, str]) -> dict[str, str]:
    for name, value in headers.items():
        if name.lower() in {"host", "content-length", "transfer-encoding", "connection"}:
            raise CredentialError("This transport header cannot be overridden.")
        if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name) or not isinstance(value, str) or "\r" in value or "\n" in value:
            raise CredentialError("Invalid secret HTTP header.")
    return headers


class SecretStore:
    """Use an OS keyring; reject plaintext, chained, and third-party backends.

    An injected backend is supported for deterministic tests. Production calls
    resolve a known OS backend explicitly and never silently fall back to a file.
    """

    def __init__(self, service: str = "NOESIS", backend: Any = None):
        self.service = service
        self._injected_backend = backend

    def _backend(self):
        if self._injected_backend is not None:
            return self._injected_backend
        try:
            import keyring

            backend = keyring.get_keyring()
            module = type(backend).__module__
            if not module.startswith(_SAFE_BACKEND_PREFIXES):
                raise CredentialError("An OS credential store is required. No plaintext fallback is permitted.")
            return backend
        except CredentialError:
            raise
        except Exception:
            raise CredentialError("The OS credential store is unavailable. Install keyring and unlock your system keychain.") from None

    def get(self, provider_id: str) -> dict[str, Any]:
        try:
            raw = self._backend().get_password(self.service, provider_id)
            if not raw:
                return {"api_key": "", "headers": {}}
            value = json.loads(raw)
            if not isinstance(value, dict) or not isinstance(value.get("headers", {}), dict):
                raise ValueError
            return {"api_key": str(value.get("api_key", "")), "headers": _validate_secret_headers(value.get("headers", {}))}
        except CredentialError:
            raise
        except Exception:
            raise CredentialError("Could not read this provider's OS credential. Re-enter the credential in Settings.") from None

    def set(self, provider_id: str, api_key: str | None = None, secret_headers: dict[str, str] | None = None) -> None:
        if not provider_id:
            raise CredentialError("A provider ID is required for credential storage.")
        if api_key is not None and ("\r" in api_key or "\n" in api_key):
            raise CredentialError("API keys cannot contain line breaks.")
        try:
            values = self.get(provider_id)
            if api_key is not None:
                values["api_key"] = api_key
            if secret_headers is not None:
                values["headers"] = _validate_secret_headers(dict(secret_headers))
            self._backend().set_password(self.service, provider_id, json.dumps(values))
        except CredentialError:
            raise
        except Exception:
            raise CredentialError("Could not save the credential in the OS credential store.") from None

    def has(self, provider_id: str) -> bool:
        try:
            return bool(self.get(provider_id)["api_key"])
        except CredentialError:
            return False

    def delete(self, provider_id: str) -> None:
        try:
            backend = self._backend()
            if backend.get_password(self.service, provider_id) is not None:
                backend.delete_password(self.service, provider_id)
        except CredentialError:
            raise
        except Exception:
            raise CredentialError("Could not remove the credential from the OS credential store.") from None
