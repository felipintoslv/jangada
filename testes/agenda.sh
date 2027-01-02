#!/usr/bin/env bash
# Testa o jangada-agenda, a leitura de eventos RFC 5545 (RRULE, EXDATE, RDATE,
# RECURRENCE-ID, vários dias, fusos e horário de verão), os limites contra
# entradas hostis, a migração 202701012330-agenda.sh e a janela Qt offscreen.
# Usa casa temporária, data fixa e dados sintéticos.
#
# Uso: testes/agenda.sh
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

# Extrai o módulo Python do jangada-calendario para importar nos testes de data.
sed -n '/^exec python3/,/^PYEOF$/p' "$repo/bin/jangada-calendario" | sed '1d;$d' >"$tmp/calendario_mod.py"

# 1. Ajuda do jangada-agenda.
for flag in -h --ajuda; do
    "$repo/bin/jangada-agenda" "$flag" >"$tmp/ajuda.out" 2>"$tmp/ajuda.err"; rc=$?
    conferir "jangada-agenda $flag sai com 0" test "$rc" -eq 0
    conferir "jangada-agenda $flag mostra uso" grep -q "jangada-agenda" "$tmp/ajuda.out"
    conferir "jangada-agenda $flag sem travessões" bash -c '! grep -q "[—–]" "$1"' _ "$tmp/ajuda.out"
done

# 2. Downloads, descoberta do mais novo, zip com múltiplos .ics, SHA-256,
# atomicidade, resumo, falhas, limites e ausência do dateutil.
conferir "descoberta, zip, SHA-256, eventos RFC 5545, limites e dateutil" \
    python3 - "$tmp" "$repo" <<'PY'
import builtins
import datetime
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import time
import zipfile

tmp, repo = sys.argv[1], sys.argv[2]
casa = os.path.join(tmp, "casa_py")
cfg_home = os.path.join(casa, ".config")
est_home = os.path.join(casa, ".local", "state")
downloads = os.path.join(casa, "Downloads")
os.makedirs(downloads, exist_ok=True)
os.makedirs(cfg_home, exist_ok=True)
os.makedirs(est_home, exist_ok=True)

os.environ["HOME"] = casa
os.environ["XDG_CONFIG_HOME"] = cfg_home
os.environ["XDG_STATE_HOME"] = est_home
os.environ["TZ"] = "America/Sao_Paulo"
if hasattr(time, "tzset"):
    time.tzset()

spec = importlib.util.spec_from_file_location("cal", f"{tmp}/calendario_mod.py")
cal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cal)

HOJE = datetime.date(2027, 1, 1)
FUSO = "America/Sao_Paulo"

# 2a. xdg-user-dir DOWNLOAD: pasta própria, retorno igual à casa -> ~/Downloads, ausente -> ~/Downloads.
bin_falso = os.path.join(tmp, "bin_xdg")
os.makedirs(bin_falso, exist_ok=True)
path_orig = os.environ.get("PATH", "")

xdg_script = os.path.join(bin_falso, "xdg-user-dir")
pasta_custom = os.path.join(casa, "Baixados")
os.makedirs(pasta_custom, exist_ok=True)
with open(xdg_script, "w", encoding="utf-8") as f:
    f.write(f"#!/bin/sh\necho '{pasta_custom}'\n")
os.chmod(xdg_script, 0o755)
os.environ["PATH"] = f"{bin_falso}:{path_orig}"
assert cal.obter_pasta_downloads() == pasta_custom

with open(xdg_script, "w", encoding="utf-8") as f:
    f.write(f"#!/bin/sh\necho '{casa}'\n")
assert cal.obter_pasta_downloads() == downloads

os.unlink(xdg_script)
os.environ["PATH"] = bin_falso
assert cal.obter_pasta_downloads() == downloads

# xdg-user-dir devolvendo bytes fora de UTF-8 (pasta existente e inexistente).
pasta_nutf8_bytes = os.path.join(os.fsencode(casa), b"Transfer\xeancias")
pasta_nutf8 = os.fsdecode(pasta_nutf8_bytes)
with open(xdg_script, "wb") as f:
    f.write(b"#!/bin/sh\nprintf '%s\\n' '" + pasta_nutf8_bytes + b"'\n")
os.chmod(xdg_script, 0o755)
os.environ["PATH"] = f"{bin_falso}:{path_orig}"
assert cal.obter_pasta_downloads() == pasta_nutf8
# Pasta inexistente com nome fora de UTF-8 -> ErroAgenda sem Traceback.
try:
    cal.atualizar_agenda(hoje=HOJE, fuso=FUSO)
except cal.ErroAgenda as e:
    assert "mantida" in str(e), str(e)
else:
    raise AssertionError("pasta de downloads inexistente deveria falhar")
# Pasta existente com nome fora de UTF-8 contendo .ics válido -> lê sem Traceback.
os.makedirs(pasta_nutf8_bytes, exist_ok=True)
arq_nutf8_dir = os.path.join(pasta_nutf8_bytes, b"agenda_nutf8.ics")
with open(arq_nutf8_dir, "wb") as f:
    f.write(
        b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n"
        b"DTSTART;VALUE=DATE:20270515\r\nSUMMARY:Pasta nao UTF-8\r\n"
        b"END:VEVENT\r\nEND:VCALENDAR\r\n"
    )
os.utime(arq_nutf8_dir, (1798898400, 1798898400))
res_nutf8_dir = cal.atualizar_agenda(hoje=HOJE, fuso=FUSO)
assert res_nutf8_dir["eventos"].get("2027-05-15") == ["Pasta nao UTF-8"], res_nutf8_dir
os.unlink(cal.AGENDA_FILE)
os.environ["PATH"] = path_orig

# 2b. Busca em Downloads: só arquivo regular na própria pasta; ignora link, pasta e subpasta.
sub = os.path.join(downloads, "sub")
os.makedirs(sub, exist_ok=True)
arq_sub = os.path.join(sub, "muito_novo.ics")
with open(arq_sub, "w", encoding="utf-8") as f:
    f.write("BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n")

arq_antigo = os.path.join(downloads, "antigo.ics")
arq_novo = os.path.join(downloads, "export.ical (1).zip")
arq_ignorado = os.path.join(downloads, "outro.zip")
os.makedirs(os.path.join(downloads, "pasta.ics"), exist_ok=True)
arq_alvo_link = os.path.join(tmp, "fora.ics")
with open(arq_alvo_link, "w", encoding="utf-8") as f:
    f.write("x")
os.symlink(arq_alvo_link, os.path.join(downloads, "link_mais_novo.ics"))

for p, mtime in [
    (arq_antigo, 1798700000),
    (arq_novo, 1798761600),
    (arq_ignorado, 1798769999),
    (arq_sub, 1798779999),
]:
    with open(p, "wb") as f:
        f.write(b"x")
    os.utime(p, (mtime, mtime))

assert cal.encontrar_arquivo_agenda_mais_novo(downloads) == arq_novo

# 2c. RRULE, EXDATE, RDATE (com vírgula), horizonte 31/12/(hoje+2), RECURRENCE-ID
# (substituição e cancelamento no mesmo calendário, sem afetar outro calendário),
# evento cancelado, dia inteiro (DTEND exclusivo, DURATION, negativa e >366d),
# com hora (cruza meia-noite, termina 00:00), UNTIL em data e UTC, DST, TZID desconhecido,
# sem título, sanitização e ordem por dia.
ics_cal1 = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    # 1. RRULE diária com EXDATE (vírgula) e RDATE (vírgula), sem fim (corta em 2029-12-31)
    "BEGIN:VEVENT\r\n"
    "UID:serie-anual\r\n"
    "DTSTART;VALUE=DATE:20270110\r\n"
    "RRULE:FREQ=YEARLY\r\n"
    "EXDATE;VALUE=DATE:20280110\r\n"
    "RDATE;VALUE=DATE:20270210,20270310\r\n"
    "SUMMARY:Aniversário\r\n"
    "END:VEVENT\r\n"
    # 2. RRULE com RECURRENCE-ID substituída e outra cancelada
    "BEGIN:VEVENT\r\n"
    "UID:reuniao-sem\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20270104T090000\r\n"
    "DTEND;TZID=America/Sao_Paulo:20270104T100000\r\n"
    "RRULE:FREQ=DAILY;COUNT=4\r\n"
    "SUMMARY:Standup\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:reuniao-sem\r\n"
    "RECURRENCE-ID;TZID=America/Sao_Paulo:20270105T090000\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20270105T113000\r\n"
    "DTEND;TZID=America/Sao_Paulo:20270105T123000\r\n"
    "SUMMARY:Standup remarcado\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:reuniao-sem\r\n"
    "RECURRENCE-ID;TZID=America/Sao_Paulo:20270106T090000\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20270106T090000\r\n"
    "STATUS:CANCELLED\r\n"
    "SUMMARY:Standup\r\n"
    "END:VEVENT\r\n"
    # 3. Evento cancelado isolado não entra
    "BEGIN:VEVENT\r\n"
    "UID:cancelado-1\r\n"
    "DTSTART;VALUE=DATE:20270115\r\n"
    "STATUS:CANCELLED\r\n"
    "SUMMARY:Cancelado\r\n"
    "END:VEVENT\r\n"
    # 4. Dia inteiro de vários dias (DTEND exclusivo: 10, 11, 12)
    "BEGIN:VEVENT\r\n"
    "UID:multi-dia\r\n"
    "DTSTART;VALUE=DATE:20270120\r\n"
    "DTEND;VALUE=DATE:20270123\r\n"
    "SUMMARY:Congresso\r\n"
    "END:VEVENT\r\n"
    # 5. Dia inteiro com duração negativa vale zero (só o primeiro dia)
    "BEGIN:VEVENT\r\n"
    "UID:neg-dia\r\n"
    "DTSTART;VALUE=DATE:20270125\r\n"
    "DURATION:-P2D\r\n"
    "SUMMARY:Duracao negativa\r\n"
    "END:VEVENT\r\n"
    # 6. Duração de 366 dias é aceita; 367 dias é recusada (entra nos de fora)
    "BEGIN:VEVENT\r\n"
    "UID:ano-bissexto\r\n"
    "DTSTART;VALUE=DATE:20280101\r\n"
    "DURATION:P366D\r\n"
    "SUMMARY:Ano inteiro\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:longo-demais\r\n"
    "DTSTART;VALUE=DATE:20270201\r\n"
    "DURATION:P367D\r\n"
    "SUMMARY:Muito longo\r\n"
    "END:VEVENT\r\n"
    # 7. Com hora que passa da meia-noite (hora só no primeiro dia)
    "BEGIN:VEVENT\r\n"
    "UID:madrugada\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20270126T223000\r\n"
    "DTEND;TZID=America/Sao_Paulo:20270127T011500\r\n"
    "SUMMARY:Plantão\r\n"
    "END:VEVENT\r\n"
    # 8. Com hora que termina às 00:00 (não conta o dia seguinte)
    "BEGIN:VEVENT\r\n"
    "UID:ate-meia-noite\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20270128T210000\r\n"
    "DURATION:PT3H\r\n"
    "SUMMARY:Turno noite\r\n"
    "END:VEVENT\r\n"
    # 9. UNTIL em UTC num evento de dia inteiro + UNTIL em DATA num evento com hora
    "BEGIN:VEVENT\r\n"
    "UID:until-utc-dia\r\n"
    "DTSTART;VALUE=DATE:20270401\r\n"
    "RRULE:FREQ=DAILY;UNTIL=20270403T235959Z\r\n"
    "SUMMARY:Feira\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:until-data-hora\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20270410T080000\r\n"
    "RRULE:FREQ=DAILY;UNTIL=20270412\r\n"
    "SUMMARY:Curso\r\n"
    "END:VEVENT\r\n"
    # 10. Horário de verão em America/New_York (spring-forward em 2027-03-14)
    # 2027-03-13 09:00 EST (-05:00) -> 11:00 SP (-03:00)
    # 2027-03-14 09:00 EDT (-04:00) -> 10:00 SP (-03:00)
    "BEGIN:VEVENT\r\n"
    "UID:dst-ny\r\n"
    "DTSTART;TZID=America/New_York:20270313T090000\r\n"
    "RRULE:FREQ=DAILY;COUNT=2\r\n"
    "SUMMARY:Chamada NY\r\n"
    "END:VEVENT\r\n"
    # 11. TZID desconhecido -> hora local + sem título + evento ilegível isolado
    "BEGIN:VEVENT\r\n"
    "UID:tz-desconhecido\r\n"
    "DTSTART;TZID=Fuso/Ficticio:20270505T154500\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:quebrado\r\n"
    "DTSTART:DATA_INVALIDA\r\n"
    "SUMMARY:Quebrado\r\n"
    "END:VEVENT\r\n"
    # 12. Evento no passado (2026) para testar contagem "de hoje em diante"
    "BEGIN:VEVENT\r\n"
    "UID:passado\r\n"
    "DTSTART;VALUE=DATE:20261220\r\n"
    "SUMMARY:Ano passado\r\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR\r\n"
).encode("utf-8")

# Segundo calendário no zip reutiliza UID "reuniao-sem" (isolamento por calendário)
ics_cal2 = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:reuniao-sem\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20270105T090000\r\n"
    "SUMMARY:Outro calendário\r\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR\r\n"
).encode("utf-8")

ics_vazio = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n"

zip_arq = os.path.join(downloads, "minha.ical.zip")
with zipfile.ZipFile(zip_arq, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    zf.writestr("principal.ics", ics_cal1)
    zf.writestr("trabalho.ics", ics_cal2)
    zf.writestr("vazio.ics", ics_vazio)
    zf.writestr("zero_bytes.ics", b"")
os.utime(zip_arq, (1798800000, 1798800000))

# Evento local pré-existente não pode ser alterado.
cal.alterar_eventos(lambda e: e.setdefault("2027-01-04", []).append("Local intacto"))
eventos_locais_antes = json.load(open(cal.EVENTOS_FILE, encoding="utf-8"))

res = cal.atualizar_agenda(caminho=zip_arq, hoje=HOJE, fuso=FUSO)
assert not res["mesmo_arquivo"], res
assert res["ignorados"] == 2, res  # longo-demais (367d) + quebrado (DTSTART inválido)
assert "minha.ical.zip" in res["mensagem"], res["mensagem"]
assert "evento(s) lido(s)" in res["mensagem"], res["mensagem"]
assert "registro(s) de hoje em diante" in res["mensagem"], res["mensagem"]
assert "2 de fora" in res["mensagem"], res["mensagem"]

ev = res["eventos"]
# Horizonte 2029-12-31 + EXDATE 2028 + RDATE 2027-02-10 e 2027-03-10
assert "Aniversário" in ev.get("2027-01-10", []), ev
assert "Aniversário" not in ev.get("2028-01-10", []), ev
assert "Aniversário" in ev.get("2029-01-10", []), ev
assert "2030-01-10" not in ev, ev
assert "Aniversário" in ev.get("2027-02-10", []), ev
assert "Aniversário" in ev.get("2027-03-10", []), ev

# RECURRENCE-ID e isolamento de UID entre calendários do zip
assert "09:00 Standup" in ev.get("2027-01-04", []), ev
assert "09:00 Standup" not in ev.get("2027-01-05", []), ev
assert "11:30 Standup remarcado" in ev.get("2027-01-05", []), ev
assert "09:00 Outro calendário" in ev.get("2027-01-05", []), ev
assert "09:00 Standup" not in ev.get("2027-01-06", []), ev
assert "09:00 Standup" in ev.get("2027-01-07", []), ev
# Ordem no dia 2027-01-05: 09:00 antes de 11:30
assert ev["2027-01-05"].index("09:00 Outro calendário") < ev["2027-01-05"].index("11:30 Standup remarcado")

# Cancelado isolado não entra
assert "2027-01-15" not in ev, ev

# Vários dias (DTEND exclusivo)
assert ev.get("2027-01-20") == ["Congresso"], ev
assert ev.get("2027-01-21") == ["Congresso"], ev
assert ev.get("2027-01-22") == ["Congresso"], ev
assert "2027-01-23" not in ev, ev

# Duração negativa vale zero; 366 dias aceita e 367 dias recusada
assert ev.get("2027-01-25") == ["Duracao negativa"], ev
assert "Ano inteiro" in ev.get("2028-01-01", []) and "Ano inteiro" in ev.get("2028-12-31", [])
assert "Ano inteiro" not in ev.get("2029-01-01", [])
assert "Muito longo" not in ev.get("2027-02-01", [])

# Cruza meia-noite: hora só no primeiro dia
assert ev.get("2027-01-26") == ["22:30 Plantão"], ev
assert ev.get("2027-01-27") == ["Plantão"], ev

# Termina às 00:00: não conta o dia seguinte
assert ev.get("2027-01-28") == ["21:00 Turno noite"], ev
assert "2027-01-29" not in ev, ev

# UNTIL em UTC no dia inteiro e UNTIL em DATA no evento com hora
assert ev.get("2027-04-01") == ["Feira"] and ev.get("2027-04-03") == ["Feira"] and "2027-04-04" not in ev
assert ev.get("2027-04-10") == ["08:00 Curso"] and ev.get("2027-04-12") == ["08:00 Curso"] and "2027-04-13" not in ev

# Horário de verão NY -> SP
assert ev.get("2027-03-13") == ["11:00 Chamada NY"], ev.get("2027-03-13")
assert ev.get("2027-03-14") == ["10:00 Chamada NY"], ev.get("2027-03-14")

# TZID desconhecido + sem título
assert ev.get("2027-05-05") == ["15:45 (sem título)"], ev.get("2027-05-05")

# Passado gravado mas fora da contagem de hoje em diante
assert ev.get("2026-12-20") == ["Ano passado"], ev
esperado_futuros = sum(len(v) for k, v in ev.items() if k >= "2027-01-01")
assert res["registros_futuros"] == esperado_futuros

# Arquivo agenda.json modo 0600, esquema v1 e eventos.json intacto
st_ag = os.stat(cal.AGENDA_FILE)
assert stat.S_IMODE(st_ag.st_mode) == 0o600
ag_json = json.load(open(cal.AGENDA_FILE, encoding="utf-8"))
assert ag_json["versao"] == 1
assert isinstance(ag_json["atualizado_em"], str)
assert isinstance(ag_json["sha256"], str) and len(ag_json["sha256"]) == 64
assert json.load(open(cal.EVENTOS_FILE, encoding="utf-8")) == eventos_locais_antes

# 2d. Mesmo SHA-256: avisa, não regrava e sai com 0.
ino_antes = st_ag.st_ino
mtime_antes = st_ag.st_mtime_ns
res_mesmo = cal.atualizar_agenda(caminho=zip_arq, hoje=HOJE, fuso=FUSO)
assert res_mesmo["mesmo_arquivo"] is True
assert "mesmo arquivo" in res_mesmo["mensagem"]
assert "baixar" in res_mesmo["mensagem"]
st_ag2 = os.stat(cal.AGENDA_FILE)
assert st_ag2.st_ino == ino_antes and st_ag2.st_mtime_ns == mtime_antes

# 2e. Teto de 20000 passos contado inclusive nos excluídos (EXDATE).
ics_passos = (
    "BEGIN:VCALENDAR\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:muitos-passos\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20270101T000000\r\n"
    "RRULE:FREQ=HOURLY\r\n"
    "EXDATE;TZID=America/Sao_Paulo:20270101T000000,20270101T010000\r\n"
    "SUMMARY:Hora em hora\r\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)
t0 = time.monotonic()
pares_passos = cal.parsear_ics(ics_passos, hoje=HOJE, fuso=FUSO)
assert time.monotonic() - t0 < 3.0
assert len(pares_passos) == 20000 - 2, len(pares_passos)

# 2f. Entradas hostis e limites: todos terminam em segundos sem trocar agenda.json.
agenda_snapshot = open(cal.AGENDA_FILE, "rb").read()

# Zip bomba: 52 MiB compactados em menos de 1 MiB -> bloqueado nos bytes lidos.
bomba_path = os.path.join(tmp, "bomba.ical.zip")
with zipfile.ZipFile(bomba_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    zf.writestr("grande.ics", b"A" * (52 * 1024 * 1024))
assert os.path.getsize(bomba_path) < 1024 * 1024
t0 = time.monotonic()
try:
    cal.atualizar_agenda(caminho=bomba_path, hoje=HOJE, fuso=FUSO)
except cal.ErroAgenda as e:
    assert "mantida" in str(e)
    assert time.monotonic() - t0 < 5.0
else:
    raise AssertionError("zip bomba deveria ter falhado")
assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

# Zip corrompido
corrompido_path = os.path.join(tmp, "quebrado.ical.zip")
with open(corrompido_path, "wb") as f:
    f.write(b"PK\x03\x04lixo-corrompido-sem-cabecalho")
try:
    cal.atualizar_agenda(caminho=corrompido_path, hoje=HOJE, fuso=FUSO)
except cal.ErroAgenda as e:
    assert "mantida" in str(e)
else:
    raise AssertionError("zip corrompido deveria ter falhado")
assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

# .ics com HTML e .ics truncado sem END:VCALENDAR recusam mantendo agenda.json intacto.
for nome_inv, corpo_inv in [
    ("pagina_html.ics", b"<html><body>Entrar</body></html>\r\n"),
    (
        "truncado.ics",
        b"BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART:20270102\r\nSUMMARY:X\r\nEND:VEVENT\r\n",
    ),
]:
    p_inv = os.path.join(tmp, nome_inv)
    with open(p_inv, "wb") as f:
        f.write(corpo_inv)
    try:
        cal.atualizar_agenda(caminho=p_inv, hoje=HOJE, fuso=FUSO)
    except cal.ErroAgenda as e:
        assert "mantida" in str(e), str(e)
    else:
        raise AssertionError(f"{nome_inv} deveria ter falhado")
    assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

# .ics enorme (> 50 MiB, arquivo esparso para criar instantaneamente)
enorme_path = os.path.join(tmp, "enorme.ics")
with open(enorme_path, "wb") as f:
    f.truncate(51 * 1024 * 1024)
t0 = time.monotonic()
try:
    cal.atualizar_agenda(caminho=enorme_path, hoje=HOJE, fuso=FUSO)
except cal.ErroAgenda as e:
    assert "mantida" in str(e)
    assert time.monotonic() - t0 < 2.0
else:
    raise AssertionError(".ics > 50 MiB deveria ter falhado")
assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

# Zip com 21 arquivos .ics (> 20)
zip21_path = os.path.join(tmp, "muitos_ics.ical.zip")
with zipfile.ZipFile(zip21_path, "w") as zf:
    for i in range(21):
        zf.writestr(f"c{i}.ics", b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n")
try:
    cal.atualizar_agenda(caminho=zip21_path, hoje=HOJE, fuso=FUSO)
except cal.ErroAgenda as e:
    assert "20" in str(e) and "mantida" in str(e)
else:
    raise AssertionError("zip com 21 .ics deveria ter falhado")
assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

# Zip com 1001 entradas (> 1000)
zip1001_path = os.path.join(tmp, "muitas_entradas.ical.zip")
with zipfile.ZipFile(zip1001_path, "w") as zf:
    zf.writestr("ok.ics", b"BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART:20270102\r\nSUMMARY:A\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
    for i in range(1000):
        zf.writestr(f"n{i}.txt", b"x")
try:
    cal.atualizar_agenda(caminho=zip1001_path, hoje=HOJE, fuso=FUSO)
except cal.ErroAgenda as e:
    assert "1000" in str(e) and "mantida" in str(e)
else:
    raise AssertionError("zip com 1001 entradas deveria ter falhado")
assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

# Passar de MAX_EVENTOS_ICS recusa o arquivo em vez de cortar em silêncio
ics_6 = os.path.join(tmp, "seis_vevents.ics")
with open(ics_6, "w", encoding="utf-8") as f:
    f.write("BEGIN:VCALENDAR\r\n")
    for i in range(6):
        f.write(f"BEGIN:VEVENT\r\nDTSTART:2027010{i+1}\r\nSUMMARY:Ev {i}\r\nEND:VEVENT\r\n")
    f.write("END:VCALENDAR\r\n")
try:
    cal.atualizar_agenda(caminho=ics_6, hoje=HOJE, fuso=FUSO, max_eventos_ics=5)
except cal.ErroAgenda as e:
    assert "mantida" in str(e)
else:
    raise AssertionError("passar de MAX_EVENTOS_ICS deveria recusar")
assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

# Registros demais no total recusa antes de gravar
try:
    cal.atualizar_agenda(caminho=ics_6, hoje=HOJE, fuso=FUSO, max_registros=3)
except cal.ErroAgenda as e:
    assert "mantida" in str(e)
else:
    raise AssertionError("passar de max_registros deveria recusar")
assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

# FREQ=SECONDLY (simples e com filtro impossível BYMONTH=2;BYMONTHDAY=30)
for nome_sec, regra_sec in [
    ("sec_simples.ics", "FREQ=SECONDLY"),
    ("sec_impossivel.ics", "FREQ=SECONDLY;BYMONTH=2;BYMONTHDAY=30"),
    ("min_impossivel.ics", "FREQ=MINUTELY;BYMONTH=2;BYMONTHDAY=30"),
]:
    p_sec = os.path.join(tmp, nome_sec)
    with open(p_sec, "w", encoding="utf-8") as f:
        f.write(
            "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\n"
            "DTSTART:20270101T000000Z\r\n"
            f"RRULE:{regra_sec}\r\n"
            "SUMMARY:Alta freq\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
        )
    t0 = time.monotonic()
    try:
        cal.atualizar_agenda(caminho=p_sec, hoje=HOJE, fuso=FUSO)
    except cal.ErroAgenda as e:
        assert "mantida" in str(e)
        assert time.monotonic() - t0 < 2.0
    else:
        raise AssertionError(f"{regra_sec} deveria ter falhado")
assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

# FREQ=SECONDLY e FREQ=MINUTELY junto de evento válido são contados como de fora
p_misto_freq = os.path.join(tmp, "misto_freq.ics")
with open(p_misto_freq, "w", encoding="utf-8") as f:
    f.write(
        "BEGIN:VCALENDAR\r\n"
        "BEGIN:VEVENT\r\nDTSTART:20270101T000000Z\r\nRRULE:FREQ=SECONDLY\r\nSUMMARY:S\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nDTSTART:20270101T000000Z\r\nRRULE:FREQ=MINUTELY\r\nSUMMARY:M\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20270707\r\nSUMMARY:Valido\r\nEND:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
res_misto = cal.atualizar_agenda(caminho=p_misto_freq, hoje=HOJE, fuso=FUSO)
assert res_misto["eventos_lidos"] == 1 and res_misto["ignorados"] == 2, res_misto
assert "2 de fora" in res_misto["mensagem"], res_misto["mensagem"]
assert res_misto["eventos"] == {"2027-07-07": ["Valido"]}, res_misto["eventos"]

# Prazo total de 20 s verificado fora da iteração: eventos com regra
# FREQ=DAILY;COUNT=5;BYYEARDAY=366;BYMONTH=1 (não devolvem nada e levariam >10 s)
# são interrompidos pelo prazo curto passado por parâmetro, mantendo a agenda anterior.
assert cal.TIMEOUT_EXPANSAO_AGENDA == 20
snapshot_prazo = open(cal.AGENDA_FILE, "rb").read()
ics_lento = os.path.join(tmp, "lento_yearday.ics")
with open(ics_lento, "w", encoding="utf-8") as f:
    f.write("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")
    for i in range(6):
        f.write(
            f"BEGIN:VEVENT\r\nUID:lento-{i}\r\n"
            "DTSTART:20270101T090000Z\r\n"
            "RRULE:FREQ=DAILY;COUNT=5;BYYEARDAY=366;BYMONTH=1\r\n"
            f"SUMMARY:Lento {i}\r\nEND:VEVENT\r\n"
        )
    f.write("END:VCALENDAR\r\n")

t0 = time.monotonic()
try:
    cal.atualizar_agenda(caminho=ics_lento, hoje=HOJE, fuso=FUSO, timeout=0.5)
except cal.ErroAgenda as e:
    dur = time.monotonic() - t0
    assert dur < 3.0, dur
    assert "prazo" in str(e) and "mantida" in str(e), str(e)
else:
    raise AssertionError("expansão lenta deveria estourar o prazo")
assert open(cal.AGENDA_FILE, "rb").read() == snapshot_prazo

# Restaura zip_arq na agenda para os testes seguintes.
cal.atualizar_agenda(caminho=zip_arq, hoje=HOJE, fuso=FUSO)
agenda_snapshot = open(cal.AGENDA_FILE, "rb").read()

# Zero eventos legíveis mantém agenda anterior
ics_zero = os.path.join(tmp, "zero.ics")
with open(ics_zero, "w", encoding="utf-8") as f:
    f.write("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART:20270101\r\nSTATUS:CANCELLED\r\nSUMMARY:X\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
try:
    cal.atualizar_agenda(caminho=ics_zero, hoje=HOJE, fuso=FUSO)
except cal.ErroAgenda as e:
    assert "mantida" in str(e)
else:
    raise AssertionError("zero eventos legíveis deveria falhar")
assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

# Mensagens de erro sanitizam sequências ANSI/OSC no caminho informado.
caminho_sujo = os.path.join(tmp, "\x1b[31minexistente\x1b]0;titulo\x07.ics")
try:
    cal.atualizar_agenda(caminho=caminho_sujo, hoje=HOJE, fuso=FUSO)
except cal.ErroAgenda as e:
    msg_err = str(e)
    assert "\x1b" not in msg_err and "\x07" not in msg_err and "titulo" not in msg_err, msg_err
else:
    raise AssertionError("caminho inexistente deveria falhar")

# UNTIL=99991231 em America/Sao_Paulo não estoura OverflowError e expande até o horizonte;
# evento com overflow real em UNTIL é pulado isoladamente (contado em ignorados).
ics_until_ext = os.path.join(tmp, "until_extremo.ics")
with open(ics_until_ext, "w", encoding="utf-8") as f:
    f.write(
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
        "BEGIN:VEVENT\r\nUID:u9999\r\n"
        "DTSTART;TZID=America/Sao_Paulo:20270105T090000\r\n"
        "RRULE:FREQ=YEARLY;UNTIL=99991231\r\n"
        "SUMMARY:Anual sem fim\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:u0001\r\n"
        "DTSTART;TZID=Asia/Tokyo:20270106T090000\r\n"
        "RRULE:FREQ=YEARLY;UNTIL=00010101T000000\r\n"
        "SUMMARY:Overflow ano 1\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:ok1\r\n"
        "DTSTART;VALUE=DATE:20270107\r\n"
        "SUMMARY:Normal\r\nEND:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
res_ext = cal.atualizar_agenda(caminho=ics_until_ext, hoje=HOJE, fuso=FUSO)
assert res_ext["ignorados"] == 1, res_ext
assert res_ext["eventos"].get("2027-01-05") == ["09:00 Anual sem fim"], res_ext["eventos"]
assert res_ext["eventos"].get("2029-01-05") == ["09:00 Anual sem fim"], res_ext["eventos"]
assert "2030-01-05" not in res_ext["eventos"]
assert res_ext["eventos"].get("2027-01-07") == ["Normal"]

# RDATE sem RRULE: horizonte (2035 cortado) e ano 9999 (não derruba a agenda).
ics_rdate_so = (
    "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
    "BEGIN:VEVENT\r\nUID:rd-horiz\r\n"
    "DTSTART;VALUE=DATE:20270105\r\n"
    "RDATE;VALUE=DATE:20270108,20350105\r\n"
    "SUMMARY:RDATE horizonte\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:rd-9999\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20270105T220000\r\n"
    "RDATE;VALUE=DATE:99991231\r\n"
    "SUMMARY:RDATE 9999\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:rd-ok\r\n"
    "DTSTART;VALUE=DATE:20270109\r\n"
    "SUMMARY:Sobrevive\r\nEND:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)
for fuso_rd in ("America/Sao_Paulo", "Asia/Tokyo"):
    pares_rd, _, _ = cal._processar_calendario_linhas(
        cal.desdobrar_ics(ics_rdate_so), hoje=HOJE, fuso=fuso_rd, recusar_excesso=True
    )
    mapa_rd = {}
    for d, t in pares_rd:
        mapa_rd.setdefault(d, []).append(t)
    assert "RDATE horizonte" in mapa_rd.get("2027-01-05", []), mapa_rd
    assert "RDATE horizonte" in mapa_rd.get("2027-01-08", []), mapa_rd
    assert "2035-01-05" not in mapa_rd, mapa_rd
    assert "Sobrevive" in mapa_rd.get("2027-01-09", []), mapa_rd

# Exclusão por data (EXDATE e RECURRENCE-ID):
# 1) Evento com hora (23:00 NY visto em SP): EXDATE/RECURRENCE-ID 20270105 remove só o dia 5 NY
#    (mantém 4 NY -> 05/01 01:00 SP e 6 NY -> 07/01 01:00 SP).
# 2) Dia inteiro com RECURRENCE-ID em Asia/Tokyo (20270105T000000): remove dia 5, mantém 4 e 6.
ics_exc = (
    "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
    "BEGIN:VEVENT\r\nUID:ny-exdate\r\n"
    "DTSTART;TZID=America/New_York:20270104T230000\r\n"
    "RRULE:FREQ=DAILY;COUNT=3\r\n"
    "EXDATE;VALUE=DATE:20270105\r\n"
    "SUMMARY:Noturno NY\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:ny-recid\r\n"
    "DTSTART;TZID=America/New_York:20270104T230000\r\n"
    "RRULE:FREQ=DAILY;COUNT=3\r\n"
    "SUMMARY:Noturno RecID\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:ny-recid\r\n"
    "RECURRENCE-ID;VALUE=DATE:20270105\r\n"
    "DTSTART;TZID=America/New_York:20270105T230000\r\n"
    "STATUS:CANCELLED\r\n"
    "SUMMARY:Noturno RecID\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:allday-tokyo\r\n"
    "DTSTART;VALUE=DATE:20270104\r\n"
    "RRULE:FREQ=DAILY;COUNT=3\r\n"
    "SUMMARY:Feriado\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:allday-tokyo\r\n"
    "RECURRENCE-ID;TZID=Asia/Tokyo:20270105T000000\r\n"
    "DTSTART;VALUE=DATE:20270105\r\n"
    "STATUS:CANCELLED\r\n"
    "SUMMARY:Feriado\r\nEND:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)
pares_exc, _, _ = cal._processar_calendario_linhas(
    cal.desdobrar_ics(ics_exc), hoje=HOJE, fuso="America/Sao_Paulo", recusar_excesso=True
)
mapa_exc = {}
for d, t in pares_exc:
    mapa_exc.setdefault(d, []).append(t)
assert "01:00 Noturno NY" in mapa_exc.get("2027-01-05", []), mapa_exc
assert "01:00 Noturno NY" not in mapa_exc.get("2027-01-06", []), mapa_exc
assert "01:00 Noturno NY" in mapa_exc.get("2027-01-07", []), mapa_exc
assert "01:00 Noturno RecID" in mapa_exc.get("2027-01-05", []), mapa_exc
assert "01:00 Noturno RecID" not in mapa_exc.get("2027-01-06", []), mapa_exc
assert "01:00 Noturno RecID" in mapa_exc.get("2027-01-07", []), mapa_exc
assert "Feriado" in mapa_exc.get("2027-01-04", []), mapa_exc
assert "Feriado" not in mapa_exc.get("2027-01-05", []), mapa_exc
assert "Feriado" in mapa_exc.get("2027-01-06", []), mapa_exc

# Duração nominal (dias/semanas na hora local do evento) vs exata (horas em UTC)
# nos dias de 23 horas (2027-03-14) e de 25 horas (2027-11-07) em America/New_York.
ics_dur_dst = (
    "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
    "BEGIN:VEVENT\r\nUID:ny23-p1d\r\n"
    "DTSTART;TZID=America/New_York:20270314T000000\r\n"
    "DURATION:P1D\r\nSUMMARY:Dia 23h\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:ny23-pt24h\r\n"
    "DTSTART;TZID=America/New_York:20270314T000000\r\n"
    "DURATION:PT24H\r\nSUMMARY:Exato 24h\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:ny25-p1d\r\n"
    "DTSTART;TZID=America/New_York:20271107T000000\r\n"
    "DURATION:P1D\r\nSUMMARY:Dia 25h\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:ny25-p1d-meia\r\n"
    "DTSTART;TZID=America/New_York:20271107T003000\r\n"
    "DURATION:P1D\r\nSUMMARY:Dia 25h meia\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:ny25-p1dt1h\r\n"
    "DTSTART;TZID=America/New_York:20271107T000000\r\n"
    "DURATION:P1DT1H\r\nSUMMARY:Dia 25h mais 1h\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:ny25-pt25h\r\n"
    "DTSTART;TZID=America/New_York:20271107T000000\r\n"
    "DURATION:PT25H\r\nSUMMARY:Exato 25h\r\nEND:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)
pares_dd, _, _ = cal._processar_calendario_linhas(
    cal.desdobrar_ics(ics_dur_dst), hoje=HOJE, fuso="America/New_York", recusar_excesso=True
)
mapa_dd = {}
for d, t in pares_dd:
    mapa_dd.setdefault(d, []).append(t)
assert "00:00 Dia 23h" in mapa_dd.get("2027-03-14", []) and "Dia 23h" not in mapa_dd.get("2027-03-15", []), mapa_dd
assert "00:00 Exato 24h" in mapa_dd.get("2027-03-14", []) and "Exato 24h" in mapa_dd.get("2027-03-15", []), mapa_dd
assert "00:00 Dia 25h" in mapa_dd.get("2027-11-07", []) and "Dia 25h" not in mapa_dd.get("2027-11-08", []), mapa_dd
assert "00:30 Dia 25h meia" in mapa_dd.get("2027-11-07", []) and "Dia 25h meia" in mapa_dd.get("2027-11-08", []), mapa_dd
assert "00:00 Dia 25h mais 1h" in mapa_dd.get("2027-11-07", []) and "Dia 25h mais 1h" in mapa_dd.get("2027-11-08", []), mapa_dd
assert "00:00 Exato 25h" in mapa_dd.get("2027-11-07", []) and "Exato 25h" not in mapa_dd.get("2027-11-08", []), mapa_dd

# Data de arquivo além do ano 9999 não gera traceback.
class _StExtremo:
    st_mtime = 1e18
assert cal._formatar_data_arquivo(_StExtremo(), cal._resolver_fuso(FUSO)) is None

# Números anômalos (dígito sobrescrito ² e >4300 dígitos em SEQUENCE e DURATION)
# nunca derrubam a agenda.
ics_nums = (
    "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
    "BEGIN:VEVENT\r\nUID:seq-sup\r\nSEQUENCE:²\r\n"
    "DTSTART;VALUE=DATE:20270210\r\nSUMMARY:Seq sobrescrito\r\nEND:VEVENT\r\n"
    f"BEGIN:VEVENT\r\nUID:seq-big\r\nSEQUENCE:{'9'*5000}\r\n"
    "DTSTART;VALUE=DATE:20270211\r\nSUMMARY:Seq grande\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:dur-sup\r\n"
    "DTSTART;VALUE=DATE:20270212\r\nDURATION:P²D\r\nSUMMARY:Dur sobrescrito\r\nEND:VEVENT\r\n"
    f"BEGIN:VEVENT\r\nUID:dur-big\r\n"
    f"DTSTART;VALUE=DATE:20270213\r\nDURATION:P{'9'*5000}D\r\nSUMMARY:Dur grande\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:ok-num\r\n"
    "DTSTART;VALUE=DATE:20270214\r\nSUMMARY:Valido numeros\r\nEND:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)
pares_num, lidos_num, ign_num = cal._processar_calendario_linhas(
    cal.desdobrar_ics(ics_nums), hoje=HOJE, fuso=FUSO, recusar_excesso=True
)
assert ign_num == 2, (lidos_num, ign_num)
assert ("2027-02-14", "Valido numeros") in pares_num, pares_num
assert ("2027-02-10", "Seq sobrescrito") in pares_num, pares_num
assert ("2027-02-11", "Seq grande") in pares_num, pares_num

# Laço determinístico com semente fixa corrompendo um campo por vez em um VEVENT
# ao lado de um evento sentinela válido: o sentinela sempre entra e nunca há exceção.
import random
rng = random.Random(20270102)
valores_ruins = [
    "",
    "texto-invalido",
    "²",
    "9" * 5000,
    "00010101T000000Z",
    "99991231T235959",
    "99991231",
    "P²D",
    f"P{'9' * 5000}D",
    "FREQ=DAILY;COUNT=²",
    f"FREQ=DAILY;COUNT={'9' * 5000}",
    "FREQ=DAILY;UNTIL=99991231",
    "FREQ=DAILY;UNTIL=00010101T000000",
]
# BYEASTER fora da faixa gera IndexError dentro da dateutil: eventos são pulados isoladamente.
ics_byeaster = (
    "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
    "BEGIN:VEVENT\r\nUID:be-5000\r\nDTSTART;VALUE=DATE:20270101\r\n"
    "RRULE:FREQ=YEARLY;BYEASTER=5000\r\nSUMMARY:Easter 5000\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:be-366\r\nDTSTART;VALUE=DATE:20270101\r\n"
    "RRULE:FREQ=YEARLY;BYEASTER=366\r\nSUMMARY:Easter 366\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:be-ok\r\nDTSTART;VALUE=DATE:20270420\r\n"
    "SUMMARY:Valido byeaster\r\nEND:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)
pares_be, lidos_be, ign_be = cal._processar_calendario_linhas(
    cal.desdobrar_ics(ics_byeaster), hoje=HOJE, fuso=FUSO, recusar_excesso=True
)
assert lidos_be == 1 and ign_be == 2, (lidos_be, ign_be)
assert ("2027-04-20", "Valido byeaster") in pares_be, pares_be
p_be = os.path.join(tmp, "byeaster.ics")
with open(p_be, "w", encoding="utf-8") as f:
    f.write(ics_byeaster)
res_be_cli = subprocess.run([f"{repo}/bin/jangada-agenda", p_be], capture_output=True, text=True)
assert res_be_cli.returncode == 0, res_be_cli.stderr
assert json.load(open(cal.AGENDA_FILE, encoding="utf-8"))["eventos"].get("2027-04-20") == ["Valido byeaster"]
campos_alvo = ["DTSTART", "DTEND", "DURATION", "SEQUENCE", "RRULE", "RDATE", "EXDATE", "RECURRENCE-ID"]
combinacoes = [(c, v, tz) for c in campos_alvo for v in valores_ruins for tz in ("", ";TZID=Fuso/Ficticio")]
rng.shuffle(combinacoes)
t0_fuzz = time.monotonic()
for campo, valor, param_tz in combinacoes:
    base_campos = {
        "UID": "alvo-fuzz",
        "DTSTART": "20270301T090000",
        "SUMMARY": "Fuzz",
    }
    linhas_ev = ["BEGIN:VEVENT"]
    for k, v in base_campos.items():
        if k == campo:
            continue
        linhas_ev.append(f"{k}:{v}")
    linhas_ev.append(f"{campo}{param_tz}:{valor}")
    linhas_ev.append("END:VEVENT")
    ics_fuzz = (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
        + "\r\n".join(linhas_ev)
        + "\r\nBEGIN:VEVENT\r\nUID:sentinela\r\nDTSTART;VALUE=DATE:20271111\r\n"
        "SUMMARY:Sentinela\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    )
    pares_f, lidos_f, _ = cal._processar_calendario_linhas(
        cal.desdobrar_ics(ics_fuzz), hoje=HOJE, fuso=FUSO, recusar_excesso=True
    )
    assert lidos_f >= 1 and ("2027-11-11", "Sentinela") in pares_f, (campo, valor, param_tz, pares_f)
assert time.monotonic() - t0_fuzz < 5.0, time.monotonic() - t0_fuzz

# Interrupção (KeyboardInterrupt) encerra o grupo do filho sem deixá-lo órfão;
# e RLIMIT_CPU é aplicado no filho.
procs_capturados = []
orig_popen = cal.subprocess.Popen
class _PopenInterrompido(orig_popen):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        procs_capturados.append(self)
    def communicate(self, *a, **kw):
        raise KeyboardInterrupt()

cal.subprocess.Popen = _PopenInterrompido
try:
    try:
        cal.atualizar_agenda(caminho=ics_lento, hoje=HOJE, fuso=FUSO, timeout=5)
    except KeyboardInterrupt:
        pass
    else:
        raise AssertionError("KeyboardInterrupt deveria propagar")
finally:
    cal.subprocess.Popen = orig_popen
assert len(procs_capturados) == 1
assert procs_capturados[0].poll() is not None, "filho deveria ter sido encerrado no Ctrl+C"

subprocess.run(
    [
        sys.executable, "-I", "-c",
        "import importlib.util, resource, sys; "
        "spec = importlib.util.spec_from_file_location('cal', sys.argv[1]); "
        "cal = importlib.util.module_from_spec(spec); spec.loader.exec_module(cal); "
        "cal._aplicar_limite_cpu_filho(17); "
        "soft, hard = resource.getrlimit(resource.RLIMIT_CPU); "
        "assert soft == 17 and hard == 17, (soft, hard)",
        f"{tmp}/calendario_mod.py",
    ],
    check=True,
)

# Toda falha em atualizar_agenda (disco cheio na gravação, falha no TemporaryFile
# ou agenda.json symlink) vira ErroAgenda com aviso de agenda mantida.
cal.atualizar_agenda(caminho=zip_arq, hoje=HOJE, fuso=FUSO)
agenda_snapshot = open(cal.AGENDA_FILE, "rb").read()

orig_dump = cal.json.dump
def dump_cheio(*a, **kw):
    raise OSError(28, "No space left on device")
cal.json.dump = dump_cheio
try:
    try:
        cal.atualizar_agenda(caminho=ics_until_ext, hoje=HOJE, fuso=FUSO)
    except cal.ErroAgenda as e:
        assert "mantida" in str(e), str(e)
    else:
        raise AssertionError("falha de gravação deveria virar ErroAgenda")
finally:
    cal.json.dump = orig_dump
assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

orig_tmpfile = cal.tempfile.TemporaryFile
def tmpfile_cheio(*a, **kw):
    raise OSError(28, "No space left on device")
cal.tempfile.TemporaryFile = tmpfile_cheio
try:
    try:
        cal.atualizar_agenda(caminho=ics_until_ext, hoje=HOJE, fuso=FUSO)
    except cal.ErroAgenda as e:
        assert "mantida" in str(e), str(e)
    else:
        raise AssertionError("falha no TemporaryFile deveria virar ErroAgenda")
finally:
    cal.tempfile.TemporaryFile = orig_tmpfile
assert open(cal.AGENDA_FILE, "rb").read() == agenda_snapshot

# 2g. Sem dateutil: atualizar falha citando python-dateutil; o resto funciona.
orig_import = builtins.__import__
def import_sem_dateutil(name, *args, **kwargs):
    if name == "dateutil" or name.startswith("dateutil."):
        raise ImportError("No module named 'dateutil'")
    return orig_import(name, *args, **kwargs)

salvos = {k: sys.modules.pop(k) for k in list(sys.modules) if k == "dateutil" or k.startswith("dateutil.")}
builtins.__import__ = import_sem_dateutil
try:
    try:
        cal.atualizar_agenda(caminho=ics_6, hoje=HOJE, fuso=FUSO)
    except cal.ErroAgenda as e:
        assert "python-dateutil" in str(e), str(e)
    else:
        raise AssertionError("sem dateutil deveria falhar")
    # O resto do calendário segue funcionando, inclusive importar com RRULE.
    assert "2027-01-04" in cal.carregar_eventos()
    assert "2027-01-04" in cal.carregar_agenda()
    assert cal.parsear_ics(b"BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART:20270102\r\nSUMMARY:Ok\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n") == [("2027-01-02", "Ok")]

    ics_imp = os.path.join(tmp, "imp_igual_base.ics")
    with open(ics_imp, "w", encoding="utf-8") as f:
        f.write(
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
            "BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20270801\r\nRRULE:FREQ=DAILY;COUNT=3\r\nSUMMARY:Recorrente imp\r\nEND:VEVENT\r\n"
            "BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20270810\r\nDTEND;VALUE=DATE:20270813\r\nSUMMARY:Varios dias imp\r\nEND:VEVENT\r\n"
            "BEGIN:VEVENT\r\nDTSTART:20270820T140000\r\nSUMMARY:Com hora imp\r\nEND:VEVENT\r\n"
            "END:VCALENDAR\r\n"
        )
    cal.cli_importar([ics_imp])
    ev_locais = cal.carregar_eventos()
    assert ev_locais.get("2027-08-01") == ["Recorrente imp"], ev_locais
    assert "2027-08-02" not in ev_locais and "2027-08-03" not in ev_locais, ev_locais
    assert ev_locais.get("2027-08-10") == ["Varios dias imp"], ev_locais
    assert "2027-08-11" not in ev_locais and "2027-08-12" not in ev_locais, ev_locais
    assert ev_locais.get("2027-08-20") == ["Com hora imp"], ev_locais
finally:
    builtins.__import__ = orig_import
    sys.modules.update(salvos)

# 2i. Fuso real do sistema em processo com TZ=America/New_York:
# janeiro (UTC-5) e julho (UTC-4) em UTC convertem com o deslocamento de cada data,
# tanto via ZoneInfo(TZ) quanto no fallback astimezone() sem argumento.
ics_dst_sys = os.path.join(tmp, "dst_sistema.ics")
with open(ics_dst_sys, "w", encoding="utf-8") as f:
    f.write(
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
        "BEGIN:VEVENT\r\nUID:jan-utc\r\nDTSTART:20270115T150000Z\r\nSUMMARY:Inverno NY\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:jul-utc\r\nDTSTART:20270715T150000Z\r\nSUMMARY:Verao NY\r\nEND:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
casa_ny = os.path.join(tmp, "casa_ny")
os.makedirs(os.path.join(casa_ny, ".config", "jangada"), exist_ok=True)
env_ny = os.environ.copy()
env_ny.update({
    "HOME": casa_ny,
    "XDG_CONFIG_HOME": os.path.join(casa_ny, ".config"),
    "XDG_STATE_HOME": os.path.join(casa_ny, ".local", "state"),
    "TZ": "America/New_York",
})
subprocess.run(
    [f"{repo}/bin/jangada-agenda", ics_dst_sys],
    check=True,
    capture_output=True,
    env=env_ny,
)
ag_ny = json.load(open(os.path.join(casa_ny, ".config", "jangada", "agenda.json"), encoding="utf-8"))
assert ag_ny["eventos"].get("2027-01-15") == ["10:00 Inverno NY"], ag_ny["eventos"]
assert ag_ny["eventos"].get("2027-07-15") == ["11:00 Verao NY"], ag_ny["eventos"]

# Confere também o fallback astimezone() sem ZoneInfo num processo com TZ=America/New_York:
# eventos em UTC, RRULE sem fuso (e TZID desconhecido) e RDATE sem RRULE atravessando
# horário de verão, com UNTIL em UTC convertido para hora local sem fuso.
ics_dst_rrule = os.path.join(tmp, "dst_rrule_sem_fuso.ics")
with open(ics_dst_rrule, "w", encoding="utf-8") as f:
    f.write(
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
        "BEGIN:VEVENT\r\nUID:flutuante-ny\r\n"
        "DTSTART:20270101T090000\r\n"
        "RRULE:FREQ=MONTHLY;UNTIL=20270701T130000Z\r\n"
        "SUMMARY:Sem fuso\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:tzid-desc-ny\r\n"
        "DTSTART;TZID=Fuso/Desconhecido:20270102T090000\r\n"
        "RRULE:FREQ=MONTHLY;COUNT=7\r\n"
        "SUMMARY:TZID desconhecido\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:rdate-sem-rrule-ny\r\n"
        "DTSTART:20270103T090000\r\n"
        "RDATE;VALUE=DATE:20270703\r\n"
        "SUMMARY:RDATE sem fuso\r\nEND:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
subprocess.run(
    [
        sys.executable, "-I", "-c",
        "import datetime, importlib.util, sys; "
        "spec = importlib.util.spec_from_file_location('cal', sys.argv[1]); "
        "cal = importlib.util.module_from_spec(spec); spec.loader.exec_module(cal); "
        "cal._obter_zoneinfo_sistema = lambda: None; "
        "pares = cal.parsear_ics(open(sys.argv[2], 'rb').read()); "
        "assert pares == [('2027-01-15', '10:00 Inverno NY'), ('2027-07-15', '11:00 Verao NY')], pares; "
        "pares_rr = cal.parsear_ics(open(sys.argv[3], 'rb').read(), hoje=datetime.date(2027, 1, 1)); "
        "mapa = {}; [mapa.setdefault(d, []).append(t) for d, t in pares_rr]; "
        "assert mapa.get('2027-01-01') == ['09:00 Sem fuso'], mapa; "
        "assert mapa.get('2027-07-01') == ['09:00 Sem fuso'], mapa; "
        "assert '2027-08-01' not in mapa, mapa; "
        "assert mapa.get('2027-01-02') == ['09:00 TZID desconhecido'], mapa; "
        "assert mapa.get('2027-07-02') == ['09:00 TZID desconhecido'], mapa; "
        "assert mapa.get('2027-01-03') == ['09:00 RDATE sem fuso'], mapa; "
        "assert mapa.get('2027-07-03') == ['09:00 RDATE sem fuso'], mapa",
        f"{tmp}/calendario_mod.py",
        ics_dst_sys,
        ics_dst_rrule,
    ],
    check=True,
    env=env_ny,
)

# 2h. Leitura tolerante de agenda.json ilegível ou com formato inválido.
with open(cal.AGENDA_FILE, "w", encoding="utf-8") as f:
    f.write("{corrompido")
cal.AVISOS_PENDENTES.clear()
assert cal.carregar_agenda() == {}
assert cal.AVISOS_PENDENTES

with open(cal.AGENDA_FILE, "w", encoding="utf-8") as f:
    json.dump({"versao": 99, "atualizado_em": None, "sha256": None, "eventos": {}}, f)
cal.AVISOS_PENDENTES.clear()
assert cal.carregar_agenda() == {}
assert cal.AVISOS_PENDENTES
PY

# 3. Fluxo ponta a ponta do comando bin/jangada-agenda (sem argumento e repetição SHA-256).
casa_cli="$tmp/casa_cli"
mkdir -p "$casa_cli/Downloads" "$casa_cli/.config/jangada" "$casa_cli/.local/state/jangada"
printf 'XDG_DOWNLOAD_DIR="$HOME/Downloads"\n' >"$casa_cli/.config/user-dirs.dirs"
cat >"$casa_cli/Downloads/export.ics" <<'ICS'
BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:cli-1
DTSTART;VALUE=DATE:20270601
DTEND;VALUE=DATE:20270603
SUMMARY:Oficina
END:VEVENT
END:VCALENDAR
ICS
touch -d '2027-01-02 10:00:00 -0300' "$casa_cli/Downloads/export.ics"

env HOME="$casa_cli" XDG_CONFIG_HOME="$casa_cli/.config" XDG_STATE_HOME="$casa_cli/.local/state" \
    TZ="America/Sao_Paulo" "$repo/bin/jangada-agenda" >"$tmp/cli1.out" 2>"$tmp/cli1.err"; rc=$?
conferir "CLI jangada-agenda sem argumento atualiza com código 0" test "$rc" -eq 0
conferir "CLI jangada-agenda informa nome do arquivo" grep -q "export.ics" "$tmp/cli1.out"
conferir "CLI jangada-agenda grava agenda.json" test -f "$casa_cli/.config/jangada/agenda.json"

env HOME="$casa_cli" XDG_CONFIG_HOME="$casa_cli/.config" XDG_STATE_HOME="$casa_cli/.local/state" \
    TZ="America/Sao_Paulo" "$repo/bin/jangada-agenda" >"$tmp/cli2.out" 2>"$tmp/cli2.err"; rc=$?
conferir "CLI jangada-agenda repetido (mesmo SHA-256) sai com 0" test "$rc" -eq 0
conferir "CLI jangada-agenda repetido avisa que é o mesmo arquivo" grep -q "mesmo arquivo" "$tmp/cli2.out"

env HOME="$casa_cli" XDG_CONFIG_HOME="$casa_cli/.config" XDG_STATE_HOME="$casa_cli/.local/state" \
    TZ="America/Sao_Paulo" "$repo/bin/jangada-agenda" "$casa_cli/Downloads/inexistente.ics" \
    >"$tmp/cli3.out" 2>"$tmp/cli3.err"; rc=$?
conferir "CLI jangada-agenda com falha sai com código 1" test "$rc" -eq 1
conferir "CLI jangada-agenda com falha diz que a agenda anterior foi mantida" grep -q "mantida" "$tmp/cli3.err"

# Falha sem argumento (arquivo mais novo em Downloads é convite cancelado) informa nome e data do arquivo.
cat >"$casa_cli/Downloads/convite_cancelado.ics" <<'ICS'
BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
DTSTART;VALUE=DATE:20270602
STATUS:CANCELLED
SUMMARY:Cancelado
END:VEVENT
END:VCALENDAR
ICS
touch -d '2027-01-02 15:45:00 -0300' "$casa_cli/Downloads/convite_cancelado.ics"
env HOME="$casa_cli" XDG_CONFIG_HOME="$casa_cli/.config" XDG_STATE_HOME="$casa_cli/.local/state" \
    TZ="America/Sao_Paulo" "$repo/bin/jangada-agenda" \
    >"$tmp/cli_falha_auto.out" 2>"$tmp/cli_falha_auto.err"; rc=$?
conferir "CLI jangada-agenda com falha sem argumento informa nome e data do arquivo usado" \
    bash -c 'test "$1" -eq 1 && grep -q "convite_cancelado.ics" "$2" && grep -q "02/01/2027 15:45" "$2" && grep -q "mantida" "$2"' _ \
    "$rc" "$tmp/cli_falha_auto.err"
rm -f "$casa_cli/Downloads/convite_cancelado.ics"

# Nome de arquivo fora de UTF-8 (Latin-1, ex.: reuni\xe3o.ics) sem argumento: sai com 0 na 1a vez e na repetição, sem Traceback.
casa_latin1="$tmp/casa_latin1"
mkdir -p "$casa_latin1/Downloads" "$casa_latin1/.config/jangada" "$casa_latin1/.local/state/jangada"
printf 'XDG_DOWNLOAD_DIR="$HOME/Downloads"\n' >"$casa_latin1/.config/user-dirs.dirs"
python3 -I - "$casa_latin1/Downloads" <<'PY'
import os, sys
caminho = os.path.join(os.fsencode(sys.argv[1]), b"reuni\xe3o.ics")
with open(caminho, "wb") as f:
    f.write(
        b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n"
        b"DTSTART;VALUE=DATE:20270615\r\nSUMMARY:Latin1 ok\r\n"
        b"END:VEVENT\r\nEND:VCALENDAR\r\n"
    )
os.utime(caminho, (1798898400, 1798898400))
PY
env HOME="$casa_latin1" XDG_CONFIG_HOME="$casa_latin1/.config" XDG_STATE_HOME="$casa_latin1/.local/state" \
    TZ="America/Sao_Paulo" "$repo/bin/jangada-agenda" >"$tmp/l1_1.out" 2>"$tmp/l1_1.err"; rc1=$?
env HOME="$casa_latin1" XDG_CONFIG_HOME="$casa_latin1/.config" XDG_STATE_HOME="$casa_latin1/.local/state" \
    TZ="America/Sao_Paulo" "$repo/bin/jangada-agenda" >"$tmp/l1_2.out" 2>"$tmp/l1_2.err"; rc2=$?
conferir "CLI jangada-agenda com nome não UTF-8 sai com 0 na 1a vez e na repetição, sem Traceback" \
    bash -c 'test "$1" -eq 0 && test "$2" -eq 0 && ! grep -q "Traceback" "$3" "$4" "$5" "$6" && grep -q "mesmo arquivo" "$5"' _ \
    "$rc1" "$rc2" "$tmp/l1_1.out" "$tmp/l1_1.err" "$tmp/l1_2.out" "$tmp/l1_2.err"

ln -s "$casa_cli/Downloads/export.ics" "$casa_cli/Downloads/atalho.ics"
env HOME="$casa_cli" XDG_CONFIG_HOME="$casa_cli/.config" XDG_STATE_HOME="$casa_cli/.local/state" \
    TZ="America/Sao_Paulo" "$repo/bin/jangada-agenda" "$casa_cli/Downloads/atalho.ics" \
    >"$tmp/cli4.out" 2>"$tmp/cli4.err"; rc=$?
conferir "CLI jangada-agenda recusa link simbólico com código 1" test "$rc" -eq 1

mkfifo "$casa_cli/Downloads/canal.ics"
timeout 5 env HOME="$casa_cli" XDG_CONFIG_HOME="$casa_cli/.config" XDG_STATE_HOME="$casa_cli/.local/state" \
    TZ="America/Sao_Paulo" "$repo/bin/jangada-agenda" "$casa_cli/Downloads/canal.ics" \
    >"$tmp/cli5.out" 2>"$tmp/cli5.err"; rc=$?
conferir "CLI jangada-agenda recusa FIFO sem travar" test "$rc" -eq 1
rm -f "$casa_cli/Downloads/canal.ics"

# Falha na leitura/gravação de agenda.json (symlink) sai com 1, avisa mantida e sem traceback.
casa_sym_ag="$tmp/casa_sym_ag"
mkdir -p "$casa_sym_ag/.config/jangada" "$casa_sym_ag/.local/state/jangada"
ln -s "$tmp/alvo_sym_ag" "$casa_sym_ag/.config/jangada/agenda.json"
env HOME="$casa_sym_ag" XDG_CONFIG_HOME="$casa_sym_ag/.config" XDG_STATE_HOME="$casa_sym_ag/.local/state" \
    TZ="America/Sao_Paulo" "$repo/bin/jangada-agenda" "$casa_cli/Downloads/export.ics" \
    >"$tmp/cli_sym_ag.out" 2>"$tmp/cli_sym_ag.err"; rc=$?
conferir "CLI jangada-agenda com agenda.json symlink sai com 1, avisa mantida e sem traceback" \
    bash -c 'test "$1" -eq 1 && grep -q "mantida" "$2" && ! grep -q "Traceback" "$2"' _ \
    "$rc" "$tmp/cli_sym_ag.err"

# python3 -I ignora dateutil.py e json.py plantados na pasta atual (calendário e migração).
armadilha="$tmp/armadilha"
mkdir -p "$armadilha"
printf 'open("%s/executou", "w").write("dateutil"); raise SystemExit(99)\n' "$armadilha" >"$armadilha/dateutil.py"
printf 'open("%s/executou", "w").write("json"); raise SystemExit(99)\n' "$armadilha" >"$armadilha/json.py"
cat >"$tmp/iso_rrule.ics" <<'ICS'
BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:iso-rr
DTSTART;VALUE=DATE:20200901
RRULE:FREQ=DAILY;COUNT=2
SUMMARY:Isolado
END:VEVENT
END:VCALENDAR
ICS
casa_iso="$tmp/casa_iso"
mkdir -p "$casa_iso/.config/jangada" "$casa_iso/.local/state/jangada"
printf '{"2027-09-01": ["Isolado"]}\n' >"$casa_iso/.local/state/jangada/calendario-cache.json"
(
    cd "$armadilha" &&
    env HOME="$casa_iso" XDG_CONFIG_HOME="$casa_iso/.config" XDG_STATE_HOME="$casa_iso/.local/state" \
        JANGADA_PATH="$repo" JANGADA_SIMULAR=0 TZ="America/Sao_Paulo" \
        bash "$repo/migrations/202701012330-agenda.sh" >/dev/null 2>&1 &&
    env HOME="$casa_iso" XDG_CONFIG_HOME="$casa_iso/.config" XDG_STATE_HOME="$casa_iso/.local/state" \
        JANGADA_PATH="$repo" JANGADA_SIMULAR=0 TZ="America/Sao_Paulo" \
        bash "$repo/migrations/202701012330-agenda.sh" >/dev/null 2>&1
); rc_m=$?
(
    cd "$armadilha" &&
    env HOME="$casa_iso" XDG_CONFIG_HOME="$casa_iso/.config" XDG_STATE_HOME="$casa_iso/.local/state" \
        TZ="America/Sao_Paulo" "$repo/bin/jangada-agenda" "$tmp/iso_rrule.ics" >/dev/null 2>&1
); rc_a=$?
conferir "python3 -I ignora dateutil.py e json.py plantados na pasta atual" \
    test "$rc_m" -eq 0 -a "$rc_a" -eq 0 -a ! -e "$armadilha/executou"

# 4. Migração migrations/202701012330-agenda.sh (todos os cenários).
mig="$repo/migrations/202701012330-agenda.sh"
rodar_mig() {
    local c="$1" sim="${2:-0}"
    env HOME="$c" XDG_CONFIG_HOME="$c/.config" XDG_STATE_HOME="$c/.local/state" \
        JANGADA_PATH="$repo" JANGADA_SIMULAR="$sim" TZ="America/Sao_Paulo" \
        bash "$mig"
}

# 4a. Sem linha ativa em jangada.conf + cache válido -> cria linha, migra cache, remove antigo sem .bak ao lado.
c1="$tmp/mig_sem_linha"
mkdir -p "$c1/.config/jangada" "$c1/.local/state/jangada"
printf 'JANGADA_INTERFACE=componentes\n' >"$c1/.config/jangada/jangada.conf"
printf '{"2027-02-01": ["Consulta"]}\n' >"$c1/.local/state/jangada/calendario-cache.json"
touch -d '2027-01-01 12:34:00 -0300' "$c1/.local/state/jangada/calendario-cache.json"

rodar_mig "$c1" 1 >"$tmp/m1_sim.out" 2>"$tmp/m1_sim.err"; rc=$?
conferir "migração (simulação) sai com 0" test "$rc" -eq 0
conferir "migração (simulação) não altera jangada.conf" \
    bash -c '! grep -q JANGADA_ISOLAR_OCULTAR_EXTRA "$1"' _ "$c1/.config/jangada/jangada.conf"
conferir "migração (simulação) não cria agenda.json" test ! -e "$c1/.config/jangada/agenda.json"
conferir "migração (simulação) não remove calendario-cache.json" \
    test -f "$c1/.local/state/jangada/calendario-cache.json"
conferir "migração (simulação) não cria .bak" \
    test -z "$(find "$c1/.config/jangada" -name '*.bak')"

rodar_mig "$c1" 0 >"$tmp/m1.out" 2>"$tmp/m1.err"; rc=$?
conferir "migração sem linha sai com 0" test "$rc" -eq 0
conferir "migração criou cópia de segurança de jangada.conf" \
    test -n "$(find "$c1/.config/jangada" -maxdepth 1 -name 'jangada.conf.jangada-*.bak')"
conferir "migração acrescentou linha JANGADA_ISOLAR_OCULTAR_EXTRA" \
    grep -qxF 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:~/.config/jangada/eventos.json' \
    "$c1/.config/jangada/jangada.conf"
conferir "migração criou agenda.json válido (0600, sha256 nulo, data do cache) e removeu cache sem .bak" \
    python3 - "$c1" <<'PY'
import json, os, stat, sys
c1 = sys.argv[1]
ag = os.path.join(c1, ".config", "jangada", "agenda.json")
ca = os.path.join(c1, ".local", "state", "jangada", "calendario-cache.json")
assert os.path.isfile(ag) and not os.path.exists(ca)
assert not [n for n in os.listdir(os.path.dirname(ca)) if ".bak" in n]
assert stat.S_IMODE(os.stat(ag).st_mode) == 0o600
d = json.load(open(ag, encoding="utf-8"))
assert d["versao"] == 1
assert d["sha256"] is None
assert d["atualizado_em"].startswith("2027-01-01T12:34:00"), d["atualizado_em"]
assert d["eventos"] == {"2027-02-01": ["Consulta"]}, d
PY

# Repetição (idempotência): rodar de novo não altera nada nem cria novo .bak.
baks_antes="$(find "$c1/.config/jangada" -maxdepth 1 -name '*.bak' | wc -l)"
rodar_mig "$c1" 0 >"$tmp/m1_rep.out" 2>"$tmp/m1_rep.err"; rc=$?
baks_depois="$(find "$c1/.config/jangada" -maxdepth 1 -name '*.bak' | wc -l)"
conferir "migração repetida sai com 0 e não cria novo .bak" \
    test "$rc" -eq 0 -a "$baks_antes" -eq "$baks_depois"

# 4b. Com linha ativa existente: preserva valor e ordem, acrescenta só o que falta,
# reconhecendo ~/, $HOME/, absoluta e relativa à casa.
c2="$tmp/mig_com_linha"
mkdir -p "$c2/.config/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/segredos:.config/jangada/eventos.json\n' \
    >"$c2/.config/jangada/jangada.conf"
rodar_mig "$c2" 0 >"$tmp/m2.out" 2>"$tmp/m2.err"; rc=$?
conferir "migração com linha parcial preserva ordem e acrescenta só o faltante" \
    grep -qxF 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/segredos:.config/jangada/eventos.json:~/.config/jangada/agenda.json' \
    "$c2/.config/jangada/jangada.conf"

c2b="$tmp/mig_formas"
mkdir -p "$c2b/.config/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=$HOME/.config/jangada/agenda.json:%s/.config/jangada/eventos.json\n' "$c2b" \
    >"$c2b/.config/jangada/jangada.conf"
rodar_mig "$c2b" 0 >"$tmp/m2b.out" 2>"$tmp/m2b.err"; rc=$?
conferir "migração reconhece \$HOME/ na primeira posição e caminho absoluto sem mexer nem criar .bak" \
    test "$rc" -eq 0 -a -z "$(find "$c2b/.config/jangada" -name '*.bak')"

# Formas que o Core não expande contam como faltantes, preservando valor e ordem existentes:
# $HOME/ na segunda posição, ${HOME}/ na 1a e na 2a, ~ sozinho fora da 1a e valor começando com ":".
c2c="$tmp/mig_home_segunda"
mkdir -p "$c2c/.config/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/eventos.json:$HOME/.config/jangada/agenda.json\n' \
    >"$c2c/.config/jangada/jangada.conf"
rodar_mig "$c2c" 0 >"$tmp/m2c.out" 2>"$tmp/m2c.err"; rc=$?
conferir "migração não confunde \$HOME/ na segunda posição e acrescenta ~/.config/jangada/agenda.json" \
    grep -qxF 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/eventos.json:$HOME/.config/jangada/agenda.json:~/.config/jangada/agenda.json' \
    "$c2c/.config/jangada/jangada.conf"

c2d="$tmp/mig_chaves_primeira"
mkdir -p "$c2d/.config/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=${HOME}/.config/jangada/agenda.json:~/.config/jangada/eventos.json\n' \
    >"$c2d/.config/jangada/jangada.conf"
rodar_mig "$c2d" 0 >"$tmp/m2d.out" 2>"$tmp/m2d.err"; rc=$?
conferir "migração não aceita \${HOME}/ na primeira posição e acrescenta agenda.json" \
    grep -qxF 'JANGADA_ISOLAR_OCULTAR_EXTRA=${HOME}/.config/jangada/agenda.json:~/.config/jangada/eventos.json:~/.config/jangada/agenda.json' \
    "$c2d/.config/jangada/jangada.conf"

c2e="$tmp/mig_chaves_segunda"
mkdir -p "$c2e/.config/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:${HOME}/.config/jangada/eventos.json\n' \
    >"$c2e/.config/jangada/jangada.conf"
rodar_mig "$c2e" 0 >"$tmp/m2e.out" 2>"$tmp/m2e.err"; rc=$?
conferir "migração não aceita \${HOME}/ na segunda posição e acrescenta eventos.json" \
    grep -qxF 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:${HOME}/.config/jangada/eventos.json:~/.config/jangada/eventos.json' \
    "$c2e/.config/jangada/jangada.conf"

c2f="$tmp/mig_til_segunda"
mkdir -p "$c2f/.config/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/segredos:~\n' >"$c2f/.config/jangada/jangada.conf"
rodar_mig "$c2f" 0 >"$tmp/m2f.out" 2>"$tmp/m2f.err"; rc=$?
conferir "migração trata ~ sozinho fora da primeira posição sem quebrar ordem" \
    grep -qxF 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/segredos:~:~/.config/jangada/agenda.json:~/.config/jangada/eventos.json' \
    "$c2f/.config/jangada/jangada.conf"

c2g="$tmp/mig_dois_pontos_inicio"
mkdir -p "$c2g/.config/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=:$HOME/.config/jangada/agenda.json:~/.config/jangada/eventos.json\n' \
    >"$c2g/.config/jangada/jangada.conf"
rodar_mig "$c2g" 0 >"$tmp/m2g.out" 2>"$tmp/m2g.err"; rc=$?
conferir "migração com valor começando com : não expande \$HOME/ e preserva o valor original" \
    grep -qxF 'JANGADA_ISOLAR_OCULTAR_EXTRA=:$HOME/.config/jangada/agenda.json:~/.config/jangada/eventos.json:~/.config/jangada/agenda.json' \
    "$c2g/.config/jangada/jangada.conf"

# 4b2. Última linha completa sem quebra de linha final: acrescenta \n com cópia de segurança e migra;
# segunda execução não cria novo .bak.
c2nl="$tmp/mig_sem_quebra_final"
mkdir -p "$c2nl/.config/jangada" "$c2nl/.local/state/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:~/.config/jangada/eventos.json' \
    >"$c2nl/.config/jangada/jangada.conf"
printf '{"2027-02-05": ["Sem quebra"]}\n' >"$c2nl/.local/state/jangada/calendario-cache.json"
touch -d '2027-01-01 13:00:00 -0300' "$c2nl/.local/state/jangada/calendario-cache.json"
rodar_mig "$c2nl" 0 >"$tmp/m2nl1.out" 2>"$tmp/m2nl1.err"; rc=$?
baks_nl1="$(find "$c2nl/.config/jangada" -maxdepth 1 -name '*.bak' | wc -l)"
conferir "migração sem quebra final grava quebra, cria .bak e migra cache" \
    bash -c 'test "$1" -eq 0 && test "$2" -eq 1 && test "$(tail -c 1 "$3" | wc -l)" -eq 1 && grep -qxF "JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:~/.config/jangada/eventos.json" "$3" && test -f "$4" && test ! -e "$5"' _ \
    "$rc" "$baks_nl1" "$c2nl/.config/jangada/jangada.conf" "$c2nl/.config/jangada/agenda.json" "$c2nl/.local/state/jangada/calendario-cache.json"
rodar_mig "$c2nl" 0 >"$tmp/m2nl2.out" 2>"$tmp/m2nl2.err"; rc=$?
baks_nl2="$(find "$c2nl/.config/jangada" -maxdepth 1 -name '*.bak' | wc -l)"
conferir "segunda execução após corrigir quebra final não cria outro .bak" \
    test "$rc" -eq 0 -a "$baks_nl2" -eq "$baks_nl1"

# 4b3. Falha ao criar jangada.conf (cp que sai com 1 e cp que grava metade e sai com 1):
# não diz criado, avisa com código 0, não cria agenda.json e mantém cache.
for modo_cp in falha_seca metade; do
    ccp="$tmp/mig_cp_$modo_cp"
    bincp="$tmp/bin_cp_$modo_cp"
    mkdir -p "$ccp/.local/state/jangada" "$bincp"
    printf '{"2027-02-06": ["Cache cp"]}\n' >"$ccp/.local/state/jangada/calendario-cache.json"
    touch -d '2027-01-01 13:10:00 -0300' "$ccp/.local/state/jangada/calendario-cache.json"
    if [ "$modo_cp" = falha_seca ]; then
        printf '#!/bin/sh\nexit 1\n' >"$bincp/cp"
    else
        printf '#!/bin/sh\nhead -n 10 "$1" >"$2"\nexit 1\n' >"$bincp/cp"
    fi
    chmod +x "$bincp/cp"
    env PATH="$bincp:$PATH" HOME="$ccp" XDG_CONFIG_HOME="$ccp/.config" XDG_STATE_HOME="$ccp/.local/state" \
        JANGADA_PATH="$repo" JANGADA_SIMULAR=0 TZ="America/Sao_Paulo" \
        bash "$mig" >"$tmp/m_cp_$modo_cp.out" 2>"$tmp/m_cp_$modo_cp.err"; rc=$?
    sobras_cp="$(find "$ccp/.config/jangada" -maxdepth 1 -name '.jangada.conf.*' 2>/dev/null || true)"
    conferir "migração com cp ($modo_cp) avisa (0), não cria conf nem sobra temporário, mantém cache" \
        bash -c 'test "$1" -eq 0 && test -s "$2" && ! grep -q "criado:" "$3" && test ! -e "$4" && test -z "$5" && test ! -e "$6" && test -f "$7"' _ \
        "$rc" "$tmp/m_cp_$modo_cp.err" "$tmp/m_cp_$modo_cp.out" "$ccp/.config/jangada/jangada.conf" "$sobras_cp" "$ccp/.config/jangada/agenda.json" "$ccp/.local/state/jangada/calendario-cache.json"
    rodar_mig "$ccp" 0 >"$tmp/m_cp_${modo_cp}_ok.out" 2>"$tmp/m_cp_${modo_cp}_ok.err"; rc2=$?
    conferir "nova execução com cp normal após falha ($modo_cp) conclui a migração" \
        test "$rc2" -eq 0 -a -f "$ccp/.config/jangada/jangada.conf" -a -f "$ccp/.config/jangada/agenda.json" -a ! -e "$ccp/.local/state/jangada/calendario-cache.json"
done

# 4b4. jangada.conf ilegível (chmod 000): avisa com 0, não cria agenda.json e mantém cache.
if [ "$(id -u)" != 0 ]; then
    cileg="$tmp/mig_conf_ilegivel"
    mkdir -p "$cileg/.config/jangada" "$cileg/.local/state/jangada"
    printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:~/.config/jangada/eventos.json\n' \
        >"$cileg/.config/jangada/jangada.conf"
    chmod 000 "$cileg/.config/jangada/jangada.conf"
    printf '{"2027-02-07": ["Cache ilegivel"]}\n' >"$cileg/.local/state/jangada/calendario-cache.json"
    touch -d '2027-01-01 13:20:00 -0300' "$cileg/.local/state/jangada/calendario-cache.json"
    rodar_mig "$cileg" 0 >"$tmp/m_ileg.out" 2>"$tmp/m_ileg.err"; rc=$?
    chmod 600 "$cileg/.config/jangada/jangada.conf"
    conferir "migração com jangada.conf ilegível avisa (0), não cria agenda.json e mantém cache" \
        test "$rc" -eq 0 -a -s "$tmp/m_ileg.err" -a ! -e "$cileg/.config/jangada/agenda.json" -a -f "$cileg/.local/state/jangada/calendario-cache.json"
fi

# 4b5. Duas linhas ativas onde a última não oculta: avisa (0), não mexe, não cria agenda.json e mantém cache.
c2ult="$tmp/mig_duas_ultima_nao_oculta"
mkdir -p "$c2ult/.config/jangada" "$c2ult/.local/state/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:~/.config/jangada/eventos.json\nJANGADA_ISOLAR_OCULTAR_EXTRA=~/outro\n' \
    >"$c2ult/.config/jangada/jangada.conf"
cp "$c2ult/.config/jangada/jangada.conf" "$tmp/orig_duas_ult"
printf '{"2027-02-08": ["Cache duas"]}\n' >"$c2ult/.local/state/jangada/calendario-cache.json"
touch -d '2027-01-01 13:30:00 -0300' "$c2ult/.local/state/jangada/calendario-cache.json"
rodar_mig "$c2ult" 0 >"$tmp/m_duas_ult.out" 2>"$tmp/m_duas_ult.err"; rc=$?
conferir "migração com duas linhas ativas (última sem ocultar) avisa (0), não altera conf, não cria agenda.json e mantém cache" \
    bash -c 'test "$1" -eq 0 && test -s "$2" && cmp -s "$3" "$4" && test ! -e "$5" && test -f "$6"' _ \
    "$rc" "$tmp/m_duas_ult.err" "$tmp/orig_duas_ult" "$c2ult/.config/jangada/jangada.conf" "$c2ult/.config/jangada/agenda.json" "$c2ult/.local/state/jangada/calendario-cache.json"

# 4c. Duas linhas ativas ou valor entre aspas: avisa (código 0), não mexe e não roda (b).
for caso in duas_linhas aspas; do
    cx="$tmp/mig_$caso"
    mkdir -p "$cx/.config/jangada" "$cx/.local/state/jangada"
    if [ "$caso" = duas_linhas ]; then
        printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/a\nJANGADA_ISOLAR_OCULTAR_EXTRA=~/b\n' \
            >"$cx/.config/jangada/jangada.conf"
    else
        printf 'JANGADA_ISOLAR_OCULTAR_EXTRA="~/a:~/b"\n' >"$cx/.config/jangada/jangada.conf"
    fi
    cp "$cx/.config/jangada/jangada.conf" "$tmp/orig_$caso"
    printf '{"2027-02-02": ["Fica"]}\n' >"$cx/.local/state/jangada/calendario-cache.json"
    rodar_mig "$cx" 0 >"$tmp/m_$caso.out" 2>"$tmp/m_$caso.err"; rc=$?
    conferir "migração ($caso) avisa com código 0" test "$rc" -eq 0 -a -s "$tmp/m_$caso.err"
    conferir "migração ($caso) não altera jangada.conf" \
        cmp -s "$tmp/orig_$caso" "$cx/.config/jangada/jangada.conf"
    conferir "migração ($caso) não roda passo (b)" \
        test ! -e "$cx/.config/jangada/agenda.json" -a -f "$cx/.local/state/jangada/calendario-cache.json"
done

# 4d. Sem jangada.conf: cria do padrão e migra cache.
c3="$tmp/mig_sem_conf"
mkdir -p "$c3/.local/state/jangada"
printf '{"2027-03-01": ["Criado do padrao"]}\n' >"$c3/.local/state/jangada/calendario-cache.json"
rodar_mig "$c3" 0 >"$tmp/m3.out" 2>"$tmp/m3.err"; rc=$?
conferir "migração sem jangada.conf cria do padrão e migra cache" \
    test "$rc" -eq 0 -a -f "$c3/.config/jangada/jangada.conf" -a -f "$c3/.config/jangada/agenda.json" -a ! -e "$c3/.local/state/jangada/calendario-cache.json"

# 4d2. Com XDG_CONFIG_HOME próprio (sem e com jangada.conf): linha aponta para $JANGADA_CONFIG em uso.
c3x="$tmp/mig_xdg_proprio"
xdg_alt="$c3x/cfg_proprio"
mkdir -p "$c3x/.local/state/jangada"
printf '{"2027-03-02": ["XDG proprio"]}\n' >"$c3x/.local/state/jangada/calendario-cache.json"
env HOME="$c3x" XDG_CONFIG_HOME="$xdg_alt" XDG_STATE_HOME="$c3x/.local/state" \
    JANGADA_PATH="$repo" JANGADA_SIMULAR=0 TZ="America/Sao_Paulo" \
    bash "$mig" >"$tmp/m3x.out" 2>"$tmp/m3x.err"; rc=$?
conferir "migração sem jangada.conf e com XDG_CONFIG_HOME próprio grava caminho real em JANGADA_ISOLAR_OCULTAR_EXTRA" \
    bash -c 'test "$1" -eq 0 && grep -qxF "JANGADA_ISOLAR_OCULTAR_EXTRA=$2/jangada/agenda.json:$2/jangada/eventos.json" "$2/jangada/jangada.conf" && test -f "$2/jangada/agenda.json"' _ \
    "$rc" "$xdg_alt"

xdg_alt2="$c3x/cfg_proprio2"
mkdir -p "$xdg_alt2/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/segredos\n' >"$xdg_alt2/jangada/jangada.conf"
env HOME="$c3x" XDG_CONFIG_HOME="$xdg_alt2" XDG_STATE_HOME="$c3x/.local/state" \
    JANGADA_PATH="$repo" JANGADA_SIMULAR=0 TZ="America/Sao_Paulo" \
    bash "$mig" >"$tmp/m3x2.out" 2>"$tmp/m3x2.err"; rc=$?
conferir "migração com jangada.conf existente e XDG_CONFIG_HOME próprio acrescenta caminho real" \
    bash -c 'test "$1" -eq 0 && grep -qxF "JANGADA_ISOLAR_OCULTAR_EXTRA=~/segredos:$2/jangada/agenda.json:$2/jangada/eventos.json" "$2/jangada/jangada.conf"' _ \
    "$rc" "$xdg_alt2"

# 4e2. Cache compacto (<10 MiB) que passa de 10 MiB ao indentar: avisa com 0, não grava agenda.json e mantém cache.
c4g="$tmp/mig_cache_grande"
mkdir -p "$c4g/.config/jangada" "$c4g/.local/state/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:~/.config/jangada/eventos.json\n' \
    >"$c4g/.config/jangada/jangada.conf"
python3 - "$c4g/.local/state/jangada/calendario-cache.json" <<'PY'
import json, sys
# ~7 MiB compacto (~11,5 MiB indentado com indent=2)
dados = {"2027-01-01": [f"{i:06d}" for i in range(750000)]}
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(dados, f, separators=(",", ":"))
PY
rodar_mig "$c4g" 0 >"$tmp/m4g.out" 2>"$tmp/m4g.err"; rc=$?
conferir "migração recusa cache que excede 10 MiB após indentação sem criar agenda.json" \
    test "$rc" -eq 0 -a -s "$tmp/m4g.err" -a ! -e "$c4g/.config/jangada/agenda.json" -a -f "$c4g/.local/state/jangada/calendario-cache.json"

# 4e. Cache inválido: avisa com código 0, não cria agenda.json e mantém cache.
c4="$tmp/mig_cache_inv"
mkdir -p "$c4/.config/jangada" "$c4/.local/state/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:~/.config/jangada/eventos.json\n' \
    >"$c4/.config/jangada/jangada.conf"
printf '{json-quebrado' >"$c4/.local/state/jangada/calendario-cache.json"
rodar_mig "$c4" 0 >"$tmp/m4.out" 2>"$tmp/m4.err"; rc=$?
conferir "migração com cache inválido avisa com 0, não cria agenda.json e mantém cache" \
    test "$rc" -eq 0 -a -s "$tmp/m4.err" -a ! -e "$c4/.config/jangada/agenda.json" -a -f "$c4/.local/state/jangada/calendario-cache.json"

# 4f. Havendo agenda.json, não mexe em nenhum.
c5="$tmp/mig_com_agenda"
mkdir -p "$c5/.config/jangada" "$c5/.local/state/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:~/.config/jangada/eventos.json\n' \
    >"$c5/.config/jangada/jangada.conf"
printf '{"versao":1,"atualizado_em":null,"sha256":null,"eventos":{"2027-01-01":["Nova"]}}\n' \
    >"$c5/.config/jangada/agenda.json"
printf '{"2027-01-02":["Antiga"]}\n' >"$c5/.local/state/jangada/calendario-cache.json"
rodar_mig "$c5" 0 >"$tmp/m5.out" 2>"$tmp/m5.err"; rc=$?
conferir "migração com agenda.json existente mantém ambos intactos" \
    bash -c 'test "$1" -eq 0 && grep -q Nova "$2" && grep -q Antiga "$3"' _ \
    "$rc" "$c5/.config/jangada/agenda.json" "$c5/.local/state/jangada/calendario-cache.json"

# 4g. Links simbólicos em jangada.conf, cache ou agenda.json: avisa com 0 e não mexe.
c6="$tmp/mig_link_conf"
mkdir -p "$c6/.config/jangada" "$c6/.local/state/jangada"
printf 'JANGADA_INTERFACE=componentes\n' >"$tmp/alvo_conf"
ln -s "$tmp/alvo_conf" "$c6/.config/jangada/jangada.conf"
printf '{"2027-04-01":["X"]}\n' >"$c6/.local/state/jangada/calendario-cache.json"
rodar_mig "$c6" 0 >"$tmp/m6.out" 2>"$tmp/m6.err"; rc=$?
conferir "migração com link em jangada.conf avisa (0), não altera alvo e não roda (b)" \
    bash -c 'test "$1" -eq 0 && test -s "$2" && ! grep -q OCULTAR "$3" && test ! -e "$4" && test -f "$5"' _ \
    "$rc" "$tmp/m6.err" "$tmp/alvo_conf" "$c6/.config/jangada/agenda.json" "$c6/.local/state/jangada/calendario-cache.json"

c7="$tmp/mig_link_cache"
mkdir -p "$c7/.config/jangada" "$c7/.local/state/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:~/.config/jangada/eventos.json\n' \
    >"$c7/.config/jangada/jangada.conf"
printf '{"2027-04-02":["Alvo"]}\n' >"$tmp/alvo_cache"
ln -s "$tmp/alvo_cache" "$c7/.local/state/jangada/calendario-cache.json"
rodar_mig "$c7" 0 >"$tmp/m7.out" 2>"$tmp/m7.err"; rc=$?
conferir "migração com link no cache avisa (0), não cria agenda.json e mantém alvo" \
    test "$rc" -eq 0 -a -s "$tmp/m7.err" -a ! -e "$c7/.config/jangada/agenda.json" -a -f "$tmp/alvo_cache"

c8="$tmp/mig_link_agenda"
mkdir -p "$c8/.config/jangada" "$c8/.local/state/jangada"
printf 'JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/agenda.json:~/.config/jangada/eventos.json\n' \
    >"$c8/.config/jangada/jangada.conf"
ln -s "$tmp/alvo_agenda_mig" "$c8/.config/jangada/agenda.json"
printf '{"2027-04-03":["Cache"]}\n' >"$c8/.local/state/jangada/calendario-cache.json"
rodar_mig "$c8" 0 >"$tmp/m8.out" 2>"$tmp/m8.err"; rc=$?
conferir "migração com link em agenda.json avisa (0), não cria alvo e mantém cache" \
    test "$rc" -eq 0 -a -s "$tmp/m8.err" -a ! -e "$tmp/alvo_agenda_mig" -a -f "$c8/.local/state/jangada/calendario-cache.json"

# 5. Janela Qt em offscreen: tamanho, rótulo de data em hora local e botão Atualizar agenda.
conferir "janela Qt offscreen: tamanho, rótulo em hora local e botão Atualizar agenda" \
    python3 - "$tmp" <<'PY'
import datetime
import importlib.util
import os
import sys
import time

tmp = sys.argv[1]
casa = os.path.join(tmp, "casa_qt")
cfg = os.path.join(casa, ".config")
est = os.path.join(casa, ".local", "state")
dl = os.path.join(casa, "Downloads")
os.makedirs(dl, exist_ok=True)
os.makedirs(cfg, exist_ok=True)
os.makedirs(est, exist_ok=True)

os.environ["HOME"] = casa
os.environ["XDG_CONFIG_HOME"] = cfg
os.environ["XDG_STATE_HOME"] = est
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["TZ"] = "America/Sao_Paulo"
if hasattr(time, "tzset"):
    time.tzset()

spec = importlib.util.spec_from_file_location("cal", f"{tmp}/calendario_mod.py")
cal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cal)

if not cal.TEM_QT:
    print("PyQt6 ausente; pulando verificação da janela")
    sys.exit(0)

from PyQt6.QtCore import QTimer

hoje = datetime.date(2027, 1, 1)
app = cal.QApplication.instance() or cal.QApplication([])

# Sem agenda.json: rótulo oculto e janela dentro do tamanho da base (820x520).
w0 = cal.CalendarioJangada(hoje=hoje, fuso="America/Sao_Paulo")
assert w0.btn_atualizar_agenda.text() == "Atualizar agenda"
assert w0.lbl_agenda_atualizada.text() == ""
assert w0.lbl_agenda_atualizada.isHidden()
assert w0.size().width() == 820 and w0.size().height() == 520
hint0 = w0.minimumSizeHint()
assert hint0.width() <= 820 and hint0.height() <= 520, (hint0.width(), hint0.height())
w0.close()

# Com agenda.json em UTC: rótulo aparece em hora local (UTC-3) sem aumentar a janela.
cal.salvar_agenda(
    {"2027-01-02": ["09:00 Reunião"]},
    atualizado_em="2027-01-01T23:45:00+00:00",
    sha256="deadbeef",
)
w1 = cal.CalendarioJangada(hoje=hoje, fuso="America/Sao_Paulo")
assert w1.lbl_agenda_atualizada.text() == "Agenda atualizada em 01/01/2027 20:45", w1.lbl_agenda_atualizada.text()
assert not w1.lbl_agenda_atualizada.isHidden()
hint1 = w1.minimumSizeHint()
assert hint1.width() <= 820 and hint1.height() <= 520, (hint1.width(), hint1.height())
caixa = cal._criar_caixa_texto_puro(w1, "info", "Calendário", "<b>literal</b>")
assert caixa.textFormat() == cal.Qt.TextFormat.PlainText
assert caixa.text() == "<b>literal</b>"

# Botão "Atualizar agenda" executa atualizar_agenda na thread e mostra a mesma mensagem.
# Datas fixas e estritamente crescentes para não depender do relógio da máquina.
tz_sp = datetime.timezone(datetime.timedelta(hours=-3))
ts_nova = datetime.datetime(2027, 1, 2, 10, 0, tzinfo=tz_sp).timestamp()
ts_ext = datetime.datetime(2027, 1, 2, 11, 0, tzinfo=tz_sp).timestamp()
ts_lenta = datetime.datetime(2027, 1, 2, 12, 0, tzinfo=tz_sp).timestamp()
ts_trunc = datetime.datetime(2027, 1, 2, 16, 20, tzinfo=tz_sp).timestamp()

ics_dl = os.path.join(dl, "nova.ics")
with open(ics_dl, "w", encoding="utf-8") as f:
    f.write(
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n"
        "DTSTART;VALUE=DATE:20270103\r\nSUMMARY:Da janela\r\n"
        "END:VEVENT\r\nEND:VCALENDAR\r\n"
    )
os.utime(ics_dl, (ts_nova, ts_nova))

# Garante que xdg-user-dir aponta para o Downloads temporário via override da função de pasta.
orig_dl = cal.obter_pasta_downloads
cal.obter_pasta_downloads = lambda: dl
orig_msg = cal._mostrar_mensagem_qt
mensagens = []
def capturar_msg(_parent, tipo, _tit, texto):
    mensagens.append((tipo, texto))

cal._mostrar_mensagem_qt = capturar_msg
try:
    w1.iniciar_atualizacao_agenda()
    w1._thread_atualizar.finished.connect(app.quit)
    QTimer.singleShot(5000, app.quit)
    app.exec()
    app.processEvents()
    assert len(mensagens) == 1 and mensagens[0][0] == "info", mensagens
    assert "nova.ics" in mensagens[0][1], mensagens[0][1]
    assert "1 evento(s) lido(s)" in mensagens[0][1], mensagens[0][1]
    assert w1.eventos_externos.get("2027-01-03") == ["Da janela"], w1.eventos_externos
    assert w1.lbl_agenda_atualizada.text().startswith("Agenda atualizada em ")

    # Mesmo arquivo atualizado por fora (ex.: no terminal): janela aplica eventos e data novos.
    mensagens.clear()
    ics_externo = os.path.join(dl, "externo.ics")
    with open(ics_externo, "w", encoding="utf-8") as f:
        f.write(
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n"
            "DTSTART;VALUE=DATE:20270105\r\nSUMMARY:Atualizado no terminal\r\n"
            "END:VEVENT\r\nEND:VCALENDAR\r\n"
        )
    os.utime(ics_externo, (ts_ext, ts_ext))
    cal.atualizar_agenda(caminho=ics_externo, hoje=datetime.date(2027, 1, 2), fuso="America/Sao_Paulo")
    # w1 ainda mostra os dados antigos em memória antes de clicar no botão.
    assert "2027-01-05" not in w1.eventos_externos
    w1.iniciar_atualizacao_agenda()
    w1._thread_atualizar.finished.connect(app.quit)
    QTimer.singleShot(5000, app.quit)
    app.exec()
    app.processEvents()
    assert len(mensagens) == 1 and mensagens[0][0] == "info", mensagens
    assert "mesmo arquivo" in mensagens[0][1], mensagens[0][1]
    assert w1.eventos_externos.get("2027-01-05") == ["Atualizado no terminal"], w1.eventos_externos
    assert w1.lbl_agenda_atualizada.text().startswith("Agenda atualizada em 02/01/2027 "), w1.lbl_agenda_atualizada.text()

    # Prazo também funciona dentro da thread Qt (sem signal.alarm) com regra lenta real
    # e mantém a agenda anterior.
    mensagens.clear()
    ics_dl2 = os.path.join(dl, "lenta_qt.ics")
    with open(ics_dl2, "w", encoding="utf-8") as f:
        f.write("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")
        for i in range(6):
            f.write(
                f"BEGIN:VEVENT\r\nUID:qt-lento-{i}\r\n"
                "DTSTART:20270101T090000Z\r\n"
                "RRULE:FREQ=DAILY;COUNT=5;BYYEARDAY=366;BYMONTH=1\r\n"
                f"SUMMARY:Lento Qt {i}\r\nEND:VEVENT\r\n"
            )
        f.write("END:VCALENDAR\r\n")
    os.utime(ics_dl2, (ts_lenta, ts_lenta))
    snap_qt = open(cal.AGENDA_FILE, "rb").read()
    t0 = time.monotonic()
    w1.iniciar_atualizacao_agenda(timeout=0.5)
    w1._thread_atualizar.finished.connect(app.quit)
    QTimer.singleShot(5000, app.quit)
    app.exec()
    app.processEvents()
    assert time.monotonic() - t0 < 3.0
    assert len(mensagens) == 1 and mensagens[0][0] == "aviso", mensagens
    assert "lenta_qt.ics" in mensagens[0][1] and "prazo" in mensagens[0][1] and "mantida" in mensagens[0][1], mensagens[0][1]
    assert open(cal.AGENDA_FILE, "rb").read() == snap_qt
    assert w1.btn_atualizar_agenda.isEnabled()

    # Falha na janela sem argumento (arquivo mais novo truncado) mostra nome e data do arquivo.
    mensagens.clear()
    ics_trunc_qt = os.path.join(dl, "convite_truncado.ics")
    with open(ics_trunc_qt, "w", encoding="utf-8") as f:
        f.write("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART:20270106\r\nSUMMARY:X\r\nEND:VEVENT\r\n")
    os.utime(ics_trunc_qt, (ts_trunc, ts_trunc))
    w1.iniciar_atualizacao_agenda()
    w1._thread_atualizar.finished.connect(app.quit)
    QTimer.singleShot(5000, app.quit)
    app.exec()
    app.processEvents()
    assert len(mensagens) == 1 and mensagens[0][0] == "aviso", mensagens
    assert "convite_truncado.ics" in mensagens[0][1] and "02/01/2027 16:20" in mensagens[0][1] and "mantida" in mensagens[0][1], mensagens[0][1]
finally:
    cal.obter_pasta_downloads = orig_dl
    cal._mostrar_mensagem_qt = orig_msg
    w1.close()
PY

if [ "$falhas" -eq 0 ]; then echo "agenda: tudo certo"; else echo "agenda: $falhas falha(s)"; exit 1; fi
