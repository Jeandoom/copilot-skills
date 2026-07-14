# 凭证管理统一方案 — 设计规格

> 2026-07-14 · 设计 + 试点（langfuser / jenkinser）

---

## 背景

当前 11 个 skill 各自存储外部平台凭证，形成 3 套互不兼容的机制（`.env` / `config.json` / `.claude/*.json`），导致凭证管理混乱、代码重复、泄露风险高。需要一套统一方案：一个中心存储 + 一个共享 API，所有 skill 都通过同一接口读写凭证。

---

## 方案选择：中心化 `.env` + 环境变量

**核心决策**：统一 `.env` 文件 + 环境变量作为凭证传输介质，提供一个共享 Python API 包负责解析、校验、注入、测试。

**为什么选这个**：
1. **`.env` 是社区共识标准**，Python 生态有 `python-dotenv` 成熟库
2. **与现有 stock-analysis 一致**，唯一已用此模式，降低迁移成本
3. **环境变量优先**，兼容 `os.getenv()` 现有习惯，也兼容 CI 注入
4. **`.env` 文件天然可 git-ignorable**，比 JSON 配置更不容易意外提交
5. **比 OS 密钥链实现简单**，跨平台一致，无需系统管理员权限

---

## 设计架构

### 1. 中心化凭证库

```
~/.claude/credentials.env          ← 用户级凭证（所有 skill 共享）
<project>/.claude/credentials.env  ← 项目级凭证（优先级高于用户级）
```

**格式**（标准 `.env`，多行注释 `#`，键值对 `KEY=VALUE`）：

```env
# langfuser
LANGFUSE_PUBLIC_KEY=pk-xxxxxxxxxxxxxxxx
LANGFUSE_SECRET_KEY=sk-xxxxxxxxxxxxxxxx
LANGFUSE_HOST=https://cloud.langfuse.com
LANGFUSE_ENVIRONMENT=production

# jenkinser
JENKINS_URL=https://jenkins.example.com
JENKINS_USERNAME=builduser
JENKINS_API_TOKEN=xxxxxxxxxxxxxxxx

# stock-analysis
TUSHARE_TOKEN=xxxxxxx
CLICKHOUSE_HOST=localhost
CLICKHOUSE_PORT=9000
CLICKHOUSE_USER=default
CLICKHOUSE_PASSWORD=
CLICKHOUSE_DATABASE=stock
```

**命名规范**：`<SKILL_NAME_UPPER>_<FIELD_NAME>`，全大写，下划线分隔。

### 2. 凭证读取优先级（高 → 低）

```
环境变量（进程继承）
    ↓ 未设置
项目级 .claude/credentials.env
    ↓ 未设置
用户级 ~/.claude/credentials.env
    ↓ 未设置
抛出明确错误提示（含安装/配置指引）
```

### 3. 共享 API 包 `scripts/credentials/`

提供标准接口，所有 skill 通过它读取凭证，不再各自 `json.load(config.json)` 或 `os.getenv()` 散点调用。

```
scripts/credentials/
├── __init__.py          # 包入口，暴露公共 API
├── store.py             # 中心化 .env 读写（load/save/validate）
├── commands.py          # CLI 子命令实现（list/setup/delete/test）
└── errors.py            # 自定义异常
```

#### 公共 API

| 函数 | 说明 |
|------|------|
| `get_credential(name: str, field: str) -> str` | 按 `<SKILL>_<FIELD>` 读取，自动遍历优先级链 |
| `has_credential(name: str, field: str) -> bool` | 检查凭证是否存在 |
| `save_credential(name: str, field: str, value: str)` | 写入用户级 `.env`（交互式） |
| `load_credentials() -> dict[str, str]` | 加载全部凭证 |
| `validate_credential(name: str) -> list[str]` | 校验某 skill 所有必填字段 |
| `test_credential(name: str) -> bool` | 调用平台 API 验证连通性 |

#### CLI 入口

```bash
python -m scripts.credentials list                    # 列出已配置凭证
python -m scripts.credentials setup <skill>           # 交互式配置某 skill
python -m scripts.credentials delete <skill> <field>  # 删除某字段
python -m scripts.credentials test <skill>            # 测试连通性
python -m scripts.credentials show <skill>            # 显示凭证状态（掩码）
```

### 4. 各 skill 接入方式

**改造前（当前）**：
```python
# langfuser/scripts/setup.py 自己写
cfg = json.loads(Path("config.json").read_text())
token = cfg.get("langfuse_secret_key", "")
```

**改造后**：
```python
from credentials import get_credential, validate_credential

# 读取凭证
secret_key = get_credential("LANGFUSE", "SECRET_KEY")   # 自动按优先级链查找
host = get_credential("LANGFUSE", "HOST")

# 校验（启动时或首次使用时）
missing = validate_credential("LANGFUSE")
if missing:
    raise CredentialsMissing(f"缺失字段: {missing}")

# 配置（安装/初始化时调用 CLI）
# python -m scripts.credentials setup langfuser
```

### 5. 凭证掩码与安全

- `.env` 文件权限：`0600`（仅所有者可读）
- CLI 读取/显示时自动掩码：`sk-xxxxxxxxxxxx` → `sk-xxxxxxxx****`（显示前 12 位）
- `show` 命令显示状态而非明文值
- `.env` 不在 `install.py` 的 `SENSITIVE` 集合中——因为它本就不分发（用户级在 `~/.claude/`，项目级在 `.claude/`，均已 `.gitignore`）

### 6. `install.py` 调整

- 保留 `SENSITIVE` 排除集（`config.json`、`.env` 等）——已安装的 skill 不含凭证文件
- **新增**：安装 skill 时，自动检测并清理旧版 `config.json`（若发现，提示用户迁移凭证到 `.env`）
- 可选 `--init-credentials` 参数：安装后立即运行 `python -m scripts.credentials setup <skill>`

---

## 试点方案

### 试点 skill：langfuser（sk/pk 凭证）+ jenkinser（url/user/token 凭证）

**选这两个的理由**：
- 代表两种典型凭证类型（API key 对 + HTTP Basic）
- 配置字段数量适中（langfuser 4 个，jenkinser 3 个）
- 改造后能验证：`save_credential`（交互式）+ `get_credential`（自动读取）+ `test_credential`（连通性测试）+ `validate_credential`（必填校验）

### 试点步骤

1. **创建 `scripts/credentials/` 包**（核心 API + CLI）
2. **改造 langfuser**：
   - 删除 `skills/langfuser/scripts/setup.py` 自有的 `load_config`/`save_config`/`mask`/`prompt_input`
   - `setup.py` 改为调用 `python -m scripts.credentials setup langfuser`
   - 运行时读取凭证用 `get_credential("LANGFUSE", ...)`
3. **改造 jenkinser**：同上，字段名映射 `JENKINS_URL`/`JENKINS_USERNAME`/`JENKINS_API_TOKEN`
4. **测试**：`python -m scripts.credentials test langfuser` → 真实 API 验证
5. **迁移脚本**：可选，从旧 `config.json` 读取值写入 `.env`

---

## 现有 skill 迁移清单（试点后分批）

| skill | 旧凭证字段 | 新凭证字段 | 优先级 |
|-------|-----------|-----------|--------|
| stock-analysis | `TUSHARE_TOKEN`、`CLICKHOUSE_*` | 同（已有 env 兼容） | 无需改造 |
| langfuser | `langfuse_public_key`、`secret_key`、`host`、`environment` | `LANGFUSE_*` | **试点** |
| jenkinser | `jenkins_url`、`username`、`api_token` | `JENKINS_URL`、`JENKINS_USERNAME`、`JENKINS_API_TOKEN` | **试点** |
| gitlaber | `token`（在 `config.json`） | `JH_TOKEN` | 第二批 |
| opser | `username`、`password` | `OPS_USERNAME`、`OPS_PASSWORD` | 第二批 |
| slser | `access_key_id`、`access_key_secret`、`project`、`logstore` | `SLS_*` | 第二批 |
| tb | `.teambition` 文件 | `TB_MCP_SERVER`、`TB_USERID` | 第三批 |
| yuquer | `.claude/yuque.json` | `YUQUE_TOKEN`、`YUQUE_BASE_URL` | 第三批 |
| apifoxer | `.claude/apifox.json` | `APIFOX_PROJECT_ID`、`APIFOX_ACCESS_TOKEN` | 第三批 |

---

## 设计自审

- [x] 命名规范明确（`SKILL_FIELD` 全大写）
- [x] 优先级链清晰（env → 项目级 → 用户级）
- [x] 安全处理：掩码 + 0600 权限 + `.gitignore`
- [x] 向后兼容：env var 优先，不破坏现有 env 配置
- [x] 试点 scope 合理：2 个 skill 覆盖核心功能
- [x] 无歧义：`.env` 格式、键名、路径均明确定义
