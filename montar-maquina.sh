#!/usr/bin/env bash
# Monta uma máquina Arch Linux com o Jangada (Core e Shell), programas pessoais
# e preferências do usuário.
#
# Uso:
#   bash montar-maquina.sh [opções]
#
# Opções:
#   --simular         mostra o que seria feito, sem alterar nada
#   --sem-trabalho    pula a lista de pacotes pessoais de trabalho
#   --sem-midia       pula a lista de pacotes pessoais de mídia
#   --perfil PASTA    pasta de origem para jangada-perfil importar
#   --so-perfil       executa apenas a etapa de importação de preferências
#   -h, --ajuda       mostra esta ajuda
#
# Todo o script fica dentro de um único bloco composto `{ ... }`, para que um
# download interrompido em qualquer byte antes do `}` final dê erro de sintaxe
# e não execute nada.

{
main() {
  set -euo pipefail

  local url_shell="https://github.com/felipintoslv/jangada.git"
  local url_core="https://github.com/felipintoslv/jangada-core.git"
  local url_yay="https://aur.archlinux.org/yay.git"

  local shell_dir="$HOME/.local/share/jangada"
  local core_dir="$HOME/.local/share/jangada-core"

  local simular=0
  local sem_trabalho=0
  local sem_midia=0
  local so_perfil=0
  local perfil_pasta=""
  local perfil_env="${JANGADA_PERFIL_PASTA:-}"

  local atualizador_sistema_rodou=0
  local syu_oferecido=0
  # Variáveis usadas pelo trap EXIT ficam sem local para não sumirem ao sair de main().
  _mm_concluido=0
  _mm_sistema_desatualizado=0
  _mm_motivo_erro=""
  _mm_status_etapa3=""
  _mm_status_etapa3_lido=0

  _mm_feitos=()
  _mm_pendencias=()
  _mm_falhas_aur=()
  _mm_ausentes_pacotes=()
  _mm_temps_proprios=()

  local cor_info="" cor_ok="" cor_aviso="" cor_erro="" cor_fim=""
  if [[ -t 1 ]]; then
    cor_info=$'\e[36m'
    cor_ok=$'\e[32m'
    cor_aviso=$'\e[33m'
    cor_erro=$'\e[31m'
    cor_fim=$'\e[0m'
  fi

  mm_info()  { printf '%s==>%s %s\n' "$cor_info" "$cor_fim" "$*"; }
  mm_ok()    { printf '%s ok%s %s\n' "$cor_ok" "$cor_fim" "$*"; }
  mm_aviso() { printf '%s !!%s %s\n' "$cor_aviso" "$cor_fim" "$*" >&2; }
  mm_erro()  { printf '%sERRO%s %s\n' "$cor_erro" "$cor_fim" "$*" >&2; }

  mm_morrer() {
    _mm_motivo_erro="$*"
    mm_erro "$_mm_motivo_erro"
    exit 1
  }

  mm_ajuda() {
    cat <<'EOF'
Uso: bash montar-maquina.sh [opções]

Opções:
  --simular         mostra o que seria feito, sem alterar nada
  --sem-trabalho    pula install/pacotes/pessoal-trabalho.txt
  --sem-midia       pula install/pacotes/pessoal-midia.txt
  --perfil PASTA    pasta passada a jangada-perfil importar
  --so-perfil       roda apenas a etapa de importação de preferências
  -h, --ajuda       mostra esta ajuda
EOF
  }

  mm_absoluto() {
    local caminho="$1"
    if [[ "$caminho" == "~" ]]; then
      caminho="$HOME"
    elif [[ "$caminho" == \~/* ]]; then
      caminho="$HOME/${caminho#\~/}"
    fi
    if command -v realpath >/dev/null 2>&1; then
      realpath -m -- "$caminho"
    elif [[ "$caminho" == /* ]]; then
      printf '%s\n' "$caminho"
    else
      printf '%s/%s\n' "${PWD%/}" "${caminho#./}"
    fi
  }

  mm_confirmar() {
    local pergunta="$1" padrao="${2:-n}" opcoes="[s/N]" resposta=""
    [[ "$padrao" == "s" ]] && opcoes="[S/n]"
    if (( simular )); then
      [[ "$padrao" == "s" ]]
      return
    fi
    read -r -p "$pergunta $opcoes " resposta || resposta=""
    resposta="${resposta:-$padrao}"
    [[ "${resposta,,}" == s* ]]
  }

  mm_executar_sem_jangada() {
    local -a limpa=()
    local var
    while IFS= read -r var; do
      [[ "$var" == JANGADA_* ]] && limpa+=(-u "$var")
    done < <(compgen -e)
    env "${limpa[@]}" "$@"
  }

  mm_limpar_texto() {
    printf '%s' "$1" | tr -d '\000-\010\013-\037\177'
  }

  mm_git_seguro() {
    env \
      -u GIT_SSH_COMMAND \
      -u GIT_SSH \
      -u GIT_ASKPASS \
      -u GIT_PROXY_COMMAND \
      -u GIT_CONFIG_PARAMETERS \
      -u GIT_CONFIG_COUNT \
      GIT_TERMINAL_PROMPT=0 \
      GIT_OPTIONAL_LOCKS=0 \
      git \
      -c credential.helper= \
      -c core.fsmonitor=false \
      -c core.hooksPath=/dev/null \
      -c core.sshCommand=ssh \
      -c core.gitProxy= \
      -c core.askPass= \
      -c core.pager=cat \
      -c protocol.ext.allow=never \
      -c submodule.recurse=false \
      -c filter.lfs.smudge= \
      -c filter.lfs.clean= \
      -c filter.lfs.process= \
      -c safe.bareRepository=explicit \
      "$@"
  }

  mm_git_seguro_timeout() {
    local segundos="$1"
    shift
    timeout "$segundos" env \
      -u GIT_SSH_COMMAND \
      -u GIT_SSH \
      -u GIT_ASKPASS \
      -u GIT_PROXY_COMMAND \
      -u GIT_CONFIG_PARAMETERS \
      -u GIT_CONFIG_COUNT \
      GIT_TERMINAL_PROMPT=0 \
      GIT_OPTIONAL_LOCKS=0 \
      git \
      -c credential.helper= \
      -c core.fsmonitor=false \
      -c core.hooksPath=/dev/null \
      -c core.sshCommand=ssh \
      -c core.gitProxy= \
      -c core.askPass= \
      -c core.pager=cat \
      -c protocol.ext.allow=never \
      -c submodule.recurse=false \
      -c filter.lfs.smudge= \
      -c filter.lfs.clean= \
      -c filter.lfs.process= \
      -c safe.bareRepository=explicit \
      "$@"
  }

  mm_pacote_atendido() {
    local pacote="$1" faltando
    faltando="$(pacman -T "$pacote" 2>/dev/null)" || return 1
    [[ -z "$faltando" ]]
  }

  mm_ler_status_etapa3() {
    (( _mm_status_etapa3_lido )) && return 0
    [[ -n "$_mm_status_etapa3" && "$_mm_status_etapa3" != "/dev/null" && -f "$_mm_status_etapa3" ]] || return 0
    _mm_status_etapa3_lido=1
    local tipo valor
    while IFS='|' read -r tipo valor; do
      case "$tipo" in
        feito) _mm_feitos+=("$valor") ;;
        pendencia) _mm_pendencias+=("$valor") ;;
        falha_aur) _mm_falhas_aur+=("$valor") ;;
        ausente) _mm_ausentes_pacotes+=("$valor") ;;
      esac
    done <"$_mm_status_etapa3"
  }

  mm_mostrar_resumo() {
    local parcial="${1:-0}" item
    printf '\n'
    if (( parcial )); then
      mm_info "Resumo parcial (antes da interrupção)"
    else
      mm_info "Etapa 7: resumo final"
    fi

    if ((${#_mm_feitos[@]})); then
      printf 'Concluído:\n'
      for item in "${_mm_feitos[@]}"; do
        printf '  - %s\n' "$item"
      done
    else
      printf 'Concluído: nenhuma alteração aplicada.\n'
    fi

    if ((${#_mm_pendencias[@]} || ${#_mm_falhas_aur[@]} || ${#_mm_ausentes_pacotes[@]} || _mm_sistema_desatualizado)); then
      printf 'Pendente ou com falha:\n'
      if (( _mm_sistema_desatualizado )); then
        printf '  - sistema com atualizações pendentes\n'
      fi
      for item in "${_mm_pendencias[@]}"; do
        printf '  - %s\n' "$item"
      done
      if ((${#_mm_falhas_aur[@]})); then
        printf '  - Pacotes do AUR com falha: %s\n' "${_mm_falhas_aur[*]}"
      fi
      if ((${#_mm_ausentes_pacotes[@]})); then
        printf '  - Pacotes não encontrados ou sem ajudante do AUR: %s\n' "${_mm_ausentes_pacotes[*]}"
      fi
    fi

    if (( ! parcial )); then
      printf 'Passos manuais:\n'
      printf '  - Fazer login no Claude, Codex, agy, Google Drive (rclone config), GitHub (gh auth login) e Orca.\n'
      printf '  - Depois de instalar e fazer login nos clientes de IA ausentes, rodar: ~/.local/share/jangada-core/install.sh 50\n'
      printf '  - Conferir os nomes dos monitores com hyprctl monitors e ajustar ~/.config/jangada/hypr/monitores.lua.\n'
      if command -v systemctl >/dev/null 2>&1 \
        && ! systemctl is-enabled display-manager.service >/dev/null 2>&1; then
        printf '  - Nenhum gerenciador de login está habilitado; para habilitar o SDDM, rode: sudo systemctl enable sddm.service\n'
      fi
      printf '  - Para usar o tema de login no SDDM, rodar: jangada-sddm aplicar.\n'
      printf '  - Escolher a sessão jangada no gerenciador de login (se você já estiver numa sessão gráfica jangada, as mudanças da sessão valem no próximo login).\n'
      if ((${#_mm_pendencias[@]} || ${#_mm_falhas_aur[@]} || ${#_mm_ausentes_pacotes[@]} || _mm_sistema_desatualizado)); then
        mm_aviso "concluído com pendências"
      else
        mm_ok "concluído sem pendências"
      fi
    fi
  }

  mm_tratar_sinal() {
    local codigo="$1"
    _mm_motivo_erro="interrompido pelo usuário"
    printf '\n' >&2
    mm_erro "$_mm_motivo_erro"
    exit "$codigo"
  }

  mm_ao_sair() {
    local rc=$?
    set +eu
    mm_ler_status_etapa3
    local tmp_item
    for tmp_item in "${_mm_temps_proprios[@]}"; do
      [[ -n "$tmp_item" && -e "$tmp_item" ]] && rm -rf -- "$tmp_item"
    done
    if (( rc != 0 && ! _mm_concluido )); then
      if [[ -z "$_mm_motivo_erro" ]]; then
        mm_erro "execução encerrada com falha (código $rc)"
      fi
      if ((${#_mm_feitos[@]} || ${#_mm_pendencias[@]} || ${#_mm_falhas_aur[@]} || ${#_mm_ausentes_pacotes[@]} || _mm_sistema_desatualizado)); then
        mm_mostrar_resumo 1
      fi
    fi
    exit "$rc"
  }

  trap 'mm_tratar_sinal 130' INT
  trap 'mm_tratar_sinal 143' TERM
  trap 'mm_ao_sair' EXIT

  while (($# > 0)); do
    case "$1" in
      --simular)
        simular=1
        shift
        ;;
      --sem-trabalho)
        sem_trabalho=1
        shift
        ;;
      --sem-midia)
        sem_midia=1
        shift
        ;;
      --so-perfil)
        so_perfil=1
        shift
        ;;
      --perfil)
        (($# >= 2)) || mm_morrer "opção --perfil exige o caminho da pasta"
        perfil_pasta="$(mm_absoluto "$2")"
        shift 2
        ;;
      -h|--ajuda|--help)
        mm_ajuda
        _mm_concluido=1
        exit 0
        ;;
      *)
        mm_morrer "opção desconhecida: $1 (use --ajuda)"
        ;;
    esac
  done

  if [[ -z "$perfil_pasta" ]]; then
    if [[ -n "$perfil_env" ]]; then
      perfil_pasta="$(mm_absoluto "$perfil_env")"
    else
      perfil_pasta="$HOME/GoogleDrive/Jangada-perfil"
    fi
  fi

  if (( ! simular )); then
    if [[ -n "${JANGADA_ISOLADO:-}" ]] \
      || { command -v mountpoint >/dev/null 2>&1 \
           && { mountpoint -q /tmp/.jangada-isolado || mountpoint -q /tmp/.jangada-sem-autoridade; }; }; then
      mm_morrer "montar-maquina.sh não roda dentro do isolamento de agentes; execute num terminal comum"
    fi
    if [[ ! -t 0 ]]; then
      mm_morrer "montar-maquina.sh precisa de terminal interativo na entrada padrão (use --simular para pré-visualizar)"
    fi
  fi

  [[ $EUID -ne 0 ]] || mm_morrer "execute como usuário comum; o script pede sudo quando precisa"

  if (( simular )); then
    mm_aviso "modo simulação: nenhum arquivo, pacote ou clone será alterado"
  fi

  mm_oferecer_syu() {
    (( syu_oferecido || atualizador_sistema_rodou )) && return 0
    syu_oferecido=1
    if (( simular )); then
      mm_info "[simulação] ofereceria sudo pacman -Syu (sem --noconfirm) antes dos pacotes"
      return 0
    fi
    if mm_confirmar "Atualizar o sistema com sudo pacman -Syu antes de instalar os pacotes?" s; then
      mm_info "executando sudo pacman -Syu"
      sudo pacman -Syu || mm_morrer "sudo pacman -Syu falhou; corrija o sistema antes de continuar"
      _mm_sistema_desatualizado=0
      _mm_feitos+=("Sistema atualizado com pacman -Syu")
    else
      mm_aviso "atualização completa (pacman -Syu) recusada; seguindo com a base atual"
      if (( _mm_sistema_desatualizado )); then
        _mm_pendencias+=("sistema com atualizações pendentes (pacman -Syu foi recusado)")
        _mm_sistema_desatualizado=0
      else
        _mm_pendencias+=("pacman -Syu foi recusado; atualize o sistema quando puder")
      fi
    fi
  }

  mm_testar_rede() {
    if (( simular )) && ! command -v git >/dev/null 2>&1; then
      mm_info "[simulação] conferiria rede com timeout 20 git ls-remote $url_shell HEAD após instalar git"
      return 0
    fi
    command -v timeout >/dev/null 2>&1 || mm_morrer "comando timeout não encontrado"
    mm_info "conferindo conectividade com $url_shell"
    if ! mm_git_seguro_timeout 20 ls-remote "$url_shell" HEAD >/dev/null 2>&1; then
      mm_morrer "sem acesso a $url_shell (verifique a rede ou tente novamente)"
    fi
    mm_ok "rede disponível"
  }

  mm_remoto_esperado() {
    local remoto="$1" slug="$2"
    case "$remoto" in
      "https://github.com/felipintoslv/${slug}.git"|\
      "https://github.com/felipintoslv/${slug}"|\
      "git@github.com:felipintoslv/${slug}.git"|\
      "git@github.com:felipintoslv/${slug}"|\
      "ssh://git@github.com/felipintoslv/${slug}.git"|\
      "ssh://git@github.com/felipintoslv/${slug}")
        return 0
        ;;
      *)
        return 1
        ;;
    esac
  }

  mm_validar_clone_existente() {
    local dir="$1" nome="$2" slug="$3" topo real_dir remoto remoto_limpo estado
    if [[ -L "$dir" || ! -d "$dir" ]]; then
      mm_morrer "$dir já existe e não é um diretório de repositório git do $nome"
    fi
    if [[ -L "$dir/.git" || ! -d "$dir/.git" ]]; then
      mm_morrer "$dir já existe e não é um repositório git completo do $nome (worktree ou link em .git recusado)"
    fi
    if ! topo="$(mm_git_seguro -C "$dir" rev-parse --show-toplevel 2>/dev/null)"; then
      mm_morrer "$dir já existe e não é um repositório git válido do $nome"
    fi
    real_dir="$(cd "$dir" && pwd -P)"
    if [[ "$topo" != "$real_dir" ]]; then
      mm_morrer "$dir não é a raiz de um repositório git próprio do $nome"
    fi
    remoto="$(mm_git_seguro -C "$dir" remote get-url origin 2>/dev/null || true)"
    remoto_limpo="$(mm_limpar_texto "${remoto:-ausente}")"
    if [[ -z "$remoto" ]] || ! mm_remoto_esperado "$remoto" "$slug"; then
      mm_morrer "$nome em $dir tem remoto origin inesperado ($remoto_limpo); esperado felipintoslv/$slug"
    fi
    if ! estado="$(mm_git_seguro -C "$dir" status --porcelain --ignore-submodules=all 2>&1)"; then
      mm_morrer "não foi possível conferir o estado git de $dir"
    fi
    if [[ -n "$estado" ]]; then
      mm_morrer "$nome em $dir tem alterações locais (árvore suja); resolva antes de continuar"
    fi
    mm_ok "$nome validado em $dir"
  }

  mm_clonar_atomico() {
    local url="$1" dest="$2" nome="$3" pai tmp_clone
    if (( simular )); then
      mm_info "[simulação] clonaria $url em $dest (pasta temporária e mv -T)"
      return 0
    fi
    pai="$(dirname "$dest")"
    mkdir -p "$pai"
    tmp_clone="$(mktemp -d "$pai/.$(basename "$dest").tmp-XXXXXX")"
    _mm_temps_proprios+=("$tmp_clone")
    mm_info "clonando $nome em $dest"
    if ! mm_git_seguro clone "$url" "$tmp_clone"; then
      mm_morrer "falha ao clonar $nome de $url"
    fi
    mv -T -- "$tmp_clone" "$dest"
    mm_ok "$nome clonado em $dest"
    _mm_feitos+=("$nome clonado em $dest")
  }

  mm_conferir_atualizado() {
    local dir="$1" nome="$2" head_sha upstream_sha upstream_ref ramo_remoto remoto_saida remoto_sha
    head_sha="$(mm_git_seguro -C "$dir" rev-parse --verify HEAD 2>/dev/null || true)"
    [[ -n "$head_sha" ]] || mm_morrer "$nome em $dir está sem HEAD válido após atualização"
    upstream_sha="$(mm_git_seguro -C "$dir" rev-parse --verify --quiet '@{upstream}^{commit}' 2>/dev/null || true)"
    upstream_ref="$(mm_git_seguro -C "$dir" rev-parse --symbolic-full-name --quiet '@{upstream}' 2>/dev/null || true)"
    if [[ "$upstream_ref" == refs/remotes/origin/* ]]; then
      ramo_remoto="${upstream_ref#refs/remotes/origin/}"
    else
      ramo_remoto="$(mm_git_seguro -C "$dir" rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
      if [[ -n "$ramo_remoto" && "$ramo_remoto" != "HEAD" && -z "$upstream_sha" ]]; then
        upstream_sha="$(mm_git_seguro -C "$dir" rev-parse --verify --quiet "refs/remotes/origin/${ramo_remoto}^{commit}" 2>/dev/null || true)"
      fi
    fi
    [[ -n "$upstream_sha" ]] || mm_morrer "$nome em $dir não acompanha um ramo remoto; corrija antes de continuar"
    if [[ "$head_sha" != "$upstream_sha" ]] \
      && ! mm_git_seguro -C "$dir" merge-base --is-ancestor "$upstream_sha" "$head_sha"; then
      mm_morrer "$nome em $dir continuou atrás do remoto (HEAD $head_sha, upstream $upstream_sha); atualização recusada ou incompleta"
    fi
    [[ -n "$ramo_remoto" && "$ramo_remoto" != "HEAD" ]] \
      || mm_morrer "$nome em $dir não tem ramo remoto definido para conferência"
    if ! remoto_saida="$(mm_git_seguro_timeout 20 -C "$dir" ls-remote origin "refs/heads/$ramo_remoto" 2>/dev/null)"; then
      mm_morrer "não foi possível conferir refs/heads/$ramo_remoto na origem de $nome (rede ou erro do remoto)"
    fi
    remoto_sha="$(awk 'NR == 1 { print $1 }' <<<"$remoto_saida")"
    [[ -n "$remoto_sha" ]] \
      || mm_morrer "a origem de $nome não respondeu com refs/heads/$ramo_remoto"
    if [[ "$head_sha" != "$remoto_sha" ]]; then
      mm_morrer "$nome em $dir continuou atrás ou diferente da origem (HEAD $head_sha, origem $remoto_sha em refs/heads/$ramo_remoto)"
    fi
    mm_ok "$nome atualizado em $head_sha"
  }

  mm_conferir_atualizacoes_sistema() {
    if ! command -v checkupdates >/dev/null 2>&1; then
      mm_aviso "checkupdates não encontrado; não foi possível conferir se restam atualizações do sistema"
      return 0
    fi
    local saida_cu="" rc_cu=0
    set +e
    saida_cu="$(timeout 60 checkupdates 2>/dev/null)"
    rc_cu=$?
    set -e
    if (( rc_cu == 2 )); then
      mm_ok "sistema sem atualizações pendentes"
    elif (( rc_cu == 0 )); then
      if [[ -n "$saida_cu" ]]; then
        mm_aviso "sistema com atualizações pendentes após o atualizador"
        # Pendência só entra no resumo se o -Syu oferecido depois for recusado ou interrompido.
        _mm_sistema_desatualizado=1
        atualizador_sistema_rodou=0
      else
        mm_ok "sistema sem atualizações pendentes"
      fi
    else
      mm_aviso "não foi possível conferir atualizações pendentes com checkupdates (código $rc_cu)"
      _mm_pendencias+=("não foi possível conferir atualizações pendentes do sistema (checkupdates código $rc_cu)")
    fi
  }

  mm_etapa1_ambiente() {
    mm_info "Etapa 1: ambiente, pré-requisitos e ajudante do AUR"
    [[ -f /etc/arch-release ]] || mm_morrer "este script foi feito para Arch Linux"
    command -v pacman >/dev/null 2>&1 || mm_morrer "pacman não encontrado"
    command -v sudo >/dev/null 2>&1 || mm_morrer "sudo não encontrado"

    if (( ! simular )); then
      sudo -v || mm_morrer "não foi possível autenticar com sudo"
    else
      mm_info "[simulação] validaria autenticação do sudo"
    fi

    local -a faltando_base=()
    if ! command -v git >/dev/null 2>&1 || ! mm_pacote_atendido git; then
      faltando_base+=(git)
    fi
    if ! mm_pacote_atendido base-devel; then
      faltando_base+=(base-devel)
    fi
    if ! command -v python3 >/dev/null 2>&1 || ! mm_pacote_atendido python; then
      faltando_base+=(python)
    fi
    if ! command -v jq >/dev/null 2>&1 || ! mm_pacote_atendido jq; then
      faltando_base+=(jq)
    fi
    if ! command -v tmux >/dev/null 2>&1 || ! mm_pacote_atendido tmux; then
      faltando_base+=(tmux)
    fi

    if ((${#faltando_base[@]})); then
      if (( simular )); then
        mm_info "[simulação] instalaria pré-requisitos: sudo pacman -S --needed --noconfirm ${faltando_base[*]}"
      else
        if [[ ! -e "$core_dir" && ! -e "$shell_dir" ]]; then
          mm_oferecer_syu
        fi
        mm_info "instalando pré-requisitos: ${faltando_base[*]}"
        sudo pacman -S --needed --noconfirm "${faltando_base[@]}" \
          || mm_morrer "falha ao instalar ${faltando_base[*]}"
        local dep_base
        for dep_base in "${faltando_base[@]}"; do
          mm_pacote_atendido "$dep_base" \
            || mm_morrer "pacman -S terminou sem instalar o pré-requisito obrigatório: $dep_base"
        done
        command -v git >/dev/null 2>&1 || mm_morrer "git continua indisponível no PATH após instalação"
        command -v python3 >/dev/null 2>&1 || mm_morrer "python3 continua indisponível no PATH após instalação"
        command -v jq >/dev/null 2>&1 || mm_morrer "jq continua indisponível no PATH após instalação"
        command -v tmux >/dev/null 2>&1 || mm_morrer "tmux continua indisponível no PATH após instalação"
        _mm_feitos+=("Pré-requisitos instalados: ${faltando_base[*]}")
      fi
    else
      mm_ok "git, base-devel, python, jq e tmux já instalados"
    fi

    mm_testar_rede

    if command -v paru >/dev/null 2>&1; then
      mm_ok "ajudante do AUR disponível: paru"
    elif command -v yay >/dev/null 2>&1; then
      mm_ok "ajudante do AUR disponível: yay"
    elif (( simular )); then
      mm_info "[simulação] nenhum ajudante do AUR encontrado; ofereceria compilar e instalar yay do AUR"
    elif mm_confirmar "Nenhum ajudante do AUR (paru ou yay) encontrado. Compilar e instalar o yay do AUR?" n; then
      local tmp_yay rc_yay=0
      tmp_yay="$(mktemp -d)"
      _mm_temps_proprios+=("$tmp_yay")
      mm_info "clonando e compilando yay em pasta temporária"
      set +e
      (
        set -euo pipefail
        trap - INT TERM EXIT
        mm_git_seguro clone --depth=1 "$url_yay" "$tmp_yay/yay"
        cd "$tmp_yay/yay"
        makepkg -si
      )
      rc_yay=$?
      set -e
      if (( rc_yay == 130 || rc_yay == 143 )); then
        exit "$rc_yay"
      elif (( rc_yay != 0 )); then
        mm_aviso "falha ao compilar ou instalar o yay; pacotes do AUR ficarão pendentes"
        _mm_pendencias+=("Instalação do yay falhou; instale um ajudante do AUR manualmente")
      elif command -v yay >/dev/null 2>&1; then
        mm_ok "yay instalado"
        _mm_feitos+=("yay compilado e instalado do AUR")
      else
        mm_aviso "makepkg terminou com 0 mas o yay não está disponível no PATH; pacotes do AUR ficarão pendentes"
        _mm_pendencias+=("yay não apareceu no PATH após makepkg; instale um ajudante do AUR manualmente")
      fi
    else
      mm_aviso "sem ajudante do AUR; pacotes do AUR ficarão pendentes no resumo"
      _mm_pendencias+=("Sem paru ou yay; pacotes do AUR não serão instalados")
    fi
  }

  mm_shell_instalado() {
    local estado_dir="${XDG_STATE_HOME:-$HOME/.local/state}/jangada/migracoes"
    local arq nome
    [[ -d "$estado_dir" && -d "$shell_dir/migrations" ]] || return 1
    for arq in "$shell_dir"/migrations/*.sh; do
      [[ -e "$arq" ]] || continue
      nome="$(basename "$arq")"
      # Core e Shell gravam marcas na mesma pasta; só conta marca de migração do próprio Shell.
      if [[ -f "$estado_dir/$nome" && ! -L "$estado_dir/$nome" ]]; then
        return 0
      fi
    done
    return 1
  }

  mm_etapa2_clones() {
    mm_info "Etapa 2: repositórios do Core e do Shell"
    local tem_core=0 tem_shell=0
    [[ -e "$core_dir" || -L "$core_dir" ]] && tem_core=1
    [[ -e "$shell_dir" || -L "$shell_dir" ]] && tem_shell=1

    (( tem_core )) && mm_validar_clone_existente "$core_dir" "Core" "jangada-core"
    (( tem_shell )) && mm_validar_clone_existente "$shell_dir" "Shell" "jangada"

    if (( tem_core && tem_shell )); then
      local atualizador="$core_dir/bin/jangada-update"
      [[ -x "$atualizador" ]] || mm_morrer "atualizador ausente em $atualizador (clone antigo); atualize manualmente antes de continuar"
      if mm_shell_instalado; then
        if (( simular )); then
          mm_info "[simulação] chamaria $atualizador (com $shell_dir/bin no PATH, sem opções) e conferiria HEAD contra o upstream do Core e do Shell"
          atualizador_sistema_rodou=1
          return 0
        fi
        mm_info "atualizando Core, Shell e sistema via $atualizador"
        # Inclui $shell_dir/bin no PATH para que jangada-update ache jangada-sistema-update mesmo antes do install.sh do Shell.
        mm_executar_sem_jangada PATH="$shell_dir/bin:$PATH" "$atualizador" \
          || mm_morrer "$atualizador falhou ou recusou a atualização"
        mm_conferir_atualizado "$core_dir" "Core"
        mm_conferir_atualizado "$shell_dir" "Shell"
        atualizador_sistema_rodou=1
        mm_conferir_atualizacoes_sistema
        _mm_feitos+=("Core e Shell atualizados por $atualizador")
      else
        local atualizador_shell="$shell_dir/bin/jangada-sistema-update"
        [[ -x "$atualizador_shell" ]] || mm_morrer "atualizador ausente em $atualizador_shell (clone antigo); atualize manualmente antes de continuar"
        if (( simular )); then
          mm_info "[simulação] Shell ainda sem marca em migracoes/: chamaria $atualizador --so-core e $atualizador_shell --somente-codigo, conferiria os HEADs e manteria a oferta de pacman -Syu"
          atualizador_sistema_rodou=0
          return 0
        fi
        mm_info "Shell ainda sem instalação concluída; atualizando apenas o código do Core e do Shell"
        mm_executar_sem_jangada "$atualizador" --so-core \
          || mm_morrer "$atualizador --so-core falhou ou recusou a atualização"
        mm_executar_sem_jangada "$atualizador_shell" --somente-codigo \
          || mm_morrer "$atualizador_shell --somente-codigo falhou ou recusou a atualização"
        mm_conferir_atualizado "$core_dir" "Core"
        mm_conferir_atualizado "$shell_dir" "Shell"
        atualizador_sistema_rodou=0
        _mm_feitos+=("Código do Core e do Shell atualizado (--so-core e --somente-codigo)")
      fi
    elif (( tem_core && ! tem_shell )); then
      local atualizador="$core_dir/bin/jangada-update"
      [[ -x "$atualizador" ]] || mm_morrer "atualizador ausente em $atualizador (clone antigo); atualize manualmente antes de continuar"
      if (( simular )); then
        mm_info "[simulação] chamaria $atualizador --so-core e conferiria HEAD contra o upstream do Core"
        mm_clonar_atomico "$url_shell" "$shell_dir" "Shell"
        return 0
      fi
      mm_info "atualizando Core via $atualizador --so-core"
      mm_executar_sem_jangada "$atualizador" --so-core \
        || mm_morrer "$atualizador --so-core falhou ou recusou a atualização"
      mm_conferir_atualizado "$core_dir" "Core"
      _mm_feitos+=("Core atualizado por $atualizador --so-core")
      mm_clonar_atomico "$url_shell" "$shell_dir" "Shell"
    elif (( ! tem_core && tem_shell )); then
      local atualizador="$shell_dir/bin/jangada-sistema-update"
      [[ -x "$atualizador" ]] || mm_morrer "atualizador ausente em $atualizador (clone antigo); atualize manualmente antes de continuar"
      mm_clonar_atomico "$url_core" "$core_dir" "Core"
      if mm_shell_instalado; then
        if (( simular )); then
          mm_info "[simulação] chamaria $atualizador e conferiria HEAD contra o upstream do Shell"
          atualizador_sistema_rodou=1
          return 0
        fi
        mm_info "atualizando Shell e sistema via $atualizador"
        mm_executar_sem_jangada "$atualizador" \
          || mm_morrer "$atualizador falhou ou recusou a atualização"
        mm_conferir_atualizado "$shell_dir" "Shell"
        atualizador_sistema_rodou=1
        mm_conferir_atualizacoes_sistema
        _mm_feitos+=("Shell atualizado por $atualizador")
      else
        if (( simular )); then
          mm_info "[simulação] Shell ainda sem marca em migracoes/: chamaria $atualizador --somente-codigo, conferiria HEAD contra o upstream do Shell e manteria a oferta de pacman -Syu"
          atualizador_sistema_rodou=0
          return 0
        fi
        mm_info "Shell ainda sem instalação concluída; atualizando apenas o código do Shell"
        mm_executar_sem_jangada "$atualizador" --somente-codigo \
          || mm_morrer "$atualizador --somente-codigo falhou ou recusou a atualização"
        mm_conferir_atualizado "$shell_dir" "Shell"
        atualizador_sistema_rodou=0
        _mm_feitos+=("Código do Shell atualizado (--somente-codigo)")
      fi
    else
      mm_clonar_atomico "$url_core" "$core_dir" "Core"
      mm_clonar_atomico "$url_shell" "$shell_dir" "Shell"
    fi
  }

  mm_etapa3_programas() {
    mm_info "Etapa 3: programas pessoais"
    local -a listas=(pessoal-essenciais.txt)
    (( ! sem_trabalho )) && listas+=(pessoal-trabalho.txt)
    (( ! sem_midia )) && listas+=(pessoal-midia.txt)

    if (( simular )) && [[ ! -f "$shell_dir/install/lib.sh" ]]; then
      if [[ -d "$shell_dir" ]]; then
        mm_aviso "o clone atual ainda não traz install/lib.sh; ela chega com a atualização"
      else
        mm_aviso "sem clone local em $shell_dir: descrevendo a etapa 3 sem ler as listas do clone"
      fi
      mm_info "[simulação] carregaria $shell_dir/install/lib.sh em subshell"
      mm_info "[simulação] instalaria as listas: ${listas[*]}"
      mm_info "[simulação] oficiais num lote pelo pacman; AUR um a um acumulando falhas"
      return 0
    fi

    [[ -f "$shell_dir/install/lib.sh" ]] || mm_morrer "biblioteca ausente em $shell_dir/install/lib.sh"

    mm_oferecer_syu

    if (( simular )); then
      _mm_status_etapa3="/dev/null"
    else
      _mm_status_etapa3="$(mktemp)"
      _mm_temps_proprios+=("$_mm_status_etapa3")
    fi
    _mm_status_etapa3_lido=0

    local rc_sub=0
    # Subshell fora de if/||/&& preserva set -e e evita vazar variáveis e funções de lib.sh.
    set +e
    (
      set -euo pipefail
      trap - INT TERM EXIT
      unset JANGADA_PATH JANGADA_CONFIG JANGADA_ESTADO JANGADA_SIMULAR
      export JANGADA_PATH="$shell_dir"
      export JANGADA_SIMULAR="$simular"
      # shellcheck disable=SC1091
      source "$shell_dir/install/lib.sh"

      local lista arquivo pacote aur_cmd tem_zotero_bin=0 faltando_t=""
      local -a todos=() unicos=() oficiais=() aur=() ausentes=()
      local -A vistos=()

      for lista in "${listas[@]}"; do
        arquivo="$JANGADA_PATH/install/pacotes/$lista"
        if [[ ! -f "$arquivo" ]]; then
          if (( simular )); then
            aviso "o clone atual ainda não traz $lista; ela chega com a atualização"
            continue
          fi
          morrer "lista de pacotes ausente: $arquivo"
        fi
        while IFS= read -r pacote; do
          todos+=("$pacote")
        done < <(ler_lista "$arquivo")
      done

      if pacman -Qq zotero-bin >/dev/null 2>&1; then
        tem_zotero_bin=1
      fi

      for pacote in "${todos[@]}"; do
        [[ "$pacote" =~ ^[a-z0-9@._+][a-z0-9@._+-]*$ ]] \
          || morrer "nome de pacote inválido na lista: $pacote"
        [[ -z "${vistos[$pacote]:-}" ]] || continue
        vistos["$pacote"]=1
        if [[ "$pacote" == "zotero" && $tem_zotero_bin -eq 1 ]]; then
          aviso "zotero-bin já instalado: pulando zotero para evitar conflito (nenhum pacote foi removido)"
          printf 'pendencia|%s\n' "zotero pulado por conflito com zotero-bin já instalado" >>"$_mm_status_etapa3"
          continue
        fi
        unicos+=("$pacote")
      done

      aur_cmd="$(ajudante_aur)"
      for pacote in "${unicos[@]}"; do
        if faltando_t="$(pacman -T "$pacote" 2>/dev/null)" && [[ -z "$faltando_t" ]]; then
          continue
        elif pacman -Si "$pacote" >/dev/null 2>&1; then
          oficiais+=("$pacote")
        elif [[ -n "$aur_cmd" ]] && "$aur_cmd" -Si "$pacote" >/dev/null 2>&1; then
          aur+=("$pacote")
        else
          ausentes+=("$pacote")
        fi
      done

      if ((${#oficiais[@]})); then
        info "pacman (lote oficial): ${oficiais[*]}"
        local rc_of=0
        set +e
        como_root pacman -S --needed --noconfirm "${oficiais[@]}"
        rc_of=$?
        set -e
        if (( rc_of == 130 || rc_of == 143 )); then
          exit "$rc_of"
        elif (( rc_of != 0 )); then
          aviso "instalação do lote oficial falhou (código $rc_of); seguindo para o AUR"
          printf 'pendencia|%s\n' "Falha no lote oficial do pacman: ${oficiais[*]}" >>"$_mm_status_etapa3"
        elif (( ! simular )); then
          local -a of_ok=() of_falta=()
          local p_of f_of
          for p_of in "${oficiais[@]}"; do
            if f_of="$(pacman -T "$p_of" 2>/dev/null)" && [[ -z "$f_of" ]]; then
              of_ok+=("$p_of")
            else
              of_falta+=("$p_of")
            fi
          done
          if ((${#of_ok[@]})); then
            printf 'feito|%s\n' "Pacotes oficiais instalados (${#of_ok[@]}): ${of_ok[*]}" >>"$_mm_status_etapa3"
          fi
          if ((${#of_falta[@]})); then
            aviso "pacman terminou com 0 mas não instalou: ${of_falta[*]}"
            printf 'pendencia|%s\n' "Pacotes oficiais não instalados após pacman -S: ${of_falta[*]}" >>"$_mm_status_etapa3"
          fi
        fi
      else
        ok "todos os pacotes oficiais das listas já estão instalados"
      fi

      if ((${#aur[@]})); then
        local rc_aur=0 f_aur=""
        for pacote in "${aur[@]}"; do
          info "AUR ($aur_cmd): $pacote"
          rc_aur=0
          set +e
          executar "$aur_cmd" -S --needed "$pacote"
          rc_aur=$?
          set -e
          if (( rc_aur == 130 || rc_aur == 143 )); then
            exit "$rc_aur"
          elif (( rc_aur != 0 )); then
            aviso "pacote do AUR $pacote falhou (código $rc_aur); seguindo com os demais"
            printf 'falha_aur|%s\n' "$pacote" >>"$_mm_status_etapa3"
          elif (( ! simular )); then
            if f_aur="$(pacman -T "$pacote" 2>/dev/null)" && [[ -z "$f_aur" ]]; then
              printf 'feito|%s\n' "Pacote do AUR instalado: $pacote" >>"$_mm_status_etapa3"
            else
              aviso "pacote do AUR $pacote terminou com saída 0 mas não está instalado (recusado ou ignorado)"
              printf 'falha_aur|%s\n' "$pacote" >>"$_mm_status_etapa3"
            fi
          fi
        done
      else
        ok "nenhum pacote pendente no AUR"
      fi

      if ((${#ausentes[@]})); then
        aviso "não encontrados ou sem ajudante do AUR: ${ausentes[*]}"
        for pacote in "${ausentes[@]}"; do
          printf 'ausente|%s\n' "$pacote" >>"$_mm_status_etapa3"
        done
      fi
    )
    rc_sub=$?
    set -e

    mm_ler_status_etapa3
    if (( rc_sub == 130 || rc_sub == 143 )); then
      exit "$rc_sub"
    elif (( rc_sub != 0 )); then
      mm_morrer "etapa de programas pessoais falhou (código $rc_sub)"
    fi
  }

  mm_etapa4_instaladores() {
    mm_info "Etapa 4: instaladores do Core e do Shell"
    if (( simular )); then
      if [[ ! -e "$HOME/.zshrc" && ! -L "$HOME/.zshrc" ]]; then
        mm_info "[simulação] criaria $HOME/.zshrc vazio antes dos instaladores"
      fi
      if [[ -x "$core_dir/install.sh" ]]; then
        mm_info "simulando instalador do Core ($core_dir/install.sh)"
        mm_executar_sem_jangada JANGADA_SIMULAR=1 "$core_dir/install.sh" \
          || mm_morrer "simulação de $core_dir/install.sh falhou"
      elif [[ -d "$core_dir" ]]; then
        mm_aviso "o clone atual do Core ainda não traz install.sh; ele chega com a atualização"
        mm_info "[simulação] rodaria $core_dir/install.sh (Core primeiro)"
      else
        mm_aviso "sem clone local do Core em $core_dir: descrevendo a etapa 4"
        mm_info "[simulação] rodaria $core_dir/install.sh (Core primeiro)"
      fi
      if [[ -x "$shell_dir/install.sh" ]]; then
        mm_info "simulando instalador do Shell ($shell_dir/install.sh)"
        mm_executar_sem_jangada JANGADA_SIMULAR=1 "$shell_dir/install.sh" \
          || mm_morrer "simulação de $shell_dir/install.sh falhou"
      elif [[ -d "$shell_dir" ]]; then
        mm_aviso "o clone atual do Shell ainda não traz install.sh; ele chega com a atualização"
        mm_info "[simulação] rodaria $shell_dir/install.sh (Shell depois)"
      else
        mm_aviso "sem clone local do Shell em $shell_dir: descrevendo a etapa 4"
        mm_info "[simulação] rodaria $shell_dir/install.sh (Shell depois)"
      fi
      return 0
    fi

    [[ -x "$core_dir/install.sh" ]] || mm_morrer "instalador do Core ausente ou sem permissão em $core_dir/install.sh"
    [[ -x "$shell_dir/install.sh" ]] || mm_morrer "instalador do Shell ausente ou sem permissão em $shell_dir/install.sh"

    if [[ ! -e "$HOME/.zshrc" && ! -L "$HOME/.zshrc" ]]; then
      if ( set -C; : >"$HOME/.zshrc" ) 2>/dev/null; then
        mm_ok "criado $HOME/.zshrc vazio"
        _mm_feitos+=("Arquivo ~/.zshrc vazio criado antes da integração do shell")
      fi
    fi

    mm_info "executando instalador do Core ($core_dir/install.sh)"
    mm_executar_sem_jangada "$core_dir/install.sh" \
      || mm_morrer "falha em $core_dir/install.sh"
    if [[ -x "$HOME/.local/bin/jangada-update" ]]; then
      _mm_feitos+=("Core instalado ($core_dir/install.sh)")
    else
      mm_aviso "install.sh do Core terminou com 0 mas não criou $HOME/.local/bin/jangada-update"
      _mm_pendencias+=("Core: install.sh terminou sem instalar os comandos em ~/.local/bin; rode $core_dir/install.sh novamente")
    fi

    mm_info "executando instalador do Shell ($shell_dir/install.sh)"
    mm_executar_sem_jangada "$shell_dir/install.sh" \
      || mm_morrer "falha em $shell_dir/install.sh"
    local cfg_shell="${XDG_CONFIG_HOME:-$HOME/.config}/jangada/jangada.conf"
    if [[ -f "$cfg_shell" && -f "$HOME/.zshrc" ]] && grep -qF "# >>> jangada >>>" "$HOME/.zshrc"; then
      _mm_feitos+=("Shell instalado ($shell_dir/install.sh)")
    else
      mm_aviso "install.sh do Shell terminou com 0 mas parte da configuração esperada não foi criada"
      _mm_pendencias+=("Shell: install.sh terminou sem concluir toda a configuração esperada; confira com jangada-verificar")
    fi
  }

  mm_etapa5_clientes_ia() {
    mm_info "Etapa 5: clientes de IA (claude, codex e agy)"
    local cliente
    for cliente in claude codex agy; do
      if command -v "$cliente" >/dev/null 2>&1; then
        mm_ok "$cliente encontrado no PATH"
      else
        case "$cliente" in
          claude)
            mm_aviso "claude não encontrado; consulte a página oficial do Claude Code para instalar, faça login no terminal comum e rode ~/.local/share/jangada-core/install.sh 50"
            _mm_pendencias+=("Instalar claude pela página oficial do Claude Code, fazer login e rodar ~/.local/share/jangada-core/install.sh 50")
            ;;
          codex)
            mm_aviso "codex não encontrado; consulte a página oficial do Codex CLI para instalar, rode codex login no terminal comum e depois rode ~/.local/share/jangada-core/install.sh 50"
            _mm_pendencias+=("Instalar codex pela página oficial do Codex CLI, rodar codex login e depois rodar ~/.local/share/jangada-core/install.sh 50")
            ;;
          agy)
            mm_aviso "agy não encontrado; consulte a página oficial do Antigravity (agy) para instalar, faça login no terminal comum e rode ~/.local/share/jangada-core/install.sh 50"
            _mm_pendencias+=("Instalar agy pela página oficial do Antigravity, fazer login e rodar ~/.local/share/jangada-core/install.sh 50")
            ;;
        esac
      fi
    done
  }

  mm_etapa6_perfil() {
    mm_info "Etapa 6: preferências pessoais (jangada-perfil)"
    local cmd_perfil="$shell_dir/bin/jangada-perfil"
    local perfil_exib
    perfil_exib="$(mm_limpar_texto "$perfil_pasta")"

    if (( simular )) && [[ ! -d "$shell_dir" ]]; then
      mm_aviso "sem clone local em $shell_dir: descrevendo a etapa 6"
      mm_info "[simulação] conferiria $cmd_perfil e importaria de $perfil_exib se disponível"
      return 0
    fi

    if [[ ! -d "$shell_dir" ]]; then
      mm_morrer "clone do Shell não encontrado em $shell_dir; rode montar-maquina.sh sem --so-perfil primeiro"
    fi

    if (( so_perfil )); then
      mm_validar_clone_existente "$shell_dir" "Shell" "jangada"
    fi

    if [[ ! -x "$cmd_perfil" ]]; then
      if (( so_perfil && ! simular )); then
        mm_morrer "esta versão do Shell ainda não traz $cmd_perfil; não foi possível importar as preferências"
      fi
      mm_aviso "esta versão do Shell ainda não traz $cmd_perfil; etapa de preferências ignorada"
      _mm_pendencias+=("jangada-perfil ausente nesta versão do Shell")
      return 0
    fi

    if [[ ! -d "$perfil_pasta" ]]; then
      mm_aviso "pasta de perfil não encontrada em $perfil_exib"
      mm_info "configure o Google Drive com: rclone config"
      mm_info "depois de disponibilizar $perfil_exib, rode: bash montar-maquina.sh --so-perfil"
      if (( so_perfil && ! simular )); then
        mm_morrer "nenhuma preferência importada porque $perfil_exib não existe"
      fi
      _mm_pendencias+=("Preferências pessoais não importadas (pasta ausente: $perfil_exib); ligue o Drive com rclone config e rode --so-perfil")
      return 0
    fi

    if (( simular )); then
      mm_info "[simulação] executaria: $cmd_perfil importar $(printf '%q' "$perfil_exib")"
      return 0
    fi

    mm_info "importando preferências pessoais de $perfil_exib"
    mm_executar_sem_jangada "$cmd_perfil" importar "$perfil_pasta" \
      || mm_morrer "jangada-perfil importar falhou"
    _mm_feitos+=("Preferências pessoais processadas por jangada-perfil importar ($perfil_exib)")
  }

  if (( so_perfil )); then
    mm_etapa6_perfil
  else
    mm_etapa1_ambiente
    mm_etapa2_clones
    mm_etapa3_programas
    mm_etapa4_instaladores
    mm_etapa5_clientes_ia
    mm_etapa6_perfil
  fi

  mm_mostrar_resumo 0
  _mm_concluido=1
}

main "$@"
exit $?
}
