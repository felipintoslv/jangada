-- Layouts salvos por workspace (dwindle ou scrolling). Só verifica se a pasta
-- de estado existe; o conteúdo é lido pelo comando jangada-layout --listar,
-- sem executar nem carregar arquivos da pasta gravável de estado (regra 10).

local state_home = os.getenv("XDG_STATE_HOME")
if state_home == nil or state_home == "" then
  if j.home == nil or j.home == "" then
    return
  end
  state_home = j.home .. "/.local/state"
end
if state_home:sub(1, 1) ~= "/" or state_home:find("\0", 1, true) then
  return
end
if type(j.bin) ~= "string" or j.bin == "" or j.bin:find("\0", 1, true) then
  return
end

-- O "/." exige diretório: um FIFO no lugar da pasta falha com ENOTDIR sem travar.
local pasta = io.open(state_home .. "/jangada/layouts/.", "r")
if not pasta then
  return
end
pasta:close()

local function aspas_sh(s)
  return "'" .. s:gsub("'", "'\\''") .. "'"
end

local comando = aspas_sh(j.bin .. "/jangada-layout") .. " --listar"
local pipe = io.popen(comando, "r")
if pipe then
  local aplicadas = 0
  for linha in pipe:lines() do
    local id, modo = linha:match("^(%d+) (scrolling)$")
    if not id then
      id, modo = linha:match("^(%d+) (dwindle)$")
    end
    local num = id and tonumber(id)
    if id and num and num >= 1 and num <= 999999 and tostring(num) == id then
      hl.workspace_rule({ workspace = id, layout = modo })
      aplicadas = aplicadas + 1
      if aplicadas >= 64 then
        break
      end
    end
  end
  pipe:close()
end
