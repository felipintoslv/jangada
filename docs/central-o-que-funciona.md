# Central de Tarefas: o que funciona

Inventário das abas e dos botões da Central, atualizado em 23/10/2026,
com referências aos arquivos e funções. A Central tem dois modos. Com `--real`
(`menus/tarefas/central.py:102`) ela consulta o Core e executa as ações. Sem
`--real` ela roda em simulação: mostra tarefas fictícias e não executa nada.

Legenda:

- **Real**: com `--real`, chama um comando do Core ou do Shell.
- **Simulado**: sem `--real`, só escreve na linha de status o que faria.
- **Leitura**: consulta e mostra; não muda estado.
- **Não existe**: aparece na prévia v2
  (`docs/historico/coordenacao-central/mockup-central/v2/README.md`), mas não na Central.

## Abas

| Aba | Onde | Situação | O que mostra ou faz |
|---|---|---|---|
| Sessões | `menus/tarefas/janela.py, Janela.__init__` | Real; simulado sem `--real` | Lista das sessões de `jangada-agentes --lista-json`, agrupada por estado. Sessões terminadas em `--coordenador` ficam fora (`menus/tarefas/dados.py:137`, `menus/tarefas/janela.py, atualizar`) |
| Sessões > Acompanhamento | `menus/tarefas/janela.py, Janela.__init__` | Leitura | Última mensagem e mudanças vistas nesta janela |
| Sessões > Saída do agente | `menus/tarefas/janela.py, Janela.__init__` | Leitura | Prévia de `jangada-agentes --previa`; na simulação, a mensagem fictícia |
| Sessões > Detalhes | `menus/tarefas/janela.py, Janela.__init__` | Leitura | Estado, autor, revisor, tarefa, ramo e pasta. Sessão encerrada: dados de `jangada-indicadores --json` |
| Sessões > Rodadas | `menus/tarefas/janela.py, Janela.__init__`, `menus/tarefas/rodadas.py:165` | Leitura; simulação não consulta | Contagem de rodadas, último resultado, lista de rodadas de `jangada-agentes --rodadas-json` (rodada, origem, resultado, revisor, modelo, data, tempo e apontamentos) e último parecer, como dado. Com Core sem a consulta, avisa que a lista ainda não está disponível |
| Sessões > Entrega | `menus/tarefas/janela.py, Janela.__init__`, `NIVEL_VALIDACAO` | Leitura | Prévia de `--integracao-json` antes da confirmação. Mantém o texto de validação local e as ações. Mostra "Nível de validação: desconhecido": a prévia não traz campo de nível e o Shell não tem contrato que o mapeie |
| Projetos e fila | `menus/tarefas/janela.py, Janela.__init__`, `menus/tarefas/operacional.py, Operacional.__init__` | Real; simulação não consulta | Projetos, atividades e tarefas da fila persistente. Acima da lista, as contagens "no projeto" do projeto selecionado (`contar_abertas`, `mostrar_contagem`), descritas em "Contagens no projeto" |
| Indicadores | `menus/tarefas/janela.py, Janela.__init__`, `menus/tarefas/indicadores.py, Indicadores.__init__` | Leitura; simulação não consulta | Custo por tarefa, procedência dos revisores, local contra agy e cotas |
| Aba Coordenadores | `menus/tarefas/coordenadores.py`, `ler_coordenadores`, `estado_coordenador`, `agrupar` e `mostrar_lista` | Leitura; simulação não consulta | Consulta versão 1 de `jangada-agentes --coordenadores-json`. Lista à esquerda, com a altura toda, em três grupos: **Ativos**, **Parados há mais de 7 dias (N)** e **Encerrados (N)**, os dois últimos recolhidos; grupo vazio de parados ou encerrados não aparece. Parado é o coordenador aguardando retomada ou parado com `atualizado` de mais de 7 dias ou sem horário válido; encerrado é o de ciclo encerrado; o resto é ativo. Clique, Enter ou Espaço no título abre e fecha o grupo, e o grupo aberto continua aberto entre consultas. Cada coordenador mostra nome e provedor e, embaixo, glifo, estado e "há N"; as tarefas ficam embaixo dele, sempre com glifo e texto (`estado_tarefa`). Distingue trabalhando, esperando você, resposta pronta, aguardando retomada e atuação encerrada. Sessão viva em trabalhando com último sinal de 15 min ou mais mostra "sem sinal há N min" (`idade_sem_sinal`). Preserva as tarefas recebidas, inclusive após interrupção ou hook concluído. A ausência dos campos de ciclo é indicada só no registro afetado; ações anteriores continuam úteis |
| Painel do coordenador | `menus/tarefas/coordenadores.py`, `mostrar_painel` e `aplicar_acoes` | Leitura | À direita da lista: nome e ações fixas na mesma linha, no topo, com a situação e o aviso pelo estado lado a lado logo abaixo; "Onde parou" ocupa a sobra do painel, com rolagem própria (com o exemplo da prévia, 12 linhas visíveis em 1200×780); abaixo dele, uma área compacta em letra menor com a última linha, a hora da atualização do registro, a hora da última consulta válida e as contagens, uma linha cada, cortadas na largura e com o texto inteiro na dica; na base, a caixa de mensagem fixa com Copiar e ir para a janela. Retomar só aparece em coordenador aguardando retomada; Finalizar atuação fica como antes. Última linha em texto puro, sem caracteres de controle. Na aba, o título "Coordenadores" some (a aba já tem o nome) e a linha de estado da consulta fica abaixo da lista; na coluna única ela volta ao topo. Ciclo da atuação e sessão runtime são independentes. Se a consulta falha ou volta inválida, a lista fica e o detalhe passa a "Última situação conhecida", sem afirmar o estado como atual, com o botão Atualizar (a consulta única da aba, sem consultas concorrentes e sem perder a seleção). O horário da última consulta válida só muda numa consulta ou reconferência válida; sem nenhuma desde a abertura da Central, o painel diz isso. Consulta válida tira a marca. Retomar e Finalizar atuação continuam reconferindo antes de agir. Mostra também as contagens "no projeto" do projeto cuja pasta é a do coordenador (`contagem_do_caminho`). "Onde parou" mostra o campo opcional `onde_parou` (até 2000 caracteres) em texto puro só de leitura, sem caracteres de controle nem troca de direção e com as quebras de linha (`texto_limpo`, `mostrar_onde_parou`), e "Registrado em" quando `onde_parou_em` é data com fuso. Sem o campo, ou vazio depois da limpeza, "Onde parou: sem registro"; no agy, com o motivo |
| Ordem e seleção da lista de coordenadores | `menus/tarefas/coordenadores.py`, `ordenar`, `agrupar` e `mostrar_lista` | Leitura | Dentro de cada grupo, atuações abertas primeiro, da mais recente para a mais antiga pelo `atualizado`; depois as demais, na mesma ordem. Sem horário válido e empates ficam depois, na ordem da consulta. Sem escolha anterior, seleciona o primeiro ativo; sem ativo, nenhum. A escolha continua entre consultas, e escolher um coordenador de grupo recolhido abre o grupo. Uma escolha que some não pula para outro coordenador |
| Faixa "Último coordenador" | `menus/tarefas/coordenadores.py`, `FaixaUltimo`, `atualizar_faixa` e `ver_ultimo` | Leitura | No alto da aba Sessões, o coordenador de atuação aberta mais recente, com projeto e provedor cortados com reticências quando não cabem e "há N" do `atualizado`. Ver onde parou seleciona o coordenador (na aba, na janela estreita) e põe o foco no bloco. Some sem atuação aberta, sem consulta válida e quando a consulta falha, sem erro próprio. Não abre, retoma nem finaliza |
| Faixa "Só você faz" | `menus/tarefas/coordenadores.py`, `faixa_voce` e `atualizar_faixa` | Leitura | No alto da aba, só quando algum coordenador está esperando você e a última consulta valeu: "Só você faz: responder ao coordenador de PROJETO" ou "responder a N coordenadores (...)". Não fala de commits, que o contrato versão 1 não informa. Some sem coordenador esperando e quando a consulta falha |
| Indicadores > Custo por tarefa | `menus/tarefas/indicadores.py, abrir_tarefa` | Leitura | Enter ou clique duplo leva à sessão na aba Sessões |

## Botões e atalhos

| Botão ou atalho | Onde | Situação | Efeito |
|---|---|---|---|
| Atualizar | `menus/tarefas/janela.py, Janela.__init__` | Real | Refaz a consulta das sessões |
| Avançar simulação | `menus/tarefas/janela.py, Janela.__init__`, `menus/tarefas/janela.py, avancar` | Simulado | Passa ao próximo dos quatro cenários fictícios |
| Novo projeto | `menus/tarefas/janela.py, abrir_novo_projeto` e `criar_pasta_vazia`; `menus/tarefas/projeto.py`, `NovoProjeto`, `Conferencia` e `AvisoGit` | Real; simulado sem pasta, git nem processo | Primeiro botão do trabalho, antes de Novo coordenador e Nova tarefa. O nome cria a pasta vazia em `JANGADA_PROJETOS` (padrão `~/Projetos`); um caminho ou "Escolher pasta existente" usa a pasta como está. A Central só lê o git (`git rev-parse --show-toplevel` e `git rev-parse --verify HEAD`), numa thread fora da linha da interface (a janela segue respondendo e o resultado volta por sinal), e nunca roda `git init`, `git commit` nem outro comando que escreva. Pasta que é raiz de repositório com commit é cadastrada por `jangada-projeto --projeto PASTA cadastrar`, e a Central oferece "Abrir coordenador neste projeto". Pasta sem repositório (ou sem commit) mostra "Esta pasta ainda não é um repositório git. Rode no terminal:" com `git -C PASTA init` e `git -C PASTA commit --allow-empty -m "Inicia repositório"` (caminho citado com `shlex.quote`), "Copiar comandos" e "Já rodei, conferir", que relê o git e, com ao menos um commit, cadastra e segue; sem commit mantém o aviso. Criar projeto, Escolher pasta existente e "Já rodei, conferir" passam pela mesma conferência: uma por vez, com nome e botões desligados até o fim do cadastro e só Fechar livre; fechar o diálogo durante a consulta do git descarta o resultado, sem mudar o campo nem cadastrar; com o cadastro já pedido ao Core, o `jangada-projeto` termina e o projeto entra na Central, mas o diálogo não muda e reabre destravado. Nada é apagado nem sobrescrito. O projeto vale na hora em Novo coordenador e Nova tarefa, antes de a consulta de Projetos e fila voltar |
| Nova tarefa | `menus/tarefas/janela.py, Janela.__init__` | Real; simulado sem `--real` (`janela.py, NovaTarefa.criar`) | Abre o formulário de nova tarefa |
| Nova tarefa > Escolher pasta | `menus/tarefas/janela.py, NovaTarefa.__init__` | Real | Escolhe a pasta do projeto |
| Nova tarefa > Nova pasta | `menus/tarefas/janela.py, NovaTarefa.criar_pasta`; `menus/tarefas/projeto.py`, `Conferencia` | Real; desligado na simulação | Cria a pasta vazia e mostra o mesmo aviso de Novo projeto, com a pasta já selecionada. A pasta nasce sem git |
| Nova tarefa > pasta sem git | `menus/tarefas/janela.py, NovaTarefa.conferir` e `pedir_git`; `menus/tarefas/projeto.py`, `Conferencia` e `AvisoGit` | Real | A conferência do git roda fora da linha da interface, com o formulário todo desligado (pasta, pedido, modo, opções e botões de ação, menos Fechar) e "Conferindo o repositório git da pasta..." na linha de aviso, para a tarefa sair com o que está na tela. Iniciar tarefa, Escolher pasta, Nova pasta e "Já rodei, conferir" passam pela mesma conferência, uma por vez; só o resultado da conferência atual muda o campo, com a pasta conferida. Fechar o formulário cancela a conferência, descarta o resultado e religa os campos; um cadastro de "Já rodei, conferir" já pedido ao Core termina e o projeto entra na Central, sem mudar o formulário; o prazo de 20 segundos da abertura só começa depois dela. Pasta escolhida que não é raiz de repositório com commit mostra o aviso de Novo projeto (comandos, "Copiar comandos", "Já rodei, conferir") e não abre a tarefa. "Já rodei, conferir" cadastra a pasta quando ela passa a ter commit |
| Nova tarefa > Opções avançadas | `menus/tarefas/janela.py, NovaTarefa.__init__` | Real | Mostra executor, revisor, segurança e delegação |
| Nova tarefa > Iniciar tarefa | `menus/tarefas/janela.py, NovaTarefa.criar` e `Janela.abrir_tarefa` | Real; "Criar tarefa simulada" na simulação | Abre o terminal da Central (`jangada-terminal --classe org.jangada.agente`) com um invólucro que roda `jangada-agente` com os argumentos em lista, sem `--janela`. A saída de erro vai também para `$XDG_RUNTIME_DIR/jangada-tarefas/aberturas/NOME.erro` (pasta 0700, arquivo 0600, também quando o terminal sobe depois de a Central fechar: o gravador roda com `umask 077` e a Central remove os arquivos `.erro` com mais de 60 segundos ao criar o seguinte). Se o agente sair com erro, o terminal fica aberto com "A tarefa não abriu. Enter fecha." Se a sessão não aparecer na lista, a Central reconsulta aos 15 segundos e, sem a sessão aos 20 segundos no total, mostra "A tarefa não abriu" com as últimas linhas desse arquivo, em texto simples, na barra de estado e no formulário |
| Painel de indicadores | `menus/tarefas/janela.py, Janela.__init__`, `menus/tarefas/janela.py, abrir_indicadores` | Leitura | Vai à aba Indicadores |
| Abrir terminal / Retomar no terminal | `menus/tarefas/janela.py, Janela.__init__`, `menus/tarefas/janela.py, focar` | Real; simulado | `jangada-agentes --focar` |
| Integrar pelo terminal | `menus/tarefas/janela.py, Janela.__init__`, `menus/tarefas/janela.py, finalizar` | Real; simulado | `jangada-agente-fim --integrar` no terminal |
| Conferir e integrar (Alt+I) | `menus/tarefas/janela.py`, `confirmar_entrega` e `integrar_interface` | Real; simulado | Mostra a entrega, pede confirmação e integra. A sessão permanece aberta, conforme a dica e o diálogo. Em [sessão de provedor único](#sessão-de-provedor-único), só mostra a entrega |
| Encerrar sem integrar (Ctrl+Shift+E) | `menus/tarefas/janela.py`, `confirmar_encerramento` e `finalizar` | Real; simulado | Pede confirmação com Não como padrão; chama `jangada-agente-fim` sem integrar. Na simulação, só informa a ação |
| Alt+2 a Alt+5 | `menus/tarefas/janela.py, Janela.__init__` | Leitura | Vai à aba de detalhe de mesmo número, com foco na barra de abas. Acompanhamento ficou sem atalho: Alt+1 é da coluna de coordenadores |
| Alt+1 | `menus/tarefas/coordenadores.py`, `focar_lista` | Leitura | Foco na lista de coordenadores |
| Alt+M | `menus/tarefas/coordenadores.py`, `focar_caixa` | Leitura | Foco na caixa de texto do coordenador |
| Ir para a janela (Alt+J) | `menus/tarefas/coordenadores.py`, `ir_para_janela` | Real; simulado | `jangada-agentes --focar` com a sessão do coordenador; disponível com sessão viva |
| Copiar e ir para a janela (Ctrl+Enter na caixa) | `menus/tarefas/coordenadores.py`, `copiar_e_ir` | Real; simulado | Copia e foca a janela; nada é colado nem enviado. Caixa de até 8 KiB, editável em qualquer estado; copiar exige sessão viva |
| Novo coordenador (Ctrl+N) | `menus/tarefas/coordenadores.py`, `NovoCoordenador` e `abrir_coordenador`; o botão fica na barra de comandos do topo | Real; desligado na simulação | Escolhe projeto cadastrado e provedor: claude, codex ou agy (Hydrogen High). Reconfere os dados por nova consulta e roda `jangada-coordenador --projeto PASTA --provedor P --janela`. Lança a janela por `startDetached`, com canais independentes; Core cria ou retoma. Sessão viva recebe somente foco. Atuação aberta sem processo mostra Retomar atuação e permite escolher o provedor |
| Faixa de cotas | `menus/tarefas/cotas.py`, `FaixaCotas` e `ConsultaCotas`; `menus/tarefas/janela.py`, `mostrar_cotas` | Real; leitura; na simulação mostra "Cotas: sem dado" e não consulta o Core | Linha fixa acima dos cartões, em todas as abas. Roda `jangada-router cotas` (sem `--atualizar`, sem `--permitir-remoto`) ao abrir e a cada 60 segundos, uma consulta por vez. Mostra o percentual de cada grupo por conta do agy, do Codex e "Claude: não medido aqui", o `renova_em` do menor percentual de cada provedor e "lido às HH:MM". Abaixo de 20% mostra texto, glifo Ⅱ e a cor de alerta das fichas. Grupo nulo mostra "sem dado" com o motivo (sem cache, cache vencido, consulta falhou, conta sem confiança). Se o Core mandar o campo opcional `ultimo` (última medida válida, já vencida; número de 0 a 100 e data com fuso), o grupo mostra esse número e a hora da medida, como `Gemini 95% (às 16:27)` ou `Gemini 95% (24/10 às 16:27)` quando não é de hoje, sem cor de alerta e sem "renova". Campo ausente ou inválido volta ao "sem dado". Só a faixa usa o `ultimo`: a cota Gemini do coordenador e as ações continuam lendo apenas o `percentual`. Core sem o comando, erro, prazo, saída grande ou JSON inválido mostram "Cotas: sem dado" e o motivo, sem diálogo. O comando de atualização aparece só como texto para o terminal. Em janela pequena usa até duas linhas, com formas resumidas e o texto inteiro na dica; abaixo de 640 de altura, uma linha só |
| Novo coordenador > cota Gemini | `menus/tarefas/coordenadores.py`, `CotaCoordenadorAgy` sobre a consulta de `cotas.py` (`cota_coordenador_agy`) | Real; leitura | Ao abrir o diálogo, usa a consulta única `jangada-router cotas` (sem `--atualizar`, sem `--permitir-remoto`, prazo de 30 segundos, saída de até 1 MiB) e lê o `percentual` do grupo `gemini` do agy. Com a conta `principal`, só ela vale; sem ela, valem todas as contas, e com mais de uma o texto lista cada conta, como "Cota Gemini: conta1 94%, conta2 99%."; conta sem dado aparece como "sem dado" e não desliga nada. Os grupos `3p` e `gemini-argon-wtu` não decidem. Todo número do `cotas.json` passa por `numero_de_fora`, que aceita só int ou float de 0 a 100. Com alguma conta de 20% em diante, a opção agy fica ativa. Com todas as contas medidas abaixo de 20%, fica desligada com "Cota Gemini abaixo de 20%" e o `renova_em` mais cedo. Sem conta medida (grupo ausente, `percentual` nulo, comando ausente, erro, prazo ou JSON inválido), a opção continua disponível com "Cota Gemini sem dado: o Core confere antes de abrir" e o comando de atualização como texto para o terminal |
| Novo coordenador > abertura sem sessão | `menus/tarefas/coordenadores.py`, `abrir_janela` e `conferir_abertura` | Real | Depois de "Abertura ou retomada solicitada", reconsulta a lista a cada segundo. Sem coordenador vivo do projeto e provedor em 20 segundos, troca o aviso por "O Core não abriu o coordenador", com a causa provável do provedor e o comando para rodar no terminal. O prazo é só do relógio e vence aos 20 segundos mesmo com consulta em curso; sem lista válida lida depois do pedido, o aviso diz que não foi possível conferir. Consulta que termina depois do vencimento não muda o aviso. Não captura a saída da janela |
| Retomar | `menus/tarefas/coordenadores.py`, `retomar_atuacao` | Real; desligado na simulação e no registro sem campos de ciclo | Exige atuação aberta, sem sessão e com disponibilidade `retomavel=True`. Reconfere identidade, ciclo, disponibilidade e sessão; lança a janela separada da Central, com projeto e provedor registrados |
| Finalizar atuação | `menus/tarefas/coordenadores.py`, `finalizar_atuacao` e `reconferencia_fim` | Real; desligado na simulação e no registro sem campos de ciclo | Sem sessão viva, pede confirmação de estado/diário salvo e saída voluntária. Reconfere os dados e executa `jangada-coordenador --finalizar SESSAO`; acompanha o resultado em QProcess, com prazo de 30 segundos. Preserva pendências e informa o resultado do Core. Com sessão viva, orienta salvar/sair e usar Ir para a janela |
| Atualizar rodadas | `menus/tarefas/rodadas.py:178` | Leitura; desligado na simulação | Refaz as três consultas da aba Rodadas |
| Indicadores > Atualizar | `menus/tarefas/indicadores.py, atualizar` | Leitura | Refaz `jangada-indicadores --json` |
| Indicadores > cartões | `menus/tarefas/indicadores.py, Indicadores.escolher` | Leitura | Troca a tabela de detalhe; o cartão Cotas troca a tabela pelas barras |
| Indicadores > Cotas | `menus/tarefas/indicadores.py`, `PainelCotas` e `mostrar_cotas`; `menus/tarefas/cotas.py`, `linhas_de_barras` e `resumo_cotas` | Leitura; simulação mostra "sem dado" | Quarto cartão, com a menor cota medida (ou "sem dado") e de qual conta e grupo. Com ele escolhido, uma barra horizontal por grupo de cada conta do agy e do Codex, com o rótulo, o número em texto ao lado (`62%`) e "renova HH:MM" quando o Core traz. Abaixo de 20% a barra usa a cor de alerta das fichas, com o glifo Ⅱ e o texto. Grupo com só o `ultimo` mostra a barra em tom apagado e `95% (às 16:27)`, sem alerta. Grupo sem dado mostra a barra vazia e "sem dado" com o motivo. "Claude: não medido aqui" vem sem barra. Sem leitura, a área mostra a mesma frase da faixa. Usa a consulta da faixa: sem processo nem temporizador novos. Cada barra tem nome acessível com a linha inteira; a área de barras entra na ordem de foco depois da tabela e rola com as setas |
| Projetos e fila > Cadastrar projeto | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, cadastrar` | Real; desligado na simulação | `jangada-projeto` cadastrar |
| Projetos e fila > Nova atividade | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, atividade` | Real; desligado na simulação | Cria atividade no projeto |
| Projetos e fila > Importar plano | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, importar` | Real; desligado na simulação | `jangada-fila --importar` |
| Projetos e fila > Atualizar | `menus/tarefas/operacional.py, Operacional.__init__` | Leitura | Refaz a consulta da fila |
| Projetos e fila > Pausar, Retomar, Cancelar, Repetir | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, agir` | Real; desligado na simulação | `jangada-task` com a ação; Cancelar pede confirmação |
| Projetos e fila > Instruções de revisão | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, revisao` | Leitura | Mostra como revisar no terminal; não aprova |
| Projetos e fila > Acompanhar sessão | `menus/tarefas/operacional.py, Operacional.__init__`, `menus/tarefas/operacional.py, acompanhar` | Leitura | Seleciona a sessão ligada à tarefa |
| Projetos e fila > Ctrl+F | `menus/tarefas/operacional.py, Operacional.__init__` | Leitura | Busca nos detalhes |
| Filtro por estado no resumo | `menus/tarefas/janela.py`, `filtrar_estado` | Leitura | Quatro cartões com contagens globais. Clicar novamente desfaz o filtro |
| Busca e filtro de projeto em Sessões | v2 `README.md:20` | Não existe | |
| Limpar filtros | `menus/tarefas/janela.py`, `limpar_busca` | Leitura | Recupera todos os grupos |
| Ação indisponível com motivo | `menus/tarefas/janela.py` e `operacional.py`, `selecionar` | Leitura | Motivo junto aos botões e na descrição acessível. As recusas permanecem as mesmas |
| Prévia do destino da conversa em Detalhes | v2 `README.md:29` | Não existe | |
| Etapas recolhidas na Entrega | v2 `README.md:31` | Não existe | |
| Voltar às sessões | `menus/tarefas/janela.py`, `exibir_detalhe` | Leitura | Abaixo de 940 pixels, volta à lista com foco e seleção preservados |
| Prévia do terminal e do encerramento | v2 `README.md:83` | Não existe | Encerrar pede confirmação; a prévia do comando não existe |
| Rodar `jangada-validar` | | Não entra | A validação é do autor, dentro do isolamento |

Na coluna de coordenadores, o provedor `agy` aparece como "agy (Hydrogen High)".
Um provedor que a Central não conhece aparece como "provedor não reconhecido
por esta Central" e desliga Retomar e Finalizar atuação, com o motivo no painel
(`menus/tarefas/coordenadores.py`, `provedor_desconhecido` e `mostrar_painel`).
A Central não mostra o modelo registrado, que o Core não exporta.

Na coluna de coordenadores, uma tarefa com `viva=False` aparece como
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
da aba Projetos e fila (`menus/tarefas/operacional.py, atualizar`). As tarefas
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
A aba mostra "Nível de validação: desconhecido" em toda entrega. Marca de
aprovação, texto livre, parecer e status de turno não determinam nível. Se o
Core passar a informar um campo explícito, o mapeamento entra em
`NIVEL_VALIDACAO` com teste; hoje não há contrato no Shell que o sustente.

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

O aviso aparece na coluna Tarefa e na dica da linha, na situação do detalhe, na
aba Detalhes e na dica da barra. O texto do Core perde os caracteres de controle
e de troca de direção e vai até 200 caracteres. `ate` só vale como inteiro de 0
a 253402300799; perto do limite, a conversão para a hora local ainda pode
falhar, e o aviso passa a "situação desconhecida".

**Durante a consulta, em toda sessão.** Ao iniciar a prévia, a aba Entrega troca
o texto anterior por "Consultando a entrega da sessão NOME."; se a prévia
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

**Entrega.** Conferir e integrar mostra a prévia na aba Entrega e para ali: não
pergunta, não integra e não inicia processo com `--confirmacao`
(`menus/tarefas/janela.py`, `entrega_do_modo` e `mostrar_entrega_unica`). O texto
abre com "Não houve revisão de outro provedor", diz se a marca do próprio
provedor corresponde aos SHA exibidos e traz o comando
`jangada-agente-fim --integrar SESSAO` para copiar. "Independência" é sempre
"Não". Integrar pelo terminal continua: lá o usuário confirma.

- A sessão é do modo se a lista, no clique ou agora, ou a prévia trouxer o campo.
  A decisão é refeita depois do diálogo de confirmação, porque a lista continua
  sendo consultada enquanto ele está aberto.
- `marca` e `marca_atual` do topo da prévia vêm vazias nessa sessão. As da
  aprovação do próprio provedor ficam dentro de `provedor_unico`.
- O parecer traz `APROVADO_PROVEDOR_UNICO`, que contém `APROVADO`: compare o
  valor inteiro, nunca um pedaço do texto.

**Rodadas.** `aprovado_provedor_unico` aparece como "aprovada só pelo próprio
provedor". Rodada com o campo `provedor_unico` ganha "(não é independente)",
qualquer que seja o resultado; "Último resultado" segue a mesma regra. Resultado
que a Central não conhece aparece como veio (`menus/tarefas/indicadores.py`,
`resultado` e `ultimo_resultado`).

**Indicadores.** Em Procedência dos revisores, as linhas do modo vêm por último,
com "(provedor único)" no nome, e ficam fora da maior taxa e da soma de casos do
cartão. Em Custo por tarefa, a dica da linha diz que a sessão é de provedor
único (`menus/tarefas/indicadores.py`, `linhas`, `resumo` e `escolher`).

## Uso em janela reduzida

A janela tem mínimo de 700×460.
Abaixo de 1360 pixels de largura, os coordenadores ficam numa aba;
Alt+1 e Alt+M levam até ela. Projeto e atualização saem das colunas de
Sessões e continuam no detalhe. A coluna Estado reserva espaço para o texto.
Abaixo de 940 pixels, Ver acompanhamento da seleção alterna lista e detalhe.
Voltar às sessões recupera o foco na mesma seleção. Na janela baixa, o
detalhe inteiro permite rolagem; o foco traz a ação para a área visível.
O painel de sessão e a aba Rodadas permitem rolagem sem comprimir o conteúdo.
Encerrar fica separado das ações de integração e Ctrl+X permanece disponível
para recortar texto nos campos editáveis.

Quando o próprio widget dos coordenadores tem menos de 900 pixels de largura
(a aba numa janela estreita ou a coluna lateral de 300 pixels a partir de 1360),
ele vira coluna única: um seletor de coordenador no topo, com os grupos como
títulos, a linha "Tarefas" no painel e Ir para a janela,
Finalizar atuação e Atualizar no menu **Mais**. Retomar e Copiar e ir para a
janela ficam soltos. Alt+1 leva ao seletor, e Alt+J e Alt+M continuam valendo.
Na largura maior, a lista volta e reserva pelo menos 190 pixels de altura.
Quando nem o mínimo do painel cabe na altura da aba, a aba inteira rola. Sem
seleção, mostra apenas a orientação para escolher um coordenador, sem a caixa
vazia.

Com menos de 640 pixels de altura, a janela entra no modo baixo e o topo se
compacta (`Janela.resizeEvent`): margens de 8 pixels em cima e embaixo e 6 entre
as faixas; comandos na linha do cabeçalho, e, abaixo de 1080 de largura, Novo
projeto, Novo coordenador, Painel de indicadores e Vigia no menu **Mais**, com o
mesmo texto, a mesma dica e o mesmo estado de cada botão (Ctrl+N continua
valendo); faixa de cotas em uma linha, com a forma mais completa que couber,
cortada com reticências quando nem a mais curta cabe, e o texto inteiro na dica;
os quatro cartões viram botões baixos com número, glifo e nome curto (Responder,
Em execução, Interrompidas, Conferir), com o nome inteiro na dica e no nome
acessível, e o mesmo filtro. Na coluna única dos coordenadores, o seletor sobe
para a linha das ações, e nome, situação, tarefas e a área compacta ficam atrás
do botão **Detalhes ▸**, que começa recolhido e mantém o estado entre consultas
até o modo mudar; o mínimo do "Onde parou" cai para 3 linhas. Com o exemplo da
prévia em 700×460, a área das abas fica com 312 pixels e a aba Coordenadores
mostra ações, "Onde parou" (4 linhas) e a caixa sem rolar. Os widgets são os
mesmos, então foco, seleção e filtro passam pela troca; de 640 para cima o topo
volta ao de antes.

Em Projetos e fila, erros da consulta aparecem numa linha com a contagem.
Detalhes dos erros abre o diálogo com o texto completo sob demanda.
As ações continuam bloqueadas enquanto houver erros.

## Correspondência com a prévia v2

A Central continua em Qt, usando as fichas pessoais validadas e a reserva
do mesmo modo quando necessário. Nenhuma consulta ou autorização nova do
Core foi acrescentada. As contagens vêm das sessões consultadas.

| Elemento da prévia | Central após T3b | Fonte da implementação |
|---|---|---|
| Logo, título e comandos | Logo oficial; Nova tarefa cheia; comandos preservados, em duas linhas na janela estreita e numa linha com o menu Mais na janela baixa | `menus/tarefas/janela.py`, `Janela.__init__` e `resizeEvent` |
| Quatro cartões de resumo | Contagem global por estado; clique filtra e segundo clique desfaz; foco pelo teclado; botões baixos com nome curto abaixo de 640 de altura | `menus/tarefas/aparencia.py`, `CartaoResumo`; `janela.py`, `filtrar_estado` |
| Contagem por grupo | Total visível no título, sem perder o recolhimento quando o total muda | `menus/tarefas/janela.py`, `mostrar` e `filtrar_sessoes` |
| Busca e filtro de projeto | Permanecem ausentes em Sessões; a busca dos detalhes da fila foi preservada | `menus/tarefas/operacional.py`, `buscar` |
| Limpar filtros | Recupera a lista; vazio filtrado oferece o mesmo comando | `menus/tarefas/janela.py`, `limpar_busca` |
| Abas principais e de detalhe | Sublinhado de 2 px na primária; Qt conserva navegação e foco. Rodadas e Indicadores continuam disponíveis | `menus/tarefas/janela.py`, `aplicar_tema` e `ir_para_aba` |
| Lista e tabela compacta | Quatro colunas; cabeçalho elevado sem bordas; linhas com 4 px de preenchimento; rolagem de 8 px | `menus/tarefas/janela.py`, `aplicar_tema` |
| Seleção, situação e próxima ação | Mantidas; navegação da fila, dos indicadores e do coordenador limpa o filtro que esconderia o destino | `menus/tarefas/janela.py`, `selecionar` e `selecionar_nome` |
| Acompanhamento e linha do tempo | Última mensagem e eventos observados nesta janela, com hora e linha vertical. Até 50 eventos, sem inventar histórico anterior | `menus/tarefas/aparencia.py`, `LinhaTempo`; `janela.py`, `acompanhar_mudancas` |
| Saída do agente | Prévia existente preservada, com seleção de texto e posição da leitura | `menus/tarefas/janela.py`, `exibir_atividade` e `previa_fim` |
| Detalhes e destino da conversa | Atributos existentes preservados; prévia de destino e critérios adicionais do HTML permanecem ausentes | `menus/tarefas/janela.py`, `selecionar` |
| Entrega | Prévia, revisão, verificações e SHA continuam no texto conferido antes da confirmação; etapas recolhidas permanecem ausentes | `menus/tarefas/janela.py`, `confirmar_entrega` e `integracao_fim` |
| Ação principal cheia | Nova tarefa; Abrir/Retomar terminal ou Conferir e integrar conforme a seleção. Destaque não certifica aprovação | `menus/tarefas/janela.py`, `selecionar` e `aplicar_tema` |
| Motivo de indisponibilidade | Texto junto a cada ação de sessão e da fila, também na descrição acessível. Reflete seleção, erro, concorrência, finalização ou estado já conferidos | `menus/tarefas/janela.py` e `operacional.py`, `selecionar` |
| Terminal e integração | Mesmos comandos, prévia exata, confirmação separada, travas e recusas. Revisão continua conferida pelo Core na ação, sem nova consulta antecipada | `menus/tarefas/janela.py`, `focar`, `integrar_interface` e `finalizar` |
| Encerramento separado | Tom de Falhou misturado à superfície, borda translúcida e orientação entre integração e encerramento; Ctrl+Shift+E preservado | `menus/tarefas/aparencia.py`, `cores_interacao`; `janela.py`, `confirmar_encerramento` |
| Cartão de vazio | Logo oficial, borda tracejada, título, orientação e Nova tarefa ou Limpar filtros | `menus/tarefas/janela.py`, `Janela.__init__` e `filtrar_sessoes` |
| Projetos e fila | Hierarquia, formulários, relações, revisão e estados permitidos preservados; comandos em grade com motivos visíveis e rolagem | `menus/tarefas/operacional.py`, `Operacional` |
| Navegação estreita | Lista e detalhe alternados em 700×460; retorno mantém seleção e foco. Ações e conteúdo acessíveis por rolagem | `menus/tarefas/janela.py`, `exibir_detalhe`; `aparencia.py`, `InspetorRolavel` |
| Cores, fontes e estados | Fichas por modo; misturas de interação conferidas em 4,5:1. Inter e JetBrains Mono locais, corpo de 14 px e rótulos de 13 px | `menus/tarefas/aparencia.py`, `cores_interacao`; `janela.py`, `aplicar_tema` |

A suíte Qt confere 1440×900, 1200×780 e 700×460 nos dois modos de cor,
ações visíveis no desktop, foco na janela baixa, seleção após atualização,
grupos recolhidos e motivos de recusa. O menor contraste medido foi 5,07:1,
incluindo as misturas de interação, acima do mínimo exigido de 4,5:1.

## O que o Core não entrega

A aba Rodadas mostra "sem dado" onde o Core não informa. Faltam:

- pareceres de rodadas antigas (`jangada-agentes --contexto-json` traz só o
  último, e `parecer_origem` de `--rodadas-json` é sempre nulo na versão 1);
- um campo que separe execuções de mesmo nome em `jangada-indicadores --json`.
  Com mais de um registro da sessão, a aba mostra o último da lista e avisa.

A faixa "Só você faz" fala só de coordenador esperando resposta. Falta uma
consulta que diga, por projeto cadastrado, quantos commits locais não foram
enviados ao remoto e qual comando faz o envio.
