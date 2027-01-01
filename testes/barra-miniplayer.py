#!/usr/bin/env python3
"""Testa o indicador do miniplayer na barra e a migração que o põe nela.

A migração roda sobre cópias numa pasta temporária. O módulo roda num
`dbus-run-session`, com reprodutores MPRIS falsos e uma barra falsa que o abre
como a Waybar. Sem PyQt6 ou sem esse programa, a segunda parte é pulada; com
`dbus-run-session` em JANGADA_TESTES_EXIGIR, a falta dele reprova.
"""
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[1]
MIGRACAO = REPO / 'migrations/202612261200-barra-miniplayer.sh'
COMANDO = REPO / 'bin/jangada-miniplayer-barra'
MODULO = 'custom/miniplayer'
BARRAMENTO = '--barramento' in sys.argv

# O botão do menu, que saiu do padrão depois destas migrações.
MENU = '''  // Ponto de entrada do menu central do jangada na barra.
  // Clique abre o menu fuzzel; clique direito abre o terminal.
  "custom/menu": {
    "format": "󱒅",
    "tooltip": true,
    "tooltip-format": "Menu Jangada (botão direito: terminal)",
    "on-click": "setsid -f $JANGADA_PATH/bin/jangada-menu",
    "on-click-right": "setsid -f $JANGADA_PATH/bin/jangada-terminal"
  },

'''
MIDIA = '''  // Mídia, escrita à mão.
  "custom/midia": {
    "exec": "$JANGADA_PATH/bin/jangada-midia --waybar",
    "return-type": "json",
    "format": "{}",
    "on-click": "$JANGADA_PATH/bin/jangada-midia play-pause",
    "on-click-right": "setsid -f $JANGADA_PATH/bin/jangada-midia alternar",
    "tooltip": true
  },

'''


def com_menu(padrao):
    """O padrão da época destas migrações: o atual com o botão do menu de volta."""
    texto = padrao.replace('"modules-left": [', '"modules-left": ["custom/menu", ', 1)
    return texto.replace('  "hyprland/workspaces": {', MENU + '  "hyprland/workspaces": {', 1)


def carregar(texto):
    """Lê JSONC por um caminho próprio, sem o leitor da migração."""
    texto = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*[\s\S]*?\*/', lambda m: m[1] or '', texto)
    return json.loads(re.sub(r',(\s*[}\]])', r'\1', texto))


def comentarios(texto):
    return re.findall(r'"(?:\\.|[^"\\])*"|(//[^\n]*|/\*[\s\S]*?\*/)', texto)


class Migracao(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.tmp = Path(pasta.name)
        self.alvo = self.tmp / 'jangada/waybar/config.jsonc'
        self.alvo.parent.mkdir(parents=True)
        self.ambiente = dict(os.environ, HOME=str(self.tmp), XDG_CONFIG_HOME=str(self.tmp), JANGADA_PATH=str(REPO),
                             JANGADA_SIMULAR='0')
        self.padrao = com_menu((REPO / 'waybar/config.jsonc').read_text())
        self.definicao = carregar(self.padrao)[MODULO]
        inicio = self.padrao.index('  // Música em uso')
        self.bloco = self.padrao[inicio:self.padrao.index('  // Título da janela em foco')]
        # A barra de antes: o padrão atual sem o módulo.
        self.antiga = self.padrao.replace(self.bloco, '').replace(f' "{MODULO}",', '')
        self.assertNotIn('miniplayer', self.antiga)

    def migrar(self, **ambiente):
        return subprocess.run(['bash', str(MIGRACAO)], env=self.ambiente | ambiente, capture_output=True, text=True,
                              timeout=30)

    def copias(self):
        return list(self.alvo.parent.glob('config.jsonc.jangada-*.bak'))

    def conferir(self, antes, esquerda=None, **ambiente):
        """Migra; confere a cópia, os comentários, o resto intacto e a segunda rodada."""
        for copia in self.copias():
            copia.unlink()
        self.alvo.write_bytes(antes.encode())
        resultado = self.migrar(**ambiente)
        self.assertEqual((resultado.returncode, resultado.stderr), (0, ''))
        depois = self.alvo.read_bytes().decode()
        self.assertEqual([c.read_bytes().decode() for c in self.copias()], [antes])
        # Nenhuma linha de comentário some nem troca de ordem.
        novos = iter([c for c in comentarios(depois) if c])
        self.assertTrue(all(c in novos for c in comentarios(antes) if c))
        dados = carregar(depois)
        for barra in dados if isinstance(dados, list) else [dados]:
            self.assertEqual(barra[MODULO], self.definicao)
        if esquerda is not None:
            self.assertEqual(dados['modules-left'], esquerda)
        segunda = self.migrar(**ambiente)
        self.assertEqual((segunda.returncode, segunda.stderr), (0, ''))
        self.assertIn('nada a migrar', segunda.stdout)
        self.assertEqual(self.alvo.read_bytes().decode(), depois)
        self.assertEqual(len(self.copias()), 1)
        return depois

    def recusar(self, antes, **ambiente):
        """Sai bem, com aviso, sem mudar o arquivo nem deixar cópia."""
        antes = antes if isinstance(antes, bytes) else antes.encode()
        self.alvo.write_bytes(antes)
        resultado = self.migrar(**ambiente)
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn('nada mudou', resultado.stderr)
        self.assertNotIn('Traceback', resultado.stderr)
        self.assertEqual(self.alvo.read_bytes(), antes)
        self.assertEqual(self.copias(), [])

    def test_padrao_antigo_vira_o_atual(self):
        self.assertEqual(self.conferir(self.antiga), self.padrao)

    def test_midia_morta_e_trocada_no_mesmo_lugar(self):
        antes = self.antiga.replace('"custom/agentes", "hyprland/window"',
                                    '"custom/midia", "custom/agentes", "hyprland/window"')
        antes = antes.replace('  // Título da janela em foco', MIDIA + '  // Título da janela em foco')
        depois = self.conferir(antes, ['custom/menu', 'hyprland/workspaces', MODULO, 'custom/agentes', 'hyprland/window'])
        self.assertNotIn('custom/midia', carregar(depois))
        self.assertIn('// Mídia, escrita à mão.\n' + self.bloco, depois)

    def test_midia_pessoal_fica(self):
        for nome, troca in (
                ('outro programa', ('jangada-midia --waybar', 'minha-midia')),
                ('clique próprio', ('$JANGADA_PATH/bin/jangada-midia play-pause', 'playerctl play-pause')),
                ('comando composto', ('jangada-midia --waybar', 'jangada-midia --waybar; echo')),
                ('substituição', ('jangada-midia --waybar', 'jangada-midia $(id)'))):
            with self.subTest(nome):
                midia = MIDIA.replace(*troca)
                antes = self.antiga.replace('"custom/agentes",', '"custom/agentes", "custom/midia",', 1)
                antes = antes.replace('  // Título da janela em foco', midia + '  // Título da janela em foco')
                depois = self.conferir(antes, ['custom/menu', 'hyprland/workspaces', 'custom/agentes', MODULO,
                                               'custom/midia', 'hyprland/window'])
                self.assertIn(midia, depois)

    def test_midia_fica_se_o_comando_existir(self):
        comandos = self.tmp / 'comandos'
        comandos.mkdir()
        (comandos / 'jangada-midia').write_text('#!/bin/sh\n')
        (comandos / 'jangada-midia').chmod(0o755)
        for midia in (MIDIA.replace('$JANGADA_PATH/bin/', ''), MIDIA.replace('$JANGADA_PATH/bin/', '$HOME/comandos/')):
            antes = self.antiga.replace('"custom/agentes",', '"custom/agentes", "custom/midia",', 1)
            antes = antes.replace('  // Título da janela em foco', midia + '  // Título da janela em foco')
            self.assertIn(midia, self.conferir(antes, PATH=f'{comandos}:{os.environ["PATH"]}'))

    def test_lista_em_linhas_com_comentarios(self):
        antes = '''{
    // minha barra
    "modules-left": [
        "custom/menu", // menu
        "custom/agentes", // contador
        "custom/meu" /* fim */
    ],
    "custom/agentes": { "exec": "x" }, // agentes
    "custom/meu": { "exec": "echo // não é comentário" }
}
'''
        depois = self.conferir(antes, ['custom/menu', 'custom/agentes', MODULO, 'custom/meu'])
        self.assertIn(f'"custom/agentes", // contador\n        "{MODULO}",\n        "custom/meu" /* fim */', depois)
        self.assertIn('"exec": "x" }, // agentes\n\n    // Música em uso', depois)

    def test_ultimo_da_lista_e_do_objeto(self):
        for fim in ('', ' // fim', ','):
            with self.subTest(fim):
                self.conferir('{\n  "modules-left": [\n    "custom/agentes"%s\n  ],\n  "custom/agentes": {}%s\n}\n' % (fim, fim),
                              ['custom/agentes', MODULO])

    def test_outros_formatos_validos(self):
        self.conferir('{"modules-left":["custom/agentes","clock"],"custom/agentes":{}}', ['custom/agentes', MODULO, 'clock'])
        self.conferir(self.antiga.replace('\n', '\r\n'))
        depois = self.conferir('{\r\n  "modules-left": [\r\n    "custom/agentes", // c\r\n    "b"\r\n  ]\r\n}\r\n',
                               ['custom/agentes', MODULO, 'b'])
        self.assertNotRegex(depois, r'\r(?!\n)|(?<!\r)\n')
        depois = self.conferir('{"modules-left": ["a", "a"], "modules-right": ["custom/agentes"]}', ['a', 'a'])
        self.assertEqual(carregar(depois)['modules-right'], ['custom/agentes', MODULO])
        self.conferir('{ // minha\n  "modules-left": ["a", "a"]\n}', ['a', 'a', MODULO])
        depois = self.conferir('[{"modules-left": ["custom/agentes"]}, {"modules-left": ["b"], "custom/agentes": {}}]')
        self.assertEqual([b['modules-left'] for b in carregar(depois)], [['custom/agentes', MODULO], ['b', MODULO]])

    def test_modulo_ja_presente(self):
        for antes in (self.padrao, '{"modules-left": ["custom/miniplayer"]}',
                      '{"modules-left": ["custom/agentes"], "custom/miniplayer": {"exec": "meu"}}'):
            self.alvo.write_text(antes)
            resultado = self.migrar()
            self.assertEqual((resultado.returncode, resultado.stderr), (0, ''))
            self.assertEqual((self.alvo.read_text(), self.copias()), (antes, []))

    def test_formato_nao_entendido(self):
        for antes in ('{"modules-left": ["custom/agentes"', self.antiga.replace('"modules-center": [', '"modules-center": '),
                      '', 'texto', '7', '{}', '{"modules-left": "custom/agentes"}', b'\xff\xfe{}',
                      '{"modules-left": ["custom/agentes", 5]}', '{"include": ["outro.jsonc"], "height": 3}',
                      '{"modules-left": ["custom/agentes"], "modules-left": ["b"]}',
                      '{"modules-left": ["custom/agentes"], "a": "sem fim}', '[' * 5000):
            with self.subTest(str(antes)[:40]):
                self.recusar(antes)

    def test_simulacao_e_ausencia(self):
        self.alvo.write_text(self.antiga)
        self.assertEqual(self.migrar(JANGADA_SIMULAR='1').returncode, 0)
        self.assertEqual((self.alvo.read_text(), self.copias()), (self.antiga, []))
        self.alvo.unlink()
        self.assertEqual(self.migrar().returncode, 0)
        self.assertFalse(self.alvo.exists())

    def test_link_para_fora_nao_muda_nada(self):
        fora = self.tmp / 'fora'
        # O nome que só começa como o da pasta também é de fora.
        for pasta in (fora, self.tmp / 'jangada-outra'):
            with self.subTest(pasta.name):
                pasta.mkdir()
                real = pasta / 'config.jsonc'
                real.write_text(self.antiga)
                self.alvo.unlink(missing_ok=True)
                self.alvo.symlink_to(real)
                self.recusar_link(real, pasta)
        # A pasta waybar inteira como link.
        self.alvo.unlink()
        self.alvo.parent.rmdir()
        self.alvo.parent.symlink_to(fora)
        self.recusar_link(fora / 'config.jsonc', fora)

    def recusar_link(self, real, pasta):
        resultado = self.migrar()
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn('nada mudou', resultado.stderr)
        self.assertEqual(real.read_text(), self.antiga)
        self.assertEqual([p.name for p in pasta.iterdir()], ['config.jsonc'])
        self.assertEqual(list(self.tmp.rglob('*.bak')), [])

    def test_pasta_do_jangada_como_link(self):
        real = self.tmp / 'pessoal'
        (self.tmp / 'jangada').rename(real)
        (self.tmp / 'jangada').symlink_to(real)
        self.conferir(self.antiga)

    def test_link_simbolico_de_dentro_continua_link(self):
        real = self.tmp / 'jangada/minha-barra.jsonc'
        real.write_text(self.antiga)
        self.alvo.symlink_to(real)
        self.assertEqual(self.migrar().returncode, 0)
        self.assertTrue(self.alvo.is_symlink())
        self.assertEqual(real.read_text(), self.padrao)
        # A cópia é do conteúdo: a do link apontaria para o arquivo já mudado.
        self.assertEqual([c.read_text() for c in self.tmp.rglob('*.bak')], [self.antiga])


# Daqui em diante, dentro do dbus-run-session.

# Como a Waybar: um processo por saída, com o cano lido pela barra. A leitura
# também fica herdada por outro programa, como a janela aberta por um clique.
BARRA_FALSA = '''
import os, subprocess, sys, time
exec_, saidas = sys.argv[1], int(sys.argv[2])
herda = subprocess.Popen(['sleep', '60'], close_fds=False)
print(herda.pid, flush=True)
for _ in range(saidas):
    ler, escrever = os.pipe()
    os.set_inheritable(ler, True)
    print(subprocess.Popen(['sh', '-c', exec_], stdout=escrever).pid, flush=True)
    os.close(escrever)
    subprocess.Popen(['sleep', '60'], close_fds=False)
    print(os.read(ler, 65536).decode(), end='', flush=True)
time.sleep(60)
'''


def testar_modulo():
    sys.path.insert(0, str(REPO / 'testes'))
    import miniplayer as base
    import barra
    import dados
    conferir, esperar = base.conferir, base.esperar
    interface = base.QDBusConnection.sessionBus().interface()
    exec_ = carregar((REPO / 'waybar/config.jsonc').read_text())[MODULO]['exec']
    abertos = []

    def vivo(pid):
        try:
            return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[0] != 'Z'
        except OSError:
            return False

    class Modulo:
        def __init__(self):
            self.processo = subprocess.Popen(['sh', '-c', exec_], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            abertos.append(self.processo)
            self.linhas, self._resto = [], b''

        def ler(self):
            while select.select([self.processo.stdout], [], [], 0)[0]:
                pedaco = os.read(self.processo.stdout.fileno(), 65536)
                if not pedaco:
                    break
                *novas, self._resto = (self._resto + pedaco).split(b'\n')
                self.linhas += [json.loads(linha) for linha in novas]
            return self.linhas

        def mostra(self, texto, prazo=5000):
            return esperar(lambda: self.ler() and self.linhas[-1]['text'] == texto, prazo)

    def pedir(*argumentos):
        return subprocess.run([str(COMANDO), *argumentos], capture_output=True, text=True, timeout=20)

    # A linha, sem processo.
    def estado(status='Playing', **metadados):
        return dados.aplicar(dados.Estado(), {'PlaybackStatus': status, 'Metadata': metadados})

    def puro(marcacao):
        """O texto que o Pango mostraria; marcação quebrada levanta erro."""
        raiz = ET.fromstring(f'<x>{marcacao}</x>')
        assert not len(raiz)
        return raiz.text or ''
    vazia = {'text': '', 'tooltip': '', 'class': '', 'alt': ''}
    conferir('sem música, tudo vazio', json.loads(barra.montar(dados.Estado())) == vazia
             and json.loads(barra.montar(estado('Paused'))) == vazia)
    linha = json.loads(barra.montar(estado(**{'xesam:title': 't', 'xesam:artist': ['a', 'b'], 'xesam:album': 'c'})))
    conferir('tocando: ícone, título e dica', linha == {'text': '󰐊 t', 'tooltip': 't\na, b\nc', 'class': 'tocando',
                                                         'alt': 'tocando'})
    linha = json.loads(barra.montar(estado('Paused', **{'xesam:title': 't'})))
    conferir('em pausa: outro ícone, dica sem linhas vazias', (linha['text'], linha['tooltip'], linha['class'])
             == ('󰏤 t', 't', 'pausado'))
    for tamanho, visto in ((30, 'x' * 30), (31, 'x' * 29 + '…')):
        linha = json.loads(barra.montar(estado(**{'xesam:title': 'x' * tamanho})))
        conferir(f'título de {tamanho}: até 30 caracteres na barra, inteiro na dica',
                 linha['text'][2:] == visto and linha['tooltip'] == 'x' * tamanho)
    hostil = '<b>&amp;"\'</span>\n{}{text}\x1b[31m\u202e\ud800' + '&' * 40
    crua = barra.montar(estado(**{'xesam:title': hostil, 'xesam:artist': ['<i>'], 'xesam:album': 'a\nb'}))
    linha = json.loads(crua)
    limpo = dados.texto(hostil)
    conferir('título hostil: uma linha, sem marcação nem controle', '\n' not in crua and puro(linha['text'])[2:] == limpo[:29] + '…'
             and puro(linha['tooltip']) == f'{limpo}\n<i>\na b' and not re.search('[\x00-\x09\x0b-\x1f]', linha['tooltip']))
    conferir('sem título: "Faixa sem título"', json.loads(barra.montar(estado()))['text'] == '󰐊 Faixa sem título')

    # O processo, aberto pelo comando da configuração.
    antes = base.retrato(Path(os.environ['HOME']).parent, REPO / 'menus/miniplayer')
    modulo = Modulo()
    conferir('sem reprodutor, começa vazio', esperar(lambda: modulo.ler() == [vazia]))
    falso = base.ReprodutorFalso('a')
    conferir('reprodutor que entra aparece', modulo.mostra('󰐊 a'))
    falso.mudar(PlaybackStatus='Paused')
    conferir('pausar troca o ícone', modulo.mostra('󰏤 a'))
    falso.mudar(PlaybackStatus='Playing', Metadata={'xesam:title': '<b>&\n'})
    conferir('título hostil chega escapado', modulo.mostra('󰐊 &lt;b&gt;&amp;'))
    base.QTest.qWait(300)
    falso.consultas.clear()
    quantas = len(modulo.ler())
    falso.mudar(Volume=0.1)
    base.QTest.qWait(2300)
    conferir('tocando, nenhuma consulta periódica nem linha repetida', not falso.consultas and len(modulo.ler()) == quantas)
    qobine = base.ReprodutorFalso('qobine', PlaybackStatus='Paused')
    conferir('a escolha é a do miniplayer: qobine à frente', modulo.mostra('󰏤 qobine'))

    # Comandos.
    conferir('tocar chega ao reprodutor mostrado', pedir('tocar').returncode == 0
             and esperar(lambda: qobine.comandos == ['PlayPause']) and modulo.mostra('󰐊 qobine'))
    qobine.comandos.clear()
    rolagem = [subprocess.Popen([str(COMANDO), sentido]) for sentido in ['proxima'] * 5 + ['anterior'] * 3]
    codigos = [p.wait(20) for p in rolagem]
    base.QTest.qWait(100)
    conferir('uma rolagem de oito eventos troca uma faixa só', codigos == [0] * 8 and len(qobine.comandos) == 1)
    base.QTest.qWait(450)
    qobine.comandos.clear()
    pedir('anterior')
    conferir('depois de 400 ms, outra troca vale', esperar(lambda: qobine.comandos == ['Previous']))
    qobine.mudar(CanGoNext=False, CanPause=False)
    base.QTest.qWait(500)
    qobine.comandos.clear()
    pedir('proxima')
    pedir('tocar')
    base.QTest.qWait(150)
    conferir('comando que o reprodutor não aceita não é enviado', not qobine.comandos and not falso.comandos)
    conferir('argumento desconhecido é recusado', pedir('--outro').returncode == 1 and pedir('tocar', 'x').returncode == 1)
    qobine.sair()
    conferir('reprodutor que sai dá lugar ao outro', modulo.mostra('󰐊 &lt;b&gt;&amp;'))
    falso.sair()
    conferir('sem reprodutor, vazio de novo', esperar(lambda: modulo.ler()[-1] == vazia))
    conferir('comando sem reprodutor não derruba o módulo', pedir('tocar').returncode == 0
             and pedir('proxima').returncode == 0 and modulo.processo.poll() is None)

    # Dois empatados: 'c' toca quando a primeira barra abre e, na segunda, os
    # dois já estão em pausa. Sozinha, ela mostraria 'a', o primeiro da lista.
    a, c = base.ReprodutorFalso('a', PlaybackStatus='Paused'), base.ReprodutorFalso('c')
    modulo.mostra('󰐊 c')
    c.mudar(PlaybackStatus='Paused')
    modulo.mostra('󰏤 c')
    tardio = Modulo()
    conferir('barra aberta depois, no empate, mostra o mesmo', tardio.mostra('󰏤 c') and modulo.mostra('󰏤 c'))
    pedir('proxima')
    conferir('e o comando vai para o que as duas mostram', esperar(lambda: c.comandos == ['Next']) and not a.comandos)
    a.mudar(PlaybackStatus='Playing')
    conferir('a escolha nova do dono chega à outra', modulo.mostra('󰐊 a') and tardio.mostra('󰐊 a'))
    a.mudar(PlaybackStatus='Paused')
    conferir('e continua igual no empate', modulo.mostra('󰏤 a') and tardio.mostra('󰏤 a'))
    dono = interface.serviceOwner(barra.SERVICO).value()

    aviso = base.QDBusMessage.createSignal(barra.OBJETO, barra.SERVICO, 'Escolha')
    aviso.setArguments([c.nome])
    base.QDBusConnection.sessionBus().send(aviso)
    base.QTest.qWait(300)
    conferir('escolha publicada por outro programa não vale', tardio.ler()[-1]['text'] == '󰏤 a')
    terceiro = Modulo()
    terceiro.mostra('󰏤 a')
    c.comandos.clear()
    modulo.processo.terminate()
    modulo.processo.wait(10)
    conferir('o dono sai: a seguinte da fila assume e mantém a escolha', esperar(
        lambda: interface.serviceOwner(barra.SERVICO).value() not in ('', dono)) and tardio.mostra('󰏤 a'))
    c.mudar(PlaybackStatus='Playing')
    conferir('a nova dona publica a dela', tardio.mostra('󰐊 c') and terceiro.mostra('󰐊 c'))
    c.mudar(PlaybackStatus='Paused')
    tardio.mostra('󰏤 c')
    quarto = Modulo()
    conferir('inclusive para quem chega depois', quarto.mostra('󰏤 c') and terceiro.mostra('󰏤 c'))
    base.QTest.qWait(450)
    pedir('anterior')
    conferir('e o comando segue a escolha dela', esperar(lambda: c.comandos == ['Previous']) and not a.comandos)
    for parado in (tardio, terceiro, quarto):
        parado.processo.terminate()
        parado.processo.wait(10)
        conferir('nada na saída de erro das barras tardias', parado.processo.stderr.read() == b'')
    a.sair()
    c.sair()
    conferir('nada na saída de erro da primeira', modulo.processo.stderr.read() == b'')
    modulo = Modulo()
    esperar(lambda: modulo.ler())

    testar_dona(base, barra, Modulo, conferir, modulo)
    modulo = Modulo()
    esperar(lambda: modulo.ler())

    # Duas saídas e o fim.
    segundo = Modulo()
    esperar(lambda: segundo.ler())
    falso = base.ReprodutorFalso('b')
    conferir('o segundo módulo mostra o mesmo', modulo.mostra('󰐊 b') and segundo.mostra('󰐊 b'))
    base.QTest.qWait(300)
    modulo.processo.terminate()
    modulo.processo.wait(10)
    conferir('o segundo assume os comandos quando o primeiro sai', esperar(
        lambda: pedir('tocar').returncode == 0 and falso.comandos == ['PlayPause'], 3000))
    # Sem mudança pendente: quem percebe o fim é o aviso do cano, não uma escrita.
    segundo.mostra('󰏤 b')
    base.QTest.qWait(300)
    segundo.processo.stdout.close()
    conferir('cano fechado, com a música parada: o módulo termina', esperar(lambda: segundo.processo.poll() == 0))
    # Se ele não terminou, a leitura da saída de erro esperaria para sempre.
    segundo.processo.kill()
    conferir('nada na saída de erro', modulo.processo.stderr.read() == b'' and segundo.processo.stderr.read() == b'')
    conferir('sem módulo, o comando falha sem abrir nada', pedir('tocar').returncode != 0
             and not interface.isServiceRegistered(barra.SERVICO).value())

    for sinal in (signal.SIGTERM, signal.SIGKILL):
        falsa = subprocess.Popen([sys.executable, '-c', BARRA_FALSA, exec_, '2'], stdout=subprocess.PIPE, text=True,
                                 start_new_session=True)
        herdeiro = int(falsa.stdout.readline())
        pids = []
        for _ in range(2):
            pids.append(int(falsa.stdout.readline()))
            falsa.stdout.readline()
        vivos = all(map(vivo, pids))
        falsa.send_signal(sinal)
        falsa.wait(10)
        conferir(f'barra encerrada por {sinal.name}: os dois módulos terminam, mesmo com o cano herdado',
                 vivos and esperar(lambda: not any(map(vivo, pids))) and vivo(herdeiro))
        os.killpg(falsa.pid, signal.SIGKILL)
    falso.sair()
    depois = base.retrato(Path(os.environ['HOME']).parent, REPO / 'menus/miniplayer')
    conferir('nenhuma escrita em disco', antes == depois)
    for processo in abertos:
        if processo.poll() is None:
            processo.kill()
    return base.falhas


def testar_dona(base, barra, Modulo, conferir, modulo):
    """O que uma barra aceita da dona do nome, com uma dona falsa."""
    modulo.processo.terminate()
    modulo.processo.wait(10)
    respostas = []

    @base.pyqtClassInfo('D-Bus Interface', barra.SERVICO)
    class Dona(base.QDBusAbstractAdaptor):
        Escolha = base.pyqtSignal(str)

        @base.pyqtSlot(result=str)
        def Atual(self):
            respostas.append(1)
            return base.P + 'inexistente'
    objeto = base.QObject()
    porta = Dona(objeto)
    conexao = base.QDBusConnection.connectToBus(base.QDBusConnection.BusType.SessionBus, 'dona')
    assert conexao.registerObject(barra.OBJETO, objeto) and conexao.registerService(barra.SERVICO)
    a = base.ReprodutorFalso('a', PlaybackStatus='Paused')
    segue = Modulo()
    mostrou = segue.mostra('󰏤 a')
    b = base.ReprodutorFalso('b', PlaybackStatus='Paused')
    # O texto pode sair antes de o pedido chegar à dona; a resposta dela é que não pode mudá-lo.
    pedido = base.esperar(lambda: respostas)
    base.QTest.qWait(300)
    conferir('nome desconhecido publicado pela dona não vale', pedido and mostrou and segue.ler()[-1]['text'] == '󰏤 a')
    porta.Escolha.emit('nada')
    porta.Escolha.emit(b.nome)
    conferir('nome conhecido publicado por ela vale', segue.mostra('󰏤 b'))
    b.sair()
    conferir('se o escolhido sai, volta a própria escolha', segue.mostra('󰏤 a'))
    base.QTest.qWait(1500)
    conferir('a escolha é pedida uma vez só', len(respostas) == 1)
    segue.processo.terminate()
    conferir('e nada na saída de erro', segue.processo.stderr.read() == b'')
    a.sair()
    conexao.unregisterService(barra.SERVICO)
    base.QDBusConnection.disconnectFromBus('dona')


def principal():
    if BARRAMENTO:
        # O módulo de testes do miniplayer lê o mesmo argumento e mantém o barramento.
        os.environ['QT_QPA_PLATFORM'] = 'offscreen'
        sys.path.insert(0, str(REPO / 'menus/miniplayer'))
        from PyQt6.QtWidgets import QApplication
        app = QApplication([])  # noqa: F841
        return testar_modulo()
    certo = unittest.main(argv=sys.argv[:1], exit=False).result.wasSuccessful()
    if subprocess.run([sys.executable, '-c', 'import PyQt6.QtDBus'], capture_output=True).returncode:
        print('PyQt6 ausente; o módulo da barra não foi testado')
        return not certo or bool(os.environ.get('CI'))
    lancador = shutil.which('dbus-run-session')
    if not lancador or subprocess.run([lancador, '--', 'true'], capture_output=True).returncode:
        print('pulado: dbus-run-session ausente ou sem funcionar aqui; faltou o módulo da barra')
        return not certo or 'dbus-run-session' in os.environ.get('JANGADA_TESTES_EXIGIR', '').split()
    with tempfile.TemporaryDirectory(prefix='jangada-barra-mini-') as nome:
        # O método de entrada da máquina (fcitx, ibus) gravaria na pasta de configuração.
        ambiente = dict(os.environ, JANGADA_PATH=str(REPO), QT_IM_MODULE='none')
        for variavel in ('QT_IM_MODULES', 'GTK_IM_MODULE', 'XMODIFIERS'):
            ambiente.pop(variavel, None)
        for variavel, destino in (('HOME', 'casa'), ('XDG_CONFIG_HOME', 'config'), ('XDG_CACHE_HOME', 'cache'),
                                  ('XDG_DATA_HOME', 'dados'), ('XDG_STATE_HOME', 'estado'),
                                  ('XDG_RUNTIME_DIR', 'execucao')):
            (Path(nome) / destino).mkdir(mode=0o700)
            ambiente[variavel] = str(Path(nome) / destino)
        modulo = subprocess.run([lancador, '--', sys.executable, __file__, '--barramento', nome], env=ambiente)
    return not certo or modulo.returncode != 0


if __name__ == '__main__':
    ruim = principal()
    if not BARRAMENTO:
        print('barra e miniplayer: ' + ('falhou' if ruim else 'tudo certo'))
    sys.exit(1 if ruim else 0)
