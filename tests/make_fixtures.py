"""Regenerates tests/fixtures/runner.json and history_v1.jsonl (synthetic data, no real values)."""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "fixtures"


def scenario(sid, name, cat, outcome, ls, ns, ll=100, nl=120, sym=False, diffs=None):
    return {"id": sid, "name": name, "category": cat, "outcome": outcome, "legacy_status": ls, "new_status": ns,
            "legacy_latency_ms": ll, "new_latency_ms": nl, "determinism": "", "symmetric_error": sym,
            "diffs": diffs or [], "accepted": []}


def main():
    sc = [scenario(f"calc-{n}", f"Cálculo de parcela {n}", "calc", "match", 200, 200) for n in range(5)]
    sc += [scenario("neg-0", "Pedido sem valor", "negative", "match", 400, 400, sym=True),
           scenario("neg-1", "Pedido com data passada", "negative", "match", 400, 400, sym=True),
           scenario("calc-div-0", "Cálculo com juros mensais", "calc", "divergence", 200, 200,
                    diffs=[{"path": "$.installments[0].amount", "reason": "value", "expected": "1.00", "actual": "1.0"}]),
           scenario("calc-div-1", "Cálculo com tarifa", "calc", "divergence", 200, 500, ll=200, nl=2500),
           scenario("read-err-0", "Consulta de proposta", "read", "error", 0, 0)]
    rep = {"generated_at": "2026-12-03T17:30:00Z", "legacy_url": "https://legacy.example.com",
           "new_url": "https://new.example.com", "three_way": False, "header_allowlist": ["Content-Type"],
           "legacy_auth_scheme": "bearer", "new_auth_scheme": "bearer", "allow_unsanctioned_taxpayer": False,
           "totals": {"executed": 10, "match": 7, "divergence": 2, "error": 1, "non_deterministic": 0,
                      "determinism_unverified": 10, "accepted_diffs": 0, "match_symmetric_error": 2,
                      "parity_score": 70.0, "parity_score_success_only": 50.0},
           "scenarios": sc}
    (OUT / "runner.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    row = {"generated_at": "2026-11-27T06:00:00Z", "date": "27/11", "executed": 8, "match": 5, "divergence": 3,
           "error": 0, "match_symmetric_error": 1, "scope": "full", "source": "oracle-capture"}
    (OUT / "history_v1.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
