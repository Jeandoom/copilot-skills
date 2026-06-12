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
