# -*- coding: utf-8 -*-
"""Teambition MCP JSON-RPC helper. Usage:
  python tb_call.py tools/list
  python tb_call.py call <ToolName> '<json-args>'
"""
import json, sys, urllib.request

MCP_URL = json.load(open(r'E:\bug-fix\mcp.json', encoding='utf-8'))['mcpServers']['teambition-mcp']['url']

def rpc(method, params=None):
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode('utf-8')
    req = urllib.request.Request(MCP_URL, data=payload, headers={
        'Content-Type': 'application/json',
        'Accept': 'application/json, text/event-stream',
    })
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = resp.read().decode('utf-8')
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

if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'tools/list':
        out = rpc('tools/list')
        for t in out.get('result', {}).get('tools', []):
            print(t['name'])
    elif mode == 'schema':
        name = sys.argv[2]
        out = rpc('tools/list')
        for t in out.get('result', {}).get('tools', []):
            if t['name'] == name:
                print(json.dumps(t, ensure_ascii=False, indent=1))
    elif mode == 'call':
        name, args = sys.argv[2], json.loads(sys.argv[3])
        resp = rpc('tools/call', {'name': name, 'arguments': args})
        print(json.dumps(extract(resp), ensure_ascii=False, indent=1))
