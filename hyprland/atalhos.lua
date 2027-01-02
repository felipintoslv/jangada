-- Atalhos de teclado. Para trocar um atalho, use hl.unbind(teclas) em
-- ~/.config/jangada/hypr/usuario.lua e registre o novo com j.atalho().

local SUPER = "SUPER"
local lancador

if j.interface() == "noctalia" then
  lancador = "qs -c noctalia-shell ipc call launcher toggle"
else
  lancador = "fuzzel --config " .. string.format("%q", j.config .. "/fuzzel/fuzzel.ini")
end

-- Programas
j.atalho(SUPER .. " + RETURN", "Terminal", j.cmd("jangada-terminal"))
j.atalho(SUPER .. " + SPACE", "Lançador de aplicativos", lancador)
j.atalho(SUPER .. " + ESCAPE", "Menu de energia", j.cmd("jangada-energia"))
j.atalho(SUPER .. " + C", "Calendário", j.cmd("jangada-calendario"))
j.atalho(SUPER .. " + V", "Histórico da área de transferência", j.cmd("jangada-area-transferencia"))
j.atalho(SUPER .. " + SLASH", "Mostrar todos os atalhos", j.cmd("jangada-atalhos"))
j.atalho(SUPER .. " + CTRL + L", "Bloquear a tela", j.cmd("jangada-bloquear"))
j.atalho(SUPER .. " + SHIFT + M", "Mostrar ou esconder o miniplayer", j.cmd("jangada-miniplayer"))

-- Agentes
j.atalho(SUPER .. " + A", "Nova tarefa", j.cmd("jangada-tarefas", "--nova"))
j.atalho(SUPER .. " + SHIFT + A", "Abrir central", j.cmd("jangada-tarefas"))
j.atalho(SUPER .. " + CTRL + A", "Mostrar central", j.cmd("jangada-tarefas"))
j.atalho(SUPER .. " + N", "Próximo agente que espera", "jangada-agentes --proximo")
j.atalho(SUPER .. " + SHIFT + N", "Agente focado antes do atual", "jangada-agentes --anterior")

-- Sessão
j.atalho(SUPER .. " + CTRL + R", "Recarregar e mostrar erros", j.cmd("jangada-recarregar"))
j.atalho(SUPER .. " + CTRL + T", "Trocar papel de parede e cores", j.cmd("jangada-tema", "--escolher"))
j.atalho(SUPER .. " + SHIFT + T", "Próximo tema", j.cmd("jangada-tema", "proximo"))
j.atalho(SUPER .. " + CTRL + B", "Mover a barra para a próxima borda", j.cmd("jangada-barra", "--posicao ciclo"))

-- Janelas
j.atalho(SUPER .. " + W", "Fechar janela", hl.dsp.window.close())
j.atalho(SUPER .. " + F", "Tela cheia", hl.dsp.window.fullscreen({ mode = "fullscreen" }))
j.atalho(SUPER .. " + ALT + F", "Largura total", hl.dsp.window.fullscreen({ mode = "maximized" }))
local function aspas_sh(s)
  return "'" .. s:gsub("'", "'\\''") .. "'"
end

j.atalho(SUPER .. " + T", "Alternar flutuante", hl.dsp.window.float({ action = "toggle" }))
j.atalho(SUPER .. " + J", "Alternar divisão", hl.dsp.layout("togglesplit"))
j.atalho(SUPER .. " + L", "Alternar layout entre dwindle e scrolling", aspas_sh(j.bin .. "/jangada-layout"))

local direcoes = {
  { tecla = "LEFT", d = "l", nome = "à esquerda" },
  { tecla = "RIGHT", d = "r", nome = "à direita" },
  { tecla = "UP", d = "u", nome = "acima" },
  { tecla = "DOWN", d = "d", nome = "abaixo" },
}
for _, x in ipairs(direcoes) do
  j.atalho(SUPER .. " + " .. x.tecla, "Foco " .. x.nome, hl.dsp.focus({ direction = x.d }))
  j.atalho(SUPER .. " + SHIFT + " .. x.tecla, "Trocar janela " .. x.nome, hl.dsp.window.swap({ direction = x.d }))
end

-- Workspaces 1 a 10 (tecla 0 corresponde ao 10)
for i = 1, 10 do
  local tecla = tostring(i % 10)
  j.atalho(SUPER .. " + " .. tecla, "Workspace " .. i, hl.dsp.focus({ workspace = tostring(i) }))
  j.atalho(SUPER .. " + SHIFT + " .. tecla, "Mover para workspace " .. i, hl.dsp.window.move({ workspace = tostring(i) }))
end

j.atalho(SUPER .. " + TAB", "Próximo workspace", hl.dsp.focus({ workspace = "e+1" }))
j.atalho(SUPER .. " + SHIFT + TAB", "Workspace anterior", hl.dsp.focus({ workspace = "e-1" }))
j.atalho(SUPER .. " + S", "Rascunho (workspace especial)", hl.dsp.workspace.toggle_special("rascunho"))
j.atalho(SUPER .. " + SHIFT + S", "Mover para o rascunho", hl.dsp.window.move({ workspace = "special:rascunho", follow = false }))

-- Mouse
--
-- Só em janela flutuante. Soltar uma janela em ladrilho no fim do arraste
-- derruba a sessão no Hyprland 0.57.2 (hyprwm/Hyprland#17232). O dispatcher age
-- na janela do alto sob o ponteiro, que pode não ser a ativa: por isso o
-- ponteiro precisa estar sobre a ativa, e ela não pode estar por baixo de uma em
-- tela cheia nem do workspace especial. O próprio Hyprland encerra o arraste ao
-- soltar o botão, sem passar por aqui.
local function flutuante_sob_o_ponteiro()
  local w, p = hl.get_active_window(), hl.get_cursor_pos()
  if not (w and p and w.floating) or (w.fullscreen or 0) ~= 0 then return false end
  if p.x < w.at.x or p.y < w.at.y or p.x >= w.at.x + w.size.x or p.y >= w.at.y + w.size.y then return false end
  -- A fixada fica acima de todas.
  if w.pinned then return true end
  local area = w.workspace
  if not area or (area.has_fullscreen and not w.allowed_over_fullscreen) then return false end
  return area.special or not hl.get_active_special_workspace()
end
local function so_flutuante(acao)
  return function()
    if flutuante_sob_o_ponteiro() then hl.dispatch(acao) end
  end
end
j.atalho(SUPER .. " + mouse:272", "Arrastar janela flutuante com o mouse",
  so_flutuante(hl.dsp.window.drag()), { mouse = true })
j.atalho(SUPER .. " + mouse:273", "Redimensionar janela flutuante com o mouse",
  so_flutuante(hl.dsp.window.resize()), { mouse = true })

-- Captura de tela
j.atalho("PRINT", "Capturar região", j.cmd("jangada-captura", "regiao"))
j.atalho("SHIFT + PRINT", "Capturar tela inteira", j.cmd("jangada-captura", "tela"))

-- Teclas de mídia (funcionam com a tela bloqueada)
local midia = { locked = true, repeating = true }
j.atalho("XF86AudioRaiseVolume", "Aumentar o volume", "wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+", midia)
j.atalho("XF86AudioLowerVolume", "Diminuir o volume", "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-", midia)
j.atalho("XF86AudioMute", "Mudo", "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle", { locked = true })
j.atalho("XF86AudioMicMute", "Mudo do microfone", "wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle", { locked = true })
j.atalho("XF86MonBrightnessUp", "Aumentar o brilho", "brightnessctl -e4 -n2 set 5%+", midia)
j.atalho("XF86MonBrightnessDown", "Diminuir o brilho", "brightnessctl -e4 -n2 set 5%-", midia)
j.atalho("XF86AudioPlay", "Tocar ou pausar", "playerctl play-pause", { locked = true })
j.atalho("XF86AudioPause", "Tocar ou pausar", "playerctl play-pause", { locked = true })
j.atalho("XF86AudioNext", "Próxima faixa", "playerctl next", { locked = true })
j.atalho("XF86AudioPrev", "Faixa anterior", "playerctl previous", { locked = true })
