# yuquer Skill 设计文档

> 日期: 2026-06-08
> 状态: 已批准

## 概述

yuquer 是一个语雀（Yuque）文档操作 skill，支持查询、同步（新增/更新）、下载语雀知识库文档。使用团队 Token 认证，采用纯指令式风格（单一 SKILL.md），Claude 直接通过 curl/python 调用语雀 OpenAPI v2。

## 设计决策

| 决策 | 选择 | 原因 |
|------|------|------|
| 风格 | 纯指令式（单一 SKILL.md） | 与 gitlaber/apifoxer 风格一致，零脚本依赖 |
| 认证 | 团队 Token（自动绑定） | Token 已绑定团队，无需指定团队名 |
| 配置 | `.claude/yuque.json` | 与项目其他 skill 配置方式一致 |
| 下载格式 | Markdown | 语雀 API body 字段直接返回 Markdown |
| 删除操作 | 禁止 | 引导用户去语雀平台操作 |

## Section 1: 配置与认证

### 配置文件

**路径**: `.claude/yuque.json`

```json
{
  "token": "your_team_token_here",
  "baseUrl": "https://your-team.yuque.com",
  "downloadDir": "D:/docs/yuque"
}
```

字段说明:
- `token`: 团队 API Token，用于 `X-Auth-Token` 请求头
- `baseUrl`: 团队子域名（语雀空间资源必须用子域名访问）
- `downloadDir`: 文档下载的默认保存路径（可选）

**Token 读取逻辑**: 每次操作前从 `.claude/yuque.json` 读取 token 和 baseUrl，不存在则提示用户配置。

**安全**: `.claude/yuque.json` 加入 `.gitignore`，不提交到版本控制。

## Section 2: API 能力范围

### 查询（Read）

| 操作 | API | 说明 |
|------|-----|------|
| 用户信息 | `GET /api/v2/user` | 验证 Token 有效性 |
| 心跳检测 | `GET /api/v2/app/heartbeat` | 测试连通性 |
| 搜索 | `GET /api/v2/search` | 全局搜索文档/知识库 |
| 列出知识库 | `GET /api/v2/groups/{group_id}/repos` | 查看团队下所有知识库 |
| 知识库详情 | `GET /api/v2/repos/{repo_id}` | 按 ID 或 slug 路径获取 |
| 列出文档 | `GET /api/v2/repos/{repo_id}/docs` | 知识库下的文档列表 |
| 文档详情 | `GET /api/v2/repos/{repo_id}/docs/{doc_id}` | 获取文档内容（含 body） |
| 读取目录 | `GET /api/v2/repos/{repo_id}/toc` | 知识库 TOC 结构 |
| 文档版本 | `GET /api/v2/repos/{repo_id}/docs/{doc_id}/versions` | 文档历史版本 |

### 同步（Write — 新增/更新）

| 操作 | API | 说明 |
|------|-----|------|
| 创建文档 | `POST /api/v2/repos/{repo_id}/docs` | 新建文档，默认 Markdown 格式 |
| 更新文档 | `PUT /api/v2/repos/{repo_id}/docs/{doc_id}` | 更新文档标题/内容 |
| 更新目录 | `PUT /api/v2/repos/{repo_id}/toc` | 将文档加入目录 |

### 下载

| 操作 | 说明 |
|------|------|
| 下载文档 | 读取文档详情，将 `body`（Markdown）保存为本地 `.md` 文件 |
| 批量下载 | 遍历知识库文档列表，逐个下载保存到本地目录 |

### 安全规则

- 允许：查询、创建、更新、下载
- 禁止：删除文档、删除知识库、删除目录节点、删除团队成员
- 更新前必须先读取：更新文档前先 read 当前内容，防止覆盖

## Section 3: 核心工作流

### 流程 1: 验证连通性

触发词: "测试语雀连接"、"检查 token"

1. 读取 `.claude/yuque.json`
2. 调用 `GET /api/v2/user` 验证 Token
3. 输出: 用户名、团队名、连接状态

### 流程 2: 查询/搜索文档

触发词: "搜索 xxx"、"查找文档"、"列出知识库"

1. 判断查询类型:
   - 关键词搜索 → `GET /api/v2/search?q=xxx`
   - 列知识库 → `GET /api/v2/groups/{group_id}/repos`
   - 列文档 → `GET /api/v2/repos/{repo_id}/docs`
   - 读文档内容 → `GET /api/v2/repos/{repo_id}/docs/{doc_id}`
2. 返回结果，文档内容以 Markdown 展示

资源定位优先级: `group_login/book_slug/doc_slug` > `repo_id/doc_id`

### 流程 3: 创建文档

触发词: "新建文档"、"把这段内容发到语雀"、"在 xxx 知识库创建文章"

1. 读取目标知识库信息（通过名称搜索或直接指定 repo_id）
2. 构建 payload: `title`、`body`、`slug`（可选）、`format`（默认 markdown）
3. 调用 `POST /api/v2/repos/{repo_id}/docs`
4. 创建成功后，如果用户指定了目录位置 → 读取当前 TOC → 更新 TOC 添加文档
5. 输出: 文档标题、URL、slug

### 流程 4: 更新文档

触发词: "更新/修改这篇文档"、"追加内容到语雀文档"

1. 先读取当前文档内容（防覆盖）
2. 根据用户意图合并内容（追加 or 替换）
3. 调用 `PUT /api/v2/repos/{repo_id}/docs/{doc_id}`
4. 输出: 更新前后对比摘要

### 流程 5: 下载文档

触发词: "下载这篇文档"、"把知识库导出到本地"

**路径规则**（优先级从高到低）:
1. 用户明确指定的路径
2. `.claude/yuque.json` 中的 `downloadDir` 配置
3. 都没有 → 提示用户指定路径或配置默认路径

**保存规则**:
- 单文档: `{targetDir}/{doc_slug}.md`
- 批量下载: `{targetDir}/{book_slug}/{doc_slug}.md`
- 路径不存在时自动创建目录
- 文件头部插入语雀元数据 frontmatter（标题、slug、更新时间）

执行步骤:
1. 读取文档详情（获取 body）
2. 保存为本地 `.md` 文件
3. 输出: 保存路径、文件大小

### 流程 6: 目录管理

触发词: "查看目录结构"、"把文档放到某目录下"

1. 读取当前 TOC: `GET /api/v2/repos/{repo_id}/toc`
2. 展示树形结构
3. 移动/添加文档到目录 → `PUT /api/v2/repos/{repo_id}/toc`
4. 仅允许添加和移动，不允许删除节点

## Section 4: 错误处理与速率限制

### HTTP 状态码处理

| 状态码 | 含义 | 处理方式 |
|--------|------|----------|
| 200 | 成功 | 正常返回 |
| 400 | 请求参数错误 | 检查路径参数、查询参数、枚举值 |
| 401 | Token 无效/缺失 | 提示检查 `.claude/yuque.json` 中的 token |
| 403 | 无权限 | 提示该资源不在 Token 权限范围内 |
| 404 | 资源不存在 | 检查 repo_id/doc_id/slug 是否正确 |
| 422 | 参数校验失败 | 检查必填字段（title、body 等） |
| 429 | 速率限制 | 语雀限制: 每小时 5000 次，每秒 100 次；提示等待后重试 |
| 500 | 服务端错误 | 提示语雀服务异常，稍后重试 |

### 关键响应头

- `X-RateLimit-Limit`: 总请求次数限制
- `X-RateLimit-Remaining`: 剩余次数
- 429 时输出剩余次数提示用户

### 安全守卫

- 写操作前确认: 创建/更新文档前展示目标信息，等用户确认
- 禁止删除: 识别"删除"、"移除"等意图时拒绝执行，引导用户去语雀平台操作
- 更新前必读: 先 GET 再 PUT，防止意外覆盖

## 文件结构

```
skills/yuquer/
└── SKILL.md          # 唯一文件，包含所有指令和 API 模板
```

配置文件（项目级，不在 skill 目录内）:
```
.claude/yuque.json    # Token 和 baseUrl 配置（.gitignore 排除）
```
