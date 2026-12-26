#!/usr/bin/env python3
"""Gravações da configuração com links em pastas descartáveis."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
CASOS = {
    '202610121200-barra-sambura.sh': '{"modules-left":["custom/menu"]}',
    '202610171200-barra-sem-sambura.sh': '{"modules-left":["custom/sambura"],"custom/sambura":{}}',
    '202610172200-barra-catamara.sh': '{"modules-left":["custom/menu","custom/indicadores"]}',
    '202610172210-barra-catamara-estilo.sh': runpy.run_path(
        str(REPO / 'testes/barra-catamara-estilo.py'))['BLOCO'],
    '202610250000-barra-sem-catamara.sh': '{"modules-left":["custom/catamara"]}',
    '202612261200-barra-miniplayer.sh': '{"modules-left":["custom/agentes"]}',
    'jangada-vidro': 'window#waybar { color: red; }\n',
    'gravar_configuracao': 'antes',
}


class Links(unittest.TestCase):
    def conferir(self, nome, antes, tipo):
        with tempfile.TemporaryDirectory() as pasta:
            tmp = Path(pasta)
            config = tmp / 'config/jangada'
            config.mkdir(parents=True)
            if tipo == 'raiz':
                config.rmdir()
                (tmp / 'real').mkdir()
                config.symlink_to(tmp / 'real', target_is_directory=True)
            (config / 'waybar').mkdir()
            (config / 'jangada.conf').write_text('JANGADA_INTERFACE=componentes\n')
            arquivo = 'style.css' if nome == 'jangada-vidro' or 'estilo' in nome else 'config.jsonc'
            alvo = config / 'waybar' / arquivo
            fora = tmp / 'config/jangada-outra'
            fora.mkdir()
            if tipo == 'pasta':
                alvo.parent.rmdir()
                alvo.parent.symlink_to(fora, target_is_directory=True)
                real = fora / arquivo
            else:
                real = (fora if tipo in ('fora', 'ausente', 'sequencia') else config) / arquivo
                alvo.symlink_to(real)
            if tipo != 'ausente':
                real.write_text(antes)
            repo = tmp / 'repo'
            for diretorio in ('install', 'migrations', 'waybar'):
                (repo / diretorio).mkdir(parents=True)
            shutil.copy(REPO / 'install/lib.sh', repo / 'install/lib.sh')
            (repo / 'waybar/config.jsonc').write_text(
                '{"custom/sambura":{}}')
            if nome == 'jangada-vidro':
                comando = [str(REPO / 'bin' / nome), '--arquivos']
                (config / 'fuzzel').mkdir()
                (config / 'fuzzel/fuzzel.ini').write_text('background=123456\n')
            elif nome == 'gravar_configuracao':
                (tmp / 'novo').write_text('depois')
                comando = ['bash', '-c', 'source "$1"; gravar_configuracao "$2" "$3"',
                           'teste', str(repo / 'install/lib.sh'), str(tmp / 'novo'), str(alvo)]
            else:
                shutil.copy(REPO / 'migrations' / nome, repo / 'migrations' / nome)
                comando = ['bash', str(repo / 'migrations' / nome)]
            temporarios = tmp / 'temporarios'
            temporarios.mkdir()
            env = dict(os.environ, XDG_CONFIG_HOME=str(tmp / 'config'),
                       XDG_STATE_HOME=str(tmp / 'estado'), JANGADA_PATH=str(REPO),
                       JANGADA_SIMULAR='0', TMPDIR=str(temporarios))
            if tipo in ('copia', 'disco', 'reserva'):
                falha = tmp / 'falha.sh'
                falha.write_text('date() { echo teste; }\n' + {
                    'copia': 'cp() { return 1; }\n', 'disco': 'mkdir() { return 1; }\n',
                }.get(tipo, ''))
                env['BASH_ENV'] = str(falha)
                if tipo == 'reserva':
                    (fora / 'reserva').write_text('intacto')
                    (real.parent / (real.name + '.jangada-teste.bak')).symlink_to(fora / 'reserva')
            if tipo == 'sequencia':
                (repo / 'bin').mkdir()
                for binario in ('jangada-shell-config', 'jangada-shell-migrar'):
                    shutil.copy(REPO / 'bin' / binario, repo / 'bin' / binario)
                (repo / 'migrations/999-segunda.sh').write_text('touch "$JANGADA_ESTADO/segunda"\n')
                comando = [str(repo / 'bin/jangada-shell-migrar')]
                env['JANGADA_PATH'] = str(repo)
            resultado = subprocess.run(comando, env=env, capture_output=True, text=True)
            externo = tipo in ('fora', 'pasta', 'ausente', 'sequencia')
            esperado = (2 if nome == 'gravar_configuracao' else int(nome == 'jangada-vidro')) if externo else int(
                tipo in ('copia', 'disco', 'reserva'))
            self.assertEqual(resultado.returncode, esperado, resultado.stdout + resultado.stderr)
            self.assertEqual(list(temporarios.iterdir()), [], resultado.stderr)
            self.assertTrue(alvo.is_symlink() or tipo == 'pasta')
            if externo:
                if tipo == 'ausente':
                    self.assertFalse(real.exists())
                else:
                    self.assertEqual(real.read_text(), antes, resultado.stdout + resultado.stderr)
                self.assertEqual(list(fora.iterdir()), [] if tipo == 'ausente' else [real])
                self.assertIn('fora de', resultado.stderr)
                self.assertFalse(list(alvo.parent.glob(alvo.name + '.jangada-*.bak')))
                if nome == 'jangada-vidro':
                    self.assertEqual((config / 'fuzzel/fuzzel.ini').read_text(), 'background=123456e0\n')
                if tipo == 'sequencia':
                    self.assertTrue((tmp / 'estado/jangada/segunda').is_file())
                    self.assertEqual(len(list((tmp / 'estado/jangada/migracoes').iterdir())), 2)
            elif esperado == 1:
                self.assertEqual(real.read_text(), antes)
                self.assertEqual(list(fora.iterdir()), [fora / 'reserva'] if tipo == 'reserva' else [])
                if tipo == 'reserva':
                    self.assertEqual((fora / 'reserva').read_text(), 'intacto')
                if nome == '202612261200-barra-miniplayer.sh':
                    self.assertNotIn('para ter a música', resultado.stderr)
            else:
                self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)
                self.assertNotEqual(real.read_text(), antes)
                copias = list(real.parent.glob(real.name + '.jangada-*.bak'))
                self.assertEqual(len(copias), 1)
                self.assertFalse(copias[0].is_symlink())
                self.assertEqual(copias[0].read_text(), antes)

    def test_links_externos_recusados(self):
        for nome, antes in CASOS.items():
            for tipo in ('fora', 'pasta'):
                with self.subTest(nome=nome, tipo=tipo):
                    self.conferir(nome, antes, tipo)

    def test_links_internos_e_raiz_resolvida(self):
        for nome, antes in CASOS.items():
            for tipo in ('dentro', 'raiz'):
                with self.subTest(nome=nome, tipo=tipo):
                    self.conferir(nome, antes, tipo)

    def test_estilo_ausente_fora_nao_e_criado(self):
        self.conferir('jangada-vidro', '', 'ausente')

    def test_falhas_de_copia_disco_e_reserva(self):
        for nome, antes in CASOS.items():
            for tipo in ('copia', 'disco', 'reserva'):
                with self.subTest(nome=nome, tipo=tipo):
                    self.conferir(nome, antes, tipo)

    def test_sequencia_continua_apos_link_externo(self):
        nome = '202610171200-barra-sem-sambura.sh'
        self.conferir(nome, CASOS[nome], 'sequencia')


if __name__ == '__main__':
    unittest.main()
