# Instalação e uso

O Shell é a camada Arch + Hyprland + waybar do jangada: sessão, barra, temas,
menus, atalhos e a Central de Tarefas. Mora em `~/.local/share/jangada`
(`JANGADA_PATH`). Os comandos de sessões de agentes, isolamento, revisão e
indicadores pertencem ao Core, que é outro repositório e se instala à parte.

## Antes de instalar: mapear a máquina

Rode primeiro `bin/jangada-mapear`. Ele registra a configuração atual em
`mapeamento/` (fora do git), com chaves, tokens e senhas mascarados.
Quem vem do niri converte a configuração com `jangada-importar`, que grava,
sem sobrescrever nada, arquivos `.importado` em `~/.config/jangada`
(`hypr/usuario.lua.importado`, `hypr/monitores.lua.importado` e
`jangada.conf.importado`). Compare com `diff -u` e copie o que servir.

## Instalação

```sh
git clone <url> ~/.local/share/jangada
cd ~/.local/share/jangada
JANGADA_SIMULAR=1 ./install.sh   # confere o que será feito
./install.sh                     # aplica
```

O `install.sh` recusa rodar da cópia de trabalho (`JANGADA_REPO`), de um
worktree ou de `JANGADA_WORKTREES`: essas pastas são graváveis de dentro do
isolamento. Nelas só a simulação roda. Depois, encerre a sessão atual e
escolha **jangada** no gerenciador de login.

## Relação com o Core

O jangada tem dois repositórios: o Shell (este) e o Core
(`felipintoslv/jangada-core`). O Shell chama os comandos do Core só pelo
nome, via `PATH`, e tolera a ausência dele: sem o Core, a barra e a Central
seguem de pé, sem dados de sessões. Os números de consumo e revisão saem
no comando `jangada-indicadores` do Core. O `jangada-monitor` é outra coisa:
abre o btop ou o htop do sistema e pertence
ao Shell. Para a Central de Tarefas achar o Core fora do `PATH`, a
raiz vem de `JANGADA_CORE_PATH` no ambiente ou, se ela estiver vazia, da linha
`JANGADA_CORE_PATH=` que o `jangada-config` do Core imprime. Nenhuma pasta
vizinha é presumida.

## Máquinas com duas GPUs

O `jangada-sessao` define `AQ_DRM_DEVICES` antes de o compositor subir,
escolhendo a placa que tem monitor ligado. Para forçar outra, preencha
`JANGADA_GPU` no `jangada.conf` com um caminho de `/dev/dri/by-path`; ele é
resolvido para o `/dev/dri/cardN` correspondente, porque o `:` do endereço
PCI quebraria a lista do aquamarine. Com placa NVIDIA, a sessão define
também `LIBVA_DRIVER_NAME`, `__GLX_VENDOR_LIBRARY_NAME` e `NVD_BACKEND`;
`GBM_BACKEND` fica de fora de propósito. O `jangada-verificar` mostra a placa
escolhida e avisa se ela não tiver monitor ligado.

## Várias máquinas

O repositório é o mesmo em todas; o que muda fica em `~/.config/jangada`.

| O que muda por máquina | Onde fica |
|---|---|
| Posição, escala e modo dos monitores | `hypr/monitores.lua` |
| Teclado, atalhos e programas pessoais | `hypr/usuario.lua` |
| Fonte da barra por monitor | `waybar/style.css` (`window#waybar.NOME`) |
| Terminal, interface, GPU, pastas de projetos, canal | `jangada.conf` |

Roteiro para uma máquina nova: clonar e rodar `bin/jangada-mapear`;
`JANGADA_SIMULAR=1 ./install.sh`, conferir e `./install.sh`; `jangada-importar`
se a máquina usava niri; ajustar `monitores.lua` com os nomes de
`hyprctl monitors`; `jangada-verificar` e entrar na sessão **jangada**.

## Montar outro computador

O script `montar-maquina.sh`, na raiz do repositório, prepara uma máquina Arch
Linux nova ou atualiza uma máquina que já tem o Core e o Shell instalados. Ele
roda num terminal comum, fora do isolamento de agentes, com o usuário padrão.

```sh
curl -fsSLO https://raw.githubusercontent.com/felipintoslv/jangada/main/montar-maquina.sh
bash montar-maquina.sh --simular
bash montar-maquina.sh
```

Opções disponíveis:

- `--simular`: descreve o que seria feito sem alterar arquivos, clones ou pacotes.
- `--sem-trabalho`: pula `install/pacotes/pessoal-trabalho.txt`.
- `--sem-midia`: pula `install/pacotes/pessoal-midia.txt`.
- `--perfil PASTA`: pasta passada a `jangada-perfil importar` (padrão: `~/GoogleDrive/Jangada-perfil` ou `JANGADA_PERFIL_PASTA`).
- `--so-perfil`: executa apenas a etapa de importação de preferências pessoais (sai com erro se o comando ou a pasta faltar).

O corpo do script fica dentro de um único bloco composto chamado na última
linha, para evitar execução parcial se o download for interrompido. O que ele
faz em cada etapa:

1. Confere Arch Linux, usuário comum, `sudo`, rede (`git ls-remote`) e instala
   `git`, `base-devel`, `python`, `jq` e `tmux` se faltarem (conferidos com
   `pacman -T` e no `PATH`). Sem `paru` nem `yay`, oferece compilar o `yay` do
   AUR mediante confirmação.
2. Clona Core (`~/.local/share/jangada-core`) e Shell (`~/.local/share/jangada`)
   quando ausentes, via pasta temporária ao lado do destino e `mv -T`. No
   primeiro clone não há conferência de assinatura: o script confia no HTTPS do
   GitHub. Quando os clones já existem, valida o remoto `origin` e a árvore
   limpa, sem fazer merge nem reset. Antes de atualizar o Shell, verifica em
   `~/.local/state/jangada/migracoes` se já existe marca de alguma migração de
   `~/.local/share/jangada/migrations/` (marcas gravadas só pelo Core na mesma
   pasta não contam): com marca, chama o atualizador completo
   (`bin/jangada-update` com ambos os clones e `~/.local/share/jangada/bin` no
   `PATH`, ou `bin/jangada-sistema-update` só com o Shell); sem marca (execução
   anterior interrompida antes da etapa 90 do `install.sh` do Shell), atualiza
   apenas o código (`bin/jangada-update --so-core` quando o Core está presente e
   `bin/jangada-sistema-update --somente-codigo` no Shell) e mantém a oferta de
   `sudo pacman -Syu` antes dos pacotes; com só o Core presente, chama
   `bin/jangada-update --so-core` e clona o Shell. Em todos os casos, confere o
   `HEAD` contra o upstream local e contra `git ls-remote` na origem, parando
   com erro se o código continuar atrás, a origem não responder ou
   `--somente-codigo` recusar por sessão de agente ou processo ativo. Depois do
   atualizador completo do sistema, se `checkupdates` existir e apontar pacotes
   pendentes (por exemplo, se a atualização do Hyprland foi cancelada), oferece
   `sudo pacman -Syu` antes do lote oficial e só registra pendência se ele for
   recusado.
3. Carrega `install/lib.sh` em subshell e instala os programas pessoais de
   `install/pacotes/pessoal-essenciais.txt`, `pessoal-trabalho.txt` e
   `pessoal-midia.txt` (listas que o `install.sh` comum não instala e sem
   drivers de vídeo). Pacotes já atendidos por outro pacote (`pacman -T`) são
   ignorados para evitar conflitos, e o resultado de cada instalação é conferido
   com `pacman -T` antes de entrar como concluído. Se o atualizador do sistema
   não rodou na etapa anterior (ou deixou atualizações pendentes), oferece
   `sudo pacman -Syu`. Pacotes oficiais vão num lote único; pacotes do AUR vão
   um a um acumulando eventuais falhas para o resumo. Se `zotero-bin` já
   estiver instalado, o `zotero` oficial é pulado sem remover nada.
4. Cria `~/.zshrc` vazio se faltar e executa `install.sh` do Core e depois do
   Shell, conferindo se os arquivos esperados foram criados e sem habilitar o
   serviço do SDDM automaticamente.
5. Verifica se `claude`, `codex` e `agy` estão no `PATH` e indica as páginas
   oficiais para os ausentes, sem executar instaladores remotos.
6. Quando `bin/jangada-perfil` existe no clone do Shell e a pasta do perfil
   está acessível, chama `jangada-perfil importar` no terminal. Sem a pasta,
   orienta configurar o Drive com `rclone config` e rodar novamente com
   `--so-perfil`.
7. Mostra o resumo do que foi concluído, das pendências e dos passos manuais:
   logins (Claude, Codex, agy, Drive, GitHub e Orca), ajuste de
   `~/.config/jangada/hypr/monitores.lua`, o comando
   `sudo systemctl enable sddm.service` quando nenhum gerenciador de login
   (`display-manager.service`) estiver habilitado (apenas exibido, nunca
   executado pelo script), `jangada-sddm aplicar` se desejar o tema de login e
   entrada na sessão **jangada** (em sessão gráfica já aberta, as mudanças
   valem no próximo login).

Depois de instalar e fazer login em qualquer cliente de IA que estivesse
ausente (`claude`, `codex` ou `agy`), rode `~/.local/share/jangada-core/install.sh 50`
para instalar os hooks e skills do Core nesse cliente.

### Canal de atualização

O `jangada-sistema-update` segue o ramo de `JANGADA_CANAL` (padrão `main`).
Máquinas que só consomem podem usar `JANGADA_CANAL=estavel`, ramo que avança
quando a versão foi testada.

### Commits assinados

Com `~/.config/jangada/allowed_signers`, o `jangada-sistema-update` só aplica
commits assinados por uma chave desse arquivo. O arquivo fica fora da cópia de
trabalho. Para habilitar, num terminal comum:

```sh
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519   # se ainda não houver chave
echo "$(git config user.email) namespaces=\"git\" $(cat ~/.ssh/id_ed25519.pub)" \
  >~/.config/jangada/allowed_signers
```

Quem assina os commits dos agentes é o `jangada-assinar`, comando do Core.

## Levar as preferências para outro computador

O comando `jangada-perfil` exporta e importa uma lista fechada de preferências pessoais por meio de uma pasta sincronizada (padrão `~/GoogleDrive/Jangada-perfil`, ajustável em `JANGADA_PERFIL_PASTA` no `jangada.conf`). As preferências pessoais nunca entram no repositório público.

Na máquina de origem, com a pasta do Drive montada, simule antes de gravar:

```sh
JANGADA_SIMULAR=1 jangada-perfil exportar
```

Esperado: lista os arquivos que seriam copiados e informa quantas exportações completas já existem na pasta, sem criar nem alterar nada. Em seguida, exporte:

```sh
jangada-perfil exportar
```

Esperado: cria uma subpasta nova `AAAAMMDD-HHMMSS` com os arquivos permitidos, substitui a pasta pessoal por um marcador nos arquivos de texto, copia a imagem de `JANGADA_PAPEL` byte a byte e grava `manifesto.json` por último. Exportações anteriores nunca são apagadas; o comando mostra o caminho criado e o total de exportações completas. A conferência de segredos trabalha em dois níveis: segredos certos (chaves privadas, tokens de prefixo conhecido, senhas em endereço e cabeçalhos `Authorization` literais) são sempre recusados sem pergunta; linhas suspeitas (nomes ligados a senha, chave ou token com valor literal de 8 caracteres ou mais) são listadas sem mostrar o valor (`arquivo:linha nome=***`) com uma única confirmação `[s/N]` antes de gravar qualquer arquivo. Sem terminal, com resposta vazia ou `n`, nada é gravado; responder `s` envia essas linhas ao Google Drive. A busca é por padrões e não cobre todos os casos (comentários e valores curtos passam sem pergunta). Textos fora de UTF-8 e links simbólicos também são recusados. Sem pasta explícita, se `~/GoogleDrive` não existir ou não for ponto de montagem, o comando recusa a exportação para evitar gravar no disco local por engano.

Na máquina de destino, simule primeiro a importação:

```sh
JANGADA_SIMULAR=1 jangada-perfil importar
```

Esperado: seleciona a exportação mais recente com `manifesto.json`, confere o SHA-256 de cada arquivo, mostra o resumo do que muda, lista as chaves próprias da máquina preservadas em `jangada.conf` e exibe o diff inteiro de todos os arquivos de texto que mudam, sem gravar nada. Para aplicar:

```sh
jangada-perfil importar
```

Esperado: exibe o resumo e o diff completo de todos os textos alterados e pede uma única confirmação (`[s/N]`), com "não" por padrão; sem terminal interativo, nada é alterado. Confirmando com `s`, o comando cria cópias de segurança dos arquivos existentes antes da primeira escrita e publica cada arquivo de forma atômica. Se o perfil trouxer papel de parede, rode em seguida na sessão jangada:

```sh
jangada-tema --aplicar-papel
```

Esperado: aplica o novo papel de parede e regenera `hyprlock/papeis.conf` para os monitores da máquina atual.

O que fica próprio de cada máquina e cuidados de segurança:

- `hypr/monitores.lua` nunca é sobrescrito: o arquivo do perfil vai para `~/.config/jangada/hypr/monitores.lua.importado`.
- `hyprlock/papeis.conf` fica fora do perfil, porque contém os nomes de monitor gerados pelo `jangada-tema` em cada máquina.
- Em `jangada.conf`, as chaves `JANGADA_GPU`, `JANGADA_PROJETOS`, `JANGADA_REPO`, `JANGADA_WORKTREES`, `JANGADA_PAPEL_BLOQUEIO` (a imagem de bloqueio não é levada), `JANGADA_PERFIL_PASTA` e `JANGADA_ISOLAR_*` locais são mantidas; diferenças com o perfil aparecem no resumo.
- O bloco `# >>> jangada >>>` do `~/.zshrc` local é preservado.
- A imagem do papel de parede vai para `~/.config/jangada/papeis/`, `JANGADA_PAPEL` passa a apontar para lá e as referências ao caminho antigo nos arquivos de texto são atualizadas.
- O `manifesto.json` detecta cópia incompleta ou corrompida, não adulteração por quem tenha acesso de escrita ao Drive. Leia todo o diff antes de confirmar, pois arquivos de configuração e scripts do perfil podem executar comandos.
- O comando recusa rodar dentro do isolamento (`jangada-isolar`) e nunca exporta `*.bak`, restos antigos (`.anterior`, `.antes-*`, `.orig`, `.old`, `.importado`, `*~`, `.jangada-*`), `calendario.url`, `eventos.json`, `agenda.json`, `allowed_signers`, nem arquivos de chave, token ou credencial reconhecidos pelo nome (`id_ed25519`, `*.key`, `.env`, `token.json` e semelhantes).
- A assinatura de commits no `jangada-sistema-update` só é conferida quando `~/.config/jangada/allowed_signers` existe na máquina. Como esse arquivo não entra no perfil, leve-o à mão para o outro computador.
