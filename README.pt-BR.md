# plugin-oracle-test

[English](README.md) | Português

Um plugin do Claude Code para o **teste oráculo**. O teste manda os mesmos pedidos ao sistema antigo e ao sistema
novo que vai substituí-lo e compara as respostas. Se o novo responde igual, ele já faz o mesmo que o antigo. O
sistema antigo é a referência (o "oráculo"): ninguém escreve a resposta esperada à mão.

> **Pré-requisito:** o projeto precisa ter o harness do teste oráculo: o runner em Go `cmd/oracle-capture`
> (com `--filter`, `--json-file` e `--summary-file`) e os cenários em YAML. O plugin não traz esse código.
> Ele monta, roda e relata o teste usando o harness do próprio projeto.

## Sumário

- [Como funciona](#como-funciona)
- [Requisitos](#requisitos)
- [Instalação](#instalação)
- [Como usar](#como-usar)
- [O que vem no plugin](#o-que-vem-no-plugin)
- [Arquitetura](#arquitetura)
- [Documentação](#documentação)
- [Atualizar e desinstalar](#atualizar-e-desinstalar)
- [Nome antigo: oracle-test](#nome-antigo-oracle-test)
- [Limites](#limites)
- [Privacidade e segurança](#privacidade-e-segurança)
- [Desenvolver e testar](#desenvolver-e-testar)
- [Licença](#licença)

## Como funciona

1. **Prepara.** `oracle-setup` deixa o projeto pronto: escreve o `oracle-test.yml` na raiz, o guia, o histórico, o
   contrato do Makefile e o filtro por endpoint.
2. **Pergunta e roda.** `oracle-runner` faz as perguntas, e só depois do **"Disparar"** roda a checagem offline ou a
   rodada viva, pelo GitHub ou (se o projeto permitir) nesta máquina.
3. **Relata.** `report-whatsapp` gera um resumo curto no chat e um texto simples para colar no grupo. Um lembrete
   automático (hook) pede o report depois de cada rodada viva.

Ele funciona em qualquer projeto com o harness. Tudo o que é do projeto (URLs, versão do sistema antigo,
categorias, nomes simples para o report) fica num arquivo `oracle-test.yml` na raiz do próprio projeto.

## Requisitos

| precisa de | para quê |
|------------|----------|
| [Claude Code](https://claude.com/claude-code) | o plugin roda dentro dele |
| Go | roda o harness `oracle-capture` do projeto |
| Python 3.10 ou mais novo | os scripts do plugin |
| Git (no Windows, o Git Bash, que já vem com o Git for Windows) | branch, commit e PR |
| O harness do teste oráculo no projeto | o plugin não traz esse código |

## Instalação

**Opção A: dentro do Claude Code** (digite na caixa de mensagem):

```
/plugin marketplace add lukeware-hub/plugin-oracle-test
/plugin install plugin-oracle-test@plugin-oracle-test
```

**Opção B: pelo terminal:**

```
claude plugin marketplace add lukeware-hub/plugin-oracle-test
claude plugin install plugin-oracle-test@plugin-oracle-test
```

**Opção C: peça ao Claude.** Diga: "instala o plugin plugin-oracle-test do marketplace
lukeware-hub/plugin-oracle-test". O Claude roda os comandos da opção B.

Depois **abra uma sessão nova do Claude Code** (ou rode `/reload-plugins`) para o plugin carregar. Para conferir,
rode `claude plugin list`: deve aparecer `plugin-oracle-test@plugin-oracle-test`, ativo.

Este repositório é um marketplace com um plugin, que fica na pasta `plugins/oracle-test`.

## Como usar

Dentro do projeto, peça: "prepara o projeto para o oracle". Depois, por exemplo:

| você pede | o que acontece |
|-----------|----------------|
| "prepara o projeto para o oracle" | `oracle-setup` prepara o projeto numa branch nova e, com o seu OK, abre o PR |
| "roda a checagem offline do oracle" | confere os cenários sem rede |
| "roda o oracle só dos testes de cálculo" | rodada viva só desse grupo, depois das perguntas e do "Disparar" |
| "roda a rodada completa do oracle" | rodada viva completa, depois das perguntas e do "Disparar" |
| "gera o report do oracle" | resumo curto no chat e texto para o grupo (o lembrete pede isso sozinho) |

## O que vem no plugin

| skill | para que serve |
|-------|----------------|
| `/plugin-oracle-test:oracle-setup` | Prepara o projeto inteiro: `oracle-test.yml`, guia, histórico, contrato do Makefile, filtro por endpoint, versão do sistema antigo e, com o seu OK, o PR |
| `/plugin-oracle-test:oracle-runner` | Monta cenários, roda a checagem offline e a rodada viva, e classifica as diferenças |
| `/plugin-oracle-test:report-whatsapp` | Gera um resumo curto no chat e um report simples para colar no grupo |

Um lembrete automático (hook) pede o report depois de cada rodada viva.

## Arquitetura

Os diagramas abaixo mostram como o plugin funciona, do código publicado até o relatório no grupo. Eles
usam [Mermaid](https://github.com/mermaid-js/mermaid), que o GitHub desenha direto nesta página.

### 1. Visão geral: o que mora onde

O plugin é genérico: ele não guarda nada de projeto. Tudo o que é do projeto fica no próprio projeto, e o
teste de verdade (runner, comparador e cenários) é código do projeto.

```mermaid
flowchart TB
    subgraph REPO["Este repositório (público): marketplace plugin-oracle-test"]
        direction LR
        SETUP["skill oracle-setup<br/>prepara o projeto"]
        RUNNER["skill oracle-runner<br/>perguntas e rodada"]
        REPORT["skill report-whatsapp<br/>resumo e texto do grupo"]
        HOOK["hook<br/>lembrete depois da rodada"]
        SCRIPTS["scripts Python + templates"]
    end

    CC["Claude Code<br/>na máquina de quem usa"]

    subgraph PROJ["Projeto (qualquer um com o harness)"]
        direction LR
        CFG["oracle-test.yml<br/>ficha do projeto"]
        GUIDE["docs/oracle/ORACLE.md<br/>guia + historico.jsonl"]
        HARNESS["harness em Go<br/>cmd/oracle-capture + cenários<br/>+ alvo do Makefile"]
        WF["workflow do GitHub<br/>com os segredos"]
    end

    OLD[("Sistema antigo<br/>o oráculo")]
    NEW[("Sistema novo")]

    REPO ==>|claude plugin install| CC
    HOOK -.->|lembra| CC
    CC -->|"1. oracle-setup escreve"| PROJ
    CC -->|"2. oracle-runner lê a ficha e dispara"| WF
    WF --> HARNESS
    HARNESS -->|mesmo pedido| OLD
    HARNESS -->|mesmo pedido| NEW
    HARNESS -->|"3. resultado JSON"| CC
    CC -->|"4. report-whatsapp grava a rodada"| GUIDE
```

### 2. Pipeline deste repositório: do código à instalação

Toda mudança passa por PR, pela CI em três sistemas e duas versões de Python, e só então vira versão
publicada. A instalação lê a versão do `marketplace.json`.

```mermaid
flowchart LR
    BR["branch + commit"] --> PR["Pull request<br/>com checklist"]
    PR --> CI{"CI (ci.yml)"}
    CI --> T["testes unitários<br/>Ubuntu, Windows, macOS<br/>x Python 3.10 e 3.13"]
    CI --> V["claude plugin validate<br/>marketplace e plugin"]
    T --> SCAN["varredura de dados privados<br/>regras genéricas + lista secreta DENYLIST"]
    SCAN & V --> OK{"tudo verde?"}
    OK -- não --> BR
    OK -- sim --> MERGE["merge na main"]
    MERGE --> TAG["tag vX.Y.Z<br/>+ release com o CHANGELOG"]
    TAG --> UPD["claude plugin marketplace update plugin-oracle-test<br/>claude plugin update plugin-oracle-test@plugin-oracle-test"]
    UPD --> RELOAD["/reload-plugins<br/>na sessão aberta"]
```

A versão em `plugin.json` e em `marketplace.json` precisa ser igual à primeira entrada do `CHANGELOG.md`:
um teste falha se não for.

### 3. Preparar um projeto (`/plugin-oracle-test:oracle-setup`)

Cada passo de script pode rodar de novo sem estragar nada: o que já está feito fica como está, a quebra de
linha de cada arquivo (LF ou CRLF) é mantida, e um formato desconhecido é recusado sem mexer no arquivo.

```mermaid
flowchart TD
    A(["Pedido: prepara o projeto para o oracle"]) --> B{"git status limpo?"}
    B -- não --> B1["para e pergunta o que fazer<br/>com as mudanças"]
    B -- sim --> C["branch nova a partir da<br/>principal atualizada"]
    C --> D["detect_harness.py<br/>flags pelo go run -h real, grupos de testes,<br/>endpoints, contrato do make, workflows"]
    D --> E{"contrato mínimo?<br/>--filter, --json-file, --summary-file"}
    E -- não --> E1["lista o que falta e para"]
    E -- sim --> F["junta os dados do projeto<br/>nome, versão do sistema antigo, variáveis,<br/>regra de rodada local, workflow, nomes dos grupos"]
    F --> Q1[/"Os dados estão certos?"/]
    Q1 -- Corrigir --> F
    Q1 -- Sim --> G["prepare_project.py config<br/>escreve oracle-test.yml"]
    G --> H["prepare_project.py makefile<br/>ORACLE_JSON_FILE e ORACLE_ARGS no alvo"]
    H --> I["prepare_project.py filter<br/>filtro por lista de endpoints + teste"]
    I --> I1{"teste do filtro passa<br/>e gofmt limpo?"}
    I1 -- não --> I2["desfaz o passo e avisa"]
    I1 -- sim --> J["guia do projeto a partir do modelo<br/>+ prepare_project.py history"]
    I2 --> J
    J --> K["procura versões antigas<br/>do sistema antigo citadas como atuais"]
    K --> Q2[/"Trocar para a versão atual?"/]
    Q2 --> L["checagem offline do projeto<br/>(sem rede)"]
    L --> Q3[/"Abrir o PR com estas mudanças?"/]
    Q3 -- Não --> M1(["fica só na branch"])
    Q3 -- Sim --> M["commit + push + PR com checklist"]
    M --> M2(["link do PR para a pessoa<br/>o merge é dela"])
```

O que cada passo escreve no projeto:

| Passo | Arquivo | O que muda |
|---|---|---|
| `config` | `oracle-test.yml` | a ficha: harness, versão do sistema antigo, alvo do make, nomes das variáveis obrigatórias, rodada local permitida ou não, workflow do GitHub, guia, documentos, nomes simples dos grupos |
| `makefile` | `Makefile` | o alvo da rodada viva aceita `ORACLE_JSON_FILE` (vira `--json-file`) e `ORACLE_ARGS` (flags extras); sem elas, o comando é o mesmo de antes |
| `filter` | `cmd/oracle-capture/*.go` | `--filter` aceita lista separada por vírgula e `"MÉTODO /caminho"` com `{id}`; texto do `-h` e `filter_test.go` |
| guia | `docs/oracle/ORACLE.md` | rotas, dados de teste, regras de comparação, restrições, com a fonte de cada regra |
| `history` | `docs/oracle/historico.jsonl` | vazio ou importado do histórico antigo |

### 4. Antes da rodada: as perguntas (`/plugin-oracle-test:oracle-runner`)

Nada roda sem a entrevista e sem a resposta final **"Disparar"**, mesmo que o pedido tenha sido "roda".
Cada pergunta diz por que importa, e a opção recomendada vem primeiro.

```mermaid
flowchart TD
    S(["Pedido: roda o oracle"]) --> P0["junta em silêncio: ficha, guia, detecção,<br/>última rodada completa, hora local,<br/>credenciais (só os nomes)"]
    P0 --> R1

    subgraph R1["1ª rodada de perguntas"]
        direction TB
        Q1[/"Onde rodar?<br/>GitHub ou esta máquina (se o projeto permitir)"/]
        Q2[/"De onde vêm os testes?<br/>cenários, roteiro, lista de endpoints, massa de dados"/]
        Q3[/"Quais endpoints testar?<br/>todos ou alguns, com o número de testes"/]
        Q4[/"Enviar o resultado por WhatsApp?"/]
    end

    R1 --> W{"escolheu roteiro,<br/>lista ou massa?"}
    W -- sim --> R2[/"Onde eles estão?<br/>arquivo do repositório ou link"/]
    R2 --> R2a["lê só a estrutura e os ids<br/>nunca segredo nem dado pessoal<br/>teste novo só com OK"]
    W -- não --> R3
    R2a --> R3

    subgraph R3["2ª rodada (só o que importa)"]
        direction TB
        Q5[/"Repetir cada pedido duas vezes<br/>no sistema antigo?"/]
        Q6[/"A versão do sistema antigo<br/>no ambiente de teste é a da ficha?"/]
        Q7[/"Dados de teste: padrão ou outro id?"/]
        Q8[/"Marcar como falha se houver diferença?"/]
    end

    R3 --> F{"filtro"}
    F -- todos --> F0["sem filtro"]
    F -- "alguns, runner filtra por endpoint" --> F1["--filter com os endpoints<br/>separados por vírgula"]
    F -- "alguns, runner não filtra" --> F2["roda tudo; o report guarda<br/>só os endpoints escolhidos"]
    F0 & F1 & F2 --> C[/"Resumo + comando sem segredo<br/>Disparar agora?"/]
    C -- Ajustar --> R1
    C -- Cancelar --> X(["nada roda"])
    C -- Disparar --> RUN(["rodada viva"])
```

### 5. A rodada pelo GitHub, passo a passo

As credenciais ficam só nos segredos do repositório. O plugin nunca preenche um campo de credencial do
workflow e nunca mostra um valor.

```mermaid
sequenceDiagram
    autonumber
    actor P as Pessoa
    participant C as Claude Code + plugin
    participant G as GitHub (gh)
    participant W as Workflow da rodada
    participant R as Runner (harness do projeto)
    participant A as Sistema antigo
    participant N as Sistema novo

    P->>C: "roda o oracle"
    C->>P: perguntas + resumo + "Disparar agora?"
    P->>C: Disparar
    C->>G: gh workflow run (filtro, repetição, falha na diferença, ids de teste)
    Note over C: hook: lembra de acompanhar e fazer o report
    G->>W: inicia na branch principal
    W->>W: lê os segredos do repositório
    W->>R: go run -tags oracle ./cmd/oracle-capture
    loop cada cenário (ou cada lote, num job próprio)
        R->>A: pedido (e de novo, se pediu repetição)
        R->>N: o mesmo pedido
        R->>R: compara status, headers e corpo
    end
    R->>W: resultado JSON + resumo
    W->>G: artefato com o JSON (com lotes: o job final junta os relatórios antes)
    C->>G: gh run watch, depois gh run download
    C->>C: report_whatsapp.py (todos os números)
    C->>P: resumo em 4 frases + texto do grupo
    P->>P: cola no grupo, se quiser
```

**Rodada em lotes.** Um projeto pode dividir a rodada em lotes para caber no tempo limite de cada job do
GitHub: um job conta os testes e divide em lotes, cada lote roda num job próprio (com login próprio no
começo e o seu tempo limite, alguns ao mesmo tempo), e um job final junta os relatórios num só. O artefato
final tem o mesmo nome e o mesmo formato, então o plugin e o report não mudam. A rodada inteira demora mais
que um lote. Se um lote falhar sem relatório, o job final junta os que chegaram e falha avisando quantos
chegaram; o Claude diz quais lotes faltam e que o report é parcial.

Numa máquina onde o projeto permite rodada local, o caminho é o mesmo, mas o Claude chama o alvo do make
com `ORACLE_JSON_FILE` apontando para a pasta temporária do sistema (o JSON tem valores de resposta e nunca
fica no projeto), depois de conferir que as variáveis de credencial existem.

### 6. Depois da rodada: o report

```mermaid
flowchart LR
    J["JSON da rodada<br/>(artefato ou pasta temporária)"] --> N["notas em linguagem simples<br/>para o que ainda difere<br/>(escritas pelo Claude)"]
    J --> S["report_whatsapp.py"]
    N --> S
    H[("historico.jsonl")] --> S
    S --> CHK{"termo técnico<br/>no texto?"}
    CHK -- sim --> N
    CHK -- não --> T["texto do grupo<br/>até 20 linhas"]
    S -->|"rodada completa: acrescenta uma linha"| H
    T --> Q[/"Enviar o resultado por WhatsApp?"/]
    Q -- Sim --> CB["copy_clipboard.py<br/>copia; a pessoa cola no grupo"]
    Q -- Não --> CHAT["só o resumo no chat"]
```

- Todos os números vêm do script; ninguém digita um número à mão.
- Rodada com filtro é parcial: ela aparece como parcial e não entra no "comparado com a última vez".
- O plugin nunca envia mensagem: ele monta o texto e, se a pessoa quiser, copia.

### 7. O lembrete automático (hook)

> Removido na 2.5.0 (custo de token): não há mais hook; as skills só rodam por `/plugin-oracle-test:<skill>`.

```mermaid
flowchart TD
    E(["comando Bash terminou"]) --> F{"tem oracle-test.yml<br/>nesta pasta ou acima,<br/>até a raiz do git?"}
    F -- não --> Z(["silêncio"])
    F -- sim --> O{"report_reminder: false?"}
    O -- sim --> Z
    O -- não --> Q["ignora texto entre aspas<br/>e olha cada comando encadeado"]
    Q --> D{"dispara o workflow<br/>da rodada?"}
    D -- sim --> CI["lembrete: acompanhar,<br/>baixar o resultado e fazer o report"]
    D -- não --> L{"make do alvo da rodada<br/>ou go run do runner,<br/>sem -h / -n?"}
    L -- não --> Z
    L -- "sim, em segundo plano" --> LATER["lembrete: report quando terminar"]
    L -- sim --> NOW["lembrete: report agora"]
```

O hook nunca falha o comando: qualquer erro termina em silêncio.

### 8. Diagramas interativos (Archify)

A pasta [`docs/arquitetura/`](docs/arquitetura/) tem os mesmos fluxos em versão detalhada, feitos com o
Archify. Cada diagrama tem três arquivos: a especificação (`.json`, a fonte), a página interativa
(`.html`, com zoom, busca, foco por parte, tema claro ou escuro e exportação em PNG ou SVG) e uma prévia
(`.png`). Para usar a página, baixe o `.html` e abra no navegador; o GitHub mostra só o código dela.

| Diagrama | O que mostra | Página | Fonte |
|---|---|---|---|
| Visão geral | o que mora no plugin, no projeto e fora dele, e como se ligam | [visao-geral.html](docs/arquitetura/visao-geral.html) | [json](docs/arquitetura/visao-geral.architecture.json) |
| Publicação | branch, PR, checagens da CI, merge, tag, release e atualização | [publicacao.html](docs/arquitetura/publicacao.html) | [json](docs/arquitetura/publicacao.workflow.json) |
| Preparar o projeto | os passos do `oracle-setup`, as três perguntas e onde ele para | [preparar-projeto.html](docs/arquitetura/preparar-projeto.html) | [json](docs/arquitetura/preparar-projeto.workflow.json) |
| Entrevista e rodada | as perguntas do `oracle-runner`, o Disparar e o resultado | [entrevista-rodada.html](docs/arquitetura/entrevista-rodada.html) | [json](docs/arquitetura/entrevista-rodada.workflow.json) |
| Rodada pelo GitHub | a sequência de mensagens entre pessoa, Claude, GitHub, runner e os dois sistemas | [rodada-github.html](docs/arquitetura/rodada-github.html) | [json](docs/arquitetura/rodada-github.sequence.json) |

![Visão geral](docs/arquitetura/visao-geral.png)

![Preparar o projeto](docs/arquitetura/preparar-projeto.png)

![Entrevista e rodada](docs/arquitetura/entrevista-rodada.png)

![Rodada pelo GitHub](docs/arquitetura/rodada-github.png)

![Publicação](docs/arquitetura/publicacao.png)

As prévias são capturas de tela da página e podem cortar a parte de baixo dos diagramas mais altos; a
página `.html` mostra tudo. Os botões e menus da página ficam em inglês, porque o Archify só traduz a
interface para inglês e chinês; o conteúdo dos diagramas está em português.

## Documentação

- [Manual de uso](docs/MANUAL-DE-USO.md): instalar, configurar, rodar e ler o report.
- [Manual de funcionamento](docs/MANUAL-DE-FUNCIONAMENTO.md): como as peças funcionam por dentro.
- [CHANGELOG](CHANGELOG.md).

## Atualizar e desinstalar

Atualizar (depois abra uma sessão nova):

```
claude plugin marketplace update plugin-oracle-test
claude plugin update plugin-oracle-test@plugin-oracle-test
```

Desinstalar:

```
claude plugin uninstall plugin-oracle-test@plugin-oracle-test
claude plugin marketplace remove plugin-oracle-test
```

O `oracle-test.yml`, o guia e o histórico que o plugin escreveu ficam nos seus projetos; apague você mesmo se
quiser.

## Nome antigo: oracle-test

Até a versão 2.3.3 este plugin se chamava `oracle-test`, instalado pelo marketplace `luke-oracle`. Se você instalou
com esse nome, tire a instalação antiga e instale de novo com os comandos acima:

```
claude plugin uninstall oracle-test@luke-oracle
claude plugin marketplace remove luke-oracle
```

As skills são as mesmas; só o nome do plugin mudou, então agora aparecem como `plugin-oracle-test:oracle-setup`,
`plugin-oracle-test:oracle-runner` e `plugin-oracle-test:report-whatsapp`. O `oracle-test.yml` dos seus projetos
continua valendo.

## Limites

- O plugin não traz o harness: sem o runner `cmd/oracle-capture` (com `--filter`, `--json-file` e
  `--summary-file`) e os cenários, ele diz o que falta e para.
- Nada roda sem a entrevista e sem a resposta final "Disparar".
- Rodada com filtro é parcial: aparece como parcial e não entra no "comparado com a última vez".
- Na rodada em lotes pelo GitHub, um lote sem relatório deixa o report parcial.

As [notas de release](https://github.com/lukeware-hub/plugin-oracle-test/releases) e o [CHANGELOG](CHANGELOG.md)
dizem o que mudou em cada versão.

## Privacidade e segurança

- As credenciais da rodada viva ficam no ambiente ou nos segredos do repositório, nunca em arquivo nem no chat. O
  plugin nunca preenche um campo de credencial do workflow e nunca mostra um valor.
- O JSON da rodada local vai para a pasta temporária do sistema e nunca fica no projeto.
- O plugin nunca envia mensagem: ele monta o texto do report e, se você quiser, copia para colar no grupo.
- O `oracle-setup` só abre o PR com o seu OK; o merge fica com você.

## Desenvolver e testar

```bash
python -I -m unittest discover -s tests -t tests
claude plugin validate . && claude plugin validate plugins/oracle-test
```

A CI roda os testes no Ubuntu, Windows e macOS, com Python 3.10 e 3.13, e valida o marketplace e o plugin.

## Licença

MIT. Veja [LICENSE](LICENSE).
