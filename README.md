# plugin-oracle-test

English | [Português](README.pt-BR.md)

A Claude Code plugin for the **oracle test**. The test sends the same requests to the old system and to the new
system that will replace it, and compares the answers. If the new one answers the same, it already does what the
old one does. The old system is the reference (the "oracle"): nobody writes the expected answer by hand.

> **Prerequisite:** the project must have the oracle test harness: the Go runner `cmd/oracle-capture` (with
> `--filter`, `--json-file` and `--summary-file`) and the scenarios in YAML. The plugin does not bring this code.
> It builds, runs and reports the test using the project's own harness.

## Contents

- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Install](#install)
- [Use it](#use-it)
- [What is in the plugin](#what-is-in-the-plugin)
- [Architecture](#architecture)
- [Documentation](#documentation)
- [Update and uninstall](#update-and-uninstall)
- [Renamed from oracle-test](#renamed-from-oracle-test)
- [Limits](#limits)
- [Privacy and safety](#privacy-and-safety)
- [Develop and test](#develop-and-test)
- [License](#license)

## How it works

1. **Prepare.** `oracle-setup` makes the project ready: it writes `oracle-test.yml` at the root, the guide, the
   history, the Makefile contract and the endpoint filter.
2. **Ask and run.** `oracle-runner` asks the questions, and only after the answer **"Disparar"** (fire) does it run
   the offline check or the live round, through GitHub or (if the project allows it) on this machine.
3. **Report.** `report-whatsapp` makes a short summary in the chat and a plain text to paste in the group. An
   automatic reminder (hook) asks for the report after each live round.

It works in any project that has the harness. Everything that belongs to the project (URLs, old system version,
categories, plain names for the report) lives in a file `oracle-test.yml` at the root of the project itself.

The skills talk to the user in Brazilian Portuguese (pt-BR).

## Requirements

| need | why |
|------|-----|
| [Claude Code](https://claude.com/claude-code) | the plugin runs inside it |
| Go | runs the project's `oracle-capture` harness |
| Python 3.10 or newer | the plugin's scripts |
| Git (on Windows, Git Bash, which comes with Git for Windows) | branch, commit and PR |
| The oracle test harness in the project | the plugin does not bring this code |

## Install

**Option A: inside Claude Code** (type these in the chat box):

```
/plugin marketplace add lukeware-hub/plugin-oracle-test
/plugin install plugin-oracle-test@plugin-oracle-test
```

**Option B: from a terminal:**

```
claude plugin marketplace add lukeware-hub/plugin-oracle-test
claude plugin install plugin-oracle-test@plugin-oracle-test
```

**Option C: ask Claude.** Say: "install the plugin-oracle-test plugin from the lukeware-hub/plugin-oracle-test
marketplace". Claude runs the commands of option B.

Then **start a new Claude Code session** (or run `/reload-plugins`) so the plugin is loaded. Check it with
`claude plugin list`: you should see `plugin-oracle-test@plugin-oracle-test`, status enabled.

This repository is a marketplace with one plugin, which lives in the folder `plugins/oracle-test`.

## Use it

Inside the project, ask: "prepara o projeto para o oracle". Then, for example:

| you ask | what happens |
|---------|--------------|
| "prepara o projeto para o oracle" | `oracle-setup` prepares the project on a new branch and, with your OK, opens the PR |
| "roda a checagem offline do oracle" | checks the scenarios with no network |
| "roda o oracle só dos testes de cálculo" | a live round of that group only, after the questions and the "Disparar" |
| "roda a rodada completa do oracle" | a full live round, after the questions and the "Disparar" |
| "gera o report do oracle" | a short summary in the chat and a text for the group (the reminder asks for it by itself) |

## What is in the plugin

| skill | what it is for |
|-------|----------------|
| `/plugin-oracle-test:oracle-setup` | Prepares the whole project: `oracle-test.yml`, guide, history, Makefile contract, endpoint filter, old system version and, with your OK, the PR |
| `/plugin-oracle-test:oracle-runner` | Builds scenarios, runs the offline check and the live round, and classifies the differences |
| `/plugin-oracle-test:report-whatsapp` | Makes a short summary in the chat and a plain report to paste in the group |

An automatic reminder (hook) asks for the report after each live round.

## Architecture

The diagrams below show how the plugin works, from the published code to the report in the group. They use
[Mermaid](https://github.com/mermaid-js/mermaid), which GitHub draws right on this page. The labels are in
Portuguese, the language of the plugin's users.

### 1. Overview: what lives where

The plugin is generic: it keeps nothing of any project. Everything that belongs to the project stays in the
project, and the real test (runner, comparator and scenarios) is project code.

```mermaid
flowchart TB
    subgraph REPO["This repository (public): marketplace plugin-oracle-test"]
        direction LR
        SETUP["skill oracle-setup<br/>prepares the project"]
        RUNNER["skill oracle-runner<br/>questions and round"]
        REPORT["skill report-whatsapp<br/>summary and group text"]
        HOOK["hook<br/>reminder after the round"]
        SCRIPTS["Python scripts + templates"]
    end

    CC["Claude Code<br/>on the user's machine"]

    subgraph PROJ["Project (any one with the harness)"]
        direction LR
        CFG["oracle-test.yml<br/>project card"]
        GUIDE["docs/oracle/ORACLE.md<br/>guide + historico.jsonl"]
        HARNESS["Go harness<br/>cmd/oracle-capture + scenarios<br/>+ Makefile target"]
        WF["GitHub workflow<br/>with the secrets"]
    end

    OLD[("Old system<br/>the oracle")]
    NEW[("New system")]

    REPO ==>|claude plugin install| CC
    HOOK -.->|reminds| CC
    CC -->|"1. oracle-setup writes"| PROJ
    CC -->|"2. oracle-runner reads the card and fires"| WF
    WF --> HARNESS
    HARNESS -->|same request| OLD
    HARNESS -->|same request| NEW
    HARNESS -->|"3. JSON result"| CC
    CC -->|"4. report-whatsapp records the round"| GUIDE
```

### 2. Pipeline of this repository: from code to install

Every change goes through a PR, through the CI on three systems and two Python versions, and only then becomes a
published version. The install reads the version from `marketplace.json`.

```mermaid
flowchart LR
    BR["branch + commit"] --> PR["Pull request<br/>with checklist"]
    PR --> CI{"CI (ci.yml)"}
    CI --> T["unit tests<br/>Ubuntu, Windows, macOS<br/>x Python 3.10 and 3.13"]
    CI --> V["claude plugin validate<br/>marketplace and plugin"]
    T --> SCAN["private data scan<br/>generic rules + secret list DENYLIST"]
    SCAN & V --> OK{"all green?"}
    OK -- no --> BR
    OK -- yes --> MERGE["merge to main"]
    MERGE --> TAG["tag vX.Y.Z<br/>+ release with the CHANGELOG"]
    TAG --> UPD["claude plugin marketplace update plugin-oracle-test<br/>claude plugin update plugin-oracle-test@plugin-oracle-test"]
    UPD --> RELOAD["/reload-plugins<br/>in the open session"]
```

The version in `plugin.json` and in `marketplace.json` must equal the first entry of `CHANGELOG.md`: a test fails
if it does not.

### 3. Prepare a project (`/plugin-oracle-test:oracle-setup`)

Each script step can run again without breaking anything: what is already done stays as it is, the line ending of
each file (LF or CRLF) is kept, and an unknown format is refused without touching the file.

```mermaid
flowchart TD
    A(["Request: prepara o projeto para o oracle"]) --> B{"git status clean?"}
    B -- no --> B1["stops and asks what to do<br/>with the changes"]
    B -- yes --> C["new branch from the<br/>updated main branch"]
    C --> D["detect_harness.py<br/>flags from the real go run -h, test groups,<br/>endpoints, make contract, workflows"]
    D --> E{"minimum contract?<br/>--filter, --json-file, --summary-file"}
    E -- no --> E1["lists what is missing and stops"]
    E -- yes --> F["gathers the project data<br/>name, old system version, variables,<br/>local round rule, workflow, group names"]
    F --> Q1[/"Is the data right?"/]
    Q1 -- Fix --> F
    Q1 -- Yes --> G["prepare_project.py config<br/>writes oracle-test.yml"]
    G --> H["prepare_project.py makefile<br/>ORACLE_JSON_FILE and ORACLE_ARGS in the target"]
    H --> I["prepare_project.py filter<br/>filter by endpoint list + test"]
    I --> I1{"filter test passes<br/>and gofmt clean?"}
    I1 -- no --> I2["undoes the step and warns"]
    I1 -- yes --> J["project guide from the template<br/>+ prepare_project.py history"]
    I2 --> J
    J --> K["looks for old versions<br/>of the old system cited as current"]
    K --> Q2[/"Switch to the current version?"/]
    Q2 --> L["offline check of the project<br/>(no network)"]
    L --> Q3[/"Open the PR with these changes?"/]
    Q3 -- No --> M1(["stays on the branch only"])
    Q3 -- Yes --> M["commit + push + PR with checklist"]
    M --> M2(["PR link for the person<br/>the merge is theirs"])
```

What each step writes in the project:

| step | file | what changes |
|------|------|--------------|
| `config` | `oracle-test.yml` | the card: harness, old system version, make target, names of the required variables, local round allowed or not, GitHub workflow, guide, documents, plain names of the groups |
| `makefile` | `Makefile` | the live round target accepts `ORACLE_JSON_FILE` (becomes `--json-file`) and `ORACLE_ARGS` (extra flags); without them, the command is the same as before |
| `filter` | `cmd/oracle-capture/*.go` | `--filter` accepts a comma-separated list and `"METHOD /path"` with `{id}`; the `-h` text and `filter_test.go` |
| guide | `docs/oracle/ORACLE.md` | routes, test data, comparison rules, restrictions, with the source of each rule |
| `history` | `docs/oracle/historico.jsonl` | empty or imported from the old history |

### 4. Before the round: the questions (`/plugin-oracle-test:oracle-runner`)

Nothing runs without the interview and the final answer **"Disparar"**, even if the request was "run". Each
question says why it matters, and the recommended option comes first.

```mermaid
flowchart TD
    S(["Request: roda o oracle"]) --> P0["gathers silently: card, guide, detection,<br/>last full round, local time,<br/>credentials (names only)"]
    P0 --> R1

    subgraph R1["1st round of questions"]
        direction TB
        Q1[/"Where to run?<br/>GitHub or this machine (if the project allows)"/]
        Q2[/"Where do the tests come from?<br/>scenarios, script, endpoint list, test data"/]
        Q3[/"Which endpoints to test?<br/>all or some, with the number of tests"/]
        Q4[/"Send the result by WhatsApp?"/]
    end

    R1 --> W{"chose script,<br/>list or data?"}
    W -- yes --> R2[/"Where are they?<br/>repository file or link"/]
    R2 --> R2a["reads only the structure and ids<br/>never a secret or personal data<br/>a new test only with OK"]
    W -- no --> R3
    R2a --> R3

    subgraph R3["2nd round (only what matters)"]
        direction TB
        Q5[/"Repeat each request twice<br/>on the old system?"/]
        Q6[/"Is the old system version<br/>in the test environment the one on the card?"/]
        Q7[/"Test data: default or another id?"/]
        Q8[/"Mark as failure if there is a difference?"/]
    end

    R3 --> F{"filter"}
    F -- all --> F0["no filter"]
    F -- "some, runner filters by endpoint" --> F1["--filter with the endpoints<br/>separated by commas"]
    F -- "some, runner does not filter" --> F2["runs everything; the report keeps<br/>only the chosen endpoints"]
    F0 & F1 & F2 --> C[/"Summary + command without secrets<br/>Fire now?"/]
    C -- Adjust --> R1
    C -- Cancel --> X(["nothing runs"])
    C -- Fire --> RUN(["live round"])
```

### 5. The round through GitHub, step by step

Credentials stay only in the repository secrets. The plugin never fills in a credential field of the workflow and
never shows a value.

```mermaid
sequenceDiagram
    autonumber
    actor P as Person
    participant C as Claude Code + plugin
    participant G as GitHub (gh)
    participant W as Round workflow
    participant R as Runner (project harness)
    participant A as Old system
    participant N as New system

    P->>C: "roda o oracle"
    C->>P: questions + summary + "Disparar agora?"
    P->>C: Disparar
    C->>G: gh workflow run (filter, repeat, fail on difference, test ids)
    Note over C: hook: reminds to follow along and make the report
    G->>W: starts on the main branch
    W->>W: reads the repository secrets
    W->>R: go run -tags oracle ./cmd/oracle-capture
    loop each scenario (or each batch, in its own job)
        R->>A: request (and again, if repeat was asked)
        R->>N: the same request
        R->>R: compares status, headers and body
    end
    R->>W: JSON result + summary
    W->>G: artifact with the JSON (with batches: the final job merges the reports first)
    C->>G: gh run watch, then gh run download
    C->>C: report_whatsapp.py (all the numbers)
    C->>P: summary in 4 sentences + group text
    P->>P: pastes in the group, if wanted
```

**Round in batches.** A project can split the round into batches to fit the time limit of each GitHub job: one job
counts the tests and splits them into batches, each batch runs in its own job (with its own login at the start and
its own time limit, some at the same time), and a final job merges the reports into one. The final artifact has the
same name and the same format, so the plugin and the report do not change. The whole round takes longer than one
batch. If a batch fails without a report, the final job merges the ones that arrived and fails saying how many
arrived; Claude says which batches are missing and that the report is partial.

On a machine where the project allows a local round, the path is the same, but Claude calls the make target with
`ORACLE_JSON_FILE` pointing to the system temporary folder (the JSON has response values and never stays in the
project), after checking that the credential variables exist.

### 6. After the round: the report

```mermaid
flowchart LR
    J["round JSON<br/>(artifact or temporary folder)"] --> N["plain-language notes<br/>for what still differs<br/>(written by Claude)"]
    J --> S["report_whatsapp.py"]
    N --> S
    H[("historico.jsonl")] --> S
    S --> CHK{"technical term<br/>in the text?"}
    CHK -- yes --> N
    CHK -- no --> T["group text<br/>up to 20 lines"]
    S -->|"full round: adds a line"| H
    T --> Q[/"Send the result by WhatsApp?"/]
    Q -- Yes --> CB["copy_clipboard.py<br/>copies; the person pastes in the group"]
    Q -- No --> CHAT["only the summary in the chat"]
```

- All numbers come from the script; nobody types a number by hand.
- A round with a filter is partial: it shows as partial and does not count in "compared with last time".
- The plugin never sends a message: it builds the text and, if the person wants, copies it.

### 7. The automatic reminder (hook)

> Removed in 2.5.0 (token cost): there is no hook anymore; skills run only via `/plugin-oracle-test:<skill>`.

```mermaid
flowchart TD
    E(["Bash command finished"]) --> F{"is there an oracle-test.yml<br/>in this folder or above,<br/>up to the git root?"}
    F -- no --> Z(["silence"])
    F -- yes --> O{"report_reminder: false?"}
    O -- yes --> Z
    O -- no --> Q["ignores text between quotes<br/>and looks at each chained command"]
    Q --> D{"fires the round<br/>workflow?"}
    D -- yes --> CI["reminder: follow along,<br/>download the result and make the report"]
    D -- no --> L{"make of the round target<br/>or go run of the runner,<br/>without -h / -n?"}
    L -- no --> Z
    L -- "yes, in the background" --> LATER["reminder: report when it ends"]
    L -- yes --> NOW["reminder: report now"]
```

The hook never fails the command: any error ends in silence.

### 8. Interactive diagrams (Archify)

The folder [`docs/arquitetura/`](docs/arquitetura/) has the same flows in a detailed version, made with Archify.
Each diagram has three files: the specification (`.json`, the source), the interactive page (`.html`, with zoom,
search, focus by part, light or dark theme and export to PNG or SVG) and a preview (`.png`). To use the page,
download the `.html` and open it in a browser; GitHub shows only its code.

| diagram | what it shows | page | source |
|---------|---------------|------|--------|
| Overview | what lives in the plugin, in the project and outside, and how they connect | [visao-geral.html](docs/arquitetura/visao-geral.html) | [json](docs/arquitetura/visao-geral.architecture.json) |
| Publishing | branch, PR, CI checks, merge, tag, release and update | [publicacao.html](docs/arquitetura/publicacao.html) | [json](docs/arquitetura/publicacao.workflow.json) |
| Prepare the project | the steps of `oracle-setup`, the three questions and where it stops | [preparar-projeto.html](docs/arquitetura/preparar-projeto.html) | [json](docs/arquitetura/preparar-projeto.workflow.json) |
| Interview and round | the questions of `oracle-runner`, the Disparar and the result | [entrevista-rodada.html](docs/arquitetura/entrevista-rodada.html) | [json](docs/arquitetura/entrevista-rodada.workflow.json) |
| Round through GitHub | the message sequence between person, Claude, GitHub, runner and the two systems | [rodada-github.html](docs/arquitetura/rodada-github.html) | [json](docs/arquitetura/rodada-github.sequence.json) |

![Overview](docs/arquitetura/visao-geral.png)

![Prepare the project](docs/arquitetura/preparar-projeto.png)

![Interview and round](docs/arquitetura/entrevista-rodada.png)

![Round through GitHub](docs/arquitetura/rodada-github.png)

![Publishing](docs/arquitetura/publicacao.png)

The previews are screenshots of the page and may cut the bottom of the taller diagrams; the `.html` page shows
everything. The page's buttons and menus are in English, because Archify only translates its interface to English
and Chinese; the content of the diagrams is in Portuguese.

## Documentation

The manuals are in Portuguese.

- [Manual de uso](docs/MANUAL-DE-USO.md): install, configure, run and read the report.
- [Manual de funcionamento](docs/MANUAL-DE-FUNCIONAMENTO.md): how the pieces work inside.
- [CHANGELOG](CHANGELOG.md).

## Update and uninstall

Update (then start a new session):

```
claude plugin marketplace update plugin-oracle-test
claude plugin update plugin-oracle-test@plugin-oracle-test
```

Uninstall:

```
claude plugin uninstall plugin-oracle-test@plugin-oracle-test
claude plugin marketplace remove plugin-oracle-test
```

The `oracle-test.yml`, the guide and the history the plugin wrote stay in your projects; delete them yourself if
you want.

## Renamed from oracle-test

Until 2.3.3 this plugin was `oracle-test`, installed from the marketplace `luke-oracle`. If you installed it under
that name, remove the old install, then install it again with the commands above:

```
claude plugin uninstall oracle-test@luke-oracle
claude plugin marketplace remove luke-oracle
```

The skills are the same; only the plugin name changed, so they now show as `plugin-oracle-test:oracle-setup`,
`plugin-oracle-test:oracle-runner` and `plugin-oracle-test:report-whatsapp`. The `oracle-test.yml` of your projects
is still valid.

## Limits

- The plugin does not bring the harness: without the runner `cmd/oracle-capture` (with `--filter`, `--json-file`
  and `--summary-file`) and the scenarios, it says what is missing and stops.
- Nothing runs without the interview and the final answer "Disparar".
- A round with a filter is partial: it shows as partial and does not count in "compared with last time".
- In a round in batches through GitHub, a batch without a report makes the report partial.

See the [release notes](https://github.com/lukeware-hub/plugin-oracle-test/releases) and the
[CHANGELOG](CHANGELOG.md) for what each version changed.

## Privacy and safety

- The credentials of the live round stay in the environment or in the repository secrets, never in a file or in the
  chat. The plugin never fills in a credential field of the workflow and never shows a value.
- The JSON of a local round goes to the system temporary folder and never stays in the project.
- The plugin never sends a message: it builds the report text and, if you want, copies it to paste in the group.
- `oracle-setup` opens the PR only with your OK; the merge is yours.

## Develop and test

```bash
python -I -m unittest discover -s tests -t tests
claude plugin validate . && claude plugin validate plugins/oracle-test
```

The CI runs the tests on Ubuntu, Windows and macOS, with Python 3.10 and 3.13, and validates the marketplace and
the plugin.

## License

MIT. See [LICENSE](LICENSE).
