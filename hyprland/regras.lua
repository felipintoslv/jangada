-- Regras de janelas. Os padrões de class e title são expressões regulares do
-- Hyprland (não padrões do Lua); por isso o ponto é escapado com \\.

hl.window_rule({
  name = "ignorar-maximizar",
  match = { class = ".*" },
  suppress_event = "maximize",
})

hl.window_rule({
  name = "corrigir-arrasto-xwayland",
  match = { class = "^$", title = "^$", xwayland = true, float = true, fullscreen = false, pin = false },
  no_focus = true,
})

-- Monitor de sistema (btop/htop): janela flutuante no centro.
hl.window_rule({
  name = "monitor-sistema",
  match = { class = "^org\\.jangada\\.monitor$" },
  float = true,
  size = "1150 720",
  center = true,
})

-- Calendário interativo: janela flutuante no centro.
hl.window_rule({
  name = "calendario",
  match = { class = "^org\\.jangada\\.calendario$" },
  float = true,
  size = "760 540",
  center = true,
})

-- Miniplayer: flutua fixado em todas as áreas de trabalho, no canto inferior
-- direito. A janela tem 380 por 150; a posição desconta isso e a margem de 20.
hl.window_rule({
  name = "miniplayer",
  match = { class = "^org\\.jangada\\.miniplayer$" },
  float = true,
  pin = true,
  size = "380 150",
  move = "monitor_w-400 monitor_h-170",
  no_initial_focus = true,
})

-- A janela fixada acompanha a troca de área e pode ficar com o foco, e aí
-- SUPER + W fecharia o miniplayer. O foco volta à última janela da área; na
-- área vazia ele fica. no_focus não serve: os cliques deixariam de chegar.
hl.on("workspace.active", function(ws)
  local ultima = ws and ws.last_window
  if not ultima or ultima.class == "org.jangada.miniplayer" then return end
  local ativa = hl.get_active_window()
  if ativa and ativa.class == "org.jangada.miniplayer" then
    hl.dispatch(hl.dsp.focus({ window = ultima }))
  end
end)

-- Janelas de agentes e do Jangada Core: borda de outra cor para distinguir
-- dos terminais comuns.
hl.window_rule({
  name = "janela-agente",
  match = { class = "^org\\.jangada\\.(agente|shell)$" },
  tag = "+agente",
})

local cores = j.opcional("cores")
hl.window_rule({
  name = "borda-agente",
  match = { tag = "agente" },
  border_color = (cores and cores.borda_agente) or "rgba(e0a458ee)",
})

-- Diálogos pequenos e seletores flutuam.
hl.window_rule({
  name = "flutuar-dialogos",
  match = { class = "^(org\\.pulseaudio\\.pavucontrol|nm-connection-editor|blueman-manager)$" },
  float = true,
  size = "900 600",
  center = true,
})
