# Progresso do Crepúsculo

| Data | Tarefa | Situação | Registro integrado | Observação |
|---|---|---|---|---|
| 28/11/2026 | S0, linha de base visual | Documentos preparados, aguardando validação e integração humana | Não | Base inicial `3e43a843b324490e1964ac2c9770aa1dad9d0c45`. A árvore inicial estava limpa. A referência `origin/main` não existe neste clone; a igualdade com `origin/main` foi informada pelo coordenador. |

## Decisões do dono em 28/11/2026

- O mestre HTML está indisponível e não será arquivado.
- S2 arquivará somente a especificação, o roteiro e o atlas em `docs/crepusculo/`. Não será criado `docs/historico/crepusculo/`.
- Em S2, as citações normativas ao mestre serão preservadas com nota curta de que o mestre ficou fora do arquivamento e de que os estudos históricos restantes estão no atlas, marcados como históricos.
- S7 usará o rótulo "no projeto" até o dono informar que o contrato da C5 foi integrado.
- O ramo `agente/mockup-coordenadores` será preservado, sem integração ou remoção.

## Registro da S0

- A linha de base visual e a tabela dos nove modelos estão em `docs/crepusculo/linha-de-base.md`.
- A suíte da base limpa, executada pelo coordenador fora do isolamento, terminou com a mensagem `todos os testes do Shell passaram`. O reinício do servidor perdeu o canal que devolveria o código de retorno; esse código permanece desconhecido. Os seis testes de fichas na base terminaram com código `0`.
- As tentativas de suíte neste worktree tiveram sinais de sobreposição, NUL observado e retorno gravado durante escrita. Seus resultados foram preservados em `.jangada/`, mas não são considerados execução limpa. O primeiro log terminou antes do fim e não tem retorno confiável.
- O apoio agy recebeu apenas o primeiro log local e `testes/verificar.sh`. A contribuição foi conferida contra essas fontes e ajudou a separar etapas concluídas, falhas, pulos e ausências. Como o log tinha integridade incerta, o resumo não é tratado como resultado independente nem como confirmação de sucesso.
- O coordenador ainda executará a suíte na cabeça final, fora do isolamento, e guardará o código de retorno antes da validação independente.
- Este registro não significa integração. A integração depende de confirmação humana por `jangada-agente-fim --integrar`.
