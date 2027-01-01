# Crepúsculo: especificação técnica do tema e dos fluxos do Jangada

> **Nota de arquivamento (29/11/2026):** Por decisão do dono de 28/11/2026,
> o mestre HTML ficou fora do arquivamento por indisponibilidade.
> Suas citações e caminhos históricos foram preservados neste documento.
> Os estudos históricos restantes estão no [atlas](atlas.html), identificados como históricos.

Versão 2, de 28/11/2026. Situação: proposta aprovada em parte pelo dono, sem
autorização de implementação além das tarefas indicadas na seção 2.

Este arquivo é o único documento normativo do tema Crepúsculo. O documento
mestre Crepúsculo (HTML de 28/11/2026) deve ser arquivado em `docs/historico/`
do Shell como registro, e prevalece este arquivo em caso de divergência.

### Mudanças da versão 2

| Seção | Mudança | Origem |
| --- | --- | --- |
| 1 | Superfícies obsoletas (Catamarã, Inspector) e interface Textual retiradas do escopo | Análise externa, conferida |
| 5.2 e 6 | Modo claro incluído no arquivo de paleta com os doze papéis; adiada apenas a conferência visual | Análise externa, conferida |
| 7 | Turquesa decidido: fora da V1, estudo do papel `secondary` na V2 | Análise externa |
| 8 | Arquivo de paleta, travas obrigatórias do gerador e aviso de reserva | Análise externa, ajustada |
| 8.4 | Vidro fosco: piso de opacidade vira decisão do dono, com os valores atuais | Correção da análise externa |
| 11.3 e 11.6 | Travas: mecanismo `flock` e hipótese de herança do descritor, no lugar de metadados de PID | Correção da análise externa |
| 11.2 | Fila não registra atuação; contagem por atuação exige campo novo | Conferido no código |
| 11.7 | Bloco de observabilidade por provedor no contrato | Análise externa |
| 12 | Saneamento documental | Análise externa, ajustada |
| 13 | Questões abertas atualizadas | |

## 0. Como usar este arquivo

Este arquivo reúne, num só lugar, os detalhes técnicos do documento mestre
Crepúsculo, as correções feitas depois da conferência com o código e as
decisões do dono, para que um agente consiga reproduzir o tema, entender por
que cada valor foi escolhido e propor melhorias com base verificável.

Bases examinadas:

| Repositório | Papel | Registro examinado |
| --- | --- | --- |
| `felipintoslv/jangada` | Shell: Hyprland, barra, temas, Central Qt, Vigia | `3e43a84` (23/11/2026) |
| `felipintoslv/jangada-core` | Core: sessões, isolamento, fila, revisão, delegação | `a760a49` (14/11/2026) |

Regras para o agente que usar este arquivo:

1. Antes de qualquer alteração, ler o `AGENTS.md` do repositório afetado e
   confirmar o registro atual com `git rev-parse HEAD`, porque os caminhos e
   números de linha citados aqui se referem aos registros da tabela acima.
2. Tratar como fato apenas o que estiver marcado como conferido; os itens
   marcados como hipótese ou questão aberta precisam de verificação no código.
3. Toda sugestão deve indicar arquivo, função, evidência e efeito esperado, e
   separar falha comprovada de hipótese.
4. Nenhuma sugestão pode enfraquecer isolamento, revisão independente ou
   confirmação humana para acomodar a aparência.

## 1. Escopo e fronteiras

- O tema pertence ao Shell. O Core não depende do Shell e continua usando as
  cores ANSI fixas no terminal, em que 1 é erro e 2 é sucesso.
- A logo oficial (`default/logo/jangada-symbolic.svg`, `jangada.png`,
  `jangada.txt`) não muda. A versão simbólica continua recolorida pela
  primária, e por isso aparece rosa no tema Crepúsculo.
- O desenho da embarcação não faz parte do escopo.
- O painel Shiny continua somente de leitura (decisão T10, 07/10/2026), e a
  paleta nele é opcional.
- Cor nunca é o único indicador de estado, e símbolo e rótulo acompanham
  sempre a cor.
- Fora do escopo, por não existirem mais no código: o Catamarã, retirado da
  barra pela migração `migrations/202610250000-barra-sem-catamara.sh`, e o
  Inspector, que passou a se chamar Vigia (`menus/vigia/`, `docs/vigia/`). A
  paleta do Vigia segue as fichas das janelas Qt, como a Central.
- Fora do plano: interface de terminal em Textual (decisão de 28/11/2026). O
  terminal recebe apenas `jangada estado` e ajuda agrupada por fluxo.
- Descartada: a tabela alternativa de símbolos do documento mestre (◷, ◇, ◉).

## 2. Decisões do dono (28/11/2026)

| Ponto | Decisão | Consequência para o agente |
| --- | --- | --- |
| Paleta Crepúsculo ajustada | Aprovada, condicionada à conferência visual em tela real | Usar os valores da seção 5; se o rosa `#E08AA8` parecer claro demais, testar valores a partir de `#D9779A`, que ainda passam no validador |
| Modo claro | Conferência visual adiada | Os valores das seções 5.2 e 6 entram no arquivo de paleta e passam no validador desde a V1, porque o modelo `fichas.json` tem os dois modos; o que fica para depois é a conferência em tela real e o ajuste fino |
| Início da frente funcional | Reconciliação de travas e contratos antes do `jangada estado` | Não implementar o resumo no terminal antes de a reconciliação estar homologada |
| Interface de terminal em Textual | Retirada do plano | Não propor nova interface de ação; reabrir somente com evidência de uso |
| Envio integrado ao coordenador | Estudo autorizado, sem implementação | Produzir apenas análise de riscos e desenho, tomando o Vigia como referência |

Ordem de início: a frente visual (V1) e a frente funcional (F1 e F2) começam em
paralelo, porque não alteram os mesmos arquivos.

## 3. Paleta de origem

A paleta foi inspirada na arte de areia colorida do Ceará e na luminosidade de
telas atuais, e a preferência pelo Crepúsculo foi expressa pelo dono.

| Nome | Valor | Papel previsto no documento mestre |
| --- | --- | --- |
| Noite | `#180F1B` | Fundo profundo |
| Berinjela | `#300A24` | Fundo principal; já é o fundo opcional do terminal (`JANGADA_TERMINAL_FUNDO`) |
| Vinho | `#442035` | Superfície |
| Crepúsculo | `#C65C82` | Identidade e seleção |
| Coral | `#FF7168` | Erro ou interrupção |
| Âmbar | `#FFC857` | Espera e atenção |
| Turquesa | `#32E6C4` | Foco e atividade |
| Cinza | `#7F849C` | Informação secundária; já é a cor ANSI 8 do Alacritty |
| Sal | `#EADBC9` | Texto |

Proporção indicativa de área: 65% fundo, 20% superfície, 8% neutros, 4%
turquesa, 2% coral e 1% âmbar, podendo o rosa substituir parte dos acentos.

## 4. Arquitetura atual de temas no Shell (conferida)

### 4.1 Fluxo de geração

```mermaid
flowchart LR
  T["jangada-tema imagem | --cor #hex"] --> M["matugen com default/matugen/config.toml"]
  M --> MOD["modelos em default/matugen/modelos/"]
  MOD --> OUT["~/.config/jangada/*"]
  OUT --> F["fichas.json"]
  F --> V["default/visual/fichas.py: validar()"]
  V -->|todos os pares >= 4,5:1| QT["Janelas Qt: Central, Vigia"]
  V -->|algum par < 4,5:1| R["reserva default/visual/padrao.json (azul)"]
  R --> QT
```

- `default/matugen` é um link para `temas/matugen`.
- `config.toml` usa `prefer = "saturation"`, `fallback_color = "#4f8fba"` e o
  esquema de `JANGADA_TEMA_ESQUEMA`, cujo padrão é `scheme-fidelity`.
- `jangada-tema --cor "#hex"` gera um esquema a partir de uma cor, mas o
  Matugen deriva todos os papéis dessa cor, de modo que a opção não reproduz
  uma paleta exata.
- A tela de entrada fica em pasta do sistema e só muda com
  `jangada-sddm aplicar`, que o `jangada-tema` apenas recomenda.

### 4.2 Modelos e papéis do Matugen usados

| Modelo | Saída | Papéis usados |
| --- | --- | --- |
| `hypr.lua` | `hypr/cores.lua` | `primary` (borda ativa), `outline_variant` (borda inativa), `shadow`; a borda de janela de agente é fixa, `#B9A8FF` |
| `waybar.css` | `waybar/cores.css` | `surface`, `on_surface`, `on_surface_variant`, `primary`, `on_primary`, `tertiary` (como `atencao`); as cores de estado são fixas em `waybar/base.css` |
| `mako` | `mako/config` | `surface_container`, `on_surface`, `primary`, `error`, `tertiary` (agente aguardando); o aviso de agente é fixo, `#B9A8FF` |
| `fuzzel.ini` | `fuzzel/fuzzel.ini` | `surface_container`, `on_surface`, `primary`, `primary_container`, `on_primary_container` |
| `hyprlock.conf` | `hyprlock/hyprlock.conf` | `surface`, `surface_container`, `on_surface`, `primary`, `error` |
| `ghostty` | `ghostty/cores` | fundo, texto, cursor e seleção do tema |
| `alacritty.toml` | `alacritty/cores.toml` | `surface`, `on_surface`, `primary`, `on_primary`, `primary_container`, `on_primary_container` |
| `sddm.conf` | `sddm/theme.conf.user` | `surface`, `surface_container`, `on_surface`, `primary`, `primary_container`, `on_primary_container`, `error` |
| `fichas.json` | `fichas.json` | `surface`, `surface_container`, `on_surface`, `on_surface_variant`, `primary`, `on_primary`, `tertiary` |

Os modelos usam as formas `{{colors.PAPEL.default.hex}}`,
`{{colors.PAPEL.default.hex_stripped}}` e, no `fichas.json`,
`{{colors.PAPEL.dark.hex}}` e `{{colors.PAPEL.light.hex}}`.

### 4.3 Fichas das janelas Qt

Definidas em `docs/identidade-visual.md` e aplicadas por
`menus/tarefas/aparencia.py`, com a função `folha_de_estilo(cores, modo)`.

| Ficha | Papel |
| --- | --- |
| `superficie` | Fundo da janela, das listas e dos campos |
| `superficie_elevada` | Cartão cheio, faixa de resumo, cabeçalho de colunas e botão secundário |
| `texto` | Texto comum |
| `texto_suave` | Rótulo de apoio, motivo de botão indisponível, aba não escolhida |
| `primaria` | Botão principal, aba escolhida, linha selecionada, foco e logo |
| `texto_primario` | Texto sobre a primária |
| `atencao` | Aviso e falha de consulta |

Pares conferidos por `validar()`, todos com mínimo de 4,5:1, em cada modo:
`texto/superficie`, `texto_suave/superficie`, `texto/superficie_elevada`,
`texto_suave/superficie_elevada`, `primaria/superficie`,
`texto_primario/primaria` e `atencao/superficie`, além de cada cor de
`ESTADOS` contra `superficie` e `superficie_elevada`. Qualquer falha troca o
modo inteiro pela reserva, sem aviso na tela.

Cores derivadas, que também precisam passar: linha divisória (`texto` a 22%
sobre `superficie`), contorno de controle (mistura mais leve de `texto_suave`
sobre `superficie` com 3:1) e linha selecionada (`superficie_elevada` com a
primária por cima em 4,5:1).

### 4.4 Estados e símbolos

Fixos em `default/visual/fichas.py`, por modo e não por tema:

| Estado | Símbolo | Escuro | Claro |
| --- | --- | --- | --- |
| Planejada | ○ | texto suave | texto suave |
| Pronta | ● | texto | texto |
| Executando | ↻ | `#85baff` | `#005a9c` |
| Em revisão | ⌕ | `#c9b6f2` | `#65408f` |
| Concluída | ✓ | `#96d6a8` | `#22633a` |
| Bloqueada | Ⅱ | `#f2c66d` | `#715400` |
| Falhou | × | `#f09d93` | `#a12d2b` |
| Cancelada | − | texto suave | texto suave |

O documento mestre propunha outra tabela de símbolos (◷, ◇, ◉), que foi
descartada para não criar uma segunda linguagem para os mesmos estados.

### 4.5 Tipografia e medidas (inalteradas)

Inter 14 px, com mínimo de 13 px; JetBrains Mono 13 px para dados e saída de
terminal; título 24 px com peso 600, subtítulo 18 px com peso 600; espaços em
múltiplos de 4 px; raio de 8 px. No terminal, JetBrainsMono Nerd Font 12 com
margem de 14 x 12.

## 5. Fichas Crepúsculo

### 5.1 Por que a paleta original foi ajustada

Conferida com `fichas.validar()` no registro `3e43a84`, a paleta original é
rejeitada no modo escuro:

| Par | Valores originais | Contraste | Resultado |
| --- | --- | --- | --- |
| `primaria/superficie` | `#C65C82` sobre `#300A24` | 4,40:1 | Falha |
| `texto_primario/primaria` | `#EADBC9` sobre `#C65C82` | 2,95:1 | Falha |
| `texto_suave/superficie_elevada` | `#7F849C` sobre `#442035` | 3,78:1 | Falha |

### 5.2 Valores aprovados

O `validar()` confere cada modo de forma independente, de modo que um modo
claro ausente ou inválido levaria só esse modo à reserva. Mesmo assim, os
dois modos entram no arquivo de paleta, para que nenhum caia na reserva.

| Ficha | Escuro | Claro (conferência visual adiada) | Origem |
| --- | --- | --- | --- |
| `superficie` | `#300A24` | `#F7EEE4` | Berinjela; sal clareado |
| `superficie_elevada` | `#442035` | `#EADBC9` | Vinho; sal |
| `texto` | `#EADBC9` | `#300A24` | Sal; berinjela |
| `texto_suave` | `#A3A8BD` | `#5A4654` | Cinza clareado |
| `primaria` | `#E08AA8` | `#9C3A62` | Crepúsculo clareado; escurecido no claro |
| `texto_primario` | `#180F1B` | `#FFFFFF` | Noite; branco |
| `atencao` | `#FFC857` | `#7A5400` | Âmbar; âmbar escurecido |

Contrastes do modo escuro: 12,95 (`texto/superficie`), 7,44
(`texto_suave/superficie`), 10,29 (`texto/superficie_elevada`), 5,91
(`texto_suave/superficie_elevada`), 7,01 (`primaria/superficie`), 7,45
(`texto_primario/primaria`) e 11,43 (`atencao/superficie`). As cores de
`ESTADOS` ficam entre 8,33 e 10,94 sobre a berinjela e entre 6,62 e 8,69
sobre o vinho.

Contrastes do modo claro: 15,32, 7,51, 12,95, 6,35, 5,73, 6,57 e 5,91, na
mesma ordem, e `ESTADOS` entre 5,21 e 6,82.

Alternativas de primária que também passam no escuro, para a conferência
visual: `#D9779A` (5,91 sobre berinjela, 4,69 sobre vinho), `#DC7FA0` (6,35;
5,04) e `#E394B0` (7,64; 6,07).

## 6. Papéis do Matugen para o tema Crepúsculo

Os modelos da seção 4.2 precisam de doze papéis em cada modo. Os valores
abaixo derivam da seção 5 e foram calculados com a mesma fórmula de contraste
de `fichas.py`.

### 6.1 Modo escuro

| Papel | Valor | Par conferido | Contraste |
| --- | --- | --- | --- |
| `surface` | `#300A24` | | |
| `surface_container` | `#442035` | | |
| `on_surface` | `#EADBC9` | sobre `surface` / `surface_container` | 12,95 / 10,29 |
| `on_surface_variant` | `#A3A8BD` | sobre `surface` / `surface_container` | 7,44 / 5,91 |
| `primary` | `#E08AA8` | sobre `surface` / `surface_container` | 7,01 / 5,57 |
| `on_primary` | `#180F1B` | sobre `primary` | 7,45 |
| `primary_container` | `#6B2D4E` | | |
| `on_primary_container` | `#F7D9E4` | sobre `primary_container` | 7,58 |
| `tertiary` | `#FFC857` | sobre `surface` / `surface_container` | 11,43 / 9,08 |
| `error` | `#FF7168` | sobre `surface` / `surface_container` | 6,54 / 5,20 |
| `outline_variant` | `#8A6680` | sobre `surface` (borda, mínimo 3:1) | 3,59 |
| `shadow` | `#180F1B` | | |

### 6.2 Modo claro

| Papel | Valor | Par conferido | Contraste |
| --- | --- | --- | --- |
| `surface` | `#F7EEE4` | | |
| `surface_container` | `#EADBC9` | | |
| `on_surface` | `#300A24` | sobre `surface` / `surface_container` | 15,32 / 12,95 |
| `on_surface_variant` | `#5A4654` | sobre `surface` / `surface_container` | 7,51 / 6,35 |
| `primary` | `#9C3A62` | sobre `surface` / `surface_container` | 5,73 / 4,84 |
| `on_primary` | `#FFFFFF` | sobre `primary` | 6,57 |
| `primary_container` | `#F2CFDC` | | |
| `on_primary_container` | `#3A0A22` | sobre `primary_container` | 11,82 |
| `tertiary` | `#7A5400` | sobre `surface` / `surface_container` | 5,91 / 5,00 |
| `error` | `#A12D2B` | sobre `surface` / `surface_container` | 6,26 / 5,29 |
| `outline_variant` | `#9A8090` | sobre `surface` (borda, mínimo 3:1) | 3,12 |
| `shadow` | `#000000` | | |

## 7. Turquesa e coral

Decisão da sala: o turquesa e o coral ficam fora das janelas Qt, onde o foco
já usa a primária, e entram apenas nas bordas do Hyprland, na barra e no
cursor do terminal, sem alterar o significado das cores ANSI.

O coral entra sem conflito como `error`. O turquesa, porém, não tem papel
livre nos modelos atuais, e isso é uma questão aberta:

| Opção | Como funciona | Efeito colateral |
| --- | --- | --- |
| A. Turquesa como `tertiary` | Bordas de janelas de agente e indicador de atividade ficam turquesa | O `fichas.json` e a barra usam `tertiary` como `atencao`, de modo que o âmbar deixaria de ser a cor de atenção; exigiria gravar `fichas.json` com mapeamento próprio |
| B. Novo papel nos modelos | Introduzir `secondary` (ou papel equivalente) em `hypr.lua`, `waybar.css` e `alacritty.toml` para borda de agente, atividade e cursor | Muda também os temas gerados por imagem, que passariam a usar a cor secundária do Matugen nesses pontos; precisa de comparação antes e depois |
| C. Sem turquesa na primeira entrega | Tema funciona só com rosa, âmbar e coral | Perde parte da identidade proposta, mas não altera modelos |

Decisão: opção C na V1, entregando o tema com rosa `#E08AA8`, âmbar `#FFC857`
e coral `#FF7168`, sem risco para os temas gerados por imagem. Na V2, e só se
o dono quiser o turquesa, estudar a opção B, introduzindo `secondary` apenas
em `hypr.lua`, `waybar.css` e `alacritty.toml`, com comparação de antes e
depois em três papéis de parede (um escuro, um claro e um saturado). Turquesa
sobre berinjela tem 11,09:1, e a noite sobre turquesa tem 11,80:1.

Decisão de 26/12/2026: o turquesa virou uma paleta própria,
`default/paletas/turquesa.json`, com a menta como `primary`, e a opção B foi
descartada. As janelas de agente e o estado trabalhando usam a lavanda
`#B9A8FF`, fixa em todos os temas, sem papel novo do Matugen; a `crepusculo`
não mudou. As funções estão em
[identidade visual](../../identidade-visual.md#função-das-cores-na-barra-nas-bordas-e-nas-notificações).

## 8. Mecanismo de aplicação (questão aberta)

O tema deve ser aplicado por um comando do tipo
`jangada-tema paleta crepusculo`, que preencha os mesmos modelos da seção 4.2
com os valores das seções 5 e 6 em vez de derivá-los de uma imagem.

Caminhos a verificar, nesta ordem:

1. Confirmar se a versão instalada do Matugen aceita uma paleta pronta como
   entrada, por importação de arquivo ou opção equivalente. Não foi verificado.
2. Caso não aceite, escrever um gerador próprio em Python, que leia o arquivo
   de paleta da seção 8.1, substitua `{{colors.PAPEL.default.hex}}`,
   `{{colors.PAPEL.default.hex_stripped}}`, `{{colors.PAPEL.dark.hex}}` e
   `{{colors.PAPEL.light.hex}}` nos nove modelos de
   `temas/matugen/modelos/` e grave nas mesmas saídas de `config.toml`,
   reaproveitando `fichas.validar()` e `fichas.contraste()`. O modo usado em
   `default` precisa ser definido (hoje o Matugen escolhe), e a proposta é
   usar o escuro.

### 8.1 Arquivo de paleta

`default/paletas/crepusculo.json`, com os doze papéis das seções 6.1 e 6.2:

```json
{
  "versao": 1,
  "nome": "crepusculo",
  "padrao": "dark",
  "dark": {
    "surface": "#300A24", "surface_container": "#442035",
    "on_surface": "#EADBC9", "on_surface_variant": "#A3A8BD",
    "primary": "#E08AA8", "on_primary": "#180F1B",
    "primary_container": "#6B2D4E", "on_primary_container": "#F7D9E4",
    "tertiary": "#FFC857", "error": "#FF7168",
    "outline_variant": "#8A6680", "shadow": "#180F1B"
  },
  "light": {
    "surface": "#F7EEE4", "surface_container": "#EADBC9",
    "on_surface": "#300A24", "on_surface_variant": "#5A4654",
    "primary": "#9C3A62", "on_primary": "#FFFFFF",
    "primary_container": "#F2CFDC", "on_primary_container": "#3A0A22",
    "tertiary": "#7A5400", "error": "#A12D2B",
    "outline_variant": "#9A8090", "shadow": "#000000"
  }
}
```

### 8.2 Travas obrigatórias do gerador

1. Todo o resultado é gerado numa pasta temporária, e nada é gravado em
   `~/.config/jangada` antes de as duas conferências seguintes passarem.
2. Conferência de modelo: depois da substituição, se restar `{{` ou `}}` em
   qualquer saída, o gerador termina com código diferente de zero e indica o
   arquivo e o papel ausente.
3. Conferência de contraste: o `fichas.json` gerado passa por
   `fichas.validar()`, e qualquer par abaixo do mínimo encerra com código
   diferente de zero, mostrando o par, os dois valores e o contraste obtido,
   em vez de cair na reserva.
4. Só então as saídas substituem as anteriores, com cópia de segurança.

Requisitos de qualquer caminho, vindos do `AGENTS.md` e do README do Shell:

- respeitar `JANGADA_SIMULAR=1`, mostrando o que faria sem gravar;
- fazer cópia de segurança antes de sobrescrever e permitir voltar ao tema por
  imagem com o mesmo comando de hoje;
- gravar apenas em `~/.config/jangada`, sem tocar em `~/.config/alacritty` ou
  em configurações de outras sessões;
- recarregar a interface pelos mesmos procedimentos do `jangada-tema` e avisar
  que a tela de entrada exige `jangada-sddm aplicar`;
- passar por `fichas.validar()` e falhar com mensagem visível, em vez de cair
  em silêncio na reserva azul.

### 8.3 Aviso de reserva nas janelas

A reserva continua necessária em tempo de execução, para que a Central e o
Vigia abram mesmo com `fichas.json` ausente ou corrompido, mas deixa de ser
silenciosa. A informação deve nascer em `default/visual/fichas.py`, onde a
reserva é escolhida: `carregar()` passa a informar, por modo, se usou a
reserva e qual par falhou, sem mudar o formato atual das cores para não
quebrar quem já o consome (por exemplo, numa função nova ou numa chave
separada). `menus/tarefas/aparencia.py` e a janela do Vigia leem essa
informação e mostram um aviso discreto no topo, com texto e símbolo, além da
cor.

### 8.4 Vidro fosco e contraste

O `validar()` não deve calcular transparência. Os valores atuais estão em
`hyprland/aparencia.lua`: `active_opacity` 0,88 e `inactive_opacity` 0,78,
ambos 1 com `JANGADA_VIDRO=0`. A proposta de um piso de 0,85 para janelas com
texto alteraria as janelas inativas, que hoje ficam em 0,78, e por isso é uma
decisão do dono, a tomar depois de ver o tema em tela real no portão V2, sobre
papéis de parede claros e escuros.

## 9. Verificação reproduzível

Executar a partir da raiz do Shell:

```python
import importlib.util

spec = importlib.util.spec_from_file_location('fichas', 'default/visual/fichas.py')
fichas = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fichas)

crepusculo = {
    'dark': {'superficie': '#300A24', 'superficie_elevada': '#442035',
             'texto': '#EADBC9', 'texto_suave': '#A3A8BD',
             'primaria': '#E08AA8', 'texto_primario': '#180F1B',
             'atencao': '#FFC857'},
    'light': {'superficie': '#F7EEE4', 'superficie_elevada': '#EADBC9',
              'texto': '#300A24', 'texto_suave': '#5A4654',
              'primaria': '#9C3A62', 'texto_primario': '#FFFFFF',
              'atencao': '#7A5400'},
}
resultado = fichas.validar(crepusculo)
for modo in crepusculo:
    situacao = 'aceito' if resultado[modo] == crepusculo[modo] else 'rejeitado'
    print(modo, situacao)
```

Saída esperada no registro `3e43a84`: `dark aceito` e `light aceito`. O caso
deve ser acrescentado a `testes/fichas.py`, junto com um caso que confirme a
rejeição da paleta original da seção 5.1.

## 10. Critérios de aceite da frente visual

- [ ] `fichas.validar()` aceita os dois modos sem recorrer à reserva.
- [ ] Teste em `testes/fichas.py` cobre a paleta aprovada e a original rejeitada.
- [ ] Gerador recusa modelo com papel ausente e paleta com par abaixo do
      mínimo, com código de saída diferente de zero e mensagem precisa.
- [ ] Janelas Qt mostram aviso quando a reserva está ativa.
- [ ] Barra, menu, notificações, bloqueio, terminal, bordas e tela de entrada
      usam os papéis da seção 6.
- [ ] Contorno inativo e foco atingem pelo menos 3:1.
- [ ] Vidro fosco ligado e desligado conferido em sessão real.
- [ ] Retorno ao tema por imagem testado e documentado.
- [ ] Imagens de antes e depois anexadas à revisão.
- [ ] Conferência com simulação de daltonismo dos estados, que continuam
      acompanhados de símbolo e rótulo.
- [ ] `testes/verificar.sh` sem regressão e revisão independente por
      `jangada-validar`.

## 11. Frente funcional: detalhes técnicos do documento mestre

### 11.1 Contratos de consulta existentes (conferidos no código)

| Consulta | Finalidade |
| --- | --- |
| `jangada-agentes --lista-json` | Sessões, para a Central e o contador |
| `jangada-agentes --observacao-json` | Caminhos observados pela Central |
| `jangada-agentes --sessao-worktree-json CAMINHO` | Sessão por árvore de trabalho |
| `jangada-agentes --contexto-json SESSAO` | Contexto explícito da sessão |
| `jangada-agentes --coordenadores-json` | Coordenadores e ciclo da atuação |
| `jangada-agentes --integracao-json` | Prévia de integração (`bin/jangada-agentes:745`) |
| `jangada-agentes --rodadas-json` | Rodadas de revisão |
| `jangada-agente --capacidades-json` | Agentes e perfis disponíveis (`bin/jangada-agente:115`) |
| `jangada-fila --json` | Fila persistente |
| `jangada doctor --json` | Diagnóstico do Core |
| `jangada-router cotas` | Cotas em cache, sem `--atualizar` |

Campos novos respeitam o contrato K1 (opções, códigos de saída e formatos
preservados) e o campo `versao`; mudança incompatível exige nova versão.

### 11.2 Dimensões de estado propostas

Cada dimensão é independente, e campo ausente aparece como desconhecido, sem
ser inventado. O mapeamento é feito em documento antes de qualquer migração.

| Dimensão | Valores conceituais |
| --- | --- |
| Atuação | aberta, finalizada |
| Processo | vivo, ausente, incerto |
| Tarefa | planejada, enfileirada, executando, entregue, cancelada, falha confirmada |
| Evidência | observada, confirmada, insuficiente |
| Validação | não realizada, parcial, realizada, resultado desconhecido |
| Integração | não solicitada, pendente, integrada, recusada |

O documento mestre exibia "Modo: exploração" nas telas, mas o Core não registra
modo em `bin/` nem em `orquestracao/`. A Central deve mostrar, no lugar, a
contagem de tarefas abertas e aguardando autorização por atuação.

Conferido no código: `bin/jangada-fila` não registra atuação, e o termo só
aparece em `bin/jangada-coordenador`. A contagem por atuação exige, portanto,
um campo novo que ligue a tarefa da fila à atuação que a abriu, definido em
contrato na F2 e só então exibido na F4. Até lá, a Central pode mostrar a
contagem por projeto, que a fila já fornece, com o rótulo "no projeto", e não
"nesta atuação".

### 11.3 Limites conhecidos da versão 1.1.0 do Core

- agy 1.4.11 não emite evento de pedido de permissão, e Esc ou `/exit` não
  chegam ao gancho, por isso o coordenador agy nunca aparece como aguardando.
- Claude interrompido com Esc e Codex com erro do provedor ficam em
  `trabalhando` até o próximo evento; a Central já mostra "sem sinal há N min"
  a partir de 15 minutos (registro `f945c54` do Shell).
- Delegação agy encerrada por janela fechada ou SIGKILL não entra em
  `delegacoes.jsonl`, e a trava fica ocupada até o prazo.
- Revisão independente na fila cobre apenas risco 1 com contexto `diff`.
- `test_trava_liberada_apos_interrupcao` falhou em 3 de 24 rodadas paralelas;
  a espera de 5 s de `jangada_com_trava_dir` é a suspeita registrada, e a
  seção 11.6 traz outra hipótese.
- `docs/comandos.md` lista `--provedor claude|codex` para o coordenador,
  enquanto `docs/ciclo-da-tarefa.md` e a Central incluem o agy.

### 11.4 Fluxos F01 a F16

Os fluxos são reconstruções a partir da documentação, e a coluna "Situação
atual" precisa ser confirmada no código antes de qualquer alteração.

| Fluxo | Situação atual | Regra de aceite |
| --- | --- | --- |
| F01 Entrada e seleção de projeto | Central oferece Novo projeto, Novo coordenador e Nova tarefa | Nunca selecionar projeto ambíguo em silêncio; mostrar caminho e identidade |
| F02 Cadastro de projeto | Central cadastra repositório com registro e não inicializa o Git | Conferência fora da linha da interface; nenhum arquivo sobrescrito |
| F03 Abrir ou retomar coordenador | Core decide criar ou retomar; sessão viva recebe foco | Nunca confundir pedido de abertura com abertura confirmada |
| F04 Conversas independentes | Um coordenador por projeto; envio integrado depende de D8 | Nenhuma cópia implícita de contexto entre conversas |
| F05 Exploração e planejamento | Exploração antes da execução é decisão registrada | Indicação visual não concede permissão; autorização ligada ao plano |
| F06 Nova tarefa | Formulário com modo Recomendado e opções avançadas | Modelo, perfil e revisor conferidos pelo Core; falha de abertura tratada |
| F07 Delegação e fila | Fila e delegação existentes, conforme política e provedor | Não ampliar concorrência antes de resolver a trava intermitente |
| F08 Acompanhamento de sessões | Central mostra último sinal e não deduz integração pelos ganchos | Distinguir processo, tarefa, atuação e revisão; silêncio não é falha |
| F09 Intervenção e permissões | Central abre o terminal para perguntas e permissões | Ausência de evento do agy não significa ausência de pendência |
| F10 Provedores, modelos e contas | Capacidades e cotas consultadas; Claude não medido | Sem troca implícita de conta; atualização remota exige autorização |
| F11 Revisão e integração | Central mostra prévia; integração exige revisão independente e reconferência sob trava | Concluída não significa revisada nem integrada; segredos fora da prévia |
| F12 Interrupção e reconciliação | Lacunas de registro e travas órfãs relatadas | Consulta não altera estado; reconciliação explícita e repetível sem efeito duplo, protegida contra corrida e reutilização de PID |
| F13 Encerramento de tarefa e atuação | Central distingue encerrar, descartar e finalizar atuação | Fechar a interface não mata o coordenador; pendências preservadas |
| F14 Troca de projetos e recuperação | Contexto explícito tem contrato; consulta do último contexto é proposta | Respostas atrasadas da seleção anterior são descartadas; autorizações não são restauradas |
| F15 Falhas, diagnóstico e ajuda | Ajuda e `doctor` no terminal; agrupamento por fluxo proposto | Nenhum reparo automático; erro nunca aparece como lista vazia |
| F16 Painel Shiny | Somente leitura (T10) | Sem criar, cancelar, integrar, aprovar ou reconciliar pelo painel |

Três fluxos com maior risco, em forma de diagrama:

```mermaid
flowchart TD
  A[Consultar sessão] --> B{Resposta válida?}
  B -->|Não| C[Preservar último dado e indicar erro]
  B -->|Sim| D{Sinal recente e suficiente?}
  D -->|Não| E[Estado incerto com idade do sinal]
  D -->|Sim| F[Estado observado]
  E --> G[Oferecer acesso ao cliente nativo]
  F --> G
```

```mermaid
flowchart TD
  A[Entrega disponível] --> B[Evidências e nível de revisão]
  B --> C{Validação suficiente?}
  C -->|Não| D[Pedir revisão ou correção]
  D --> B
  C -->|Sim| E[Prévia de base e candidato]
  E --> F{Confirmação humana ligada ao candidato?}
  F -->|Não| G[Manter entrega sem integrar]
  F -->|Sim| H[Core reconfere sob trava]
  H --> I[Mostrar resultado efetivo]
```

```mermaid
flowchart TD
  A[Interrupção detectada] --> B[Consultar evidências e dono da trava]
  B --> C{Trava órfã confirmada?}
  C -->|Não| D[Preservar trava e informar incerteza]
  C -->|Sim| E[Reconciliação explícita pelo Core]
  E --> F[Registrar interrupção e liberar]
  F --> G[Oferecer retomada]
```

### 11.5 Fases da frente funcional

1. F1, linha de base e taxonomia: executar `testes/verificar.sh` em ambiente
   sintético e mapear os estados gravados para as dimensões da seção 11.2.
2. F2, reconciliação e contratos: travas órfãs, delegações interrompidas e
   idade do último sinal no contrato do Core.
3. F3, terminal: `jangada estado` para o projeto do diretório atual e ajuda
   agrupada por fluxo, ambos sobre os contratos.
4. F4, Central: contagem de tarefas por atuação e nível de validação na aba
   Entrega.
5. F5, estudo de envio integrado ao coordenador, com base em
   `menus/vigia/conversa.py`, em canal autenticado pelo Core e inacessível ao
   executor (decisões D8 e D10), sem implementação. Do Vigia se reaproveita o
   desenho: motor sem Qt nem terminal, mascaramento e saída externa tratada
   como dado. Diferente do Vigia, que é somente leitura em
   `--mode plan --sandbox`, o envio ao coordenador precisa passar por um
   subcomando do Core que confira identidade da atuação e da conversa e que o
   ambiente do executor não alcance.

### 11.6 Travas: mecanismo real e hipótese de correção

Conferido no código do Core:

- `jangada_com_trava_dir` (`bin/jangada-config:915`) usa `flock -w 5` sobre o
  descritor 9 da pasta. O "5 s" é o tempo máximo de espera para obter a trava,
  e não um prazo de limpeza. Sem `flock`, a função recorre a
  `_jangada_trava_obter` (`bin/jangada-config:512`), que cria
  `.trava.d` com `mkdir` e a remove quando ela tem mais de 15 s.
- `bin/jangada-delegar:895` usa `flock -n` sobre o descritor do agy e recusa
  com `execucao_ocupada` quando a trava está ocupada.

Consequência: uma trava de `flock` é liberada pelo sistema quando todos os
processos que mantêm o descritor aberto terminam, e por isso a reutilização de
PID não afeta esse caminho. A proposta externa de gravar PID, `starttime` e
sessão na trava não resolve o problema e só faria sentido no caminho
alternativo com `mkdir`.

Hipótese (não comprovada): os processos filhos herdam o descritor da trava.
Um agy que fica órfão depois de SIGKILL no `jangada-delegar` continua com o
descritor aberto e mantém a trava, o que corresponde ao limite registrado na
versão 1.1.0. No teste intermitente, o `sleep 30` herda o descritor 9, e o
teste espera apenas pelo `bash` (`processo.wait`), não pelo grupo inteiro,
de modo que, sob carga, o `sleep` pode ainda segurar a trava quando a segunda
chamada começa a esperar os 5 s.

Passos propostos, nesta ordem:

1. Instrumentar o teste com os horários de obtenção da trava, envio do sinal,
   fim do `bash` e fim de cada processo do grupo, e conferir com `fuser` ou
   `/proc/*/fd` quem mantém o descritor quando a segunda chamada falha.
2. Se a hipótese se confirmar, avaliar fechar o descritor no comando
   protegido (`"$@" 9<&-`) onde o filho não precisa da trava, e esperar pelo
   grupo inteiro no teste.
3. No `jangada-delegar`, avaliar se o agy deve receber o descritor ou se a
   trava deve ser mantida apenas pelo controlador, que então encerra o grupo
   do agy antes de sair.
4. Só depois disso reconsiderar o prazo de 5 s.

### 11.7 Observabilidade por provedor no contrato

Para que a Central e o `jangada estado` não fixem listas de limitações, o Core
declara o que cada provedor sinaliza. Proposta de bloco, por provedor:

```json
"observabilidade": {
  "versao": 1,
  "sinaliza_permissao": false,
  "sinaliza_interrupcao_esc": false,
  "sinaliza_erro_do_provedor": false,
  "sinal_de_vida": true
}
```

Valores para o agy 1.4.11, conforme a versão 1.1.0: sem evento de permissão e
sem Esc ou `/exit` no gancho. Para Claude e Codex: sem gancho na interrupção
por Esc (Claude) e no erro do provedor (Codex). Os valores devem vir de
homologação registrada, e não de suposição.

Questão aberta: o bloco pode ir em `jangada-agente --capacidades-json`, que
hoje descreve o lançador, ou numa consulta própria de provedores, já que
`jangada-provedor` hoje só pausa e ativa. A interface lê o bloco e, quando o
provedor não sinaliza permissão, mostra que a ausência de pendência não é
garantida.

## 12. Saneamento documental

Antes de liberar agentes para implementar:

- Arquivar o documento mestre Crepúsculo em `docs/historico/` do Shell e citar
  este arquivo como normativo em `docs/identidade-visual.md`.
- Corrigir `jangada-core/docs/comandos.md`, que lista
  `--provedor claude|codex` para o coordenador, enquanto o código, o
  `docs/ciclo-da-tarefa.md` e a Central aceitam também o agy. Tarefa da F1.
- `jangada/docs/historico/` já se declara histórico no próprio README, com o
  aviso de que caminhos e linhas são os da época da divisão em dois
  repositórios (16/10/2026). Basta acrescentar, nos README de
  `coordenacao-central/` e `modularizacao-3.0/` dessa pasta, uma linha que
  aponte para a versão viva em `jangada-core/docs/`, para que um agente não
  leia contratos antigos como vigentes.

## 13. Questões abertas para sugestão dos agentes

1. O Matugen instalado aceita paleta pronta? Se aceitar, com qual opção e em
   qual versão?
2. O rosa `#E08AA8` mantém a identidade em tela real, ou um valor entre
   `#D9779A` e `#DC7FA0` funciona melhor?
3. O piso de opacidade da seção 8.4 deve ser adotado, e com qual valor?
4. A hipótese de herança do descritor da seção 11.6 se confirma?
5. O bloco de observabilidade da seção 11.7 fica no lançador ou numa consulta
   própria de provedores?
6. Qual campo liga a tarefa da fila à atuação do coordenador (seção 11.2)?

Respondidas nesta versão: aviso de reserva (seção 8.3), representação dos
limites de provedor (seção 11.7) e opção do turquesa (seção 7).

## 14. Referências no código

| Assunto | Caminho |
| --- | --- |
| Guia visual das janelas Qt | `jangada/docs/identidade-visual.md` |
| Interface, terminal e tela de entrada | `jangada/docs/interface.md` |
| Inventário da Central | `jangada/docs/central-o-que-funciona.md` |
| Validador e estados | `jangada/default/visual/fichas.py` |
| Reserva de cores | `jangada/default/visual/padrao.json` |
| Configuração e modelos do Matugen | `jangada/temas/matugen/config.toml`, `jangada/temas/matugen/modelos/` |
| Geração do tema | `jangada/bin/jangada-tema` |
| Componentes Qt | `jangada/menus/tarefas/aparencia.py` |
| Vigia | `jangada/docs/vigia/`, `jangada/menus/vigia/conversa.py` |
| Limites da versão 1.1.0 | `jangada-core/docs/versao-1.1.0.md` |
| Plano e decisões de coordenação | `jangada-core/docs/coordenacao-central/` |
| Opacidade do vidro fosco | `jangada/hyprland/aparencia.lua`, `jangada/hyprland/vidro.lua` |
| Travas | `jangada-core/bin/jangada-config` (`jangada_com_trava_dir`, `_jangada_trava_obter`), `jangada-core/bin/jangada-delegar` |
| Teste intermitente | `jangada-core/testes/baseline.py`, `test_trava_liberada_apos_interrupcao` |
| Migração que retirou o Catamarã | `jangada/migrations/202610250000-barra-sem-catamara.sh` |
| Contratos da modularização | `jangada-core/docs/modularizacao-3.0/03-contratos.md` |
