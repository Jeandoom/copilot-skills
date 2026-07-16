---
name: apifoxer
description: Sync Spring Boot controller API endpoints to Apifox via OpenAPI spec import. Trigger on keywords like "apifox", "sync api", "同步接口", "上传接口", "apifoxer".
---

# Apifoxer — Sync APIs to Apifox

将项目中 Spring Boot Controller 的接口定义同步到 Apifox。

## 使用方式

```
/apifoxer                          # 使用配置文件中的默认地址
/apifoxer http://localhost:8080    # 指定服务地址（自动拼接 /v3/api-docs）
/apifoxer http://192.168.1.100:9000
```

参数为应用的 base URL，skill 自动拼接 `/v3/api-docs` 路径获取 OpenAPI spec。
如果不传参数，则从共享凭证库读取 `$APIFOX_API_DOCS_URL`。

## 前置条件

### 配置

Apifox 凭证统一由共享凭证库管理（`~/.claude/credentials.env`，字段 `APIFOX_*`）：

| 字段 | 说明 |
|------|------|
| `APIFOX_PROJECT_ID` | Apifox 项目 ID（项目设置 → 基本设置 → 项目 ID） |
| `APIFOX_ACCESS_TOKEN` | Apifox API 访问令牌（aps-xxx，需要 `import:write` 权限） |
| `APIFOX_API_DOCS_URL` | OpenAPI 文档地址（如 `http://localhost:8000/v3/api-docs`，不传参数时使用） |

配置命令：

```bash
python -m scripts.credentials setup apifoxer
```

获取方式：
- **APIFOX_PROJECT_ID**：Apifox 项目设置 → 基本设置 → 项目 ID
- **APIFOX_ACCESS_TOKEN**：Apifox 个人设置 → API 访问令牌 → 新建令牌（需要 `import:write` 权限）
- **APIFOX_API_DOCS_URL**：默认的 OpenAPI 端点地址（当不传参数时使用）

### 应用必须运行中

项目已集成 `springdoc-openapi`，同步前应用必须在运行状态，且 `/v3/api-docs` 端点可访问。

## 执行步骤

### Step 1: 解析参数与读取配置

1. 加载共享凭证库中的 Apifox 凭证到 shell：

```bash
eval "$(python -m scripts.credentials env apifoxer)"
# 加载后即可用 $APIFOX_PROJECT_ID $APIFOX_ACCESS_TOKEN $APIFOX_API_DOCS_URL
```

2. 解析用户传入的参数：
   - 如果传入了 URL 参数（如 `http://localhost:8080`），拼接 `/v3/api-docs` 作为 apiDocsUrl
   - 如果未传参数，使用 `$APIFOX_API_DOCS_URL`

**校验**：如果 `$APIFOX_PROJECT_ID` / `$APIFOX_ACCESS_TOKEN` 为空，提示用户运行 `python -m scripts.credentials setup apifoxer` 并终止。

**URL 拼接规则**：
- 用户传入 `http://localhost:8080` → 使用 `http://localhost:8080/docs/api-docs`
- 用户传入 `http://localhost:8080/` → 使用 `http://localhost:8080/docs/api-docs`（去掉末尾斜杠）
- 用户传入 `http://192.168.1.100:9000` → 使用 `http://192.168.1.100:9000/docs/api-docs`
- 不传参数 → 直接使用 `$APIFOX_API_DOCS_URL`（需为完整路径）

### Step 2: 拉取 OpenAPI Spec

```bash
curl -s "$APIFOX_API_DOCS_URL"
```

（用户传参时则用拼接后的 URL 替换 `$APIFOX_API_DOCS_URL`）

**校验**：
- 如果连接失败（应用未启动），提示用户先启动应用并终止。
- 如果返回非 200，报告错误并终止。
- 如果返回的 JSON 中 `paths` 为空，提示"没有发现接口定义"并终止。

**输出**：记录发现的接口数量（统计 `paths` 中的 endpoint 数量）。

### Step 3: 调用 Apifox Import API

⚠️ **重要**：`input` 字段必须是 OpenAPI JSON **原始字符串**，不是 `{"data": "..."}` 对象。

使用 Python 发送请求（避免 Windows curl 编码问题，凭证从 env 读取）：

```python
import json, os, urllib.request

project_id = os.environ['APIFOX_PROJECT_ID']
access_token = os.environ['APIFOX_ACCESS_TOKEN']

# spec_raw 是从 apiDocsUrl 拉取的原始 JSON 字符串
payload = json.dumps({
    'input': spec_raw,  # ← 原始字符串，不是 {"data": spec_raw}
    'options': {
        'endpointOverwriteBehavior': 'deleteUnmatchedResources',
        'schemaOverwriteBehavior': 'KEEP_EXISTING',
        'updateFolderOfChangedEndpoint': True,
        'prependBasePath': True
    }
}).encode('utf-8')

req = urllib.request.Request(
    f'https://api.apifox.com/v1/projects/{project_id}/import-openapi?locale=zh-CN',
    data=payload,
    headers={
        'X-Apifox-Api-Version': '2024-03-28',
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'application/json'
    },
    method='POST'
)
with urllib.request.urlopen(req) as resp:
    result = json.loads(resp.read().decode('utf-8'))
```

**选项说明**：
- `endpointOverwriteBehavior: "deleteUnmatchedResources"` — 全量同步模式，删除 Apifox 中存在但 OpenAPI spec 中不存在的接口
- `schemaOverwriteBehavior: "KEEP_EXISTING"` — 保留已有的 Schema 定义（避免覆盖手动修改）
- `updateFolderOfChangedEndpoint: true` — 接口路径变化时自动移动到对应文件夹
- `prependBasePath: true` — 在接口路径前添加 server basePath

### Step 4: 报告同步结果

解析响应中的 `data.counters`，输出格式化的同步报告：

```
✅ Apifox 同步完成

源地址: http://localhost:8080/v3/api-docs

接口 (Endpoints):
  - 新建: 3
  - 更新: 12
  - 忽略: 0
  - 失败: 0

数据模型 (Schemas):
  - 新建: 2
  - 更新: 0
  - 忽略: 5
  - 失败: 0
```

如果有失败项（`endpointFailed > 0` 或 `schemaFailed > 0`），输出警告并列出可能的失败原因。

## 错误处理

| 场景 | 处理 |
|------|------|
| 配置缺失 | 提示运行 `python -m scripts.credentials setup apifoxer` 配置凭证 |
| URL 参数格式错误 | 提示正确格式：`/apifoxer http://host:port` |
| 应用未启动 | 提示先启动应用 |
| Apifox API 401 | Token 无效或过期，提示更新 `APIFOX_ACCESS_TOKEN`（`python -m scripts.credentials setup apifoxer`） |
| Apifox API 404 | projectId 不存在，提示检查 `APIFOX_PROJECT_ID` |
| Apifox API 其他错误 | 输出完整错误信息供排查 |
