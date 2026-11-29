# Progresso do Crepúsculo

| Data | Tarefa | Situação | Registro integrado | Observação |
|---|---|---|---|---|
| 28/11/2026 | S0, linha de base visual | integrada | `1a589c0` | Integração e encerramento informados pelo coordenador; base inicial `3e43a843b324490e1964ac2c9770aa1dad9d0c45`. |
| 29/11/2026 | S2, arquivamento do pacote | integrada | `9bde152` | Integração informada pelo coordenador; base limpa conferida antes da S1. |
| 29/11/2026 | S1, entrada de paleta pronta no Matugen | em revisão | Não | [Investigação](investigacao-matugen.md) com preservação dos doze papéis nos dois modos; aguarda conferência externa e aval para validar. |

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
- A S2 foi integrada, conforme informação do coordenador recebida na S1. A base limpa foi conferida em `9bde1520cbca55208eec23de7d23461db31285fe`.
- O arquivamento não autoriza implementar as demais tarefas do roteiro.

## Decisão do dono em 29/11/2026

- S1 autorizada com a resposta "Autorizado" à proposta de investigação. A escolha final do gerador permanece com o dono.

## Registro da S1

- O [relatório](investigacao-matugen.md) registra fontes oficiais, comandos, entradas, retornos e reprodução independente dos registros locais.
- `/usr/bin/matugen` 4.2.0 preservou as 24 cores com `json` e objetos `color`. Os nove modelos atuais passaram nos modos escuro e claro, sem marcadores residuais; `fichas.validar()` aceitou ambos sem reserva.
- O formato da seção 8.1 exige transposição para `colors.PAPEL.MODO.color` e definição explícita de `default`. No controle por cor, só a sonda RGB foi comparada e divergiu em 22 dos 24 valores. O hyprlock gerado tinha `path = Null`. Recomenda-se o caminho 1 da seção 8, pendente de decisão do dono.
- O apoio pesquisador Flash foi recebido e conferido. Sua pista de importação foi aproveitada; citações não localizadas, ano 2024 e sentido inverso da migração da wiki foram descartados.
- Uma única suíte isolada terminou com código `1`: sete falhas de barra ligadas a escrita recusada, quatro falhas Qt de soquete/prazo e cinco falhas de atualização com NETLINK recusado. Log íntegro de 1150 linhas e retorno estão em `.jangada/s1/suite-01/`; não houve repetição ou sobreposição.
- A S0 externa principal tinha código `0`, 1026 linhas e 242 testes Qt aprovados. O coordenador informou código `0` na suíte externa da cabeça anterior `8139703`. A conferência da cabeça corrigida está pendente.
- O diff fica restrito aos dois documentos. Nenhum gerador, modelo, paleta, teste versionado ou ferramenta instalada foi alterado.
- A r1 retornou `REVISAR`. O relatório registra a autorização pontual e o aceite das cópias redirecionadas, além do limite do controle por cor. A r2 aguarda aval do coordenador.
