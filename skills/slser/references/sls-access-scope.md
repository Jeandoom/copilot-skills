# SLS 访问范围与查询口径（凭据实测沉淀）

> 目标：避免"盲猜项目 → 401/404 浪费调用"的循环。范围变化时更新本文件并注明验证日期。

## 当前凭据可访问范围（2026-08-27 实测）

- `aliyun sls list-project` 可列全量项目（约 50 个）——**列表可见 ≠ 可查询**。
- 实际可 ListLogStores / 查询的：**仅 `maycur-ai` 项目**（logstore：`ai-prod` / `ai-sit` / `ai-uat`）。
- 其余常见项目均 401：`maycur-uat-log-collection`、`ng-uat`、`ng-uat2`、`report-uat`、
  `iecm-uat`、`xm-uat`、`datahub-uat`、`aruat-log` 等。
- **目标服务的日志不在 maycur-ai 时**：直接向用户要 SLS project 名，或申请权限，不要盲试。

## AI 链路已知映射

| 链路 | project / logstore | 说明 |
|------|--------------------|------|
| PROD AI 审核链（aix-python + ai-dispatcher） | `maycur-ai/ai-prod` | 独立版租户同样全量在册（2026-10-16 验证） |
| ai-audit TS 链 | —— | **无日志**（maycur-ai 各 logstore 均无），不要为 TS 链查 SLS |

## 查询口径（2026-08-27 沉淀，已固化进 sls_query.py）

- tag 列 `__tag__:__path__` **未建索引**：不能 `key:value` 搜索、不能做 SQL 聚合列。
  甄别日志来源文件时只能取回原文后按字段过滤。
- 服务切分：`className:` 前缀通配（java `com.maycur.*`、aix-py python `app.*`）。
- 巡检主口径：`logLevel: ERROR`（健康基线≈0）——全库关键字扫描噪音极大
  （Exception/Error 48h 约 710 万条；2026-10-23 实测 ai-prod 同窗 4h：全文关键字
  14,302 条 vs logLevel:ERROR 72 条，噪音比约 200:1）。
- `sls_query.py errors --level` 即固化了上述口径；全文模式仅用于全量摸底。

## 配套（gitlaber 凭据同源受限）

jihulab token 仅 read_api/push（403 "not allowed to upload code"；MR API 403
insufficient_scope）：写操作走用户 SSH key（仓库 remote 切
`git@jihulab.com:maycur/maycur-llm/<repo>.git` 后 push）；MR 创建需用户网页点快捷链接
或提供 api scope token。
