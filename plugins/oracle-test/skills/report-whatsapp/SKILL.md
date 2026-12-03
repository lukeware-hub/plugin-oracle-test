---
name: report-whatsapp
description: "After an oracle test run, builds a short plain-language report for a chat group (WhatsApp formatting, pt-BR) that anyone understands, plus a four-sentence summary in the chat. Every number comes from a script. Use after every live oracle run (a hook reminds you) and when asked: \"report whatsapp\", \"report do oracle\", \"report pro grupo\", \"resumo da rodada\"."
user-invocable: true
---

# Report for the group (oracle test)

Readers may know nothing about the project. Write for them: say what the test is, how it went, whether
it improved, what is still different and the next step. Use no technical term.

## 1. Inputs

- `oracle-test.yml` at the project root: `report.title`, `report.history`, `report.state_dir`,
  `report.labels`, `report.intro`, `timezone`, `utc_offset`.
- The runner JSON of this run: the temp file the run wrote (`--json-file`). For a CI run, the downloaded
  JSON artifact. No JSON: say so in one line, quote the runner error without secrets, and stop. Never
  build a report from memory.

## 2. Plain notes for what is still different (you write these)

For each scenario with `outcome` `divergence` or `error`, at most the first 5 in the JSON, write one short
sentence in plain Portuguese. Shape: *what is different · situation*, e.g.
`"Simulação de produto: valor da parcela com casas decimais diferentes · correção em andamento"`.

- Source: the scenario `name`, its `diffs` (field path, reason) and the project `docs`.
- Name the business thing, not the field path. Never quote a response value, a document number or an id.
- Situation is only what is recorded: an open PR or issue that fixes it (`gh pr list` / `gh issue list` on
  `github_repo`, with the `gh` already logged in), or a decision in `docs`. Otherwise: `em análise`.
- Forbidden words (the script refuses them): MATCH, paridade, p.p., ADR, three-way, known_diff, flag names,
  HTTP status pairs like `404 x 404`.

Save them as JSON `{ "<scenario id>": "<sentence>" }` in the system temp folder.

## 3. Numbers (script, never by hand)

```bash
sh "${CLAUDE_PLUGIN_ROOT}/scripts/run-py.sh" report_whatsapp.py \
  --json "$json" --history "<report.history>" --title "<report.title>" \
  --timezone "<timezone>" --utc-offset "<utc_offset>" \
  --scope <full|partial> --label "<categoria>=<texto>" ... \
  --notes "<notes.json>" --out "<report.state_dir>/ultimo-report.txt" \
  [--intro "<report.intro>"] [--link "<url do relatório completo>"] [--next "<próximo passo>"] \
  [--endpoint "<MÉTODO /caminho>" ... --scenarios "<harness.scenarios>"] \n  [--import-history .claude/oracle-report/historico.jsonl]
```

- `--scope partial` when the run used a filter, `full` otherwise. A partial run does not enter the comparison.
- `--endpoint` (one per endpoint) with `--scenarios` only when the user picked some endpoints and the runner
  could not filter by endpoint (oracle-runner 5.4): the script keeps those endpoints, recounts and marks
  the round partial.
- `--import-history` only the first time, when the old local history exists and `report.history` does not.
- `--next` only when the project has a clearer next step than the default.
- Exit 3 means a technical word slipped into a note. Rewrite that note and run again.
- The script appends the run to `report.history`. Do not commit it yourself.

## 4. Copy to the clipboard (only when the user wants the WhatsApp text)

The interview asked "Enviar o resultado por WhatsApp?". On "Não", skip this step and the report block of
step 5; the script still runs, because it gives the numbers and records the run in the history. The
plugin never sends a message: the user pastes the text in the group.

```bash
sh "${CLAUDE_PLUGIN_ROOT}/scripts/run-py.sh" copy_clipboard.py "<report.state_dir>/ultimo-report.txt"
```

## 5. Reply in the chat (pt-BR, plain words)

Four short sentences, in this order:
1. **O que rodou**: which tests, against which systems, when.
2. **Resultado**: the script's numbers ("377 de 391 iguais; 12 diferentes; 2 não rodaram").
3. **O que significa**: better or worse than last time, and what weighs most.
4. **Próximo passo**: what happens next, or what the user must decide.

When the user wants the WhatsApp text: then the report inside a four-backtick fence, so it can be copied
whole, and one line with the clipboard result. If the legacy version was not confirmed for this run, say so in sentence 3.
