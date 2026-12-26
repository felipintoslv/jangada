#!/usr/bin/env bash
# Testa o jangada-qobine e a entrada dele no lançador, com qobine-gtk, busctl e
# hyprctl falsos: janela aberta, nome D-Bus em uso com e sem Activate, nome
# livre, duas chamadas seguidas, D-Bus mudo e qobine ausente. Confere também a
# XDG_DATA_DIRS que a sessão monta e a que a barra recebe.
#
# Uso: testes/qobine.sh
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
nome=io.github.sofusa.qobine
falsos="$tmp/falsos"
mkdir -p "$falsos" "$tmp/casa"
export FALSOS="$tmp"
# A trava é o arquivo do comando: com o do repositório, outro teste ao mesmo
# tempo, ou um clique de verdade, mudaria o resultado.
mkdir "$tmp/bin"
cp bin/jangada-qobine bin/jangada-shell-config "$tmp/bin/"

# PATH só com os falsos e o que o comando usa: o qobine-gtk da máquina e o
# D-Bus da sessão em uso nunca são chamados.
for c in bash env dirname jq timeout flock setsid sleep cat rm touch; do
  ln -s "$(command -v "$c")" "$falsos/$c"
done
cat >"$falsos/hyprctl" <<'EOF'
#!/bin/sh
echo "hyprctl $*" >>"$FALSOS/chamadas"
[ "$1" = clients ] && cat "$FALSOS/clientes"
exit 0
EOF
# O nome D-Bus tem dono quando existe o arquivo "dono".
cat >"$falsos/busctl" <<'EOF'
#!/bin/sh
case "$*" in
  *"--auto-start=no --timeout=1 call "*) ;;
  *) echo "sem prazo ou iniciando serviço: $*" >>"$FALSOS/chamadas" ;;
esac
[ -e "$FALSOS/mudo" ] && exit 1
tudo="$*"
case "$*" in
  *NameHasOwner*) if [ -e "$FALSOS/dono" ]; then echo "b true"; else echo "b false"; fi ;;
  *Activate*) echo "${tudo#* call }" >>"$FALSOS/chamadas"; [ ! -e "$FALSOS/recusa" ] ;;
esac
EOF
# Como o de verdade, demora a ter o nome.
cat >"$falsos/qobine-gtk" <<'EOF'
#!/bin/sh
echo "qobine-gtk $*" >>"$FALSOS/chamadas"
sleep 0.6
touch "$FALSOS/dono"
EOF
printf '#!/bin/sh\necho "aviso" >>"$FALSOS/avisos"\n' >"$falsos/notify-send"
chmod +x "$falsos"/{hyprctl,busctl,qobine-gtk,notify-send}

preparar() { rm -f "$tmp"/{chamadas,avisos,dono,mudo,recusa}; echo '[]' >"$tmp/clientes"; : >"$tmp/chamadas"; }
rodar() {
  env -i PATH="$falsos" HOME="$tmp/casa" FALSOS="$tmp" JANGADA_PATH="$repo" LC_ALL=C.UTF-8 \
    "$tmp/bin/jangada-qobine" "$@" >"$tmp/saida" 2>&1
}
feitos() { grep -v '^hyprctl clients -j$' "$tmp/chamadas"; }
ativou="$nome /io/github/sofusa/qobine org.freedesktop.Application Activate a{sv} 0"

echo "== jangada-qobine"
preparar; touch "$tmp/dono"
printf '[{"class":"outra","address":"0x1"},{"class":"%s","address":"0x2"}]\n' "$nome" >"$tmp/clientes"
rodar; rc=$?
conferir "com janela: foca e termina bem ($rc)" test "$rc" -eq 0
conferir "com janela: nem Activate nem qobine-gtk" \
  [ "$(feitos)" = 'hyprctl dispatch hl.dsp.focus({ window = "address:0x2" })' ]

preparar; touch "$tmp/dono"
rodar; rc=$?
conferir "nome em uso: só o Activate ($rc)" [ "$rc:$(feitos)" = "0:$ativou" ]
rodar
conferir "nome em uso: o Activate pode repetir" [ "$(feitos)" = "$ativou"$'\n'"$ativou" ]

preparar; touch "$tmp/dono" "$tmp/recusa"
rodar; rc=$?
conferir "Activate falhou: não abre outro ($rc)" [ "$rc:$(feitos)" = "1:$ativou" ]
conferir "Activate falhou: avisa" test -s "$tmp/avisos"

preparar
rodar; rc=$?
conferir "nome livre: abre o qobine-gtk ($rc)" [ "$rc:$(feitos)" = "0:qobine-gtk " ]
conferir "nome livre: espera o qobine ter o nome" test -e "$tmp/dono"

preparar
rodar & primeira=$!
sleep 0.2
rodar; rc=$?
wait "$primeira"
conferir "duas chamadas seguidas abrem um qobine-gtk só ($rc)" [ "$rc:$(feitos)" = "0:qobine-gtk " ]

preparar; touch "$tmp/mudo"
rodar; rc=$?
conferir "D-Bus mudo: nada é aberto e avisa ($rc)" [ "$rc:$(feitos):$(cat "$tmp/avisos")" = "1::aviso" ]

preparar; mv "$falsos/qobine-gtk" "$tmp/guardado"
rodar; rc=$?
conferir "sem o qobine-gtk: avisa e reprova ($rc)" [ "$rc:$(feitos):$(cat "$tmp/avisos")" = "1::aviso" ]
mv "$tmp/guardado" "$falsos/qobine-gtk"
rodar --outra; rc=$?
conferir "argumento é recusado" test "$rc" -eq 1

echo "== entrada no lançador"
entrada="default/aplicativos/applications/$nome.desktop"
conferir "Exec chama o jangada-qobine, que existe" \
  bash -c 'grep -qx "Exec=jangada-qobine" "$1" && test -x bin/jangada-qobine' _ "$entrada"
conferir "some sem o qobine-gtk" grep -qx 'TryExec=qobine-gtk' "$entrada"
conferir "sem DBusActivatable" bash -c '! grep -q DBusActivatable "$1"' _ "$entrada"
if command -v desktop-file-validate >/dev/null; then
  conferir "formato da entrada" desktop-file-validate "$entrada"
fi

lua_bin="$(command -v lua5.4 || command -v lua || true)"
if [[ -n "$lua_bin" ]]; then
  # O que a sessão põe em XDG_DATA_DIRS, com o valor de antes no primeiro argumento.
  montar() {
    "$lua_bin" - "$1" "${2:-/copia}" <<'EOF'
local antes, copia = arg[1], arg[2]
os.getenv = function() if antes ~= "ausente" then return antes end end
j = { path = copia, config = "/config" }
hl = { env = function(k, v) if k == "XDG_DATA_DIRS" then io.write(v) end end }
dofile("hyprland/ambiente.lua")
EOF
  }
  propria=/copia/default/aplicativos
  for antes in ausente ""; do
    conferir "XDG_DATA_DIRS ${antes:-vazia}: as pastas padrão continuam" \
      [ "$(montar "$antes")" = "/usr/local/share:/usr/share:$propria" ]
  done
  conferir "valores de antes ficam, na ordem, e a pasta do jangada vem depois" \
    [ "$(montar "/casa/flatpak:/usr/share")" = "/casa/flatpak:/usr/share:$propria" ]
  conferir "recarregar não repete a pasta" \
    [ "$(montar "/usr/share:$propria")" = "/usr/share:$propria" ]
  conferir "pasta parecida não conta como a do jangada" \
    [ "$(montar "/outra$propria")" = "/outra$propria:$propria" ]
  conferir "cópia num caminho com dois-pontos não quebra a lista" \
    [ "$(montar /usr/share /a:b)" = "/usr/share" ]

  printf '#!/bin/sh\nexit 1\n' >"$tmp/pgrep"
  printf '#!/bin/sh\nprintf "%%s" "$XDG_DATA_DIRS" >"$FALSOS/dados"\n' >"$tmp/waybar"
  chmod +x "$tmp/pgrep" "$tmp/waybar"
  PATH="$tmp:$PATH" HOME="$tmp/casa" XDG_CONFIG_HOME="$tmp/config" XDG_STATE_HOME="$tmp/estado" \
    XDG_DATA_DIRS="$(montar ausente "$repo")" JANGADA_PATH="$repo" bin/jangada-barra >"$tmp/saida" 2>&1
  conferir "a barra mantém a lista e só acrescenta os ícones dela" \
    [ "$(cat "$tmp/dados")" = "/usr/local/share:$tmp/estado/jangada/waybar/icones:/usr/share:$repo/default/aplicativos" ]
else
  echo "lua ausente; XDG_DATA_DIRS não conferida"
fi

if ((falhas)); then
  echo "--- última saída"; cat "$tmp/saida"
  echo "$falhas falha(s)"
  exit 1
fi
echo "tudo certo"
