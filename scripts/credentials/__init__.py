"""凭证管理 — 中心化凭证库共享 API。"""

from .errors import CredentialNotFound, CredentialsMissing, CredentialsFileError
from .store import (
    get_credential,
    has_credential,
    load_credentials,
    load_file_credentials,
    validate_credential,
    save_credential,
    delete_credential,
)

__all__ = [
    "CredentialNotFound",
    "CredentialsMissing",
    "CredentialsFileError",
    "get_credential",
    "has_credential",
    "load_credentials",
    "load_file_credentials",
    "validate_credential",
    "save_credential",
    "delete_credential",
]
