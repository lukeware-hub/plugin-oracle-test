# Manual de uso: plugin `oracle-test`

## O que é

O teste oráculo prova que um sistema novo responde **igual** ao sistema antigo que ele vai substituir.
O teste manda o mesmo pedido aos dois e compara as respostas, campo por campo. O sistema antigo é a
referência; ninguém escreve a resposta esperada à mão.

O plugin ajuda o Claude Code a preparar, rodar e explicar esse teste em qualquer projeto que tenha o harness.

## Antes de começar

1. O projeto precisa ter o **harness**: o runner em Go `cmd/oracle-capture` e o arquivo de cenários (por
   padrão `tests/oracle/scenarios.yml`). O plugin confere isso e diz o que falta.
2. Tenha Go, Python 3.10 ou mais novo e Git. No Windows, o Git Bash (vem com o Git for Windows).
3. Para a rodada viva, as credenciais ficam **no ambiente**, nunca em arquivo nem no chat. Defina as
   variáveis no seu terminal (ou nos segredos do CI) antes de abrir o Claude Code.

## Instalar

```bash
claude plugin marketplace add lukeware-hub/plugin-oracle-test
claude plugin install plugin-oracle-test@plugin-oracle-test
```

## Configurar um projeto (uma vez)

Dentro do projeto, peça ao Claude: "prepara o projeto para o oracle" (ou `/plugin-oracle-test:oracle-setup`).
Ele trabalha numa branch nova, a partir da branch principal atualizada, e faz tudo em ordem:

1. Confere o harness e descobre as flags, os grupos de testes, os endpoints e o workflow do GitHub.
2. Junta os dados do projeto (nome, versão do sistema antigo, regras de rodada) e pergunta "Os dados estão
   certos?" antes de escrever.
3. Escreve o `oracle-test.yml` na raiz.
4. Ajusta o alvo `make` para aceitar `ORACLE_JSON_FILE` e `ORACLE_ARGS`. Sem essas variáveis, o comando
   fica igual ao de antes.
5. Deixa o filtro do runner aceitar uma lista de endpoints (`MÉTODO /caminho`) e cria o teste dele. Só mexe
   no código se ele tiver o formato conhecido; se não tiver, avisa e o report filtra por endpoint.
6. Escreve o guia do projeto (`docs/oracle/ORACLE.md`) a partir do modelo, só com o que o projeto mostra, e
   cria o histórico das rodadas.
7. Mostra onde o projeto ainda cita uma versão antiga do sistema antigo e troca só com o seu OK.
8. Roda a checagem offline, mostra o que mudou e pergunta **"Abrir o PR com estas mudanças?"**. Com o
   "Sim", faz o commit, o push e abre o PR com o checklist. O merge fica com você.

Cada passo pode rodar de novo sem estragar nada: o que já está feito fica como está.

## Usar no dia a dia

| Você quer | Peça assim |
|---|---|
| Checar os cenários sem rede | "roda a checagem offline do oracle" |
| Rodar só um grupo | "roda o oracle só dos testes de cálculo" |
| Rodar tudo | "roda a rodada completa do oracle" |
| Gerar o report do grupo | "gera o report do oracle" (o lembrete pede isso sozinho) |

## Antes de rodar: as perguntas

Antes de qualquer rodada viva, o Claude faz perguntas com opções, e a recomendada vem primeiro, com o motivo:

O objetivo de cada rodada é testar **dois sistemas**, o antigo e o novo, nos endpoints escolhidos, e
comparar as respostas. As perguntas são:

1. **Onde rodar:** no GitHub (workflow do projeto) ou nesta máquina. A segunda opção só aparece se o projeto
   permitir (`live.local_allowed`).
2. **De onde vêm os testes:** os cenários prontos do projeto, um roteiro, uma lista de endpoints ou uma massa
   de dados no ambiente de teste (pode marcar mais de um).
3. **Quais endpoints testar:** todos ou alguns, cada um com o número de testes. Em "Outro" dá para digitar
   mais endpoints (`MÉTODO /caminho`), um grupo de testes ou o id de um teste.
4. **Enviar o resultado por WhatsApp:** se sim, o Claude monta o texto e copia; ele nunca envia a mensagem
   sozinho, você cola no grupo. Se não, fica só o resumo no chat.
5. Se você escolheu roteiro, lista ou massa: **onde eles estão** (arquivo do repositório ou link). O Claude
   lê só a estrutura (rotas, campos, ids de teste), nunca copia segredo nem dado pessoal, mostra o que já tem
   teste e o que não tem, e só cria um teste novo com o seu OK.
6. **Repetir cada pedido duas vezes no sistema antigo:** separa o ruído do sistema antigo das diferenças
   reais, mas demora mais.
7. **Versão do sistema antigo** no ambiente de teste: confirmada ou não. Se não estiver confirmada, o report avisa.
8. Quando faz sentido: **dados de teste** (padrão ou outro id) e se a execução deve **parar com erro** quando
   houver diferença.

No fim, ele mostra o resumo e o comando, sem segredo nenhum, e pergunta **"Disparar agora?"**. Nada roda sem
essa resposta. No GitHub, ele nunca preenche campos de credencial: o workflow usa os segredos do repositório.

Se o workflow do projeto roda em lotes (um job por lote, para caber no tempo limite do GitHub), o Claude
avisa que a rodada tem vários jobs e demora mais no total. O resultado chega igual, num relatório só. Se
algum lote falhar sem relatório, ele diz quais faltam e que o report é parcial.

## O que você recebe depois da rodada

1. **Resumo no chat**, em quatro frases: o que rodou, o resultado, o que significa e o próximo passo.
2. **Report para o grupo**, pronto para colar (já copiado para a área de transferência quando possível):

```
🧪 *Teste de comparação · meu-servico*
_03/12/2026, 14:30_

*O que é:* enviamos os mesmos pedidos ao sistema antigo e ao novo e comparamos as respostas. Resposta igual = o novo já faz o mesmo que o antigo.

*Resultado de hoje*
✅ 377 de 391 testes com resposta igual (96%)
   • 330 com os valores calculados idênticos
   • 47 com o mesmo erro nos dois (pedido inválido, esperado)
⚠️ 12 com resposta diferente
❌ 2 não rodaram (problema de conexão ou de dado de teste)

*Comparado com a última vez (27/11)*
📈 Melhorou: 96% hoje, 92% antes · 11 testes novos

*O que ainda está diferente*
1. Simulação de produto: valor da parcela com casas decimais diferentes · correção em andamento
2. Consulta de proposta: campo de data ausente no novo · em análise
+ 10 outros no relatório completo

*Próximo passo:* corrigir os 12 casos e rodar de novo.
```

O histórico das rodadas fica em `docs/oracle/historico.jsonl` (ou no caminho de `report.history`) e é
versionado no projeto: o time inteiro vê a mesma evolução. Rodadas parciais (com filtro) não entram na comparação.

## Como ler o resultado

| No report | Quer dizer |
|---|---|
| Resposta igual | Os dois sistemas responderam a mesma coisa nesta rodada. É evidência, não aprovação: quem aprova é a pessoa responsável. |
| Mesmo erro nos dois | O pedido era inválido de propósito e os dois recusaram do mesmo jeito. Não prova valores calculados. |
| Resposta diferente | Algo não bate. Vira correção no sistema novo, ou diferença aceita com decisão registrada. |
| Não rodou | Falha de conexão, credencial ou dado de teste. Corrige-se o ambiente, não o sistema. |

## Desligar o lembrete

Ponha `report_reminder: false` na raiz do `oracle-test.yml`.

## Problemas comuns

| Sintoma | O que fazer |
|---|---|
| "go run -h não listou as flags" | Rode `go mod download` no projeto e tente de novo |
| "faltando" ao conferir as credenciais | Defina as variáveis no terminal e reabra o Claude Code. Nunca cole o valor no chat |
| Report com código de saída 3 | Uma nota tinha termo técnico; o Claude reescreve em linguagem simples |
| Hora do report em "UTC-03:00" | A máquina não tem dados de fuso (comum no Windows); a hora está certa, só o rótulo muda |
| Lembrete não aparece | Confira se o `oracle-test.yml` está na raiz e se `report_reminder` não está `false` |
