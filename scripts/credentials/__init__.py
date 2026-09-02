"""凭证管理 — 中心化凭证库共享 API。"""

import sys

# Windows GBK 控制台无法编码 emoji/部分中文提示，统一按 UTF-8 输出（本包仅被 CLI 场景导入）
for _stream in (sys.stdout, sys.stderr):
    if _stream and _stream.encoding and _stream.encoding.lower() not in ("utf-8", "utf8"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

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
