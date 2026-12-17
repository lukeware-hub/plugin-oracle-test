# Manual de funcionamento: plugin `oracle-test`

## 1. Visão geral

```text
 Pedido em português
        │
        ▼
 oracle-setup ──► oracle-test.yml, guia, histórico,   detect_harness.py + prepare_project.py
                  Makefile, filtro, PR (com OK)
        │                                               (flags, categorias, contrato do make)
        ▼
 oracle-runner ──► harness do projeto (cmd/oracle-capture)
        │            chama o sistema antigo e o novo com o mesmo pedido
        ▼
 JSON da rodada (pasta temporária)
        │
        ▼
 hook_after_oracle.py ──lembra──► report-whatsapp ──► report_whatsapp.py (números e texto)
                                                    └► copy_clipboard.py
                                                    └► report.history (versionado)
```

O plugin só traz instruções e scripts de apoio. O teste de verdade (runner, comparador e cenários) é do
projeto e passa por revisão como qualquer código.

## 2. Peças

| Peça | Papel |
|---|---|
| `skills/oracle-setup` | Prepara o projeto em ordem: branch, detecção, dados, `oracle-test.yml`, Makefile, filtro, guia, histórico, versão e PR (só com o "Sim") |
| `skills/oracle-runner` | Processo geral: cenários, checagem offline, guardas de segurança, credenciais, rodada viva, classes de diferença |
| `skills/report-whatsapp` | Notas em linguagem simples, report e resumo no chat |
| `scripts/run-py.sh` | Acha um Python 3.10+ (`python3`, `python` ou `py -3`) e roda o script em modo isolado |
| `scripts/_common.py` | Saída em UTF-8, fuso com plano B, leitura validada do JSON, busca da config |
| `scripts/prepare_project.py` | Passos que podem rodar de novo: `config`, `makefile`, `filter` (modelos em `templates/runner/`) e `history`; mantém a quebra de linha de cada arquivo e recusa formato desconhecido |
| `scripts/detect_harness.py` | Flags pelo `go run -h` real, categorias, contrato do Makefile, `.gitignore` |
| `scripts/report_whatsapp.py` | Calcula os números, grava o histórico e monta o texto; recusa termos técnicos |
| `scripts/copy_clipboard.py` | Copia no Windows (PowerShell), no macOS (`pbcopy`) e no Linux (`wl-copy`, `xclip`, `xsel`) |
| `scripts/hook_after_oracle.py` | Lembra do report depois de uma rodada viva |
| `templates/` | Modelos de `oracle-test.yml` e do guia do projeto |
| `schema/oracle-test.schema.json` | Formato da config |

## 3. O contrato com o projeto

O projeto entrega:
- o runner, que responde a `-h` e tem `--filter`, `--json-file` e `--summary-file`;
- o JSON da rodada com `generated_at`, `totals` e `scenarios`, no formato do `--json-file` do runner;
- de preferência, um alvo `make` que aceite `ORACLE_FILTER`, `ORACLE_JSON_FILE` e `ORACLE_ARGS`.
  Sem isso, a config guarda o comando direto em `live.command`;
- de preferência, um `--filter` que aceite uma lista separada por vírgula e endpoints `"MÉTODO /caminho"`
  com `{id}` no lugar do id, e que diga isso no texto de ajuda (`-h`). A detecção lê esse texto
  (`filter_supports_endpoints`). Sem isso, a rodada roda todos os testes e o report guarda só os endpoints
  escolhidos (`--endpoint` com `--scenarios`), marcando a rodada como parcial.

A detecção também lista os endpoints dos cenários (`endpoints`): método, caminho do sistema antigo e do
novo, número de testes e o termo de filtro de cada um. É dessa lista que saem as opções da pergunta
"Quais endpoints testar?".

Diferenças entre projetos (nome da flag de atestado, `--var`, categorias) são descobertas, não escritas no plugin.

## 4. Caminho de uma rodada

1. O runner lê a config, o guia do projeto e confere a versão do sistema antigo (`legacy.commit` contra `git rev-parse`).
2. Checagem offline (`harness.offline`): valida todos os cenários sem rede.
3. Credenciais: só confere se as variáveis de `live.env_required` existem. Se faltar alguma, para.
4. Rodada viva: o JSON vai para uma pasta temporária, porque ele contém valores de resposta.
5. O hook vê o comando e pede o report.
6. O report lê o JSON, grava uma linha de contagens no histórico e monta o texto.

## 5. O report

- Até 20 linhas não vazias. Mostra no máximo 5 itens do que ainda difere; o resto vira "+ N outros".
- Cada teste aparece pelo nome do cenário ou por uma nota escrita pelo Claude, nunca pelo id.
- O script recusa (código 3) MATCH, paridade, p.p., ADR, three-way, known_diff, nomes de flag e pares de status HTTP.
- Porcentagem arredondada para cima a partir da metade. Entre 99% e 100% ela tem uma casa decimal e é
  cortada, não arredondada, para 99,96% nunca virar 100%.
- O histórico só cresce: uma linha por rodada (`generated_at`), no mesmo formato da versão 1.

## 6. O hook

> Removido na 2.5.0 (custo de token): não há mais hook; as skills só rodam por `/plugin-oracle-test:<skill>`.

- Roda depois de todo comando Bash, com sucesso ou com falha, e termina em milissegundos.
- Procura `oracle-test.yml` subindo as pastas até a raiz do git. Sem config, fica em silêncio.
- Divide o comando por `&&`, `||`, `;`, `|` e quebras de linha e olha cada parte sozinha.
- Reage a `make <alvo>` (padrão `oracle-diff` ou `live.make_target`) e a `go run ... oracle-capture`.
  Ignora ajuda (`-h`) e simulação (`make -n`).
- Nunca falha o comando: qualquer erro termina sem saída e com código 0. Sem Python, também fica em silêncio.
- No Windows, o Claude Code roda o hook no Git Bash. Sem o Git Bash ele usa o PowerShell, e aí o hook
  (que chama `sh`) não roda.

## 7. Segurança

- Nenhum segredo na config, nos comandos, nos arquivos ou no chat. O plugin só confere se a variável existe.
- O JSON da rodada fica fora do projeto. No projeto só ficam o histórico (contagens) e o último report (sem valores).
- Este repositório é público. A CI roda uma varredura de termos privados com um segredo (`DENYLIST`), além
  de regras genéricas: URL fora de `example.com`, e-mail, número de documento, UUID fora dos testes.

## 8. Limites

- Sem o harness no projeto, o plugin não roda: ele não escreve nem copia o runner.
- Um resultado igual é evidência da rodada, não aprovação.
- Sem rodada viva a partir de uma máquina cujo projeto proíba chamar o sistema antigo (veja o guia do projeto).
