# Progresso do Crepúsculo

| Data | Tarefa | Situação | Registro integrado | Observação |
|---|---|---|---|---|
| 28/11/2026 | S0, linha de base visual | integrada | `1a589c0` | Integração e encerramento informados pelo coordenador; base inicial `3e43a843b324490e1964ac2c9770aa1dad9d0c45`. |
| 29/11/2026 | S2, arquivamento do pacote | em revisão | Não | Autorizada pelo dono em 28/11/2026; base limpa `1a589c0`. Validação independente aguarda aval do coordenador. |

## Decisões do dono em 28/11/2026

- O mestre HTML está indisponível e não será arquivado.
- S2 arquivará somente a especificação, o roteiro e o atlas em `docs/crepusculo/`. Não será criado `docs/historico/crepusculo/`.
- Em S2, as citações normativas ao mestre serão preservadas com nota curta de que o mestre ficou fora do arquivamento e de que os estudos históricos restantes estão no atlas, marcados como históricos.
- S7 usará o rótulo "no projeto" até o dono informar que o contrato da C5 foi integrado.
- O ramo `agente/mockup-coordenadores` será preservado, sem integração ou remoção.

## Registro da S0

- A linha de base visual e a tabela dos nove modelos estão em `docs/crepusculo/linha-de-base.md`.
- Referência reprodutível principal: `JANGADA_PATH="$PWD" bash testes/verificar.sh </dev/null`, fora do isolamento, no HEAD `6bdaa091388a234180d87d3056fee3f88da5cbc6`. O processo e `.jangada/s0-fora-medicao.rc` confirmam código `0`; o log íntegro `.jangada/s0-fora-medicao.log` tem 1026 linhas e termina com `todos os testes do Shell passaram`. A tabela por etapa e os números de linha estão em `linha-de-base.md`. As capacidades `bwrap`, `sem-rede`, `shellcheck`, `jq` e `zsh` estavam disponíveis. Os 242 testes Qt passaram.
- Essa medição foi feita com `progresso.md` como única alteração sem commit; nenhum executável diferia da base `3e43a84`. Ela é a referência atual. A medição externa anterior passou, mas perdeu o retorno no reinício do servidor e fica apenas como histórico limitado.
- As tentativas locais no isolamento tiveram sinais de sobreposição, NUL observado e retorno gravado durante escrita. Os logs permanecem em `.jangada/`, excluídos pelo `info/exclude` local; não são tratados como execução limpa.
- O apoio agy recebeu apenas o primeiro log local e `testes/verificar.sh`. A contribuição foi conferida contra essas fontes e ajudou a separar etapas, falhas, pulos e ausências. A integridade incerta do log foi preservada como limitação do apoio.
- A S0 foi integrada e encerrada em `1a589c070e9e5feb7ea1ea25be000a0ebdbc9cd6`, conforme informação do coordenador recebida na S2.

## Registro da S2

- Arquivados somente especificação, roteiro e atlas, conforme o [índice](README.md).
- O atlas permanece idêntico ao original. Os dois Markdown receberam apenas a nota de arquivamento autorizada.
- Esta tarefa não autoriza as demais tarefas do roteiro. A S2 está em revisão, sem integração.
- A validação independente depende do aval do coordenador; a integração exige confirmação humana do dono.
