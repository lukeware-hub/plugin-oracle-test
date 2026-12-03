import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import timedelta
from pathlib import Path
from unittest import mock

from _helpers import FIXTURES, SCRIPTS

import _common
import report_whatsapp as rw


def run(*extra, history=None):
    """Runs main() and returns (code, stdout, stderr, history path)."""
    tmp = Path(tempfile.mkdtemp())
    hist = history or tmp / "historico.jsonl"
    argv = ["--json", str(FIXTURES / "runner.json"), "--history", str(hist), "--title", "meu-servico",
            "--timezone", "America/Sao_Paulo", "--utc-offset", "-03:00", *extra]
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = rw.main(argv)
    return code, out.getvalue(), err.getvalue(), hist


class FormatTest(unittest.TestCase):
    def test_pct_never_rounds_up_to_100(self):
        self.assertEqual(rw.fmt_pct(99.96), "99,9%")
        self.assertEqual(rw.fmt_pct(100.0), "100%")
        self.assertEqual(rw.fmt_pct(96.4), "96%")
        self.assertEqual(rw.fmt_pct(0.4), "0,4%")
        self.assertEqual(rw.fmt_pct(0.0), "0%")

    def test_negative_offset_value_kept(self):
        self.assertEqual(rw.join_offset(["--utc-offset", "-03:00", "--scope", "full"]),
                         ["--utc-offset=-03:00", "--scope", "full"])

    def test_default_next(self):
        self.assertIn("os 2 casos diferentes", rw.default_next({"divergence": 2, "error": 0}))
        self.assertIn("o teste que não rodou", rw.default_next({"divergence": 0, "error": 1}))
        self.assertIn("confirmação", rw.default_next({"divergence": 0, "error": 0}))


class ReportTest(unittest.TestCase):
    def test_full_report_plain_and_short(self):
        code, out, err, _ = run("--scope", "full")
        self.assertEqual(code, 0, err)
        self.assertIn("🧪 *Teste de comparação · meu-servico*", out)
        self.assertRegex(out, r"_03/12/2026, 14:30( \(UTC-03:00\))?_")  # 17:30Z in São Paulo; label without tzdata
        self.assertIn("✅ 7 de 10 testes com resposta igual (70%)", out)
        self.assertIn("• 5 com os valores calculados idênticos", out)
        self.assertIn("• 2 com o mesmo erro nos dois", out)
        self.assertIn("⚠️ 2 com resposta diferente", out)
        self.assertIn("❌ 1 não rodou", out)
        self.assertIn("🐢", out)
        self.assertIn("1. Cálculo com juros mensais · resposta diferente · em análise", out)
        self.assertIn("3. Consulta de proposta · não rodou · em análise", out)
        self.assertIn("*Próximo passo:* corrigir os 2 casos diferentes, resolver o teste que não rodou", out)
        self.assertLessEqual(sum(1 for line in out.splitlines() if line.strip()), rw.MAX_LINES)
        self.assertEqual(rw.check_plain(out), [])
        self.assertNotIn("calc-div-0", out)  # ids never reach the reader

    def test_comparison_with_v1_history_line(self):
        tmp = Path(tempfile.mkdtemp()) / "historico.jsonl"
        shutil.copy(FIXTURES / "history_v1.jsonl", tmp)
        code, out, err, _ = run("--scope", "full", history=tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("*Comparado com a última vez (27/11)*", out)
        self.assertIn("📈 Melhorou: 70% hoje, 63% antes · 2 testes novos", out)

    def test_history_appended_once(self):
        code, _, err, hist = run("--scope", "full")
        self.assertEqual(code, 0, err)
        run("--scope", "full", history=hist)
        rows = [json.loads(x) for x in hist.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["scope"], "full")
        self.assertEqual(rows[0]["date"], "03/12")
        self.assertEqual(set(rows[0]), {"generated_at", "date", "executed", "match", "divergence", "error",
                                        "match_symmetric_error", "scope", "source"})

    def test_no_save_leaves_history_untouched(self):
        _, _, _, hist = run("--scope", "full", "--no-save")
        self.assertFalse(hist.exists())

    def test_partial_run_says_so_and_skips_comparison(self):
        tmp = Path(tempfile.mkdtemp()) / "historico.jsonl"
        shutil.copy(FIXTURES / "history_v1.jsonl", tmp)
        code, out, err, _ = run("--scope", "partial", "--label", "calc=cálculo de valores",
                                "--label", "negative=pedidos inválidos", "--label", "read=consultas", history=tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("_Rodada parcial: só cálculo de valores, pedidos inválidos, consultas (10 testes)_", out)
        self.assertNotIn("Comparado com a última vez", out)

    def test_auto_scope_marks_small_run_partial(self):
        tmp = Path(tempfile.mkdtemp()) / "historico.jsonl"
        tmp.write_text(json.dumps({"generated_at": "2026-11-27T06:00:00Z", "executed": 100, "match": 90,
                                   "divergence": 10, "error": 0, "match_symmetric_error": 0, "scope": "full"}) + "\n",
                       encoding="utf-8")
        code, out, _, _ = run(history=tmp)
        self.assertEqual(code, 0)
        self.assertIn("Rodada parcial", out)

    def test_notes_replace_default_text(self):
        notes = Path(tempfile.mkdtemp()) / "notes.json"
        notes.write_text(json.dumps({"calc-div-0": "Simulação: parcela com casas decimais diferentes · correção em andamento"}),
                         encoding="utf-8")
        code, out, err, _ = run("--scope", "full", "--notes", str(notes))
        self.assertEqual(code, 0, err)
        self.assertIn("1. Simulação: parcela com casas decimais diferentes · correção em andamento", out)

    def test_technical_note_is_refused(self):
        notes = Path(tempfile.mkdtemp()) / "notes.json"
        notes.write_text(json.dumps({"calc-div-0": "MATCH quebrado, 200 x 500, ver ADR-0012 e --three-way"}),
                         encoding="utf-8")
        code, out, err, _ = run("--scope", "full", "--notes", str(notes))
        self.assertEqual(code, 3)
        self.assertEqual(out, "")
        for term in ("MATCH", "ADR", "status HTTP", "nome de flag", "three-way"):
            self.assertIn(term, err)

    def test_out_file_written_utf8(self):
        out_file = Path(tempfile.mkdtemp()) / "state" / "ultimo-report.txt"
        code, out, _, _ = run("--scope", "full", "--out", str(out_file))
        self.assertEqual(code, 0)
        self.assertEqual(out_file.read_text(encoding="utf-8"), out)

    def test_import_old_history(self):
        target = Path(tempfile.mkdtemp()) / "docs" / "historico.jsonl"
        code, out, _, _ = run("--scope", "full", "--import-history", str(FIXTURES / "history_v1.jsonl"),
                              history=target)
        self.assertEqual(code, 0)
        self.assertEqual(len(target.read_text(encoding="utf-8").splitlines()), 2)
        self.assertIn("Comparado com a última vez (27/11)", out)

    def test_missing_field_named(self):
        bad = Path(tempfile.mkdtemp()) / "bad.json"
        data = json.loads((FIXTURES / "runner.json").read_text(encoding="utf-8"))
        del data["totals"]["match_symmetric_error"]
        bad.write_text(json.dumps(data), encoding="utf-8")
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            code = rw.main(["--json", str(bad), "--history", str(bad.with_suffix(".jsonl")), "--title", "x"])
        self.assertEqual(code, 2)
        self.assertIn("totals.match_symmetric_error", err.getvalue())

    def test_missing_json_is_clear(self):
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            code = rw.main(["--json", "nao-existe.json", "--history", "h.jsonl", "--title", "x"])
        self.assertEqual(code, 2)
        self.assertIn("resultado da rodada não encontrado", err.getvalue())

    def test_all_equal(self):
        data = json.loads((FIXTURES / "runner.json").read_text(encoding="utf-8"))
        for s in data["scenarios"]:
            s["outcome"] = "match"
            s["new_latency_ms"] = s["legacy_latency_ms"]
        data["totals"].update(match=10, divergence=0, error=0)
        path = Path(tempfile.mkdtemp()) / "ok.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = rw.main(["--json", str(path), "--history", str(path.with_suffix(".jsonl")), "--title", "x",
                            "--scope", "full", "--utc-offset", "-03:00"])
        self.assertEqual(code, 0)
        self.assertIn("Nenhuma resposta diferente", out.getvalue())
        self.assertNotIn("O que ainda está diferente", out.getvalue())


class EndpointFallbackTest(unittest.TestCase):
    SCEN = str(FIXTURES / "scenarios_endpoints.yml")

    def test_keeps_only_those_endpoints_and_recounts(self):
        code, out, err, hist = run("--endpoint", "POST /api/products/{id}/quote", "--scenarios", self.SCEN)
        self.assertEqual(code, 0, err)
        self.assertIn("_Rodada parcial: só POST /api/products/{id}/quote (4 testes)_", out)
        self.assertIn("✅ 3 de 4 testes com resposta igual (75%)", out)
        self.assertIn("⚠️ 1 com resposta diferente", out)
        self.assertNotIn("não rodou", out)
        row = json.loads(hist.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual((row["scope"], row["executed"], row["match"]), ("partial", 4, 3))

    def test_new_path_and_list(self):
        code, out, err, _ = run("--endpoint", "post /v1/api/products/{id}/quote", "--endpoint", "GET /api/orders/{id}",
                                "--scenarios", self.SCEN, "--filter-label", "simulação e consulta")
        self.assertEqual(code, 0, err)
        self.assertIn("só simulação e consulta (3 testes)", out)
        self.assertIn("❌ 1 não rodou", out)

    def test_symmetric_error_recounted(self):
        code, out, err, _ = run("--endpoint", "POST /api/quotes", "--scenarios", self.SCEN)
        self.assertEqual(code, 0, err)
        self.assertIn("✅ 3 de 4 testes com resposta igual", out)
        self.assertIn("• 1 com o mesmo erro nos dois", out)

    def test_needs_scenarios_and_a_match(self):
        code, _, err, _ = run("--endpoint", "POST /api/quotes")
        self.assertEqual(code, 2)
        self.assertIn("--scenarios", err)
        code, _, err, _ = run("--endpoint", "DELETE /api/quotes", "--scenarios", self.SCEN)
        self.assertEqual(code, 2)
        self.assertIn("nenhum teste", err)


class TimezoneTest(unittest.TestCase):
    def test_offset_fallback_without_tzdata(self):
        with mock.patch("zoneinfo.ZoneInfo", side_effect=_zone_missing):
            tz, label, warn = _common.resolve_tz("America/Sao_Paulo", "-03:00")
        self.assertEqual(tz.utcoffset(None), timedelta(hours=-3))
        self.assertEqual(label, "UTC-03:00")
        self.assertIn("indisponível", warn)

    def test_utc_without_offset(self):
        with mock.patch("zoneinfo.ZoneInfo", side_effect=_zone_missing):
            tz, label, warn = _common.resolve_tz("America/Sao_Paulo", None)
        self.assertEqual(label, "UTC")
        self.assertIn("UTC", warn)

    def test_bad_offset(self):
        with mock.patch("zoneinfo.ZoneInfo", side_effect=_zone_missing):
            with self.assertRaises(_common.InputError):
                _common.resolve_tz("X/Y", "3h")


def _zone_missing(name):
    from zoneinfo import ZoneInfoNotFoundError
    raise ZoneInfoNotFoundError(name)


class SubprocessTest(unittest.TestCase):
    """The original plugin crashed here: emoji output into a pipe on Windows (cp1252), isolated mode."""

    def test_isolated_pipe_prints_emoji(self):
        hist = Path(tempfile.mkdtemp()) / "h.jsonl"
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        proc = subprocess.run([sys.executable, "-I", str(SCRIPTS / "report_whatsapp.py"), "--json",
                               str(FIXTURES / "runner.json"), "--history", str(hist), "--title", "x",
                               "--timezone", "America/Sao_Paulo", "--utc-offset", "-03:00", "--scope", "full"],
                              capture_output=True, env=env, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        self.assertIn("🧪", proc.stdout.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
