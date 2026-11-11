---
name: maycur-ai-bug-clue-analyzer
description: 缺陷线索分析（AI 平台）。从 TB（调 tb skill）或用户对话提取缺陷线索，校验必填信息，计算时间窗，产出 clue/clue.md（+ {tb_id}.md）。由 bug-killer 编排器作为链路起点调度。触发词：缺陷线索、bug 线索、信息收集。
---

# maycur-ai-bug-clue-analyzer — 缺陷线索分析

链路起点：从用户输入或 TB 提取缺陷线索，产出 `clue/clue.md` 指引下游 log-analyzer 查日志。**不支持独立使用**，只在 bug-killer 编排下跑。

## 收集优先级

1. 对话或 TB 中出现 **traceId** → 立即结束收集，直接进日志分析
2. 有 TB → 重点提取异常代码/异常提示（便于日志查询）→ 其次 entCode/单据号/环境
3. 都没有 → 向用户索取

> ⚠️ **工单历史记录必读**（无论哪条优先级命中）：TB 评论/动态里常已有历史排查结论、ID 映射关系（对外编号↔系统内部标识）、配置参数（超时/白名单/开关）、关联单号/任务号。漏读会走错链路重推根因（FB-144285 实证）。

## 必填校验（collect_clue.py 执行）

- 有 traceId → 通过
- 否则必须：entCode + 环境 +（单据号 OR 异常信息）齐全

## Claude vs 脚本分工

- **Claude**：调 tb skill `QueryTaskV3`（详情）+ `ListTaskActivitiesV3`（动态/评论，必做；失败软降级不阻断）+ `RenderTaskRtfV3`（note 富文本/截图，报错类工单必做）+ 语义提取字段与历史线索
- **collect_clue.py**：必填校验 + 时间窗 + 生成 clue.md / {tb_id}.md / tb_activities.json

## 执行流程

1. 接收 bug-killer 编排器传入 `{bug_dir, 用户原始输入}`
2. 判断来源：
   - 输入含 tb id → **TB 方式**：调 tb skill 三件套——`QueryTaskV3` 拿详情（存入 tb_raw）、`ListTaskActivitiesV3` 拉全部动态/评论（原文存 `clue/tb_activities.json`）、报错类工单 `RenderTaskRtfV3` 还原 note 截图
   - 否则 → **对话方式**：AskUserQuestion 收集（traceId？entCode？单据号？环境？异常代码/提示？）
3. 语义提取字段：entCode / 单据号 / 环境 / 异常代码 / 异常提示 / traceId / 发生时间（TB 自定义字段优先，回退创建时间）
4. **从评论按通用类别提取历史线索**（`history_clues`）：①历史排查结论 ②ID 映射关系（对外编号↔内部标识）③配置参数（超时/阈值/白名单/开关）④关联单号/任务号——只写摘要有据可查的条目，禁止臆造
5. 若已获 traceId → 跳过进一步收集
6. 组装 payload JSON：

```json
{
  "bug_id": "...", "source": "tb|dialogue", "tb_id": "...",
  "summary": "一句话现象",
  "tb_raw": { "...QueryTaskV3 返回..." },
  "fields": {"entCode":"...","单据号":"...","环境":"prod|sit|uat",
             "异常代码":"...","异常提示":"...","traceId":"...",
             "发生时间":"ISO本地时间","env_source":"用户明确|TB字段|堆栈推断"},
  "history_clues": ["历史排查结论: ...", "ID映射: ...", "配置参数: ...", "关联标识: ..."],
  "output_dir": "<bug_dir>/clue"
}
```

7. 调脚本：

```bash
python <skill-dir>/scripts/collect_clue.py --input <payload.json> \
  --activities-file <tb_activities 原始 JSON 路径>
```

8. 脚本退出码 1（校验失败）→ 读 stderr 缺失字段 → AskUserQuestion 补 → 重调脚本
9. 退出码 0 → `clue/clue.md`（+ `clue/{tb_id}.md` + `clue/tb_activities.json`）已生成，结束

## 时间窗（脚本计算）

- 有 TB：`from = 发生时间 - 1天`，`to = 发生时间`
- 无 TB：`from = now - 48h`，`to = now`

## 产出

- `clue/clue.md`（必有）：线索摘要 + 关键字段 + 时间窗 + 日志查询建议 + 工单历史线索节
- `clue/{tb_id}.md`（TB 方式）：TB 完整信息文档
- `clue/tb_activities.json`（TB 方式，--activities-file 提供时）：动态/评论原文

## 边界

- 不查日志（log-analyzer）、不调 opser（code-manager）、不做代码分析（code-analyzer）
- 单一路径：查日志（sls + langfuse）
- 不独立使用

## 依赖

- tb skill（TB 方式）：`QueryTaskV3` + `ListTaskActivitiesV3` + `RenderTaskRtfV3`
- collect_clue.py（自带脚本）
