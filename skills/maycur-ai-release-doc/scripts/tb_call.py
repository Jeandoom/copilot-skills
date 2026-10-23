# -*- coding: utf-8 -*-
"""Teambition MCP JSON-RPC helper. Usage:
  python tb_call.py tools/list
  python tb_call.py call <ToolName> '<json-args>'

userToken 来源（2026-10-23 收编，明文已移出）：
  1. 环境变量 TB_MCP_USER_TOKEN（推荐：eval "$(python ~/.claude/scripts/credentials_cli.py env tb)"）
  2. ~/.teambition-token 文件（tb skill 的标准 token 存放处）回退
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

MCP_BASE_URL = "https://open.teambition.com/api/mcp"


def _load_user_token() -> str:
    token = os.environ.get("TB_MCP_USER_TOKEN", "").strip()
    if token:
        return token
    token_file = os.path.expanduser("~/.teambition-token")
    if os.path.isfile(token_file):
        token = open(token_file, encoding="utf-8").read().strip()
        if token:
            return token
    raise SystemExit(
        "[tb_call] 缺少 userToken：eval \"$(python ~/.claude/scripts/credentials_cli.py env tb)\" "
        f"或写入 {token_file}")


def rpc(method, params=None):
    url = f"{MCP_BASE_URL}?userToken={urllib.parse.quote(_load_user_token())}"
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode('utf-8')
    req = urllib.request.Request(url, data=payload, headers={
        'Content-Type': 'application/json',
        'Accept': 'application/json, text/event-stream',
    })
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read().decode('utf-8')
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode('utf-8', 'replace')[:300]
        except Exception:
            pass
        raise SystemExit(f"[tb_call] HTTP {e.code} {body or e.reason}（多为 token 失效，重新获取 userToken）") from None
    except urllib.error.URLError as e:
        raise SystemExit(f"[tb_call] 网络错误: {e.reason}") from None
    # response may be SSE (lines of "data: {...}") or plain JSON
    if raw.lstrip().startswith('{'):
        return json.loads(raw)
    result = None
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith('data:'):
            try:
                result = json.loads(line[5:].strip())
            except Exception:
                pass
    return result

def extract(resp):
    """Unwrap MCP tool result content to text."""
    r = resp.get('result', resp)
    content = r.get('content')
    if content:
        texts = [c.get('text', '') for c in content if c.get('type') == 'text']
        txt = '\n'.join(texts)
        try:
            return json.loads(txt)
        except Exception:
            return txt
    return r

def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, OSError):
        pass
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    mode = sys.argv[1]
    if mode == 'tools/list':
        out = rpc('tools/list')
        for t in out.get('result', {}).get('tools', []):
            print(t['name'])
    elif mode == 'schema':
        if len(sys.argv) < 3:
            raise SystemExit("用法: tb_call.py schema <ToolName>")
        name = sys.argv[2]
        out = rpc('tools/list')
        for t in out.get('result', {}).get('tools', []):
            if t['name'] == name:
                print(json.dumps(t, ensure_ascii=False, indent=1))
    elif mode == 'call':
        if len(sys.argv) < 4:
            raise SystemExit("用法: tb_call.py call <ToolName> '<json-args>'")
        name, args = sys.argv[2], json.loads(sys.argv[3])
        resp = rpc('tools/call', {'name': name, 'arguments': args})
        print(json.dumps(extract(resp), ensure_ascii=False, indent=1))
    else:
        raise SystemExit(f"未知模式: {mode}（tools/list / schema / call）")
    return 0


if __name__ == '__main__':
    sys.exit(main())
