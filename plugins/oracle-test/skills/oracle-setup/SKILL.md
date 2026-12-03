---
name: oracle-setup
description: "Prepares a project for the oracle test (legacy x new service comparison) end to end: checks the oracle-capture harness, writes oracle-test.yml, the project guide and the run history, adds the Makefile contract, lets the runner filter by endpoint, updates the legacy version, and opens a pull request with a checklist after the user says so. Use when: \"preparar o projeto\", \"preparar teste oráculo\", \"configurar oracle\", \"setup oracle\", \"oracle-test.yml\", or when oracle-runner finds no config."
user-invocable: true
---

# Oracle setup: prepare the project

Prepares one project so that `oracle-runner` and `report-whatsapp` work in it. The plugin stays generic:
every value comes from the project (detection, files, git) or from the user. The harness (the Go runner
`cmd/oracle-capture` and its comparator) is a **prerequisite of the project**: this skill never writes or
copies it; it only applies the small, known changes below. Talk to the user in pt-BR, in plain words.

Run the steps in order. Each script step prints one JSON line with `status` (`changed`, `unchanged`,
`skipped` or `refused`), the files it touched and notes. Keep them for the checklist of step 9.

## 1. Branch

The work happens on a new branch from the up-to-date default branch, never on top of someone's work:

```bash
git status --porcelain   # must be empty; if not, stop and ask the user what to do with the changes
git fetch origin && git switch -c chore/oracle-test-setup origin/<default branch>
```

If the branch name exists, ask for another one.

## 2. Detect

```bash
det="$(mktemp -d)/detect.json"
sh "${CLAUDE_PLUGIN_ROOT}/scripts/run-py.sh" detect_harness.py --root . > "$det"
```

Pass `--runner`, `--tags`, `--scenarios` or `--make-target` when the project uses other paths.

- `flags` comes from the real `go run -tags <tags> <runner> -h`. If that fails, `problems` says why
  (usually `go mod download` is needed). Do not retry with `--source-scan` unless the user agrees.
- Minimum contract: the runner exists, answers `-h`, and has `--filter`, `--json-file` and
  `--summary-file`. If anything is missing, list it to the user and **stop**.

## 3. Facts to gather (ask only what the project does not answer)

| Value | Source |
|---|---|
| `--project`, `--title` | the repository name |
| `--github-repo` | `git remote get-url origin` (owner/repo); leave out when there is no GitHub remote |
| `--timezone`, `--utc-offset` | default `America/Sao_Paulo` and `-03:00`; ask only if the project shows another |
| `--legacy-version`, `--legacy-commit`, `--legacy-snapshot` | the project's own records: migration docs, `MIGRATION.md`, `.claude/CLAUDE.md`, README, a sibling folder with the legacy source at that version (`git -C <folder> rev-parse --short HEAD` gives the commit). If two records disagree, show both and ask. Never guess a version |
| `--env` (one per name) | environment variable **names** a live run cannot do without: the credentials of each side and an auth URL the runner has no default for (`-h` text, Makefile comments). When a side takes either a client pair or a token, list the client pair. Optional knobs (filter, fail-on-diff, allowed hosts, test ids) are not listed. Never values |
| `--local-allowed`, `--local-reason` | the project rules (`.claude/CLAUDE.md`, the guide): may this machine call the real systems? Default: not allowed. The reason is one short line citing the rule |
| `--ci-workflow` | from `ci_workflows`: the parity run (its JSON is the comparison result), not a latency run. Credential inputs are never used |
| `--doc` (one per file) | existing files with the project's oracle decisions and plans (e.g. under `docs/oracle/`) |
| `--label cat=text` | one short plain-Portuguese name per category in `categories`, e.g. `precision=cálculo de valores`. Read the scenarios of each category to name it |

Show these values to the user in one short list and ask with AskUserQuestion: "Os dados estão certos?"
("Sim, seguir (Recomendado)", "Corrigir"). Never put a secret, a token or a customer document in them.

## 4. Write `oracle-test.yml`

```bash
sh "${CLAUDE_PLUGIN_ROOT}/scripts/run-py.sh" prepare_project.py config --detect "$det" \
  --project <name> [--github-repo owner/repo] --legacy-version <vX.Y.Z> --legacy-commit <sha7> \
  [--legacy-snapshot <path>] --env <NAME> ... [--local-allowed] [--local-reason "<regra>"] \
  [--ci-workflow <file>] --doc <path> ... --label "<categoria>=<texto>" ...
```

`skipped` means the file already exists: show the difference and ask before passing `--force`.

## 5. Makefile contract

```bash
sh "${CLAUDE_PLUGIN_ROOT}/scripts/run-py.sh" prepare_project.py makefile [--target <live make target>]
```

It adds `ORACLE_JSON_FILE` (passed as `--json-file` only when set) and `ORACLE_ARGS` (extra runner flags) to
the target. Without the two variables the command is the same as before. On `refused`, the Makefile has a
shape the script does not know: show the note, leave the Makefile alone, and say that the config needs
`live.command` (the direct `go run` line with `{filter}`, `{json_file}` and `{args}`) until a person adds
the contract.

## 6. Filter by endpoint

```bash
sh "${CLAUDE_PLUGIN_ROOT}/scripts/run-py.sh" prepare_project.py filter [--runner <runner>]
go test -tags <build tags> -count=1 -run TestMatchesFilter <runner>/
```

It lets `--filter` take a comma-separated list and endpoint terms `"MÉTODO /caminho"` (with `{id}` for an
id), keeps the old terms (id or category, by substring), updates the `-h` text and adds `filter_test.go`.
It changes the code only when `matchesFilter` has the known shape; on `refused` nothing changed: say that
the runner keeps its filter and the report filters by endpoint instead (oracle-runner 5.4). After a change,
the test must pass and `gofmt -l <runner>` must not list the changed files; otherwise undo the step
(`git checkout -- <files>`) and report it.

## 7. Guide and history

- **Guide** (`guide`, default `docs/oracle/ORACLE.md`), when it does not exist: start from
  `${CLAUDE_PLUGIN_ROOT}/templates/PROJECT-GUIDE.md` and fill each section only with what the project
  shows: the compared routes (`endpoints` of the detection, legacy and new path), the test data and its
  variables (`vars` of the scenarios, the Makefile and workflow inputs), the comparison rules (masks,
  `value_rules`, `known_diffs` with their decision), how the run happens (`live.ci`, `local_allowed` and its
  rule), and where the decisions live (`--doc` files). Cite the file of each rule. Mark what you could not
  confirm as `a confirmar`. Never copy a secret or a customer document.
- **History**:

  ```bash
  sh "${CLAUDE_PLUGIN_ROOT}/scripts/run-py.sh" prepare_project.py history --path <report.history> \
    [--import .claude/oracle-report/historico.jsonl]
  ```

  Import only when the old local history exists. Otherwise it starts empty, and the first full run
  enters it.

## 8. Legacy version references

Search the project for other versions of the legacy written as the current reference (e.g. `v1.2.3` in
the Makefile header, workflow comments, the scenarios header, oracle plans):

```bash
git grep -nE "v[0-9]+\.[0-9]+\.[0-9]+" -- Makefile .github tests/oracle docs/oracle
```

Show the user each line that names an older version as the **current** reference and ask: "Trocar para
`<legacy.version>`?" ("Sim, trocar estas (Recomendado)", "Não trocar"). Dated records (decisions of a past
run, traces with an old commit) stay as they are.

## 9. Check, commit and pull request

1. Run the project's offline check (`harness.offline`) and say the real result.
2. `git status` and `git diff --stat`: show what changed, one line per file, in plain words.
3. Ask with AskUserQuestion: **"Abrir o PR com estas mudanças?"** ("Sim, commit, push e PR (Recomendado)",
   "Não, deixar só na branch"). Do nothing below without "Sim".
4. On "Sim": `git add` only the files of the steps above, commit in English
   (`chore: prepare the project for the oracle-test plugin`), `git push -u origin <branch>`, and
   `gh pr create` with a pt-BR body: a two-line summary and a checklist, one checked item per step result
   (file, what changed, test result). Say what was not done and why (a `refused` step, a value `a confirmar`).
5. Never merge the pull request. Give the user its link.
