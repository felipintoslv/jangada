# Papéis de parede

O `jangada-tema` aplica o papel de parede, completa as laterais em telas de outra
proporção e prepara a imagem do bloqueio. As cores e as paletas estão em
[interface](interface.md#cores-e-papel-de-parede); o papel Vento, da paleta
`turquesa`, em [tema turquesa e papel Vento](interface.md#tema-turquesa-e-papel-vento).

## Simulação e ajuste do papel

`JANGADA_SIMULAR=1 jangada-tema paleta crepusculo` descreve preparação,
verificações, cópias, destinos e recargas. Não gera arquivos, cria pasta
temporária ou recarrega processos.

Fora do ajuste `cobrir`, o papel de parede aparece inteiro em todas as telas. Numa tela de proporção diferente da imagem, como um monitor 21:9 com uma figura 16:9, o `jangada-tema` gera uma versão com as medidas da tela (em `~/.local/state/jangada/papel`) e a entrega ao swaybg; o hyprlock recebe a imagem do bloqueio (de `JANGADA_PAPEL_BLOQUEIO`, da entrada `bloqueio` do tema atual em `temas/temas.json` ou do papel em uso). O tema de login usa a imagem `login` de cada tema e faz a mesma conta em cada tela. `JANGADA_PAPEL_AJUSTE` escolhe como completar o espaço que sobra: `espelho` (padrão, reflete a borda da figura), `desfoque`, `cor` ou `cobrir` (o comportamento antigo, que corta a figura).

## Papéis do tema Crepúsculo

Os três papéis de parede da seção 03 / Wallpapers do
[Atlas V3](historico/crepusculo/atlas.html) estão em
`temas/papeis-de-parede/crepusculo/`. São PNGs de 3840 × 2160, com uma versão
21:9 de 5120 × 2160 do mesmo desenho. Os dois saem de uma fonte SVG em
[fontes](../temas/papeis-de-parede/crepusculo/fontes/), refeita a partir das
imagens de 1600 × 900 incorporadas no Atlas: a versão 16:9 é o recorte central
da 21:9, e as laterais continuam o desenho.
Esses três são opções para você escolher; nenhum é aplicado sozinho.

A Maré lunar, criada pelo dono, é um PNG de 3840 × 2160 com a lua crescente e
a jangada da logo sobre faixas de onda nas cores do tema, com uma versão 21:9
de 5120 × 2160 do mesmo desenho. Continua disponível no repositório como opção
para `JANGADA_PAPEL` ou `JANGADA_PAPEL_BLOQUEIO`.

| Imagem | Arquivo | SHA-256 |
|---|---|---|
| Estratos | [estratos.png](../temas/papeis-de-parede/crepusculo/estratos.png) | `ab099f6017f9d956902fc95c6ee244a317badeab38116ad83e8407865d49364a` |
| Estratos 21:9 | [estratos-21x9.png](../temas/papeis-de-parede/crepusculo/estratos-21x9.png) | `8853c371159cb023a0cbb8302b94d7e2a0f3f96ec64197837b91f1f8eae6157e` |
| Horizonte mineral | [horizonte-mineral.png](../temas/papeis-de-parede/crepusculo/horizonte-mineral.png) | `8be53a283eae3f90dc907d2bd7d339a31f66b354307f05aa6a993c99cd711691` |
| Horizonte mineral 21:9 | [horizonte-mineral-21x9.png](../temas/papeis-de-parede/crepusculo/horizonte-mineral-21x9.png) | `521858f3121b39793d29783e58d9986e0b4cffd0c3c3223d2a22da9f67052001` |
| Prisma noturno | [prisma-noturno.png](../temas/papeis-de-parede/crepusculo/prisma-noturno.png) | `62a29727857de0bf1347733fa98715c5a9fad84b6c81eb0e7e09df63d8cd6e4e` |
| Prisma noturno 21:9 | [prisma-noturno-21x9.png](../temas/papeis-de-parede/crepusculo/prisma-noturno-21x9.png) | `48781f01bc136714e8f1d5ae693b2731b4b06a5627eaa75903373eb6ab0da058` |
| Maré lunar | [mare-lunar.png](../temas/papeis-de-parede/crepusculo/mare-lunar.png) | `a398687d789467d0c9e1fff48afa6df9c8874bed2854e58281ba90c0d01370f9` |
| Maré lunar 21:9 | [mare-lunar-21x9.png](../temas/papeis-de-parede/crepusculo/mare-lunar-21x9.png) | `ba0dfb0cf09a8f55084cd8f9ddaa3a80ec04fcb3ca6211881c3d6392c3cc0525` |

Para exportar de novo os três desenhos, com `rsvg-convert` e `magick`:

```sh
cd temas/papeis-de-parede/crepusculo
for nome in estratos horizonte-mineral prisma-noturno; do
  rsvg-convert -w 5120 -h 2160 "fontes/$nome.svg" |
    magick png:- -alpha off -strip "PNG24:$nome-21x9.png"
  magick "$nome-21x9.png" -crop 3840x2160+640+0 +repage -strip "PNG24:$nome.png"
done
```

Outra versão dessas ferramentas pode gerar bytes diferentes; nesse caso,
atualize os SHA-256 da tabela.

| Estratos | Horizonte mineral |
|---|---|
| ![Papel de parede Estratos](../temas/papeis-de-parede/crepusculo/estratos.png) | ![Papel de parede Horizonte mineral](../temas/papeis-de-parede/crepusculo/horizonte-mineral.png) |

| Prisma noturno | Maré lunar (16:9; versão 21:9 no link da tabela) |
|---|---|
| ![Papel de parede Prisma noturno](../temas/papeis-de-parede/crepusculo/prisma-noturno.png) | ![Papel de parede Maré lunar](../temas/papeis-de-parede/crepusculo/mare-lunar.png) |

Os acentos do tema estão na seção 7 da [especificação](historico/crepusculo/especificacao.md#7-turquesa-e-coral).
As imagens não definem versões diferentes da paleta: qualquer uma delas pode
ser combinada com a mesma paleta fixa `crepusculo`.

## Papéis de terceiros por tema

As imagens abaixo foram feitas por outras pessoas e escolhidas pela proximidade
com cada paleta. Foram recortadas ou ajustadas para 3840 × 2160, sem metadados.
Nenhuma é aplicada sozinha. Licença, autor, origem e SHA-256 estão em
[catalogo.tsv](../temas/papeis-de-parede/catalogo.tsv), e o teste só aceita
imagens com licença CC0 ou MIT. O símbolo do Arch Linux é marca do projeto Arch.

| Tema | Imagem | Licença | Autor e origem |
|---|---|---|---|
| `crepusculo` | [arch-berinjela.png](../temas/papeis-de-parede/crepusculo/arch-berinjela.png) | MIT | [f4dzN](https://github.com/f4dzN/archlinux-wallpapers) |
| `crepusculo` | [arch-esferas.png](../temas/papeis-de-parede/crepusculo/arch-esferas.png) | CC0-1.0 | [baron-digit](https://archlinux.org/packages/extra/any/archlinux-wallpaper/) |
| `crepusculo` | [arch-onda.png](../temas/papeis-de-parede/crepusculo/arch-onda.png) | CC0-1.0 | [baron-digit](https://archlinux.org/packages/extra/any/archlinux-wallpaper/) |
| `crepusculo` | [mar-roxo.jpg](../temas/papeis-de-parede/crepusculo/mar-roxo.jpg) | CC0-1.0 | [não informado](https://www.rawpixel.com/image/3298688/free-photo-image-lighthouse-adventure-architecture) |
| `crepusculo` | [montanhas-entardecer.jpg](../temas/papeis-de-parede/crepusculo/montanhas-entardecer.jpg) | CC0-1.0 | [não informado](https://www.rawpixel.com/image/3302798/free-photo-image-auckland-cc0-cloud) |
| `crepusculo` | [praia-tropical.jpg](../temas/papeis-de-parede/crepusculo/praia-tropical.jpg) | CC0-1.0 | [não informado](https://www.rawpixel.com/image/3294981/free-photo-image-sea-arecaceae-beach) |
| `lumon` | [arch-ardosia.png](../temas/papeis-de-parede/lumon/arch-ardosia.png) | MIT | [f4dzN](https://github.com/f4dzN/archlinux-wallpapers) |
| `lumon` | [arch-azul.png](../temas/papeis-de-parede/lumon/arch-azul.png) | MIT | [f4dzN](https://github.com/f4dzN/archlinux-wallpapers) |
| `lumon` | [arch-degraus.png](../temas/papeis-de-parede/lumon/arch-degraus.png) | MIT | [f4dzN](https://github.com/f4dzN/archlinux-wallpapers) |
| `lumon` | [gelo-tempestade.jpg](../temas/papeis-de-parede/lumon/gelo-tempestade.jpg) | CC0-1.0 | [Emma Hall](https://stocksnap.io/photo/sea-ocean-1521A8NY1I) |
| `lumon` | [iceberg-islandia.jpg](../temas/papeis-de-parede/lumon/iceberg-islandia.jpg) | CC0-1.0 | [Alexander Voigt](https://stocksnap.io/photo/iceland-iceberg-VWUE0OMOGS) |
| `lumon` | [montanhas-azuis.jpg](../temas/papeis-de-parede/lumon/montanhas-azuis.jpg) | CC0-1.0 | [Brady Bellini](https://stocksnap.io/photo/nature-mountains-3T1GEXSD0R) |
| `tokyo-night` | [arch-mar-luar.png](../temas/papeis-de-parede/tokyo-night/arch-mar-luar.png) | MIT | [f4dzN](https://github.com/f4dzN/archlinux-wallpapers) |
| `tokyo-night` | [rastros-de-luz.jpg](../temas/papeis-de-parede/tokyo-night/rastros-de-luz.jpg) | CC0-1.0 | [Aaron Ang](https://stocksnap.io/photo/tokyo-japan-7JBL5TC3S7) |
| `turquesa` | [arch-dunas.png](../temas/papeis-de-parede/turquesa/arch-dunas.png) | MIT | [f4dzN](https://github.com/f4dzN/archlinux-wallpapers) |
| `turquesa` | [arch-neon.png](../temas/papeis-de-parede/turquesa/arch-neon.png) | CC0-1.0 | [rhysperry111](https://archlinux.org/packages/extra/any/archlinux-wallpaper/) |
| `turquesa` | [aurora-desfiladeiro.jpg](../temas/papeis-de-parede/turquesa/aurora-desfiladeiro.jpg) | CC0-1.0 | [não informado](https://www.rawpixel.com/image/3298698/free-photo-image-ice-cave-astronomy) |
| `turquesa` | [aurora-pinheiros.jpg](../temas/papeis-de-parede/turquesa/aurora-pinheiros.jpg) | CC0-1.0 | [não informado](https://www.rawpixel.com/image/6041333/aurora-borealis-free-public-domain-cc0-image) |
| `turquesa` | [onda-verde.jpg](../temas/papeis-de-parede/turquesa/onda-verde.jpg) | CC0-1.0 | [não informado](https://www.rawpixel.com/image/8718456/photo-image-public-domain-blue-ocean) |

Os avisos de direitos autorais das imagens MIT estão em
[licencas-mit.txt](../temas/papeis-de-parede/licencas-mit.txt).

## Como usar um papel com a paleta

1. Abra o link da imagem no GitHub e baixe o PNG (botão de download do arquivo).
2. Salve o arquivo numa pasta pessoal, por exemplo `~/Imagens/Papeis`.
3. Troque o papel de parede com o caminho salvo e aplique a paleta fixa. O
   caminho baixado deve ficar entre aspas:

```sh
jangada-tema "$HOME/Imagens/Papeis/estratos.png"
jangada-tema paleta crepusculo
```

O primeiro comando usa a imagem como papel de parede e gera as cores a partir
dela. O segundo aplica a paleta fixa por cima, sem trocar o papel de parede.
Para voltar às cores geradas pela imagem, rode de novo `jangada-tema` com o
caminho do arquivo.

No ciclo por atalho (`jangada-tema proximo`, em `SUPER + SHIFT + T`), a ordem e
as imagens padrão vêm da tabela única [temas.json](../temas/temas.json). Cada
tema usa o último papel lembrado para ele ou, se não houver ou o arquivo não
puder ser lido, o campo `papel` da tabela. Ao sair de um tema nomeado (pelo
ciclo ou por `jangada-tema paleta` de outro tema), o `JANGADA_PAPEL` em uso é
guardado como o último dele em `~/.local/state/jangada/tema/estado.json`;
reaplicar `paleta` do próprio tema atual não altera o papel guardado.

## Bloqueio e login por tema

Cada tema em [temas.json](../temas/temas.json) define sua imagem de área de
trabalho (`papel`), de tela de bloqueio (`bloqueio`, com `brilho_bloqueio`
opcional de 0.1 a 1) e de tela de login (`login`):

| Tema | Área de trabalho | Bloqueio | Login |
|---|---|---|---|
| `crepusculo` | `crepusculo/horizonte-mineral.png` | `crepusculo/estratos.png` | `crepusculo/horizonte-mineral.png` |
| `turquesa` | `turquesa/vento.jpg` | `turquesa/aurora-pinheiros.jpg` | `turquesa/aurora-desfiladeiro.jpg` |
| `lumon` | `lumon/montanhas-azuis.jpg` | `lumon/gelo-tempestade.jpg` | `lumon/iceberg-islandia.jpg` |
| `tokyo-night` | `tokyo-night/arch-mar-luar.png` | `tokyo-night/rastros-de-luz.jpg` (brilho 0.5) | `tokyo-night/arch-mar-luar.png` |

Na tela de bloqueio, a precedência da imagem é: `JANGADA_PAPEL_BLOQUEIO`
preenchida pelo usuário em `~/.config/jangada/jangada.conf` (sem escurecer);
senão, `bloqueio` do tema atual (com `brightness` quando `brilho_bloqueio` está
definido); senão (cores por imagem, `--cor` ou sem registro), o papel em uso;
em `--cor` sem a chave, só a cor. Qualquer imagem com irmã `NOME-21x9.EXT` que
não seja link é escolhida nas telas largas conforme a proporção. Sem telas
listadas, `papeis.conf` fica vazio e o fundo geral de `hyprlock.conf` recebe a
imagem e o brilho do bloqueio; sem `magick`, cada tela recebe a própria imagem.
Para fixar uma imagem própria no bloqueio:

```sh
JANGADA_PAPEL_BLOQUEIO=$HOME/Imagens/Papeis/mare-lunar.png
```

Na tela de login, `jangada-sddm aplicar` (com `sudo`) instala uma vez as
imagens de `login` de todos os temas em `/usr/share/sddm/themes/jangada/fundos/`
e deixa apenas `theme.conf.user` pertencente ao usuário chamador. Depois disso,
`jangada-tema` (`proximo`, `paleta`, `IMAGEM`, `--cor` e `--aplicar-papel`)
atualiza `theme.conf.user` sem `sudo`: com tema nomeado, aponta para
`fundos/SLUG.EXT`; sem tema nomeado, usa `fundo.EXT` se coincidir com o papel
instalado ou fica só com as cores e avisa para rodar `jangada-sddm aplicar`.
`jangada-sddm testar` abre uma prévia do tema atual sem alterar o sistema, e
`jangada-sddm status` informa se o login acompanha o tema sozinho.

## Acrescentar um tema

Um tema novo entra no ciclo, no bloqueio e no login apenas por dados, sem
alterar código:

1. Crie a paleta validada em `default/paletas/SLUG.json`. O formato da paleta e
   da tabela aceita slug em `[a-z][a-z0-9_-]*`; para imagens registradas no
   catálogo de terceiros, use pasta só com letras minúsculas e `-` (`[a-z-]+`).
2. Adicione as imagens em `temas/papeis-de-parede/SLUG/` e registre licença
   (`CC0-1.0` ou `MIT`), autor, origem (`https://...`) e SHA-256 em
   [catalogo.tsv](../temas/papeis-de-parede/catalogo.tsv). O teste do catálogo
   aceita nome de arquivo em `[a-z0-9-]+\.(png|jpg)`, formato PNG RGB de 8 bits
   sem transparência ou JPG, e medidas exatas de 3840 × 2160.
3. Acrescente a entrada na lista ordenada de [temas.json](../temas/temas.json)
   com `slug`, `nome`, `papel`, `bloqueio`, `login` e, se necessário,
   `brilho_bloqueio` (0.1 a 1).
4. Rode `testes/verificar.sh` para conferir paleta, catálogo, ciclo, bloqueio e
   login.
5. Depois de instalar a versão atualizada na máquina, rode `jangada-sddm aplicar`
   uma vez para copiar a imagem do tema para `fundos/`.
