"""凭证存储层 — 中心化 .env 的读取/写入/校验/优先级链解析。"""

import os
import stat
from pathlib import Path
from typing import Optional

from .errors import CredentialNotFound, CredentialsFileError

USER_ENV_PATH = Path.home() / ".claude" / "credentials.env"


def _find_env_files() -> tuple[Optional[Path], Optional[Path]]:
    """返回 (project_env, user_env)，不存在时为 None。"""
    project_path = Path.cwd() / ".claude" / "credentials.env"
    return (
        project_path if project_path.is_file() else None,
        USER_ENV_PATH if USER_ENV_PATH.is_file() else None,
    )


def _parse_env(content: str) -> dict[str, str]:
    """解析 .env 文件内容为 dict。"""
    result = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, _, val = line.partition("=")
            result[key.strip()] = val.strip()
    return result


def _read_env(path: Path) -> dict[str, str]:
    """读取并解析单个 .env 文件。"""
    try:
        return _parse_env(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise CredentialsFileError(f"无法读取 {path}: {e}") from e


def load_credentials() -> dict[str, str]:
    """按优先级链加载全部凭证：项目级 .env > 用户级 .env > 环境变量（最高优先）。

    用于凭证查找（get/has/validate）。注意：合并了 os.environ，
    不要用于「列出凭证」展示——那会泄露进程的所有环境变量。
    展示用 load_file_credentials()。
    """
    merged = load_file_credentials()
    merged.update(dict(os.environ))  # 环境变量最高优先级，最终覆盖
    return merged


def load_file_credentials() -> dict[str, str]:
    """只加载 .env 文件中的凭证（不含进程环境变量）。

    用户级 .env < 项目级 .env。用于「列出凭证」展示，
    避免把进程里无关的 os.environ（如 ANTHROPIC_AUTH_TOKEN）误当凭证列出。
    """
    merged: dict[str, str] = {}
    _, user_env = _find_env_files()
    if user_env:
        merged.update(_read_env(user_env))
    project_env, _ = _find_env_files()
    if project_env:
        merged.update(_read_env(project_env))
    return merged


def get_credential(name: str, field: str) -> str:
    """获取指定凭证字段。"""
    key = f"{name.upper()}_{field.upper()}"
    creds = load_credentials()
    value = creds.get(key)
    if not value:
        raise CredentialNotFound(
            f"{key} 未配置。请运行:\n"
            f"  python ~/.claude/scripts/credentials_cli.py setup {name.lower()}"
        )
    return value


def has_credential(name: str, field: str) -> bool:
    """检查凭证是否存在。"""
    try:
        get_credential(name, field)
        return True
    except CredentialNotFound:
        return False


def validate_credential(name: str, fields: list[str]) -> list[str]:
    """返回缺失的字段名列表（非空即缺失）。"""
    key_prefix = name.upper()
    creds = load_credentials()
    missing = []
    for field in fields:
        key = f"{key_prefix}_{field.upper()}"
        if not creds.get(key):
            missing.append(field)
    return missing


def save_credential(name: str, field: str, value: str) -> Path:
    """保存凭证到用户级 .env（追加或更新已有行）。"""
    key = f"{name.upper()}_{field.upper()}"
    USER_ENV_PATH.parent.mkdir(parents=True, exist_ok=True)

    # 读现有内容
    lines: list[str] = []
    if USER_ENV_PATH.is_file():
        lines = USER_ENV_PATH.read_text(encoding="utf-8").splitlines(keepends=True)

    # 查找并更新已有行
    found = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(f"{key}="):
            lines[i] = f"{key}={value}\n"
            found = True
            break

    if not found:
        lines.append(f"{key}={value}\n")

    USER_ENV_PATH.write_text("".join(lines), encoding="utf-8")
    # 设 0600 权限
    USER_ENV_PATH.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return USER_ENV_PATH


def delete_credential(name: str, field: str) -> bool:
    """从用户级 .env 删除凭证行。返回是否删除成功。"""
    key = f"{name.upper()}_{field.upper()}"
    if not USER_ENV_PATH.is_file():
        return False

    lines = USER_ENV_PATH.read_text(encoding="utf-8").splitlines(keepends=True)
    new_lines = [ln for ln in lines if not ln.strip().startswith(f"{key}=")]

    if len(new_lines) == len(lines):
        return False  # 没找到

    USER_ENV_PATH.write_text("".join(new_lines), encoding="utf-8")
    return True
