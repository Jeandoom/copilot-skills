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


def test_load_credentials_loads_env_vars():
    """环境变量被加载。"""
    with mock.patch.dict(os.environ, {"MY_KEY": "my_val"}, clear=True):
        creds = load_credentials()
        assert creds.get("MY_KEY") == "my_val"


def test_load_credentials_env_overrides_file():
    """环境变量优先于 .env 文件。"""
    with tempfile.TemporaryDirectory() as tmp:
        fake_path = Path(tmp) / "credentials.env"
        fake_path.write_text("MY_KEY=file_val\n", encoding="utf-8")

        with mock.patch("scripts.credentials.store.USER_ENV_PATH", fake_path):
            with mock.patch.dict(os.environ, {"MY_KEY": "env_val"}, clear=True):
                creds = load_credentials()
                assert creds.get("MY_KEY") == "env_val"


def test_load_credentials_project_overrides_user():
    """项目级 .env 覆盖用户级。"""
    with tempfile.TemporaryDirectory() as tmp:
        claude_dir = Path(tmp) / ".claude"
        claude_dir.mkdir()
        user_env = claude_dir / "credentials.env"
        user_env.write_text("MY_KEY=user_val\n", encoding="utf-8")

        # 模拟 project env：在用户级之上，但应被 project 覆盖
        project_env = Path(tmp) / "project" / ".claude" / "credentials.env"
        project_env.parent.mkdir(parents=True)
        project_env.write_text("MY_KEY=project_val\n", encoding="utf-8")

        with mock.patch("scripts.credentials.store.USER_ENV_PATH", user_env):
            with mock.patch("scripts.credentials.store.Path.cwd", return_value=Path(tmp) / "project"):
                with mock.patch.dict(os.environ, {}, clear=True):
                    creds = load_credentials()
                    assert creds.get("MY_KEY") == "project_val"


def test_get_credential_raises_on_missing():
    """缺失时抛出 CredentialNotFound。"""
    with mock.patch.dict(os.environ, {}, clear=True):
        with pytest.raises(CredentialNotFound):
            get_credential("NONEXIST", "TOKEN")


def test_has_credential_true_when_exists():
    """存在的字段返回 True。"""
    with mock.patch.dict(os.environ, {"TEST_TOKEN": "abc123"}, clear=True):
        assert has_credential("TEST", "TOKEN") is True


def test_has_credential_false_on_missing():
    """不存在的字段返回 False。"""
    with mock.patch.dict(os.environ, {}, clear=True):
        assert has_credential("NONEXIST", "TOKEN") is False


def test_validate_credential_returns_missing():
    """校验必填字段，返回缺失列表。"""
    with mock.patch.dict(os.environ, {"TEST_TOKEN": "abc123"}, clear=True):
        missing = validate_credential("TEST", ["TOKEN", "HOST"])
        assert missing == ["HOST"]


def test_validate_credential_all_present():
    """全部存在时返回空列表。"""
    with mock.patch.dict(os.environ, {"TEST_TOKEN": "abc123", "TEST_HOST": "x.com"}, clear=True):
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
