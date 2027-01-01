# Interface, temas e atalhos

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

`jangada-tema imagem` gera com o matugen as cores de bordas de janela, barra, notificações, menu, bloqueio, terminal, Yazi e tela de login. A cor-fonte é escolhida pelo `prefer` do `default/matugen/config.toml`, e o esquema vem de `JANGADA_TEMA_ESQUEMA` (padrão `scheme-fidelity`, que mantém a cor da imagem; o `scheme-tonal-spot` do matugen satura imagens quase monocromáticas até virarem outra cor).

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
por imagem, use `jangada-tema imagem`, como antes. Uma imagem chamada `paleta`
continua aceita como argumento único; `jangada-tema ./paleta` também explicita
esse caminho.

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
Não executa o gancho por imagem. A tela de login exige que o dono rode
`jangada-sddm aplicar`; a paleta somente prepara seu arquivo de cores e avisa.
O papel usado no modelo do bloqueio é conferido pelo ImageMagick, quando
disponível. Sem imagem utilizável, uma imagem sintética fica somente na
preparação e a saída usa a cor de fundo, sem `path = Null`. O estado do papel
e os blocos de imagens por tela são preservados.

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
bloqueio e a tela de login; esta só muda com `jangada-sddm aplicar`. A função
de cada cor está em [identidade visual](identidade-visual.md#função-das-cores-na-barra-nas-bordas-e-nas-notificações).

### Simulação e ajuste do papel

`JANGADA_SIMULAR=1 jangada-tema paleta crepusculo` descreve preparação,
verificações, cópias, destinos e recargas. Não gera arquivos, cria pasta
temporária ou recarrega processos.

O papel de parede aparece inteiro em todas as telas. Numa tela de proporção diferente da imagem, como um monitor 21:9 com uma figura 16:9, o `jangada-tema` gera uma versão com as medidas da tela (em `~/.cache/jangada/papel`) e a entrega ao swaybg; o hyprlock recebe a versão da imagem do bloqueio, `JANGADA_PAPEL_BLOQUEIO` (vazio usa a [Maré lunar](crepusculo/README.md#maré-lunar-na-tela-de-bloqueio), e uma imagem que não abre volta ao papel de parede). O tema de login usa o papel de parede e faz a mesma conta em cada tela. `JANGADA_PAPEL_AJUSTE` escolhe como completar o espaço que sobra: `espelho` (padrão, reflete a borda da figura), `desfoque`, `cor` ou `cobrir` (o comportamento antigo, que corta a figura).

### Terminal

O `jangada-terminal` abre o terminal de `JANGADA_TERMINAL` (SUPER + Enter, yazi, termusic e janelas de agente). O Ghostty lê as cores de `~/.config/jangada/ghostty/cores`. O Alacritty recebe `--config-file` com `default/alacritty/jangada.toml`: `TERM=xterm-256color`, `osc52 = "OnlyCopy"` (permite copiar sem abrir leitura da área de transferência do host), JetBrainsMono Nerd Font 12 (Regular, Bold e Italic), margem 14 x 14 distribuída por igual, janela sem decoração (`decorations = "None"`), cursor em bloco, mouse oculto ao digitar, atalhos de teclado (`Shift+Insert`, `Control+Insert`, `Shift+Return` e `Alt+Shift+Return`) e as cores de `~/.config/jangada/alacritty/cores.toml`, gerado pelo `jangada-tema` (modelo `default/matugen/modelos/alacritty.toml`). Nada é gravado em `~/.config/alacritty`.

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

O tema imita o menu de energia (`SUPER + Esc`): caixa centralizada com as mesmas medidas do fuzzel, linhas `usuário >` e `senha >` e a lista **Entrar**, **Suspender**, **Reiniciar** e **Desligar**. Setas escolhem a ação e Enter executa; digitar a senha volta a seleção para Entrar. As cores vêm de um modelo próprio do matugen (`default/matugen/modelos/sddm.conf`, gerado em `~/.config/jangada/sddm/theme.conf.user`), com os mesmos papéis de cor do fuzzel, e o fundo é o papel de parede atual, copiados no momento do `aplicar`. O SDDM fica numa pasta do sistema, então o `jangada-tema` não consegue atualizá-lo sozinho: quando as cores ou o papel de parede mudam, ele avisa que é preciso rodar `jangada-sddm aplicar` de novo. `jangada-sddm testar` abre o tema numa janela, sem alterar o sistema.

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
| `SUPER + A` | novo agente |
| `SUPER + SHIFT + A` | lista de agentes |
| `SUPER + CTRL + A` | painel de agentes (workspace especial) |
| `SUPER + N` | próximo agente que espera resposta; repetir percorre a fila |
| `SUPER + SHIFT + N` | volta ao agente focado antes do atual |
| `SUPER + Esc` | menu de energia: perfil, bateria, bloquear, suspender, sair, reiniciar e desligar |
| `SUPER + V` | histórico da área de transferência |
| `SUPER + SHIFT + M` | mostra ou esconde o [miniplayer](#miniplayer) |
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
não ser a ativa. Um atalho seu que o chame precisa da mesma proteção, em
`default/hypr/atalhos.lua`. Para trocar o padrão, `hl.unbind("SUPER + mouse:272")`
em `usuario.lua` vem antes do `hl.bind` novo; sem ele, os dois ficam ativos.

## Miniplayer

`jangada-miniplayer` (`SUPER + SHIFT + M`) abre uma janela de 380 por 190 (150
sem as barras do som) no canto inferior direito, fixada em todas as áreas de
trabalho e sem tomar o foco. Ela mostra capa, título, artista, álbum e posição,
e comanda anterior, tocar ou pausar, próxima e o volume do reprodutor, que não é
o do sistema.
SUPER e o botão esquerdo do mouse arrastam a janela, como qualquer outra
[flutuante](#arrastar-e-redimensionar-com-o-mouse).

O mesmo comando esconde a janela, que continua carregada e sem fazer consultas.
Fechar (`SUPER + W`) encerra o miniplayer. Nos dois casos a música continua.

**Abrir o reprodutor.** Clicar na capa ou nos textos leva ao reprodutor na tela.
Se ele tem janela, ela recebe o foco, mesmo em outra área de trabalho; com mais
de uma, vale a usada por último. Sem janela, o miniplayer pede ao reprodutor
que apareça e, se ele não aceita esse pedido, abre o programa. Com "Nada
tocando", o clique leva ao qobine. O clique vale ao soltar o botão, sem arrastar
e sem SUPER.

O qobine continua rodando quando a janela é fechada, e um segundo `qobine-gtk`
toma o nome MPRIS do primeiro: o miniplayer perde a música até o qobine
reiniciar. Por isso, se o programa já roda sem janela, com o nome D-Bus igual ao
`DesktopEntry`, o pedido é o `Activate` de `org.freedesktop.Application`, que
traz a janela de volta. Com esse nome em uso, nenhum outro programa é aberto,
nem quando o pedido falha.

O programa só é aberto pelo arquivo `.desktop` de mesmo nome que o
`DesktopEntry` do reprodutor, em `~/.local/share/applications` ou nas pastas do
sistema. A exceção é o qobine, cujo pacote não instala esse arquivo: sem o
`io.github.sofusa.qobine.desktop`, o clique chama o `jangada-qobine`, que inicia o
`qobine-gtk`.

**qobine no lançador.** O jangada traz a entrada que falta em
`default/aplicativos`, e a sessão põe essa pasta no fim de `XDG_DATA_DIRS`, sem
copiar nada. Uma entrada de mesmo nome em `~/.local/share/applications` ou no
sistema vale antes, e sem o `qobine-gtk` instalado a do jangada some. Ela chama o
`jangada-qobine`, que segue a regra acima: foco, `Activate` ou, com o nome livre,
o programa.

O lançador e o miniplayer passam pela mesma trava do `jangada-qobine`, que dura
até o qobine ter o nome D-Bus, no máximo 10 s: acionados juntos, abrem um só. Uma
entrada sua ou do sistema fica fora dela, a não ser que o `Exec` chame o
`jangada-qobine`; com `Exec=qobine-gtk`, abrir pelos dois caminhos nesses
segundos ainda inicia dois.

**Reprodutor.** Serve qualquer programa que publique o estado pelo MPRIS. A
ordem é o qobine com faixa escolhida, o que está tocando, um que tenha faixa e,
por fim, o primeiro disponível. No empate fica o que já está na tela, para que
pausar não troque de reprodutor. O `playerctld` é ignorado porque repete outro
da lista. Sem reprodutor, ou com ele parado ou pausado sem faixa escolhida,
aparece "Nada tocando" e só o volume pode ficar ligado. Um botão fica desligado
quando o reprodutor não aceita o comando. A barra de posição é só leitura.

**Teclado e mouse.** A janela abre sem botão em foco: Tab escolhe um, que ganha
um anel, e Espaço o aciona. A capa é a última no Tab e abre o reprodutor. No
volume, o clique vai ao ponto do trilho, e a roda e as setas andam 5. Título,
artista ou álbum cortado aparece inteiro na dica.

**Foco e posição.** Ao trocar de área de trabalho, o foco sai do miniplayer e
vai para a janela da área usada por último, para que `SUPER + W` não o feche;
numa área vazia ele pode ficar com o foco. Se a resolução mudar com a janela
aberta, esconder e mostrar a recoloca no canto. Uma posição arrastada não é
guardada.

**Barras.** Com o `cava` instalado, 48 barras seguem a música, dos graves aos
agudos.

O Cava ouve só o reprodutor na tela, achado no PipeWire pelo PID ou, na falta
dele, pelo nome do programa. Se houver dúvida, como num navegador com duas abas
tocando, as barras ficam em repouso: a saída inteira e o microfone nunca são
ouvidos. Ele só roda com a janela à vista e a música tocando, e a captura não
muda a taxa da saída. Para desligar, use `JANGADA_MINIPLAYER_ANIMACAO=0` em
`jangada.conf` e abra o miniplayer de novo; sem as barras, ou sem o `cava`, a
janela tem 380 por 150.

**Capa.** Vem só por https de `static.qobuz.com` e `i.scdn.co`, em JPEG ou PNG de
até 5 MB e 3000 por 3000 pixels, e fica só em memória. Fora disso aparece uma
nota musical. A capa só é buscada com a janela à vista.

**Cores.** São lidas de `~/.config/jangada/waybar/cores.css` cada vez que a janela
aparece; depois de trocar o tema, esconda e mostre a janela. O miniplayer não
grava nada em disco.

### Indicador na barra

O módulo `custom/miniplayer`, depois de `custom/agentes`, mostra se a música toca
ou está em pausa e os primeiros 30 caracteres do título; a dica traz título,
artista e álbum. Sem música escolhida o módulo some. Na barra em pé fica só o
ícone.

| Ação | Efeito |
|---|---|
| Clique | mostra ou esconde o miniplayer |
| Botão direito | toca ou pausa |
| Rolagem para cima, para baixo | próxima faixa, faixa anterior; uma troca a cada 400 ms |

O reprodutor é escolhido pela mesma regra do miniplayer. O módulo é o
`jangada-miniplayer-barra`, um processo por barra, que recebe os avisos dos
reprodutores pelo D-Bus, sem consulta periódica, e termina junto com ela. Com
várias barras, todas mostram a escolha da primeira, que recebe os comandos; se
ela sai, a seguinte assume.

Em instalações existentes, `jangada-update` põe o módulo na cópia pessoal da
barra, com cópia de segurança e sem mexer no resto. Um `custom/midia` que só
chame o `jangada-midia`, comando que não existe, dá lugar a ele; qualquer outro
fica. Se o `config.jsonc` for um link para fora de `~/.config/jangada`, nada muda
e um aviso diz o que copiar.

## Taxas de som

De fábrica o PipeWire toca tudo a 48 kHz e converte o que foi gravado em outra
taxa. No início da sessão, o `jangada-som-taxas` permite 44,1, 48, 88,2, 96,
176,4 e 192 kHz, e o PipeWire passa a trocar sozinho para a taxa da música, se a
placa de som a aceitar. A troca acontece com a saída parada: se outro programa já
estiver tocando, vale a taxa em uso.

A mudança fica em memória e só acontece se a lista for a de fábrica, `[ 48000 ]`.
Uma lista própria em `~/.config/pipewire` não é tocada. Se a sua for igual à de
fábrica, o comando não tem como distinguir: use `JANGADA_SOM_TAXAS_NATIVAS=0` em
`jangada.conf`. Para ver a lista em uso:

```sh
pw-metadata -n settings 0 clock.allowed-rates
```

## Central de tarefas v0.1

Capturas no modo de simulação com a paleta turquesa (modos escuro e claro).

![Central de tarefas no modo escuro com a paleta turquesa](imagens/central-sessoes-escuro.png)

![Central de tarefas no modo claro com a paleta turquesa](imagens/central-sessoes-claro.png)

`jangada-tarefas`, `SUPER + SHIFT + A` e `SUPER + CTRL + A` abrem a central.
A aparência segue o guia [`identidade-visual.md`](identidade-visual.md).
Cada sessão representa uma tarefa. Pendências aparecem primeiro, seguidas
por interrupções, trabalho em andamento e tarefas prontas para conferir.

A consulta automática roda a cada dois segundos, preservando a seleção.
Uma falha preserva os últimos dados e o histórico, com aviso de erro; as ações
sobre sessões ficam desabilitadas até a próxima consulta bem-sucedida.
O detalhe mostra última atividade, saída recente do terminal e até 50 mudanças
observadas nesta janela. O histórico começa ao abrir a central, fica em memória
e recomeça quando a execução da sessão muda. Sessões que saem da lista deixam
de ser acompanhadas. A coluna Atualização usa a data
publicada pelo agente, sem tratar uma consulta recente como atividade recente.

**Pronto para conferir** corresponde ao estado `concluido` dos hooks.
Ele não confirma conclusão da tarefa nem aprovação da entrega.
Os hooks não registram falha da tarefa nem integração. Por isso, a Central
não deriva os estados Falhou e Integrada; encerramentos removem a sessão da lista.
Perguntas e permissões são atendidas pelo botão **Abrir terminal**.
Sessões interrompidas podem ser retomadas pelo mesmo botão.
Na tarefa selecionada, **Conferir e integrar** (`Alt+I`) consulta
`jangada-agentes --integracao-json` e mostra arquivos, linhas, revisão e SHA.
A confirmação gráfica vincula base e candidato; `jangada-agente-fim`
exige aprovação independente e reconfere a marca sob a trava.
A Central não aprova entregas; a indicação local informa o registro disponível,
sem certificar uma passagem quando falta dado.
**Integrar pelo terminal** preserva o diagnóstico e as confirmações originais.
**Encerrar sem integrar** (`Ctrl+X`) chama
`jangada-agente-fim` sem integração. As ações pelo terminal mantêm as conferências, a revisão e a confirmação
de descarte quando há alterações sem commit. A integração gráfica mostra
seu resultado na aba Entrega e impede fechar a Central enquanto está em curso.
A lista acompanha automaticamente o encerramento. Terminais abertos pela
Central permanecem abertos quando ela fecha. Enquanto a ação está em andamento, outra ação de
encerramento para a mesma sessão fica bloqueada, inclusive ao reabrir a central.
Se o terminal sair antes de iniciar a ação, o bloqueio é liberado após dez segundos.
Cada tentativa usa uma pasta própria; um terminal atrasado não inicia a tentativa anterior após a liberação.
Se o terminal for morto à força depois de iniciar a ação, sem executar a limpeza,
o bloqueio permanece até encerrar a sessão gráfica. Registros inconsistentes
(como duas tentativas na mesma pasta) também mantêm esse bloqueio.
Isso evita uma segunda integração durante uma operação sem acompanhamento.
No formulário Nova tarefa, `Ctrl+X` continua recortando texto.
A central não encerra agentes ao fechar. A janela observa substituições dos arquivos de estado e consulta a cada
30 segundos como reserva. Eventos próximos são agrupados por 200 ms.
A consulta da janela apenas lê os
registros; o contador da barra mantém a limpeza automática de estados órfãos
e o registro persistente das interrupções, pelo mecanismo anterior.

**Nova tarefa** pede projeto e pedido, com modo **Recomendado**.
Esse modo escolhe o primeiro executor instalado na ordem de
`jangada-agente --capacidades-json`, atualmente Claude e depois Codex.
Revisor, segurança e delegação seguem os padrões configurados do lançador.
As opções avançadas ficam recolhidas e preservam agente e perfil; também
permitem escolher revisor e delegação. A opção antiga **Sem isolamento**
continua no formulário, mas é ignorada com aviso: o agente roda isolado.
Alterar um controle seleciona o modo Personalizado; recolher a área preserva as escolhas.
A barra do topo segue a ordem do trabalho: **Novo projeto**, **Novo coordenador**
e **Nova tarefa**. **Novo projeto** pede o nome (ou uma pasta existente) e cria a
pasta vazia em `JANGADA_PROJETOS`. A Central não inicia o git nem faz commit: só
lê o repositório. Pasta que já é repositório com commit é cadastrada, e a Central
oferece abrir o coordenador nela. Pasta sem repositório mostra o aviso "Esta pasta
ainda não é um repositório git. Rode no terminal:" com os dois comandos
(`git -C PASTA init` e `git -C PASTA commit --allow-empty -m "Inicia repositório"`),
**Copiar comandos** e **Já rodei, conferir**, que cadastra a pasta quando ela já
tem ao menos um commit. Nenhum arquivo é apagado ou sobrescrito.
**Nova pasta**, no formulário, usa o mesmo caminho e deixa a pasta selecionada.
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
**Iniciar tarefa** abre o agente num terminal da Central. Se ele falhar, o terminal
fica aberto com a mensagem, e a Central mostra as últimas linhas do erro quando a
tarefa não entra na lista em 20 segundos: a Central reconsulta aos 15 e conclui aos 20.
**Vigia** abre `jangada-vigia janela` em processo próprio, que segue aberto
quando a Central fecha; na simulação o botão fica desligado
(veja [Jangada Vigia](vigia/README.md#janela-da-conversa-fase-2c)).
Aprovações nativas e envio de respostas ficam fora desta versão.

Na Waybar, `custom/agentes` passa a contar tarefas, andamento, pendências e
interrupções. O contador consulta a cada dez segundos, com atualização imediata
pelo sinal dos hooks. Clique abre ou foca a central existente; botão direito abre
Nova tarefa. O sinal 10 continua reservado aos estados das sessões.
Falhas aparecem como erro, sem um zero que pareça uma consulta bem-sucedida.
O consumo do Claude está disponível em `jangada-consumo --curto`.

### Instalação e atualização

A dependência `python-pyqt6` já pertence à etapa 10 da instalação.
Uma instalação nova usa os padrões da etapa 40. Em instalações existentes,
`jangada-update` aplica `202610031500-central-tarefas.sh` pelo migrador.
A migração guarda cópia de segurança e altera apenas os comandos anteriores
conhecidos em uma cópia própria da Waybar, preservando comentários e controles
personalizados. Sem cópia própria, a barra usa o padrão atualizado.

Rode `jangada-update` na instalação e `jangada-barra` para carregar o módulo.
Se a dependência estiver ausente, instale `python-pyqt6` antes de abrir a central.
Para conferir a migração sem aplicar, na cópia instalada:

```sh
JANGADA_SIMULAR=1 bash "$JANGADA_PATH/migrations/202610031500-central-tarefas.sh"
```

Para revisar o visual no worktree, sem agentes ou configuração ativa:

```sh
JANGADA_PATH="$PWD" bin/jangada-tarefas --simular
```

### Central única

`SUPER+A` e o botão **Nova tarefa** da Central abrem o formulário de tarefas.
Os atalhos de acompanhamento e os cliques da barra usam essa mesma central.
O formulário oferece Claude e Codex como agentes principais e os perfis
configurados: `claude-codex`, `codex-claude` e os pessoais. A escolha do perfil preserva
executor, revisor e delegação. O agy atende as delegações e a revisão.

Os comandos antigos `jangada-agentes --janela`, `--painel`,
`--janela-anterior`, `--painel-anterior` e `jangada-tarefas --anterior`
encaminham para a central de tarefas. `JANGADA_CENTRAL` deixou de selecionar
outra interface. A criação de sessões pelo terminal continua disponível
com `jangada-agente`.

### Atuação dos coordenadores

![Aba Coordenadores da Central de tarefas com a paleta turquesa](imagens/central-coordenadores-escuro.png)

A aba Coordenadores segue a proposta A+C da prévia de 02/12/2026
(`docs/previas/coordenadores-20261202`): lista à esquerda, com a altura toda,
em três grupos (**Ativos**, **Parados há mais de 7 dias** e **Encerrados**, os
dois últimos recolhidos) e as tarefas embaixo de cada coordenador; à direita,
o nome e as ações fixas no topo, "Onde parou" como a maior área, com rolagem
própria, uma área compacta com a última linha, os horários e as contagens, e a
caixa de mensagem fixa na base. **Retomar** só aparece em coordenador parado. A faixa
**Só você faz** aparece no alto da aba quando algum coordenador espera resposta.
Com menos de 900 pixels de largura, a aba vira coluna única, com um seletor de
coordenador no topo e as ações secundárias no menu **Mais**. Se a janela também
tem menos de 640 pixels de altura, o seletor sobe para a linha das ações e o
botão **Detalhes ▸** guarda nome, situação, tarefas e a área compacta, para que
ações, "Onde parou" e a caixa caibam sem rolar.

**Janela baixa.** Abaixo de 640 pixels de altura, o topo da Central se compacta:
comandos na linha do cabeçalho (os secundários no menu **Mais** abaixo de 1080 de
largura) e cartões de
contagem como botões baixos com número, glifo e nome curto, com o nome inteiro na
dica e no nome acessível. Nada some: cada informação e cada ação continuam a um
clique, pelo teclado.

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
não envia a resposta final, diz isso. No alto da aba Sessões, uma faixa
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

**Faixa de cotas.** Linha fixa no alto da janela, abaixo dos botões e acima dos
cartões de contagem, visível em todas as abas. Mostra, na ordem do `cotas.json`,
cada conta do agy (`agy principal`, `agy reserva`) com os grupos e o percentual
(`gemini-argon-wtu` como "Argon", `gemini` como "Gemini", os demais pelo
identificador), o Codex com o percentual do grupo `codex` e o Claude como "não
medido aqui". O `renova_em` aparece em horário local curto junto do grupo de menor
percentual de cada provedor, e "lido às HH:MM" vem do campo `gerado`. Só aparece
percentual que veio no JSON e passou por `numero_de_fora`; nada é estimado.

Grupo abaixo de 20% mostra o texto "abaixo de 20%", o glifo Ⅱ e a cor de alerta das
fichas. É só um alerta visual e não impede abrir o coordenador. A cor nunca vai
sozinha e não há cor por provedor. Grupo com `percentual`
nulo mostra "sem dado" e o motivo: cache ausente (`sem_cache`), cache vencido
(`cache_vencido`), consulta falhou (`consulta_falhou`) ou conta sem confiança
(`conta_sem_confianca`). Motivo desconhecido mostra só "sem dado".

Com Core sem o comando, erro, prazo esgotado, saída grande demais ou JSON inválido,
a faixa mostra "Cotas: sem dado" e o motivo curto, sem diálogo de erro. Sempre que
houver "sem dado", a dica da faixa traz o comando que o dono roda no terminal:
`jangada-router cotas --atualizar --permitir-remoto`. A Central não roda esse comando.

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
da faixa (uma por vez; se há uma em andamento, espera por ela e não abre outra),
em segundo plano, sem shell, sem `--atualizar` e sem `--permitir-remoto`, com prazo de
30 segundos e limite de 1 MiB na saída. Esse comando só lê o que o Core já tem
em disco e nunca consulta o agy. A Central usa o `percentual` do grupo `gemini`
do agy, que o Core calcula como a menor das janelas ativas. Os outros grupos
(`3p`, o antigo `gemini-argon-wtu`) não decidem. Se a conta `principal` existe,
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
abrir", seguido do comando que o dono roda no terminal para atualizar:
`jangada-router cotas --atualizar --permitir-remoto`. A Central não roda esse comando.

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
e encerramento do subprocesso ao vencer o prazo. Falha aparece na coluna;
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
