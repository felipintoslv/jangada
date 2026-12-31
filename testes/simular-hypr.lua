-- Executa a configuração do jangada com uma imitação da API "hl" do Hyprland,
-- para achar erros de execução (funções inexistentes, variáveis nulas) sem
-- precisar do Hyprland. Não valida se as opções existem no Hyprland real.
--
-- Uso: lua5.4 testes/simular-hypr.lua <raiz-do-repositorio> [xdg-config-home] [xdg-state-home]

local raiz = arg[1] or "."
local registro = { binds = 0, regras = 0, regras_workspace = 0, configs = 0, envs = 0, eventos = 0 }

local function imitacao(nome)
  return setmetatable({}, {
    __index = function(_, k) return imitacao(nome .. "." .. k) end,
    __call = function(_, ...) return { dispatcher = nome, args = { ... } } end,
  })
end

hl = {
  dsp = imitacao("hl.dsp"),
  config = function(t) assert(type(t) == "table", "hl.config espera tabela"); registro.configs = registro.configs + 1 end,
  env = function(k, v) assert(type(k) == "string" and type(v) == "string", "hl.env(" .. tostring(k) .. ")"); registro.envs = registro.envs + 1 end,
  bind = function(teclas, acao, opcoes)
    assert(type(teclas) == "string", "hl.bind: teclas")
    assert(type(acao) == "table" or type(acao) == "function", "hl.bind: ação inválida para " .. teclas)
    assert(opcoes == nil or type(opcoes) == "table", "hl.bind: opções")
    registro.binds = registro.binds + 1
  end,
  unbind = function() end,
  window_rule = function(t)
    assert(type(t.match) == "table", "window_rule sem match: " .. tostring(t.name))
    for campo, valor in pairs(t.match) do
      if type(valor) == "string" and valor:find("%%") then
        error("window_rule " .. t.name .. ": padrão com % (Lua) em " .. campo .. "; use regex do Hyprland")
      end
    end
    registro.regras = registro.regras + 1
  end,
  workspace_rule = function(t)
    assert(type(t) == "table", "hl.workspace_rule espera tabela")
    assert(type(t.workspace) == "string" and t.workspace ~= "", "hl.workspace_rule: workspace inválido")
    assert(t.layout == "dwindle" or t.layout == "scrolling",
      "hl.workspace_rule: layout inválido: " .. tostring(t.layout))
    registro.regras_workspace = registro.regras_workspace + 1
  end,
  layer_rule = function() end,
  get_windows = function() return {} end,
  get_config = function() return true end,
  curve = function() end,
  animation = function(t) assert(t.leaf, "animation sem leaf") end,
  gesture = function() end,
  monitor = function(t) assert(t.output, "monitor sem output") end,
  exec_cmd = function(c) assert(type(c) == "string", "exec_cmd") end,
  on = function(evento, f)
    assert(type(f) == "function")
    registro.eventos = registro.eventos + 1
    f() -- executa o corpo para achar erros dentro dele
  end,
}

local function aspas_sh(s)
  return "'" .. s:gsub("'", "'\\''") .. "'"
end

local popen_original = io.popen
if raiz:sub(1, 1) ~= "/" then
  local p = assert(popen_original("realpath " .. aspas_sh(raiz), "r"))
  raiz = assert(p:read("*l"))
  p:close()
end
local state_falso = arg[3]
local remover_state = false
if state_falso == nil or state_falso == "" then
  local p = assert(popen_original("mktemp -d", "r"))
  state_falso = assert(p:read("*l"))
  p:close()
  remover_state = true
end

-- O Hyprland inclui a pasta da configuração principal no caminho de módulos.
-- Ela entra no fim, depois do ./?.lua, que é o pior caso: sem o bootstrap tirar
-- a pasta atual, um usuario.lua nela seria carregado no lugar deste.
package.path = package.path .. ";" .. raiz .. "/config/hypr/?.lua"
os.getenv_original = os.getenv
local cfg_falso = (arg[2] and arg[2] ~= "") and arg[2] or nil
local env_falso = {
  JANGADA_PATH = raiz,
  XDG_CONFIG_HOME = cfg_falso,
  XDG_STATE_HOME = state_falso,
}
os.getenv = function(k) return env_falso[k] or os.getenv_original(k) end
io.popen = function(cmd, modo)
  local prefixo = "XDG_STATE_HOME=" .. aspas_sh(state_falso)
    .. " JANGADA_PATH=" .. aspas_sh(raiz)
  if cfg_falso then
    prefixo = prefixo .. " XDG_CONFIG_HOME=" .. aspas_sh(cfg_falso)
  end
  return popen_original(prefixo .. " " .. cmd, modo)
end

local ok, erro = pcall(dofile, raiz .. "/config/hypr/hyprland.lua")
if remover_state then
  os.execute("rm -rf " .. aspas_sh(state_falso))
end
if not ok then
  error(erro, 0)
end

print(string.format("ok: %d atalhos, %d regras, %d regras de workspace, %d blocos de config, %d variáveis, %d eventos",
  registro.binds, registro.regras, registro.regras_workspace, registro.configs, registro.envs, registro.eventos))
