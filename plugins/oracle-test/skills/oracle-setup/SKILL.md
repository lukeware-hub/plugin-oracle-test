---
name: oracle-setup
description: "Prepares a project for the oracle test (legacy x new service comparison): checks that the oracle-capture harness exists, detects its flags, categories and Makefile contract, and writes oracle-test.yml at the project root. Use when: \"configurar oracle\", \"setup oracle\", \"oracle-test.yml\", \"preparar teste oráculo\", or when oracle-runner finds no config."
user-invocable: true
---

# Oracle setup

Prepares one project. The harness (the Go runner `cmd/oracle-capture` and its comparator) is a
**prerequisite of the project**: this plugin never writes or copies it. Talk to the user in pt-BR,
in plain words.

## 1. Detect

From the project root:

```bash
sh "${CLAUDE_PLUGIN_ROOT}/scripts/run-py.sh" detect_harness.py --root .
```

Pass `--runner`, `--tags`, `--scenarios` or `--make-target` when the project uses other paths. The
script prints JSON. Its exit code is 0 when the minimum contract holds and 1 when something is missing.

- `flags` comes from the real `go run -tags <tags> <runner> -h`. If that fails, `problems` says why
  (usually `go mod download` is needed). Do not retry with `--source-scan` unless the user agrees. Its
  result is marked less reliable.
- Minimum contract: the runner exists, answers `-h`, and has `--filter`, `--json-file` and
  `--summary-file`. If anything is missing, list it to the user and **stop**. Do not write a config for a
  project that cannot run.

## 2. Write `oracle-test.yml`

Start from `${CLAUDE_PLUGIN_ROOT}/templates/oracle-test.yml` and fill it only with facts:

| Key | Source |
|---|---|
| `project`, `report.title` | the repository name; ask the user only for the display title if they want another |
| `github_repo` | `git remote get-url origin` (owner/repo); leave empty when there is no GitHub remote |
| `timezone`, `utc_offset` | ask once; default `America/Sao_Paulo` and `-03:00` |
| `harness.*` | the detect output |
| `legacy.version`, `legacy.commit`, `legacy.snapshot` | the project's own records (migration docs, README); if they do not say, ask. Never guess a version |
| `live.make_target` | the detect output; `live.command` stays empty when `make_contract` is true |
| `live.local_allowed` | ask: may this machine call the real systems? Default false when the guide or the project rules forbid it |
| `live.ci` | from `ci_workflows`: pick the one whose result is `oracle-diff-result.json`-like (the parity run, not latency); copy `file`, `ref`, `artifact_prefix`, `json_name`, and map `inputs` to `filter`, `three_way`, `fail_on_diff` and test-data names. Never map a name from `secret_inputs_never_use` |
| `live.env_required` | the environment variable **names** the runner or the Makefile reads (`-h` text, Makefile comments). Never values |
| `report.labels` | one short plain-Portuguese name per category in `categories` (e.g. `precision: "cálculo de valores"`); confirm with the user |
| `guide`, `docs` | existing files that hold the project's domain rules and decisions; ask if none is obvious |

The config must never hold a secret, a token, a customer document number or an internal password.

## 3. Report what is still missing

- `make_contract: false`: the project's `make` target does not accept `ORACLE_JSON_FILE` and `ORACLE_ARGS`.
  Show the user the snippet below as a **suggested change** for the project's own review. Do not edit the
  Makefile unless the user asks. Until it lands, fill `live.command` with the direct `go run` line (same
  flags as the Makefile, plus `--json-file {json_file}`, `--filter {filter}` and `{args}`). Then ask the
  user to review that line.

  ```make
  # Optional, read by the oracle-test plugin: JSON result file and extra runner flags.
  $${ORACLE_JSON_FILE:+--json-file "$$ORACLE_JSON_FILE"} $$ORACLE_ARGS
  ```
  (appended to the `go run` line of the target, plus `export ORACLE_JSON_FILE` and `export ORACLE_ARGS`
  like the other target variables).
- `state_dir_ignored: false`: suggest adding `report.state_dir` to `.gitignore`. The history file
  (`report.history`) is meant to be committed. The state folder is not.

Never commit, push or open a pull request without the user's explicit words.
