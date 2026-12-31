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
from unittest.mock import patch
import zlib

sys.dont_write_bytecode = True
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'default'))
from visual.fichas import (PADRAO, ESTADOS, carregar, carregar_com_diagnostico, contraste, diagnosticar,
                           diagnosticar_modos, validar)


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

    def copia_padrao(self):
        return {modo: dict(cores) for modo, cores in PADRAO.items()}

    def test_diagnostico_legado_mantem_textos_e_ordem(self):
        ruim = self.copia_padrao()
        ruim['light']['texto_suave'] = ruim['light']['superficie_elevada']
        ruim['dark']['primaria'] = 'azul'
        self.assertEqual(diagnosticar(ruim), [
            'dark: formato de cores inválido',
            'light: texto_suave (#ebeef3) / superficie (#f7f9ff): contraste 1.105:1, mínimo 4.5:1',
            'light: texto_suave (#ebeef3) / superficie_elevada (#ebeef3): contraste 1.000:1, mínimo 4.5:1'])
        self.assertEqual(diagnosticar({}), ['dark: formato de cores inválido', 'light: formato de cores inválido'])
        self.assertEqual(diagnosticar([]), ['dark: formato de cores inválido', 'light: formato de cores inválido'])

    def test_diagnostico_por_modo_aceita_valido_e_igual_a_reserva(self):
        self.assertEqual(diagnosticar_modos(PADRAO), {'dark': None, 'light': None})
        outra = self.copia_padrao()
        outra['dark']['primaria'] = '#A0D0F8'
        self.assertEqual(diagnosticar_modos(outra), {'dark': None, 'light': None})
        self.assertEqual(validar(outra)['dark']['primaria'], '#A0D0F8')

    def test_diagnostico_por_modo_afeta_so_o_modo_ruim(self):
        ruim = self.copia_padrao()
        ruim['dark']['texto_suave'] = ruim['dark']['superficie_elevada']
        resultado = diagnosticar_modos(ruim)
        self.assertIsNone(resultado['light'])
        self.assertEqual(resultado['dark']['causa'], 'contraste')
        self.assertIn('texto_suave (#1c2024) e superficie (#101417)', resultado['dark']['texto'])
        self.assertIn('1,12:1, mínimo 4,5:1', resultado['dark']['texto'])
        self.assertIn('mais 1 par reprovado', resultado['dark']['texto'])
        self.assertEqual(validar(ruim)['dark'], PADRAO['dark'])

    def test_diagnostico_por_modo_nunca_arredonda_para_o_minimo(self):
        # Razão logo abaixo de 4,5 não pode aparecer como "4,50:1, mínimo 4,5:1".
        with patch('visual.fichas.contraste', return_value=4.4999):
            texto = diagnosticar_modos(PADRAO)['dark']['texto']
        self.assertIn('4,49:1, mínimo 4,5:1', texto)

    def test_diagnostico_por_modo_distingue_formato(self):
        sem_modo = {'dark': dict(PADRAO['dark'])}
        self.assertEqual(diagnosticar_modos(sem_modo)['light'], {
            'causa': 'formato', 'texto': 'o arquivo não tem o objeto de cores deste modo'})
        self.assertIsNone(diagnosticar_modos(sem_modo)['dark'])
        campos = self.copia_padrao()
        del campos['light']['texto']
        campos['light']['primaria'] = 'url(externo)'
        campos['light']['atencao'] = 7
        self.assertEqual(diagnosticar_modos(campos)['light'], {
            'causa': 'formato', 'texto': 'campos ausentes ou fora do formato #RRGGBB: texto, primaria, atencao'})
        for raiz in ([], 'texto', 3, None):
            with self.subTest(raiz=raiz):
                for achado in diagnosticar_modos(raiz).values():
                    self.assertEqual(achado['causa'], 'formato')
                    self.assertIn('não é um objeto JSON', achado['texto'])

    def test_carregar_com_diagnostico_distingue_as_quatro_causas(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            ruim = self.copia_padrao()
            ruim['light']['texto'] = ruim['light']['superficie']
            casos = [
                ('ausente', None, {'dark': 'ausente', 'light': 'ausente'}),
                ('invalido', '{inválido', {'dark': 'leitura', 'light': 'leitura'}),
                ('bytes', b'\xff\xfe\x00', {'dark': 'leitura', 'light': 'leitura'}),
                ('raiz', '[]', {'dark': 'formato', 'light': 'formato'}),
                ('um_modo', json.dumps({'dark': PADRAO['dark']}), {'dark': None, 'light': 'formato'}),
                ('contraste', json.dumps(ruim), {'dark': None, 'light': 'contraste'}),
                ('aceito', json.dumps(self.copia_padrao()), {'dark': None, 'light': None}),
            ]
            for nome, conteudo, esperado in casos:
                with self.subTest(nome):
                    arquivo = pasta / (nome + '.json')
                    if isinstance(conteudo, bytes):
                        arquivo.write_bytes(conteudo)
                    elif conteudo is not None:
                        arquivo.write_text(conteudo)
                    cores, diagnostico = carregar_com_diagnostico(arquivo)
                    self.assertEqual({m: d and d['causa'] for m, d in diagnostico.items()}, esperado)
                    self.assertEqual(cores, carregar(arquivo))
                    self.assertEqual(set(cores), {'dark', 'light'})
                    for achado in diagnostico.values():
                        self.assertTrue(achado is None or achado['texto'])
            self.assertIn(' não existe', carregar_com_diagnostico(pasta / 'ausente.json')[1]['dark']['texto'])
            self.assertIn('JSON válido', carregar_com_diagnostico(pasta / 'invalido.json')[1]['dark']['texto'])
            self.assertEqual(carregar_com_diagnostico(pasta / 'um_modo.json')[0]['light'], PADRAO['light'])
            texto = carregar_com_diagnostico(pasta / 'contraste.json')[1]['light']['texto']
            self.assertIn('texto (#f7f9ff) e superficie (#f7f9ff)', texto)

    def test_arquivo_ilegivel_por_permissao_ou_diretorio_e_causa_de_leitura(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta / 'fichas.json').mkdir()
            for modo, achado in carregar_com_diagnostico(pasta / 'fichas.json')[1].items():
                self.assertEqual(achado['causa'], 'leitura', modo)
                self.assertIn('não foi possível ler', achado['texto'])

    def test_arquivo_padrao_vem_de_xdg_config_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            antigo = os.environ.get('XDG_CONFIG_HOME')
            os.environ['XDG_CONFIG_HOME'] = tmp
            try:
                self.assertEqual(carregar_com_diagnostico()[1]['dark']['causa'], 'ausente')
                (Path(tmp) / 'jangada').mkdir()
                (Path(tmp) / 'jangada/fichas.json').write_text(json.dumps(self.copia_padrao()))
                self.assertEqual(carregar_com_diagnostico()[1], {'dark': None, 'light': None})
            finally:
                if antigo is None:
                    os.environ.pop('XDG_CONFIG_HOME')
                else:
                    os.environ['XDG_CONFIG_HOME'] = antigo

    def test_saida_json_da_linha_de_comando_nao_muda_com_diagnostico(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruim = self.copia_padrao()
            ruim['dark']['texto'] = ruim['dark']['superficie']
            for nome, conteudo in (('ausente', None), ('invalido', '{x'), ('ruim', json.dumps(ruim)),
                                   ('aceito', json.dumps(self.copia_padrao()))):
                with self.subTest(nome):
                    config = Path(tmp) / nome
                    (config / 'jangada').mkdir(parents=True)
                    if conteudo is not None:
                        (config / 'jangada/fichas.json').write_text(conteudo)
                    resposta = subprocess.run([sys.executable, str(RAIZ / 'default/visual/fichas.py'), '--json'],
                                              capture_output=True, text=True, timeout=10,
                                              env=dict(os.environ, XDG_CONFIG_HOME=str(config)))
                    self.assertEqual(resposta.returncode, 0, resposta.stderr)
                    self.assertEqual(resposta.stderr, '')
                    self.assertEqual(json.loads(resposta.stdout), PADRAO)
                    self.assertEqual(resposta.stdout, json.dumps(PADRAO) + '\n')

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

    def test_lumon_e_tokyo_night_preservam_sete_fichas_nos_dois_modos(self):
        papeis = {'superficie': 'surface', 'superficie_elevada': 'surface_container',
                  'texto': 'on_surface', 'texto_suave': 'on_surface_variant',
                  'primaria': 'primary', 'texto_primario': 'on_primary', 'atencao': 'tertiary'}
        extras = {'primary_container', 'on_primary_container', 'error', 'outline_variant', 'shadow'}
        esperadas_por_paleta = {
            'lumon': {
                'dark': {'superficie': '#101b21', 'superficie_elevada': '#1b2d40',
                         'texto': '#d6e2ee', 'texto_suave': '#93b3c9', 'primaria': '#8bc9eb',
                         'texto_primario': '#0b1216', 'atencao': '#ffc857'},
                'light': {'superficie': '#f2f7fa', 'superficie_elevada': '#e2edf4',
                          'texto': '#101b21', 'texto_suave': '#304860', 'primaria': '#1b5e82',
                          'texto_primario': '#ffffff', 'atencao': '#7a5400'},
            },
            'tokyo-night': {
                'dark': {'superficie': '#13141c', 'superficie_elevada': '#24283b',
                         'texto': '#a9b1d6', 'texto_suave': '#909cc8', 'primaria': '#7aa2f7',
                         'texto_primario': '#0e0e14', 'atencao': '#e0af68'},
                'light': {'superficie': '#f2f3f8', 'superficie_elevada': '#e4e6f0',
                          'texto': '#1a1b26', 'texto_suave': '#414868', 'primaria': '#2e58b8',
                          'texto_primario': '#ffffff', 'atencao': '#7a5200'},
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            for nome, esperadas in esperadas_por_paleta.items():
                with self.subTest(paleta=nome):
                    paleta = json.loads((RAIZ / f'default/paletas/{nome}.json').read_text())
                    self.assertEqual(set(paleta), {'versao', 'nome', 'padrao', 'dark', 'light'})
                    self.assertEqual(paleta['versao'], 1)
                    self.assertEqual(paleta['nome'], nome)
                    self.assertEqual(paleta['padrao'], 'dark')
                    entradas = {}
                    for modo in ('dark', 'light'):
                        self.assertEqual(set(paleta[modo]), set(papeis.values()) | extras)
                        entradas[modo] = {ficha: paleta[modo][papel] for ficha, papel in papeis.items()}
                        self.assertEqual(entradas[modo], esperadas[modo])
                        self.assertNotEqual(esperadas[modo], PADRAO[modo])
                        self.assertGreaterEqual(
                            contraste(paleta[modo]['on_primary_container'], paleta[modo]['primary_container']), 4.5)
                        for fundo in ('surface', 'surface_container'):
                            self.assertGreaterEqual(contraste(paleta[modo]['error'], paleta[modo][fundo]), 4.5)
                    self.conferir(entradas)
                    self.assertEqual(validar(entradas), esperadas)
                    self.assertEqual(diagnosticar_modos(entradas), {'dark': None, 'light': None})
                    arquivo = Path(tmp) / f'{nome}.json'
                    arquivo.write_text(json.dumps(entradas))
                    cores, diagnostico = carregar_com_diagnostico(arquivo)
                    self.assertEqual(cores, esperadas)
                    self.assertEqual(diagnostico, {'dark': None, 'light': None})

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
