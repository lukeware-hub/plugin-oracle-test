# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/). Versões: [SemVer](https://semver.org/lang/pt-BR/).

## [2.6.0] - 2026-12-17

### Adicionado
- Bloco opcional `stage` no `oracle-test.yml` (`files`: glob de arquivos de etapa; `health`: URL da versão publicada), para quando outro fluxo registra a etapa oracle em arquivos. Sem o bloco, nada muda.
- `scripts/migration_stage.py`: lista as unidades desses arquivos em `awaiting` ou `running` e grava `running`, `ok` ou `fail` com a evidência (resumo, paridade, ADR, link da execução). `ok` exige paridade 100% ou `known_diff` com ADR.
- `oracle-runner` usa essas unidades na rodada, confere massa e versão antes de rodar e fecha cada unidade.

## [2.5.0] - 2026-12-17

### Alterado
- Custo de token: as 3 skills usam `disable-model-invocation: true` e descrições de uma linha; só rodam quando chamadas com `/plugin-oracle-test:<skill>` e não entram no contexto de sessões novas.
- Uma skill não carrega mais outra: o runner pede ao usuário para digitar `/plugin-oracle-test:oracle-setup` ou `/plugin-oracle-test:report-whatsapp`.
- `oracle-runner` lê só as linhas necessárias do guia (`grep -n`/`sed -n`), não o guia e `docs` inteiros.

### Removido
- Hook `PostToolUse`/`PostToolUseFailure` (`hook_after_oracle.py`), que rodava em todo comando Bash de toda sessão.

## [2.4.0] - 2026-12-04

### Alterado
- Marketplace e plugin renomeados para `plugin-oracle-test` (antes `luke-oracle` e `oracle-test`). Instale com `claude plugin install plugin-oracle-test@plugin-oracle-test`; as skills agora aparecem como `plugin-oracle-test:<skill>`.
- README reescrito (EN e pt-BR).

## [2.3.3] - 2026-12-04

### Documentação
- `oracle-runner`, README e manual de uso explicam a rodada em lotes pelo GitHub: um job lista os lotes, um
  job por lote (login próprio e tempo limite próprio) e um job final que junta os relatórios no mesmo
  artefato. A rodada demora mais no total; um lote sem relatório deixa o report parcial, e o Claude diz
  quais lotes faltam. Nenhuma mudança de código: o artefato final mantém nome e formato.

## [2.3.2] - 2026-12-03

### Documentação
- README com a seção Arquitetura: sete diagramas em Mermaid (visão geral do que mora no plugin e no projeto,
  pipeline de publicação, preparação do projeto, perguntas antes da rodada, rodada pelo GitHub passo a
  passo, report e lembrete automático) e a tabela do que cada passo da preparação escreve no projeto.
- `docs/arquitetura/` com cinco diagramas interativos feitos com o Archify (visão geral, publicação,
  preparar o projeto, entrevista e rodada, rodada pelo GitHub): especificação `.json`, página `.html` e
  prévia `.png`, ligados no README. Cada diagrama marca o começo e o fim do fluxo (nós Início e Fim).

## [2.3.1] - 2026-12-03

### Corrigido
- O lembrete automático não confunde mais texto entre aspas com um comando: um prompt ou uma lista de
  ferramentas que cita a rodada viva ou o disparo do workflow não gera aviso falso.
- `oracle-setup` lista em `env_required` só as variáveis sem as quais a rodada viva não roda (credenciais de
  cada lado e URL de autenticação sem padrão), não os ajustes opcionais. Achado do reteste em cópia limpa.

## [2.3.0] - 2026-12-03

### Adicionado
- `oracle-setup` prepara o projeto inteiro, numa branch nova: `oracle-test.yml`, guia do projeto a partir do
  modelo, histórico das rodadas, contrato do Makefile (`ORACLE_JSON_FILE` e `ORACLE_ARGS`), filtro do runner
  por lista de endpoints com o teste dele, troca da versão do sistema antigo (com OK) e, depois de
  "Abrir o PR com estas mudanças?", commit, push e PR com checklist. Nunca faz merge.
- `prepare_project.py` com os passos `config`, `makefile`, `filter` e `history`. Cada passo pode rodar de novo
  sem mudar o que já está feito, mantém a quebra de linha de cada arquivo (LF ou CRLF) e recusa um formato
  que não conhece, sem mexer no arquivo.
- Modelos do filtro por endpoint em `templates/runner/`.

### Mudou
- `join_offset` passou para `_common.py`, usado pelo report e pela preparação.

## [2.2.0] - 2026-12-03

### Adicionado
- Novas perguntas antes da rodada: de onde vêm os testes (cenários do projeto, roteiro, lista de endpoints ou
  massa de dados), onde eles estão, quais endpoints testar e se o resultado vai por WhatsApp. A entrevista
  explica que a rodada compara dois sistemas, o antigo e o novo, nos endpoints escolhidos.
- A detecção lista os endpoints dos cenários (`endpoints`: método, caminho antigo e novo, número de testes e
  termo de filtro) e diz se o `--filter` do runner aceita endpoints (`filter_supports_endpoints`).
- Report: `--endpoint "MÉTODO /caminho"` com `--scenarios` guarda só os testes desses endpoints e refaz as
  contas, para runners que não filtram por endpoint. A rodada fica marcada como parcial.
- Sem WhatsApp, o report ainda roda (números e histórico), mas não copia nem mostra o texto do grupo.

## [2.1.0] - 2026-12-03

### Adicionado
- Entrevista obrigatória antes de qualquer rodada viva: onde rodar, quais testes, repetir no sistema antigo,
  versão do sistema antigo, dados de teste e parar com erro, e no fim um "Disparar agora?". Nada roda sem o
  "Disparar", mesmo que o pedido tenha sido "roda".
- Rodada pelo GitHub Actions (`live.ci`): dispara o workflow sem nunca preencher campo de credencial,
  acompanha a execução, baixa o resultado e gera o report com o link da execução.
- `live.local_allowed`: a opção "Esta máquina" só aparece quando o projeto permite.
- A detecção lista os workflows do projeto que rodam o runner (campos, artefato e arquivo de resultado) e
  separa os campos de credencial, que nunca são usados.
- O lembrete automático também reage ao disparo do workflow (`gh workflow run`).

## [2.0.0] - 2026-12-03

Primeira versão pública. Ela substitui a 1.0.0, que era distribuída como pasta e só servia a um projeto.

### Mudou
- O plugin não guarda mais nada de um projeto. Cada projeto declara o que é seu em `oracle-test.yml`.
- O report do grupo foi reescrito para qualquer pessoa entender: até 20 linhas, sem termos técnicos, com o
  que é o teste, o resultado, a comparação com a última vez, o que ainda difere e o próximo passo. O script
  recusa termos técnicos (código de saída 3).
- O resumo no chat depois da rodada tem quatro frases: o que rodou, o resultado, o que significa e o próximo passo.
- Flags e categorias do runner são descobertas no projeto (`go run ... -h` e o arquivo de cenários).
- O histórico das rodadas passa a ser versionado no projeto (`report.history`); o antigo é importado com
  `--import-history`.
- A skill de domínio de um projeto saiu do plugin. As regras de domínio ficam no guia do projeto (`guide`).
- O gerador do plugin saiu: o repositório é a fonte.

### Corrigido
- O report quebrava no Windows: saída com emoji num pipe (`cp1252`) e fuso sem o pacote `tzdata`.
- O report não achava o resultado da rodada: o JSON agora é gravado sempre, numa pasta temporária.
- A cópia para a área de transferência usava o caminho errado e só existia no macOS.
- A versão do sistema antigo estava fixa no texto. Agora vem da config e é conferida com `git`.
- A orientação de credenciais deixava o segredo no histórico da conversa.
- A conta do `gh` estava fixa.
- O lembrete falhava com comandos encadeados e em subpastas, e não podia ser desligado.
- A rodada parcial era só um palpite pelo número de testes. Agora a skill informa `--scope`.

## [1.0.0] - 2026-11-30

Versão interna, distribuída como pasta compactada.
