#!/usr/bin/env bash
# Testa a gravação dos eventos do jangada-calendario sem abrir a janela:
# JSON corrompido guardado à parte, gravações concorrentes sem perda e
# arquivo nunca truncado. Usa o subcomando add e as funções do script,
# importadas de uma cópia do trecho em Python.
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
# Depois, remover pela janela um evento cuja posição mudou remove o certo.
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

# 5. Sem calendario.url, add/listar/importar/módulo preservam saída e não criam cache.
estado_dir="$XDG_STATE_HOME/jangada"
cache_arq="$estado_dir/calendario-cache.json"
url_arq="$pasta/calendario.url"
rm -rf "$pasta" "$estado_dir"
mkdir -p "$pasta"

saida_vazio="$(cal listar)"
conferir "sem calendario.url, listar vazio preserva saída da base" \
    test "$saida_vazio" = "Nenhum evento registrado no calendário."
conferir "sem calendario.url, listar não cria calendario-cache.json" \
    test ! -e "$cache_arq"

cal add 2026-09-10 "Reunião local" >"$tmp/add.out"
conferir "sem calendario.url, add preserva saída da base" \
    grep -qxF "✔ Compromisso adicionado em 10/09/2026: Reunião local" "$tmp/add.out"
cal listar >"$tmp/listar.out"
conferir "sem calendario.url, listar mostra evento local sem sufixo externo" \
    grep -qxF "    • Reunião local" "$tmp/listar.out"
conferir "sem calendario.url, listar não mostra marcador externo" \
    bash -c '! grep -q "somente leitura" "$1"' _ "$tmp/listar.out"
conferir "sem calendario.url, add/listar não criam cache" \
    test ! -e "$cache_arq"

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
conferir "importar da base não cria cache" test ! -e "$cache_arq"

cal --ajuda >"$tmp/ajuda.out"
conferir "ajuda documenta subcomando sincronizar" grep -q "sincronizar" "$tmp/ajuda.out"
conferir "ajuda não contém travessões" bash -c '! grep -q "[—–]" "$1"' _ "$tmp/ajuda.out"

for sinonimo in sincronizar sync --sincronizar; do
    cal "$sinonimo" >"$tmp/sync.out" 2>"$tmp/sync.err"; rc=$?
    conferir "$sinonimo sem calendario.url falha com aviso" test "$rc" -ne 0
    conferir "$sinonimo sem calendario.url não cria cache" test ! -e "$cache_arq"
done

# 6. Abertura segura de calendario.url (symlink, FIFO, tamanho, permissão, comentários).
rm -f "$url_arq"
printf 'https://agenda.exemplo.invalid/segredo-nao-ler.ics\n' >"$tmp/url_real"
ln -s "$tmp/url_real" "$url_arq"
cal sincronizar >"$tmp/sym.out" 2>"$tmp/sym.err"; rc=$?
conferir "calendario.url symlink é recusado" test "$rc" -ne 0
conferir "calendario.url symlink não vaza URL" \
    bash -c '! grep -q "segredo-nao-ler" "$1" "$2"' _ "$tmp/sym.out" "$tmp/sym.err"
rm -f "$url_arq"

mkfifo "$url_arq"
timeout 5 "$repo/bin/jangada-calendario" sincronizar >"$tmp/fifo.out" 2>"$tmp/fifo.err"; rc=$?
conferir "calendario.url FIFO é recusado sem travar" test "$rc" -ne 0 -a "$rc" -ne 124
rm -f "$url_arq"

# eventos.json symlink também é recusado via O_NOFOLLOW.
rm -f "$arq"
printf '{"2026-09-11": ["alvo"]}\n' >"$tmp/ev_alvo.json"
ln -s "$tmp/ev_alvo.json" "$arq"
cal listar >/dev/null 2>"$tmp/ev_sym.err"; rc=$?
conferir "eventos.json symlink é recusado" test "$rc" -ne 0
rm -f "$arq"

# 7. Validação SSRF, esquemas, userinfo, IPs bloqueados, redirecionamentos,
# transporte simulado offline, parser RFC 5545, sanitização, sigilo e cache 0600.
rm -rf "$pasta" "$estado_dir"
mkdir -p "$pasta"
conferir "SSRF, redirecionamentos, RFC 5545, sanitização, sigilo e cache 0600" \
    python3 - "$tmp" "$repo" <<'PY'
import contextlib
import email.message
import importlib.util
import io
import json
import os
import socket
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

os.environ["TZ"] = "America/Sao_Paulo"
if hasattr(time, "tzset"):
    time.tzset()

tmp, repo = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("cal", f"{tmp}/calendario_mod.py")
cal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cal)

SEGREDO = "TOKEN_PRIVADO_ICS_987654321"
URL_SECRETA = f"https://agenda.exemplo.test/calendar/ical/privado-{SEGREDO}/basic.ics?chave={SEGREDO}"

def resolver_publico(host, port, type=0):
    mapa = {
        "agenda.exemplo.test": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))],
        "redir1.exemplo.test": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.35", port))],
        "redir2.exemplo.test": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.36", port))],
        "redir3.exemplo.test": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.37", port))],
        "redir4.exemplo.test": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.38", port))],
        "loop4.exemplo.test": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))],
        "loop6.exemplo.test": [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", port, 0, 0))],
        "mapped.exemplo.test": [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::ffff:127.0.0.1", port, 0, 0))],
        "nat64meta.exemplo.test": [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("64:ff9b::169.254.169.254", port, 0, 0))],
        "nat64priv.exemplo.test": [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("64:ff9b::10.0.0.1", port, 0, 0))],
        "nat64local.exemplo.test": [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("64:ff9b:1::10.0.0.1", port, 0, 0))],
        "v6global.exemplo.test": [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2607:f8b0:4005:80b::200e", port, 0, 0))],
        "meta.exemplo.test": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port))],
        "priv.exemplo.test": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", port))],
        "misto.exemplo.test": [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", port)),
        ],
    }
    if host not in mapa:
        raise socket.gaierror(f"host desconhecido: {host}")
    return mapa[host]

# 7a. Validação de URL: esquemas inválidos, credenciais, controles, não-ASCII,
# IPv6 malformado e IPs bloqueados (incluindo NAT64 e IPv6 fora de 2000::/3).
urls_recusadas = [
    f"http://agenda.exemplo.test/{SEGREDO}.ics",
    f"file:///etc/passwd?{SEGREDO}",
    f"ftp://agenda.exemplo.test/{SEGREDO}.ics",
    f"https://usuario:senha@agenda.exemplo.test/{SEGREDO}.ics",
    f"https://@agenda.exemplo.test/{SEGREDO}.ics",
    f"https://agenda.exemplo.test/com espaco/{SEGREDO}.ics",
    f"https://agenda.exemplo.test/ctrl\x07/{SEGREDO}.ics",
    f"https://agenda.exemplo.test/reunião/{SEGREDO}.ics",
    f"https://exèmplo.test/{SEGREDO}.ics",
    f"https://[invalido/{SEGREDO}.ics",
    "https://[invalido",
    f"https://127.0.0.1/{SEGREDO}.ics",
    f"https://[::1]/{SEGREDO}.ics",
    f"https://[::ffff:127.0.0.1]/{SEGREDO}.ics",
    f"https://[64:ff9b::169.254.169.254]/{SEGREDO}.ics",
    f"https://[64:ff9b::10.0.0.1]/{SEGREDO}.ics",
    f"https://[64:ff9b:1::10.0.0.1]/{SEGREDO}.ics",
    f"https://[100::1]/{SEGREDO}.ics",
    f"https://169.254.169.254/latest/meta-data/{SEGREDO}",
    f"https://10.0.0.1/{SEGREDO}.ics",
    f"https://loop4.exemplo.test/{SEGREDO}.ics",
    f"https://loop6.exemplo.test/{SEGREDO}.ics",
    f"https://mapped.exemplo.test/{SEGREDO}.ics",
    f"https://nat64meta.exemplo.test/{SEGREDO}.ics",
    f"https://nat64priv.exemplo.test/{SEGREDO}.ics",
    f"https://nat64local.exemplo.test/{SEGREDO}.ics",
    f"https://meta.exemplo.test/{SEGREDO}.ics",
    f"https://priv.exemplo.test/{SEGREDO}.ics",
    f"https://misto.exemplo.test/{SEGREDO}.ics",
    "https://" + ("a" * 64) + ".test/x.ics",
]
for ruim in urls_recusadas:
    try:
        cal.validar_url_ics(ruim, resolver=resolver_publico)
    except cal.ErroSincronizacao as e:
        msg = str(e)
        assert SEGREDO not in msg, f"segredo vazou no erro: {msg}"
        assert "userinfo" not in msg.lower(), f"estrangeirismo na mensagem: {msg}"
    else:
        raise AssertionError(f"URL deveria ter sido recusada: {ruim}")

# Label DNS com >63 caracteres gera UnicodeError no getaddrinfo/idna e deve virar ErroSincronizacao.
url_label_longo = "https://" + ("a" * 64) + f".test/{SEGREDO}.ics"
try:
    cal.validar_url_ics(url_label_longo)
except cal.ErroSincronizacao as e:
    assert SEGREDO not in str(e), str(e)
else:
    raise AssertionError("label DNS de 64 caracteres deveria ter falhado com ErroSincronizacao")

def resolver_unicode_error(host, port, type=0):
    raise UnicodeError("encoding with 'idna' codec failed (UnicodeError: label too long)")

try:
    cal.validar_url_ics(url_label_longo, resolver=resolver_unicode_error)
except cal.ErroSincronizacao as e:
    assert SEGREDO not in str(e), str(e)
else:
    raise AssertionError("UnicodeError no resolver deveria virar ErroSincronizacao")

# IPv6 unicast global (2000::/3) continua permitido.
_, ips_v6 = cal.validar_url_ics("https://v6global.exemplo.test/feed.ics", resolver=resolver_publico)
assert ips_v6 == ["2607:f8b0:4005:80b::200e"], ips_v6

# 7b. Transporte simulado para testar redirecionamentos e erros sanitizados.
class RespostaSimulada:
    def __init__(self, url, status=200, headers=None, corpo=b""):
        self.url = url
        self.code = status
        self.status = status
        self.msg = "OK" if status == 200 else "Redirect"
        msg_hdr = email.message.Message()
        for k, v in (headers or {}).items():
            msg_hdr[k] = v
        self.headers = msg_hdr
        self._buf = io.BytesIO(corpo)

    def info(self):
        return self.headers

    def geturl(self):
        return self.url

    def getcode(self):
        return self.code

    def read(self, n=-1):
        return self._buf.read(n)

    def close(self):
        self._buf.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

class HandlerSimulado(urllib.request.HTTPSHandler):
    def __init__(self, respostas):
        super().__init__()
        self._respostas = respostas
        self.chamadas = []

    def https_open(self, req):
        assert getattr(req, "_tunnel_host", None) is None, f"proxy/túnel indevido: {req._tunnel_host}"
        esperado_host = urllib.parse.urlsplit(req.full_url).netloc
        assert req.host == esperado_host, (req.host, esperado_host)
        self.chamadas.append(req.full_url)
        acao = self._respostas[req.full_url]
        if callable(acao):
            return acao(req)
        status, headers, corpo = acao
        return RespostaSimulada(req.full_url, status=status, headers=headers, corpo=corpo)

# Redirecionamentos proibidos devem ser bloqueados antes de abrir o destino.
alvos_redir_ruins = [
    "http://agenda.exemplo.test/inseguro.ics",
    "file:///etc/passwd",
    "https://127.0.0.1/interno.ics",
    "https://[::1]/interno.ics",
    "https://[::ffff:127.0.0.1]/interno.ics",
    "https://[64:ff9b::169.254.169.254]/meta",
    "https://[64:ff9b::10.0.0.1]/interno.ics",
    "https://[invalido",
    "https://agenda.exemplo.test/reunião.ics",
    "https://169.254.169.254/latest/meta-data/",
    "https://10.0.0.1/interno.ics",
    "https://user:pass@redir1.exemplo.test/cred.ics",
    "https://priv.exemplo.test/dns-interno.ics",
    "https://mapped.exemplo.test/dns-mapped.ics",
    "https://nat64meta.exemplo.test/dns-nat64.ics",
]
for destino in alvos_redir_ruins:
    h = HandlerSimulado({
        URL_SECRETA: (302, {"Location": destino}, b""),
        destino: (200, {}, b"NAO DEVERIA ABRIR"),
    })
    try:
        cal.baixar_ics(URL_SECRETA, resolver=resolver_publico, https_handler=h)
    except cal.ErroSincronizacao as e:
        assert SEGREDO not in str(e), f"segredo vazou: {e}"
        assert h.chamadas == [URL_SECRETA], f"abriu destino bloqueado: {h.chamadas}"
    else:
        raise AssertionError(f"redirecionamento deveria ter falhado: {destino}")

# Mais de 3 redirecionamentos devem ser recusados.
h_loop = HandlerSimulado({
    URL_SECRETA: (302, {"Location": "https://redir1.exemplo.test/1.ics"}, b""),
    "https://redir1.exemplo.test/1.ics": (302, {"Location": "https://redir2.exemplo.test/2.ics"}, b""),
    "https://redir2.exemplo.test/2.ics": (302, {"Location": "https://redir3.exemplo.test/3.ics"}, b""),
    "https://redir3.exemplo.test/3.ics": (302, {"Location": "https://redir4.exemplo.test/4.ics"}, b""),
    "https://redir4.exemplo.test/4.ics": (200, {}, b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n"),
})
try:
    cal.baixar_ics(URL_SECRETA, resolver=resolver_publico, https_handler=h_loop)
except cal.ErroSincronizacao as e:
    assert SEGREDO not in str(e)
    assert "https://redir4.exemplo.test/4.ics" not in h_loop.chamadas
else:
    raise AssertionError("4º redirecionamento deveria ter sido recusado")

# Erros HTTP e URLError contendo a URL secreta nunca vazam o segredo.
for erro in [
    urllib.error.HTTPError(URL_SECRETA, 403, f"Forbidden {URL_SECRETA}", {}, None),
    urllib.error.URLError(f"falha conectando em {URL_SECRETA}"),
]:
    def lancar(_req, err=erro):
        raise err
    h_err = HandlerSimulado({URL_SECRETA: lancar})
    try:
        cal.baixar_ics(URL_SECRETA, resolver=resolver_publico, https_handler=h_err)
    except cal.ErroSincronizacao as e:
        msg = str(e)
        assert SEGREDO not in msg and "agenda.exemplo.test" not in msg, f"vazou URL: {msg}"
    else:
        raise AssertionError("erro simulado deveria ter falhado")

# Teto de bytes (5 MiB + 1) é recusado.
h_grande = HandlerSimulado({URL_SECRETA: (200, {}, b"A" * 1025)})
try:
    cal.baixar_ics(URL_SECRETA, max_bytes=1024, resolver=resolver_publico, https_handler=h_grande)
except cal.ErroSincronizacao:
    pass
else:
    raise AssertionError("resposta acima do limite deveria falhar")

# 7c. calendario.url com permissão 0644 é RECUSADO pedindo chmod 600.
os.environ.pop("JANGADA_ISOLAR_OCULTAR_EXTRA", None)
os.environ.pop("JANGADA_ISOLAR_OCULTAR", None)
with open(cal.URL_FILE, "w", encoding="utf-8") as f:
    f.write("\n# URL privada do Google Agenda\n\n  " + URL_SECRETA + "  \n")
os.chmod(cal.URL_FILE, 0o644)
try:
    cal.ler_url_ics()
except cal.ErroSincronizacao as e:
    assert "chmod 600" in str(e), str(e)
    assert SEGREDO not in str(e), str(e)
else:
    raise AssertionError("calendario.url 0644 deveria ter sido recusado")

# Em 0600, mas sem ocultar em JANGADA_ISOLAR_OCULTAR_EXTRA, lê a URL e emite aviso em stderr.
os.chmod(cal.URL_FILE, 0o600)
stderr_aviso = io.StringIO()
with contextlib.redirect_stderr(stderr_aviso):
    url_lida = cal.ler_url_ics()
assert url_lida == URL_SECRETA
assert "JANGADA_ISOLAR_OCULTAR_EXTRA=.config/jangada/calendario.url" in stderr_aviso.getvalue(), stderr_aviso.getvalue()
assert SEGREDO not in stderr_aviso.getvalue()

# Comportamento de _ocultar_url_configurado alinhado ao jangada-config e jangada-isolar.
casa_ocultar = os.path.join(tmp, "casa_ocultar")
cfg_ocultar = os.path.join(casa_ocultar, ".config", "jangada")
os.makedirs(cfg_ocultar, exist_ok=True)
url_ocultar = os.path.join(cfg_ocultar, "calendario.url")
conf_ocultar = os.path.join(cfg_ocultar, "jangada.conf")
with open(url_ocultar, "w", encoding="utf-8") as f:
    f.write(URL_SECRETA + "\n")
os.chmod(url_ocultar, 0o600)

orig_home = os.environ.get("HOME")
orig_cfg_dir = cal.CONFIG_DIR
orig_url_file = cal.URL_FILE
os.environ["HOME"] = casa_ocultar
cal.CONFIG_DIR = cfg_ocultar
cal.URL_FILE = url_ocultar
try:
    # Casos que DEVEM emitir aviso (falsos positivos rejeitados).
    casos_exigem_aviso = [
        'JANGADA_ISOLAR_OCULTAR_EXTRA=".config/jangada/calendario.url"\n',
        "JANGADA_ISOLAR_OCULTAR_EXTRA='.config/jangada/calendario.url'\n",
        "JANGADA_ISOLAR_OCULTAR_EXTRA=.config/jangada/calendario.url # agenda\n",
        "JANGADA_ISOLAR_OCULTAR_EXTRA=.config/foo .config/jangada/calendario.url\n",
        "JANGADA_ISOLAR_OCULTAR_EXTRA=.config/foo:~/.config/jangada/calendario.url\n",
        "JANGADA_ISOLAR_OCULTAR_EXTRA=.config/foo:$HOME/.config/jangada/calendario.url\n",
        "JANGADA_ISOLAR_OCULTAR_EXTRA =.config/jangada/calendario.url\n",
        " JANGADA_ISOLAR_OCULTAR_EXTRA=.config/jangada/calendario.url\n",
        "JANGADA_ISOLAR_OCULTAR_EXTRA=.config/jangada2\n",
    ]
    for conteudo_conf in casos_exigem_aviso:
        os.environ.pop("JANGADA_ISOLAR_OCULTAR_EXTRA", None)
        os.environ.pop("JANGADA_ISOLAR_OCULTAR", None)
        with open(conf_ocultar, "w", encoding="utf-8") as f:
            f.write(conteudo_conf)
        avisos_caso = []
        assert cal.ler_url_ics(ao_avisar=avisos_caso.append) == URL_SECRETA
        assert any("JANGADA_ISOLAR_OCULTAR_EXTRA" in a for a in avisos_caso), (conteudo_conf, avisos_caso)

    # jangada.conf tem precedência sobre os.environ (inclusive quando vazio ou diferente).
    os.environ["JANGADA_ISOLAR_OCULTAR_EXTRA"] = ".config/jangada/calendario.url"
    for conteudo_conf in (
        "JANGADA_ISOLAR_OCULTAR_EXTRA=.config/outro\n",
        "JANGADA_ISOLAR_OCULTAR_EXTRA=\n",
    ):
        with open(conf_ocultar, "w", encoding="utf-8") as f:
            f.write(conteudo_conf)
        avisos_prec = []
        assert cal.ler_url_ics(ao_avisar=avisos_prec.append) == URL_SECRETA
        assert any("JANGADA_ISOLAR_OCULTAR_EXTRA" in a for a in avisos_prec), (conteudo_conf, avisos_prec)

    # Inverso: env divergente, mas jangada.conf cobre a URL -> sem aviso.
    os.environ["JANGADA_ISOLAR_OCULTAR_EXTRA"] = ".config/outro"
    with open(conf_ocultar, "w", encoding="utf-8") as f:
        f.write("JANGADA_ISOLAR_OCULTAR_EXTRA=.config/jangada/calendario.url\n")
    avisos_conf_vence = []
    assert cal.ler_url_ics(ao_avisar=avisos_conf_vence.append) == URL_SECRETA
    assert not avisos_conf_vence, avisos_conf_vence
    os.environ.pop("JANGADA_ISOLAR_OCULTAR_EXTRA", None)

    # Casos válidos (item exato, pasta pai, ~ e $HOME no início, múltiplos separados por ":"): sem aviso.
    casos_validos = [
        "JANGADA_ISOLAR_OCULTAR_EXTRA=.config/jangada/calendario.url\n",
        "JANGADA_ISOLAR_OCULTAR_EXTRA=.config/jangada\n",
        "JANGADA_ISOLAR_OCULTAR=.config\n",
        "JANGADA_ISOLAR_OCULTAR_EXTRA=~/.config/jangada/calendario.url\n",
        "JANGADA_ISOLAR_OCULTAR_EXTRA=$HOME/.config/jangada\n",
        "JANGADA_ISOLAR_OCULTAR_EXTRA=.config/foo:.config/jangada/calendario.url\n",
        f"JANGADA_ISOLAR_OCULTAR_EXTRA={url_ocultar}\n",
        "# comentário no início\nJANGADA_ISOLAR_OCULTAR_EXTRA=.config/jangada/calendario.url   \n",
    ]
    for conteudo_conf in casos_validos:
        with open(conf_ocultar, "w", encoding="utf-8") as f:
            f.write(conteudo_conf)
        avisos_ok = []
        assert cal.ler_url_ics(ao_avisar=avisos_ok.append) == URL_SECRETA
        assert not avisos_ok, (conteudo_conf, avisos_ok)
finally:
    os.environ.pop("JANGADA_ISOLAR_OCULTAR_EXTRA", None)
    os.environ.pop("JANGADA_ISOLAR_OCULTAR", None)
    if orig_home is None:
        os.environ.pop("HOME", None)
    else:
        os.environ["HOME"] = orig_home
    cal.CONFIG_DIR = orig_cfg_dir
    cal.URL_FILE = orig_url_file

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

# Evento local existente não pode ser modificado pela sincronização.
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

# HTTPS_PROXY malicioso no ambiente deve ser ignorado (ProxyHandler({})).
os.environ["HTTPS_PROXY"] = "http://127.0.0.1:1"
h_ok = HandlerSimulado({
    URL_SECRETA: (302, {"Location": "https://redir1.exemplo.test/final.ics"}, b""),
    "https://redir1.exemplo.test/final.ics": (200, {}, ics_bytes),
})
avisos = []
stdout_cap = io.StringIO()
stderr_cap = io.StringIO()
with contextlib.redirect_stdout(stdout_cap), contextlib.redirect_stderr(stderr_cap):
    ext, total = cal.sincronizar_ics(
        resolver=resolver_publico,
        https_handler=h_ok,
        ao_avisar=avisos.append,
    )

assert total == 2, (total, ext)
assert any("JANGADA_ISOLAR_OCULTAR_EXTRA=.config/jangada/calendario.url" in a for a in avisos), avisos
assert SEGREDO not in " ".join(avisos)
assert SEGREDO not in stdout_cap.getvalue()
assert SEGREDO not in stderr_cap.getvalue()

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

# Permissões 0600 no cache e separação intacta de eventos.json.
st_cache = os.stat(cal.CACHE_FILE)
assert stat.S_IMODE(st_cache.st_mode) == 0o600, oct(stat.S_IMODE(st_cache.st_mode))
assert json.loads(open(cal.EVENTOS_FILE, encoding="utf-8").read()) == eventos_antes
assert json.loads(open(cal.CACHE_FILE, encoding="utf-8").read()) == ext

# HTML 200, VCALENDAR incompleto e corpo truncado (Content-Length) recusam sem apagar cache.
h_html = HandlerSimulado({
    URL_SECRETA: (200, {"Content-Type": "text/html"}, b"<html><body>Entrar</body></html>"),
})
try:
    cal.sincronizar_ics(resolver=resolver_publico, https_handler=h_html, ao_avisar=lambda _: None)
except cal.ErroSincronizacao:
    pass
else:
    raise AssertionError("HTML 200 deveria ter sido recusado")
assert json.loads(open(cal.CACHE_FILE, encoding="utf-8").read()) == ext

h_sem_fim = HandlerSimulado({
    URL_SECRETA: (200, {}, b"BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART:20260512\r\nSUMMARY:X\r\nEND:VEVENT\r\n"),
})
try:
    cal.sincronizar_ics(resolver=resolver_publico, https_handler=h_sem_fim, ao_avisar=lambda _: None)
except cal.ErroSincronizacao:
    pass
else:
    raise AssertionError("VCALENDAR sem END:VCALENDAR deveria ter sido recusado")
assert json.loads(open(cal.CACHE_FILE, encoding="utf-8").read()) == ext

corpo_truncado = b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n"
h_trunc = HandlerSimulado({
    URL_SECRETA: (200, {"Content-Length": str(len(corpo_truncado) + 50)}, corpo_truncado),
})
try:
    cal.sincronizar_ics(resolver=resolver_publico, https_handler=h_trunc, ao_avisar=lambda _: None)
except cal.ErroSincronizacao:
    pass
else:
    raise AssertionError("corpo truncado em relação ao Content-Length deveria falhar")
assert json.loads(open(cal.CACHE_FILE, encoding="utf-8").read()) == ext

# Transporte real sem https_handler: conecta no IP validado (não hostname nem proxy)
# e preserva server_hostname original no wrap_socket TLS.
os.environ["HTTPS_PROXY"] = "http://127.0.0.1:1"
os.environ["https_proxy"] = "http://127.0.0.1:1"
ics_transporte = (
    b"BEGIN:VCALENDAR\r\n"
    b"BEGIN:VEVENT\r\n"
    b"DTSTART:20260520\r\n"
    b"SUMMARY:Via transporte validado\r\n"
    b"END:VEVENT\r\n"
    b"END:VCALENDAR\r\n"
)
resp_http_bruta = (
    b"HTTP/1.1 200 OK\r\n"
    b"Content-Type: text/calendar; charset=utf-8\r\n"
    + f"Content-Length: {len(ics_transporte)}\r\n".encode("ascii")
    + b"Connection: close\r\n\r\n"
    + ics_transporte
)

class _SocketFalso:
    def __init__(self, dados):
        self._dados = dados
        self.enviados = bytearray()
        self.fechado = False
    def settimeout(self, _t):
        pass
    def sendall(self, data):
        self.enviados.extend(data)
    def makefile(self, mode="rb", *_args, **_kwargs):
        return io.BytesIO(self._dados)
    def close(self):
        self.fechado = True

conexoes_reais = []
snis_reais = []

def fake_create_connection(address, timeout=None, source_address=None):
    conexoes_reais.append(address)
    return _SocketFalso(resp_http_bruta)

class _ContextoSSLFalso:
    def wrap_socket(self, sock, server_hostname=None):
        snis_reais.append(server_hostname)
        return sock

orig_create_conn = cal.socket.create_connection
orig_ssl_ctx = cal.ssl.create_default_context
cal.socket.create_connection = fake_create_connection
cal.ssl.create_default_context = lambda: _ContextoSSLFalso()
try:
    bruto_real = cal.baixar_ics(URL_SECRETA, resolver=resolver_publico)
    assert bruto_real == ics_transporte, bruto_real
    ext_real, total_real = cal.sincronizar_ics(resolver=resolver_publico, ao_avisar=lambda _: None)
    assert total_real == 1 and ext_real.get("2026-05-20") == ["Via transporte validado"], (total_real, ext_real)
finally:
    cal.socket.create_connection = orig_create_conn
    cal.ssl.create_default_context = orig_ssl_ctx

assert conexoes_reais == [("93.184.216.34", 443), ("93.184.216.34", 443)], conexoes_reais
assert snis_reais == ["agenda.exemplo.test", "agenda.exemplo.test"], snis_reais
# Restaura o cache ext anterior para os testes seguintes.
cal.salvar_cache(ext)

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

# Falha atômica ao gravar cache preserva cache anterior sem deixar .tmp.
dump_orig = cal.json.dump
def dump_falho(obj, f, **kw):
    f.write('{"2026-05-10": ["quebr')
    f.flush()
    raise OSError(28, "No space left on device")
cal.json.dump = dump_falho
try:
    cal.salvar_cache({"2026-01-01": ["novo"]})
except cal.ErroEventos:
    pass
else:
    raise AssertionError("salvar_cache deveria ter levantado ErroEventos")
finally:
    cal.json.dump = dump_orig
assert json.loads(open(cal.CACHE_FILE, encoding="utf-8").read()) == ext
assert not [n for n in os.listdir(cal.ESTADO_DIR) if n.endswith(".tmp")]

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
assert SEGREDO not in res_listar.stdout and SEGREDO not in res_listar.stderr

# Trava do cache e cache como symlink são recusados.
os.unlink(cal.CACHE_FILE)
os.symlink(f"{tmp}/alvo_cache", cal.CACHE_FILE)
try:
    cal.carregar_cache()
except cal.ErroEventos:
    pass
else:
    raise AssertionError("calendario-cache.json symlink deveria ter sido recusado")
os.unlink(cal.CACHE_FILE)

if os.path.lexists(cal.CACHE_TRAVA_FILE):
    os.unlink(cal.CACHE_TRAVA_FILE)
os.symlink(f"{tmp}/alvo_trava_cache", cal.CACHE_TRAVA_FILE)
try:
    cal.salvar_cache({"2026-05-10": ["x"]})
except cal.ErroEventos:
    pass
else:
    raise AssertionError("trava do cache como symlink deveria ter sido recusada")
assert not os.path.exists(f"{tmp}/alvo_trava_cache")
os.unlink(cal.CACHE_TRAVA_FILE)

# calendario.url maior que 4 KiB ou com mais de uma URL é recusado.
with open(cal.URL_FILE, "w", encoding="utf-8") as f:
    f.write("https://agenda.exemplo.test/" + ("a" * 5000))
os.chmod(cal.URL_FILE, 0o600)
try:
    cal.ler_url_ics()
except cal.ErroSincronizacao:
    pass
else:
    raise AssertionError("calendario.url > 4 KiB deveria ter sido recusado")

with open(cal.URL_FILE, "w", encoding="utf-8") as f:
    f.write(f"{URL_SECRETA}\nhttps://agenda.exemplo.test/outra.ics\n")
os.chmod(cal.URL_FILE, 0o600)
try:
    cal.ler_url_ics()
except cal.ErroSincronizacao as e:
    assert SEGREDO not in str(e)
else:
    raise AssertionError("calendario.url com 2 URLs deveria ter sido recusado")

# Janela Qt (offscreen): PlainText em lbl_proximos e lbl_data_selecionada,
# botão Sincronizar sem disparos concorrentes e bloqueio de remoção em evento externo.
if cal.TEM_QT:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    cal.salvar_cache({
        "2026-05-10": ["<b>Externo HTML</b>"],
        (cal.datetime.date.today() + cal.datetime.timedelta(days=1)).strftime("%Y-%m-%d"): [
            "<a href='http://x'>Próximo HTML</a>"
        ],
    })
    app = cal.QApplication.instance() or cal.QApplication([])
    win = cal.CalendarioJangada()
    assert win.lbl_proximos.textFormat() == cal.Qt.TextFormat.PlainText
    assert win.lbl_data_selecionada.textFormat() == cal.Qt.TextFormat.PlainText
    assert "<a href='http://x'>Próximo HTML</a>" in win.lbl_proximos.text()
    assert win.btn_sincronizar.text() == "Sincronizar"
    win.selecionar_dia(cal.datetime.date(2026, 5, 10))
    # Item 0: local ("Compromisso local"), Item 1: externo ("<b>Externo HTML</b>").
    assert win.lista_eventos.count() == 2
    win.lista_eventos.setCurrentRow(1)
    assert not win.btn_remover_evento.isEnabled()
    win.remover_evento_selecionado()
    assert cal.carregar_eventos()["2026-05-10"] == ["Compromisso local"]
    # Simula sincronização em curso: segundo clique não dispara outra thread.
    win._sincronizando = True
    win.iniciar_sincronizacao()
    assert win._thread_sync is None
    win._sincronizando = False
    win.close()

    # Fechar a janela durante sincronização lenta em QThread adia o fechamento e encerra app.exec() sem SIGABRT.
    from PyQt6.QtCore import QTimer
    cal.AVISOS_PENDENTES.clear()
    for simular_erro in (False, True):
        iniciou = threading.Event()
        liberar = threading.Event()
        caixas_abertas = []
        estado = {"fechou_no_sync": False, "falha": False, "encerrado": False}

        def sync_lenta(ao_avisar=None, err=simular_erro):
            iniciou.set()
            liberar.wait(timeout=5)
            if ao_avisar:
                ao_avisar("aviso ignorado no fechamento")
            if err:
                raise cal.ErroSincronizacao("erro ignorado no fechamento")
            return {"2026-05-10": ["Sincronizado no fechamento"]}, 1

        orig_sync = cal.sincronizar_ics
        orig_warn = cal.QMessageBox.warning
        orig_info = cal.QMessageBox.information
        cal.sincronizar_ics = sync_lenta
        cal.QMessageBox.warning = lambda *a, **kw: caixas_abertas.append(("warning", a))
        cal.QMessageBox.information = lambda *a, **kw: caixas_abertas.append(("info", a))
        try:
            win2 = cal.CalendarioJangada()
            win2.show()
            win2.iniciar_sincronizacao()
            assert iniciou.wait(timeout=5), "thread de sincronização não iniciou"
            assert win2._thread_sync is not None and win2._thread_sync.isRunning()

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

            assert not estado["falha"], "app.exec() não encerrou sozinho após fechamento durante sync"
            assert estado["fechou_no_sync"], "closeEvent não adiou fechamento ocultando a janela"
            assert win2._thread_sync is None
            assert win2._fechamento_pendente is False
            assert not win2.isVisible()
            assert not caixas_abertas, f"QMessageBox não deveria abrir no fechamento: {caixas_abertas}"
        finally:
            liberar.set()
            cal.sincronizar_ics = orig_sync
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
conferir "importar não cria calendario-cache.json" test ! -e "$cache_arq"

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
