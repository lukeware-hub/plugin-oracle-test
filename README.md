# plugin-oracle-test

> **Pré-requisito:** o projeto precisa ter o harness do teste oráculo: o runner em Go `cmd/oracle-capture`
> (com `--filter`, `--json-file` e `--summary-file`) e os cenários em YAML. O plugin não traz esse código.
> Ele monta, roda e relata o teste usando o harness do próprio projeto.

Plugin do Claude Code para o **teste oráculo**. O teste manda os mesmos pedidos ao sistema antigo e ao
sistema novo que vai substituí-lo e compara as respostas. Se o novo responde igual, ele já faz o mesmo
que o antigo. O sistema antigo é a referência (o "oráculo"): ninguém escreve a resposta esperada à mão.

Ele funciona em qualquer projeto com o harness. Tudo o que é do projeto (URLs, versão do sistema
antigo, categorias, nomes simples para o report) fica num arquivo `oracle-test.yml` na raiz do próprio
projeto.

## O que vem no plugin

| Skill | Para que serve |
|---|---|
| `/oracle-test:oracle-setup` | Prepara o projeto inteiro: `oracle-test.yml`, guia, histórico, contrato do Makefile, filtro por endpoint, versão do sistema antigo e, com o seu OK, o PR |
| `/oracle-test:oracle-runner` | Monta cenários, roda a checagem offline e a rodada viva, e classifica as diferenças |
| `/oracle-test:report-whatsapp` | Gera um resumo curto no chat e um report simples para colar no grupo |

Um lembrete automático (hook) pede o report depois de cada rodada viva.

## Instalar

```bash
claude plugin marketplace add lukeware-hub/plugin-oracle-test
claude plugin install oracle-test@luke-oracle
```

Depois, dentro do projeto, peça: "prepara o projeto para o oracle".

Precisa de: Claude Code, Go, Python 3.10 ou mais novo e Git. No Windows, o Git Bash, que já vem com o
Git for Windows.

## Documentação

- [Manual de uso](docs/MANUAL-DE-USO.md): instalar, configurar, rodar e ler o report.
- [Manual de funcionamento](docs/MANUAL-DE-FUNCIONAMENTO.md): como as peças funcionam por dentro.
- [CHANGELOG](CHANGELOG.md).

## Desenvolver

```bash
python -I -m unittest discover -s tests -t tests
claude plugin validate . && claude plugin validate plugins/oracle-test
```

Licença: [MIT](LICENSE).
