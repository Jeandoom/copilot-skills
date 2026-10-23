# 环境事实（随 skill 部署；环境变化只改本文件，不改 SKILL.md 主流程）

> 本文件是 maycur-ai-release-doc 依赖的团队环境常量的唯一维护点。SKILL.md 与脚本引用它，
> 不在正文里硬编码。换期/换机/换库时更新这里。

## Teambition

| 项 | 值 |
|----|-----|
| 「AI小组」项目 ID | `6749870f9233fb1cfce5e142`（任务编号前缀 AI-xxx） |
| 任务状态 flow ID | `6749870f8d71dd42e4a46740`（SearchTaskflowStatusesV3 的 tfIds） |
| 「AI审核平台」项目 ID（独立审核项目，排除） | `6a1ebfbfcfcd439e91b145e4`（任务编号前缀 CIZR-xxx） |
| userToken | `TB_MCP_USER_TOKEN`（credentials.env，credentials_cli 管理；勿写进任何文件） |

## 语雀

| 项 | 值 |
|----|-----|
| 知识库 | `otv8ou/project_doc`（book_id `58795162`） |
| 「迭代」节点 doc url | `vqivqsf3rp53g2nw` |
| 「2026」节点 uuid | `1X6MlXyczjqFUF6Z`（以 GET toc 实时为准） |
| 历史期文档 slug | 8-1 `iqme12le6cule5x4`、7-2 `rxe6pw1nfy8mhzfq`、7-1 `kis7n09pzqllgsg1` |
| 首个实证案例 | 2026-10-14 发布 9-1（doc_id 288202840，slug `ie6z8ct9g404398i`） |
| Token | `YUQUE_TOKEN` / `YUQUE_BASE_URL`（credentials.env） |

## 本机路径约定（换机需更新）

| 项 | 值 |
|----|-----|
| maycur-ai-platform 仓库克隆根 | `D:\code\maycur-ai-platform\` |
| Windows 临时文件目录 | `%TEMP%`（Python `tempfile` / `$TEMP`；不要用 `/tmp`——Git Bash 下 Python 不识别） |
| jihulab 拉码 | PAT 走 `JH_TOKEN`（credentials.env），remote URL 不带 token |

## 仓库速查（jihulab `maycur/maycur-llm/`）

| 代号 | 仓库 | 备注 |
|------|------|------|
| AIP | aix-py | |
| AIR | ai-rag | |
| ADP | ai-dispatcher | |
| AAB | maycur-agentic-base | |
| AXP | maycur-aix-app | |
| AIV | maycur-voice-gateway | |
| — | maycur-mcp-server | |
| — | chat-frontend | main/master 陈旧，diff 基准用上一期 release 分支 |
