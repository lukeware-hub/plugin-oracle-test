"""Repository checks: manifests, skill guards, and no internal data in a public repository."""
import json
import os
import re
import subprocess
import unittest
from pathlib import Path

from _helpers import PLUGIN, ROOT

TEXT_SUFFIXES = {".md", ".py", ".json", ".yml", ".yaml", ".txt", ".sh", ""}
ALLOWED_HOSTS = {"example.com", "example.org", "github.com", "json-schema.org", "code.claude.com",
                 "claude.com", "opensource.org", "keepachangelog.com", "semver.org"}
URL = re.compile(r"https?://([A-Za-z0-9.-]+)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")
UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)


def tracked_files() -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
        files = [ROOT / line for line in out.splitlines() if line]
    except (OSError, subprocess.CalledProcessError):
        files = [p for p in ROOT.rglob("*") if ".git" not in p.parts]
    return [p for p in files if p.is_file() and p.suffix in TEXT_SUFFIXES]


def denylist() -> list[str]:
    """Private terms: from the DENYLIST secret (CI) or a local, git-ignored .denylist file."""
    terms = [t.strip() for t in os.environ.get("DENYLIST", "").split(",")]
    local = ROOT / ".denylist"
    if local.is_file():
        terms += [ln.strip() for ln in local.read_text(encoding="utf-8").splitlines()]
    return [t for t in terms if t and not t.startswith("#")]


class ManifestTest(unittest.TestCase):
    def test_versions_match_changelog(self):
        market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        plugin = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        first = re.search(r"^## \[(\d+\.\d+\.\d+)\]", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
        self.assertEqual(market["name"], "plugin-oracle-test")
        self.assertEqual(market["plugins"][0]["version"], plugin["version"])
        self.assertEqual(plugin["version"], first.group(1))

    def test_hooks_use_launcher(self):
        hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        self.assertEqual(set(hooks), {"PostToolUse", "PostToolUseFailure"})
        for entries in hooks.values():
            self.assertIn("run-py.sh", entries[0]["hooks"][0]["command"])

    def test_skill_scripts_exist(self):
        for skill in (PLUGIN / "skills").glob("*/SKILL.md"):
            for name in re.findall(r"run-py\.sh\"? (\w+\.py)", skill.read_text(encoding="utf-8")):
                self.assertTrue((PLUGIN / "scripts" / name).is_file(), f"{skill.parent.name}: {name}")


class SkillGuardsTest(unittest.TestCase):
    """The runner skill keeps every safety guard of the original (plan P6)."""

    def test_runner_guards(self):
        text = (PLUGIN / "skills" / "oracle-runner" / "SKILL.md").read_text(encoding="utf-8")
        for needle in ("allowlist", "Never use `--allow-unsanctioned-taxpayer`", "--gen-fixtures", "--three-way",
                       "attest_flag", "--fixture-max-*", "https", "--allowed-hosts", "Authorization",
                       "--header-allowlist", "never a gate", "presence only", "Never ask for the value",
                       "Never put `VAR=value`", "known_diff", "never \"approved\"", "system temp folder",
                       "Never start one without the interview", "\"Disparar\"", "AskUserQuestion",
                       "**Never** fill a credential input", "only** when `live.local_allowed` is true",
                       "**De onde vêm os testes?**", "**Quais endpoints testar?**",
                       "**Enviar o resultado por WhatsApp?**", "**Onde eles estão?**", "filter_supports_endpoints",
                       "Never copy a secret", "never sends a"):
            self.assertIn(needle, text, needle)

    def test_setup_guards(self):
        text = (PLUGIN / "skills" / "oracle-setup" / "SKILL.md").read_text(encoding="utf-8")
        for needle in ("**\"Abrir o PR com estas mudanças?\"**", "Do nothing below without \"Sim\"",
                       "Never merge the pull request", "git status --porcelain", "Never guess a version",
                       "Never values", "on `refused` nothing changed", "Dated records"):
            self.assertIn(needle, text, needle)

    def test_no_project_specific_text_in_skills(self):
        for skill in (PLUGIN / "skills").glob("*/SKILL.md"):
            text = skill.read_text(encoding="utf-8")
            for word in ("pbcopy", "ADR-0"):
                self.assertNotIn(word, text, f"{skill.parent.name}: {word}")


class PublicRepoTest(unittest.TestCase):
    def test_generic_rules(self):
        problems = []
        for path in tracked_files():
            rel = path.relative_to(ROOT).as_posix()
            text = path.read_text(encoding="utf-8", errors="replace")
            for host in URL.findall(text):
                if not any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS):
                    problems.append(f"{rel}: URL {host}")
            if EMAIL.search(text):
                problems.append(f"{rel}: e-mail")
            if CPF.search(text):
                problems.append(f"{rel}: número de documento")
            if UUID.search(text) and not rel.startswith("tests/"):
                problems.append(f"{rel}: UUID")
        self.assertEqual(problems, [])

    def test_private_denylist(self):
        terms = denylist()
        if not terms:
            if os.environ.get("CI_REQUIRE_DENYLIST") == "1":
                self.fail("DENYLIST vazio: a varredura completa é obrigatória neste build")
            self.skipTest("sem DENYLIST: varredura completa pendente")
        hits = []
        for path in tracked_files():
            low = path.read_text(encoding="utf-8", errors="replace").lower()
            hits += [f"{path.relative_to(ROOT).as_posix()}: termo {n + 1} da lista"
                     for n, t in enumerate(terms) if t.lower() in low]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
