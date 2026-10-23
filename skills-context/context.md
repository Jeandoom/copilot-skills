# Skills Push 上下文

## 仓库列表

### maycur-skills-repository
- URL: git@jihulab.com:maycur/maycur-llm/maycur-skills-repository.git
- 分支: master
- 目标路径: skills/
- 最后部署: 2026-10-16
- 已部署 Skills: bug-killer, bug-killer-ai-audit-agent, bug-killer-native, gitlaber, jenkinser, maycur-ai-bug-clue-analyzer, maycur-ai-log-analyzer, maycur-ai-release-doc, maycur-ai-code-analyzer, maycur-ai-root-cause-analyzer, maycur-ai-code-dever, maycur-ai-code-manager, opser, slser, tb, yuquer
- 备注: 2026-09-11 起目标库随库分发 scripts/credentials/ + credentials_cli.py + 新版 install.py（.gitignore 已移除 scripts/credentials* 误忽略，代码包无密钥）；2026-10-10 起目标库新增 packs/ + manifest.json（donger-skill-sync 机器人维护，与 skills/ 互不干扰）
- 部署事实以本库 `git log` 为准，"最后部署/已部署清单"是提示性缓存（见 skills-push SKILL.md）

## maycur AI 工作技能白名单（2026-10-23 基于 bug-fix 实战对话梳理）

实际高频使用（bug 排查主线）：bug-killer（含 native、ai-audit-agent）、maycur-ai-* 8 件套、
slser、tb、langfuser-data-analyzer。配套基础设施：gitlaber/jihulab、jenkinser、opser、yuquer、
skills-push/collect/evolve、credentials 库。

**未在 bug 工作流中实际调用的**：lark-* 家族（20+，办公场景单独使用）、apifox-* 家族、dws（钉钉）。
给队友装环境时按白名单装（`install.py <skill>` 逐个装），不要全量灌入——技能清单噪音
会稀释上下文。本机全局安装是否裁剪由使用者自定（全局目录为多项目共用，不在本仓库管控范围）。
