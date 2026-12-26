# Pacote Crepúsculo

Arquivamento autorizado pelo dono em 28/11/2026 e realizado em 29/11/2026.
As fontes são os três arquivos entregues pelo dono ao coordenador.
A especificação e o roteiro são da versão 2, de 28/11/2026; o atlas é a versão 3.

## Índice e hierarquia

- [Especificação](especificacao.md): documento normativo; prevalece sobre o roteiro em caso de divergência.
- [Roteiro do coordenador](roteiro-coordenador.md): documento operacional para conduzir as tarefas.
- [Atlas](atlas.html): referência visual, sem caráter normativo ou autorização de implementação.
- [Linha de base visual](linha-de-base.md): coleta da S0, com resultados e limites dos testes.
- [Progresso](progresso.md): situações das tarefas e decisões do dono.

O arquivamento não autoriza as demais tarefas descritas no pacote.

## Papéis de parede do Atlas

Os três papéis de parede da seção 03 / Wallpapers do Atlas V3 estão em
`temas/papeis-de-parede/crepusculo/`. São PNGs de 3840 × 2160, com uma versão
21:9 de 5120 × 2160 do mesmo desenho. Os dois saem de uma fonte SVG em
[fontes](../../temas/papeis-de-parede/crepusculo/fontes/), refeita a partir das
imagens de 1600 × 900 incorporadas em [atlas.html](atlas.html): a versão 16:9 é
o recorte central da 21:9, e as laterais continuam o desenho.
Esses três são opções para você escolher; nenhum é aplicado sozinho.

A Maré lunar, criada pelo dono, é um PNG de 3840 × 2160 com a lua crescente e
a jangada da logo sobre faixas de onda nas cores do tema, com uma versão 21:9
de 5120 × 2160 do mesmo desenho. Ela é o padrão da tela de bloqueio desde
04/12/2026 e não muda o papel da área de trabalho nem o do login.

| Imagem | Arquivo | SHA-256 |
|---|---|---|
| Estratos | [estratos.png](../../temas/papeis-de-parede/crepusculo/estratos.png) | `ab099f6017f9d956902fc95c6ee244a317badeab38116ad83e8407865d49364a` |
| Estratos 21:9 | [estratos-21x9.png](../../temas/papeis-de-parede/crepusculo/estratos-21x9.png) | `8853c371159cb023a0cbb8302b94d7e2a0f3f96ec64197837b91f1f8eae6157e` |
| Horizonte mineral | [horizonte-mineral.png](../../temas/papeis-de-parede/crepusculo/horizonte-mineral.png) | `8be53a283eae3f90dc907d2bd7d339a31f66b354307f05aa6a993c99cd711691` |
| Horizonte mineral 21:9 | [horizonte-mineral-21x9.png](../../temas/papeis-de-parede/crepusculo/horizonte-mineral-21x9.png) | `521858f3121b39793d29783e58d9986e0b4cffd0c3c3223d2a22da9f67052001` |
| Prisma noturno | [prisma-noturno.png](../../temas/papeis-de-parede/crepusculo/prisma-noturno.png) | `62a29727857de0bf1347733fa98715c5a9fad84b6c81eb0e7e09df63d8cd6e4e` |
| Prisma noturno 21:9 | [prisma-noturno-21x9.png](../../temas/papeis-de-parede/crepusculo/prisma-noturno-21x9.png) | `48781f01bc136714e8f1d5ae693b2731b4b06a5627eaa75903373eb6ab0da058` |
| Maré lunar | [mare-lunar.png](../../temas/papeis-de-parede/crepusculo/mare-lunar.png) | `a398687d789467d0c9e1fff48afa6df9c8874bed2854e58281ba90c0d01370f9` |
| Maré lunar 21:9 | [mare-lunar-21x9.png](../../temas/papeis-de-parede/crepusculo/mare-lunar-21x9.png) | `ba0dfb0cf09a8f55084cd8f9ddaa3a80ec04fcb3ca6211881c3d6392c3cc0525` |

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
| ![Papel de parede Estratos](../../temas/papeis-de-parede/crepusculo/estratos.png) | ![Papel de parede Horizonte mineral](../../temas/papeis-de-parede/crepusculo/horizonte-mineral.png) |

| Prisma noturno | Maré lunar (16:9; versão 21:9 no link da tabela) |
|---|---|
| ![Papel de parede Prisma noturno](../../temas/papeis-de-parede/crepusculo/prisma-noturno.png) | ![Papel de parede Maré lunar](../../temas/papeis-de-parede/crepusculo/mare-lunar.png) |

Os acentos do tema estão na seção 7 da [especificação](especificacao.md#7-turquesa-e-coral).
As imagens não definem versões diferentes da paleta: qualquer uma delas pode
ser combinada com a mesma paleta fixa `crepusculo`.

### Como usar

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

### Maré lunar na tela de bloqueio

O bloqueio usa a Maré lunar quando `JANGADA_PAPEL_BLOQUEIO` está vazio ou
ausente em `~/.config/jangada/jangada.conf`, com o mesmo `JANGADA_PAPEL_AJUSTE`
do papel de parede. Cada tela recebe a versão de proporção mais perto da sua,
16:9 ou 21:9, e o ajuste corrige o que sobrar; num monitor 21:9, o espelho da
versão 16:9 refletiria a lua, que fica rente à borda. Para trocar, ponha o
caminho de outra imagem:

```sh
JANGADA_PAPEL_BLOQUEIO=$HOME/Imagens/Papeis/estratos.png
```

A troca vale na próxima sessão ou depois de `jangada-tema --aplicar-papel`. Se
a imagem não abrir, o bloqueio usa o papel de parede da área de trabalho.

### Horizonte mineral na tela de login

O dono escolheu o [Horizonte mineral](../../temas/papeis-de-parede/crepusculo/horizonte-mineral.png)
para a tela de login. A combinação com a paleta `crepusculo` se reproduz assim:

1. Baixe `horizonte-mineral.png` pelo link acima e salve em `~/Imagens/Papeis`.
2. Aplique a imagem, a paleta e confira o login numa janela, sem alterar o sistema:

```sh
jangada-tema "$HOME/Imagens/Papeis/horizonte-mineral.png"
jangada-tema paleta crepusculo
jangada-sddm testar
```

3. Se a prévia estiver como esperado, aplique no login:

```sh
jangada-sddm aplicar
```

O `aplicar` copia o papel de parede atual para o tema de login, instala o tema
`jangada` e deixa só a sessão jangada visível no seletor do SDDM. As sessões
dos outros pacotes não são apagadas, e `jangada-sddm restaurar` mostra todas
de novo. Detalhes em [interface](../interface.md#tela-de-login-sddm). Depois de
trocar o papel de parede ou a paleta, rode `jangada-sddm aplicar` outra vez.

## Origem e integridade

Os nomes entregues foram mapeados para os destinos abaixo em `docs/crepusculo/`.
Os SHA-256 são dos originais, conferidos no recebimento em 29/11/2026.

| Nome entregue | Destino arquivado | SHA-256 do original |
|---|---|---|
| `crepusculo-especificacao.md` | `especificacao.md` | `ff365425a7140c2eacc4467bf66291fc884c0a6ccd162e177a9d945e93ee0fed` |
| `crepusculo-workflow-coordenador.md` | `roteiro-coordenador.md` | `d81b6afc210416fdc8ff8e49ebbe83085f4e54de6a94c2cd5f2d8b5efe00ee3a` |
| `Jangada_Crepusculo_Atlas_Visual_V3.html` | `atlas.html` | `7e7bac3b19fa76169602ece170205737a825531957f7813a98acdb81f0c23b07` |

O atlas foi copiado byte a byte. Cada Markdown recebeu somente uma nota curta
de arquivamento; removida essa nota, seu conteúdo corresponde ao original.

## Mestre e referências históricas

Por decisão do dono em 28/11/2026, o mestre HTML ficou fora do arquivamento
por indisponibilidade. Não há substituto nem pasta histórica do Crepúsculo.
Os estudos históricos restantes estão no atlas, identificados como históricos.

As citações e os caminhos históricos dos originais foram preservados,
inclusive os relativos ao mestre e os nomes de entrega usados pelo atlas.
Essas referências não são remissões locais novas. A tabela acima indica os
destinos arquivados para os nomes entregues.
