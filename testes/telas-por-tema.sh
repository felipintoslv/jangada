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

PYTHON_SHIM = '''#!/usr/bin/env python3
import os, subprocess, sys

real = os.environ['PYTHON_REAL']
args = sys.argv[1:]
if '-' in args and (os.environ.get('SIMULAR_OUTRO_DONO') == '1' or os.environ.get('SIMULAR_CASA_PWD')):
    codigo = sys.stdin.read()
    ganchos = []
    if os.environ.get('SIMULAR_OUTRO_DONO') == '1':
        ganchos.append(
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
    if os.environ.get('SIMULAR_CASA_PWD'):
        ganchos.append(
            "import os as _os, pwd as _pwd\\n"
            "_getpwuid_orig = _pwd.getpwuid\\n"
            "_casa_falsa = _os.environ['SIMULAR_CASA_PWD']\\n"
            "def _getpwuid_falso(uid):\\n"
            "    pw = _getpwuid_orig(uid)\\n"
            "    class _Pw:\\n"
            "        def __getattr__(self, k): return getattr(pw, k)\\n"
            "        pw_dir = _casa_falsa\\n"
            "    return _Pw()\\n"
            "_pwd.getpwuid = _getpwuid_falso\\n"
        )
    r = subprocess.run([real, *args], input=''.join(ganchos) + codigo, text=True)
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
        self.comando('python3', PYTHON_SHIM.replace('#!/usr/bin/env python3', f'#!{self.python_real}', 1))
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
                     'SIMULAR_CASA_PWD', 'SIMULAR_OUTRO_DONO', 'OUTRO_DONO_INO'):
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
        arq.unlink(missing_ok=True)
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

    def arvore(self, pasta):
        return {
            str(p.relative_to(pasta)): ('link', os.readlink(p)) if p.is_symlink()
            else ('arquivo', p.read_bytes()) if p.is_file() else ('pasta',)
            for p in pasta.rglob('*')
        } if pasta.exists() else {}

    def tema_por_slug(self, slug):
        return next(t for t in self.temas if t['slug'] == slug)

    def arquivo_fundo_login(self, item):
        ext = item['login'].rsplit('.', 1)[1].lower()
        return f"{item['slug']}.{ext}"

    def test_repositorio_real_temas_json_valido_e_completo(self):
        tabela = RAIZ / 'temas/temas.json'
        self.assertFalse(tabela.is_symlink())
        dados = json.loads(tabela.read_text(encoding='utf-8'))
        self.assertIsInstance(dados, list)
        self.assertGreaterEqual(len(dados), 1)
        vistos = set()
        for item in dados:
            slug = item['slug']
            self.assertRegex(slug, r'\A[a-z][a-z0-9_-]*\Z')
            self.assertNotIn(slug, vistos)
            vistos.add(slug)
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

    def test_todos_temas_nas_duas_telas_brilho_e_21x9(self):
        primeiro = self.temas[0]
        r = self.tema('paleta', primeiro['slug'])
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

        # Percorre todos os temas da tabela até voltar ao primeiro.
        esperados = [*self.temas[1:], primeiro]
        for item in esperados:
            slug = item['slug']
            with self.subTest(tema=slug):
                r = self.tema('proximo')
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn('jangada-sddm aplicar', r.stdout + r.stderr)

                blocos = self.blocos_papeis()
                self.assertEqual(set(blocos), {'DP-1', 'DP-2'})
                bloq_16 = self.repo / 'temas/papeis-de-parede' / item['bloqueio']
                self.assertEqual(blocos['DP-1']['path'], str(bloq_16))
                bloq_21 = bloq_16.with_name(f'{bloq_16.stem}-21x9{bloq_16.suffix}')
                if bloq_21.is_file() and not bloq_21.is_symlink():
                    self.assertEqual(blocos['DP-2']['path'], str(bloq_21))
                if 'brilho_bloqueio' in item:
                    esperado_brilho = f"{float(item['brilho_bloqueio']):g}"
                    self.assertEqual(blocos['DP-1'].get('brightness'), esperado_brilho)
                    self.assertEqual(blocos['DP-2'].get('brightness'), esperado_brilho)
                    self.assertIn(f'    brightness = {esperado_brilho}\n}}', self.ler_papeis_hyprlock())
                else:
                    self.assertNotIn('brightness', blocos['DP-1'])
                    self.assertNotIn('brightness', blocos['DP-2'])

                # Login atualizado sem sudo, mantendo papel_origem.
                kv = self.parse_kv(self.ler_sddm_conf())
                self.assertEqual(kv['fundo'], f'fundos/{self.arquivo_fundo_login(item)}')
                self.assertEqual(kv['papel_origem'], str(self.papel_inicial))
                self.assertEqual(kv['ajuste'], 'espelho')
                paleta = json.loads((self.repo / f'default/paletas/{slug}.json').read_text(encoding='utf-8'))
                self.assertEqual(kv['cor_destaque'].lower(), paleta['dark']['primary'].lower())

        # testar mostra o tema atual sem alterar o sistema.
        t = self.sddm('testar')
        self.assertEqual(t.returncode, 0, t.stdout + t.stderr)
        greeter = json.loads((self.raiz / 'greeter.json').read_text(encoding='utf-8'))
        self.assertIn(f'fundo=fundos/{self.arquivo_fundo_login(primeiro)}\n', greeter['conf'])
        self.assertEqual(sorted(greeter['fundos']), sorted(self.arquivo_fundo_login(t) for t in self.temas))

    def test_precedencia_bloqueio_21x9_generico_e_sem_escurecer_usuario(self):
        com_brilho = next(t for t in self.temas if 'brilho_bloqueio' in t)
        brilho_esperado = f"{float(com_brilho['brilho_bloqueio']):g}"
        self.assertEqual(self.tema('paleta', com_brilho['slug']).returncode, 0)
        self.assertEqual(self.blocos_papeis()['DP-1'].get('brightness'), brilho_esperado)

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

        # Mudando ajuste, --aplicar-papel regrava; ajuste fora dos quatro valores cai em espelho.
        (self.config / 'jangada.conf').write_text(
            f'JANGADA_PAPEL={self.papel_inicial}\nJANGADA_PAPEL_AJUSTE=cor\n', encoding='utf-8',
        )
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.parse_kv(self.ler_sddm_conf())['ajuste'], 'cor')

        (self.config / 'jangada.conf').write_text(
            f'JANGADA_PAPEL={self.papel_inicial}\nJANGADA_PAPEL_AJUSTE=esticar\n', encoding='utf-8',
        )
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.parse_kv(self.ler_sddm_conf())['ajuste'], 'espelho')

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

    def test_sem_telas_copia_hyprlock_e_sem_magick_mantem_bloqueio_e_brilho(self):
        com_brilho = next(t for t in self.temas if 'brilho_bloqueio' in t)
        brilho_esp = f"{float(com_brilho['brilho_bloqueio']):g}"
        # Sem telas listadas: papeis.conf vazio e hyprlock.conf com imagem e brilho.
        (self.raiz / 'telas.json').write_text('[]', encoding='utf-8')
        r = self.tema('paleta', com_brilho['slug'])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.config / 'hyprlock/papeis.conf').read_bytes(), b'')
        hl_arq = self.config / 'hyprlock/hyprlock.conf'
        hl = hl_arq.read_text(encoding='utf-8')
        self.assertIn(com_brilho['bloqueio'], hl)
        self.assertIn(f'    brightness = {brilho_esp}\n}}', hl)

        # Em --aplicar-papel sem mudança, não cria cópia nova de hyprlock.conf.
        copias_antes = list((self.config / 'hyprlock').glob('hyprlock.conf.jangada-*.bak'))
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(list((self.config / 'hyprlock').glob('hyprlock.conf.jangada-*.bak')), copias_antes)

        # Em --aplicar-papel com mudança em hyprlock.conf, cria cópia de segurança antes de gravar.
        outra = self.raiz / 'bloqueio-usuario.png'
        png(outra, cor=(90, 90, 120))
        hl_antes = hl_arq.read_bytes()
        (self.config / 'jangada.conf').write_text(
            f'JANGADA_PAPEL={self.papel_inicial}\nJANGADA_PAPEL_BLOQUEIO={outra}\n', encoding='utf-8',
        )
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        copias_depois = list((self.config / 'hyprlock').glob('hyprlock.conf.jangada-*.bak'))
        self.assertTrue(any(c.read_bytes() == hl_antes for c in copias_depois))
        self.assertIn(f'path = {outra}', hl_arq.read_text(encoding='utf-8'))
        self.assertNotIn('brightness =', hl_arq.read_text(encoding='utf-8'))

        # Falha na cópia de segurança de hyprlock.conf vira aviso, mantém o arquivo e não derruba --aplicar-papel.
        self.comando('date', '#!/bin/sh\necho 20270102-120000\n')
        reserva_link = self.config / 'hyprlock/hyprlock.conf.jangada-20270102-120000.bak'
        reserva_link.unlink(missing_ok=True)
        reserva_link.symlink_to(self.raiz / 'alvo-inexistente')
        hl_protegido = hl_arq.read_bytes()
        (self.config / 'jangada.conf').write_text(f'JANGADA_PAPEL={self.papel_inicial}\n', encoding='utf-8')
        swaybg_arq = self.raiz / 'swaybg.jsonl'
        swaybg_arq.unlink(missing_ok=True)
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(hl_arq.read_bytes(), hl_protegido)
        self.assertIn('cópia de segurança', r.stderr)
        self.assertTrue(swaybg_arq.exists() and str(self.papel_inicial) in swaybg_arq.read_text(encoding='utf-8'))
        reserva_link.unlink()

        # Sem magick, com duas telas: usa a própria imagem em cada tela e mantém brilho.
        (self.raiz / 'telas.json').write_text(json.dumps(TELAS_DUAS), encoding='utf-8')
        (self.falsos / 'magick').unlink()
        r = self.tema('--aplicar-papel')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        blocos = self.blocos_papeis()
        esperada = str(self.repo / 'temas/papeis-de-parede' / com_brilho['bloqueio'])
        self.assertEqual(blocos['DP-1']['path'], esperada)
        self.assertEqual(blocos['DP-2']['path'], esperada)
        self.assertEqual(blocos['DP-1'].get('brightness'), brilho_esp)
        self.assertEqual(blocos['DP-2'].get('brightness'), brilho_esp)

    def test_paleta_com_registro_quebrado_usa_tema_do_argumento(self):
        com_brilho = next(t for t in self.temas if 'brilho_bloqueio' in t)
        outro = next(t for t in self.temas if t['slug'] != com_brilho['slug'])
        brilho_esp = f"{float(com_brilho['brilho_bloqueio']):g}"
        self.assertEqual(self.tema('paleta', outro['slug']).returncode, 0)
        self.instalar_sddm()
        # Estraga estado.json trocando por link simbólico (gravação falha).
        alvo = self.raiz / 'estado-fora.json'
        alvo.write_text('intacto\n', encoding='utf-8')
        arq_est = self.estado / 'tema/estado.json'
        arq_est.unlink()
        arq_est.symlink_to(alvo)

        r = self.tema('paleta', com_brilho['slug'])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('tema atual não registrado', r.stderr)
        self.assertEqual(alvo.read_text(encoding='utf-8'), 'intacto\n')
        # Bloqueio e login usam o tema passado por argumento, não o estado anterior.
        self.assertEqual(
            self.blocos_papeis()['DP-1']['path'],
            str(self.repo / 'temas/papeis-de-parede' / com_brilho['bloqueio']),
        )
        self.assertEqual(self.blocos_papeis()['DP-1'].get('brightness'), brilho_esp)
        self.assertEqual(
            self.parse_kv(self.ler_sddm_conf())['fundo'],
            f'fundos/{self.arquivo_fundo_login(com_brilho)}',
        )

    def test_tabela_invalida_recusada_sem_gravar_em_todos_modos_e_aplicar_papel_segue(self):
        primeiro = self.temas[0]
        self.assertEqual(self.tema('paleta', primeiro['slug']).returncode, 0)
        self.instalar_sddm()
        tabela = self.repo / 'temas/temas.json'
        original = tabela.read_text(encoding='utf-8')
        base = json.loads(original)
        foto_teste = self.raiz / 'foto-tabela-invalida.png'
        png(foto_teste, cor=(80, 120, 60))

        casos = [
            ('vazia', []),
            ('campo_desconhecido', [dict(base[0], extra=1)]),
            ('slug_invalido', [dict(base[0], slug='Invalido')]),
            ('slug_duplicado', [base[0], base[0]]),
            ('paleta_ausente', [dict(base[0], slug='inexistente')]),
            ('caminho_sobe', [dict(base[0], bloqueio='../temas.json')]),
            ('caminho_ausente', [dict(base[0], login=f"{primeiro['slug']}/nao-existe.png")]),
            ('nome_cerquilha', [dict(base[0], nome='Tema #1')]),
            ('caminho_chaves', [dict(base[0], papel=f"{primeiro['slug']}/{{a}}.png")]),
            ('brilho_booleano', [dict(base[0], brilho_bloqueio=True)]),
            ('brilho_baixo', [dict(base[0], brilho_bloqueio=0.05)]),
            ('brilho_alto', [dict(base[0], brilho_bloqueio=1.5)]),
        ]
        for nome, dados in casos:
            with self.subTest(caso=nome):
                tabela.write_text(json.dumps(dados), encoding='utf-8')
                cfg_antes = self.arvore(self.config)
                est_antes = self.arvore(self.estado)
                conf_antes = self.ler_sddm_conf()
                self.assertNotEqual(self.tema('proximo').returncode, 0)
                self.assertNotEqual(self.tema('paleta', primeiro['slug']).returncode, 0)
                self.assertNotEqual(self.tema(str(foto_teste)).returncode, 0)
                self.assertNotEqual(self.tema('--cor', '#4f8fba').returncode, 0)
                self.assertEqual(self.arvore(self.config), cfg_antes)
                self.assertEqual(self.arvore(self.estado), est_antes)
                self.assertEqual(self.ler_sddm_conf(), conf_antes)

        # Tabela como link simbólico também é recusada em todos esses modos sem gravar nada.
        alvo_tab = self.raiz / 'outra-tabela.json'
        alvo_tab.write_text(original, encoding='utf-8')
        tabela.unlink()
        tabela.symlink_to(alvo_tab)
        cfg_antes = self.arvore(self.config)
        est_antes = self.arvore(self.estado)
        self.assertNotEqual(self.tema('proximo').returncode, 0)
        self.assertNotEqual(self.tema('paleta', primeiro['slug']).returncode, 0)
        self.assertNotEqual(self.tema(str(foto_teste)).returncode, 0)
        self.assertNotEqual(self.tema('--cor', '#4f8fba').returncode, 0)
        self.assertEqual(self.arvore(self.config), cfg_antes)
        self.assertEqual(self.arvore(self.estado), est_antes)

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
        t0, t1, t2, t3 = self.temas[0], self.temas[1], self.temas[2], self.temas[3]
        self.assertEqual(self.tema('paleta', t0['slug']).returncode, 0)
        self.instalar_sddm()
        conf_arq = self.sddm_dir / 'theme.conf.user'

        # 1. Sem permissão de escrita e sem pasta fundos/: troca funciona e sai UM aviso só.
        shutil.rmtree(self.sddm_dir / 'fundos')
        conf_antes = conf_arq.read_text(encoding='utf-8')
        conf_arq.chmod(0o444)
        self.addCleanup(lambda: conf_arq.chmod(0o644) if conf_arq.exists() and not conf_arq.is_symlink() else None)
        r = self.tema('paleta', t1['slug'])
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
        r = self.tema('paleta', t2['slug'])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(alvo_fora.read_text(encoding='utf-8'), 'intacto\n')
        self.assertIn('jangada-sddm aplicar', r.stderr)
        self.instalar_sddm()

        # 3. Pasta no caminho como link simbólico -> recusada.
        sddm_real = self.raiz / 'sddm-real'
        shutil.move(str(self.sddm_dir), str(sddm_real))
        self.sddm_dir.symlink_to(sddm_real)
        conf_antes = (sddm_real / 'theme.conf.user').read_text(encoding='utf-8')
        r = self.tema('paleta', t0['slug'])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((sddm_real / 'theme.conf.user').read_text(encoding='utf-8'), conf_antes)
        self.assertIn('jangada-sddm aplicar', r.stderr)
        self.sddm_dir.unlink()
        shutil.move(str(sddm_real), str(self.sddm_dir))

        # 4. Dois vínculos (hardlink) -> recusado sem truncar nem gravar.
        vinculo = self.raiz / 'segundo-vinculo.conf'
        os.link(conf_arq, vinculo)
        conf_antes = conf_arq.read_text(encoding='utf-8')
        r = self.tema('paleta', t3['slug'])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(conf_arq.read_text(encoding='utf-8'), conf_antes)
        self.assertEqual(vinculo.read_text(encoding='utf-8'), conf_antes)
        self.assertIn('mais de um vínculo', r.stderr)
        vinculo.unlink()

        # 5. Arquivo de outro dono (simulado no fstat) -> recusado sem truncar nem gravar.
        conf_antes = conf_arq.read_text(encoding='utf-8')
        ino = str(conf_arq.stat().st_ino)
        r = self.tema('paleta', t1['slug'], extra_env={'SIMULAR_OUTRO_DONO': '1', 'OUTRO_DONO_INO': ino})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(conf_arq.read_text(encoding='utf-8'), conf_antes)
        self.assertIn('outro dono', r.stderr)

        # 6. Imagem do tema atual faltando -> fundo vazio + aviso; status aponta ausente.
        (self.sddm_dir / 'fundos' / self.arquivo_fundo_login(t2)).unlink()
        r = self.tema('paleta', t2['slug'])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.parse_kv(self.ler_sddm_conf())['fundo'], '')
        self.assertIn('jangada-sddm aplicar', r.stderr)
        st = self.sddm('status')
        self.assertIn('não acompanha', st.stderr)

        # 7. Imagem do tema atual diferente do repositório -> avisa; de outro tema não avisa.
        self.instalar_sddm()
        (self.sddm_dir / 'fundos' / self.arquivo_fundo_login(t1)).write_bytes(b'bytes-antigos')
        # Aplicando t0: compara só t0, não t1 -> sem aviso.
        r = self.tema('paleta', t0['slug'])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn('jangada-sddm aplicar', r.stdout + r.stderr)
        # Aplicando t1: detecta diferença -> avisa.
        r = self.tema('paleta', t1['slug'])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('difere do repositório', r.stderr)
        self.assertIn('jangada-sddm aplicar', r.stderr)

    def test_sem_cores_validas_nao_apaga_login_e_sddm_usa_general(self):
        self.assertEqual(self.tema('paleta', self.temas[0]['slug']).returncode, 0)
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

    def test_trava_caminho_real_e_protecao_sudo_teste(self):
        t0, t1, t2 = self.temas[0], self.temas[1], self.temas[2]
        # 1. Na cópia do ensaio, troca SDDM_REAL por uma pasta do ensaio com tema instalado.
        sddm_real_sim = self.raiz / 'sddm-real-simulado'
        self.assertEqual(self.tema('paleta', t0['slug']).returncode, 0)
        r_inst = self.sddm('aplicar', extra_env={'JANGADA_SDDM_TEMA_TESTE': str(sddm_real_sim)})
        self.assertEqual(r_inst.returncode, 0, r_inst.stdout + r_inst.stderr)
        conf_real_sim = sddm_real_sim / 'theme.conf.user'
        conf_real_antes = conf_real_sim.read_text(encoding='utf-8')

        tema_script = self.repo / 'bin/jangada-tema'
        src_original = tema_script.read_text(encoding='utf-8')
        marcador_real = "SDDM_REAL = '/usr/share/sddm/themes/jangada'"
        self.assertIn(marcador_real, src_original)
        tema_script.write_text(
            src_original.replace(marcador_real, f'SDDM_REAL = {str(sddm_real_sim)!r}', 1),
            encoding='utf-8',
        )
        casa_pwd = self.raiz / 'casa-pwd'
        cfg_padrao = casa_pwd / '.config/jangada'
        shutil.copytree(self.config, cfg_padrao)
        try:
            # 1a. Trava de HOME (isolada): JANGADA_CONFIG bate com pwd, mas HOME difere -> não grava.
            for args in (('paleta', t1['slug']), ('proximo',), ('--aplicar-papel',), ('--cor', '#4f8fba')):
                with self.subTest(trava='home', args=args):
                    r = self.tema(
                        *args,
                        sem_sddm_teste=True,
                        extra_env={
                            'XDG_CONFIG_HOME': str(casa_pwd / '.config'),
                            'SIMULAR_CASA_PWD': str(casa_pwd),
                        },
                    )
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    self.assertEqual(conf_real_sim.read_text(encoding='utf-8'), conf_real_antes)

            # 1b. Trava de JANGADA_CONFIG (isolada): HOME igual a pwd, mas XDG_CONFIG_HOME em outro lugar -> não grava.
            for args in (('paleta', t2['slug']), ('proximo',), ('--aplicar-papel',), ('--cor', '#4f8fba')):
                with self.subTest(trava='config', args=args):
                    r = self.tema(
                        *args,
                        sem_sddm_teste=True,
                        extra_env={'HOME': str(casa_pwd), 'SIMULAR_CASA_PWD': str(casa_pwd)},
                    )
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    self.assertEqual(conf_real_sim.read_text(encoding='utf-8'), conf_real_antes)

            # 1c. Controle positivo: HOME igual a pwd e JANGADA_CONFIG padrão -> grava no caminho real.
            r = self.tema(
                'paleta', t2['slug'],
                sem_sddm_teste=True,
                extra_env={
                    'HOME': str(casa_pwd),
                    'XDG_CONFIG_HOME': str(casa_pwd / '.config'),
                    'SIMULAR_CASA_PWD': str(casa_pwd),
                },
            )
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            kv_real = self.parse_kv(conf_real_sim.read_text(encoding='utf-8'))
            self.assertEqual(kv_real['fundo'], f'fundos/{self.arquivo_fundo_login(t2)}')
            pal_t2 = json.loads((self.repo / f"default/paletas/{t2['slug']}.json").read_text(encoding='utf-8'))
            self.assertEqual(kv_real['cor_destaque'].lower(), pal_t2['dark']['primary'].lower())
        finally:
            tema_script.write_text(src_original, encoding='utf-8')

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

        # 4. jangada-sddm aplicar com sudo falso em outra pasta temporária recusa sem chamar sudo.
        with tempfile.TemporaryDirectory(prefix='jangada-sudo-fora-') as outra_pasta:
            outra = Path(outra_pasta).resolve()
            reg_sudo = outra / 'chamadas.log'
            sudo_fora = outra / 'sudo'
            sudo_fora.write_text(
                f'#!/bin/sh\nprintf "%s\\n" "$*" >>"{reg_sudo}"\nexit 99\n',
                encoding='utf-8',
            )
            sudo_fora.chmod(0o755)
            r = self.sddm('aplicar', extra_env={'PATH': str(outra) + ':' + str(self.falsos)})
            self.assertNotEqual(r.returncode, 0)
            self.assertIn('fora da pasta temporária', r.stderr)
            self.assertFalse(reg_sudo.exists(), 'sudo falso de fora não deve ser chamado')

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

        # 7. JANGADA_SDDM_TEMA_TESTE fora de TMPDIR não grava no tema mesmo existindo e sendo gravável.
        outro_tmp = self.raiz / 'outro-tmp'
        outro_tmp.mkdir()
        conf_antes = self.ler_sddm_conf()
        r = self.tema('paleta', t2['slug'], extra_env={'TMPDIR': str(outro_tmp)})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_sddm_conf(), conf_antes)

    def test_tema_novo_so_por_dados_entra_no_ciclo_bloqueio_e_login(self):
        # Escolhe um slug ausente da tabela para não colidir com temas reais futuros.
        tabela = self.repo / 'temas/temas.json'
        dados = json.loads(tabela.read_text(encoding='utf-8'))
        existentes = {t['slug'] for t in dados}
        slug_novo = 'tema-de-ensaio'
        n = 2
        while slug_novo in existentes:
            slug_novo = f'tema-de-ensaio-{n}'
            n += 1

        base_pal = json.loads((self.repo / f"default/paletas/{self.temas[0]['slug']}.json").read_text(encoding='utf-8'))
        base_pal['nome'] = slug_novo
        base_pal['dark']['primary'] = '#66d9ef'
        (self.repo / f'default/paletas/{slug_novo}.json').write_text(json.dumps(base_pal, indent=2), encoding='utf-8')
        for nome_img in ('mar.png', 'abismo.jpg', 'farol.webp'):
            png(self.repo / 'temas/papeis-de-parede' / slug_novo / nome_img, cor=(20, 90, 140))

        dados.append({
            'slug': slug_novo,
            'nome': 'Tema de Ensaio',
            'papel': f'{slug_novo}/mar.png',
            'bloqueio': f'{slug_novo}/abismo.jpg',
            'login': f'{slug_novo}/farol.webp',
            'brilho_bloqueio': 0.7,
        })
        tabela.write_text(json.dumps(dados, indent=2), encoding='utf-8')

        self.instalar_sddm()
        self.assertTrue((self.sddm_dir / f'fundos/{slug_novo}.webp').is_file())

        # Percorre todos os temas da tabela (incluindo o novo) no ciclo.
        for esperado in [t['slug'] for t in dados]:
            r = self.tema('proximo')
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            estado = json.loads((self.estado / 'tema/estado.json').read_text(encoding='utf-8'))
            self.assertEqual(estado['atual'], esperado)

        blocos = self.blocos_papeis()
        self.assertEqual(blocos['DP-1']['path'], str(self.repo / f'temas/papeis-de-parede/{slug_novo}/abismo.jpg'))
        self.assertEqual(blocos['DP-1'].get('brightness'), '0.7')
        kv = self.parse_kv(self.ler_sddm_conf())
        self.assertEqual(kv['fundo'], f'fundos/{slug_novo}.webp')
        self.assertEqual(kv['cor_destaque'].lower(), '#66d9ef')

    def test_main_qml_valida_fundo_ajuste_e_tamanho(self):
        qml = (RAIZ / 'temas/sddm/jangada/Main.qml').read_text(encoding='utf-8')
        # Extrai a expressão regular de config.fundo diretamente do Main.qml e a exercita.
        bloco_fundo = re.search(r'readonly property string fundoSeguro:\s*\{([^}]+)\}', qml, flags=re.S)
        self.assertIsNotNone(bloco_fundo, 'propriedade fundoSeguro ausente no Main.qml')
        m_re = re.search(r'return\s+/(.+?)/([a-z]*)\.test\(f\)\s*\?\s*f\s*:\s*""', bloco_fundo.group(1))
        self.assertIsNotNone(m_re, 'expressão regular de fundoSeguro ausente no Main.qml')
        bruto, flags = m_re.group(1), m_re.group(2)
        self.assertEqual(flags, '', f'flags inesperadas na expressão do QML: {flags!r}')
        self.assertTrue(bruto.startswith('^') and bruto.endswith('$'), f'expressão sem âncoras: {bruto!r}')
        padrao = re.compile(r'\A' + bruto[1:-1].replace(r'\/', '/') + r'\Z', re.ASCII)
        for valido in ('fundo.png', 'fundo.jpg', 'fundo.jpeg', 'fundo.webp',
                       'fundos/crepusculo.png', 'fundos/tokyo-night.png', 'fundos/oceano_2.webp'):
            self.assertRegex(valido, padrao, f'Main.qml deveria aceitar {valido!r}')
        for invalido in ('', '/etc/passwd', '../fora.png', 'file:///etc/hosts', 'fundos/../x.png',
                         'fundos/A.png', 'fundos/x.svg', 'fundo.bmp', 'fundo.png\n', 'fundos/a/b.png',
                         'fundos/.png', 'fundos/1abc.png'):
            self.assertNotRegex(invalido, padrao, f'Main.qml deveria recusar {invalido!r}')

        self.assertIn('readonly property bool temFigura: fundoSeguro !== ""', qml)
        self.assertNotIn('source: config.fundo', qml)
        # Toda Image do fundo usa fundoSeguro.
        fontes = re.findall(r'source:\s*([^\n]+)', qml)
        self.assertGreaterEqual(len(fontes), 3)
        self.assertTrue(all(f.strip() == 'fundoSeguro' for f in fontes), f'fontes inesperadas: {fontes}')

        # Extrai os valores aceitos de ajuste diretamente do Main.qml.
        bloco_ajuste = re.search(r'readonly property string ajuste:\s*\{([^}]+)\}', qml, flags=re.S)
        self.assertIsNotNone(bloco_ajuste, 'propriedade ajuste ausente no Main.qml')
        aceitos_ajuste = re.findall(r'a\s*===\s*"([^"]+)"', bloco_ajuste.group(1))
        self.assertEqual(set(aceitos_ajuste), {'espelho', 'desfoque', 'cor', 'cobrir'})
        self.assertIn('? a : "espelho"', bloco_ajuste.group(1))

        # Extrai limites e reserva de tamanho diretamente do Main.qml.
        bloco_tam = re.search(r'readonly property real tamanhoBase:\s*\{([^}]+)\}', qml, flags=re.S)
        self.assertIsNotNone(bloco_tam, 'propriedade tamanhoBase ausente no Main.qml')
        m_tam = re.search(
            r'isFinite\(v\)\s*&&\s*v\s*>=\s*(\d+)\s*&&\s*v\s*<=\s*(\d+)\)\s*\?\s*v\s*:\s*(\d+)',
            bloco_tam.group(1),
        )
        self.assertIsNotNone(m_tam, 'validação de faixa de tamanho ausente no Main.qml')
        t_min, t_max, t_pad = map(int, m_tam.groups())
        self.assertEqual((t_min, t_max, t_pad), (6, 48, 12))


if __name__ == '__main__':
    unittest.main(verbosity=2)
PY
