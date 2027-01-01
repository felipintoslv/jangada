# Documentação do jangada

Um documento por linha, agrupado por assunto. Para instalar e conhecer o
projeto, comece pelo [README da raiz](../README.md); as regras para alterar o
repositório estão no [AGENTS.md](../AGENTS.md).

## Usar

| Documento | O que traz |
|---|---|
| [Instalação e uso](instalacao-e-uso.md) | mapeamento da máquina, instalação, relação com o Core, duas GPUs, várias máquinas e commits assinados |
| [Comandos](comandos.md) | tabela com a função de cada comando |
| [Interface, temas e atalhos](interface.md) | modos de interface, bloqueio, cores e paletas, terminal, tela de login e atalhos |
| [Miniplayer](miniplayer.md) | janela da música, indicador na barra e taxas de som |
| [Vigia](vigia/README.md) | retrato do sistema, conversa com o agy, princípios e fases do projeto |

## Tarefas e agentes

| Documento | O que traz |
|---|---|
| [Central de tarefas](central-de-tarefas.md) | como acompanhar, abrir, integrar e encerrar tarefas; coordenadores, cotas e contador na barra |
| [O que funciona na Central](central-o-que-funciona.md) | inventário das abas e dos botões: real, simulado ou ausente, com a função no código |
| [Ciclo da tarefa](ciclo-da-tarefa.md) | abertura, validação, encerramento, worktrees, skills e perfis |
| [Isolamento](isolamento.md) | modelo de ameaça, montagens, rede e credenciais dos agentes |
| [Subagentes e delegação](subagentes-e-delegacao.md) | papéis, destinos Ollama e agy e fila persistente de projetos |
| [Codex](codex.md) | Codex como executor e revisor: preparação, hooks e cota |
| [Provedores](provedores.md) | registro de provedores e o que cada função libera |

## Aparência

| Documento | O que traz |
|---|---|
| [Identidade visual](identidade-visual.md) | logo, fichas, estados, função das cores e componentes das janelas Qt |
| [Papéis de parede](papeis-de-parede.md) | ajuste à tela, imagens do Crepúsculo com SHA-256, bloqueio e login |
| [Vidro fosco](vidro-fosco.md) | transparência e desfoque: ajustar, desligar e verificar |
| [Especificação do Crepúsculo](historico/crepusculo/especificacao.md) | norma do tema Crepúsculo, guardada no histórico e ainda em vigor |

## Manutenção

| Documento | O que traz |
|---|---|
| [Boas práticas](boas-praticas.md) | código, segurança, testes, textos e commits |
| [Atualização e migrações](atualizacao-e-migracoes.md) | atualização da cópia instalada e como escrever uma migração |
| [Registros](registros.md) | formato, origem e limites dos registros gravados pelos comandos |
| [Teclado na Waybar](teclado-waybar.md) | contorno do ícone de teclado nas escalas 1 e 2 |
| [Contrato do diagnóstico](vigia/diagnostico.md) | coletores, mascaramento, formato e guarda do retrato do Vigia |
| [Riscos do Vigia](vigia/riscos.md) | riscos da coleta e da conversa, e como cada um é contido |
| [Instrução do Vigia](vigia/conversa-instrucao.md) | texto que abre toda conversa do Vigia |

## Histórico

| Documento | O que traz |
|---|---|
| [Histórico](historico/README.md) | estudos, auditorias e planos encerrados, com a versão atual de cada um |
| [Prévia dos coordenadores](previas/coordenadores-20261202/README.md) | propostas de dezembro de 2026 para a aba Coordenadores, ainda usadas por testes |
