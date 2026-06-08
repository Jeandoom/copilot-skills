# yuquer Skill 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 创建 yuquer skill，支持查询、同步（新增/更新）、下载语雀知识库文档，使用团队 Token 认证，纯指令式 SKILL.md 风格。

**Architecture:** 单一 SKILL.md 文件，Claude 按 curl/python 模板直接调用语雀 OpenAPI v2。配置存 `.claude/yuque.json`。无独立脚本文件，与 gitlaber/apifoxer 风格一致。

**Tech Stack:** 语雀 OpenAPI v2、curl（读操作）、Python urllib（写操作）、Markdown

---

### Task 1: 创建 SKILL.md 骨架 — frontmatter + 概述 + 前置条件 + 配置

**Files:**
- Create: `skills/yuquer/SKILL.md`

- [ ] **Step 1: 创建 SKILL.md 骨架**

包含 frontmatter、标题、概述、前置条件、配置说明、安全规则。

```markdown
---
name: yuquer
description: 语雀文档查询、同步与下载工具 — 搜索/列出/读取语雀知识库和文档，创建/更新文档，下载文档到本地。触发词：语雀、yuque、查文档、搜索文档、同步文档、下载文档。
---

# yuquer — 语雀文档查询、同步与下载

通过语雀 OpenAPI v2 查询、同步和下载语雀知识库文档。

## 触发条件

- 用户提到"语雀"、"yuque"、"查文档"、"搜索文档"
- 用户提到"同步文档"、"新建文档"、"更新文档"
- 用户提到"下载文档"、"导出文档"
- 用户提到"查看目录结构"、"目录管理"

## 前置条件

- Python 3.8+ 已安装（用于写操作的请求发送）
- curl 可用（用于读操作）
- 已配置团队 Token

## 配置

在项目的 `.claude/yuque.json` 中配置语雀凭证：

```json
{
  "token": "<团队 API Token>",
  "baseUrl": "https://your-team.yuque.com",
  "downloadDir": "D:/docs/yuque"
}
```

获取方式：
- **token**：语雀团队管理后台 → Token 设置
- **baseUrl**：团队 URL 中的子域名部分，如 `https://your-team.yuque.com`
- **downloadDir**：文档下载的默认保存路径（可选，不配置则每次需要用户指定）

⚠️ `.claude/yuque.json` 包含敏感信息，已在 `.gitignore` 中排除，不要提交到版本控制。

## 安全规则

- ✅ **允许**：查询、搜索、创建文档、更新文档、下载文档、目录读取和添加
- 🚫 **禁止**：删除文档、删除知识库、删除目录节点
- 🛡️ **更新前必读**：更新文档前必须先读取当前内容，防止意外覆盖
- 🔒 **写操作确认**：创建/更新前展示目标信息，等用户确认后执行

当用户要求删除操作时，回复：
> ⚠️ 删除操作不在本 skill 支持范围内，请前往语雀平台（{baseUrl}）手动操作。
```

- [ ] **Step 2: 确认 .gitignore 包含 yuque.json**

检查 `.gitignore` 中是否已有 `.claude/*.json` 或类似规则覆盖。如果没有，需要添加 `.claude/yuque.json`。

运行: `cat D:/git/copilot-skills/.gitignore`
预期: 已有 `.claude/settings.json` 等规则。需要确认 `.claude/yuque.json` 是否被覆盖。

如果未被覆盖，在 `.gitignore` 末尾添加：
```
# Yuque API config
.claude/yuque.json
```

- [ ] **Step 3: 提交骨架**

```bash
cd D:/git/copilot-skills
git add skills/yuquer/SKILL.md
git commit -m "feat(yuquer): add SKILL.md skeleton with frontmatter and config"
```

---

### Task 2: 添加 API 调用模板 — 配置读取 + 读操作通用模式

**Files:**
- Modify: `skills/yuquer/SKILL.md`（追加内容）

- [ ] **Step 1: 在 SKILL.md 的安全规则之后追加 API 调用模板**

```markdown
## API 调用模板

所有 API 调用前先读取配置：

```bash
# 读取配置（每次操作前执行）
python -c "
import json
with open('.claude/yuque.json') as f:
    cfg = json.load(f)
print(f'BASE_URL={cfg[\"baseUrl\"]}')
print(f'TOKEN={cfg[\"token\"]}')
if 'downloadDir' in cfg:
    print(f'DOWNLOAD_DIR={cfg[\"downloadDir\"]}')
"
```

如果 `.claude/yuque.json` 不存在或缺少 `token`/`baseUrl`，提示用户：

> ⚠️ 请先配置语雀凭证。在项目根目录创建 `.claude/yuque.json`：
> ```json
> {
>   "token": "<你的团队 Token>",
>   "baseUrl": "https://your-team.yuque.com"
> }
> ```

### 读操作通用模式

使用 curl 调用，认证头 `X-Auth-Token`：

```bash
# 通用读请求模板
curl -s -H "X-Auth-Token: <TOKEN>" "<BASE_URL>/api/v2/..."
```

### 写操作通用模式

使用 Python urllib（避免 Windows curl 编码问题）：

```python
import json, urllib.request

# 读取配置
with open('.claude/yuque.json') as f:
    cfg = json.load(f)

BASE_URL = cfg['baseUrl']
TOKEN = cfg['token']

payload = json.dumps({
    # 按具体接口填写
}).encode('utf-8')

req = urllib.request.Request(
    f'{BASE_URL}/api/v2/...',
    data=payload,
    headers={
        'X-Auth-Token': TOKEN,
        'Content-Type': 'application/json'
    },
    method='POST'  # or 'PUT'
)

with urllib.request.urlopen(req) as resp:
    result = json.loads(resp.read().decode('utf-8'))
    print(json.dumps(result, ensure_ascii=False, indent=2))
```

### 错误处理

| HTTP 状态码 | 处理方式 |
|------------|---------|
| 400 | 检查路径参数、查询参数、枚举值 |
| 401 | Token 无效/过期 → 提示检查 `.claude/yuque.json` |
| 403 | 无权限 → 提示资源不在 Token 权限范围 |
| 404 | 资源不存在 → 检查 repo_id/doc_id/slug |
| 422 | 参数校验失败 → 检查必填字段（title、body 等） |
| 429 | 速率限制 → 等待后重试（每小时 5000 次，每秒 100 次） |
| 500 | 语雀服务异常 → 稍后重试 |
```

- [ ] **Step 2: 提交**

```bash
cd D:/git/copilot-skills
git add skills/yuquer/SKILL.md
git commit -m "feat(yuquer): add API call templates and error handling"
```

---

### Task 3: 添加流程 1-2 — 验证连通性 + 查询/搜索文档

**Files:**
- Modify: `skills/yuquer/SKILL.md`（追加内容）

- [ ] **Step 1: 在 API 调用模板之后追加流程 1 和流程 2**

```markdown
## 执行流程

收到请求后，根据触发词判断场景类型，执行对应流程。

---

### 流程 1：验证连通性

**触发词**："测试语雀连接"、"检查 token"、"语雀连接状态"

1. 读取 `.claude/yuque.json`，获取 token 和 baseUrl
2. 调用用户信息接口验证：

```bash
curl -s -H "X-Auth-Token: <TOKEN>" "<BASE_URL>/api/v2/user" | python -c "
import sys, json
data = json.load(sys.stdin)
if 'data' in data:
    u = data['data']
    print(f'✅ 连接成功')
    print(f'  用户: {u.get(\"name\", \"N/A\")}')
    print(f'  登录名: {u.get(\"login\", \"N/A\")}')
    print(f'  ID: {u.get(\"id\", \"N/A\")}')
else:
    print(f'❌ 连接失败: {data}')
"
```

3. 输出连接状态和用户信息

---

### 流程 2：查询/搜索文档

**触发词**："搜索 xxx"、"查找文档"、"列出知识库"、"看看有什么知识库"、"列出文档"

根据用户意图判断子场景：

#### 场景 2a：全局搜索

用户给出关键词搜索文档或知识库。

```bash
curl -s -H "X-Auth-Token: <TOKEN>" "<BASE_URL>/api/v2/search?q=<关键词>&type=doc&limit=20" | python -c "
import sys, json
data = json.load(sys.stdin)
if 'data' in data:
    for item in data['data']:
        print(f'- [{item.get(\"type\",\"?\")}] {item.get(\"title\",\"N/A\")}')
        print(f'  slug: {item.get(\"slug\",\"N/A\")} | id: {item.get(\"id\",\"N/A\")}')
else:
    print(f'未找到结果')
"
```

#### 场景 2b：列出知识库

用户说"列出知识库"、"看看有什么知识库"。

需要先获取 group_id（团队 ID）：

```bash
# 获取当前用户所属团队
curl -s -H "X-Auth-Token: <TOKEN>" "<BASE_URL>/api/v2/user" | python -c "
import sys, json
data = json.load(sys.stdin)
groups = data.get('data', {}).get('groups', [])
if groups:
    for g in groups:
        print(f'- {g.get(\"name\",\"N/A\")} (id: {g.get(\"id\",\"N/A\")}, login: {g.get(\"login\",\"N/A\")})')
else:
    print('未找到团队信息')
"
```

然后列出团队下的知识库：

```bash
curl -s -H "X-Auth-Token: <TOKEN>" "<BASE_URL>/api/v2/groups/<group_id>/repos" | python -c "
import sys, json
data = json.load(sys.stdin)
if 'data' in data:
    for repo in data['data']:
        print(f'- {repo.get(\"name\",\"N/A\")} (slug: {repo.get(\"slug\",\"N/A\")}, id: {repo.get(\"id\",\"N/A\")})')
        if repo.get('description'):
            print(f'  {repo[\"description\"][:80]}')
else:
    print('未找到知识库')
"
```

#### 场景 2c：列出知识库下的文档

用户说"列出 xxx 知识库的文档"、"看看知识库有什么文档"。

```bash
curl -s -H "X-Auth-Token: <TOKEN>" "<BASE_URL>/api/v2/repos/<repo_id>/docs?limit=50" | python -c "
import sys, json
data = json.load(sys.stdin)
if 'data' in data:
    for doc in data['data']:
        print(f'- {doc.get(\"title\",\"N/A\")} (slug: {doc.get(\"slug\",\"N/A\")}, id: {doc.get(\"id\",\"N/A\")})')
else:
    print('未找到文档')
"
```

**资源定位**：支持以下方式指定 repo_id：
- 直接给 repo_id 数字
- 给 `group_login/book_slug` 路径 → 先调 `GET /api/v2/repos/{group_login}/{book_slug}` 获取 repo_id

#### 场景 2d：读取文档详情

用户说"读取 xxx 文档"、"看看文档内容"、"查看文档详情"。

```bash
curl -s -H "X-Auth-Token: <TOKEN>" "<BASE_URL>/api/v2/repos/<repo_id>/docs/<doc_id>" | python -c "
import sys, json
data = json.load(sys.stdin)
if 'data' in data:
    doc = data['data']
    print(f'# {doc.get(\"title\",\"N/A\")}')
    print(f'slug: {doc.get(\"slug\",\"N/A\")} | id: {doc.get(\"id\",\"N/A\")}')
    print(f'格式: {doc.get(\"format\",\"N/A\")} | 字数: {doc.get(\"word_count\",0)}')
    print(f'更新时间: {doc.get(\"updated_at\",\"N/A\")}')
    print()
    print(doc.get('body', '（无内容）'))
else:
    print(f'文档不存在或无权限访问')
"
```

**资源定位**：支持以下方式：
- `repo_id/doc_id` → `GET /api/v2/repos/{repo_id}/docs/{doc_id}`
- `group_login/book_slug/doc_slug` → `GET /api/v2/repos/{group_login}/{book_slug}/docs/{doc_slug}`
```

- [ ] **Step 2: 提交**

```bash
cd D:/git/copilot-skills
git add skills/yuquer/SKILL.md
git commit -m "feat(yuquer): add flow 1-2 (connectivity check + query/search)"
```

---

### Task 4: 添加流程 3-4 — 创建文档 + 更新文档

**Files:**
- Modify: `skills/yuquer/SKILL.md`（追加内容）

- [ ] **Step 1: 在流程 2 之后追加流程 3 和流程 4**

```markdown
---

### 流程 3：创建文档

**触发词**："新建文档"、"创建文档"、"把内容发到语雀"、"在 xxx 知识库创建文章"

1. 确定目标知识库（通过搜索或直接指定 repo_id）
2. 确认文档内容（title + body），默认 format=markdown
3. **展示创建计划**，等用户确认：
   > 📝 即将创建文档：
   > - 知识库：{repo_name} (id: {repo_id})
   > - 标题：{title}
   > - 格式：markdown
   > - 字数：约 {body_length} 字
   >
   > 确认创建吗？

4. 用户确认后执行创建：

```python
import json, urllib.request

with open('.claude/yuque.json') as f:
    cfg = json.load(f)

payload = json.dumps({
    'title': '<文档标题>',
    'slug': '<可选自定义slug>',
    'body': '<Markdown内容>',
    'format': 'markdown',
    'public': 0
}).encode('utf-8')

req = urllib.request.Request(
    f'{cfg["baseUrl"]}/api/v2/repos/<repo_id>/docs',
    data=payload,
    headers={
        'X-Auth-Token': cfg['token'],
        'Content-Type': 'application/json'
    },
    method='POST'
)

with urllib.request.urlopen(req) as resp:
    result = json.loads(resp.read().decode('utf-8'))
    doc = result.get('data', {})
    print(f'✅ 文档创建成功')
    print(f'  标题: {doc.get("title","N/A")}')
    print(f'  slug: {doc.get("slug","N/A")}')
    print(f'  id: {doc.get("id","N/A")}')
    print(f'  URL: {cfg["baseUrl"]}/{doc.get("slug","N/A")}')
```

5. 如果用户要求放到特定目录位置 → 执行流程 6 更新 TOC

---

### 流程 4：更新文档

**触发词**："更新文档"、"修改文档"、"追加内容到语雀"、"同步内容到语雀"

1. **先读取**当前文档内容（防止覆盖）

```bash
curl -s -H "X-Auth-Token: <TOKEN>" "<BASE_URL>/api/v2/repos/<repo_id>/docs/<doc_id>"
```

2. 根据用户意图处理内容：
   - **追加**：在现有 body 末尾追加新内容
   - **替换**：使用用户提供的新内容完全替换
   - **修改标题/slug**：只更新指定字段，保留 body 不变

3. **展示更新计划**，等用户确认：
   > 📝 即将更新文档：
   > - 文档：{title} (id: {doc_id})
   > - 操作：{追加/替换/修改}
   > - 变更摘要：{简要描述变更内容}
   >
   > 确认更新吗？

4. 用户确认后执行更新：

```python
import json, urllib.request

with open('.claude/yuque.json') as f:
    cfg = json.load(f)

payload = json.dumps({
    'title': '<更新后标题>',      # 可选，不修改则不传
    'slug': '<更新后slug>',       # 可选
    'body': '<更新后完整body>'    # 必须传完整内容，不能只传变更部分
}).encode('utf-8')

req = urllib.request.Request(
    f'{cfg["baseUrl"]}/api/v2/repos/<repo_id>/docs/<doc_id>',
    data=payload,
    headers={
        'X-Auth-Token': cfg['token'],
        'Content-Type': 'application/json'
    },
    method='PUT'
)

with urllib.request.urlopen(req) as resp:
    result = json.loads(resp.read().decode('utf-8'))
    doc = result.get('data', {})
    print(f'✅ 文档更新成功')
    print(f'  标题: {doc.get("title","N/A")}')
    print(f'  更新时间: {doc.get("updated_at","N/A")}')
```
```

- [ ] **Step 2: 提交**

```bash
cd D:/git/copilot-skills
git add skills/yuquer/SKILL.md
git commit -m "feat(yuquer): add flow 3-4 (create + update documents)"
```

---

### Task 5: 添加流程 5-6 — 下载文档 + 目录管理

**Files:**
- Modify: `skills/yuquer/SKILL.md`（追加内容）

- [ ] **Step 1: 在流程 4 之后追加流程 5 和流程 6**

```markdown
---

### 流程 5：下载文档

**触发词**："下载文档"、"导出文档"、"保存文档到本地"、"批量下载"

#### 路径确定

按优先级确定保存路径：
1. 用户明确指定的路径 → 使用指定路径
2. `.claude/yuque.json` 中的 `downloadDir` → 使用配置路径
3. 都没有 → 提示用户：
   > 📂 请指定下载路径，或在 `.claude/yuque.json` 中配置 `downloadDir`。

#### 单文档下载

1. 读取文档详情获取 body
2. 构建文件内容（含 frontmatter 元数据）
3. 保存到本地

```python
import json, urllib.request, os

with open('.claude/yuque.json') as f:
    cfg = json.load(f)

# 1. 读取文档详情
req = urllib.request.Request(
    f'{cfg["baseUrl"]}/api/v2/repos/<repo_id>/docs/<doc_id>',
    headers={'X-Auth-Token': cfg['token']}
)
with urllib.request.urlopen(req) as resp:
    result = json.loads(resp.read().decode('utf-8'))
    doc = result['data']

# 2. 确定保存路径
target_dir = '<用户指定路径 或 cfg["downloadDir"]>'
os.makedirs(target_dir, exist_ok=True)

# 3. 构建 Markdown（含 frontmatter）
frontmatter = f"""---
title: "{doc.get('title', '')}"
slug: "{doc.get('slug', '')}"
doc_id: "{doc.get('id', '')}"
repo_id: "{doc.get('repo_id', '')}"
updated_at: "{doc.get('updated_at', '')}"
format: "{doc.get('format', 'markdown')}"
---

"""
content = frontmatter + doc.get('body', '')

# 4. 写入文件
filename = doc.get('slug', str(doc.get('id', 'doc'))) + '.md'
filepath = os.path.join(target_dir, filename)
with open(filepath, 'w', encoding='utf-8') as f:
    f.write(content)

file_size = os.path.getsize(filepath)
print(f'✅ 文档已下载')
print(f'  标题: {doc.get("title", "")}')
print(f'  保存到: {filepath}')
print(f'  文件大小: {file_size} 字节')
```

#### 批量下载知识库

用户说"下载整个知识库"、"导出知识库所有文档"。

```python
import json, urllib.request, os, time

with open('.claude/yuque.json') as f:
    cfg = json.load(f)

BASE = cfg['baseUrl']
TOKEN = cfg['token']
target_dir = '<用户指定路径 或 cfg["downloadDir"]>/<book_slug>'
os.makedirs(target_dir, exist_ok=True)

headers = {'X-Auth-Token': TOKEN}

# 1. 获取文档列表
req = urllib.request.Request(f'{BASE}/api/v2/repos/<repo_id>/docs?limit=100', headers=headers)
with urllib.request.urlopen(req) as resp:
    docs = json.loads(resp.read().decode('utf-8'))['data']

print(f'📚 共 {len(docs)} 篇文档，开始下载...')

# 2. 逐个下载
for i, doc_summary in enumerate(docs):
    doc_id = doc_summary['id']
    try:
        req = urllib.request.Request(
            f'{BASE}/api/v2/repos/<repo_id>/docs/{doc_id}',
            headers=headers
        )
        with urllib.request.urlopen(req) as resp:
            doc = json.loads(resp.read().decode('utf-8'))['data']

        frontmatter = f"""---
title: "{doc.get('title', '')}"
slug: "{doc.get('slug', '')}"
doc_id: "{doc.get('id', '')}"
updated_at: "{doc.get('updated_at', '')}"
---

"""
        content = frontmatter + doc.get('body', '')
        filename = doc.get('slug', str(doc_id)) + '.md'
        filepath = os.path.join(target_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)

        print(f'  [{i+1}/{len(docs)}] {doc.get("title", "")}')
        time.sleep(0.1)  # 避免触发速率限制
    except Exception as e:
        print(f'  [{i+1}/{len(docs)}] ❌ 失败: {doc_summary.get("title","")} - {e}')

print(f'\n✅ 下载完成，保存到: {target_dir}')
```

---

### 流程 6：目录管理

**触发词**："查看目录结构"、"目录结构"、"把文档放到某目录下"、"添加到目录"

#### 读取目录

```bash
curl -s -H "X-Auth-Token: <TOKEN>" "<BASE_URL>/api/v2/repos/<repo_id>/toc" | python -c "
import sys, json

data = json.load(sys.stdin)
toc = data.get('data', [])

def print_tree(nodes, indent=0):
    for node in nodes:
        prefix = '  ' * indent
        icon = '📁' if node.get('type') == 'section' else '📄'
        title = node.get('title', 'N/A')
        nid = node.get('id', '')
        print(f'{prefix}{icon} {title} (uuid: {nid})')
        children = node.get('children', [])
        if children:
            print_tree(children, indent + 1)

print_tree(toc)
"
```

#### 添加文档到目录

⚠️ 创建文档后不会自动出现在目录中，需要手动添加到 TOC。

1. 先读取当前 TOC 获取完整的节点列表和 UUID
2. 在目标位置添加新节点（appendNode）
3. 仅允许**添加**操作，不允许删除节点

```python
import json, urllib.request

with open('.claude/yuque.json') as f:
    cfg = json.load(f)

# 构建 TOC 更新请求
# 注意：toc 参数是完整的目录 JSON 数组，需要包含现有所有节点 + 新增节点
# 新增节点格式：
# {"type": "DOC", "id": "<doc_id>", "title": "<文档标题>", "uuid": "<自动生成>"}

# 建议：先读取当前 TOC，在合适位置插入新节点，再整体提交
payload = json.dumps({
    'toc': '<完整的目录 JSON 数组>'
}).encode('utf-8')

req = urllib.request.Request(
    f'{cfg["baseUrl"]}/api/v2/repos/<repo_id>/toc',
    data=payload,
    headers={
        'X-Auth-Token': cfg['token'],
        'Content-Type': 'application/json'
    },
    method='PUT'
)

with urllib.request.urlopen(req) as resp:
    result = json.loads(resp.read().decode('utf-8'))
    print(f'✅ 目录更新成功')
```

⚠️ **安全限制**：
- 更新 TOC 时，必须保留所有现有节点，只做添加/移动操作
- 不要删除任何现有节点
- 操作前先读取当前 TOC 并展示给用户确认
```

- [ ] **Step 2: 提交**

```bash
cd D:/git/copilot-skills
git add skills/yuquer/SKILL.md
git commit -m "feat(yuquer): add flow 5-6 (download docs + TOC management)"
```

---

### Task 6: 添加资源定位指南 + 文档版本 + 注意事项

**Files:**
- Modify: `skills/yuquer/SKILL.md`（追加内容）

- [ ] **Step 1: 在流程 6 之后追加资源定位和注意事项**

```markdown
## 资源定位

语雀 API 支持多种方式定位资源，按可读性优先选择：

### 知识库定位

| 方式 | API 路径 | 适用场景 |
|------|---------|---------|
| slug 路径 | `/api/v2/repos/{group_login}/{book_slug}` | 用户给了语雀 URL 路径 |
| ID | `/api/v2/repos/{repo_id}` | 已知知识库 ID |

### 文档定位

| 方式 | API 路径 | 适用场景 |
|------|---------|---------|
| slug 路径 | `/api/v2/repos/{group_login}/{book_slug}/docs/{doc_slug}` | 用户给了完整语雀 URL |
| repo_id + doc_slug | `/api/v2/repos/{repo_id}/docs/{doc_slug}` | 已知知识库 ID + 文档 slug |
| repo_id + doc_id | `/api/v2/repos/{repo_id}/docs/{doc_id}` | 已知两个 ID，最快捷 |

### 从语雀 URL 提取参数

当用户给了一个语雀文档 URL，如 `https://team.yuque.com/team-space/handbook/api-guide`：
- `group_login` = `team-space`
- `book_slug` = `handbook`
- `doc_slug` = `api-guide`

## 文档版本

查看文档历史版本：

```bash
curl -s -H "X-Auth-Token: <TOKEN>" "<BASE_URL>/api/v2/repos/<repo_id>/docs/<doc_id>/versions" | python -c "
import sys, json
data = json.load(sys.stdin)
if 'data' in data:
    for v in data['data']:
        print(f'- v{v.get(\"version\",0)} | {v.get(\"title\",\"N/A\")} | {v.get(\"created_at\",\"N/A\")}')
else:
    print('无版本记录')
"
```

## 注意事项

- 语雀 API 速率限制：每小时 5000 次，每秒 100 次，所有 Token 共享
- 响应头 `X-RateLimit-Remaining` 可查看剩余次数
- 创建文档后不会自动添加到目录，需额外调用 TOC 更新接口
- 文档 body 字段返回 Markdown 格式（对 markdown 类型的文档）
- `lake` 类型文档（表格、画板等）body 可能为空，无法通过 API 获取内容
- 默认使用 markdown 格式创建/更新文档，除非用户明确要求其他格式
- 所有写操作（创建/更新）前必须展示操作计划并等待用户确认
```

- [ ] **Step 2: 提交**

```bash
cd D:/git/copilot-skills
git add skills/yuquer/SKILL.md
git commit -m "feat(yuquer): add resource location guide, versions, and notes"
```

---

### Task 7: 最终验证 — 检查文件完整性和 .gitignore

**Files:**
- Read: `skills/yuquer/SKILL.md`
- Read: `.gitignore`

- [ ] **Step 1: 验证 SKILL.md 结构完整性**

读取 `skills/yuquer/SKILL.md`，确认包含以下所有段落：
- [ ] frontmatter（name、description）
- [ ] 标题和概述
- [ ] 触发条件
- [ ] 前置条件
- [ ] 配置说明
- [ ] 安全规则
- [ ] API 调用模板（配置读取 + 读操作 + 写操作 + 错误处理）
- [ ] 流程 1：验证连通性
- [ ] 流程 2：查询/搜索文档（2a-2d 四个子场景）
- [ ] 流程 3：创建文档
- [ ] 流程 4：更新文档
- [ ] 流程 5：下载文档（单文档 + 批量）
- [ ] 流程 6：目录管理
- [ ] 资源定位指南
- [ ] 文档版本
- [ ] 注意事项

- [ ] **Step 2: 确认 .gitignore 包含 yuque.json**

运行: `grep -c "yuque.json" D:/git/copilot-skills/.gitignore`
预期: `1` 或已被 `.claude/` 通配符规则覆盖

如果未覆盖，添加 `.claude/yuque.json` 到 `.gitignore`。

- [ ] **Step 3: 最终提交**

如果有 .gitignore 变更：
```bash
cd D:/git/copilot-skills
git add .gitignore
git commit -m "chore: add yuque.json to gitignore"
```
```
