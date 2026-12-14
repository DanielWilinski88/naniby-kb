"""Smoke-test the qmd MCP server over stdio: list tools, run query + get, time them."""
import json, subprocess, sys, time

proc = subprocess.Popen(["qmd", "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
nid = 0
def rpc(method, params=None, notify=False):
    global nid
    msg = {"jsonrpc": "2.0", "method": method}
    if params is not None: msg["params"] = params
    if not notify:
        nid += 1; msg["id"] = nid
    proc.stdin.write(json.dumps(msg) + "\n"); proc.stdin.flush()
    if notify: return None
    while True:
        line = proc.stdout.readline()
        if not line: raise SystemExit("server closed")
        r = json.loads(line)
        if r.get("id") == nid: return r

init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "pilot", "version": "0"}})
print("server:", init["result"]["serverInfo"])
print("instructions:\n", init["result"].get("instructions", "")[:1500])
rpc("notifications/initialized", notify=True)
tools = rpc("tools/list")["result"]["tools"]
for t in tools:
    print("TOOL", t["name"], "-", t.get("description", "")[:160].replace("\n", " "))
q = sys.argv[1] if len(sys.argv) > 1 else "Jak długo rodzic może wznowić porzuconą historię?"
for label, args in [
    ("query no-rerank", {"searches": [{"type": "lex", "query": q}, {"type": "vec", "query": q}], "collections": ["kanon", "robocze"], "limit": 5, "rerank": False}),
    ("query warm", {"searches": [{"type": "lex", "query": q}, {"type": "vec", "query": q}], "collections": ["kanon", "robocze"], "limit": 5, "candidateLimit": 20}),
    ("query filter status=canonical", {"searches": [{"type": "vec", "query": q}], "rerank": False, "filter": {"field": "status", "operator": "eq", "value": "canonical"}, "limit": 3}),
]:
    t0 = time.time(); r = rpc("tools/call", {"name": "query", "arguments": args}); dt = time.time() - t0
    sc = r["result"].get("structuredContent") or {}
    res = sc.get("results", [])
    print(f"\n{label}: {dt:.2f}s")
    for x in res[:5]:
        print("  ", round(x.get("score", 0), 3), x.get("file"), "|", (x.get("metadata") or {}))
    if not res: print(json.dumps(r["result"])[:800])
t0 = time.time()
g = rpc("tools/call", {"name": "get", "arguments": {"file": "qmd://archiwum/ADR-0001-workspace-no-monorepo-tooling.md", "maxLines": 16}})
c = g["result"]["content"][0]
print(f"\nget superseded doc: {time.time()-t0:.2f}s\n", (c.get("text") or c.get("resource", {}).get("text", "") or json.dumps(c))[:900])
proc.terminate()
