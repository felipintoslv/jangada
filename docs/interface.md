# Interface, temas e atalhos

Assuntos com documento próprio:

- [Central de tarefas](central-de-tarefas.md): acompanhar, abrir, integrar e encerrar tarefas, coordenadores e cotas.
- [Miniplayer](miniplayer.md): janela da música, indicador na barra e taxas de som.
- [Papéis de parede](papeis-de-parede.md): ajuste à tela, imagens do tema Crepúsculo, bloqueio e login.

## Interface

| Interface | Componentes | Condição |
|---|---|---|
| `JANGADA_INTERFACE=componentes` | waybar, fuzzel e mako, com cores do matugen | configuração padrão |
| `JANGADA_INTERFACE=noctalia` | Noctalia já instalado, preservando suas personalizações | exige a interface antiga `qs -c noctalia-shell` |

A escolha fica em `~/.config/jangada/jangada.conf`. A integração ainda usa
Quickshell; a incompatibilidade registrada com o Noctalia 5.x permanece
pendente em [PENDENCIAS.md](historico/revisao/PENDENCIAS.md#o-que-só-pode-ser-confirmado-no-desktop).
Até essa adaptação, use `componentes` se a instalação não oferecer a
interface antiga.

O botão do Catamarã não faz parte da barra do jangada. Na cópia pessoal da
barra, a atualização tira o botão quando a definição é a que o jangada ou
o próprio Catamarã punham; uma definição pessoal diferente fica, com aviso.
Os números de consumo e revisão saem no comando `jangada-indicadores` do Core.

O menu central e o botão dele na barra foram retirados. `SUPER + Esc` abre o
menu de energia e `SUPER + V`, o histórico da área de transferência. Na cópia
pessoal da barra, a atualização tira o botão só quando a definição é a padrão;
uma definição pessoal fica, com aviso.

Sem uso, a sessão bloqueia aos 5 minutos, apaga a tela aos 10 e suspende aos
30 só na bateria; na tomada ou em máquina sem bateria, a suspensão fica
disponível no menu de energia (`SUPER + Esc`).

O `jangada-bloquear` só considera a tela já bloqueada se o compositor confirmar
e houver hyprlock vivo do usuário no mesmo espaço de montagem; na dúvida, abre outro.

O `jangada-bloquear` passa `__NV_DISABLE_EXPLICIT_SYNC=1` somente ao hyprlock,
preservando um valor já definido, inclusive `0`. É um contorno em observação
para a tela presa na retomada com NVIDIA, não uma correção confirmada.
A hipótese é uma trava na sincronização explícita do driver: no relato
NVIDIA/open-gpu-kernel-modules #1586, sobre hibernação, houve um ciclo sem
erro com a variável e erro em três de quatro sem ela.

Se a tela de bloqueio ficar presa, pressione `Ctrl+Alt+F3`, entre com seu
usuário e rode `jangada-bloqueio-renovar`, sem `sudo`. Volte à sessão gráfica
com `Ctrl+Alt` e a tecla de função dela. O comando substitui o hyprlock sem
destravar a sessão. Se a nova tela não subir, o bloqueio anterior permanece
no compositor e você pode repetir o comando. Um aviso em destaque indica
que não foi possível devolver a opção temporária ao valor anterior.

Após acordar, `jangada-retomada` observa o sistema aos 3, 15 e 60 segundos,
sem reiniciar programas. O registro fica em `~/.local/state/jangada/retomadas.jsonl`,
com até 300 entradas; dados indisponíveis aparecem como `null`.

## Cores e papel de parede

`jangada-tema IMAGEM`, com o caminho do arquivo, gera com o matugen as cores de bordas de janela, barra, notificações, menu, bloqueio, terminal, Yazi e tela de login. A cor-fonte é escolhida pelo `prefer` do `default/matugen/config.toml`, e o esquema vem de `JANGADA_TEMA_ESQUEMA` (padrão `scheme-fidelity`, que mantém a cor da imagem; o `scheme-tonal-spot` do matugen satura imagens quase monocromáticas até virarem outra cor).

`jangada-tema paleta NOME` aplica uma paleta fixa, sem alterar o papel de
parede em uso nem sua preferência gravada. O repositório traz quatro paletas
em `default/paletas/`:

| Paleta | Comando | Visual |
|---|---|---|
| `turquesa` | `jangada-tema paleta turquesa` | fundo verde escuro com acento menta (`#84ffe1`) e versão clara |
| `crepusculo` | `jangada-tema paleta crepusculo` | fundo berinjela com acento rosado (`#E08AA8`) e versão clara |
| `lumon` | `jangada-tema paleta lumon` | fundo azul ardósia escuro com acento azul claro (`#8bc9eb`) e versão clara |
| `tokyo-night` | `jangada-tema paleta tokyo-night` | fundo azul noturno com acento azul (`#7aa2f7`) e versão clara |

O comando usa o Matugen com contexto JSON adaptado, comprovado na versão 4.2.0.
O modo de `default` vem de `padrao` no arquivo da paleta. Para voltar às cores
por imagem, use `jangada-tema IMAGEM`. Uma imagem chamada `paleta`
continua aceita como argumento único; `jangada-tema ./paleta` também explicita
esse caminho.

`jangada-tema proximo` (atalho `SUPER + SHIFT + T`) percorre os temas na ordem
definida em `temas/temas.json` (`crepusculo`, `turquesa`, `lumon` e
`tokyo-night`), voltando ao começo. Sem registro ou com tema desconhecido,
começa pelo primeiro da tabela. Uma imagem chamada `proximo` só é aceita por
caminho (`./proximo`). O comando aplica a paleta pelo mesmo fluxo de
`paleta NOME`, sem recalcular as cores pela imagem, grava `JANGADA_PAPEL` em
`~/.config/jangada/jangada.conf` (com cópia de segurança antes), aplica o papel
na área de trabalho, regrava o bloqueio do tema, recarrega a interface e atualiza
o `theme.conf.user` do login (se o tema do SDDM estiver instalado). Sem
`jangada.conf`, aplica o papel e avisa que ele não foi guardado. O aviso de
`jangada-sddm aplicar` só aparece quando falta permissão ou imagem atualizada no
login instalado.

O papel de cada tema é o último usado nele, se ainda existe e é legível; senão,
entra o `papel` de `temas/temas.json`. Ao sair de um tema nomeado (por
`proximo` ou por `paleta` de outro tema), o `JANGADA_PAPEL` em uso é guardado em
`~/.local/state/jangada/tema/estado.json` como o último dele, mesmo quando foi
escolhido por `jangada-tema IMAGEM`; reaplicar `paleta` do próprio tema atual
não altera o papel guardado. `paleta NOME` define o tema atual preservando o
papel da área de trabalho, mas regrava o bloqueio e atualiza o login; `IMAGEM`
e `--cor` deixam o tema atual sem nome, mas o próximo toque segue do último tema
nomeado. Em `paleta`, `IMAGEM` e `--cor`, uma falha ao gravar o registro gera
aviso no terminal e não interrompe a recarga (em `paleta`, bloqueio e login usam
o tema recém-aplicado). Uma trava (`flock`) evita trocas simultâneas: um toque
durante uma troca em andamento é ignorado sem fila nem notificação, e a
configuração é relida depois da trava antes de decidir a troca. Concluída a
troca, uma notificação curta mostra o nome do tema substituindo a anterior; em
caso de falha, a notificação avisa, o registro anterior é mantido e o comando
sai com erro.

A paleta gera os dez arquivos numa pasta exclusiva em
`$JANGADA_ESTADO/tema`, removida ao terminar. A configuração de preparação
contém somente os modelos e seus destinos temporários, sem ganchos, cache ou
comando de papel de parede. Antes de publicar, confere as dez saídas,
marcadores de modelo e contraste das fichas. Falhas de contraste mostram
par, cores e razão, sem aplicar a reserva. Destinos com links simbólicos ou
tipos incompatíveis são recusados antes da geração e conferidos novamente
antes das cópias. Cada arquivo existente recebe `copia_seguranca` antes da
primeira substituição. No ramo da paleta, cada cópia é preparada em arquivo
exclusivo no mesmo diretório e publicada por ligação física, sem sobrescrever.
Uma cópia regular anterior fica intacta; a nova recebe nome exclusivo. Links
ou diretórios no nome convencional de cópia são recusados.

A troca é atômica por arquivo, sem transação dos dez arquivos. A publicação
preserva os bits de permissão dos arquivos existentes com `chmod --reference`.
Usa `mv -T`, recusando um destino que tenha se tornado diretório. Uma falha de
publicação depois dessas verificações pode deixar aplicação parcial; as
cópias permitem recuperar os arquivos anteriores. Evite alterar os destinos
por outro processo durante a aplicação.

Na interface `componentes`, os fundos de Mako e Fuzzel recebem o alfa de
`JANGADA_VIDRO` e `JANGADA_VIDRO_ALPHA` ainda na preparação, antes da
conferência final e das cópias. A semântica é a de `jangada-vidro`: vidro `0`
usa `ff`; vidro `1` usa `round(alfa * 255)`, com alfa entre 0 e 1.
Preferências inválidas ou fundos não reconhecidos recusam a aplicação.
O estilo pessoal da Waybar é preservado; a paleta publica só as dez saídas.

A recarga da paleta usa os mesmos procedimentos para Waybar, mako e Hyprland.
Não executa o gancho por imagem. Se o tema de login estiver instalado e com
permissão de escrita em `theme.conf.user`, a paleta atualiza cores e imagem do
tema no login automaticamente; senão, avisa para rodar `jangada-sddm aplicar`.
O bloqueio de tela é regravado com a imagem de bloqueio do tema (ou
`JANGADA_PAPEL_BLOQUEIO`, se preenchida pelo usuário), preservando apenas o
papel da área de trabalho.

### Tema turquesa e papel Vento

`jangada-tema paleta turquesa` aplica a paleta menta. O papel de parede não
muda com ela. Para usar o Vento sem recalcular as cores, escreva em
`~/.config/jangada/jangada.conf`:

```sh
JANGADA_PAPEL=$HOME/.local/share/jangada/temas/papeis-de-parede/turquesa/vento.jpg
```

e aplique com `jangada-tema --aplicar-papel`. Já `jangada-tema imagem.jpg`
troca o papel e também gera as cores a partir da imagem.

Num monitor 21:9, use a versão larga e o ajuste `cobrir`:

```sh
JANGADA_PAPEL=$HOME/.local/share/jangada/temas/papeis-de-parede/turquesa/vento-21x9.jpg
JANGADA_PAPEL_AJUSTE=cobrir
```

`JANGADA_PAPEL` vale para todas as telas: com `cobrir`, uma tela 16:9 mostra
o centro da versão larga, com as laterais cortadas. O ajuste vale também para o
bloqueio e a tela de login. A função
de cada cor está em [identidade visual](identidade-visual.md#função-das-cores-na-barra-nas-bordas-e-nas-notificações).

### Terminal

O `jangada-terminal` abre o terminal de `JANGADA_TERMINAL` (SUPER + Enter, yazi, termusic e janelas de agente). Para o Ghostty, o `jangada-tema` grava as cores em `~/.config/jangada/ghostty/cores`; o `jangada-terminal` não passa esse arquivo, e quem usa o Ghostty o inclui na própria configuração com `config-file`. O Alacritty recebe `--config-file` com `default/alacritty/jangada.toml`: `TERM=xterm-256color`, `osc52 = "OnlyCopy"` (permite copiar sem abrir leitura da área de transferência do host), JetBrainsMono Nerd Font 12 (Regular, Bold e Italic), margem 14 x 14 distribuída por igual, janela sem decoração (`decorations = "None"`), cursor em bloco, mouse oculto ao digitar, atalhos de teclado (`Shift+Insert`, `Control+Insert`, `Shift+Return` e `Alt+Shift+Return`) e as cores de `~/.config/jangada/alacritty/cores.toml`, gerado pelo `jangada-tema` (modelo `default/matugen/modelos/alacritty.toml`). Nada é gravado em `~/.config/alacritty`.

Nos dois emuladores, fundo, texto, cursor e seleção vêm do tema, e as 16 cores ANSI são fixas. No Alacritty, o modelo também define cursor do modo vi, busca e barra de rodapé com contraste de pelo menos 4,5:1, e a cor 8 (sugestão do zsh e comentários) é `#7f849c`, com contraste de pelo menos 4,5:1 sobre o fundo do tema e sobre `#300A24`. O Alacritty acompanha a configuração e as importações com `live_config_reload`, ligado por padrão; se uma janela aberta não trocar de cor depois do `jangada-tema`, o próximo terminal já abre com a cor nova.

O Yazi recebe o tema gerado pelo `jangada-tema` em `~/.config/jangada/yazi/theme.toml` (modelo `default/matugen/modelos/yazi.toml`, compatível com o Yazi 26.9.1 e contraste de pelo menos 4,5:1 nos pares definidos). Na sessão jangada (`hyprland/ambiente.lua`) e nos comandos que carregam `jangada-shell-config`, `YAZI_CONFIG_HOME` aponta para `$JANGADA_CONFIG/yazi` quando ausente ou vazia, preservando um valor já definido pelo usuário. Por isso, na sessão jangada, o Yazi lê toda a configuração (`yazi.toml`, `keymap.toml`, `init.lua` e complementos) de `~/.config/jangada/yazi`; quem quiser manter a própria pasta deve definir `YAZI_CONFIG_HOME` antes de iniciar a sessão, abrindo mão do tema gerado. Nada é gravado nem vinculado em `~/.config/yazi`, e sessões fora do jangada permanecem intactas.

| Chave | Efeito |
|---|---|
| `JANGADA_TERMINAL_FUNDO=#RRGGBB` | fundo fixo no Alacritty, no lugar da cor do tema, como o berinjela `#300A24`. Valor fora desse formato é ignorado com aviso. |
| `JANGADA_TERMINAL_SAUDACAO=1` | terminal aberto sem comando mostra o `jangada-logo` e depois abre o shell. Com `-e` não há logo, e uma falha do logo não impede o shell. Vale para qualquer emulador. |

O [vidro fosco](vidro-fosco.md) é ligado por padrão para janelas e
componentes. `JANGADA_VIDRO=0` em `jangada.conf`, seguido de `jangada-vidro`,
desliga transparência e desfoque. Jogos identificados e tela cheia suspendem
o desfoque; vídeos embutidos numa página não são detectados automaticamente.

## Tela de login (SDDM)

`jangada-sddm aplicar` instala o tema `jangada` em `/usr/share/sddm/themes/jangada` e faz o SDDM ler as sessões de `/usr/local/share/jangada/sessoes`, que só contém o jangada. Os arquivos de sessão dos outros pacotes (Hyprland, niri, Plasma) não são movidos nem apagados; `jangada-sddm restaurar` remove `/etc/sddm.conf.d/zz-jangada.conf` e todas voltam a aparecer. O prefixo `zz-` faz o arquivo ser lido depois do `kde_settings.conf`, que de outro modo imporia o tema escolhido no Plasma.

O tema imita o menu de energia (`SUPER + Esc`): caixa centralizada com as mesmas medidas do fuzzel, linhas `usuário >` e `senha >` e a lista **Entrar**, **Suspender**, **Reiniciar** e **Desligar**. Setas escolhem a ação e Enter executa; digitar a senha volta a seleção para Entrar. `jangada-sddm aplicar` copia as imagens `login` de todos os temas de `temas/temas.json` para `/usr/share/sddm/themes/jangada/fundos/` e o `JANGADA_PAPEL` atual para `fundo.EXT`, tudo de `root` (pastas `755`, arquivos `644`), deixando somente `theme.conf.user` do usuário que chamou (`644`). Assim, cada troca de tema no `jangada-tema` atualiza cores e imagem do login sem `sudo`. O aviso para rodar `jangada-sddm aplicar` só aparece quando falta permissão, quando entra tema novo ou imagem alterada, ou quando `jangada-tema IMAGEM` usa uma foto diferente da instalada. `jangada-sddm testar` abre uma prévia do tema atual numa janela sem alterar o sistema, e `jangada-sddm status` diz se o login acompanha o tema sozinho.

A instalação pergunta se deve aplicar a exclusividade; a resposta padrão é não.

### O login volta à tela depois da senha

Se `~/.local/share/sddm/wayland-session.log` mostrar um caminho com aspas e
`Arquivo ou diretório inexistente`, o `Exec` da sessão está entre aspas. O SDDM
repassa a linha ao `/usr/share/sddm/scripts/wayland-session`, cujo `exec $@`
trata as aspas como parte do caminho. Pela mesma razão, `JANGADA_PATH` não pode
conter espaços para o login funcionar.

1. Numa TTY (`Ctrl + Alt + F4`), abra a sessão à mão, se precisar dela:
   `~/.local/share/jangada/bin/jangada-sessao`.
2. Veja qual arquivo o SDDM lê: o último `SessionDir` de `/etc/sddm.conf.d`
   vence. Com a exclusividade ativa, é
   `/usr/local/share/jangada/sessoes/jangada.desktop`; editar o de
   `/usr/share/wayland-sessions` não tem efeito.
3. Faça a cópia:
   `sudo cp -a /usr/local/share/jangada/sessoes/jangada.desktop{,.bak}`.
4. Tire as aspas:
   `sudo sed -i '/^Exec=/s/"//g' /usr/local/share/jangada/sessoes/jangada.desktop`.
5. Salve o trabalho, saia da sessão, vá à tela de login e entre. Se falhar,
   reinicie o computador e confira a data do registro antes de ler o erro: ele
   pode ser de uma tentativa anterior.

Uma cópia instalada anterior a esta correção grava as aspas de novo no
`jangada-sddm aplicar`; atualize-a antes de usar esse comando.

A sessão jangada usa `~/.config/jangada/hypr/hyprland.lua` (ou o modelo do
repositório, se ele faltar). As sessões `hyprland` e `hyprland-uwsm` não recebem
`--config` e seguem a configuração padrão, `~/.config/hypr/hyprland.lua`.

## Atalhos principais

| Atalho | Ação |
|---|---|
| `SUPER + Enter` | terminal |
| `SUPER + Espaço` | lançador de aplicativos |
| `SUPER + A` | nova tarefa, na [Central de tarefas](central-de-tarefas.md) |
| `SUPER + SHIFT + A`, `SUPER + CTRL + A` | abre ou foca a Central |
| `SUPER + N` | próximo agente que espera resposta; repetir percorre a fila |
| `SUPER + SHIFT + N` | volta ao agente focado antes do atual |
| `SUPER + Esc` | menu de energia: perfil, bateria, bloquear, suspender, sair, reiniciar e desligar |
| `SUPER + V` | histórico da área de transferência |
| `SUPER + SHIFT + M` | mostra ou esconde o [miniplayer](miniplayer.md) |
| `SUPER + SHIFT + T` | próximo tema (paleta e papel de parede) |
| `SUPER + CTRL + R` | recarregar e mostrar erros de configuração |
| `SUPER + /` | mostra todos os atalhos ativos, pesquisáveis |

A lista completa aparece no `SUPER + /`, que lê os atalhos do próprio Hyprland
e por isso inclui também os que você definiu em
`~/.config/jangada/hypr/usuario.lua`. Os padrões estão em
`default/hypr/atalhos.lua`.

### Arrastar e redimensionar com o mouse

| Atalho | Ação |
|---|---|
| `SUPER` + botão esquerdo | arrasta a janela flutuante |
| `SUPER` + botão direito | redimensiona a janela flutuante |

Valem para a janela ativa, com o ponteiro sobre ela e fora da tela cheia. Em
janela no ladrilho não fazem nada: no Hyprland 0.57.2, soltar uma dessas no fim do
arraste derruba a sessão (hyprwm/Hyprland#17232). No ladrilho, use
`SUPER + SHIFT + setas` para trocar de lugar ou `SUPER + T` para soltar a janela.

O dispatcher `hl.dsp.window.drag()` age na janela do alto sob o ponteiro, que pode
não ser a ativa. Um atalho seu que o chame precisa da mesma proteção; copie-a de
`default/hypr/atalhos.lua`. Para trocar o padrão, `hl.unbind("SUPER + mouse:272")`
em `usuario.lua` vem antes do `hl.bind` novo; sem ele, os dois ficam ativos.
