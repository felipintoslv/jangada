#!/usr/bin/env bash
# Testa o ciclo de temas (jangada-tema proximo), o registro de estado, a trava
# contra toques simultâneos e a notificação com comandos externos falsos.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -I - "$PWD" <<'PY'
import json
import os
from pathlib import Path
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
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
TEMAS = json.loads((RAIZ / 'temas/temas.json').read_text(encoding='utf-8'))
ORDEM = tuple(
    (t['slug'], t['nome'], 'temas/papeis-de-parede/' + t['papel'],
     'temas/papeis-de-parede/' + t['bloqueio'], t.get('brilho_bloqueio'))
    for t in TEMAS
)


def png(caminho):
    def bloco(tipo, dados):
        return struct.pack('!I', len(dados)) + tipo + dados + struct.pack('!I', zlib.crc32(tipo + dados))
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(
        b'\x89PNG\r\n\x1a\n'
        + bloco(b'IHDR', struct.pack('!IIBBBBB', 32, 32, 8, 2, 0, 0, 0))
        + bloco(b'IDAT', zlib.compress((b'\0' + bytes((79, 143, 186)) * 32) * 32))
        + bloco(b'IEND', b'')
    )


MATUGEN_FALSO = '''#!/usr/bin/env python3
import json, os, pathlib, re, sys, time, tomllib

raiz = pathlib.Path(os.environ['ENSAIO']).resolve()
args = sys.argv[1:]
with (raiz / 'matugen.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps(args) + '\\n')

inicio = os.environ.get('TRAVA_INICIO')
liberar = os.environ.get('TRAVA_LIBERAR')
if inicio:
    pathlib.Path(inicio).write_text('dentro\\n', encoding='utf-8')
if liberar:
    limite = time.monotonic() + 10.0
    while not pathlib.Path(liberar).exists() and time.monotonic() < limite:
        time.sleep(0.02)

if os.environ.get('FALHA') == 'matugen':
    sys.stderr.write('matugen: falha simulada\\n')
    sys.exit(2)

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
    if os.environ.get('FALHA') == 'contraste' and nome == 'fichas':
        fichas = json.loads(texto)
        fichas['dark']['texto_suave'] = fichas['dark']['superficie_elevada']
        saida.write_text(json.dumps(fichas, indent=2) + '\\n', encoding='utf-8')
    if os.environ.get('FALHA') == 'ausente' and nome == 'sddm':
        saida.unlink()
    if os.environ.get('FALHA') == 'marcador' and nome == 'ghostty':
        saida.write_text(texto + '{{colors.ausente.default.hex}}\\n', encoding='utf-8')
'''

SWAYBG_FALSO = '''#!/usr/bin/env python3
import json, os, pathlib, subprocess, sys
raiz = pathlib.Path(os.environ['ENSAIO']).resolve()
with (raiz / 'swaybg.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps(sys.argv[1:]) + '\\n')
if pathlib.Path('/proc/self/fd/9').exists():
    (raiz / 'fd9-vazado').write_text('swaybg\\n', encoding='utf-8')
if os.environ.get('SWAYBG_SEGURAR') == '1':
    p = subprocess.Popen(['sleep', '30'], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=False)
    (raiz / 'swaybg.pid').write_text(str(p.pid), encoding='utf-8')
'''

NOTIFY_FALSO = '''#!/usr/bin/env python3
import json, os, pathlib, sys
raiz = pathlib.Path(os.environ['ENSAIO']).resolve()
with (raiz / 'notificacoes.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps(sys.argv[1:], ensure_ascii=False) + '\\n')
'''


class TemaCiclo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='jangada-tema-ciclo-')
        self.addCleanup(self.limpar_processos)
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name).resolve()
        self.repo = self.raiz / 'produto'
        self.config = self.raiz / 'config/jangada'
        self.estado = self.raiz / 'estado/jangada'
        for pasta in ('bin', 'install', 'default', 'temas'):
            (self.repo / pasta).mkdir(parents=True, exist_ok=True)
        for nome in ('jangada-tema', 'jangada-shell-config', 'jangada-vidro'):
            shutil.copy2(RAIZ / 'bin' / nome, self.repo / 'bin' / nome)
        shutil.copy2(RAIZ / 'install/lib.sh', self.repo / 'install/lib.sh')
        for nome in ('visual', 'paletas'):
            shutil.copytree(RAIZ / 'default' / nome, self.repo / 'default' / nome)
        shutil.copytree(RAIZ / 'default/matugen', self.repo / 'temas/matugen')
        (self.repo / 'default/matugen').symlink_to('../temas/matugen', target_is_directory=True)
        shutil.copytree(RAIZ / 'default/waybar', self.repo / 'waybar')
        (self.repo / 'bin/jangada-interface-processos').write_text(AJUDANTE, encoding='utf-8')
        shutil.copy2(RAIZ / 'temas/temas.json', self.repo / 'temas/temas.json')
        for item in TEMAS:
            for campo in ('papel', 'bloqueio', 'login'):
                png(self.repo / 'temas/papeis-de-parede' / item[campo])
        self.falsos = self.raiz / 'falsos'
        self.falsos.mkdir()
        # PATH fechado: só utilitários básicos e os comandos externos falsos.
        for util in (
            'bash', 'sh', 'env', 'python3', 'mktemp', 'cp', 'ln', 'mv',
            'rm', 'mkdir', 'dirname', 'chmod', 'stat', 'cmp', 'date', 'sed',
            'grep', 'jq', 'realpath', 'sha1sum', 'cut', 'head', 'sleep', 'cat',
        ):
            real = shutil.which(util)
            if real:
                (self.falsos / util).symlink_to(real)
        flock_real = shutil.which('flock')
        self.assertIsNotNone(flock_real, 'flock ausente')
        self.comando('flock', f'''#!/bin/sh
if [ -n "${{FLOCK_INICIO:-}}" ]; then
  printf 'esperando\\n' >"$FLOCK_INICIO"
fi
if [ -n "${{FLOCK_LIBERAR:-}}" ]; then
  i=0
  while [ ! -e "$FLOCK_LIBERAR" ] && [ "$i" -lt 500 ]; do
    sleep 0.02
    i=$((i + 1))
  done
fi
exec {flock_real} "$@"
''')
        self.comando('matugen', MATUGEN_FALSO)
        self.comando('swaybg', SWAYBG_FALSO)
        self.comando('notify-send', NOTIFY_FALSO)
        self.comando('hyprctl', '''#!/bin/sh
if [ -e /proc/$$/fd/9 ]; then echo hyprctl >>"$ENSAIO/fd9-vazado"; fi
if [ "$1" = monitors ]; then echo '[]'; else echo "hyprctl $*" >>"$ENSAIO/recargas"; fi
''')
        self.comando('magick', '''#!/bin/sh
[ "$1" = identify ] || exit 12
case "$*" in *-format*) echo '32 32';; esac
''')
        self.comando('setsid', '''#!/bin/sh
[ "$1" = -f ] && shift
exec "$@"
''')
        for nome in ('pgrep', 'busctl', 'makoctl', 'jangada-gancho'):
            self.comando(nome, '#!/bin/sh\nprintf "%s %s\\n" "' + nome + '" "$*" >>"$ENSAIO/recargas"\n')
        self.ambiente = dict(
            os.environ,
            HOME=str(self.raiz / 'casa'),
            XDG_CONFIG_HOME=str(self.config.parent),
            XDG_STATE_HOME=str(self.estado.parent),
            XDG_CACHE_HOME=str(self.raiz / 'cache'),
            JANGADA_PATH=str(self.repo),
            ENSAIO=str(self.raiz),
            PATH=str(self.falsos),
            HYPRLAND_INSTANCE_SIGNATURE='ensaio-confinado',
            WAYLAND_DISPLAY='ensaio-inexistente',
            JANGADA_SIMULAR='0',
            PYTHONDONTWRITEBYTECODE='1',
        )
        for nome in ('JANGADA_PAPEL', 'JANGADA_PAPEL_BLOQUEIO', 'JANGADA_INTERFACE',
                     'JANGADA_CONFIG', 'JANGADA_ESTADO', 'FALHA', 'TRAVA_INICIO',
                     'TRAVA_LIBERAR', 'FLOCK_INICIO', 'FLOCK_LIBERAR', 'SWAYBG_SEGURAR'):
            self.ambiente.pop(nome, None)
        self.papel_inicial = self.raiz / 'inicial.png'
        png(self.papel_inicial)
        self.inicializar()

    def limpar_processos(self):
        arq = self.raiz / 'swaybg.pid'
        if arq.exists():
            try:
                os.kill(int(arq.read_text(encoding='utf-8').strip()), signal.SIGTERM)
            except (OSError, ValueError):
                pass

    def comando(self, nome, texto):
        arquivo = self.falsos / nome
        arquivo.write_text(texto, encoding='utf-8')
        arquivo.chmod(0o755)

    def inicializar(self):
        for relativo in DESTINOS:
            arquivo = self.config / relativo
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            arquivo.write_text('pessoal: ' + relativo + '\n', encoding='utf-8')
        (self.config / 'jangada.conf').write_text(f'JANGADA_PAPEL={self.papel_inicial}\n', encoding='utf-8')

    def arvore(self, pasta):
        return {
            str(p.relative_to(pasta)): ('link', os.readlink(p)) if p.is_symlink()
            else ('arquivo', p.read_bytes()) if p.is_file() else ('pasta',)
            for p in pasta.rglob('*')
        } if pasta.exists() else {}

    def conferir_isolamento(self):
        self.config.resolve().relative_to(self.raiz)
        self.estado.resolve().relative_to(self.raiz)
        self.assertEqual(self.ambiente['PATH'], str(self.falsos))
        for nome in ('matugen', 'swaybg', 'hyprctl', 'notify-send', 'magick',
                     'setsid', 'pgrep', 'makoctl', 'busctl', 'jangada-gancho'):
            self.assertEqual(shutil.which(nome, path=self.ambiente['PATH']), str(self.falsos / nome))

    def executar(self, *args, extra_env=None, simular=False, cwd=None):
        self.conferir_isolamento()
        env = dict(self.ambiente, JANGADA_SIMULAR='1' if simular else '0')
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [str(self.repo / 'bin/jangada-tema'), *args],
            env=env, cwd=cwd or self.raiz, capture_output=True, text=True,
            stdin=subprocess.DEVNULL, timeout=40,
        )

    def ler_jsonl(self, nome):
        arq = self.raiz / nome
        if not arq.exists():
            return []
        return [json.loads(l) for l in arq.read_text(encoding='utf-8').splitlines() if l.strip()]

    def ler_estado(self):
        return json.loads((self.estado / 'tema/estado.json').read_text(encoding='utf-8'))

    def papel_conf(self):
        for linha in (self.config / 'jangada.conf').read_text(encoding='utf-8').splitlines():
            if linha.startswith('JANGADA_PAPEL='):
                return linha.split('=', 1)[1]
        return ''

    def test_ciclo_ordem_fixa_papeis_notificacao_e_volta_ao_comeco(self):
        esperados = [*ORDEM, ORDEM[0]]
        for idx, (slug, rotulo, rel_papel, rel_bloq, brilho) in enumerate(esperados):
            with self.subTest(passo=idx, tema=slug):
                r = self.executar('proximo')
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn('jangada-sddm aplicar', r.stdout + r.stderr)
                papel_esperado = str(self.repo / rel_papel)
                bloq_esperado = str(self.repo / rel_bloq)
                # Sem telas listadas, o fundo geral do hyprlock.conf usa o bloqueio do tema.
                hyprlock = (self.config / 'hyprlock/hyprlock.conf').read_text(encoding='utf-8')
                self.assertIn(f'path = {bloq_esperado}', hyprlock)
                if brilho is not None:
                    self.assertIn(f'brightness = {float(brilho):g}', hyprlock)
                else:
                    self.assertNotIn('brightness =', hyprlock)
                # Cores da paleta aplicada, sem recalcular pela imagem.
                paleta = json.loads((self.repo / f'default/paletas/{slug}.json').read_text(encoding='utf-8'))
                fichas = json.loads((self.config / 'fichas.json').read_text(encoding='utf-8'))
                self.assertEqual(fichas['dark']['primaria'].lower(), paleta['dark']['primary'].lower())
                # swaybg recebeu o papel novo.
                chamadas_swaybg = self.ler_jsonl('swaybg.jsonl')
                self.assertEqual(chamadas_swaybg[-1], ['-o', '*', '-i', papel_esperado, '-m', 'fill'])
                # jangada.conf atualizado e com cópia de segurança anterior.
                self.assertEqual(self.papel_conf(), papel_esperado)
                self.assertTrue(list(self.config.glob('jangada.conf.jangada-*.bak')))
                # Notificação substitui a anterior com a hint do mako.
                avisos = self.ler_jsonl('notificacoes.jsonl')
                self.assertEqual(avisos[-1], [
                    '-a', 'jangada',
                    '-h', 'string:x-canonical-private-synchronous:jangada-tema',
                    '--', 'Tema', rotulo,
                ])
                # Registro atualizado.
                estado = self.ler_estado()
                self.assertEqual(estado['atual'], slug)
                self.assertEqual(estado['ultimo_nomeado'], slug)
        # Nenhuma chamada ao matugen usou modo image; todas foram modo json.
        chamadas_matugen = self.ler_jsonl('matugen.jsonl')
        self.assertEqual(len(chamadas_matugen), len(ORDEM) + 1)
        self.assertTrue(all('json' in c and 'image' not in c for c in chamadas_matugen))
        # Sem pastas temporárias sobrando.
        restantes = sorted(p.name for p in (self.estado / 'tema').iterdir())
        self.assertEqual(restantes, ['estado.json', 'troca.lock'])

    def test_argumento_proximo_vs_caminho_e_uso_invalido(self):
        primeiro = ORDEM[0][0]
        arq = self.raiz / 'proximo'
        png(arq)
        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_estado()['atual'], primeiro)
        # Com ./proximo é tratado como imagem.
        r = self.executar('./proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        chamadas = self.ler_jsonl('matugen.jsonl')
        self.assertEqual(chamadas[-1][:2], ['image', str(arq)])
        self.assertEqual(self.ler_estado()['atual'], '')
        self.assertEqual(self.ler_estado()['ultimo_nomeado'], primeiro)
        # Argumento extra em proximo falha.
        r = self.executar('proximo', 'extra')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('uso: jangada-tema proximo', r.stderr)

    def test_papel_lembrado_por_tema_inclusive_via_imagem_e_sem_nome_inicial(self):
        primeiro, segundo = ORDEM[0][0], ORDEM[1][0]
        # Sem tema nomeado no registro: escolher imagem não grava papel sob nenhum tema.
        foto_inicial = self.raiz / 'antes-de-tema.png'
        png(foto_inicial)
        r = self.executar(str(foto_inicial))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_estado(), {'versao': 1, 'atual': '', 'ultimo_nomeado': '', 'papeis': {}})

        # Primeiro ciclo começa pelo primeiro tema da tabela sem salvar foto_inicial em papeis.
        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_estado(), {
            'versao': 1, 'atual': primeiro, 'ultimo_nomeado': primeiro, 'papeis': {},
        })

        # Dono escolhe papel próprio via IMAGEM estando no primeiro tema.
        foto_primeiro = self.raiz / 'meu-primeiro.png'
        png(foto_primeiro)
        r = self.executar(str(foto_primeiro))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_estado()['atual'], '')
        self.assertEqual(self.ler_estado()['ultimo_nomeado'], primeiro)
        self.assertEqual(self.papel_conf(), str(foto_primeiro))

        # Próximo toque sai do primeiro tema e guarda foto_primeiro para ele.
        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        estado = self.ler_estado()
        self.assertEqual(estado['atual'], segundo)
        self.assertEqual(estado['papeis'].get(primeiro), str(foto_primeiro))

        # Completa a volta até retornar ao primeiro tema.
        for esperado in [t[0] for t in ORDEM[2:]] + [primeiro]:
            r = self.executar('proximo')
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(self.ler_estado()['atual'], esperado)

        # Ao voltar ao primeiro tema, aplicou foto_primeiro na área de trabalho e o bloqueio do tema no hyprlock.
        self.assertEqual(self.papel_conf(), str(foto_primeiro))
        self.assertEqual(self.ler_jsonl('swaybg.jsonl')[-1], ['-o', '*', '-i', str(foto_primeiro), '-m', 'fill'])
        self.assertIn(f'path = {self.repo / ORDEM[0][3]}',
                      (self.config / 'hyprlock/hyprlock.conf').read_text(encoding='utf-8'))

    def test_paleta_e_cor_atualizam_registro_e_preservam_comportamento(self):
        base = ORDEM[2][0]
        seguinte = ORDEM[3 % len(ORDEM)][0]
        r = self.executar('paleta', base)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_estado()['atual'], base)
        self.assertEqual(self.ler_estado()['ultimo_nomeado'], base)
        self.assertEqual(self.papel_conf(), str(self.papel_inicial))
        self.assertEqual(self.ler_jsonl('swaybg.jsonl'), [])

        r = self.executar('--cor', '#4f8fba')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_estado()['atual'], '')
        self.assertEqual(self.ler_estado()['ultimo_nomeado'], base)

        # Próximo toque segue do último tema nomeado.
        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_estado()['atual'], seguinte)
        self.assertEqual(self.ler_estado()['papeis'].get(base), str(self.papel_inicial))

    def test_papel_apagado_ou_ilegivel_volta_ao_padrao(self):
        primeiro, segundo, ultimo = ORDEM[0][0], ORDEM[1][0], ORDEM[-1][0]
        apagado = self.raiz / 'apagado.png'
        ilegivel = self.raiz / 'ilegivel.png'
        png(apagado)
        png(ilegivel)
        ilegivel.chmod(0o000)
        self.addCleanup(lambda: ilegivel.chmod(0o644) if ilegivel.exists() else None)
        apagado.unlink()

        (self.estado / 'tema').mkdir(parents=True, exist_ok=True)
        (self.estado / 'tema/estado.json').write_text(json.dumps({
            'versao': 1,
            'atual': ultimo,
            'ultimo_nomeado': ultimo,
            'papeis': {
                primeiro: str(apagado),
                segundo: str(ilegivel),
            },
        }), encoding='utf-8')

        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.papel_conf(), str(self.repo / ORDEM[0][2]))

        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.papel_conf(), str(self.repo / ORDEM[1][2]))

    def test_registro_adulterado_e_caminhos_invalidos_ignorados(self):
        primeiro, segundo, terceiro, ultimo = ORDEM[0][0], ORDEM[1][0], ORDEM[2][0], ORDEM[-1][0]
        pasta = self.estado / 'tema'
        pasta.mkdir(parents=True, exist_ok=True)
        arq = pasta / 'estado.json'

        # 1. JSON corrompido -> recomeça pelo primeiro.
        arq.write_text('{json-invalido', encoding='utf-8')
        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_estado()['atual'], primeiro)

        # 2. Tema desconhecido e caminhos com controle, quebra de linha, # ou relativos -> ignorados.
        arq.write_text(json.dumps({
            'versao': 1,
            'atual': '../inexistente',
            'ultimo_nomeado': segundo,
            'papeis': {
                primeiro: '/tmp/com\nquebra.png',
                segundo: '/tmp/com#cerquilha.png',
                terceiro: '/tmp/com\x07controle.png',
                ultimo: 'relativo/papel.png',
            },
        }), encoding='utf-8')
        (self.config / 'jangada.conf').write_text('JANGADA_PAPEL=/tmp/papel#ruim.png\n', encoding='utf-8')
        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        estado = self.ler_estado()
        self.assertEqual(estado['atual'], primeiro)
        self.assertEqual(estado['papeis'], {})
        self.assertEqual(self.papel_conf(), str(self.repo / ORDEM[0][2]))

        # 3. estado.json como link simbólico -> recusado sem gravar no alvo.
        alvo = self.raiz / 'fora.json'
        alvo.write_text('intacto', encoding='utf-8')
        arq.unlink(missing_ok=True)
        arq.symlink_to(alvo)
        r = self.executar('proximo')
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(alvo.read_text(encoding='utf-8'), 'intacto')
        self.assertIn('-u', self.ler_jsonl('notificacoes.jsonl')[-1])
        self.assertIn('critical', self.ler_jsonl('notificacoes.jsonl')[-1])
        arq.unlink()

        # 4. jangada.conf como link simbólico -> recusado antes de gerar a paleta.
        alvo_conf = self.raiz / 'fora.conf'
        alvo_conf.write_text('JANGADA_PAPEL=/fora\n', encoding='utf-8')
        conf = self.config / 'jangada.conf'
        conf.unlink(missing_ok=True)
        conf.symlink_to(alvo_conf)
        matugen_antes = len(self.ler_jsonl('matugen.jsonl'))
        r = self.executar('proximo')
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(alvo_conf.read_text(encoding='utf-8'), 'JANGADA_PAPEL=/fora\n')
        self.assertEqual(len(self.ler_jsonl('matugen.jsonl')), matugen_antes)
        conf.unlink()
        conf.write_text(f'JANGADA_PAPEL={self.papel_inicial}\n', encoding='utf-8')

        # 5. hyprlock/papeis.conf como link simbólico -> recusado antes de gerar a paleta.
        alvo_papeis = self.raiz / 'fora-papeis.conf'
        alvo_papeis.write_text('intacto\n', encoding='utf-8')
        papeis_conf = self.config / 'hyprlock/papeis.conf'
        papeis_conf.unlink(missing_ok=True)
        papeis_conf.symlink_to(alvo_papeis)
        r = self.executar('proximo')
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(alvo_papeis.read_text(encoding='utf-8'), 'intacto\n')
        self.assertEqual(len(self.ler_jsonl('matugen.jsonl')), matugen_antes)

    def test_falha_da_paleta_notifica_mantem_registro_e_nao_troca_papel(self):
        # Primeiro aplica um estado conhecido (crepusculo).
        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for falha in ('matugen', 'contraste', 'ausente', 'marcador'):
            with self.subTest(falha=falha):
                config_antes = self.arvore(self.config)
                estado_antes = (self.estado / 'tema/estado.json').read_bytes()
                swaybg_antes = len(self.ler_jsonl('swaybg.jsonl'))
                recargas_antes = (self.raiz / 'recargas').read_text(encoding='utf-8')

                r = self.executar('proximo', extra_env={'FALHA': falha})
                self.assertNotEqual(r.returncode, 0)
                self.assertEqual(self.arvore(self.config), config_antes)
                self.assertEqual((self.estado / 'tema/estado.json').read_bytes(), estado_antes)
                self.assertEqual(len(self.ler_jsonl('swaybg.jsonl')), swaybg_antes)
                self.assertEqual((self.raiz / 'recargas').read_text(encoding='utf-8'), recargas_antes)
                aviso = self.ler_jsonl('notificacoes.jsonl')[-1]
                self.assertEqual(aviso[:7], [
                    '-a', 'jangada',
                    '-h', 'string:x-canonical-private-synchronous:jangada-tema',
                    '-u', 'critical', '--',
                ])
                self.assertEqual(aviso[7], 'Tema')
                self.assertIn(ORDEM[1][1], aviso[8])
                # Pasta temporária da paleta removida mesmo na falha.
                self.assertEqual(sorted(p.name for p in (self.estado / 'tema').iterdir()),
                                 ['estado.json', 'troca.lock'])

    def test_sem_jangada_conf_aplica_papel_e_avisa(self):
        (self.config / 'jangada.conf').unlink()
        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((self.config / 'jangada.conf').exists())
        self.assertIn('não foi guardado', r.stderr)
        self.assertEqual(self.ler_jsonl('swaybg.jsonl')[-1],
                         ['-o', '*', '-i', str(self.repo / ORDEM[0][2]), '-m', 'fill'])
        self.assertEqual(self.ler_estado()['atual'], ORDEM[0][0])

    def test_dois_toques_juntos_ignoram_segundo_e_swaybg_nao_prende_trava(self):
        inicio = self.raiz / 'trava-inicio'
        liberar = self.raiz / 'trava-liberar'
        self.conferir_isolamento()
        env1 = dict(self.ambiente, TRAVA_INICIO=str(inicio), TRAVA_LIBERAR=str(liberar), SWAYBG_SEGURAR='1')
        p1 = subprocess.Popen(
            [str(self.repo / 'bin/jangada-tema'), 'proximo'],
            env=env1, cwd=self.raiz, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, stdin=subprocess.DEVNULL,
        )
        try:
            limite = time.monotonic() + 10.0
            while not inicio.exists() and time.monotonic() < limite:
                time.sleep(0.02)
            self.assertTrue(inicio.exists(), 'primeiro toque não chegou ao matugen')

            # Segundo toque durante a troca: sai com 0, sem fila, sem notificação.
            r2 = self.executar('proximo')
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertEqual(self.ler_jsonl('notificacoes.jsonl'), [])
            self.assertEqual(len(self.ler_jsonl('matugen.jsonl')), 1)
        finally:
            liberar.write_text('ok\n', encoding='utf-8')
            out1, err1 = p1.communicate(timeout=20)

        self.assertEqual(p1.returncode, 0, out1 + err1)
        self.assertEqual(self.ler_estado()['atual'], ORDEM[0][0])
        self.assertEqual(len(self.ler_jsonl('notificacoes.jsonl')), 1)
        self.assertEqual(len(self.ler_jsonl('matugen.jsonl')), 1)

        # Mesmo com o swaybg de longa duração ainda vivo, o próximo toque adquire a trava.
        self.assertTrue((self.raiz / 'swaybg.pid').exists())
        self.assertFalse((self.raiz / 'fd9-vazado').exists())
        r3 = self.executar('proximo')
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertEqual(self.ler_estado()['atual'], ORDEM[1][0])
        self.assertEqual(len(self.ler_jsonl('notificacoes.jsonl')), 2)
        self.assertFalse((self.raiz / 'fd9-vazado').exists())

    def test_simulacao_nao_grava_nada(self):
        for pasta in (self.config.parent, self.estado.parent):
            if pasta.exists():
                shutil.rmtree(pasta)
        antes = self.arvore(self.raiz)
        r = self.executar('proximo', simular=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('[simulação] jangada-tema proximo', r.stdout)
        self.assertIn(ORDEM[0][1], r.stdout)
        self.assertEqual(self.arvore(self.raiz), antes)

    def test_atalho_e_contrato_notificacao(self):
        atalhos = (RAIZ / 'default/hypr/atalhos.lua').read_text(encoding='utf-8')
        self.assertIn('j.atalho(SUPER .. " + SHIFT + T", "Próximo tema", j.cmd("jangada-tema", "proximo"))', atalhos)
        tema_src = (RAIZ / 'bin/jangada-tema').read_text(encoding='utf-8')
        self.assertIn('jangada_notificar', tema_src)
        self.assertNotIn('notify-send', tema_src)

    def test_falha_no_registro_vira_aviso_em_imagem_cor_e_paleta(self):
        foto = self.raiz / 'foto-aviso.png'
        png(foto)
        recargas_arq = self.raiz / 'recargas'
        pasta_tema = self.estado / 'tema'

        def limpar_estado():
            if self.estado.is_symlink():
                self.estado.unlink()
            elif self.estado.exists():
                for p in [pasta_tema, self.estado]:
                    if p.exists() and not p.is_symlink():
                        p.chmod(0o755)
                shutil.rmtree(self.estado)

        # IMAGEM e --cor nunca falham por problema no registro.
        for modo, args in (('imagem', (str(foto),)), ('cor', ('--cor', '#4f8fba'))):
            for cenario in ('estado-link', 'arquivo-link', 'sem-escrita', 'json-estragado'):
                with self.subTest(modo=modo, cenario=cenario):
                    limpar_estado()
                    if recargas_arq.exists():
                        recargas_arq.unlink()
                    alvo_fora = self.raiz / f'fora-{modo}-{cenario}'
                    if cenario == 'estado-link':
                        self.estado.parent.mkdir(parents=True, exist_ok=True)
                        self.estado.symlink_to(alvo_fora)
                    elif cenario == 'arquivo-link':
                        pasta_tema.mkdir(parents=True, exist_ok=True)
                        alvo_fora.write_text('intacto\n', encoding='utf-8')
                        (pasta_tema / 'estado.json').symlink_to(alvo_fora)
                    elif cenario == 'sem-escrita':
                        pasta_tema.mkdir(parents=True, exist_ok=True)
                        pasta_tema.chmod(0o555)
                        self.addCleanup(lambda p=pasta_tema: p.chmod(0o755) if p.exists() and not p.is_symlink() else None)
                    elif cenario == 'json-estragado':
                        pasta_tema.mkdir(parents=True, exist_ok=True)
                        (pasta_tema / 'estado.json').write_text('{quebrado', encoding='utf-8')

                    r = self.executar(*args)
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    recargas = recargas_arq.read_text(encoding='utf-8').splitlines()
                    self.assertIn('sinal waybar USR2', recargas)
                    self.assertIn('mako', recargas)
                    self.assertIn('hyprctl reload', recargas)
                    if modo == 'imagem':
                        self.assertIn(f'jangada-gancho pos-tema {foto}', recargas)
                    if cenario == 'estado-link':
                        self.assertIn('tema atual não registrado', r.stderr)
                        self.assertFalse(alvo_fora.exists())
                    elif cenario == 'arquivo-link':
                        self.assertIn('tema atual não registrado', r.stderr)
                        self.assertEqual(alvo_fora.read_text(encoding='utf-8'), 'intacto\n')
                    elif cenario == 'sem-escrita':
                        self.assertIn('tema atual não registrado', r.stderr)
                    elif cenario == 'json-estragado':
                        self.assertEqual(self.ler_estado()['atual'], '')
        limpar_estado()

        # Em paleta, falha só no registro após publicar vira aviso e segue para recarregar.
        for cenario in ('arquivo-link', 'arquivo-diretorio'):
            with self.subTest(modo='paleta', cenario=cenario):
                limpar_estado()
                if recargas_arq.exists():
                    recargas_arq.unlink()
                pasta_tema.mkdir(parents=True, exist_ok=True)
                alvo_fora = self.raiz / f'fora-paleta-{cenario}'
                if cenario == 'arquivo-link':
                    alvo_fora.write_text('intacto\n', encoding='utf-8')
                    (pasta_tema / 'estado.json').symlink_to(alvo_fora)
                else:
                    (pasta_tema / 'estado.json').mkdir()

                r = self.executar('paleta', 'turquesa')
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn('tema atual não registrado', r.stderr)
                fichas = json.loads((self.config / 'fichas.json').read_text(encoding='utf-8'))
                self.assertEqual(fichas['dark']['primaria'].lower(), '#84ffe1')
                self.assertEqual(recargas_arq.read_text(encoding='utf-8').splitlines(),
                                 ['sinal waybar USR2', 'mako', 'hyprctl reload'])
                if cenario == 'arquivo-link':
                    self.assertEqual(alvo_fora.read_text(encoding='utf-8'), 'intacto\n')

    def test_paleta_guarda_papel_ao_sair_e_preserva_no_mesmo_tema(self):
        primeiro, alvo = ORDEM[0][0], ORDEM[2][0]
        # Sequência: proximo (primeiro) -> IMAGEM -> paleta alvo -> volta até primeiro.
        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        foto_primeiro = self.raiz / 'escolhida-primeiro.png'
        png(foto_primeiro)
        r = self.executar(str(foto_primeiro))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        r = self.executar('paleta', alvo)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        estado = self.ler_estado()
        self.assertEqual(estado['atual'], alvo)
        self.assertEqual(estado['ultimo_nomeado'], alvo)
        self.assertEqual(estado['papeis'].get(primeiro), str(foto_primeiro))
        self.assertEqual(self.papel_conf(), str(foto_primeiro))

        # Volta completa até retornar ao primeiro tema (recupera foto_primeiro).
        for esperado in [t[0] for t in ORDEM[3:]] + [primeiro]:
            r = self.executar('proximo')
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(self.ler_estado()['atual'], esperado)
        self.assertEqual(self.papel_conf(), str(foto_primeiro))
        self.assertEqual(self.ler_jsonl('swaybg.jsonl')[-1], ['-o', '*', '-i', str(foto_primeiro), '-m', 'fill'])

        # Reaplicar paleta do próprio tema atual não mexe no papel guardado.
        outra = self.raiz / 'outra-temporaria.png'
        png(outra)
        (self.config / 'jangada.conf').write_text(f'JANGADA_PAPEL={outra}\n', encoding='utf-8')
        r = self.executar('paleta', primeiro)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ler_estado()['papeis'].get(primeiro), str(foto_primeiro))

    def test_config_relida_depois_da_trava(self):
        primeiro, segundo, terceiro = ORDEM[0][0], ORDEM[1][0], ORDEM[2][0]
        # Subcaso A: 2º processo lê config antes da trava; 1º troca primeiro -> segundo;
        # ao adquirir a trava, 2º deve usar o papel já atualizado de segundo, não o velho.
        r = self.executar('proximo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        papel_a = self.raiz / 'papel-a.png'
        png(papel_a)
        (self.config / 'jangada.conf').write_text(f'JANGADA_PAPEL={papel_a}\n', encoding='utf-8')

        inicio = self.raiz / 'flock-inicio-a'
        liberar = self.raiz / 'flock-liberar-a'
        env2 = dict(self.ambiente, FLOCK_INICIO=str(inicio), FLOCK_LIBERAR=str(liberar))
        p2 = subprocess.Popen(
            [str(self.repo / 'bin/jangada-tema'), 'proximo'],
            env=env2, cwd=self.raiz, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, stdin=subprocess.DEVNULL,
        )
        try:
            limite = time.monotonic() + 10.0
            while not inicio.exists() and time.monotonic() < limite:
                time.sleep(0.02)
            self.assertTrue(inicio.exists(), 'processo 2 não chegou ao flock')

            # 1º toque roda inteiro enquanto o 2º espera antes do flock.
            r1 = self.executar('proximo')
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            self.assertEqual(self.ler_estado()['atual'], segundo)
            papel_segundo = str(self.repo / ORDEM[1][2])
            self.assertEqual(self.papel_conf(), papel_segundo)
        finally:
            liberar.write_text('ok\n', encoding='utf-8')
            out2, err2 = p2.communicate(timeout=20)
        self.assertEqual(p2.returncode, 0, out2 + err2)
        estado = self.ler_estado()
        self.assertEqual(estado['atual'], terceiro)
        self.assertEqual(estado['papeis'].get(primeiro), str(papel_a))
        self.assertEqual(estado['papeis'].get(segundo), papel_segundo)

        # Subcaso B (chave vazia) e Subcaso C (sem jangada.conf) após a leitura inicial.
        for cenario in ('chave-vazia', 'sem-conf'):
            with self.subTest(cenario=cenario):
                (self.estado / 'tema/estado.json').write_text(json.dumps({
                    'versao': 1, 'atual': segundo, 'ultimo_nomeado': segundo, 'papeis': {},
                }), encoding='utf-8')
                (self.config / 'jangada.conf').write_text(f'JANGADA_PAPEL={papel_a}\n', encoding='utf-8')
                ini = self.raiz / f'flock-ini-{cenario}'
                lib = self.raiz / f'flock-lib-{cenario}'
                p = subprocess.Popen(
                    [str(self.repo / 'bin/jangada-tema'), 'proximo'],
                    env=dict(self.ambiente, FLOCK_INICIO=str(ini), FLOCK_LIBERAR=str(lib)),
                    cwd=self.raiz, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, stdin=subprocess.DEVNULL,
                )
                try:
                    limite = time.monotonic() + 10.0
                    while not ini.exists() and time.monotonic() < limite:
                        time.sleep(0.02)
                    self.assertTrue(ini.exists(), f'{cenario}: processo não chegou ao flock')
                    if cenario == 'chave-vazia':
                        (self.config / 'jangada.conf').write_text('JANGADA_PAPEL=\n', encoding='utf-8')
                    else:
                        (self.config / 'jangada.conf').unlink()
                finally:
                    lib.write_text('ok\n', encoding='utf-8')
                    out, err = p.communicate(timeout=20)
                self.assertEqual(p.returncode, 0, out + err)
                estado = self.ler_estado()
                self.assertEqual(estado['atual'], terceiro)
                self.assertNotIn(segundo, estado['papeis'])
                if cenario == 'sem-conf':
                    self.assertIn('não foi guardado', err)
                    self.assertFalse((self.config / 'jangada.conf').exists())


unittest.main(verbosity=2)
PY
