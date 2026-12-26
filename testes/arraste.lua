-- Testa o arraste e o redimensionamento com o mouse (hyprland/atalhos.lua) com
-- uma imitação da API "hl": só a janela flutuante ativa, sob o ponteiro e fora
-- da tela cheia. Confere também que o ajuste pessoal do dono, com hl.unbind e
-- hl.bind, substitui o padrão sem deixar dois atalhos.
--
-- Uso: lua testes/arraste.lua <raiz-do-repositorio>

local raiz = arg[1] or "."
local falhas = 0
local function conferir(descricao, condicao)
  print((condicao and "ok    " or "FALHA ") .. descricao)
  if not condicao then falhas = falhas + 1 end
end

local function imitacao(nome)
  return setmetatable({}, {
    __index = function(_, k) return imitacao(nome .. "." .. k) end,
    __call = function() return { dispatcher = nome } end,
  })
end

local binds, feitos = {}, {}
local ativa, ponteiro, especial
hl = {
  dsp = imitacao("hl.dsp"),
  config = function() end,
  -- Como no Hyprland: o bind acumula, e o unbind tira todos os da tecla.
  bind = function(teclas, acao, opcoes) table.insert(binds, { teclas = teclas, acao = acao, opcoes = opcoes or {} }) end,
  unbind = function(teclas)
    for i = #binds, 1, -1 do
      if binds[i].teclas == teclas then table.remove(binds, i) end
    end
  end,
  dispatch = function(d) table.insert(feitos, d.dispatcher) end,
  get_active_window = function() return ativa end,
  get_cursor_pos = function() return ponteiro end,
  get_active_special_workspace = function() return especial end,
}
JANGADA_PATH = raiz
dofile(raiz .. "/hyprland/ajudantes.lua")
j.conf = {}
dofile(raiz .. "/hyprland/atalhos.lua")

local function da_tecla(teclas)
  local achados = {}
  for _, b in ipairs(binds) do
    if b.teclas == teclas then achados[#achados + 1] = b end
  end
  return achados
end

-- Janela em 100,100 com 380 por 190, no centro dela o ponteiro.
local function janela(extra)
  local w = { floating = true, fullscreen = 0, pinned = false, allowed_over_fullscreen = false,
    at = { x = 100, y = 100 }, size = { x = 380, y = 190 }, workspace = { has_fullscreen = false, special = false } }
  for k, v in pairs(extra or {}) do w[k] = v end
  return w
end
local CENTRO = { x = 290.5, y = 195.2 }

local function casos(teclas, dispatcher)
  local function caso(descricao, vale, w, p, esp)
    ativa, ponteiro, especial, feitos = w, p, esp, {}
    local certo, erro = pcall(da_tecla(teclas)[1].acao)
    conferir(teclas .. ": " .. descricao .. (certo and "" or " (" .. tostring(erro) .. ")"),
      certo and #feitos == (vale and 1 or 0) and feitos[1] == (vale and dispatcher or nil))
  end
  caso("flutuante sob o ponteiro", true, janela(), CENTRO)
  caso("ladrilho", false, janela({ floating = false }), CENTRO)
  caso("flutuante em tela cheia", false, janela({ fullscreen = 2 }), CENTRO)
  caso("flutuante com largura total", false, janela({ fullscreen = 1 }), CENTRO)
  caso("ladrilho em tela cheia", false, janela({ floating = false, fullscreen = 2 }), CENTRO)
  for nome, p in pairs({ ["à esquerda"] = { x = 99, y = 150 }, ["acima"] = { x = 150, y = 99 },
    ["à direita"] = { x = 480, y = 150 }, ["abaixo"] = { x = 150, y = 290 } }) do
    caso("ponteiro fora, " .. nome, false, janela(), p)
  end
  caso("primeiro ponto da janela", true, janela(), { x = 100, y = 100 })
  caso("último ponto da janela", true, janela(), { x = 479, y = 289 })
  caso("sem janela ativa", false, nil, CENTRO)
  caso("sem ponteiro", false, janela(), nil)
  caso("fullscreen ausente conta como fora da tela cheia", true, (function()
    local w = janela(); w.fullscreen = nil; return w
  end)(), CENTRO)

  -- Nestes, o dispatcher pegaria a janela de cima, talvez em ladrilho.
  local cheia = { has_fullscreen = true, special = false }
  caso("flutuante por baixo de outra em tela cheia", false, janela({ workspace = cheia }), CENTRO)
  caso("flutuante por cima de outra em tela cheia", true,
    janela({ workspace = cheia, allowed_over_fullscreen = true }), CENTRO)
  caso("flutuante por baixo do workspace especial", false, janela(), CENTRO, { special = true })
  caso("flutuante dentro do workspace especial", true,
    janela({ workspace = { has_fullscreen = false, special = true } }), CENTRO, { special = true })
  caso("fixada, como o miniplayer, vale nos dois", true,
    janela({ pinned = true, workspace = cheia }), CENTRO, { special = true })
end

for teclas, dispatcher in pairs({ ["SUPER + mouse:272"] = "hl.dsp.window.drag", ["SUPER + mouse:273"] = "hl.dsp.window.resize" }) do
  local achados = da_tecla(teclas)
  conferir(teclas .. ": um atalho só, de mouse e com descrição",
    #achados == 1 and achados[1].opcoes.mouse == true and achados[1].opcoes.description ~= nil)
  casos(teclas, dispatcher)
end

-- O ajuste pessoal do dono, no fim do usuario.lua, carregado depois do padrão.
local PESSOAL = [[
local SUPER = "SUPER"
hl.unbind(SUPER .. " + mouse:272")
hl.unbind(SUPER .. " + mouse:273")
hl.bind(SUPER .. " + mouse:272", function()
  local w, p = hl.get_active_window(), hl.get_cursor_pos()
  if not (w and p and w.floating) or (w.fullscreen or 0) ~= 0 then return end
  if p.x < w.at.x or p.y < w.at.y or p.x >= w.at.x + w.size.x or p.y >= w.at.y + w.size.y then return end
  hl.dispatch(hl.dsp.window.drag())
end, { mouse = true, description = "Arrastar janela flutuante com o mouse" })
hl.config({ general = { resize_on_border = false } })
]]
local antes = da_tecla("SUPER + mouse:272")[1].acao
conferir("ajuste pessoal: carrega sem erro", pcall(assert(load(PESSOAL))))
local depois = da_tecla("SUPER + mouse:272")
conferir("ajuste pessoal: um só atalho de mouse:272, o dele", #depois == 1 and depois[1].acao ~= antes)
conferir("ajuste pessoal: o mouse:273 continua desligado", #da_tecla("SUPER + mouse:273") == 0)
ativa, ponteiro, especial, feitos = janela(), CENTRO, nil, {}
depois[1].acao()
conferir("ajuste pessoal: arrasta uma vez só", #feitos == 1 and feitos[1] == "hl.dsp.window.drag")

print(falhas == 0 and "tudo certo" or falhas .. " falha(s)")
os.exit(falhas == 0 and 0 or 1)
