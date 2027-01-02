#!/usr/bin/env bash
# Exercita a entrada pública com Matugen real e recargas confinadas ao ensaio.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 - "$PWD" <<'PY'
import json
import os
import re
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zlib

sys.dont_write_bytecode = True
RAIZ = Path(sys.argv.pop())
MATUGEN = shutil.which('matugen')
DESTINOS = ('hypr/cores.lua', 'waybar/cores.css', 'mako/config', 'fuzzel/fuzzel.ini',
            'hyprlock/hyprlock.conf', 'ghostty/cores', 'alacritty/cores.toml',
            'yazi/theme.toml', 'sddm/theme.conf.user', 'fichas.json')
AJUDANTE = '''jangada_interface_sinalizar() { printf 'sinal %s %s\\n' "$1" "$2" >>"$ENSAIO/recargas"; }
jangada_interface_recarregar_mako() { echo mako >>"$ENSAIO/recargas"; }
'''


def png(caminho):
    def bloco(tipo, dados):
        return struct.pack('!I', len(dados)) + tipo + dados + struct.pack('!I', zlib.crc32(tipo + dados))
    caminho.write_bytes(b'\x89PNG\r\n\x1a\n'
                        + bloco(b'IHDR', struct.pack('!IIBBBBB', 32, 32, 8, 2, 0, 0, 0))
                        + bloco(b'IDAT', zlib.compress((b'\0' + bytes((79, 143, 186)) * 32) * 32))
                        + bloco(b'IEND', b''))


@unittest.skipUnless(MATUGEN, 'matugen ausente')
class TemaPaleta(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='jangada-tema-')
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name).resolve()
        self.repo = self.raiz / 'produto'
        self.config = self.raiz / 'config/jangada'
        self.estado = self.raiz / 'estado/jangada'
        for pasta in ('bin', 'install', 'default', 'temas'):
            (self.repo / pasta).mkdir(parents=True, exist_ok=True)
        for nome in ('jangada-tema', 'jangada-shell-config', 'jangada-vidro'):
            shutil.copy2(RAIZ / 'bin' / nome, self.repo / 'bin' / nome)
        if os.environ.get('JANGADA_TEMA_EXECUTAVEL'):
            shutil.copyfile(os.environ['JANGADA_TEMA_EXECUTAVEL'], self.repo / 'bin/jangada-tema')
        shutil.copy2(RAIZ / 'install/lib.sh', self.repo / 'install/lib.sh')
        for nome in ('visual', 'paletas'):
            shutil.copytree(RAIZ / 'default' / nome, self.repo / 'default' / nome)
        shutil.copytree(RAIZ / 'default/matugen', self.repo / 'temas/matugen')
        (self.repo / 'default/matugen').symlink_to('../temas/matugen', target_is_directory=True)
        shutil.copytree(RAIZ / 'default/waybar', self.repo / 'waybar')
        shutil.copy2(RAIZ / 'temas/temas.json', self.repo / 'temas/temas.json')
        self.temas = json.loads((RAIZ / 'temas/temas.json').read_text(encoding='utf-8'))
        for item in self.temas:
            for campo in ('papel', 'bloqueio', 'login'):
                arq_img = self.repo / 'temas/papeis-de-parede' / item[campo]
                arq_img.parent.mkdir(parents=True, exist_ok=True)
                png(arq_img)
        (self.repo / 'bin/jangada-interface-processos').write_text(AJUDANTE)
        self.falsos = self.raiz / 'falsos'
        self.falsos.mkdir()
        self.comando('matugen', '''#!/usr/bin/env python3
import json, os, pathlib, subprocess, sys, tomllib
raiz = pathlib.Path(os.environ['ENSAIO']).resolve()
args = sys.argv[1:]
cfg = pathlib.Path(args[args.index('-c') + 1] if '-c' in args else args[args.index('--config') + 1])
config = tomllib.loads(cfg.read_text())
paleta = 'json' in args
assert set(config) == {'config', 'templates'}
assert not any(k in config['config'] for k in ('wallpaper', 'cache', 'custom_colors', 'import_json'))
assert len(config['templates']) == 10
if paleta:
    assert config['config'] == {'version_check': False, 'caching': False}
for modelo in config['templates'].values():
    assert set(modelo) == {'input_path', 'output_path'}
    saida = pathlib.Path(modelo['output_path']).resolve()
    saida.relative_to(raiz)
    if paleta:
        saida.relative_to(raiz / 'estado/jangada/tema')
    else:
        saida.relative_to(raiz / 'config/jangada')
with (raiz / 'chamadas').open('a') as f:
    f.write(json.dumps(args) + '\\n')
r = subprocess.run([os.environ['MATUGEN_REAL'], *args], stdin=subprocess.DEVNULL)
if r.returncode:
    sys.exit(r.returncode)
fase = os.environ.get('FALHA', '')
for nome, modelo in config['templates'].items():
    destino = pathlib.Path(modelo['output_path'])
    if fase == 'contraste' and nome == 'fichas':
        fichas = json.loads(destino.read_text())
        fichas['dark']['texto_suave'] = fichas['dark']['superficie_elevada']
        destino.write_text(json.dumps(fichas, indent=2))
    if fase == 'marcador' and nome == 'ghostty':
        destino.write_text(destino.read_text() + '{{colors.ausente.default.hex}}')
    if fase == 'ausente' and nome == 'sddm':
        destino.unlink()
    if fase == 'fundo-' + nome:
        chave = 'background-color=' if nome == 'mako' else 'background='
        destino.write_text(destino.read_text().replace(chave, 'fundo-invalido='))
sys.exit(0)
''')
        self.comando('hyprctl', '''#!/bin/sh
if [ "$1" = monitors ]; then echo '[]'; else echo "hyprctl $*" >>"$ENSAIO/recargas"; fi
''')
        self.comando('magick', '''#!/bin/sh
[ "$1" = identify ] || exit 12
case "$*" in *-format*) echo '32 32';; esac
''')
        self.comando('date', '#!/bin/sh\necho 20261129-120000\n')
        self.comando('cp', '''#!/bin/sh
[ "${FALHA:-}" != copia ] || exit 31
exec /usr/bin/cp "$@"
''')
        self.comando('ln', '''#!/usr/bin/env python3
import os, pathlib, subprocess, sys
args = sys.argv[1:]
raiz = pathlib.Path(os.environ['ENSAIO']).resolve()
origem, destino = map(pathlib.Path, args[-2:])
origem.resolve().relative_to(raiz)
destino.parent.resolve().relative_to(raiz)
assert origem.parent == destino.parent
assert origem.is_file() and origem.stat().st_nlink == 1
if os.environ.get('FALHA') == 'colisao-copia':
    os.link(raiz / 'registro-concorrente', destino)
sys.exit(subprocess.run(['/usr/bin/ln', *args]).returncode)
''')
        self.comando('mv', '''#!/usr/bin/env python3
import os, pathlib, subprocess, sys
args = sys.argv[1:]
raiz = pathlib.Path(os.environ['ENSAIO']).resolve()
destino = pathlib.Path(args[-1])
destino.resolve().relative_to(raiz)
if os.environ.get('FALHA') == 'diretorio-publicacao' and not (raiz / 'mudou-destino').exists():
    destino.rename(str(destino) + '.anterior')
    destino.mkdir()
    (raiz / 'mudou-destino').touch()
sys.exit(subprocess.run(['/usr/bin/mv', *args]).returncode)
''')
        for nome in ('pgrep', 'busctl', 'makoctl', 'swaybg', 'setsid', 'jangada-gancho'):
            self.comando(nome, '#!/bin/sh\nprintf "%s %s\\n" "' + nome + '" "$*" >>"$ENSAIO/recargas"\n')
        self.ambiente = dict(os.environ, HOME=str(self.raiz / 'casa'),
                             XDG_CONFIG_HOME=str(self.config.parent), XDG_STATE_HOME=str(self.estado.parent),
                             XDG_CACHE_HOME=str(self.raiz / 'cache'), JANGADA_PATH=str(self.repo),
                             ENSAIO=str(self.raiz), MATUGEN_REAL=MATUGEN,
                             PATH=str(self.falsos) + ':' + os.environ['PATH'],
                             HYPRLAND_INSTANCE_SIGNATURE='ensaio-confinado', WAYLAND_DISPLAY='ensaio-inexistente',
                             JANGADA_SIMULAR='0', PYTHONDONTWRITEBYTECODE='1')
        for nome in ('JANGADA_PAPEL', 'JANGADA_CONFIG', 'JANGADA_ESTADO', 'FALHA'):
            self.ambiente.pop(nome, None)
        png(self.raiz / 'paleta')
        self.inicializar()

    def comando(self, nome, texto):
        arquivo = self.falsos / nome
        arquivo.write_text(texto)
        arquivo.chmod(0o755)

    def inicializar(self):
        for relativo in DESTINOS:
            arquivo = self.config / relativo
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            arquivo.write_text('pessoal: ' + relativo + '\n')
        (self.config / 'jangada.conf').write_text('JANGADA_PAPEL=' + str(self.raiz / 'paleta') + '\n')
        (self.config / 'hyprlock/papeis.conf').write_text('papéis por tela preservados\n')

    def arvore(self, pasta):
        return {str(p.relative_to(pasta)): ('link', os.readlink(p)) if p.is_symlink()
                else ('arquivo', p.read_bytes()) if p.is_file() else ('pasta',)
                for p in pasta.rglob('*')} if pasta.exists() else {}

    def executar(self, *args, falha='', simular=False):
        # Estas provas precedem qualquer execução do código de aplicação.
        self.config.resolve().relative_to(self.raiz)
        self.estado.resolve().relative_to(self.raiz)
        self.assertFalse(self.config.is_symlink())
        self.assertEqual((self.repo / 'bin/jangada-interface-processos').read_text(), AJUDANTE)
        for nome in ('hyprctl', 'pgrep', 'busctl', 'makoctl', 'swaybg', 'setsid', 'jangada-gancho'):
            self.assertEqual(shutil.which(nome, path=self.ambiente['PATH']), str(self.falsos / nome))
        return subprocess.run([str(self.repo / 'bin/jangada-tema'), *args],
                              env=dict(self.ambiente, FALHA=falha, JANGADA_SIMULAR='1' if simular else '0'),
                              cwd=self.raiz, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=40)

    def conferir_limpeza(self, registro=False):
        tema = self.estado / 'tema'
        esperado = [tema / 'estado.json'] if registro else []
        self.assertEqual(list(tema.iterdir()) if tema.exists() else [], esperado)

    def test_dez_saidas_copias_e_papel_preservado(self):
        antes = self.arvore(self.config)
        r = self.executar('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn('jangada-sddm aplicar', r.stdout + r.stderr)
        bloq_crep = str(self.repo / 'temas/papeis-de-parede/crepusculo/estratos.png')
        for relativo in DESTINOS:
            arquivo = self.config / relativo
            self.assertNotIn(b'{{', arquivo.read_bytes())
            self.assertNotIn(b'}}', arquivo.read_bytes())
            self.assertNotEqual(arquivo.read_bytes(), antes[relativo][1])
            modelo = next(v for v in tomllib.loads(
                (self.repo / 'default/matugen/config.toml').read_text())['templates'].values()
                if v['output_path'].endswith('/' + relativo))
            original = (self.repo / 'default/matugen' / modelo['input_path']).read_text()
            paleta = json.loads((self.repo / 'default/paletas/crepusculo.json').read_text())
            def substituir(m):
                papel, modo, formato = m.groups()
                cor = paleta[paleta['padrao'] if modo == 'default' else modo][papel]
                return cor[1:] if formato == 'hex_stripped' else cor
            img_esperada = bloq_crep if relativo == 'hyprlock/hyprlock.conf' else str(self.raiz / 'paleta')
            esperado = re.sub(r'{{colors\.(\w+)\.(dark|light|default)\.(hex|hex_stripped)}}',
                              substituir, original).replace('{{image}}', img_esperada)
            self.assertEqual(arquivo.read_text().lower(), esperado.lower())
            self.assertEqual(Path(str(arquivo) + '.jangada-20261129-120000.bak').read_bytes(), antes[relativo][1])
        self.assertEqual((self.config / 'jangada.conf').read_bytes(), antes['jangada.conf'][1])
        self.assertEqual((self.config / 'hyprlock/papeis.conf').read_bytes(), b'')
        fichas = json.loads((self.config / 'fichas.json').read_text())
        self.assertEqual(fichas['dark']['superficie'].upper(), '#300A24')
        self.assertEqual(fichas['light']['primaria'].upper(), '#9C3A62')
        self.assertIn('path = ' + bloq_crep, (self.config / 'hyprlock/hyprlock.conf').read_text())
        self.assertEqual((self.raiz / 'recargas').read_text().splitlines(),
                         ['sinal waybar USR2', 'mako', 'hyprctl reload'])
        self.assertFalse((self.raiz / 'cache').exists())
        self.conferir_limpeza(registro=True)

    def test_turquesa_e_cores_de_agente(self):
        r = self.executar('paleta', 'turquesa')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        fichas = json.loads((self.config / 'fichas.json').read_text())
        self.assertEqual(fichas['dark']['primaria'], '#84ffe1')
        self.assertEqual(fichas['light']['primaria'], '#006b59')
        self.assertIn('@define-color superficie #0d1513;', (self.config / 'waybar/cores.css').read_text())
        lua = (self.config / 'hypr/cores.lua').read_text()
        self.assertIn('borda_ativa = "rgba(84ffe1ee)"', lua)
        self.assertIn('borda_agente = "rgba(b9a8ffee)"', lua)
        self.assertIn('"rgba(b9a8ffee)"', (RAIZ / 'hyprland/regras.lua').read_text())

        # No mako, todas as seções que casam se aplicam, na ordem do arquivo.
        geral, *secoes = re.split(r'(?m)^\[(.+)\]$', (self.config / 'mako/config').read_text())
        def opcoes(texto):
            return dict(re.findall(r'(?m)^([\w-]+)=(.*)$', texto))
        def aviso(app, urgencia):
            campos = {'app-name': app, 'urgency': urgencia}
            final = opcoes(geral)
            for criterio, corpo in zip(secoes[::2], secoes[1::2]):
                if all(campos[c] == v for c, v in (p.split('=') for p in criterio.split())):
                    final |= opcoes(corpo)
            return final['border-color'].upper(), final['default-timeout']
        self.assertEqual(aviso('jangada-agente', 'normal'), ('#B9A8FF', '0'))
        self.assertEqual(aviso('jangada-agente', 'critical'), ('#FFC857', '0'))
        self.assertEqual(aviso('jangada', 'critical'), ('#FF7168', '0'))
        self.assertEqual(aviso('jangada', 'normal'), ('#84FFE1', '6000'))

    def test_lumon_e_tokyo_night_geram_dez_saidas_sem_reserva(self):
        sys.path.insert(0, str(RAIZ / 'default'))
        from visual.fichas import PADRAO, carregar_com_diagnostico
        casos = {
            'lumon': ('#101b21', '#8bc9eb', '#1b5e82', '#ffc857', '#ff7168'),
            'tokyo-night': ('#13141c', '#7aa2f7', '#2e58b8', '#e0af68', '#f7768e'),
        }
        modelos_cfg = tomllib.loads((self.repo / 'default/matugen/config.toml').read_text())['templates']
        for nome, (superficie, primaria_dark, primaria_light, terciaria, erro) in casos.items():
            with self.subTest(paleta=nome):
                shutil.rmtree(self.config)
                recargas = self.raiz / 'recargas'
                if recargas.exists():
                    recargas.unlink()
                self.inicializar()
                antes = self.arvore(self.config)
                r = self.executar('paleta', nome)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn('jangada-sddm aplicar', r.stdout + r.stderr)
                paleta = json.loads((self.repo / f'default/paletas/{nome}.json').read_text())
                tema_meta = next(t for t in self.temas if t['slug'] == nome)
                bloq_esperado = str(self.repo / 'temas/papeis-de-parede' / tema_meta['bloqueio'])
                for relativo in DESTINOS:
                    arquivo = self.config / relativo
                    self.assertNotIn(b'{{', arquivo.read_bytes())
                    self.assertNotIn(b'}}', arquivo.read_bytes())
                    self.assertNotEqual(arquivo.read_bytes(), antes[relativo][1])
                    modelo = next(v for v in modelos_cfg.values() if v['output_path'].endswith('/' + relativo))
                    original = (self.repo / 'default/matugen' / modelo['input_path']).read_text()
                    def substituir(m):
                        papel, modo, formato = m.groups()
                        cor = paleta[paleta['padrao'] if modo == 'default' else modo][papel]
                        return cor[1:] if formato == 'hex_stripped' else cor
                    img_esp = bloq_esperado if relativo == 'hyprlock/hyprlock.conf' else str(self.raiz / 'paleta')
                    esperado = re.sub(r'{{colors\.(\w+)\.(dark|light|default)\.(hex|hex_stripped)}}',
                                      substituir, original).replace('{{image}}', img_esp)
                    if relativo == 'hyprlock/hyprlock.conf' and 'brilho_bloqueio' in tema_meta:
                        esperado = esperado.replace(
                            '    blur_size = 3\n}',
                            f"    blur_size = 3\n    brightness = {float(tema_meta['brilho_bloqueio']):g}\n}}",
                        )
                    self.assertEqual(arquivo.read_text().lower(), esperado.lower())
                    self.assertEqual(Path(str(arquivo) + '.jangada-20261129-120000.bak').read_bytes(),
                                     antes[relativo][1])
                self.assertEqual((self.config / 'jangada.conf').read_bytes(), antes['jangada.conf'][1])
                self.assertEqual((self.config / 'hyprlock/papeis.conf').read_bytes(), b'')
                fichas, diagnostico = carregar_com_diagnostico(self.config / 'fichas.json')
                self.assertEqual(diagnostico, {'dark': None, 'light': None})
                self.assertNotEqual(fichas['dark'], PADRAO['dark'])
                self.assertNotEqual(fichas['light'], PADRAO['light'])
                self.assertEqual(fichas['dark']['superficie'].lower(), superficie)
                self.assertEqual(fichas['dark']['primaria'].lower(), primaria_dark)
                self.assertEqual(fichas['light']['primaria'].lower(), primaria_light)
                self.assertIn(f'@define-color superficie {superficie};',
                              (self.config / 'waybar/cores.css').read_text().lower())
                lua = (self.config / 'hypr/cores.lua').read_text().lower()
                self.assertIn(f'borda_ativa = "rgba({primaria_dark[1:]}ee)"', lua)
                self.assertIn('borda_agente = "rgba(b9a8ffee)"', lua)
                mako = (self.config / 'mako/config').read_text().lower()
                self.assertIn(f'border-color={erro}', mako)
                self.assertIn(f'border-color={terciaria}', mako)
                self.assertEqual((self.raiz / 'recargas').read_text().splitlines(),
                                 ['sinal waybar USR2', 'mako', 'hyprctl reload'])
                self.conferir_limpeza(registro=True)

    def test_alternar_quatro_paletas_mantem_turquesa_e_crepusculo_identicos(self):
        referencias = {}
        for nome in ('turquesa', 'crepusculo'):
            r = self.executar('paleta', nome)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            referencias[nome] = {relativo: (self.config / relativo).read_bytes() for relativo in DESTINOS}
        for nome in ('lumon', 'tokyo-night'):
            r = self.executar('paleta', nome)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertNotEqual((self.config / 'fichas.json').read_bytes(), referencias['turquesa']['fichas.json'])
            self.assertNotEqual((self.config / 'fichas.json').read_bytes(), referencias['crepusculo']['fichas.json'])
        for nome in ('turquesa', 'crepusculo'):
            r = self.executar('paleta', nome)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            atual = {relativo: (self.config / relativo).read_bytes() for relativo in DESTINOS}
            self.assertEqual(atual, referencias[nome])
        self.conferir_limpeza(registro=True)

    def test_recusas_preservam_todos_destinos(self):
        for falha, mensagem in [('contraste', 'fichas.json: dark: texto_suave'),
                                ('marcador', 'ghostty/cores: papel não resolvido: {{colors.ausente'),
                                ('ausente', 'sddm/theme.conf.user: saída ausente')]:
            with self.subTest(falha=falha):
                antes = self.arvore(self.config)
                r = self.executar('paleta', 'crepusculo', falha=falha)
                self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn(mensagem, r.stderr)
                if falha == 'contraste':
                    self.assertIn('(#442035) / superficie_elevada (#442035): contraste 1.000:1', r.stderr)
                self.assertEqual(self.arvore(self.config), antes)
                self.assertFalse((self.raiz / 'recargas').exists())
                self.conferir_limpeza()

    def test_simulacao_sem_efeitos_nem_estado(self):
        for pasta in (self.config.parent, self.estado.parent):
            if pasta.exists():
                shutil.rmtree(pasta)
        antes = self.arvore(self.raiz)
        r = self.executar('paleta', 'crepusculo', simular=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('[simulação] jangada-tema paleta crepusculo', r.stdout)
        for relativo in DESTINOS:
            self.assertIn(str(self.config / relativo), r.stdout)
        self.assertEqual(self.arvore(self.raiz), antes)

    def test_destinos_links_e_diretorios_recusados_antes_de_gerar(self):
        for tipo in ('arquivo-link', 'pasta-link', 'diretorio', 'estado-link'):
            with self.subTest(tipo=tipo):
                arquivo = self.config / 'sddm/theme.conf.user'
                if tipo == 'arquivo-link':
                    arquivo.unlink()
                    arquivo.symlink_to(self.raiz / 'fora')
                elif tipo == 'pasta-link':
                    shutil.rmtree(arquivo.parent)
                    arquivo.parent.symlink_to(self.raiz / 'fora')
                elif tipo == 'diretorio':
                    arquivo.unlink()
                    arquivo.mkdir()
                else:
                    self.estado.parent.mkdir()
                    self.estado.symlink_to(self.raiz / 'fora')
                antes = self.arvore(self.config)
                r = self.executar('paleta', 'crepusculo')
                self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(self.arvore(self.config), antes)
                self.assertFalse((self.raiz / 'chamadas').exists())
                self.assertFalse((self.raiz / 'fora').exists())
                if tipo == 'pasta-link':
                    arquivo.parent.unlink()
                elif tipo == 'estado-link':
                    self.estado.unlink()
                elif tipo == 'diretorio':
                    arquivo.rmdir()
                else:
                    arquivo.unlink()
                self.inicializar()

    def test_falha_de_copia_impede_substituicao(self):
        antes = self.arvore(self.config)
        r = self.executar('paleta', 'crepusculo', falha='copia')
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.arvore(self.config), antes)
        self.assertFalse((self.raiz / 'recargas').exists())
        self.conferir_limpeza()

    def test_nome_formato_e_papel_ausente(self):
        for nome in ('../crepusculo', 'Crepusculo', 'inexistente'):
            r = self.executar('paleta', nome)
            self.assertNotEqual(r.returncode, 0)
        arquivo = self.repo / 'default/paletas/crepusculo.json'
        original = json.loads(arquivo.read_text())
        for campo, valor in [('padrao', 'outro'), ('versao', True), ('dark', {})]:
            dados = dict(original, **{campo: valor})
            arquivo.write_text(json.dumps(dados))
            r = self.executar('paleta', 'crepusculo')
            self.assertNotEqual(r.returncode, 0)
        arquivo.write_text(json.dumps(original))
        modelo = self.repo / 'default/matugen/modelos/ghostty'
        modelo.write_text(modelo.read_text() + '{{colors.ausente.default.hex}}')
        r = self.executar('paleta', 'crepusculo')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('ghostty: papel não resolvido: colors.ausente', r.stderr)
        self.assertFalse((self.raiz / 'chamadas').exists())
        self.assertFalse(self.estado.exists())

    def test_copia_confere_o_mesmo_nome_na_virada_do_segundo(self):
        self.comando('date', '''#!/usr/bin/env python3
import os, pathlib
log = pathlib.Path(os.environ['ENSAIO']) / 'datas'
numero = len(log.read_text().splitlines()) if log.exists() else 0
with log.open('a') as f:
    f.write(str(numero) + '\\n')
print(f'20261129-1200{numero:02d}')
''')
        sentinela = self.raiz / 'sentinela'
        sentinela.write_text('preservar')
        outra_reserva = self.config / (DESTINOS[0] + '.jangada-20261129-120001.bak')
        outra_reserva.symlink_to(sentinela)
        r = self.executar('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sentinela.read_text(), 'preservar')
        self.assertTrue(outra_reserva.is_symlink())
        self.assertEqual(len((self.raiz / 'datas').read_text().splitlines()), len(DESTINOS))
        for numero, relativo in enumerate(DESTINOS):
            copia = self.config / (relativo + f'.jangada-20261129-1200{numero:02d}.bak')
            self.assertEqual(copia.read_bytes(), ('pessoal: ' + relativo + '\n').encode())

    def test_copias_repetidas_recusam_links_e_diretorios(self):
        r = self.executar('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        copia = self.config / (DESTINOS[0] + '.jangada-20261129-120000.bak')
        original = copia.read_bytes()
        sentinela = self.raiz / 'sentinela'
        sentinela.write_text('preservar')
        for tipo in ('link', 'link-ausente', 'diretorio'):
            with self.subTest(tipo=tipo):
                copia.unlink()
                if tipo != 'diretorio':
                    copia.symlink_to(sentinela if tipo == 'link' else self.raiz / 'ausente')
                else:
                    copia.mkdir()
                antes = self.arvore(self.config)
                recargas = (self.raiz / 'recargas').read_bytes()
                r = self.executar('paleta', 'crepusculo')
                self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(self.arvore(self.config), antes)
                self.assertEqual((self.raiz / 'recargas').read_bytes(), recargas)
                self.assertEqual(sentinela.read_text(), 'preservar')
                if tipo == 'diretorio':
                    copia.rmdir()
                else:
                    copia.unlink()
                copia.write_bytes(original)
        r = self.executar('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(any(p.read_bytes() == original for p in copia.parent.glob('cores.lua.jangada-*.bak')))

    def test_colisao_regular_preserva_inode_e_cria_outra_copia(self):
        r = self.executar('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        copia = self.config / (DESTINOS[0] + '.jangada-20261129-120000.bak')
        sentinela = self.raiz / 'copia-ligada'
        os.link(copia, sentinela)
        antes = (copia.read_bytes(), copia.stat().st_ino, copia.stat().st_mtime_ns)
        (self.config / DESTINOS[0]).write_text('conteúdo posterior')
        r = self.executar('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((copia.read_bytes(), copia.stat().st_ino, copia.stat().st_mtime_ns), antes)
        self.assertEqual(sentinela.read_bytes(), antes[0])
        novas = [p for p in copia.parent.glob('cores.lua.jangada-*.bak') if p != copia]
        self.assertEqual(len(novas), 1)
        self.assertEqual(novas[0].read_text(), 'conteúdo posterior')
        self.assertNotEqual(novas[0].stat().st_ino, copia.stat().st_ino)

    def test_reutiliza_conteudo_anterior_e_confere_permissoes(self):
        alvo = self.config / DESTINOS[0]
        for conteudo, modo, quantidade in (('A', 0o644, 1), ('A', 0o644, 1),
                                            ('B', 0o644, 2), ('A', 0o644, 2), ('A', 0o600, 3)):
            alvo.write_text(conteudo)
            alvo.chmod(modo)
            anteriores = {p: (p.read_bytes(), p.stat()) for p in alvo.parent.glob(alvo.name + '.jangada-*.bak')}
            r = self.executar('paleta', 'crepusculo')
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            copias = list(alvo.parent.glob(alvo.name + '.jangada-*.bak'))
            self.assertEqual(len(copias), quantidade)
            self.assertTrue(any(p.read_text() == conteudo and p.stat().st_mode & 0o7777 == modo for p in copias))
            for p, (dados, estado) in anteriores.items():
                self.assertEqual((p.read_bytes(), p.stat().st_ino, p.stat().st_mode, p.stat().st_mtime_ns),
                                 (dados, estado.st_ino, estado.st_mode, estado.st_mtime_ns))

    def test_publicacao_da_copia_nao_sobrescreve_colisao(self):
        sentinela = self.raiz / 'registro-concorrente'
        sentinela.write_text('registro anterior')
        r = self.executar('paleta', 'crepusculo', falha='colisao-copia')
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        copia = self.config / (DESTINOS[0] + '.jangada-20261129-120000.bak')
        self.assertEqual(copia.read_text(), 'registro anterior')
        self.assertEqual(sentinela.read_text(), 'registro anterior')
        for relativo in DESTINOS:
            self.assertEqual((self.config / relativo).read_text(), 'pessoal: ' + relativo + '\n')
        self.assertEqual(list(copia.parent.glob('cores.lua.jangada-*')), [copia])
        self.assertFalse((self.raiz / 'recargas').exists())
        self.conferir_limpeza()

    def test_publicacao_recusa_destino_que_virou_diretorio(self):
        r = self.executar('paleta', 'crepusculo', falha='diretorio-publicacao')
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        destino = self.config / DESTINOS[0]
        self.assertTrue(destino.is_dir())
        self.assertEqual(list(destino.iterdir()), [])
        self.assertEqual(Path(str(destino) + '.anterior').read_text(), 'pessoal: ' + DESTINOS[0] + '\n')
        for relativo in DESTINOS[1:]:
            self.assertEqual((self.config / relativo).read_text(), 'pessoal: ' + relativo + '\n')
        self.assertFalse((self.raiz / 'recargas').exists())
        self.conferir_limpeza()

    def test_publicacao_preserva_permissoes_existentes(self):
        for numero, relativo in enumerate(DESTINOS):
            (self.config / relativo).chmod(0o640 if numero % 2 else 0o644)
        r = self.executar('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for numero, relativo in enumerate(DESTINOS):
            modo = 0o640 if numero % 2 else 0o644
            self.assertEqual((self.config / relativo).stat().st_mode & 0o7777, modo)
            copia = self.config / (relativo + '.jangada-20261129-120000.bak')
            self.assertEqual(copia.stat().st_mode & 0o7777, modo)

    def test_vidro_aplicado_na_preparacao_preserva_estilo_pessoal(self):
        estilo = self.config / 'waybar/style.css'
        estilo.write_text('/* estilo pessoal */\nwindow { background: red; }\n')
        cfg = self.config / 'jangada.conf'
        original = cfg.read_text()
        casos = [('componentes', '0', '0.5', 'ff'),
                 ('componentes', '1', '0.5', '80'),
                 ('componentes', '1', '0', '00'),
                 ('componentes', '1', '1.000', 'ff'),
                 ('componentes', '1', '0.3', '4c'),
                 ('noctalia', '1', '0.5', 'e0')]
        for interface, ligado, alfa, sufixo in casos:
            with self.subTest(interface=interface, ligado=ligado, alfa=alfa):
                cfg.write_text(original + f'JANGADA_INTERFACE={interface}\nJANGADA_VIDRO={ligado}\n'
                               + f'JANGADA_VIDRO_ALPHA={alfa}\n')
                antes = self.arvore(self.config)
                r = self.executar('paleta', 'crepusculo')
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                for relativo, chave, prefixo in [('mako/config', 'background-color', '#'),
                                                  ('fuzzel/fuzzel.ini', 'background', '')]:
                    texto = (self.config / relativo).read_text()
                    self.assertIn(f'{chave}={prefixo}442035{sufixo}\n', texto)
                for relativo in ('jangada.conf', 'waybar/style.css'):
                    self.assertEqual((self.config / relativo).read_bytes(), antes[relativo][1])
                self.assertEqual((self.config / 'hyprlock/papeis.conf').read_bytes(), b'')
                self.assertFalse(list(estilo.parent.glob('style.css.jangada-*')))
                depois = self.arvore(self.config)
                novos = set(depois) - set(antes)
                self.assertLessEqual(len(novos), len(DESTINOS))
                self.assertTrue(all(nome.endswith('.bak') for nome in novos))
                for relativo in DESTINOS:
                    self.assertTrue(any(dados == antes[relativo] for nome, dados in depois.items()
                                        if nome.startswith(relativo + '.jangada-') and nome.endswith('.bak')))
                for nome in antes:
                    if nome.endswith('.bak'):
                        self.assertEqual(depois[nome], antes[nome])
                self.conferir_limpeza(registro=True)

    def test_vidro_invalido_recusado_sem_publicar(self):
        cfg = self.config / 'jangada.conf'
        original = cfg.read_text()
        casos = [('componentes', '2', '0.5', 'JANGADA_VIDRO deve ser 0 ou 1'),
                 ('componentes', '1', '1.01', 'JANGADA_VIDRO_ALPHA'),
                 ('componentes', '0', '-0.1', 'JANGADA_VIDRO_ALPHA'),
                 ('componentes', '1', 'nan', 'JANGADA_VIDRO_ALPHA'),
                 ('componentes', '1', '.5', 'JANGADA_VIDRO_ALPHA'),
                 ('noctalia', '1', '1.1', 'JANGADA_VIDRO_ALPHA')]
        for interface, ligado, alfa, mensagem in casos:
            with self.subTest(interface=interface, ligado=ligado, alfa=alfa):
                cfg.write_text(original + f'JANGADA_INTERFACE={interface}\nJANGADA_VIDRO={ligado}\n'
                               + f'JANGADA_VIDRO_ALPHA={alfa}\n')
                antes = self.arvore(self.config)
                r = self.executar('paleta', 'crepusculo')
                self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn(mensagem, r.stderr)
                self.assertEqual(self.arvore(self.config), antes)
                self.assertFalse((self.raiz / 'chamadas').exists())
                self.assertFalse((self.raiz / 'recargas').exists())
                self.assertFalse(self.estado.exists())

    def test_fundo_nao_reconhecido_recusado_sem_publicar(self):
        for nome, relativo in [('mako', 'mako/config'), ('fuzzel', 'fuzzel/fuzzel.ini')]:
            with self.subTest(nome=nome):
                antes = self.arvore(self.config)
                r = self.executar('paleta', 'crepusculo', falha='fundo-' + nome)
                self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn('fundo não reconhecido em ' + relativo, r.stderr)
                self.assertEqual(self.arvore(self.config), antes)
                self.assertFalse((self.raiz / 'recargas').exists())
                self.conferir_limpeza()

    def test_padrao_claro_e_sem_imagem_valida(self):
        arquivo = self.repo / 'default/paletas/crepusculo.json'
        dados = json.loads(arquivo.read_text())
        dados['padrao'] = 'light'
        arquivo.write_text(json.dumps(dados))
        (self.config / 'jangada.conf').write_text('JANGADA_PAPEL=/imagem/ausente.png\n')
        antes = (self.config / 'jangada.conf').read_bytes()
        r = self.executar('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        hyprlock = (self.config / 'hyprlock/hyprlock.conf').read_text()
        self.assertIn('path = ' + str(self.repo / 'temas/papeis-de-parede/crepusculo/estratos.png'), hyprlock)
        self.assertNotIn('Null', hyprlock)
        self.assertIn('color = rgb(f7eee4)', hyprlock)
        self.assertEqual((self.config / 'jangada.conf').read_bytes(), antes)
        self.conferir_limpeza(registro=True)

    def test_retorno_a_imagem_depois_da_paleta(self):
        r = self.executar('paleta')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        esperadas = {relativo: (self.config / relativo).read_bytes() for relativo in DESTINOS}
        r = self.executar('paleta', 'crepusculo')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotEqual((self.config / 'fichas.json').read_bytes(), esperadas['fichas.json'])
        copias = list((self.config / 'waybar').glob('cores.css.jangada-*.bak'))
        self.assertTrue(any(copia.read_bytes() == b'pessoal: waybar/cores.css\n' for copia in copias))
        r = self.executar('paleta')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual({relativo: (self.config / relativo).read_bytes() for relativo in DESTINOS}, esperadas)
        copias = list((self.config / 'waybar').glob('cores.css.jangada-*.bak'))
        self.assertTrue(any(copia.read_bytes() == esperadas['waybar/cores.css'] for copia in copias))
        self.conferir_limpeza(registro=True)

    def test_imagem_chamada_paleta_igual_a_base(self):
        base = subprocess.run(['git', 'show', '8039ae5a467cd6614bf4c7c52106c71948c2ffd8:bin/jangada-tema'],
                              cwd=RAIZ, capture_output=True, stdin=subprocess.DEVNULL)
        if base.returncode:
            self.skipTest('base 8039ae5 ausente neste clone')
        r = self.executar('paleta')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        resultado = self.arvore(self.config)
        recargas = (self.raiz / 'recargas').read_bytes()
        chamadas = json.loads((self.raiz / 'chamadas').read_text())
        self.assertEqual(chamadas[:2], ['image', str(self.raiz / 'paleta')])
        shutil.rmtree(self.config)
        self.inicializar()
        (self.raiz / 'recargas').unlink()
        (self.raiz / 'chamadas').unlink()
        (self.repo / 'bin/jangada-tema').write_bytes(base.stdout)
        fichas_base = subprocess.run(['git', 'show',
                                     '8039ae5a467cd6614bf4c7c52106c71948c2ffd8:default/visual/fichas.py'],
                                    cwd=RAIZ, capture_output=True, stdin=subprocess.DEVNULL, check=True)
        (self.repo / 'default/visual/fichas.py').write_bytes(fichas_base.stdout)
        r_base = self.executar('paleta')
        self.assertEqual(r_base.returncode, 0, r_base.stdout + r_base.stderr)
        # Sem telas listadas, papeis.conf agora fica vazio para o jangada-bloquear usar hyprlock.conf.
        self.assertEqual(resultado.pop('hyprlock/papeis.conf'), ('arquivo', b''))
        arvore_base = self.arvore(self.config)
        arvore_base.pop('hyprlock/papeis.conf', None)
        self.assertEqual(arvore_base, resultado)
        self.assertEqual((self.raiz / 'recargas').read_bytes(), recargas)
        args_base = json.loads((self.raiz / 'chamadas').read_text())
        # O único argumento variável é o nome exclusivo da configuração temporária.
        chamadas[chamadas.index('-c') + 1] = '<config>'
        args_base[args_base.index('-c') + 1] = '<config>'
        self.assertEqual(chamadas, args_base)
        # A base lia /usr/share/sddm/themes/jangada mesmo em HOME de teste; a versão nova respeita a trava 3.7.
        stdout_base = ''.join(l for l in r_base.stdout.splitlines(keepends=True)
                              if 'jangada-sddm aplicar' not in l)
        self.assertEqual(r.stdout, stdout_base)
        self.assertEqual(r.stderr, r_base.stderr)


class PapelBloqueio(unittest.TestCase):
    """Imagem do bloqueio separada do papel de parede, com comandos falsos."""

    TELAS = [{'name': 'DP-1', 'width': 1920, 'height': 1080, 'transform': 0, 'disabled': False},
             {'name': 'HDMI-A-1', 'width': 2560, 'height': 1080, 'transform': 0, 'disabled': False},
             {'name': 'DP-2', 'width': 3440, 'height': 1440, 'transform': 0, 'disabled': False}]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='jangada-bloqueio-')
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name).resolve()
        self.repo = self.raiz / 'produto'
        self.config = self.raiz / 'config/jangada'
        self.estado = self.raiz / 'estado/jangada'
        (self.repo / 'bin').mkdir(parents=True)
        (self.repo / 'install').mkdir()
        for nome in ('jangada-tema', 'jangada-shell-config', 'jangada-sddm'):
            shutil.copy2(RAIZ / 'bin' / nome, self.repo / 'bin' / nome)
        (self.repo / 'bin/jangada-interface-processos').write_text(AJUDANTE)
        shutil.copy2(RAIZ / 'install/lib.sh', self.repo / 'install/lib.sh')
        shutil.copytree(RAIZ / 'default/matugen', self.repo / 'default/matugen')
        shutil.copytree(RAIZ / 'default/paletas', self.repo / 'default/paletas')
        shutil.copytree(RAIZ / 'default/sddm/jangada', self.repo / 'default/sddm/jangada')
        (self.repo / 'temas').mkdir(parents=True, exist_ok=True)
        shutil.copy2(RAIZ / 'temas/temas.json', self.repo / 'temas/temas.json')
        for item in json.loads((RAIZ / 'temas/temas.json').read_text(encoding='utf-8')):
            for campo in ('papel', 'bloqueio', 'login'):
                arq_img = self.repo / 'temas/papeis-de-parede' / item[campo]
                arq_img.parent.mkdir(parents=True, exist_ok=True)
                png(arq_img)
        self.padrao = self.repo / 'temas/papeis-de-parede/crepusculo/estratos.png'
        self.largo = self.padrao.with_name('estratos-21x9.png')
        png(self.largo)
        self.imagens = self.raiz / 'imagens'
        self.imagens.mkdir()
        for nome in ('area.png', 'propria.png', 'ilegivel.png'):
            png(self.imagens / nome)
        self.config.mkdir(parents=True)
        self.falsos = self.raiz / 'falsos'
        self.falsos.mkdir()
        falso = '#!/bin/sh\nprintf "%s\\n" "$*" >>"$ENSAIO/{0}"\n'
        self.comando('matugen', '#!/bin/sh\nexit 0\n')
        self.comando('swaybg', falso.format('swaybg'))
        self.comando('setsid', '#!/bin/sh\n[ "$1" = -f ] && shift\nexec "$@"\n')
        self.comando('hyprctl', '#!/bin/sh\n[ "$1" = monitors ] && cat "$ENSAIO/telas.json"\nexit 0\n')
        # Imagens de 3840 x 2160, a versão 21:9 de 5120 x 2160; "ilegivel" não abre. A versão por tela é um
        # arquivo vazio no último argumento, com a imagem de origem registrada.
        self.comando('magick', '''#!/bin/sh
case "$*" in *ilegivel*) exit 1;; esac
if [ "$1" = identify ]; then
  case "$*" in *-21x9.png*-format*|*-format*-21x9.png*) echo '5120 2160';; *-format*) echo '3840 2160';; esac
  exit 0
fi
printf '%s\\n' "$1" >>"$ENSAIO/magick"
for ultimo; do :; done
: >"$ultimo"
''')
        (self.raiz / 'telas.json').write_text(json.dumps(self.TELAS))
        self.ambiente = dict(os.environ, HOME=str(self.raiz / 'casa'),
                             XDG_CONFIG_HOME=str(self.config.parent), XDG_STATE_HOME=str(self.estado.parent),
                             XDG_CACHE_HOME=str(self.raiz / 'cache'), JANGADA_PATH=str(self.repo),
                             ENSAIO=str(self.raiz), PATH=str(self.falsos) + ':' + os.environ['PATH'],
                             HYPRLAND_INSTANCE_SIGNATURE='ensaio-confinado', WAYLAND_DISPLAY='ensaio-inexistente',
                             JANGADA_SIMULAR='0', PYTHONDONTWRITEBYTECODE='1')
        for nome in ('JANGADA_PAPEL', 'JANGADA_PAPEL_BLOQUEIO', 'JANGADA_PAPEL_AJUSTE', 'JANGADA_INTERFACE',
                     'JANGADA_CONFIG', 'JANGADA_ESTADO'):
            self.ambiente.pop(nome, None)

    def comando(self, nome, texto):
        arquivo = self.falsos / nome
        arquivo.write_text(texto)
        arquivo.chmod(0o755)

    def conf(self, texto):
        (self.config / 'jangada.conf').write_text(texto)

    def valores(self):
        r = subprocess.run(['bash', '-c', 'source "$1"; printf "%s\\n%s\\n" "$JANGADA_PAPEL" "$JANGADA_PAPEL_BLOQUEIO"',
                            'ensaio', str(self.repo / 'bin/jangada-shell-config')],
                           env=self.ambiente, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.split('\n')[:2]

    def aplicar(self):
        r = subprocess.run([str(self.repo / 'bin/jangada-tema'), '--aplicar-papel'], env=self.ambiente,
                           cwd=self.raiz, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=40)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def fundos_bloqueio(self):
        texto = (self.config / 'hyprlock/papeis.conf').read_text()
        return dict(zip(re.findall(r'monitor = (.*)', texto), re.findall(r'path = (.*)', texto)))

    def swaybg(self):
        arquivo = self.raiz / 'swaybg'
        return arquivo.read_text().splitlines() if arquivo.exists() else []

    def versao(self, imagem, medida):
        # Mesma chave do papel_para_tela: caminho e data da imagem.
        chave = subprocess.run(['sha1sum'], input=f'{imagem} {int(imagem.stat().st_mtime)}',
                               capture_output=True, text=True, check=True).stdout[:12]
        return str(self.estado / 'papel' / f'{chave}-{medida}-espelho.png')

    def conferir_area(self, area):
        self.assertEqual(self.swaybg(), [f'-o * -i {area} -m fill -o DP-1 -i {area} -m fill '
                                         f'-o HDMI-A-1 -i {self.versao(area, "2560x1080")} -m fill '
                                         f'-o DP-2 -i {self.versao(area, "3440x1440")} -m fill'])

    def padrao_por_tela(self):
        return {'DP-1': str(self.padrao), 'HDMI-A-1': str(self.largo), 'DP-2': str(self.largo)}

    def definir_tema(self, slug):
        (self.estado / 'tema').mkdir(parents=True, exist_ok=True)
        (self.estado / 'tema/estado.json').write_text(json.dumps({
            'versao': 1, 'atual': slug, 'ultimo_nomeado': slug, 'papeis': {},
        }), encoding='utf-8')

    def test_configuracao_resolve_o_bloqueio(self):
        self.assertEqual(self.valores(), ['', ''])
        for texto in ('JANGADA_INTERFACE=componentes\n', 'JANGADA_PAPEL=\nJANGADA_PAPEL_BLOQUEIO=\n'):
            self.conf(texto)
            self.assertEqual(self.valores(), ['', ''])
        propria = str(self.imagens / 'propria.png')
        self.conf(f'JANGADA_PAPEL={self.imagens}/area.png\nJANGADA_PAPEL_BLOQUEIO={propria}\n')
        self.assertEqual(self.valores(), [str(self.imagens / 'area.png'), propria])
        self.conf('JANGADA_PAPEL_BLOQUEIO=/imagem/ausente.png\n')
        self.assertEqual(self.valores(), ['', '/imagem/ausente.png'])

    def test_padrao_no_bloqueio_e_area_de_trabalho_com_o_papel(self):
        area = self.imagens / 'area.png'
        self.definir_tema('crepusculo')
        self.conf(f'JANGADA_PAPEL={area}\n')
        self.aplicar()
        self.assertEqual(self.fundos_bloqueio(), self.padrao_por_tela())
        # As duas versões do bloqueio do tema cabem nas telas sem ajuste; só a área de trabalho é ajustada.
        self.assertEqual((self.raiz / 'magick').read_text().splitlines(), [f'{area}[0]', f'{area}[0]'])
        self.conferir_area(area)
        self.assertEqual((self.config / 'jangada.conf').read_text(), f'JANGADA_PAPEL={area}\n')

    def test_caminho_proprio_no_bloqueio(self):
        area, propria = self.imagens / 'area.png', self.imagens / 'propria.png'
        self.definir_tema('crepusculo')
        self.conf(f'JANGADA_PAPEL={area}\nJANGADA_PAPEL_BLOQUEIO={propria}\n')
        self.aplicar()
        self.assertEqual(self.fundos_bloqueio(), {'DP-1': str(propria),
                                                  'HDMI-A-1': self.versao(propria, '2560x1080'),
                                                  'DP-2': self.versao(propria, '3440x1440')})
        self.conferir_area(area)

    def test_bloqueio_ausente_ou_ilegivel_usa_o_papel(self):
        area = self.imagens / 'area.png'
        esperado = {'DP-1': str(area), 'HDMI-A-1': self.versao(area, '2560x1080'),
                    'DP-2': self.versao(area, '3440x1440')}
        self.conf(f'JANGADA_PAPEL={area}\nJANGADA_PAPEL_BLOQUEIO={self.imagens}/ilegivel.png\n')
        self.aplicar()
        self.assertEqual(self.fundos_bloqueio(), esperado)
        self.conferir_area(area)
        (self.raiz / 'swaybg').unlink()
        self.conf(f'JANGADA_PAPEL={area}\n')
        self.aplicar()
        self.assertEqual(self.fundos_bloqueio(), esperado)
        self.conferir_area(area)

    def test_bloqueio_sem_papel_e_no_noctalia(self):
        self.definir_tema('crepusculo')
        esperado = self.padrao_por_tela()
        self.aplicar()
        self.assertEqual(self.fundos_bloqueio(), esperado)
        self.assertEqual(self.swaybg(), [])
        (self.config / 'hyprlock/papeis.conf').unlink()
        self.conf(f'JANGADA_INTERFACE=noctalia\nJANGADA_PAPEL={self.imagens}/area.png\n')
        self.aplicar()
        self.assertEqual(self.fundos_bloqueio(), esperado)
        self.assertEqual(self.swaybg(), [])

    def test_sem_a_versao_21x9_o_padrao_e_ajustado(self):
        self.definir_tema('crepusculo')
        self.largo.unlink()
        self.aplicar()
        self.assertEqual(self.fundos_bloqueio(), {'DP-1': str(self.padrao),
                                                  'HDMI-A-1': self.versao(self.padrao, '2560x1080'),
                                                  'DP-2': self.versao(self.padrao, '3440x1440')})

    def test_login_continua_com_o_papel(self):
        area = self.imagens / 'area.png'
        (self.imagens / 'area.png').write_bytes(b'area')
        self.conf(f'JANGADA_PAPEL={area}\nJANGADA_PAPEL_BLOQUEIO={self.imagens}/propria.png\n')
        destino = self.raiz / 'tema-login'
        destino.mkdir()
        r = subprocess.run(['bash', '-c', 'source "$0" --ajuda >/dev/null; preparar_tema "$1"',
                            str(self.repo / 'bin/jangada-sddm'), str(destino)],
                           env=self.ambiente, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((destino / 'fundo.png').read_bytes(), b'area')
        conf = (destino / 'theme.conf.user').read_text()
        self.assertIn(f'papel_origem={area}\n', conf)
        self.assertIn('fundo=fundo.png\n', conf)
        self.assertNotIn('propria', conf)


unittest.main(verbosity=2)
PY
