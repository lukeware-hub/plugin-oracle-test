import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from _helpers import FIXTURES

import detect_harness as dh


def fake_project(makefile: str, with_runner: bool = True) -> Path:
    root = Path(tempfile.mkdtemp())
    if with_runner:
        runner = root / "cmd" / "oracle-capture"
        runner.mkdir(parents=True)
        (runner / "main.go").write_text('fs.StringVar(&opts.Filter, "filter", "", "x")\n'
                                        'fs.BoolVar(&opts.Attest, "attest-x", false, "x")\n', encoding="utf-8")
    (root / "tests" / "oracle").mkdir(parents=True)
    shutil.copy(FIXTURES / "scenarios.yml", root / "tests" / "oracle" / "scenarios.yml")
    shutil.copy(FIXTURES / makefile, root / "Makefile")
    return root


def detect(root: Path, help_name: str | None, *extra) -> tuple[int, dict]:
    argv = ["--root", str(root), *extra]
    if help_name:
        argv += ["--help-file", str(FIXTURES / help_name)]
    out = io.StringIO()
    with redirect_stdout(out):
        code = dh.main(argv)
    return code, json.loads(out.getvalue())


class ParseTest(unittest.TestCase):
    def test_help_flavors(self):
        a = dh.parse_help((FIXTURES / "help_attest_mock.txt").read_text(encoding="utf-8"))
        b = dh.parse_help((FIXTURES / "help_attest_isolated.txt").read_text(encoding="utf-8"))
        self.assertIn("attest-scr-mock", a)
        self.assertNotIn("var", a)
        self.assertIn("attest-legacy-isolated", b)
        self.assertIn("var", b)

    def test_source_scan_any_receiver_name(self):
        self.assertEqual(dh.parse_source('fs.StringVar(&cfg.X, "legacy-url", "", "")\nflag.BoolVar(&b, "dry", false, "")'),
                         ["dry", "legacy-url"])

    def test_categories_quoted_and_bare(self):
        self.assertEqual(dh.categories((FIXTURES / "scenarios.yml").read_text(encoding="utf-8")),
                         {"calc": 2, "negative": 1})

    def test_make_block_only_target(self):
        block = dh.make_block((FIXTURES / "Makefile.nocontract").read_text(encoding="utf-8"), "oracle-diff")
        self.assertIn("--summary-file", block)
        self.assertNotIn("ORACLE_JSON_FILE", block)


class EndpointTest(unittest.TestCase):
    def test_path_shape(self):
        self.assertEqual(dh.norm_path("/v1/a/{{product_id}}/b?x=1"), "/v1/a/{id}/b")
        self.assertEqual(dh.norm_path("/a/00f32775-40ab-490f-90c9-bd4cf771b05b/b"), "/a/{id}/b")
        self.assertEqual(dh.norm_path("/a/123/nao-e-uuid"), "/a/{id}/nao-e-uuid")

    def test_endpoints_grouped_biggest_first(self):
        text = (FIXTURES / "scenarios_endpoints.yml").read_text(encoding="utf-8")
        got = [(e["count"], e["filter_term"], e["new_path"]) for e in dh.endpoints(text)]
        self.assertEqual(got, [
            (4, "POST /api/products/{id}/quote", "/v1/api/products/{id}/quote"),
            (4, "POST /api/quotes", None),
            (1, "GET /api/orders/{id}", "/v1/api/orders/{id}"),
            (1, "GET /api/quotes", None)])

    def test_filter_support_read_from_help(self):
        self.assertTrue(dh.FILTER_ENDPOINTS.search('-filter string  um endpoint "MÉTODO /caminho" com {id}'))
        self.assertTrue(dh.FILTER_ENDPOINTS.search('-filter string  an endpoint "METHOD /path"'))
        _, s = detect(fake_project("Makefile.contract"), "help_attest_isolated.txt")
        self.assertFalse(s["filter_supports_endpoints"])


class DetectTest(unittest.TestCase):
    def test_project_with_contract(self):
        code, s = detect(fake_project("Makefile.contract"), "help_attest_isolated.txt")
        self.assertEqual(code, 0, s["problems"])
        self.assertEqual(s["attest_flag"], "--attest-legacy-isolated")
        self.assertTrue(s["make_contract"])
        self.assertTrue(s["has_var"])
        self.assertEqual(s["categories"], {"calc": 2, "negative": 1})
        self.assertEqual(s["scenario_count"], 3)
        self.assertEqual(s["flags_source"], "go run -h")

    def test_other_flavor_without_contract(self):
        code, s = detect(fake_project("Makefile.nocontract"), "help_attest_mock.txt")
        self.assertEqual(code, 0, s["problems"])
        self.assertEqual(s["attest_flag"], "--attest-scr-mock")
        self.assertFalse(s["make_contract"])
        self.assertEqual(s["make_contract_missing"], ["ORACLE_JSON_FILE", "ORACLE_ARGS"])

    def test_old_runner_fails_contract(self):
        code, s = detect(fake_project("Makefile.contract"), "help_old_runner.txt")
        self.assertEqual(code, 1)
        self.assertTrue(any("--json-file" in p for p in s["problems"]))

    def test_missing_runner(self):
        code, s = detect(fake_project("Makefile.contract", with_runner=False), None)
        self.assertEqual(code, 1)
        self.assertTrue(any("runner não encontrado" in p for p in s["problems"]))

    def test_ci_workflow_detected(self):
        root = fake_project("Makefile.contract")
        (root / ".github" / "workflows").mkdir(parents=True)
        shutil.copy(FIXTURES / "workflow_parity.yml", root / ".github" / "workflows" / "parity.yml")
        (root / ".github" / "workflows" / "other.yml").write_text("name: build\non: push\n", encoding="utf-8")
        _, s = detect(root, "help_attest_isolated.txt")
        self.assertEqual(s["ci_workflows"], [{
            "file": "parity.yml", "name": "Oracle Parity", "ref": "main",
            "inputs": ["scenario_filter", "three_way_diff", "product_id"],
            "secret_inputs_never_use": ["legacy_client_secret"],
            "artifact_prefix": "oracle-diff-report-", "json_name": "oracle-diff-result.json"}])

    def test_no_workflows(self):
        _, s = detect(fake_project("Makefile.contract"), "help_attest_isolated.txt")
        self.assertEqual(s["ci_workflows"], [])

    def test_source_scan_is_opt_in_and_marked(self):
        root = fake_project("Makefile.contract")
        original = dh.run_help
        dh.run_help = lambda *a: (None, "go indisponível no teste")
        try:
            code, s = detect(root, None)
            self.assertIsNone(s["flags"])
            self.assertEqual(code, 1)
            code, s = detect(root, None, "--source-scan")
            self.assertIn("filter", s["flags"])
            self.assertIn("menos confiável", s["flags_source"])
            self.assertTrue(any("go indisponível" in p for p in s["problems"]))
        finally:
            dh.run_help = original


if __name__ == "__main__":
    unittest.main()
