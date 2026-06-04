# Jihulab Code Query Skill - Design Spec

## Overview

A Claude Code skill that enables users to query file contents and commit history from Jihulab (jihulab.com) via natural language commands. The skill wraps GitLab API V4 in a single Python script and provides environment-branch mapping for convenient branch resolution.

## Architecture

**Single-script + SKILL.md pattern**: One Python script handles all API interactions; the SKILL.md file teaches the AI how to map user intents to script commands.

```
.claude/skills/jihulab/
├── SKILL.md              # Skill description & instruction protocol
├── jihulab.py            # Python tool script (single file)
├── config.json           # Personal access token (gitignored)
└── env-config.json       # Environment-branch mappings (gitignored)
```

- API base URL: `https://jihulab.com/api/v4` (hardcoded)
- Dependencies: `python-gitlab` library
- Script runs via Bash tool: `python jihulab.py <subcommand> [options]`

## Components

### 1. Token Management (`token`)

```bash
python jihulab.py token set <glpat-xxx>     # Save token to config.json
python jihulab.py token show                # Display token (masked)
```

- Token stored in `config.json`: `{"token": "glpat-xxx"}`
- `show` masks the middle portion: `glpat-****xxxx`

### 2. Environment-Branch Mapping (`env`)

```bash
python jihulab.py env set <env-name> <branch>    # e.g., env set prod master
python jihulab.py env list                        # List all mappings
python jihulab.py env remove <env-name>           # Remove mapping
```

- Mappings stored in `env-config.json`: `{"prod": "master", "staging": "develop"}`
- Supports any custom environment name

### 3. File Viewer (`file`)

```bash
python jihulab.py file <project> <file-path> [--branch main] [--start 10] [--end 50]
```

- `project`: Project path in `group/project` format (auto URL-encoded)
- `--branch`: Optional. Can be a branch name, environment name, or omitted (uses default)
- `--start / --end`: Optional. Limits output line range; clamps to actual file length
- API: `GET /projects/:id/repository/files/:file_path/raw?ref=<branch>`
- Output: Raw file content (with optional line range)

### 4. Commit History (`commits`)

```bash
python jihulab.py commits <project> [--path src/main.py] [--branch main] [--since 2024-01-01] [--until 2024-12-31] [--limit 20]
```

- `--path`: Optional. Filter commits by file path
- `--since / --until`: Optional. Date range (ISO format)
- `--limit`: Optional. Number of results (default 20)
- API: `GET /projects/:id/repository/commits`
- Output: JSON array with `short_id`, `title`, `author_name`, `committed_date` per commit

## Branch Resolution Priority

1. User explicitly specifies a branch name (e.g., `--branch feature-xyz`) → check if the value matches an environment name in `env-config.json` first; if so, resolve to mapped branch; otherwise, use the value directly as a branch name
2. User mentions an environment name (e.g., "prod") → look up `env-config.json` mapping
3. No branch specified → omit `ref` parameter (API returns default branch)

**Resolution logic**: The script always checks `env-config.json` for a matching key first. If the `--branch` value is "prod" and `env-config.json` has `{"prod": "master"}`, the script sends `ref=master` to the API. This applies to both `file` and `commits` subcommands.

## SKILL.md Instruction Protocol

### Trigger Keywords

- Code/file viewing: "查看/显示 jihulab 上的代码/文件", "show jihulab file/code"
- Commit history: "查看 jihulab 变更/提交记录", "jihulab commit history"
- Token config: "配置 jihulab 令牌/token", "set jihulab token"
- Environment config: "配置 jihulab 环境/分支", "set jihulab env"

### Intent-to-Command Mapping

| User Intent | Generated Command |
|---|---|
| "查看 prod 环境的 X 项目的 src/app.py" | `python jihulab.py file group/project src/app.py --branch prod` |
| "看下 X 项目 src/main.py 最近 10 条提交" | `python jihulab.py commits group/project --path src/main.py --limit 10` |
| "设置 jihulab 令牌为 glpat-xxx" | `python jihulab.py token set glpat-xxx` |
| "配置 prod 环境用 master 分支" | `python jihulab.py env set prod master` |
| "看 src/app.py 的第 20-50 行" | Append `--start 20 --end 50` to file command |

## Error Handling

| Condition | Behavior |
|---|---|
| Token not configured | Print error message + setup hint, exit code 1 |
| Project not found (404) | Suggest checking `group/project` format |
| File not found (404) | Suggest checking path or branch |
| Network timeout | 30s timeout with clear error message |
| Invalid line range | Clamp to actual file length, no error |
| API rate limit (429) | Print rate limit message |

## Security

- `config.json` and `env-config.json` added to `.gitignore`
- Token is never logged or printed in full
- All API calls use HTTPS

## Dependencies

- Python 3.8+
- `python-gitlab` library (`pip install python-gitlab`)
