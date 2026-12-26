#!/usr/bin/env bash
# Testa, em repositórios temporários, o que chega à cópia instalada: o
# jangada-sistema-update só aplica commits novos da origem com confirmação e,
# com allowed_signers, só os assinados; o install.sh recusa a cópia de
# trabalho e os worktrees. pacman, checkupdates, sudo, paru e tmux são
# substituídos por scripts falsos.
#
# Uso: testes/update.sh
set -uo pipefail
export LC_ALL=C.UTF-8
cd "$(dirname "$0")/.." || exit 1
repo_jangada="$PWD"
falhas=0
ok()    { printf 'ok    %s\n' "$*"; }
falha() { printf 'FALHA %s\n' "$*"; falhas=$((falhas + 1)); }
conferir() { local d="$1"; shift; if "$@"; then ok "$d"; else falha "$d"; fi; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# Nada da configuração do git do usuário (assinatura, ganchos) entra no teste.
export GIT_CONFIG_GLOBAL="$tmp/gitconfig" GIT_CONFIG_NOSYSTEM=1
: >"$GIT_CONFIG_GLOBAL"
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" XDG_STATE_HOME="$tmp/home/.local/state"
mkdir -p "$HOME" "$XDG_CONFIG_HOME" "$XDG_STATE_HOME"
unset HYPRLAND_INSTANCE_SIGNATURE JANGADA_SESSAO JANGADA_REPO JANGADA_SIMULAR

# Comandos do sistema falsos: registram a chamada e não alteram nada.
falsos="$tmp/falsos"; mkdir -p "$falsos"
registro="$tmp/chamadas"
cat >"$falsos/pacman" <<EOF
#!/bin/sh
echo "pacman \$*" >>"$registro"
case "\$1" in -Q*) exit 1 ;; esac
exit 0
EOF
cat >"$falsos/sudo" <<EOF
#!/bin/sh
echo "sudo \$*" >>"$registro"
exec "\$@"
EOF
cat >"$falsos/checkupdates" <<'EOF'
#!/bin/sh
exit 2
EOF
cat >"$falsos/paru" <<EOF
#!/bin/sh
echo "paru \$*" >>"$registro"
exit 0
EOF
cat >"$falsos/yay" <<EOF
#!/bin/sh
echo "yay \$*" >>"$registro"
exit 0
EOF
cat >"$falsos/tmux" <<'EOF'
#!/bin/sh
for a in "$@"; do [ "$a" = has-session ] && exit 1; done
exit 0
EOF
chmod +x "$falsos"/*
export PATH="$falsos:$PATH"

# Origem (a cópia de trabalho) com o bin/ atual e sem migrações; a cópia
# instalada é um clone dela, como na máquina.
origem="$tmp/origem"; instalado="$tmp/instalado"
mkdir -p "$origem/migrations"
cp -R "$repo_jangada/bin" "$origem/"
echo "migrações" >"$origem/migrations/README.md"
git -C "$origem" init --quiet -b main
git -C "$origem" add -A
git -C "$origem" commit --quiet -m "feat(base): início"
git clone --quiet "$origem" "$instalado"
export JANGADA_PATH="$instalado"

marca="$HOME/migracao-nova"
cat >"$origem/migrations/900-teste.sh" <<'EOF'
touch "$HOME/migracao-nova"
EOF
git -C "$origem" add -A
git -C "$origem" commit --quiet -m $'feat(teste): migração \e[2Jnova'
novo="$(git -C "$origem" rev-parse HEAD)"
antes="$(git -C "$instalado" rev-parse HEAD)"

atualizar() { (cd "$tmp" && "$instalado/bin/jangada-sistema-update") >"$tmp/saida" 2>&1; rc=$?; }
head_instalado() { git -C "$instalado" rev-parse HEAD; }

echo "== jangada-sistema-update"

atualizar <<<n
conferir "resposta n: termina sem erro ($rc)" test "$rc" -eq 0
conferir "resposta n: cópia instalada não avança" test "$(head_instalado)" = "$antes"
conferir "resposta n: migração nova não roda" test ! -e "$marca"
conferir "resposta n: pacman -Syu roda mesmo assim" grep -q 'sudo pacman -Syu' "$registro"
conferir "mostra o commit novo" grep -q 'migração \[2Jnova' "$tmp/saida"
conferir "assunto sem o caractere ESC" bash -c '! grep -q $'"'"'\e'"'"' "$1"' _ "$tmp/saida"
conferir "destaca a mudança em migrations/" grep -q '^   migrations/900-teste.sh' "$tmp/saida"
conferir "avisa que não aplicou" grep -q 'não aplicadas' "$tmp/saida"
conferir "checkupdates sem atualização não é falha" bash -c '! grep -q "checkupdates falhou" "$1"' _ "$tmp/saida"

atualizar </dev/null
conferir "sem terminal: termina sem erro ($rc)" test "$rc" -eq 0
conferir "sem terminal: cópia instalada não avança" test "$(head_instalado)" = "$antes"
conferir "sem terminal: migração nova não roda" test ! -e "$marca"

atualizar <<<s
conferir "resposta s: termina sem erro ($rc)" test "$rc" -eq 0
conferir "resposta s: cópia instalada avança" test "$(head_instalado)" = "$novo"
conferir "resposta s: migração nova roda" test -e "$marca"

# A origem reescrita (não avança em linha reta) é recusada como antes.
git -C "$origem" commit --quiet --amend -m "fix(teste): reescrito"
atualizar <<<s
conferir "origem reescrita: termina sem erro ($rc)" test "$rc" -eq 0
conferir "origem reescrita: cópia instalada não muda" test "$(head_instalado)" = "$novo"
conferir "origem reescrita: explica a recusa" grep -q 'não avança em linha reta' "$tmp/saida"


echo "== assinaturas"

# Com allowed_signers, a cópia instalada só avança por commits assinados. A
# assinatura é feita aqui com o git; quem assina no dia a dia é o Core.
# A origem foi reescrita acima: volta ao commit que a cópia instalada tem.
git -C "$origem" reset --quiet --hard "$novo"
atualizar <<<s
mkdir -p "$HOME/.ssh" "$XDG_CONFIG_HOME/jangada"
ssh-keygen -q -t ed25519 -N '' -C t -f "$HOME/.ssh/id_ed25519"
ssh-keygen -q -t ed25519 -N '' -C outra -f "$tmp/outra"
printf 't@t namespaces="git" %s\n' "$(cat "$HOME/.ssh/id_ed25519.pub")" >"$XDG_CONFIG_HOME/jangada/allowed_signers"
assinatura() { git -C "$origem" -c gpg.ssh.allowedSignersFile="$XDG_CONFIG_HOME/jangada/allowed_signers" log -1 --format=%G? "$1"; }

echo c1 >"$origem/c1.txt"
git -C "$origem" add c1.txt
git -C "$origem" commit --quiet -m "feat(teste): sem assinatura"
antes_ass="$(head_instalado)"
atualizar <<<s
conferir "sem assinatura: a cópia instalada não avança" test "$(head_instalado)" = "$antes_ass"
conferir "sem assinatura: diz o commit" \
  bash -c 'grep -q "sem assinatura válida" "$1" && grep -q "feat(teste): sem assinatura" "$1"' _ "$tmp/saida"

git -C "$origem" -c gpg.format=ssh -c user.signingkey="$HOME/.ssh/id_ed25519" \
  commit --quiet --amend --no-edit -S
conferir "assinado: o commit tem assinatura válida" [ "$(assinatura HEAD)" = G ]
c1="$(git -C "$origem" rev-parse HEAD)"
atualizar <<<s
conferir "assinado: a cópia instalada avança" test "$(head_instalado)" = "$c1"

echo c2 >"$origem/c2.txt"
git -C "$origem" add c2.txt
git -C "$origem" -c gpg.format=ssh -c user.signingkey="$tmp/outra" commit --quiet -S -m "feat(teste): outra chave"
atualizar <<<s
conferir "outra chave: a cópia instalada não avança" test "$(head_instalado)" = "$c1"
rm -f "$XDG_CONFIG_HOME/jangada/allowed_signers"
git -C "$origem" reset --quiet --hard "$c1"


echo "== barra depois da atualização"

# waybar falsa: o processo tem o nome e os argumentos da de verdade e anota
# quando sobe. O hyprctl e o notify-send são falsos, e o JANGADA_CONFIG
# temporário separa esta barra da que estiver aberta na máquina.
# O Core manda RTMIN+10 a todo processo chamado waybar quando um agente muda de
# estado, e a falsa morreria com ele. Ignorado aqui, o sinal já nasce ignorado
# nos filhos, inclusive na barra que a atualização abre.
trap '' RTMIN+10
cat >"$falsos/waybar" <<EOF
#!/bin/bash
echo "\$\$" >>"$tmp/barras"
read -r -t 50 _ <> <(:)
EOF
for c in hyprctl notify-send; do printf '#!/bin/sh\nexit 0\n' >"$falsos/$c"; done
chmod +x "$falsos"/{waybar,hyprctl,notify-send}
encerrar_barras() { local p; while read -r p; do kill "$p" 2>/dev/null; done < <(cat "$tmp/barras" 2>/dev/null); return 0; }
trap 'encerrar_barras; rm -rf "$tmp"' EXIT
export HYPRLAND_INSTANCE_SIGNATURE=teste-update
unset WAYLAND_DISPLAY
pessoal="$XDG_CONFIG_HOME/jangada/waybar"
mkdir -p "$pessoal" "$origem/menus" "$origem/default"
cp "$repo_jangada/waybar/config.jsonc" "$pessoal/"
echo '/* meu */' >"$pessoal/style.css"
cp -R "$repo_jangada/waybar" "$origem/"
cp -R "$repo_jangada/menus/miniplayer" "$origem/menus/"
ln -s ../waybar "$origem/default/waybar"
publicar() { git -C "$origem" add -A; git -C "$origem" commit --quiet -m "$1"; }
publicar "feat(teste): barra"
atualizar <<<s

subidas() { wc -l <"$tmp/barras"; }
no_ar() { tail -n 1 "$tmp/barras"; }
esperar_subida() { local i; for ((i = 0; i < 50; i++)); do (($(subidas) > $1)) && return 0; sleep 0.1; done; return 1; }
# Sobe uma barra pelo comando de verdade; os argumentos são variáveis para ela.
subir() {
  encerrar_barras; : >"$tmp/barras"
  env "$@" setsid -f "$instalado/bin/jangada-barra" </dev/null >/dev/null 2>&1
  esperar_subida 0
}
# Atualiza e confere que a barra no ar não foi tocada.
intacta() {
  local antes; antes="$(no_ar)"
  atualizar <<<"${2:-s}"
  sleep 0.6
  conferir "$1: a barra não é tocada" bash -c '[ "$1" = 1 ] && kill -0 "$2"' _ "$(subidas)" "$antes"
}
# Atualiza e confere que a barra foi trocada por outra, solta do terminal.
trocada() {
  local antes; antes="$(no_ar)"
  atualizar <<<s
  esperar_subida 1
  conferir "$1: a barra é reiniciada uma vez" \
    bash -c '[ "$1" = 2 ] && ! kill -0 "$2" 2>/dev/null && kill -0 "$3"' _ "$(subidas)" "$antes" "$(no_ar)"
}

conferir "barra falsa no ar" subir
kill -s RTMIN+10 "$(no_ar)"; sleep 0.2
conferir "o sinal do Core não derruba a barra falsa" kill -0 "$(no_ar)"
conferir "sem barra no ar, a atualização anterior não abriu nenhuma" bash -c '! grep -q "reiniciando a barra" "$1"' _ "$tmp/saida"
intacta "sem novidade"
echo x >"$origem/outro.txt"; publicar "feat(teste): fora da barra"
intacta "mudança fora da barra"
conferir "mudança fora da barra: foi aplicada" test -e "$instalado/outro.txt"
echo '/* novo */' >>"$origem/waybar/base.css"; publicar "feat(teste): estilo da barra"
intacta "mudança na barra recusada" n
trocada "mudança em waybar/"
conferir "a barra nova fica fora da sessão do terminal" \
  [ "$(ps -o sid= -p "$(no_ar)" | tr -d ' ')" != "$(ps -o sid= -p $$ | tr -d ' ')" ]
for arquivo in bin/jangada-barra menus/miniplayer/barra.py; do
  subir
  echo '# novo' >>"$origem/$arquivo"; publicar "feat(teste): $arquivo"
  trocada "mudança em $arquivo"
done
n=900
for arquivo in config.jsonc style.css; do
  subir
  n=$((n + 1))
  comentario='// novo'; [[ "$arquivo" == style.css ]] && comentario='/* novo */'
  printf 'echo "%s" >>"$XDG_CONFIG_HOME/jangada/waybar/%s"\n' "$comentario" "$arquivo" >"$origem/migrations/$n-barra.sh"
  publicar "feat(teste): migração de $arquivo"
  trocada "migração que muda o $arquivo pessoal"
done

mudar() { echo "/* $1 */" >>"$origem/waybar/base.css"; publicar "feat(teste): $1"; }
subir
echo 'JANGADA_INTERFACE=noctalia' >"$XDG_CONFIG_HOME/jangada/jangada.conf"
mudar "modo noctalia"; intacta "modo noctalia"
rm -f "$XDG_CONFIG_HOME/jangada/jangada.conf"
subir HYPRLAND_INSTANCE_SIGNATURE=outra-sessao
mudar "barra de outra sessão"; intacta "barra de outra sessão"
subir
cp "$falsos/pacman" "$tmp/pacman-certo"
printf '#!/bin/sh\nexit 1\n' >"$falsos/pacman"
mudar "pacman falhou"; intacta "pacman falhou"
conferir "pacman falhou: avisa que a barra mudou" grep -q 'a barra mudou e não foi reiniciada' "$tmp/saida"
cp "$tmp/pacman-certo" "$falsos/pacman"
encerrar_barras; : >"$tmp/barras"
mudar "sem barra no ar"
atualizar <<<s
sleep 0.6
conferir "sem barra no ar: nenhuma é aberta" [ "$(subidas)" = 0 ]
unset HYPRLAND_INSTANCE_SIGNATURE
rm -rf "$pessoal"


echo "== install.sh só da cópia instalada"

# Cópia só com o install.sh, a lib, a configuração e uma etapa que só marca
# que rodou.
inst="$tmp/inst"; mkdir -p "$inst/install" "$inst/bin"
cp "$repo_jangada/install.sh" "$inst/"
echo 'touch "$HOME/etapa-rodou"' >"$inst/install/00-teste.sh"
cp "$repo_jangada/install/lib.sh" "$inst/install/"
cp "$repo_jangada/bin/jangada-shell-config" "$inst/bin/"
git -C "$inst" init --quiet -b main
git -C "$inst" add -A
git -C "$inst" commit --quiet -m "feat(base): instalação"
instalar() { env -u JANGADA_PATH "$@" >"$tmp/saida" 2>&1; }
mkdir -p "$XDG_CONFIG_HOME/jangada"

instalar "$inst/install.sh"; rc=$?
conferir "instala de um clone comum ($rc)" test "$rc" -eq 0
conferir "a etapa rodou" test -e "$HOME/etapa-rodou"
rm -f "$HOME/etapa-rodou"

printf 'JANGADA_REPO=%s\n' "$inst" >"$XDG_CONFIG_HOME/jangada/jangada.conf"
instalar "$inst/install.sh"; rc=$?
conferir "recusa a cópia de trabalho ($rc)" test "$rc" -ne 0
conferir "diz por que recusou" grep -q 'cópia de trabalho (JANGADA_REPO)' "$tmp/saida"
conferir "nenhuma etapa rodou" test ! -e "$HOME/etapa-rodou"
instalar env JANGADA_SIMULAR=1 "$inst/install.sh"; rc=$?
conferir "simula na cópia de trabalho ($rc)" test "$rc" -eq 0
conferir "a simulação avisa" grep -q 'só a simulação roda daqui' "$tmp/saida"
rm -f "$XDG_CONFIG_HOME/jangada/jangada.conf"

git -C "$inst" worktree add --quiet -b agente/inst "$tmp/inst-wt" main
instalar "$tmp/inst-wt/install.sh"; rc=$?
conferir "recusa um worktree ($rc)" test "$rc" -ne 0

mkdir -p "$HOME/.local/share/jangada-worktrees"
git clone --quiet "$inst" "$HOME/.local/share/jangada-worktrees/copia"
instalar "$HOME/.local/share/jangada-worktrees/copia/install.sh"; rc=$?
conferir "recusa um clone em JANGADA_WORKTREES ($rc)" test "$rc" -ne 0

if ((falhas)); then
  echo "--- última saída"; cat "$tmp/saida"
  echo "$falhas falha(s)"
  exit 1
fi
echo "tudo certo"
