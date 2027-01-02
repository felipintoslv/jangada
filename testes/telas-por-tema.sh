#!/usr/bin/env bash
# Testa tela de bloqueio e tela de login próprias de cada tema, tabela
# temas/temas.json, travas de segurança e extensão sem mudar código.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -I - "$PWD" <<'PY'
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

sys.dont_write_bytecode = True
RAIZ = Path(sys.argv.pop())
DESTINOS = (
    'hypr/cores.lua', 'waybar/cores.css', 'mako/config', 'fuzzel/fuzzel.ini',
    'hyprlock/hyprlock.conf', 'ghostty/cores', 'alacritty/cores.toml',
    'yazi/theme.toml', 'sddm/theme.conf.user', 'fichas.json',
)
AJUDANTE = '''jangada_interface_sinalizar() { printf 'sinal %s %s\\n' "$1" "$2" >>"$ENSAIO/recargas"; }
jangada_interface_recarregar_mako() { echo mako >>"$ENSAIO/recargas"; }
'''
TELAS_DUAS = [
    {'name': 'DP-1', 'width': 1920, 'height': 1080, 'transform': 0, 'disabled': False},
    {'name': 'DP-2', 'width': 3440, 'height': 1440, 'transform': 0, 'disabled': False},
]


def png(caminho, cor=(79, 143, 186)):
    def bloco(tipo, dados):
        return struct.pack('!I', len(dados)) + tipo + dados + struct.pack('!I', zlib.crc32(tipo + dados))
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(
        b'\x89PNG\r\n\x1a\n'
        + bloco(b'IHDR', struct.pack('!IIBBBBB', 32, 32, 8, 2, 0, 0, 0))
        + bloco(b'IDAT', zlib.compress((b'\0' + bytes(cor) * 32) * 32))
        + bloco(b'IEND', b'')
    )


MATUGEN_FALSO = '''#!/usr/bin/env python3
import json, os, pathlib, re, sys, tomllib

raiz = pathlib.Path(os.environ['ENSAIO']).resolve()
args = sys.argv[1:]
cfg_idx = args.index('--config') + 1 if '--config' in args else args.index('-c') + 1
cfg_path = pathlib.Path(args[cfg_idx])
cfg = tomllib.loads(cfg_path.read_text(encoding='utf-8'))

if 'json' in args:
    ctx = json.loads(pathlib.Path(args[args.index('json') + 1]).read_text(encoding='utf-8'))
    imagem = ctx['image']
    cores = ctx['colors']
    def resolver(m):
        papel, modo, fmt = m.groups()
        cor = cores[papel][modo]['color']
        return cor[1:] if fmt == 'hex_stripped' else cor
else:
    repo = pathlib.Path(os.environ['JANGADA_PATH'])
    paleta = json.loads((repo / 'default/paletas/crepusculo.json').read_text(encoding='utf-8'))
    imagem = args[args.index('image') + 1] if 'image' in args else 'Null'
    def resolver(m):
        papel, modo, fmt = m.groups()
        chave = paleta['padrao'] if modo == 'default' else modo
        cor = paleta[chave][papel]
        return cor[1:] if fmt == 'hex_stripped' else cor

padrao = re.compile(r'{{colors\\.(\\w+)\\.(dark|light|default)\\.(hex|hex_stripped)}}')
for nome, modelo in cfg['templates'].items():
    entrada = pathlib.Path(modelo['input_path'])
    if not entrada.is_absolute():
        entrada = cfg_path.parent / entrada
    saida = pathlib.Path(os.path.expanduser(modelo['output_path']))
    saida.resolve().relative_to(raiz)
    saida.parent.mkdir(parents=True, exist_ok=True)
    texto = padrao.sub(resolver, entrada.read_text(encoding='utf-8')).replace('{{image}}', imagem)
    saida.write_text(texto, encoding='utf-8')
'''

SUDO_FALSO = '''#!/usr/bin/env python3
import json, os, pathlib, subprocess, sys

raiz = pathlib.Path(os.environ['ENSAIO']).resolve()
args = sys.argv[1:]
with (raiz / 'sudo.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps(args, ensure_ascii=False) + '\\n')

if not args:
    sys.exit(1)
cmd = args[0]

# Comandos que apontam para /etc ou /usr/local no SDDM só são registrados.
alvos_sistema = ('/etc/', '/usr/local/', '/usr/share/sddm/')
for a in args[1:]:
    if a.startswith(alvos_sistema):
        if cmd == 'tee':
            sys.stdin.read()
        sys.exit(0)

# chown não muda dono sem root; só valida que o alvo está dentro do ensaio.
if cmd == 'chown':
    for a in args[1:]:
        if a.startswith('/'):
            pathlib.Path(a).resolve().relative_to(raiz)
    sys.exit(0)

# install sem root: confere destino dentro do ensaio e remove -o/-g.
if cmd == 'install':
    filtrados = ['install']
    i = 1
    destino_t = None
    modo_d = False
    while i < len(args):
        a = args[i]
        if a in ('-o', '-g'):
            i += 2
            continue
        if a == '-t':
            destino_t = args[i + 1]
            filtrados.extend(['-t', destino_t])
            i += 2
            continue
        if a == '-d':
            modo_d = True
        filtrados.append(a)
        i += 1
    if destino_t:
        pathlib.Path(destino_t).resolve().relative_to(raiz)
    elif modo_d:
        for a in filtrados[1:]:
            if a.startswith('/'):
                pathlib.Path(a).resolve().relative_to(raiz)
    else:
        pathlib.Path(filtrados[-1]).resolve().relative_to(raiz)
    r = subprocess.run(filtrados)
    sys.exit(r.returncode)

alvos_escrita = [args[-1]] if cmd == 'cp' else args[1:]
for a in alvos_escrita:
    if a.startswith('/'):
        pathlib.Path(a).resolve().relative_to(raiz)

r = subprocess.run(args)
sys.exit(r.returncode)
'''

PYTHON_AUDITOR = '''#!/usr/bin/env python3
import os, subprocess, sys

real = os.environ['PYTHON_REAL']
args = sys.argv[1:]
if os.environ.get('AUDITAR_SDDM_REAL') == '1' and '-' in args:
    codigo = sys.stdin.read()
    gancho = (
        "import os as _os, sys as _sys\\n"
        "def _auditar(evento, valores):\\n"
        "    for v in valores:\\n"
        "        if isinstance(v, (str, bytes)):\\n"
        "            s = v.decode('utf-8', 'ignore') if isinstance(v, bytes) else v\\n"
        "            if '/usr/share/sddm' in s:\\n"
        "                with open(_os.environ['ENSAIO'] + '/acesso-sddm-real', 'a') as _f:\\n"
        "                    _f.write(f'{evento}:{s}\\\\n')\\n"
        "_sys.addaudithook(_auditar)\\n"
    )
    r = subprocess.run([real, *args], input=gancho + codigo, text=True)
    sys.exit(r.returncode)
if os.environ.get('SIMULAR_OUTRO_DONO') == '1' and '-' in args:
    codigo = sys.stdin.read()
    gancho = (
        "import os as _os\\n"
        "_fstat_orig = _os.fstat\\n"
        "_alvo_ino = int(_os.environ['OUTRO_DONO_INO'])\\n"
        "def _fstat_falso(fd):\\n"
        "    st = _fstat_orig(fd)\\n"
        "    if st.st_ino == _alvo_ino:\\n"
        "        class _St:\\n"
        "            def __getattr__(self, k): return getattr(st, k)\\n"
        "            st_uid = _os.getuid() + 1\\n"
        "        return _St()\\n"
        "    return st\\n"
        "_os.fstat = _fstat_falso\\n"
    )
    r = subprocess.run([real, *args], input=gancho + codigo, text=True)
    sys.exit(r.returncode)
os.execv(real, [real, *args])
'''


class TelasPorTema(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='jangada-telas-')
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name).resolve()
        self.repo = self.raiz / 'produto'
        self.config = self.raiz / 'config/jangada'
        self.estado = self.raiz / 'estado/jangada'
        self.sddm_dir = self.raiz / 'sddm/jangada'
        for pasta in ('bin', 'install', 'default', 'temas'):
            (self.repo / pasta).mkdir(parents=True, exist_ok=True)
        for nome in ('jangada-tema', 'jangada-sddm', 'jangada-shell-config', 'jangada-vidro'):
            shutil.copy2(RAIZ / 'bin' / nome, self.repo / 'bin' / nome)
        shutil.copy2(RAIZ / 'install/lib.sh', self.repo / 'install/lib.sh')
        for nome in ('visual', 'paletas'):
            shutil.copytree(RAIZ / 'default' / nome, self.repo / 'default' / nome)
        shutil.copytree(RAIZ / 'default/matugen', self.repo / 'temas/matugen')
        (self.repo / 'default/matugen').symlink_to('../temas/matugen', target_is_directory=True)
        shutil.copytree(RAIZ / 'default/sddm', self.repo / 'temas/sddm')
        (self.repo / 'default/sddm').symlink_to('../temas/sddm', target_is_directory=True)
        shutil.copytree(RAIZ / 'default/waybar', self.repo / 'waybar')
        (self.repo / 'bin/jangada-interface-processos').write_text(AJUDANTE, encoding='utf-8')
        shutil.copy2(RAIZ / 'temas/temas.json', self.repo / 'temas/temas.json')
        self.temas = json.loads((RAIZ / 'temas/temas.json').read_text(encoding='utf-8'))
        for i, item in enumerate(self.temas):
            for j, campo in enumerate(('papel', 'bloqueio', 'login')):
                arq = self.repo / 'temas/papeis-de-parede' / item[campo]
                png(arq, cor=((30 + i * 40) % 250, (50 + j * 60) % 250, (90 + i * 25 + j * 15) % 250))
        png(self.repo / 'temas/papeis-de-parede/crepusculo/estratos-21x9.png', cor=(120, 40, 80))

        self.falsos = self.raiz / 'falsos'
        self.falsos.mkdir()
        for util in (
            'bash', 'sh', 'env', 'mktemp', 'cp', 'ln', 'mv', 'rm', 'mkdir',
            'dirname', 'chmod', 'stat', 'cmp', 'date', 'sed', 'grep', 'jq',
            'realpath', 'sha1sum', 'cut', 'head', 'sleep', 'cat', 'id', 'tee',
            'rmdir', 'flock', 'find', 'sort', 'install',
        ):
            real = shutil.which(util)
            if real:
                (self.falsos / util).symlink_to(real)
        self.python_real = shutil.which('python3')
        self.comando('python3', PYTHON_AUDITOR.replace('#!/usr/bin/env python3', f'#!{self.python_real}', 1))
        self.comando('sudo', SUDO_FALSO)
        self.comando('matugen', MATUGEN_FALSO)
        self.comando('sddm', '#!/bin/sh\nexit 0\n')
        self.comando('sddm-greeter-qt6', '''#!/usr/bin/env python3
import json, os, pathlib, sys
raiz = pathlib.Path(os.environ['ENSAIO']).resolve()
args = sys.argv[1:]
tema_dir = pathlib.Path(args[args.index('--theme') + 1])
snapshot = {
    'args': args,
    'conf': (tema_dir / 'theme.conf.user').read_text(encoding='utf-8'),
    'fundos': sorted(p.name for p in (tema_dir / 'fundos').iterdir()),
}
(raiz / 'greeter.json').write_text(json.dumps(snapshot, ensure_ascii=False), encoding='utf-8')
''')
        self.comando('swaybg', '''#!/usr/bin/env python3
import json, os, pathlib, sys
raiz = pathlib.Path(os.environ['ENSAIO']).resolve()
with (raiz / 'swaybg.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps(sys.argv[1:]) + '\\n')
''')
        self.comando('notify-send', '''#!/usr/bin/env python3
import json, os, pathlib, sys
raiz = pathlib.Path(os.environ['ENSAIO']).resolve()
with (raiz / 'notificacoes.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps(sys.argv[1:], ensure_ascii=False) + '\\n')
''')
        self.comando('hyprctl', '''#!/bin/sh
if [ "$1" = monitors ]; then cat "$ENSAIO/telas.json"; else echo "hyprctl $*" >>"$ENSAIO/recargas"; fi
''')
        self.comando('magick', '''#!/bin/sh
case "$*" in *ilegivel*) exit 1;; esac
if [ "$1" = identify ]; then
  case "$*" in *-21x9.*-format*|*-format*-21x9.*) echo '5120 2160';; *-format*) echo '3840 2160';; esac
  exit 0
fi
for ultimo; do :; done
: >"$ultimo"
''')
        self.comando('setsid', '#!/bin/sh\n[ "$1" = -f ] && shift\nexec "$@"\n')
        for nome in ('pgrep', 'busctl', 'makoctl', 'jangada-gancho'):
            self.comando(nome, '#!/bin/sh\nprintf "%s %s\\n" "' + nome + '" "$*" >>"$ENSAIO/recargas"\n')

        (self.raiz / 'telas.json').write_text(json.dumps(TELAS_DUAS), encoding='utf-8')
        self.ambiente = dict(
            os.environ,
            HOME=str(self.raiz / 'casa'),
            XDG_CONFIG_HOME=str(self.config.parent),
            XDG_STATE_HOME=str(self.estado.parent),
            XDG_CACHE_HOME=str(self.raiz / 'cache'),
            JANGADA_PATH=str(self.repo),
            JANGADA_SDDM_TEMA_TESTE=str(self.sddm_dir),
            ENSAIO=str(self.raiz),
            PYTHON_REAL=self.python_real,
            PATH=str(self.falsos),
            HYPRLAND_INSTANCE_SIGNATURE='ensaio-confinado',
            WAYLAND_DISPLAY='ensaio-inexistente',
            JANGADA_SIMULAR='0',
            PYTHONDONTWRITEBYTECODE='1',
        )
        for nome in ('JANGADA_PAPEL', 'JANGADA_PAPEL_BLOQUEIO', 'JANGADA_PAPEL_AJUSTE',
                     'JANGADA_INTERFACE', 'JANGADA_CONFIG', 'JANGADA_ESTADO',
                     'AUDITAR_SDDM_REAL', 'SIMULAR_OUTRO_DONO', 'OUTRO_DONO_INO'):
            self.ambiente.pop(nome, None)

        self.papel_inicial = self.raiz / 'inicial.png'
        png(self.papel_inicial, cor=(10, 20, 30))
        self.config.mkdir(parents=True, exist_ok=True)
        for relativo in DESTINOS:
            arq = self.config / relativo
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_text('pessoal: ' + relativo + '\n', encoding='utf-8')
        (self.config / 'jangada.conf').write_text(f'JANGADA_PAPEL={self.papel_inicial}\n', encoding='utf-8')

    def comando(self, nome, texto):
        arq = self.falsos / nome
        arq.write_text(texto, encoding='utf-8')
        arq.chmod(0o755)

    def tema(self, *args, extra_env=None, simular=False, sem_sddm_teste=False):
        env = dict(self.ambiente, JANGADA_SIMULAR='1' if simular else '0')
        if sem_sddm_teste:
            env.pop('JANGADA_SDDM_TEMA_TESTE', None)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [str(self.repo / 'bin/jangada-tema'), *args],
            env=env, cwd=self.raiz, capture_output=True, text=True,
            stdin=subprocess.DEVNULL, timeout=30,
        )

    def sddm(self, *args, extra_env=None, simular=False, sem_sddm_teste=False):
        env = dict(self.ambiente, JANGADA_SIMULAR='1' if simular else '0')
        if sem_sddm_teste:
            env.pop('JANGADA_SDDM_TEMA_TESTE', None)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [str(self.repo / 'bin/jangada-sddm'), *args],
            env=env, cwd=self.raiz, capture_output=True, text=True,
            stdin=subprocess.DEVNULL, timeout=30,
        )

    def ler_sddm_conf(self):
        return (self.sddm_dir / 'theme.conf.user').read_text(encoding='utf-8')

    def parse_kv(self, texto):
        pares = {}
        for linha in texto.splitlines():
            if '=' in linha and not linha.startswith('#'):
                k, v = linha.split('=', 1)
                pares[k] = v
        return pares

    def ler_papeis_hyprlock(self):
        return (self.config / 'hyprlock/papeis.conf').read_text(encoding='utf-8')

    def blocos_papeis(self):
        texto = self.ler_papeis_hyprlock()
        blocos = {}
        for m in re.finditer(r'background\s*\{([^}]*)\}', texto, flags=re.S):
            corpo = m.group(1)
            dados = {}
            for l in corpo.splitlines():
                if '=' in l:
                    k, v = [p.strip() for p in l.split('=', 1)]
                    dados[k] = v
            blocos[dados['monitor']] = dados
        return blocos

    def instalar_sddm(self):
        r = self.sddm('aplicar')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def test_repositorio_real_temas_json_valido_e_completo(self):
        tabela = RAIZ / 'temas/temas.json'
        self.assertFalse(tabela.is_symlink())
        dados = json.loads(tabela.read_text(encoding='utf-8'))
        self.assertEqual([t['slug'] for t in dados], ['crepusculo', 'turquesa', 'lumon', 'tokyo-night'])
        for item in dados:
            slug = item['slug']
            paleta = RAIZ / f'default/paletas/{slug}.json'
            self.assertTrue(paleta.is_file() and not paleta.is_symlink(), f'paleta ausente: {paleta}')
            for campo in ('papel', 'bloqueio', 'login'):
                arq = RAIZ / 'temas/papeis-de-parede' / item[campo]
                self.assertTrue(arq.is_file() and not arq.is_symlink(), f'{slug}.{campo}: {arq}')
        # Valida pelo próprio jangada-tema apontando para o repositório real.
        r = subprocess.run(
            [str(RAIZ / 'bin/jangada-tema'), '--interno-temas'],
            env=dict(self.ambiente, JANGADA_PATH=str(RAIZ)),
            capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(r.stdout.splitlines()), len(dados))

    def test_quatro_temas_nas_duas_telas_brilho_e_21x9(self):
        # Aplica primeiro tema e instala SDDM.
        r = self.tema('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.instalar_sddm()
        # Permissões explícitas: 755 em pastas e 644 em arquivos.
        self.assertEqual(stat.S_IMODE(self.sddm_dir.stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((self.sddm_dir / 'fundos').stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((self.sddm_dir / 'theme.conf.user').stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE((self.sddm_dir / 'Main.qml').stat().st_mode), 0o644)

        # Status confirma que o login acompanha sozinho.
        st = self.sddm('status')
        self.assertEqual(st.returncode, 0, st.stdout + st.stderr)
        self.assertIn('acompanha o tema sozinho', st.stdout)

        # Percorre os 4 temas (de crepusculo vai a turquesa -> lumon -> tokyo-night -> crepusculo).
        esperados = ['turquesa', 'lumon', 'tokyo-night', 'crepusculo']
        mapa = {t['slug']: t for t in self.temas}
        for slug in esperados:
            with self.subTest(tema=slug):
                r = self.tema('proximo')
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn('jangada-sddm aplicar', r.stdout + r.stderr)

                item = mapa[slug]
                blocos = self.blocos_papeis()
                self.assertEqual(set(blocos), {'DP-1', 'DP-2'})
                bloq_16 = str(self.repo / 'temas/papeis-de-parede' / item['bloqueio'])
                self.assertEqual(blocos['DP-1']['path'], bloq_16)
                if slug == 'crepusculo':
                    self.assertEqual(
                        blocos['DP-2']['path'],
                        str(self.repo / 'temas/papeis-de-parede/crepusculo/estratos-21x9.png'),
                    )
                if 'brilho_bloqueio' in item:
                    self.assertEqual(blocos['DP-1'].get('brightness'), '0.5')
                    self.assertEqual(blocos['DP-2'].get('brightness'), '0.5')
                    self.assertIn('    brightness = 0.5\n}', self.ler_papeis_hyprlock())
                else:
                    self.assertNotIn('brightness', blocos['DP-1'])
                    self.assertNotIn('brightness', blocos['DP-2'])

                # Login atualizado sem sudo, mantendo papel_origem.
                ext = item['login'].rsplit('.', 1)[1].lower()
                kv = self.parse_kv(self.ler_sddm_conf())
                self.assertEqual(kv['fundo'], f'fundos/{slug}.{ext}')
                self.assertEqual(kv['papel_origem'], str(self.papel_inicial))
                self.assertEqual(kv['ajuste'], 'espelho')
                paleta = json.loads((self.repo / f'default/paletas/{slug}.json').read_text(encoding='utf-8'))
                self.assertEqual(kv['cor_destaque'].lower(), paleta['dark']['primary'].lower())

        # testar mostra o tema atual sem alterar o sistema.
        t = self.sddm('testar')
        self.assertEqual(t.returncode, 0, t.stdout + t.stderr)
        greeter = json.loads((self.raiz / 'greeter.json').read_text(encoding='utf-8'))
        self.assertIn('fundo=fundos/crepusculo.png\n', greeter['conf'])
        self.assertEqual(sorted(greeter['fundos']),
                         ['crepusculo.png', 'lumon.jpg', 'tokyo-night.png', 'turquesa.jpg'])

    def test_precedencia_bloqueio_21x9_generico_e_sem_escurecer_usuario(self):
        # Aplica tokyo-night (tem brilho 0.5) e depois define JANGADA_PAPEL_BLOQUEIO com irmã 21:9.
        self.assertEqual(self.tema('paleta', 'tokyo-night').returncode, 0)
        self.assertEqual(self.blocos_papeis()['DP-1'].get('brightness'), '0.5')

        minha = self.raiz / 'minha-foto.jpg'
        minha_21 = self.raiz / 'minha-foto-21x9.jpg'
        png(minha)
        png(minha_21)
        (self.config / 'jangada.conf').write_text(
            f'JANGADA_PAPEL={self.papel_inicial}\nJANGADA_PAPEL_BLOQUEIO={minha}\n', encoding='utf-8',
        )
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        blocos = self.blocos_papeis()
        self.assertEqual(blocos['DP-1']['path'], str(minha))
        self.assertEqual(blocos['DP-2']['path'], str(minha_21))
        self.assertNotIn('brightness', blocos['DP-1'])
        self.assertNotIn('brightness', blocos['DP-2'])

        # Irmã 21:9 que é link simbólico é ignorada.
        minha_21.unlink()
        alvo = self.raiz / 'link-alvo.jpg'
        png(alvo)
        minha_21.symlink_to(alvo)
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotEqual(self.blocos_papeis()['DP-2']['path'], str(minha_21))

    def test_sem_nome_cor_sem_registro_e_aplicar_papel_idempotente(self):
        # Sem registro: instala SDDM com papel_inicial.
        self.assertEqual(self.tema(str(self.papel_inicial)).returncode, 0)
        self.instalar_sddm()
        kv = self.parse_kv(self.ler_sddm_conf())
        self.assertEqual(kv['fundo'], 'fundo.png')
        self.assertEqual(kv['papel_origem'], str(self.papel_inicial))

        # Sem estado.json: bloqueio cai no papel de parede em uso.
        (self.estado / 'tema/estado.json').unlink(missing_ok=True)
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.blocos_papeis()['DP-1']['path'], str(self.papel_inicial))

        # --aplicar-papel não regrava theme.conf.user quando o conteúdo não mudou.
        alvo_conf = self.sddm_dir / 'theme.conf.user'
        os.utime(alvo_conf, (1_700_000_000, 1_700_000_000))
        mtime_antes = alvo_conf.stat().st_mtime_ns
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(alvo_conf.stat().st_mtime_ns, mtime_antes)

        # Mudando ajuste, --aplicar-papel regrava.
        (self.config / 'jangada.conf').write_text(
            f'JANGADA_PAPEL={self.papel_inicial}\nJANGADA_PAPEL_AJUSTE=cor\n', encoding='utf-8',
        )
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.parse_kv(self.ler_sddm_conf())['ajuste'], 'cor')

        # IMAGEM diferente de papel_origem -> login só com cores + aviso, mantendo papel_origem.
        outra = self.raiz / 'outra-foto.png'
        png(outra, cor=(200, 100, 50))
        r = self.tema(str(outra))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('só com as cores', r.stderr)
        self.assertIn('jangada-sddm aplicar', r.stderr)
        kv = self.parse_kv(self.ler_sddm_conf())
        self.assertEqual(kv['fundo'], '')
        self.assertEqual(kv['papel_origem'], str(self.papel_inicial))

        # Voltando à imagem igual a papel_origem -> volta a usar fundo.png sem aviso.
        r = self.tema(str(self.papel_inicial))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn('jangada-sddm aplicar', r.stdout + r.stderr)
        self.assertEqual(self.parse_kv(self.ler_sddm_conf())['fundo'], 'fundo.png')

        # --cor sem JANGADA_PAPEL_BLOQUEIO -> bloqueio só com cor, login só com cores, sem aviso.
        r = self.tema('--cor', '#4f8fba')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn('jangada-sddm aplicar', r.stdout + r.stderr)
        self.assertEqual((self.config / 'hyprlock/papeis.conf').read_bytes(), b'')
        self.assertNotIn('path =', (self.config / 'hyprlock/hyprlock.conf').read_text(encoding='utf-8'))
        kv = self.parse_kv(self.ler_sddm_conf())
        self.assertEqual(kv['fundo'], '')
        self.assertEqual(kv['papel_origem'], str(self.papel_inicial))

    def test_sem_telas_e_sem_magick_mantem_bloqueio_e_brilho(self):
        # Sem telas listadas: papeis.conf vazio e hyprlock.conf com imagem e brilho.
        (self.raiz / 'telas.json').write_text('[]', encoding='utf-8')
        r = self.tema('paleta', 'tokyo-night')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.config / 'hyprlock/papeis.conf').read_bytes(), b'')
        hl = (self.config / 'hyprlock/hyprlock.conf').read_text(encoding='utf-8')
        self.assertIn('tokyo-night/rastros-de-luz.jpg', hl)
        self.assertIn('    brightness = 0.5\n}', hl)

        # Sem magick, com duas telas: usa a própria imagem em cada tela e mantém brilho.
        (self.raiz / 'telas.json').write_text(json.dumps(TELAS_DUAS), encoding='utf-8')
        (self.falsos / 'magick').unlink()
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        blocos = self.blocos_papeis()
        esperada = str(self.repo / 'temas/papeis-de-parede/tokyo-night/rastros-de-luz.jpg')
        self.assertEqual(blocos['DP-1']['path'], esperada)
        self.assertEqual(blocos['DP-2']['path'], esperada)
        self.assertEqual(blocos['DP-1'].get('brightness'), '0.5')
        self.assertEqual(blocos['DP-2'].get('brightness'), '0.5')

    def test_paleta_com_registro_quebrado_usa_tema_do_argumento(self):
        self.assertEqual(self.tema('paleta', 'crepusculo').returncode, 0)
        self.instalar_sddm()
        # Estraga estado.json trocando por link simbólico (gravação falha).
        alvo = self.raiz / 'estado-fora.json'
        alvo.write_text('intacto\n', encoding='utf-8')
        arq_est = self.estado / 'tema/estado.json'
        arq_est.unlink()
        arq_est.symlink_to(alvo)

        r = self.tema('paleta', 'tokyo-night')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('tema atual não registrado', r.stderr)
        self.assertEqual(alvo.read_text(encoding='utf-8'), 'intacto\n')
        # Bloqueio e login usaram tokyo-night (argumento), não o crepusculo antigo.
        self.assertEqual(
            self.blocos_papeis()['DP-1']['path'],
            str(self.repo / 'temas/papeis-de-parede/tokyo-night/rastros-de-luz.jpg'),
        )
        self.assertEqual(self.blocos_papeis()['DP-1'].get('brightness'), '0.5')
        self.assertEqual(self.parse_kv(self.ler_sddm_conf())['fundo'], 'fundos/tokyo-night.png')

    def test_tabela_invalida_recusada_em_proximo_e_paleta_mas_aplicar_papel_segue(self):
        self.assertEqual(self.tema('paleta', 'crepusculo').returncode, 0)
        self.instalar_sddm()
        tabela = self.repo / 'temas/temas.json'
        original = tabela.read_text(encoding='utf-8')
        base = json.loads(original)

        casos = [
            ('vazia', []),
            ('campo_desconhecido', [dict(base[0], extra=1)]),
            ('slug_invalido', [dict(base[0], slug='Crepusculo')]),
            ('slug_duplicado', [base[0], base[0]]),
            ('paleta_ausente', [dict(base[0], slug='inexistente')]),
            ('caminho_sobe', [dict(base[0], bloqueio='../temas.json')]),
            ('caminho_ausente', [dict(base[0], login='crepusculo/nao-existe.png')]),
            ('nome_cerquilha', [dict(base[0], nome='Tema #1')]),
            ('caminho_chaves', [dict(base[0], papel='crepusculo/{a}.png')]),
            ('brilho_booleano', [dict(base[0], brilho_bloqueio=True)]),
            ('brilho_baixo', [dict(base[0], brilho_bloqueio=0.05)]),
            ('brilho_alto', [dict(base[0], brilho_bloqueio=1.5)]),
        ]
        for nome, dados in casos:
            with self.subTest(caso=nome):
                tabela.write_text(json.dumps(dados), encoding='utf-8')
                conf_antes = self.ler_sddm_conf()
                r_prox = self.tema('proximo')
                self.assertNotEqual(r_prox.returncode, 0)
                r_pal = self.tema('paleta', 'crepusculo')
                self.assertNotEqual(r_pal.returncode, 0)
                self.assertEqual(self.ler_sddm_conf(), conf_antes)

        # Tabela como link simbólico também é recusada.
        alvo_tab = self.raiz / 'outra-tabela.json'
        alvo_tab.write_text(original, encoding='utf-8')
        tabela.unlink()
        tabela.symlink_to(alvo_tab)
        self.assertNotEqual(self.tema('proximo').returncode, 0)
        self.assertNotEqual(self.tema('paleta', 'crepusculo').returncode, 0)

        # Com tabela inválida, --aplicar-papel ainda aplica papel da área, avisa UMA vez e não mexe no login.
        conf_antes = self.ler_sddm_conf()
        swaybg_arq = self.raiz / 'swaybg.jsonl'
        swaybg_arq.unlink(missing_ok=True)
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_sddm_conf(), conf_antes)
        self.assertEqual(r.stderr.count(' !! '), 1, r.stderr)
        self.assertTrue(swaybg_arq.exists() and str(self.papel_inicial) in swaybg_arq.read_text(encoding='utf-8'))
        tabela.unlink()
        tabela.write_text(original, encoding='utf-8')

    def test_falhas_seguranca_login_sem_permissao_link_dois_vinculos_outro_dono_e_imagem(self):
        self.assertEqual(self.tema('paleta', 'crepusculo').returncode, 0)
        self.instalar_sddm()
        conf_arq = self.sddm_dir / 'theme.conf.user'

        # 1. Sem permissão de escrita + tema antigo sem fundos/: troca funciona e sai UM aviso só.
        shutil.rmtree(self.sddm_dir / 'fundos')
        conf_antes = conf_arq.read_text(encoding='utf-8')
        conf_arq.chmod(0o444)
        self.addCleanup(lambda: conf_arq.chmod(0o644) if conf_arq.exists() and not conf_arq.is_symlink() else None)
        r = self.tema('paleta', 'turquesa')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(conf_arq.read_text(encoding='utf-8'), conf_antes)
        self.assertEqual(r.stderr.count('jangada-sddm aplicar'), 1, r.stderr)
        conf_arq.chmod(0o644)
        self.instalar_sddm()

        # 2. theme.conf.user como link simbólico -> recusado sem gravar no alvo.
        alvo_fora = self.raiz / 'alvo-link.conf'
        alvo_fora.write_text('intacto\n', encoding='utf-8')
        conf_arq.unlink()
        conf_arq.symlink_to(alvo_fora)
        r = self.tema('paleta', 'lumon')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(alvo_fora.read_text(encoding='utf-8'), 'intacto\n')
        self.assertIn('jangada-sddm aplicar', r.stderr)
        self.instalar_sddm()

        # 3. Pasta no caminho como link simbólico -> recusada.
        sddm_real = self.raiz / 'sddm-real'
        shutil.move(str(self.sddm_dir), str(sddm_real))
        self.sddm_dir.symlink_to(sddm_real)
        conf_antes = (sddm_real / 'theme.conf.user').read_text(encoding='utf-8')
        r = self.tema('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((sddm_real / 'theme.conf.user').read_text(encoding='utf-8'), conf_antes)
        self.assertIn('jangada-sddm aplicar', r.stderr)
        self.sddm_dir.unlink()
        shutil.move(str(sddm_real), str(self.sddm_dir))

        # 4. Dois vínculos (hardlink) -> recusado sem truncar nem gravar.
        vinculo = self.raiz / 'segundo-vinculo.conf'
        os.link(conf_arq, vinculo)
        conf_antes = conf_arq.read_text(encoding='utf-8')
        r = self.tema('paleta', 'tokyo-night')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(conf_arq.read_text(encoding='utf-8'), conf_antes)
        self.assertEqual(vinculo.read_text(encoding='utf-8'), conf_antes)
        self.assertIn('mais de um vínculo', r.stderr)
        vinculo.unlink()

        # 5. Arquivo de outro dono (simulado no fstat) -> recusado sem truncar nem gravar.
        conf_antes = conf_arq.read_text(encoding='utf-8')
        ino = str(conf_arq.stat().st_ino)
        r = self.tema('paleta', 'turquesa', extra_env={'SIMULAR_OUTRO_DONO': '1', 'OUTRO_DONO_INO': ino})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(conf_arq.read_text(encoding='utf-8'), conf_antes)
        self.assertIn('outro dono', r.stderr)

        # 6. Imagem do tema atual faltando -> fundo vazio + aviso; status aponta ausente.
        (self.sddm_dir / 'fundos/lumon.jpg').unlink()
        r = self.tema('paleta', 'lumon')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.parse_kv(self.ler_sddm_conf())['fundo'], '')
        self.assertIn('jangada-sddm aplicar', r.stderr)
        st = self.sddm('status')
        self.assertIn('não acompanha', st.stderr)

        # 7. Imagem do tema atual diferente do repositório -> avisa; de outro tema não avisa.
        self.instalar_sddm()
        (self.sddm_dir / 'fundos/turquesa.jpg').write_bytes(b'bytes-antigos')
        # Aplicando crepusculo: compara só crepusculo, não turquesa -> sem aviso.
        r = self.tema('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn('jangada-sddm aplicar', r.stdout + r.stderr)
        # Aplicando turquesa: detecta diferença -> avisa.
        r = self.tema('paleta', 'turquesa')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('difere do repositório', r.stderr)
        self.assertIn('jangada-sddm aplicar', r.stderr)

    def test_sem_cores_validas_nao_apaga_login_e_sddm_usa_general(self):
        self.assertEqual(self.tema('paleta', 'crepusculo').returncode, 0)
        self.instalar_sddm()
        conf_antes = self.ler_sddm_conf()
        gerado = self.config / 'sddm/theme.conf.user'

        for cenario in ('ausente', 'sem_cor'):
            with self.subTest(cenario=cenario):
                if cenario == 'ausente':
                    gerado.unlink(missing_ok=True)
                else:
                    gerado.write_text('[General]\ncor_tela=invalido\n', encoding='utf-8')
                r = self.tema('--aplicar-papel')
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(self.ler_sddm_conf(), conf_antes)
                self.assertIn('sem cores válidas', r.stderr)

        # No jangada-sddm, sem cores válidas gera [General] com fundo, papel_origem e ajuste.
        t = self.sddm('testar')
        self.assertEqual(t.returncode, 0, t.stdout + t.stderr)
        greeter = json.loads((self.raiz / 'greeter.json').read_text(encoding='utf-8'))
        self.assertTrue(greeter['conf'].startswith('[General]\nfundo='))

    def test_trava_3_7_e_protecao_sudo_teste(self):
        # 1. Com HOME temporário e sem JANGADA_SDDM_TEMA_TESTE, nenhuma abertura em /usr/share/sddm acontece.
        registro_acesso = self.raiz / 'acesso-sddm-real'
        for args in (('paleta', 'crepusculo'), ('proximo',), ('--aplicar-papel',), ('--cor', '#4f8fba')):
            with self.subTest(args=args):
                r = self.tema(*args, sem_sddm_teste=True, extra_env={'AUDITAR_SDDM_REAL': '1'})
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertFalse(registro_acesso.exists(), f'tocou /usr/share/sddm em {args}')

        # 2. JANGADA_SDDM_TEMA_TESTE dentro do jangada.conf é ignorado (inclusive em proximo sob trava).
        self.instalar_sddm()
        conf_antes = self.ler_sddm_conf()
        (self.config / 'jangada.conf').write_text(
            f'JANGADA_PAPEL={self.papel_inicial}\nJANGADA_SDDM_TEMA_TESTE={self.sddm_dir}\n',
            encoding='utf-8',
        )
        r = self.tema('proximo', sem_sddm_teste=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_sddm_conf(), conf_antes)

        # 3. jangada-sddm aplicar com JANGADA_SDDM_TEMA_TESTE recusa destino fora da pasta do teste.
        r = self.sddm('aplicar', extra_env={'JANGADA_SDDM_TEMA_TESTE': '/tmp/fora-da-pasta-do-teste'})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('fora da pasta temporária', r.stderr)

        # 4. jangada-sddm aplicar com JANGADA_SDDM_TEMA_TESTE recusa sudo fora da pasta temporária.
        if Path('/usr/bin/sudo').exists():
            r = self.sddm('aplicar', extra_env={'PATH': '/usr/bin:' + str(self.falsos)})
            self.assertNotEqual(r.returncode, 0)

        # 5. Extensão não aceita em JANGADA_PAPEL -> sem fundo.* e com aviso.
        bmp = self.raiz / 'papel.bmp'
        bmp.write_bytes(b'BM')
        (self.config / 'jangada.conf').write_text(f'JANGADA_PAPEL={bmp}\n', encoding='utf-8')
        r = self.sddm('aplicar')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('extensão aceita', r.stderr)
        self.assertFalse((self.sddm_dir / 'fundo.bmp').exists())

        # 6. JANGADA_SIMULAR=1 não grava nada no login.
        conf_antes = self.ler_sddm_conf()
        r = self.tema('proximo', simular=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_sddm_conf(), conf_antes)

        # 7. JANGADA_SDDM_TEMA_TESTE fora de /tmp é recusado pelo jangada-tema.
        r = self.tema('--aplicar-papel', extra_env={'JANGADA_SDDM_TEMA_TESTE': '/etc/nao-existe'})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn('jangada-sddm aplicar', r.stderr)

    def test_tema_novo_so_por_dados_entra_no_ciclo_bloqueio_e_login(self):
        # Acrescenta "oceano" só por paleta, imagens e linha em temas.json, sem tocar em código.
        base_pal = json.loads((self.repo / 'default/paletas/lumon.json').read_text(encoding='utf-8'))
        base_pal['nome'] = 'oceano'
        base_pal['dark']['primary'] = '#66d9ef'
        (self.repo / 'default/paletas/oceano.json').write_text(json.dumps(base_pal, indent=2), encoding='utf-8')
        for nome_img in ('mar.png', 'abismo.jpg', 'farol.webp'):
            png(self.repo / 'temas/papeis-de-parede/oceano' / nome_img, cor=(20, 90, 140))

        tabela = self.repo / 'temas/temas.json'
        dados = json.loads(tabela.read_text(encoding='utf-8'))
        dados.append({
            'slug': 'oceano',
            'nome': 'Oceano',
            'papel': 'oceano/mar.png',
            'bloqueio': 'oceano/abismo.jpg',
            'login': 'oceano/farol.webp',
            'brilho_bloqueio': 0.7,
        })
        tabela.write_text(json.dumps(dados, indent=2), encoding='utf-8')

        self.instalar_sddm()
        self.assertTrue((self.sddm_dir / 'fundos/oceano.webp').is_file())

        # Percorre os 5 temas no ciclo até chegar em oceano.
        for esperado in ('crepusculo', 'turquesa', 'lumon', 'tokyo-night', 'oceano'):
            r = self.tema('proximo')
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            estado = json.loads((self.estado / 'tema/estado.json').read_text(encoding='utf-8'))
            self.assertEqual(estado['atual'], esperado)

        blocos = self.blocos_papeis()
        self.assertEqual(blocos['DP-1']['path'], str(self.repo / 'temas/papeis-de-parede/oceano/abismo.jpg'))
        self.assertEqual(blocos['DP-1'].get('brightness'), '0.7')
        kv = self.parse_kv(self.ler_sddm_conf())
        self.assertEqual(kv['fundo'], 'fundos/oceano.webp')
        self.assertEqual(kv['cor_destaque'].lower(), '#66d9ef')

    def test_main_qml_valida_fundo_ajuste_e_tamanho(self):
        qml = (RAIZ / 'temas/sddm/jangada/Main.qml').read_text(encoding='utf-8')
        # Confere que o regex de fundo aceita apenas fundo.EXT e fundos/SLUG.EXT.
        m = re.search(r'/\^([^/]+\\/)?(.+?)\$/\.test\(f\)', qml)
        self.assertIsNotNone(m, 'validação de config.fundo ausente no Main.qml')
        self.assertIn('readonly property bool temFigura: fundoSeguro !== ""', qml)
        self.assertNotIn('source: config.fundo', qml)
        self.assertIn('v >= 6 && v <= 48', qml)
        self.assertIn('a === "espelho" || a === "desfoque" || a === "cor" || a === "cobrir"', qml)
        # Exercita a mesma expressão regular do Main.qml contra entradas válidas e inválidas.
        padrao = re.compile(r'\A(?:fundo\.(?:png|jpg|jpeg|webp)|fundos/[a-z][a-z0-9_-]*\.(?:png|jpg|jpeg|webp))\Z')
        for valido in ('fundo.png', 'fundo.jpg', 'fundo.jpeg', 'fundo.webp',
                       'fundos/crepusculo.png', 'fundos/tokyo-night.png', 'fundos/oceano_2.webp'):
            self.assertRegex(valido, padrao)
        for invalido in ('', '/etc/passwd', '../fora.png', 'file:///etc/hosts',
                         'fundos/../x.png', 'fundos/A.png', 'fundos/x.svg', 'fundo.bmp'):
            self.assertNotRegex(invalido, padrao)


if __name__ == '__main__':
    unittest.main(verbosity=2)
PY
