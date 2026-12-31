# Central de Tarefas: o que funciona

Inventário das abas e dos botões da Central, atualizado em 30/12/2026,
com referências aos arquivos e funções. A Central tem dois modos. Com `--real`
(`menus/tarefas/central.py:102`) ela consulta o Core e executa as ações. Sem
`--real` ela roda em simulação: mostra tarefas fictícias e não executa nada.

Legenda:

- **Real**: com `--real`, chama um comando do Core ou do Shell.
- **Simulado**: sem `--real`, só escreve na linha de status o que faria.
- **Leitura**: consulta e mostra; não muda estado.
- **Não existe**: aparece na prévia v2
  (`docs/historico/coordenacao-central/mockup-central/v2/README.md`), mas não na Central.

Os números de consumo, revisão e delegações saem no comando
`jangada-indicadores` do Core.

## Abas

| Aba | Onde | Situação | O que mostra ou faz |
|---|---|---|---|
| Tarefas | `menus/tarefas/janela.py`, `Janela.__init__`, `ItemTarefa`, `mostrar` | Real; simulado sem `--real` | Lista em coluna única das sessões de `jangada-agentes --lista-json`, agrupada por estado com contagem no título do grupo (`Grupo · N`). Cada item mostra o título da tarefa, a linha secundária (`projeto · tempo`) e, quando houver, o aviso integral de provedor único na cor de atenção. Sessões terminadas em `--coordenador` ficam fora (`menus/tarefas/dados.py:137`, `menus/tarefas/janela.py, atualizar`). O painel direito traz no topo o título da tarefa, a situação pintada conforme o estado (`Estado · tempo` e aviso de provedor único quando houver) e uma caixa elevada com borda esquerda na cor do estado mostrando a última mensagem publicada pelo agente ou a orientação do estado quando não houver mensagem |
| Tarefas > Andamento | `menus/tarefas/janela.py, Janela.__init__`, `LinhaTempo` | Leitura | Mostra **Mudanças acompanhadas** (até 50 eventos observados nesta janela) por padrão, com alternador discreto para **Saída do agente** (prévia de `jangada-agentes --previa`; na simulação, a mensagem fictícia) |
| Tarefas > Entrega | `menus/tarefas/janela.py, Janela.__init__`, `NIVEL_VALIDACAO`, `menus/tarefas/rodadas.py` | Leitura; simulação não consulta rodadas | Mostra **Prévia** por padrão (prévia de `--integracao-json` antes da confirmação, mantendo o texto de validação local e "Nível de validação: desconhecido": a prévia não traz campo de nível e o Shell não tem contrato que o mapeie), com alternador discreto para **Rodadas** (contagem de rodadas e último resultado de `jangada-indicadores --json`, lista de rodadas de `jangada-agentes --rodadas-json` e último parecer, como dado, consultados somente quando a visão **Rodadas** está aberta). Com Core sem a consulta de lista, avisa que a lista ainda não está disponível. Conferir e integrar abre sempre na visão **Prévia** |
| Tarefas > Detalhes | `menus/tarefas/janela.py, Janela.__init__` | Leitura | Estado, coordenador, autor, revisor, aviso (quando houver), projeto, sessão, tarefa, ramo, diretório, última atualização e mensagem da sessão selecionada, em texto puro |
| Projetos | `menus/tarefas/janela.py, Janela.__init__`, `menus/tarefas/operacional.py, Operacional.__init__` | Real; simulação não consulta | Projetos, atividades e tarefas da fila persistente. Acima da lista, as contagens "no projeto" do projeto selecionado (`contar_abertas`, `mostrar_contagem`), descritas em "Contagens no projeto" |
| Aba Coordenadores | `menus/tarefas/coordenadores.py`, `ler_coordenadores`, `estado_coordenador`, `agrupar` e `mostrar_lista` | Leitura; simulação não consulta | Aba fixa no cabeçalho da Central em todas as larguras. Consulta versão 1 de `jangada-agentes --coordenadores-json`. Lista à esquerda, com a altura toda, em três grupos: **Ativos**, **Parados há mais de 7 dias (N)** e **Encerrados (N)**, os dois últimos recolhidos; grupo vazio de parados ou encerrados não aparece. Parado é o coordenador aguardando retomada ou parado com `atualizado` de mais de 7 dias ou sem horário válido; encerrado é o de ciclo encerrado; o resto é ativo. Clique, Enter ou Espaço no título abre e fecha o grupo, e o grupo aberto continua aberto entre consultas. Cada coordenador mostra nome e provedor e, embaixo, glifo, estado e "há N"; as tarefas ficam embaixo dele, sempre com glifo e texto (`estado_tarefa`). Distingue trabalhando, esperando você, resposta pronta, aguardando retomada e atuação encerrada. Sessão viva em trabalhando com último sinal de 15 min ou mais mostra "sem sinal há N min" (`idade_sem_sinal`). Preserva as tarefas recebidas, inclusive após interrupção ou hook concluído. A ausência dos campos de ciclo é indicada só no registro afetado; ações anteriores continuam úteis |
| Painel do coordenador | `menus/tarefas/coordenadores.py`, `mostrar_painel` e `aplicar_acoes` | Leitura | À direita da lista: nome e ações fixas na mesma linha, no topo, com a situação e o aviso pelo estado lado a lado logo abaixo; "Onde parou" ocupa a sobra do painel, com rolagem própria (com o exemplo da prévia, 12 linhas visíveis em 1200×780); abaixo dele, uma área compacta em letra menor com a última linha, a hora da atualização do registro, a hora da última consulta válida e as contagens, uma linha cada, cortadas na largura e com o texto inteiro na dica; na base, a caixa de mensagem fixa com Copiar e ir para a janela. Retomar só aparece em coordenador aguardando retomada; Finalizar atuação fica como antes. Última linha em texto puro, sem caracteres de controle. Na aba, o título "Coordenadores" some (a aba já tem o nome) e a linha de estado da consulta fica abaixo da lista; na coluna única ela volta ao topo. Ciclo da atuação e sessão runtime são independentes. Se a consulta falha ou volta inválida, a lista fica e o detalhe passa a "Última situação conhecida", sem afirmar o estado como atual, com o botão Atualizar (a consulta única da aba, sem consultas concorrentes e sem perder a seleção). O horário da última consulta válida só muda numa consulta ou reconferência válida; sem nenhuma desde a abertura da Central, o painel diz isso. Consulta válida tira a marca. Retomar e Finalizar atuação continuam reconferindo antes de agir. Mostra também as contagens "no projeto" do projeto cuja pasta é a do coordenador (`contagem_do_caminho`). "Onde parou" mostra o campo opcional `onde_parou` (até 2000 caracteres) em texto puro só de leitura, sem caracteres de controle nem troca de direção e com as quebras de linha (`texto_limpo`, `mostrar_onde_parou`), e "Registrado em" quando `onde_parou_em` é data com fuso. Sem o campo, ou vazio depois da limpeza, "Onde parou: sem registro"; no agy, com o motivo |
| Ordem e seleção da lista de coordenadores | `menus/tarefas/coordenadores.py`, `ordenar`, `agrupar` e `mostrar_lista` | Leitura | Dentro de cada grupo, atuações abertas primeiro, da mais recente para a mais antiga pelo `atualizado`; depois as demais, na mesma ordem. Sem horário válido e empates ficam depois, na ordem da consulta. Sem escolha anterior, seleciona o primeiro ativo; sem ativo, nenhum. A escolha continua entre consultas, e escolher um coordenador de grupo recolhido abre o grupo. Uma escolha que some não pula para outro coordenador |
| Faixa "Último coordenador" | `menus/tarefas/coordenadores.py`, `FaixaUltimo`, `atualizar_faixa` e `ver_ultimo` | Leitura | No alto da aba Tarefas, o coordenador de atuação aberta mais recente, com projeto e provedor cortados com reticências quando não cabem e "há N" do `atualizado`. Ver onde parou seleciona o coordenador na aba e põe o foco no bloco. Some sem atuação aberta, sem consulta válida e quando a consulta falha, sem erro próprio. Não abre, retoma nem finaliza |
| Faixa "Só você faz" | `menus/tarefas/coordenadores.py`, `faixa_voce` e `atualizar_faixa` | Leitura | No alto da aba Coordenadores, só quando algum coordenador está esperando você e a última consulta valeu: "Só você faz: responder ao coordenador de PROJETO" ou "responder a N coordenadores (...)". Não fala de commits, que o contrato versão 1 não informa. Some sem coordenador esperando e quando a consulta falha |

## Botões e atalhos

| Botão ou atalho | Onde | Situação | Efeito |
|---|---|---|---|
| Cabeçalho e menu Mais | `menus/tarefas/janela.py`, `Janela.__init__`, `AbasCentrais`, `montar_mais_comandos` | Real; simulado sem `--real` | Linha única no topo com a logo à esquerda (ou o rótulo "Jangada" quando o SVG falta), as abas `Tarefas (N)`, `Projetos` e `Coordenadores` ao centro e os botões **Mais ▾** e **Nova tarefa** à direita. O menu **Mais ▾** reúne Atualizar (ou Avançar simulação), Novo projeto, Novo coordenador, Vigia e a alternância entre modo escuro e modo claro |
| Atualizar | `menus/tarefas/janela.py, Janela.__init__` | Real | No menu **Mais ▾** do topo; refaz a consulta das sessões |
| Avançar simulação | `menus/tarefas/janela.py, Janela.__init__`, `menus/tarefas/janela.py, avancar` | Simulado | No menu **Mais ▾** do topo; passa ao próximo dos quatro cenários fictícios |
| Novo projeto | `menus/tarefas/janela.py, abrir_novo_projeto` e `criar_pasta_vazia`; `menus/tarefas/projeto.py`, `NovoProjeto`, `Conferencia` e `AvisoGit` | Real; simulado sem pasta, git nem processo | No menu **Mais ▾** do topo, antes de Novo coordenador e Vigia. O nome cria a pasta vazia em `JANGADA_PROJETOS` (padrão `~/Projetos`); um caminho ou "Escolher pasta existente" usa a pasta como está. A Central só lê o git (`git rev-parse --show-toplevel` e `git rev-parse --verify HEAD`), numa thread fora da linha da interface (a janela segue respondendo e o resultado volta por sinal), e nunca roda `git init`, `git commit` nem outro comando que escreva. Pasta que é raiz de repositório com commit é cadastrada por `jangada-projeto --projeto PASTA cadastrar`, e a Central oferece "Abrir coordenador neste projeto". Pasta sem repositório (ou sem commit) mostra "Esta pasta ainda não é um repositório git. Rode no terminal:" com `git -C PASTA init` e `git -C PASTA commit --allow-empty -m "Inicia repositório"` (caminho citado com `shlex.quote`), "Copiar comandos" e "Já rodei, conferir", que relê o git e, com ao menos um commit, cadastra e segue; sem commit mantém o aviso. Criar projeto, Escolher pasta existente e "Já rodei, conferir" passam pela mesma conferência: uma por vez, com nome e botões desligados até o fim do cadastro e só Fechar livre; fechar o diálogo durante a consulta do git descarta o resultado, sem mudar o campo nem cadastrar; com o cadastro já pedido ao Core, o `jangada-projeto` termina e o projeto entra na Central, mas o diálogo não muda e reabre destravado. Nada é apagado nem sobrescrito. O projeto vale na hora em Novo coordenador e Nova tarefa, antes de a consulta de Projetos voltar |
| Nova tarefa | `menus/tarefas/janela.py, Janela.__init__` | Real; simulado sem `--real` (`janela.py, NovaTarefa.criar`) | Botão principal no topo; abre o formulário de nova tarefa |
| Nova tarefa > Escolher pasta | `menus/tarefas/janela.py, NovaTarefa.__init__` | Real | Escolhe a pasta do projeto |
| Nova tarefa > Nova pasta | `menus/tarefas/janela.py, NovaTarefa.criar_pasta`; `menus/tarefas/projeto.py`, `Conferencia` | Real; desligado na simulação | Cria a pasta vazia e mostra o mesmo aviso de Novo projeto, com a pasta já selecionada. A pasta nasce sem git |
| Nova tarefa > pasta sem git | `menus/tarefas/janela.py, NovaTarefa.conferir` e `pedir_git`; `menus/tarefas/projeto.py`, `Conferencia` e `AvisoGit` | Real | A conferência do git roda fora da linha da interface, com o formulário todo desligado (pasta, pedido, modo, opções e botões de ação, menos Fechar) e "Conferindo o repositório git da pasta..." na linha de aviso, para a tarefa sair com o que está na tela. Iniciar tarefa, Escolher pasta, Nova pasta e "Já rodei, conferir" passam pela mesma conferência, uma por vez; só o resultado da conferência atual muda o campo, com a pasta conferida. Fechar o formulário cancela a conferência, descarta o resultado e religa os campos; um cadastro de "Já rodei, conferir" já pedido ao Core termina e o projeto entra na Central, sem mudar o formulário; o prazo de 20 segundos da abertura só começa depois dela. Pasta escolhida que não é raiz de repositório com commit mostra o aviso de Novo projeto (comandos, "Copiar comandos", "Já rodei, conferir") e não abre a tarefa. "Já rodei, conferir" cadastra a pasta quando ela passa a ter commit |
| Nova tarefa > Opções avançadas | `menus/tarefas/janela.py, NovaTarefa.__init__` | Real | Mostra executor, revisor, segurança e delegação |
| Nova tarefa > Iniciar tarefa | `menus/tarefas/janela.py, NovaTarefa.criar` e `Janela.abrir_tarefa` | Real; "Criar tarefa simulada" na simulação | Abre o terminal da Central (`jangada-terminal --classe org.jangada.agente`) com um invólucro que roda `jangada-agente` com os argumentos em lista, sem `--janela`. A saída de erro vai também para `$XDG_RUNTIME_DIR/jangada-tarefas/aberturas/NOME.erro` (pasta 0700, arquivo 0600, também quando o terminal sobe depois de a Central fechar: o gravador roda com `umask 077` e a Central remove os arquivos `.erro` com mais de 60 segundos ao criar o seguinte). Se o agente sair com erro, o terminal fica aberto com "A tarefa não abriu. Enter fecha." Se a sessão não aparecer na lista, a Central reconsulta aos 15 segundos e, sem a sessão aos 20 segundos no total, mostra "A tarefa não abriu" com as últimas linhas desse arquivo, em texto simples, no rodapé e no formulário |
| Barra de ações da tarefa | `menus/tarefas/janela.py`, `Janela.__init__`, `selecionar`, `montar_mais_acoes` | Real; simulado | Linha única no pé do painel direito: à esquerda, a ação principal contextual (**Conferir e integrar** quando a tarefa está em Pronto para conferir; nos demais estados, **Responder no terminal**, **Retomar no terminal** ou **Abrir terminal**); à direita, **Mais ações ▾**, cujo menu é montado a cada abertura com o comando do terminal, Conferir e integrar, Integrar pelo terminal, separador e Encerrar sem integrar. Quando há bloqueio ou sessão de provedor único, um aviso compacto em texto puro aparece acima dos botões |
| Responder / Retomar / Abrir terminal | `menus/tarefas/janela.py, selecionar`, `focar` | Real; simulado | `jangada-agentes --focar` |
| Integrar pelo terminal | `menus/tarefas/janela.py, montar_mais_acoes`, `finalizar` | Real; simulado | No menu **Mais ações ▾**; executa `jangada-agente-fim --integrar` no terminal |
| Conferir e integrar (Alt+I) | `menus/tarefas/janela.py`, `confirmar_entrega` e `integrar_interface` | Real; simulado | Botão principal quando a tarefa está pronta para conferir e item do menu **Mais ações ▾** nos demais estados. O atalho `Alt+I` vale na aba Tarefas quando a ação está habilitada. Abre `Entrega > Prévia`, pede confirmação e integra; a sessão permanece aberta, conforme a dica e o diálogo. Em [sessão de provedor único](#sessão-de-provedor-único), só mostra a entrega |
| Encerrar sem integrar (Ctrl+Shift+E) | `menus/tarefas/janela.py`, `confirmar_encerramento` e `finalizar` | Real; simulado | No menu **Mais ações ▾** (separado das ações de integração) e pelo atalho `Ctrl+Shift+E` na aba Tarefas. Pede confirmação com Não como padrão; chama `jangada-agente-fim` sem integrar. Na simulação, só informa a ação |
| Alt+2 a Alt+4 | `menus/tarefas/janela.py, Janela.__init__` | Leitura | Vai à sub-aba de detalhe da tarefa selecionada (`Alt+2` Andamento, `Alt+3` Entrega, `Alt+4` Detalhes), com foco na barra de abas |
| Alt+1 | `menus/tarefas/coordenadores.py`, `focar_lista` | Leitura | Vai à aba Coordenadores e põe foco na lista (ou no seletor, na coluna única) |
| Alt+M | `menus/tarefas/coordenadores.py`, `focar_caixa` | Leitura | Foco na caixa de texto do coordenador |
| Ir para a janela (Alt+J) | `menus/tarefas/coordenadores.py`, `ir_para_janela` | Real; simulado | `jangada-agentes --focar` com a sessão do coordenador; disponível com sessão viva |
| Copiar e ir para a janela (Ctrl+Enter na caixa) | `menus/tarefas/coordenadores.py`, `copiar_e_ir` | Real; simulado | Copia e foca a janela; nada é colado nem enviado. Caixa de até 8 KiB, editável em qualquer estado; copiar exige sessão viva |
| Novo coordenador (Ctrl+N) | `menus/tarefas/coordenadores.py`, `NovoCoordenador` e `abrir_coordenador` | Real; desligado na simulação | No menu **Mais ▾** do topo (atalho `Ctrl+N`). Escolhe projeto cadastrado e provedor: claude, codex ou agy (Hydrogen High). Reconfere os dados por nova consulta e roda `jangada-coordenador --projeto PASTA --provedor P --janela`. Lança a janela por `startDetached`, com canais independentes; Core cria ou retoma. Sessão viva recebe somente foco. Atuação aberta sem processo mostra Retomar atuação e permite escolher o provedor |
| Vigia | `menus/tarefas/janela.py`, `abrir_vigia` | Real; desligado na simulação | No menu **Mais ▾** do topo; lança `jangada-vigia janela` em processo desacoplado |
| Rodapé: cotas e status | `menus/tarefas/cotas.py`, `FaixaCotas` e `ConsultaCotas`; `menus/tarefas/janela.py`, `StatusRodape`, `mostrar_cotas` | Real; leitura; na simulação mostra "Cotas: sem dado" e não consulta o Core | Linha única na base da janela, em todas as abas. À esquerda, a faixa de cotas roda `jangada-router cotas` (sem `--atualizar`, sem `--permitir-remoto`) ao abrir e a cada 60 segundos, uma consulta por vez. Mostra o percentual de cada grupo por conta do agy, do Codex e "Claude: não medido aqui", o `renova_em` do menor percentual de cada provedor e "lido às HH:MM". Abaixo de 20% mostra texto, glifo Ⅱ e a cor de alerta das fichas; é só um alerta visual e não impede abrir o coordenador. Grupo nulo mostra "sem dado" com o motivo (sem cache, cache vencido, consulta falhou, conta sem confiança). Se o Core mandar o campo opcional `ultimo` (última medida válida, já vencida; número de 0 a 100 e data com fuso), o grupo mostra esse número e a hora da medida, como `Gemini 95% (às 16:27)` ou `Gemini 95% (24/10 às 16:27)` quando não é de hoje, sem cor de alerta e sem "renova". Campo ausente ou inválido volta ao "sem dado". Só a faixa usa o `ultimo`: a cota Gemini do coordenador e as ações continuam lendo apenas o `percentual`. Core sem o comando, erro, prazo, saída grande ou JSON inválido mostram "Cotas: sem dado" e o motivo, sem diálogo. A faixa usa versões resumidas conforme a largura e termina em reticências se nem a mais curta couber; a dica guarda o texto inteiro e o comando de atualização. À direita, `StatusRodape` mostra a última mensagem de estado em uma linha com reticências, guardando o texto completo na dica (em HTML escapado) e na descrição acessível |
| Novo coordenador > cota Gemini | `menus/tarefas/coordenadores.py`, `CotaCoordenadorAgy` sobre a consulta de `cotas.py` (`cota_coordenador_agy`) | Real; leitura | Ao abrir o diálogo, usa a consulta única `jangada-router cotas` (sem `--atualizar`, sem `--permitir-remoto`, prazo de 30 segundos, saída de até 1 MiB) e lê o `percentual` do grupo `gemini` do agy. Com a conta `principal`, só ela vale; sem ela, valem todas as contas, e com mais de uma o texto lista cada conta, como "Cota Gemini: conta1 94%, conta2 99%."; conta sem dado aparece como "sem dado" e não desliga nada. Os grupos `3p` e `gemini-argon-wtu` não decidem. Todo número do `cotas.json` passa por `numero_de_fora`, que aceita só int ou float de 0 a 100. Com alguma conta acima de zero, inclusive 0,4%, a opção agy fica ativa. Percentual positivo arredondado para 0% no texto permite abrir e não é anunciado como cota esgotada. Com todas as contas medidas em zero, fica desligada com "Cota Gemini acabou" e o `renova_em` mais cedo, quando informado. Sem conta medida (grupo ausente, `percentual` nulo, comando ausente, erro, prazo ou JSON inválido), a opção continua disponível com "Cota Gemini sem dado: o Core confere antes de abrir" e o comando de atualização como texto para o terminal |
| Novo coordenador > abertura sem sessão | `menus/tarefas/coordenadores.py`, `abrir_janela` e `conferir_abertura` | Real | Depois de "Abertura ou retomada solicitada", reconsulta a lista a cada segundo. Sem coordenador vivo do projeto e provedor em 20 segundos, troca o aviso por "O Core não abriu o coordenador", com a causa provável do provedor e o comando para rodar no terminal. O prazo é só do relógio e vence aos 20 segundos mesmo com consulta em curso; sem lista válida lida depois do pedido, o aviso diz que não foi possível conferir. Consulta que termina depois do vencimento não muda o aviso. Não captura a saída da janela |
| Retomar | `menus/tarefas/coordenadores.py`, `retomar_atuacao` | Real; desligado na simulação e no registro sem campos de ciclo | Exige atuação aberta, sem sessão e com disponibilidade `retomavel=True`. Reconfere identidade, ciclo, disponibilidade e sessão; lança a janela separada da Central, com projeto e provedor registrados |
| Finalizar atuação | `menus/tarefas/coordenadores.py`, `finalizar_atuacao` e `reconferencia_fim` | Real; desligado na simulação e no registro sem campos de ciclo | Sem sessão viva, pede confirmação de estado/diário salvo e saída voluntária. Reconfere os dados e executa `jangada-coordenador --finalizar SESSAO`; acompanha o resultado em QProcess, com prazo de 30 segundos. Preserva pendências e informa o resultado do Core. Com sessão viva, orienta salvar/sair e usar Ir para a janela |
| Atualizar rodadas | `menus/tarefas/rodadas.py:178` | Leitura; desligado na simulação | Na visão `Entrega > Rodadas`; refaz as três consultas de rodadas e parecer |
| Projetos > Cadastrar projeto | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, cadastrar` | Real; desligado na simulação | `jangada-projeto` cadastrar |
| Projetos > Nova atividade | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, atividade` | Real; desligado na simulação | Cria atividade no projeto |
| Projetos > Importar plano | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, importar` | Real; desligado na simulação | `jangada-fila --importar` |
| Projetos > Atualizar | `menus/tarefas/operacional.py, Operacional.__init__` | Leitura | Refaz a consulta da fila |
| Projetos > Pausar, Retomar, Cancelar, Repetir | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, agir` | Real; desligado na simulação | `jangada-task` com a ação; Cancelar pede confirmação |
| Projetos > Instruções de revisão | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, revisao` | Leitura | Mostra como revisar no terminal; não aprova |
| Projetos > Acompanhar sessão | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, acompanhar` | Leitura | Seleciona a tarefa ligada na aba Tarefas |
| Projetos > Ctrl+F | `menus/tarefas/operacional.py, Operacional.__init__` | Leitura | Busca nos detalhes |
| Filtro por estado no resumo | v2 `README.md:19` | Não existe | Removido na simplificação da Central; a lista agrupa tarefas por estado com contagem no título do grupo |
| Busca e filtro de projeto em Tarefas | v2 `README.md:20` | Não existe | |
| Ação indisponível com motivo | `menus/tarefas/janela.py` e `operacional.py`, `selecionar` | Leitura | Aviso compacto em texto puro na barra de ações da tarefa, nas dicas do menu **Mais ações ▾** e na descrição acessível; na aba Projetos, motivo junto aos botões |
| Prévia do destino da conversa em Detalhes | v2 `README.md:29` | Não existe | |
| Etapas recolhidas na Entrega | v2 `README.md:31` | Não existe | |
| Ver tarefa / Voltar às tarefas | `menus/tarefas/janela.py`, `exibir_detalhe` | Leitura | Abaixo de 940 pixels, alterna lista e detalhe preservando seleção e foco |
| Prévia do terminal e do encerramento | v2 `README.md:83` | Não existe | Encerrar pede confirmação; a prévia do comando não existe |
| Rodar `jangada-validar` | | Não entra | A validação é do autor, dentro do isolamento |

Na aba Coordenadores, o provedor `agy` aparece como "agy (Hydrogen High)".
Um provedor que a Central não conhece aparece como "provedor não reconhecido
por esta Central" e desliga Retomar e Finalizar atuação, com o motivo no painel
(`menus/tarefas/coordenadores.py`, `provedor_desconhecido` e `mostrar_painel`).
A Central não mostra o modelo registrado, que o Core não exporta.

Na aba Coordenadores, uma tarefa com `viva=False` aparece como
**Sem sessão ativa** (`menus/tarefas/coordenadores.py`, `estado_tarefa`).
Isso não indica conclusão. O vínculo é preservado; quando a lista de sessões
traz um estado, ele aparece como **Último estado**, inclusive pendências.
Sem informação da sessão, a Central não acrescenta um estado de tarefa.
Finalizar a atuação preserva as tarefas pendentes.

A orientação para sair de uma sessão viva vale para a atuação selecionada
(`menus/tarefas/coordenadores.py`, `orientar_saida` e `mostrar_painel`).
Ela some ao trocar de registro ou quando uma consulta válida mostra ausência
do processo, troca da atuação ou encerramento do ciclo. Falhas de consulta
preservam a orientação. Outros resultados de ações continuam disponíveis.
O aviso de ciclo ausente fica apenas no painel do registro sem esses campos;
ele não pede atualização do Core para os demais registros.

## Contagens no projeto

Origem: `jangada-projeto consultar --todos --sem-catalogos`, a mesma consulta
da aba Projetos (`menus/tarefas/operacional.py, atualizar`). As tarefas
são ligadas ao projeto só pelo campo `projeto`, e a contagem usa o campo
`status` da tarefa, nunca o rótulo `estado`. O rótulo diz "no projeto"; a
contagem por atuação do coordenador depende do contrato C5, ainda não
informado, e fica para etapa posterior.

| Contagem | O que conta | Prova no Shell |
|---|---|---|
| Tarefas abertas no projeto | `QUEUED`, `PAUSED`, `WAITING_PROVIDER`, `WAITING_QUOTA`, `WAITING_REVIEWER`, `REVIEW_REQUIRED` e `REVISION_REQUIRED`. `COMPLETED` fica fora | `ABERTAS` e `ENCERRADAS` em `operacional.py`; `docs/subagentes-e-delegacao.md` descreve a fila e a conclusão; o botão Cancelar já trata os sete como abertos |
| Aguardando autorização no projeto | Sempre indisponível | Nenhum estado de tarefa do Shell diz que a espera é por autorização. `REVIEW_REQUIRED` é espera de revisão, que não autoriza integração. "Aguardando" é estado de sessão (pedido de resposta ou permissão) e não vira estado de tarefa; mensagem livre e ausência de sessão também não |

Indisponível, com o motivo na tela, quando falta evidência:

- ainda não houve consulta, a última falhou ou voltou inválida (os dados
  anteriores ficam desatualizados), ou a janela é simulada;
- a consulta trouxe erros, ou seja, cobertura parcial dos projetos;
- o identificador do projeto se repete na consulta, inclusive com caminhos
  distintos: as tarefas só carregam o identificador e não podem ser
  atribuídas a um dos registros;
- a lista de tarefas falta ou não é lista, algum registro não é objeto ou
  algum registro não tem `projeto` textual de um projeto da consulta: como não
  dá para saber a que projeto pertence, vale para todos os projetos;
- uma tarefa do projeto tem `id` ausente, vazio ou que não é texto (só esse
  projeto fica indisponível);
- o projeto tem identificadores de tarefa repetidos;
- alguma tarefa do projeto tem `status` ausente ou fora dos oito acima.
  `CANCELLED` aparece só como estado de execução, `BLOCKED` não diz se a
  tarefa segue aberta e falha não tem nome no Shell;
- no painel do coordenador, a pasta dele não é um caminho absoluto válido
  (mesmo critério do seletor de projetos), não consta na fila ou é usada por
  mais de um projeto.

Zero só aparece com consulta válida, sem erros, sem estado desconhecido e sem
tarefa aberta no projeto. A contagem é recalculada ao selecionar outro item e
a cada consulta, bem-sucedida ou não. Registros legados sem `id`, `caminho`,
`status` ou lista de tarefas não geram exceção: só tornam a contagem
indisponível.

## Nível de validação na Entrega

`jangada-agentes --integracao-json` traz `validacao_local` como texto livre e
a marca de aprovação com revisor e SHA. Nenhum campo é um nível de validação.
A visão `Entrega > Prévia` mostra "Nível de validação: desconhecido" em toda
entrega. Marca de aprovação, texto livre, parecer e status de turno não
determinam nível. Se o Core passar a informar um campo explícito, o mapeamento
entra em `NIVEL_VALIDACAO` com teste; hoje não há contrato no Shell que o
sustente.

## Sessão de provedor único

O Core deixa um projeto usar uma IA só, por prazo. A revisão é feita por outro
modelo do mesmo provedor e não é independente. A Central reconhece a sessão pelo
campo `provedor_unico` do JSON do Core; basta o campo existir, mesmo malformado
(`menus/tarefas/dados.py`, `do_modo` e `aviso_provedor_unico`).

| `vale` | Aviso |
|---|---|
| verdadeiro | `provedor único (NOME) até DATA`, na hora local |
| falso | `provedor único: não vale mais (MOTIVO)` |
| nulo, ou campo malformado | `provedor único: situação desconhecida` |

O aviso aparece integralmente no item da lista de tarefas e na dica da linha,
na situação do painel direito, no aviso compacto da barra de ações, na sub-aba
Detalhes e na dica da barra. O texto do Core perde os caracteres de controle
e de troca de direção e vai até 200 caracteres. `ate` só vale como inteiro de 0
a 253402300799; perto do limite, a conversão para a hora local ainda pode
falhar, e o aviso passa a "situação desconhecida".

**Durante a consulta, em toda sessão.** Ao iniciar a prévia, `Entrega > Prévia`
troca o texto anterior por "Consultando a entrega da sessão NOME."; se a prévia
falhar, por "Não foi possível consultar a entrega da sessão NOME.". Antes, a aba
guardava a entrega de outra sessão, que podia dizer que a revisão era
independente. O texto da sessão comum passa a começar com "Sessão: NOME", como
o do modo. São as únicas mudanças na sessão comum; JSON aninhado demais na
prévia também vira falha, em vez de derrubar a Central.

**Regra da aba Entrega.** Com uma sessão do modo selecionada, a aba nunca mostra
a prévia comum, de nenhuma sessão, nem a prévia do modo de outra sessão. Vale em
qualquer etapa, com o diálogo aberto e quando o aviso chega depois pela lista. A
regra fica só em `conferir_entrega`, chamada ao selecionar e depois de cada
escrita na aba. No lugar da prévia que sai, a aba mostra:

| Mescla | Texto |
|---|---|
| nenhuma | o texto inicial |
| em curso | "Sessão: NOME" e "Integração em andamento." |
| encerrada | "Sessão: NOME", "Resultado da integração" e a saída do comando |

A prévia retirada não volta sozinha: Conferir e integrar a consulta de novo. Com
sessão comum selecionada, trocar a seleção não mexe na aba.

**Entrega.** Conferir e integrar abre `Entrega > Prévia`, mostra a entrega e
para ali: não pergunta, não integra e não inicia processo com `--confirmacao`
(`menus/tarefas/janela.py`, `entrega_do_modo`, `mostrar_entrega` e
`mostrar_entrega_unica`). O texto abre com "Não houve revisão de outro provedor",
diz se a marca do próprio provedor corresponde aos SHA exibidos e traz o comando
`jangada-agente-fim --integrar SESSAO` para copiar. "Independência" é sempre
"Não". Integrar pelo terminal continua disponível no menu **Mais ações ▾**: lá o
usuário confirma.

- A sessão é do modo se a lista, no clique ou agora, ou a prévia trouxer o campo.
  A decisão é refeita depois do diálogo de confirmação, porque a lista continua
  sendo consultada enquanto ele está aberto.
- `marca` e `marca_atual` do topo da prévia vêm vazias nessa sessão. As da
  aprovação do próprio provedor ficam dentro de `provedor_unico`.
- O parecer traz `APROVADO_PROVEDOR_UNICO`, que contém `APROVADO`: compare o
  valor inteiro, nunca um pedaço do texto.

**Rodadas.** Em `Entrega > Rodadas`, `aprovado_provedor_unico` aparece como
"aprovada só pelo próprio provedor". Rodada com o campo `provedor_unico` ganha
"(não é independente)", qualquer que seja o resultado; "Último resultado" segue
a mesma regra. Resultado que a Central não conhece aparece como veio
(`menus/tarefas/indicadores.py`, `resultado` e `ultimo_resultado`).

## Uso em janela reduzida

A janela tem mínimo de 700×460.
Os coordenadores ficam sempre numa aba própria no cabeçalho; Alt+1 e Alt+M levam
até ela. A lista de tarefas usa uma coluna em todas as larguras (título,
`projeto · tempo` e aviso integral de provedor único quando houver).
Abaixo de 940 pixels, **Ver tarefa** e **Voltar às tarefas** alternam lista e
detalhe, preservando foco e seleção.
No painel direito, o `InspetorRolavel` usa a altura natural do conteúdo sem
rolagem dupla: em 700×460 normal, topo, sub-abas e barra de ações em uma linha
cabem sem barra externa; quando mensagens ou avisos extensos excedem a área
visível, rola apenas o necessário e o foco traz a ação para a área visível.
A visão Rodadas rola internamente sem comprimir tabela nem parecer.
Encerrar sem integrar fica separado no menu **Mais ações ▾** e `Ctrl+X`
permanece disponível para recortar texto nos campos editáveis.

Quando o próprio widget dos coordenadores tem menos de 900 pixels de largura,
ele vira coluna única: um seletor de coordenador no topo, com os grupos como
títulos, a linha "Tarefas" no painel e Ir para a janela,
Finalizar atuação e Atualizar no menu **Mais**. Retomar e Copiar e ir para a
janela ficam soltos. Alt+1 leva ao seletor, e Alt+J e Alt+M continuam valendo.
Na largura maior, a lista volta e reserva pelo menos 190 pixels de altura.
Quando nem o mínimo do painel cabe na altura da aba, a aba inteira rola. Sem
seleção, mostra apenas a orientação para escolher um coordenador, sem a caixa
vazia.

Com menos de 640 pixels de altura, a janela entra no modo baixo e compacta
margens e espaçamentos (`Janela.resizeEvent`): margens de 8 pixels em cima e
embaixo e 6 entre as faixas; no painel direito, margens e preenchimentos ficam
mais curtos para manter as sub-abas e a barra de ações visíveis. Na coluna única
dos coordenadores, o seletor sobe para a linha das ações, e nome, situação,
tarefas e a área compacta ficam atrás do botão **Detalhes ▸**, que começa
recolhido e mantém o estado entre consultas até o modo mudar; o mínimo do "Onde
parou" cai para 3 linhas. Com o exemplo da prévia em 700×460, a área das abas
fica acima de 250 pixels e a aba Coordenadores mostra ações, "Onde parou" e a
caixa sem rolar. Os widgets são os mesmos, então foco, seleção e filtro passam
pela troca; de 640 para cima o espaçamento volta ao padrão.

No rodapé, a faixa de cotas divide a linha com `StatusRodape`, limitado a uma
linha com reticências e com o texto inteiro na dica, sem comprimir a área das
abas mesmo em 700×460 com mensagens longas de erro.

Em Projetos, erros da consulta aparecem numa linha com a contagem.
Detalhes dos erros abre o diálogo com o texto completo sob demanda.
As ações continuam bloqueadas enquanto houver erros.

## Correspondência com a prévia

A Central continua em Qt, usando as fichas pessoais validadas e a reserva
do mesmo modo quando necessário. Nenhuma consulta ou autorização nova do
Core foi acrescentada. As contagens vêm das sessões consultadas.

| Elemento | Central atual | Fonte da implementação |
|---|---|---|
| Cabeçalho único | Logo oficial (ou rótulo de reserva), abas `Tarefas (N)`, `Projetos` e `Coordenadores` ao centro, **Mais ▾** e **Nova tarefa** à direita | `menus/tarefas/janela.py`, `Janela.__init__`, `AbasCentrais` e `montar_mais_comandos` |
| Lista de tarefas em 1 coluna | Agrupada por estado com contagem no título, preservando recolhimento; item com título, `projeto · tempo` e aviso integral de provedor único quando houver; sem faixa de cartões nem filtro | `menus/tarefas/janela.py`, `ItemTarefa` e `mostrar` |
| Topo do painel direito | Título da tarefa, situação pintada pelo estado (`Estado · tempo` e aviso quando houver) e caixa elevada com borda esquerda na cor do estado para a última mensagem ou orientação | `menus/tarefas/janela.py`, `Janela.__init__`, `selecionar` e `aplicar_tema` |
| Três sub-abas do detalhe | `Andamento` (`Mudanças acompanhadas` e `Saída do agente`), `Entrega` (`Prévia` e `Rodadas`) e `Detalhes`, com atalhos `Alt+2` a `Alt+4` e alternadores discretos | `menus/tarefas/janela.py`, `Janela.__init__`, `mostrar_entrega`, `mostrar_rodadas`; `menus/tarefas/rodadas.py`, `visivel` |
| Mudanças acompanhadas e saída do agente | Linha do tempo observada nesta janela (até 50 eventos) e prévia de saída com seleção de texto e posição da leitura preservada | `menus/tarefas/aparencia.py`, `LinhaTempo`; `menus/tarefas/janela.py`, `acompanhar_mudancas`, `exibir_atividade` e `previa_fim` |
| Entrega e rodadas | Prévia, revisão, verificações e SHA conferidos antes da confirmação; visão Rodadas consultada sob demanda | `menus/tarefas/janela.py`, `confirmar_entrega`, `mostrar_entrega_unica` e `integracao_fim`; `menus/tarefas/rodadas.py` |
| Detalhes da tarefa | Atributos existentes em texto puro; prévia de destino da conversa permanece ausente | `menus/tarefas/janela.py`, `selecionar` |
| Barra de ações em 1 linha | Ação principal contextual à esquerda (`Conferir e integrar` em Pronto para conferir; comando do terminal nos demais estados) e **Mais ações ▾** à direita com todos os comandos da tarefa; atalhos `Alt+I` e `Ctrl+Shift+E` escopados à aba Tarefas | `menus/tarefas/janela.py`, `Janela.__init__`, `selecionar` e `montar_mais_acoes` |
| Motivo de indisponibilidade | Aviso compacto em texto puro na barra de ações quando há bloqueio ou provedor único, também nas dicas do menu e na descrição acessível; na aba Projetos, motivo junto aos botões | `menus/tarefas/janela.py` e `operacional.py`, `selecionar` |
| Rodapé unificado | Faixa de cotas à esquerda e `StatusRodape` em uma linha com reticências à direita | `menus/tarefas/cotas.py`, `FaixaCotas`; `menus/tarefas/janela.py`, `StatusRodape` |
| Cartão de vazio | Logo oficial, borda tracejada, título, orientação e botão Nova tarefa | `menus/tarefas/janela.py`, `Janela.__init__` e `mostrar` |
| Projetos | Hierarquia, formulários, relações, revisão e estados permitidos preservados; comandos em grade com motivos visíveis e rolagem | `menus/tarefas/operacional.py`, `Operacional` |
| Navegação estreita e rolagem natural | **Ver tarefa** e **Voltar às tarefas** abaixo de 940 pixels preservando seleção e foco; `InspetorRolavel` usa altura natural sem rolagem dupla | `menus/tarefas/janela.py`, `exibir_detalhe`; `menus/tarefas/aparencia.py`, `InspetorRolavel` |
| Cores, fontes e estados | Fichas por modo; misturas de interação conferidas em 4,5:1. Inter local, corpo de 14 px e rótulos de 13 px. Para largura fixa, JetBrains Mono, JetBrainsMono Nerd Font ou a fonte monoespaçada do sistema | `menus/tarefas/aparencia.py`, `cores_interacao`; `menus/tarefas/janela.py`, `aplicar_tema` |

A suíte Qt confere 1440×900, 1280×900, 1200×780 e 700×460 nos dois modos de
cor, ações visíveis sem rolagem dupla, foco na janela baixa, seleção após
atualização, grupos recolhidos, motivos de recusa, alternadores de Andamento e
Entrega, Rodadas sob demanda, provedor único e contraste mínimo de 4,5:1 nas
misturas de interação, incluindo o estado na linha selecionada e no painel
direito.

## O que o Core não entrega

A visão Rodadas mostra "sem dado" onde o Core não informa. Faltam:

- pareceres de rodadas antigas (`jangada-agentes --contexto-json` traz só o
  último, e `parecer_origem` de `--rodadas-json` é sempre nulo na versão 1);
- um campo que separe execuções de mesmo nome em `jangada-indicadores --json`.
  Com mais de um registro da sessão, a visão mostra o último da lista e avisa.

A faixa "Só você faz" fala só de coordenador esperando resposta. Falta uma
consulta que diga, por projeto cadastrado, quantos commits locais não foram
enviados ao remoto e qual comando faz o envio.
