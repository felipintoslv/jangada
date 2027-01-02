#!/usr/bin/env bash
# Testa montar-maquina.sh em HOME temporária e PATH fechado (sem rede e sem
# tocar na máquina real): máquina nova, atualização sem merge, recusa com saída
# 0, remoto inesperado, árvore suja, destino não git, clone interrompido,
# zotero-bin, falha oficial e AUR, Ctrl+C no meio dos pacotes, repetição,
# --sem-trabalho/--sem-midia, jangada-perfil com caminho com espaço e --so-perfil,
# --simular sem escrita, isolamento/sem terminal e arquivo cortado ao meio.
#
# Uso: testes/montar-maquina.sh
set -uo pipefail
export LC_ALL=C.UTF-8
cd "$(dirname "$0")/.." || exit 1
repo="$PWD"
script="$repo/montar-maquina.sh"

falhas=0
ok()    { printf 'ok    %s\n' "$*"; }
falha() { printf 'FALHA %s\n' "$*"; falhas=$((falhas + 1)); }
conferir() { local d="$1"; shift; if "$@"; then ok "$d"; else falha "$d"; fi; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# PATH fechado: só utilitários básicos listados + comandos falsos + pasta dinâmica do tmux.
util="$tmp/util"
falsos="$tmp/falsos"
bin_tmux="$tmp/bin-tmux"
tmux_molde="$tmp/tmux-molde"
mkdir -p "$util" "$falsos" "$bin_tmux"
printf '#!/usr/bin/env bash\nexit 0\n' >"$tmux_molde"
chmod +x "$tmux_molde"

for cmd in bash sh env sed awk grep cat cp mv rm mkdir mktemp dirname basename \
  realpath timeout tr head tail wc cut chmod touch ln readlink stat cmp date \
  sleep kill true false sort find sha256sum xargs python3 jq; do
  alvo="$(command -v "$cmd" 2>/dev/null || true)"
  [[ -n "$alvo" ]] && ln -sf "$alvo" "$util/$cmd"
done

git_real="$(command -v git)"
python_real="$(command -v python3)"
shellcheck_real="$(command -v shellcheck 2>/dev/null || true)"
[[ -n "$git_real" && -n "$python_real" ]] || { echo "git ou python3 ausente"; exit 1; }

# Remotos locais que simulam GitHub (Core, Shell) e AUR (yay).
remoto_core="$tmp/remoto-core"
remoto_shell="$tmp/remoto-shell"
remoto_yay="$tmp/remoto-yay"
mkdir -p "$remoto_core/bin" "$remoto_core/migrations" \
  "$remoto_shell/bin" "$remoto_shell/migrations" "$remoto_shell/install/pacotes" \
  "$remoto_yay"
printf 'pkgname=yay\npkgver=1\n' >"$remoto_yay/PKGBUILD"
# Migração do Core e migração do Shell (Core grava marcas na mesma pasta de migracoes).
printf '# migração do Core\n' >"$remoto_core/migrations/202610171200-ligar-hooks-e-skills-do-claude.sh"
printf '# migração do Shell\n' >"$remoto_shell/migrations/202609211500-hooks-sessao-claude.sh"

cp "$repo/install/lib.sh" "$remoto_shell/install/lib.sh"
cp "$repo/install/pacotes/pessoal-essenciais.txt" "$remoto_shell/install/pacotes/"
cp "$repo/install/pacotes/pessoal-trabalho.txt" "$remoto_shell/install/pacotes/"
cp "$repo/install/pacotes/pessoal-midia.txt" "$remoto_shell/install/pacotes/"

# Helper nos scripts falsos para gravar argumentos e variáveis JANGADA_*.
gravar_env_jangada='
jvars="$(env | grep "^JANGADA_" | sort | tr "\n" " " || true)"
tty_st="sem-tty"
[ -t 0 ] && tty_st="tty"
'

cat >"$remoto_core/install.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
$gravar_env_jangada
printf 'core-install args=[%s] tty=%s jvars=[%s]\n' "\$*" "\$tty_st" "\$jvars" >>"\$REGISTRO"
if [ "\${JANGADA_SIMULAR:-0}" != "1" ] && [ "\${TESTE_CORE_INSTALL_PARCIAL:-0}" != "1" ]; then
  mkdir -p "\$HOME/.local/bin" "\${XDG_STATE_HOME:-\$HOME/.local/state}/jangada/migracoes"
  printf '#!/usr/bin/env bash\n# gerado pelo jangada-core; não edite\nexit 0\n' >"\$HOME/.local/bin/jangada-update"
  chmod +x "\$HOME/.local/bin/jangada-update"
  : >"\${XDG_STATE_HOME:-\$HOME/.local/state}/jangada/migracoes/202610171200-ligar-hooks-e-skills-do-claude.sh"
fi
EOF

cat >"$remoto_shell/install.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
$gravar_env_jangada
zshrc_st="ausente"
[ -f "\$HOME/.zshrc" ] && zshrc_st="presente"
printf 'shell-install args=[%s] tty=%s zshrc=%s jvars=[%s]\n' "\$*" "\$tty_st" "\$zshrc_st" "\$jvars" >>"\$REGISTRO"
if [ "\${JANGADA_SIMULAR:-0}" != "1" ] && [ "\${TESTE_SHELL_INSTALL_PARCIAL:-0}" != "1" ]; then
  mkdir -p "\${XDG_CONFIG_HOME:-\$HOME/.config}/jangada" "\${XDG_STATE_HOME:-\$HOME/.local/state}/jangada/migracoes"
  : >"\${XDG_CONFIG_HOME:-\$HOME/.config}/jangada/jangada.conf"
  if [ -f "\$HOME/.zshrc" ] && ! grep -qF "# >>> jangada >>>" "\$HOME/.zshrc"; then
    printf '\n# >>> jangada >>>\n# <<< jangada <<<\n' >>"\$HOME/.zshrc"
  fi
  for _m in "\$HOME/.local/share/jangada"/migrations/*.sh; do
    [ -e "\$_m" ] || continue
    : >"\${XDG_STATE_HOME:-\$HOME/.local/state}/jangada/migracoes/\$(basename "\$_m")"
  done
fi
EOF

cat >"$remoto_core/bin/jangada-update" <<EOF
#!/usr/bin/env bash
set -euo pipefail
$gravar_env_jangada
printf 'core-update args=[%s] tty=%s jvars=[%s]\n' "\$*" "\$tty_st" "\$jvars" >>"\$REGISTRO"
if ! command -v tmux >/dev/null 2>&1; then
  echo "não foi possível conferir as sessões; nada atualizado" >&2
  exit 1
fi
modo="\${TESTE_UPDATE_MODO:-avancar}"
if [ "\$modo" = "recusar-erro" ]; then
  echo "atualização recusada pelo dono" >&2
  exit 1
fi
if [ "\$modo" = "sem-fetch-zero" ]; then
  echo "fetch falhou ou recusou antes do fetch (saída 0)"
  exit 0
fi
TESTE_GIT_INTERNO=1 git -C "\$HOME/.local/share/jangada-core" fetch --quiet origin
if [ "\$modo" = "recusar-zero" ]; then
  if [ "\$*" != "--so-core" ] && command -v jangada-sistema-update >/dev/null 2>&1; then
    jangada-sistema-update
  fi
  echo "atualização recusada (saída 0)"
  exit 0
fi
TESTE_GIT_INTERNO=1 git -C "\$HOME/.local/share/jangada-core" merge --ff-only --quiet origin/main
if [ "\$*" != "--so-core" ] && command -v jangada-sistema-update >/dev/null 2>&1; then
  jangada-sistema-update
fi
EOF

cat >"$remoto_shell/bin/jangada-sistema-update" <<EOF
#!/usr/bin/env bash
set -euo pipefail
$gravar_env_jangada
printf 'shell-update args=[%s] tty=%s jvars=[%s]\n' "\$*" "\$tty_st" "\$jvars" >>"\$REGISTRO"
modo="\${TESTE_UPDATE_MODO:-avancar}"
if [ "\$modo" = "recusar-erro" ]; then
  echo "atualização do shell recusada" >&2
  exit 1
fi
if [ "\$*" = "--somente-codigo" ]; then
  if ! command -v tmux >/dev/null 2>&1; then
    echo "não foi possível conferir as sessões; nada atualizado" >&2
    exit 1
  fi
  if [ "\${TESTE_SESSAO_ABERTA:-0}" = "1" ]; then
    echo "interrompa as sessões de agentes antes de atualizar; nada atualizado" >&2
    exit 1
  fi
fi
TESTE_GIT_INTERNO=1 git -C "\$HOME/.local/share/jangada" fetch --quiet origin
if [ "\$modo" = "recusar-zero" ]; then
  echo "shell não avançou (saída 0)"
  exit 0
fi
TESTE_GIT_INTERNO=1 git -C "\$HOME/.local/share/jangada" merge --ff-only --quiet origin/main
if [ "\$*" != "--somente-codigo" ]; then
  marca="\${XDG_STATE_HOME:-\$HOME/.local/state}/jangada/migracoes/202609211500-hooks-sessao-claude.sh"
  if [ ! -f "\$marca" ]; then
    echo "ERRO: migração 202609211500-hooks-sessao-claude.sh falhou (default/claude/hooks.json ausente)" >&2
    exit 1
  fi
fi
EOF

chmod +x "$remoto_core/install.sh" "$remoto_core/bin/jangada-update" \
  "$remoto_shell/install.sh" "$remoto_shell/bin/jangada-sistema-update"

git_setup() {
  local dir="$1" msg="$2"
  env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 \
    GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t \
    "$git_real" -C "$dir" init --quiet -b main
  env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 \
    GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t \
    "$git_real" -C "$dir" add -A
  env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 \
    GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t \
    "$git_real" -C "$dir" commit --quiet -m "$msg"
}

git_commit() {
  local dir="$1" msg="$2"
  env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 \
    GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_NAME=t \
    GIT_COMMITTER_EMAIL=t@t \
    "$git_real" -C "$dir" add -A
  env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 \
    GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t \
    "$git_real" -C "$dir" commit --quiet -m "$msg"
}

git_setup "$remoto_core" "feat(core): início"
git_setup "$remoto_shell" "feat(shell): início"
git_setup "$remoto_yay" "feat(yay): PKGBUILD falso"

# Comandos falsos no PATH fechado.
cat >"$falsos/git" <<'EOF'
#!/usr/bin/env bash
if [ "${TESTE_GIT_INTERNO:-0}" != "1" ]; then
  printf 'git %s\n' "$*" >>"$REGISTRO"
fi
if [ "${TESTE_REDE_CAIDA:-0}" = "1" ]; then
  for a in "$@"; do
    [ "$a" = "ls-remote" ] && exit 128
  done
fi
if [ "${TESTE_LS_REMOTE_ORIGIN_FALHA:-0}" = "1" ]; then
  tem_ls=0; tem_origin=0
  for a in "$@"; do
    [ "$a" = "ls-remote" ] && tem_ls=1
    [ "$a" = "origin" ] && tem_origin=1
  done
  [ "$tem_ls" = "1" ] && [ "$tem_origin" = "1" ] && exit 128
fi
if [ "${TESTE_CLONE_INTERROMPIDO:-0}" = "1" ]; then
  tem_clone=0; eh_yay=0
  for a in "$@"; do
    [ "$a" = "clone" ] && tem_clone=1
    case "$a" in *aur.archlinux.org/yay.git*) eh_yay=1 ;; esac
  done
  if [ "$tem_clone" = "1" ] && [ "$eh_yay" = "0" ]; then
    destino="${@: -1}"
    mkdir -p "$destino"
    echo "incompleto" >"$destino/parcial.tmp"
    exit 1
  fi
fi
usar_insteadof=0
for a in "$@"; do
  case "$a" in
    clone|fetch|ls-remote|pull) usar_insteadof=1 ;;
  esac
done
if [ "$usar_insteadof" = "1" ]; then
  exec env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$TESTE_GIT_REAL" \
    -c protocol.file.allow=always \
    -c "url.file://$TESTE_REMOTO_SHELL.insteadOf=https://github.com/felipintoslv/jangada.git" \
    -c "url.file://$TESTE_REMOTO_CORE.insteadOf=https://github.com/felipintoslv/jangada-core.git" \
    -c "url.file://$TESTE_REMOTO_YAY.insteadOf=https://aur.archlinux.org/yay.git" \
    "$@"
else
  exec env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$TESTE_GIT_REAL" "$@"
fi
EOF

cat >"$falsos/sudo" <<'EOF'
#!/usr/bin/env bash
printf 'sudo %s\n' "$*" >>"$REGISTRO"
if [ "${1:-}" = "-v" ]; then
  [ "${TESTE_SEM_SUDO:-0}" = "1" ] && exit 1
  exit 0
fi
exec "$@"
EOF

cat >"$falsos/pacman" <<'EOF'
#!/usr/bin/env bash
case "${1:-}" in
  -Qq)
    grep -qxF "${2:-}" "$INSTALADOS" 2>/dev/null
    ;;
  -T)
    shift
    faltando=0
    for dep in "$@"; do
      if grep -qxF "$dep" "$INSTALADOS" 2>/dev/null \
        || grep -qxF "$dep" "$PROVEDORES" 2>/dev/null; then
        continue
      fi
      printf '%s\n' "$dep"
      faltando=1
    done
    [ "$faltando" -eq 0 ] && exit 0
    exit 127
    ;;
  -Si)
    grep -qxF "${2:-}" "$PACOTES_OFICIAIS" 2>/dev/null
    ;;
  -Syu)
    printf 'pacman %s\n' "$*" >>"$REGISTRO"
    [ "${TESTE_SYU_FALHA:-0}" = "1" ] && exit 1
    exit 0
    ;;
  -S)
    printf 'pacman %s\n' "$*" >>"$REGISTRO"
    if [ "${TESTE_PREREQ_FALHA:-0}" = "1" ]; then
      echo "erro ao instalar pré-requisitos" >&2
      exit 1
    fi
    if [ "${TESTE_LOTE_OFICIAL_FALHA:-0}" = "1" ]; then
      exit 1
    fi
    for arg in "$@"; do
      case "$arg" in
        -*) ;;
        *)
          printf '%s\n' "$arg" >>"$INSTALADOS"
          if [ "$arg" = "tmux" ] && [ "${TESTE_PACMAN_SEM_BIN_TMUX:-0}" != "1" ] \
            && [ -n "${TESTE_TMUX_DEST:-}" ] && [ -n "${TESTE_TMUX_MOLDE:-}" ]; then
            mkdir -p "$TESTE_TMUX_DEST"
            cp "$TESTE_TMUX_MOLDE" "$TESTE_TMUX_DEST/tmux"
            chmod +x "$TESTE_TMUX_DEST/tmux"
          fi
          ;;
      esac
    done
    exit 0
    ;;
  *)
    printf 'pacman %s\n' "$*" >>"$REGISTRO"
    exit 0
    ;;
esac
EOF

cat >"$falsos/yay" <<'EOF'
#!/usr/bin/env bash
case "${1:-}" in
  -Si)
    grep -qxF "${2:-}" "$PACOTES_AUR" 2>/dev/null
    ;;
  -S)
    printf 'yay %s\n' "$*" >>"$REGISTRO"
    pkg="${@: -1}"
    if [ -n "${TESTE_CTRLC_PACOTE:-}" ] && [ "$pkg" = "$TESTE_CTRLC_PACOTE" ]; then
      printf 'PRONTO_CTRLC\n'
      sleep 20
      exit 0
    fi
    if grep -qxF "$pkg" "$AUR_QUEBRADOS" 2>/dev/null; then
      echo "erro ao compilar $pkg" >&2
      exit 1
    fi
    if [ -n "${TESTE_YAY_ZERO_SEM_INSTALAR:-}" ] && [ "$pkg" = "$TESTE_YAY_ZERO_SEM_INSTALAR" ]; then
      echo "instalação de $pkg ignorada pelo usuário"
      exit 0
    fi
    printf '%s\n' "$pkg" >>"$INSTALADOS"
    exit 0
    ;;
  *)
    printf 'yay %s\n' "$*" >>"$REGISTRO"
    exit 0
    ;;
esac
EOF

cat >"$falsos/mountpoint" <<'EOF'
#!/usr/bin/env bash
alvo="${@: -1}"
if [ -n "${TESTE_MOUNTPOINT:-}" ] && [ "$alvo" = "$TESTE_MOUNTPOINT" ]; then
  exit 0
fi
exit 1
EOF

cat >"$falsos/systemctl" <<'EOF'
#!/usr/bin/env bash
printf 'systemctl %s\n' "$*" >>"$REGISTRO"
if [ "${1:-}" = "is-enabled" ] && [ "${2:-}" = "display-manager.service" ]; then
  [ "${TESTE_DM_HABILITADO:-1}" = "1" ] && exit 0
  exit 1
fi
exit 1
EOF

cat >"$falsos/makepkg" <<'EOF'
#!/usr/bin/env bash
printf 'makepkg %s\n' "$*" >>"$REGISTRO"
modo="${TESTE_MAKEPKG_MODO:-ok}"
if [ "$modo" = "ctrlc" ]; then
  printf 'PRONTO_CTRLC_YAY\n'
  sleep 20
  exit 0
fi
if [ "$modo" = "falha" ]; then
  echo "erro ao compilar yay" >&2
  exit 1
fi
if [ "$modo" = "ok" ] && [ -n "${TESTE_YAY_DEST:-}" ] && [ -n "${TESTE_YAY_ORIGEM:-}" ]; then
  mkdir -p "$TESTE_YAY_DEST"
  cp "$TESTE_YAY_ORIGEM" "$TESTE_YAY_DEST/yay"
  chmod +x "$TESTE_YAY_DEST/yay"
fi
exit 0
EOF

cat >"$falsos/checkupdates" <<'EOF'
#!/usr/bin/env bash
printf 'checkupdates %s\n' "$*" >>"$REGISTRO"
case "${TESTE_CHECKUPDATES:-nada}" in
  nada) exit 2 ;;
  pendente)
    printf 'linux 6.12.1-1 -> 6.12.2-1\n'
    exit 0
    ;;
  erro) exit 1 ;;
  *) exit 2 ;;
esac
EOF

chmod +x "$falsos"/*

# Pastas de PATH alternativas para testar ausência de yay e de checkupdates.
falsos_sem_yay="$tmp/falsos-sem-yay"
falsos_sem_cu="$tmp/falsos-sem-cu"
mkdir -p "$falsos_sem_yay" "$falsos_sem_cu"
for f in "$falsos"/*; do
  bn="$(basename "$f")"
  [ "$bn" != "yay" ] && ln -sf "$f" "$falsos_sem_yay/$bn"
  [ "$bn" != "checkupdates" ] && ln -sf "$f" "$falsos_sem_cu/$bn"
done

# Catálogo fixo de pacotes oficiais e AUR correspondendo às listas pessoais.
PACOTES_OFICIAIS="$tmp/oficiais.txt"
PACOTES_AUR="$tmp/aur.txt"
cat >"$PACOTES_OFICIAIS" <<'EOF'
git
base-devel
python
jq
tmux
alacritty
yazi
neovim
zsh
zsh-autosuggestions
zsh-completions
zsh-history-substring-search
zsh-syntax-highlighting
starship
obsidian
rclone
github-cli
keepassxc
fcitx5
fcitx5-configtool
fcitx5-gtk
fcitx5-qt
nodejs
npm
sddm
r
gcc-fortran
gdal
geos
proj
udunits
pandoc-cli
texlive-basic
texlive-latex
texlive-latexrecommended
texlive-latexextra
texlive-fontsrecommended
texlive-fontsextra
texlive-mathscience
texlive-bibtexextra
texlive-binextra
texlive-xetex
texlive-luatex
texlive-langportuguese
biber
libreoffice-fresh
zotero
qgis
tesseract
tesseract-data-por
obs-studio
audacity
krita
EOF

cat >"$PACOTES_AUR" <<'EOF'
zen-browser-bin
stably-orca-bin
rstudio-desktop-bin
quarto-cli-bin
visual-studio-code-bin
qobine
spotify
termusic
EOF

# Runner em PTY via python3 -I: testa confirmação real em terminal e Ctrl+C.
runner_pty="$tmp/rodar_pty.py"
cat >"$runner_pty" <<'PY'
import os
import pty
import select
import subprocess
import sys
import time


def main():
    saida_arq = sys.argv[1]
    respostas = os.environ.get('TESTE_RESPOSTA_SYU', 's')
    resposta_yay = os.environ.get('TESTE_RESPOSTA_YAY', 'n')
    ctrlc_marca = os.environ.get('TESTE_ENVIAR_CTRLC_EM', '')
    cwd = os.environ.get('TESTE_CWD', os.getcwd())
    cmd = sys.argv[2:]

    master, slave = pty.openpty()
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            cwd=cwd,
            close_fds=True,
            start_new_session=True,
        )
    finally:
        os.close(slave)

    buf = bytearray()
    syu_respondido = False
    yay_respondido = False
    ctrlc_enviado = False
    prazo = time.monotonic() + 30.0

    try:
        while True:
            if time.monotonic() > prazo:
                proc.kill()
                break
            rlist, _, _ = select.select([master], [], [], 0.1)
            if rlist:
                try:
                    dados = os.read(master, 4096)
                except OSError:
                    dados = b''
                if not dados:
                    if proc.poll() is not None:
                        break
                    continue
                buf.extend(dados)
                texto = buf.decode('utf-8', errors='replace')
                if not yay_respondido and 'Compilar e instalar o yay do AUR?' in texto:
                    os.write(master, (resposta_yay + '\n').encode('utf-8'))
                    yay_respondido = True
                if not syu_respondido and 'pacman -Syu antes de instalar os pacotes?' in texto:
                    os.write(master, (respostas + '\n').encode('utf-8'))
                    syu_respondido = True
                if ctrlc_marca and not ctrlc_enviado and ctrlc_marca in texto:
                    os.write(master, b'\x03')
                    ctrlc_enviado = True
            elif proc.poll() is not None:
                # Drena o restante que ainda estiver no buffer.
                while True:
                    r2, _, _ = select.select([master], [], [], 0.05)
                    if not r2:
                        break
                    try:
                        d2 = os.read(master, 4096)
                    except OSError:
                        break
                    if not d2:
                        break
                    buf.extend(d2)
                break
    finally:
        os.close(master)

    rc = proc.wait()
    with open(saida_arq, 'wb') as f:
        f.write(buf)
    sys.exit(rc)


if __name__ == '__main__':
    main()
PY

PATH_FECHADO="$falsos:$bin_tmux:$util"
CLIENTES_DIR="$tmp/clientes"
mkdir -p "$CLIENTES_DIR"
for c in claude codex agy; do
  printf '#!/usr/bin/env bash\nexit 0\n' >"$CLIENTES_DIR/$c"
  chmod +x "$CLIENTES_DIR/$c"
done
HOME_T="$tmp/home"
TMPDIR_SIM="$tmp/tmpdir-sim"
REGISTRO="$tmp/registro"
INSTALADOS="$tmp/instalados"
PROVEDORES="$tmp/provedores"
AUR_QUEBRADOS="$tmp/aur_quebrados"
SAIDA="$tmp/saida"

preparar_ambiente() {
  rm -rf "$HOME_T" "$TMPDIR_SIM"
  mkdir -p "$HOME_T" "$TMPDIR_SIM"
  : >"$REGISTRO"
  printf 'git\nbase-devel\npython\njq\ntmux\n' >"$INSTALADOS"
  cp "$tmux_molde" "$bin_tmux/tmux"
  chmod +x "$bin_tmux/tmux"
  : >"$PROVEDORES"
  : >"$AUR_QUEBRADOS"
  : >"$SAIDA"
}

remover_tmux() {
  rm -f "$bin_tmux/tmux"
  grep -vxF 'tmux' "$INSTALADOS" >"$INSTALADOS.tmp" && mv "$INSTALADOS.tmp" "$INSTALADOS"
}

marcar_shell_instalado() {
  mkdir -p "$HOME_T/.local/state/jangada/migracoes"
  : >"$HOME_T/.local/state/jangada/migracoes/202609211500-hooks-sessao-claude.sh"
}

retrato_arvore() {
  local dir="$1"
  (
    cd "$dir" || exit 1
    find . -print0 | sort -z | while IFS= read -r -d '' p; do
      if [[ -f "$p" && ! -L "$p" ]]; then
        printf 'F %s %s %s\n' "$p" "$(stat -c '%s:%Y:%a' -- "$p")" "$(sha256sum -- "$p" | awk '{print $1}')"
      else
        printf 'D %s %s\n' "$p" "$(stat -c '%F:%a' -- "$p")"
      fi
    done
  )
}

rodar_pty() {
  local -a extra_env=()
  while (($# > 0)) && [[ "$1" == *=* ]]; do
    extra_env+=("$1")
    shift
  done
  env -i \
    HOME="$HOME_T" \
    TMPDIR="$TMPDIR_SIM" \
    PATH="$PATH_FECHADO" \
    LC_ALL=C.UTF-8 \
    TESTE_GIT_REAL="$git_real" \
    TESTE_REMOTO_SHELL="$remoto_shell" \
    TESTE_REMOTO_CORE="$remoto_core" \
    TESTE_REMOTO_YAY="$remoto_yay" \
    TESTE_TMUX_DEST="$bin_tmux" \
    TESTE_TMUX_MOLDE="$tmux_molde" \
    REGISTRO="$REGISTRO" \
    INSTALADOS="$INSTALADOS" \
    PROVEDORES="$PROVEDORES" \
    PACOTES_OFICIAIS="$PACOTES_OFICIAIS" \
    PACOTES_AUR="$PACOTES_AUR" \
    AUR_QUEBRADOS="$AUR_QUEBRADOS" \
    JANGADA_PATH=/poluido \
    JANGADA_CONFIG=/poluido \
    JANGADA_ESTADO=/poluido \
    JANGADA_EXTRA=poluido \
    "${extra_env[@]}" \
    "$python_real" -I "$runner_pty" "$SAIDA" bash "$script" "$@"
}

rodar_sem_tty() {
  local -a extra_env=()
  while (($# > 0)) && [[ "$1" == *=* ]]; do
    extra_env+=("$1")
    shift
  done
  env -i \
    HOME="$HOME_T" \
    TMPDIR="$TMPDIR_SIM" \
    PATH="$PATH_FECHADO" \
    LC_ALL=C.UTF-8 \
    TESTE_GIT_REAL="$git_real" \
    TESTE_REMOTO_SHELL="$remoto_shell" \
    TESTE_REMOTO_CORE="$remoto_core" \
    TESTE_REMOTO_YAY="$remoto_yay" \
    TESTE_TMUX_DEST="$bin_tmux" \
    TESTE_TMUX_MOLDE="$tmux_molde" \
    REGISTRO="$REGISTRO" \
    INSTALADOS="$INSTALADOS" \
    PROVEDORES="$PROVEDORES" \
    PACOTES_OFICIAIS="$PACOTES_OFICIAIS" \
    PACOTES_AUR="$PACOTES_AUR" \
    AUR_QUEBRADOS="$AUR_QUEBRADOS" \
    JANGADA_PATH=/poluido \
    JANGADA_CONFIG=/poluido \
    JANGADA_ESTADO=/poluido \
    "${extra_env[@]}" \
    bash "$script" "$@" </dev/null >"$SAIDA" 2>&1
}

echo "== 1. Sintaxe, shellcheck -x e arquivo cortado (meio e últimos 60 bytes)"
bash -n "$script"
conferir "sintaxe bash válida" test $? -eq 0
if [[ -n "$shellcheck_real" ]]; then
  "$shellcheck_real" -x -S warning "$script" >"$SAIDA" 2>&1
  conferir "shellcheck -x -S warning sem avisos em montar-maquina.sh" test $? -eq 0
fi
preparar_ambiente
tam_bytes="$(wc -c <"$script")"
cortes_ok=1
for frac in 25 50 75; do
  corte=$((tam_bytes * frac / 100))
  head -c "$corte" "$script" >"$tmp/cortado.sh"
  : >"$REGISTRO"
  env -i HOME="$HOME_T" TMPDIR="$TMPDIR_SIM" PATH="$PATH_FECHADO" REGISTRO="$REGISTRO" \
    bash "$tmp/cortado.sh" --simular </dev/null >"$SAIDA" 2>&1
  rc=$?
  if (( rc == 0 )) || [[ -s "$REGISTRO" ]]; then
    cortes_ok=0
    break
  fi
done
conferir "cortes em 25%, 50% e 75% falham sem chamar nenhum falso" test "$cortes_ok" -eq 1

cortes_fim_ok=1
# O último byte é só a quebra de linha final; cortar qualquer byte antes do `}`
# final precisa falhar com erro de sintaxe sem executar nada.
limite_fim=$((tam_bytes - 1))
inicio_fim=$((limite_fim - 60))
(( inicio_fim < 1 )) && inicio_fim=1
for ((corte = inicio_fim; corte < limite_fim; corte++)); do
  head -c "$corte" "$script" >"$tmp/cortado.sh"
  : >"$REGISTRO"
  env -i HOME="$HOME_T" TMPDIR="$TMPDIR_SIM" PATH="$PATH_FECHADO" REGISTRO="$REGISTRO" \
    bash "$tmp/cortado.sh" --simular </dev/null >"$SAIDA" 2>&1
  rc=$?
  if (( rc == 0 )) || [[ -s "$REGISTRO" ]]; then
    cortes_fim_ok=0
    break
  fi
done
conferir "todos os 60 últimos cortes antes do } final falham sem chamar nenhum falso" test "$cortes_fim_ok" -eq 1

echo "== 2. Isolamento e terminal obrigatório"
preparar_ambiente
rodar_pty JANGADA_ISOLADO=1; rc=$?
conferir "recusa rodar com JANGADA_ISOLADO=1 ($rc)" test "$rc" -ne 0
conferir "explica recusa do isolamento" grep -q 'isolamento de agentes' "$SAIDA"

rodar_pty TESTE_MOUNTPOINT=/tmp/.jangada-isolado; rc=$?
conferir "recusa com /tmp/.jangada-isolado montado ($rc)" test "$rc" -ne 0

rodar_pty TESTE_MOUNTPOINT=/tmp/.jangada-sem-autoridade; rc=$?
conferir "recusa com /tmp/.jangada-sem-autoridade montado ($rc)" test "$rc" -ne 0

rodar_sem_tty; rc=$?
conferir "recusa rodar sem terminal na entrada ($rc)" test "$rc" -ne 0
conferir "explica exigência de terminal" grep -q 'terminal interativo' "$SAIDA"

echo "== 3. --simular sem clones locais (sem escrita)"
preparar_ambiente
antes_home="$(retrato_arvore "$HOME_T")"
antes_tmp="$(retrato_arvore "$TMPDIR_SIM")"
rodar_sem_tty JANGADA_ISOLADO=1 --simular; rc=$?
conferir "--simular sem clones e sem terminal passa ($rc)" test "$rc" -eq 0
conferir "--simular descreve etapas sem clone local" grep -q 'sem clone local' "$SAIDA"
conferir "--simular não altera nada no HOME nem em TMPDIR" \
  bash -c '[ "$1" = "$2" ] && [ "$3" = "$4" ]' _ \
    "$antes_home" "$(retrato_arvore "$HOME_T")" "$antes_tmp" "$(retrato_arvore "$TMPDIR_SIM")"
conferir "--simular não executa git clone nem pacman -S nem yay -S" \
  bash -c '! grep -qE "^(git .*clone|pacman -S|yay -S)" "$1"' _ "$REGISTRO"

echo "== 4. Rede caída"
preparar_ambiente
rodar_pty TESTE_REDE_CAIDA=1; rc=$?
conferir "rede caída falha ($rc)" test "$rc" -ne 0
conferir "rede caída avisa sem acesso" grep -q 'sem acesso' "$SAIDA"
conferir "rede caída testa com git ls-remote" grep -q 'ls-remote' "$REGISTRO"
conferir "rede caída não cria clones" test ! -e "$HOME_T/.local/share/jangada"

echo "== 5. Máquina nova: clones, provides (pacman -T), zotero-bin, falha AUR, Core antes de Shell"
preparar_ambiente
echo "zotero-bin" >>"$INSTALADOS"
echo "nodejs-lts-jod" >>"$INSTALADOS"
echo "nodejs" >"$PROVEDORES"
echo "stably-orca-bin" >"$AUR_QUEBRADOS"
rodar_pty PATH="$PATH_FECHADO:$CLIENTES_DIR" TESTE_RESPOSTA_SYU=s --sem-midia; rc=$?
conferir "máquina nova conclui sem erro ($rc)" test "$rc" -eq 0
conferir "Core e Shell clonados" bash -c '[ -d "$1/.local/share/jangada-core/.git" ] && [ -d "$1/.local/share/jangada/.git" ]' _ "$HOME_T"
conferir "ofereceu e rodou pacman -Syu" grep -qx 'pacman -Syu' "$REGISTRO"
conferir "lote oficial instalado em uma única chamada pacman -S" test "$(grep -c '^pacman -S --needed --noconfirm ' "$REGISTRO")" -eq 1
conferir "pacote atendido por provides (nodejs via nodejs-lts-jod) não vai no lote oficial" \
  bash -c '! grep -qE "^pacman -S .*(^| )nodejs( |$)" "$1"' _ "$REGISTRO"
conferir "zotero pulado quando zotero-bin está instalado" \
  bash -c '! grep -qE "(^| )zotero( |$)" "$1" && grep -q "zotero pulado por conflito com zotero-bin" "$2"' _ "$REGISTRO" "$SAIDA"
conferir "zotero-bin não foi removido" grep -qx 'zotero-bin' "$INSTALADOS"
conferir "--sem-midia pulou spotify e qobine" bash -c '! grep -qE "yay -S.*(spotify|qobine)" "$1"' _ "$REGISTRO"
conferir "AUR instalado um a um" bash -c 'grep -qx "yay -S --needed zen-browser-bin" "$1" && grep -qx "yay -S --needed rstudio-desktop-bin" "$1"' _ "$REGISTRO"
conferir "falha de um pacote AUR registrada no resumo sem abortar" grep -q 'Pacotes do AUR com falha: stably-orca-bin' "$SAIDA"
conferir "Core install.sh rodou antes do Shell install.sh" \
  bash -c 'c="$(grep -n "^core-install " "$1" | head -n1 | cut -d: -f1)"; s="$(grep -n "^shell-install " "$1" | head -n1 | cut -d: -f1)"; [ -n "$c" ] && [ -n "$s" ] && [ "$c" -lt "$s" ]' _ "$REGISTRO"
conferir "arquivo .zshrc criado antes do install.sh do Shell" grep -q '^shell-install .*zshrc=presente' "$REGISTRO"
conferir "install.sh do Core sem JANGADA_* herdada" grep -q '^core-install .*jvars=\[\]' "$REGISTRO"
conferir "install.sh do Shell sem JANGADA_* herdada" grep -q '^shell-install .*jvars=\[\]' "$REGISTRO"
conferir "clone sem jangada-perfil avisa e segue" grep -q 'ainda não traz .*jangada-perfil' "$SAIDA"
conferir "cliente de IA já instalado não aparece em Concluído" bash -c '! grep -q "Cliente de IA já instalado" "$1"' _ "$SAIDA"
conferir "modo completo com pendências anuncia concluído com pendências" grep -q 'concluído com pendências' "$SAIDA"
conferir "resumo avisa que mudanças da sessão valem no próximo login" grep -q 'próximo login' "$SAIDA"

echo "== 6. Repetição e máquina com versões antigas (chama atualizador, sem merge)"
# Cria um commit novo no Core e no Shell remotos.
echo "v2" >"$remoto_core/novo-core.txt"
git_commit "$remoto_core" "feat(core): atualização"
echo "v2" >"$remoto_shell/novo-shell.txt"
git_commit "$remoto_shell" "feat(shell): atualização"
: >"$REGISTRO"
: >"$AUR_QUEBRADOS"
rodar_pty --sem-midia; rc=$?
conferir "repetição com atualização passa ($rc)" test "$rc" -eq 0
conferir "chama core/bin/jangada-update sem opções e sem JANGADA_*" \
  grep -q '^core-update args=\[\] tty=tty jvars=\[\]' "$REGISTRO"
conferir "script não chama git merge nem git reset diretamente" \
  bash -c '! grep -qE "^git .*(merge|reset)" "$1" && [ "$(grep -c "^core-update " "$1")" -eq 1 ]' _ "$REGISTRO"
conferir "não oferece pacman -Syu quando atualizador do sistema já rodou" \
  bash -c '! grep -qx "pacman -Syu" "$1"' _ "$REGISTRO"
conferir "reinstala só o AUR que falhou antes (stably-orca-bin)" \
  bash -c '[ "$(grep -c "^yay -S " "$1")" -eq 1 ] && grep -qx "yay -S --needed stably-orca-bin" "$1"' _ "$REGISTRO"
conferir "Core e Shell avançaram para o commit novo" \
  bash -c '[ -f "$1/.local/share/jangada-core/novo-core.txt" ] && [ -f "$1/.local/share/jangada/novo-shell.txt" ]' _ "$HOME_T"
conferir "clientes de IA ausentes orientam página oficial" \
  bash -c 'grep -q "página oficial do Claude Code" "$1" && grep -q "codex login" "$1"' _ "$SAIDA"

echo "== 7. Atualizador que sai com 0 sem avançar (com fetch, sem fetch e falha no ls-remote)"
echo "v3" >"$remoto_shell/v3.txt"
git_commit "$remoto_shell" "feat(shell): v3"
: >"$REGISTRO"
rodar_pty TESTE_UPDATE_MODO=sem-fetch-zero --sem-midia; rc=$?
conferir "atualizador saída 0 sem fetch (upstream local velho) é barrado pelo ls-remote ($rc)" test "$rc" -ne 0
conferir "explica diferença contra a origem" grep -q 'diferente da origem' "$SAIDA"
conferir "não instala pacotes nem roda install.sh após upstream velho" \
  bash -c '! grep -qE "^(pacman -S|yay -S|core-install|shell-install)" "$1"' _ "$REGISTRO"

: >"$REGISTRO"
rodar_pty TESTE_UPDATE_MODO=recusar-zero --sem-midia; rc=$?
conferir "atualizador saída 0 sem avançar é recusado ($rc)" test "$rc" -ne 0
conferir "explica que clone continuou atrás" grep -q 'continuou atrás do remoto' "$SAIDA"
conferir "não instala pacotes nem roda install.sh após recusa" \
  bash -c '! grep -qE "^(pacman -S|yay -S|core-install|shell-install)" "$1"' _ "$REGISTRO"

: >"$REGISTRO"
rodar_pty TESTE_UPDATE_MODO=avancar TESTE_LS_REMOTE_ORIGIN_FALHA=1 --sem-midia; rc=$?
conferir "ls-remote falhando após atualizador para com erro ($rc)" test "$rc" -ne 0
conferir "explica falha ao conferir origem" grep -q 'não foi possível conferir refs/heads/' "$SAIDA"

echo "== 8. --simular com clones presentes (sem nenhuma escrita em HOME/.git/TMPDIR e só JANGADA_SIMULAR=1)"
: >"$REGISTRO"
antes_inst="$(cat "$INSTALADOS")"
antes_home="$(retrato_arvore "$HOME_T")"
antes_tmp="$(retrato_arvore "$TMPDIR_SIM")"
rodar_sem_tty --simular --sem-trabalho --sem-midia; rc=$?
conferir "--simular com clones passa ($rc)" test "$rc" -eq 0
conferir "--simular passa apenas JANGADA_SIMULAR=1 para install.sh" \
  bash -c 'grep -q "^core-install .*jvars=\[JANGADA_SIMULAR=1 \]" "$1" && grep -q "^shell-install .*jvars=\[JANGADA_SIMULAR=1 \]" "$1"' _ "$REGISTRO"
conferir "--simular não instala nenhum pacote" test "$(cat "$INSTALADOS")" = "$antes_inst"
conferir "--simular com clones não grava nada em HOME (inclusive .git) nem em TMPDIR" \
  bash -c '[ "$1" = "$2" ] && [ "$3" = "$4" ]' _ \
    "$antes_home" "$(retrato_arvore "$HOME_T")" "$antes_tmp" "$(retrato_arvore "$TMPDIR_SIM")"

echo "== 9. Só Core presente (--so-core + clone Shell + Syu recusado) e Só Shell presente"
preparar_ambiente
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_core" "$HOME_T/.local/share/jangada-core"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada-core" \
  remote set-url origin "https://github.com/felipintoslv/jangada-core.git"
echo "v4-core" >"$remoto_core/v4.txt"
git_commit "$remoto_core" "feat(core): v4"
rodar_pty TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "só Core presente conclui ($rc)" test "$rc" -eq 0
conferir "só Core chama jangada-update --so-core" grep -q '^core-update args=\[--so-core\]' "$REGISTRO"
conferir "só Core clona o Shell" test -d "$HOME_T/.local/share/jangada/.git"
conferir "pacman -Syu recusado segue e avisa no resumo" \
  bash -c '! grep -qx "pacman -Syu" "$1" && grep -q "pacman -Syu foi recusado" "$2"' _ "$REGISTRO" "$SAIDA"

preparar_ambiente
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_shell" "$HOME_T/.local/share/jangada"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada" \
  remote set-url origin "https://github.com/felipintoslv/jangada.git"
marcar_shell_instalado
echo "v4-shell" >"$remoto_shell/v4.txt"
git_commit "$remoto_shell" "feat(shell): v4"
rodar_pty --sem-trabalho --sem-midia; rc=$?
conferir "só Shell presente (instalado) conclui ($rc)" test "$rc" -eq 0
conferir "só Shell clona Core e chama jangada-sistema-update" \
  bash -c '[ -d "$1/.local/share/jangada-core/.git" ] && grep -q "^shell-update args=\[\]" "$2"' _ "$HOME_T" "$REGISTRO"

echo "== 10. Remoto inesperado, árvore suja, destino não git e clone antigo sem atualizador"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada" \
  remote set-url origin "https://github.com/terceiro/jangada.git"
: >"$REGISTRO"
rodar_pty; rc=$?
conferir "remoto inesperado falha ($rc)" test "$rc" -ne 0
conferir "remoto inesperado explica motivo" grep -q 'remoto origin inesperado' "$SAIDA"

env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada" \
  remote set-url origin "https://github.com/felipintoslv/jangada.git"
echo "sujo" >"$HOME_T/.local/share/jangada/nao-rastreado.txt"
rodar_pty; rc=$?
conferir "árvore suja falha ($rc)" test "$rc" -ne 0
conferir "árvore suja explica motivo" grep -q 'árvore suja' "$SAIDA"
rm -f "$HOME_T/.local/share/jangada/nao-rastreado.txt"

rm -f "$HOME_T/.local/share/jangada-core/bin/jangada-update"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada-core" \
  add -A
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t \
  GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t \
  "$git_real" -C "$HOME_T/.local/share/jangada-core" commit --quiet -m "fix(teste): sem atualizador"
rodar_pty; rc=$?
conferir "clone antigo sem atualizador falha ($rc)" test "$rc" -ne 0
conferir "clone antigo sem atualizador explica motivo" grep -q 'atualizador ausente' "$SAIDA"

preparar_ambiente
mkdir -p "$HOME_T/.local/share/jangada"
echo "oi" >"$HOME_T/.local/share/jangada/arquivo.txt"
rodar_pty; rc=$?
conferir "destino existente que não é git falha ($rc)" test "$rc" -ne 0
conferir "destino não git explica motivo" grep -q 'não é um repositório git completo' "$SAIDA"

preparar_ambiente
mkdir -p "$HOME_T/.local/share/jangada"
printf 'gitdir: %s/.git\n' "$remoto_shell" >"$HOME_T/.local/share/jangada/.git"
rodar_pty; rc=$?
conferir "worktree (.git arquivo) é recusado ($rc)" test "$rc" -ne 0
conferir "worktree explica recusa" grep -q 'worktree ou link em .git recusado' "$SAIDA"

echo "== 11. Clone interrompido seguido de nova execução"
preparar_ambiente
mkdir -p "$HOME_T/.local/share/.jangada-core.tmp-alheia"
echo "preservar" >"$HOME_T/.local/share/.jangada-core.tmp-alheia/marca"
rodar_pty TESTE_CLONE_INTERROMPIDO=1 --sem-trabalho --sem-midia; rc=$?
conferir "clone interrompido falha ($rc)" test "$rc" -ne 0
conferir "clone interrompido não deixa destino parcial" test ! -e "$HOME_T/.local/share/jangada-core"
conferir "clone interrompido limpa só o temporário próprio" \
  bash -c '[ -f "$1/.local/share/.jangada-core.tmp-alheia/marca" ] && [ "$(find "$1/.local/share" -maxdepth 1 -name ".jangada-core.tmp-*" | wc -l)" -eq 1 ]' _ "$HOME_T"
rodar_pty TESTE_RESPOSTA_SYU=s --sem-trabalho --sem-midia; rc=$?
conferir "nova execução após clone interrompido conclui ($rc)" test "$rc" -eq 0

echo "== 12. Lote oficial falha e segue para AUR sem tentar um a um"
preparar_ambiente
rodar_pty TESTE_RESPOSTA_SYU=n TESTE_LOTE_OFICIAL_FALHA=1 --sem-trabalho --sem-midia; rc=$?
conferir "falha no lote oficial não aborta ($rc)" test "$rc" -eq 0
conferir "lote oficial tentado só uma vez" test "$(grep -c '^pacman -S ' "$REGISTRO")" -eq 1
conferir "falha do lote oficial aparece no resumo" grep -q 'Falha no lote oficial do pacman' "$SAIDA"
conferir "AUR rodou mesmo após falha do lote oficial" grep -qx 'yay -S --needed zen-browser-bin' "$REGISTRO"

echo "== 13. Ctrl+C no meio dos pacotes"
preparar_ambiente
rodar_pty TESTE_RESPOSTA_SYU=n TESTE_CTRLC_PACOTE=stably-orca-bin TESTE_ENVIAR_CTRLC_EM=PRONTO_CTRLC --sem-trabalho --sem-midia; rc=$?
conferir "Ctrl+C no meio dos pacotes encerra diferente de 0 ($rc)" test "$rc" -ne 0
conferir "Ctrl+C mostra resumo parcial com o que já foi feito" \
  bash -c 'grep -q "Resumo parcial" "$1" && grep -q "Pacote do AUR instalado: zen-browser-bin" "$1"' _ "$SAIDA"

echo "== 14. jangada-perfil falso, --perfil com espaço e --so-perfil"
: >"$REGISTRO"
rodar_pty --so-perfil; rc=$?
conferir "--so-perfil sem comando jangada-perfil falha ($rc)" test "$rc" -ne 0
conferir "--so-perfil sem comando explica motivo" grep -q 'ainda não traz .*jangada-perfil' "$SAIDA"

# Acrescenta jangada-perfil falso ao remoto do Shell e atualiza o clone limpo.
cat >"$remoto_shell/bin/jangada-perfil" <<EOF
#!/usr/bin/env bash
set -euo pipefail
$gravar_env_jangada
printf 'jangada-perfil argc=%d a1=[%s] a2=[%s] tty=%s jvars=[%s]\n' "\$#" "\${1:-}" "\${2:-}" "\$tty_st" "\$jvars" >>"\$REGISTRO"
EOF
chmod +x "$remoto_shell/bin/jangada-perfil"
git_commit "$remoto_shell" "feat(shell): adiciona jangada-perfil falso"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  -c "url.file://$remoto_shell.insteadOf=https://github.com/felipintoslv/jangada.git" \
  -C "$HOME_T/.local/share/jangada" pull --ff-only --quiet origin main

# --so-perfil também recusa clone com árvore suja antes de rodar jangada-perfil.
echo "sujo" >"$HOME_T/.local/share/jangada/sujo.txt"
: >"$REGISTRO"
rodar_pty --so-perfil; rc=$?
conferir "--so-perfil recusa clone com árvore suja ($rc)" test "$rc" -ne 0
conferir "--so-perfil sujo não chama jangada-perfil" bash -c '! grep -q "^jangada-perfil " "$1"' _ "$REGISTRO"
rm -f "$HOME_T/.local/share/jangada/sujo.txt"

: >"$REGISTRO"
rodar_pty --so-perfil; rc=$?
conferir "--so-perfil sem pasta falha e orienta rclone config ($rc)" \
  bash -c '[ "$1" -ne 0 ] && grep -q "rclone config" "$2" && grep -q -- "--so-perfil" "$2"' _ "$rc" "$SAIDA"

mkdir -p "$tmp/trabalho/minha pasta/com espaco"
: >"$REGISTRO"
rodar_pty TESTE_CWD="$tmp/trabalho" --so-perfil --perfil "minha pasta/com espaco"; rc=$?
conferir "--so-perfil com caminho relativo com espaço conclui ($rc)" test "$rc" -eq 0
esperado_perfil="$tmp/trabalho/minha pasta/com espaco"
conferir "caminho relativo com espaço chega absoluto ao jangada-perfil com tty e sem JANGADA_*" \
  grep -qxF "jangada-perfil argc=2 a1=[importar] a2=[$esperado_perfil] tty=tty jvars=[]" "$REGISTRO"
conferir "execução sem pendências anuncia concluído sem pendências" grep -q 'concluído sem pendências' "$SAIDA"

echo "== 15. --simular em clone antigo (sem listas pessoais/lib/install.sh) e pendência do install.sh 50"
remoto_antigo="$tmp/remoto-shell-antigo"
mkdir -p "$remoto_antigo/bin" "$remoto_antigo/install"
cp "$remoto_shell/bin/jangada-sistema-update" "$remoto_antigo/bin/"
cp "$repo/install/lib.sh" "$remoto_antigo/install/lib.sh"
git_setup "$remoto_antigo" "feat(shell): versão antiga sem listas pessoais nem install.sh"

preparar_ambiente
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_core" "$HOME_T/.local/share/jangada-core"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada-core" \
  remote set-url origin "https://github.com/felipintoslv/jangada-core.git"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_antigo" "$HOME_T/.local/share/jangada"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada" \
  remote set-url origin "https://github.com/felipintoslv/jangada.git"

# Commit posterior no remoto que traz as listas pessoais e o install.sh.
mkdir -p "$remoto_antigo/install/pacotes"
cp "$repo/install/pacotes/pessoal-essenciais.txt" "$remoto_antigo/install/pacotes/"
cp "$repo/install/pacotes/pessoal-trabalho.txt" "$remoto_antigo/install/pacotes/"
cp "$repo/install/pacotes/pessoal-midia.txt" "$remoto_antigo/install/pacotes/"
cp "$remoto_shell/install.sh" "$remoto_antigo/install.sh"
git_commit "$remoto_antigo" "feat(shell): adiciona listas pessoais e install.sh"

antes_home="$(retrato_arvore "$HOME_T")"
antes_tmp="$(retrato_arvore "$TMPDIR_SIM")"
rodar_sem_tty TESTE_REMOTO_SHELL="$remoto_antigo" --simular; rc=$?
conferir "--simular em clone antigo sem listas pessoais nem install.sh sai com 0 ($rc)" test "$rc" -eq 0
conferir "--simular avisa que lista pessoal ainda não está no clone antigo" \
  grep -q 'o clone atual ainda não traz pessoal-essenciais.txt; ela chega com a atualização' "$SAIDA"
conferir "--simular avisa que install.sh do Shell ainda não está no clone antigo" \
  grep -q 'o clone atual do Shell ainda não traz install.sh; ele chega com a atualização' "$SAIDA"
conferir "--simular em clone antigo chega até o resumo final" grep -q 'Etapa 7: resumo final' "$SAIDA"
conferir "--simular em clone antigo não altera HOME nem TMPDIR" \
  bash -c '[ "$1" = "$2" ] && [ "$3" = "$4" ]' _ \
    "$antes_home" "$(retrato_arvore "$HOME_T")" "$antes_tmp" "$(retrato_arvore "$TMPDIR_SIM")"
conferir "pendência dos clientes de IA instrui rodar install.sh 50 do Core" \
  bash -c 'grep -q "Instalar claude.*install\.sh 50" "$1" && grep -q "Instalar codex.*install\.sh 50" "$1" && grep -q "Instalar agy.*install\.sh 50" "$1"' _ "$SAIDA"

# Também cobre clone antigo sem install/lib.sh na simulação.
remoto_sem_lib="$tmp/remoto-shell-sem-lib"
mkdir -p "$remoto_sem_lib/bin"
cp "$remoto_shell/bin/jangada-sistema-update" "$remoto_sem_lib/bin/"
git_setup "$remoto_sem_lib" "feat(shell): versão muito antiga sem lib.sh"
rm -rf "$HOME_T/.local/share/jangada"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_sem_lib" "$HOME_T/.local/share/jangada"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada" \
  remote set-url origin "https://github.com/felipintoslv/jangada.git"
rodar_sem_tty TESTE_REMOTO_SHELL="$remoto_sem_lib" --simular; rc=$?
conferir "--simular em clone antigo sem install/lib.sh sai com 0 ($rc)" test "$rc" -eq 0
conferir "--simular avisa que install/lib.sh ainda não está no clone" \
  grep -q 'o clone atual ainda não traz install/lib.sh; ela chega com a atualização' "$SAIDA"

# Fora da simulação, lista ausente após atualização continua falhando com erro.
remoto_quebrado="$tmp/remoto-shell-sem-lista"
mkdir -p "$remoto_quebrado/bin" "$remoto_quebrado/install"
cp "$remoto_shell/bin/jangada-sistema-update" "$remoto_quebrado/bin/"
cp "$repo/install/lib.sh" "$remoto_quebrado/install/lib.sh"
cp "$remoto_shell/install.sh" "$remoto_quebrado/install.sh"
git_setup "$remoto_quebrado" "feat(shell): remoto sem listas pessoais"
preparar_ambiente
rodar_pty TESTE_REMOTO_SHELL="$remoto_quebrado" TESTE_RESPOSTA_SYU=n; rc=$?
conferir "fora da simulação, lista pessoal ausente continua falhando ($rc)" test "$rc" -ne 0
conferir "fora da simulação explica lista de pacotes ausente" grep -q 'lista de pacotes ausente' "$SAIDA"

echo "== 16. Interrupção após clones: retomada usa --somente-codigo, oferece -Syu e conclui"
preparar_ambiente
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_core" "$HOME_T/.local/share/jangada-core"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada-core" \
  remote set-url origin "https://github.com/felipintoslv/jangada-core.git"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_shell" "$HOME_T/.local/share/jangada"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada" \
  remote set-url origin "https://github.com/felipintoslv/jangada.git"
echo "avanco-pos-interrupcao" >"$remoto_shell/avanco-pos-interrupcao.txt"
git_commit "$remoto_shell" "feat(shell): avanço após interrupção antes do install.sh"
: >"$REGISTRO"
rodar_pty TESTE_RESPOSTA_SYU=s --sem-trabalho --sem-midia; rc=$?
conferir "retomada após clones (sem marca do Shell) conclui ($rc)" test "$rc" -eq 0
conferir "retomada sem marca chama --so-core e --somente-codigo" \
  bash -c 'grep -q "^core-update args=\[--so-core\]" "$1" && grep -q "^shell-update args=\[--somente-codigo\]" "$1"' _ "$REGISTRO"
conferir "retomada sem marca oferece e roda pacman -Syu e chega ao install.sh" \
  bash -c 'grep -qx "pacman -Syu" "$1" && grep -q "^shell-install " "$1"' _ "$REGISTRO"
conferir "Shell avançou para o novo commit e gravou marca do Shell" \
  bash -c '[ -f "$1/.local/share/jangada/avanco-pos-interrupcao.txt" ] && [ -f "$1/.local/state/jangada/migracoes/202609211500-hooks-sessao-claude.sh" ]' _ "$HOME_T"

# Execução posterior (agora com marca gravada) usa o atualizador completo com PATH do Shell.
echo "avanco-ja-instalado" >"$remoto_shell/avanco-ja-instalado.txt"
git_commit "$remoto_shell" "feat(shell): avanço com Shell já instalado"
: >"$REGISTRO"
rodar_pty --sem-trabalho --sem-midia; rc=$?
conferir "execução posterior com marca do Shell usa atualizador completo via PATH ($rc)" \
  bash -c '[ "$1" -eq 0 ] && grep -q "^core-update args=\[\]" "$2" && grep -q "^shell-update args=\[\]" "$2" && [ -f "$3/.local/share/jangada/avanco-ja-instalado.txt" ]' _ "$rc" "$REGISTRO" "$HOME_T"

echo "== 17. Construção do yay, sudo -v negado e pacman -Syu falhando"
preparar_ambiente
rodar_pty TESTE_SEM_SUDO=1; rc=$?
conferir "sudo -v negado falha ($rc)" test "$rc" -ne 0
conferir "sudo -v negado explica motivo" grep -q 'autenticar com sudo' "$SAIDA"

preparar_ambiente
rodar_pty TESTE_RESPOSTA_SYU=s TESTE_SYU_FALHA=1 --sem-trabalho --sem-midia; rc=$?
conferir "pacman -Syu falhando encerra diferente de 0 ($rc)" test "$rc" -ne 0
conferir "pacman -Syu falhando explica motivo" grep -q 'sudo pacman -Syu falhou' "$SAIDA"

# Sem yay: recusa de compilação.
preparar_ambiente
rodar_pty PATH="$falsos_sem_yay:$bin_tmux:$util" TESTE_RESPOSTA_YAY=n TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "sem yay e recusa conclui ($rc)" test "$rc" -eq 0
conferir "recusa do yay lista pacotes do AUR pendentes no resumo" \
  bash -c 'grep -q "Sem paru ou yay" "$1" && grep -q "zen-browser-bin" "$1"' _ "$SAIDA"

# Sem yay: aceite e makepkg instala yay em pasta já presente no PATH.
yay_dest="$tmp/bin-yay-instalado"
rm -rf "$yay_dest"; mkdir -p "$yay_dest"
preparar_ambiente
rodar_pty PATH="$yay_dest:$falsos_sem_yay:$bin_tmux:$util" \
  TESTE_RESPOSTA_YAY=s TESTE_MAKEPKG_MODO=ok TESTE_YAY_DEST="$yay_dest" TESTE_YAY_ORIGEM="$falsos/yay" \
  TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "compilação do yay com sucesso conclui ($rc)" test "$rc" -eq 0
conferir "makepkg -si foi chamado e yay usado na etapa 3" \
  bash -c 'grep -qx "makepkg -si" "$1" && grep -qx "yay -S --needed zen-browser-bin" "$1"' _ "$REGISTRO"
conferir "resumo registra yay compilado e instalado" grep -q 'yay compilado e instalado do AUR' "$SAIDA"

# Sem yay: aceite e makepkg falha -> segue com pendência.
preparar_ambiente
rodar_pty PATH="$falsos_sem_yay:$bin_tmux:$util" \
  TESTE_RESPOSTA_YAY=s TESTE_MAKEPKG_MODO=falha TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "makepkg falhando segue até o resumo ($rc)" test "$rc" -eq 0
conferir "makepkg falhando registra pendência no resumo" grep -q 'Instalação do yay falhou' "$SAIDA"

# Sem yay: aceite e Ctrl+C durante makepkg -> para e limpa pasta temporária.
preparar_ambiente
rodar_pty PATH="$falsos_sem_yay:$bin_tmux:$util" \
  TESTE_RESPOSTA_YAY=s TESTE_MAKEPKG_MODO=ctrlc TESTE_ENVIAR_CTRLC_EM=PRONTO_CTRLC_YAY \
  --sem-trabalho --sem-midia; rc=$?
conferir "Ctrl+C durante compilação do yay encerra diferente de 0 ($rc)" test "$rc" -ne 0
conferir "Ctrl+C durante compilação do yay não deixa pasta temporária em TMPDIR" \
  test -z "$(find "$TMPDIR_SIM" -mindepth 1)"

echo "== 18. display-manager.service (SDDM no resumo, sem habilitar)"
preparar_ambiente
rodar_pty TESTE_DM_HABILITADO=0 TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "sem display-manager habilitado conclui ($rc)" test "$rc" -eq 0
conferir "mostra sudo systemctl enable sddm.service no resumo" grep -q 'sudo systemctl enable sddm.service' "$SAIDA"
conferir "nunca executa systemctl enable" bash -c '! grep -q "^systemctl enable" "$1"' _ "$REGISTRO"

preparar_ambiente
rodar_pty TESTE_DM_HABILITADO=1 TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "com display-manager habilitado conclui ($rc)" test "$rc" -eq 0
conferir "não mostra sudo systemctl enable sddm.service quando já há gerenciador" \
  bash -c '! grep -q "sudo systemctl enable sddm.service" "$1"' _ "$SAIDA"

echo "== 19. checkupdates pós-atualizador (saída 2, saída 0 com pacotes, saída 1 e ausente)"
clonar_dois() {
  preparar_ambiente
  env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
    clone --quiet "file://$remoto_core" "$HOME_T/.local/share/jangada-core"
  env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada-core" \
    remote set-url origin "https://github.com/felipintoslv/jangada-core.git"
  env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
    clone --quiet "file://$remoto_shell" "$HOME_T/.local/share/jangada"
  env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada" \
    remote set-url origin "https://github.com/felipintoslv/jangada.git"
  marcar_shell_instalado
}

clonar_dois
rodar_pty TESTE_CHECKUPDATES=nada --sem-trabalho --sem-midia; rc=$?
conferir "checkupdates saída 2 (nada pendente) não oferece -Syu ($rc)" \
  bash -c '[ "$1" -eq 0 ] && ! grep -qx "pacman -Syu" "$2" && ! grep -q "sistema com atualizações pendentes" "$3"' _ "$rc" "$REGISTRO" "$SAIDA"

clonar_dois
mkdir -p "$HOME_T/GoogleDrive/Jangada-perfil"
rodar_pty PATH="$PATH_FECHADO:$CLIENTES_DIR" TESTE_CHECKUPDATES=pendente TESTE_RESPOSTA_SYU=s --sem-trabalho --sem-midia; rc=$?
conferir "checkupdates pendente + Syu aceito: roda -Syu, retira pendência e conclui sem pendências ($rc)" \
  bash -c '[ "$1" -eq 0 ] && grep -qx "pacman -Syu" "$2" && grep -q "concluído sem pendências" "$3" && ! grep -q "Pendente ou com falha:" "$3"' \
    _ "$rc" "$REGISTRO" "$SAIDA"

clonar_dois
mkdir -p "$HOME_T/GoogleDrive/Jangada-perfil"
rodar_pty PATH="$PATH_FECHADO:$CLIENTES_DIR" TESTE_CHECKUPDATES=pendente TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "checkupdates pendente + Syu recusado: registra uma única pendência e conclui com pendências ($rc)" \
  bash -c '[ "$1" -eq 0 ] && ! grep -qx "pacman -Syu" "$2" && grep -q "sistema com atualizações pendentes (pacman -Syu foi recusado)" "$3" && [ "$(sed -n "/^Pendente ou com falha:/,/^Passos manuais:/p" "$3" | grep -c "^  - ")" -eq 1 ] && grep -q "concluído com pendências" "$3"' \
    _ "$rc" "$REGISTRO" "$SAIDA"

clonar_dois
rodar_pty TESTE_CHECKUPDATES=erro --sem-trabalho --sem-midia; rc=$?
conferir "checkupdates saída 1 avisa que não deu para conferir e segue ($rc)" \
  bash -c '[ "$1" -eq 0 ] && grep -q "não foi possível conferir atualizações pendentes" "$2"' _ "$rc" "$SAIDA"

clonar_dois
rodar_pty PATH="$falsos_sem_cu:$bin_tmux:$util" --sem-trabalho --sem-midia; rc=$?
conferir "checkupdates ausente avisa e segue sem erro ($rc)" \
  bash -c '[ "$1" -eq 0 ] && grep -q "checkupdates não encontrado" "$2"' _ "$rc" "$SAIDA"

echo "== 20. Conferência pós-execução (yay sai 0 sem instalar; install.sh sai 0 parcial)"
preparar_ambiente
rodar_pty TESTE_RESPOSTA_SYU=n TESTE_YAY_ZERO_SEM_INSTALAR=zen-browser-bin \
  TESTE_CORE_INSTALL_PARCIAL=1 TESTE_SHELL_INSTALL_PARCIAL=1 --sem-trabalho --sem-midia; rc=$?
conferir "yay saída 0 sem instalar e install.sh parcial terminam com pendências ($rc)" test "$rc" -eq 0
conferir "yay saída 0 sem instalar não entra em Concluído e aparece como falha AUR" \
  bash -c '! grep -q "Pacote do AUR instalado: zen-browser-bin" "$1" && grep -q "Pacotes do AUR com falha: zen-browser-bin" "$1"' _ "$SAIDA"
conferir "install.sh parcial do Core não entra em Concluído e registra pendência" \
  bash -c '! grep -q "Core instalado (" "$1" && grep -q "Core: install.sh terminou sem instalar" "$1"' _ "$SAIDA"
conferir "install.sh parcial do Shell não entra em Concluído e registra pendência" \
  bash -c '! grep -q "Shell instalado (" "$1" && grep -q "Shell: install.sh terminou sem concluir" "$1"' _ "$SAIDA"

echo "== 21. Só marcas do Core na pasta: Shell não instalado; --simular, sessão ativa e só Shell sem marca"
# Simula interrupção entre install.sh do Core e do Shell (e até com jangada.conf criado mas sem etapa 90).
preparar_ambiente
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_core" "$HOME_T/.local/share/jangada-core"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada-core" \
  remote set-url origin "https://github.com/felipintoslv/jangada-core.git"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_shell" "$HOME_T/.local/share/jangada"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada" \
  remote set-url origin "https://github.com/felipintoslv/jangada.git"
mkdir -p "$HOME_T/.local/state/jangada/migracoes" "$HOME_T/.config/jangada"
: >"$HOME_T/.local/state/jangada/migracoes/202610171200-ligar-hooks-e-skills-do-claude.sh"
: >"$HOME_T/.config/jangada/jangada.conf"

# --simular descreve o ramo --so-core + --somente-codigo sem escrever nada.
antes_home="$(retrato_arvore "$HOME_T")"
antes_tmp="$(retrato_arvore "$TMPDIR_SIM")"
rodar_sem_tty --simular --sem-trabalho --sem-midia; rc=$?
conferir "--simular só com marcas do Core descreve --so-core e --somente-codigo ($rc)" \
  bash -c '[ "$1" -eq 0 ] && grep -q -- "--so-core" "$2" && grep -q -- "--somente-codigo" "$2"' _ "$rc" "$SAIDA"
conferir "--simular só com marcas do Core não escreve em HOME nem TMPDIR" \
  bash -c '[ "$1" = "$2" ] && [ "$3" = "$4" ]' _ \
    "$antes_home" "$(retrato_arvore "$HOME_T")" "$antes_tmp" "$(retrato_arvore "$TMPDIR_SIM")"

# Recusa do --somente-codigo por sessão ativa mostra a mensagem dele e para.
: >"$REGISTRO"
rodar_pty TESTE_SESSAO_ABERTA=1 --sem-trabalho --sem-midia; rc=$?
conferir "--somente-codigo recusado por sessão ativa para com erro e mostra mensagem ($rc)" \
  bash -c '[ "$1" -ne 0 ] && grep -q "interrompa as sessões de agentes" "$2"' _ "$rc" "$SAIDA"

# Retomada real só com marcas do Core e jangada.conf usa --somente-codigo, oferece -Syu e conclui.
: >"$REGISTRO"
rodar_pty TESTE_RESPOSTA_SYU=s --sem-trabalho --sem-midia; rc=$?
conferir "só marcas do Core + jangada.conf usa --so-core e --somente-codigo e conclui ($rc)" \
  bash -c '[ "$1" -eq 0 ] && grep -q "^core-update args=\[--so-core\]" "$2" && grep -q "^shell-update args=\[--somente-codigo\]" "$2" && grep -qx "pacman -Syu" "$2"' _ "$rc" "$REGISTRO"

# Só o Shell presente sem marca do Shell: clona Core e chama --somente-codigo + oferece -Syu.
preparar_ambiente
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_shell" "$HOME_T/.local/share/jangada"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada" \
  remote set-url origin "https://github.com/felipintoslv/jangada.git"
mkdir -p "$HOME_T/.local/state/jangada/migracoes"
: >"$HOME_T/.local/state/jangada/migracoes/202610171200-ligar-hooks-e-skills-do-claude.sh"
rodar_pty TESTE_RESPOSTA_SYU=s --sem-trabalho --sem-midia; rc=$?
conferir "só Shell sem marca do Shell clona Core, chama --somente-codigo e oferece -Syu ($rc)" \
  bash -c '[ "$1" -eq 0 ] && [ -d "$2/.local/share/jangada-core/.git" ] && grep -q "^shell-update args=\[--somente-codigo\]" "$3" && grep -qx "pacman -Syu" "$3"' _ "$rc" "$HOME_T" "$REGISTRO"

echo "== 22. Pré-requisitos python, jq e tmux + retomada após cada ponto de interrupção"
# Arch só com grupo base (sem python, jq nem tmux).
preparar_ambiente
remover_tmux
printf 'git\nbase-devel\n' >"$INSTALADOS"
rodar_pty TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "etapa 1 instala python, jq e tmux quando faltam ($rc)" \
  bash -c '[ "$1" -eq 0 ] && grep -qx "pacman -S --needed --noconfirm python jq tmux" "$2" && grep -qx "python" "$3" && grep -qx "jq" "$3" && grep -qx "tmux" "$3"' _ "$rc" "$REGISTRO" "$INSTALADOS"

# Sem tmux e com os dois clones já presentes (sem marca do Shell): instala tmux antes do atualizador e chega ao install.sh.
preparar_ambiente
remover_tmux
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_core" "$HOME_T/.local/share/jangada-core"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada-core" \
  remote set-url origin "https://github.com/felipintoslv/jangada-core.git"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_shell" "$HOME_T/.local/share/jangada"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada" \
  remote set-url origin "https://github.com/felipintoslv/jangada.git"
rodar_pty TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "dois clones presentes sem tmux: etapa 1 instala tmux antes do atualizador e chega ao install.sh ($rc)" \
  bash -c '[ "$1" -eq 0 ] && p="$(grep -n "^pacman -S --needed --noconfirm tmux$" "$2" | head -n1 | cut -d: -f1)" && u="$(grep -n "^core-update " "$2" | head -n1 | cut -d: -f1)" && [ -n "$p" ] && [ -n "$u" ] && [ "$p" -lt "$u" ] && grep -q "^shell-install " "$2"' _ "$rc" "$REGISTRO"

# Só Core presente sem tmux: etapa 1 instala tmux antes de jangada-update --so-core e conclui.
preparar_ambiente
remover_tmux
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_core" "$HOME_T/.local/share/jangada-core"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada-core" \
  remote set-url origin "https://github.com/felipintoslv/jangada-core.git"
rodar_pty TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "só Core presente sem tmux: instala tmux antes de --so-core e conclui ($rc)" \
  bash -c '[ "$1" -eq 0 ] && grep -qx "pacman -S --needed --noconfirm tmux" "$2" && grep -q "^core-update args=\[--so-core\]" "$2" && grep -q "^shell-install " "$2"' _ "$rc" "$REGISTRO"

# Só Shell presente sem tmux (sem marca do Shell): etapa 1 instala tmux antes de --somente-codigo e conclui.
preparar_ambiente
remover_tmux
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_shell" "$HOME_T/.local/share/jangada"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada" \
  remote set-url origin "https://github.com/felipintoslv/jangada.git"
rodar_pty TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "só Shell presente sem tmux: instala tmux antes de --somente-codigo e conclui ($rc)" \
  bash -c '[ "$1" -eq 0 ] && grep -qx "pacman -S --needed --noconfirm tmux" "$2" && grep -q "^shell-update args=\[--somente-codigo\]" "$2" && grep -q "^shell-install " "$2"' _ "$rc" "$REGISTRO"

# Falha do pacman ao instalar tmux (pré-requisito): para com mensagem clara, sem chamar atualizador.
preparar_ambiente
remover_tmux
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_core" "$HOME_T/.local/share/jangada-core"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada-core" \
  remote set-url origin "https://github.com/felipintoslv/jangada-core.git"
rodar_pty TESTE_PREREQ_FALHA=1 --sem-trabalho --sem-midia; rc=$?
conferir "falha do pacman nos pré-requisitos (tmux ausente) para sem chamar atualizador ($rc)" \
  bash -c '[ "$1" -ne 0 ] && grep -q "falha ao instalar tmux" "$2" && ! grep -qE "^(core-update|shell-update) " "$3"' _ "$rc" "$SAIDA" "$REGISTRO"

# pacman -S sai com 0 mas tmux não aparece no PATH: para com mensagem clara, sem chamar atualizador.
: >"$REGISTRO"
rodar_pty TESTE_PACMAN_SEM_BIN_TMUX=1 --sem-trabalho --sem-midia; rc=$?
conferir "pacman -S 0 sem colocar tmux no PATH para sem chamar atualizador ($rc)" \
  bash -c '[ "$1" -ne 0 ] && grep -q "tmux continua indisponível no PATH" "$2" && ! grep -qE "^(core-update|shell-update) " "$3"' _ "$rc" "$SAIDA" "$REGISTRO"

# Ponto A: interrompido logo depois de compilar yay (antes dos clones) -> retomada conclui.
yay_dest2="$tmp/bin-yay-retomada"
rm -rf "$yay_dest2"; mkdir -p "$yay_dest2"
preparar_ambiente
rodar_pty PATH="$yay_dest2:$falsos_sem_yay:$bin_tmux:$util" \
  TESTE_RESPOSTA_YAY=s TESTE_MAKEPKG_MODO=ok TESTE_YAY_DEST="$yay_dest2" TESTE_YAY_ORIGEM="$falsos/yay" \
  TESTE_CLONE_INTERROMPIDO=1 --sem-trabalho --sem-midia; rc=$?
conferir "ponto A (após yay, falha no clone) sai != 0 com yay já instalado ($rc)" \
  bash -c '[ "$1" -ne 0 ] && [ -x "$2/yay" ]' _ "$rc" "$yay_dest2"
: >"$REGISTRO"
rodar_pty PATH="$yay_dest2:$falsos_sem_yay:$bin_tmux:$util" TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "retomada do ponto A usa yay existente e conclui ($rc)" \
  bash -c '[ "$1" -eq 0 ] && ! grep -q "^makepkg " "$2" && grep -qx "yay -S --needed zen-browser-bin" "$2"' _ "$rc" "$REGISTRO"

# Ponto B: interrompido entre os dois clones (Core clonado, Shell ausente) -> retomada conclui.
preparar_ambiente
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -c protocol.file.allow=always \
  clone --quiet "file://$remoto_core" "$HOME_T/.local/share/jangada-core"
env GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "$git_real" -C "$HOME_T/.local/share/jangada-core" \
  remote set-url origin "https://github.com/felipintoslv/jangada-core.git"
rodar_pty TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "retomada do ponto B (entre clones) atualiza Core, clona Shell e conclui ($rc)" \
  bash -c '[ "$1" -eq 0 ] && [ -d "$2/.local/share/jangada/.git" ] && grep -q "^shell-install " "$3"' _ "$rc" "$HOME_T" "$REGISTRO"

# Ponto D: interrompido por Ctrl+C no meio dos pacotes do AUR -> retomada pula o já instalado e conclui.
preparar_ambiente
rodar_pty TESTE_RESPOSTA_SYU=n TESTE_CTRLC_PACOTE=stably-orca-bin TESTE_ENVIAR_CTRLC_EM=PRONTO_CTRLC --sem-trabalho --sem-midia; rc=$?
conferir "ponto D (Ctrl+C no meio dos pacotes) interrompe após zen-browser-bin ($rc)" \
  bash -c '[ "$1" -ne 0 ] && grep -qx "zen-browser-bin" "$2"' _ "$rc" "$INSTALADOS"
: >"$REGISTRO"
rodar_pty TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "retomada do ponto D usa --somente-codigo, pula zen-browser-bin e conclui ($rc)" \
  bash -c '[ "$1" -eq 0 ] && grep -q "^shell-update args=\[--somente-codigo\]" "$2" && ! grep -qx "yay -S --needed zen-browser-bin" "$2" && grep -qx "yay -S --needed stably-orca-bin" "$2" && grep -q "^shell-install " "$2"' _ "$rc" "$REGISTRO"

# Ponto F: interrompido no meio do install.sh do Shell (etapas 30/40 rodaram, etapa 90 não) -> retomada conclui.
preparar_ambiente
rodar_pty TESTE_RESPOSTA_SYU=n TESTE_SHELL_INSTALL_PARCIAL=1 --sem-trabalho --sem-midia; rc=$?
mkdir -p "$HOME_T/.config/jangada"
: >"$HOME_T/.config/jangada/jangada.conf"
printf '\n# >>> jangada >>>\n# <<< jangada <<<\n' >>"$HOME_T/.zshrc"
: >"$REGISTRO"
rodar_pty TESTE_RESPOSTA_SYU=n --sem-trabalho --sem-midia; rc=$?
conferir "retomada do ponto F (meio do install.sh do Shell, sem etapa 90) usa --somente-codigo e grava marca ($rc)" \
  bash -c '[ "$1" -eq 0 ] && grep -q "^shell-update args=\[--somente-codigo\]" "$2" && [ -f "$3/.local/state/jangada/migracoes/202609211500-hooks-sessao-claude.sh" ]' _ "$rc" "$REGISTRO" "$HOME_T"

if ((falhas)); then
  echo "--- última saída"
  cat "$SAIDA"
  echo "$falhas falha(s)"
  exit 1
fi
echo "montar-maquina: tudo certo"
