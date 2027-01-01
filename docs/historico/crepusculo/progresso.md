# Progresso do Crepúsculo

| Data | Tarefa | Situação | Registro integrado | Observação |
|---|---|---|---|---|
| 28/11/2026 | S0, linha de base visual | integrada | `1a589c0` | Integração e encerramento informados pelo coordenador; base inicial `3e43a843b324490e1964ac2c9770aa1dad9d0c45`. |
| 29/11/2026 | S2, arquivamento do pacote | integrada | `9bde152` | Integração informada pelo coordenador; base limpa conferida antes da S1. |
| 29/11/2026 | S1, entrada de paleta pronta no Matugen | integrada | `77b2527` | Integração informada pelo coordenador na abertura da S3; base limpa conferida. |
| 29/11/2026 | S3, paleta e testes de contraste | integrada | `8039ae5` | Integração informada pelo coordenador na abertura da S4; base inicial limpa conferida. |
| 29/11/2026 | S4, aplicação da paleta | integrada | `5f47e45` | Integração e encerramento informados pelo coordenador na abertura da S5; base limpa conferida. |
| 29/11/2026 | S5, aviso de paleta de reserva | integrada | `bf35446` | Integração informada pelo coordenador na abertura da S7; base `bf35446f60fff6dbb0e9d47ae0fca651b99167f4` limpa conferida. |
| 29/11/2026 | S7, contagem por projeto e validação na Central | em revisão | Não | Implementação e ensaios isolados; `jangada-validar` depende do aval do coordenador. |

## Decisões do dono em 28/11/2026

- O mestre HTML está indisponível e não será arquivado.
- S2 arquivará somente a especificação, o roteiro e o atlas em `docs/crepusculo/`. Não será criado `docs/historico/crepusculo/`.
- Em S2, as citações normativas ao mestre serão preservadas com nota curta de que o mestre ficou fora do arquivamento e de que os estudos históricos restantes estão no atlas, marcados como históricos.
- S7 usará o rótulo "no projeto" até o dono informar que o contrato da C5 foi integrado.
- O ramo `agente/mockup-coordenadores` será preservado, sem integração ou remoção.

## Registro da S0

- A linha de base visual e a tabela dos nove modelos estão em `docs/crepusculo/linha-de-base.md`.
- Referência reprodutível principal: `JANGADA_PATH="$PWD" bash testes/verificar.sh </dev/null`, fora do isolamento, no HEAD `6bdaa091388a234180d87d3056fee3f88da5cbc6`. O processo e `.jangada/s0-fora-medicao.rc` confirmam código `0`; o log íntegro `.jangada/s0-fora-medicao.log` tem 1026 linhas e termina com `todos os testes do Shell passaram`. A tabela por etapa e os números de linha estão em `linha-de-base.md`. As capacidades `bwrap`, `sem-rede`, `shellcheck`, `jq` e `zsh` estavam disponíveis. Os 242 testes Qt passaram.
- Essa medição foi feita com `progresso.md` como única alteração sem commit; nenhum executável diferia da base `3e43a84`. Ela é a referência atual. A medição externa anterior passou, mas perdeu o retorno no reinício do servidor e fica apenas como histórico limitado.
- As tentativas locais no isolamento tiveram sinais de sobreposição, NUL observado e retorno gravado durante escrita. Os logs permanecem em `.jangada/`, excluídos pelo `info/exclude` local; não são tratados como execução limpa.
- O apoio agy recebeu apenas o primeiro log local e `testes/verificar.sh`. A contribuição foi conferida contra essas fontes e ajudou a separar etapas, falhas, pulos e ausências. A integridade incerta do log foi preservada como limitação do apoio.
- A S0 foi integrada e encerrada em `1a589c070e9e5feb7ea1ea25be000a0ebdbc9cd6`, conforme informação do coordenador recebida na S2.

## Registro da S2

- Arquivados somente especificação, roteiro e atlas, conforme o [índice](README.md).
- O atlas permanece idêntico ao original. Os dois Markdown receberam apenas a nota de arquivamento autorizada.
- A S2 foi integrada, conforme informação do coordenador recebida na S1. A base limpa foi conferida em `9bde1520cbca55208eec23de7d23461db31285fe`.
- O arquivamento não autoriza implementar as demais tarefas do roteiro.

## Decisão do dono em 29/11/2026

- S1 autorizada com a resposta "Autorizado" à proposta de investigação. A escolha final do gerador permanece com o dono.
- S3 autorizada com a resposta "autorizado para integrar s1 e iniciar s3", informada pelo coordenador na abertura da tarefa.
- O dono respondeu "POde segueit" à recomendação explícita do caminho 1 após pedir S3 e S4. O coordenador registrou a escolha e autorizou abrir S4.

## Registro da S1

- O [relatório](investigacao-matugen.md) registra fontes oficiais, comandos, entradas, retornos e reprodução independente dos registros locais.
- `/usr/bin/matugen` 4.2.0 preservou as 24 cores com `json` e objetos `color`. Os nove modelos atuais passaram nos modos escuro e claro, sem marcadores residuais; `fichas.validar()` aceitou ambos sem reserva.
- O formato da seção 8.1 exige transposição para `colors.PAPEL.MODO.color` e definição explícita de `default`. No controle por cor, só a sonda RGB foi comparada e divergiu em 22 dos 24 valores. O hyprlock gerado tinha `path = Null`. Recomenda-se o caminho 1 da seção 8, pendente de decisão do dono.
- O apoio pesquisador Flash foi recebido e conferido. Sua pista de importação foi aproveitada; citações não localizadas, ano 2024 e sentido inverso da migração da wiki foram descartados.
- Uma única suíte isolada terminou com código `1`: sete falhas de barra ligadas a escrita recusada, quatro falhas Qt de soquete/prazo e cinco falhas de atualização com NETLINK recusado. Log íntegro de 1150 linhas e retorno estão em `.jangada/s1/suite-01/`; não houve repetição ou sobreposição.
- A S0 externa principal tinha código `0`, 1026 linhas e 242 testes Qt aprovados. O coordenador informou código `0` na suíte externa da cabeça anterior `8139703`. Naquele registro, a conferência da cabeça corrigida ainda estava pendente.
- O diff fica restrito aos dois documentos. Nenhum gerador, modelo, paleta, teste versionado ou ferramenta instalada foi alterado.
- A r1 retornou `REVISAR`. O relatório registra a autorização pontual e o aceite das cópias redirecionadas, além do limite do controle por cor. A S1 foi integrada em `77b2527ffb175910003fe8cc77e473f670e150f4`, conforme informação do coordenador na abertura da S3.

## Registro da S3

- Base limpa conferida em `77b2527ffb175910003fe8cc77e473f670e150f4`, com a S1 integrada conforme informação do coordenador.
- `default/paletas/crepusculo.json` reproduz o contrato e as 24 cores da seção 8.1, com doze papéis por modo. A igualdade com o JSON da especificação foi conferida.
- Os testes mapeiam os sete papéis para as fichas e comparam entrada e saída com os valores aprovados de cada modo. Esses valores diferem da reserva. A original tem sete cores válidas, mas os três pares da seção 5.1 ficam abaixo de 4,5:1; o teste exige rejeição e reserva.
- O novo teste de preservação falhou sem o JSON, conforme `.jangada/s3-sem-paleta.log` e `.jangada/s3-sem-paleta.rc` (código `1`). Com o arquivo, `python3 testes/fichas.py </dev/null` passou nos oito testes, sem pulos, com código `0`; log e retorno em `.jangada/s3-fichas.log` e `.jangada/s3-fichas.rc`. A S0 tinha seis testes e código `0`.
- Uma única execução de `JANGADA_PATH="$PWD" bash testes/verificar.sh </dev/null` terminou com código `1`, três etapas reprovadas e 1150 linhas. Log e retorno distintos em `.jangada/s3-verificar.log` e `.jangada/s3-verificar.rc`; sem repetição ou sobreposição. Os oito testes de fichas passaram também nessa execução.
- Falhas registradas: sete em `barra-comandos-core.sh`, após recusa de escrita; quatro dos 242 testes Qt, com soquete indisponível ou prazo vencido; cinco em `update-codigo.py`, com `NETLINK_ROUTE` recusado. O Hyprland aninhado foi pulado por falta de sessão Wayland, e a capacidade `sem-rede` estava indisponível.
- A S0 externa principal passou com código `0`, 1026 linhas e 242 testes Qt aprovados. A S3 reproduz as contagens e mensagens de falha documentadas na S1 isolada. As restrições locais impedem afirmar aprovação da suíte completa; a execução externa da S3 permanece pendente.
- Nenhum consumidor executável do produto, gerador, modelo ou validador foi alterado. Os métodos anteriores de teste foram comparados pela árvore sintática e permanecem iguais, incluindo as três imagens sintéticas e a chamada do Matugen. Nenhuma configuração ativa foi escrita.
- Após os testes, o apoio verificador recebeu somente `testes/fichas.py` e `default/paletas/crepusculo.json`, com destino agy e modelo `gemini-3.8-flash-high`. A delegação terminou com código `4`: "o agy negou ações necessárias: Bash". Não gerou `.jangada/s3-apoio.md`; não houve contribuição para conferir ou aproveitar. O apoio não foi concluído, sem nova tentativa ou troca de destino ou modelo.
- A S3 foi integrada em `8039ae5a467cd6614bf4c7c52106c71948c2ffd8`, conforme informação do coordenador na abertura da S4.

## Registro da S4

- Na preparação, o auditor Flash terminou com código `4`, por prazo esgotado, sem contribuição utilizável. O coordenador informou a conferência manual do escopo e das regras.
- Base inicial limpa `8039ae5a467cd6614bf4c7c52106c71948c2ffd8`, contendo S1 e S3. Aplicado o caminho 1 escolhido pelo dono: Matugen com contexto JSON adaptado, sem alterar paleta ou modelos.
- `jangada-tema paleta crepusculo` prepara nove saídas em pasta exclusiva de `$JANGADA_ESTADO/tema`. A configuração derivada inclui somente entradas, destinos temporários, `version_check = false` e `caching = false`.
- Nome, contrato, papéis, saídas, marcadores e contraste são conferidos antes de publicar. `diagnosticar()` expõe os pares do mesmo validador, preservando a API e a reserva do caminho anterior. A paleta recusa a reserva e informa par, valores e contraste.
- Destinos e ancestrais com links ou tipos incompatíveis são recusados. As nove cópias antecedem a primeira substituição, com erros respeitados. A publicação é atômica por arquivo; falha posterior pode deixar aplicação parcial, recuperável pelas cópias.
- Papel gravado, imagens por tela e fundo em uso são preservados. Sem imagem utilizável, o contexto usa PNG temporário e retira essa referência da saída do bloqueio. Nenhum `path = Null` é publicado.
- A recarga reaproveita Waybar, mako e Hyprland. Não há gancho do Core nem aplicação do SDDM; o comando avisa que o dono precisa executar `jangada-sddm aplicar`.
- Os ensaios provam confinamento dos destinos e substituição das funções e comandos de interface antes da aplicação. Usam configuração, estado, imagem e processos de recarga sintéticos; o Matugen real gera as nove saídas. Nenhum processo real de interface recebe sinal nesses ensaios.
- Cópias dos arquivos de trabalho e logs com retornos exclusivos ficam em `.jangada/s4/`, ignorada localmente. Nenhuma instalação ativa foi executada.
- Os nove ensaios de `testes/tema-paleta.sh` passaram com Matugen real (código `0`, `.jangada/s4/paleta-07.log` e `.rc`), incluindo retorno por imagem após paleta, igualdade das nove saídas com os modelos, cópias, contraste inválido, marcador residual, saída ausente, links, erro de cópia e simulação sem escrita. A comparação com `8039ae5` executa o comando e o validador da base, com as mesmas ferramentas simuladas, e compara arquivos, cópias, mensagens, argumentos e recargas.
- O teste novo também foi executado com a entrada antiga de `jangada-tema`: retornou `1`, com dez falhas esperadas. Registros em `.jangada/s4/paleta-base-01.log` e `.rc`. A entrada antiga não implementa a paleta e não passa nas novas garantias.
- `python3 testes/fichas.py </dev/null` passou nos nove testes, sem pulos, com código `0`; log e retorno em `.jangada/s4/fichas-01.log` e `.rc`. Os limites de contraste e as cores permanecem iguais.
- A suíte completa terminou com código `1`, em `.jangada/s4/suite-01.log` e `.rc`. Os oito ensaios de paleta então existentes e os nove de fichas passaram dentro dela. Depois foi acrescentado e aprovado o ensaio de retorno à imagem após paleta.
- As três etapas reprovadas reproduzem S1 e S3: sete falhas na barra após escrita recusada em `$HOME/.cache`; quatro dos 242 testes Qt por soquete ou prazo; cinco testes de atualização com `NETLINK_ROUTE` recusado. S0 externa principal passou; S0 local já registrava restrições semelhantes. Não foi repetida a suíte com essas restrições. Não há aprovação da suíte completa nesta sessão.
- Apoio verificador Flash concluído com código `0`, limitado a `testes/tema-paleta.sh` e `default/visual/gerar_paleta.py`, com pedido limitado à leitura, sem comandos. Relatório em `.jangada/s4-apoio.md`, log e retorno em `.jangada/s4/apoio-01.log` e `.rc`. As referências foram conferidas no código: aproveitada a confirmação da entrada pública, das recusas com destinos intactos, da simulação e da comparação por imagem. O ensaio adicional de retorno e a preservação de cópias no mesmo segundo foram conferidos localmente depois do apoio.
- S4 aguarda aval do coordenador antes de `jangada-validar`, conforme o pedido. Sem assinatura, publicação, instalação, aplicação na sessão ativa, integração ou envio.

### Correção anterior ao aval da S4

- O coordenador apontou a segunda escolha de nome por `date`, a publicação que aceitava diretório e a perda dos bits de permissão. Os testes novos reproduziram as três falhas em `58d0f07`, com código `1` em `.jangada/s4-correcao/antes-01.log` e `.rc`.
- O ramo da paleta agora define sua `copia_seguranca`, sem alterar `install/lib.sh` ou as entradas legadas. Escolhe o nome convencional uma vez, recusa links e objetos incompatíveis e prepara cada cópia em temporário exclusivo no mesmo diretório. `ln -T` publica a cópia completa sem substituir outro registro. Colisão com cópia regular mantém seu conteúdo e inode intactos e usa nome exclusivo para a nova.
- A publicação final usa `mv -T`, recusando um destino que virou diretório. Antes, o temporário impunha modo `0600`; agora `chmod --reference` preserva os bits de permissão existentes antes da renomeação. As cópias também preservam esses bits.
- Quinze testes de paleta passaram, incluindo relógio que muda a cada chamada, cópia regular ligada a outra sentinela, colisão surgida na publicação da cópia, links existentes ou ausentes, diretórios, preservação de cópias repetidas, permissões e comparação real com a base por imagem. Log e retorno `0` em `.jangada/s4-correcao/paleta-03.log` e `.rc`.
- Os nove testes de fichas e o shellcheck passaram após a correção, com código `0` em `.jangada/s4-correcao/fichas-02.log` e `.rc`, e `shellcheck-02.log` e `.rc`. A suíte completa não foi repetida, conforme orientação do coordenador. `jangada-validar` continua aguardando aval.

### Correção do parecer r1 da S4

- Com aval do coordenador, `jangada-validar` sem opções revisou `ab7ad92f7563e81228e3d0a7d2dd409937b0b483`. Claude Opus retornou `STATUS: REVISAR`, código `3`, com um item: a paleta ignorava as preferências de vidro. Log e retorno em `.jangada/s4-validacao-01.log` e `.rc`.
- Item 1 corrigido: o Shell passa as preferências já carregadas ao gerador. Na interface `componentes`, os fundos de Mako e Fuzzel recebem o alfa ainda na preparação, antes da conferência final e das cópias. A validação de `0`/`1`, a faixa e o formato do alfa e `round(alfa * 255)` seguem `jangada-vidro`; vidro desligado usa `ff`. Outras interfaces preservam os fundos dos modelos.
- Preferências inválidas são recusadas antes de criar a preparação. Fundo não reconhecido recusa o conjunto temporário sem publicar ou recarregar. A paleta não chama `jangada-vidro` sobre configurações ativas e não altera o estilo pessoal da Waybar. Caminhos por imagem e cor, modelos, paleta e validador permanecem intactos.
- Os novos casos falharam antes da correção, com código `1`, em `.jangada/s4-r1/antes-01.log` e `.rc`. Após a correção, os dezoito testes de paleta passaram, com código `0`, em `.jangada/s4-r1/paleta-02.log` e `.rc`: incluem `ff`, `80`, limites, arredondamento, outra interface, preferências inválidas, fundos não reconhecidos e preservação do estilo pessoal. Em cada aplicação, só as nove saídas recebem novas cópias.
- Os nove testes de fichas e o shellcheck passaram, com código `0`, em `.jangada/s4-r1/fichas-01.log` e `.rc`, e `shellcheck-01.log` e `.rc`. Backups dos arquivos de trabalho estão em `.jangada/s4-r1/backups/`.
- O coordenador informou código `0` na suíte externa da cabeça exata `ab7ad92`. A suíte isolada não foi repetida, conforme orientação. A nova cabeça aguarda aval para r2; nenhuma nova chamada de `jangada-validar` foi feita após a correção.

## Registro da S5

- Base inicial limpa `5f47e455abda53284501b297ef9c310de9ad3f3d`, com a S4 integrada e encerrada, conforme informação do coordenador. O auditor Flash prévio expirou (código `4`) e o coordenador conferiu escopo, isolamento e regras à mão.
- `fichas.py` ganhou `diagnosticar_modos(dados)` e `carregar_com_diagnostico(caminho=None)`. O segundo devolve as cores de `carregar()` e, por modo, `None` ou `{'causa', 'texto'}` com causa `ausente`, `leitura`, `formato` ou `contraste`; o contraste cita o primeiro par reprovado, com valores e razão. Os pares são os mesmos de `diagnosticar()`, hoje montados por uma única função interna. `carregar()`, `validar()`, `diagnosticar()` e `fichas.py --json` mantêm assinatura e saída.
- Central e Vigia mostram `AvisoReserva` (símbolo ⚠, texto e borda em `atencao`) logo abaixo do cabeçalho, só no modo afetado e acompanhando a troca de modo. Com as fichas do modo aceitas, inclusive iguais à reserva, o aviso fica oculto. Nenhum estado é gravado e a causa não é inferida de execuções anteriores. Na Central estreita, os comandos descem e aparecem antes da faixa, que continua acima do restante do conteúdo.
- Comparação com a base: `.jangada/s5/comparar_base.py` carrega `5f47e45` e a versão atual e compara `diagnosticar`, `validar`, `carregar(caminho)` e a CLI (`ARQUIVO` e `--json`: código, saída, erro e bytes gravados) em 16 entradas sintéticas e 3 arquivos (ausente, JSON inválido e bytes inválidos), incluindo a paleta Crepúsculo. 126 verificações iguais, nenhuma diferença (`.jangada/s5/comparar-01.log` e `.rc`, código `0`). O modo marcado como afetado coincide com o rejeitado pela base em todas.
- Os testes das janelas usam `XDG_CONFIG_HOME` de ensaio e Qt fora da tela. A Central ganhou cinco testes e o Vigia, catorze verificações; `Interface.setUp` agora grava uma `fichas.json` válida de ensaio para as demais Centrais não lerem a do usuário.
- Execuções únicas, sem repetição: `testes/fichas.py` com 18 testes, código `0` (`fichas-01`); `testes/tarefas.py` com 247 testes, código `0` (`tarefas-01`); `testes/vigia_janela.py`, código `0` (`vigia-01`); `testes/verificar.sh`, código `0`, 1064 linhas, terminando em `todos os testes do Shell passaram` (`verificar-01`). Logs e retornos em `.jangada/s5/`, cópias dos arquivos de trabalho em `.jangada/s5/backups/`.
- Limitações comparadas às S1, S3 e S4: lá a suíte isolada reprovava três etapas (barra, quatro testes Qt, atualização). Aqui as capacidades mostraram `sem-rede` disponível e nenhuma dessas etapas falhou, sem que a causa da diferença tenha sido investigada; uma execução não prova o ambiente externo, e a conferência externa continua com o coordenador. O Hyprland aninhado foi pulado, por falta de sessão Wayland.
- Apoio verificador Flash (`gemini-3.8-flash-high`, só `fichas.py` e `testes/fichas.py`, sem comandos) terminou com código `0`; relatório em `.jangada/s5-apoio.md`, log e retorno em `.jangada/s5/apoio-01.*`. As referências a arquivo e linha foram conferidas e procedem; o relatório confirmou a preservação do formato legado, o diagnóstico por modo e a ausência de aviso no modo aceito. A comparação com a base e as provas das janelas são minhas, fora do alcance desse apoio.
- Sem instalação ativa, Core, formato de configuração, dependência, serviço, escrita em ambiente real, integração ou envio. `jangada-validar` aguarda o aval do coordenador.

## Registro da S7

- Base inicial limpa `bf35446f60fff6dbb0e9d47ae0fca651b99167f4`, com a S5 integrada, conforme informação do coordenador. A auditoria Flash prévia expirou (75 s, sem relatório) e o coordenador conferiu pedido, caminhos, documentação e testes à mão.
- Origem dos dados: `jangada-projeto consultar --todos --sem-catalogos`, a consulta que a aba Projetos e fila já consome. `operacional.py` ganhou `contar_abertas`, `linhas_contagem` e `caminho_absoluto`, o rótulo de contagem acima da lista e `contagem_do_projeto`/`contagem_do_caminho`. `coordenadores.py` mostra as mesmas contagens no painel do coordenador pelo projeto de mesma pasta. `janela.py` ganhou `NIVEL_VALIDACAO` na aba Entrega. Ações, APIs e persistência não mudaram; o diff de `operacional.py` só adiciona linhas.
- Tarefas abertas no projeto contam `status` em `QUEUED`, `PAUSED`, `WAITING_PROVIDER`, `WAITING_QUOTA`, `WAITING_REVIEWER`, `REVIEW_REQUIRED` e `REVISION_REQUIRED`; `COMPLETED` é excluído. Qualquer outro `status`, ausente ou não textual, torna a contagem do projeto indisponível: `CANCELLED` só existe como estado de execução nos documentos, `BLOCKED` não diz se a tarefa segue aberta e falha não tem nome no Shell. Isso é rigor deliberado e pode deixar de contar projetos com tarefas canceladas se o Core as expuser com esses nomes; o coordenador pode decidir ampliar a lista com prova.
- Aguardando autorização no projeto fica sempre indisponível: nenhum estado de tarefa do Shell comprova espera por autorização. `REVIEW_REQUIRED` é espera de revisão e não autoriza integração; "aguardando" é estado de sessão; mensagem livre e ausência de sessão não viram estado.
- Indisponível também quando: não houve consulta, a última falhou ou voltou inválida, a janela é simulada, a consulta trouxe erros (cobertura parcial), o identificador de projeto ou de tarefa se repete (inclusive com caminhos distintos) ou, no painel, a pasta do coordenador não é um caminho absoluto válido, não consta na fila ou é usada por mais de um projeto. Zero exige consulta válida, sem erros e sem estado desconhecido. A contagem acompanha a seleção e cada atualização, inclusive falhas; registros legados sem campos não geram exceção.
- Entrega: o texto de validação local e as ações seguem como estavam. O nível mostra "desconhecido" sempre: a prévia não traz campo de nível e o Shell não tem contrato que o mapeie. Não há teste de caminho com campo, porque não existe contrato. Contrato C5 não informado, daí o rótulo "no projeto"; contagem por atuação fica para etapa posterior.
- Testes novos em `testes/tarefas.py`: 15, com Qt fora da tela e dados sintéticos (dois projetos de mesmo nome, encerradas excluídas, zero observado, consulta ausente, inválida e com erros, atualização real da fila, troca de seleção, identificador repetido, caminhos inválidos, retratos legados, simulação e validação desconhecida com campos de nível falsos ignorados).
- Execuções: `testes/tarefas.py` com 262 testes, código `0` (`.jangada/s7/tarefas-2.log` e `.rc`). Uma execução anterior (`tarefas-1`, código `1`) teve uma falha em `test_falhas_json_timeout_e_excesso_preservam_dados` que passa isolada, na base e na repetição; causa não investigada, tratada como intermitente. Um aborto do Qt em teste existente foi corrigido antes (`p['id']` em projeto sem `id`). `testes/verificar.sh` com `JANGADA_PATH="$PWD"` e entrada `/dev/null`: código `0`, 1079 linhas, terminando em `todos os testes do Shell passaram` (`.jangada/s7/verificar-1.log` e `.rc`); o Hyprland aninhado foi pulado, por falta de sessão Wayland. Cópias dos arquivos de trabalho em `.jangada/s7/backups/`.
- Apoio Flash: bloqueado. `jangada-delegar verificador` terminou com código `4`, "o agy negou ações necessárias: Bash", sem relatório (`.jangada/s7/apoio-1.log` e `.rc`). O apoio não foi concluído e não foi reencaminhado a outro destino; a conferência de contagens, cobertura e validação ficou com os testes acima e a revisão independente.
- Sem Core, instalação ativa, ramo protegido, integração ou envio.
- Validação r1 (`jangada-validar` sem opções sobre `f6f6d84`, Codex gpt-6.1-sol, código `3`, `.jangada/s7/validar-1.log` e `.rc`): REVISAR com dois apontamentos, ambos procedentes e corrigidos. (1) A contagem descartava registros inválidos e tratava lista de tarefas ausente como vazia, podendo mostrar zero sem cobertura; o teste do retrato legado só passava pela linha de autorização. (2) `set()` sobre `id` de tarefa lançava `TypeError` com lista ou objeto, e `id` ausente passava com uma única tarefa. `contar_abertas` agora exige lista de tarefas, registros objeto com `projeto` textual de um projeto da consulta (senão todas as contagens ficam indisponíveis) e `id` de tarefa textual e não vazio antes de qualquer conjunto (senão só o projeto da tarefa fica indisponível). O mesmo erro de hash existia em `projeto` da tarefa e foi corrigido junto.
- Ensaios da r2: três testes novos cobrem lista ausente, nula, objeto e texto, registros texto, nulo, lista e vazio, `projeto` ausente, desconhecido, lista e objeto, e `id` ausente, nulo, vazio, número, lista e objeto (em dois projetos e em tarefa única). As asserções conferem "Tarefas abertas no projeto: indisponível", sem aceitar a linha de autorização. Contra o código de `f6f6d84`, os casos novos falham (código `1`, 18 falhas e 5 erros, `.jangada/s7/antes-r1.log`). Com a correção, `testes/tarefas.py` tem 265 testes, código `0` (`tarefas-3`), e `testes/verificar.sh` termina com `todos os testes do Shell passaram`, código `0`, 1082 linhas (`verificar-2`); Hyprland aninhado pulado, sem sessão Wayland. Ação e atualização existentes não mudaram.
- `jangada-validar` r2 aguarda o aval do coordenador.
