# Central de tarefas

Cada aba e cada botão, com a função que o implementa, estão em
[O que funciona na Central](central-o-que-funciona.md).

Capturas no modo de simulação com a paleta turquesa (modos escuro e claro).

![Central de tarefas no modo escuro com a paleta turquesa](imagens/central-sessoes-escuro.png)

![Central de tarefas no modo claro com a paleta turquesa](imagens/central-sessoes-claro.png)

`jangada-tarefas`, `SUPER + SHIFT + A` e `SUPER + CTRL + A` abrem a Central;
`SUPER + A` a abre com o formulário Nova tarefa. Há uma janela só: se ela já
está aberta, recebe o foco. A aparência segue o guia
[identidade visual](identidade-visual.md).

## Acompanhamento

Cada sessão representa uma tarefa. Pendências aparecem primeiro, seguidas
por interrupções, trabalho em andamento e tarefas prontas para conferir.

A janela observa os arquivos de estado e consulta de novo quando eles mudam,
preservando a seleção. Eventos próximos são agrupados por 200 ms, com espera
máxima de 1 segundo. Sem mudança, a consulta roda a cada 30 segundos, como reserva.
Uma falha preserva os últimos dados e o histórico, com aviso de erro; as ações
sobre sessões ficam desabilitadas até a próxima consulta bem-sucedida.
O detalhe mostra última atividade, saída recente do terminal e até 50 mudanças
observadas nesta janela. O histórico começa ao abrir a Central, fica em memória
e recomeça quando a execução da sessão muda. Sessões que saem da lista deixam
de ser acompanhadas. O tempo ao lado do projeto, na lista, usa a data
publicada pelo agente, sem tratar uma consulta recente como atividade recente.

**Pronto para conferir** corresponde ao estado `concluido` dos hooks.
Ele não confirma conclusão da tarefa nem aprovação da entrega.
Os hooks não registram falha da tarefa nem integração. Por isso, a Central
não deriva os estados Falhou e Integrada; encerramentos removem a sessão da lista.
Perguntas e permissões são atendidas no terminal, pelo botão **Responder no
terminal**. Em sessões interrompidas, o mesmo botão vira **Retomar no terminal**;
nas demais, **Abrir terminal**. Aprovar permissões e enviar respostas pela
própria Central ficam fora desta versão.

## Integrar e encerrar

Na tarefa selecionada, **Conferir e integrar** (`Alt+I`) consulta
`jangada-agentes --integracao-json` e mostra arquivos, linhas, revisão e SHA.
A confirmação gráfica vincula base e candidato; `jangada-agente-fim`
exige aprovação independente e reconfere a marca sob a trava.
A Central não aprova entregas; a indicação local informa o registro disponível,
sem certificar uma passagem quando falta dado. Em sessão de provedor único, o
botão [só mostra a entrega](central-o-que-funciona.md#sessão-de-provedor-único).
A integração gráfica mostra seu resultado na aba Entrega e impede fechar a
Central enquanto está em curso.

No menu **Mais ações**, **Integrar pelo terminal** preserva o diagnóstico e as
confirmações originais. **Encerrar sem integrar** (`Ctrl+Shift+E`) pede
confirmação e chama `jangada-agente-fim` sem integração. As duas ações pelo
terminal mantêm as conferências, a revisão e a confirmação de descarte quando
há alterações sem commit. Os terminais abertos pela Central e os agentes
continuam quando ela fecha.

Enquanto a ação está em andamento, outra ação de encerramento para a mesma
sessão fica bloqueada, inclusive ao reabrir a Central. Isso evita uma segunda
integração durante uma operação sem acompanhamento.
Se o terminal sair antes de iniciar a ação, o bloqueio é liberado após dez segundos.
Cada tentativa usa uma pasta própria; um terminal atrasado não inicia a tentativa anterior após a liberação.
Se o terminal for morto à força depois de iniciar a ação, sem executar a limpeza,
o bloqueio permanece até encerrar a sessão gráfica. Registros inconsistentes
(como duas tentativas na mesma pasta) também mantêm esse bloqueio.

## Nova tarefa

**Nova tarefa** pede projeto e pedido, com modo **Recomendado**.
Esse modo escolhe o primeiro executor instalado na ordem de
`jangada-agente --capacidades-json`, atualmente Claude e depois Codex.
Revisor, segurança e delegação seguem os padrões configurados do lançador.
As opções avançadas ficam recolhidas e oferecem Claude, Codex e os perfis
configurados (`claude-codex`, `codex-claude` e os pessoais), além de revisor e
delegação. O perfil define executor, revisor e delegação. O agy não é
executor: aparece só como opção de revisor e de delegação. A opção antiga **Sem isolamento**
continua no formulário, mas é ignorada com aviso: o agente roda isolado.
Alterar um controle seleciona o modo Personalizado; recolher a área preserva as escolhas.

**Iniciar tarefa** abre o agente num terminal da Central. Se ele falhar, o terminal
fica aberto com a mensagem, e a Central mostra as últimas linhas do erro quando a
tarefa não entra na lista em 20 segundos: a Central reconsulta aos 15 e conclui aos 20.
A criação de sessões pelo terminal continua disponível com `jangada-agente`.

## Novo projeto e conferência do git

O menu **Mais** do topo reúne **Novo projeto**, **Novo coordenador** e **Vigia**,
ao lado do botão **Nova tarefa**. **Novo projeto** pede o nome (ou uma pasta existente) e cria a
pasta vazia em `JANGADA_PROJETOS`. A Central não inicia o git nem faz commit: só
lê o repositório. Pasta que já é repositório com commit é cadastrada, e a Central
oferece abrir o coordenador nela. Pasta sem repositório mostra o aviso "Esta pasta
ainda não é um repositório git. Rode no terminal:" com os dois comandos
(`git -C PASTA init` e `git -C PASTA commit --allow-empty -m "Inicia repositório"`),
**Copiar comandos** e **Já rodei, conferir**, que cadastra a pasta quando ela já
tem ao menos um commit. Nenhum arquivo é apagado ou sobrescrito.

**Nova pasta**, no formulário Nova tarefa, usa o mesmo caminho e deixa a pasta selecionada.
Uma pasta escolhida que não é repositório git mostra o mesmo aviso, em vez de
seguir para uma abertura que falharia. A conferência do git roda fora da linha da
interface: o formulário mostra "Conferindo o repositório git da pasta...", fica
desligado até a resposta, menos Fechar, e a janela segue respondendo; o prazo de
20 segundos da abertura só começa depois dela. Todos os botões que conferem o git
(Iniciar tarefa, Escolher pasta, Nova pasta, "Já rodei, conferir" e os de Novo
projeto) passam pela mesma conferência, uma por vez, e só o resultado da
conferência atual muda o campo. Fechar o diálogo cancela a conferência e
descarta o resultado; um cadastro já pedido ao Core termina e o projeto entra na
Central, sem mudar o diálogo.

**Vigia** abre `jangada-vigia janela` em processo próprio, que segue aberto
quando a Central fecha; na simulação o botão fica desligado
(veja [Jangada Vigia](vigia/README.md#janela-da-conversa-fase-2c)).

## Contador na barra

Na Waybar, `custom/agentes` conta tarefas, andamento, pendências, interrupções e
tarefas prontas para conferir. O contador consulta a cada dez segundos, com
atualização imediata pelo sinal 10 dos hooks, reservado aos estados das sessões.
Ele também limpa estados órfãos e registra as interrupções; a janela só lê os registros.
Clique abre ou foca a Central; botão direito abre Nova tarefa.
Uma consulta que falha aparece como erro. Sem o Core instalado, o texto é
"Tarefas 0", com o motivo na dica.
O consumo do Claude está disponível em `jangada-consumo --curto`, do Core.

## Instalação e atualização

As dependências `python-pyqt6` e `qt6-svg` já pertencem à etapa 10 da instalação.
Se faltarem, instale-as antes de abrir a Central.
Uma instalação nova usa os padrões da etapa 40. Em instalações existentes,
`jangada-sistema-update` aplica `202610031500-central-tarefas.sh` pelo migrador.
A migração guarda cópia de segurança e altera apenas os comandos anteriores
conhecidos em uma cópia própria da Waybar, preservando comentários e controles
personalizados. Sem cópia própria, a barra usa o padrão atualizado. Depois da
atualização, rode `jangada-barra` para carregar o módulo.

Para conferir a migração sem aplicar, na cópia instalada:

```sh
JANGADA_SIMULAR=1 bash "$JANGADA_PATH/migrations/202610031500-central-tarefas.sh"
```

Para revisar o visual no worktree, sem agentes ou configuração ativa:

```sh
JANGADA_PATH="$PWD" bin/jangada-tarefas --simular
```

Os comandos antigos `jangada-agentes --janela`, `--painel`,
`--janela-anterior`, `--painel-anterior` e `jangada-tarefas --anterior`
encaminham para a Central de tarefas. `JANGADA_CENTRAL` deixou de selecionar
outra interface.

## Atuação dos coordenadores

![Aba Coordenadores da Central de tarefas com a paleta turquesa](imagens/central-coordenadores-escuro.png)

A aba Coordenadores segue a proposta A+C da prévia de 02/12/2026
(`docs/previas/coordenadores-20261202`): lista à esquerda, com a altura toda,
em três grupos (**Ativos**, **Parados há mais de 7 dias** e **Encerrados**, os
dois últimos recolhidos) e as tarefas embaixo de cada coordenador; à direita,
o nome e as ações fixas no topo, "Onde parou" como a maior área, com rolagem
própria, uma área compacta com a última linha, os horários e as contagens, e a
caixa de mensagem fixa na base. **Retomar** só aparece em coordenador aguardando retomada. A faixa
**Só você faz** aparece no alto da aba quando algum coordenador espera resposta.
Com menos de 900 pixels de largura, a aba vira coluna única, com um seletor de
coordenador no topo e as ações secundárias no menu **Mais**. Se a janela também
tem menos de 640 pixels de altura, o seletor sobe para a linha das ações e o
botão **Detalhes ▸** guarda nome, situação, tarefas e a área compacta, para que
ações, "Onde parou" e a caixa caibam sem rolar.

**Janela baixa.** Abaixo de 640 pixels de altura, a Central reduz margens e
espaçamentos. Nada some: cada informação e cada ação continuam a um
clique, pelo teclado. Os detalhes estão em
[uso em janela reduzida](central-o-que-funciona.md#uso-em-janela-reduzida).

A aba distingue o ciclo da atuação da sessão em execução.
Com `ciclo=aberta` e sem processo, mostra **aguardando retomada** e mantém as
tarefas. Resposta pronta (`concluido`) e hook encerrado não finalizam a atuação.
O ciclo só termina por fechamento explícito no Core.

Esc, erro do provedor e, no agy, `/exit` e pedido de permissão não chamam
hook, e o registro de uma sessão viva fica em `trabalhando`. Quando o último
sinal tem 15 minutos ou mais, a Central mostra **trabalhando · sem sinal há N
min** (ou horas, ou dias) e avisa que o cliente pode ter parado sem avisar. Ela
não troca o estado: só a janela do coordenador confirma se ainda há trabalho.

**Onde parou.** Dentro de cada grupo, a lista põe primeiro as atuações
abertas, da mais recente para a mais antiga pelo `atualizado`, e depois as
demais na mesma ordem; sem escolha anterior, o primeiro ativo fica
selecionado. No meio do painel, abaixo das ações, aparece o campo
`onde_parou` do registro (a seção "O que falta" da última resposta, gravada
pelo Core) como texto puro, sem caracteres de controle nem troca de direção,
com as quebras de linha e a data "Registrado em" quando `onde_parou_em` é uma
data com fuso. O bloco ocupa a sobra do painel e rola sozinho; a última linha,
os horários e as contagens ficam logo abaixo, em letra menor, uma linha cada, com
o texto inteiro na dica. Sem o campo, mostra "Onde parou: sem registro"; no agy, que
não envia a resposta final, diz isso. No alto da aba Tarefas, uma faixa
mostra o coordenador de atuação aberta mais recente ("Último coordenador:
PROJETO (PROVEDOR), há N") e **Ver onde parou**, que o seleciona na aba
Coordenadores. A faixa some sem atuação aberta e quando a consulta falha, e
não abre, retoma nem finaliza nada.

**Retomar** usa projeto e provedor registrados. Em **Novo coordenador**, um
projeto com atuação aberta oferece retomada, com escolha explícita do provedor.
Ambos chamam `jangada-coordenador --projeto CAMINHO --provedor P --janela`;
o Core decide entre criar e retomar. Uma sessão viva recebe somente foco na
mesma janela. Trocar provedor exige saída voluntária anterior. A Central e o
login não iniciam coordenações automaticamente.

**Provedores.** O seletor de **Novo coordenador** oferece `claude`, `codex` e
`agy (Hydrogen High)`. O Core abre o agy com modelo fixo e grava `provedor: "agy"`
no registro; a Central mostra esse nome na lista e no painel. Um provedor que
esta Central não conhece, trazido por um Core mais novo, não derruba a lista:
a linha aparece com "provedor não reconhecido por esta Central", e Retomar e
Finalizar atuação ficam desligados nela, com o motivo no painel. Em Novo
coordenador, um projeto cujo coordenador tem provedor desconhecido e atuação
aberta não pode ser aberto por ali.

**Faixa de cotas.** Fica à esquerda no rodapé da janela, ao lado da linha de
estado, visível em todas as abas. Mostra, na ordem do `cotas.json`,
cada conta do agy (`agy principal`, `agy reserva`) com os grupos e o percentual
(`gemini` como "Gemini", `gemini-argon-wtu`, de caches antigos, como "Argon",
os demais pelo identificador), o Codex com o percentual do grupo `codex` e o Claude como "não
medido aqui". O `renova_em` aparece em horário local curto junto do grupo de menor
percentual de cada provedor, e "lido às HH:MM" vem do campo `gerado`. Só aparece
percentual que veio no JSON e passou por `numero_de_fora`; nada é estimado.

Grupo abaixo de 20% mostra o texto "abaixo de 20%", o glifo Ⅱ e a cor de alerta das
fichas. É só um alerta visual e não impede abrir o coordenador. A cor nunca vai
sozinha e não há cor por provedor. Grupo com `percentual`
nulo mostra "sem dado" e o motivo: cache ausente (`sem_cache`), cache vencido
(`cache_vencido`), consulta falhou (`consulta_falhou`) ou conta sem confiança
(`conta_sem_confianca`). Motivo desconhecido mostra só "sem dado". Quando o Core
manda a última medida, já vencida, no campo `ultimo`, o grupo mostra esse número e
a hora dela, como "Gemini 95% (às 16:27)", sem alerta.

Com Core sem o comando, erro, prazo esgotado, saída grande demais ou JSON inválido,
a faixa mostra "Cotas: sem dado" e o motivo curto, sem diálogo de erro. Sempre que
houver "sem dado", a dica da faixa traz o comando que o dono roda no terminal:
`jangada-router cotas --atualizar --permitir-remoto`. A Central nunca roda esse comando.

A consulta é `jangada-router cotas`, a mesma do diálogo Novo coordenador, uma só
por vez. Roda ao abrir a Central e a cada 60 segundos, em segundo plano, sem shell,
sem `--atualizar` e sem `--permitir-remoto`. Durante uma nova consulta, a faixa
mantém a última leitura. Na simulação a faixa mostra "Cotas: sem dado" e a
Central não consulta o Core.

A faixa ocupa uma linha. Se o texto completo não cabe, ela usa uma forma
resumida, com o menor grupo de cada provedor ou a menor cota com a contagem de
"sem dado". Se nem o resumo cabe, a linha termina em reticências. A dica guarda
o texto inteiro.

**Cota Gemini.** Ao abrir Novo coordenador, a Central usa a consulta de `jangada-router cotas`
da faixa (se há uma em andamento, espera por ela e não abre outra), com prazo de
30 segundos e limite de 1 MiB na saída. Esse comando só lê o que o Core já tem
em disco e nunca consulta o agy. A Central usa o `percentual` do grupo `gemini`
do agy, que o Core calcula como a menor das janelas ativas. Os outros grupos
(`3p` e o antigo `gemini-argon-wtu`) não decidem. Se a conta `principal` existe,
só ela vale, e sem o grupo nela o resultado é sem dado. Sem `principal`, valem
todas as contas do agy: com uma só, o texto traz o percentual
("Cota Gemini: 94%."); com mais de uma, traz cada conta na ordem do `cotas.json`
("Cota Gemini: conta1 94%, conta2 99%."), e conta sem o grupo ou com `percentual`
nulo aparece como "sem dado" sem desligar nada. Com alguma conta acima de zero,
inclusive 0,4%, a opção fica ativa. Um percentual positivo arredondado para 0%
no texto continua permitindo a abertura e não é anunciado como cota esgotada.
Com todas as contas medidas em zero, a opção fica desligada com
"Cota Gemini acabou" e a data de `renova_em` mais cedo
entre elas, quando o Core a informa. Sem conta medida, com o comando ausente
(Core anterior), com erro, prazo esgotado ou JSON inválido, a opção continua
disponível e o diálogo avisa "Cota Gemini sem dado: o Core confere antes de
abrir", seguido do mesmo comando de atualização da faixa.

**Abertura sem sessão.** Depois de "Abertura ou retomada solicitada", a Central
reconsulta a lista a cada segundo. Se em 20 segundos não aparecer coordenador
vivo daquele projeto e provedor, o aviso passa a "O Core não abriu o coordenador",
com a causa provável de cada provedor e o comando
`jangada-coordenador --projeto PASTA --provedor P` para rodar no terminal. Para o
agy a causa provável é cota Gemini ou catálogo do Hydrogen: o Core confere os dois antes de
criar a sessão e, se falhar, só escreve o motivo na saída de erro. O prazo é só do relógio da Central e vence aos 20 segundos mesmo com uma
consulta da lista em curso. Se nenhuma lista válida, lida depois do pedido, chegou
antes do vencimento (consulta falhou, expirou ou veio inválida), o aviso passa a
"Não foi possível conferir se o Core abriu o coordenador", com o mesmo comando, e
não afirma que o Core não abriu. Uma consulta que termina depois do vencimento não
reabre o acompanhamento nem muda o aviso. A janela continua destacada e a Central
não captura essa saída. Um aviso de outra ação, posto nesse intervalo, não é
substituído.

**Finalizar atuação** exige confirmação com a sessão sem processo. Antes,
salve o estado e o diário e saia voluntariamente. A Central reconfere a atuação
e chama `jangada-coordenador --finalizar SESSAO`. O Core preserva as pendências
e arquiva o checkpoint. Com sessão viva, a Central orienta salvar e sair,
oferecendo **Ir para a janela**. Ela não envia instruções ao cliente nem usa
a API antiga `--fim`, que mata a sessão.

As janelas são lançadas por `QProcess.startDetached`, com argumentos separados
e canais independentes da Central, inclusive com Core anterior. A Central
informa a solicitação e atualiza a consulta; não acompanha a duração do cliente.
Fechar a Central, repetir uma ação ou atingir um prazo não encerra essas janelas.
Só a operação finita `--finalizar` tem captura de saída, prazo de 30 segundos
e encerramento do subprocesso ao vencer o prazo. Falha aparece na aba;
sucesso atualiza a consulta. As ações bloqueiam tentativas simultâneas durante
a reconferência e a finalização. Seleção e rascunhos são preservados.
**Copiar e ir para a janela** continua copiando e focando, sem colar ou enviar.

A consulta `--coordenadores-json` continua na versão 1. A Central valida
`ciclo`, `atuacao_id` e o tipo booleano de `retomavel`. O Core informa a
disponibilidade da retomada; `False` mantém a lista atualizada e desabilita
Retomar, inclusive no diálogo Novo coordenador. `True` só habilita a ação
com ciclo aberto e sessão sem processo. Campos ausentes indicam Core anterior,
com aviso e sem as ações novas; as ações anteriores continuam disponíveis.
A simulação não consulta esses dados nem cria, retoma ou finaliza sessões reais.
