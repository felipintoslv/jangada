# Progresso do Crepúsculo

| Data | Tarefa | Situação | Registro integrado | Observação |
|---|---|---|---|---|
| 28/11/2026 | S0, linha de base visual | em revisão | Não | Base inicial `3e43a843b324490e1964ac2c9770aa1dad9d0c45`. A árvore inicial estava limpa. A referência `origin/main` não existe neste clone; a igualdade com `origin/main` foi informada pelo coordenador. |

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
- O registro integrado continua `Não`. A situação é `em revisão` enquanto o coordenador confere a cabeça do ramo `agente/crepusculo-s0`. `jangada-validar` aguarda o aval do coordenador.
- Este registro não significa integração. A integração depende de confirmação humana por `jangada-agente-fim --integrar`.
