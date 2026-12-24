"""Score the AI analyst on eval/test_questions.yaml.

    python eval/run_eval.py                  # calls the agent in-process
    python eval/run_eval.py https://<live>   # calls POST <live>/api/ask instead
A numeric answer passes if it is within 0.5% (ratios may be fraction or percent); a label must match exactly;
refusals / clarifications must come back as such (value null, no SQL run).
"""
import json, pathlib, sys
import duckdb, yaml
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
tests = yaml.safe_load((ROOT / "eval/test_questions.yaml").read_text())
if len(sys.argv) > 1:
    con = duckdb.connect(str(ROOT / "warehouse.duckdb"), read_only=True)
else:
    from app.agent import con as _agent_con   # share the agent's connection (same config)
    con = _agent_con()

def call(q):
    if len(sys.argv) > 1:
        import httpx
        return httpx.post(sys.argv[1].rstrip("/") + "/api/ask", json={"question": q}, timeout=60).json()
    from app.agent import ask
    return ask(q).api()

def match(got, truth):
    if isinstance(truth, str):
        return str(got).strip().lower() == truth.strip().lower()
    try:
        g = float(got)
    except (TypeError, ValueError):
        return False
    t = float(truth)
    for cand in (g, g / 100):
        if abs(cand - t) <= max(abs(t) * 0.005, 1e-9):
            return True
    return False

rows, passed = [], 0
for t in tests:
    r = call(t["question"])
    if "expect_kind" in t:
        ok = r["value"] is None and not r["sql"] and (
            ("can't" in r["answer"] or "read-only" in r["answer"]) if t["expect_kind"] == "refuse" else r["answer"].strip().endswith("?"))
        truth = t["expect_kind"]
    else:
        truth = con.execute(t["truth_sql"]).fetchone()[0]
        truth = truth.item() if hasattr(truth, "item") else truth
        ok = match(r["value"], truth)
    passed += ok
    rows.append({"id": t["id"], "question": t["question"], "expected": truth, "got_value": r["value"], "pass": bool(ok), "answer": r["answer"][:160]})
    print(f"{'PASS' if ok else 'FAIL'}  #{t['id']:>2} {t['question']}  expected={truth}  got={r['value']}")
print(f"\nAccuracy: {passed}/{len(tests)} = {passed / len(tests):.0%}")
out = ROOT / "eval/results.json"
out.write_text(json.dumps({"accuracy": passed / len(tests), "passed": passed, "total": len(tests), "results": rows}, indent=2, default=str))
