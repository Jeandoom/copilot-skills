"""CLI 层集成测试。"""

import argparse
import io
import os
import tempfile
from pathlib import Path
from unittest import mock

import pytest

from scripts.credentials.commands import cmd_list, cmd_setup, cmd_show, cmd_delete, mask


def test_mask_hides_long_values():
    assert mask("sk-abcdef123456", show=4) == "sk-a****"
    assert mask("abcdefghijklmnop", show=4) == "abcd****"


def test_mask_shows_empty():
    assert mask("", show=4) == ""
    assert mask("ab", show=4) == "ab****"


def test_cmd_list_shows_masked_values(capsys):
    with mock.patch.dict(os.environ, {
        "LANGFUSE_SECRET_KEY": "sk-abcdef123456",
        "LANGFUSE_PUBLIC_KEY": "pk-abcdef",
    }, clear=True):
        cmd_list(argparse.Namespace(skill="langfuser"))
        captured = capsys.readouterr()
        assert "sk-a****" in captured.out
        assert "sk-abcdef123456" not in captured.out


def test_cmd_list_no_skill_shows_grouped(capsys):
    with mock.patch.dict(os.environ, {
        "LANGFUSE_SECRET_KEY": "sk-abc",
        "LANGFUSE_PUBLIC_KEY": "pk-abc",
    }, clear=True):
        cmd_list(argparse.Namespace(skill=None))
        captured = capsys.readouterr()
        assert "langfuse" in captured.out.lower()


def test_cmd_delete_unregistered_skill_exits(capsys):
    """未注册的 skill 调用 delete 应退出。"""
    from scripts.credentials.commands import cmd_delete
    with pytest.raises(SystemExit):
        cmd_delete(argparse.Namespace(skill="TEST", field="TOKEN"))


def test_cmd_delete_registered_skill_not_found(capsys):
    """已注册 skill 但字段不存在 → 输出未找到。"""
    from scripts.credentials.commands import cmd_delete
    with mock.patch.dict(os.environ, {}, clear=True):
        cmd_delete(argparse.Namespace(skill="langfuser", field="SECRET_KEY"))
    captured = capsys.readouterr()
    assert "未找到" in captured.out


def test_cmd_show_present_field(capsys):
    """测试 show 命令显示存在的字段。"""
    with mock.patch.dict(os.environ, {
        "LANGFUSE_PUBLIC_KEY": "pk-abcdef1234567890",
    }, clear=True):
        cmd_show(argparse.Namespace(skill="langfuser"))
        captured = capsys.readouterr()
        assert "PUBLIC_KEY" in captured.out
        assert "pk-a****" in captured.out
        assert "pk-abcdef1234567890" not in captured.out


def test_cmd_show_missing_field(capsys):
    """测试 show 命令显示缺失的字段。"""
    with mock.patch.dict(os.environ, {}, clear=True):
        cmd_show(argparse.Namespace(skill="langfuser"))
        captured = capsys.readouterr()
        assert "未配置" in captured.out


def test_cmd_setup_unknown_skill(capsys):
    """测试未知 skill 返回错误。"""
    import sys
    from scripts.credentials.commands import cmd_setup
    import argparse
    with pytest.raises(SystemExit):
        cmd_setup(argparse.Namespace(skill="unknown_skill"))
    captured = capsys.readouterr()
    assert "未知 skill" in captured.err or "未知 skill" in captured.out


def test_main_requires_command(capsys):
    """测试不带子命令时显示帮助。"""
    from scripts.credentials.commands import main
    with pytest.raises(SystemExit):
        main([])
