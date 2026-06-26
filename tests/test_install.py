import pytest
from pathlib import Path
from scripts import install


def test_discover_skills_finds_all(sample_repo: Path):
    found = install.discover_skills(sample_repo)
    names = sorted(p.parent.name for p in found)
    assert names == ["jenkinser", "skills-push"]


def test_discover_skills_recursive(tmp_path: Path):
    nested = tmp_path / "skills" / "bug-killer" / "bug-analyzer"
    nested.mkdir(parents=True)
    (nested / "SKILL.md").write_text("---\nname: bug-analyzer\ndescription: x\n---\n\nbody\n", encoding="utf-8")
    found = install.discover_skills(tmp_path)
    assert any(p.parent.name == "bug-analyzer" for p in found)


def test_parse_skill_md_extracts_fields(sample_repo: Path):
    skill_md = sample_repo / "skills" / "jenkinser" / "SKILL.md"
    parsed = install.parse_skill_md(skill_md)
    assert parsed["name"] == "jenkinser"
    assert "Jenkins 部署" in parsed["description"]
    assert "# Jenkinser" in parsed["body"]
    assert parsed["dir"].name == "jenkinser"


def test_parse_skill_md_strips_bom(tmp_path: Path):
    p = tmp_path / "SKILL.md"
    p.write_bytes("﻿---\nname: x\ndescription: y\n---\n\nbody\n".encode("utf-8"))
    parsed = install.parse_skill_md(p)
    assert parsed["name"] == "x"


def test_parse_skill_md_description_with_colon(tmp_path: Path):
    p = tmp_path / "SKILL.md"
    p.write_text("---\nname: x\ndescription: A: B 触发词:c\n---\n\nb\n", encoding="utf-8")
    parsed = install.parse_skill_md(p)
    assert parsed["description"] == "A: B 触发词:c"


def test_parse_skill_md_no_frontmatter(tmp_path: Path):
    p = tmp_path / "SKILL.md"
    p.write_text("# No frontmatter here\n", encoding="utf-8")
    with pytest.raises(ValueError, match="缺少 frontmatter"):
        install.parse_skill_md(p)


def test_parse_skill_md_name_fallback(tmp_path: Path):
    (tmp_path / "skills" / "my-skill").mkdir(parents=True)
    p = tmp_path / "skills" / "my-skill" / "SKILL.md"
    p.write_text("---\ndescription: x\n---\n\nbody\n", encoding="utf-8")
    parsed = install.parse_skill_md(p)
    assert parsed["name"] == "my-skill"


def test_render_rule_remaps_frontmatter_and_path(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    rule = install.render_rule(skill, "./scripts/jenkinser")
    assert rule.startswith("---\n")
    assert "description: Jenkins 部署" in rule
    assert "alwaysApply: false" in rule
    assert "name:" not in rule.split("---", 2)[1]  # 丢弃原 name 键
    assert "<skill-dir>" not in rule
    assert "./scripts/jenkinser/jenkinser.py" in rule


def test_default_scope_ask_for_claude_codex():
    assert install.default_scope("claude") is None
    assert install.default_scope("codex") is None


def test_default_scope_project_for_cursor_qoder():
    assert install.default_scope("cursor") == "project"
    assert install.default_scope("qoder") == "project"


def test_install_user_level_copies_skill_dir_excluding_sensitive(sample_repo: Path, monkeypatch):
    fake_home = sample_repo / "home"
    fake_home.mkdir()
    monkeypatch.setattr(install.Path, "home", staticmethod(lambda: fake_home))

    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    dest = install.install_user_level(skill, "claude", repo_root=sample_repo, link=False)
    assert (dest / "SKILL.md").is_file()
    assert (dest / "scripts" / "jenkinser.py").is_file()      # 脚本随行
    assert not (dest / "scripts" / "config.json").exists()    # 敏感文件排除


def test_install_project_level_rule_copies_scripts_relative(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    written = install.install_project_level(skill, "cursor", project, repo_root=sample_repo)
    rule = project / ".cursor" / "rules" / "jenkinser.mdc"
    assert rule.is_file()
    assert "./scripts/jenkinser/jenkinser.py" in rule.read_text(encoding="utf-8")
    assert (project / "scripts" / "jenkinser" / "jenkinser.py").is_file()
    assert not (project / "scripts" / "jenkinser" / "config.json").exists()  # 排敏
    assert rule in written


def test_install_project_level_no_scripts_only_rule(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "skills-push" / "SKILL.md")
    project = sample_repo / "myapp"
    install.install_project_level(skill, "cursor", project, repo_root=sample_repo)
    assert (project / ".cursor" / "rules" / "skills-push.mdc").is_file()
    assert not (project / "scripts").is_dir()  # 无 scripts 不创建


def test_install_project_level_codex_copies_skill_dir(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    install.install_project_level(skill, "codex", project, repo_root=sample_repo)
    assert (project / ".codex" / "skills" / "jenkinser" / "SKILL.md").is_file()


def test_install_project_level_idempotent_overwrite(sample_repo: Path):
    """重复安装到同一目标必须干净覆盖(覆盖 dest 清理路径),敏感文件仍排除。"""
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    install.install_project_level(skill, "qoder", project, repo_root=sample_repo)
    install.install_project_level(skill, "qoder", project, repo_root=sample_repo)  # 第二次走清理路径
    assert (project / ".qoder" / "skills" / "jenkinser" / "SKILL.md").is_file()
    assert (project / ".qoder" / "skills" / "jenkinser" / "scripts" / "jenkinser.py").is_file()
    assert not (project / ".qoder" / "skills" / "jenkinser" / "scripts" / "config.json").exists()


def test_install_project_level_nested_slash_name(tmp_path: Path):
    """skill name 含 "/"(如 bug-killer/bug-analyzer)时,skill 家族保留嵌套结构,不能崩溃。"""
    sk = tmp_path / "skills" / "bug-killer" / "bug-analyzer"
    (sk / "scripts").mkdir(parents=True)
    (sk / "scripts" / "tool.py").write_text("print(1)", encoding="utf-8")
    (sk / "SKILL.md").write_text(
        "---\nname: bug-killer/bug-analyzer\ndescription: analyze\n---\n\n"
        "python <skill-dir>/scripts/tool.py\n",
        encoding="utf-8",
    )
    project = tmp_path / "myapp"
    install.install_project_level(
        install.parse_skill_md(sk / "SKILL.md"), "qoder", project, repo_root=tmp_path
    )
    # skill 家族保留嵌套结构:bug-killer/bug-analyzer → .qoder/skills/bug-killer/bug-analyzer/
    assert (project / ".qoder" / "skills" / "bug-killer" / "bug-analyzer" / "SKILL.md").is_file()
    assert (project / ".qoder" / "skills" / "bug-killer" / "bug-analyzer" / "scripts" / "tool.py").is_file()


def test_no_bom_written(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    install.install_project_level(skill, "cursor", project, repo_root=sample_repo)
    raw = (project / ".cursor" / "rules" / "jenkinser.mdc").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")  # 无 UTF-8 BOM


def test_cli_list_prints_skills(sample_repo: Path, capsys, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", sample_repo)
    monkeypatch.setattr(install, "SKILLS_DIR", sample_repo / "skills")
    rc = install.main(["--list"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "jenkinser" in out and "skills-push" in out


def test_cli_dry_run_no_write(sample_repo: Path, capsys, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", sample_repo)
    monkeypatch.setattr(install, "SKILLS_DIR", sample_repo / "skills")
    rc = install.main(["jenkinser", "--target", "qoder", "--scope", "project",
                       "--project", str(sample_repo / "myapp"), "--dry-run"])
    assert rc == 0
    assert not (sample_repo / "myapp").exists()  # dry-run 不落盘


def test_cli_skips_malformed_skill(tmp_path: Path, capsys, monkeypatch):
    """--list 遇到无 frontmatter 的 SKILL.md 应跳过+告警,不崩溃。"""
    good = tmp_path / "skills" / "jenkinser"
    good.mkdir(parents=True)
    (good / "SKILL.md").write_text("---\nname: jenkinser\ndescription: x\n---\n\nb\n", encoding="utf-8")
    bad = tmp_path / "skills" / "broken"
    bad.mkdir(parents=True)
    (bad / "SKILL.md").write_text("# no frontmatter here\n", encoding="utf-8")
    monkeypatch.setattr(install, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(install, "SKILLS_DIR", tmp_path / "skills")
    rc = install.main(["--list"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "jenkinser" in out
    assert "broken" not in out  # 坏的被跳过


def test_cli_noninteractive_requires_scope(tmp_path: Path, monkeypatch):
    """非交互环境(管道/CI)+ claude/codex 无 --scope → 报错退出,不卡 input()。"""
    monkeypatch.setattr(install, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(install, "SKILLS_DIR", tmp_path / "skills")
    (tmp_path / "skills").mkdir(parents=True)
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    rc = install.main(["--all", "--target", "claude"])
    assert rc == 1


def test_install_excludes_teambition_credentials(tmp_path: Path):
    """tb 的 .teambition / .teambition-token 含活 userToken,必须在整目录拷贝与 scripts 拷贝两条路径都排除。"""
    sk = tmp_path / "skills" / "tb"
    (sk / "scripts").mkdir(parents=True)
    (sk / "scripts" / "tb.py").write_text("print(1)", encoding="utf-8")
    (sk / "scripts" / ".teambition-token").write_text("u-SECRET", encoding="utf-8")
    (sk / ".teambition").write_text("mcp_server=https://x?userToken=u-SECRET", encoding="utf-8")
    (sk / "SKILL.md").write_text(
        "---\nname: tb\ndescription: x\n---\n\npython <skill-dir>/scripts/tb.py\n",
        encoding="utf-8",
    )
    skill = install.parse_skill_md(sk / "SKILL.md")
    project = tmp_path / "myapp"

    # 整目录拷贝路径(claude 项目级):根级 .teambition 必须排除
    install.install_project_level(skill, "claude", project, repo_root=tmp_path)
    claude_dest = project / ".claude" / "skills" / "tb"
    assert (claude_dest / "SKILL.md").is_file()
    assert not (claude_dest / ".teambition").exists()

    # 整目录拷贝路径(qoder 项目级,skill 家族):scripts/ 内的 .teambition-token 必须排除
    install.install_project_level(skill, "qoder", project, repo_root=tmp_path)
    assert (project / ".qoder" / "skills" / "tb" / "scripts" / "tb.py").is_file()
    assert not (project / ".qoder" / "skills" / "tb" / "scripts" / ".teambition-token").exists()


def test_install_excludes_venv_and_python_artifacts(tmp_path: Path):
    """带 Python 包/虚拟环境的 skill:整目录拷贝必须排除 .venv、__pycache__、.pytest_cache、build、*.pyc 等,
    否则会把数百 MB 的虚拟环境与缓存一起复制进 .claude/skills/。"""
    sk = tmp_path / "skills" / "withpkg"
    pkg = sk / "mypkg"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "mod.py").write_text("print(1)", encoding="utf-8")
    # 运行时/构建产物(应排除)
    (sk / ".venv" / "Scripts").mkdir(parents=True)
    (sk / ".venv" / "Scripts" / "python.exe").write_text("binary", encoding="utf-8")
    (pkg / "__pycache__").mkdir()
    (pkg / "__pycache__" / "mod.cpython-312.pyc").write_text("bytecode", encoding="utf-8")
    (sk / ".pytest_cache" / "v").mkdir(parents=True)
    (sk / ".pytest_cache" / "v" / "cache").write_text("lastfailed", encoding="utf-8")
    (sk / "build" / "out").mkdir(parents=True)
    (sk / "build" / "out" / "artifact.txt").write_text("x", encoding="utf-8")
    (sk / "mypkg.egg-info").mkdir()
    (sk / "mypkg.egg-info" / "PKG-INFO").write_text("meta", encoding="utf-8")
    (sk / "SKILL.md").write_text(
        "---\nname: withpkg\ndescription: x\n---\n\nuv run python <skill-dir>/mypkg/mod.py\n",
        encoding="utf-8",
    )
    skill = install.parse_skill_md(sk / "SKILL.md")
    project = tmp_path / "myapp"
    install.install_project_level(skill, "claude", project, repo_root=tmp_path)
    dest = project / ".claude" / "skills" / "withpkg"
    # 正常内容随行
    assert (dest / "SKILL.md").is_file()
    assert (dest / "mypkg" / "mod.py").is_file()
    # 运行时/构建产物排除
    assert not (dest / ".venv").exists()
    assert not (dest / "mypkg" / "__pycache__").exists()
    assert not (dest / ".pytest_cache").exists()
    assert not (dest / "build").exists()
    assert not (dest / "mypkg.egg-info").exists()


def test_qoder_installs_as_skill(sample_repo: Path):
    """qoder 改用 skill 家族:整目录拷到 .qoder/skills/<rel>/,scripts 随行,不建 .qoder/rules/。"""
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    written = install.install_project_level(skill, "qoder", project, repo_root=sample_repo)
    assert (project / ".qoder" / "skills" / "jenkinser" / "SKILL.md").is_file()
    assert (project / ".qoder" / "skills" / "jenkinser" / "scripts" / "jenkinser.py").is_file()
    assert not (project / ".qoder" / "rules").is_dir()
    assert (project / ".qoder" / "skills" / "jenkinser") in written


def test_qoder_cleanup_removes_legacy_rule(sample_repo: Path):
    """安装 qoder skill 时清理旧版 rule 遗留 .qoder/rules/<flat>.md,但保留无关规则文件。"""
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    rules_dir = project / ".qoder" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "jenkinser.md").write_text("# stale rule", encoding="utf-8")
    (rules_dir / "superpowers-zh.md").write_text("# keep me", encoding="utf-8")
    install.install_project_level(skill, "qoder", project, repo_root=sample_repo)
    assert not (rules_dir / "jenkinser.md").exists()        # 旧 rule 已清
    assert (rules_dir / "superpowers-zh.md").is_file()      # 无关规则保留
    assert (project / ".qoder" / "skills" / "jenkinser" / "SKILL.md").is_file()
