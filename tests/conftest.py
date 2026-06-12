import pytest
from pathlib import Path


@pytest.fixture
def sample_repo(tmp_path: Path) -> Path:
    """造一个最小仓库:含两个 skill(一个有 scripts,一个无)。"""
    skills = tmp_path / "skills"
    jk = skills / "jenkinser"
    (jk / "scripts").mkdir(parents=True)
    (jk / "scripts" / "jenkinser.py").write_text("print('hi')", encoding="utf-8")
    (jk / "scripts" / "config.json").write_text('{"secret": 1}', encoding="utf-8")
    (jk / "SKILL.md").write_text(
        "---\nname: jenkinser\ndescription: Jenkins 部署。触发词:部署、deploy、jenkins。\n---\n\n"
        "# Jenkinser\n\npython <skill-dir>/scripts/jenkinser.py deploy\n",
        encoding="utf-8",
    )
    sp = skills / "skills-push"
    sp.mkdir(parents=True)
    (sp / "SKILL.md").write_text(
        "---\nname: skills-push\ndescription: 推送 skill 到仓库。\n---\n\n# Skills Push\n",
        encoding="utf-8",
    )
    return tmp_path
