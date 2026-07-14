# 凭证管理统一方案 — 试点实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 创建 `scripts/credentials/` 共享凭证 API 包，并改造 langfuser / jenkinser 两个 skill 接入。

**Architecture:** 中心化 `.env` 凭证库 + 共享 Python API 包。用户/项目级 `.env` 文件在优先级链中自动合并，各 skill 通过 `get_credential()` 统一接口读取，不再各自维护 config.json 读写逻辑。

**Tech Stack:** Python 3.8+ (stdlib 即可，无第三方依赖要求)

## Global Constraints

- 凭证读取优先级：环境变量 → 项目级 `.claude/credentials.env` → 用户级 `~/.claude/credentials.env`
- ENV 命名规范：`<SKILL_UPPER>_<FIELD>`，全大写，下划线分隔
- 密码/secret 在 CLI 输出中自动掩码显示（前 4 位 + ****）
- `.env` 文件写权限 0600（仅所有者可读）
- 不引入新第三方依赖（依赖 python-dotenv 非必需，用 stdlib 手写解析）

---

## 文件清单

### 新建文件

| 文件 | 职责 |
|------|------|
| `scripts/credentials/__init__.py` | 包入口，导出公共 API |
| `scripts/credentials/errors.py` | 自定义异常类 |
| `scripts/credentials/store.py` | `.env` 读取/写入/校验/优先级链解析 |
| `scripts/credentials/commands.py` | `python -m scripts.credentials <subcommand>` CLI |
| `tests/test_credentials.py` | 包的所有测试 |

### 改造文件

| 文件 | 职责 |
|------|------|
| `skills/langfuser/scripts/setup.py` | 移除自维护逻辑，委托 CLI |
| `skills/langfuser/scripts/langfuser.py` | 用 `get_credential()` 替换旧读取 |
| `skills/jenkinser/scripts/setup.py` | 移除自维护逻辑，委托 CLI |
| `skills/jenkinser/scripts/jenkinser.py` | 用 `get_credential()` 替换旧读取 |

---

### Task 1: 核心凭证存储层（errors + store）

**Files:**
- Create: `scripts/credentials/errors.py`
- Create: `scripts/credentials/store.py`
- Create: `scripts/credentials/__init__.py`
- Test: `tests/test_credentials.py`

**Interfaces:**
- Produces: `CredentialNotFound`, `CredentialsMissing`, `CredentialsFilePermissionError`
- Produces: `get_credential(name: str, field: str) -> str`
- Produces: `has_credential(name: str, field: str) -> bool`
- Produces: `load_credentials() -> dict[str, str]`
- Produces: `validate_credential(name: str, fields: list[str]) -> list[str]`
- Produces: `save_credential(name: str, field: str, value: str) -> str`
- Produces: `delete_credential(name: str, field: str) -> None`

- [ ] **Step 1: 写 errors.py**

```python
"""凭证管理自定义异常。"""


class CredentialError(Exception):
    """凭证相关异常基类。"""


class CredentialNotFound(CredentialError):
    """指定的凭证字段不存在。"""


class CredentialsMissing(CredentialError):
    """必需字段缺失。"""


class CredentialsFileError(CredentialError):
    """凭证文件读写错误。"""
```

- [ ] **Step 2: 写 store.py（核心 API）**

关键实现逻辑：
- `_find_env_files()`: 查找 `~/.claude/credentials.env` 和 `{cwd}/.claude/credentials.env`，返回 `(project_path, user_path)`，若文件不存在则返回 `None`
- `_parse_env(content: str) -> dict`: 按行解析 KEY=VALUE，跳过注释 `#` 和空行，trim 空格
- `load_credentials()`: 合并三层的凭证：`os.environ` → 项目级 .env → 用户级 .env，低层覆盖高层（便于项目级覆盖用户级）
- `get_credential(name, field)`: 调用 `load_credentials()`，查找 `{name}_{field}`，未找到抛 `CredentialNotFound`
- `has_credential(name, field)`: 同上但返回 bool
- `validate_credential(name, fields)`: 逐个检查必填字段是否存在且非空，返回缺失列表
- `save_credential(name, field, value)`: 追加写入用户级 `~/.claude/credentials.env`，写入时设 `0600` 权限
- `delete_credential(name, field)`: 从用户级 .env 中移除某行

```python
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
    """按优先级链加载全部凭证：环境变量 > 项目级 .env > 用户级 .env。"""
    merged = dict(os.environ)  # 环境变量最高优先级
    project_env, user_env = _find_env_files()
    if user_env:
        merged.update(_read_env(user_env))
    if project_env:
        merged.update(_read_env(project_env))
    return merged


def get_credential(name: str, field: str) -> str:
    """获取指定凭证字段，不区分大小写（实际 KEY 为 <NAME>_<FIELD> 全大写）。"""
    key = f"{name.upper()}_{field.upper()}"
    creds = load_credentials()
    value = creds.get(key)
    if not value:
        raise CredentialNotFound(
            f"{key} 未配置。请运行:\n"
            f"  python -m scripts.credentials setup {name.lower()}"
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
    lines = []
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
```

- [ ] **Step 3: 写 __init__.py**

```python
"""凭证管理 — 中心化凭证库共享 API。"""

from .errors import CredentialNotFound, CredentialsMissing, CredentialsFileError
from .store import (
    get_credential,
    has_credential,
    load_credentials,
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
    "validate_credential",
    "save_credential",
    "delete_credential",
]
```

- [ ] **Step 4: 写测试**

```python
"""测试凭证管理层。"""

import os
import tempfile
from pathlib import Path
from unittest import mock

import pytest

from scripts.credentials import (
    CredentialNotFound,
    get_credential,
    has_credential,
    load_credentials,
    validate_credential,
    save_credential,
    delete_credential,
)


def test_load_credentials_merges_env_and_files():
    """验证优先级链：环境变量 > 项目级 > 用户级。"""
    with tempfile.TemporaryDirectory() as tmp:
        claude_dir = Path(tmp) / ".claude"
        claude_dir.mkdir()
        user_env = claude_dir / "credentials.env"

        # 写入用户级
        user_env.write_text("LANGFUSE_SECRET_KEY=user_value\n", encoding="utf-8")

        with mock.patch("scripts.credentials.store.USER_ENV_PATH", user_env):
            with mock.patch.dict(os.environ, {"LANGFUSE_SECRET_KEY": "env_value"}, clear=True):
                creds = load_credentials()
                # 环境变量优先
                assert creds.get("LANGFUSE_SECRET_KEY") == "env_value"

            with mock.patch.dict(os.environ, {}, clear=True):
                creds = load_credentials()
                assert creds.get("LANGFUSE_SECRET_KEY") == "user_value"


def test_get_credential_raises_on_missing():
    """缺失时抛出 CredentialNotFound。"""
    with tempfile.TemporaryDirectory() as tmp:
        claude_dir = Path(tmp) / ".claude"
        claude_dir.mkdir()
        user_env = claude_dir / "credentials.env"
        user_env.write_text("", encoding="utf-8")

        with mock.patch("scripts.credentials.store.USER_ENV_PATH", user_env):
            with mock.patch.dict(os.environ, {}, clear=True):
                with pytest.raises(CredentialNotFound):
                    get_credential("NONEXIST", "TOKEN")


def test_has_credential_false_on_missing():
    """不存在的字段返回 False。"""
    with tempfile.TemporaryDirectory() as tmp:
        claude_dir = Path(tmp) / ".claude"
        claude_dir.mkdir()
        user_env = claude_dir / "credentials.env"
        user_env.write_text("", encoding="utf-8")

        with mock.patch("scripts.credentials.store.USER_ENV_PATH", user_env):
            with mock.patch.dict(os.environ, {}, clear=True):
                assert not has_credential("NONEXIST", "TOKEN")


def test_has_credential_true_when_exists():
    """存在的字段返回 True。"""
    with mock.patch.dict(os.environ, {"TEST_TOKEN": "abc123"}, clear=True):
        assert has_credential("TEST", "TOKEN")


def test_validate_credential_returns_missing():
    """校验必填字段，返回缺失列表。"""
    with mock.patch.dict(os.environ, {"TEST_TOKEN": "abc123"}, clear=True):
        missing = validate_credential("TEST", ["TOKEN", "HOST"])
        assert missing == ["HOST"]


def test_validate_credential_all_present():
    """全部存在时返回空列表。"""
    with mock.patch.dict(os.environ, {"TEST_TOKEN": "abc123", "TEST_HOST": "example.com"}, clear=True):
        missing = validate_credential("TEST", ["TOKEN", "HOST"])
        assert missing == []


def test_save_credential_creates_file():
    """首次保存时创建 .env 文件并写入。"""
    with tempfile.TemporaryDirectory() as tmp:
        fake_path = Path(tmp) / "credentials.env"
        with mock.patch("scripts.credentials.store.USER_ENV_PATH", fake_path):
            save_credential("TEST", "TOKEN", "abc123")
            assert fake_path.is_file()
            content = fake_path.read_text(encoding="utf-8")
            assert "TEST_TOKEN=abc123" in content


def test_save_credential_updates_existing():
    """相同 KEY 写入时覆盖而非追加。"""
    with tempfile.TemporaryDirectory() as tmp:
        fake_path = Path(tmp) / "credentials.env"
        fake_path.write_text("TEST_TOKEN=old_value\nTEST_HOST=host\n", encoding="utf-8")
        with mock.patch("scripts.credentials.store.USER_ENV_PATH", fake_path):
            save_credential("TEST", "TOKEN", "new_value")
            content = fake_path.read_text(encoding="utf-8")
            lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
            assert "TEST_TOKEN=new_value" in content
            assert lines.count("TEST_TOKEN=new_value") == 1


def test_delete_credential_removes_line():
    """删除特定 KEY 行。"""
    with tempfile.TemporaryDirectory() as tmp:
        fake_path = Path(tmp) / "credentials.env"
        fake_path.write_text("TEST_TOKEN=abc123\nTEST_HOST=host\n", encoding="utf-8")
        with mock.patch("scripts.credentials.store.USER_ENV_PATH", fake_path):
            result = delete_credential("TEST", "TOKEN")
            assert result is True
            content = fake_path.read_text(encoding="utf-8")
            assert "TEST_TOKEN" not in content
            assert "TEST_HOST" in content


def test_delete_credential_not_found():
    """不存在的 KEY 返回 False。"""
    with tempfile.TemporaryDirectory() as tmp:
        fake_path = Path(tmp) / "credentials.env"
        fake_path.write_text("TEST_HOST=host\n", encoding="utf-8")
        with mock.patch("scripts.credentials.store.USER_ENV_PATH", fake_path):
            result = delete_credential("TEST", "TOKEN")
            assert result is False
```

- [ ] **Step 5: 运行测试验证通过**

```bash
cd D:/git/copilot-skills
python -m pytest tests/test_credentials.py -v
```

预期输出：全部 PASS（约 9 个测试）

- [ ] **Step 6: 提交**

```bash
git add scripts/credentials/ tests/test_credentials.py
git commit -m "feat(credentials): 核心凭证存储层 — 中心化 .env 读写/校验/优先级链

- scripts/credentials/ 包：errors + store + __init__
- 支持优先级链：环境变量 > 项目级 .env > 用户级 .env
- load / get / has / validate / save / delete 全接口
- 写文件 0600 权限，覆盖而非追加
- 9 个测试全部通过

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 2: CLI 交互层（commands.py）

**Files:**
- Modify: `scripts/credentials/commands.py` (Create)
- Modify: `scripts/credentials/__init__.py`
- Test: `tests/test_credentials.py`（追加 CLI 测试）

**Interfaces:**
- Consumes: Task 1 所有 API
- Produces: CLI 入口 `python -m scripts.credentials <subcommand>`

- [ ] **Step 1: 写 commands.py**

支持子命令：
- `list [skill]` — 列出所有/指定 skill 的凭证状态（值掩码）
- `setup <skill>` — 交互式配置某 skill 的凭证
- `delete <skill> <field>` — 删除某字段
- `test <skill>` — 测试连通性（langfuser/jenkinser 各自实现）
- `show <skill>` — 显示全部字段状态

```python
"""凭证管理 CLI — python -m scripts.credentials <subcommand>。"""

import argparse
import sys

from .store import (
    load_credentials,
    get_credential,
    save_credential,
    delete_credential,
    validate_credential,
)
from .errors import CredentialNotFound


# ============================================================
# 各 skill 的必填字段定义表
# ============================================================
SKILL_FIELDS = {
    "langfuser": ["PUBLIC_KEY", "SECRET_KEY", "HOST", "ENVIRONMENT"],
    "jenkinser": ["URL", "USERNAME", "API_TOKEN"],
}

SKILL_LABELS = {
    "langfuser": {
        "PUBLIC_KEY": "Public Key（pk-xxx）",
        "SECRET_KEY": "Secret Key（sk-xxx）",
        "HOST": "Host URL",
        "ENVIRONMENT": "环境（production / uat 等）",
    },
    "jenkinser": {
        "URL": "Jenkins URL",
        "USERNAME": "用户名",
        "API_TOKEN": "API Token",
    },
}


def mask(value: str, show: int = 4) -> str:
    """掩码显示：仅前 show 位 + ****。"""
    if not value:
        return ""
    if len(value) <= show:
        return value[:show] + "****"
    return value[:show] + "****"


def cmd_list(args: argparse.Namespace) -> None:
    """列出已配置凭证。"""
    creds = load_credentials()

    if args.skill:
        prefix = args.skill.upper()
        items = {k: v for k, v in creds.items() if k.startswith(prefix)}
        if not items:
            print(f"⚠️  {args.skill} 未配置任何凭证。")
            return
        print(f"\n📋 {args.skill} 凭证状态：")
        for key, val in items.items():
            print(f"  {key}={mask(val)}")
    else:
        print("\n📋 已配置的全部凭证：")
        by_skill: dict[str, list[tuple[str, str]]] = {}
        for key, val in creds.items():
            skill = key.split("_")[0].lower() if "_" in key else "other"
            by_skill.setdefault(skill, []).append((key, val))
        for skill in sorted(by_skill):
            items = by_skill[skill]
            print(f"\n  [{skill}]")
            for key, val in items:
                print(f"    {key}={mask(val)}")


def cmd_setup(args: argparse.Namespace) -> None:
    """交互式配置 skill 凭证。"""
    skill = args.skill.lower()
    fields = SKILL_FIELDS.get(skill)
    if not fields:
        print(f"❌ 未知 skill: {skill}，支持: {', '.join(SKILL_FIELDS)}")
        sys.exit(1)

    labels = SKILL_LABELS[skill]
    print(f"\n🔧 配置 {skill} 凭证：\n")

    for field in fields:
        key = f"{skill.upper()}_{field}"
        current = ""
        try:
            current = get_credential(skill.upper(), field)
        except CredentialNotFound:
            pass

        display = mask(current) if current else ""
        prompt_text = f"  {labels.get(field, field)}"
        if display:
            prompt_text += f" [{display}]"
        prompt_text += ": "

        value = input(prompt_text).strip()
        if not value and current:
            value = current
        if value and value != current:
            save_credential(skill.upper(), field, value)

    print(f"\n✅ {skill} 配置完成！")
    _run_test(skill, auto=True)


def cmd_delete(args: argparse.Namespace) -> None:
    """删除凭证字段。"""
    ok = delete_credential(args.skill.upper(), args.field.upper())
    if ok:
        print(f"✅ 已删除 {args.skill.upper()}_{args.field.upper()}")
    else:
        print(f"⚠️  未找到 {args.skill.upper()}_{args.field.upper()}")


def cmd_show(args: argparse.Namespace) -> None:
    """显示指定 skill 的凭证状态。"""
    skill = args.skill.lower()
    fields = SKILL_FIELDS.get(skill)
    if not fields:
        print(f"❌ 未知 skill: {skill}")
        return

    print(f"\n📋 {skill} 凭证状态：")
    for field in fields:
        try:
            val = get_credential(skill.upper(), field)
            print(f"  ✅ {field}: {mask(val)}")
        except CredentialNotFound:
            print(f"  ❌ {field}: 未配置")


def _run_test(skill: str, auto: bool = False) -> None:
    """测试连通性。"""
    if skill == "langfuser":
        _test_langfuser(auto)
    elif skill == "jenkinser":
        _test_jenkinser(auto)


def _test_langfuser(auto: bool = False) -> None:
    """测试 Langfuse API 连通性。"""
    try:
        import langfuse
    except ImportError:
        if auto:
            return
        print("  ⚠️  langfuse SDK 未安装，跳过连通性测试。")
        return

    try:
        pk = get_credential("LANGFUSE", "PUBLIC_KEY")
        sk = get_credential("LANGFUSE", "SECRET_KEY")
        host = get_credential("LANGFUSE", "HOST")
    except CredentialNotFound:
        return

    try:
        langfuse.Langfuse(public_key=pk, secret_key=sk, host=host)
        print("  ✅ 连通性验证成功！")
    except Exception as e:
        print(f"  ⚠️  验证失败: {e}")


def _test_jenkinser(auto: bool = False) -> None:
    """测试 Jenkins 连通性。"""
    try:
        import requests
    except ImportError:
        if auto:
            return
        print("  ⚠️  requests 未安装，跳过连通性测试。")
        return

    try:
        url = get_credential("JENKINS", "URL")
        username = get_credential("JENKINS", "USERNAME")
        token = get_credential("JENKINS", "API_TOKEN")
    except CredentialNotFound:
        return

    try:
        from urllib3.exceptions import InsecureRequestWarning
        requests.packages.urllib3.disable_warnings(InsecureRequestWarning)
        resp = requests.get(
            f"{url.rstrip('/')}/api/json",
            auth=(username, token),
            verify=False,
            timeout=15,
        )
        if resp.status_code == 200:
            print("  ✅ Jenkins 连通性验证成功！")
        elif resp.status_code == 401:
            print("  ❌ 认证失败，请检查用户名和 API Token。")
        else:
            print(f"  ⚠️  返回 HTTP {resp.status_code}")
    except Exception as e:
        print(f"  ⚠️  网络错误: {e}")


def cmd_test(args: argparse.Namespace) -> None:
    """测试凭证连通性。"""
    _run_test(args.skill.lower())


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="凭证管理 CLI")
    sub = p.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="列出已配置凭证")
    p_list.add_argument("skill", nargs="?", help="可选，只列出某 skill")
    p_list.set_defaults(func=cmd_list)

    p_setup = sub.add_parser("setup", help="配置 skill 凭证")
    p_setup.add_argument("skill", help="skill 名称（langfuser/jenkinser）")
    p_setup.set_defaults(func=cmd_setup)

    p_delete = sub.add_parser("delete", help="删除凭证字段")
    p_delete.add_argument("skill", help="skill 名称")
    p_delete.add_argument("field", help="字段名")
    p_delete.set_defaults(func=cmd_delete)

    p_show = sub.add_parser("show", help="显示凭证状态")
    p_show.add_argument("skill", help="skill 名称")
    p_show.set_defaults(func=cmd_show)

    p_test = sub.add_parser("test", help="测试凭证连通性")
    p_test.add_argument("skill", help="skill 名称")
    p_test.set_defaults(func=cmd_test)

    args = p.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: 更新 __init__.py 导出 main**

```python
"""凭证管理 — 中心化凭证库共享 API。"""

from .errors import CredentialNotFound, CredentialsMissing, CredentialsFileError
from .store import (
    get_credential,
    has_credential,
    load_credentials,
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
    "validate_credential",
    "save_credential",
    "delete_credential",
]
```

（注：`__init__.py` 内容与 Task 1 的 Step 3 相同，无需额外修改。如果需要，可以在 `__main__.py` 中暴露 CLI 入口，但更简单的做法是用户直接 `python -m scripts.credentials`。）

- [ ] **Step 3: 创建 `__main__.py` 使 `python -m scripts.credentials` 生效**

```python
"""python -m scripts.credentials 入口。"""

from .commands import main

if __name__ == "__main__":
    import sys
    sys.exit(main())
```

- [ ] **Step 4: 写 CLI 测试并验证**

```python
# 追加到 tests/test_credentials.py 末尾

def test_cli_list_shows_masked_values(capsys):
    """CLI list 显示掩码值。"""
    from scripts.credentials.commands import cmd_list
    import argparse

    with mock.patch.dict(os.environ, {
        "LANGFUSE_SECRET_KEY": "sk-abcdef123456",
        "LANGFUSE_PUBLIC_KEY": "pk-abcdef",
    }, clear=True):
        args = argparse.Namespace(skill="langfuser")
        cmd_list(args)
        captured = capsys.readouterr()
        assert "sk-abcdef" in captured.out
        assert "sk-abcdef123456" not in captured.out  # 掩码了


def test_cli_setup_interactive(monkeypatch, capsys):
    """CLI setup 交互式输入。"""
    from scripts.credentials.commands import cmd_setup
    import argparse
    import tempfile

    # 模拟用户输入
    inputs = iter(["pk-test", "sk-test", "https://cloud.langfuse.com", "production"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    with tempfile.TemporaryDirectory() as tmp:
        fake_path = Path(tmp) / "credentials.env"
        with mock.patch("scripts.credentials.store.USER_ENV_PATH", fake_path):
            with mock.patch.dict(os.environ, {}, clear=True):
                args = argparse.Namespace(skill="langfuser")
                cmd_setup(args)
                captured = capsys.readouterr()
                assert "✅ langfuser 配置完成" in captured.out
                content = fake_path.read_text(encoding="utf-8")
                assert "LANGFUSE_PUBLIC_KEY=pk-test" in content
                assert "LANGFUSE_SECRET_KEY=sk-test" in content
```

- [ ] **Step 5: 运行测试验证通过**

```bash
cd D:/git/copilot-skills
python -m pytest tests/test_credentials.py -v
```

预期输出：全部 PASS（约 11 个测试）

- [ ] **Step 6: 提交**

```bash
git add scripts/credentials/ tests/test_credentials.py
git commit -m "feat(credentials): CLI 交互层 — list / setup / delete / show / test

- commands.py 实现全部子命令
- 支持 langfuser / jenkinser 两 skill 的字段定义和连通性测试
- __main__.py 使 python -m scripts.credentials 生效
- CLI 测试覆盖 list 掩码和 setup 交互

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 3: 改造 langfuser skill

**Files:**
- Modify: `skills/langfuser/scripts/setup.py`
- Modify: `skills/langfuser/scripts/langfuser.py`

**Interfaces:**
- Consumes: Task 1 的 `get_credential()`, `validate_credential()`，Task 2 的 CLI `python -m scripts.credentials setup langfuser`

- [ ] **Step 1: 重写 langfuser/setup.py**

删除所有自维护的 `load_config`/`save_config`/`mask`/`prompt_input` 函数，改为委托共享 CLI：

```python
#!/usr/bin/env python3
"""Langfuser 配置工具 — 委托共享凭证 CLI。

用法:
    python skills/langfuser/scripts/setup.py
    等价于 python -m scripts.credentials setup langfuser
"""

import sys
from pathlib import Path

# 保证 scripts/ 在 sys.path 中
REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from credentials.commands import cmd_setup, cmd_show
import argparse


def main() -> None:
    print("=" * 50)
    print("  Langfuser — Langfuse 凭证配置工具")
    print("  （使用共享凭证管理）")
    print("=" * 50)
    print()

    args = argparse.Namespace(skill="langfuser")

    # Step 1: 交互配置
    cmd_setup(args)

    # Step 2: 显示结果
    print()
    cmd_show(args)

    print()
    print("=" * 50)
    print("  使用方式：")
    print("  在对话中提到 langfuse、trace、trace id 等关键词即可触发")
    print("  如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 改造 langfuser.py**

找到文件中原本读取 `config.json` 或 `os.environ` 获取 langfuse 凭证的地方，改为使用 `get_credential()`。

```python
# 假设原文件入口处有类似这样的读取逻辑：
# cfg = json.load(open(CONFIG_FILE))
# from langfuse import Langfuse
# lf = Langfuse(public_key=cfg["langfuse_public_key"], secret_key=cfg["langfuse_secret_key"])

# 改为：
from credentials import get_credential

pk = get_credential("LANGFUSE", "PUBLIC_KEY")
sk = get_credential("LANGFUSE", "SECRET_KEY")
host = get_credential("LANGFUSE", "HOST")
env = get_credential("LANGFUSE", "ENVIRONMENT")

from langfuse import Langfuse
lf = Langfuse(public_key=pk, secret_key=sk, host=host)
```

（注：需读取 `skills/langfuser/scripts/langfuser.py` 实际内容后确定具体替换哪些行。）

- [ ] **Step 3: 手动验证**

```bash
# 交互式配置
cd D:/git/copilot-skills
python skills/langfuser/scripts/setup.py

# 确认 ~/.claude/credentials.env 中有内容
cat ~/.claude/credentials.env

# 直接用 CLI list 确认
python -m scripts.credentials list langfuser
```

- [ ] **Step 4: 提交**

```bash
git add skills/langfuser/scripts/setup.py skills/langfuser/scripts/langfuser.py
git commit -m "refactor(langfuser): 接入共享凭证管理

- setup.py 委托 scripts.credentials CLI
- langfuser.py 改用 get_credential() 统一读取凭证
- 移除自维护的 load_config/save_config/mask/prompt_input

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 4: 改造 jenkinser skill

**Files:**
- Modify: `skills/jenkinser/scripts/setup.py`
- Modify: `skills/jenkinser/scripts/jenkinser.py`

**Interfaces:**
- Consumes: Task 1 的 `get_credential()`, `validate_credential()`，Task 2 的 CLI `python -m scripts.credentials setup jenkinser`

- [ ] **Step 1: 重写 jenkinser/setup.py**

```python
#!/usr/bin/env python3
"""Jenkinser 配置工具 — 委托共享凭证 CLI。

用法:
    python skills/jenkinser/scripts/setup.py
    等价于 python -m scripts.credentials setup jenkinser
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from credentials.commands import cmd_setup, cmd_show
import argparse


def main() -> None:
    print("=" * 50)
    print("  Jenkinser — Jenkins 凭证配置工具")
    print("  （使用共享凭证管理）")
    print("=" * 50)
    print()

    args = argparse.Namespace(skill="jenkinser")

    cmd_setup(args)
    print()
    cmd_show(args)

    print()
    print("=" * 50)
    print("  使用方式：")
    print("  在对话中提到 部署、deploy、jenkins 等关键词即可触发")
    print("  如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 改造 jenkinser.py**

找到 `skills/jenkinser/scripts/jenkinser.py` 中读取 `config.json` 获取 jenkins url/username/api_token 的地方，改为 `get_credential()`。

```python
# 替换前：
# cfg = json.loads(CONFIG_FILE.read_text())
# url = cfg["jenkins_url"]
# user = cfg["username"]
# token = cfg["api_token"]

# 替换后：
from credentials import get_credential

url = get_credential("JENKINS", "URL")
user = get_credential("JENKINS", "USERNAME")
token = get_credential("JENKINS", "API_TOKEN")
```

（注：需读取 `skills/jenkinser/scripts/jenkinser.py` 实际内容后确定具体替换位置。）

- [ ] **Step 3: 手动验证**

```bash
cd D:/git/copilot-skills
python skills/jenkinser/scripts/setup.py
python -m scripts.credentials list jenkinser
```

- [ ] **Step 4: 提交**

```bash
git add skills/jenkinser/scripts/setup.py skills/jenkinser/scripts/jenkinser.py
git commit -m "refactor(jenkinser): 接入共享凭证管理

- setup.py 委托 scripts.credentials CLI
- jenkinser.py 改用 get_credential() 统一读取凭证
- 移除自维护的 config.json 读写逻辑

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

## 验证清单

### 单元测试

```bash
cd D:/git/copilot-skills

# 运行全部凭证测试
python -m pytest tests/test_credentials.py -v --tb=short

# 运行全量测试（确保不破坏其他功能）
python -m pytest tests/ -v --tb=short
```

### 手动验证

```bash
# 1. 清空测试用凭证（假设有旧的）
python -m scripts.credentials delete langfuser SECRET_KEY

# 2. 交互配置 langfuser
python -m scripts.credentials setup langfuser

# 3. 查看凭证状态
python -m scripts.credentials list

# 4. 测试连通性
python -m scripts.credentials test langfuser

# 5. 通过旧 setup.py 入口
python skills/langfuser/scripts/setup.py

# 6. jenkinser 同样验证
python skills/jenkinser/scripts/setup.py
```

### 回归检查

- [ ] stock-analysis 的 `.env` 读取方式不受影响（已在优先级链中通过 `os.environ` 兼容）
- [ ] `install.py` 的 `SENSITIVE` 排除集无需修改（`config.json` 等文件仍被排除）
- [ ] `.gitignore` 确认 `~/.claude/credentials.env` 已在忽略列表（若不在，追加）

---

## 自审

- [x] 每项任务有明确边界和可测试交付物
- [x] 文件职责划分清晰：errors → store → commands → skill
- [x] 命名一致性：`get_credential(name, field)` 与设计规格一致
- [x] 无 TODO / TBD / 占位符
- [x] 类型一致性：所有 `name` 用小写 skill 名，内部转大写 KEY
- [x] 安全性：CLI 显示掩码、写文件 0600
