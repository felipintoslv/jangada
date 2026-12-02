#!/usr/bin/env bash
# Testa a prévia comparativa da aba Coordenadores (docs/previas/coordenadores-20261202):
# capturas das 8 combinações, recusa de destino existente, dados inválidos, texto puro,
# ausência de dados reais nos arquivos versionados e nenhuma escrita no HOME nem no XDG.
#
# Uso: testes/previa-coordenadores.sh
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
falhas=0
ok()    { printf 'ok    %s\n' "$*"; }
falha() { printf 'FALHA %s\n' "$*"; falhas=$((falhas + 1)); }

if ! python3 -c 'import PyQt6.QtWidgets' 2>/dev/null; then
  echo "PyQt6 ausente; testes da prévia ignorados"
  [[ -n "${CI:-}" ]] && exit 1
  exit 0
fi

pasta=docs/previas/coordenadores-20261202
previa="$pasta/previa.py"
agora=2026-12-02T10:00:00-03:00
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/casa" "$tmp/config" "$tmp/cache" "$tmp/estado" "$tmp/dados" "$tmp/saida"
# Ambiente de fora do isolamento: método de entrada do Qt e barramento de sessão herdados.
# A prévia precisa neutralizá-los sozinha; o teste não os retira.
export QT_QPA_PLATFORM=offscreen HOME="$tmp/casa" XDG_CONFIG_HOME="$tmp/config" \
  XDG_CACHE_HOME="$tmp/cache" XDG_STATE_HOME="$tmp/estado" XDG_DATA_HOME="$tmp/dados" \
  QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx GTK_IM_MODULE=fcitx \
  DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/$UID/bus}"
unset XDG_RUNTIME_DIR
marca="$tmp/marca"; : >"$marca"

rodar() { python3 -B "$previa" --agora "$agora" "$@"; }

# Conferência de um PNG: tamanho pedido e mais de uma cor.
cat >"$tmp/png.py" <<'PY'
import sys
from PyQt6.QtGui import QImage
imagem = QImage(sys.argv[1])
largura, altura = (int(n) for n in sys.argv[2].split('x'))
if imagem.isNull() or (imagem.width(), imagem.height()) != (largura, altura):
    sys.exit(f'tamanho {imagem.width()}x{imagem.height()}, esperado {largura}x{altura}')
cores = {imagem.pixel(x, y) for x in range(0, largura, 5) for y in range(0, altura, 5)}
if len(cores) < 3:
    sys.exit(f'só {len(cores)} cor(es) na imagem')
PY

for proposta in a b; do
  for tema in claro escuro; do
    for tamanho in 1200x780 700x460; do
      nome="$proposta-$tema-$tamanho"
      if saida="$(rodar --proposta "$proposta" --tema "$tema" --tamanho "$tamanho" --captura "$tmp/saida/$nome.png" 2>&1)" \
         && erro="$(python3 -B "$tmp/png.py" "$tmp/saida/$nome.png" "$tamanho" 2>&1)"; then
        ok "captura $nome"
      else
        falha "captura $nome: ${saida:-}${erro:-}"
      fi
      if [[ -f "$pasta/$nome.png" ]]; then
        erro="$(python3 -B "$tmp/png.py" "$pasta/$nome.png" "$tamanho" 2>&1)" \
          && ok "captura versionada $nome" || falha "captura versionada $nome: $erro"
      else
        falha "captura versionada ausente: $pasta/$nome.png"
      fi
    done
  done
done

# Com escala do Qt maior que 1, o PNG continua no tamanho pedido.
for tamanho in 700x460 1200x780; do
  if saida="$(QT_SCALE_FACTOR=2 rodar --tamanho "$tamanho" --captura "$tmp/saida/escala-$tamanho.png" 2>&1)" \
     && erro="$(python3 -B "$tmp/png.py" "$tmp/saida/escala-$tamanho.png" "$tamanho" 2>&1)"; then
    ok "captura com QT_SCALE_FACTOR=2 em $tamanho"
  else
    falha "captura com QT_SCALE_FACTOR=2 em $tamanho: ${saida:-}${erro:-}"
  fi
done

# A captura não sobrescreve arquivo existente nem segue link simbólico.
printf 'original' >"$tmp/saida/existe.png"
if rodar --captura "$tmp/saida/existe.png" >/dev/null 2>&1; then falha "captura sobre arquivo existente saiu com 0"
elif [[ "$(<"$tmp/saida/existe.png")" == original ]]; then ok "captura recusa arquivo existente sem alterá-lo"
else falha "captura alterou o arquivo existente"; fi
printf 'alvo' >"$tmp/saida/alvo.png"
ln -s alvo.png "$tmp/saida/link.png"
if rodar --captura "$tmp/saida/link.png" >/dev/null 2>&1; then falha "captura sobre link simbólico saiu com 0"
elif [[ "$(<"$tmp/saida/alvo.png")" == alvo && -L "$tmp/saida/link.png" ]]; then ok "captura recusa link simbólico sem alterar o alvo"
else falha "captura mexeu no link ou no alvo"; fi
ln -s nao-existe.png "$tmp/saida/solto.png"
if rodar --captura "$tmp/saida/solto.png" >/dev/null 2>&1 || [[ -e "$tmp/saida/nao-existe.png" ]]; then
  falha "captura criou o alvo de um link solto"
else ok "captura recusa link simbólico solto"; fi
if rodar --captura "$tmp/saida/x.jpg" >/dev/null 2>&1 || [[ -e "$tmp/saida/x.jpg" ]]; then falha "captura aceitou extensão diferente de .png"
else ok "captura recusa extensão diferente de .png"; fi

# Dados inválidos saem com mensagem em português.
printf '{ nao é json' >"$tmp/saida/quebrado.json"
printf '{"versao": 2, "coordenadores": []}' >"$tmp/saida/v2.json"
printf '{"versao": 1, "coordenadores": [{"sessao": "../x"}]}' >"$tmp/saida/sessao.json"
for caso in "quebrado.json:não é JSON válido" "v2.json:Versão 2 do contrato" "sessao.json:nome de coordenador inválido"; do
  arquivo="${caso%%:*}"; trecho="${caso#*:}"
  saida="$(rodar --dados "$tmp/saida/$arquivo" --captura "$tmp/saida/d-$arquivo.png" 2>&1)"; codigo=$?
  if ((codigo != 0)) && [[ "$saida" == *"$trecho"* && ! -e "$tmp/saida/d-$arquivo.png" ]]; then ok "dados inválidos: $arquivo"
  else falha "dados inválidos: $arquivo (código $codigo): $saida"; fi
done
saida="$(rodar --dados "$tmp/saida/nao-existe.json" 2>&1)" && falha "--dados ausente saiu com 0" || ok "dados ausentes recusados"

# Texto do JSON aparece como texto puro, com controle, ANSI e bidi retirados.
cat >"$tmp/texto.py" <<'PY'
import json, sys
from datetime import datetime
sys.path.insert(0, 'docs/previas/coordenadores-20261202')
import previa
from rodadas import CONTROLE
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QLabel, QPlainTextEdit, QPushButton, QTreeWidget, QTreeWidgetItem

agora = datetime.fromisoformat('2026-12-02T10:00:00-03:00')
dados = json.load(open('docs/previas/coordenadores-20261202/exemplo.json'))
horta = dados['coordenadores'][0]
horta['projeto'] = '/srv/exemplo/<b>forte‮\x1b[31m'
horta['onde_parou'] = ('Linha <b>negrito</b> com \x1b[31mcor\x1b[0m, ‮bidi‬, sino \x07 e nulo \x00.\n'
                       'Segunda linha &amp; entidade.\r\nTerceira\ttabulada.')
lista = previa.ler_coordenadores(json.dumps(dados).encode())
app = previa.criar_app()
erros = []


def textos(janela):
    achados = []
    for r in janela.findChildren(QLabel):
        achados.append(('rotulo', r, r.text()))
        achados.append(('dica', r, r.toolTip()))
        achados.append(('nome', r, r.accessibleName()))
        achados.append(('inteiro', r, getattr(r, 'inteiro', '')))
    for caixa in janela.findChildren(QPlainTextEdit):
        achados.append(('caixa', caixa, caixa.toPlainText()))
        achados.append(('dica', caixa, caixa.placeholderText()))
    for b in janela.findChildren(QPushButton):
        achados.append(('botao', b, b.text()))
        achados.append(('dica', b, b.toolTip()))
    for combo in janela.findChildren(QComboBox):
        achados.extend(('combo', combo, combo.itemText(i)) for i in range(combo.count()))
    for arvore in janela.findChildren(QTreeWidget):
        pilha = [arvore.topLevelItem(i) for i in range(arvore.topLevelItemCount())]
        while pilha:
            item = pilha.pop()
            achados.append(('item', arvore, item.text(0)))
            pilha.extend(item.child(i) for i in range(item.childCount()))
    return achados


for proposta in ('a', 'b'):
    for tamanho in ('1200x780', '700x460'):
        janela = previa.montar(proposta, 'escuro', tamanho, lista, agora)
        previa.exibir(janela, app)
        achados = textos(janela)
        tudo = '\n'.join(t for _, _, t in achados)
        rotulo = f'proposta {proposta} {tamanho}'
        if '<b>negrito</b>' not in tudo and '<b>negrito' not in tudo:
            erros.append(f'{rotulo}: <b> do JSON não aparece literal')
        if '<b>forte' not in tudo:
            erros.append(f'{rotulo}: nome do projeto com <b> não aparece literal')
        for tipo, widget, texto in achados:
            if CONTROLE.search(texto):
                erros.append(f'{rotulo}: controle ou bidi em {tipo}: {texto[:60]!r}')
            if tipo == 'rotulo' and isinstance(widget, QLabel) and '<b>' in texto \
                    and widget.textFormat() != Qt.TextFormat.PlainText:
                erros.append(f'{rotulo}: rótulo com <b> fora do texto puro: {texto[:60]!r}')
            if tipo == 'dica' and '<b>' in texto and not texto.startswith('<qt>'):
                erros.append(f'{rotulo}: dica sem escape: {texto[:60]!r}')
            if tipo == 'dica' and texto.startswith('<qt>') and '<b>' in texto:
                erros.append(f'{rotulo}: dica com <b> sem escape: {texto[:60]!r}')
        for ruim in ('\x1b', '‮', '‬', '\x07', '\x00'):
            if ruim in tudo:
                erros.append(f'{rotulo}: {ruim!r} não foi retirado')
        if 'Segunda linha &amp; entidade.' not in tudo and proposta == 'a':
            erros.append(f'{rotulo}: entidade HTML do JSON foi interpretada')
        janela.close()
for e in erros:
    print(e)
sys.exit(1 if erros else 0)
PY
saida="$(python3 -B "$tmp/texto.py" 2>&1)" && ok "texto do JSON mostrado como texto puro" || falha "texto puro: $saida"

# Arquivos versionados sem dados reais.
reais='migracao-jangada-core|TCC1|Concurso_UFC|AcompEleic|aula-metodologia'
for arquivo in "$pasta/exemplo.json" "$pasta/README.md"; do
  if [[ ! -f "$arquivo" ]]; then
    falha "$arquivo não existe"
  elif grep -Eiq "/home/|$reais|(^|[^[:alnum:]_])icc([^[:alnum:]_]|$)" "$arquivo"; then
    falha "$arquivo traz caminho de casa ou nome de projeto real"
  else
    ok "$arquivo sem dados reais"
  fi
done

# Nada foi criado no HOME nem nas pastas XDG falsas, nem bytecode na Central.
sobra="$(find "$tmp/casa" "$tmp/config" "$tmp/cache" "$tmp/estado" "$tmp/dados" -mindepth 1 2>&1 | head -5)"
[[ -z "$sobra" ]] && ok "nada criado no HOME nem nas pastas XDG" || falha "criou: $sobra"
sobra="$(find menus default "$pasta" -name '__pycache__' -newer "$marca" 2>/dev/null | head -5)"
[[ -z "$sobra" ]] && ok "nenhum bytecode novo" || falha "bytecode novo: $sobra"

if ((falhas)); then printf '\n%d falha(s) na prévia dos coordenadores\n' "$falhas"; exit 1; fi
echo "prévia dos coordenadores: tudo certo"
