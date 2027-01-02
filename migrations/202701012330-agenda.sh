#!/usr/bin/env bash
# Migração de 01/01/2027: agenda local em ~/.config/jangada/agenda.json e
# ocultação padrão dos arquivos de agenda no isolamento.
#
# O jangada-calendario deixou de sincronizar por URL em calendario-cache.json
# e passou a atualizar a agenda por jangada-agenda a partir de .ics ou .zip,
# gravando em ~/.config/jangada/agenda.json (modo 0600).
#
# Esta migração:
# (a) garante em ~/.config/jangada/jangada.conf que JANGADA_ISOLAR_OCULTAR_EXTRA
#     oculte ~/.config/jangada/agenda.json e ~/.config/jangada/eventos.json;
# (b) só depois disso, converte ~/.local/state/jangada/calendario-cache.json
#     válido para ~/.config/jangada/agenda.json quando agenda.json ainda não
#     existe, relê para conferir os eventos e só então remove o cache antigo,
#     sem criar .bak legível ao agente.
set -euo pipefail
# shellcheck source=install/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../install/lib.sh"

raiz_repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
conf="$JANGADA_CONFIG/jangada.conf"
modelo="$raiz_repo/config/jangada.conf"
cache="$JANGADA_ESTADO/calendario-cache.json"
agenda="$JANGADA_CONFIG/agenda.json"

tmp_modelo=""
tmp_novo=""
tmp_conf=""
limpar_temporarios() {
  [[ -n "$tmp_modelo" ]] && rm -f -- "$tmp_modelo"
  [[ -n "$tmp_novo" ]] && rm -f -- "$tmp_novo"
  [[ -n "$tmp_conf" ]] && rm -f -- "$tmp_conf"
  return 0
}
trap limpar_temporarios EXIT

# Passo (a): ocultação padrão em jangada.conf.
if [[ -L "$JANGADA_CONFIG" ]]; then
  aviso "$JANGADA_CONFIG é um link simbólico; nada mudou"
  exit 0
fi

if [[ -L "$conf" ]]; then
  aviso "$conf é um link simbólico; nada mudou"
  exit 0
fi

if [[ ! -e "$conf" ]]; then
  if [[ ! -f "$modelo" || -L "$modelo" ]]; then
    aviso "modelo $modelo ausente; não foi possível criar $conf e nada mudou"
    exit 0
  fi
  origem_conf="$modelo"
  padrao_cfg="$(python3 -I -c 'import os, sys; print(os.path.normpath(os.path.join(os.path.expanduser("~"), ".config", "jangada")))')"
  atual_cfg="$(python3 -I -c 'import os, sys; print(os.path.normpath(sys.argv[1]))' "$JANGADA_CONFIG")"
  if [[ "$atual_cfg" != "$padrao_cfg" ]]; then
    tmp_modelo="$(mktemp)"
    python3 -I - "$modelo" "$tmp_modelo" "$atual_cfg" <<'PY'
import os, sys
origem, destino, cfg_dir = sys.argv[1], sys.argv[2], sys.argv[3]
nova_linha = (
    f"JANGADA_ISOLAR_OCULTAR_EXTRA="
    f"{os.path.join(cfg_dir, 'agenda.json')}:{os.path.join(cfg_dir, 'eventos.json')}"
)
with open(origem, encoding="utf-8") as f:
    linhas = f.readlines()
trocou = False
for i, linha in enumerate(linhas):
    if linha.startswith("JANGADA_ISOLAR_OCULTAR_EXTRA="):
        fim = "\r\n" if linha.endswith("\r\n") else "\n"
        linhas[i] = nova_linha + fim
        trocou = True
        break
if not trocou:
    linhas.append("\n" + nova_linha + "\n")
with open(destino, "w", encoding="utf-8") as f:
    f.writelines(linhas)
PY
    origem_conf="$tmp_modelo"
  fi
  if simulando; then
    executar mkdir -p "$(dirname "$conf")"
    executar cp "$origem_conf" "$conf"
  else
    if ! mkdir -p "$(dirname "$conf")"; then
      aviso "não consegui criar a pasta de $conf; migração do cache adiada"
      exit 0
    fi
    if ! tmp_novo="$(mktemp "$(dirname "$conf")/.jangada.conf.XXXXXX")"; then
      aviso "não consegui criar arquivo temporário para $conf; migração do cache adiada"
      exit 0
    fi
    if ! cp "$origem_conf" "$tmp_novo" \
      || [[ -L "$tmp_novo" || ! -f "$tmp_novo" ]] \
      || ! cmp -s -- "$origem_conf" "$tmp_novo"; then
      rm -f -- "$tmp_novo"
      tmp_novo=""
      aviso "não consegui criar $conf igual ao modelo; migração do cache adiada"
      exit 0
    fi
    chmod --reference="$modelo" "$tmp_novo" 2>/dev/null || true
    if [[ -e "$conf" || -L "$conf" ]] \
      || ! mv -n -- "$tmp_novo" "$conf" \
      || [[ -e "$tmp_novo" || -L "$conf" || ! -f "$conf" ]] \
      || ! cmp -s -- "$origem_conf" "$conf"; then
      rm -f -- "$tmp_novo"
      tmp_novo=""
      aviso "não consegui instalar $conf sem sobrescrever; migração do cache adiada"
      exit 0
    fi
    tmp_novo=""
    ok "criado: $conf"
  fi
else
  if [[ ! -f "$conf" ]]; then
    aviso "$conf não é um arquivo regular; nada mudou"
    exit 0
  fi

  tmp_conf="$(mktemp)"

  status_conf=""
  msg_conf=""
  while IFS=$'\t' read -r col1 col2; do
    status_conf="$col1"
    msg_conf="$col2"
  done < <(python3 -I - "$conf" "$tmp_conf" "$JANGADA_CONFIG" <<'PY'
import errno
import os
import re
import stat
import sys

conf_path, tmp_path, jangada_config = sys.argv[1], sys.argv[2], sys.argv[3]
home = os.path.normpath(os.environ.get("HOME") or os.path.expanduser("~"))
cfg_norm = os.path.normpath(jangada_config)

flags = (
    os.O_RDONLY
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_CLOEXEC", 0)
    | getattr(os, "O_NONBLOCK", 0)
)
try:
    fd = os.open(conf_path, flags)
except OSError as e:
    print(f"aviso\tnão consegui abrir {conf_path}: {e}")
    sys.exit(0)

try:
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        print(f"aviso\t{conf_path} não é um arquivo regular; nada mudou")
        sys.exit(0)
    if st.st_size > 1024 * 1024:
        print(f"aviso\t{conf_path} excede o tamanho esperado; nada mudou")
        sys.exit(0)
    with os.fdopen(fd, "rb") as f:
        bruto = f.read(1024 * 1024 + 1)
    fd = -1
finally:
    if fd >= 0:
        os.close(fd)

if len(bruto) > 1024 * 1024:
    print(f"aviso\t{conf_path} excede o tamanho esperado; nada mudou")
    sys.exit(0)

try:
    texto = bruto.decode("utf-8")
except UnicodeDecodeError:
    print(f"aviso\t{conf_path} não é UTF-8 válido; nada mudou")
    sys.exit(0)

linhas = texto.splitlines(keepends=True)
re_ativa = re.compile(r"^JANGADA_ISOLAR_OCULTAR_EXTRA=(.*)$")
re_indentada = re.compile(r"^[ \t]+JANGADA_ISOLAR_OCULTAR_EXTRA=")
indices_ativas = []
for idx, linha in enumerate(linhas):
    sem_fim = linha.rstrip("\r\n")
    if re_indentada.match(sem_fim):
        print(
            f"aviso\t{conf_path} tem JANGADA_ISOLAR_OCULTAR_EXTRA com espaços "
            "no início; ajuste manualmente"
        )
        sys.exit(0)
    if re_ativa.match(sem_fim):
        indices_ativas.append(idx)

if len(indices_ativas) > 1:
    print(
        f"aviso\t{conf_path} tem mais de uma linha ativa de "
        "JANGADA_ISOLAR_OCULTAR_EXTRA; ajuste manualmente"
    )
    sys.exit(0)

padrao_cfg = os.path.normpath(os.path.join(home, ".config", "jangada"))
if cfg_norm == padrao_cfg:
    obrigatorios = [
        ("agenda.json", "~/.config/jangada/agenda.json"),
        ("eventos.json", "~/.config/jangada/eventos.json"),
    ]
else:
    obrigatorios = [
        ("agenda.json", os.path.join(cfg_norm, "agenda.json")),
        ("eventos.json", os.path.join(cfg_norm, "eventos.json")),
    ]

def alvo_do_nome(nome):
    return os.path.normpath(os.path.join(cfg_norm, nome))

def normalizar_itens_como_core(valor_bruto):
    """Imita jangada-config + jangada-isolar: $HOME ou ~ só no início do valor; nos itens, só ~/ ou relativo."""
    if not valor_bruto:
        return set()
    # jangada-config expande $HOME ou ~ apenas no começo do valor inteiro (nunca ${HOME}).
    expandido = valor_bruto
    if expandido.startswith("$HOME"):
        expandido = home + expandido[5:]
    elif expandido.startswith("~"):
        expandido = home + expandido[1:]

    caminhos = set()
    for item in expandido.split(":"):
        if not item or item != item.strip():
            continue
        if item.startswith("~/"):
            caminhos.add(os.path.normpath(os.path.join(home, item[2:])))
        elif os.path.isabs(item):
            caminhos.add(os.path.normpath(item))
        else:
            caminhos.add(os.path.normpath(os.path.join(home, item)))
    return caminhos

if len(indices_ativas) == 1:
    idx = indices_ativas[0]
    linha_orig = linhas[idx]
    tem_quebra = linha_orig.endswith("\n")
    fim_linha = "\r\n" if linha_orig.endswith("\r\n") else "\n"
    sem_fim = linha_orig.rstrip("\r\n")
    prefixo, valor = sem_fim.split("=", 1)
    valor_limpo = valor.rstrip(" \t")
    if '"' in valor_limpo or "'" in valor_limpo:
        print(
            f"aviso\tJANGADA_ISOLAR_OCULTAR_EXTRA em {conf_path} usa aspas; "
            "ajuste manualmente"
        )
        sys.exit(0)
    if valor_limpo and valor_limpo[0] in (" ", "\t"):
        print(
            f"aviso\tJANGADA_ISOLAR_OCULTAR_EXTRA em {conf_path} tem espaço após =; "
            "ajuste manualmente"
        )
        sys.exit(0)

    normalizados = normalizar_itens_como_core(valor_limpo)

    faltam = []
    for nome, canonico in obrigatorios:
        if alvo_do_nome(nome) not in normalizados:
            faltam.append(canonico)

    if not faltam:
        if not tem_quebra:
            linhas[idx] = f"{sem_fim}\n"
            with open(tmp_path, "w", encoding="utf-8") as out:
                out.write("".join(linhas))
            print(f"alterar\tacrescentada quebra de linha final em {conf_path}")
            sys.exit(0)
        print(f"ok\t{conf_path} já oculta agenda.json e eventos.json")
        sys.exit(0)

    if not valor_limpo:
        novo_valor = ":".join(faltam)
    elif valor_limpo.endswith(":"):
        novo_valor = f"{valor_limpo}{':'.join(faltam)}"
    else:
        novo_valor = f"{valor_limpo}:{':'.join(faltam)}"
    linhas[idx] = f"{prefixo}={novo_valor}{fim_linha}"
    novo_texto = "".join(linhas)
    with open(tmp_path, "w", encoding="utf-8") as out:
        out.write(novo_texto)
    print(f"alterar\tacrescentados {', '.join(faltam)} em {conf_path}")
    sys.exit(0)

# Sem linha ativa: acrescenta no fim com comentário.
linha_extra = ":".join(canonico for _, canonico in obrigatorios)
bloco = (
    "# Oculta a agenda e os eventos do calendário para agentes isolados.\n"
    f"JANGADA_ISOLAR_OCULTAR_EXTRA={linha_extra}\n"
)
if texto and not texto.endswith("\n"):
    novo_texto = texto + "\n\n" + bloco
elif texto:
    novo_texto = texto + "\n" + bloco
else:
    novo_texto = bloco

with open(tmp_path, "w", encoding="utf-8") as out:
    out.write(novo_texto)
print(f"alterar\tcriada linha JANGADA_ISOLAR_OCULTAR_EXTRA em {conf_path}")
PY
  )

  case "$status_conf" in
    ok)
      ok "$msg_conf"
      ;;
    alterar)
      if simulando; then
        info "[simulação] atualizaria $conf ($msg_conf)"
      else
        if ! gravar_configuracao "$tmp_conf" "$conf"; then
          aviso "não consegui atualizar $conf; migração do cache adiada"
          exit 0
        fi
        ok "$msg_conf"
      fi
      ;;
    *)
      aviso "${msg_conf:-não consegui conferir $conf; nada mudou}"
      exit 0
      ;;
  esac
fi

# Conferência final antes de (b): relê jangada.conf do disco com o mesmo laço
# do Core (bin/jangada-config) e confirma a resolução de caminhos do jangada-isolar.
conferir_ocultacao_core() {
  if simulando; then
    info "[simulação] conferiria em $conf se JANGADA_ISOLAR_OCULTAR_EXTRA oculta agenda.json e eventos.json"
    return 0
  fi
  if [[ -L "$conf" || ! -f "$conf" || ! -r "$conf" ]]; then
    aviso "não consegui reler $conf para conferir a ocultação; migração do cache adiada"
    return 1
  fi
  local _chave _valor _ocultar_extra=""
  while IFS='=' read -r _chave _valor; do
    [[ "$_chave" =~ ^JANGADA_[A-Z_]+$ ]] || continue
    _valor="${_valor/#\$HOME/$HOME}"
    _valor="${_valor/#\~/$HOME}"
    [[ "$_chave" == "JANGADA_ISOLAR_OCULTAR_EXTRA" ]] && _ocultar_extra="$_valor"
  done < <(sed -e 's/^[[:space:]]*#.*//' -e 's/[[:space:]]*$//' "$conf")

  if ! python3 -I - "$_ocultar_extra" "$JANGADA_CONFIG" <<'PY'
import os, sys
valor, cfg_dir = sys.argv[1], sys.argv[2]
home = os.path.normpath(os.environ.get("HOME") or os.path.expanduser("~"))
cfg_norm = os.path.normpath(cfg_dir)
alvos = {
    os.path.normpath(os.path.join(cfg_norm, "agenda.json")),
    os.path.normpath(os.path.join(cfg_norm, "eventos.json")),
}
itens = set()
for item in valor.split(":"):
    if not item:
        continue
    if item.startswith("~/"):
        itens.add(os.path.normpath(os.path.join(home, item[2:])))
    elif item.startswith("/"):
        itens.add(os.path.normpath(item))
    else:
        itens.add(os.path.normpath(os.path.join(home, item)))
sys.exit(0 if alvos.issubset(itens) else 1)
PY
  then
    aviso "$conf não garante a ocultação de agenda.json e eventos.json no isolamento; migração do cache adiada"
    return 1
  fi
  return 0
}

if ! conferir_ocultacao_core; then
  exit 0
fi

# Passo (b): migrar calendario-cache.json válido para agenda.json.
if [[ -L "$JANGADA_ESTADO" ]]; then
  aviso "$JANGADA_ESTADO é um link simbólico; cache não migrado"
  exit 0
fi

if [[ -L "$agenda" ]]; then
  aviso "$agenda é um link simbólico; cache não migrado"
  exit 0
fi

if [[ -L "$cache" ]]; then
  aviso "$cache é um link simbólico; nada mudou"
  exit 0
fi

if [[ -e "$agenda" ]]; then
  ok "$agenda já existe; cache antigo mantido"
  exit 0
fi

if [[ ! -e "$cache" ]]; then
  ok "sem $cache; nada a migrar"
  exit 0
fi

if [[ ! -f "$cache" ]]; then
  aviso "$cache não é um arquivo regular; nada mudou"
  exit 0
fi

simular_flag=0
simulando && simular_flag=1

status_cache=""
msg_cache=""
while IFS=$'\t' read -r col1 col2; do
  status_cache="$col1"
  msg_cache="$col2"
done < <(python3 -I - "$cache" "$agenda" "$JANGADA_CONFIG" "$JANGADA_ESTADO" "$simular_flag" <<'PY'
import contextlib
import datetime
import fcntl
import json
import os
import re
import stat
import sys
import tempfile

cache_path, agenda_path, cfg_dir, est_dir, simular_s = sys.argv[1:6]
simular = simular_s == "1"
MAX_BYTES = 10 * 1024 * 1024
MAX_TITULO = 200

_RE_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_RE_ANSI = re.compile(
    r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?"
    r"|\x9d[^\x07\x9c\x1b]*(?:\x07|\x9c|\x1b\\)?"
    r"|\x1b[PX^_][^\x1b]*(?:\x1b\\)?"
    r"|[\x90\x98\x9e\x9f][^\x9c\x1b]*(?:\x9c|\x1b\\)?"
    r"|\x1b\[[0-?]*[ -/]*[@-~]"
    r"|\x9b[0-?]*[ -/]*[@-~]"
    r"|\x1b[ -/]*[@-~]"
)
_RE_CONTROLES = re.compile(
    r"[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]"
)

def sanitizar(texto):
    limpo = _RE_ANSI.sub("", texto)
    limpo = limpo.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    limpo = limpo.replace("\x85", " ").replace("\u2028", " ").replace("\u2029", " ")
    limpo = _RE_CONTROLES.sub("", limpo)
    limpo = re.sub(r" {2,}", " ", limpo).strip()
    if len(limpo) > MAX_TITULO:
        limpo = limpo[:MAX_TITULO].rstrip()
    return limpo

def ler_seguro(caminho):
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    fd = os.open(caminho, flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise OSError("não é arquivo regular")
        if st.st_size > MAX_BYTES:
            raise OSError("excede o limite de tamanho")
        with os.fdopen(fd, "rb") as f:
            fd = -1
            dados = f.read(MAX_BYTES + 1)
        if len(dados) > MAX_BYTES:
            raise OSError("excede o limite de tamanho")
        return dados, st
    finally:
        if fd >= 0:
            os.close(fd)

try:
    bruto, st_cache = ler_seguro(cache_path)
except OSError as e:
    print(f"aviso\tnão consegui ler {cache_path}: {e}; nada mudou")
    sys.exit(0)

try:
    dados = json.loads(bruto.decode("utf-8"))
except (json.JSONDecodeError, UnicodeDecodeError):
    print(f"aviso\t{cache_path} não contém JSON válido; nada mudou")
    sys.exit(0)

if not isinstance(dados, dict) or not all(
    isinstance(k, str)
    and _RE_DATA.match(k)
    and isinstance(v, list)
    and all(isinstance(t, str) for t in v)
    for k, v in dados.items()
):
    print(f"aviso\t{cache_path} tem formato inválido; nada mudou")
    sys.exit(0)

eventos = {}
for chave in sorted(dados.keys()):
    try:
        datetime.date.fromisoformat(chave)
    except ValueError:
        print(f"aviso\t{cache_path} contém data inválida ({chave}); nada mudou")
        sys.exit(0)
    itens = []
    vistos = set()
    for item in dados[chave]:
        limpo = sanitizar(item)
        if limpo and limpo not in vistos:
            vistos.add(limpo)
            itens.append(limpo)
    if itens:
        eventos[chave] = itens

atualizado_em = (
    datetime.datetime.fromtimestamp(st_cache.st_mtime, tz=datetime.timezone.utc)
    .astimezone()
    .replace(microsecond=0)
    .isoformat()
)
payload = {
    "versao": 1,
    "atualizado_em": atualizado_em,
    "sha256": None,
    "eventos": eventos,
}
serializado = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
if len(serializado.encode("utf-8")) > MAX_BYTES:
    print(f"aviso\t{cache_path} excede o limite de tamanho ao converter; nada mudou")
    sys.exit(0)

if simular:
    print(f"simular\tmigraria {cache_path} para {agenda_path} e removeria {cache_path}")
    sys.exit(0)

trava_path = os.path.join(cfg_dir, ".agenda.json.trava")
os.makedirs(cfg_dir, exist_ok=True)
flags_trava = (
    os.O_RDWR
    | os.O_CREAT
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_CLOEXEC", 0)
    | getattr(os, "O_NONBLOCK", 0)
)
try:
    fd_trava = os.open(trava_path, flags_trava, 0o600)
except OSError as e:
    print(f"aviso\tnão consegui abrir a trava {trava_path}: {e}; nada mudou")
    sys.exit(0)

try:
    st_trava = os.fstat(fd_trava)
    if not stat.S_ISREG(st_trava.st_mode):
        print(f"aviso\t{trava_path} não é arquivo regular; nada mudou")
        sys.exit(0)
    fcntl.flock(fd_trava, fcntl.LOCK_EX)

    if os.path.islink(agenda_path):
        print(f"aviso\t{agenda_path} é um link simbólico; nada mudou")
        sys.exit(0)
    if os.path.lexists(agenda_path):
        print(f"ok\t{agenda_path} já existe; cache antigo mantido")
        sys.exit(0)

    fd_tmp, tmp_path = tempfile.mkstemp(dir=cfg_dir, prefix=".agenda.json.", suffix=".tmp")
    try:
        os.fchmod(fd_tmp, 0o600)
        with os.fdopen(fd_tmp, "w", encoding="utf-8") as f:
            f.write(serializado)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, agenda_path)
    except BaseException as e:
        with contextlib.suppress(OSError):
            os.unlink(tmp_path)
        print(f"aviso\tnão consegui gravar {agenda_path}: {e}; cache antigo mantido")
        sys.exit(0)

    with contextlib.suppress(OSError):
        dfd = os.open(cfg_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)

    # Relê agenda.json e confere os eventos antes de remover o cache antigo.
    try:
        bruto_novo, _ = ler_seguro(agenda_path)
        relido = json.loads(bruto_novo.decode("utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
        print(f"aviso\tfalha ao reler {agenda_path}: {e}; cache antigo mantido")
        sys.exit(0)

    if (
        not isinstance(relido, dict)
        or relido.get("versao") != 1
        or relido.get("atualizado_em") != atualizado_em
        or relido.get("sha256") is not None
        or relido.get("eventos") != eventos
    ):
        print(f"aviso\tconferência de {agenda_path} divergiu; cache antigo mantido")
        sys.exit(0)

    try:
        os.unlink(cache_path)
    except OSError as e:
        print(f"aviso\t{agenda_path} gravado, mas não consegui remover {cache_path}: {e}")
        sys.exit(0)

    with contextlib.suppress(OSError):
        dfd_est = os.open(est_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dfd_est)
        finally:
            os.close(dfd_est)

    print(f"ok\t{cache_path} migrado para {agenda_path} e removido")
finally:
    os.close(fd_trava)
PY
)

case "$status_cache" in
  ok)
    ok "$msg_cache"
    ;;
  simular)
    info "[simulação] $msg_cache"
    ;;
  *)
    aviso "${msg_cache:-não consegui migrar $cache; nada mudou}"
    ;;
esac
