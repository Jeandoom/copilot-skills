"""slser install_sls_query.py 自检测试。"""

import importlib.util
import sys
from pathlib import Path
from unittest import mock


def _load():
    spec = importlib.util.spec_from_file_location(
        "install_sls_query",
        Path("skills/slser/scripts/install_sls_query.py"),
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_agent_table_has_five_platforms():
    m = _load()
    assert set(m.AGENT_SKILLS_DIR) == {"claude", "codex", "qoder", "qwencode", "openclaw"}


def test_codex_uses_agents_dir_not_codex_dir():
    """安装指南里 codex → .agents/skills（非 .codex/skills），与 install.py 不同。"""
    m = _load()
    assert m.AGENT_SKILLS_DIR["codex"] == ".agents/skills"


def test_detect_agent_from_own_path():
    m = _load()
    with mock.patch.object(m, "__file__", str(Path.home() / ".claude/skills/slser/scripts/install_sls_query.py")):
        assert m.detect_agent() == "claude"


def test_is_installed_checks_skill_md():
    m = _load()
    with mock.patch.object(m, "skills_dir", lambda a: Path("/tmp/fake_skills_xyz")):
        assert m.is_installed("claude") is False
