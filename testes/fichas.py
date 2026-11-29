#!/usr/bin/env python3
"""Contraste real, reserva e migração sem alterar configurações existentes."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

sys.dont_write_bytecode = True
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'default'))
from visual.fichas import PADRAO, ESTADOS, contraste, diagnosticar, validar


class Fichas(unittest.TestCase):
    def conferir(self, dados):
        for modo, cores in dados.items():
            for fundo in ('superficie', 'superficie_elevada'):
                for texto in ('texto', 'texto_suave'):
                    self.assertGreaterEqual(contraste(cores[texto], cores[fundo]), 4.5)
                for cor in ESTADOS[modo].values():
                    self.assertGreaterEqual(contraste(cor, cores[fundo]), 4.5)
            self.assertGreaterEqual(contraste(cores['primaria'], cores['superficie']), 4.5)
            self.assertGreaterEqual(contraste(cores['texto_primario'], cores['primaria']), 4.5)

    def test_diagnostico_preserva_a_decisao_do_validador(self):
        self.assertEqual(diagnosticar(PADRAO), [])
        ruim = {modo: dict(cores) for modo, cores in PADRAO.items()}
        ruim['dark']['texto_suave'] = ruim['dark']['superficie_elevada']
        erros = diagnosticar(ruim)
        self.assertTrue(any('texto_suave' in erro and 'superficie_elevada' in erro
                            and 'contraste 1.000:1' in erro for erro in erros))
        self.assertTrue(all(erro.startswith('dark:') for erro in erros))
        self.assertEqual(validar(ruim), PADRAO)

    def test_reserva_e_paleta_sem_contraste(self):
        self.conferir(PADRAO)
        ruim = {modo: {k: '#808080' for k in cores} for modo, cores in PADRAO.items()}
        self.assertEqual(validar(ruim), PADRAO)
        self.assertEqual(validar({'dark': {'texto': 'url(externo)'}}), PADRAO)

    def test_crepusculo_preserva_sete_fichas_nos_dois_modos(self):
        paleta = json.loads((RAIZ / 'default/paletas/crepusculo.json').read_text())
        self.assertEqual(set(paleta), {'versao', 'nome', 'padrao', 'dark', 'light'})
        self.assertEqual(paleta['versao'], 1)
        self.assertEqual(paleta['nome'], 'crepusculo')
        self.assertEqual(paleta['padrao'], 'dark')
        papeis = {'superficie': 'surface', 'superficie_elevada': 'surface_container',
                  'texto': 'on_surface', 'texto_suave': 'on_surface_variant',
                  'primaria': 'primary', 'texto_primario': 'on_primary', 'atencao': 'tertiary'}
        esperadas = {
            'dark': {'superficie': '#300A24', 'superficie_elevada': '#442035',
                     'texto': '#EADBC9', 'texto_suave': '#A3A8BD', 'primaria': '#E08AA8',
                     'texto_primario': '#180F1B', 'atencao': '#FFC857'},
            'light': {'superficie': '#F7EEE4', 'superficie_elevada': '#EADBC9',
                      'texto': '#300A24', 'texto_suave': '#5A4654', 'primaria': '#9C3A62',
                      'texto_primario': '#FFFFFF', 'atencao': '#7A5400'},
        }
        entradas = {}
        for modo in esperadas:
            with self.subTest(modo=modo):
                self.assertEqual(set(paleta[modo]), set(papeis.values()) | {
                    'primary_container', 'on_primary_container', 'error', 'outline_variant', 'shadow'})
                entradas[modo] = {ficha: paleta[modo][papel] for ficha, papel in papeis.items()}
                self.assertEqual(entradas[modo], esperadas[modo])
                self.assertNotEqual(esperadas[modo], PADRAO[modo])
        self.conferir(entradas)
        self.assertEqual(validar(entradas), esperadas)

    def test_crepusculo_original_rejeitada_por_contraste(self):
        original = {'superficie': '#300A24', 'superficie_elevada': '#442035',
                    'texto': '#EADBC9', 'texto_suave': '#7F849C', 'primaria': '#C65C82',
                    'texto_primario': '#EADBC9', 'atencao': '#FFC857'}
        self.assertEqual(set(original), set(PADRAO['dark']))
        for cor in original.values():
            self.assertRegex(cor, r'^#[0-9A-F]{6}$')
        for texto, fundo in [('primaria', 'superficie'), ('texto_primario', 'primaria'),
                             ('texto_suave', 'superficie_elevada')]:
            with self.subTest(par=(texto, fundo)):
                self.assertLess(contraste(original[texto], original[fundo]), 4.5)
        resultado = validar({'dark': original, 'light': PADRAO['light']})
        self.assertNotEqual(resultado['dark'], original)
        self.assertEqual(resultado, PADRAO)

    def test_gravacao_recupera_arquivo_ausente_e_json_invalido(self):
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / 'fichas.json'
            for conteudo in (None, '{inválido'):
                if conteudo is not None:
                    destino.write_text(conteudo)
                resposta = subprocess.run([sys.executable, str(RAIZ / 'default/visual/fichas.py'), str(destino)],
                                          capture_output=True, text=True, timeout=10)
                self.assertEqual(resposta.returncode, 0, resposta.stderr)
                self.assertEqual(json.loads(destino.read_text()), PADRAO)
                self.assertIn('paleta de reserva', resposta.stderr)
                self.assertNotIn('Traceback', resposta.stderr)

    def test_uso_invalido_sem_traceback(self):
        for argumentos in ([], ['um', 'dois']):
            with self.subTest(argumentos=argumentos):
                resposta = subprocess.run([sys.executable, str(RAIZ / 'default/visual/fichas.py'), *argumentos],
                                          capture_output=True, text=True, timeout=10)
                self.assertNotEqual(resposta.returncode, 0)
                self.assertIn('uso:', resposta.stderr)
                self.assertNotIn('Traceback', resposta.stderr)

    def test_tema_simulado_nao_grava_nem_recarrega(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            ambiente = dict(os.environ, JANGADA_PATH=str(RAIZ), XDG_CONFIG_HOME=str(pasta / 'config'),
                            XDG_STATE_HOME=str(pasta / 'estado'), JANGADA_SIMULAR='1')
            for argumentos in (['--cor', '#4f8fba'], [str(pasta / 'ausente.png')]):
                resposta = subprocess.run([str(RAIZ / 'bin/jangada-tema'), *argumentos], env=ambiente,
                                          capture_output=True, text=True, timeout=10)
                self.assertEqual(resposta.returncode, 0, resposta.stderr)
                self.assertIn('[simulação]', resposta.stdout)
                self.assertEqual(list(pasta.iterdir()), [])

    @unittest.skipUnless(shutil.which('matugen'), 'matugen ausente')
    def test_tres_imagens_dois_modos_com_matugen_real(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            cfg = pasta / 'config.toml'
            destino = pasta / 'fichas.json'
            cfg.write_text('[config]\nversion_check = false\n[templates.fichas]\ninput_path = '
                           + json.dumps(str(RAIZ / 'default/matugen/modelos/fichas.json'))
                           + '\noutput_path = ' + json.dumps(str(destino)) + '\n')
            for nome, rgb in [('azul', (79, 143, 186)), ('vermelho', (186, 45, 45)), ('cinza', (128, 128, 128))]:
                def chunk(tipo, dados):
                    return struct.pack('!I', len(dados)) + tipo + dados + struct.pack('!I', zlib.crc32(tipo + dados))
                imagem = pasta / (nome + '.png')
                imagem.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!IIBBBBB', 32, 32, 8, 2, 0, 0, 0))
                                   + chunk(b'IDAT', zlib.compress((b'\0' + bytes(rgb) * 32) * 32)) + chunk(b'IEND', b''))
                resposta = subprocess.run(['matugen', 'image', str(imagem), '-c', str(cfg), '-m', 'dark',
                                           '-t', 'scheme-fidelity', '--source-color-index', '0'],
                                          capture_output=True, text=True, timeout=20)
                self.assertEqual(resposta.returncode, 0, resposta.stderr)
                dados = json.loads(destino.read_text())
                self.assertEqual(set(dados), {'dark', 'light'})
                self.conferir(dados)
                self.conferir(validar(dados))

    def test_migracao_repetivel_simulada_preserva_personalizacao(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            destino = pasta / 'config/jangada/fichas.json'
            ambiente = dict(os.environ, JANGADA_PATH=str(RAIZ), XDG_CONFIG_HOME=str(pasta / 'config'),
                            XDG_STATE_HOME=str(pasta / 'estado'), JANGADA_SIMULAR='1')
            comando = [str(RAIZ / 'migrations/202610081200-fichas-visuais.sh')]
            subprocess.run(comando, env=ambiente, check=True, capture_output=True)
            self.assertFalse(destino.exists())
            ambiente['JANGADA_SIMULAR'] = '0'
            subprocess.run(comando, env=ambiente, check=True, capture_output=True)
            self.assertEqual(json.loads(destino.read_text()), PADRAO)
            destino.write_text('personalização')
            subprocess.run(comando, env=ambiente, check=True, capture_output=True)
            self.assertEqual(destino.read_text(), 'personalização')


if __name__ == '__main__':
    unittest.main()
