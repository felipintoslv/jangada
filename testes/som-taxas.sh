#!/usr/bin/env bash
# Testa o jangada-som-taxas com um pw-metadata falso: lista de fábrica, lista
# pessoal, PipeWire ausente, lento ou preso, e a opção que desliga. O PipeWire
# da sessão em uso nunca é chamado.
#
# Uso: testes/som-taxas.sh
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
mkdir -p "$tmp/com" "$tmp/sem" "$tmp/casa"
for c in bash dirname timeout sleep sed cat; do ln -s "$(command -v "$c")" "$tmp/sem/$c"; done
# Imita a saída do pw-metadata 1.6. "valor" guarda a lista; "falta" conta as
# consultas que ainda falham, como com o PipeWire subindo.
cat >"$tmp/com/pw-metadata" <<'EOF'
#!/bin/bash
[[ "$1 $2 $3 $4" == "-n settings 0 clock.allowed-rates" ]] || { echo "argumentos: $*" >>"$PASTA/escritas"; exit 1; }
[[ ! -e "$PASTA/preso" ]] || exec sleep 60
falta="$(cat "$PASTA/falta")"
if ((falta > 0)); then
  echo $((falta - 1)) >"$PASTA/falta"
  echo "can't connect: Host is down" >&2
  exit 255
fi
echo 'Found "settings" metadata 32'
if (($# > 4)); then
  echo "$5" >>"$PASTA/escritas"
  echo "$5" >"$PASTA/valor"
  echo "set property: id:0 key:clock.allowed-rates value:$5 type:(null)"
elif [[ -s "$PASTA/valor" ]]; then
  echo "update: id:0 key:'clock.allowed-rates' value:'$(cat "$PASTA/valor")' type:''"
fi
EOF
chmod +x "$tmp/com/pw-metadata"

# Cada caso tem a própria pasta: os que esperam o prazo rodam ao mesmo tempo.
caso() {
  mkdir -p "$tmp/$1/config/jangada"
  echo "${3:-0}" >"$tmp/$1/falta"
  printf '%s' "$2" >"$tmp/$1/valor"
  : >"$tmp/$1/escritas"
}
rodar() {
  local pasta="$tmp/$1" caminho="${2:-$tmp/com:$tmp/sem}" inicio="$EPOCHREALTIME"
  env -i PATH="$caminho" HOME="$tmp/casa" XDG_CONFIG_HOME="$pasta/config" JANGADA_PATH="$repo" \
    PASTA="$pasta" LC_ALL=C.UTF-8 "$repo/bin/jangada-som-taxas" >"$pasta/saida" 2>&1
  echo "$?" >"$pasta/rc"
  echo $(((${EPOCHREALTIME/[.,]/} - ${inicio/[.,]/}) / 1000)) >"$pasta/ms"
}
rc() { cat "$tmp/$1/rc"; }
ms() { cat "$tmp/$1/ms"; }
escritas() { cat "$tmp/$1/escritas"; }
largas='[ 44100 48000 88200 96000 176400 192000 ]'

caso fabrica '[ 48000 ]'
rodar fabrica
conferir "lista de fábrica: libera as seis taxas" [ "$(rc fabrica):$(escritas fabrica)" = "0:$largas" ]
rodar fabrica
conferir "segunda rodada não escreve de novo" [ "$(rc fabrica):$(escritas fabrica)" = "0:$largas" ]

n=0
for valor in '[ 44100 48000 ]' '[ 44100 ]' '[ 96000 ]' '48000' '[ 48000, 96000 ]' "$largas" 'lixo'; do
  n=$((n + 1))
  caso "pessoal$n" "$valor"
  rodar "pessoal$n"
  conferir "outro valor fica como está: $valor" [ "$(rc "pessoal$n"):$(escritas "pessoal$n")" = "0:" ]
done

caso desligada '[ 48000 ]'
echo 'JANGADA_SOM_TAXAS_NATIVAS=0' >"$tmp/desligada/config/jangada/jangada.conf"
rodar desligada
conferir "opção desligada: não mexe" [ "$(rc desligada):$(escritas desligada)" = "0:" ]
caso antiga '[ 48000 ]'
echo 'JANGADA_INTERFACE=componentes' >"$tmp/antiga/config/jangada/jangada.conf"
rodar antiga
conferir "jangada.conf antigo, sem a opção: liga" [ "$(escritas antiga)" = "$largas" ]

caso ausente '[ 48000 ]'
rodar ausente "$tmp/sem"
conferir "sem o pw-metadata: termina bem, na hora e sem mensagem" \
  [ "$(rc ausente):$(cat "$tmp/ausente/saida")" = "0:" ]

caso lento '[ 48000 ]' 3
caso fora '[ 48000 ]' 1000
caso vazio ''
caso preso '[ 48000 ]'; touch "$tmp/preso/preso"
for c in lento fora vazio preso; do rodar "$c" & done
wait
conferir "PipeWire que demora a subir: espera e libera ($(ms lento) ms)" [ "$(rc lento):$(escritas lento)" = "0:$largas" ]
for c in "fora:sem PipeWire" "vazio:sem a lista na resposta" "preso:pw-metadata preso"; do
  conferir "${c#*:}: desiste no prazo, sem falhar e sem mexer ($(ms "${c%%:*}") ms)" \
    [ "$(rc "${c%%:*}"):$(escritas "${c%%:*}"):$(($(ms "${c%%:*}") < 14000))" = "0::1" ]
done

if ((falhas)); then
  echo "$falhas falha(s)"
  exit 1
fi
echo "tudo certo"
