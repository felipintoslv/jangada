# Miniplayer

`jangada-miniplayer` (`SUPER + SHIFT + M`) abre uma janela de 380 por 190 (150
sem as barras do som) no canto inferior direito, fixada em todas as áreas de
trabalho e sem tomar o foco. Ela mostra capa, título, artista, álbum e posição,
e comanda anterior, tocar ou pausar, próxima e o volume do reprodutor, que não é
o do sistema.
SUPER e o botão esquerdo do mouse arrastam a janela, como qualquer outra
[flutuante](interface.md#arrastar-e-redimensionar-com-o-mouse).

O mesmo comando esconde a janela, que continua carregada e sem fazer consultas.
Fechar (`SUPER + W`) encerra o miniplayer. Nos dois casos a música continua.

**Abrir o reprodutor.** Clicar na capa ou nos textos leva ao reprodutor na tela.
Se ele tem janela, ela recebe o foco, mesmo em outra área de trabalho; com mais
de uma, vale a usada por último. Sem janela, o miniplayer pede ao reprodutor
que apareça e, se ele não aceita esse pedido, abre o programa, salvo no caso do parágrafo seguinte. Com "Nada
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
`jangada.conf` e abra o miniplayer de novo; sem o `cava`, elas também não
aparecem.

**Capa.** Vem só por https de `static.qobuz.com` e `i.scdn.co`, em JPEG ou PNG de
até 5 MB e 3000 por 3000 pixels, e fica só em memória. Fora disso aparece uma
nota musical. A capa só é buscada com a janela à vista.

**Cores.** São lidas de `~/.config/jangada/waybar/cores.css` cada vez que a janela
aparece; depois de trocar o tema, esconda e mostre a janela. O miniplayer não
grava nada em disco.

## Indicador na barra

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

Em instalações existentes, `jangada-sistema-update` põe o módulo na cópia pessoal da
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
