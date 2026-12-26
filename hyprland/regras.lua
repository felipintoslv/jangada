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
-- direito, com margem de 20. A janela define a própria altura: 190 com as barras
-- do som, 150 sem elas. Um size aqui imporia uma só.
hl.window_rule({
  name = "miniplayer",
  match = { class = "^org\\.jangada\\.miniplayer$" },
  float = true,
  pin = true,
  move = "monitor_w-window_w-20 monitor_h-window_h-20",
  no_initial_focus = true,
})

-- A janela fixada acompanha a troca de área e pode ficar com o foco, e aí
-- SUPER + W fecharia o miniplayer. O foco volta à janela da área usada por
-- último; na área vazia ele fica. ws.last_window não serve: depois de um clique
-- no miniplayer, ela é o próprio miniplayer ou vem vazia. no_focus também não:
-- os cliques deixariam de chegar.
hl.on("workspace.active", function(ws)
  local mini = "org.jangada.miniplayer"
  local ativa = ws and hl.get_active_window()
  if not ativa or ativa.class ~= mini then return end
  local alvo, menor
  for _, w in ipairs(ws:get_windows() or {}) do
    -- 0 é o foco mais recente; sem histórico, a janela fica por último.
    local ordem = w.focus_history_id or -1
    if ordem < 0 then ordem = math.huge end
    if w.class ~= mini and w.mapped and not w.hidden and (not alvo or ordem < menor) then
      alvo, menor = w, ordem
    end
  end
  if alvo then hl.dispatch(hl.dsp.focus({ window = alvo })) end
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
  border_color = (cores and cores.borda_agente) or "rgba(b9a8ffee)",
})

-- Diálogos pequenos e seletores flutuam.
hl.window_rule({
  name = "flutuar-dialogos",
  match = { class = "^(org\\.pulseaudio\\.pavucontrol|nm-connection-editor|blueman-manager)$" },
  float = true,
  size = "900 600",
  center = true,
})
