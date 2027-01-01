#!/usr/bin/env python3
"""Confere a retirada do jangada-menu: o padrão, a migração da barra e o jangada-area-transferencia.

A migração roda sobre cópias numa pasta temporária. O comando roda com
cliphist, fuzzel e wl-copy falsos, sem tocar na área de transferência real.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
MIGRACAO = REPO / 'migrations/202701011500-barra-sem-menu.sh'
COMANDO = REPO / 'bin/jangada-area-transferencia'
MODULO = 'custom/menu'
COMENTARIO = '''  // Ponto de entrada do menu central do jangada na barra.
  // Clique abre o menu fuzzel; clique direito abre o terminal.
'''
DEFINICAO = '''  "custom/menu": {
    "format": "󱒅",
    "tooltip": true,
    "tooltip-format": "Menu Jangada (botão direito: terminal)",
    "on-click": "setsid -f $JANGADA_PATH/bin/jangada-menu",
    "on-click-right": "setsid -f $JANGADA_PATH/bin/jangada-terminal"
  },

'''
# A mesma definição numa linha, para os casos pequenos.
CURTA = '"custom/menu": {"on-click": "setsid -f $JANGADA_PATH/bin/jangada-menu"}'


def carregar(texto):
    """Lê JSONC por um caminho próprio, sem o leitor da migração."""
    texto = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*[\s\S]*?\*/', lambda m: m[1] or '', texto)
    return json.loads(re.sub(r',(\s*[}\]])', r'\1', texto))


class Padrao(unittest.TestCase):
    def test_sem_o_menu(self):
        self.assertFalse((REPO / 'bin/jangada-menu').exists())
        barra = (REPO / 'waybar/config.jsonc').read_text()
        self.assertEqual(carregar(barra)['modules-left'][0], 'hyprland/workspaces')
        for arquivo in ('waybar/config.jsonc', 'waybar/base.css', 'bin/jangada-barra', 'bin/jangada-importar',
                        'hyprland/atalhos.lua'):
            with self.subTest(arquivo):
                self.assertNotRegex((REPO / arquivo).read_text(), 'jangada-menu|custom[/-]menu')

    def test_atalhos(self):
        atalhos = (REPO / 'hyprland/atalhos.lua').read_text()
        self.assertIn('" + ESCAPE", "Menu de energia", j.cmd("jangada-energia"))', atalhos)
        self.assertIn('" + V", "Histórico da área de transferência", j.cmd("jangada-area-transferencia"))', atalhos)


class Migracao(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.tmp = Path(pasta.name)
        self.alvo = self.tmp / 'jangada/waybar/config.jsonc'
        self.alvo.parent.mkdir(parents=True)
        self.ambiente = dict(os.environ, HOME=str(self.tmp), XDG_CONFIG_HOME=str(self.tmp), JANGADA_PATH=str(REPO),
                             JANGADA_SIMULAR='0')
        self.padrao = (REPO / 'waybar/config.jsonc').read_text()
        # A barra de antes: o padrão atual com o botão de volta.
        self.antiga = self.padrao.replace('"modules-left": [', '"modules-left": ["custom/menu", ', 1)
        self.antiga = self.antiga.replace('  "hyprland/workspaces": {',
                                          COMENTARIO + DEFINICAO + '  "hyprland/workspaces": {', 1)
        self.assertIn(MODULO, carregar(self.antiga))

    def migrar(self, **ambiente):
        return subprocess.run(['bash', str(MIGRACAO)], env=self.ambiente | ambiente, capture_output=True, text=True,
                              timeout=30)

    def copias(self):
        return list(self.alvo.parent.glob('config.jsonc.jangada-*.bak'))

    def conferir(self, antes, esperado, aviso=False):
        """Migra; confere o texto, a cópia de segurança e a segunda rodada sem efeito."""
        for copia in self.copias():
            copia.unlink()
        self.alvo.write_bytes(antes.encode())
        resultado = self.migrar()
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(bool(resultado.stderr), aviso, resultado.stderr)
        self.assertEqual(self.alvo.read_bytes().decode(), esperado)
        self.assertEqual([c.read_bytes().decode() for c in self.copias()], [antes])
        segunda = self.migrar()
        self.assertEqual(segunda.returncode, 0, segunda.stderr)
        self.assertIn('nada a migrar', segunda.stdout)
        self.assertEqual(self.alvo.read_bytes().decode(), esperado)
        self.assertEqual(len(self.copias()), 1)

    def mantido(self, antes, aviso):
        """Sai com 0 e com o aviso, sem mudar o arquivo nem deixar cópia."""
        antes = antes if isinstance(antes, bytes) else antes.encode()
        self.alvo.write_bytes(antes)
        resultado = self.migrar()
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn(aviso, resultado.stderr)
        self.assertIn(str(self.alvo), resultado.stderr)
        self.assertNotIn('Traceback', resultado.stderr)
        self.assertEqual(self.alvo.read_bytes(), antes)
        self.assertEqual(self.copias(), [])

    def test_padrao_antigo_vira_o_novo(self):
        self.conferir(self.antiga, self.padrao)
        self.conferir(self.antiga.replace('\n', '\r\n'), self.padrao.replace('\n', '\r\n'))
        # O padrão de 24/09/2026, com outro comentário e os cliques sem setsid.
        primeira = self.antiga.replace('jangada na barra.', 'jangada na barra (Omarchy best practice).')
        for programa in ('menu', 'terminal'):
            primeira = primeira.replace(f'"setsid -f $JANGADA_PATH/bin/jangada-{programa}"',
                                        f'"$JANGADA_PATH/bin/jangada-{programa}"')
        self.assertNotEqual(primeira, self.antiga)
        self.conferir(primeira, self.padrao)

    def test_padrao_atual_nao_muda(self):
        self.alvo.write_text(self.padrao)
        resultado = self.migrar()
        self.assertEqual((resultado.returncode, resultado.stderr), (0, ''))
        self.assertIn('nada a migrar', resultado.stdout)
        self.assertEqual((self.alvo.read_text(), self.copias()), (self.padrao, []))

    def test_comentarios_e_virgulas_finais(self):
        self.conferir('''{
    // custom/menu em comentário fica
    "modules-left": [
        "custom/menu", // o botão
        "clock", /* pessoal */
    ],
    "clock": { "format": "http://exemplo//*texto*/" },
    // meu comentário
    "custom/menu": {
        "format": "M",
        "on-click": "jangada-menu",
    }, // fim do menu
    "height": 47,
}
''', '''{
    // custom/menu em comentário fica
    "modules-left": [
        // o botão
        "clock", /* pessoal */
    ],
    "clock": { "format": "http://exemplo//*texto*/" },
    // meu comentário
    // fim do menu
    "height": 47,
}
''')

    def test_posicoes(self):
        for antes, esperado in (
                (f'{{"modules-left": ["custom/menu"], {CURTA}}}', '{"modules-left": []}'),
                (f'{{"modules-left": ["a", "custom/menu"], {CURTA}}}', '{"modules-left": ["a"]}'),
                (f'{{"modules-left": ["a", "custom/menu",], {CURTA},}}', '{"modules-left": ["a", ], }'),
                (f'{{"modules-left": ["a", /* x */ "custom/menu" /* y */, "b"], {CURTA}}}',
                 '{"modules-left": ["a", /* x */  /* y */ "b"]}'),
                (f'{{{CURTA}, "modules-left": ["custom/menu", "custom/menu", "b"], "modules-right": ["custom/menu"]}}',
                 '{"modules-left": ["b"], "modules-right": []}'),
                (f'{{"modules-left": ["custom\\/menu", "a"], {CURTA.replace("custom/", "custom\\u002f")}}}',
                 '{"modules-left": ["a"]}'),
                (f'{{\n  "modules-left": [\n    "a",\n    "custom/menu"\n  ],\n  "height": 1,\n\n{COMENTARIO}  {CURTA}\n}}\n',
                 '{\n  "modules-left": [\n    "a"\n  ],\n  "height": 1\n\n}\n'),
                (f'{{"modules-left": ["group/g"], "group/g": {{"modules": ["custom/menu", "a"]}}, {CURTA}}}',
                 '{"modules-left": ["group/g"], "group/g": {"modules": ["a"]}}'),
                (f'{{"height": 1, {CURTA}}}', '{"height": 1}'),
                (f'{{{CURTA}}}', '{}'),
                (f'[1, {{"modules-left": ["custom/menu"], {CURTA}}}, {{"modules-left": ["b"]}}]',
                 '[1, {"modules-left": []}, {"modules-left": ["b"]}]')):
            with self.subTest(antes):
                self.conferir(antes, esperado)

    def com_clique(self, clique, chave='on-click'):
        return json.dumps({'modules-left': [MODULO, 'a'],
                           MODULO: {'on-click': 'jangada-menu', 'on-click-right': 'jangada-terminal', chave: clique}})

    def test_chamada_direta_sai(self):
        for caminho in ('', '$JANGADA_PATH/bin/', '${JANGADA_PATH}/bin/', '~/.local/share/jangada/bin/', '/opt/jangada/bin/'):
            for antes in ('', 'setsid -f '):
                for aspas in ('', '"', "'"):
                    for chave, programa in (('on-click', 'jangada-menu'), ('on-click-right', 'jangada-terminal')):
                        clique = f'{antes}{aspas}{caminho}{programa}{aspas}'
                        with self.subTest(clique):
                            self.conferir(self.com_clique(clique, chave), '{"modules-left": ["a"]}')

    def test_modulo_pessoal_fica(self):
        aviso = 'custom/menu pessoal mantido'
        direta = '$JANGADA_PATH/bin/jangada-menu'
        for clique in ('meu-menu', f'{direta}; id', f'{direta} & id', f'{direta} && id', f'{direta} | cat', f'id; {direta}',
                       f'$(id)/{direta}', '"$(id)/jangada-menu"', '`id`/jangada-menu', f'sh -c "{direta}"', f'{direta}\nid',
                       f'{direta} area-transferencia', f'{direta} >/tmp/x', f'echo {direta}', '/opt/outro-jangada-menu',
                       'jangada-menu-meu', 'X=1 jangada-menu', '', None, 3, ['jangada-menu']):
            with self.subTest(clique):
                self.mantido(self.com_clique(clique), aviso)
        for clique in ('meu-terminal', 'jangada-terminal; id', 'jangada-terminal $(id)', 'jangada-terminal -e htop', '', None):
            with self.subTest(direito=clique):
                self.mantido(self.com_clique(clique, 'on-click-right'), aviso)
        for chave in ('exec', 'exec-if', 'on-click-middle', 'on-scroll-up', 'menu'):
            with self.subTest(chave):
                self.mantido(self.com_clique('pessoal', chave), aviso)
        for definicao in ('{"format": "M"}', '{}', '"texto"', 'null', '{"on-click-right": "jangada-terminal"}'):
            with self.subTest(definicao):
                self.mantido(f'{{"modules-left": ["custom/menu"], "custom/menu": {definicao}}}', aviso)

    def test_uma_barra_pessoal_e_outra_padrao(self):
        pessoal = '{"modules-left": ["custom/menu"], "custom/menu": {"on-click": "meu"}}'
        self.conferir(f'[{pessoal}, {{"modules-left": ["custom/menu"], {CURTA}}}]',
                      f'[{pessoal}, {{"modules-left": []}}]', aviso=True)

    def test_include(self):
        # O arquivo incluído pode ter uma definição pessoal, que a migração não lê.
        self.mantido('{"include": ["pessoal.jsonc"], "modules-left": ["custom/menu"]}', 'mantido sem definição')
        self.mantido('{"modules-left": ["custom/menu"]}', 'mantido sem definição')
        self.conferir(f'{{"include": ["pessoal.jsonc"], "modules-left": ["custom/menu"], {CURTA}}}',
                      '{"include": ["pessoal.jsonc"], "modules-left": []}')

    def test_formato_nao_entendido(self):
        for antes in ('{"modules-left": ["custom/menu"', self.antiga.replace('"modules-center": [', '"modules-center": '),
                      '', 'texto', '7', b'\xff\xfe{}', '{"modules-left": ["custom/menu" "a"]}', '{"height": 1 2}',
                      f'{{{CURTA}, {CURTA}}}', '{"custom/menu": "sem fim}', f'{{{CURTA}}} /* sem fim', '[' * 5000):
            with self.subTest(str(antes)[:40]):
                self.mantido(antes, 'nada mudou')

    def test_formato_nao_entendido_nao_trava_as_seguintes(self):
        raiz = self.tmp / 'repo'
        (raiz / 'migrations').mkdir(parents=True)
        (raiz / 'install').mkdir()
        shutil.copy(REPO / 'install/lib.sh', raiz / 'install')
        shutil.copy(MIGRACAO, raiz / 'migrations')
        (raiz / 'migrations/209901010000-seguinte.sh').write_text('echo rodou-a-seguinte\n')
        self.alvo.write_text('{"modules-left": ["custom/menu"')
        resultado = subprocess.run([REPO / 'bin/jangada-shell-migrar'], capture_output=True, text=True, timeout=30,
                                   env=self.ambiente | {'JANGADA_PATH': str(raiz), 'XDG_STATE_HOME': str(self.tmp / 'estado')})
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn('rodou-a-seguinte', resultado.stdout)

    def test_simulacao_e_ausencia(self):
        self.alvo.write_text(self.antiga)
        resultado = self.migrar(JANGADA_SIMULAR='1')
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn('[simulação]', resultado.stdout)
        self.assertNotIn('retirado', resultado.stdout)
        self.assertEqual((self.alvo.read_text(), self.copias()), (self.antiga, []))
        self.alvo.unlink()
        self.assertEqual(self.migrar().returncode, 0)
        self.assertFalse(self.alvo.exists())

    def recusar_link(self, real):
        resultado = self.migrar()
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn('nada mudou', resultado.stderr)
        self.assertEqual(real.read_text(), self.antiga)
        self.assertEqual([p.name for p in real.parent.iterdir()], ['config.jsonc'])
        self.assertEqual(list(self.tmp.rglob('*.bak')), [])

    def test_link_para_fora_e_recusado(self):
        # O nome que só começa como o da pasta também é de fora.
        for nome in ('fora', 'jangada-outra'):
            with self.subTest(nome):
                real = self.tmp / nome / 'config.jsonc'
                real.parent.mkdir()
                real.write_text(self.antiga)
                self.alvo.unlink(missing_ok=True)
                self.alvo.symlink_to(real)
                self.recusar_link(real)
        # A pasta waybar inteira como link.
        self.alvo.unlink()
        self.alvo.parent.rmdir()
        self.alvo.parent.symlink_to(self.tmp / 'fora')
        self.recusar_link(self.tmp / 'fora/config.jsonc')

    def test_link_para_fora_nao_e_lido(self):
        falsos = self.tmp / 'falsos'
        falsos.mkdir()
        (falsos / 'python3').write_text('#!/bin/sh\ntouch "$HOME/abriu"\n')
        (falsos / 'python3').chmod(0o755)
        (self.tmp / 'segredo').write_text('segredo')
        self.alvo.symlink_to(self.tmp / 'segredo')
        resultado = self.migrar(PATH=f'{falsos}:{os.environ["PATH"]}')
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertFalse((self.tmp / 'abriu').exists())

    def test_link_de_dentro_continua_link(self):
        real = self.tmp / 'jangada/minha-barra.jsonc'
        real.write_text(self.antiga)
        self.alvo.symlink_to(real)
        self.assertEqual(self.migrar().returncode, 0)
        self.assertTrue(self.alvo.is_symlink())
        self.assertEqual(real.read_text(), self.padrao)
        self.assertEqual([c.read_text() for c in self.tmp.rglob('*.bak')], [self.antiga])

    def test_python_isolado(self):
        # Com a pasta atual no caminho de busca, um json.py plantado rodaria.
        plantada = self.tmp / 'plantada'
        plantada.mkdir()
        (plantada / 'json.py').write_text('raise SystemExit("plantado")\n')
        self.alvo.write_text(self.antiga)
        resultado = subprocess.run(['bash', str(MIGRACAO)], env=self.ambiente | {'PYTHONPATH': str(plantada)},
                                   cwd=plantada, capture_output=True, text=True, timeout=30)
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(self.alvo.read_text(), self.padrao)


CLIPHIST = '''#!/bin/bash
echo "$*" >>"$FALSOS/chamadas"
case "$1" in
  list) [[ -z "${LISTA_FALHA:-}" ]] || exit 1
    printf '%s\\n' $'1\\tprimeiro' $'2\\tcom  espaços e \\\\barra'
    if [[ -n "${LISTA_LONGA:-}" ]]; then
      exec yes $'3\\tresto'
    fi ;;
  decode) cat >"$FALSOS/decodificar"; printf 'conteúdo\\n\\001fim' ;;
esac
'''
FUZZEL = '''#!/bin/bash
printf '%s\\n' "$@" >"$FALSOS/argumentos"
[[ -n "${LISTA_LONGA:-}" ]] || cat >"$FALSOS/lista"
[[ -z "${CANCELAR:-}" ]] || exit "$CANCELAR"
printf '%s' "${ESCOLHA-}"
'''


class AreaTransferencia(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.tmp = Path(pasta.name)
        # Só estes programas ficam no PATH; os do sistema entram por link.
        for programa in ('bash', 'cat', 'dirname', 'env', 'git', 'sed', 'yes'):
            (self.tmp / programa).symlink_to(shutil.which(programa))
        self.criar('cliphist', CLIPHIST)
        self.criar('fuzzel', FUZZEL)
        self.criar('wl-copy', '#!/bin/bash\ncat >"$FALSOS/copiado"\n')
        self.criar('notify-send', '#!/bin/bash\nprintf "%s\\n" "$@" >"$FALSOS/aviso"\n')

    def criar(self, nome, texto):
        (self.tmp / nome).write_text(texto)
        (self.tmp / nome).chmod(0o755)

    def rodar(self, *argumentos, **ambiente):
        return subprocess.run([str(COMANDO), *argumentos], capture_output=True, text=True, timeout=30,
                              env={'PATH': str(self.tmp), 'FALSOS': str(self.tmp), 'HOME': str(self.tmp),
                                   'LC_ALL': 'C.UTF-8', 'JANGADA_PATH': str(REPO)} | ambiente)

    def test_ajuda(self):
        for opcao in ('-h', '--ajuda'):
            resultado = self.rodar(opcao)
            self.assertEqual((resultado.returncode, resultado.stderr), (0, ''))
            self.assertIn('jangada-area-transferencia [-h|--ajuda]', resultado.stdout)
            self.assertNotIn('set -euo', resultado.stdout)
        self.assertFalse((self.tmp / 'chamadas').exists())
        self.assertEqual(self.rodar('--outra').returncode, 1)

    def test_escolha_vai_para_o_wl_copy(self):
        escolha = '2\tcom  espaços e \\barra'
        resultado = self.rodar(ESCOLHA=escolha + '\n')
        self.assertEqual((resultado.returncode, resultado.stdout, resultado.stderr), (0, '', ''))
        self.assertEqual((self.tmp / 'argumentos').read_text(), '--dmenu\n--prompt\ncopiar > \n')
        self.assertEqual((self.tmp / 'lista').read_text(), f'1\tprimeiro\n{escolha}\n')
        self.assertEqual((self.tmp / 'decodificar').read_text(), escolha + '\n')
        self.assertEqual((self.tmp / 'copiado').read_bytes(), 'conteúdo\n\x01fim'.encode())

    def test_cancelar(self):
        for ambiente in ({'CANCELAR': '1'}, {'CANCELAR': '2'}, {'ESCOLHA': ''}):
            with self.subTest(ambiente):
                resultado = self.rodar(**ambiente)
                self.assertEqual((resultado.returncode, resultado.stderr), (0, ''))
                self.assertFalse((self.tmp / 'copiado').exists())
                self.assertEqual((self.tmp / 'chamadas').read_text(), 'list\n')
                (self.tmp / 'chamadas').unlink()

    def test_fuzzel_que_fecha_cedo(self):
        resultado = self.rodar(LISTA_LONGA='1', ESCOLHA='1\tprimeiro\n')
        self.assertEqual((resultado.returncode, resultado.stderr), (0, ''))
        self.assertTrue((self.tmp / 'copiado').exists())
        self.assertEqual((self.tmp / 'decodificar').read_text(), '1\tprimeiro\n')

    def test_lista_que_falha(self):
        for ambiente in ({'CANCELAR': '1'}, {'ESCOLHA': ''}):
            with self.subTest(ambiente):
                resultado = self.rodar(LISTA_FALHA='1', **ambiente)
                self.assertEqual(resultado.returncode, 1)
                self.assertIn('não consegui ler o histórico', resultado.stderr)
                self.assertIn('não consegui ler o histórico', (self.tmp / 'aviso').read_text())
                self.assertFalse((self.tmp / 'copiado').exists())

    def test_cancelar_com_a_lista_cortada(self):
        resultado = self.rodar(LISTA_LONGA='1', CANCELAR='1')
        self.assertEqual((resultado.returncode, resultado.stderr), (0, ''))
        self.assertFalse((self.tmp / 'aviso').exists())

    def test_falta_de_programa(self):
        for programa in ('cliphist', 'wl-copy', 'fuzzel'):
            with self.subTest(programa):
                guardado = (self.tmp / programa).rename(self.tmp / 'guardado')
                resultado = self.rodar(ESCOLHA='1\tprimeiro\n')
                guardado.rename(self.tmp / programa)
                self.assertEqual(resultado.returncode, 1)
                self.assertIn(f'{programa} não encontrado', resultado.stderr)
                self.assertIn(f'{programa} não encontrado', (self.tmp / 'aviso').read_text())
                self.assertFalse((self.tmp / 'argumentos').exists())


if __name__ == '__main__':
    unittest.main()
