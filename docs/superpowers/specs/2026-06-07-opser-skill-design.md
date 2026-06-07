# Opser Skill 设计文档

> 日期：2026-06-07
> 状态：已批准

## 概述

创建 `opser` skill，用于通过 CLI 对接 Ops 平台（ops.maycur.com）API，支持查询指定项目和环境的部署 git 仓库地址和分支信息。采用 Python CLI 模式（与 jihulab skill 一致），后续可扩展更多 Ops 接口。

## Ops API 接口清单

基于 `docs/superpowers/apis/ops.openapi.json` 分析：

| 接口 | 方法 | 路径 | 功能 | 认证 |
|------|------|------|------|------|
| 登录 | POST | `/api/token/` | 用户名密码登录获取 JWT token | 无 |
| 产品列表 | GET | `/api/product/` | 查询所有产品（可选 limit） | Bearer token |
| 产品详情 | GET | `/api/product/{id}/` | 查询单个产品详情 | Bearer token |
| 项目列表 | GET | `/api/project/` | 查询所有项目（可选 limit） | 无（header 中） |
| 部署历史 | GET | `/api/deployment/request/` | 按项目+集群查询部署记录 | Bearer token |
| 集群列表 | GET | `/api/cluster/` | 查询所有集群/环境（可选 limit） | 无（header 中） |

### 部署历史接口关键参数

- `biz_type`: 固定值 `PROJECT_DEPLOYMENT`
- `project`: 项目 ID（数字字符串，如 "632"）
- `cluster`: 集群 ID（可选，空字符串表示不限）
- `offset` / `limit`: 分页参数

## 文件结构

```
skills/opser/
├── SKILL.md          # 技能定义（触发条件、执行流程、输出格式）
├── opser.py          # CLI 工具（argparse，包含 OpsClient 和所有子命令）
├── config.json       # { "username": "...", "password": "..." }（gitignored）
└── setup.py          # 交互式配置收集脚本
```

## CLI 命令设计

### 通用格式

```bash
python <skill-dir>/opser.py <subcommand> [options]
```

### 子命令列表

| 子命令 | 说明 | 参数 |
|--------|------|------|
| `login` | 登录获取 token（内部自动调用） | — |
| `products` | 列出所有产品 | `--limit` (可选，默认 1000) |
| `projects` | 列出所有项目 | `--limit` (可选，默认 1000) |
| `clusters` | 列出所有集群（环境） | `--limit` (可选，默认 1000) |
| `deployments` | 查询项目部署历史 | `--project <id>` (必填) `--cluster <id>` (可选) `--limit` (默认 10) |
| `git-info` | 核心命令：查指定项目+环境的 git 地址和分支 | `--project <name>` (必填) `--env <env>` (必填) |

## 内部架构

### OpsClient 类

```python
class OpsClient:
    def __init__(self, config_path)    # 从 config.json 读取凭据
    def login(self) -> dict            # POST /api/token/ → 缓存 token
    def _ensure_auth(self)             # 检查 token，未登录则自动 login
    def get_products(self, limit=1000)
    def get_product(self, product_id)
    def get_projects(self, limit=1000)
    def get_clusters(self, limit=1000)
    def get_deployments(self, project, cluster="", offset=0, limit=10)
```

### git-info 数据流

```
用户输入: --project AIR --env prod
    │
    ├─ projects() → [{id: 632, name: "AIR", ...}]
    │   └─ 按 name 匹配找到 id=632
    │
    ├─ clusters() → [{id: 10, name: "prod", ...}, ...]
    │   └─ 按 name 匹配找到 cluster_id=10
    │
    └─ deployments(project=632, cluster=10, limit=1)
        → 提取 git_repo, branch, deploy_time, status
```

### Token 管理

- 登录后 token 缓存在 `OpsClient.token`（内存级，不写文件）
- 每次命令执行前 `_ensure_auth()` 自动检查，失效则重新登录
- 每个命令是独立进程，无需跨进程持久化

## 输出格式

### git-info 命令（Markdown 表格）

```markdown
## 项目 AIR 在 prod 环境的部署信息

| 字段 | 值 |
|------|------|
| 项目 | AIR |
| 环境 | prod |
| Git 仓库 | https://git.maycur.com/xxx/air.git |
| 部署分支 | release/v3.2.1 |
| 最近部署时间 | 2026-06-07 14:30:00 |
| 部署状态 | 成功 |
```

### 其他命令（JSON）

返回原始 JSON 供 Claude 解析处理。

## SKILL.md 触发条件

```yaml
---
name: opser
description: 查询 Ops 平台项目部署信息、git 仓库地址和分支。ops, 部署, git分支, 环境, deployment, cluster, 项目部署
---
```

触发关键词：ops、部署信息、git 分支、哪个分支、什么环境、部署状态

## SKILL.md 执行流程

### 场景 1：查询项目 git 信息（核心场景）

- [ ] 用户提供了项目名称和环境名称
  - 否则：先运行 `python <skill-dir>/opser.py projects` 列出项目供选择
- [ ] 运行 `python <skill-dir>/opser.py git-info --project <name> --env <env>`
- [ ] 将返回的 Markdown 表格呈现给用户

### 场景 2：浏览项目/环境列表

- [ ] 运行对应命令（projects/clusters/products）
- [ ] 格式化展示结果，辅助用户选择

### 场景 3：查询部署历史

- [ ] 运行 `python <skill-dir>/opser.py deployments --project <id> --limit <n>`
- [ ] 展示历史记录列表

## setup.py 设计

交互式收集用户名和密码，写入 config.json：

```bash
python <skill-dir>/setup.py
# 输入用户名: 210456
# 输入密码: ***
# ✅ 配置已保存到 config.json
```

## 错误处理

| 场景 | 处理方式 |
|------|---------|
| config.json 不存在 | 提示运行 setup.py，给出命令 |
| 登录失败 | 输出错误信息，提示检查凭据 |
| 项目名未匹配到 | 列出所有项目供用户确认 |
| 环境名未匹配到 | 列出所有集群供用户确认 |
| 网络错误 | 输出友好错误信息 |

## 扩展性设计

后续新增 Ops 接口时的扩展步骤：

1. 在 `OpsClient` 中添加对应的 API 方法
2. 在 `argparse` 中添加新子命令
3. 在 `SKILL.md` 中添加新场景的执行流程
4. 无需改动现有代码结构
