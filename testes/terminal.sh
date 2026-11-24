#!/usr/bin/env bash
# Testa o jangada-terminal e as cores do Alacritty: argumentos de ghostty,
# kitty e foot iguais aos da versão anterior (literais e, se o commit existir,
# o próprio script dela), --config-file, --class, --title e -e no Alacritty,
# JANGADA_TERMINAL_FUNDO validado, saudação com a logo só sem -e, contraste da
# cor 8 e, com matugen e alacritty instalados, o arquivo de cores gerado.
#
# Uso: testes/terminal.sh
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
repo="$PWD"
falhas=0
ok()    { printf 'ok    %s\n' "$*"; }
falha() { printf 'FALHA %s\n' "$*"; falhas=$((falhas + 1)); }
conferir() { local d="$1"; shift; if "$@"; then ok "$d"; else falha "$d"; fi; }

# Versão do jangada-terminal anterior ao suporte ao Alacritty configurado.
base="${JANGADA_TESTE_TERMINAL_BASE:-f945c542be57053a49c8829a784ab988ff18f1d9}"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/casa"
export XDG_CONFIG_HOME="$tmp/config"
export XDG_STATE_HOME="$tmp/estado"
export JANGADA_PATH="$repo"
mkdir -p "$HOME" "$XDG_CONFIG_HOME/jangada" "$tmp/bin"
conf="$XDG_CONFIG_HOME/jangada/jangada.conf"

# O Alacritty real, para o migrate, antes que o falso entre no PATH.
alacritty_real="$(command -v alacritty || true)"

# Emuladores falsos: gravam o argv, um argumento por linha nula.
for t in ghostty kitty foot alacritty; do
  printf '#!/usr/bin/env bash\nprintf "%%s\\0" "$@" >"%s/argv"\n' "$tmp" >"$tmp/bin/$t"
  chmod +x "$tmp/bin/$t"
done
export PATH="$tmp/bin:$PATH"

# Roda SCRIPT com o conteúdo de jangada.conf dado e o restante como argumentos;
# o argv recebido pelo emulador fica em $tmp/argv e a saída de erro em $tmp/erro.
rodar() {
  local script="$1" config="$2"; shift 2
  printf '%s\n' "$config" >"$conf"
  rm -f "$tmp/argv"
  "$script" "$@" 2>"$tmp/erro" >/dev/null
}
argv() { cat "$tmp/argv" 2>/dev/null; }
esperado() { printf '%s\0' "$@"; }
igual() { [[ "$(argv | od -c)" == "$(esperado "$@" | od -c)" ]]; }
sem_erro() { [[ ! -s "$tmp/erro" ]]; }

atual="$repo/bin/jangada-terminal"
cmd=(-e prog 'um dois' '$HOME;x' '"aspas"')

# Literais dos argumentos da versão anterior, que precisam continuar iguais.
rodar "$atual" "JANGADA_TERMINAL=ghostty"
conferir "ghostty sem opções" igual
rodar "$atual" "JANGADA_TERMINAL=ghostty" --classe org.x.y --titulo "meu t" "${cmd[@]}"
conferir "ghostty com classe, título e -e" igual --class=org.x.y "--title=meu t" "${cmd[@]}"
rodar "$atual" "JANGADA_TERMINAL=kitty" --classe org.x.y --titulo "meu t" "${cmd[@]}"
conferir "kitty com classe, título e comando" igual --class org.x.y --title "meu t" "${cmd[@]:1}"
rodar "$atual" "JANGADA_TERMINAL=foot" --classe org.x.y --titulo "meu t" "${cmd[@]}"
conferir "foot com classe, título e comando" igual --app-id=org.x.y "--title=meu t" "${cmd[@]:1}"

# Comparação com o script da versão anterior, quando o commit está disponível.
if git cat-file -e "$base^{commit}" 2>/dev/null; then
  mkdir -p "$tmp/base/bin"
  for f in jangada-terminal jangada-shell-config; do
    git show "$base:bin/$f" >"$tmp/base/bin/$f"
  done
  chmod +x "$tmp/base/bin/jangada-terminal"
  combinacoes=("" "--classe org.x.y" "--titulo meu_t" "--classe org.x.y --titulo meu_t")
  difere=""
  for t in ghostty kitty foot; do
    # Chaves novas com valor não mudam esses três emuladores, nem com -e.
    for extra in "" "JANGADA_TERMINAL_FUNDO=#300A24" "JANGADA_TERMINAL_FUNDO=#30;rm"; do
      for opcoes in "${combinacoes[@]}"; do
        for com_e in 0 1; do
          read -ra a <<<"$opcoes"
          ((com_e)) && a+=("${cmd[@]}")
          rodar "$tmp/base/bin/jangada-terminal" "JANGADA_TERMINAL=$t" "${a[@]}"
          antes="$(argv | od -c)"
          rodar "$atual" "JANGADA_TERMINAL=$t
$extra" "${a[@]}"
          [[ "$(argv | od -c)" == "$antes" ]] || difere+=" $t/[$extra]/[$opcoes]/$com_e"
          if ((com_e)); then
            rodar "$atual" "JANGADA_TERMINAL=$t
JANGADA_TERMINAL_SAUDACAO=1" "${a[@]}"
            [[ "$(argv | od -c)" == "$antes" ]] || difere+=" $t/saudacao/[$opcoes]"
          fi
        done
      done
    done
  done
  conferir "ghostty, kitty e foot iguais à versão anterior:${difere:- nenhuma diferença}" [ -z "$difere" ]
  # O modelo do Ghostty não muda, então o arquivo gerado é o mesmo byte a byte.
  conferir "modelo do Ghostty igual ao da versão anterior" \
    cmp -s <(git show "$base:temas/matugen/modelos/ghostty") temas/matugen/modelos/ghostty
else
  echo "pulado: commit $base ausente; ficam os literais acima"
fi

# Alacritty: configuração do jangada, classe, título e comando como antes.
cfg="$repo/default/alacritty/jangada.toml"
rodar "$atual" "JANGADA_TERMINAL=alacritty"
conferir "alacritty sem opções recebe só a configuração" igual --config-file "$cfg"
rodar "$atual" "JANGADA_TERMINAL=alacritty" --classe org.x.y --titulo "meu t" "${cmd[@]}"
conferir "alacritty com classe, título e -e" \
  igual --config-file "$cfg" --class org.x.y --title "meu t" "${cmd[@]}"
conferir "configuração base existe pelo caminho de default/" test -f "$cfg"

rodar "$atual" "JANGADA_TERMINAL=alacritty
JANGADA_TERMINAL_FUNDO=#300A24" --titulo t "${cmd[@]}"
conferir "fundo válido vira -o antes do -e" \
  igual --config-file "$cfg" --title t -o 'colors.primary.background="#300A24"' "${cmd[@]}"
conferir "fundo válido sem aviso" sem_erro
for ruim in '#30;rm' 'red' '#300A2' '#300A24;x' '#300A24"' '$(id)' '#GGGGGG'; do
  rodar "$atual" "JANGADA_TERMINAL=alacritty
JANGADA_TERMINAL_FUNDO=$ruim" --titulo t "${cmd[@]}"
  conferir "fundo inválido '$ruim' fica fora do argv" igual --config-file "$cfg" --title t "${cmd[@]}"
  conferir "fundo inválido '$ruim' gera aviso" grep -q 'JANGADA_TERMINAL_FUNDO' "$tmp/erro"
done

# Saudação: sem -e, o comando roda o jangada-logo e depois o shell.
logo="$repo/bin/jangada-logo"
roteiro='trap : INT; "$1" || true; trap - INT; exec "${SHELL:-/bin/sh}"'
rodar "$atual" "JANGADA_TERMINAL=alacritty
JANGADA_TERMINAL_SAUDACAO=1"
conferir "saudação no alacritty sem -e" \
  igual --config-file "$cfg" -e bash -c "$roteiro" jangada-saudacao "$logo"
rodar "$atual" "JANGADA_TERMINAL=ghostty
JANGADA_TERMINAL_SAUDACAO=1" --classe c
conferir "saudação no ghostty sem -e" igual --class=c -e bash -c "$roteiro" jangada-saudacao "$logo"
rodar "$atual" "JANGADA_TERMINAL=alacritty
JANGADA_TERMINAL_SAUDACAO=1" "${cmd[@]}"
conferir "com -e não há logo" igual --config-file "$cfg" "${cmd[@]}"
rodar "$atual" "JANGADA_TERMINAL=kitty
JANGADA_TERMINAL_SAUDACAO=sim"
conferir "saudação com valor inválido fica desligada" igual
conferir "saudação com valor inválido gera aviso" grep -q 'JANGADA_TERMINAL_SAUDACAO' "$tmp/erro"

# Executa o comando montado com logo e shell falsos: ordem logo, shell, e o
# shell abre mesmo com o logo falhando ou ausente.
falso="$tmp/falso"
mkdir -p "$falso/bin"
cp "$repo/bin/jangada-terminal" "$repo/bin/jangada-shell-config" "$falso/bin/"
printf '#!/usr/bin/env bash\necho logo >>"%s/ordem"\nexit 3\n' "$tmp" >"$falso/bin/jangada-logo"
printf '#!/usr/bin/env bash\necho shell >>"%s/ordem"\n' "$tmp" >"$tmp/shell"
chmod +x "$falso/bin/jangada-logo" "$tmp/shell"
executar_saudacao() {
  local -a a
  rm -f "$tmp/ordem"
  JANGADA_PATH="$falso" rodar "$falso/bin/jangada-terminal" "JANGADA_TERMINAL=kitty
JANGADA_TERMINAL_SAUDACAO=1"
  mapfile -d '' a <"$tmp/argv"
  SHELL="$tmp/shell" "${a[@]}" </dev/null >/dev/null 2>&1
  cat "$tmp/ordem" 2>/dev/null
}
conferir "logo com falha e depois o shell" [ "$(executar_saudacao)" == $'logo\nshell' ]
rm "$falso/bin/jangada-logo"
conferir "sem jangada-logo o shell abre" [ "$(executar_saudacao)" == "shell" ]

# Cores do Alacritty: ANSI iguais às do Ghostty, menos a 8, que precisa de
# 4,5:1 sobre o berinjela e o fundo de reserva e ficar mais escura que 7 e 15.
python3 - "$repo" <<'EOF' || falha "cores ANSI e contraste da cor 8"
import json, re, sys, tomllib
from pathlib import Path
raiz = Path(sys.argv[1])
sys.path.insert(0, str(raiz / 'default'))
from visual.fichas import contraste
cores = tomllib.loads((raiz / 'temas/matugen/modelos/alacritty.toml').read_text())['colors']
nomes = ['black', 'red', 'green', 'yellow', 'blue', 'magenta', 'cyan', 'white']
ansi = [cores['normal'][n] for n in nomes] + [cores['bright'][n] for n in nomes]
ghostty = dict(re.findall(r'^palette = (\d+)=(#[0-9a-f]{6})$',
                          (raiz / 'temas/matugen/modelos/ghostty').read_text(), re.M))
assert all(ansi[i] == ghostty[str(i)] for i in range(16) if i != 8), 'ANSI diferente do Ghostty'
fundos = ['#300A24', json.loads((raiz / 'default/visual/padrao.json').read_text())['dark']['superficie']]
for fundo in fundos:
    assert contraste(ansi[8], fundo) >= 4.5, f'cor 8 {ansi[8]} sobre {fundo}: {contraste(ansi[8], fundo):.2f}'
for i in (7, 15):
    assert contraste(ansi[i], '#000000') > contraste(ansi[8], '#000000'), f'cor 8 não é mais escura que {i}'
print('ok    cores ANSI do Ghostty e cor 8 com', ', '.join(f'{contraste(ansi[8], f):.2f}:1 sobre {f}' for f in fundos))
EOF

# Com o Alacritty real, a configuração base e as cores geradas pelo matugen
# são TOML aceito por ele, e a cor 8 passa sobre o fundo gerado.
if [[ -z "$alacritty_real" ]]; then
  echo "pulado: alacritty migrate exige o Alacritty instalado"
else
  printf '[colors.primary\nbackground = 1\n' >"$tmp/quebrado.toml"
  conferir "alacritty real recusa TOML inválido" \
    bash -c '! "$1" migrate --dry-run -c "$2" -s >/dev/null 2>&1' _ "$alacritty_real" "$tmp/quebrado.toml"
  conferir "configuração base aceita pelo alacritty migrate" \
    "$alacritty_real" migrate --dry-run -c "$cfg" -s
fi
if [[ -n "$alacritty_real" ]] && command -v matugen >/dev/null; then
  cat >"$tmp/matugen.toml" <<EOF
[config]
version_check = false
[templates.alacritty]
input_path = "$repo/temas/matugen/modelos/alacritty.toml"
output_path = "$tmp/cores.toml"
EOF
  for cor in '#4f8fba' '#ba2d2d' '#808080' '#300a24'; do
    rm -f "$tmp/cores.toml"
    if ! matugen color hex "$cor" -c "$tmp/matugen.toml" -m dark -t scheme-fidelity >/dev/null 2>&1 \
      || [[ ! -s "$tmp/cores.toml" ]]; then
      falha "matugen não gerou as cores de $cor"
      continue
    fi
    conferir "cores geradas de $cor aceitas pelo alacritty migrate" \
      "$alacritty_real" migrate --dry-run -c "$tmp/cores.toml" -s
    conferir "cor 8 legível sobre o fundo gerado de $cor" python3 - "$repo" "$tmp/cores.toml" <<'EOF'
import sys, tomllib
sys.path.insert(0, sys.argv[1] + '/default')
from visual.fichas import contraste
c = tomllib.load(open(sys.argv[2], 'rb'))['colors']
sys.exit(contraste(c['bright']['black'], c['primary']['background']) < 4.5)
EOF
  done
else
  echo "pulado: geração das cores exige matugen e alacritty"
fi

if ((falhas)); then
  echo "$falhas falha(s)"
  exit 1
fi
echo "jangada-terminal e cores do Alacritty: tudo certo"
