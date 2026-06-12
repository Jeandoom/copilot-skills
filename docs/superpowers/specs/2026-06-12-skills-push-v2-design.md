# skills-push v2 设计（自带脚本 + README 重生成 + 多平台引导）

- 日期：2026-06-12
- 状态：已批准（设计阶段）
- 背景：当前 `skills-push` 只按 skill 名把 `skills/<name>/` 目录复制到目标仓库，不保证可用性、不维护目标库 README、不带多平台安装能力。需要增强为「推送即可用、可分享」的完整部署器。
- 依赖：本设计**依赖已批准的「多 Agent Skill 安装」设计**（`scripts/install.py`）。先有 install.py，skills-push v2 负责把它部署到目标库。

## 1. 目标与非目标

### 目标

- **需求 1**：推送 skill 时确保其自带 `scripts/` 一并推送（现状已满足，本设计仅做文档化明确）。
- **需求 2**：推送后**重新分析目标库的 skills**，由 agent 重生成一份适用的 README（整份覆盖，保留 `<!-- CUSTOM NOTES -->` 块），而非简单追加。
- **需求 3**：推送时检测目标库是否支持多平台安装（有 `scripts/install.py`）；若无，自动**引导推送 install.py**，使该库被分享后他人可快速安装使用 skills。

### 非目标

- **不做**跨 skill 依赖解析/打包（已取消——用户决定只保证 skill 自带脚本，不解析对其他 skill 的依赖）。
- README **不用 Python 脚本生成**，由 LLM（执行 skills-push 的 agent）按本规范的 README 结构生成。
- 不自动同步目标库中已存在 install.py 的版本（除非用户显式要求）。

## 2. 前置与定位

- **依赖前置**：`scripts/install.py`（来自「多 Agent Skill 安装」设计）必须先在源仓库 `copilot-skills/scripts/` 就绪。
- skills-push 是**指令型 skill**（agent 按其 SKILL.md 执行步骤），故"增强"= 改写其 SKILL.md 流程，引入引导与 README 重生成两步；不强依赖额外脚本。
- 边界：skills-push v2 重生成**目标库** README；**源仓库**（copilot-skills）自身 README 的重写属「多 Agent Skill 安装」设计，不在本设计内。

## 3. 三项需求落点

| 需求 | 处理 |
|---|---|
| 1. 自带 scripts | 无新逻辑——skills-push 整目录复制已含 `scripts/`；在 SKILL.md 显式说明"每个 skill 的 scripts/ 随行"。 |
| 2. 重生成 README | 新增步骤：agent 扫描目标库 `skills/`，按本设计第 5 节结构重生成 README（整份覆盖，保留 CUSTOM NOTES）。 |
| 3. 多平台引导 | 新增步骤：目标库无 `scripts/install.py` 时，从源仓库复制 install.py 到 `<repo>/scripts/install.py`；随后 README 重生成自动包含其用法。 |

## 4. 增强后的 skills-push 流程

在现有 5 步基础上，于"复制 skill"之后插入两步：

```
① 解析输入（skills 列表、仓库 URL、分支、目标路径）
② 创建/恢复上下文（skills-context/）
③ 仓库管理（clone / pull）
④ 复制 skills（整目录，含 scripts/）          ← 需求 1：自带 scripts 随行（文档化）
   ④.a 多平台引导（需求 3）：
        若目标库 <repo>/scripts/install.py 不存在：
          复制 源仓库 scripts/install.py → <repo>/scripts/install.py
        （已存在则跳过，幂等）
   ④.b 重生成 README（需求 2）：
        agent 扫描 <repo>/skills/**/SKILL.md，
        按第 5 节结构生成新 README，
        保留既有 README 中的 <!-- CUSTOM NOTES --> 块，
        整份覆盖 <repo>/README.md
⑤ commit + push（提交范围现含 install.py 与 README）
⑥ 更新 context.md
```

注：④.a/④.b 写的是**目标库根目录**文件（`<repo>/scripts/`、`<repo>/README.md`），不在 skills 目标路径下——skills-push 需具备写仓库根文件的能力（现有流程只写 `<target-path>/<name>/`，需扩展）。

## 5. README 重生成规范（agent 执行）

- **触发**：每次推送后执行一次。
- **输入**：递归扫描目标库 `skills/**/SKILL.md`，提取每个 skill 的 `name`、`description`、触发词。
- **输出结构**（agent 按此生成，保持一致）：
  1. 项目简介（一句话：本库是 X 的 skills 集合，支持 Claude/Codex/Cursor/Qoder 安装）。
  2. **多平台安装**：`git clone <url>` → `python scripts/install.py --list` → `python scripts/install.py <skill>`（交互式选平台/级别）；附四平台目标目录与 Codex 重启/fallback 注记。引用本库内的 `scripts/install.py`。
  3. **Skill 清单表**：`name` / 一句话说明 / 触发词 / 状态。
  4. **凭据配置说明**：需要 setup.py 的 skill（如 jenkinser/langfuser/opser）列出配置命令。
  5. `<!-- CUSTOM NOTES -->` 块（若存在）原样回填于此。
- **CUSTOM NOTES 保留规则**：从既有 README 抽取 `<!-- CUSTOM NOTES -->` 与 `<!-- END CUSTOM NOTES -->` 之间的内容，原样保留到新 README 末尾；无此标记则不保留。其余内容**整份覆盖**。
- **生成方式**：LLM（agent）按本规范生成，**不引入 Python 生成脚本**。

## 6. 多平台引导（bootstrap）

- **检测信号**：目标库是否存在 `scripts/install.py`。
- **动作**：不存在 → 从源仓库 `copilot-skills/scripts/install.py` 复制到 `<repo>/scripts/install.py`。
- **效果**：首次对某库推送即自动补齐多平台能力；随后 ④.b 重生成的 README 会自动包含 install.py 用法，使该库可被 clone 后一条命令安装。
- **幂等**：目标库已有 install.py 则跳过，不覆盖（避免回退用户本地改动）。

## 7. 与分发仓库 maycur-skills-repository 的关系

- 本设计**替代**「多 Agent Skill 安装」设计第 9 节中的"手动 commit install.py + README 进 maycur 仓库根"——改由 skills-push 在首次推送时自动引导与重生成。
- 后续新增 skill：`skills-push new-skill` 推送 skill 目录 + 自动重生成 README（含新条目）；install.py 已就位不再重复推送。

## 8. 测试与验收

- 推送 `jenkinser`（独立 skill）到干净目标库：`scripts/jenkinser/` 随行；目标库无 install.py → 自动补上；README 重生成含 jenkinser 清单条目 + 四平台安装说明 + （若有）保留 CUSTOM NOTES。
- 推送 `bug-killer`（套件，无自有 scripts）：整套件目录（含 bug-analyzer/bug-fix/context-manager）随行；**不**解析其对外部 skill（langfuser/slser/opser）的依赖；README 含 bug-killer 条目。
- 目标库已有 install.py：推送时不覆盖。
- README 整份覆盖验证：旧 README 非 CUSTOM NOTES 内容被替换；CUSTOM NOTES 块内容原样保留。
- 写仓库根文件能力：`<repo>/scripts/install.py` 与 `<repo>/README.md` 正确落盘。

## 9. 实施顺序（供 writing-plans 展开）

1. **前置**：完成源仓库 `scripts/install.py`（属「多 Agent Skill 安装」设计）。
2. 改写 `skills/skills-push/SKILL.md`：
   - 需求 1 文档化（scripts/ 随行说明）。
   - 插入 ④.a 多平台引导（检测 + 复制 install.py + 写仓库根文件能力）。
   - 插入 ④.b README 重生成（第 5 节结构 + CUSTOM NOTES 保留规则）。
   - 更新 ⑤ commit 范围与输出说明。
3. 本地对 `maycur-skills-repository` 试推验证（引导 + README 重生成 + 自带脚本）。
