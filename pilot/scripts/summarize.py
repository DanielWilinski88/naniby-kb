"""Summarise eval results: strict (expected only) and lenient (expected + also_ok, verified by hand)."""
import json, sys
res = json.load(open(sys.argv[1])); Q = {q["id"]: q for q in json.load(open(sys.argv[2]))}
def rank(docs, keys):
    for i, d in enumerate(docs):
        if any(d.startswith(k) for k in keys): return i + 1
    return None
print("| mode | hit@1 strict | hit@5 strict | hit@1 | hit@5 | hit@5 PL | hit@5 EN | MRR | p50 ms | p95 ms | stale in top-5 |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for m, s in res.items():
    rows = s["rows"]; n = len(rows)
    lr = [rank(r["top5"] + [], Q[r["id"]]["expected"] + Q[r["id"]].get("also_ok", [])) for r in rows]
    h = lambda k, ranks, idx=None: sum(1 for i, x in enumerate(ranks) if x and x <= k and (idx is None or rows[i]["lang"] == idx)) / (n if idx is None else sum(r["lang"] == idx for r in rows))
    sr = [r["rank"] for r in rows]
    mrr = sum(1 / x for x in lr if x) / n
    pc = lambda v: f"{v*100:.0f}%"
    print(f"| {m} | {pc(h(1,sr))} | {pc(h(5,sr))} | {pc(h(1,lr))} | {pc(h(5,lr))} | {pc(h(5,lr,'pl'))} | {pc(h(5,lr,'en'))} | {mrr:.2f} | {s['p50_ms']} | {s['p95_ms']} | {', '.join(s['stale_in_top5']) or '0'} |")
