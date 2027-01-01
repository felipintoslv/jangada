#!/usr/bin/env bash
# Testa o layout scrolling do Hyprland, a persistência em $JANGADA_ESTADO/layouts
# e o comando bin/jangada-layout com hyprctl e notify-send imitados.
#
# Uso: testes/layout.sh
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
repo="$PWD"
falhas=0
ok()    { printf 'ok    %s\n' "$*"; }
falha() { printf 'FALHA %s\n' "$*"; falhas=$((falhas + 1)); }
conferir() { local d="$1"; shift; if "$@"; then ok "$d"; else falha "$d"; fi; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

mkdir -p "$tmp/bin" "$tmp/cfg/jangada" "$tmp/state_vazio" "$tmp/state_salvo/jangada/layouts"

cat >"$tmp/bin/hyprctl" <<'EOF'
#!/usr/bin/env bash
if [[ "${1:-}" == "activeworkspace" && "${2:-}" == "-j" ]]; then
  if [[ "${HYPRCTL_WS_RC:-0}" -ne 0 ]]; then
    exit "${HYPRCTL_WS_RC}"
  fi
  cat "$HYPRCTL_WS_JSON"
  exit 0
fi
if [[ "${1:-}" == "eval" ]]; then
  printf '%s\n' "${2:-}" >>"$HYPRCTL_EVAL_LOG"
  exit "${HYPRCTL_EVAL_RC:-0}"
fi
echo "chamada inesperada ao hyprctl: $*" >&2
exit 99
EOF

cat >"$tmp/bin/notify-send" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"$NOTIFY_LOG"
EOF

chmod +x "$tmp/bin/hyprctl" "$tmp/bin/notify-send"

lua_bin="$(command -v lua5.4 || command -v lua || true)"
if [[ -n "$lua_bin" ]]; then
  # 1. Carregamento Lua sem estado salvo: mantém dwindle, adiciona scrolling e SUPER + L.
  saida_sem_estado="$("$lua_bin" testes/simular-hypr.lua "$repo" "$tmp/cfg" "$tmp/state_vazio")"
  conferir "simular-hypr sem estado salvo passa com 0 regras de workspace" \
    grep -q '0 regras de workspace' <<<"$saida_sem_estado"

  cat >"$tmp/inspecionar.lua" <<'LUA'
local raiz, cfg, state, arq_bind, arq_popen = arg[1], arg[2], arg[3], arg[4], arg[5]
local configs, binds, ws_rules = {}, {}, {}
local chamadas_popen = 0

local function imitacao(nome)
  return setmetatable({}, {
    __index = function(_, k) return imitacao(nome .. "." .. k) end,
    __call = function(_, ...) return { dispatcher = nome, args = { ... } } end,
  })
end

hl = {
  dsp = imitacao("hl.dsp"),
  config = function(t) table.insert(configs, t) end,
  env = function() end,
  bind = function(teclas, acao, opcoes)
    binds[teclas] = { acao = acao, opcoes = opcoes }
  end,
  unbind = function() end,
  window_rule = function() end,
  workspace_rule = function(t) table.insert(ws_rules, t) end,
  layer_rule = function() end,
  get_windows = function() return {} end,
  get_config = function() return true end,
  curve = function() end,
  animation = function() end,
  gesture = function() end,
  monitor = function() end,
  exec_cmd = function() end,
  on = function(_, f) f() end,
}

package.path = package.path .. ";" .. raiz .. "/config/hypr/?.lua"
local getenv_orig = os.getenv
local env_f = { JANGADA_PATH = raiz, XDG_CONFIG_HOME = cfg, XDG_STATE_HOME = state }
os.getenv = function(k) return env_f[k] or getenv_orig(k) end
local popen_orig = io.popen
io.popen = function(...)
  chamadas_popen = chamadas_popen + 1
  return popen_orig(...)
end
dofile(raiz .. "/config/hypr/hyprland.lua")

local layout_padrao, col_width
for _, c in ipairs(configs) do
  if c.general and c.general.layout then layout_padrao = c.general.layout end
  if c.scrolling and c.scrolling.column_width then col_width = c.scrolling.column_width end
end

assert(layout_padrao == "dwindle", "general.layout esperado dwindle, obtido: " .. tostring(layout_padrao))
assert(col_width == 0.49, "scrolling.column_width esperado 0.49, obtido: " .. tostring(col_width))
assert(binds["SUPER + L"], "atalho SUPER + L ausente")
assert(type(binds["SUPER + L"].acao) == "table" and binds["SUPER + L"].acao.dispatcher == "hl.dsp.exec_cmd"
  and tostring(binds["SUPER + L"].acao.args[1]):find("jangada-layout", 1, true),
  "SUPER + L deve executar jangada-layout")
assert(binds["SUPER + CTRL + L"] and tostring(binds["SUPER + CTRL + L"].acao.args[1]):find("jangada-bloquear", 1, true),
  "SUPER + CTRL + L deve permanecer bloqueando a tela")
assert(binds["SUPER + T"] and binds["SUPER + T"].acao.dispatcher == "hl.dsp.window.float",
  "SUPER + T deve permanecer alternando janela flutuante")

if arq_bind and arq_bind ~= "" then
  local f = assert(io.open(arq_bind, "w"))
  f:write(tostring(binds["SUPER + L"].acao.args[1]))
  f:close()
end

if arq_popen and arq_popen ~= "" then
  local f = assert(io.open(arq_popen, "w"))
  f:write(tostring(chamadas_popen))
  f:close()
end

for _, r in ipairs(ws_rules) do
  print(r.workspace .. " " .. r.layout)
end
LUA

  regras_vazio="$(XDG_STATE_HOME="$tmp/state_vazio" JANGADA_PATH="$repo" \
    "$lua_bin" "$tmp/inspecionar.lua" "$repo" "$tmp/cfg" "$tmp/state_vazio" "" "$tmp/popen_vazio")"
  conferir "base sem estado mantém general.layout=dwindle, scrolling.column_width=0.49, SUPER+L, SUPER+CTRL+L, SUPER+T e 0 workspace_rule" \
    [ -z "$regras_vazio" ]
  conferir "sem estado salvo, layouts.lua faz 0 chamadas a io.popen" \
    [ "$(cat "$tmp/popen_vazio")" = "0" ]

  # 2. Carregamento Lua com scrolling salvo e arquivos maliciosos ignorados sem executar.
  printf 'scrolling\n' >"$tmp/state_salvo/jangada/layouts/2"
  printf 'dwindle\n' >"$tmp/state_salvo/jangada/layouts/5"
  printf 'os.execute("touch %s/pwned")\n' "$tmp" >"$tmp/state_salvo/jangada/layouts/9"
  printf 'os.execute("touch %s/pwned2")\n' "$tmp" >"$tmp/state_salvo/jangada/layouts/mal.lua"
  printf 'scrolling\n' >"$tmp/state_salvo/jangada/layouts/0"

  saida_com_estado="$("$lua_bin" testes/simular-hypr.lua "$repo" "$tmp/cfg" "$tmp/state_salvo" 2>/dev/null)"
  conferir "simular-hypr com estado salvo aplica 2 regras de workspace" \
    grep -q '2 regras de workspace' <<<"$saida_com_estado"

  regras_salvo="$(XDG_STATE_HOME="$tmp/state_salvo" JANGADA_PATH="$repo" \
    "$lua_bin" "$tmp/inspecionar.lua" "$repo" "$tmp/cfg" "$tmp/state_salvo" "" "$tmp/popen_salvo" 2>/dev/null)"
  conferir "layouts.lua aplica exatamente workspaces 2 (scrolling) e 5 (dwindle)" \
    [ "$regras_salvo" = $'2 scrolling\n5 dwindle' ]
  conferir "com estado salvo, layouts.lua faz exatamente 1 chamada a io.popen" \
    [ "$(cat "$tmp/popen_salvo")" = "1" ]
  conferir "arquivos maliciosos em layouts/ nunca são executados" \
    [ ! -e "$tmp/pwned" -a ! -e "$tmp/pwned2" ]

  # 2a. hyprland/layouts.lua com layouts/ sendo FIFO ou link simbólico não trava nem gera regra.
  mkdir -p "$tmp/state_fifo_lua/jangada"
  mkfifo "$tmp/state_fifo_lua/jangada/layouts"
  regras_fifo="$(timeout 5 env XDG_STATE_HOME="$tmp/state_fifo_lua" JANGADA_PATH="$repo" \
    "$lua_bin" "$tmp/inspecionar.lua" "$repo" "$tmp/cfg" "$tmp/state_fifo_lua" "" "$tmp/popen_fifo" 2>"$tmp/err")"
  rc_fifo=$?
  conferir "layouts.lua com layouts/ sendo FIFO termina sem travar" [ "$rc_fifo" -eq 0 ]
  conferir "layouts.lua com layouts/ sendo FIFO não gera regra" [ -z "$regras_fifo" ]
  conferir "layouts.lua com layouts/ sendo FIFO faz 0 chamadas a io.popen" \
    [ "$(cat "$tmp/popen_fifo")" = "0" ]

  mkdir -p "$tmp/externo_lua" "$tmp/state_link_lua/jangada"
  printf 'scrolling\n' >"$tmp/externo_lua/1"
  ln -s "$tmp/externo_lua" "$tmp/state_link_lua/jangada/layouts"
  regras_link_lua="$(timeout 5 env XDG_STATE_HOME="$tmp/state_link_lua" JANGADA_PATH="$repo" \
    "$lua_bin" "$tmp/inspecionar.lua" "$repo" "$tmp/cfg" "$tmp/state_link_lua" 2>"$tmp/err")"
  rc_link_lua=$?
  conferir "layouts.lua com layouts/ sendo link simbólico termina sem erro" [ "$rc_link_lua" -eq 0 ]
  conferir "layouts.lua com layouts/ sendo link simbólico não gera regra" [ -z "$regras_link_lua" ]

  # 2b. JANGADA_PATH contendo $, crase e espaço em layouts.lua e atalhos.lua não executa injeção.
  # shellcheck disable=SC2016
  dir_inj="$tmp/repo \$(touch $tmp/pwn_dolar) \`touch $tmp/pwn_crase\` espaco"
  mkdir -p "$dir_inj/bin" "$dir_inj/default" "$dir_inj/install"
  cp -a "$repo/config" "$dir_inj/config"
  cp -a "$repo/hyprland" "$dir_inj/hyprland"
  ln -s ../hyprland "$dir_inj/default/hypr"
  cp -a "$repo/bin/jangada-layout" "$repo/bin/jangada-shell-config" "$dir_inj/bin/"
  cp -a "$repo/install/lib.sh" "$dir_inj/install/lib.sh"

  regras_inj="$(XDG_STATE_HOME="$tmp/state_salvo" JANGADA_PATH="$dir_inj" \
    "$lua_bin" "$tmp/inspecionar.lua" "$dir_inj" "$tmp/cfg" "$tmp/state_salvo" "$tmp/bind_layout" 2>/dev/null)"
  conferir "layouts.lua funciona com JANGADA_PATH contendo \$, crase e espaço" \
    [ "$regras_inj" = $'2 scrolling\n5 dwindle' ]
  conferir "layouts.lua não expande \$() nem crase em JANGADA_PATH" \
    [ ! -e "$tmp/pwn_dolar" -a ! -e "$tmp/pwn_crase" ]

  cmd_bind="$(cat "$tmp/bind_layout")"
  saida_bind="$(XDG_STATE_HOME="$tmp/state_salvo" JANGADA_PATH="$dir_inj" \
    sh -c "$cmd_bind --listar" 2>/dev/null)"
  conferir "atalho SUPER + L em atalhos.lua executa com \$, crase e espaço em JANGADA_PATH" \
    [ "$saida_bind" = $'2 scrolling\n5 dwindle' ]
  conferir "atalho SUPER + L não expande \$() nem crase ao rodar no shell" \
    [ ! -e "$tmp/pwn_dolar" -a ! -e "$tmp/pwn_crase" ]
else
  echo "aviso: lua ausente; testes de carregamento Lua ignorados"
fi

# Helper para rodar bin/jangada-layout isolado.
rodar_layout() {
  local estado="$1"; shift
  PATH="$tmp/bin:$PATH" \
  JANGADA_PATH="$repo" \
  XDG_CONFIG_HOME="$tmp/cfg" \
  XDG_STATE_HOME="$estado" \
  HYPRCTL_WS_JSON="$tmp/ws.json" \
  HYPRCTL_EVAL_LOG="$tmp/eval.log" \
  NOTIFY_LOG="$tmp/notify.log" \
  "$repo/bin/jangada-layout" "$@"
}

limpar_logs() { : >"$tmp/eval.log"; : >"$tmp/notify.log"; }

# 3. Alternância dwindle <-> scrolling, permissões 0700/0600 e notificação.
estado_cmd="$tmp/state_cmd"
mkdir -p "$estado_cmd"
printf '{"id": 2, "name": "2", "tiledLayout": "dwindle"}\n' >"$tmp/ws.json"
limpar_logs
rodar_layout "$estado_cmd"
conferir "alternância dwindle -> scrolling chama hyprctl eval corretamente" \
  [ "$(cat "$tmp/eval.log")" = 'hl.workspace_rule({ workspace = "2", layout = "scrolling" })' ]
conferir "alternância dwindle -> scrolling grava arquivo de estado" \
  [ "$(cat "$estado_cmd/jangada/layouts/2")" = "scrolling" ]
conferir "pasta layouts/ criada com permissão 0700" \
  [ "$(stat -c %a "$estado_cmd/jangada/layouts")" = "700" ]
conferir "arquivo salvo em layouts/ criado com permissão 0600" \
  [ "$(stat -c %a "$estado_cmd/jangada/layouts/2")" = "600" ]
conferir "alternância dwindle -> scrolling notifica Workspace 2: scrolling" \
  grep -q 'Workspace 2: scrolling' "$tmp/notify.log"

printf '{"id": 2, "name": "2", "tiledLayout": "scrolling"}\n' >"$tmp/ws.json"
limpar_logs
rodar_layout "$estado_cmd"
conferir "alternância scrolling -> dwindle chama hyprctl eval corretamente" \
  [ "$(cat "$tmp/eval.log")" = 'hl.workspace_rule({ workspace = "2", layout = "dwindle" })' ]
conferir "alternância scrolling -> dwindle remove arquivo de estado" \
  [ ! -e "$estado_cmd/jangada/layouts/2" ]
conferir "alternância scrolling -> dwindle notifica Workspace 2: dwindle" \
  grep -q 'Workspace 2: dwindle' "$tmp/notify.log"

# 4. Modo explícito igual ao atual não chama hyprctl eval nem notifica.
printf '{"id": 3, "name": "3", "tiledLayout": "scrolling"}\n' >"$tmp/ws.json"
limpar_logs
rodar_layout "$estado_cmd" scrolling
conferir "modo explícito igual ao atual não chama hyprctl eval" [ ! -s "$tmp/eval.log" ]
conferir "modo explícito igual ao atual não notifica" [ ! -s "$tmp/notify.log" ]

printf '{"id": 3, "name": "3", "tiledLayout": "dwindle"}\n' >"$tmp/ws.json"
limpar_logs
rodar_layout "$estado_cmd" scrolling
conferir "modo explícito diferente aplica e grava estado" \
  [ "$(cat "$estado_cmd/jangada/layouts/3")" = "scrolling" ]

# 5. Falha do hyprctl eval (na gravação e na remoção) e falha do activeworkspace -j.
printf '{"id": 4, "name": "4", "tiledLayout": "dwindle"}\n' >"$tmp/ws.json"
limpar_logs
if HYPRCTL_EVAL_RC=1 rodar_layout "$estado_cmd" scrolling 2>"$tmp/err"; then
  falha "falha no hyprctl eval ao gravar deveria retornar erro"
else
  ok "falha no hyprctl eval ao gravar retorna erro"
fi
conferir "falha no hyprctl eval não grava arquivo de estado" [ ! -e "$estado_cmd/jangada/layouts/4" ]
conferir "falha no hyprctl eval não envia notificação" [ ! -s "$tmp/notify.log" ]

printf '{"id": 3, "name": "3", "tiledLayout": "scrolling"}\n' >"$tmp/ws.json"
limpar_logs
if HYPRCTL_EVAL_RC=1 rodar_layout "$estado_cmd" dwindle 2>"$tmp/err"; then
  falha "falha no hyprctl eval ao remover deveria retornar erro"
else
  ok "falha no hyprctl eval ao remover retorna erro"
fi
conferir "falha no hyprctl eval ao remover preserva arquivo salvo" \
  [ "$(cat "$estado_cmd/jangada/layouts/3")" = "scrolling" ]
conferir "falha no hyprctl eval ao remover não envia notificação" [ ! -s "$tmp/notify.log" ]

limpar_logs
if HYPRCTL_WS_RC=1 rodar_layout "$estado_cmd" 2>"$tmp/err"; then
  falha "falha no hyprctl activeworkspace -j deveria retornar erro"
else
  ok "falha no hyprctl activeworkspace -j retorna erro"
fi
conferir "falha no activeworkspace -j explica erro no stderr" [ -s "$tmp/err" ]
conferir "falha no activeworkspace -j não chama hyprctl eval" [ ! -s "$tmp/eval.log" ]
conferir "falha no activeworkspace -j não envia notificação" [ ! -s "$tmp/notify.log" ]

# 6. Recusa de workspace negativo, especial, zero, acima do limite e injeção.
for caso in \
  'negativo|{"id": -99, "name": "special:rascunho", "tiledLayout": "dwindle"}' \
  'zero|{"id": 0, "name": "0", "tiledLayout": "dwindle"}' \
  'especial|{"id": 5, "name": "special:teste", "tiledLayout": "dwindle"}' \
  'acima-limite|{"id": 1000000, "name": "1000000", "tiledLayout": "dwindle"}' \
  'injecao-id|{"id": "1\"; os.execute(\"id\")", "name": "1", "tiledLayout": "dwindle"}'; do
  rotulo="${caso%%|*}"
  json="${caso#*|}"
  printf '%s\n' "$json" >"$tmp/ws.json"
  limpar_logs
  if rodar_layout "$estado_cmd" 2>"$tmp/err"; then
    falha "workspace $rotulo deveria ser recusado"
  else
    ok "workspace $rotulo recusado"
  fi
  conferir "workspace $rotulo não chama hyprctl eval" [ ! -s "$tmp/eval.log" ]
  conferir "workspace $rotulo explica erro no stderr" [ -s "$tmp/err" ]
done

printf '{"id": 1, "name": "1", "tiledLayout": "dwindle"}\n' >"$tmp/ws.json"
limpar_logs
if rodar_layout "$estado_cmd" 'scrolling" }); os.execute("id")' 2>"$tmp/err"; then
  falha "argumento de injeção deveria ser recusado"
else
  ok "argumento de injeção recusado"
fi
conferir "argumento de injeção não chama hyprctl eval" [ ! -s "$tmp/eval.log" ]

if rodar_layout "$estado_cmd" scrolling extra 2>"$tmp/err"; then
  falha "argumentos em excesso deveriam ser recusados"
else
  ok "argumentos em excesso recusados"
fi

# 7. JANGADA_SIMULAR=1 não chama hyprctl eval nem altera estado.
printf '{"id": 7, "name": "7", "tiledLayout": "dwindle"}\n' >"$tmp/ws.json"
limpar_logs
saida_sim="$(JANGADA_SIMULAR=1 rodar_layout "$estado_cmd" scrolling)"
conferir "JANGADA_SIMULAR=1 mostra simulação" grep -q 'simulação' <<<"$saida_sim"
conferir "JANGADA_SIMULAR=1 não chama hyprctl eval" [ ! -s "$tmp/eval.log" ]
conferir "JANGADA_SIMULAR=1 não cria arquivo de estado" [ ! -e "$estado_cmd/jangada/layouts/7" ]
conferir "JANGADA_SIMULAR=1 não envia notificação" [ ! -s "$tmp/notify.log" ]

# 8. Recusa de link simbólico, FIFO, diretório no alvo e limite de 64 entradas.
mkdir -p "$tmp/externo"
printf 'scrolling\n' >"$tmp/externo/1"
mkdir -p "$tmp/state_link_pasta/jangada"
ln -s "$tmp/externo" "$tmp/state_link_pasta/jangada/layouts"

if rodar_layout "$tmp/state_link_pasta" --listar >"$tmp/out" 2>"$tmp/err"; then
  falha "--listar deveria recusar pasta layouts como link simbólico"
else
  ok "--listar recusa pasta layouts como link simbólico"
fi
conferir "--listar em link de pasta não imprime nada" [ ! -s "$tmp/out" ]

printf '{"id": 2, "name": "2", "tiledLayout": "dwindle"}\n' >"$tmp/ws.json"
limpar_logs
if rodar_layout "$tmp/state_link_pasta" scrolling 2>"$tmp/err"; then
  falha "gravação deveria recusar pasta layouts como link simbólico"
else
  ok "gravação recusa pasta layouts como link simbólico"
fi
conferir "destino do link de pasta não recebe escrita" [ ! -e "$tmp/externo/2" ]
conferir "link de pasta impede chamada ao hyprctl eval" [ ! -s "$tmp/eval.log" ]

mkdir -p "$tmp/state_link_pai"
ln -s "$tmp/externo" "$tmp/state_link_pai/jangada"
if rodar_layout "$tmp/state_link_pai" --listar 2>"$tmp/err"; then
  falha "--listar deveria recusar componente pai como link simbólico"
else
  ok "--listar recusa componente pai como link simbólico"
fi

# Link simbólico, FIFO, diretório no alvo e arquivo >64 bytes.
mkdir -p "$tmp/state_misto/jangada/layouts" "$tmp/state_misto/jangada/layouts/5"
printf 'scrolling\n' >"$tmp/alvo_link"
ln -s "$tmp/alvo_link" "$tmp/state_misto/jangada/layouts/4"
mkfifo "$tmp/state_misto/jangada/layouts/6"
printf 'scrolling\n' >"$tmp/state_misto/jangada/layouts/7"
python3 -c 'import pathlib, sys; pathlib.Path(sys.argv[1]).write_bytes(b"scrolling" + b"x" * 100)' \
  "$tmp/state_misto/jangada/layouts/8"

saida_misto="$(timeout 5 env PATH="$tmp/bin:$PATH" JANGADA_PATH="$repo" \
  XDG_CONFIG_HOME="$tmp/cfg" XDG_STATE_HOME="$tmp/state_misto" \
  "$repo/bin/jangada-layout" --listar 2>"$tmp/err")"
rc_misto=$?
conferir "--listar com link simbólico, FIFO, diretório e arquivo >64 bytes termina sem travar" [ "$rc_misto" -eq 0 ]
conferir "--listar devolve apenas o arquivo regular válido (7 scrolling)" [ "$saida_misto" = "7 scrolling" ]

printf '{"id": 4, "name": "4", "tiledLayout": "dwindle"}\n' >"$tmp/ws.json"
limpar_logs
if rodar_layout "$tmp/state_misto" scrolling 2>"$tmp/err"; then
  falha "gravação sobre link simbólico deveria falhar"
else
  ok "gravação recusa link simbólico no arquivo alvo"
fi
conferir "alvo do link simbólico permanece intacto" [ "$(cat "$tmp/alvo_link")" = "scrolling" ]

printf '{"id": 4, "name": "4", "tiledLayout": "scrolling"}\n' >"$tmp/ws.json"
limpar_logs
if rodar_layout "$tmp/state_misto" dwindle 2>"$tmp/err"; then
  falha "remoção sobre link simbólico deveria falhar"
else
  ok "remoção recusa link simbólico no arquivo alvo"
fi
conferir "link simbólico permanece sem ser removido e alvo intacto" \
  [ -L "$tmp/state_misto/jangada/layouts/4" -a "$(cat "$tmp/alvo_link")" = "scrolling" ]

printf '{"id": 5, "name": "5", "tiledLayout": "scrolling"}\n' >"$tmp/ws.json"
limpar_logs
if rodar_layout "$tmp/state_misto" dwindle 2>"$tmp/err"; then
  falha "remoção sobre diretório no alvo deveria falhar"
else
  ok "remoção recusa diretório no arquivo alvo"
fi
conferir "diretório no alvo permanece sem ser removido" [ -d "$tmp/state_misto/jangada/layouts/5" ]

printf '{"id": 6, "name": "6", "tiledLayout": "dwindle"}\n' >"$tmp/ws.json"
limpar_logs
if timeout 5 env PATH="$tmp/bin:$PATH" JANGADA_PATH="$repo" \
  XDG_CONFIG_HOME="$tmp/cfg" XDG_STATE_HOME="$tmp/state_misto" \
  HYPRCTL_WS_JSON="$tmp/ws.json" HYPRCTL_EVAL_LOG="$tmp/eval.log" NOTIFY_LOG="$tmp/notify.log" \
  "$repo/bin/jangada-layout" scrolling 2>"$tmp/err"; then
  falha "gravação sobre FIFO deveria falhar"
else
  ok "gravação recusa FIFO sem travar"
fi

# Limite máximo de 64 entradas no --listar e ID > 999999 ignorado.
mkdir -p "$tmp/state_limite/jangada/layouts"
for i in $(seq 1 70); do
  printf 'scrolling\n' >"$tmp/state_limite/jangada/layouts/$i"
done
printf 'scrolling\n' >"$tmp/state_limite/jangada/layouts/1000000"
linhas_limite="$(rodar_layout "$tmp/state_limite" --listar 2>"$tmp/err" | wc -l)"
conferir "--listar limita saída a 64 workspaces" [ "$linhas_limite" -eq 64 ]

# 9. Contrato K3: bin/jangada-layout usa jangada_notificar e nunca chama notify-send diretamente.
conferir "bin/jangada-layout usa jangada_notificar (contrato K3)" \
  grep -q 'jangada_notificar' "$repo/bin/jangada-layout"
conferir "bin/jangada-layout não chama notify-send diretamente" \
  bash -c '! grep -q "notify-send" "$1"' _ "$repo/bin/jangada-layout"

((falhas == 0)) && echo "layout: tudo certo" || echo "layout: $falhas falha(s)"
exit $((falhas > 0))
