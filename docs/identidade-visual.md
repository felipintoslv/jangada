# Identidade visual

A [especificação do Crepúsculo](historico/crepusculo/especificacao.md) continua
normativa para o tema, embora esteja no histórico; o
[atlas](historico/crepusculo/atlas.html) é referência visual.

Guia da aparência das janelas Qt do jangada, a partir da prévia Cordel da v2
(`docs/historico/coordenacao-central/mockup-central/v2/`). Os componentes estão
em `menus/tarefas/aparencia.py` e não dependem da Central: outra janela importa
o módulo, aplica `folha_de_estilo(cores, modo)` e monta as peças.

Cada regra diz se o valor vem das fichas ou se é fixo. Fichas são as cores do
tema atual, lidas de `~/.config/jangada/fichas.json` e conferidas por
`default/visual/fichas.py`. Quando um par não alcança contraste 4,5:1, o modo
inteiro volta para a reserva de `default/visual/padrao.json`.

## Aviso de paleta de reserva

A Central e o Vigia abrem mesmo com `fichas.json` ausente ou corrompido, usando
a reserva. Quando isso acontece, uma faixa logo abaixo do cabeçalho diz, com o
símbolo ⚠ e texto, que a paleta de reserva está em uso no modo ativo e por quê.
A informação nasce em `fichas.py`:
`carregar_com_diagnostico()` devolve as cores de `carregar()` e, por modo,
`None` (fichas aceitas) ou `{'causa', 'texto'}`; `diagnosticar_modos(dados)`
dá o mesmo diagnóstico sobre dados já lidos.

| Causa | Quando | Exemplo de texto |
| --- | --- | --- |
| `ausente` | O arquivo não existe. | o arquivo fichas.json não existe |
| `leitura` | O arquivo não pôde ser lido ou não é JSON. | o arquivo fichas.json não contém JSON válido |
| `formato` | O conteúdo não é um objeto, falta o modo ou há campo fora de `#RRGGBB`. | campos ausentes ou fora do formato #RRGGBB: primaria |
| `contraste` | Um par fica abaixo de 4,5:1. | contraste insuficiente entre texto_suave (#1c2024) e superficie (#101417): 1,12:1, mínimo 4,5:1 |

- O aviso vale só para o modo afetado, acompanha a troca de Escuro e Claro e
  some quando as fichas do modo são aceitas.
- Com mais de um par reprovado, o texto cita o primeiro e a quantidade dos
  outros. Os pares são os de `diagnosticar()`.
- Uma paleta válida igual à reserva não gera aviso: o aviso descreve o estado
  do arquivo lido agora, não uma falha anterior. Nada é gravado para lembrar
  a causa, e `jangada-tema` que já trocou uma paleta inválida por uma válida
  não deixa histórico.
- O texto da faixa usa `texto` sobre `superficie_elevada` (par já validado) e a
  borda esquerda de 4 px em `atencao`. A cor só reforça o símbolo e o texto.
- `carregar()`, `validar()`, `diagnosticar()` e `fichas.py --json` não mudaram.

## Logo

Os três arquivos de `default/logo/` são a logo oficial e não mudam.

| Arquivo | Uso |
| --- | --- |
| `jangada-symbolic.svg` | Cabeçalho das janelas, com 40 x 40 px e recolorido com a primária. |
| `jangada.png` | Onde só cabe imagem fixa, como documentação. A cor é a do arquivo. |
| `jangada.txt` | Terminal, pelo `jangada-logo`. |

No cabeçalho das janelas, se o SVG não carrega, a logo some e o título continua.

O README exibe a logo com 96 px de altura. As duas versões em `docs/imagens/`
usam o desenho de `jangada-symbolic.svg` e a primária da paleta turquesa:
`#84ffe1` para o tema escuro e `#006b59` para o tema claro.

## Fichas

| Ficha | Papel |
| --- | --- |
| `superficie` | Fundo da janela, das listas e dos campos. |
| `superficie_elevada` | Cartão cheio, título de grupo da lista, cabeçalho de colunas e botão secundário. |
| `texto` | Texto comum. |
| `texto_suave` | Rótulo de apoio, motivo de botão indisponível, aba não escolhida. |
| `primaria` | Botão principal, aba escolhida, linha selecionada, foco e logo. |
| `texto_primario` | Texto sobre a primária. |
| `atencao` | Aviso e falha de consulta. |

Os dois modos, escuro e claro, têm as mesmas sete fichas. Cores derivadas
saem de misturas das fichas e também precisam passar no contraste:

- linha divisória: `texto` a 22% sobre `superficie`;
- contorno de controle: a mistura mais leve de `texto_suave` sobre
  `superficie` com 3:1;
- fundo da linha selecionada: a mistura mais próxima de `superficie_elevada`
  com contraste de pelo menos 4,5:1 para a primária e as cores de estado.

## Estados

As cores de estado são fixas em `ESTADOS` de `fichas.py`, uma tabela por modo,
e não seguem o tema. A cor nunca aparece sozinha: o símbolo e o rótulo vêm
juntos.

| Estado | Símbolo | Na Central |
| --- | --- | --- |
| Planejada | ○ | texto suave |
| Pronta | ● | texto |
| Executando | ↻ | Em execução |
| Em revisão | ⌕ | Pronto para conferir |
| Concluída | ✓ | |
| Bloqueada | Ⅱ | Precisa da sua resposta |
| Falhou | × | Interrompida |
| Cancelada | − | texto suave |

## Função das cores na barra, nas bordas e nas notificações

Fora das janelas Qt, cada cor tem uma função. As três cores de estado são
fixas em todos os temas; as outras seguem o tema.

| Cor | Origem | Função |
| --- | --- | --- |
| Primária | tema | Área de trabalho ativa, passagem do mouse nas áreas, borda da janela ativa e das notificações comuns. |
| `atividade` `#B9A8FF` | fixa | Agente trabalhando, borda das janelas de agente e aviso de agente. |
| `atencao` | tema (`tertiary`) | Agente aguardando resposta, área urgente, avisos de bateria e disco, microfone mudo, privacidade, atualização pendente e inibidor. |
| `falha` `#FF7168` | fixa | Agente com erro ou interrompido, temperatura, bateria e disco críticos e serviço com falha. |
| `sucesso` `#96D6A8` | fixa | Agente que concluiu e espera conferência. |

- As três fixas são definidas em `waybar/base.css`, lido da pasta do Shell, e
  valem também com um `cores.css` gerado antes delas.
- A lavanda está escrita também nos modelos `hypr.lua` e `mako` e na reserva de
  `hyprland/regras.lua`. Um `cores.lua` ou `mako/config` já gerado continua
  válido, com a cor antiga, até o próximo `jangada-tema`.
- No mako, a última seção que casa vence: o aviso de agente é lavanda e, com
  urgência `critical` (agente aguarda), usa a terciária.
- A cor não é o único sinal: a pílula de agentes escreve quantas tarefas há em
  cada estado, e bateria e disco críticos ficam em negrito.
- Num tema gerado de imagem violeta, a lavanda pode ficar perto da primária.
- A barra e as notificações são sempre geradas no modo escuro. O
  `testes/barra-cores.py` confere 4,5:1 nas paletas `turquesa` e `crepusculo`,
  com a barra opaca e com o vidro a 0,88 sobre branco e preto.

## Papel de parede Vento

Acompanha a paleta `turquesa` e fica em `temas/papeis-de-parede/turquesa/`. Não
é aplicado sozinho; veja [como usar](interface.md#tema-turquesa-e-papel-vento).

| Imagem | Arquivo | Dimensões | SHA-256 |
| --- | --- | --- | --- |
| Vento | [vento.jpg](../temas/papeis-de-parede/turquesa/vento.jpg) | 3840 x 2160 | `9fe1994a6fa139a554cfec40c14bf083045b7d21fd755cf7d7d178e1dd98fe2a` |
| Vento 21:9 | [vento-21x9.jpg](../temas/papeis-de-parede/turquesa/vento-21x9.jpg) | 5120 x 2160 | `e239cb46f7935eee0355977bc72674ebf8345b0ac27102596f290fed346e1047` |

## Tipografia e medidas

Fixos, iguais nos dois modos:

- texto em Inter 14 px; o menor tamanho é 13 px;
- dados e saída de terminal em 13 px, com JetBrains Mono, JetBrainsMono Nerd
  Font ou a fonte monoespaçada do sistema, nessa ordem;
- título da janela 24 px, peso 600; subtítulo 18 px, peso 600;
- número do componente `FaixaResumo` 20 px, peso 500;
- espaços em múltiplos de 4 px (4, 8, 12, 16, 20, 24);
- raio de 8 px em botões, campos, cartões e faixas.

## Botões

| Tipo | Aparência |
| --- | --- |
| Principal | Fundo na primária, texto em `texto_primario`, peso 600. |
| Secundário | Fundo elevado com contorno de 1 px. É o padrão. |
| Indisponível | Botão desligado: contorno tracejado, fundo da superfície, texto suave e o motivo escrito ao lado. |
| Perigo | Fundo da superfície, texto e borda na cor de falha. |

Indisponível vale para qualquer tipo: desligado, o botão perde a cor do tipo.
O motivo também vai para a descrição acessível do botão. Use
`definir_tipo(botao, tipo)` e `BotaoComMotivo(botao)`.

Seletores têm seta plana na cor de texto suave.

## Cabeçalho

Logo à esquerda, "Jangada" pequeno em texto suave e, abaixo, o título grande.
Os comandos da janela ficam à direita. Abaixo de 1080 px de largura o nome
pequeno sai, as margens caem de 24 para 16 px e os comandos descem para a
linha seguinte. Componente: `Cabecalho`.

## Faixa de resumo

Nenhuma janela usa este componente hoje: a Central mostra as contagens no título
de cada grupo da lista e na aba Tarefas. Ele continua disponível para outras janelas.

Uma caixa elevada com os contadores lado a lado, separados por linhas. Cada
contador mostra número, símbolo na cor do estado e nome. Na janela alta, a
faixa ocupa cerca de 50 px. Clicar filtra; o
contador marcado ganha fundo na primária e todo o texto em `texto_primario`.
Componente: `FaixaResumo`.

## Foco

Botões, campos e listas com foco ganham borda de 2 px na primária. Contadores
e abas usam borda tracejada na primária. Sobre a primária, como no botão
principal e no contador marcado, a borda tracejada fica em `texto_primario`.
O foco nunca depende só de cor de fundo.

## Listas, abas e cartões

- Aba escolhida: texto na primária com sublinhado de 2 px.
- Linha selecionada: fundo de seleção, texto na primária e barra de 3 px à
  esquerda. Na lista de sessões, a coluna Estado conserva a cor do estado.
- Cartão: borda de linha divisória ou, cheio, fundo elevado sem borda.

## Terminal

O terminal pessoal e o de agente usam a mesma base: JetBrainsMono Nerd Font
12, margem de 14 x 14 e as cores do tema no fundo, texto, cursor e seleção.
As cores ANSI são fixas e têm significado (1 é erro, 2 é sucesso). O fundo
berinjela `#300A24` é opcional, por `JANGADA_TERMINAL_FUNDO`, e a logo no
terminal aberto pelo SUPER + Enter, por `JANGADA_TERMINAL_SAUDACAO=1`. Detalhes
em [interface](interface.md#terminal).

## O que não muda

Tela de login e terminal seguem as cores do matugen e têm regras próprias. Na
barra, nas bordas e nas notificações, este guia define só a função das cores;
o resto vale para as janelas Qt.
