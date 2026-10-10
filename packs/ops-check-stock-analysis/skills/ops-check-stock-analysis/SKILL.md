---
name: ops-check-stock-analysis
description: 检测 stock-analysis 项目在 homedb 主机上的部署与服务状态，诊断并恢复故障（后端 502、服务未启动、端口不通等）。凡用户提到「检查部署」「部署情况」「线上服务」「服务挂了」「502」「后端不通」「homedb 状态」，或要求巡检 stock-analysis 服务健康，即使用户没点名技能名也应使用本技能。
---

# ops-check-stock-analysis：stock-analysis 部署状态检测

检测 stock-analysis 在 homedb 上的运行状态，定位故障并恢复。

## 部署架构（先读这个，不要假设）

homedb 上是**原生部署，没有 Docker**。仓库里的 `docker-compose.yml` 只是备用方案，
在 homedb 上执行 `docker` 会得到 command not found —— 不要往容器方向排查。

| 组件 | 形态 | 地址 | 关键路径 |
|------|------|------|---------|
| ClickHouse | 原生 systemd | 127.0.0.1:8123（HTTP）/ 9000（TCP） | 库 stock_analysis |
| 后端 | systemd 单元 `stock.service`（gunicorn + UvicornWorker，1 worker） | 0.0.0.0:8200 | 应用 `/var/www/stock-analysis`，venv 同目录 `.venv/`，日志 `logs/app.log` |
| 前端 | nginx 静态托管 | homedb:80 | 站点根 `/var/www/stock-analysis/web/dist`，挂在 `/web/` 路径 |
| nginx 反代 | `/` → `http://127.0.0.1:8200/` | homedb:80 | 配置 `/etc/nginx/sites-enabled/stock.conf` |

主机与访问方式：

- homedb = `192.168.1.103`（hosts 文件里映射为 `homedb.jeandom.com`；裸主机名 `homedb` ping 不通）
- SSH 凭证在环境变量：`SSH_HOMEDB_HOST` / `SSH_HOMEDB_PORT` / `SSH_HOMEDB_USERNAME`（值 `ubuntu`）/
  `SSH_HOMEDB_PASSWORD`。密码认证；`ubuntu` 的 sudo 密码与 SSH 密码相同，用 `sudo -S` 从 stdin 喂入。
- `sudo -n` 会失败（该用户 sudo 需要密码），不要依赖免密 sudo。
- 本机没有 sshpass/plink/paramiko，用 `uv run --with paramiko` 跑本技能自带的辅助脚本（见下）。
- 密码只能从环境变量读，任何输出、日志、命令回显中都不得出现明文密码。

## 检测流程

### 第 1 步：外部探针（不需要 SSH，先跑这个）

从本机直接探测，30 秒内即可判断大方向：

```bash
curl -s --noproxy '*' -o /dev/null -w "%{http_code}\n" --max-time 5 http://homedb.jeandom.com/web/          # 前端，期望 200
curl -s --noproxy '*' --max-time 5 http://homedb.jeandom.com/api/health                                      # 后端（经 nginx），期望 {"status":"ok"}
curl -s --noproxy '*' -o /dev/null -w "%{http_code}\n" --max-time 5 http://homedb.jeandom.com:8200/docs     # 后端直连，期望 200
curl -s --noproxy '*' --max-time 5 http://homedb.jeandom.com:8123/ping                                       # ClickHouse，期望 Ok.
```

结果解读：

- 全部正常 → 报告「部署正常」，结束。
- `/api/health` 502 或 `:8200` 连接失败，其余正常 → **后端 stock.service 没起来**（最常见故障，
  2026-10-02 曾因服务器重启 + 服务未设自启挂了 8 天），进入第 2 步。
- ClickHouse 不通 → 检查 homedb 上的 clickhouse-server systemd 服务。
- `/web/` 404/无响应而其他正常 → nginx 配置或 dist 目录问题。

注意探测路径的坑：`/api/docs` 是 404（后端 docs 挂在 `/docs` 不带 `/api` 前缀），别把 404 误判为故障。

注意本机代理的坑：本机 shell 可能设了代理变量（2026-10-09 发现 `ALL_PROXY=http://127.0.0.1:7897`），
代理转发不了内网地址时会对**所有**探针回 502，极易误判成服务全挂。所以探针一律带 `--noproxy '*'`；
若拿到 502，先看响应头——带 `Proxy-Connection` 且无 `Server` 头的是代理回的，不是 homedb 上的 nginx，
此时用 `--noproxy '*'` 复测后再下结论，主机本身可用 `ping 192.168.1.103` 佐证。

### 第 2 步：SSH 上去查后端

用本技能自带的辅助脚本执行远程命令（密码认证、自动处理 known_hosts，命令走默认 shell zsh）：

```bash
cd .tmp && uv run --with paramiko python ../.agents/skills/ops-check-stock-analysis/scripts/homedb_ssh.py "systemctl is-active stock; systemctl is-enabled stock"
```

依次确认：

1. `systemctl is-active stock; systemctl is-enabled stock` —— inactive 是故障直接原因；
   **disabled 是隐患**（重启后不会自启，必须 enable）。
2. `ss -tln | grep 8200` —— 确认端口确实没人监听。
3. `tail -50 /var/www/stock-analysis/logs/app.log` —— 看最后一次运行的日志，判断是异常退出还是被重启截断
   （日志停在定时任务正常结束、之后戛然而止 ≈ 主机重启或进程被杀，不是代码问题）。
4. `uptime -s` —— 对照日志停止时间，确认是否发生过重启。
5. 代码版本核对：`cd /var/www/stock-analysis && git log --oneline -1`，与本地仓库 HEAD 比对，确认没有部署漂移。

辅助脚本还支持长输出场景，直接传任意 shell 命令即可；远程非交互 shell 的 PATH 不含
`/var/www/stock-analysis/.venv/bin`，调用应用内命令时写绝对路径。

### 第 3 步：恢复

后端没起、且没有证据表明代码或配置坏了时（绝大多数情况）：

```bash
# 一次性补自启 + 重启；sudo 密码与 SSH 密码相同，从环境变量喂给 sudo -S
uv run --with paramiko python <skill目录>/scripts/homedb_fix.py
```

`homedb_fix.py` 等价于 `sudo systemctl enable stock && sudo systemctl restart stock`，输出状态摘要。
若要执行其他需要 sudo 的命令，参考该脚本里 `sudo -S -p ""` 从 stdin 喂密码的写法，不要把密码放进命令行参数。

### 第 4 步：复测

重跑第 1 步的四个探针，全部通过才算修复完成。报告时给出：故障原因、执行过的变更（enable/restart）、
每个探针的最终结果。

## 输出格式

给用户的结论按这个结构写：状态一览表（组件 × 探测结果 × 正常/异常）→ 根因 → 已执行的变更 → 复测结果。
有异常但无法在远端修复的（如需要密码交互、需要改代码），明确说卡在哪、需要用户做什么。
