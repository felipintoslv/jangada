#!/usr/bin/env bash
# Testa a gravação dos eventos e da agenda do jangada-calendario sem abrir a
# janela: JSON corrompido guardado à parte, gravações concorrentes sem perda,
# arquivo nunca truncado, parser RFC 5545, sanitização, agenda 0600 e janela Qt
# em offscreen. Usa os subcomandos e as funções importadas do trecho em Python.
#
# Uso: testes/calendario.sh
set -uo pipefail
export LC_ALL=C.UTF-8
cd "$(dirname "$0")/.." || exit 1
repo="$PWD"
falhas=0
ok()    { printf 'ok    %s\n' "$*"; }
falha() { printf 'FALHA %s\n' "$*"; falhas=$((falhas + 1)); }
conferir() { local d="$1"; shift; if "$@"; then ok "$d"; else falha "$d"; fi; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export XDG_CONFIG_HOME="$tmp/config" XDG_STATE_HOME="$tmp/estado" \
    XDG_DATA_HOME="$tmp/dados" XDG_CACHE_HOME="$tmp/cache"
mkdir -p "$XDG_CONFIG_HOME" "$tmp/bin"
# Sem notificação de verdade durante o teste.
printf '#!/bin/sh\nexit 0\n' >"$tmp/bin/notify-send"
chmod +x "$tmp/bin/notify-send"
export PATH="$tmp/bin:$PATH"
pasta="$XDG_CONFIG_HOME/jangada"
arq="$pasta/eventos.json"

cal() { "$repo/bin/jangada-calendario" "$@"; }
json_valido() { python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$1" 2>/dev/null; }
contar() { python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1])).get(sys.argv[2], [])))' "$arq" "$1"; }

# Trecho em Python do script, para importar as funções sem rodar o main.
sed -n '/^exec python3/,/^PYEOF$/p' "$repo/bin/jangada-calendario" | sed '1d;$d' >"$tmp/calendario_mod.py"
conferir "o trecho em Python compila" python3 -m py_compile "$tmp/calendario_mod.py"

# 1. JSON corrompido é guardado à parte, com aviso, e não é sobrescrito.
mkdir -p "$pasta"
printf '{"2026-01-01": ["antigo"' >"$arq"
cp "$arq" "$tmp/original"
cal add 2026-02-02 "novo" >/dev/null 2>"$tmp/erros"; rc=$?
conferir "add com arquivo corrompido termina bem" test "$rc" -eq 0
copia="$(find "$pasta" -maxdepth 1 -name 'eventos.json.corrompido-*' | head -n 1)"
conferir "arquivo corrompido guardado em .corrompido-<data>" test -n "$copia"
conferir "conteúdo corrompido preservado intacto" cmp -s "$tmp/original" "${copia:-/nada}"
conferir "aviso no stderr" grep -q "corrompido" "$tmp/erros"
conferir "arquivo novo é JSON válido" json_valido "$arq"
conferir "arquivo novo tem o evento adicionado" test "$(contar 2026-02-02)" = 1

# Formato inesperado (JSON válido que não é o objeto de eventos) também.
rm -f "$pasta"/eventos.json*
printf '[1, 2, 3]\n' >"$arq"
cal listar >/dev/null 2>"$tmp/erros"
conferir "formato inesperado guardado à parte" \
    test -n "$(find "$pasta" -maxdepth 1 -name 'eventos.json.corrompido-*')"

# Arquivo ilegível por permissão não é corrupção: não mexe nem grava.
if [ "$(id -u)" != 0 ]; then
    rm -f "$pasta"/eventos.json*
    printf '{"2026-03-03": ["guardado"]}\n' >"$arq"
    chmod 000 "$arq"
    cal add 2026-03-03 "outro" >/dev/null 2>"$tmp/erros"; rc=$?
    chmod 600 "$arq"
    conferir "sem permissão de leitura o add falha" test "$rc" -ne 0
    conferir "sem permissão de leitura o arquivo fica como estava" \
        grep -q guardado "$arq"
    conferir "sem permissão de leitura nada vai para .corrompido" \
        test -z "$(find "$pasta" -maxdepth 1 -name 'eventos.json.corrompido-*')"
fi

# 2. Gravações concorrentes pelo subcomando add: nenhuma se perde.
rm -f "$pasta"/eventos.json*
n=30
for i in $(seq 1 "$n"); do
    cal add 2026-04-04 "evento $i" >/dev/null 2>&1 &
done
wait
conferir "$n adds simultâneos, $n eventos gravados" test "$(contar 2026-04-04)" = "$n"
conferir "nenhum temporário sobrando" \
    test -z "$(find "$pasta" -maxdepth 1 -name '.eventos.json.*.tmp')"

# 3. Janela com dados velhos (carregou antes) e add pela linha de comando no
# meio: a alteração da janela relê do disco e não apaga o evento do add.
rm -f "$pasta"/eventos.json*
conferir "janela e add não se sobrescrevem" python3 - "$tmp" "$repo" <<'PY'
import importlib.util, subprocess, sys
tmp, repo = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("cal", f"{tmp}/calendario_mod.py")
cal = importlib.util.module_from_spec(spec); spec.loader.exec_module(cal)
janela = cal.carregar_eventos()              # a janela abre com o arquivo vazio
subprocess.run([f"{repo}/bin/jangada-calendario", "add", "2026-05-05", "do add"],
               check=True, capture_output=True)
janela = cal.alterar_eventos(lambda e: e.setdefault("2026-05-05", []).append("da janela"))
assert janela["2026-05-05"] == ["do add", "da janela"], janela
assert cal.carregar_eventos() == janela
PY

# 4. O arquivo nunca fica truncado: uma falha no meio da gravação deixa o
# arquivo antigo inteiro, e leitores simultâneos sempre veem JSON válido.
rm -f "$pasta"/eventos.json*
printf '{"2026-06-06": ["antes"]}\n' >"$arq"
conferir "falha no meio da gravação preserva o arquivo antigo" python3 - "$tmp" <<'PY'
import importlib.util, json, os, sys
tmp = sys.argv[1]
spec = importlib.util.spec_from_file_location("cal", f"{tmp}/calendario_mod.py")
cal = importlib.util.module_from_spec(spec); spec.loader.exec_module(cal)
def dump_quebrado(obj, f, **kw):
    f.write('{"2026-06-06": ["pela met')
    f.flush()
    raise OSError(28, "No space left on device")
cal.json.dump = dump_quebrado
try:
    cal.alterar_eventos(lambda e: e.setdefault("2026-06-06", []).append("depois"))
except cal.ErroEventos:
    pass
else:
    raise SystemExit("a falha deveria ter subido como ErroEventos")
with open(cal.EVENTOS_FILE, encoding="utf-8") as f:
    assert json.load(f) == {"2026-06-06": ["antes"]}
sobras = [n for n in os.listdir(cal.CONFIG_DIR) if n.endswith(".tmp")]
assert not sobras, sobras
PY

rm -f "$pasta"/eventos.json*
python3 - "$arq" >"$tmp/leitor" 2>&1 <<'PY' &
import json, sys, time
arq, lidas, ruins = sys.argv[1], 0, 0
fim = time.time() + 30
while time.time() < fim:
    try:
        with open(arq, encoding="utf-8") as f:
            json.load(f)
        lidas += 1
    except FileNotFoundError:
        pass
    except ValueError:
        ruins += 1
    try:
        open(arq + ".fim").close(); break
    except FileNotFoundError:
        pass
print(lidas, ruins)
PY
leitor=$!
escritores=()
for i in $(seq 1 20); do
    cal add 2026-07-07 "concorrente $i" >/dev/null 2>&1 &
    escritores+=("$!")
done
wait "${escritores[@]}"
: >"$arq.fim"
wait "$leitor"
read -r lidas ruins <"$tmp/leitor"
conferir "leitor simultâneo nunca viu arquivo truncado ($lidas leituras)" \
    test "${ruins:-1}" = 0
conferir "20 adds com leitor simultâneo, 20 eventos" test "$(contar 2026-07-07)" = 20

# A trava não segue link simbólico.
rm -f "$pasta"/eventos.json* "$pasta/.eventos.json.trava"
ln -s "$tmp/alvo" "$pasta/.eventos.json.trava"
cal add 2026-08-08 "x" >/dev/null 2>&1
conferir "trava apontada por link simbólico não cria o alvo" test ! -e "$tmp/alvo"
rm -f "$pasta/.eventos.json.trava"

# 5. Sem agenda.json, add/listar/importar preservam saída e não criam agenda.json.
estado_dir="$XDG_STATE_HOME/jangada"
agenda_arq="$pasta/agenda.json"
url_arq="$pasta/calendario.url"
rm -rf "$pasta" "$estado_dir"
mkdir -p "$pasta"

saida_vazio="$(cal listar)"
conferir "sem agenda.json, listar vazio preserva saída da base" \
    test "$saida_vazio" = "Nenhum evento registrado no calendário."
conferir "sem agenda.json, listar não cria agenda.json" \
    test ! -e "$agenda_arq"

cal add 2026-09-10 "Reunião local" >"$tmp/add.out"
conferir "sem agenda.json, add preserva saída da base" \
    grep -qxF "✔ Compromisso adicionado em 10/09/2026: Reunião local" "$tmp/add.out"
cal listar >"$tmp/listar.out"
conferir "sem agenda.json, listar mostra evento local sem sufixo externo" \
    grep -qxF "    • Reunião local" "$tmp/listar.out"
conferir "sem agenda.json, listar não mostra marcador externo" \
    bash -c '! grep -q "somente leitura" "$1"' _ "$tmp/listar.out"
conferir "sem agenda.json, add/listar não criam agenda.json" \
    test ! -e "$agenda_arq"

cat >"$tmp/base_hora.ics" <<'ICS'
BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20261020T100000
SUMMARY:Reunião da base
END:VEVENT
END:VCALENDAR
ICS
cal importar "$tmp/base_hora.ics" >"$tmp/imp_base1.out"
conferir "importar com DTSTART com hora preserva título sem prefixar hora" python3 - "$arq" <<'PY'
import json, sys
dados = json.load(open(sys.argv[1], encoding="utf-8"))
assert dados.get("2026-10-20") == ["Reunião da base"], dados
PY
cal importar "$tmp/base_hora.ics" >"$tmp/imp_base2.out"
conferir "reimportação sobre eventos.json da base não duplica evento" \
    grep -qxF "✔ 0 evento(s) importados com sucesso para o calendário." "$tmp/imp_base2.out"
conferir "reimportação preserva exatamente 1 evento sem prefixo de hora" python3 - "$arq" <<'PY'
import json, sys
dados = json.load(open(sys.argv[1], encoding="utf-8"))
assert dados.get("2026-10-20") == ["Reunião da base"], dados
PY
conferir "importar da base não cria agenda.json" test ! -e "$agenda_arq"

cal --ajuda >"$tmp/ajuda.out"
conferir "ajuda documenta subcomando atualizar e jangada-agenda" \
    bash -c 'grep -q "atualizar" "$1" && grep -q "jangada-agenda" "$1"' _ "$tmp/ajuda.out"
conferir "ajuda não contém travessões" bash -c '! grep -q "[—–]" "$1"' _ "$tmp/ajuda.out"

printf 'https://agenda.exemplo.invalid/privada.ics\n' >"$url_arq"
for sinonimo in sincronizar sync --sincronizar; do
    cal "$sinonimo" >"$tmp/sync.out" 2>"$tmp/sync.err"; rc=$?
    conferir "$sinonimo sai com código 1" test "$rc" -eq 1
    conferir "$sinonimo orienta usar jangada-agenda" grep -q "use jangada-agenda" "$tmp/sync.err"
    conferir "$sinonimo não cria agenda.json" test ! -e "$agenda_arq"
done
conferir "sincronizar não apaga calendario.url do usuário" test -f "$url_arq"
rm -f "$url_arq"

# 6. eventos.json symlink é recusado via O_NOFOLLOW.
rm -f "$arq"
printf '{"2026-09-11": ["alvo"]}\n' >"$tmp/ev_alvo.json"
ln -s "$tmp/ev_alvo.json" "$arq"
cal listar >/dev/null 2>"$tmp/ev_sym.err"; rc=$?
conferir "eventos.json symlink é recusado" test "$rc" -ne 0
rm -f "$arq"

# 7. Parser RFC 5545, sanitização, agenda 0600, trava/symlink e janela Qt offscreen.
rm -rf "$pasta" "$estado_dir"
mkdir -p "$pasta"
conferir "RFC 5545, sanitização, agenda 0600, trava e janela Qt" \
    python3 - "$tmp" "$repo" <<'PY'
import datetime
import importlib.util
import json
import os
import stat
import subprocess
import sys
import threading
import time

os.environ["TZ"] = "America/Sao_Paulo"
if hasattr(time, "tzset"):
    time.tzset()

tmp, repo = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("cal", f"{tmp}/calendario_mod.py")
cal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cal)

# carregar_cores() recusa symlink em waybar/cores.css e mantém a paleta padrão.
waybar_dir = os.path.join(cal.CONFIG_DIR, "waybar")
os.makedirs(waybar_dir, exist_ok=True)
cores_alvo = os.path.join(tmp, "cores_fora.css")
with open(cores_alvo, "w", encoding="utf-8") as f:
    f.write("@define-color primaria #ff0000;\n")
os.symlink(cores_alvo, cal.CORES_FILE)
cores_carregadas = cal.carregar_cores()
assert cores_carregadas["primaria"] == "#95cdf7", cores_carregadas
os.unlink(cal.CORES_FILE)

# Evento local existente não pode ser modificado pela atualização da agenda.
cal.alterar_eventos(lambda e: e.setdefault("2026-05-10", []).append("Compromisso local"))
eventos_antes = json.loads(open(cal.EVENTOS_FILE, encoding="utf-8").read())

# ICS com desdobramento RFC 5545 (\r\n , \r\n\t, \n , \n\t), Z -> local (inclusive virada de dia),
# escapes \n \, \; \\, VALARM interno com SUMMARY falso, ANSI/OSC/CSI, C0, DEL, C1, Bidi e HTML.
ics_bytes = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    "BEGIN:VEVENT\r\n"
    "DTSTART:20260511T013000Z\r\n"
    "SUMMARY:Reunião\\, pauta\\;\r\n"
    "  barra\\\\fim\\n\r\n"
    "\t\x1b[31mVermelho\x1b[0m\x1b]0;janela\x07\x9b32mC1\x9b0m\x7f\x01\u202eBidi\u2066<b>HTML</b>\r\n"
    "BEGIN:VALARM\r\n"
    "ACTION:DISPLAY\r\n"
    "SUMMARY:Lembrete falso do VALARM\r\n"
    "END:VALARM\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "DTSTART;VALUE=DATE:20260512\n"
    "SUMMARY;LANGUAGE=pt-BR:Dia todo\n"
    "  dobrado\n"
    "\tLF\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR\r\n"
).encode("utf-8")

ics_arq = os.path.join(tmp, "amostra.ics")
with open(ics_arq, "wb") as f:
    f.write(ics_bytes)

res = cal.atualizar_agenda(
    caminho=ics_arq,
    hoje=datetime.date(2026, 5, 1),
    fuso="America/Sao_Paulo",
)
ext = res["eventos"]
assert res["eventos_lidos"] == 2, res

# 2026-05-11T01:30:00Z em America/Sao_Paulo (UTC-3) vira 2026-05-10 22:30.
assert "2026-05-10" in ext, ext
titulo1 = ext["2026-05-10"][0]
assert titulo1.startswith("22:30 "), titulo1
assert "Reunião, pauta; barra\\fim" in titulo1, titulo1
assert "Lembrete falso" not in titulo1, titulo1
assert "VermelhoC1Bidi<b>HTML</b>" in titulo1, titulo1
for proibido in ["\x1b", "\x07", "\x9b", "\x7f", "\x01", "\u202e", "\u2066", "[31m", "janela"]:
    assert proibido not in titulo1, (proibido, titulo1)

assert ext.get("2026-05-12") == ["Dia todo dobradoLF"], ext

# Permissões 0600 em agenda.json e separação intacta de eventos.json.
st_agenda = os.stat(cal.AGENDA_FILE)
assert stat.S_IMODE(st_agenda.st_mode) == 0o600, oct(stat.S_IMODE(st_agenda.st_mode))
assert json.loads(open(cal.EVENTOS_FILE, encoding="utf-8").read()) == eventos_antes
gravado = json.loads(open(cal.AGENDA_FILE, encoding="utf-8").read())
assert gravado["versao"] == 1
assert gravado["eventos"] == ext

# Dobra RFC 5545 no meio de UTF-8 multibyte e U+2028 sem quebrar linhas no parser.
ics_bytes_utf8_ls = (
    b"BEGIN:VCALENDAR\r\n"
    b"BEGIN:VEVENT\r\n"
    b"DTSTART:20260521\r\n"
    b"SUMMARY:Reuni\xc3\r\n \xa3o\xe2\x80\xa8final\r\n"
    b"DESCRIPTION:Nota\xe2\x80\xa8SUMMARY:Falso\r\n"
    b"END:VEVENT\r\n"
    b"END:VCALENDAR\r\n"
)
lidos_utf8 = cal.parsear_ics(ics_bytes_utf8_ls)
assert lidos_utf8 == [("2026-05-21", "Reunião final")], lidos_utf8

# Datas extremas no astimezone (0001 e 9999) não derrubam o parser; TZID desconhecido mantém fallback.
assert cal._parsear_dtstart([], "00010101T000000Z") == (None, None)
assert cal._parsear_dtstart(["TZID=UTC"], "00010101T000000") == (None, None)
assert cal._parsear_dtstart(["TZID=Fuso/Inexistente"], "20260522T093000") == ("2026-05-22", "09:30")
os.environ["TZ"] = "Asia/Tokyo"
if hasattr(time, "tzset"):
    time.tzset()
try:
    assert cal._parsear_dtstart([], "99991231T235959Z") == (None, None)
    assert cal._parsear_dtstart(["TZID=UTC"], "99991231T235959") == (None, None)
finally:
    os.environ["TZ"] = "America/Sao_Paulo"
    if hasattr(time, "tzset"):
        time.tzset()
ics_extremos = (
    b"BEGIN:VCALENDAR\r\n"
    b"BEGIN:VEVENT\r\nDTSTART:00010101T000000Z\r\nSUMMARY:Ano 1\r\nEND:VEVENT\r\n"
    b"BEGIN:VEVENT\r\nDTSTART:99991231T235959Z\r\nSUMMARY:Ano 9999\r\nEND:VEVENT\r\n"
    b"BEGIN:VEVENT\r\nDTSTART:20260523\r\nSUMMARY:Normal\r\nEND:VEVENT\r\n"
    b"END:VCALENDAR\r\n"
)
lidos_extremos = cal.parsear_ics(ics_extremos)
assert ("2026-05-23", "Normal") in lidos_extremos, lidos_extremos

# Falha atômica ao gravar agenda preserva agenda anterior sem deixar .tmp.
dump_orig = cal.json.dump
def dump_falho(obj, f, **kw):
    f.write('{"2026-05-10": ["quebr')
    f.flush()
    raise OSError(28, "No space left on device")
cal.json.dump = dump_falho
try:
    cal.salvar_agenda({"2026-01-01": ["novo"]})
except cal.ErroEventos:
    pass
else:
    raise AssertionError("salvar_agenda deveria ter levantado ErroEventos")
finally:
    cal.json.dump = dump_orig
assert json.loads(open(cal.AGENDA_FILE, encoding="utf-8").read())["eventos"] == ext
assert not [n for n in os.listdir(cal.CONFIG_DIR) if n.endswith(".tmp")]

# Teto de eventos e teto de tamanho por título no parser.
ics_muitos = "BEGIN:VCALENDAR\r\n" + "".join(
    f"BEGIN:VEVENT\r\nDTSTART:20260515\r\nSUMMARY:E{i}_{'x'*300}\r\nEND:VEVENT\r\n"
    for i in range(10)
) + "END:VCALENDAR\r\n"
limitados = cal.parsear_ics(ics_muitos, max_eventos=3, max_titulo=40)
assert len(limitados) == 3, len(limitados)
assert all(len(t) <= 40 for _, t in limitados), limitados

# CLI listar combina locais e externos, marcando externos como somente leitura.
res_listar = subprocess.run(
    [f"{repo}/bin/jangada-calendario", "listar"],
    check=True,
    capture_output=True,
    text=True,
)
assert "Compromisso local" in res_listar.stdout, res_listar.stdout
assert "[agenda, somente leitura]" in res_listar.stdout, res_listar.stdout

# Trava da agenda e agenda.json como symlink são recusados.
os.unlink(cal.AGENDA_FILE)
os.symlink(f"{tmp}/alvo_agenda", cal.AGENDA_FILE)
try:
    cal.carregar_agenda()
except cal.ErroEventos:
    pass
else:
    raise AssertionError("agenda.json symlink deveria ter sido recusado")
os.unlink(cal.AGENDA_FILE)

if os.path.lexists(cal.AGENDA_TRAVA_FILE):
    os.unlink(cal.AGENDA_TRAVA_FILE)
os.symlink(f"{tmp}/alvo_trava_agenda", cal.AGENDA_TRAVA_FILE)
try:
    cal.salvar_agenda({"2026-05-10": ["x"]})
except cal.ErroEventos:
    pass
else:
    raise AssertionError("trava da agenda como symlink deveria ter sido recusada")
assert not os.path.exists(f"{tmp}/alvo_trava_agenda")
os.unlink(cal.AGENDA_TRAVA_FILE)

# Janela Qt (offscreen): PlainText em lbl_proximos e lbl_data_selecionada,
# botão Atualizar agenda sem disparos concorrentes e bloqueio de remoção em evento externo.
if cal.TEM_QT:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    hoje_teste = datetime.date(2026, 5, 10)
    cal.salvar_agenda(
        {
            "2026-05-10": ["<b>Externo HTML</b>"],
            "2026-05-11": ["<a href='http://x'>Próximo HTML</a>"],
        },
        atualizado_em="2026-05-10T15:30:00+00:00",
        sha256="abc",
    )
    app = cal.QApplication.instance() or cal.QApplication([])
    win = cal.CalendarioJangada(hoje=hoje_teste, fuso="America/Sao_Paulo")
    assert win.lbl_proximos.textFormat() == cal.Qt.TextFormat.PlainText
    assert win.lbl_data_selecionada.textFormat() == cal.Qt.TextFormat.PlainText
    assert win.lbl_agenda_atualizada.textFormat() == cal.Qt.TextFormat.PlainText
    assert "<a href='http://x'>Próximo HTML</a>" in win.lbl_proximos.text()
    assert win.btn_atualizar_agenda.text() == "Atualizar agenda"
    assert win.lbl_agenda_atualizada.text() == "Agenda atualizada em 10/05/2026 12:30"
    win.selecionar_dia(datetime.date(2026, 5, 10))
    # Item 0: local ("Compromisso local"), Item 1: externo ("<b>Externo HTML</b>").
    assert win.lista_eventos.count() == 2
    win.lista_eventos.setCurrentRow(1)
    assert not win.btn_remover_evento.isEnabled()
    win.remover_evento_selecionado()
    assert cal.carregar_eventos()["2026-05-10"] == ["Compromisso local"]
    # Simula atualização em curso: segundo clique não dispara outra thread.
    win._atualizando = True
    win.iniciar_atualizacao_agenda()
    assert win._thread_atualizar is None
    win._atualizando = False
    win.close()

    # Fechar a janela durante atualização lenta em QThread adia o fechamento e encerra app.exec() sem SIGABRT.
    from PyQt6.QtCore import QTimer
    cal.AVISOS_PENDENTES.clear()
    for simular_erro in (False, True):
        iniciou = threading.Event()
        liberar = threading.Event()
        caixas_abertas = []
        estado = {"fechou_no_sync": False, "falha": False, "encerrado": False}

        def atualizacao_lenta(err=simular_erro):
            iniciou.set()
            liberar.wait(timeout=5)
            if err:
                raise cal.ErroAgenda("erro ignorado no fechamento")
            return {
                "mesmo_arquivo": False,
                "eventos": {"2026-05-10": ["Atualizado no fechamento"]},
                "atualizado_em": "2026-05-10T16:00:00-03:00",
                "mensagem": "ok",
            }

        orig_atualizar = cal.atualizar_agenda
        orig_warn = cal.QMessageBox.warning
        orig_info = cal.QMessageBox.information
        cal.atualizar_agenda = atualizacao_lenta
        cal.QMessageBox.warning = lambda *a, **kw: caixas_abertas.append(("warning", a))
        cal.QMessageBox.information = lambda *a, **kw: caixas_abertas.append(("info", a))
        try:
            win2 = cal.CalendarioJangada(hoje=hoje_teste, fuso="America/Sao_Paulo")
            win2.show()
            win2.iniciar_atualizacao_agenda()
            assert iniciou.wait(timeout=5), "thread de atualização não iniciou"
            assert win2._thread_atualizar is not None and win2._thread_atualizar.isRunning()

            def fechar_e_liberar(w=win2, ev=liberar, st=estado):
                w.close()
                st["fechou_no_sync"] = (w._fechamento_pendente is True and w.isHidden() is True)
                ev.set()

            def guarda_timeout(ev=liberar, st=estado):
                if st["encerrado"]:
                    return
                st["falha"] = True
                ev.set()
                app.quit()

            QTimer.singleShot(20, fechar_e_liberar)
            QTimer.singleShot(4000, guarda_timeout)
            app.exec()
            estado["encerrado"] = True
            app.processEvents()

            assert not estado["falha"], "app.exec() não encerrou sozinho após fechamento durante atualização"
            assert estado["fechou_no_sync"], "closeEvent não adiou fechamento ocultando a janela"
            assert win2._thread_atualizar is None
            assert win2._fechamento_pendente is False
            assert not win2.isVisible()
            assert not caixas_abertas, f"QMessageBox não deveria abrir no fechamento: {caixas_abertas}"
        finally:
            liberar.set()
            cal.atualizar_agenda = orig_atualizar
            cal.QMessageBox.warning = orig_warn
            cal.QMessageBox.information = orig_info
PY

# 8. Hardening de cli_importar: recusa symlink/FIFO e sanitiza ANSI/C1/Bidi.
rm -rf "$pasta" "$estado_dir"
mkdir -p "$pasta"
cat >"$tmp/real.ics" <<'ICS'
BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20261020
SUMMARY:Importado
END:VEVENT
END:VCALENDAR
ICS
ln -s "$tmp/real.ics" "$tmp/link.ics"
cal importar "$tmp/link.ics" >/dev/null 2>"$tmp/imp_sym.err"; rc=$?
conferir "importar recusa arquivo .ics symlink" test "$rc" -ne 0

mkfifo "$tmp/fifo.ics"
timeout 5 "$repo/bin/jangada-calendario" importar "$tmp/fifo.ics" >/dev/null 2>"$tmp/imp_fifo.err"; rc=$?
conferir "importar recusa arquivo .ics FIFO sem travar" test "$rc" -ne 0 -a "$rc" -ne 124
rm -f "$tmp/fifo.ics"

python3 - "$tmp/sujo.ics" <<'PY'
import sys
conteudo = (
    "BEGIN:VCALENDAR\r\n"
    "BEGIN:VEVENT\r\n"
    "DTSTART:20261021\r\n"
    "SUMMARY:\x1b[31mLimpo\x1b[0m\x9b1mC1\x9b0m\x7f\u202eSeguro\\,\r\n"
    "  ok\r\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)
open(sys.argv[1], "wb").write(conteudo.encode("utf-8"))
PY
cal importar "$tmp/sujo.ics" >/dev/null 2>"$tmp/imp_ok.err"; rc=$?
conferir "importar sanitizado termina bem" test "$rc" -eq 0
conferir "importar sanitiza ANSI/C1/Bidi e desdobra RFC 5545" python3 - "$arq" <<'PY'
import json, sys
dados = json.load(open(sys.argv[1], encoding="utf-8"))
assert dados.get("2026-10-21") == ["LimpoC1Seguro, ok"], dados
PY
conferir "importar não cria agenda.json" test ! -e "$agenda_arq"

# 9. Atalho SUPER + C carrega na simulação do Hyprland.
lua_bin="$(command -v lua5.4 || command -v lua || true)"
if [ -n "$lua_bin" ]; then
    conferir "simular-hypr.lua carrega com SUPER + C" \
        bash -c '"$1" "$2" "$3" >/dev/null' _ "$lua_bin" "$repo/testes/simular-hypr.lua" "$repo"
    conferir "hyprland/atalhos.lua registra SUPER + C para jangada-calendario" \
        "$lua_bin" - "$repo" <<'LUA'
local raiz = arg[1]
local achou = false
local function imitacao(nome)
  return setmetatable({}, {
    __index = function(_, k) return imitacao(nome .. "." .. k) end,
    __call = function(_, ...) return { dispatcher = nome, args = { ... } } end,
  })
end
hl = {
  dsp = imitacao("hl.dsp"),
  config = function() end,
  env = function() end,
  bind = function(teclas, acao)
    if teclas == "SUPER + C" and type(acao) == "table" and acao.args and tostring(acao.args[1]):find("jangada-calendario", 1, true) then
      achou = true
    end
  end,
  unbind = function() end,
  window_rule = function() end,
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
local orig = os.getenv
os.getenv = function(k) if k == "JANGADA_PATH" then return raiz end return orig(k) end
dofile(raiz .. "/config/hypr/hyprland.lua")
assert(achou, "atalho SUPER + C para jangada-calendario não foi registrado")
LUA
fi

if [ "$falhas" -eq 0 ]; then echo "calendario: tudo certo"; else echo "calendario: $falhas falha(s)"; exit 1; fi
