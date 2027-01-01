# Linha de base visual do Crepúsculo

Data da coleta: 28/11/2026. Esta linha de base descreve o Shell no registro indicado, sem aplicar tema, alterar código ou corrigir divergências.

## Fatos

### Origem e ambiente

- Cabeça inicial: `3e43a843b324490e1964ac2c9770aa1dad9d0c45`, igual à `main` local. A árvore estava limpa antes da tarefa.
- Não há referência `origin/main` neste clone. A igualdade com a origem remota é a conferência informada pelo coordenador, não uma referência local verificável.
- Estrutura consultada com `jangada-mapa`: 259 arquivos rastreados.
- Python 3.14.10, `matugen`, `shellcheck`, `luac`, `lua`, `jq` e `hyprland` estavam disponíveis no `PATH`. A primeira tentativa no isolamento registrou `bwrap`, `shellcheck`, `jq` e `zsh` disponíveis, mas `sem-rede` indisponível; a medição principal fora do isolamento registrou todas essas capacidades disponíveis (`.jangada/s0-fora-medicao.log:2-7`).
- Não foram executados `jangada-tema` ou `matugen` para gerar arquivos. Nenhuma configuração ativa foi usada como destino.

### Arquitetura conferida

O `config.toml` usa `prefer = "saturation"`, `fallback_color = "#4f8fba"` e define nove saídas sob `~/.config/jangada` (`temas/matugen/config.toml:5-44`). As entradas apontam para `./modelos/`. O documento normativo v2 informa que `default/matugen` é link para `temas/matugen` e que `jangada-tema --cor` ainda deriva os papéis do Matugen, sem reproduzir uma paleta exata.

### Modelos e comparação com a seção 4.2

| Modelo e saída | Papéis concretamente usados | Referências | Comparação com 4.2 |
|---|---|---|---|
| `hypr.lua` → `hypr/cores.lua` | `primary` para `borda_ativa`, `outline_variant` para `borda_inativa`, `tertiary` para `borda_agente`, `shadow` para `sombra` | `temas/matugen/modelos/hypr.lua:3-6` | Coincide com os quatro papéis listados. |
| `waybar.css` → `waybar/cores.css` | `surface` (`superficie`), `on_surface` (`texto`), `on_surface_variant` (`texto_suave`), `primary` (`primaria`), `on_primary` (`texto_primario`), `tertiary` (`atencao`) | `temas/matugen/modelos/waybar.css:2-7` | Os seis papéis coincidem; o nome concreto `tertiary` aparece como `atencao`. |
| `mako` → `mako/config` | `surface_container`, `on_surface`, `primary`, `error`, `tertiary` | `temas/matugen/modelos/mako:3-5,15,19` | Coincide. `tertiary` colore a borda do aplicativo `jangada-agente`. |
| `fuzzel.ini` → `fuzzel/fuzzel.ini` | `surface_container`, `on_surface`, `primary`, `primary_container`, `on_primary_container` | `temas/matugen/modelos/fuzzel.ini:12-18` | Coincide. |
| `hyprlock.conf` → `hyprlock/hyprlock.conf` | `surface`, `surface_container`, `on_surface`, `primary`, `error` | `temas/matugen/modelos/hyprlock.conf:10,21-24,32` | Coincide. `on_surface` também colore o relógio. |
| `ghostty` → `ghostty/cores` | `background` recebe `surface`; `foreground` recebe `on_surface`; `cursor-color` recebe `primary`; `cursor-text` recebe `on_primary`; `selection-background` recebe `primary_container`; `selection-foreground` recebe `on_primary_container`. As 16 entradas `palette = 0` a `palette = 15` são valores hexadecimais fixos. | `temas/matugen/modelos/ghostty:8-32` | A seção 4.2 descreve fundo, texto, cursor e seleção sem nomear os seis papéis Matugen. Não lista as 16 entradas fixas; o comentário do modelo explica que ANSI permanece fixa. A tabela normativa é menos específica para Ghostty. |
| `alacritty.toml` → `alacritty/cores.toml` | `surface`, `on_surface`, `primary`, `on_primary`, `primary_container`, `on_primary_container`; mais 16 cores ANSI fixas | `temas/matugen/modelos/alacritty.toml:8-18,20-38` | Os seis papéis coincidem. A seção 4.2 não menciona as cores ANSI fixas deste terminal. |
| `sddm.conf` → `sddm/theme.conf.user` | `surface`, `surface_container`, `on_surface`, `primary` (destaque e borda), `primary_container`, `on_primary_container`, `error` | `temas/matugen/modelos/sddm.conf:7-14` | Coincide; `primary` é consumida em duas propriedades. |
| `fichas.json` → `fichas.json` | Nos modos `dark` e `light`: `surface`, `surface_container`, `on_surface`, `on_surface_variant`, `primary`, `on_primary`, `tertiary` | `temas/matugen/modelos/fichas.json:2-19` | Coincide nos dois modos e corresponde às sete fichas da identidade visual. |

Nenhum modelo deixa de usar papel que a seção 4.2 lista para ele. As diferenças descritivas são a falta de nomes concretos dos papéis em Ghostty e a ausência das paletas ANSI fixas de Ghostty e Alacritty na seção 4.2. A seção 4.2 não afirma que essas paletas sejam derivadas do Matugen.

As fichas Qt são `superficie`, `superficie_elevada`, `texto`, `texto_suave`, `primaria`, `texto_primario` e `atencao`, nos modos escuro e claro (`docs/identidade-visual.md:28-38`). A validação exige contraste mínimo de 4,5:1 para os pares descritos, usa reserva integral por modo e mantém cores e símbolos de estado fixos (`default/visual/fichas.py:11-17,29-44`; `default/visual/padrao.json:1-20`).

### Verificações executadas e limites dos registros

Medição principal reproduzível: `JANGADA_PATH="$PWD" bash testes/verificar.sh </dev/null`, executada pelo coordenador fora do isolamento no HEAD `6bdaa091388a234180d87d3056fee3f88da5cbc6`. O retorno `0` foi confirmado pelo processo e por `.jangada/s0-fora-medicao.rc`. O log íntegro `.jangada/s0-fora-medicao.log` tem 1026 linhas. Naquela cabeça, apenas `progresso.md` estava alterado sem commit; nenhum executável diferia da base `3e43a84`.

| Etapa | Resultado | Linhas do log externo |
|---|---|---|
| Capacidades | `bwrap`, `sem-rede`, `shellcheck`, `jq` e `zsh` disponíveis | 2-7 |
| Sintaxe Bash | Sem erros registrados | 9 |
| ShellCheck | Sem erros registrados | 11 |
| Sintaxe Lua | Sem erros registrados | 13 |
| Lua com API imitada | Simulações concluídas, incluindo modo Noctalia | 15-17 |
| Vidro fosco | Verificações de eventos, migração, contraste e geração concluídas | 19-25 |
| JSONC e TOML | Sem erros registrados | 27 |
| Fichas e paleta | Seis testes, `OK` | 29-34 |
| Metadados SDDM | Sem erros registrados | 36 |
| Interface, barra e terminal | Hyprland aninhado carregou sem erros; barra e comandos Core passaram; interface e verificações Ghostty/Alacritty terminaram sem erro | 38-167 |
| Interface Qt | 242 testes, `OK` | 168-432 |
| Utilitários | Rede, Bluetooth, snapshot, calendário, importar e mapear terminaram sem erro | 433-549 |
| Diagnóstico, reversão, regras e fronteira Core | Diagnóstico, Vigia, conversa, janela, reversão, regra 1, contratos, Core, Samburá, Catamarã e teclado Waybar terminaram sem erro | 550-982 |
| Atualização e instalação | Atualização, assinaturas e instalação terminaram sem erro; 14 testes, `OK` | 983-1026 |
| Totalização | `todos os testes do Shell passaram` | 1026 |

Não houve caso de teste pulado na medição externa. O log contém uma mensagem de migração ignorada para um caminho Alacritty inexistente, dentro dos testes do terminal (linha 156); não é indicação de suíte ou teste pulado. O ensaio de Hyprland aninhado passou (linhas 38-41).

Também foram solicitados `python3 testes/fichas.py </dev/null`, que registrou seis testes e código `0` em `.jangada/s0-fichas.log` e `.jangada/s0-fichas.rc`. A tarefa não executou `jangada-tema` nem Matugen para gerar arquivos em caminhos reais.

### Tentativas locais preservadas como histórico limitado

Na primeira tentativa local, `.jangada/s0-verificar-primeira-tentativa.log` termina na linha 980. Os resultados visíveis antes do corte foram:

| Etapa do script | Resultado observado | Referência no log |
|---|---|---|
| Capacidades | `bwrap`, `shellcheck`, `jq` e `zsh` presentes; capacidade `sem-rede` ausente | linhas 2-7 |
| Sintaxe Bash | Sem apontamento de erro | linha 9 |
| ShellCheck | Sem apontamento de erro | linha 11 |
| Sintaxe Lua | Sem apontamento de erro | linha 13 |
| Lua com API imitada | Duas simulações informaram sucesso; a terceira não deixou erro registrado | linhas 15-17 |
| Vidro fosco | Saídas de sucesso para eventos, migração, cópias, contraste e geração simulada | linhas 19-25 |
| JSONC e TOML | Sem apontamento de erro | linha 27 |
| Fichas e paleta | Seis testes, `OK` | linhas 29-34 |
| Metadados SDDM | Sem apontamento de erro antes da etapa seguinte | linha 36 |
| Interface, barra, atalhos e terminal | `aninhado.sh` pulado por falta de Wayland/Hyprland; `barra.sh`, `interface.sh` e `terminal.sh` terminaram; `barra-comandos-core.sh` reportou sete falhas de gravação recusada | linhas 38-203 |
| Interface Qt | 242 testes, quatro falhas ligadas no registro a prazo e abertura de soquetes; `tarefas.sh` terminou | linhas 205-506 |
| Utilitários | Rede, Bluetooth, snapshot, calendário, importar e mapear terminaram sem falha registrada | linhas 507-622 |
| Diagnóstico e Vigia | Diagnóstico, Vigia, conversa e janela terminaram sem falha registrada | linhas 624-949 |
| Reversão e etapas seguintes | `reverter.sh` aparece parcialmente; o log termina no meio da etapa | linhas 950-980 |
| Regras, fronteira com Core e atualização | Sem resultado na primeira tentativa preservada | `testes/verificar.sh:118-129` |

- O retorno da primeira tentativa não está disponível. Houve tentativas locais sobrepostas; foram observados NUL e arquivo de retorno enquanto havia escrita. Outro log local termina com código `1` e registra falhas em `barra-comandos-core.sh`, `tarefas.py` e `update-codigo.py`, mas esses dados não são tratados como medição limpa nem como diagnóstico do código.
- A primeira tentativa contém observações de falhas em `barra-comandos-core.sh` ligadas a escritas recusadas e quatro falhas em 242 testes Qt com erros de prazo e soquetes. O log não íntegro e o ensaio externo posterior com código `0` impedem tomar essas observações como falhas reproduzidas.
- O agy recebeu somente `.jangada/s0-verificar-primeira-tentativa.log` e `testes/verificar.sh`. Seu resumo foi conferido contra as fontes e ajudou a separar etapas, falhas, pulos e ausências da tentativa incompleta. A limitação dessa fonte foi preservada; o apoio não substitui a medição externa íntegra.
- A medição externa anterior na base limpa também terminou com `todos os testes do Shell passaram`, mas seu retorno se perdeu no reinício do servidor. Ela permanece como histórico e é substituída, como referência principal, pela execução documentada acima com código `0`.

## Hipóteses

- As falhas locais de soquete podem decorrer das restrições de isolamento do processo de teste; isso é compatível com as mensagens registradas, mas não foi demonstrado como causa única.
- As falhas em `barra-comandos-core.sh` parecem associadas à execução sob sistema de arquivos somente leitura, pois o log mostra tentativas em `/cfg`, `/entrada.jsonc` e `/saida`; o resultado externo da base não prova sozinho a causa.

## Decisões registradas para etapas futuras

- O mestre HTML de 28/11/2026 está indisponível e não será arquivado. Em S2 serão arquivados somente especificação, roteiro e atlas em `docs/crepusculo/`, sem criar `docs/historico/crepusculo/`. As citações normativas ao mestre serão preservadas na S2 com nota curta de que o mestre ficou fora do arquivamento e de que os estudos históricos restantes estão no atlas, identificados como históricos.
- S7 mantém o rótulo "no projeto" até o dono informar o contrato da C5 como integrado.
- O ramo `agente/mockup-coordenadores` permanece preservado, sem integração ou remoção.
- A conferência visual da paleta em tela real pertence à futura aplicação da paleta, não foi executada nesta linha de base documental.

## Pendências

- O coordenador conferirá a cabeça do ramo `agente/crepusculo-s0`. A validação independente aguarda o aval do coordenador.
