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

# Configuração base do Alacritty: isolamento, OSC 52 só de cópia, fonte, janela e atalhos.
python3 - "$cfg" <<'EOF' || falha "configuração base do Alacritty"
import sys, tomllib
from pathlib import Path
dados = tomllib.loads(Path(sys.argv[1]).read_text())
assert dados['env']['TERM'] == 'xterm-256color', 'TERM inesperado'
assert dados['general']['import'] == ['~/.config/jangada/alacritty/cores.toml'], 'import inesperado'
assert dados['terminal']['osc52'] == 'OnlyCopy', 'osc52 deve permanecer OnlyCopy'
fonte = dados['font']
assert fonte['size'] == 12.0, 'size da fonte deve permanecer 12.0'
for chave, estilo in (('normal', 'Regular'), ('bold', 'Bold'), ('italic', 'Italic')):
    assert fonte[chave] == {'family': 'JetBrainsMono Nerd Font', 'style': estilo}, f'font.{chave} inesperado'
janela = dados['window']
assert janela['padding'] == {'x': 14, 'y': 14}, 'padding inesperado'
assert janela['dynamic_padding'] is True, 'dynamic_padding deve ser true'
assert janela['decorations'] == 'None', 'decorations deve ser None'
assert dados['cursor']['style'] == {'shape': 'Block'}, 'cursor.style inesperado'
assert dados['mouse']['hide_when_typing'] is True, 'mouse.hide_when_typing deve ser true'
esperados = [
    {'key': 'Insert', 'mods': 'Shift', 'action': 'Paste'},
    {'key': 'Insert', 'mods': 'Control', 'action': 'Copy'},
    {'key': 'Return', 'mods': 'Shift', 'chars': '\u001b[13;2u'},
    {'key': 'Return', 'mods': 'Alt|Shift', 'chars': '\u001b[13;4u'},
]
assert dados['keyboard']['bindings'] == esperados, 'keyboard.bindings inesperados'
print('ok    configuração base do Alacritty (osc52=OnlyCopy, fonte, janela e atalhos)')
EOF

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
    conferir "cor 8 e pares cromáticos legíveis no Alacritty de $cor" python3 - "$repo" "$tmp/cores.toml" <<'EOF'
import sys, tomllib
sys.path.insert(0, sys.argv[1] + '/default')
from visual.fichas import contraste
c = tomllib.load(open(sys.argv[2], 'rb'))['colors']
pares = [
    ('bright.black/primary.background', c['bright']['black'], c['primary']['background']),
    ('primary', c['primary']['foreground'], c['primary']['background']),
    ('cursor', c['cursor']['text'], c['cursor']['cursor']),
    ('vi_mode_cursor', c['vi_mode_cursor']['text'], c['vi_mode_cursor']['cursor']),
    ('selection', c['selection']['text'], c['selection']['background']),
    ('search.matches', c['search']['matches']['foreground'], c['search']['matches']['background']),
    ('search.focused_match', c['search']['focused_match']['foreground'], c['search']['focused_match']['background']),
    ('footer_bar', c['footer_bar']['foreground'], c['footer_bar']['background']),
]
for nome, a, b in pares:
    r = contraste(a, b)
    assert r >= 4.5, f'{nome}: {a}/{b} = {r:.2f}:1'
EOF
  done
else
  echo "pulado: geração das cores exige matugen e alacritty"
fi

# Tema do Yazi gerado pelo matugen: TOML válido, sem marcadores, esquema do
# yazi 26.9.1 e contraste >= 4,5:1 em todos os pares fg/bg explícitos.
if command -v matugen >/dev/null; then
  cat >"$tmp/matugen-yazi.toml" <<EOF
[config]
version_check = false
[templates.yazi]
input_path = "$repo/temas/matugen/modelos/yazi.toml"
output_path = "$tmp/yazi-theme.toml"
EOF
  for cor in '#4f8fba' '#ba2d2d' '#808080' '#300a24'; do
    rm -f "$tmp/yazi-theme.toml"
    if ! matugen color hex "$cor" -c "$tmp/matugen-yazi.toml" -m dark -t scheme-fidelity >/dev/null 2>&1 \
      || [[ ! -s "$tmp/yazi-theme.toml" ]]; then
      falha "matugen não gerou o tema do Yazi de $cor"
      continue
    fi
    conferir "tema do Yazi de $cor válido, compatível com 26.9.1 e com contraste" python3 - "$repo" "$tmp/yazi-theme.toml" <<'EOF'
import re, sys, tomllib
from pathlib import Path
sys.path.insert(0, sys.argv[1] + '/default')
from visual.fichas import contraste

texto = Path(sys.argv[2]).read_text()
assert '{{' not in texto and '}}' not in texto, 'marcador de modelo restante'
dados = tomllib.loads(texto)

esquema_26_9_1 = {
    'mgr': {'cwd', 'find_keyword', 'find_position', 'symlink_target', 'marker_copied',
            'marker_cut', 'marker_marked', 'marker_selected', 'marker_symbol',
            'count_copied', 'count_cut', 'count_selected', 'border_symbol',
            'border_style', 'syntect_theme'},
    'tabs': {'active', 'inactive', 'sep_inner', 'sep_outer'},
    'mode': {'normal_main', 'normal_alt', 'select_main', 'select_alt', 'unset_main', 'unset_alt'},
    'indicator': {'parent', 'current', 'preview', 'padding'},
    'status': {'overall', 'sep_left', 'sep_right', 'perm_sep', 'perm_type', 'perm_read',
               'perm_write', 'perm_exec', 'progress_label', 'progress_normal', 'progress_error'},
    'which': {'border', 'cols', 'mask', 'cand', 'rest', 'desc', 'separator', 'separator_style'},
    'confirm': {'border', 'title', 'body', 'list', 'btn_yes', 'btn_no', 'btn_labels'},
    'spot': {'border', 'title', 'tbl_col', 'tbl_cell'},
    'notify': {'title_info', 'title_warn', 'title_error', 'icon_info', 'icon_warn', 'icon_error'},
    'pick': {'border', 'active', 'inactive'},
    'input': {'border', 'title', 'value', 'selected'},
    'cmp': {'border', 'active', 'inactive', 'icon_file', 'icon_folder', 'icon_command'},
    'tasks': {'border', 'title', 'hovered'},
    'help': {'border', 'chord', 'action', 'hovered'},
    'filetype': {'rules'},
}
assert set(dados) == set(esquema_26_9_1), f'seções inesperadas: {set(dados) ^ set(esquema_26_9_1)}'
for secao, permitidas in esquema_26_9_1.items():
    extras = set(dados[secao]) - permitidas
    assert not extras, f'chaves inválidas em [{secao}]: {extras}'

chaves_regra = {'mime', 'url', 'is', 'fg', 'bg', 'bold', 'italic', 'underline',
                'blink', 'blink_rapid', 'reversed', 'hidden', 'crossed', 'dim'}
assert isinstance(dados['filetype']['rules'], list) and dados['filetype']['rules'], 'filetype.rules vazio'
assert 'fg' not in dados['status']['progress_label'], 'progress_label não deve definir fg'
for idx, regra in enumerate(dados['filetype']['rules']):
    assert isinstance(regra, dict) and set(regra) <= chaves_regra, f'regra inválida #{idx}: {regra}'
    assert 'mime' in regra or 'url' in regra, f'regra sem mime nem url #{idx}'

cor_hex = re.compile(r'^#[0-9a-fA-F]{6}$')
pares = []
def coletar(obj, caminho):
    if isinstance(obj, dict):
        fg, bg = obj.get('fg'), obj.get('bg')
        if isinstance(fg, str) and isinstance(bg, str) and cor_hex.match(fg) and cor_hex.match(bg):
            pares.append((caminho, fg, bg))
        for k, v in obj.items():
            coletar(v, f'{caminho}.{k}' if caminho else k)
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            coletar(item, f'{caminho}[{i}]')

coletar(dados, '')
assert pares, 'nenhum par fg/bg explícito encontrado'
for caminho, fg, bg in pares:
    r = contraste(fg, bg)
    assert r >= 4.5, f'{caminho}: {fg}/{bg} = {r:.2f}:1'
EOF
  done
else
  echo "pulado: geração do tema do Yazi exige matugen"
fi

# YAZI_CONFIG_HOME em jangada-shell-config: ausente, vazia e pré-definida.
yazi_padrao="$XDG_CONFIG_HOME/jangada/yazi"
conferir "jangada-shell-config exporta YAZI_CONFIG_HOME quando ausente" \
  bash -c 'env -u YAZI_CONFIG_HOME bash -c "source \"$1\"; [[ \"\$(printenv YAZI_CONFIG_HOME)\" == \"\$2\" ]]" _ "$1" "$2"' \
  _ "$repo/bin/jangada-shell-config" "$yazi_padrao"
conferir "jangada-shell-config exporta YAZI_CONFIG_HOME quando vazia" \
  bash -c 'YAZI_CONFIG_HOME="" bash -c "source \"$1\"; [[ \"\$(printenv YAZI_CONFIG_HOME)\" == \"\$2\" ]]" _ "$1" "$2"' \
  _ "$repo/bin/jangada-shell-config" "$yazi_padrao"
conferir "jangada-shell-config preserva YAZI_CONFIG_HOME pré-definida" \
  bash -c 'YAZI_CONFIG_HOME="$3" bash -c "source \"$1\"; [[ \"\$(printenv YAZI_CONFIG_HOME)\" == \"\$3\" ]]" _ "$1" "$2" "$3"' \
  _ "$repo/bin/jangada-shell-config" "$yazi_padrao" "$tmp/yazi-usuario"

# YAZI_CONFIG_HOME em hyprland/ambiente.lua e na simulação completa do Hyprland.
lua_bin="$(command -v lua5.4 || command -v lua || true)"
if [[ -n "$lua_bin" ]]; then
  yazi_env_lua() {
    "$lua_bin" - "$1" <<'EOF'
local antes = arg[1]
os.getenv = function(k)
  if k == "YAZI_CONFIG_HOME" then
    if antes ~= "ausente" then return antes end
    return nil
  end
  return nil
end
j = { path = "/repo", config = "/cfg/jangada" }
hl = { env = function(k, v) if k == "YAZI_CONFIG_HOME" then io.write(v) end end }
dofile("hyprland/ambiente.lua")
EOF
  }
  conferir "ambiente.lua define YAZI_CONFIG_HOME quando ausente" \
    [ "$(yazi_env_lua ausente)" = "/cfg/jangada/yazi" ]
  conferir "ambiente.lua define YAZI_CONFIG_HOME quando vazia" \
    [ "$(yazi_env_lua "")" = "/cfg/jangada/yazi" ]
  conferir "ambiente.lua preserva YAZI_CONFIG_HOME pré-definida" \
    [ -z "$(yazi_env_lua "$tmp/yazi-usuario")" ]

  sim_ausente="$(env -u YAZI_CONFIG_HOME "$lua_bin" "$repo/testes/simular-hypr.lua" "$repo" "$XDG_CONFIG_HOME")"
  sim_vazia="$(YAZI_CONFIG_HOME="" "$lua_bin" "$repo/testes/simular-hypr.lua" "$repo" "$XDG_CONFIG_HOME")"
  sim_definida="$(YAZI_CONFIG_HOME="$tmp/yazi-usuario" "$lua_bin" "$repo/testes/simular-hypr.lua" "$repo" "$XDG_CONFIG_HOME")"
  conferir "simular-hypr.lua registra YAZI_CONFIG_HOME ausente e vazia igual" \
    [ "$sim_ausente" = "$sim_vazia" ]
  vars_ausente="$(sed -n 's/.* \([0-9][0-9]*\) variáveis.*/\1/p' <<<"$sim_ausente")"
  vars_definida="$(sed -n 's/.* \([0-9][0-9]*\) variáveis.*/\1/p' <<<"$sim_definida")"
  conferir "simular-hypr.lua omite hl.env de YAZI_CONFIG_HOME quando pré-definida" \
    bash -c '[[ -n "$1" && -n "$2" && "$1" -eq $(($2 + 1)) ]]' _ "$vars_ausente" "$vars_definida"
else
  echo "pulado: testes Lua de YAZI_CONFIG_HOME exigem lua5.4"
fi

if ((falhas)); then
  echo "$falhas falha(s)"
  exit 1
fi
echo "jangada-terminal e cores do Alacritty: tudo certo"
