#!/usr/bin/env bash
# Testa a etapa 10 da instalação com pacman, sudo, paru e yay falsos: o qobine
# vai pelo ajudante do AUR, e a falta do pacote, do ajudante ou um erro dele
# avisa sem reprovar. Nada é instalado.
#
# Uso: testes/pacotes-opcionais.sh
set -uo pipefail
export LC_ALL=C.UTF-8
cd "$(dirname "$0")/.." || exit 1
repo="$PWD"
falhas=0
ok()    { printf 'ok    %s\n' "$*"; }
falha() { printf 'FALHA %s\n' "$*"; falhas=$((falhas + 1)); }
conferir() { local d="$1"; shift; if "$@"; then ok "$d"; else falha "$d"; fi; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export REGISTRO="$tmp/chamadas" INSTALADOS="$tmp/instalados"
mkdir -p "$tmp/base" "$tmp/aur" "$tmp/casa"

# PATH só com os falsos e o que a lib usa: o pacman e o yay da máquina ficam fora.
for c in bash sed awk cat grep; do ln -s "$(command -v "$c")" "$tmp/base/$c"; done
# Tudo o que não é o qobine já está instalado; ele, só depois do ajudante.
cat >"$tmp/base/pacman" <<'EOF'
#!/bin/sh
case "$1:$2" in
  -Qq:qobine) grep -qx qobine "$INSTALADOS" ;;
  -Qq:*) exit 0 ;;
  *) echo "pacman $*" >>"$REGISTRO"; exit 1 ;;
esac
EOF
printf '#!/bin/sh\necho "sudo $*" >>"$REGISTRO"\n' >"$tmp/base/sudo"
cat >"$tmp/aur/paru" <<'EOF'
#!/bin/sh
case "$1" in
  -Si) [ "$AUR" != sem-pacote ] ;;
  -S) echo "paru $*" >>"$REGISTRO"; [ "$AUR" != quebra ] && echo qobine >>"$INSTALADOS" ;;
esac
EOF
chmod +x "$tmp/base/pacman" "$tmp/base/sudo" "$tmp/aur/paru"

limpar() { : >"$REGISTRO"; : >"$INSTALADOS"; }
# A etapa como o install.sh a roda: com set -e, seguida de outra.
etapa() {
  local caminho="$1"; shift
  env -i PATH="$caminho" HOME="$tmp/casa" JANGADA_PATH="$repo" LC_ALL=C.UTF-8 \
    REGISTRO="$REGISTRO" INSTALADOS="$INSTALADOS" "$@" bash -c '
      set -euo pipefail
      source "$JANGADA_PATH/install/lib.sh"
      source "$JANGADA_PATH/install/10-pacotes.sh"
      echo "etapa seguinte"' >"$tmp/saida" 2>&1
}
seguiu() { grep -qx 'etapa seguinte' "$tmp/saida"; }
com="$tmp/base:$tmp/aur"

limpar
etapa "$com" AUR=certo
conferir "o qobine vai pelo ajudante do AUR, sem o pacman nem o sudo" [ "$(cat "$REGISTRO")" = "paru -S --needed qobine" ]
conferir "a instalação segue" seguiu
etapa "$com" AUR=certo
conferir "segunda rodada não instala de novo" [ "$(cat "$REGISTRO")" = "paru -S --needed qobine" ]
conferir "segunda rodada segue, sem aviso" bash -c 'grep -qx "etapa seguinte" "$1" && ! grep -q "!!" "$1"' _ "$tmp/saida"

limpar
etapa "$com" AUR=certo JANGADA_SIMULAR=1
conferir "simulação mostra o comando e não o roda" \
  bash -c 'grep -q "\[simulação\] paru -S --needed qobine" "$1" && [ ! -s "$2" ]' _ "$tmp/saida" "$REGISTRO"

for caso in "sem o pacote:sem-pacote:não encontrado pelo paru" "o ajudante falha:quebra:o paru falhou"; do
  IFS=: read -r descricao modo aviso <<<"$caso"
  limpar
  etapa "$com" AUR="$modo"
  conferir "$descricao: avisa" grep -q "qobine.*$aviso" "$tmp/saida"
  conferir "$descricao: a instalação segue" seguiu
done
limpar
etapa "$tmp/base" AUR=certo
conferir "sem ajudante: avisa" grep -q 'qobine não instalado: falta o paru ou o yay' "$tmp/saida"
conferir "sem ajudante: a instalação segue e nada é instalado" bash -c 'grep -qx "etapa seguinte" "$1" && [ ! -s "$2" ]' _ "$tmp/saida" "$REGISTRO"

if ((falhas)); then
  echo "--- última saída"; cat "$tmp/saida"
  echo "$falhas falha(s)"
  exit 1
fi
echo "tudo certo"
