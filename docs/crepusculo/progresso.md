# Progresso do Crepúsculo

| Data | Tarefa | Situação | Registro integrado | Observação |
|---|---|---|---|---|
| 28/11/2026 | S0, linha de base visual | integrada | `1a589c0` | Integração e encerramento informados pelo coordenador; base inicial `3e43a843b324490e1964ac2c9770aa1dad9d0c45`. |
| 29/11/2026 | S2, arquivamento do pacote | integrada | `9bde152` | Integração informada pelo coordenador; base limpa conferida antes da S1. |
| 29/11/2026 | S1, entrada de paleta pronta no Matugen | integrada | `77b2527` | Integração informada pelo coordenador na abertura da S3; base limpa conferida. |
| 29/11/2026 | S3, paleta e testes de contraste | em revisão | Não | Paleta da seção 8.1 e testes das sete fichas nos dois modos e da original rejeitada; aguarda aval do coordenador para validar. |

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
- S3 autorizada com a resposta "autorizado para integrar s1 e iniciar s3", informada pelo coordenador na abertura da tarefa.

## Registro da S1

- O [relatório](investigacao-matugen.md) registra fontes oficiais, comandos, entradas, retornos e reprodução independente dos registros locais.
- `/usr/bin/matugen` 4.2.0 preservou as 24 cores com `json` e objetos `color`. Os nove modelos atuais passaram nos modos escuro e claro, sem marcadores residuais; `fichas.validar()` aceitou ambos sem reserva.
- O formato da seção 8.1 exige transposição para `colors.PAPEL.MODO.color` e definição explícita de `default`. No controle por cor, só a sonda RGB foi comparada e divergiu em 22 dos 24 valores. O hyprlock gerado tinha `path = Null`. Recomenda-se o caminho 1 da seção 8, pendente de decisão do dono.
- O apoio pesquisador Flash foi recebido e conferido. Sua pista de importação foi aproveitada; citações não localizadas, ano 2024 e sentido inverso da migração da wiki foram descartados.
- Uma única suíte isolada terminou com código `1`: sete falhas de barra ligadas a escrita recusada, quatro falhas Qt de soquete/prazo e cinco falhas de atualização com NETLINK recusado. Log íntegro de 1150 linhas e retorno estão em `.jangada/s1/suite-01/`; não houve repetição ou sobreposição.
- A S0 externa principal tinha código `0`, 1026 linhas e 242 testes Qt aprovados. O coordenador informou código `0` na suíte externa da cabeça anterior `8139703`. Naquele registro, a conferência da cabeça corrigida ainda estava pendente.
- O diff fica restrito aos dois documentos. Nenhum gerador, modelo, paleta, teste versionado ou ferramenta instalada foi alterado.
- A r1 retornou `REVISAR`. O relatório registra a autorização pontual e o aceite das cópias redirecionadas, além do limite do controle por cor. A S1 foi integrada em `77b2527ffb175910003fe8cc77e473f670e150f4`, conforme informação do coordenador na abertura da S3.

## Registro da S3

- Base limpa conferida em `77b2527ffb175910003fe8cc77e473f670e150f4`, com a S1 integrada conforme informação do coordenador.
- `default/paletas/crepusculo.json` reproduz o contrato e as 24 cores da seção 8.1, com doze papéis por modo. A igualdade com o JSON da especificação foi conferida.
- Os testes mapeiam os sete papéis para as fichas e comparam entrada e saída com os valores aprovados de cada modo. Esses valores diferem da reserva. A original tem sete cores válidas, mas os três pares da seção 5.1 ficam abaixo de 4,5:1; o teste exige rejeição e reserva.
- O novo teste de preservação falhou sem o JSON, conforme `.jangada/s3-sem-paleta.log` e `.jangada/s3-sem-paleta.rc` (código `1`). Com o arquivo, `python3 testes/fichas.py </dev/null` passou nos oito testes, sem pulos, com código `0`; log e retorno em `.jangada/s3-fichas.log` e `.jangada/s3-fichas.rc`. A S0 tinha seis testes e código `0`.
- Uma única execução de `JANGADA_PATH="$PWD" bash testes/verificar.sh </dev/null` terminou com código `1`, três etapas reprovadas e 1150 linhas. Log e retorno distintos em `.jangada/s3-verificar.log` e `.jangada/s3-verificar.rc`; sem repetição ou sobreposição. Os oito testes de fichas passaram também nessa execução.
- Falhas registradas: sete em `barra-comandos-core.sh`, após recusa de escrita; quatro dos 242 testes Qt, com soquete indisponível ou prazo vencido; cinco em `update-codigo.py`, com `NETLINK_ROUTE` recusado. O Hyprland aninhado foi pulado por falta de sessão Wayland, e a capacidade `sem-rede` estava indisponível.
- A S0 externa principal passou com código `0`, 1026 linhas e 242 testes Qt aprovados. A S3 reproduz as contagens e mensagens de falha documentadas na S1 isolada. As restrições locais impedem afirmar aprovação da suíte completa; a execução externa da S3 permanece pendente.
- Nenhum consumidor executável do produto, gerador, modelo ou validador foi alterado. Os métodos anteriores de teste foram comparados pela árvore sintática e permanecem iguais, incluindo as três imagens sintéticas e a chamada do Matugen. Nenhuma configuração ativa foi escrita.
- Após os testes, o apoio verificador recebeu somente `testes/fichas.py` e `default/paletas/crepusculo.json`, com destino agy e modelo `gemini-3.8-flash-high`. A delegação terminou com código `4`: "o agy negou ações necessárias: Bash". Não gerou `.jangada/s3-apoio.md`; não houve contribuição para conferir ou aproveitar. O apoio não foi concluído, sem nova tentativa ou troca de destino ou modelo.
- A S3 está em revisão, sem integração ou envio ao remoto. `jangada-validar` aguarda aval do coordenador.
