# Design: jenkinser skill — Jenkins 自动部署工具

## 背景

用户需要一个 skill 通过 Jenkins REST API 完成自动部署。输入项目名、环境名、分支名即可触发构建并跟踪结果。用户已取得 Jenkins API Token。

## 目标

创建 jenkinser skill，支持通过指定项目+环境+分支完成 Jenkins 自动部署，包含触发构建、等待结果、查看日志的完整流程。

## 文件结构

```
skills/jenkinser/
├── SKILL.md              # Skill 定义
└── scripts/
    ├── jenkinser.py      # Jenkins API 交互脚本
    └── setup.py          # 交互式配置工具
```

## 详细设计

### config.json 格式

```json
{
  "jenkins_url": "https://jenkins.xxx.com",
  "username": "zhangsan",
  "api_token": "11xxxxxxxxx"
}
```

通过 `setup.py` 交互式收集并保存。排除在 git 之外（与 opser/langfuser 一致）。

### setup.py

交互式配置工具，引导用户输入：
- Jenkins URL
- 用户名
- API Token

保存到 `config.json`，验证连通性（调用 `/api/json` 测试认证）。

### jenkinser.py 命令

#### `deploy` — 核心部署命令

```bash
python <skill-dir>/scripts/jenkinser.py deploy --project <name> --env <env> --branch <branch>
```

**执行流程**：

1. **匹配 Job**：列出所有 Jenkins Jobs，按项目名+环境名模糊匹配 Job 名称
   - 匹配规则：Job 名称包含 project 关键词和 env 关键词（不区分大小写）
   - 匹配到 0 个 → 提示用户用 `jobs` 命令查看可用 Jobs
   - 匹配到多个 → 列出候选列表让用户确认
   - 匹配到 1 个 → 直接使用

2. **获取 CRUMB**：`GET /crumbIssuer/api/json` 获取 CSRF token

3. **触发构建**：`POST /job/{job_name}/buildWithParameters?branch={branch}`
   - 如果 Job 不支持参数化构建，使用 `POST /job/{job_name}/build`

4. **等待队列**：轮询 `GET /queue/api/json` 等待构建离开队列
   - 从 queue item 获取 build number

5. **等待构建完成**：轮询 `GET /job/{job_name}/{build_number}/api/json`
   - 检查 `building` 字段，直到为 `false`
   - 轮询间隔：5 秒

6. **输出结果**：
   - 构建状态：SUCCESS / FAILURE / UNSTABLE / ABORTED
   - 构建耗时
   - 构建日志（最后 50 行，如有错误则展示更多）

#### `jobs` — 列出可用 Jobs

```bash
python <skill-dir>/scripts/jenkinser.py jobs [--filter <keyword>]
```

列出所有可用的 Jenkins Jobs，支持关键词过滤。

#### `status` — 查询构建状态

```bash
python <skill-dir>/scripts/jenkinser.py status --job <job_name> [--build <number>]
```

查询指定 Job 的最新（或指定）构建状态。不指定 build number 时查询最后一次构建。

#### `log` — 获取构建日志

```bash
python <skill-dir>/scripts/jenkinser.py log --job <job_name> --build <number> [--lines N]
```

获取构建的控制台日志，默认最后 50 行。

### Jenkins API 认证

- **方式**：HTTP Basic Auth（username + api_token）
- **CSRF 防护**：每次写操作前获取 CRUMB token
- **CRUMB 请求**：`GET /crumbIssuer/api/json` → 提取 `crumb` 和 `crumbRequestField`
- **写操作 Header**：`{crumbRequestField}: {crumb}`

### SKILL.md 结构

遵循 opser 模式：

1. **前置条件**：Python 3.8+、requests、已配置凭据
2. **首次配置**：引导运行 `setup.py`
3. **工具位置**：`<skill-dir>/scripts/jenkinser.py`
4. **核心功能**：deploy 命令详解（参数、流程、示例）
5. **辅助命令**：jobs、status、log
6. **与 bug-killer 协作**：bug-fix 步骤 ⑤ 推送后可调用 jenkinser 完成部署
7. **注意事项**：认证、CRUMB、Job 匹配规则

### Job 自动匹配规则

```
匹配逻辑：
1. 获取所有 Jobs: GET /api/json?tree=jobs[name]
2. 对每个 Job 名称，检查是否同时包含 project 和 env（不区分大小写）
3. 示例：
   - "AIR-prod-deploy" 匹配 --project AIR --env prod ✓
   - "api-service-uat" 匹配 --project api-service --env uat ✓
   - "AIR-prod-deploy" 不匹配 --project AIR --env uat ✗
```

## 依赖

- Python 3.8+
- `requests` 库
- config.json（通过 setup.py 配置）

## 验证方式

1. 运行 `setup.py` 配置凭据，验证连通性
2. 运行 `jobs` 列出可用 Jobs
3. 运行 `deploy` 触发一次测试部署，验证完整流程
4. 验证 CRUMB 获取和认证正确
