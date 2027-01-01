"""Verifica a central com sessões fictícias, sem configuração ativa."""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'menus/tarefas'))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['JANGADA_PATH'] = str(Path(__file__).resolve().parents[1])
try:
    import PyQt6
except ImportError:
    print('PyQt6 ausente; testes gráficos da central ignorados')
    sys.exit(1 if os.environ.get('CI') else 0)
import atexit
import contextlib
from datetime import datetime, timezone
import json
import fcntl
import shlex
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import unittest
import uuid
from unittest.mock import patch
from PyQt6.QtCore import QProcess, QTimer, Qt
from PyQt6.QtNetwork import QLocalServer
from PyQt6.QtGui import QContextMenuEvent, QKeySequence, QTextDocument
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QLabel, QLineEdit, QMessageBox,
                             QMenu, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)
import dados
import janela
import aparencia
import projeto
import rodadas
from janela import Janela
import central
from cotas import cota_coordenador_agy, ler_cota_coordenador_agy, ler_cotas, numero_de_fora, plano_de, variantes
from central import encaminhar, receber
from dados import barra, idade, ler_lista, ler_observacao, pasta_sessoes, resumo_barra
from argparse import Namespace

# O estilo da central pede a Inter, e as medidas esperadas foram tiradas sem ela.
# Sem Noto Sans Medium, o peso 600 usa Bold e não varia com a versão do fontconfig.
# O fontconfig lê a variável ao criar a QApplication; os subprocessos a herdam.
FONTES_SEM_INTER = tempfile.NamedTemporaryFile('w', prefix='jangada-fontes-', suffix='.conf', encoding='utf-8')
atexit.register(FONTES_SEM_INTER.close)
FONTES_SEM_INTER.write('''<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <include ignore_missing="yes">/etc/fonts/fonts.conf</include>
  <selectfont>
    <rejectfont>
      <glob>/usr/share/fonts/inter/*</glob>
      <pattern><patelt name="family"><string>Inter</string></patelt></pattern>
      <pattern><patelt name="family"><string>Inter Variable</string></patelt></pattern>
      <pattern><patelt name="family"><string>Noto Sans Medium</string></patelt></pattern>
    </rejectfont>
  </selectfont>
</fontconfig>
''')
FONTES_SEM_INTER.flush()
os.environ['FONTCONFIG_FILE'] = FONTES_SEM_INTER.name
APP = QApplication([])
AGORA_COORDENADORES = datetime.fromisoformat('2026-12-02T10:00:00-03:00')
GIT = shutil.which('git')

def aguardar(condicao):
    limite = time.monotonic() + 4
    while not condicao() and time.monotonic() < limite:
        APP.processEvents()
        time.sleep(0.005)
    APP.processEvents()
    if not condicao():
        raise AssertionError('O processo não terminou no prazo da verificação')

def assentar():
    """Alguns ciclos de eventos: widgets que trocam de layout só reaparecem e se medem no ciclo seguinte."""
    for _ in range(6):
        APP.processEvents()

def geometria_1200x780(j):
    """Geometria do topo, rodapé e da aba Coordenadores, em coordenadas da janela.

    Peças com texto que muda com o relógio entram só com a posição vertical e a altura.
    """
    coluna = j.coordenadores
    def caixa(peca):
        ponto = peca.mapTo(j, peca.rect().topLeft())
        return (ponto.x(), ponto.y(), peca.width(), peca.height())
    inteiras = {'cabecalho': j.cabecalho, 'marca': j.marca, 'barra_abas': j.barra_abas,
                'comandos': j.comandos, 'mais_comandos': j.mais_comandos, 'nova': j.nova,
                'centrais': j.centrais, 'arvore': coluna.arvore, 'painel': coluna.painel,
                'nome': coluna.nome, 'ir': coluna.ir, 'finalizar': coluna.finalizar,
                'onde_titulo': coluna.onde_titulo, 'onde_texto': coluna.onde_texto, 'caixa': coluna.caixa,
                'copiar': coluna.copiar, 'ultima': coluna.ultima, 'contagem': coluna.contagem}
    verticais = {'faixa_cotas': j.faixa_cotas, 'status': j.status, 'situacao': coluna.situacao, 'aviso': coluna.aviso,
                 'onde_em': coluna.onde_em, 'atualizado': coluna.atualizado, 'consultada': coluna.consultada,
                 'status_coordenadores': coluna.status}
    medidas = {nome: caixa(peca) for nome, peca in inteiras.items()}
    medidas.update({nome: caixa(peca)[1::2] for nome, peca in verticais.items()})
    return medidas


# Medidas da Central sem Inter, com o exemplo da prévia em 1200x780.
GEOMETRIA_BASE_1200X780 = {'cabecalho': (24, 20, 1152, 50), 'marca': (24, 24, 40, 40), 'barra_abas': (371, 27, 301, 42), 'comandos': (978, 20, 198, 49), 'mais_comandos': (978, 22, 81, 41), 'nova': (1067, 23, 109, 38), 'centrais': (24, 82, 1152, 635), 'arvore': (24, 122, 330, 549), 'painel': (366, 122, 798, 595), 'nome': (366, 122, 520, 32), 'ir': (894, 122, 125, 32), 'finalizar': (1027, 122, 137, 32), 'onde_titulo': (366, 198, 82, 20), 'onde_texto': (366, 222, 798, 397), 'caixa': (366, 669, 599, 48), 'copiar': (973, 679, 191, 38), 'ultima': (366, 623, 469, 22), 'contagem': (851, 623, 313, 36), 'faixa_cotas': (742, 22), 'status': (742, 22), 'situacao': (158, 36), 'aviso': (158, 20), 'onde_em': (198, 20), 'atualizado': (647, 18), 'consultada': (647, 18), 'status_coordenadores': (677, 40)}


def carga(tsv):
    sessoes = []
    for linha in tsv.splitlines():
        estado, nome, diretorio, atualizado, ramo, tarefa = linha.split('\t')
        sessoes.append(dict(nome=nome, estado=estado, dir=diretorio, atualizado=atualizado,
                            ramo=ramo, tarefa=tarefa, agente='Não informado', raiz=diretorio,
                            projeto=Path(diretorio).name or 'Sem projeto', mensagem='', desde='',
                            coordenador='dono', revisor='Não informado'))
    return json.dumps(dict(versao=1, sessoes=sessoes), ensure_ascii=False)


class Lista:
    def __init__(self, caminho):
        self.caminho = caminho

    def write_text(self, texto):
        self.caminho.write_text(texto if texto.startswith('{') else carga(texto))

    def read_text(self):
        return self.caminho.read_text()


class Interface(unittest.TestCase):

    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self.pasta.name)
        self.runtime_anterior = os.environ.get('XDG_RUNTIME_DIR')
        os.environ['XDG_RUNTIME_DIR'] = str(self.raiz)
        self.estado = self.raiz / 'estado'
        self.estado.mkdir()
        # Configuração de ensaio: nenhuma Central lê ~/.config/jangada/fichas.json do usuário.
        config = tempfile.TemporaryDirectory()
        self.addCleanup(config.cleanup)
        self.config_fichas = Path(config.name) / 'jangada'
        self.config_fichas.mkdir()
        self.escrever_fichas(json.dumps(self.fichas_padrao()))
        ambiente = patch.dict(os.environ, JANGADA_SESSOES=str(self.estado), JANGADA_CORE_PATH=str(self.raiz),
                              XDG_CONFIG_HOME=config.name)
        ambiente.start()
        self.addCleanup(ambiente.stop)
        self.bin = self.raiz / 'bin'
        self.bin.mkdir()
        self.comando = self.bin / 'jangada-agentes'
        self.observados = self.raiz / 'observados'
        self.observados.mkdir()
        (self.observados / 'aviso.json').write_text('{}')
        self.comando.write_text("#!/usr/bin/env python3\nimport pathlib, sys, json\npasta = pathlib.Path(__file__).resolve().parent.parent\nif sys.argv[1] == '--observacao-json':\n    if (pasta / 'falhar_observacao').exists():\n        print('Falha de observação simulada', file=sys.stderr)\n        sys.exit(1)\n    print(json.dumps({'versao': 1, 'caminhos': [str(pasta / 'observados'), str(pasta / 'observados' / 'aviso.json')]}))\nelif sys.argv[1] in ('--lista-json',):\n    if (pasta / 'falhar').exists():\n        print('Erro de consulta simulado', file=sys.stderr)\n        sys.exit(1)\n    dados = json.loads((pasta / 'lista').read_text())\n    if (pasta / 'apresentacao.json').exists():\n        detalhe = json.loads((pasta / 'apresentacao.json').read_text())\n        for sessao in dados['sessoes']:\n            if sessao['nome'] == 'projeto--um':\n                sessao.update(detalhe)\n                sessao['projeto'] = pathlib.Path(sessao['raiz']).name\n    print(json.dumps(dados, ensure_ascii=False))\nelif sys.argv[1] == '--contexto-json':\n    contexto = pasta / ('contexto-' + sys.argv[2])\n    print(contexto.read_text() if contexto.exists() else json.dumps({'versao': 1, 'sessao': sys.argv[2], 'tarefa': '', 'parecer': None}))\nelif sys.argv[1] == '--rodadas-json':\n    rodadas = pasta / ('rodadas-' + sys.argv[2])\n    if (pasta / 'rodadas-espera').exists():\n        import time\n        time.sleep(5)\n    if (pasta / 'rodadas-uso').exists():\n        print('uso: jangada-agentes --rodadas-json SESSAO', file=sys.stderr)\n        sys.exit(2)\n    if not rodadas.exists():\n        print('opção desconhecida: --rodadas-json', file=sys.stderr)\n        sys.exit(1)\n    print(rodadas.read_text())\nelif sys.argv[1] == '--coordenadores-json':\n    if (pasta / 'coordenadores-erro').exists():\n        print('Falha de consulta simulada', file=sys.stderr)\n        sys.exit(1)\n    if (pasta / 'coordenadores-espera').exists():\n        import time\n        time.sleep(float((pasta / 'coordenadores-espera').read_text() or 5))\n    coordenadores = pasta / 'coordenadores.json'\n    if not coordenadores.exists():\n        print('opção desconhecida: --coordenadores-json', file=sys.stderr)\n        sys.exit(1)\n    print(coordenadores.read_text())\nelif sys.argv[1] == '--previa':\n    previa = pasta / ('previa-' + sys.argv[2])\n    print(previa.read_text() if previa.exists() else 'Atividade da sessão ' + sys.argv[2])\nelse:\n    (pasta / 'acao.json').write_text(json.dumps(sys.argv[1:]))\n")
        self.comando.chmod(448)
        self.criar_comando = self.bin / 'jangada-agente'
        self.criar_comando.write_text(self.comando.read_text().replace(
            "if sys.argv[1] in ('--lista-json',):",
            "if sys.argv[1] == '--capacidades-json':\n    perfis = (pasta / 'perfis.json').read_text() if (pasta / 'perfis.json').exists() else '[]'\n    principais = (pasta / 'principais.json').read_text() if (pasta / 'principais.json').exists() else '[{\"nome\": \"claude\", \"instalado\": true}, {\"nome\": \"codex\", \"instalado\": true}]'\n    print('{\"principais\": ' + principais + ', \"perfis\": ' + perfis + '}')\nelif sys.argv[1] in ('--lista-json',):"))
        self.criar_comando.chmod(448)
        self.terminal = self.bin / 'jangada-terminal'
        self.terminal.write_text(
            "#!/usr/bin/env python3\nimport json, pathlib, subprocess, sys\n"
            "pasta = pathlib.Path(__file__).resolve().parent.parent\nargs = sys.argv[1:]\n"
            "(pasta / 'terminal.json').write_text(json.dumps(args))\n"
            "import time\n"
            "if (pasta / 'terminal-atraso').exists():\n    time.sleep(float((pasta / 'terminal-atraso').read_text()))\n"
            "r = subprocess.run(args[args.index('-e') + 1:], stdin=subprocess.DEVNULL, capture_output=True, text=True)\n"
            "(pasta / 'terminal-saida.json').write_text(json.dumps([r.returncode, r.stdout, r.stderr]))\n")
        self.terminal.chmod(448)
        self.projeto_comando = self.bin / 'jangada-projeto'
        self.projeto_comando.write_text(
            "#!/usr/bin/env python3\nimport json, pathlib, sys\n"
            "pasta = pathlib.Path(__file__).resolve().parent.parent\n"
            "with (pasta / 'projeto.log').open('a') as f:\n    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
            "if (pasta / 'projeto-atraso').exists():\n    import time\n    time.sleep(float((pasta / 'projeto-atraso').read_text()))\n"
            "if (pasta / 'projeto-recusa').exists():\n    print('cadastro recusado', file=sys.stderr)\n    sys.exit(2)\n")
        self.projeto_comando.chmod(448)
        self.lista = Lista(self.raiz / 'lista')
        self.lista.write_text('aguardando\tprojeto--um\t/tmp/projeto\thoje\tagente/um\tTarefa um\ntrabalhando\tprojeto--dois\t/tmp/projeto\thoje\tagente/dois\tTarefa dois\n')
        (self.raiz / 'apresentacao.json').write_text(json.dumps({'agente': 'codex', 'tarefa': "<img src='https://exemplo/imagem'>", 'raiz': '/tmp/projeto', 'mensagem': '<b>Texto puro</b>'}))
        self.janela = Janela(True, self.raiz, self.estado)
        # Grupos dos coordenadores com relógio fixo: "parado há mais de 7 dias" não muda com a data do teste.
        self.janela.coordenadores.agora = AGORA_COORDENADORES
        self.janela.e_git = lambda _: True
        self.janela.timer.stop()
        self.janela.cotas.parar_repeticao()
        self.esperar_consulta()
        confirmacao = patch.object(self.janela, 'confirmar_encerramento', return_value=True, create=True)
        self.confirmacao_encerrar = confirmacao
        confirmacao.start()
        self.addCleanup(confirmacao.stop)

    def test_encerrar_confirma_com_nao_padrao_e_respeita_recusa(self):
        self.confirmacao_encerrar.stop()
        def recusar(dialogo):
            self.assertEqual(dialogo.windowTitle(), 'Encerrar sem integrar')
            self.assertIn('projeto--um', dialogo.text())
            self.assertEqual(dialogo.defaultButton(), dialogo.button(QMessageBox.StandardButton.No))
            self.assertEqual(dialogo.textFormat(), Qt.TextFormat.PlainText)
            return QMessageBox.StandardButton.No.value
        with patch.object(QMessageBox, 'exec', new=recusar), \
             patch.object(QProcess, 'startDetached', return_value=(True, 123)) as iniciar:
            self.janela.encerrar.click()
            iniciar.assert_not_called()
            self.assertFalse(self.janela.pasta_finalizacao('projeto--um').exists())
        with patch.object(QMessageBox, 'exec', return_value=QMessageBox.StandardButton.Yes.value), \
             patch.object(QProcess, 'startDetached', return_value=(True, 123)) as iniciar:
            self.janela.encerrar.click()
            iniciar.assert_called_once()

    def test_encerrar_reconfere_selecao_apos_dialogo(self):
        self.confirmacao_encerrar.stop()
        def trocar(_):
            self.janela.selecionar_nome('projeto--dois')
            return QMessageBox.StandardButton.Yes.value
        with patch.object(QMessageBox, 'exec', new=trocar), \
             patch.object(QProcess, 'startDetached', return_value=(True, 123)) as iniciar:
            self.janela.finalizar(False)
            iniciar.assert_not_called()
            self.assertIn('durante a confirmação', self.janela.status.text())

    def test_encerrar_informa_mudanca_de_atividade_durante_confirmacao(self):
        self.confirmacao_encerrar.stop()
        def atualizar(_):
            self.janela.sessoes['projeto--um'] = janela.replace(self.janela.sessoes['projeto--um'], mensagem='Nova atividade')
            return QMessageBox.StandardButton.Yes.value
        with patch.object(QMessageBox, 'exec', new=atualizar), \
             patch.object(QProcess, 'startDetached', return_value=(True, 123)) as iniciar:
            self.janela.finalizar(False)
            iniciar.assert_not_called()
            self.assertIn('durante a confirmação', self.janela.status.text())

    def test_atalho_encerrar_preserva_recortar_texto(self):
        self.janela.show()
        self.janela.activateWindow()
        self.janela.abas.setCurrentWidget(self.janela.detalhes)
        campo = self.janela.detalhes
        campo.setReadOnly(False)
        campo.setPlainText('texto para recortar')
        campo.setFocus()
        campo.selectAll()
        APP.processEvents()
        with patch.object(self.janela, 'finalizar') as finalizar:
            QTest.keyClick(campo, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
            self.assertEqual(campo.toPlainText(), '')
            finalizar.assert_not_called()
            QTest.keyClick(campo, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
            finalizar.assert_called_once_with(False)

    def test_operacional_resumo_de_erros_e_detalhe_sob_demanda(self):
        op = self.carregar_operacional()
        erros = [f'sessão sem raiz válida: exemplo--{i}\n<b>dado</b>' for i in range(40)]
        op.mostrar(dict(op.dados, erros=erros))
        self.assertEqual(op.status.text(), '40 erros na consulta. Ações bloqueadas.')
        self.assertFalse(op.validos)
        self.assertTrue(op.ver_erros.isEnabled())
        with patch('operacional.QMessageBox.exec', return_value=QMessageBox.StandardButton.Ok.value) as abrir:
            op.ver_erros.click()
            abrir.assert_called_once()
        self.assertEqual(op.dialogo_erros.detailedText(), '\n'.join(erros))
        self.assertEqual(op.dialogo_erros.textFormat(), Qt.TextFormat.PlainText)
        op.mostrar(dict(op.dados, erros=[]))
        self.assertTrue(op.ver_erros.isHidden())
        self.assertFalse(op.dialogo_erros.isVisible())

    def test_erros_permanecem_abertos_durante_atualizacao(self):
        op = self.carregar_operacional()
        erros = ['sessão sem raiz válida: exemplo--1']
        op.mostrar(dict(op.dados, erros=erros))
        op.dialogo_erros.setDetailedText('\n'.join(erros))
        op.dialogo_erros.show()
        APP.processEvents()
        op.mostrar(dict(op.dados))
        self.assertTrue(op.dialogo_erros.isVisible())
        erros = erros + ['sessão sem raiz válida: exemplo--2']
        op.mostrar(dict(op.dados, erros=erros))
        self.assertTrue(op.dialogo_erros.isVisible())
        self.assertEqual(op.dialogo_erros.detailedText(), '\n'.join(erros))
        self.assertEqual(op.dialogo_erros.text(), '2 erros na consulta. Ações bloqueadas.')
        op.mostrar(dict(op.dados, erros=[]))
        self.assertFalse(op.dialogo_erros.isVisible())

    def test_falha_nova_nao_mostra_erros_da_consulta_anterior(self):
        op = self.carregar_operacional()
        op.mostrar(dict(op.dados, erros=['sessão sem raiz válida: exemplo']))
        op.dialogo_erros.show()
        op.falhar('Consulta inválida. Dados anteriores desatualizados; ações bloqueadas.')
        self.assertTrue(op.ver_erros.isHidden())
        self.assertFalse(op.dialogo_erros.isVisible())
        with patch('operacional.QMessageBox.exec') as abrir:
            op.mostrar_erros()
            abrir.assert_not_called()

    def test_alt_m_sem_selecao_mostra_orientacao_visivel(self):
        j = self.janela
        j.resize(940, 700)
        j.show()
        j.activateWindow()
        APP.processEvents()
        QTest.keyClick(j, Qt.Key.Key_M, Qt.KeyboardModifier.AltModifier)
        self.assertIs(j.centrais.currentWidget(), j.coordenadores)
        self.assertFalse(j.coordenadores.escolha.isHidden())
        self.assertIn('antes de escrever', j.coordenadores.escolha.text())

    def test_encerrar_mostra_borda_quando_recebe_foco(self):
        j = self.janela
        j.show()
        j.activateWindow()
        self.assertFalse(j.encerrar.isVisible())
        self.assertTrue(j.encerrar.isHidden())
        j.abrir.setFocus()
        APP.processEvents()
        botao = j.mais_acoes
        sem_foco = botao.grab().toImage().pixelColor(botao.width() // 2, 0)
        botao.setFocus()
        APP.processEvents()
        com_foco = botao.grab().toImage().pixelColor(botao.width() // 2, 0)
        self.assertNotEqual(com_foco, sem_foco)

    def test_janela_estreita_preserva_estado_e_acesso_aos_coordenadores(self):
        j = self.janela
        j.resize(700, 460)
        j.show()
        APP.processEvents()
        self.assertEqual((j.width(), j.height()), (700, 460))
        self.assertEqual(j.centrais.indexOf(j.coordenadores), 2)
        self.assertEqual(j.lista.columnCount(), 1)
        self.assertTrue(j.lista.isHeaderHidden())
        j.coordenadores.focar_lista()
        self.assertIs(j.centrais.currentWidget(), j.coordenadores)
        self.assertTrue(j.coordenadores.painel.isHidden())
        j.resize(1440, 900)
        APP.processEvents()
        self.assertFalse(hasattr(j, 'area'))
        self.assertEqual(j.centrais.indexOf(j.coordenadores), 2)
        self.assertEqual(j.lista.columnCount(), 1)
        self.assertTrue(j.lista.isHeaderHidden())

    def test_paineis_nao_comprimem_tabelas_e_parecer(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna = self.carregar_coordenadores()
        self.escolher_coordenador(coluna, 'horta--coordenador')
        self.janela.resize(1440, 900)
        self.janela.show()
        self.janela.mostrar_rodadas()
        aguardar(lambda: not any(c.ocupada() for c in self.janela.rodadas.consultas))
        APP.processEvents()
        self.assertGreaterEqual(self.janela.rodadas.tabela.height(), 160)
        self.assertGreaterEqual(self.janela.rodadas.parecer.height(), 140)
        self.assertEqual(coluna.caixa.accessibleName(), 'Mensagem para o coordenador')
        self.assertTrue(coluna.caixa.placeholderText().startswith('Mensagem para o coordenador'))
        self.janela.mostrar_coordenadores()
        APP.processEvents()
        self.assertFalse(coluna.estreito)
        self.assertGreaterEqual(coluna.arvore.height(), 190)
        self.janela.resize(700, 700)
        APP.processEvents()
        self.assertTrue(coluna.estreito)
        self.assertTrue(coluna.seletor.isVisible())
        self.janela.resize(1200, 780)
        APP.processEvents()
        self.assertFalse(coluna.estreito)
        self.assertGreaterEqual(coluna.arvore.height(), 190)

    def git(self, pasta, *argumentos):
        return subprocess.run([GIT, '-C', str(pasta), *argumentos], capture_output=True, text=True, check=True).stdout.strip()

    def repositorio(self, pasta):
        pasta.mkdir()
        self.git(pasta, 'init', '--quiet')
        (pasta / 'a.txt').write_text('conteúdo seu\n')
        self.git(pasta, 'add', 'a.txt')
        self.git(pasta, '-c', 'user.name=T', '-c', 'user.email=t@t', 'commit', '--quiet', '-m', 'seu commit')

    def cadastros(self):
        log = self.raiz / 'projeto.log'
        linhas = [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
        return [l for l in linhas if l[-1:] == ['cadastrar']]

    def abrir_projeto(self, base):
        self.janela.e_git = projeto.e_git
        with patch.dict(os.environ, {'JANGADA_PROJETOS': str(base)}):
            self.janela.novo_projeto.click()
        return self.janela.dialogo_projeto

    def esperar_preparo(self, alvo):
        aguardar(lambda: not alvo.conferindo)

    def esperar_projeto(self, dialogo):
        aguardar(lambda: dialogo.caminho is not None or dialogo.criar.isEnabled())

    @staticmethod
    def fichas_padrao():
        from visual.fichas import PADRAO
        return {modo: dict(cores) for modo, cores in PADRAO.items()}

    def escrever_fichas(self, conteudo):
        arquivo = self.config_fichas / 'fichas.json'
        arquivo.unlink(missing_ok=True)
        if conteudo is not None:
            arquivo.write_text(conteudo)

    def central_com_fichas(self, conteudo):
        self.escrever_fichas(conteudo if conteudo is None or isinstance(conteudo, str) else json.dumps(conteudo))
        central = Janela(True, self.raiz, self.estado)
        central.timer.stop()
        central.cotas.parar_repeticao()
        self.addCleanup(central.close)
        aguardar(lambda: central.consulta.state() == QProcess.ProcessState.NotRunning)
        central.resize(1200, 780)
        central.show()
        APP.processEvents()
        return central

    @staticmethod
    def aviso_no_modo(central, indice):
        central.modo.setCurrentIndex(indice)
        APP.processEvents()
        return central.aviso_reserva

    def esperar_consulta(self):
        aguardar(lambda: self.janela.consulta.state() == QProcess.ProcessState.NotRunning)
        aguardar(lambda: self.janela.consulta_observacao.state() == QProcess.ProcessState.NotRunning)

    def test_parser_de_observacao_valida_referencias_opacas_e_recusa_entrada_invalida(self):
        caminhos = ['/fora/do/estado/arquivo.json', '/referencia/opaca']
        self.assertEqual(ler_observacao(json.dumps({'versao': 1, 'caminhos': caminhos})), caminhos)
        for dados in ({'versao': True, 'caminhos': []}, {'versao': 2, 'caminhos': []},
                      {'versao': 1, 'caminhos': [{}]},
                      {'versao': 1, 'caminhos': ['/a', '/a']},
                      {'versao': 1, 'caminhos': ['relativo']},
                      {'versao': 1, 'caminhos': ['/a\n']},
                      {'versao': 1, 'caminhos': ['/x' * 2049]},
                      {'versao': 1, 'caminhos': ['/a'] * 4097}):
            with self.subTest(dados=dados), self.assertRaises(ValueError):
                ler_observacao(json.dumps(dados))
        with self.assertRaises(ValueError):
            ler_observacao(json.dumps({'versao': 1, 'caminhos': ['/x' * 200000]}))

    def test_marca_carrega_com_transparencia_e_preserva_titulo_quando_ausente(self):
        marcas = [rotulo for rotulo in self.janela.findChildren(QLabel)
                  if rotulo.accessibleName() == 'Jangada']
        self.assertEqual(len(marcas), 2)
        imagem = marcas[0].pixmap().toImage()
        self.assertEqual((imagem.width(), imagem.height()), (40, 40))
        self.assertEqual(imagem.pixelColor(0, 0).alpha(), 0)
        self.assertTrue((janela.RAIZ / 'default/logo/jangada-symbolic.svg').is_file())
        with patch.object(aparencia, 'QPixmap', return_value=aparencia.QPixmap()):
            central_sem_marca = Janela(False, self.raiz, self.estado)
        try:
            central_sem_marca.resize(700, 460)
            central_sem_marca.show()
            APP.processEvents()
            self.assertFalse(any(rotulo.accessibleName() == 'Jangada'
                                 for rotulo in central_sem_marca.findChildren(QLabel)))
            self.assertTrue(central_sem_marca.marca_reserva.isVisible())
            self.assertEqual(central_sem_marca.marca_reserva.text(), 'Jangada')
            self.assertLessEqual(central_sem_marca.cabecalho.geometry().right(), 700)
        finally:
            central_sem_marca.close()

    def carregar_operacional(self):
        projetos = [dict(id='a' * 64, nome='Mesmo nome', caminho='/projeto-a'),
                    dict(id='b' * 64, nome='Mesmo nome', caminho='/projeto-b')]
        dados = dict(projetos=projetos, atividades=[], sessoes=[], execucoes=[], revisoes=[], eventos=[], erros=[],
                     tarefas=[dict(id='T1', projeto=p['id'], status='QUEUED', estado='Pronta',
                                   especificacao={'pedido': '<b>Texto como dado</b>'}) for p in projetos])
        self.janela.operacional.mostrar(dados)
        return self.janela.operacional

    def test_operacional_identifica_tarefa_por_projeto_e_preserva_alvo(self):
        op = self.carregar_operacional()
        primeiro = op.lista.topLevelItem(0).child(0)
        segundo = op.lista.topLevelItem(1).child(0)
        op.lista.setCurrentItem(primeiro)
        self.assertIn('<b>Texto como dado</b>', op.detalhes.toPlainText())
        op.busca.setText('Texto como dado')
        op.buscar()
        self.assertEqual(op.detalhes.textCursor().selectedText(), 'Texto como dado')
        self.assertTrue(op.botoes['pausar'].isEnabled())
        with patch.object(op, 'executar') as executar:
            op.agir('pausar')
            self.assertEqual(executar.call_args.args[1], ['--projeto', '/projeto-a', 'T1', 'pausar'])
        op.lista.setCurrentItem(segundo)
        with patch.object(op, 'executar') as executar:
            op.agir('pausar')
            self.assertEqual(executar.call_args.args[1], ['--projeto', '/projeto-b', 'T1', 'pausar'])
        self.assertFalse(op.sessao.isEnabled())
        op.mostrar(dict(op.dados, tarefas=[]))
        self.assertFalse(op.botoes['pausar'].isEnabled())

    def test_operacional_recusa_cancelamento_e_dados_parciais(self):
        op = self.carregar_operacional()
        op.lista.setCurrentItem(op.lista.topLevelItem(0).child(0))
        with patch.object(janela.Operacional, 'executar') as executar, \
             patch('operacional.QMessageBox.exec', return_value=janela.QMessageBox.StandardButton.No.value):
            op.agir('cancelar')
            executar.assert_not_called()
        op.falhar('Consulta parcial')
        self.assertFalse(op.botoes['cancelar'].isEnabled())
        self.assertIn('Texto como dado', op.detalhes.toPlainText())

    def test_projeto_sem_caminho_fica_somente_leitura(self):
        op = self.carregar_operacional()
        op.dados['projetos'][0]['caminho'] = None
        op.mostrar(op.dados)
        op.lista.setCurrentItem(op.lista.topLevelItem(0).child(0))
        self.assertIn('Texto como dado', op.detalhes.toPlainText())
        self.assertTrue(all(not b.isEnabled() for b in op.botoes.values()))
        for titulo in ('Nova atividade', 'Importar plano'):
            self.assertFalse(op.botoes_projeto[titulo].isEnabled())
        self.assertTrue(op.botoes_projeto['Cadastrar projeto'].isEnabled())
        with patch.object(op, 'executar') as executar:
            op.agir('pausar')
            op.atividade()
            op.importar()
            with patch('operacional.QFileDialog.getExistingDirectory', return_value='') as escolher:
                op.cadastrar()
                escolher.assert_called_once()
            executar.assert_not_called()
        op.executar('tarefa', ['--projeto', None, 'T1', 'pausar'])
        self.assertIn('Ação recusada', op.status.text())
        self.assertEqual(op.acao.state(), QProcess.ProcessState.NotRunning)

    def fila_sintetica(self, tarefas_a, tarefas_b=(), erros=()):
        """Dois projetos de mesmo nome, com as tarefas informadas por status."""
        projetos = [dict(id='a' * 64, nome='Mesmo nome', caminho='/tmp/horta'),
                    dict(id='b' * 64, nome='Mesmo nome', caminho='/projeto-b')]
        tarefas = [dict(id=f'T{i}', projeto=p['id'], status=status)
                   for p, lote in zip(projetos, (tarefas_a, tarefas_b)) for i, status in enumerate(lote)]
        return dict(projetos=projetos, atividades=[], sessoes=[], execucoes=[], revisoes=[], eventos=[],
                    erros=list(erros), tarefas=tarefas)

    def op_pronto(self):
        """Espera a consulta inicial (a falsa não devolve fila) para que ela não sobrescreva os dados do teste."""
        op = self.janela.operacional
        aguardar(lambda: op.consulta.state() == QProcess.ProcessState.NotRunning)
        return op

    def selecionar_projeto(self, op, indice):
        op.lista.setCurrentItem(op.lista.topLevelItem(indice))
        return op.contagem.text()

    def test_contagem_no_projeto_acompanha_a_selecao_e_exclui_encerradas(self):
        op = self.op_pronto()
        op.mostrar(self.fila_sintetica(['QUEUED', 'PAUSED', 'COMPLETED', 'REVIEW_REQUIRED', 'WAITING_QUOTA'],
                                       ['QUEUED', 'COMPLETED']))
        a = self.selecionar_projeto(op, 0)
        self.assertIn('Tarefas abertas no projeto: 4\n', a + '\n')
        self.assertIn('Projeto selecionado: Mesmo nome (/tmp/horta)', a)
        b = self.selecionar_projeto(op, 1)
        self.assertIn('Tarefas abertas no projeto: 1\n', b + '\n')
        self.assertIn('(/projeto-b)', b)
        op.lista.setCurrentItem(op.lista.topLevelItem(0).child(1))
        self.assertIn('Tarefas abertas no projeto: 4', op.contagem.text())
        op.lista.setCurrentItem(op.lista.topLevelItem(1).child(0))
        self.assertIn('Tarefas abertas no projeto: 1', op.contagem.text())
        self.assertNotIn('atuação', op.contagem.text())

    def test_contagem_zero_exige_consulta_valida_e_sem_tarefa_aberta(self):
        op = self.op_pronto()
        op.mostrar(self.fila_sintetica(['COMPLETED', 'COMPLETED'], []))
        self.assertIn('Tarefas abertas no projeto: 0', self.selecionar_projeto(op, 0))
        self.assertIn('Tarefas abertas no projeto: 0', self.selecionar_projeto(op, 1))

    def test_contagem_indisponivel_sem_consulta_ou_com_falha_e_volta_na_proxima(self):
        op = self.op_pronto()
        self.assertIn('Tarefas abertas no projeto: indisponível', '\n'.join(op.contagem_do_projeto('a' * 64)))
        self.assertIn('Selecione', op.contagem.text())
        op.mostrar(self.fila_sintetica(['QUEUED']))
        self.assertIn('abertas no projeto: 1', self.selecionar_projeto(op, 0))
        op.falhar('Consulta inválida.')
        texto = op.contagem.text()
        self.assertIn('Tarefas abertas no projeto: indisponível', texto)
        self.assertIn('desatualizados', texto)
        self.assertNotIn('abertas no projeto: 1', texto)
        op.mostrar(self.fila_sintetica(['QUEUED', 'PAUSED']))
        self.assertIn('abertas no projeto: 2', op.contagem.text())

    def test_contagem_antes_da_primeira_consulta_e_indisponivel(self):
        from operacional import SEM_CONSULTA
        op = self.op_pronto()
        op.dados, op.situacao = self.fila_sintetica(['QUEUED']), SEM_CONSULTA
        texto = '\n'.join(op.contagem_do_projeto('a' * 64))
        self.assertIn('ainda não foi consultada', texto)
        self.assertNotIn('abertas no projeto: 1', texto)

    def test_contagem_indisponivel_com_erros_e_cobertura_parcial(self):
        op = self.op_pronto()
        op.mostrar(self.fila_sintetica(['QUEUED'], ['QUEUED'], erros=['banco ilegível']))
        for indice in (0, 1):
            texto = self.selecionar_projeto(op, indice)
            self.assertIn('Tarefas abertas no projeto: indisponível', texto)
            self.assertIn('1 erro', texto)
            self.assertIn('parcial', texto)

    def test_contagem_indisponivel_com_estado_sem_prova_so_no_projeto_afetado(self):
        op = self.op_pronto()
        for estranho in ('CANCELLED', 'BLOCKED', 'FAILED', 'queued', '', None, ['QUEUED'], 7):
            with self.subTest(estado=estranho):
                op.mostrar(self.fila_sintetica(['QUEUED', estranho], ['QUEUED', 'COMPLETED']))
                afetado = self.selecionar_projeto(op, 0)
                self.assertIn('Tarefas abertas no projeto: indisponível', afetado)
                self.assertIn('sem prova', afetado)
                self.assertIn('Tarefas abertas no projeto: 1', self.selecionar_projeto(op, 1))

    def test_contagem_indisponivel_com_identificadores_repetidos(self):
        op = self.op_pronto()
        dados = self.fila_sintetica(['QUEUED', 'QUEUED'])
        dados['tarefas'][1]['id'] = 'T0'
        op.mostrar(dados)
        self.assertIn('repetidos', self.selecionar_projeto(op, 0))

    def contagem_apos_alterar(self, op, alterar):
        """Aplica `alterar` aos dados válidos de dois projetos e devolve as linhas de cada projeto."""
        dados = self.fila_sintetica(['QUEUED', 'PAUSED'], ['QUEUED'])
        op.mostrar(dados)
        alterar(op.dados)
        op.situacao = ''
        return ['\n'.join(op.contagem_do_projeto(p['id'])) for p in op.dados['projetos']]

    def test_contagem_nao_vira_zero_com_cobertura_de_tarefas_invalida(self):
        op = self.op_pronto()
        def sem_lista(dados):
            del dados['tarefas']
        casos = {'lista ausente': sem_lista,
                 'lista nula': lambda d: d.update(tarefas=None),
                 'lista como objeto': lambda d: d.update(tarefas={'T0': {}}),
                 'lista como texto': lambda d: d.update(tarefas='lixo'),
                 'registro texto': lambda d: d['tarefas'].append('lixo'),
                 'registro nulo': lambda d: d['tarefas'].append(None),
                 'registro lista': lambda d: d['tarefas'].append([]),
                 'registro vazio': lambda d: d['tarefas'].append({}),
                 'projeto ausente': lambda d: d['tarefas'].append(dict(id='X', status='QUEUED')),
                 'projeto desconhecido': lambda d: d['tarefas'].append(dict(id='X', projeto='z' * 64, status='QUEUED')),
                 'projeto lista': lambda d: d['tarefas'].append(dict(id='X', projeto=['a'], status='QUEUED')),
                 'projeto objeto': lambda d: d['tarefas'].append(dict(id='X', projeto={}, status='QUEUED'))}
        for nome, alterar in casos.items():
            with self.subTest(caso=nome):
                for texto in self.contagem_apos_alterar(op, alterar):
                    self.assertIn('Tarefas abertas no projeto: indisponível', texto)
                    self.assertNotRegex(texto, r'Tarefas abertas no projeto: \d')

    def test_contagem_com_id_de_tarefa_invalido_afeta_so_o_projeto_da_tarefa(self):
        op = self.op_pronto()
        def ausente(dados):
            del dados['tarefas'][0]['id']
        casos = {'ausente': ausente, 'nulo': lambda d: d['tarefas'][0].update(id=None),
                 'vazio': lambda d: d['tarefas'][0].update(id=''), 'número': lambda d: d['tarefas'][0].update(id=7),
                 'lista': lambda d: d['tarefas'][0].update(id=['T0']),
                 'objeto': lambda d: d['tarefas'][0].update(id={'x': 1})}
        for nome, alterar in casos.items():
            with self.subTest(id=nome):
                afetado, outro = self.contagem_apos_alterar(op, alterar)
                self.assertIn('Tarefas abertas no projeto: indisponível', afetado)
                self.assertIn('identificador ausente ou inválido', afetado)
                self.assertNotRegex(afetado, r'Tarefas abertas no projeto: \d')
                self.assertIn('Tarefas abertas no projeto: 1\n', outro + '\n')

    def test_contagem_com_id_invalido_em_tarefa_unica_nao_passa(self):
        op = self.op_pronto()
        for invalido in (None, '', ['T0'], {'x': 1}):
            with self.subTest(id=invalido):
                dados = self.fila_sintetica(['QUEUED'])
                op.mostrar(dados)
                op.dados['tarefas'][0]['id'] = invalido
                op.situacao = ''
                self.assertIn('Tarefas abertas no projeto: indisponível',
                              '\n'.join(op.contagem_do_projeto('a' * 64)))

    def test_aguardando_autorizacao_nunca_vira_numero(self):
        op = self.op_pronto()
        estados = ['QUEUED', 'PAUSED', 'WAITING_PROVIDER', 'WAITING_QUOTA', 'WAITING_REVIEWER',
                   'REVIEW_REQUIRED', 'REVISION_REQUIRED', 'COMPLETED']
        dados = self.fila_sintetica(estados)
        dados['sessoes'] = [dict(projeto='a' * 64, sessao='horta--tarefa', estado='aguardando')]
        dados['tarefas'][0]['mensagem'] = 'aguardando autorização do dono'
        op.mostrar(dados)
        texto = self.selecionar_projeto(op, 0)
        self.assertIn('Tarefas abertas no projeto: 7', texto)
        self.assertIn('Aguardando autorização no projeto: indisponível. A fila não registra espera', texto)
        self.assertNotRegex(texto, r'Aguardando autorização no projeto: \d')
        op.mostrar(self.fila_sintetica([]))
        self.assertIn('Aguardando autorização no projeto: indisponível', self.selecionar_projeto(op, 0))

    def test_contagem_na_simulacao_e_indisponivel(self):
        simulada = Janela(False, self.raiz, self.estado)
        self.addCleanup(simulada.close)
        op = simulada.operacional
        op.mostrar(self.fila_sintetica(['QUEUED']))
        texto = self.selecionar_projeto(op, 0)
        self.assertIn('Simulação', texto)
        self.assertNotIn('abertas no projeto: 1', texto)

    def test_contagem_acompanha_a_consulta_real_da_fila(self):
        op = self.op_pronto()
        self.projeto_comando.write_text(
            "#!/usr/bin/env python3\nimport pathlib, sys\n"
            "pasta = pathlib.Path(__file__).resolve().parent.parent\n"
            "if sys.argv[1] == 'consultar':\n    f = pasta / 'fila.json'\n"
            "    sys.stdout.write(f.read_text() if f.exists() else '')\n")
        fila = self.raiz / 'fila.json'
        for conteudo, esperado in ((json.dumps(self.fila_sintetica(['QUEUED', 'PAUSED'])), 'abertas no projeto: 2'),
                                   ('{inválido', 'Tarefas abertas no projeto: indisponível'),
                                   (json.dumps(self.fila_sintetica(['QUEUED'], erros=['falha'])), 'parcial'),
                                   (json.dumps(self.fila_sintetica(['QUEUED', 'COMPLETED'])), 'abertas no projeto: 1')):
            with self.subTest(esperado=esperado):
                fila.write_text(conteudo)
                op.atualizar()
                aguardar(lambda: op.consulta.state() == QProcess.ProcessState.NotRunning)
                aguardar(lambda: esperado in op.contagem.text() or op.lista.currentItem() is None)
                if op.lista.currentItem() is None:
                    op.lista.setCurrentItem(op.lista.topLevelItem(0))
                self.assertIn(esperado, op.contagem.text())

    def test_painel_do_coordenador_mostra_contagem_do_projeto_dele(self):
        coluna = self.carregar_coordenadores_sem_erro()
        op = self.op_pronto()
        op.mostrar(self.fila_sintetica(['QUEUED', 'COMPLETED', 'PAUSED'], ['QUEUED']))
        self.escolher_coordenador(coluna, 'horta--coordenador')
        self.assertIn('Tarefas abertas no projeto: 2', coluna.contagem.text())
        self.assertIn('Aguardando autorização no projeto: indisponível', coluna.contagem.text())
        op.mostrar(self.fila_sintetica(['QUEUED']))
        self.assertIn('Tarefas abertas no projeto: 1', coluna.contagem.text())
        self.escolher_coordenador(coluna, 'caderno--coordenador')
        self.assertIn('não consta na fila', coluna.contagem.text())
        self.assertNotIn('Tarefas abertas no projeto: 1', coluna.contagem.text())
        self.escolher_coordenador(coluna, 'horta--coordenador')
        op.falhar('Consulta inválida.')
        self.assertIn('Tarefas abertas no projeto: indisponível', coluna.contagem.text())
        op.mostrar(dict(self.fila_sintetica(['QUEUED'], erros=['x'])))
        self.assertIn('parcial', coluna.contagem.accessibleDescription())

    def test_painel_do_coordenador_recusa_pasta_ambigua_ou_sem_projeto(self):
        coluna = self.carregar_coordenadores_sem_erro()
        op = self.op_pronto()
        dados = self.fila_sintetica(['QUEUED'], ['QUEUED'])
        dados['projetos'][1]['caminho'] = '/tmp/horta'
        op.mostrar(dados)
        self.escolher_coordenador(coluna, 'horta--coordenador')
        self.assertIn('Mais de um projeto', coluna.contagem.text())
        self.assertNotIn('abertas no projeto: 1', coluna.contagem.text())
        self.coordenadores_falsos(projeto=None)
        self.carregar_coordenadores()
        self.op_pronto().mostrar(dados)
        self.escolher_coordenador(coluna, 'horta--coordenador')
        self.assertIn('absoluto e válido', coluna.contagem.accessibleDescription())

    def carregar_coordenadores_sem_erro(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna = self.carregar_coordenadores()
        self.op_pronto()
        return coluna

    def test_contagem_recusa_identificador_de_projeto_repetido_mesmo_com_caminhos_distintos(self):
        coluna = self.carregar_coordenadores_sem_erro()
        op = self.op_pronto()
        dados = self.fila_sintetica(['QUEUED'], ['PAUSED'])
        dados['projetos'][1]['id'] = dados['projetos'][0]['id']
        for i, tarefa in enumerate(dados['tarefas']):
            tarefa.update(projeto=dados['projetos'][0]['id'], id=f'T{i}')
        op.mostrar(dados)
        self.assertIn('único projeto', self.selecionar_projeto(op, 0))
        self.assertNotRegex(op.contagem.text(), r'abertas no projeto: \d')
        self.escolher_coordenador(coluna, 'horta--coordenador')
        self.assertIn('Tarefas abertas no projeto: indisponível', coluna.contagem.text())
        self.assertNotRegex(coluna.contagem.text(), r'abertas no projeto: \d')

    def test_painel_exige_caminho_absoluto_valido_e_tolera_retratos_legados(self):
        coluna = self.carregar_coordenadores_sem_erro()
        op = self.op_pronto()
        for caminho in ('horta', '', None, 7, '/tmp/horta\nx', '/tmp/ho\x00rta'):
            with self.subTest(caminho=caminho):
                dados = self.fila_sintetica(['QUEUED'])
                dados['projetos'][0]['caminho'] = caminho
                op.mostrar(dados)
                self.escolher_coordenador(coluna, 'horta--coordenador')
                self.assertIn('não consta na fila', coluna.contagem.text())
                self.assertNotRegex(coluna.contagem.text(), r'abertas no projeto: \d')
        self.coordenadores_falsos(projeto=None)
        self.carregar_coordenadores()
        self.op_pronto().mostrar(self.fila_sintetica(['QUEUED']))
        self.escolher_coordenador(coluna, 'horta--coordenador')
        self.assertIn('absoluto e válido', coluna.contagem.accessibleDescription())
        for legado in ({}, {'projetos': [{'nome': 'horta', 'caminho': '/tmp/horta'}, 'lixo', {}]},
                       {'projetos': [{'id': 'x', 'caminho': '/tmp/horta'}], 'tarefas': ['lixo', {}]}):
            with self.subTest(legado=legado):
                self.coordenadores_falsos()
                self.carregar_coordenadores()
                self.op_pronto()
                op.dados, op.situacao = legado, ''
                op.selecionar()
                coluna.mostrar_painel()
                self.assertIn('Tarefas abertas no projeto: indisponível', coluna.contagem.text())
                self.assertNotRegex(coluna.contagem.text(), r'abertas no projeto: \d')

    def test_entrega_mostra_nivel_desconhecido_sem_campo_contratual(self):
        base = dict(base_sha='a' * 40, candidate_sha='b' * 40, arquivos='arquivo.py | +2 -1',
                    marca={'reviewer': 'claude', 'independent': True, 'base_sha': 'a' * 40},
                    marca_atual=True, parecer='STATUS: APROVADO', validacao_local='verificação completa: aprovada')
        variantes = [base, dict(base, nivel='alto', nivel_validacao='alto', validacao='alto'),
                     dict(base, marca=dict(base['marca'], nivel='alto')), dict(base, nivel=None)]
        for dados in variantes:
            with self.subTest(campos=sorted(dados)):
                with patch.object(janela.QMessageBox, 'exec', return_value=janela.QMessageBox.StandardButton.No):
                    self.assertFalse(self.janela.confirmar_entrega(dados))
                texto = self.janela.entrega.toPlainText()
                self.assertIn('Nível de validação: desconhecido', texto)
                self.assertIn('Validação local: verificação completa: aprovada', texto)
                self.assertIn('Revisor da marca: claude', texto)
                self.assertNotIn('Nível de validação: alto', texto)

    def test_eventos_reiniciam_espera_e_consulta_operacional_dispensa_catalogos(self):
        op = self.janela.operacional
        aguardar(lambda: op.consulta.state() == QProcess.ProcessState.NotRunning)
        with patch.object(self.janela, 'preparar') as preparar:
            op.atualizar()
            self.assertEqual(preparar.call_args.args[1], ['consultar', '--todos', '--sem-catalogos'])
        aguardar(lambda: op.consulta.state() == QProcess.ProcessState.NotRunning)
        self.janela.evento_estado.stop()
        with patch.object(op, 'atualizar') as atualizar:
            for _ in range(20):
                self.janela.mudanca_estado()
            self.assertEqual(atualizar.call_count, 0)
            aguardar(lambda: atualizar.call_count == 1)

    def test_eventos_continuos_nao_adiam_atualizacao_indefinidamente(self):
        self.janela.evento_estado.stop()
        self.janela.limite_evento.stop()
        produtor = QTimer(self.janela)
        produtor.setInterval(40)
        produtor.timeout.connect(self.janela.mudanca_estado)
        chamadas = []
        inicio = time.monotonic()
        try:
            with patch.object(self.janela.operacional, 'atualizar', side_effect=lambda: chamadas.append(time.monotonic())):
                produtor.start()
                QTest.qWait(1400)
                self.assertTrue(chamadas)
                self.assertLess(chamadas[0] - inicio, 1.4)
        finally:
            produtor.stop()

    def test_modos_da_central_e_navegacao_por_teclado(self):
        self.janela.show()
        QTest.qWaitForWindowExposed(self.janela)
        self.janela.activateWindow()
        self.janela.modo.setCurrentText('Claro')
        self.assertIn(self.janela.fichas['light']['superficie'], self.janela.styleSheet())
        self.janela.mais_comandos.setFocus()
        APP.processEvents()
        QTest.keyClick(self.janela.mais_comandos, Qt.Key.Key_Tab)
        self.assertIs(APP.focusWidget(), self.janela.nova)
        self.janela.menu_comandos.aboutToShow.emit()
        acao_modo = self.janela.menu_comandos.actions()[-1]
        self.assertEqual(acao_modo.text(), 'Modo escuro')
        acao_modo.trigger()
        self.assertEqual(self.janela.modo.currentText(), 'Escuro')
        self.assertIn(self.janela.fichas['dark']['superficie'], self.janela.styleSheet())
        self.janela.menu_comandos.aboutToShow.emit()
        self.assertEqual(self.janela.menu_comandos.actions()[-1].text(), 'Modo claro')

    def test_aviso_de_reserva_oculto_com_fichas_aceitas_e_com_paleta_igual_a_reserva(self):
        from visual.fichas import PADRAO
        central = self.janela
        central.show()
        self.assertEqual(central.fichas, PADRAO)
        self.assertEqual(central.diagnostico_fichas, {'dark': None, 'light': None})
        for indice in (0, 1, 0):
            self.assertTrue(self.aviso_no_modo(central, indice).isHidden())
            self.assertEqual(central.aviso_reserva.text(), '')
        valida = self.fichas_padrao()
        valida['light']['primaria'] = '#276588'
        outra = self.central_com_fichas(valida)
        self.assertTrue(self.aviso_no_modo(outra, 1).isHidden())
        self.assertEqual(outra.fichas['light']['primaria'], '#276588')

    def test_aviso_de_reserva_para_arquivo_ausente_e_invalido(self):
        casos = [(None, 'não existe'), ('{inválido', 'não contém JSON válido'),
                 ('[]', 'não é um objeto JSON com os modos dark e light')]
        for conteudo, trecho in casos:
            with self.subTest(trecho=trecho):
                central = self.central_com_fichas(conteudo)
                for indice, nome in ((0, 'escuro'), (1, 'claro')):
                    aviso = self.aviso_no_modo(central, indice)
                    self.assertFalse(aviso.isHidden())
                    self.assertTrue(aviso.text().startswith(f'⚠ Paleta de reserva em uso no modo {nome}: '))
                    self.assertIn(trecho, aviso.text())
                    self.assertEqual(aviso.accessibleName(), aviso.text())
                from visual.fichas import PADRAO
                self.assertEqual(central.fichas, PADRAO)

    def test_aviso_de_reserva_acompanha_a_troca_de_modo_e_aponta_o_par(self):
        from visual.fichas import PADRAO, contraste
        ruim = self.fichas_padrao()
        ruim['dark']['texto_suave'] = ruim['dark']['superficie_elevada']
        central = self.central_com_fichas(ruim)
        aviso = self.aviso_no_modo(central, 0)
        self.assertFalse(aviso.isHidden())
        self.assertIn('no modo escuro: contraste insuficiente entre texto_suave (#1c2024) e superficie (#101417)',
                      aviso.text())
        self.assertIn('1,12:1, mínimo 4,5:1', aviso.text())
        self.assertTrue(self.aviso_no_modo(central, 1).isHidden())
        self.assertFalse(self.aviso_no_modo(central, 0).isHidden())
        self.assertEqual(central.fichas['dark'], PADRAO['dark'])
        modo = 'dark'
        self.assertGreaterEqual(contraste(central.fichas[modo]['texto'], central.fichas[modo]['superficie_elevada']), 4.5)
        self.assertIn(central.fichas[modo]['atencao'], central.styleSheet())

    def test_aviso_de_reserva_para_campos_invalidos_so_no_modo_afetado(self):
        campos = self.fichas_padrao()
        campos['light']['primaria'] = 'url(externo)'
        central = self.central_com_fichas(campos)
        self.assertTrue(self.aviso_no_modo(central, 0).isHidden())
        aviso = self.aviso_no_modo(central, 1)
        self.assertFalse(aviso.isHidden())
        self.assertIn('campos ausentes ou fora do formato #RRGGBB: primaria', aviso.text())
        self.assertNotIn('url(externo)', aviso.text())

    def test_aviso_de_reserva_fica_no_topo_com_janela_larga_e_estreita(self):
        central = self.central_com_fichas(None)
        camada = central.layout_principal
        for largura, altura in ((1440, 900), (1280, 900), (700, 700), (700, 460), (1440, 900)):
            with self.subTest(largura=largura, altura=altura):
                central.resize(largura, altura)
                APP.processEvents()
                self.assertEqual(camada.indexOf(central.aviso_reserva), camada.indexOf(central.cabecalho) + 1)
                self.assertLess(camada.indexOf(central.aviso_reserva), camada.indexOf(central.centrais))
                self.assertFalse(central.aviso_reserva.isHidden())

    def test_central_de_tarefas_acompanha_mudancas_sem_enviar_respostas(self):
        central = Janela(True, self.raiz, self.estado)
        central.timer.stop()
        try:
            aguardar(lambda: central.consulta.state() == QProcess.ProcessState.NotRunning)
            central.show()
            APP.processEvents()
            self.assertIn('Central de tarefas', central.windowTitle())
            self.assertEqual([central.abas.tabText(i) for i in range(central.abas.count())],
                             ['Andamento', 'Entrega', 'Detalhes'])
            self.assertFalse(hasattr(central, 'resposta'))
            self.assertEqual(central.centrais.tabText(0), 'Tarefas (2)')
            self.assertEqual(central.lista.topLevelItem(0).text(0), 'Precisa da sua resposta · 1')
            self.assertIn('<b>Texto puro</b>', central.ultima_atividade.text())
            self.assertIn('Precisa da sua resposta', central.situacao.text())
            original = central.linha_tempo.toPlainText()
            central.mostrar(central.sessoes)
            self.assertEqual(central.linha_tempo.toPlainText(), original)
            self.lista.write_text(self.lista.read_text().replace('aguardando', 'concluido'))
            central.atualizar()
            aguardar(lambda: central.consulta.state() == QProcess.ProcessState.NotRunning)
            self.assertIn('Pronto para conferir', central.situacao.text())
            self.assertIn('Pronto para conferir', central.linha_tempo.toPlainText())
            self.assertEqual(central.selecionada(), 'projeto--um')
            historico = central.linha_tempo.toPlainText()
            atividade = central.ultima_atividade.text()
            central.falha('Falha de consulta')
            self.assertEqual(central.linha_tempo.toPlainText(), historico)
            self.assertEqual(central.ultima_atividade.text(), atividade)
            self.assertFalse(central.abrir.isEnabled())
        finally:
            central.close()

    def test_tarefa_reiniciada_nao_herda_eventos_da_execucao_anterior(self):
        from dataclasses import replace
        central = Janela()
        try:
            nome = central.selecionada()
            s = central.sessoes[nome]
            central.mostrar({nome: replace(s, inicio='primeira', estado='trabalhando')})
            central.mostrar({nome: replace(s, inicio='primeira', estado='interrompido')})
            self.assertIn('Interrompida', central.linha_tempo.toPlainText())
            central.mostrar({nome: replace(s, inicio='segunda', estado='trabalhando')})
            self.assertNotIn('Interrompida', central.linha_tempo.toPlainText())
            self.assertEqual(len(central.eventos[nome]), 1)
        finally:
            central.close()

    def test_grupos_preservam_alvo_e_estado_vazio_sem_resumo(self):
        j = self.janela
        for atributo in ('resumo', 'cartoes', 'filtro_estado', 'limpar_filtros'):
            self.assertFalse(hasattr(j, atributo))
        j.selecionar_nome('projeto--dois')
        self.assertEqual(j.selecionada(), 'projeto--dois')
        j.mostrar(j.sessoes)
        self.assertEqual(j.selecionada(), 'projeto--dois')
        grupo = j.itens['projeto--dois'].parent()
        self.assertEqual(grupo.text(0), 'Em execução · 1')
        grupo.setExpanded(False)
        j.mostrar(j.sessoes)
        self.assertFalse(grupo.isExpanded())
        originais = dict(j.sessoes)
        j.mostrar({})
        self.assertIsNone(j.selecionada())
        self.assertFalse(j.abrir.isEnabled())
        self.assertIs(j.conteudo_lista.currentWidget(), j.vazio)
        self.assertEqual(j.centrais.tabText(0), 'Tarefas (0)')
        j.mostrar(originais)
        j.selecionar_nome('projeto--um')
        self.assertEqual(j.selecionada(), 'projeto--um')
        self.assertIs(j.conteudo_lista.currentWidget(), j.lista)

    def test_motivo_visivel_acompanha_recusas_existentes(self):
        j = self.janela
        j.falha('Erro simulado')
        for motivo in j.motivos.values():
            self.assertIn('Atualize', motivo.text())
        j.mostrar(j.sessoes)
        j.integracao_etapa = 'previa'
        j.selecionar()
        self.assertIn('andamento', j.motivos['integrar'].text())
        self.assertFalse(j.integrar.isEnabled())
        j.integracao_etapa = None
        j.selecionar()
        self.assertEqual(j.motivos['integrar'].text(), '')
        self.assertTrue(j.integrar.isEnabled())

    def test_linha_tempo_trata_mensagem_como_texto(self):
        j = self.janela
        s = j.sessoes[j.selecionada()]
        j.mostrar(dict(j.sessoes, **{s.nome: janela.replace(s, mensagem='<img src="https://exemplo"> & texto')}))
        self.assertIn('<img src="https://exemplo"> & texto', j.linha_tempo.toPlainText())
        self.assertIn('Tarefa encontrada', j.linha_tempo.toPlainText())

    def test_cores_derivadas_conservam_contraste(self):
        from aparencia import cores_interacao
        from visual.fichas import PADRAO, contraste, validar
        pessoal = {m: dict(c, primaria=c['texto'], texto_primario=c['superficie'])
                   for m, c in PADRAO.items()}
        for paleta in (PADRAO, validar(pessoal)):
            for modo, c in paleta.items():
                cores = cores_interacao(c, modo)
                for texto, fundo in cores['pares'].values():
                    self.assertGreaterEqual(contraste(texto, fundo), 4.5)
                self.assertEqual(cores['pares']['principal'], (c['texto_primario'], c['primaria']))
                if paleta is PADRAO:
                    self.assertNotEqual(cores['selecionado'], c['superficie_elevada'])

    def test_estado_selecionado_mantem_a_cor_nos_dois_modos(self):
        from visual.fichas import ESTADOS, contraste
        j = self.janela
        j.resize(1440, 900)
        j.show()
        base = j.sessoes['projeto--um']
        sessoes = {estado: janela.replace(base, nome=estado, estado=estado, tarefa=f'Tarefa {estado}')
                   for estado in janela.FICHA_SESSAO}
        j.mostrar(sessoes)
        for estado, ficha in janela.FICHA_SESSAO.items():
            item = j.itens[estado]
            grupo = item.parent()
            j.lista.setCurrentItem(item)
            for indice, modo in enumerate(('dark', 'light')):
                with self.subTest(estado=estado, modo=modo):
                    j.modo.setCurrentIndex(indice)
                    assentar()
                    self.assertTrue(item.isSelected())
                    self.assertEqual(grupo.text(0), f'{janela.GRUPOS[estado]} · 1')
                    cores = j.fichas[modo]
                    interacao = aparencia.cores_interacao(cores, modo)
                    fundo = interacao['selecionado']
                    cor = ESTADOS[modo][ficha]
                    self.assertEqual(grupo.foreground(0).color().name(), cor)
                    self.assertGreaterEqual(contraste(cor, cores['superficie_elevada']), 4.5)
                    self.assertGreaterEqual(contraste(cores['primaria'], fundo), 4.5)
                    self.assertGreaterEqual(contraste(cores['texto_suave'], fundo), 4.5)
                    self.assertEqual(interacao['pares']['selecionado_suave'], (cores['texto_suave'], fundo))
                    self.assertEqual(item.data(0, janela.PAPEL_LINHA2), f'{base.projeto} · {idade(base.atualizado)}')
                    escala = j.lista.viewport().devicePixelRatioF()
                    linha = j.lista.visualItemRect(item)
                    meio_y = linha.top() + linha.height() // 2

                    def pixels(imagem, topo_y, base_y, tinta):
                        return {px for px in range(round(linha.left() * escala), round(linha.right() * escala))
                                for py in range(round(topo_y * escala), round(base_y * escala))
                                if imagem.pixelColor(px, py).name() == tinta}

                    imagem = j.lista.viewport().grab().toImage()
                    self.assertEqual(imagem.pixelColor(round((linha.x() + 1) * escala),
                                                       round(linha.center().y() * escala)).name(),
                                     cores['primaria'])
                    self.assertTrue(pixels(imagem, linha.top(), meio_y, cores['primaria']))
                    self.assertTrue(pixels(imagem, meio_y, linha.bottom(), cores['texto_suave']))

    def test_seta_do_seletor_e_plana_e_tem_respiro(self):
        j = self.janela
        j.show()
        for indice, modo in enumerate(('dark', 'light')):
            with self.subTest(modo=modo):
                j.modo.setCurrentIndex(indice)
                assentar()
                imagem = j.modo.grab().toImage()
                escala = imagem.devicePixelRatio()
                cor = j.fichas[modo]['texto_suave']
                colunas = [x for x in range(imagem.width() - round(18 * escala), imagem.width() - 1)
                           if any(imagem.pixelColor(x, y).name() == cor
                                  for y in range(imagem.height() // 3, 2 * imagem.height() // 3))]
                self.assertTrue(colunas)
                self.assertLessEqual((max(colunas) - min(colunas) + 1) / escala, 9)
                self.assertAlmostEqual((imagem.width() - max(colunas) - 1) / escala, 8, delta=1)

    def test_dimensoes_temas_e_retorno_ao_foco(self):
        j = self.janela
        for largura, altura in ((1440, 900), (1280, 900), (1200, 780), (700, 460)):
            for modo in (0, 1):
                with self.subTest(largura=largura, modo=modo):
                    j.resize(largura, altura)
                    j.modo.setCurrentIndex(modo)
                    j.show()
                    j.activateWindow()
                    j.exibir_detalhe(False)
                    APP.processEvents()
                    self.assertEqual((j.width(), j.height()), (largura, altura))
                    self.assertEqual(j.centralWidget().grab().toImage().pixelColor(0, 0).name(),
                                     j.fichas['light' if modo else 'dark']['superficie'])
                    self.assertLessEqual(j.cabecalho.geometry().right(), largura)
                    self.assertGreaterEqual(j.faixa_cotas.geometry().top(), j.centrais.geometry().bottom())
                    self.assertLessEqual(j.status.geometry().right(), largura)
                    self.assertLess(j.faixa_cotas.geometry().right(), j.status.geometry().left())
                    if largura >= 940:
                        self.assertEqual(j.painel_detalhes.verticalScrollBar().maximum(), 0)
                        principal = j.integrar if j.integrar.isVisible() else j.abrir
                        for botao in (principal, j.mais_acoes):
                            caixa = botao.rect().translated(
                                botao.mapTo(j.painel_detalhes.viewport(), botao.rect().topLeft()))
                            self.assertTrue(j.painel_detalhes.viewport().rect().contains(caixa))
                    else:
                        self.assertEqual(j.ver_detalhe.text(), 'Ver tarefa')
                        self.assertEqual(j.voltar_lista.text(), 'Voltar às tarefas')
                        nome = j.selecionada()
                        j.ver_detalhe.click()
                        assentar()
                        self.assertTrue(j.painel_lista.isHidden())
                        self.assertEqual(j.painel_detalhes.verticalScrollBar().maximum(), 0)
                        self.assertEqual(j.painel_detalhes.horizontalScrollBar().maximum(), 0)
                        j.mais_acoes.setFocus()
                        APP.processEvents()
                        caixa = j.mais_acoes.rect().translated(
                            j.mais_acoes.mapTo(j.painel_detalhes.viewport(), j.mais_acoes.rect().topLeft()))
                        self.assertTrue(j.painel_detalhes.viewport().rect().contains(caixa))
                        j.voltar_lista.click()
                        self.assertEqual(j.selecionada(), nome)
                        self.assertIs(APP.focusWidget(), j.lista)

    def test_motivos_da_fila_preservam_estados_permitidos(self):
        op = self.carregar_operacional()
        op.lista.setCurrentItem(None)
        op.selecionar()
        for acao in op.botoes:
            self.assertFalse(op.botoes[acao].isEnabled())
            self.assertIn('Selecione', op.motivos[acao].text())
        op.validos = False
        op.selecionar()
        self.assertIn('Atualize', op.motivos['revisar'].text())

    def test_contagem_nao_reabre_grupo_quando_total_muda(self):
        j = self.janela
        grupo = j.itens['projeto--um'].parent()
        grupo.setExpanded(False)
        s = j.sessoes['projeto--um']
        j.mostrar(dict(j.sessoes, **{'projeto--tres': janela.replace(s, nome='projeto--tres')}))
        grupo = j.itens['projeto--um'].parent()
        self.assertIn('· 2', grupo.text(0))
        self.assertFalse(grupo.isExpanded())

    def test_selecao_por_clique_reativa_acompanhamento_estreito(self):
        j = self.janela
        j.resize(700, 460)
        j.show()
        j.exibir_detalhe(False)
        j.lista.setCurrentItem(None)
        j.ajustar_sessoes()
        self.assertFalse(j.ver_detalhe.isEnabled())
        item = j.itens['projeto--dois']
        j.lista.scrollToItem(item)
        APP.processEvents()
        QTest.mouseClick(j.lista.viewport(), Qt.MouseButton.LeftButton,
                         pos=j.lista.visualItemRect(item).center())
        self.assertEqual(j.selecionada(), 'projeto--dois')
        self.assertTrue(j.ver_detalhe.isEnabled())
        j.ver_detalhe.click()
        self.assertFalse(j.painel_detalhes.isHidden())

    def test_cursor_no_grupo_sobrevive_atualizacao_sem_virar_sessao(self):
        j = self.janela
        grupo = j.itens['projeto--um'].parent()
        j.lista.setCurrentItem(grupo)
        self.assertIsNone(j.selecionada())
        aviso = j.status.text()
        j.mostrar(j.sessoes)
        self.assertIs(j.lista.currentItem(), grupo)
        self.assertEqual(j.status.text(), aviso)
        self.assertFalse(j.ver_detalhe.isEnabled())

    def test_sessao_que_sai_da_lista_avisa_no_detalhe_estreito(self):
        j = self.janela
        j.resize(700, 460)
        j.selecionar_nome('projeto--dois')
        j.exibir_detalhe(True)
        j.mostrar({'projeto--um': j.sessoes['projeto--um']})
        self.assertIsNone(j.selecionada())
        self.assertIn('saiu da lista', j.status.text())
        self.assertFalse(j.abrir.isEnabled())

    def test_central_sem_conversa(self):
        self.assertFalse([b for b in self.janela.findChildren(QPushButton) if 'Conversa' in b.text()])
        self.assertFalse(hasattr(self.janela, 'abrir_ferramenta'))

    def test_botao_vigia_lanca_o_comando_em_processo_proprio(self):
        self.janela.menu_comandos.aboutToShow.emit()
        acoes = {a.text(): a for a in self.janela.menu_comandos.actions() if not a.isSeparator()}
        self.assertIn('Vigia', acoes)
        self.assertTrue(acoes['Vigia'].isEnabled())
        self.assertTrue(self.janela.vigia.isEnabled())
        vigia = self.bin / 'jangada-vigia'
        vigia.write_text("#!/usr/bin/env python3\nimport json, os, pathlib, sys\n"
                         "pasta = pathlib.Path(__file__).resolve().parent.parent\n"
                         "dados = {'argv': sys.argv[1:], 'pai': os.getppid(), 'jangada': os.environ.get('JANGADA_PATH')}\n"
                         "(pasta / 'vigia.json').write_text(json.dumps(dados))\n")
        vigia.chmod(0o700)
        self.janela.vigia.click()
        registro = self.raiz / 'vigia.json'
        aguardar(registro.exists)
        dados = json.loads(registro.read_text())
        self.assertEqual(dados['argv'], ['janela'])
        self.assertEqual(dados['jangada'], str(self.janela.jangada))
        self.assertNotEqual(dados['pai'], os.getpid())
        self.assertEqual(self.janela.status.text(), 'Abrindo o Vigia.')
        vigia.unlink()
        self.janela.vigia.click()
        self.assertIn('Não foi possível abrir o Vigia', self.janela.status.text())
        simulada = Janela(False, self.raiz, self.estado)
        self.addCleanup(simulada.close)
        self.assertFalse(simulada.vigia.isEnabled())
        self.assertIn('Simulação', simulada.vigia.toolTip())

    def indicadores_falso(self, saida, espera=0):
        (self.raiz / 'indicadores-saida').write_text(saida if isinstance(saida, str) else json.dumps(saida))
        comando = self.bin / 'jangada-indicadores'
        comando.write_text("#!/usr/bin/env python3\nimport pathlib, sys, time\n"
                           "pasta = pathlib.Path(__file__).resolve().parent.parent\n"
                           "assert sys.argv[1:] == ['--json']\n"
                           f"time.sleep({espera})\n"
                           "sys.stdout.write((pasta / 'indicadores-saida').read_text())\n")
        comando.chmod(0o700)

    def tarefa_indicador(self, sessao, **campos):
        return dict(dict(sessao=sessao, autor='claude', rodadas=2, rodadas_sessao=1, ultimo_resultado='aprovado',
                         tokens=dict(entrada=1000, saida=500, cache_lido=None, modelo='opus', motivo=None),
                         delegacoes=[], segundos_revisao=65), **campos)

    def contexto_falso(self, sessao, parecer=None, bruto=None):
        (self.raiz / ('contexto-' + sessao)).write_text(bruto if bruto is not None else json.dumps(
            dict(versao=1, sessao=sessao, tarefa='Tarefa', parecer=parecer)))

    def abrir_rodadas(self):
        rod = self.janela.rodadas
        if not self.janela.isVisible():
            self.janela.show()
            QTest.qWaitForWindowExposed(self.janela)
        self.janela.activateWindow()
        QTest.keyClick(self.janela, Qt.Key.Key_3, Qt.KeyboardModifier.AltModifier)
        self.assertIs(self.janela.abas.currentWidget(), self.janela.aba_entrega)
        self.janela.ver_rodadas.click()
        self.assertTrue(rod.visivel())
        aguardar(lambda: not any(c.ocupada() for c in rod.consultas))
        return rod

    def rodadas_falso(self, sessao, rodadas=None, bruto=None):
        (self.raiz / ('rodadas-' + sessao)).write_text(bruto if bruto is not None else json.dumps(
            dict(versao=1, sessao=sessao, execucao='e1', rodadas=rodadas)))

    def linhas_da_lista(self, rod):
        return [[rod.tabela.topLevelItem(i).text(c) for c in range(rod.tabela.columnCount())]
                for i in range(rod.tabela.topLevelItemCount())]

    def textos_rodadas(self, rod):
        return ([r.text() for r in rod.valores.values()]
                + [rod.status.text(), rod.status_rodadas.text(), rod.status_lista.text(),
                   rod.status_parecer.text(), rod.titulo_parecer.text(), rod.parecer.toPlainText()]
                + [t for linha in self.linhas_da_lista(rod) for t in linha])

    def test_rodadas_da_sessao_selecionada_com_parecer(self):
        self.indicadores_falso(dict(versao=1, tarefas=[self.tarefa_indicador('projeto--dois')],
                                    revisores=[], local_vs_agy=[]))
        self.contexto_falso('projeto--dois', dict(rodada=3, origem='validacao-projeto--dois-r3.md',
                                                  texto='STATUS: APROVADO\n\x1b[31mSem apontamentos\u202e.\tfim'))
        self.janela.show()
        QTest.qWaitForWindowExposed(self.janela)
        self.janela.activateWindow()
        self.assertEqual(self.janela.selecionada(), 'projeto--um')
        self.janela.lista.setCurrentItem(self.janela.itens['projeto--dois'])
        self.assertEqual(self.janela.selecionada(), 'projeto--dois')
        self.assertTrue(self.janela.abrir.isEnabled())
        rod = self.abrir_rodadas()
        self.assertEqual(rod.valores['rodadas'].text(), '2')
        self.assertEqual(rod.valores['rodadas_sessao'].text(), '1')
        self.assertEqual(rod.valores['ultimo_resultado'].text(), 'aprovado')
        self.assertEqual(rod.valores['segundos_revisao'].text(), '1 min 5 s')
        self.assertEqual(rod.valores['tokens'].text(), '1.000 e 500')
        self.assertEqual(rod.titulo_parecer.text(), 'Último parecer, rodada 3')
        self.assertEqual(rod.parecer.toPlainText(), 'STATUS: APROVADO\n[31mSem apontamentos.\tfim')
        self.assertTrue(rod.parecer.isReadOnly())
        self.assertIn('não aprova nem executa', rod.status.text())
        self.assertFalse(any('None' in t for t in self.textos_rodadas(rod)))
        self.assertEqual([b.text() for b in rod.findChildren(QPushButton)], ['Atualizar rodadas'])
        self.janela.modo.setCurrentIndex(1 - self.janela.modo.currentIndex())
        self.assertIn(self.janela.fichas['light' if self.janela.modo.currentIndex() else 'dark']['atencao'],
                      self.janela.styleSheet())

    def test_rodadas_parecer_ausente_e_sessao_sem_registro(self):
        self.indicadores_falso(dict(versao=1, tarefas=[], revisores=[], local_vs_agy=[]))
        rod = self.abrir_rodadas()
        self.assertEqual(rod.alvo, 'projeto--um')
        self.assertEqual(rod.parecer.toPlainText(), 'sem dado')
        self.assertIn('Nenhum parecer registrado', rod.status_parecer.text())
        self.assertIn('ainda não têm registro', rod.status_rodadas.text())
        self.assertEqual({r.text() for r in rod.valores.values()}, {'sem dado'})
        self.assertFalse(rod.status.property('falha'))
        self.assertFalse(any('None' in t for t in self.textos_rodadas(rod)))
        self.assertIn('Pareceres antigos: sem dado', ' '.join(r.text() for r in rod.findChildren(QLabel)))

    def test_rodadas_lista_com_duas_rodadas_e_teclado(self):
        self.indicadores_falso(dict(versao=1, tarefas=[], revisores=[], local_vs_agy=[]))
        self.rodadas_falso('projeto--um', [
            dict(rodada=1, origem='sessao', resultado='revisar', etapa='revisor', revisor='codex\x1b[31m',
                 modelo='gpt-5', data='2026-10-17T10:00:00+00:00', segundos=65, apontamentos=3,
                 parecer_origem=None),
            dict(rodada=None, origem='protegida', resultado='aprovado\u202e', etapa='revisor', revisor=None,
                 modelo=None, data=None, segundos=None, apontamentos=None, parecer_origem=None)])
        rod = self.abrir_rodadas()
        linhas = self.linhas_da_lista(rod)
        self.assertEqual(len(linhas), 2)
        self.assertEqual(linhas[0][:5], ['1', 'registro do agente', 'revisar', 'codex[31m', 'gpt-5'])
        self.assertRegex(linhas[0][5], r'^17/10/2026 \d\d:00$')
        self.assertEqual(linhas[0][6:], ['1 min 5 s', '3'])
        self.assertEqual(linhas[1], ['sem dado', 'registro protegido', 'aprovado'] + ['sem dado'] * 5)
        self.assertEqual(rod.tabela.headerItem().text(0), 'Rodada')
        self.assertIn('2 rodadas', rod.status_lista.text())
        self.assertFalse(rod.status_lista.property('falha'))
        self.assertFalse(rod.status.property('falha'))
        self.assertFalse(any('None' in t for t in self.textos_rodadas(rod)))
        rod.atualizar_botao.setFocus()
        QTest.keyClick(rod.atualizar_botao, Qt.Key.Key_Tab)
        self.assertIs(APP.focusWidget(), rod.tabela)
        self.assertEqual(rod.tabela.focusPolicy(), Qt.FocusPolicy.StrongFocus)
        for indice in (0, 1):
            self.janela.modo.setCurrentIndex(indice)
            ficha = self.janela.fichas['light' if indice else 'dark']
            folha = self.janela.styleSheet()
            self.assertIn('QTreeWidget:focus', folha)
            self.assertIn(f"border: 2px solid {ficha['primaria']}", folha)
        QTest.keyClick(rod.tabela, Qt.Key.Key_Tab)
        self.assertIs(APP.focusWidget(), rod.parecer)

    def test_rodadas_de_provedor_unico_nao_sao_independentes(self):
        propria = 'aprovada só pelo próprio provedor'
        nota = ' (não é independente)'
        casos = ((dict(resultado='aprovado_provedor_unico', provedor_unico=True, resultado_texto=propria), propria + nota),
                 (dict(resultado='aprovado_provedor_unico'), propria),
                 (dict(resultado='revisar', provedor_unico=True), 'revisar' + nota),
                 (dict(resultado='aprovado', provedor_unico=True), 'aprovado' + nota),
                 (dict(resultado='aprovado', provedor_unico=None), 'aprovado' + nota),
                 (dict(resultado='resultado_novo', provedor_unico={}), 'resultado_novo' + nota),
                 (dict(provedor_unico=True), 'sem dado' + nota),
                 (dict(resultado='APROVADO_PROVEDOR_UNICO'), 'APROVADO_PROVEDOR_UNICO'),
                 (dict(resultado='aprovado_provedor_unico_x'), 'aprovado_provedor_unico_x'),
                 (dict(resultado='resultado_novo'), 'resultado_novo'),
                 (dict(resultado='aprovado'), 'aprovado'), (dict(resultado='revisar'), 'revisar'),
                 (dict(resultado=['aprovado_provedor_unico']), 'sem dado'))
        self.indicadores_falso(dict(versao=1, revisores=[], local_vs_agy=[], tarefas=[self.tarefa_indicador(
            'projeto--um', ultimo_resultado='aprovado_provedor_unico', provedor_unico=True)]))
        self.rodadas_falso('projeto--um', [dict(rodada=1, origem='protegida', **campos) for campos, _ in casos])
        rod = self.abrir_rodadas()
        self.assertEqual([linha[2] for linha in self.linhas_da_lista(rod)], [texto for _, texto in casos])
        self.assertEqual(rod.valores['ultimo_resultado'].text(), propria + nota)

    def test_rodadas_lista_vazia_e_core_sem_consulta(self):
        self.indicadores_falso(dict(versao=1, tarefas=[], revisores=[], local_vs_agy=[]))
        self.rodadas_falso('projeto--um', [])
        rod = self.abrir_rodadas()
        self.assertEqual(self.linhas_da_lista(rod), [])
        self.assertIn('Nenhuma rodada registrada', rod.status_lista.text())
        self.assertFalse(rod.status.property('falha'))
        (self.raiz / 'rodadas-projeto--um').unlink()
        rod.atualizar()
        aguardar(lambda: not any(c.ocupada() for c in rod.consultas))
        self.assertEqual(rod.status_lista.text(), 'Lista de rodadas ainda não disponível no Core instalado.')
        self.assertFalse(rod.status_lista.property('falha'))
        self.assertIn('Nenhum parecer registrado', rod.status_parecer.text())
        (self.raiz / 'rodadas-uso').write_text('')
        self.rodadas_falso('projeto--um', [dict(rodada=1)])
        rod.atualizar()
        aguardar(lambda: not any(c.ocupada() for c in rod.consultas))
        self.assertEqual(rod.status_lista.text(), 'Lista de rodadas ainda não disponível no Core instalado.')
        self.assertEqual(self.linhas_da_lista(rod), [])
        self.assertFalse(rod.status.property('falha'))
        self.assertFalse(any('None' in t for t in self.textos_rodadas(rod)))

    def test_rodadas_lista_versao_saida_invalida_e_prazo(self):
        self.indicadores_falso(dict(versao=1, tarefas=[], revisores=[], local_vs_agy=[]))
        rod = self.abrir_rodadas()
        for bruto, aviso in (('{', 'não é JSON válido'),
                             (json.dumps(dict(versao=2, sessao='projeto--um', rodadas=[])), 'Versão 2'),
                             (json.dumps(dict(versao='1', sessao='projeto--um', rodadas=[])), 'versão do contrato'),
                             (json.dumps(dict(versao=1, sessao='outra', rodadas=[])), 'outra sessão'),
                             (json.dumps(dict(versao=1, sessao='projeto--um', rodadas=['x'])), 'lista de rodadas'),
                             ('{"versao": 1, "sessao": "projeto--um", "rodadas": [{"segundos": NaN}]}',
                              'não é JSON válido')):
            self.rodadas_falso('projeto--um', bruto=bruto)
            rod.atualizar()
            aguardar(lambda: not any(c.ocupada() for c in rod.consultas))
            self.assertIn('Saída inválida', rod.status_lista.text())
            self.assertIn(aviso, rod.status_lista.text())
            self.assertTrue(rod.status_lista.property('falha'))
            self.assertTrue(rod.status.property('falha'))
            self.assertEqual(self.linhas_da_lista(rod), [])
        self.rodadas_falso('projeto--um', [])
        (self.raiz / 'rodadas-espera').write_text('')
        rod.consulta_lista.prazo_ms = 300
        rod.atualizar()
        self.assertIn('Carregando a lista de rodadas', rod.status_lista.text())
        self.assertFalse(rod.atualizar_botao.isEnabled())
        aguardar(lambda: not rod.consulta_lista.ocupada())
        self.assertIn('Tempo esgotado ao consultar jangada-agentes', rod.status_lista.text())
        self.assertTrue(rod.status_lista.property('falha'))
        self.assertTrue(rod.atualizar_botao.isEnabled())

    def test_rodadas_comando_ausente(self):
        rod = self.abrir_rodadas()
        self.assertIn('Comando jangada-indicadores não encontrado', rod.status_rodadas.text())
        self.assertTrue(rod.status_rodadas.property('falha'))
        self.assertTrue(rod.status.property('falha'))
        self.assertEqual(rod.valores['rodadas'].text(), 'sem dado')
        self.assertIn('Nenhum parecer registrado', rod.status_parecer.text())
        self.comando.unlink()
        rod.atualizar()
        aguardar(lambda: not rod.consulta_parecer.ocupada())
        self.assertIn('Comando jangada-agentes não encontrado', rod.status_parecer.text())
        self.assertTrue(rod.atualizar_botao.isEnabled())

    def test_rodadas_saida_invalida_e_prazo(self):
        self.indicadores_falso('não é JSON')
        self.contexto_falso('projeto--um', bruto=json.dumps(dict(versao=1, sessao='outra', parecer=None)))
        rod = self.abrir_rodadas()
        self.assertIn('não é JSON válido', rod.status_rodadas.text())
        self.assertIn('outra sessão', rod.status_parecer.text())
        self.assertTrue(rod.status.property('falha'))
        for bruto, aviso in (('{', 'não é JSON válido'),
                             (json.dumps(dict(versao=2, sessao='projeto--um')), 'Versão 2'),
                             (json.dumps(dict(versao=1, sessao='projeto--um', parecer=dict(rodada='1', origem='a', texto='b'))),
                              'formato inesperado'),
                             (json.dumps(dict(versao=1, sessao='projeto--um', parecer='texto')), 'formato inesperado')):
            self.contexto_falso('projeto--um', bruto=bruto)
            rod.atualizar()
            aguardar(lambda: not rod.consulta_parecer.ocupada())
            self.assertIn(aviso, rod.status_parecer.text())
            self.assertEqual(rod.parecer.toPlainText(), 'sem dado')
        self.indicadores_falso(dict(versao=1, tarefas=[], revisores=[], local_vs_agy=[]), espera=5)
        rod.consulta_indicadores.prazo_ms = 300
        rod.atualizar()
        self.assertIn('Carregando as rodadas', rod.status_rodadas.text())
        self.assertFalse(rod.atualizar_botao.isEnabled())
        aguardar(lambda: not rod.consulta_indicadores.ocupada())
        self.assertIn('Tempo esgotado', rod.status_rodadas.text())
        self.assertTrue(rod.atualizar_botao.isEnabled())

    def test_rodadas_resultado_de_outra_sessao_e_descartado(self):
        self.indicadores_falso(dict(versao=1, revisores=[], local_vs_agy=[],
                                    tarefas=[self.tarefa_indicador('projeto--um', rodadas=7)]), espera=0.5)
        self.contexto_falso('projeto--dois', dict(rodada=1, origem='a.md', texto='parecer dois'))
        rod = self.janela.rodadas
        self.janela.mostrar_rodadas()
        self.assertTrue(rod.consulta_indicadores.ocupada())
        self.janela.lista.setCurrentItem(self.janela.itens['projeto--dois'])
        self.assertEqual(rod.alvo, 'projeto--dois')
        aguardar(lambda: not rod.consulta_indicadores.ocupada() and not rod.consulta_parecer.ocupada()
                 and rod.consultado == 'projeto--dois' and 'Lido' in rod.status.text())
        self.assertEqual(rod.valores['rodadas'].text(), 'sem dado')
        self.assertEqual(rod.parecer.toPlainText(), 'parecer dois')

    def test_rodadas_nome_invalido_nao_consulta(self):
        self.janela.rodadas.definir('../fora')
        rod = self.abrir_rodadas()
        self.assertIsNone(rod.alvo)
        self.assertTrue(all(not c.ocupada() for c in rod.consultas))
        self.assertFalse(rod.atualizar_botao.isEnabled())
        self.assertIn('Selecione uma sessão', rod.status.text())
        self.assertEqual(self.janela.selecionada(), 'projeto--um')

    def test_rodadas_simuladas_nao_consultam(self):
        simulada = Janela()
        try:
            simulada.mostrar_rodadas()
            self.assertIn('Simulação', simulada.rodadas.status.text())
            self.assertFalse(simulada.rodadas.consulta_parecer.ocupada())
            self.assertFalse(simulada.rodadas.atualizar_botao.isEnabled())
        finally:
            simulada.close()

    def coordenador_falso(self):
        comando = self.bin / 'jangada-coordenador'
        comando.write_text("#!/usr/bin/env python3\nimport json, pathlib, sys\n"
                           "pasta = pathlib.Path(__file__).resolve().parent.parent\n"
                           "with open(pasta / 'coordenador.log', 'a') as log:\n"
                           "    log.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                           "if (pasta / 'sem-sessao').exists():\n"
                           "    print('cota de gemini-4-hydrogen-high (grupo gemini) desconhecida ou esgotada', file=sys.stderr)\n"
                           "    sys.exit(1)\n"
                           "if (pasta / 'acao-espera').exists():\n"
                           "    import time\n    time.sleep(5)\n"
                           "if (pasta / 'acao-erro').exists():\n"
                           "    print('Sessão viva: salve o diário e saia voluntariamente.', file=sys.stderr)\n"
                           "    sys.exit(1)\n"
                           "if sys.argv[1] == '--finalizar':\n"
                           "    arquivo = pasta / 'coordenadores.json'\n"
                           "    dados = json.loads(arquivo.read_text())\n"
                           "    for c in dados['coordenadores']:\n"
                           "        if c['sessao'] == sys.argv[2]:\n"
                           "            if c['viva']:\n"
                           "                print('Sessão viva: saia voluntariamente.', file=sys.stderr)\n"
                           "                sys.exit(1)\n"
                           "            c.update(ciclo='encerrada', retomavel=False)\n"
                           "    arquivo.write_text(json.dumps(dados))\n"
                           "    print('Pendências preservadas; checkpoint arquivado.')\n"
                           "else:\n"
                           "    arquivo = pasta / 'coordenadores.json'\n"
                           "    dados = json.loads(arquivo.read_text())\n"
                           "    projeto = sys.argv[sys.argv.index('--projeto') + 1]\n"
                           "    provedor = sys.argv[sys.argv.index('--provedor') + 1]\n"
                           "    c = next((c for c in dados['coordenadores'] if c['projeto'] == projeto), None)\n"
                           "    if c is None:\n"
                           "        c = dict(sessao=pathlib.Path(projeto).name + '--coordenador', projeto=projeto, tarefas=[])\n"
                           "        dados['coordenadores'].append(c)\n"
                           "    if c.get('ciclo') != 'aberta':\n"
                           "        import uuid\n"
                           "        c['atuacao_id'] = str(uuid.uuid4())\n"
                           "    c.update(ciclo='aberta', viva=True, retomavel=False, estado='iniciado', provedor=provedor)\n"
                           "    arquivo.write_text(json.dumps(dados))\n")
        comando.chmod(448)

    def coordenadores_falsos(self, estado_a='aguardando', **campos):
        a = dict(sessao='horta--coordenador', projeto='/tmp/horta', provedor='claude', estado=estado_a,
                 ultima_linha='Pedido de permissão aberto', atualizado='2026-10-17T10:00:00-03:00',
                 viva=True, tarefas=[dict(sessao='projeto--um', viva=True)])
        a.update(campos)
        b = dict(sessao='caderno--coordenador', projeto='/tmp/caderno', provedor='codex', estado='trabalhando',
                 ultima_linha='Rodando a revisão', atualizado=None, viva=True,
                 tarefas=[dict(sessao='projeto--dois', viva=True), dict(sessao='caderno--antiga', viva=False)])
        (self.raiz / 'coordenadores.json').write_text(json.dumps(dict(versao=1, coordenadores=[b, a])))

    def carregar_coordenadores(self):
        coluna = self.janela.coordenadores
        self.janela.atualizar()
        self.esperar_consulta()
        aguardar(lambda: not coluna.consulta.ocupada())
        return coluna

    def test_ciclo_aberto_sem_processo_preserva_tarefas(self):
        self.coordenador_falso()
        self.coordenadores_falsos('encerrado', viva=False, ciclo='aberta',
                                  atuacao_id='opaco-1', retomavel=True)
        coluna = self.escolher_coordenador(self.carregar_coordenadores(), 'horta--coordenador')
        item = coluna.itens[('coord', 'horta--coordenador')]
        self.assertIn('aguardando retomada', item.text(1))
        self.assertEqual(item.childCount(), 1)
        self.assertTrue(coluna.retomar.isEnabled())
        self.assertTrue(coluna.finalizar.isEnabled())

    def test_ux01_tarefa_sem_processo_preserva_vinculo_e_ultimo_estado(self):
        coluna = self.atuacao_aberta(tarefas=[dict(sessao='projeto--um', viva=False),
                                             dict(sessao='sem-registro', viva=False)])
        for estado, rotulo in (('aguardando', 'Precisa da sua resposta'),
                               ('interrompido', 'Interrompida'),
                               ('concluido', 'Pronto para conferir')):
            with self.subTest(estado=estado):
                self.lista.write_text(f'{estado}\tprojeto--um\t/tmp/projeto\thoje\tagente/um\tTarefa um\n')
                self.janela.atualizar()
                self.esperar_consulta()
                aguardar(lambda: not coluna.consulta.ocupada())
                item = coluna.itens[('tarefa', 'projeto--um', 'horta--coordenador')]
                self.assertIn('Sem sessão ativa', item.text(1))
                self.assertIn('Último estado: ' + rotulo, item.text(1))
                self.assertNotIn('encerrada', item.text(1))
                self.assertEqual(item.parent(), coluna.itens[('coord', 'horta--coordenador')])
        self.assertEqual(coluna.itens[('tarefa', 'sem-registro', 'horta--coordenador')].text(1),
                         '○ Sem sessão ativa')
        self.coordenadores_falsos(viva=True, ciclo='aberta', atuacao_id='opaco-1', retomavel=False)
        self.carregar_coordenadores()
        self.assertEqual(coluna.itens[('tarefa', 'projeto--um', 'horta--coordenador')].text(1),
                         '⌕ Pronto para conferir')

    def test_ux01_aviso_legado_so_no_registro_afetado(self):
        coluna = self.atuacao_aberta()
        self.assertNotIn('não informa o ciclo', coluna.status.text())
        self.assertNotIn('não informa o ciclo', coluna.aviso.text())
        self.escolher_coordenador(coluna, 'caderno--coordenador')
        self.assertIn('Este registro não informa o ciclo', coluna.aviso.text())
        self.assertNotIn('exigem atualização', coluna.aviso.text())
        self.assertFalse(coluna.retomar.isEnabled() or coluna.finalizar.isEnabled())
        self.assertTrue(coluna.ir.isEnabled())
        self.escolher_coordenador(coluna, 'horta--coordenador')
        self.assertNotIn('não informa o ciclo', coluna.aviso.text())
        self.assertTrue(coluna.retomar.isEnabled() and coluna.finalizar.isEnabled())

    def test_ux01_aviso_de_saida_expira_so_com_consulta_valida(self):
        coluna = self.atuacao_aberta(viva=True, retomavel=False)
        with patch.object(QMessageBox, 'exec') as confirmar:
            coluna.finalizar.click()
        confirmar.assert_not_called()
        self.assertIn('saia voluntariamente', coluna.resultado.text())
        (self.raiz / 'coordenadores.json').write_text('{}')
        self.carregar_coordenadores()
        self.assertIn('saia voluntariamente', coluna.resultado.text())
        self.coordenadores_falsos(viva=True, ciclo='aberta', atuacao_id='opaco-1', retomavel=False)
        self.carregar_coordenadores()
        self.assertIn('saia voluntariamente', coluna.resultado.text())
        self.coordenadores_falsos(viva=False, ciclo='aberta', atuacao_id='opaco-1', retomavel=True)
        self.carregar_coordenadores()
        self.assertEqual(coluna.resultado.text(), '')
        self.assertFalse(coluna.resultado.property('falha'))
        self.assertTrue(coluna.retomar.isEnabled() and coluna.finalizar.isEnabled())
        coluna.terminar_acao('Resultado útil preservado', True)
        self.carregar_coordenadores()
        self.assertEqual(coluna.resultado.text(), 'Resultado útil preservado')
        self.assertTrue(coluna.resultado.property('falha'))

    def test_ux01_aviso_de_saida_nao_afeta_outro_registro_ou_atuacao(self):
        coluna = self.atuacao_aberta(viva=True, retomavel=False)
        coluna.finalizar.click()
        self.assertIn('saia voluntariamente', coluna.resultado.text())
        self.escolher_coordenador(coluna, 'caderno--coordenador')
        self.assertEqual(coluna.resultado.text(), '')
        self.escolher_coordenador(coluna, 'horta--coordenador')
        coluna.finalizar.click()
        self.coordenadores_falsos(viva=True, ciclo='aberta', atuacao_id='outra', retomavel=False)
        self.carregar_coordenadores()
        self.assertEqual(coluna.resultado.text(), '')

    def test_ux01_integracao_informa_sessao_aberta_na_dica_e_no_dialogo(self):
        self.assertIn('sessão permanece aberta', self.janela.integrar.toolTip())
        self.assertNotIn('encerra a sessão', self.janela.integrar.toolTip())
        dados = dict(base_sha='a' * 40, candidate_sha='b' * 40, arquivos='+1 -0 arquivo.py',
                     marca={}, parecer='', validacao_local='')
        def conferir_dialogo(dialogo):
            self.assertIn('sessão fica aberta', dialogo.text())
            self.assertEqual(dialogo.textFormat(), Qt.TextFormat.PlainText)
            self.assertEqual(dialogo.defaultButton(), dialogo.button(QMessageBox.StandardButton.No))
            return QMessageBox.StandardButton.No
        with patch.object(QMessageBox, 'exec', new=conferir_dialogo):
            self.assertFalse(self.janela.confirmar_entrega(dados))

    def test_disponibilidade_false_nao_invalida_lista_nem_amplia_retomada(self):
        coluna = self.atuacao_aberta()
        self.coordenadores_falsos(viva=False, ciclo='aberta', atuacao_id='opaco-1', retomavel=False)
        self.carregar_coordenadores()
        self.assertFalse(coluna.status.property('falha'))
        self.assertEqual(len(self.coordenadores_na_lista(coluna)), 2)
        self.assertIn('aguardando retomada', coluna.situacao.text())
        self.assertFalse(coluna.retomar.isEnabled())
        self.escolher_coordenador(coluna, 'caderno--coordenador')
        self.assertTrue(coluna.ir.isEnabled())
        coluna.ir.click()
        aguardar(lambda: (self.raiz / 'acao.json').exists())
        for ciclo, viva in (('encerrada', False), ('aberta', True)):
            self.coordenadores_falsos(ciclo=ciclo, viva=viva, atuacao_id='opaco-1', retomavel=True)
            self.escolher_coordenador(self.carregar_coordenadores(), 'horta--coordenador')
            self.assertFalse(coluna.status.property('falha'))
            self.assertFalse(coluna.retomar.isEnabled())
        self.assertEqual(self.acoes_coordenador(), [])

    def test_janelas_persistem_apos_prazo_repeticao_e_fechamento_da_central(self):
        comando = self.bin / 'jangada-coordenador'
        comando.write_text("""#!/usr/bin/env python3
import os, pathlib, signal, time
pasta = pathlib.Path(__file__).resolve().parent.parent
signal.signal(signal.SIGPIPE, signal.SIG_DFL)
pid = os.getpid()
with (pasta / 'clientes.pid').open('a') as arquivo:
    arquivo.write(str(pid) + '\\n')
pulso = pasta / ('cliente-' + str(pid))
temporario = pasta / ('pulso-' + str(pid))
n = 0
while not (pasta / 'parar-clientes').exists():
    os.write(1, b'atividade\\n')
    os.write(2, b'diagnostico\\n')
    temporario.write_text(str(n))
    temporario.replace(pulso)
    n += 1
    time.sleep(0.02)
""")
        comando.chmod(0o700)
        clientes = set()
        def parar_clientes():
            for pid in clientes:
                try:
                    os.kill(int(pid), signal.SIGTERM)
                except ProcessLookupError:
                    pass
        self.addCleanup(parar_clientes)
        for provedor in ('claude', 'codex'):
            for origem in ('retomar', 'dialogo', 'nova', 'legado'):
                with self.subTest(provedor=provedor, origem=origem):
                    campos = {} if origem == 'legado' else dict(ciclo='aberta', atuacao_id='opaco', retomavel=True)
                    self.coordenadores_falsos(viva=False, provedor=provedor, **campos)
                    aberta = Janela(True, self.raiz, self.estado)
                    aberta.timer.stop()
                    coluna = aberta.coordenadores
                    try:
                        aguardar(lambda: bool(coluna.lista) and not coluna.consulta.ocupada())
                        coluna.prazo_acao_ms = 60
                        self.escolher_coordenador(coluna, 'horta--coordenador')
                        def abrir():
                            if origem == 'retomar':
                                coluna.retomar.click()
                            else:
                                caminho = '/tmp/nova' if origem == 'nova' else '/tmp/horta'
                                aberta.operacional.dados = {'projetos': [{'nome': 'projeto', 'caminho': caminho}]}
                                coluna.novo_coordenador()
                                coluna.dialogo.provedor.setCurrentText(provedor)
                                coluna.dialogo.abrir.click()
                        pulsos = []
                        for _ in range(2):
                            antes = set(self.raiz.glob('cliente-*'))
                            abrir()
                            aguardar(lambda: bool(set(self.raiz.glob('cliente-*')) - antes))
                            self.esperar_acao_coordenador(coluna)
                            pulsos.extend(set(self.raiz.glob('cliente-*')) - antes)
                            QTest.qWait(100)
                            self.assertNotIn('Tempo esgotado', coluna.resultado.text())
                            self.assertFalse(coluna.prazo_acao.isActive())
                            self.assertEqual(coluna.acao.state(), QProcess.ProcessState.NotRunning)
                        aberta.close()
                        for pulso in pulsos:
                            anterior = int(pulso.read_text())
                            aguardar(lambda: int(pulso.read_text() or '-1') > anterior)
                    finally:
                        registro = self.raiz / 'clientes.pid'
                        if registro.exists():
                            clientes.update(registro.read_text().splitlines())
                        aberta.close()
                        parar_clientes()
                        QTest.qWait(30)

    def test_retomada_reconfere_disponibilidade_do_core(self):
        coluna = self.atuacao_aberta()
        coluna.caixa.setPlainText('Continuar depois')
        self.coordenadores_falsos(viva=False, ciclo='aberta', atuacao_id='opaco-1', retomavel=False)
        coluna.retomar.click()
        self.esperar_acao_coordenador(coluna)
        self.assertIn('retomada está indisponível', coluna.resultado.text())
        self.assertEqual(self.acoes_coordenador(), [])
        self.assertFalse(coluna.retomar.isEnabled())
        self.assertEqual(coluna.caixa.toPlainText(), 'Continuar depois')
        self.janela.operacional.dados = {'projetos': [{'nome': 'horta', 'caminho': '/tmp/horta'}]}
        coluna.novo_coordenador()
        self.assertFalse(coluna.dialogo.abrir.isEnabled())
        self.assertIn('retomada está indisponível', coluna.dialogo.aviso.text())
        coluna.dialogo.confirmar()
        self.esperar_acao_coordenador(coluna)
        self.assertEqual(self.acoes_coordenador(), [])

    def esperar_acao_coordenador(self, coluna):
        aguardar(lambda: not coluna.ocupada() and not coluna.consulta.ocupada())

    def esperar_janela_coordenador(self, coluna, sessao):
        self.esperar_acao_coordenador(coluna)
        def consultado():
            c = coluna.coordenador(sessao)
            if c and c['viva']:
                return True
            coluna.atualizar()
            return False
        aguardar(consultado)

    def acoes_coordenador(self):
        arquivo = self.raiz / 'coordenador.log'
        return [json.loads(linha) for linha in arquivo.read_text().splitlines()] if arquivo.exists() else []

    def atuacao_aberta(self, **campos):
        self.coordenador_falso()
        self.coordenadores_falsos('encerrado', **dict(
            dict(viva=False, ciclo='aberta', atuacao_id='opaco-1', retomavel=True), **campos))
        return self.escolher_coordenador(self.carregar_coordenadores(), 'horta--coordenador')

    def test_ciclo_independe_do_hook_e_da_tarefa_concluida(self):
        coluna = self.atuacao_aberta()
        self.lista.write_text('concluido\tprojeto--um\t/tmp/projeto\thoje\tagente/um\tTarefa um\n')
        for hook in ('concluido', 'encerrado'):
            for viva, retomavel, rotulo in ((False, True, 'aguardando retomada'),
                                            (True, False, 'resposta pronta' if hook == 'concluido' else 'estado sem dado')):
                with self.subTest(hook=hook, viva=viva):
                    self.coordenadores_falsos(hook, viva=viva, ciclo='aberta', atuacao_id=None, retomavel=retomavel)
                    self.carregar_coordenadores()
                    item = coluna.itens[('coord', 'horta--coordenador')]
                    self.assertIn(rotulo, item.text(1))
                    self.assertEqual(item.childCount(), 1)
                    self.assertIn('conferir', item.child(0).text(1))
        self.coordenadores_falsos('concluido', viva=False, ciclo='encerrada', atuacao_id='anterior', retomavel=False)
        self.carregar_coordenadores()
        self.assertIn('atuação encerrada', coluna.situacao.text())
        self.assertFalse(coluna.retomar.isEnabled() or coluna.finalizar.isEnabled())
        self.assertEqual(self.acoes_coordenador(), [])

    def test_criar_ou_retomar_pelas_duas_origens_e_provedores(self):
        for provedor in ('claude', 'codex'):
            coluna = self.atuacao_aberta(provedor=provedor)
            coluna.retomar.click()
            coluna.retomar_atuacao()
            self.esperar_janela_coordenador(coluna, 'horta--coordenador')
            self.assertEqual(self.acoes_coordenador()[-1],
                             ['--projeto', '/tmp/horta', '--provedor', provedor, '--janela'])
            self.assertEqual(coluna.coordenador('horta--coordenador')['atuacao_id'], 'opaco-1')
            self.assertTrue(coluna.coordenador('horta--coordenador')['viva'])
            self.assertFalse(coluna.retomar.isEnabled())
            self.coordenadores_falsos(viva=False, ciclo='aberta', atuacao_id='opaco-1',
                                      retomavel=True, provedor=provedor)
            self.carregar_coordenadores()
            self.janela.operacional.dados = {'projetos': [{'nome': 'horta', 'caminho': '/tmp/horta'}]}
            coluna.novo_coordenador()
            dialogo = coluna.dialogo
            self.assertIn('atuação aberta', dialogo.aviso.text())
            self.assertEqual(dialogo.provedor.currentText(), provedor)
            outro = 'codex' if provedor == 'claude' else 'claude'
            dialogo.provedor.setCurrentText(outro)
            dialogo.abrir.click()
            self.esperar_janela_coordenador(coluna, 'horta--coordenador')
            self.assertEqual(self.acoes_coordenador()[-1],
                             ['--projeto', '/tmp/horta', '--provedor', outro, '--janela'])
            self.assertEqual(coluna.coordenador('horta--coordenador')['atuacao_id'], 'opaco-1')
            self.assertEqual(coluna.coordenador('horta--coordenador')['provedor'], outro)
            self.coordenadores_falsos('concluido', viva=False, ciclo='encerrada',
                                      atuacao_id='fechada', retomavel=False)
            self.carregar_coordenadores()
            coluna.novo_coordenador()
            self.assertEqual(dialogo.abrir.text(), 'Abrir coordenador')
            dialogo.provedor.setCurrentText(provedor)
            dialogo.abrir.click()
            self.esperar_janela_coordenador(coluna, 'horta--coordenador')
            self.assertEqual(self.acoes_coordenador()[-1],
                             ['--projeto', '/tmp/horta', '--provedor', provedor, '--janela'])
            self.assertNotEqual(coluna.coordenador('horta--coordenador')['atuacao_id'], 'fechada')
            self.assertEqual(coluna.coordenador('horta--coordenador')['ciclo'], 'aberta')
            coluna.novo_coordenador()
            nova = self.raiz / ('nova-' + provedor)
            nova.mkdir()
            self.janela.operacional.dados = {'projetos': [{'nome': 'nova', 'caminho': str(nova)}]}
            dialogo.carregar()
            dialogo.provedor.setCurrentText(provedor)
            dialogo.abrir.click()
            self.esperar_janela_coordenador(coluna, nova.name + '--coordenador')
            self.assertEqual(self.acoes_coordenador()[-1],
                             ['--projeto', str(nova), '--provedor', provedor, '--janela'])
            self.assertTrue(coluna.coordenador(nova.name + '--coordenador')['viva'])
        self.assertEqual(len(self.acoes_coordenador()), 8)

    def test_retomada_reconfere_sessao_viva_sem_trocar_provedor(self):
        coluna = self.atuacao_aberta()
        self.coordenadores_falsos(viva=True, ciclo='aberta', atuacao_id='opaco-1', retomavel=False)
        coluna.retomar.click()
        self.esperar_acao_coordenador(coluna)
        aguardar(lambda: (self.raiz / 'acao.json').exists())
        self.assertEqual(json.loads((self.raiz / 'acao.json').read_text()), ['--focar', 'horta--coordenador'])
        self.assertEqual(self.acoes_coordenador(), [])
        self.janela.operacional.dados = {'projetos': [{'nome': 'horta', 'caminho': '/tmp/horta'}]}
        aguardar(lambda: coluna.foco.state() == QProcess.ProcessState.NotRunning)
        coluna.novo_coordenador()
        self.assertFalse(coluna.dialogo.provedor.isEnabled())
        coluna.dialogo.provedor.setCurrentText('codex')
        coluna.dialogo.abrir.click()
        self.esperar_acao_coordenador(coluna)
        self.assertEqual(self.acoes_coordenador(), [])

    def test_finalizar_cancela_confirma_preserva_rascunho_e_tarefas(self):
        coluna = self.atuacao_aberta(tarefas=[dict(sessao='projeto--um', viva=False)])
        coluna.caixa.setPlainText('Diário a copiar')
        confirmacoes = []
        def responder(botao):
            modal = APP.activeModalWidget()
            confirmacoes.append((modal.text(), modal.textFormat(), modal.defaultButton().text()))
            modal.button(botao).click()
        QTimer.singleShot(20, lambda: responder(QMessageBox.StandardButton.Cancel))
        coluna.finalizar.click()
        self.assertEqual(self.acoes_coordenador(), [])
        self.assertFalse(coluna.ocupada())
        QTimer.singleShot(20, lambda: responder(QMessageBox.StandardButton.Yes))
        coluna.finalizar.click()
        coluna.finalizar_atuacao()
        self.esperar_acao_coordenador(coluna)
        self.assertEqual(len(confirmacoes), 2)
        for texto, formato, padrao in confirmacoes:
            self.assertIn('salvou o estado e o diário', texto)
            self.assertIn('tarefas pendentes serão preservadas', texto)
            self.assertEqual(formato, Qt.TextFormat.PlainText)
            self.assertEqual(padrao, 'Cancelar')
        self.assertEqual(self.acoes_coordenador(), [['--finalizar', 'horta--coordenador']])
        self.assertIn('Atuação finalizada', coluna.resultado.text())
        self.assertIn('Pendências preservadas; checkpoint arquivado', coluna.resultado.text())
        self.assertIn('atuação encerrada', coluna.situacao.text())
        self.assertEqual(coluna.chave(), ('coord', 'horta--coordenador'))
        self.assertEqual(coluna.caixa.toPlainText(), 'Diário a copiar')
        self.assertEqual(coluna.itens[('coord', 'horta--coordenador')].childCount(), 1)
        tarefa = coluna.itens[('tarefa', 'projeto--um', 'horta--coordenador')]
        self.assertIn('Sem sessão ativa', tarefa.text(1))
        self.assertIn('Último estado: Precisa da sua resposta', tarefa.text(1))

    def test_finalizar_reconfere_apos_confirmacao_e_oferece_janela(self):
        coluna = self.atuacao_aberta()
        def reaparecer():
            self.coordenadores_falsos(viva=True, ciclo='aberta', atuacao_id='opaco-1', retomavel=False)
            return QMessageBox.StandardButton.Yes
        with patch.object(QMessageBox, 'exec', side_effect=reaparecer):
            coluna.finalizar.click()
        self.esperar_acao_coordenador(coluna)
        self.assertEqual(self.acoes_coordenador(), [])
        self.assertIn('saia voluntariamente', coluna.resultado.text())
        self.assertTrue(coluna.ir.isEnabled())
        self.assertFalse((self.raiz / 'acao.json').exists())
        with patch.object(QMessageBox, 'exec') as confirmar:
            coluna.finalizar.click()
        confirmar.assert_not_called()
        coluna.ir.click()
        aguardar(lambda: (self.raiz / 'acao.json').exists())
        self.assertEqual(json.loads((self.raiz / 'acao.json').read_text()), ['--focar', 'horta--coordenador'])

    def test_acao_recusa_atuacao_substituida_ou_provedor_alterado(self):
        coluna = self.atuacao_aberta()
        self.coordenadores_falsos(viva=False, ciclo='aberta', atuacao_id='outra', retomavel=True)
        with patch.object(QMessageBox, 'exec', return_value=QMessageBox.StandardButton.Yes):
            coluna.finalizar.click()
        self.esperar_acao_coordenador(coluna)
        self.assertIn('A atuação mudou', coluna.resultado.text())
        self.assertEqual(self.acoes_coordenador(), [])
        coluna = self.atuacao_aberta()
        self.coordenadores_falsos(viva=False, ciclo='aberta', atuacao_id='opaco-1', retomavel=True, provedor='codex')
        coluna.retomar.click()
        self.esperar_acao_coordenador(coluna)
        self.assertIn('provedor mudou', coluna.resultado.text())
        self.assertEqual(self.acoes_coordenador(), [])

    def test_erros_e_prazo_visiveis_sem_fechar_antecipadamente(self):
        coluna = self.atuacao_aberta()
        coluna.caixa.setPlainText('Rascunho preservado')
        (self.raiz / 'acao-erro').touch()
        with patch.object(QMessageBox, 'exec', return_value=QMessageBox.StandardButton.Yes):
            coluna.finalizar.click()
        self.esperar_acao_coordenador(coluna)
        self.assertIn('Sessão viva: salve o diário', coluna.resultado.text())
        self.assertTrue(coluna.resultado.property('falha'))
        self.carregar_coordenadores()
        self.assertIn('Sessão viva', coluna.resultado.text())
        self.assertIn('aguardando retomada', coluna.situacao.text())
        (self.raiz / 'acao-erro').unlink()
        (self.raiz / 'acao-espera').touch()
        coluna.prazo_acao_ms = 150
        with patch.object(QMessageBox, 'exec', return_value=QMessageBox.StandardButton.Yes):
            coluna.finalizar.click()
        aguardar(lambda: coluna.acao.state() != QProcess.ProcessState.NotRunning)
        self.assertNotIn('finalizada', coluna.resultado.text())
        self.assertFalse(coluna.finalizar.isEnabled() or coluna.retomar.isEnabled() or coluna.novo.isEnabled())
        coluna.retomar_atuacao()
        coluna.finalizar_atuacao()
        self.assertFalse(coluna.abrir_coordenador('/tmp/horta', 'claude'))
        self.esperar_acao_coordenador(coluna)
        self.assertIn('Tempo esgotado', coluna.resultado.text())
        self.assertTrue(coluna.resultado.property('falha'))
        self.assertTrue(coluna.retomar.isEnabled())
        self.assertEqual(len(self.acoes_coordenador()), 2)
        self.assertEqual(coluna.caixa.toPlainText(), 'Rascunho preservado')

    def test_reconferencia_invalida_ou_lenta_nao_executa(self):
        coluna = self.atuacao_aberta()
        (self.raiz / 'coordenadores.json').write_text('{}')
        coluna.retomar.click()
        self.esperar_acao_coordenador(coluna)
        self.assertIn('Não foi possível reconferir', coluna.resultado.text())
        self.assertEqual(self.acoes_coordenador(), [])
        (self.raiz / 'coordenadores-espera').touch()
        coluna.reconferencia.prazo_ms = 100
        coluna.retomar.click()
        self.esperar_acao_coordenador(coluna)
        self.assertIn('Tempo esgotado', coluna.resultado.text())
        self.assertEqual(self.acoes_coordenador(), [])

    def test_falha_ao_iniciar_comando_libera_controles(self):
        coluna = self.atuacao_aberta()
        preparar = self.janela.preparar
        def remover_comando(processo, argumentos, comando):
            preparar(processo, argumentos, comando)
            if comando == 'jangada-coordenador':
                (self.bin / comando).unlink()
        with patch.object(self.janela, 'preparar', side_effect=remover_comando):
            coluna.retomar.click()
            self.esperar_acao_coordenador(coluna)
        self.assertIn('Não foi possível executar jangada-coordenador', coluna.resultado.text())
        self.assertTrue(coluna.resultado.property('falha'))
        self.assertFalse(coluna.prazo_acao.isActive())
        self.assertEqual(self.acoes_coordenador(), [])

    def test_tab_e_temas_nas_acoes_de_ciclo(self):
        coluna = self.atuacao_aberta()
        self.janela.show()
        QTest.qWaitForWindowExposed(self.janela)
        self.janela.activateWindow()
        self.janela.resize(1200, 780)
        self.janela.mostrar_coordenadores()
        APP.processEvents()
        for modo in (0, 1):
            self.janela.modo.setCurrentIndex(modo)
            coluna.arvore.setFocus()
            QTest.keyClick(coluna.arvore, Qt.Key.Key_Tab)
            self.assertIs(APP.focusWidget(), coluna.retomar)
            QTest.keyClick(coluna.retomar, Qt.Key.Key_Tab)
            self.assertIs(APP.focusWidget(), coluna.finalizar)
            self.assertEqual(coluna.retomar.accessibleName(), 'Retomar atuação do coordenador')
        self.assertEqual(self.acoes_coordenador(), [])

    def test_campos_de_ciclo_invalidos_preservam_ultimos_dados(self):
        coluna = self.atuacao_aberta()
        for campo, valor in (('ciclo', None), ('ciclo', 'concluido'), ('ciclo', []),
                             ('atuacao_id', 1), ('atuacao_id', []), ('atuacao_id', ''),
                             ('retomavel', None), ('retomavel', 'sim'), ('retomavel', 1)):
            with self.subTest(campo=campo, valor=valor):
                registro = dict(viva=False, ciclo='aberta', atuacao_id='opaco-1', retomavel=True)
                registro[campo] = valor
                self.coordenadores_falsos(**registro)
                self.carregar_coordenadores()
                self.assertIn('Saída inválida', coluna.status.text())
                self.assertIn(campo, coluna.status.text())
                self.assertIn('aguardando retomada', coluna.situacao.text())
        self.assertEqual(self.acoes_coordenador(), [])

    def falhar_coordenadores(self, como='erro'):
        if como == 'erro':
            (self.raiz / 'coordenadores-erro').write_text('')
        else:
            (self.raiz / 'coordenadores.json').write_text('{}')

    def restaurar_coordenadores(self):
        (self.raiz / 'coordenadores-erro').unlink(missing_ok=True)
        (self.raiz / 'coordenadores-espera').unlink(missing_ok=True)
        self.coordenadores_falsos()

    def test_ux02_primeira_consulta_com_falha_nao_inventa_dado_nem_consulta_valida(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        self.falhar_coordenadores()
        coluna = self.carregar_coordenadores()
        self.assertTrue(coluna.status.property('falha'))
        self.assertIn('Ainda não houve consulta válida', coluna.status.text())
        self.assertNotIn('Últimos dados preservados', coluna.status.text())
        self.assertIsNone(coluna.ultima_valida)
        self.assertEqual(len(self.coordenadores_na_lista(coluna)), 0)
        self.assertTrue(coluna.painel.isHidden())
        self.assertFalse(self.atualizar_a_mao(coluna))
        self.restaurar_coordenadores()
        self.carregar_coordenadores()
        self.assertIsNotNone(coluna.ultima_valida)
        self.assertFalse(coluna.desatualizado)
        self.assertEqual(len(self.coordenadores_na_lista(coluna)), 2)

    def test_ux02_detalhe_vira_ultima_situacao_conhecida_apos_falha_ou_resposta_invalida(self):
        self.coordenador_falso()
        self.coordenadores_falsos('aguardando', viva=True, ciclo='aberta', atuacao_id='opaco-1', retomavel=False)
        coluna = self.escolher_coordenador(self.carregar_coordenadores(), 'horta--coordenador')
        self.assertIn('esperando você', coluna.situacao.text())
        self.assertNotIn('Última situação conhecida', coluna.situacao.text())
        self.assertIn('O coordenador espera resposta no terminal.', coluna.aviso.text())
        self.assertFalse(self.atualizar_a_mao(coluna))
        valida = coluna.ultima_valida
        self.assertIsNotNone(valida)
        self.assertEqual(coluna.consultada.text(), 'Última consulta válida: ' + valida.strftime('%d/%m/%Y %H:%M'))
        for como in ('erro', 'invalida'):
            with self.subTest(como=como):
                self.restaurar_coordenadores()
                self.coordenadores_falsos('aguardando', viva=True, ciclo='aberta', atuacao_id='opaco-1', retomavel=False)
                self.carregar_coordenadores()
                self.falhar_coordenadores(como)
                self.carregar_coordenadores()
                self.assertTrue(coluna.desatualizado)
                self.assertTrue(coluna.situacao.text().startswith('Última situação conhecida'))
                self.assertIn('esperando você', coluna.situacao.text())
                self.assertIn('Não foi possível confirmar a situação agora', coluna.aviso.text())
                self.assertNotIn('espera resposta', coluna.aviso.text())
                self.assertTrue(coluna.consultada.text().startswith('Última consulta válida: '))
                self.assertIn('Atualizado em 17/10/2026', coluna.atualizado.text())
                self.assertTrue(self.atualizar_a_mao(coluna))
                self.assertTrue(coluna.atualizar_dados.isEnabled())
                self.assertEqual(len(self.coordenadores_na_lista(coluna)), 2)
                self.assertTrue(coluna.status.property('falha'))

    def test_ux02_falhas_repetidas_nao_mudam_o_horario_da_ultima_consulta_valida(self):
        coluna = self.atuacao_aberta()
        valida = coluna.ultima_valida
        texto = coluna.consultada.text()
        for como in ('erro', 'invalida', 'erro'):
            self.falhar_coordenadores(como)
            self.carregar_coordenadores()
            self.assertTrue(coluna.desatualizado)
            self.assertEqual(coluna.ultima_valida, valida)
            self.assertEqual(coluna.consultada.text(), texto)
        (self.raiz / 'coordenadores-erro').unlink()
        self.restaurar_coordenadores()
        self.carregar_coordenadores()
        self.assertFalse(coluna.desatualizado)
        self.assertGreater(coluna.ultima_valida, valida)

    def test_ux02_consulta_valida_depois_de_falha_tira_a_marca(self):
        coluna = self.atuacao_aberta(viva=True, retomavel=False)
        self.falhar_coordenadores()
        self.carregar_coordenadores()
        self.assertTrue(coluna.desatualizado)
        self.restaurar_coordenadores()
        coluna = self.escolher_coordenador(self.carregar_coordenadores(), 'horta--coordenador')
        self.assertFalse(coluna.desatualizado)
        self.assertNotIn('Última situação conhecida', coluna.situacao.text())
        self.assertNotIn('Não foi possível confirmar', coluna.aviso.text())
        self.assertFalse(self.atualizar_a_mao(coluna))
        self.assertFalse(coluna.status.property('falha'))

    def test_ux02_trocar_a_selecao_mantem_o_aviso_certo(self):
        coluna = self.atuacao_aberta()
        self.falhar_coordenadores()
        self.carregar_coordenadores()
        for sessao in ('caderno--coordenador', 'horta--coordenador', 'caderno--coordenador'):
            self.escolher_coordenador(coluna, sessao)
            self.assertTrue(coluna.situacao.text().startswith('Última situação conhecida'))
            self.assertIn('Não foi possível confirmar', coluna.aviso.text())
            self.assertTrue(self.atualizar_a_mao(coluna))
        self.assertIn('Este registro não informa o ciclo', coluna.aviso.text())
        self.restaurar_coordenadores()
        self.carregar_coordenadores()
        for sessao in ('horta--coordenador', 'caderno--coordenador'):
            self.escolher_coordenador(coluna, sessao)
            self.assertNotIn('Última situação conhecida', coluna.situacao.text())
            self.assertFalse(self.atualizar_a_mao(coluna))

    def test_ux02_atualizar_usa_a_consulta_unica_e_preserva_a_selecao(self):
        coluna = self.atuacao_aberta()
        self.falhar_coordenadores()
        self.carregar_coordenadores()
        (self.raiz / 'coordenadores-erro').unlink()
        (self.raiz / 'coordenadores-espera').write_text('0.4')
        self.coordenadores_falsos()
        coluna.atualizar_dados.click()
        self.assertTrue(coluna.consulta.ocupada())
        self.assertFalse(coluna.atualizar_dados.isEnabled())
        coluna.atualizar_dados.click()
        self.assertFalse(coluna.pendente)
        aguardar(lambda: not coluna.consulta.ocupada())
        self.assertFalse(coluna.desatualizado)
        self.assertEqual(coluna.chave(), ('coord', 'horta--coordenador'))
        self.assertFalse(self.atualizar_a_mao(coluna))
        self.assertFalse(coluna.pendente)
        (self.raiz / 'coordenadores-espera').unlink()

    def test_ux02_registro_selecionado_some_numa_consulta_valida(self):
        coluna = self.atuacao_aberta()
        self.falhar_coordenadores()
        self.carregar_coordenadores()
        self.assertTrue(coluna.desatualizado)
        self.restaurar_coordenadores()
        arquivo = self.raiz / 'coordenadores.json'
        dados = json.loads(arquivo.read_text())
        dados['coordenadores'] = [c for c in dados['coordenadores'] if c['sessao'] != 'horta--coordenador']
        arquivo.write_text(json.dumps(dados))
        self.carregar_coordenadores()
        self.assertFalse(coluna.desatualizado)
        self.assertIsNone(coluna.atual)
        self.assertTrue(coluna.painel.isHidden())
        self.assertFalse(self.atualizar_a_mao(coluna))
        self.assertEqual(len(self.coordenadores_na_lista(coluna)), 1)
        self.assertFalse(coluna.status.property('falha'))
        # A consulta seguinte também não escolhe outro coordenador no lugar do que sumiu.
        self.carregar_coordenadores()
        self.assertIsNone(coluna.chave())
        self.assertIsNone(coluna.atual)
        self.assertTrue(coluna.painel.isHidden())

    def test_lista_vazia_seleciona_o_primeiro_que_chegar(self):
        self.coordenador_falso()
        self.coordenadores_onde_parou()
        coluna = self.carregar_coordenadores()
        self.assertIsNone(coluna.chave())
        self.coordenadores_onde_parou(self.registro_coordenador('core'))
        self.carregar_coordenadores()
        self.assertEqual(coluna.chave(), ('coord', 'core--coordenador'))

    def test_ux02_reconferencia_valida_conta_como_consulta_valida_e_falha_nao(self):
        coluna = self.atuacao_aberta()
        self.falhar_coordenadores()
        self.carregar_coordenadores()
        valida = coluna.ultima_valida
        coluna.pedido = dict(tipo='abrir', caminho='/tmp/horta', provedor='claude')
        coluna.reconferencia_fim(None, 'Falha simulada.', None)
        self.assertTrue(coluna.desatualizado)
        self.assertEqual(coluna.ultima_valida, valida)
        self.restaurar_coordenadores()
        coluna.pedido = dict(tipo='abrir', caminho='/tmp/horta', provedor='claude')
        with patch.object(coluna, 'abrir_janela'):
            coluna.reconferencia_fim(None, None, (self.raiz / 'coordenadores.json').read_text())
        self.assertFalse(coluna.desatualizado)
        self.assertGreater(coluna.ultima_valida, valida)
        coluna.terminar_acao('')

    def test_ux02_falha_ao_iniciar_a_consulta_marca_o_detalhe(self):
        coluna = self.atuacao_aberta()
        self.assertFalse(coluna.desatualizado)
        valida = coluna.ultima_valida
        with patch.object(coluna.consulta, 'iniciar', return_value='Comando jangada-agentes não encontrado.'):
            coluna.atualizar()
        self.assertTrue(coluna.desatualizado)
        self.assertIn('Comando jangada-agentes não encontrado.', coluna.status.text())
        self.assertTrue(coluna.situacao.text().startswith('Última situação conhecida'))
        self.assertTrue(self.atualizar_a_mao(coluna))
        self.assertEqual(coluna.ultima_valida, valida)

    def test_ux02_reconferencia_que_falha_marca_dado_atual_como_antigo(self):
        for nome, falha, bruto in (('falha', 'Tempo esgotado.', None), ('invalida', None, '{}')):
            with self.subTest(reconferencia=nome):
                self.restaurar_coordenadores()
                coluna = self.atuacao_aberta()
                self.assertFalse(coluna.desatualizado)
                valida = coluna.ultima_valida
                coluna.pedido = dict(tipo='abrir', caminho='/tmp/horta', provedor='claude')
                with patch.object(coluna, 'abrir_janela') as abrir:
                    coluna.reconferencia_fim(None, falha, bruto)
                abrir.assert_not_called()
                self.assertTrue(coluna.desatualizado)
                self.assertEqual(coluna.ultima_valida, valida)
                self.assertIn('Não foi possível reconferir', coluna.resultado.text())
                self.assertTrue(coluna.situacao.text().startswith('Última situação conhecida'))
                self.assertTrue(self.atualizar_a_mao(coluna))

    def test_ux02_core_sem_consulta_zera_o_que_a_central_sabia(self):
        coluna = self.atuacao_aberta()
        self.falhar_coordenadores()
        self.carregar_coordenadores()
        self.assertTrue(coluna.desatualizado)
        coluna.sem_core()
        self.assertFalse(coluna.desatualizado)
        self.assertIsNone(coluna.ultima_valida)
        self.assertFalse(self.atualizar_a_mao(coluna))

    def test_core_anterior_ou_campos_ausentes_preserva_acoes_antigas(self):
        for ausente in ('ciclo', 'atuacao_id', 'retomavel'):
            with self.subTest(ausente=ausente):
                self.coordenador_falso()
                self.coordenadores_falsos(ciclo='aberta', atuacao_id=None, retomavel=False)
                arquivo = self.raiz / 'coordenadores.json'
                payload = json.loads(arquivo.read_text())
                del payload['coordenadores'][1][ausente]
                arquivo.write_text(json.dumps(payload))
                coluna = self.escolher_coordenador(self.carregar_coordenadores(), 'horta--coordenador')
                self.assertNotIn('não informa o ciclo', coluna.status.text())
                self.assertIn('Este registro não informa o ciclo', coluna.aviso.text())
                self.assertFalse(coluna.retomar.isEnabled() or coluna.finalizar.isEnabled())
                self.assertTrue(coluna.novo.isEnabled() and coluna.ir.isEnabled() and coluna.copiar.isEnabled())
                coluna.caixa.setPlainText('Dado, não instrução')
                coluna.copiar.click()
                aguardar(lambda: coluna.foco.state() == QProcess.ProcessState.NotRunning)
                self.assertEqual(APP.clipboard().text(), 'Dado, não instrução')
        self.assertEqual(self.acoes_coordenador(), [])

    def test_simulacao_de_ciclo_sem_efeitos(self):
        self.coordenador_falso()
        self.coordenadores_falsos(viva=False, ciclo='aberta', atuacao_id='opaco-1', retomavel=True)
        simulada = Janela()
        try:
            coluna = simulada.coordenadores
            from coordenadores import ler_coordenadores
            coluna.mostrar_lista(ler_coordenadores((self.raiz / 'coordenadores.json').read_text()))
            self.escolher_coordenador(coluna, 'horta--coordenador')
            with patch.object(simulada, 'preparar') as executar, patch.object(QMessageBox, 'exec') as confirmar:
                coluna.retomar_atuacao()
                coluna.finalizar_atuacao()
                coluna.abrir_coordenador('/tmp/horta', 'codex')
                coluna.atualizar()
                APP.processEvents()
            executar.assert_not_called()
            confirmar.assert_not_called()
            self.assertEqual(self.acoes_coordenador(), [])
            self.assertFalse(coluna.retomar.isEnabled() or coluna.finalizar.isEnabled())
            self.assertFalse(coluna.consulta.ocupada() or coluna.reconferencia.ocupada())
            payload = json.loads((self.raiz / 'coordenadores.json').read_text())
            self.assertEqual(payload['coordenadores'][1]['ciclo'], 'aberta')
        finally:
            simulada.close()

    def escolher_coordenador(self, coluna, sessao):
        coluna.arvore.setCurrentItem(coluna.itens[('coord', sessao)])
        return coluna

    @staticmethod
    def coordenadores_na_lista(coluna):
        """Sessões dos coordenadores na ordem da lista, grupo a grupo."""
        sessoes = []
        for i in range(coluna.arvore.topLevelItemCount()):
            grupo = coluna.arvore.topLevelItem(i)
            sessoes += [grupo.child(j).data(0, Qt.ItemDataRole.UserRole)[1] for j in range(grupo.childCount())]
        return sessoes

    @staticmethod
    def atualizar_a_mao(coluna):
        """Atualizar fica solto na aba larga e no menu Mais na coluna única."""
        return not coluna.atualizar_dados.isHidden() or 'Atualizar' in [a.text() for a in coluna.menu.actions()]

    def textos_coluna(self, coluna):
        textos = [r.text() for r in coluna.findChildren(QLabel)]
        pendentes = [coluna.arvore.topLevelItem(i) for i in range(coluna.arvore.topLevelItemCount())]
        while pendentes:
            item = pendentes.pop()
            textos += [item.text(0), item.text(1), item.data(0, Qt.ItemDataRole.UserRole + 1) or '']
            pendentes += [item.child(j) for j in range(item.childCount())]
        return textos + [coluna.seletor.itemText(i) for i in range(coluna.seletor.count())]

    def test_coordenador_vivo_sem_sinal_antigo_mostra_idade(self):
        """Esc ou erro do provedor não chamam hook: o registro fica em trabalhando."""
        from coordenadores import SEM_SINAL_MIN, idade_sem_sinal
        agora = datetime(2026, 10, 30, 12, 0, tzinfo=timezone.utc)
        base = dict(estado='trabalhando', viva=True, ciclo='aberta', atuacao_id='a', retomavel=False)
        for atualizado, esperado in (('2026-10-30T11:50:00+00:00', None),
                                     (f'2026-10-30T11:{60 - SEM_SINAL_MIN:02d}:00+00:00', f'há {SEM_SINAL_MIN} min'),
                                     ('2026-10-30T09:00:00+00:00', 'há 3 h'),
                                     ('2026-10-27T12:00:00+00:00', 'há 3 dias'),
                                     ('2026-10-30T13:00:00+00:00', None),
                                     ('2026-10-30T09:00:00', None), ('sem data', None), (None, None)):
            with self.subTest(atualizado=atualizado):
                self.assertEqual(idade_sem_sinal(dict(base, atualizado=atualizado), agora), esperado)
        antigo = '2026-10-30T09:00:00+00:00'
        for campos in (dict(estado='aguardando'), dict(estado='concluido'), dict(viva=False, retomavel=True),
                       dict(ciclo='encerrada')):
            with self.subTest(campos=campos):
                self.assertIsNone(idade_sem_sinal(dict(base, atualizado=antigo, **campos), agora))
        self.assertEqual(idade_sem_sinal(dict(base, estado='iniciado', atualizado=antigo), agora), 'há 3 h')

        self.coordenador_falso()
        self.coordenadores_falsos('trabalhando', atualizado='2026-10-17T10:00:00-03:00')
        coluna = self.escolher_coordenador(self.carregar_coordenadores(), 'horta--coordenador')
        item = coluna.itens[('coord', 'horta--coordenador')]
        self.assertRegex(item.text(1), r'^↻ trabalhando · sem sinal há \d+ dias$')
        self.assertEqual(item.data(1, Qt.ItemDataRole.UserRole), 'trabalhando')
        self.assertIn('sem sinal há', coluna.situacao.text())
        self.assertIn('O cliente pode ter parado sem avisar', coluna.aviso.text())
        self.assertNotIn('O coordenador está trabalhando.', coluna.aviso.text())
        self.assertTrue(coluna.ir.isEnabled() and coluna.caixa.isEnabled())
        self.assertEqual(coluna.itens[('coord', 'caderno--coordenador')].text(1), '↻ trabalhando')
        recente = datetime.now().astimezone().isoformat()
        self.coordenadores_falsos('trabalhando', atualizado=recente)
        self.carregar_coordenadores()
        self.assertEqual(coluna.itens[('coord', 'horta--coordenador')].text(1), '↻ trabalhando')
        self.assertIn('O coordenador está trabalhando.', coluna.aviso.text())

    def test_coordenadores_com_tarefas_e_aviso_por_estado(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna = self.carregar_coordenadores()
        self.assertEqual(len(self.coordenadores_na_lista(coluna)), 2)
        horta = coluna.itens[('coord', 'horta--coordenador')]
        caderno = coluna.itens[('coord', 'caderno--coordenador')]
        self.assertEqual(horta.text(0), 'horta · Claude')
        self.assertEqual(horta.text(1), 'Ⅱ esperando você')
        self.assertEqual(caderno.text(1), '↻ trabalhando')
        self.assertEqual([horta.child(0).text(0)], ['projeto--um'])
        self.assertEqual([caderno.child(i).text(0) for i in range(2)], ['projeto--dois', 'caderno--antiga'])
        self.assertEqual(horta.child(0).text(1), 'Ⅱ Precisa da sua resposta')
        self.assertIn('Sem sessão ativa', caderno.child(1).text(1))
        escuro = janela.ESTADOS['light' if self.janela.modo.currentIndex() else 'dark']['Bloqueada']
        self.assertEqual(horta.foreground(1).color().name(), escuro)
        self.escolher_coordenador(coluna, 'horta--coordenador')
        self.assertIn('O coordenador espera resposta no terminal.', coluna.aviso.text())
        self.assertEqual(coluna.ultima.text(), 'Última linha: Pedido de permissão aberto')
        self.assertIn('17/10/2026', coluna.atualizado.text())
        self.assertTrue(coluna.caixa.isEnabled())
        self.escolher_coordenador(coluna, 'caderno--coordenador')
        self.assertIn('O coordenador está trabalhando.', coluna.aviso.text())
        self.assertEqual(coluna.atualizado.text(), 'Atualizado em sem dado')
        self.assertTrue(coluna.caixa.isEnabled())
        self.escolher_coordenador(coluna, 'horta--coordenador')
        self.coordenadores_falsos('concluido')
        self.carregar_coordenadores()
        self.assertEqual(coluna.chave(), ('coord', 'horta--coordenador'))
        self.assertIn('O coordenador terminou a resposta.', coluna.aviso.text())
        self.assertEqual(coluna.itens[('coord', 'horta--coordenador')].text(1), '✓ resposta pronta')
        self.assertTrue(coluna.caixa.isEnabled() and coluna.ir.isEnabled())
        self.coordenadores_falsos('aguardando', viva=False)
        self.carregar_coordenadores()
        self.assertEqual(coluna.itens[('coord', 'horta--coordenador')].text(1), '○ parado')
        self.assertFalse(coluna.ir.isEnabled())
        self.assertFalse(coluna.copiar.isEnabled())
        self.assertTrue(coluna.caixa.isEnabled())
        self.assertFalse(any('None' in t for t in self.textos_coluna(coluna)))
        self.janela.modo.setCurrentIndex(1 - self.janela.modo.currentIndex())
        modo = 'light' if self.janela.modo.currentIndex() else 'dark'
        self.assertEqual(coluna.itens[('coord', 'caderno--coordenador')].foreground(1).color().name(),
                         janela.ESTADOS[modo]['Executando'])
        self.assertIn('QLabel#faixa', self.janela.styleSheet())

    def test_coordenadores_permanecem_na_aba_em_1440(self):
        self.janela.resize(1440, 900)
        self.janela.show()
        QTest.qWaitForWindowExposed(self.janela)
        self.assertFalse(hasattr(self.janela, 'area'))
        self.assertEqual(self.janela.centrais.indexOf(self.janela.coordenadores), 2)
        self.janela.mostrar_coordenadores()
        APP.processEvents()
        self.assertGreater(self.janela.coordenadores.width(), 900)
        self.assertTrue(self.janela.coordenadores.isVisible())

    def test_tarefa_do_coordenador_seleciona_a_sessao(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna = self.carregar_coordenadores()
        self.janela.centrais.setCurrentWidget(self.janela.operacional)
        filho = coluna.itens[('tarefa', 'projeto--dois', 'caderno--coordenador')]
        coluna.arvore.setCurrentItem(filho)
        self.assertIn('O coordenador está trabalhando.', coluna.aviso.text())
        coluna.ativar(filho)
        self.assertEqual(self.janela.centrais.currentIndex(), 0)
        self.assertEqual(self.janela.selecionada(), 'projeto--dois')
        coluna.ativar(coluna.itens[('tarefa', 'caderno--antiga', 'caderno--coordenador')])
        self.assertEqual(self.janela.selecionada(), 'projeto--dois')
        self.assertIn('caderno--antiga não está na lista', coluna.status.text())

    def test_copiar_poe_texto_na_area_e_so_foca_a_janela(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        self.janela.show()
        QTest.qWaitForWindowExposed(self.janela)
        coluna = self.escolher_coordenador(self.carregar_coordenadores(), 'horta--coordenador')
        APP.clipboard().setText('anterior')
        coluna.copiar.click()
        self.assertIn('Escreva a mensagem', coluna.copia.text())
        self.assertEqual(APP.clipboard().text(), 'anterior')
        coluna.caixa.setPlainText('x' * (8 * 1024 + 1))
        coluna.copiar.click()
        self.assertIn('8 KiB', coluna.copia.text())
        self.assertEqual(APP.clipboard().text(), 'anterior')
        self.assertFalse((self.raiz / 'acao.json').exists())
        texto = 'Pode seguir com a tarefa 2.\n1\n$(rm -rf ~); `id`'
        coluna.caixa.setPlainText(texto)
        self.janela.mostrar_coordenadores()
        coluna.caixa.setFocus()
        QTest.keyClick(coluna.caixa, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(APP.clipboard().text(), texto)
        self.assertEqual(coluna.copia.text(), 'Copiado; cole no terminal do coordenador.')
        self.assertEqual(coluna.caixa.toPlainText(), texto)
        aguardar(lambda: coluna.foco.state() == QProcess.ProcessState.NotRunning)
        self.assertEqual(json.loads((self.raiz / 'acao.json').read_text()), ['--focar', 'horta--coordenador'])
        self.assertFalse((self.raiz / 'coordenador.log').exists())
        (self.raiz / 'acao.json').unlink()
        coluna.ir.click()
        aguardar(lambda: coluna.foco.state() == QProcess.ProcessState.NotRunning)
        self.assertEqual(json.loads((self.raiz / 'acao.json').read_text()), ['--focar', 'horta--coordenador'])
        self.escolher_coordenador(coluna, 'caderno--coordenador')
        self.assertEqual(coluna.caixa.toPlainText(), '')
        self.escolher_coordenador(coluna, 'horta--coordenador')
        self.assertEqual(coluna.caixa.toPlainText(), texto)

    def test_teclado_da_coluna_e_do_painel(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna = self.carregar_coordenadores()
        self.janela.show()
        QTest.qWaitForWindowExposed(self.janela)
        self.janela.activateWindow()
        QTest.keyClick(self.janela, Qt.Key.Key_1, Qt.KeyboardModifier.AltModifier)
        self.assertIs(APP.focusWidget(), coluna.arvore)
        self.assertIsNotNone(coluna.chave())
        QTest.keyClick(self.janela, Qt.Key.Key_M, Qt.KeyboardModifier.AltModifier)
        self.assertIs(APP.focusWidget(), coluna.caixa)
        QTest.keyClick(coluna.caixa, Qt.Key.Key_Tab)
        self.assertIs(APP.focusWidget(), coluna.copiar)
        # Ordem visual: lista, ações do topo, onde parou, última linha, caixa e Copiar.
        coluna.arvore.setFocus()
        QTest.keyClick(coluna.arvore, Qt.Key.Key_Tab)
        self.assertIs(APP.focusWidget(), coluna.ir)
        QTest.keyClick(coluna.ir, Qt.Key.Key_Tab)
        self.assertIs(APP.focusWidget(), coluna.ultima)
        QTest.keyClick(coluna.ultima, Qt.Key.Key_Tab)
        self.assertIs(APP.focusWidget(), coluna.caixa)
        QTest.keyClick(self.janela, Qt.Key.Key_J, Qt.KeyboardModifier.AltModifier)
        aguardar(lambda: (self.raiz / 'acao.json').exists() and coluna.foco.state() == QProcess.ProcessState.NotRunning)
        self.assertEqual(json.loads((self.raiz / 'acao.json').read_text())[0], '--focar')
        QTest.keyClick(self.janela, Qt.Key.Key_2, Qt.KeyboardModifier.AltModifier)
        self.assertIs(self.janela.abas.currentWidget(), self.janela.aba_andamento)
        QTest.keyClick(self.janela, Qt.Key.Key_3, Qt.KeyboardModifier.AltModifier)
        self.assertIs(self.janela.abas.currentWidget(), self.janela.aba_entrega)
        QTest.keyClick(self.janela, Qt.Key.Key_4, Qt.KeyboardModifier.AltModifier)
        self.assertIs(self.janela.abas.currentWidget(), self.janela.detalhes)
        self.assertIn('QLabel#coord_linha:focus', self.janela.styleSheet())

    def test_novo_coordenador_abre_ou_leva_ao_existente(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        self.janela.show()
        QTest.qWaitForWindowExposed(self.janela)
        coluna = self.carregar_coordenadores()
        nova = self.raiz / 'mapa'
        nova.mkdir()
        self.janela.operacional.dados = {'projetos': [{'id': 'h', 'nome': 'horta', 'caminho': '/tmp/horta'},
                                                      {'id': 'm', 'nome': 'mapa', 'caminho': str(nova)},
                                                      {'id': 'x', 'nome': 'sem caminho', 'caminho': None}]}
        QTest.keyClick(self.janela, Qt.Key.Key_N, Qt.KeyboardModifier.ControlModifier)
        dialogo = coluna.dialogo
        self.assertIsNotNone(dialogo)
        self.assertEqual(dialogo.projeto.count(), 2)
        dialogo.projeto.setCurrentIndex(0)
        self.assertIn('já tem coordenador', dialogo.aviso.text())
        dialogo.abrir.click()
        aguardar(lambda: (self.raiz / 'acao.json').exists() and coluna.foco.state() == QProcess.ProcessState.NotRunning)
        self.assertEqual(coluna.chave(), ('coord', 'horta--coordenador'))
        self.assertEqual(json.loads((self.raiz / 'acao.json').read_text()), ['--focar', 'horta--coordenador'])
        self.assertFalse((self.raiz / 'coordenador.log').exists())
        coluna.novo_coordenador()
        dialogo.projeto.setCurrentIndex(1)
        dialogo.provedor.setCurrentText('codex')
        dialogo.abrir.click()
        aguardar(lambda: (self.raiz / 'coordenador.log').exists() and not coluna.ocupada())
        self.assertEqual(json.loads((self.raiz / 'coordenador.log').read_text()),
                         ['--projeto', str(nova), '--provedor', 'codex', '--janela'])
        self.janela.operacional.dados = {}
        coluna.novo_coordenador()
        self.assertFalse(dialogo.abrir.isEnabled())
        self.assertIn('Nenhum projeto cadastrado', dialogo.aviso.text())
        dialogo.hide()

    def roteador_falso(self, modo, cotas=None):
        """jangada-router falso: registra os argumentos e responde conforme o modo."""
        (self.raiz / 'roteador-modo').write_text(modo)
        if cotas is not None:
            (self.raiz / 'roteador-cotas').write_text(json.dumps(cotas))
        comando = self.bin / 'jangada-router'
        comando.write_text("#!/usr/bin/env python3\nimport json, pathlib, sys, time\n"
                           "pasta = pathlib.Path(__file__).resolve().parent.parent\n"
                           "with open(pasta / 'roteador.log', 'a') as log:\n"
                           "    log.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                           "modo = (pasta / 'roteador-modo').read_text()\n"
                           "if modo == 'erro':\n    print('falhou', file=sys.stderr)\n    sys.exit(1)\n"
                           "if modo == 'uso':\n    print('uso: jangada-router', file=sys.stderr)\n    sys.exit(2)\n"
                           "if modo == 'espera':\n    time.sleep(5)\n"
                           "if modo == 'invalido':\n    print('{nao e json')\n    sys.exit(0)\n"
                           "if modo == 'grande':\n    print('x' * (1024 * 1024 + 10))\n    sys.exit(0)\n"
                           "print((pasta / 'roteador-cotas').read_text())\n")
        comando.chmod(448)

    def grupo_agy(self, grupo, percentual, janelas=None):
        return dict(grupo=grupo, percentual=percentual, janelas=janelas or [], origem='agy -p /usage',
                    medido_em='2026-10-24T20:00:00+00:00', valido_ate='2026-10-24T20:05:00+00:00',
                    motivo=None if percentual is not None else 'sem_cache')

    def conta_agy(self, conta, percentual, janelas=None, grupo='gemini', outros=()):
        """Uma conta do agy com o grupo pedido e os `outros` (grupo, percentual) ao lado."""
        grupos = [self.grupo_agy(grupo, percentual, janelas)] if grupo else []
        grupos += [self.grupo_agy(nome, valor) for nome, valor in outros]
        return dict(provedor='agy', conta=conta, motivo=None, grupos=grupos)

    def cotas_agy(self, percentual, janelas=None, conta='principal', grupo='gemini', outros=(), contas=None):
        agy = contas if contas is not None else [self.conta_agy(conta, percentual, janelas, grupo, outros)]
        return dict(versao=1, gerado='2026-10-24T20:00:00+00:00', provedores=agy + [
            dict(provedor='codex', conta=None, motivo=None, grupos=[]),
            dict(provedor='claude', conta=None, motivo='nao_medido_por_este_provedor', grupos=[])])

    def dialogo_com_cota(self, projeto='/tmp/horta'):
        coluna = self.carregar_coordenadores()
        self.janela.operacional.dados = {'projetos': [{'nome': 'projeto', 'caminho': projeto}]}
        coluna.cota.prazo_ms = 300
        coluna.novo_coordenador()
        aguardar(lambda: not coluna.cota.ocupada())
        return coluna, coluna.dialogo

    def agy_ativo(self, dialogo):
        return dialogo.provedor.model().item(dialogo.provedor.findData('agy')).isEnabled()

    def test_lista_aceita_agy_e_provedor_desconhecido_sem_derrubar(self):
        self.coordenador_falso()
        novo = dict(sessao='mapa--coordenador', projeto='/tmp/mapa', provedor='agy', estado='trabalhando',
                    ultima_linha='Rodando', atualizado=None, viva=False, ciclo='aberta', atuacao_id='opaco-2',
                    retomavel=True, tarefas=[])
        futuro = dict(novo, sessao='rio--coordenador', projeto='/tmp/rio', provedor='fable', atuacao_id='opaco-3')
        horta = dict(sessao='horta--coordenador', projeto='/tmp/horta', provedor='claude', estado='aguardando',
                     ultima_linha='x', atualizado=None, viva=False, ciclo='aberta', atuacao_id='opaco-1',
                     retomavel=True, tarefas=[])
        (self.raiz / 'coordenadores.json').write_text(json.dumps(
            dict(versao=1, coordenadores=[horta, novo, futuro])))
        coluna = self.carregar_coordenadores()
        self.assertNotIn('Saída inválida', coluna.status.text())
        self.assertEqual(len(self.coordenadores_na_lista(coluna)), 3)
        self.assertEqual(coluna.itens[('coord', 'mapa--coordenador')].text(0), 'mapa · agy (Hydrogen High)')
        self.assertEqual(coluna.itens[('coord', 'rio--coordenador')].text(0),
                         'rio · provedor não reconhecido por esta Central')
        self.escolher_coordenador(coluna, 'mapa--coordenador')
        self.assertTrue(coluna.retomar.isEnabled() and coluna.finalizar.isEnabled())
        self.assertNotIn('não reconhecido', coluna.aviso.text())
        self.escolher_coordenador(coluna, 'rio--coordenador')
        self.assertFalse(coluna.retomar.isEnabled() or coluna.finalizar.isEnabled())
        self.assertIn('Provedor não reconhecido por esta Central', coluna.aviso.text())
        self.assertIn('Retomar e Finalizar atuação ficam desligados', coluna.aviso.text())
        self.escolher_coordenador(coluna, 'horta--coordenador')
        self.assertTrue(coluna.retomar.isEnabled() and coluna.finalizar.isEnabled())
        for invalido in (7, ['agy'], 'x' * 65):
            with self.subTest(provedor=invalido):
                (self.raiz / 'coordenadores.json').write_text(json.dumps(
                    dict(versao=1, coordenadores=[dict(novo, provedor=invalido)])))
                self.carregar_coordenadores()
                self.assertIn('Saída inválida', coluna.status.text())

    def test_dialogo_desliga_abrir_em_projeto_de_provedor_desconhecido(self):
        self.coordenador_falso()
        futuro = dict(sessao='rio--coordenador', projeto='/tmp/rio', provedor='fable', estado='trabalhando',
                      ultima_linha='x', atualizado=None, viva=False, ciclo='aberta', atuacao_id='opaco-3',
                      retomavel=True, tarefas=[])
        (self.raiz / 'coordenadores.json').write_text(json.dumps(dict(versao=1, coordenadores=[futuro])))
        coluna, dialogo = self.dialogo_com_cota('/tmp/rio')
        self.assertFalse(dialogo.abrir.isEnabled())
        self.assertIn('provedor não reconhecido por esta Central', dialogo.aviso.text())
        dialogo.hide()

    def test_seletor_oferece_agy_e_abre_com_os_argumentos_esperados(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        self.roteador_falso('ok', self.cotas_agy(50.0))
        nova = self.raiz / 'mapa'
        nova.mkdir()
        coluna, dialogo = self.dialogo_com_cota(str(nova))
        self.assertEqual([dialogo.provedor.itemText(i) for i in range(dialogo.provedor.count())],
                         ['claude', 'codex', 'agy (Hydrogen High)'])
        dialogo.provedor.setCurrentIndex(dialogo.provedor.findData('agy'))
        self.assertTrue(dialogo.abrir.isEnabled())
        dialogo.abrir.click()
        aguardar(lambda: (self.raiz / 'coordenador.log').exists() and not coluna.ocupada())
        self.assertEqual(self.acoes_coordenador(), [['--projeto', str(nova), '--provedor', 'agy', '--janela']])
        self.assertEqual([json.loads(l) for l in (self.raiz / 'roteador.log').read_text().splitlines()],
                         [['cotas']])
        coluna.relogio_abertura.stop()

    def test_cota_gemini_decide_a_opcao_agy(self):
        casos = [
            ('ok', self.cotas_agy(50.0), True, 'Cota Gemini: 50%.', 'ok'),
            ('ok', self.cotas_agy(20.0), True, 'Cota Gemini: 20%.', 'ok'),
            ('ok', self.cotas_agy(12.5, [dict(id='gemini-5h', percentual=12.5,
                                                    renova_em='2026-10-25T03:00:00+00:00')]),
             True, 'Cota Gemini: 12,5%.', 'ok'),
            ('ok', self.cotas_agy(10.0), True, 'Cota Gemini: 10%.', 'ok'),
            ('ok', self.cotas_agy(0.4), True, 'Cota Gemini: 0,4%.', 'ok'),
            ('ok', self.cotas_agy(0.001), True, 'Cota Gemini: 0%.', 'ok'),
            ('ok', self.cotas_agy(0.0), False, 'Cota Gemini acabou: 0%.', 'esgotada'),
            ('ok', self.cotas_agy(0.0, [dict(id='gemini-5h', percentual=0.0,
                                                 renova_em='2026-10-25T03:00:00+00:00')]),
             False, f'Cota Gemini acabou: 0%. Renova em {rodadas.data("2026-10-25T03:00:00+00:00")}.', 'esgotada'),
            ('ok', self.cotas_agy(None, grupo=None), True, 'Cota Gemini sem dado', 'sem_dado'),
            ('ok', self.cotas_agy(None), True, 'Cota Gemini sem dado', 'sem_dado'),
            ('ok', self.cotas_agy(62.0, grupo='gemini-argon-wtu'), True, 'Cota Gemini sem dado', 'sem_dado'),
            ('ok', self.cotas_agy(50.0, grupo='3p'), True, 'Cota Gemini sem dado', 'sem_dado'),
            ('ok', self.cotas_agy(50.0, outros=[('3p', 5.0), ('gemini-argon-wtu', 5.0)]), True,
             'Cota Gemini: 50%.', 'ok'),
            ('ok', self.cotas_agy(10.0, outros=[('3p', 90.0), ('gemini-argon-wtu', 90.0)]), True,
             'Cota Gemini: 10%.', 'ok'),
            ('ok', self.cotas_agy(0.0, outros=[('3p', 90.0), ('gemini-argon-wtu', 90.0)]), False,
             'Cota Gemini acabou: 0%.', 'esgotada'),
            ('ok', self.cotas_agy(150.0), True, 'Cota Gemini sem dado', 'sem_dado'),
            ('ok', self.cotas_agy(True), True, 'Cota Gemini sem dado', 'sem_dado'),
            ('ok', dict(self.cotas_agy(50.0), versao=2), True, 'Cota Gemini sem dado', 'sem_dado'),
            ('erro', {}, True, 'Cota Gemini sem dado', 'sem_dado'),
            ('uso', {}, True, 'Cota Gemini sem dado', 'sem_dado'),
            ('espera', {}, True, 'Cota Gemini sem dado', 'sem_dado'),
            ('invalido', {}, True, 'Cota Gemini sem dado', 'sem_dado'),
            ('grande', {}, True, 'Cota Gemini sem dado', 'sem_dado'),
            (None, None, True, 'Cota Gemini sem dado', 'sem_dado')]
        for modo, cotas, ativo, texto, estado in casos:
            with self.subTest(modo=modo, texto=texto, estado=estado, cotas=str(cotas)[:80]):
                self.coordenador_falso()
                self.coordenadores_falsos()
                (self.raiz / 'roteador.log').unlink(missing_ok=True)
                if modo is None:
                    (self.bin / 'jangada-router').unlink(missing_ok=True)
                else:
                    self.roteador_falso(modo, cotas)
                coluna, dialogo = self.dialogo_com_cota('/tmp/mapa')
                self.assertEqual(coluna.cota.estado, estado)
                self.assertEqual(self.agy_ativo(dialogo), ativo)
                self.assertTrue(dialogo.cota.text().startswith(texto), dialogo.cota.text())
                dialogo.provedor.setCurrentIndex(dialogo.provedor.findData('agy'))
                self.assertEqual(dialogo.abrir.isEnabled(), ativo)
                if estado == 'sem_dado':
                    self.assertIn('o Core confere antes de abrir', dialogo.cota.text())
                    self.assertTrue(dialogo.cota.text().endswith(
                        'jangada-router cotas --atualizar --permitir-remoto'))
                if estado == 'ok':
                    self.assertNotIn('acabou', dialogo.cota.text())
                if estado == 'esgotada':
                    self.assertIn('Cota Gemini acabou', dialogo.aviso.text())
                    self.assertEqual(dialogo.provedor.itemData(2, Qt.ItemDataRole.ToolTipRole), dialogo.cota.text())
                    dialogo.provedor.setCurrentIndex(0)
                    self.assertTrue(dialogo.abrir.isEnabled())
                if modo is not None:
                    chamadas = [json.loads(l) for l in (self.raiz / 'roteador.log').read_text().splitlines()]
                    self.assertEqual(chamadas, [['cotas']])
                dialogo.hide()
                coluna.cota.fechar()

    def test_cota_gemini_escolhe_as_contas_do_agy(self):
        def conta(nome, percentual, renova=None, grupo='gemini'):
            janelas = [dict(id='gemini-5h', percentual=percentual, renova_em=renova)] if renova else None
            return self.conta_agy(nome, percentual, janelas, grupo)
        cedo, tarde = '2026-10-25T03:00:00+00:00', '2026-10-27T03:00:00+00:00'
        casos = [
            ('principal 50', [conta('principal', 50.0)], 'ok', 'Cota Gemini: 50%.'),
            ('principal 10', [conta('principal', 10.0, cedo)], 'ok', 'Cota Gemini: 10%.'),
            ('principal vale sobre a outra', [conta('reserva', 50.0), conta('principal', 0.0)], 'esgotada',
             'Cota Gemini acabou: 0%.'),
            ('principal zerada primeiro', [conta('principal', 0.0), conta('reserva', 50.0)], 'esgotada',
             'Cota Gemini acabou: 0%.'),
            ('principal ok', [conta('principal', 50.0), conta('reserva', 10.0)], 'ok', 'Cota Gemini: 50%.'),
            ('principal sem gemini', [conta('principal', None, grupo=None), conta('reserva', 50.0)], 'sem_dado',
             'Cota Gemini sem dado'),
            ('conta única', [conta('conta1', 94.0)], 'ok', 'Cota Gemini: 94%.'),
            ('conta única baixa', [conta('conta1', 5.0)], 'ok', 'Cota Gemini: 5%.'),
            ('duas, uma acima', [conta('conta1', 94.0), conta('conta2', 10.0)], 'ok',
             'Cota Gemini: conta1 94%, conta2 10%.'),
            ('duas abaixo de 20', [conta('conta1', 10.0, tarde), conta('conta2', 5.0, cedo)], 'ok',
             'Cota Gemini: conta1 10%, conta2 5%.'),
            ('uma zerada, outra positiva', [conta('conta1', 0.0), conta('conta2', 0.4)], 'ok',
             'Cota Gemini: conta1 0%, conta2 0,4%.'),
            ('duas zeradas, renova mais cedo', [conta('conta1', 0.0, tarde), conta('conta2', 0.0, cedo)], 'esgotada',
             f'Cota Gemini acabou: conta1 0%, conta2 0%. Renova em {rodadas.data(cedo)}.'),
            ('duas zeradas, uma sem renova', [conta('conta1', 0.0), conta('conta2', 0.0, tarde)], 'esgotada',
             f'Cota Gemini acabou: conta1 0%, conta2 0%. Renova em {rodadas.data(tarde)}.'),
            ('uma sem dado, outra acima', [conta('conta1', None), conta('conta2', 99.0)], 'ok',
             'Cota Gemini: conta1 sem dado, conta2 99%.'),
            ('uma sem dado, outra abaixo', [conta('conta1', None, grupo=None), conta('conta2', 5.0)], 'ok',
             'Cota Gemini: conta1 sem dado, conta2 5%.'),
            ('uma sem dado, outra zerada', [conta('conta1', None), conta('conta2', 0.0)], 'esgotada',
             'Cota Gemini acabou: conta1 sem dado, conta2 0%.'),
            ('duas sem dado', [conta('conta1', None), conta('conta2', None, grupo=None)], 'sem_dado',
             'Cota Gemini sem dado'),
            ('duas só com o Argon', [conta('conta1', 90.0, grupo='gemini-argon-wtu'),
                                     conta('conta2', 90.0, grupo='gemini-argon-wtu')], 'sem_dado',
             'Cota Gemini sem dado')]
        for nome, contas, esperado, texto in casos:
            with self.subTest(caso=nome):
                self.roteador_falso('ok', self.cotas_agy(None, contas=contas))
                self.coordenador_falso()
                self.coordenadores_falsos()
                coluna, dialogo = self.dialogo_com_cota('/tmp/mapa')
                self.assertEqual(coluna.cota.estado, esperado)
                self.assertEqual(self.agy_ativo(dialogo), esperado != 'esgotada')
                dialogo.provedor.setCurrentIndex(dialogo.provedor.findData('agy'))
                self.assertEqual(dialogo.abrir.isEnabled(), esperado != 'esgotada')
                if esperado == 'sem_dado':
                    self.assertTrue(dialogo.cota.text().startswith(texto), dialogo.cota.text())
                else:
                    self.assertEqual(dialogo.cota.text(), texto)
                self.assertEqual(dialogo.cota.accessibleName(), 'Cota Gemini')
                dialogo.hide()
                coluna.cota.fechar()

    def test_numero_de_fora_nunca_lanca(self):
        self.assertEqual(numero_de_fora(50), 50)
        self.assertEqual(numero_de_fora(0.5), 0.5)
        self.assertEqual(numero_de_fora(100), 100)
        for ruim in (10 ** 400, -10 ** 400, 1e309, -1e309, float('nan'), -1, 101, True, False, None, '50', [50], {}):
            with self.subTest(valor=str(ruim)[:20]):
                self.assertIsNone(numero_de_fora(ruim))
        for texto in ('10' + '0' * 399, '1e309', '-1', '101', 'true', 'NaN', 'Infinity', '"50"'):
            with self.subTest(percentual=texto[:20]):
                cota = json.dumps(self.cotas_agy(50.0)).replace('"percentual": 50.0, "janelas": []',
                                                                       '"percentual": ' + texto + ', "janelas": []')
                self.assertIn(texto, cota)
                try:
                    resultado = ler_cota_coordenador_agy(cota)
                except ValueError:
                    resultado = (('principal', None, None),)
                self.assertEqual(resultado, (('principal', None, None),))

    def test_cota_com_numero_enorme_vira_sem_dado(self):
        bruto = json.dumps(self.cotas_agy(50.0)).replace(
            '"percentual": 50.0, "janelas": []', '"percentual": 1' + '0' * 399 + ', "janelas": []')
        self.roteador_falso('ok', {})
        (self.raiz / 'roteador-cotas').write_text(bruto)
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna, dialogo = self.dialogo_com_cota('/tmp/mapa')
        self.assertEqual(coluna.cota.estado, 'sem_dado')
        self.assertTrue(self.agy_ativo(dialogo))
        dialogo.hide()

    def cotas_dos_provedores(self):
        """Duas contas do agy, Codex com renovação e Claude sem medição, como o Core entrega."""
        def grupo(nome, percentual, janelas=None, motivo=None):
            return dict(grupo=nome, percentual=percentual, janelas=janelas or [], origem='agy -p /usage',
                        medido_em='2026-10-24T20:00:00+00:00', valido_ate='2026-10-24T20:05:00+00:00', motivo=motivo)
        janela_codex = [dict(id='codex-primary', percentual=15.0, renova_em='2026-10-25T03:00:00+00:00')]
        return dict(versao=1, gerado='2026-10-24T20:00:00+00:00', provedores=[
            dict(provedor='agy', conta='principal', motivo=None,
                 grupos=[grupo('gemini-argon-wtu', 62.0), grupo('gemini', 80.0)]),
            dict(provedor='agy', conta='reserva', motivo=None,
                 grupos=[grupo('gemini-argon-wtu', None, motivo='conta_sem_confianca')]),
            dict(provedor='codex', conta=None, motivo=None, grupos=[grupo('codex', 15.0, janela_codex)]),
            dict(provedor='claude', conta=None, motivo='nao_medido_por_este_provedor', grupos=[])])

    def faixa_visivel(self, central):
        """Texto que a faixa mostra agora, lido do HTML do rótulo."""
        documento = QTextDocument()
        documento.setHtml(central.faixa_cotas.text())
        return documento.toPlainText()

    def consultar_cotas(self, central, modo, cotas=None, prazo=None):
        """Instala o router falso depois de a janela abrir e roda uma consulta."""
        self.roteador_falso(modo, cotas)
        if prazo:
            central.cotas.prazo_ms = prazo
        central.cotas.consultar()
        aguardar(lambda: not central.cotas.ocupada())

    def test_dica_guarda_todos_os_provedores_e_grupos(self):
        def grupo(nome, percentual):
            return dict(grupo=nome, percentual=percentual, janelas=[], motivo=None if percentual is not None else 'sem_cache')
        provedores = [dict(provedor='agy', conta=f'c{i}', motivo=None, grupos=[grupo('gemini', 90.0)])
                      for i in range(14)]
        provedores[0]['grupos'] = [grupo(f'g{n}', 70.0) for n in range(10)] + [grupo('g10', 5.0), grupo('g11', None)]
        provedores.append(dict(provedor='codex', conta=None, motivo=None, grupos=[grupo('codex', 3.0)]))
        provedores.append(dict(provedor='outro', conta=None, motivo='sem_cache', grupos=[]))
        bruto = dict(versao=1, gerado='2026-10-24T20:00:00+00:00', provedores=provedores)
        self.roteador_falso('ok', bruto)
        central = Janela(True, self.raiz, self.estado)
        self.addCleanup(central.close)
        central.timer.stop()
        central.cotas.parar_repeticao()
        aguardar(lambda: not central.cotas.ocupada())
        dica = central.faixa_cotas.toolTip()
        for parte in ('agy c13: Gemini 90%', 'g10 5% ', 'abaixo de 20%', 'g11 sem dado (sem cache)',
                      'Codex: 3% ', 'Outro: sem dado (sem cache)', 'jangada-router cotas --atualizar --permitir-remoto'):
            self.assertIn(parte, dica)
        self.assertEqual(dica.count('abaixo de 20%'), 2)
        central.resize(700, 460)
        central.show()
        APP.processEvents()
        visivel = self.faixa_visivel(central)
        self.assertIn('menor 3% (Codex)', visivel)
        self.assertIn('2 sem dado', visivel)
        self.assertIn('abaixo de 20%', visivel)

    def test_faixa_mostra_cada_parte_das_cotas(self):
        self.roteador_falso('ok', self.cotas_dos_provedores())
        central = Janela(True, self.raiz, self.estado)
        self.addCleanup(central.close)
        central.timer.stop()
        aguardar(lambda: not central.cotas.ocupada())
        central.resize(1440, 900)
        central.show()
        APP.processEvents()
        renova = datetime.fromisoformat('2026-10-25T03:00:00+00:00').astimezone().strftime('%d/%m %H:%M')
        lido = datetime.fromisoformat('2026-10-24T20:00:00+00:00').astimezone().strftime('%H:%M')
        texto = self.faixa_visivel(central)
        for parte in ('agy principal: Argon 62%, Gemini 80%',
                      'agy reserva: Argon sem dado (conta sem confiança)',
                      'Codex: 15%', f'abaixo de 20% (renova {renova})',
                      'Claude: não medido aqui', f'lido às {lido}'):
            self.assertIn(parte, texto)
        self.assertEqual(texto.count('abaixo de 20%'), 1)
        self.assertLess(texto.index('agy principal'), texto.index('agy reserva'))
        self.assertLess(texto.index('agy reserva'), texto.index('Codex'))
        self.assertLess(texto.index('Codex'), texto.index('Claude'))
        self.assertNotIn('jangada-router cotas', texto)
        self.assertIn('jangada-router cotas --atualizar --permitir-remoto', central.faixa_cotas.toolTip())
        self.assertTrue(central.faixa_cotas.isVisible())
        self.assertGreaterEqual(central.faixa_cotas.mapTo(central, central.faixa_cotas.rect().topLeft()).y(),
                                central.centrais.mapTo(central, central.centrais.rect().bottomLeft()).y())
        self.assertLess(central.faixa_cotas.geometry().right(), central.status.geometry().left())
        self.assertEqual([json.loads(l) for l in (self.raiz / 'roteador.log').read_text().splitlines()], [['cotas']])

    def test_alerta_da_faixa_tem_texto_glifo_e_cor_das_fichas(self):
        from visual.fichas import ESTADOS, ICONES, contraste
        central = self.janela
        central.resize(1440, 900)
        central.show()
        self.consultar_cotas(central, 'ok', self.cotas_dos_provedores())
        for modo, indice in (('dark', 0), ('light', 1)):
            with self.subTest(modo=modo):
                central.modo.setCurrentIndex(indice)
                cor = ESTADOS[modo]['Bloqueada']
                html = central.faixa_cotas.text()
                self.assertEqual(html.count(f'color:{cor}'), 1)
                self.assertIn(f'{ICONES["Bloqueada"]} abaixo de 20%</span>', html)
                self.assertEqual(html.count('<span'), 1)
                for fundo in ('superficie', 'superficie_elevada'):
                    self.assertGreaterEqual(contraste(cor, central.fichas[modo][fundo]), 4.5)
                self.assertGreaterEqual(contraste(central.fichas[modo]['texto'],
                                                  central.fichas[modo]['superficie_elevada']), 4.5)
        sem_alerta = self.cotas_dos_provedores()
        sem_alerta['provedores'][2]['grupos'][0]['percentual'] = 20.0
        self.consultar_cotas(central, 'ok', sem_alerta)
        self.assertNotIn('abaixo de', self.faixa_visivel(central))
        self.assertNotIn('<span', central.faixa_cotas.text())

    def test_faixa_traduz_motivos_e_ignora_motivo_desconhecido(self):
        cotas = self.cotas_dos_provedores()
        grupos = cotas['provedores'][1]['grupos']
        modelo = grupos[0]
        grupos[:] = [dict(modelo, grupo='gemini', motivo='sem_cache'),
                     dict(modelo, grupo='3p', motivo='cache_vencido'),
                     dict(modelo, grupo='outro-grupo', motivo='consulta_falhou'),
                     dict(modelo, grupo='terceiro', motivo='motivo_novo_do_core'),
                     dict(modelo, grupo='quarto', motivo=None)]
        self.janela.resize(1440, 900)
        self.janela.show()
        self.consultar_cotas(self.janela, 'ok', cotas)
        texto = self.janela.faixa_cotas.toolTip()
        for parte in ('Gemini sem dado (sem cache)', '3p sem dado (cache vencido)',
                      'outro-grupo sem dado (consulta falhou)', 'terceiro sem dado,', 'quarto sem dado '):
            self.assertIn(parte, texto)
        self.assertNotIn('motivo_novo', texto)

    def cotas_com_ultimo(self, ultimo, percentual=None):
        """Conta principal com o grupo gemini vencido (ou medido, com `percentual`) e o campo `ultimo`."""
        cotas = self.cotas_dos_provedores()
        gemini = cotas['provedores'][0]['grupos'][1]
        gemini.update(percentual=percentual, motivo=None if percentual is not None else 'cache_vencido')
        if ultimo is not None:
            gemini['ultimo'] = ultimo
        return cotas

    def test_faixa_mostra_o_ultimo_valor_como_antigo(self):
        agora = datetime.now(timezone.utc)
        antigo = '2026-10-24T19:27:00+00:00'
        hora_hoje = agora.astimezone().strftime('%H:%M')
        hora_antiga = datetime.fromisoformat(antigo).astimezone()
        casos = [('hoje', agora.isoformat(), f'Gemini 95% (às {hora_hoje})'),
                 ('outro dia', antigo, f'Gemini 95% ({hora_antiga:%d/%m} às {hora_antiga:%H:%M})')]
        self.janela.resize(1440, 900)
        self.janela.show()
        for nome, medido, esperado in casos:
            with self.subTest(caso=nome):
                self.consultar_cotas(self.janela, 'ok',
                                     self.cotas_com_ultimo(dict(percentual=95, medido_em=medido)))
                dica = self.janela.faixa_cotas.toolTip()
                self.assertIn(esperado, dica)
                self.assertNotIn('Gemini sem dado', dica)
                self.assertIn('Argon 62%', dica)
        baixo = self.cotas_com_ultimo(dict(percentual=5, medido_em=antigo))
        self.consultar_cotas(self.janela, 'ok', baixo)
        self.assertIn('Gemini 5% (', self.janela.faixa_cotas.toolTip())
        self.assertEqual(self.janela.faixa_cotas.toolTip().count('abaixo de 20%'), 1)
        self.assertEqual(self.janela.faixa_cotas.text().count('<span'), 1)

    def test_formas_curtas_mostram_o_ultimo_valor_quando_nada_foi_medido(self):
        cotas = dict(versao=1, gerado='2026-10-24T20:00:00+00:00', provedores=[
            dict(provedor='agy', conta='principal', motivo=None, grupos=[
                dict(grupo='gemini', percentual=None, motivo='cache_vencido',
                     ultimo=dict(percentual=95, medido_em='2026-10-24T19:27:00+00:00')),
                dict(grupo='gemini-argon-wtu', percentual=None, motivo='cache_vencido',
                     ultimo=dict(percentual=40, medido_em='2026-10-24T19:27:00+00:00'))])])
        formas = [plano_de(f) for f in variantes(ler_cotas(json.dumps(cotas)))]
        self.assertIn('Gemini 95% (', formas[0])
        self.assertIn('Argon 40% (', formas[0])
        self.assertTrue(any('agy principal: Argon 40% (' in f and 'Gemini' not in f for f in formas), formas)
        self.assertIn('Cotas: último menor 40% (Argon, ', formas[-1])
        self.assertNotIn('Cotas: sem dado', ''.join(formas))

    def test_ultimo_invalido_ou_de_grupo_medido_e_ignorado(self):
        valido = '2026-10-24T19:27:00+00:00'
        casos = [('numero acima de 100', dict(percentual=101, medido_em=valido)),
                 ('numero negativo', dict(percentual=-1, medido_em=valido)),
                 ('booleano', dict(percentual=True, medido_em=valido)),
                 ('texto', dict(percentual='95', medido_em=valido)),
                 ('sem percentual', dict(medido_em=valido)),
                 ('data invalida', dict(percentual=95, medido_em='ontem')),
                 ('data sem fuso', dict(percentual=95, medido_em='2026-10-24T19:27:00')),
                 ('data de outro tipo', dict(percentual=95, medido_em=1761334020)),
                 ('sem data', dict(percentual=95)),
                 ('lista', [95, valido]),
                 ('texto solto', '95%'),
                 ('numero solto', 95),
                 ('nulo', None)]
        for nome, ultimo in casos:
            with self.subTest(ultimo=nome):
                cotas = ler_cotas(json.dumps(self.cotas_com_ultimo(ultimo)))
                gemini = cotas.entradas[0].grupos[1]
                self.assertIsNone(gemini.percentual)
                self.assertIsNone(gemini.ultimo)
                texto = plano_de(variantes(cotas)[0])
                self.assertIn('Gemini sem dado (cache vencido)', texto)
                self.assertNotIn('95%', texto)
        medido = ler_cotas(json.dumps(self.cotas_com_ultimo(dict(percentual=95, medido_em=valido), percentual=70.0)))
        self.assertEqual(medido.entradas[0].grupos[1].percentual, 70.0)
        self.assertIsNone(medido.entradas[0].grupos[1].ultimo)
        texto = plano_de(variantes(medido)[0])
        self.assertIn('Gemini 70%', texto)
        self.assertNotIn('95%', texto)

    def test_cota_do_coordenador_agy_ignora_o_ultimo_valor(self):
        cotas = self.cotas_agy(None)
        cotas['provedores'][0]['grupos'][0]['ultimo'] = dict(percentual=95, medido_em='2026-10-24T19:27:00+00:00')
        lida = ler_cotas(json.dumps(cotas))
        self.assertEqual(lida.entradas[0].grupos[0].ultimo[0], 95)
        self.assertEqual(cota_coordenador_agy(lida), (('principal', None, None),))
        self.assertEqual(ler_cota_coordenador_agy(json.dumps(cotas)), (('principal', None, None),))

    def test_sem_o_campo_ultimo_a_faixa_e_a_de_hoje(self):
        com_campo = ler_cotas(json.dumps(self.cotas_com_ultimo(None)))
        self.assertIsNone(com_campo.entradas[0].grupos[1].ultimo)
        texto = plano_de(variantes(com_campo)[0])
        self.assertIn('agy principal: Argon 62%, Gemini sem dado (cache vencido)', texto)
        self.assertTrue(texto.endswith('jangada-router cotas --atualizar --permitir-remoto'))

    def test_faixa_sem_dado_nao_derruba_a_janela(self):
        valida = self.cotas_dos_provedores()
        enorme = json.dumps(valida).replace('"percentual": 62.0', '"percentual": 1' + '0' * 399)
        casos = [('ausente', None, None, 'Core sem o comando jangada-router'),
                 ('erro', 'erro', {}, 'o comando terminou com erro'),
                 ('uso', 'uso', {}, 'o comando terminou com erro'),
                 ('prazo', 'espera', {}, 'prazo esgotado'),
                 ('saida grande', 'grande', {}, 'saída grande demais'),
                 ('json invalido', 'invalido', {}, 'saída não é JSON válido'),
                 ('versao 2', 'ok', dict(valida, versao=2), 'versão do cotas.json não lida'),
                 ('sem provedores', 'ok', dict(valida, provedores={}), 'saída sem a lista de provedores')]
        for nome, modo, cotas, motivo in casos:
            with self.subTest(caso=nome):
                (self.bin / 'jangada-router').unlink(missing_ok=True)
                if modo:
                    self.roteador_falso(modo, cotas)
                self.consultar_cotas(self.janela, modo, cotas, prazo=300 if nome == 'prazo' else 10000) if modo else self.janela.cotas.consultar()
                texto = self.janela.faixa_cotas.toolTip()
                self.assertTrue(texto.startswith(f'Cotas: sem dado ({motivo}).'), texto)
                self.assertTrue(texto.endswith('jangada-router cotas --atualizar --permitir-remoto'), texto)
                self.assertIsNone(self.janela.cotas.cotas)
        for nome, trecho in (('numero enorme', enorme),
                             ('booleano', json.dumps(valida).replace('"percentual": 62.0', '"percentual": true')),
                             ('negativo', json.dumps(valida).replace('"percentual": 62.0', '"percentual": -1')),
                             ('acima de 100', json.dumps(valida).replace('"percentual": 62.0', '"percentual": 101')),
                             ('texto', json.dumps(valida).replace('"percentual": 62.0', '"percentual": "62"')),
                             ('NaN', json.dumps(valida).replace('"percentual": 62.0', '"percentual": NaN')),
                             ('Infinity', json.dumps(valida).replace('"percentual": 62.0', '"percentual": Infinity'))):
            with self.subTest(percentual=nome):
                self.roteador_falso('ok', {})
                (self.raiz / 'roteador-cotas').write_text(trecho)
                self.janela.cotas.consultar()
                aguardar(lambda: not self.janela.cotas.ocupada())
                texto = self.janela.faixa_cotas.toolTip()
                self.assertIn('sem dado', texto)
                for ruim in ('62', '-1%', '101', 'NaN', 'Infinity', '00000'):
                    self.assertNotIn(ruim, texto)
                if nome in ('NaN', 'Infinity'):
                    self.assertIn('saída não é JSON válido', texto)
                else:
                    self.assertIn('Argon sem dado', texto)
                    self.assertIn('Gemini 80%', texto)

    def test_faixa_so_pede_cotas_sem_atualizar(self):
        self.roteador_falso('ok', self.cotas_dos_provedores())
        central = Janela(True, self.raiz, self.estado)
        self.addCleanup(central.close)
        central.timer.stop()
        aguardar(lambda: not central.cotas.ocupada())
        central.cotas.consultar()
        aguardar(lambda: not central.cotas.ocupada())
        chamadas = [json.loads(l) for l in (self.raiz / 'roteador.log').read_text().splitlines()]
        self.assertEqual(chamadas, [['cotas'], ['cotas']])
        self.assertEqual(central.cotas.repeticao.interval(), 60000)
        self.assertTrue(central.cotas.repeticao.isActive())

    def test_uma_consulta_em_andamento_impede_a_segunda(self):
        self.roteador_falso('espera', {})
        self.janela.cotas.prazo_ms = 600
        self.janela.cotas.consultar()
        aguardar(lambda: (self.raiz / 'roteador.log').exists())
        self.assertTrue(self.janela.cotas.ocupada())
        for _ in range(3):
            self.janela.cotas.consultar()
        coluna = self.janela.coordenadores
        coluna.cota.consultar()
        aguardar(lambda: not self.janela.cotas.ocupada())
        self.assertEqual(len((self.raiz / 'roteador.log').read_text().splitlines()), 1)
        self.assertIn('prazo esgotado', self.janela.faixa_cotas.toolTip())

    def test_faixa_mostra_consultando_so_sem_leitura_anterior(self):
        self.roteador_falso('espera', {})
        central = Janela(True, self.raiz, self.estado)
        self.addCleanup(central.close)
        central.timer.stop()
        central.cotas.parar_repeticao()
        self.assertEqual(central.faixa_cotas.toolTip(), 'Cotas: consultando')
        central.cotas.expirar()
        aguardar(lambda: not central.cotas.ocupada())
        self.assertIn('prazo esgotado', central.faixa_cotas.toolTip())
        central.cotas.consultar()
        self.assertIn('prazo esgotado', central.faixa_cotas.toolTip())
        central.cotas.expirar()
        aguardar(lambda: not central.cotas.ocupada())
        self.consultar_cotas(central, 'ok', self.cotas_dos_provedores())
        self.assertIn('Codex: 15%', central.faixa_cotas.toolTip())
        self.roteador_falso('espera', {})
        central.cotas.consultar()
        self.assertTrue(central.cotas.ocupada())
        self.assertIn('Codex: 15%', central.faixa_cotas.toolTip())
        central.cotas.expirar()
        aguardar(lambda: not central.cotas.ocupada())
        self.assertIn('prazo esgotado', central.faixa_cotas.toolTip())
        self.assertNotIn('Codex', central.faixa_cotas.toolTip())

    def test_simulacao_nao_consulta_as_cotas(self):
        self.roteador_falso('ok', self.cotas_dos_provedores())
        simulada = Janela(False, self.raiz, self.estado)
        self.addCleanup(simulada.close)
        self.assertFalse((self.raiz / 'roteador.log').exists())
        self.assertFalse(simulada.cotas.repeticao.isActive())
        self.assertEqual(simulada.faixa_cotas.toolTip(), 'Cotas: sem dado (a simulação não consulta o Core)')

    def test_faixa_cabe_em_uma_linha_e_deixa_o_texto_inteiro_na_dica(self):
        self.consultar_cotas(self.janela, 'ok', self.cotas_dos_provedores())
        completo = self.janela.faixa_cotas.toolTip()
        sem_dado = self.cotas_dos_provedores()
        sem_dado['provedores'][2]['grupos'][0]['percentual'] = None
        for largura, altura in ((1440, 900), (1200, 780), (700, 700)):
            for modo in (0, 1):
                for cotas in (self.cotas_dos_provedores(), sem_dado):
                    with self.subTest(largura=largura, modo=modo, sem_dado=cotas is sem_dado):
                        self.janela.resize(largura, altura)
                        self.janela.modo.setCurrentIndex(modo)
                        self.janela.show()
                        self.consultar_cotas(self.janela, 'ok', cotas)
                        APP.processEvents()
                        faixa = self.janela.faixa_cotas
                        self.assertLessEqual(faixa.height(), faixa.fontMetrics().lineSpacing() + 12)
                        self.assertLessEqual(len(self.faixa_visivel(self.janela)), len(faixa.toolTip()))
                        self.assertIn('Codex', faixa.toolTip())
                        self.assertNotIn('jangada-router cotas', self.faixa_visivel(self.janela))
                        self.assertGreaterEqual(faixa.geometry().left(), 0)
                        self.assertLessEqual(faixa.geometry().right(), self.janela.width())
                        self.assertTrue(self.janela.centralWidget().rect().contains(self.janela.status.geometry()))
                        if cotas is sem_dado:
                            self.assertIn('sem dado', faixa.toolTip())
                            self.assertTrue(faixa.toolTip().endswith('--atualizar --permitir-remoto'))
        self.janela.resize(700, 460)
        self.consultar_cotas(self.janela, 'ok', self.cotas_dos_provedores())
        APP.processEvents()
        self.assertNotEqual(self.faixa_visivel(self.janela), completo)
        self.assertEqual(self.janela.faixa_cotas.toolTip(), completo)

    def aguardar_aviso_de_abertura(self, coluna):
        aguardar(lambda: coluna.abertura is None)

    def test_abertura_sem_sessao_troca_o_aviso_depois_do_prazo(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        (self.raiz / 'sem-sessao').write_text('')
        self.roteador_falso('ok', self.cotas_agy(50.0))
        nova = self.raiz / 'mapa'
        nova.mkdir()
        coluna, dialogo = self.dialogo_com_cota(str(nova))
        coluna.prazo_abertura_ms = 400
        coluna.intervalo_abertura_ms = 40
        for escolha, causa in (('agy', 'a causa provável é cota Gemini ou catálogo do Hydrogen'),
                               ('claude', 'confira se o cliente está instalado e com login'),
                               ('codex', 'confira se o cliente está instalado e com login')):
            with self.subTest(provedor=escolha):
                coluna.novo_coordenador()
                aguardar(lambda: not coluna.cota.ocupada())
                dialogo.provedor.setCurrentIndex(dialogo.provedor.findData(escolha))
                dialogo.abrir.click()
                aguardar(lambda: not coluna.ocupada())
                self.assertEqual(coluna.resultado.text(), 'Abertura ou retomada solicitada. Confira o resultado na janela.')
                self.assertFalse(coluna.resultado.property('falha'))
                self.aguardar_aviso_de_abertura(coluna)
                texto = coluna.resultado.text()
                self.assertTrue(texto.startswith('O Core não abriu o coordenador. Para ' + escolha), texto)
                self.assertIn(causa, texto)
                self.assertIn(f'`jangada-coordenador --projeto {nova} --provedor {escolha}`', texto)
                self.assertTrue(coluna.resultado.property('falha'))
                self.assertIsNone(coluna.abertura)
                self.assertFalse(coluna.relogio_abertura.isActive())
        self.assertEqual([a[3] for a in self.acoes_coordenador()], ['agy', 'claude', 'codex'])
        dialogo.hide()

    def test_abertura_vence_pelo_relogio_mesmo_com_a_lista_falhando(self):
        def erro():
            (self.raiz / 'coordenadores-erro').write_text('')

        def espera():
            (self.raiz / 'coordenadores-espera').write_text('')

        def invalido():
            (self.raiz / 'coordenadores.json').write_text('{}')

        for nome, quebrar in (('falha', erro), ('prazo esgotado', espera), ('json inválido', invalido)):
            with self.subTest(lista=nome):
                for sobra in ('coordenadores-erro', 'coordenadores-espera', 'sem-sessao', 'coordenador.log'):
                    (self.raiz / sobra).unlink(missing_ok=True)
                self.coordenador_falso()
                self.coordenadores_falsos()
                (self.raiz / 'sem-sessao').write_text('')
                nova = self.raiz / 'mapa'
                nova.mkdir(exist_ok=True)
                coluna, dialogo = self.dialogo_com_cota(str(nova))
                coluna.prazo_abertura_ms = 600
                coluna.intervalo_abertura_ms = 40
                coluna.consulta.prazo_ms = 150
                dialogo.provedor.setCurrentIndex(dialogo.provedor.findData('agy'))
                dialogo.abrir.click()
                aguardar(lambda: coluna.abertura is not None)
                quebrar()
                self.aguardar_aviso_de_abertura(coluna)
                aguardar(lambda: coluna.abertura is None)
                texto = coluna.resultado.text()
                self.assertTrue(texto.startswith('Não foi possível conferir se o Core abriu o coordenador.'), texto)
                self.assertNotIn('não abriu', texto)
                self.assertIn(f'`jangada-coordenador --projeto {nova} --provedor agy`', texto)
                self.assertTrue(coluna.resultado.property('falha'))
                self.assertFalse(coluna.relogio_abertura.isActive())
                aguardar(lambda: not coluna.consulta.ocupada())
                dialogo.hide()
                (self.raiz / 'coordenadores-erro').unlink(missing_ok=True)
                (self.raiz / 'coordenadores-espera').unlink(missing_ok=True)

    def abertura_com_consulta_lenta(self, espera):
        self.coordenador_falso()
        self.coordenadores_falsos()
        (self.raiz / 'sem-sessao').write_text('')
        nova = self.raiz / 'mapa'
        nova.mkdir()
        coluna, dialogo = self.dialogo_com_cota(str(nova))
        coluna.prazo_abertura_ms = 500
        coluna.intervalo_abertura_ms = 40
        coluna.consulta.prazo_ms = 3000
        dialogo.provedor.setCurrentIndex(dialogo.provedor.findData('agy'))
        dialogo.abrir.click()
        aguardar(lambda: coluna.abertura is not None)
        viva = dict(sessao='mapa--coordenador', projeto=str(nova), provedor='agy', estado='trabalhando',
                    ultima_linha='', atualizado=None, viva=True, tarefas=[])
        (self.raiz / 'coordenadores.json').write_text(json.dumps(dict(versao=1, coordenadores=[viva])))
        (self.raiz / 'coordenadores-espera').write_text(espera)
        return coluna, dialogo

    def test_abertura_vence_no_prazo_com_a_consulta_ainda_em_curso(self):
        coluna, dialogo = self.abertura_com_consulta_lenta('5')
        aguardar(lambda: coluna.consulta.ocupada())
        aguardar(lambda: coluna.abertura is None)
        self.assertTrue(coluna.consulta.ocupada())
        texto = coluna.resultado.text()
        self.assertTrue(texto.startswith('Não foi possível conferir se o Core abriu'), texto)
        self.assertFalse(coluna.relogio_abertura.isActive())
        self.assertFalse(coluna.vencimento_abertura.isActive())
        (self.raiz / 'coordenadores-espera').unlink()
        dialogo.hide()

    def test_consulta_que_termina_depois_do_vencimento_nao_muda_o_aviso(self):
        coluna, dialogo = self.abertura_com_consulta_lenta('1.2')
        aguardar(lambda: coluna.consulta.ocupada())
        aguardar(lambda: coluna.abertura is None)
        aviso = coluna.resultado.text()
        self.assertTrue(aviso.startswith('Não foi possível conferir se o Core abriu'), aviso)
        self.assertTrue(coluna.consulta.ocupada())
        aguardar(lambda: not coluna.consulta.ocupada())
        (self.raiz / 'coordenadores-espera').unlink()
        QTest.qWait(200)
        self.assertTrue(any(c['sessao'] == 'mapa--coordenador' for c in coluna.lista))
        self.assertEqual(coluna.resultado.text(), aviso)
        self.assertTrue(coluna.resultado.property('falha'))
        self.assertIsNone(coluna.abertura)
        self.assertFalse(coluna.relogio_abertura.isActive())
        self.assertFalse(coluna.vencimento_abertura.isActive())
        dialogo.hide()

    def test_abertura_com_sessao_viva_mantem_o_aviso_de_solicitada(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        nova = self.raiz / 'mapa'
        nova.mkdir()
        coluna, dialogo = self.dialogo_com_cota(str(nova))
        coluna.prazo_abertura_ms = 300
        coluna.intervalo_abertura_ms = 40
        dialogo.provedor.setCurrentIndex(dialogo.provedor.findData('agy'))
        dialogo.abrir.click()
        aguardar(lambda: coluna.abertura is None and bool(self.acoes_coordenador()))
        self.assertEqual(coluna.resultado.text(), 'Abertura ou retomada solicitada. Confira o resultado na janela.')
        QTest.qWait(500)
        self.assertEqual(coluna.resultado.text(), 'Abertura ou retomada solicitada. Confira o resultado na janela.')
        self.assertFalse(coluna.resultado.property('falha'))
        self.assertFalse(coluna.relogio_abertura.isActive())

    def test_abertura_sem_sessao_nao_apaga_outro_aviso(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        (self.raiz / 'sem-sessao').write_text('')
        nova = self.raiz / 'mapa'
        nova.mkdir()
        coluna, dialogo = self.dialogo_com_cota(str(nova))
        coluna.prazo_abertura_ms = 300
        coluna.intervalo_abertura_ms = 40
        dialogo.abrir.click()
        aguardar(lambda: coluna.abertura is not None)
        coluna.avisar(coluna.resultado, 'Outro resultado útil', True)
        aguardar(lambda: coluna.abertura is None)
        self.assertEqual(coluna.resultado.text(), 'Outro resultado útil')

    def test_coordenadores_core_sem_consulta_ou_sem_comando(self):
        coluna = self.carregar_coordenadores()
        self.assertEqual(coluna.status.text(), 'Coordenadores ainda não disponíveis no Core instalado.')
        self.assertFalse(coluna.novo.isEnabled())
        self.coordenador_falso()
        coluna = self.carregar_coordenadores()
        self.assertEqual(coluna.status.text(), 'Coordenadores ainda não disponíveis no Core instalado.')
        self.assertFalse(coluna.status.property('falha'))
        self.assertEqual(len(self.coordenadores_na_lista(coluna)), 0)
        self.assertEqual(set(self.janela.sessoes), {'projeto--um', 'projeto--dois'})
        self.assertTrue(self.janela.abrir.isEnabled())
        self.assertFalse(any('None' in t for t in self.textos_coluna(coluna)))
        self.assertTrue(self.janela.faixa.isHidden())

    def test_coordenadores_saida_invalida_e_tempo_esgotado(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna = self.carregar_coordenadores()
        for bruto, trecho in (('não é JSON', 'não é JSON válido'),
                              (json.dumps(dict(versao=2, coordenadores=[])), 'Versão 2'),
                              (json.dumps(dict(versao=1, coordenadores=[dict(sessao='horta')])), 'nome de coordenador'),
                              (json.dumps(dict(versao=1, coordenadores=[dict(
                                  sessao='a--coordenador', projeto=None, provedor=None, estado=None,
                                  ultima_linha=None, atualizado=None, viva='sim', tarefas=[])])), 'viva')):
            with self.subTest(trecho=trecho):
                (self.raiz / 'coordenadores.json').write_text(bruto)
                self.carregar_coordenadores()
                self.assertIn('Saída inválida', coluna.status.text())
                self.assertIn(trecho, coluna.status.text())
                self.assertTrue(coluna.status.property('falha'))
                self.assertEqual(len(self.coordenadores_na_lista(coluna)), 2)
        self.coordenadores_falsos()
        (self.raiz / 'coordenadores-espera').touch()
        coluna.consulta.prazo_ms = 200
        self.carregar_coordenadores()
        self.assertIn('Tempo esgotado', coluna.status.text())
        self.assertTrue(coluna.status.property('falha'))
        self.assertEqual(len(self.coordenadores_na_lista(coluna)), 2)

    def test_coordenadores_nulos_e_ultima_linha_com_controle(self):
        self.coordenador_falso()
        self.coordenadores_falsos(ultima_linha='\x1b[31mOi\u202e\nsegunda\tlinha\x07\r', projeto=None,
                                  provedor=None, estado=None, atualizado='ontem')
        coluna = self.escolher_coordenador(self.carregar_coordenadores(), 'horta--coordenador')
        self.assertEqual(coluna.ultima.text(), 'Última linha: [31mOi segunda linha')
        self.assertEqual(coluna.ultima.textFormat(), Qt.TextFormat.PlainText)
        self.assertEqual(coluna.itens[('coord', 'horta--coordenador')].text(0), 'horta · provedor sem dado')
        self.assertEqual(coluna.itens[('coord', 'horta--coordenador')].text(1), '? estado sem dado')
        self.assertIn('Projeto: sem dado', coluna.situacao.text())
        self.assertEqual(coluna.atualizado.text(), 'Atualizado em sem dado')
        self.assertFalse(any('None' in t for t in self.textos_coluna(coluna)))

    def test_sessao_de_coordenador_fora_da_aba_sessoes(self):
        dados_lista = json.loads(self.lista.read_text())
        extra = dict(dados_lista['sessoes'][0], nome='horta--coordenador', estado='trabalhando')
        dados_lista['sessoes'].append(extra)
        self.lista.write_text(json.dumps(dados_lista))
        self.janela.atualizar()
        self.esperar_consulta()
        self.assertNotIn('horta--coordenador', self.janela.sessoes)
        self.assertNotIn('horta--coordenador', self.janela.itens)
        self.assertEqual(set(self.janela.sessoes), {'projeto--um', 'projeto--dois'})
        self.assertEqual(self.janela.centrais.tabText(0), 'Tarefas (2)')

    def test_coordenadores_simulados_nao_consultam(self):
        simulada = Janela()
        try:
            coluna = simulada.coordenadores
            self.assertIn('Simulação', coluna.status.text())
            self.assertFalse(coluna.novo.isEnabled())
            self.assertFalse(coluna.consulta.ocupada())
        finally:
            simulada.close()

    def test_idade_de_atualizacao_aceita_fuso_e_rejeita_horario_invalido(self):
        from datetime import datetime
        agora = datetime.fromisoformat('2026-10-03T12:00:00+00:00')
        self.assertEqual(idade('2026-10-03T08:58:00-03:00', agora), 'Há 2 min')
        self.assertEqual(idade('2026-10-03T12:00:00+00:00', agora), 'Agora')
        self.assertEqual(idade('2026-10-03T13:00:00+00:00', agora), 'Horário futuro')
        self.assertEqual(idade('hoje', agora), 'Sem horário')

    def tearDown(self):
        self.janela.close()
        APP.processEvents()
        limite = time.monotonic() + 4
        while (self.raiz / 'terminal.json').exists() and not (self.raiz / 'terminal-saida.json').exists() \
                and time.monotonic() < limite:
            time.sleep(0.01)
        if self.runtime_anterior is None:
            os.environ.pop('XDG_RUNTIME_DIR', None)
        else:
            os.environ['XDG_RUNTIME_DIR'] = self.runtime_anterior
        self.pasta.cleanup()

    def test_central_usa_a_pasta_de_sessoes_da_variavel(self):
        outra = self.raiz / 'sessoes'
        outra.mkdir()
        (outra / 'projeto--um.json').write_text(json.dumps({'agente': 'da-variavel'}))
        with patch.dict(os.environ, JANGADA_SESSOES=str(outra)):
            self.assertEqual(pasta_sessoes(self.estado), self.estado)
            self.assertIn('Tarefas 2', barra(Namespace(real=True, jangada=self.raiz, estado=None))['text'])
            aberta = Janela(True, self.raiz)
            aberta.timer.stop()
            try:
                aguardar(lambda: aberta.consulta.state() == QProcess.ProcessState.NotRunning)
                self.assertEqual(aberta.estado_dir, outra)
                self.assertEqual(aberta.sessoes['projeto--um'].agente, 'codex')
                self.assertNotEqual(aberta.sessoes['projeto--um'].agente, 'da-variavel')
            finally:
                aberta.close()
        with patch.dict(os.environ):
            del os.environ['JANGADA_SESSOES']
            with self.assertRaises(ValueError):
                pasta_sessoes()
            self.assertEqual(barra(Namespace(real=True, jangada=self.raiz, estado=None))['class'], 'erro')
            resultado = subprocess.run(
                [sys.executable, str(Path(central.__file__)), '--real', '--jangada', str(self.raiz)],
                capture_output=True, text=True, timeout=5)
            self.assertEqual(resultado.returncode, 1)
            self.assertIn('pasta de sessões não foi informada', resultado.stderr)

    def test_selecao_detalhes_e_desaparecimento(self):
        self.assertEqual(self.janela.selecionada(), 'projeto--um')
        self.assertIn('<img', self.janela.detalhes.toPlainText())
        self.assertIn('<b>Texto puro</b>', self.janela.detalhes.toPlainText())
        self.lista.write_text('concluido\tprojeto--dois\t/tmp/projeto\thoje\tagente/dois\tOutra tarefa\ntrabalhando\tprojeto--um\t/tmp/projeto\thoje\tagente/um\tTarefa um\n')
        self.janela.atualizar()
        self.esperar_consulta()
        self.assertEqual(self.janela.selecionada(), 'projeto--um')
        self.lista.write_text('concluido\tprojeto--dois\t/tmp/projeto\thoje\tagente/dois\tOutra tarefa\n')
        self.janela.atualizar()
        self.esperar_consulta()
        self.assertIsNone(self.janela.selecionada())
        self.assertFalse(self.janela.abrir.isEnabled())
        self.assertIn('saiu da lista', self.janela.status.text())

    def test_confirmacao_grafica_mostra_sha_e_recusa_padrao(self):
        dados = dict(base_sha='a' * 40, candidate_sha='b' * 40, arquivos='arquivo.py | +2 -1',
                     marca={'reviewer': 'claude', 'independent': True}, parecer='STATUS: APROVADO',
                     validacao_local='consulte o parecer')
        with patch.object(janela.QMessageBox, 'exec', return_value=janela.QMessageBox.StandardButton.No):
            self.assertFalse(self.janela.confirmar_entrega(dados))
        texto = self.janela.entrega.toPlainText()
        self.assertIn('a' * 40, texto)
        self.assertIn('b' * 40, texto)
        self.assertIn('arquivo.py', texto)
        self.assertIn('claude', texto)
        with patch.object(janela.QMessageBox, 'exec', return_value=janela.QMessageBox.StandardButton.Yes):
            self.assertTrue(self.janela.confirmar_entrega(dados))

    def test_previa_identifica_revisor_e_independencia_como_dados_da_marca(self):
        dados = dict(base_sha='a' * 40, candidate_sha='b' * 40, arquivos='+1 -0 inteiro.py',
                     marca={'reviewer': 'codex', 'independent': True, 'base_sha': 'c' * 40},
                     marca_atual=False, parecer='STATUS: APROVADO',
                     validacao_local='marca de outra entrega; validação atual desconhecida')
        with patch.object(janela.QMessageBox, 'exec', return_value=janela.QMessageBox.StandardButton.No):
            self.janela.confirmar_entrega(dados)
        texto = self.janela.entrega.toPlainText()
        self.assertIn('Revisor da marca: codex', texto)
        self.assertIn('Marca corresponde aos SHA exibidos: Não', texto)
        self.assertIn('outra entrega', texto)

    def test_integracao_grafica_envia_so_a_entrega_confirmada(self):
        dados = dict(base_sha='a' * 40, candidate_sha='b' * 40, arquivos='teste.py | +2 -1',
                     marca={}, parecer='Sem revisão', validacao_local='Não certificada')
        self.comando.write_text(self.comando.read_text().replace(
            "elif sys.argv[1] == '--previa':",
            "elif sys.argv[1] == '--integracao-json':\n    print(" + repr(json.dumps(dados)) + ")\nelif sys.argv[1] == '--previa':"))
        fim = self.bin / 'jangada-agente-fim'
        fim.write_text('#!/usr/bin/env python3\nimport json, pathlib, sys, time\n'
                       'pathlib.Path(__file__).parent.parent.joinpath("gui.json").write_text(json.dumps(sys.argv[1:]))\n'
                       'time.sleep(.3)\n')
        fim.chmod(0o700)
        with patch.object(janela.QMessageBox, 'exec', return_value=janela.QMessageBox.StandardButton.No):
            self.janela.integrar_interface()
            aguardar(lambda: self.janela.integracao_etapa is None)
        self.assertFalse((self.raiz / 'gui.json').exists())
        with patch.object(janela.QMessageBox, 'exec', return_value=janela.QMessageBox.StandardButton.Yes):
            self.janela.integrar_interface()
            aguardar(lambda: (self.raiz / 'gui.json').exists())
            self.janela.close()
            self.assertFalse(self.janela.fechando)
            with patch.object(QProcess, 'startDetached') as terminal:
                self.janela.finalizar(True)
                terminal.assert_not_called()
            aguardar(lambda: self.janela.integracao_etapa is None)
        self.assertEqual(json.loads((self.raiz / 'gui.json').read_text()),
                         ['--integrar', '--confirmacao', 'a' * 40, 'b' * 40, 'projeto--um'])
        self.assertFalse(self.janela.pasta_finalizacao('projeto--um').exists())

    def entrega_falsa(self, **campos):
        """--integracao-json lê o arquivo integracao.json; o jangada-agente-fim falso grava gui.json."""
        dados = dict(base_sha='a' * 40, candidate_sha='b' * 40, arquivos='+2 -1 teste.py', marca={},
                     marca_atual=False, parecer='STATUS: APROVADO_PROVEDOR_UNICO', validacao_local='não informado')
        (self.raiz / 'integracao.json').write_text(json.dumps(dict(dados, **campos)))
        if 'integracao-json' not in self.comando.read_text():
            self.comando.write_text(self.comando.read_text().replace(
                "elif sys.argv[1] == '--previa':",
                "elif sys.argv[1] == '--integracao-json':\n    print((pasta / 'integracao.json').read_text())\n"
                "elif sys.argv[1] == '--previa':"))
        fim = self.bin / 'jangada-agente-fim'
        fim.write_text('#!/usr/bin/env python3\nimport json, pathlib, sys\n'
                       'pathlib.Path(__file__).parent.parent.joinpath("gui.json").write_text(json.dumps(sys.argv[1:]))\n')
        fim.chmod(0o700)

    def integrar_ate_o_fim(self, resposta=QMessageBox.StandardButton.Yes):
        """Clica no botão; devolve o diálogo falso e os argumentos com que cada processo da integração saiu."""
        saidas = []
        def anotar():
            if self.janela.integracao.state() == QProcess.ProcessState.Starting:
                saidas.append(self.janela.integracao.arguments())
        self.janela.integracao.stateChanged.connect(anotar)
        try:
            with patch.object(janela.QMessageBox, 'exec', side_effect=resposta if callable(resposta) else None,
                              return_value=resposta) as dialogo:
                self.janela.integrar.click()
                aguardar(lambda: self.janela.integracao_etapa is None)
        finally:
            self.janela.integracao.stateChanged.disconnect(anotar)
        return dialogo, saidas

    def conferir_sem_integracao(self, saidas):
        self.assertEqual(saidas, [['--integracao-json', 'projeto--um']])
        self.assertFalse((self.raiz / 'gui.json').exists())
        self.assertFalse(self.janela.pasta_finalizacao('projeto--um').exists())
        self.assertIs(self.janela.abas.currentWidget(), self.janela.aba_entrega)
        self.assertIs(self.janela.pilha_entrega.currentWidget(), self.janela.entrega)
        self.assertTrue(self.janela.ver_previa.isChecked())
        texto = self.janela.entrega.toPlainText()
        self.assertTrue(texto.startswith('Não houve revisão de outro provedor.\n'))
        self.assertIn('\nIndependência: Não\n', texto)
        self.assertNotRegex(texto, r'Independência[^\n]*Sim')
        self.assertIn('\njangada-agente-fim --integrar projeto--um\n', texto)
        self.assertIn('nada foi integrado', self.janela.status.text())
        return texto

    def marca_unica(self, **campos):
        return dict(dict(base_sha='a' * 40, candidate_sha='b' * 40, reviewer='agy', author='agy',
                         independent=False, local_verified=True), **campos)

    def test_provedor_unico_na_previa_ou_na_lista_nunca_integra(self):
        independente = dict(marca={'reviewer': 'claude', 'independent': True}, marca_atual=True)
        previa = dict(self.unico(), marca=self.marca_unica(), marca_atual=True)
        for nome, na_lista, campos in (
                ('só na prévia', False, dict(provedor_unico=previa)),
                ('só na lista', True, independente),
                ('nas duas', True, dict(provedor_unico=previa)),
                ('prévia nula', False, dict(provedor_unico=None, **independente)),
                ('prévia que não é objeto', False, dict(provedor_unico='agy', **independente)),
                ('prévia com campos tortos', False, dict(provedor_unico=dict(marca=[], marca_atual='sim')))):
            with self.subTest(nome):
                lista = json.loads(self.lista.read_text())
                lista['sessoes'][0].pop('provedor_unico', None)
                if na_lista:
                    lista['sessoes'][0]['provedor_unico'] = self.unico()
                self.lista.write_text(json.dumps(lista))
                self.janela.atualizar()
                self.esperar_consulta()
                self.assertEqual('só mostra a entrega' in self.janela.motivos['integrar'].text(), na_lista)
                self.assertEqual('só mostra a entrega' in self.janela.integrar.toolTip(), na_lista)
                self.assertTrue(self.janela.integrar.isEnabled())
                self.assertTrue(self.janela.integrar.shortcut().isEmpty())
                self.assertTrue(any(a.key() == QKeySequence('Alt+I')
                                    and a.context() == Qt.ShortcutContext.WidgetWithChildrenShortcut
                                    for a in self.janela.findChildren(janela.QShortcut)))
                self.entrega_falsa(**campos)
                dialogo, saidas = self.integrar_ate_o_fim()
                dialogo.assert_not_called()
                self.conferir_sem_integracao(saidas)

    def test_provedor_unico_diz_se_a_marca_corresponde(self):
        corresponde = 'Marca do próprio provedor corresponde aos SHA exibidos: '
        for nome, unico, esperado in (
                ('atual', dict(marca=self.marca_unica(), marca_atual=True), 'Sim'),
                ('antiga', dict(marca=self.marca_unica(candidate_sha='c' * 40), marca_atual=False), 'Não'),
                ('sem marca', dict(marca={}, marca_atual=False), 'Não'),
                ('diz atual com outro SHA', dict(marca=self.marca_unica(base_sha='c' * 40), marca_atual=True), 'Não'),
                ('modo vencido', dict(vale=False, motivo='venceu', marca=self.marca_unica(), marca_atual=True), 'Não'),
                ('sem o campo', {}, 'Não informado')):
            with self.subTest(nome):
                self.entrega_falsa(provedor_unico=dict(self.unico(), **unico), arquivos='+1 -0 a\u202e.py',
                                   parecer='STATUS: APROVADO_PROVEDOR_UNICO\n\x1b[31mfim')
                texto = self.conferir_sem_integracao(self.integrar_ate_o_fim()[1])
                self.assertIn(f'{corresponde}{esperado}\n', texto)
                self.assertEqual('Validação local: passou na foto da entrega' in texto, esperado == 'Sim')
                self.assertNotRegex(texto, '[\x1b\u202e]')

    def test_provedor_unico_que_chega_com_o_dialogo_aberto_nao_integra(self):
        self.entrega_falsa(marca={'reviewer': 'claude', 'independent': True}, marca_atual=True)
        def ligar():
            self.marcar_lista(self.unico())
            return QMessageBox.StandardButton.Yes
        dialogo, saidas = self.integrar_ate_o_fim(ligar)
        dialogo.assert_called_once()
        self.conferir_sem_integracao(saidas)

    def test_previa_que_falha_nao_deixa_a_entrega_de_outra_sessao(self):
        j = self.janela
        def modo_pela_lista():
            s = j.sessoes['projeto--um']
            j.sessoes = dict(j.sessoes, **{s.nome: janela.replace(s, aviso='provedor único: situação desconhecida')})
        casos = (('SHA inválido', dict(base_sha='x'), None, None),
                 ('SHA inválido no modo', dict(base_sha='x', provedor_unico=self.unico()), None, None),
                 ('saída que não é JSON', {}, lambda: (self.raiz / 'integracao.json').write_text('{'), None),
                 ('JSON aninhado demais', {}, lambda: (self.raiz / 'integracao.json').write_text('[' * 400000), None),
                 ('código de erro', {}, lambda: (self.raiz / 'integracao.json').unlink(), None),
                 ('modo pela lista depois do clique', dict(base_sha='x'), None, modo_pela_lista),
                 ('processo que não inicia', {}, self.comando.unlink, None))
        for nome, campos, estragar, depois in casos:
            with self.subTest(nome):
                j.entrega.setPlainText('Independência declarada na marca: Sim')
                self.entrega_falsa(**campos)
                if estragar:
                    estragar()
                durante = []
                iniciar = j.integracao.start
                def anotar():
                    durante.append(j.entrega.toPlainText())
                    iniciar()
                    if depois:
                        depois()
                with patch.object(j.integracao, 'start', side_effect=anotar):
                    dialogo, _ = self.integrar_ate_o_fim()
                dialogo.assert_not_called()
                self.assertEqual(durante, ['Consultando a entrega da sessão projeto--um.'])
                self.assertEqual(j.entrega.toPlainText(),
                                 'Não foi possível consultar a entrega da sessão projeto--um.')
                self.assertIn('Não foi possível', j.status.text())
                self.assertFalse((self.raiz / 'gui.json').exists())

    def test_falha_depois_da_previa_mantem_a_entrega_exibida(self):
        self.entrega_falsa(parecer='STATUS: APROVADO')
        with patch.object(self.janela, 'pasta_finalizacao', return_value=self.raiz / 'ausente' / 'acao'):
            _, saidas = self.integrar_ate_o_fim()
        self.assertEqual(saidas, [['--integracao-json', 'projeto--um']])
        self.assertIn('Não foi possível integrar pela interface', self.janela.status.text())
        self.assertTrue(self.janela.entrega.toPlainText().startswith('Sessão: projeto--um\nBase: ' + 'a' * 40))

    INICIAL = 'Use Conferir e integrar para consultar a entrega antes da confirmação.'

    def entrega_independente(self, resposta=QMessageBox.StandardButton.No):
        """Deixa na aba a entrega independente da sessão comum projeto--um."""
        self.entrega_falsa(marca={'reviewer': 'claude', 'independent': True}, marca_atual=True)
        self.integrar_ate_o_fim(resposta)
        texto = self.janela.entrega.toPlainText()
        self.assertTrue(texto.startswith('Sessão: projeto--um\nBase: '))
        self.assertIn('Independência declarada na marca: Sim', texto)
        return texto

    def test_entrega_de_outra_sessao_sai_ao_escolher_uma_do_modo(self):
        j = self.janela
        self.assertEqual(j.entrega.toPlainText(), self.INICIAL)
        texto = self.entrega_independente()
        self.assertEqual(j.entrega_de, 'projeto--um')
        # Sessão comum: trocar a seleção não mexe na aba.
        j.selecionar_nome('projeto--dois')
        self.assertEqual(j.entrega.toPlainText(), texto)
        # O aviso chega pela lista com a sessão já escolhida.
        lista = json.loads(self.lista.read_text())
        lista['sessoes'][1]['provedor_unico'] = self.unico()
        self.lista.write_text(json.dumps(lista))
        j.atualizar()
        self.esperar_consulta()
        self.assertEqual(j.selecionada(), 'projeto--dois')
        self.assertEqual(j.entrega.toPlainText(), self.INICIAL)
        self.assertIsNone(j.entrega_de)
        # O aviso já está na lista e a sessão é escolhida depois.
        j.selecionar_nome('projeto--um')
        self.assertEqual(self.entrega_independente(), texto)
        j.selecionar_nome('projeto--dois')
        self.assertEqual(j.entrega.toPlainText(), self.INICIAL)
        # O texto da própria sessão do modo fica entre atualizações.
        self.entrega_falsa(provedor_unico=self.unico())
        self.integrar_ate_o_fim()
        proprio = j.entrega.toPlainText()
        self.assertIn('Sessão: projeto--dois\n', proprio)
        j.atualizar()
        self.esperar_consulta()
        self.assertEqual(j.entrega.toPlainText(), proprio)

    def test_resultado_da_mescla_nao_some_com_sessao_do_modo_escolhida(self):
        j = self.janela
        lista = json.loads(self.lista.read_text())
        lista['sessoes'][1]['provedor_unico'] = self.unico()
        self.lista.write_text(json.dumps(lista))
        j.atualizar()
        self.esperar_consulta()
        self.entrega_falsa(marca={'reviewer': 'claude', 'independent': True}, marca_atual=True)
        fim = self.bin / 'jangada-agente-fim'
        fim.write_text('#!/bin/sh\nwhile [ ! -e "$(dirname "$0")/../seguir" ]; do sleep .02; done\necho base avançada\n')
        with patch.object(janela.QMessageBox, 'exec', return_value=QMessageBox.StandardButton.Yes):
            j.integrar.click()
            aguardar(lambda: j.integracao_etapa == 'mescla')
        j.selecionar_nome('projeto--dois')
        self.assertIn('Sessão: projeto--um', j.entrega.toPlainText())
        (self.raiz / 'seguir').touch()
        aguardar(lambda: j.integracao_etapa is None)
        self.esperar_consulta()
        j.atualizar()
        self.esperar_consulta()
        self.assertEqual(j.selecionada(), 'projeto--dois')
        texto = j.entrega.toPlainText()
        self.assertTrue(texto.startswith('Sessão: projeto--um\n'))
        self.assertIn('base avançada', texto)
        self.assertNotIn('Independência', texto)
        # O resultado continua entre trocas de seleção, até a próxima consulta.
        for nome in ('projeto--um', 'projeto--dois'):
            j.selecionar_nome(nome)
            self.assertEqual(j.entrega.toPlainText(), texto)

    def com_aviso(self, *nomes):
        """As sessões da janela, com o aviso do modo só nas de NOMES."""
        aviso = dados.aviso_provedor_unico(self.unico())
        return {s.nome: janela.replace(s, aviso=aviso if s.nome in nomes else '')
                for s in self.janela.sessoes.values()}

    def test_entrega_com_sessao_do_modo_selecionada_nunca_mostra_a_comum(self):
        """Tipo do texto x dono x momento x aviso, com projeto--um selecionada."""
        j = self.janela
        previa = dict(base_sha='a' * 40, candidate_sha='b' * 40, arquivos='+1 -0 a.py', parecer='STATUS: APROVADO',
                      validacao_local='passou', marca={'reviewer': 'claude', 'independent': True}, marca_atual=True)
        saida = type('Saida', (), dict(readAllStandardOutput=lambda _: 'base avançada\n'.encode(),
                                       readAllStandardError=lambda _: b''))()
        rotulo = 'Independência declarada na marca'
        proprio = 'Não houve revisão de outro provedor.'
        for tipo in ('neutro', 'comum', 'modo'):
            for dono in ('projeto--um', 'projeto--dois'):
                for momento in ('parado', 'diálogo aberto', 'mescla em curso', 'mescla encerrada'):
                    for chega in ('antes', 'depois'):
                        with self.subTest(tipo=tipo, dono=dono, momento=momento, aviso=chega):
                            vistos = []
                            def conferir(*_):
                                if chega == 'depois':
                                    if tipo == 'comum':
                                        self.assertIn(rotulo, j.entrega.toPlainText())
                                    j.mostrar(self.com_aviso('projeto--um'))
                                # Com o aviso antes, a aba é lida logo após a escrita, sem passar por selecionar.
                                self.assertEqual(j.selecionada(), 'projeto--um')
                                vistos.append(j.entrega.toPlainText())
                                return QMessageBox.StandardButton.No
                            j.integracao_etapa = None
                            j.mostrar(self.com_aviso(*['projeto--um'] * (chega == 'antes')))
                            j.selecionar_nome('projeto--um')
                            j.integracao_nome = dono
                            j.integracao_etapa = None if momento == 'parado' else 'previa'
                            dialogo = conferir if momento == 'diálogo aberto' else None
                            with patch.object(janela.QMessageBox, 'exec', side_effect=dialogo,
                                              return_value=QMessageBox.StandardButton.No):
                                if tipo == 'comum':
                                    j.confirmar_entrega(previa)
                                elif tipo == 'modo':
                                    j.mostrar_entrega_unica(dict(previa, provedor_unico=self.unico()))
                                else:
                                    j.previa_falhou()
                            if momento.startswith('mescla'):
                                j.integracao_etapa = 'mescla'
                                j.registrar_mescla('Integração em andamento.')
                            if momento == 'mescla encerrada':
                                with patch.object(j, 'integracao', saida), patch.object(j, 'atualizar'):
                                    j.integracao_fim(0, QProcess.ExitStatus.NormalExit)
                            if not vistos:
                                conferir()
                            j.integracao_etapa = None
                            texto = vistos[-1]
                            self.assertNotIn(rotulo, texto)
                            if tipo == 'modo' and dono == 'projeto--um':
                                self.assertTrue(texto.startswith(proprio))
                                continue
                            self.assertNotIn(proprio, texto)
                            if momento == 'mescla em curso':
                                self.assertEqual(texto, f'Sessão: {dono}\nIntegração em andamento.')
                            elif momento == 'mescla encerrada':
                                self.assertEqual(texto.rstrip(),
                                                 f'Sessão: {dono}\nResultado da integração\nbase avançada')
                            elif tipo == 'neutro':
                                self.assertEqual(texto, f'Não foi possível consultar a entrega da sessão {dono}.')
                            else:
                                self.assertEqual(texto, self.INICIAL)

    def test_previa_independente_cancelada_sai_quando_a_mesma_sessao_passa_ao_modo(self):
        j = self.janela
        texto = self.entrega_independente()
        j.atualizar()
        self.esperar_consulta()
        self.assertEqual(j.entrega.toPlainText(), texto)
        self.marcar_lista(self.unico())
        self.assertEqual(j.selecionada(), 'projeto--um')
        self.assertEqual(j.entrega.toPlainText(), self.INICIAL)

    def test_mescla_comum_acrescenta_o_resultado_a_entrega(self):
        texto = self.entrega_independente(QMessageBox.StandardButton.Yes)
        self.assertTrue((self.raiz / 'gui.json').exists())
        self.assertNotIn('Resultado da integração', texto)
        self.assertNotIn('Integração em andamento', texto)

    def test_mescla_que_nao_inicia_mantem_a_entrega_exibida(self):
        self.janela.integracao_nome = 'projeto--um'
        self.janela.integracao_etapa = 'mescla'
        self.janela.escrever_entrega('Entrega confirmada', 'comum', 'projeto--um')
        self.janela.integracao_erro(QProcess.ProcessError.FailedToStart)
        self.assertEqual(self.janela.entrega.toPlainText(), 'Entrega confirmada')

    def test_sessao_comum_integra_com_os_mesmos_argumentos(self):
        self.entrega_falsa(marca={'reviewer': 'claude', 'independent': True}, marca_atual=True,
                           parecer='STATUS: APROVADO', validacao_local='passou na foto da entrega')
        trava = str(self.janela.pasta_finalizacao('projeto--um').with_suffix('.trava'))
        self.assertEqual(self.janela.integrar.toolTip(),
                         'Integra as alterações ao projeto; a sessão permanece aberta. Atalho: Alt+I.')
        dialogo, saidas = self.integrar_ate_o_fim()
        dialogo.assert_called_once()
        argumentos = ['--integrar', '--confirmacao', 'a' * 40, 'b' * 40, 'projeto--um']
        self.assertEqual(saidas, [['--integracao-json', 'projeto--um'],
                                  ['-n', trava, str(self.bin / 'jangada-agente-fim'), *argumentos]])
        self.assertEqual(json.loads((self.raiz / 'gui.json').read_text()), argumentos)
        self.assertTrue(self.janela.entrega.toPlainText().startswith(
            f"Sessão: projeto--um\nBase: {'a' * 40}\nCandidato: {'b' * 40}\n\nArquivos e linhas (+/-)\n+2 -1 teste.py\n\n"
            f"Validação local: passou na foto da entrega\n{janela.NIVEL_VALIDACAO}\nRevisor da marca: claude\n"
            "Independência declarada na marca: Sim\nMarca corresponde aos SHA exibidos: Sim\n"
            'Base da aprovação: Sem marca\nCandidato aprovado: Sem marca\n\nParecer\nSTATUS: APROVADO'))

    def test_provedor_unico_integra_pelo_terminal_sem_confirmacao(self):
        self.marcar_lista(self.unico())
        with patch.object(QProcess, 'startDetached', return_value=(True, 123)), \
             patch.object(self.janela, 'preparar') as preparar:
            self.janela.finalizar(True)
        argumentos = preparar.call_args.args[1]
        self.assertEqual(argumentos[-3:], [str(self.bin / 'jangada-agente-fim'), '--integrar', 'projeto--um'])
        self.assertNotIn('--confirmacao', argumentos)
        self.assertEqual(self.janela.status.text(),
                         'Pedido para integrar projeto--um enviado ao terminal. Confira o resultado lá.')

    def test_operacional_nao_monta_integracao(self):
        import operacional
        with self.assertRaises(ValueError):
            operacional.comando(self.raiz, 'integrar', ['--confirmacao', 'a' * 40, 'b' * 40, 'projeto--um'], True)
        self.assertEqual(operacional.comando(self.raiz, 'encerrar', ['projeto--um'], True),
                         [str(self.bin / 'jangada-agente-fim'), 'projeto--um'])

    def test_botoes_acionam_a_tarefa_selecionada(self):
        self.assertTrue(self.janela.integrar.shortcut().isEmpty())
        atalhos = {(a.key().toString(), a.context()) for a in self.janela.findChildren(janela.QShortcut)}
        self.assertIn(('Alt+I', Qt.ShortcutContext.WidgetWithChildrenShortcut), atalhos)
        self.assertIn(('Ctrl+Shift+E', Qt.ShortcutContext.WidgetWithChildrenShortcut), atalhos)
        self.janela.selecionar_nome('projeto--dois')
        with patch.object(self.janela, 'solicitar_previa'), patch.object(QProcess, 'startDetached', return_value=(True, 123)), patch.object(self.janela, 'preparar') as preparar:
            self.janela.integrar_terminal.click()
            aguardar(lambda: preparar.call_count == 1)
            argumentos = preparar.call_args.args[1]
            self.assertEqual(preparar.call_args.args[2], 'jangada-terminal')
            self.assertEqual(argumentos[-3:], [str(self.bin / 'jangada-agente-fim'), '--integrar', 'projeto--dois'])
            pasta = self.janela.finalizando['projeto--dois']
            (pasta / 'inicio.json').unlink()
            pasta.rmdir()
            pasta.parent.rmdir()
            self.janela.conferir_finalizacoes()
            self.janela.encerrar.click()
            aguardar(lambda: preparar.call_count == 2)
            self.assertEqual(preparar.call_args.args[1][-2:], [str(self.bin / 'jangada-agente-fim'), 'projeto--dois'])
            self.assertEqual(preparar.call_count, 2)
            self.assertIn('Confira o resultado lá', self.janela.status.text())

    def test_finalizacao_bloqueada_sem_dados_e_na_simulacao(self):
        with patch.object(QProcess, 'startDetached') as iniciar:
            self.janela.falha('Erro')
            self.assertFalse(self.janela.integrar.isEnabled())
            self.assertFalse(self.janela.encerrar.isEnabled())
            self.janela.finalizar(True)
            self.janela.finalizar(False)
            self.janela.mostrar({})
            self.janela.finalizar(False)
            iniciar.assert_not_called()
            simulacao = Janela()
            try:
                simulacao.finalizar(True)
                simulacao.finalizar(False)
                self.assertIn('Nenhum comando', simulacao.status.text())
                iniciar.assert_not_called()
            finally:
                simulacao.close()

    def test_finalizacao_impede_pedidos_simultaneos_e_permite_nova_tentativa(self):
        with patch.object(QProcess, 'startDetached', return_value=(True, 123)) as iniciar:
            self.janela.finalizar(True)
            self.janela.finalizar(True)
            self.janela.finalizar(False)
            self.assertEqual(iniciar.call_count, 1)
            self.assertFalse(self.janela.integrar.isEnabled())
            self.assertFalse(self.janela.encerrar.isEnabled())
            pasta = self.janela.finalizando['projeto--um']
            (pasta / 'inicio.json').unlink()
            pasta.rmdir()
            pasta.parent.rmdir()
            self.janela.conferir_finalizacoes()
            self.assertTrue(self.janela.encerrar.isEnabled())
            self.janela.finalizar(False)
            self.assertEqual(iniciar.call_count, 2)

    def test_reabrir_central_preserva_bloqueio_da_acao(self):
        with patch.object(QProcess, 'startDetached', return_value=(True, 123)) as iniciar:
            self.janela.finalizar(True)
            self.janela.close()
            outra = Janela(True, self.raiz, self.estado)
            outra.timer.stop()
            try:
                aguardar(lambda: outra.consulta.state() == QProcess.ProcessState.NotRunning)
                self.assertFalse(outra.integrar.isEnabled())
                self.assertFalse(outra.encerrar.isEnabled())
                outra.finalizar(True)
                outra.finalizar(False)
                self.assertEqual(iniciar.call_count, 1)
            finally:
                outra.close()

    def test_terminal_morto_antes_da_acao_libera_nova_tentativa(self):
        with patch.object(QProcess, 'startDetached', return_value=(True, 123)):
            self.janela.finalizar(True)
        pasta = self.janela.finalizando['projeto--um']
        inicio = json.loads((pasta / 'inicio.json').read_text())
        inicio['criado'] -= 11
        (pasta / 'inicio.json').write_text(json.dumps(inicio))
        with patch.object(os, 'kill', side_effect=ProcessLookupError):
            self.janela.conferir_finalizacoes()
        self.assertFalse(pasta.exists())
        self.assertTrue(self.janela.encerrar.isEnabled())

    def test_terminal_desacoplado_nao_libera_acao_que_ja_comecou(self):
        with patch.object(QProcess, 'startDetached', return_value=(True, 123)):
            self.janela.finalizar(True)
        pasta = self.janela.finalizando['projeto--um']
        (pasta / 'pronta').touch()
        inicio = json.loads((pasta / 'inicio.json').read_text())
        inicio['criado'] -= 11
        (pasta / 'inicio.json').write_text(json.dumps(inicio))
        with patch.object(os, 'kill', side_effect=ProcessLookupError):
            self.janela.conferir_finalizacoes()
        self.assertTrue(pasta.exists())
        self.assertFalse(self.janela.encerrar.isEnabled())

    def test_runtime_invalido_bloqueia_acoes_sem_abortar_a_janela(self):
        with patch.dict(os.environ, {'XDG_RUNTIME_DIR': 'relativo'}), patch.object(QProcess, 'startDetached') as iniciar:
            self.janela.selecionar()
            self.assertFalse(self.janela.integrar.isEnabled())
            self.assertFalse(self.janela.encerrar.isEnabled())
            self.janela.finalizar(True)
            self.janela.finalizar(False)
            iniciar.assert_not_called()
            self.assertIn('Ações indisponíveis', self.janela.status.text())
        self.janela.selecionar()
        self.assertTrue(self.janela.integrar.isEnabled())

    def test_terminal_atrasado_nao_usa_pasta_da_nova_tentativa(self):
        with patch.object(QProcess, 'startDetached', return_value=(True, 123)), patch.object(self.janela, 'preparar') as preparar:
            self.janela.finalizar(True)
            argumentos = preparar.call_args.args[1]
        pasta = self.janela.finalizando['projeto--um']
        inicio = json.loads((pasta / 'inicio.json').read_text())
        inicio['criado'] -= 11
        (pasta / 'inicio.json').write_text(json.dumps(inicio))
        with patch.object(os, 'kill', side_effect=ProcessLookupError):
            self.janela.conferir_finalizacoes()
        with patch.object(QProcess, 'startDetached', return_value=(True, 123)):
            self.janela.finalizar(False)
        nova = self.janela.finalizando['projeto--um']
        self.assertNotEqual(nova, pasta)
        comando = self.bin / 'jangada-agente-fim'
        comando.write_text('#!/bin/sh\ntouch "' + str(self.raiz / 'executou-fim') + '"\n')
        comando.chmod(448)
        resultado = subprocess.run(argumentos[argumentos.index('-e') + 1:], input='\n', text=True, capture_output=True)
        self.assertNotEqual(resultado.returncode, 0)
        self.assertFalse((self.raiz / 'executou-fim').exists())
        self.assertTrue(nova.exists())

    def test_raiz_vazia_nao_bloqueia_a_sessao(self):
        raiz = self.janela.pasta_finalizacao('projeto--um')
        raiz.mkdir(mode=0o700)
        self.janela.selecionar()
        self.assertFalse(raiz.exists())
        self.assertTrue(self.janela.integrar.isEnabled())
        self.assertTrue(self.janela.encerrar.isEnabled())

    def test_falha_de_gravacao_remove_preparacao_incompleta(self):
        raiz = self.janela.pasta_finalizacao('projeto--um')
        with patch.object(Path, 'write_text', side_effect=OSError('disco cheio')), patch.object(QProcess, 'startDetached') as iniciar:
            self.janela.finalizar(True)
            iniciar.assert_not_called()
        self.assertFalse(raiz.exists())
        self.assertIn('disco cheio', self.janela.status.text())
        self.janela.selecionar()
        self.assertTrue(self.janela.integrar.isEnabled())

    def test_falha_ao_criar_tentativa_remove_raiz_sem_tocar_acao_existente(self):
        raiz = self.janela.pasta_finalizacao('projeto--um')
        mkdir_original = Path.mkdir
        def criar(pasta, *args, **kwargs):
            if pasta.parent == raiz:
                raise OSError('quota excedida')
            return mkdir_original(pasta, *args, **kwargs)
        with patch.object(Path, 'mkdir', criar), patch.object(QProcess, 'startDetached') as iniciar:
            self.janela.finalizar(False)
            iniciar.assert_not_called()
        self.assertFalse(raiz.exists())
        self.janela.selecionar()
        self.assertTrue(self.janela.encerrar.isEnabled())

    def test_aviso_de_runtime_nao_sobrescreve_erro_de_consulta(self):
        with patch.dict(os.environ, {'XDG_RUNTIME_DIR': 'relativo'}):
            self.janela.selecionar()
            self.janela.status.setText('Erro de consulta mais recente')
            self.janela.selecionar()
            self.assertEqual(self.janela.status.text(), 'Erro de consulta mais recente')
        self.janela.selecionar()
        with patch.dict(os.environ, {'XDG_RUNTIME_DIR': 'relativo'}):
            self.janela.selecionar()
            self.assertIn('Ações indisponíveis', self.janela.status.text())

    def test_registros_ambiguos_preservam_bloqueio_de_seguranca(self):
        raiz = self.janela.pasta_finalizacao('projeto--um')
        (raiz / 'primeira').mkdir(mode=0o700, parents=True)
        (raiz / 'segunda').mkdir(mode=0o700)
        self.janela.selecionar()
        with patch.object(QProcess, 'startDetached') as iniciar:
            self.janela.finalizar(True)
            iniciar.assert_not_called()
        self.assertFalse(self.janela.integrar.isEnabled())
        self.assertTrue((raiz / 'primeira').exists())
        self.assertTrue((raiz / 'segunda').exists())

    def test_trava_de_execucao_impede_segunda_acao_no_terminal(self):
        with patch.object(QProcess, 'startDetached', return_value=(True, 123)), patch.object(self.janela, 'preparar') as preparar:
            self.janela.finalizar(True)
            argumentos = preparar.call_args.args[1]
        trava = Path(argumentos[argumentos.index('jangada-tarefas') + 2])
        comando = self.bin / 'jangada-agente-fim'
        comando.write_text('#!/bin/sh\ntouch "' + str(self.raiz / 'executou-fim') + '"\n')
        comando.chmod(448)
        with trava.open('w') as arquivo:
            fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
            resultado = subprocess.run(argumentos[argumentos.index('-e') + 1:], input='\n', text=True, capture_output=True)
        self.assertEqual(resultado.returncode, 75)
        self.assertIn('Outra ação', resultado.stdout)
        self.assertFalse((self.raiz / 'executou-fim').exists())
        self.janela.conferir_finalizacoes()
        self.assertTrue(self.janela.integrar.isEnabled())

    def test_finalizacao_recusa_nome_interpretavel_como_opcao(self):
        from dataclasses import replace
        s = self.janela.sessoes['projeto--um']
        self.janela.mostrar({'--sem-revisao': replace(s, nome='--sem-revisao')})
        self.janela.selecionar_nome('--sem-revisao')
        with patch.object(QProcess, 'startDetached') as iniciar:
            self.janela.finalizar(True)
            self.janela.finalizar(False)
            iniciar.assert_not_called()

    def test_finalizacao_bloqueada_durante_abertura(self):
        with patch.object(self.janela.acao, 'state', return_value=QProcess.ProcessState.Running), patch.object(QProcess, 'startDetached') as iniciar:
            self.janela.selecionar()
            self.assertFalse(self.janela.integrar.isEnabled())
            self.assertFalse(self.janela.encerrar.isEnabled())
            self.janela.finalizar(True)
            self.janela.finalizar(False)
            iniciar.assert_not_called()

    def test_falha_na_abertura_do_terminal_nao_anuncia_encerramento(self):
        with patch.object(QProcess, 'startDetached', return_value=(False, 0)):
            self.janela.finalizar(True)
            self.assertIn('Não foi possível', self.janela.status.text())
            self.assertIn('projeto--um', self.janela.sessoes)

    def test_ctrl_x_no_pedido_nao_encerra_sessao(self):
        self.janela.show()
        self.janela.nova_tarefa()
        formulario = self.janela.formulario
        formulario.activateWindow()
        formulario.pedido.setFocus()
        formulario.pedido.setPlainText('Pedido para recortar')
        formulario.pedido.selectAll()
        APP.processEvents()
        with patch.object(QProcess, 'startDetached') as iniciar:
            QTest.keyClick(formulario.pedido, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
            self.assertEqual(formulario.pedido.toPlainText(), '')
            iniciar.assert_not_called()
        formulario.close()

    def test_terminal_preserva_argumentos_confirmacao_e_resultado(self):
        with patch.object(QProcess, 'startDetached', return_value=(True, 123)), patch.object(self.janela, 'preparar') as preparar:
            self.janela.finalizar(True)
            argumentos = preparar.call_args.args[1]
        inicio = argumentos.index('-e') + 1
        comando = self.bin / 'jangada-agente-fim'
        comando.write_text('#!/usr/bin/env python3\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\nresposta = input("Confirmar? ")\nsys.exit(7 if resposta == "n" else 0)\n')
        comando.chmod(448)
        resultado = subprocess.run(argumentos[inicio:], input='n\n\n', text=True, capture_output=True)
        self.assertEqual(resultado.returncode, 7)
        self.assertIn('["--integrar", "projeto--um"]', resultado.stdout)
        self.assertIn('Confirmar?', resultado.stdout)
        self.janela.conferir_finalizacoes()
        self.assertFalse(self.janela.finalizando)
        self.assertTrue(self.janela.encerrar.isEnabled())

    def test_foco_argumentos_separados(self):
        self.janela.focar()
        aguardar(lambda: self.janela.acao.state() == QProcess.ProcessState.NotRunning)
        self.assertEqual(json.loads((self.raiz / 'acao.json').read_text()), ['--focar', 'projeto--um'])

    def test_erro_preserva_selecao_e_historico_sem_permitir_acao(self):
        self.janela.selecionar_nome('projeto--dois')
        historico = self.janela.linha_tempo.toPlainText()
        (self.raiz / 'falhar').touch()
        self.janela.atualizar()
        self.esperar_consulta()
        self.assertEqual(self.janela.selecionada(), 'projeto--dois')
        self.assertEqual(self.janela.linha_tempo.toPlainText(), historico)
        self.assertFalse(self.janela.abrir.isEnabled())
        self.assertIn('Erro de consulta simulado', self.janela.status.text())
        self.janela.selecionar()
        self.assertFalse(self.janela.abrir.isEnabled())
        with patch.object(self.janela.acao, 'start') as abrir:
            self.janela.focar()
            abrir.assert_not_called()
        (self.raiz / 'falhar').unlink()
        self.janela.atualizar()
        self.esperar_consulta()
        self.assertEqual(self.janela.selecionada(), 'projeto--dois')
        self.assertEqual(self.janela.linha_tempo.toPlainText(), historico)
        self.assertTrue(self.janela.abrir.isEnabled())

    def test_opcoes_avancadas_preservam_controles_explicitos(self):
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.perfis.state() == QProcess.ProcessState.NotRunning)
        form.projeto.setText(str(self.raiz))
        form.pedido.setPlainText('Aplicar controles explícitos')
        form.revisor.setCurrentText('agy')
        form.seguranca.setCurrentIndex(1)
        form.delegacao.setCurrentText('local')
        with patch.object(QProcess, 'startDetached', return_value=(True, 123)), patch.object(self.janela, 'preparar') as preparar:
            form.criar()
            aguardar(lambda: not form.conferindo)
        args = preparar.call_args.args[1]
        self.assertEqual(args[-5:], ['--revisor', 'agy', '--sem-isolar', '--delegacao', 'local'])

    def test_modo_recomendado_e_opcoes_recolhidas(self):
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.perfis.state() == QProcess.ProcessState.NotRunning)
        self.assertEqual(form.modo.currentText(), 'Recomendado')
        self.assertTrue(form.opcoes.isHidden())
        self.assertEqual(form.recomendado, 'claude')
        form.avancadas.click()
        self.assertFalse(form.opcoes.isHidden())
        form.agente.setCurrentText('codex')
        self.assertEqual(form.modo.currentText(), 'Personalizado')
        form.avancadas.click()
        self.assertTrue(form.opcoes.isHidden())
        self.assertEqual(form.agente.currentText(), 'codex')

    def test_nova_tarefa_sugere_raiz_em_vez_de_worktree(self):
        registro = self.raiz / 'apresentacao.json'
        dados = json.loads(registro.read_text())
        dados['raiz'] = str(self.raiz / 'original')
        registro.write_text(json.dumps(dados))
        self.janela.atualizar()
        self.esperar_consulta()
        self.janela.nova_tarefa()
        self.assertEqual(self.janela.formulario.projeto.text(), dados['raiz'])
        sem_raiz = ler_lista(carga('ativo\tsem-raiz\t/tmp/worktree\t\t\tTarefa\n'))
        self.assertEqual(sem_raiz['sem-raiz'].raiz, '/tmp/worktree')

    def test_observador_publico_avisa_troca_atomica_fora_da_estrutura_de_estado(self):
        self.assertEqual(self.janela.timer.interval(), 30000)
        registro = self.observados / 'aviso.json'
        registro.write_text('{}')
        self.janela.observar_estado()
        aguardar(lambda: str(self.observados) in self.janela.observador.directories())
        dados = json.loads((self.raiz / 'apresentacao.json').read_text())
        dados['mensagem'] = 'Aviso recebido por evento'
        novo = registro.with_suffix('.tmp')
        (self.raiz / 'apresentacao.json').write_text(json.dumps(dados))
        novo.write_text('{}')
        novo.replace(registro)
        aguardar(lambda: 'Aviso recebido por evento' in self.janela.ultima_atividade.text())
        dados['mensagem'] = 'Segunda substituição'
        (self.raiz / 'apresentacao.json').write_text(json.dumps(dados))
        novo.write_text('{}')
        novo.replace(registro)
        aguardar(lambda: 'Segunda substituição' in self.janela.ultima_atividade.text())

    def test_falha_da_observacao_mantem_dados_e_reserva_periodica(self):
        (self.raiz / 'falhar_observacao').touch()
        anterior = dict(self.janela.sessoes)
        self.janela.observar_estado()
        aguardar(lambda: self.janela.consulta_observacao.state() == QProcess.ProcessState.NotRunning)
        self.assertEqual(self.janela.sessoes, anterior)
        self.assertEqual(self.janela.timer.interval(), 30000)
        self.assertIn('Atualização periódica mantida', self.janela.status.text())
        self.janela.atualizar()
        self.esperar_consulta()
        self.assertIn('Falha de observação simulada', self.janela.status.text())
        (self.raiz / 'falhar_observacao').unlink()
        self.janela.atualizar()
        self.esperar_consulta()
        self.assertNotIn('Falha de observação simulada', self.janela.status.text())

    def test_timeout_e_limite_de_saida_da_observacao(self):
        original = self.comando.read_text()
        self.janela.observacao_limite.setInterval(30)
        lento = original.replace("    print(json.dumps({'versao': 1, 'caminhos': [",
                                "    import time\n    time.sleep(3)\n    print(json.dumps({'versao': 1, 'caminhos': [", 1)
        self.comando.write_text(lento)
        self.janela.observar_estado()
        aguardar(lambda: self.janela.consulta_observacao.state() == QProcess.ProcessState.NotRunning)
        self.assertIn('Tempo da consulta', self.janela.observacao_falha)
        grande = original.replace("    print(json.dumps({'versao': 1, 'caminhos': [",
                                  "    sys.stdout.write('x' * (1024 * 1024 + 1))\n    sys.exit(0)\n    print(json.dumps({'versao': 1, 'caminhos': [", 1)
        self.comando.write_text(grande)
        self.janela.observacao_limite.setInterval(1000)
        self.janela.observar_estado()
        aguardar(lambda: self.janela.consulta_observacao.state() == QProcess.ProcessState.NotRunning)
        self.assertIn('excedeu o limite', self.janela.observacao_falha)
        self.comando.write_text(original)

    def test_failed_to_start_da_consulta_de_observacao_e_persistente(self):
        with patch.object(self.janela, 'preparar',
                          side_effect=lambda processo, argumentos: processo.setProgram('/caminho/inexistente')):
            self.janela.observar_estado()
            aguardar(lambda: 'Não foi possível iniciar a consulta' in self.janela.status.text())
        self.assertIn('Atualização periódica mantida', self.janela.status.text())

    def test_recusa_parcial_de_addpaths_preserva_caminhos_anteriores(self):
        caminhos_anteriores = set(self.janela.observador.directories() + self.janela.observador.files())
        aceito = self.observados / 'novo-aceito.json'
        recusado = str(self.observados / 'novo-recusado.json')
        aceito.write_text('{}')
        self.janela.observacao_saida = bytearray(json.dumps({'versao': 1, 'caminhos':
            sorted(caminhos_anteriores | {str(aceito), recusado})}).encode())
        adicionar_caminhos = self.janela.observador.addPaths

        def aceitar_parte(caminhos):
            adicionar_caminhos([caminho for caminho in caminhos if caminho != recusado])
            return [recusado]

        with patch.object(self.janela, 'observacao_ler'):
            with patch.object(self.janela.observador, 'addPaths', side_effect=aceitar_parte):
                self.janela.observacao_fim(0, QProcess.ExitStatus.NormalExit)
        caminhos_atuais = set(self.janela.observador.directories() + self.janela.observador.files())
        self.assertTrue(caminhos_anteriores <= caminhos_atuais)
        self.assertIn(str(aceito), caminhos_atuais)
        self.assertNotIn(recusado, caminhos_atuais)
        self.assertIn('nova consulta agendada', self.janela.observacao_falha)
        self.janela.observacao_repetir.setInterval(20)
        iniciou = []
        self.janela.consulta_observacao.started.connect(lambda: iniciou.append(True))
        aguardar(lambda: iniciou and
                 self.janela.consulta_observacao.state() == QProcess.ProcessState.NotRunning)
        self.assertFalse(self.janela.observacao_falha)

    def test_criacao_de_projeto_observado_atualiza_dados(self):
        pasta_projeto = self.observados / 'projeto-novo'
        self.janela.observar_estado()
        aguardar(lambda: str(self.observados) in self.janela.observador.directories())
        dados = json.loads(self.lista.read_text())
        dados['sessoes'].append(json.loads(carga(
            'aguardando\tprojeto--novo\t/tmp/novo\thoje\tagente/novo\tNova tarefa\n'))['sessoes'][0])
        self.lista.write_text(json.dumps(dados))
        pasta_projeto.mkdir()
        self.janela.observador.directoryChanged.emit(str(self.observados))
        aguardar(lambda: 'projeto--novo' in self.janela.sessoes)
        pasta_projeto.rmdir()

    def test_eventos_continuos_respeitam_prazo_maximo(self):
        inicio = time.monotonic()
        self.assertEqual(self.janela.evento_estado.interval(), 200)
        self.assertEqual(self.janela.limite_evento.interval(), 1000)
        self.janela.evento_estado.setInterval(80)
        self.janela.limite_evento.setInterval(250)
        pulsos = QTimer()
        pulsos.setInterval(30)
        pulsos.timeout.connect(self.janela.mudanca_estado)
        pulsos.start()
        try:
            aguardar(lambda: self.janela.consulta.state() != QProcess.ProcessState.NotRunning)
        finally:
            pulsos.stop()
            pulsos.deleteLater()
        duracao = time.monotonic() - inicio
        self.assertNotEqual(self.janela.consulta.state(), QProcess.ProcessState.NotRunning)
        self.assertGreaterEqual(duracao, 0.2)
        self.assertLess(duracao, 0.8)

    def test_abertura_real_inicia_consulta_de_observacao(self):
        chamadas = []
        iniciar_original = Janela.iniciar

        def iniciar_registrando(janela_aberta, processo, argumentos):
            if processo is janela_aberta.consulta_observacao:
                chamadas.append(argumentos)
            return iniciar_original(janela_aberta, processo, argumentos)

        with patch.object(Janela, 'iniciar', iniciar_registrando):
            aberta = Janela(True, self.raiz, self.estado)
        try:
            aguardar(lambda: aberta.consulta_observacao.state() == QProcess.ProcessState.NotRunning)
            self.assertEqual(chamadas, [['--observacao-json']])
        finally:
            aberta.close()

    def test_pedido_de_observacao_durante_consulta_reinicia_ao_fim(self):
        original = self.comando.read_text()
        lento = original.replace("    print(json.dumps({'versao': 1, 'caminhos': [",
                                "    import time\n    time.sleep(0.2)\n    print(json.dumps({'versao': 1, 'caminhos': [", 1)
        self.comando.write_text(lento)
        chamadas = []
        self.janela.consulta_observacao.started.connect(lambda: chamadas.append(True))
        self.janela.observar_estado()
        self.janela.observar_estado()
        aguardar(lambda: len(chamadas) == 2 and
                 self.janela.consulta_observacao.state() == QProcess.ProcessState.NotRunning)
        self.comando.write_text(original)

    def test_timer_atualiza_sem_intervencao(self):
        self.lista.write_text(self.lista.read_text().replace('aguardando', 'concluido'))
        # Reduz o intervalo só neste teste.
        self.janela.timer.setInterval(30)
        self.janela.timer.start()
        try:
            aguardar(lambda: self.janela.sessoes.get('projeto--um') and
                     self.janela.sessoes['projeto--um'].estado == 'concluido')
            self.assertIn('Pronto para conferir', self.janela.situacao.text())
        finally:
            self.janela.timer.stop()

    def test_atualizacao_sem_mudanca_de_ordem_preserva_itens_e_grupos(self):
        grupo = self.janela.lista.topLevelItem(0)
        item = self.janela.lista.topLevelItem(1).child(0)
        grupo.setExpanded(False)
        self.lista.write_text(self.lista.read_text().replace('Tarefa dois', 'Tarefa renomeada'))
        self.janela.atualizar()
        aguardar(lambda: self.janela.itens['projeto--dois'].text(0) == 'Tarefa renomeada')
        self.assertIs(self.janela.lista.topLevelItem(1).child(0), item)
        self.assertFalse(grupo.isExpanded())
        self.lista.write_text(self.lista.read_text().replace('trabalhando', 'interrompido'))
        self.janela.atualizar()
        aguardar(lambda: self.janela.lista.topLevelItemCount() == 2
                 and self.janela.lista.topLevelItem(1).text(0) == 'Interrompidas · 1')
        self.assertFalse(self.janela.lista.topLevelItem(0).isExpanded())
        self.assertTrue(self.janela.lista.topLevelItem(1).isExpanded())

    def test_lista_vazia(self):
        self.lista.write_text('')
        self.janela.atualizar()
        self.esperar_consulta()
        self.assertFalse(self.janela.sessoes)
        self.assertFalse(self.janela.abrir.isEnabled())

    def test_comando_ausente(self):
        self.comando.unlink()
        self.janela.atualizar()
        self.esperar_consulta()
        self.assertTrue(self.janela.sessoes)
        self.assertFalse(self.janela.abrir.isEnabled())
        self.assertIn('Confira o caminho', self.janela.status.text())

    def test_detalhe_mostra_coordenador_autor_e_revisor(self):
        # Registro antigo, sem os campos: o coordenador é o dono.
        detalhe = self.janela.detalhes.toPlainText()
        self.assertIn('Coordenador: dono\nAutor: codex\nRevisor: Não informado\n', detalhe)
        (self.raiz / 'apresentacao.json').write_text(json.dumps(
            {'agente': 'codex', 'coordenador': 'claude', 'revisor': 'agy', 'raiz': '/tmp/projeto'}))
        self.janela.atualizar()
        self.esperar_consulta()
        sessao = self.janela.sessoes['projeto--um']
        self.assertEqual((sessao.coordenador, sessao.agente, sessao.revisor), ('claude', 'codex', 'agy'))
        self.janela.atualizar()
        self.esperar_consulta()
        self.assertIn('Coordenador: claude\nAutor: codex\nRevisor: agy\n', self.janela.detalhes.toPlainText())

    ATE_UNICO = 1782500400

    def prazo_unico(self):
        return datetime.fromtimestamp(self.ATE_UNICO).strftime('%d/%m/%Y %H:%M')

    def unico(self, **campos):
        return dict(dict(provedor='agy', ate=self.ATE_UNICO, vale=True, motivo=''), **campos)

    def marcar_lista(self, situacao):
        """Põe provedor_unico só na sessão projeto--um da lista falsa e reconsulta."""
        lista = json.loads(self.lista.read_text())
        lista['sessoes'][0]['provedor_unico'] = situacao
        self.lista.write_text(json.dumps(lista))
        self.janela.atualizar()
        self.esperar_consulta()

    def test_aviso_de_provedor_unico_em_cada_situacao(self):
        desconhecida = 'provedor único: situação desconhecida'
        aviso = dados.aviso_provedor_unico
        self.assertEqual(aviso(self.unico()), f'provedor único (agy) até {self.prazo_unico()}')
        self.assertEqual(aviso(self.unico(vale=False, motivo='o prazo venceu')),
                         'provedor único: não vale mais (o prazo venceu)')
        self.assertEqual(aviso(dict(provedor=None, ate=None, vale=None, motivo='cópia ilegível')), desconhecida)
        for ate in (True, -1, 253402300800, 10 ** 30, 1.5, float(self.ATE_UNICO), str(self.ATE_UNICO), None):
            with self.subTest(ate=ate):
                self.assertEqual(aviso(self.unico(ate=ate)), desconhecida)
        self.assertIn('até ', aviso(self.unico(ate=0)))
        with patch('dados.datetime') as relogio:
            for erro in (ValueError, OverflowError, OSError):
                relogio.fromtimestamp.side_effect = erro
                self.assertEqual(aviso(self.unico()), desconhecida)
        for torto in (None, True, 'agy', 3, [], {}, self.unico(vale=1), self.unico(vale='true'),
                      self.unico(provedor=None), self.unico(provedor='\x1b\u202e'),
                      self.unico(vale=False, motivo=''), self.unico(vale=False, motivo=['x'])):
            with self.subTest(torto=torto):
                self.assertEqual(aviso(torto), desconhecida)
        longo = aviso(self.unico(vale=False, motivo='a\x1b[31m\nb\u202ec\u2028d\ud800' + 'x' * 500))
        motivo = longo.removeprefix('provedor único: não vale mais (').removesuffix(')')
        self.assertEqual(len(motivo), 200)
        self.assertTrue(motivo.startswith('a [31m b c d x'))
        self.assertEqual(len(longo.splitlines()), 1)

    def test_provedor_unico_na_lista_no_detalhe_e_na_barra(self):
        j = self.janela
        item = j.itens['projeto--um']
        antes = (item.text(0), item.data(0, janela.PAPEL_LINHA2), item.data(0, janela.PAPEL_AVISO),
                 item.parent().text(0), item.data(0, Qt.ItemDataRole.AccessibleDescriptionRole),
                 item.toolTip(0), j.situacao.text(), j.detalhes.toPlainText())
        self.assertNotIn('provedor único', ' '.join(antes))
        args = Namespace(real=True, jangada=self.raiz, estado=self.estado)
        barra_antes = barra(args)['tooltip']
        casos = ((self.unico(), f'provedor único (agy) até {self.prazo_unico()}'),
                 (self.unico(vale=False, motivo='<b>desligado</b>\ne religado'),
                  'provedor único: não vale mais (<b>desligado</b> e religado)'),
                 (self.unico(vale=None), 'provedor único: situação desconhecida'),
                 ('torto', 'provedor único: situação desconhecida'), (None, 'provedor único: situação desconhecida'))
        for situacao, aviso in casos:
            with self.subTest(situacao=situacao):
                self.marcar_lista(situacao)
                item = j.itens['projeto--um']
                self.assertEqual(j.sessoes['projeto--um'].aviso, aviso)
                self.assertEqual(item.text(0), antes[0])
                self.assertEqual(item.data(0, janela.PAPEL_LINHA2), antes[1])
                self.assertEqual(item.data(0, janela.PAPEL_AVISO), aviso)
                self.assertEqual(item.parent().text(0), antes[3])
                self.assertEqual(item.data(0, Qt.ItemDataRole.AccessibleDescriptionRole), f'{antes[1]} · {aviso}')
                self.assertIn(janela.html.escape(aviso), item.toolTip(0))
                self.assertNotIn('<b>desligado', item.toolTip(0))
                self.assertEqual(j.situacao.text(), f'{antes[6]}\n{aviso}')
                self.assertIn(f'\nAviso: {aviso}\nProjeto: ', j.detalhes.toPlainText())
                self.assertEqual(j.sessoes['projeto--dois'].aviso, '')
                outro = j.itens['projeto--dois']
                self.assertEqual(outro.data(0, janela.PAPEL_AVISO), '')
                self.assertNotIn('provedor único',
                                 outro.text(0) + (outro.data(0, Qt.ItemDataRole.AccessibleDescriptionRole) or '')
                                 + outro.toolTip(0))
                dica = barra(args)['tooltip'].splitlines()
                self.assertEqual(len(dica), len(barra_antes.splitlines()))
                self.assertEqual(sum(janela.html.escape(aviso) in linha for linha in dica), 1)
        lista = json.loads(self.lista.read_text())
        del lista['sessoes'][0]['provedor_unico']
        self.lista.write_text(json.dumps(lista))
        j.atualizar()
        self.esperar_consulta()
        item = j.itens['projeto--um']
        self.assertEqual((item.text(0), item.data(0, janela.PAPEL_LINHA2), item.data(0, janela.PAPEL_AVISO),
                          item.parent().text(0), item.data(0, Qt.ItemDataRole.AccessibleDescriptionRole),
                          item.toolTip(0), j.situacao.text(), j.detalhes.toPlainText()), antes)
        self.assertEqual(barra(args)['tooltip'], barra_antes)

    def test_provedor_unico_com_titulo_longo_desenha_aviso_integral_sem_corte(self):
        from PyQt6.QtGui import QFontMetrics
        from PyQt6.QtWidgets import QStyleOptionViewItem
        from visual.fichas import ESTADOS, contraste
        j = self.janela
        titulo_longo = ('Ajustar toda a validação da entrega com título extenso que excede uma linha ' * 2).strip()
        motivo = 'motivo detalhado do modo provedor único para conferir quebra integral em várias linhas sem corte'
        aviso = f'provedor único: não vale mais ({motivo})'
        (self.raiz / 'apresentacao.json').write_text(json.dumps({'tarefa': titulo_longo, 'raiz': '/tmp/projeto'}))
        self.marcar_lista(self.unico(vale=False, motivo=motivo))
        j.show()
        item_aviso = j.itens['projeto--um']
        item_comum = j.itens['projeto--dois']
        delegado = j.lista.itemDelegate()
        metrica1 = QFontMetrics(j.lista.font())
        metrica2 = QFontMetrics(delegado.menor(j.lista.font()))

        def conferir_item(item, modo='dark', exigir_ultima_linha=False):
            indice = j.lista.indexFromItem(item, 0)
            rect = j.lista.visualItemRect(item)
            largura_real = rect.width() - 18
            self.assertEqual(delegado.largura_texto(QStyleOptionViewItem(), indice), largura_real)
            caixa = metrica2.boundingRect(0, 0, largura_real, 10000, delegado.FLAGS_AVISO, aviso)
            minimo = 2 * delegado.MARGEM + metrica1.lineSpacing() + 2 + metrica2.lineSpacing() + 3 + caixa.height()
            self.assertEqual(rect.height(), minimo)
            if exigir_ultima_linha:
                cor_aviso = ESTADOS[modo]['Bloqueada']
                fundo = (aparencia.cores_interacao(j.fichas[modo], modo)['selecionado']
                         if item.isSelected() else j.fichas[modo]['superficie'])
                escala = j.lista.viewport().devicePixelRatioF()
                imagem = j.lista.viewport().grab().toImage()
                y_aviso = rect.top() + delegado.MARGEM + metrica1.lineSpacing() + 2 + metrica2.lineSpacing() + 3
                y_fim = rect.bottom() - delegado.MARGEM
                y_ultima = max(y_aviso, y_fim - metrica2.lineSpacing())
                x_ini, x_fim = round((rect.left() + 10) * escala), round((rect.right() - 8) * escala)
                achou_cor = any(
                    imagem.pixelColor(px, py).name() == cor_aviso
                    for px in range(x_ini, x_fim)
                    for py in range(round(y_aviso * escala), round(y_fim * escala)))
                achou_ultima = any(
                    imagem.pixelColor(px, py).name() != fundo
                    for px in range(x_ini, x_fim)
                    for py in range(round(y_ultima * escala), round(y_fim * escala)))
                self.assertTrue(achou_cor)
                self.assertTrue(achou_ultima)
            return rect

        for largura, altura in ((1200, 780), (700, 460)):
            for indice_modo, modo in enumerate(('dark', 'light')):
                with self.subTest(largura=largura, modo=modo):
                    j.resize(largura, altura)
                    j.modo.setCurrentIndex(indice_modo)
                    j.exibir_detalhe(False)
                    j.lista.setCurrentItem(item_aviso)
                    assentar()
                    self.assertEqual(item_aviso.text(0), titulo_longo)
                    self.assertEqual(item_aviso.data(0, janela.PAPEL_AVISO), aviso)
                    self.assertIn(aviso, item_aviso.data(0, Qt.ItemDataRole.AccessibleDescriptionRole))
                    rect_aviso = conferir_item(item_aviso, modo, exigir_ultima_linha=True)
                    rect_comum = j.lista.visualItemRect(item_comum)
                    self.assertGreater(rect_aviso.height(), rect_comum.height())
                    cor_aviso = ESTADOS[modo]['Bloqueada']
                    cores = j.fichas[modo]
                    fundo_sel = aparencia.cores_interacao(cores, modo)['selecionado']
                    for fundo in (cores['superficie'], cores['superficie_elevada'], fundo_sel):
                        self.assertGreaterEqual(contraste(cor_aviso, fundo), 4.5)

        # Variação pixel a pixel em faixa de 70 px: largura_texto e altura acompanham visualItemRect sem corte.
        j.modo.setCurrentIndex(0)
        for largura in range(700, 770):
            j.resize(largura, 460)
            j.exibir_detalhe(False)
            assentar()
            conferir_item(item_aviso)

        # Com barra de rolagem vertical visível: largura_texto desconta a barra e pinta a última linha sem corte.
        base = j.sessoes['projeto--um']
        lote = {'projeto--um': base}
        for n in range(25):
            nome = f'projeto--extra{n}'
            lote[nome] = janela.replace(base, nome=nome, estado='trabalhando', tarefa=f'Tarefa {n}', aviso='')
        j.mostrar(lote)
        j.resize(700, 460)
        j.exibir_detalhe(False)
        assentar()
        self.assertTrue(j.lista.verticalScrollBar().isVisible())
        conferir_item(j.itens['projeto--um'], 'dark', exigir_ultima_linha=True)

    def test_status_rodape_com_erro_longo_em_700x460_nao_comprime_abas(self):
        j = self.janela
        j.resize(700, 460)
        j.show()
        assentar()
        altura_centrais_antes = j.centrais.height()
        detalhe = '<b>erro & <script></b> ' + ('x' * 480)
        self.comando.write_text(f"#!/usr/bin/env python3\nimport sys\nsys.stderr.write({detalhe!r})\nsys.exit(1)\n")
        j.atualizar()
        self.esperar_consulta()
        assentar()
        self.assertIn(detalhe[:450], j.status.text())
        self.assertEqual(j.status.accessibleDescription(), j.status.text())
        visivel = j.status.texto_visivel()
        self.assertTrue(visivel.endswith('…'))
        self.assertLessEqual(j.status.fontMetrics().horizontalAdvance(visivel), j.status.contentsRect().width())
        self.assertIn('&lt;script&gt;', j.status.toolTip())
        self.assertNotIn('<script>', j.status.toolTip())
        documento = QTextDocument()
        documento.setHtml(j.status.toolTip())
        self.assertEqual(documento.toPlainText(), j.status.text())
        self.assertLessEqual(j.status.height(), j.status.fontMetrics().lineSpacing() + 12)
        self.assertEqual(j.centrais.height(), altura_centrais_antes)
        self.assertGreaterEqual(j.centrais.height(), 340)
        self.assertGreaterEqual(j.faixa_cotas.width(), 200)

    def test_painel_direito_topo_caixa_destaque_e_estados(self):
        from visual.fichas import ESTADOS, contraste
        j = self.janela
        j.show()
        self.assertEqual(j.layout_detalhes.indexOf(j.nome), 0)
        self.assertEqual(j.layout_detalhes.indexOf(j.situacao), 1)
        self.assertEqual(j.layout_detalhes.indexOf(j.ultima_atividade), 2)
        self.assertEqual(j.layout_detalhes.indexOf(j.abas), 3)
        self.assertEqual(j.situacao.textFormat(), Qt.TextFormat.PlainText)
        self.assertEqual(j.ultima_atividade.textFormat(), Qt.TextFormat.PlainText)
        self.assertEqual(j.aviso_acoes.textFormat(), Qt.TextFormat.PlainText)
        base = j.sessoes['projeto--um']
        casos = (
            ('aguardando', 'Precisa da sua resposta', 'Confira o pedido no terminal.', 'Responder no terminal', False),
            ('interrompido', 'Interrompida', 'A tarefa pode ser retomada pelo terminal.', 'Retomar no terminal', False),
            ('trabalhando', 'Em execução', 'Acompanhando a atividade do agente.', 'Abrir terminal', False),
            ('concluido', 'Pronto para conferir', 'Confira o resultado na conversa; a tarefa pode continuar.', 'Abrir terminal', True),
        )
        for estado, rotulo, orientacao, texto_abrir, usa_integrar in casos:
            with self.subTest(estado=estado):
                j.mostrar({'t': janela.replace(base, nome='t', estado=estado, mensagem='', aviso='')})
                j.selecionar_nome('t')
                self.assertEqual(j.situacao.text(), f'{rotulo} · {idade(base.atualizado)}')
                self.assertEqual(j.situacao.property('estado'), estado)
                self.assertEqual(j.ultima_atividade.text(), orientacao)
                self.assertEqual(j.ultima_atividade.property('estado'), estado)
                self.assertEqual(j.abrir.text(), texto_abrir)
                self.assertEqual(j.integrar.isVisible(), usa_integrar)
                self.assertEqual(j.abrir.isVisible(), not usa_integrar)
                self.assertEqual((j.integrar if usa_integrar else j.abrir).property('tipo'), 'principal')
                self.assertTrue(j.aviso_acoes.isHidden())
                j.mostrar({'t': janela.replace(base, nome='t', estado=estado, mensagem='<b>Mensagem do agente</b>', aviso='')})
                self.assertEqual(j.ultima_atividade.text(), '<b>Mensagem do agente</b>')
                for indice, modo in enumerate(('dark', 'light')):
                    j.modo.setCurrentIndex(indice)
                    ficha = j.fichas[modo]
                    cor = ESTADOS[modo][janela.FICHA_SESSAO[estado]]
                    self.assertIn(f'QLabel#situacao[estado="{estado}"] {{ color: {cor}; }}', j.styleSheet())
                    self.assertIn(f'QLabel#ultima_atividade[estado="{estado}"] {{ border-left-color: {cor}; }}', j.styleSheet())
                    self.assertGreaterEqual(contraste(cor, ficha['superficie']), 4.5)
                    self.assertGreaterEqual(contraste(ficha['texto'], ficha['superficie_elevada']), 4.5)
        j.mostrar({})
        self.assertEqual(j.nome.text(), 'Selecione uma tarefa')
        self.assertTrue(j.situacao.isHidden())
        self.assertTrue(j.ultima_atividade.isHidden())
        self.assertEqual(j.detalhes.toPlainText(), 'Nenhuma tarefa selecionada.')
        self.assertFalse(j.aviso_acoes.isHidden())
        self.assertEqual(j.aviso_acoes.text(), 'Selecione uma tarefa.')

    def test_subabas_andamento_entrega_detalhes_e_alternadores(self):
        from visual.fichas import contraste
        j = self.janela
        j.show()
        QTest.qWaitForWindowExposed(j)
        j.activateWindow()
        self.assertEqual([j.abas.tabText(i) for i in range(j.abas.count())], ['Andamento', 'Entrega', 'Detalhes'])
        self.assertIs(j.abas.currentWidget(), j.aba_andamento)
        self.assertIs(j.pilha_andamento.currentWidget(), j.linha_tempo)
        self.assertTrue(j.ver_mudancas.isChecked())
        self.assertFalse(j.aba_andamento.findChildren(janela.QScrollArea))
        j.ver_saida.click()
        self.assertIs(j.pilha_andamento.currentWidget(), j.atividade)
        self.assertTrue(j.ver_saida.isChecked())
        j.ver_mudancas.click()
        self.assertIs(j.pilha_andamento.currentWidget(), j.linha_tempo)
        # Entrega abre em Prévia por padrão e só consulta Rodadas ao alternar para Rodadas.
        self.assertFalse(j.rodadas.visivel())
        QTest.keyClick(j, Qt.Key.Key_3, Qt.KeyboardModifier.AltModifier)
        self.assertIs(j.abas.currentWidget(), j.aba_entrega)
        self.assertIs(j.pilha_entrega.currentWidget(), j.entrega)
        self.assertTrue(j.ver_previa.isChecked())
        self.assertFalse(j.rodadas.visivel())
        self.assertIsNone(j.rodadas.consultado)
        j.ver_rodadas.click()
        self.assertTrue(j.rodadas.visivel())
        self.assertEqual(j.rodadas.consultado, 'projeto--um')
        aguardar(lambda: not any(c.ocupada() for c in j.rodadas.consultas))
        # confirmar_entrega e mostrar_entrega_unica abrem a aba Entrega em Prévia mesmo estando em Rodadas/Detalhes.
        QTest.keyClick(j, Qt.Key.Key_4, Qt.KeyboardModifier.AltModifier)
        self.assertIs(j.abas.currentWidget(), j.detalhes)
        dados = dict(base_sha='a' * 40, candidate_sha='b' * 40, arquivos='+1 -0 a.py',
                     marca={'reviewer': 'claude', 'independent': True}, marca_atual=True,
                     parecer='STATUS: APROVADO', validacao_local='ok')
        with patch.object(janela.QMessageBox, 'exec', return_value=janela.QMessageBox.StandardButton.No):
            j.confirmar_entrega(dados)
        self.assertIs(j.abas.currentWidget(), j.aba_entrega)
        self.assertIs(j.pilha_entrega.currentWidget(), j.entrega)
        self.assertTrue(j.ver_previa.isChecked())
        j.ver_rodadas.click()
        self.assertIs(j.pilha_entrega.currentWidget(), j.rodadas)
        j.integracao_nome = 'projeto--um'
        j.mostrar_entrega_unica(dict(dados, provedor_unico=self.unico()))
        self.assertIs(j.abas.currentWidget(), j.aba_entrega)
        self.assertIs(j.pilha_entrega.currentWidget(), j.entrega)
        self.assertTrue(j.ver_previa.isChecked())
        QTest.keyClick(j, Qt.Key.Key_2, Qt.KeyboardModifier.AltModifier)
        self.assertIs(j.abas.currentWidget(), j.aba_andamento)
        for indice, modo in enumerate(('dark', 'light')):
            j.modo.setCurrentIndex(indice)
            ficha = j.fichas[modo]
            interacao = aparencia.cores_interacao(ficha, modo)
            self.assertGreaterEqual(contraste(ficha['texto_suave'], ficha['superficie']), 4.5)
            self.assertGreaterEqual(contraste(ficha['texto'], ficha['superficie_elevada']), 4.5)
            self.assertGreaterEqual(contraste(ficha['primaria'], interacao['selecionado']), 4.5)

    def test_mais_acoes_menu_dinamico_escape_corrida_e_alt_i(self):
        j = self.janela
        j.show()
        QTest.qWaitForWindowExposed(j)
        j.activateWindow()
        self.assertEqual(j.mais_acoes.objectName(), 'mais_acoes')
        self.assertEqual(j.mais_acoes.text(), 'Mais ações ▾')
        self.assertEqual(j.mais_acoes.accessibleName(), 'Mais ações da tarefa')
        j.menu_acoes.aboutToShow.emit()
        itens = j.menu_acoes.actions()
        self.assertEqual(len(itens), 5)
        self.assertTrue(itens[3].isSeparator())
        self.assertEqual([a.text() for a in itens if not a.isSeparator()],
                         ['Responder no terminal', 'Conferir e integrar', 'Integrar pelo terminal', 'Encerrar sem integrar'])
        self.assertTrue(all(a.isEnabled() for a in itens if not a.isSeparator()))
        # Corrida: se o botão desabilita com o menu aberto, acionar a QAction não dispara nada.
        j.encerrar.setEnabled(False)
        with patch.object(j, 'finalizar') as finalizar:
            itens[4].trigger()
            finalizar.assert_not_called()
        j.encerrar.setEnabled(True)
        # Escape de & no texto dinâmico e HTML na dica.
        j.abrir.setText('Abrir & responder')
        j.abrir.setToolTip('<b>Dica & teste</b>\nsegunda linha')
        j.menu_acoes.aboutToShow.emit()
        acao_abrir = j.menu_acoes.actions()[0]
        self.assertEqual(acao_abrir.text(), 'Abrir && responder')
        self.assertIn('&lt;b&gt;Dica &amp; teste&lt;/b&gt;<br>segunda linha', acao_abrir.toolTip())
        self.assertTrue(acao_abrir.toolTip().startswith('<qt>'))
        # Alt+I funciona na aba Tarefas quando habilitado, respeita desabilitado e não dispara em outra aba.
        j.selecionar()
        j.abas.setCurrentWidget(j.detalhes)
        j.detalhes.setFocus()
        APP.processEvents()
        with patch.object(j, 'integrar_interface') as integrar:
            QTest.keyClick(j.detalhes, Qt.Key.Key_I, Qt.KeyboardModifier.AltModifier)
            integrar.assert_called_once()
            j.integrar.setEnabled(False)
            QTest.keyClick(j.detalhes, Qt.Key.Key_I, Qt.KeyboardModifier.AltModifier)
            integrar.assert_called_once()
            j.integrar.setEnabled(True)
            j.centrais.setCurrentWidget(j.operacional)
            j.operacional.lista.setFocus()
            APP.processEvents()
            QTest.keyClick(j.operacional.lista, Qt.Key.Key_I, Qt.KeyboardModifier.AltModifier)
            integrar.assert_called_once()
        # Em modo estreito (700x460), Alt+I com foco na lista abre o detalhe e mostra Entrega > Prévia.
        j.centrais.setCurrentIndex(0)
        lista = json.loads(self.lista.read_text())
        lista['sessoes'][0]['provedor_unico'] = self.unico()
        self.lista.write_text(json.dumps(lista))
        j.atualizar()
        self.esperar_consulta()
        self.entrega_falsa(provedor_unico=dict(self.unico(), marca=self.marca_unica(), marca_atual=True))
        j.resize(700, 460)
        j.exibir_detalhe(False)
        j.lista.setFocus()
        assentar()
        self.assertTrue(j.painel_detalhes.isHidden())
        self.assertTrue(j.lista.isVisible())
        with patch.object(janela.QMessageBox, 'exec') as dialogo:
            QTest.keyClick(j.lista, Qt.Key.Key_I, Qt.KeyboardModifier.AltModifier)
            aguardar(lambda: j.integracao_etapa is None)
            dialogo.assert_not_called()
        assentar()
        self.assertTrue(j.painel_detalhes.isVisible())
        self.assertTrue(j.entrega.isVisible())
        self.assertIs(j.abas.currentWidget(), j.aba_entrega)
        self.assertTrue(j.ver_previa.isChecked())
        self.assertIn('Não houve revisão de outro provedor.', j.entrega.toPlainText())
        self.assertFalse((self.raiz / 'gui.json').exists())

    def test_inspetor_rolavel_altura_natural_e_aviso_em_700x460(self):
        j = self.janela
        j.resize(700, 460)
        j.show()
        j.exibir_detalhe(True)
        assentar()
        # Sem QScrollArea intermediária no painel direito (além da rolagem interna de Rodadas).
        rolagens = j.painel_detalhes.widget().findChildren(janela.QScrollArea)
        self.assertEqual(len(rolagens), 1)
        self.assertTrue(j.rodadas.isAncestorOf(rolagens[0]))
        self.assertEqual(j.painel_detalhes.verticalScrollBar().maximum(), 0)
        self.assertEqual(j.painel_detalhes.horizontalScrollBar().maximum(), 0)
        self.assertEqual(j.painel_detalhes.widget().width(), j.painel_detalhes.viewport().width())
        largura_abrir = j.abrir.width()
        largura_mais = j.mais_acoes.width()
        # Com aviso de provedor único e mensagem extensa: altura natural (não trava em 600 px), sem espremer botões.
        s = j.sessoes['projeto--um']
        j.mostrar(dict(j.sessoes, **{'projeto--um': janela.replace(
            s, mensagem='Atividade longa para conferir rolagem natural. ' * 8,
            aviso='provedor único (agy) até 31/12/2026 23:59')}))
        assentar()
        self.assertFalse(j.aviso_acoes.isHidden())
        self.assertIn('só mostra a entrega', j.aviso_acoes.text())
        self.assertEqual(j.abrir.width(), largura_abrir)
        self.assertEqual(j.mais_acoes.width(), largura_mais)
        altura_media = j.painel_detalhes.widget().height()
        self.assertGreater(altura_media, j.painel_detalhes.viewport().height())
        self.assertLess(altura_media, 600)
        self.assertGreater(j.painel_detalhes.verticalScrollBar().maximum(), 0)
        self.assertEqual(j.painel_detalhes.widget().width(), j.painel_detalhes.viewport().width())
        j.mais_acoes.setFocus()
        assentar()
        caixa = j.mais_acoes.rect().translated(
            j.mais_acoes.mapTo(j.painel_detalhes.viewport(), j.mais_acoes.rect().topLeft()))
        self.assertTrue(j.painel_detalhes.viewport().rect().contains(caixa))
        # Mensagem ainda maior cresce além de 600 px sem cortar nem encolher os botões.
        j.mostrar(dict(j.sessoes, **{'projeto--um': janela.replace(
            s, mensagem='Atividade longa para conferir rolagem natural. ' * 25,
            aviso='provedor único (agy) até 31/12/2026 23:59')}))
        assentar()
        self.assertGreater(j.painel_detalhes.widget().height(), 600)
        self.assertEqual(j.painel_detalhes.widget().width(), j.painel_detalhes.viewport().width())
        self.assertEqual(j.abrir.width(), largura_abrir)
        self.assertEqual(j.mais_acoes.width(), largura_mais)
        # Ao voltar para mensagem curta, a barra vertical some e o conteúdo acompanha a viewport.
        j.mostrar(dict(j.sessoes, **{'projeto--um': janela.replace(s, mensagem='Curta', aviso='')}))
        assentar()
        self.assertEqual(j.painel_detalhes.verticalScrollBar().maximum(), 0)
        self.assertEqual(j.painel_detalhes.widget().width(), j.painel_detalhes.viewport().width())

    def test_nome_longo_corta_em_duas_linhas_sem_empurrar_acoes(self):
        j = self.janela
        s = j.sessoes['projeto--um']
        longo = ('<b>Pedido & extenso</b> ' + 'paragrafo sem quebra de linha para testar corte em duas linhas ' * 17).strip()
        self.assertGreaterEqual(len(longo), 1000)
        j.mostrar(dict(j.sessoes, **{'projeto--um': janela.replace(s, tarefa=longo, mensagem='Curta', aviso='')}))
        j.show()
        for largura, altura in ((1200, 780), (700, 460)):
            with self.subTest(largura=largura, altura=altura):
                j.resize(largura, altura)
                if largura < 940:
                    j.exibir_detalhe(True)
                assentar()
                self.assertEqual(j.nome.text(), longo)
                self.assertEqual(j.nome.accessibleDescription(), longo)
                self.assertIn('&lt;b&gt;Pedido &amp; extenso&lt;/b&gt;', j.nome.toolTip())
                documento = QTextDocument()
                documento.setHtml(j.nome.toolTip())
                self.assertEqual(documento.toPlainText(), longo)
                visivel = j.nome.texto_visivel()
                linhas = visivel.splitlines()
                self.assertEqual(len(linhas), 2)
                self.assertTrue(visivel.endswith('…'))
                largura_util = j.nome.contentsRect().width()
                for linha in linhas:
                    self.assertLessEqual(j.nome.fontMetrics().horizontalAdvance(linha), largura_util)
                self.assertEqual(j.painel_detalhes.verticalScrollBar().maximum(), 0)
                principal = j.integrar if j.integrar.isVisible() else j.abrir
                vp = j.painel_detalhes.viewport().rect()
                for botao in (principal, j.mais_acoes):
                    caixa = botao.rect().translated(
                        botao.mapTo(j.painel_detalhes.viewport(), botao.rect().topLeft()))
                    self.assertTrue(vp.contains(caixa))
        # Também corta token sem espaços em até 2 linhas.
        sem_espaco = 'x' * 1000
        j.mostrar(dict(j.sessoes, **{'projeto--um': janela.replace(s, tarefa=sem_espaco, mensagem='Curta', aviso='')}))
        assentar()
        visivel = j.nome.texto_visivel()
        self.assertEqual(len(visivel.splitlines()), 2)
        self.assertTrue(visivel.endswith('…'))
        # Emojis fora do plano básico na primeira linha não partem palavras nem estouram a largura.
        com_emojis = (
            '🚀 🎯 🔧 🧭 corrigir painel direito mantendo palavras inteiras '
            'mesmo com simbolos fora do plano basico na primeira linha do titulo '
            'e texto extra suficiente para exigir reticencias no fim da segunda linha'
        )
        palavras_originais = com_emojis.split()
        j.mostrar(dict(j.sessoes, **{'projeto--um': janela.replace(s, tarefa=com_emojis, mensagem='Curta', aviso='')}))
        for largura, altura in ((1200, 780), (700, 460)):
            with self.subTest(emojis=True, largura=largura, altura=altura):
                j.resize(largura, altura)
                if largura < 940:
                    j.exibir_detalhe(True)
                assentar()
                visivel = j.nome.texto_visivel()
                linhas = visivel.splitlines()
                self.assertEqual(len(linhas), 2)
                self.assertTrue(visivel.endswith('…'))
                palavras_l1 = linhas[0].split()
                self.assertGreater(len(palavras_l1), 4)
                self.assertEqual(palavras_l1, palavras_originais[:len(palavras_l1)])
                resto_esperado = ' '.join(palavras_originais[len(palavras_l1):])
                self.assertTrue(linhas[1][:-1])
                self.assertTrue(resto_esperado.startswith(linhas[1][:-1]))
                largura_util = j.nome.contentsRect().width()
                for linha in linhas:
                    self.assertLessEqual(j.nome.fontMetrics().horizontalAdvance(linha), largura_util)

    def test_mostrar_entrega_nao_consulta_rodadas_da_nova_tarefa(self):
        j = self.janela
        dados = dict(base_sha='a' * 40, candidate_sha='b' * 40, arquivos='+1 -0 a.py',
                     marca={'reviewer': 'claude', 'independent': True}, marca_atual=True,
                     parecer='STATUS: APROVADO', validacao_local='ok')
        for caso, acao in (
                ('confirmar_entrega', lambda: j.confirmar_entrega(dados)),
                ('mostrar_entrega_unica', lambda: j.mostrar_entrega_unica(dict(dados, provedor_unico=self.unico())))):
            with self.subTest(caso=caso):
                j.selecionar_nome('projeto--um')
                rod = self.abrir_rodadas()
                self.assertEqual(rod.consultado, 'projeto--um')
                QTest.keyClick(j, Qt.Key.Key_2, Qt.KeyboardModifier.AltModifier)
                self.assertIs(j.abas.currentWidget(), j.aba_andamento)
                j.selecionar_nome('projeto--dois')
                self.assertEqual(rod.alvo, 'projeto--dois')
                self.assertIsNone(rod.consultado)
                j.integracao_nome = 'projeto--dois'
                with patch.object(rod, 'atualizar') as atualizar, \
                     patch.object(janela.QMessageBox, 'exec', return_value=janela.QMessageBox.StandardButton.No):
                    acao()
                    atualizar.assert_not_called()
                self.assertIs(j.abas.currentWidget(), j.aba_entrega)
                self.assertIs(j.pilha_entrega.currentWidget(), j.entrega)
                self.assertTrue(j.ver_previa.isChecked())
                self.assertIsNone(rod.consultado)
                self.assertFalse(any(c.ocupada() for c in rod.consultas))

    def test_json_invalido_versao_tipos_e_campos_ausentes(self):
        original = json.loads(self.lista.read_text())
        for dados in ('não é JSON', dict(versao=2, sessoes=[]), dict(versao=True, sessoes=[]),
                      dict(versao=1), dict(versao=1, sessoes=[{}])):
            with self.subTest(dados=dados), self.assertRaises(ValueError):
                ler_lista(dados if isinstance(dados, str) else json.dumps(dados))
        for valor in (None, 1, [], {}):
            original['sessoes'][0]['mensagem'] = valor
            with self.subTest(valor=valor), self.assertRaises(ValueError):
                ler_lista(json.dumps(original))
        with self.assertRaises(ValueError):
            ler_lista(carga('ativo\t../../fora\t/tmp\t\t\t\n'))

    def test_consulta_independe_de_arquivos_internos(self):
        for nome in ('projeto--um', 'projeto--dois'):
            (self.estado / (nome + '.json')).write_text('registro privado inválido')
            (self.estado / (nome + '.json')).chmod(0)
        with patch('dados.os.open', side_effect=AssertionError('Leitura interna proibida')):
            self.janela.atualizar()
            self.esperar_consulta()
            self.assertTrue(self.janela.dados_validos)
            self.assertEqual(barra(Namespace(real=True, jangada=self.raiz, estado=self.estado))['class'], 'aguardando')

    def test_multilinha_unicode_sem_interpretacao_html(self):
        texto = 'ação\nsegunda linha\t雪 &lt;b&gt; <b>literal</b>'
        dados = json.loads(self.lista.read_text())
        dados['sessoes'][1].update(tarefa=texto, mensagem=texto, ramo='&lt;ramo&gt;',
                                  desde='2026-10-14T00:00:00+00:00', revisor='claude')
        self.lista.write_text(json.dumps(dados))
        self.janela.atualizar()
        self.esperar_consulta()
        sessao = self.janela.sessoes['projeto--dois']
        self.assertEqual(sessao.tarefa, texto)
        self.assertEqual(sessao.ramo, '&lt;ramo&gt;')
        self.assertEqual(sessao.inicio, dados['sessoes'][1]['desde'])
        self.assertEqual(self.janela.selecionada(), 'projeto--um')
        self.janela.mostrar(self.janela.sessoes)
        self.assertEqual(sessao.revisor, 'claude')

    def test_falhas_json_timeout_e_excesso_preservam_dados(self):
        anterior = self.janela.selecionada()
        for corpo, esperado in (("print('{\"versao\":2,\"sessoes\":[]}')", 'Versão'),
                                ("print('{\"versao\":1,\"sessoes\":[{}]}')", 'incompleta'),
                                ("print('x' * (1024 * 1024 + 1))", 'limite'),
                                ("import sys; sys.stderr.write('x' * (1024 * 1024 + 1))", 'limite'),
                                ("import sys; sys.stdout.buffer.write(b'\\xff')", 'utf-8'),
                                ("import time; time.sleep(30)", 'Tempo')):
            self.comando.write_text('#!/usr/bin/env python3\n' + corpo + '\n')
            self.janela.atualizar()
            if esperado == 'Tempo':
                self.janela.espera.start(20)
            self.esperar_consulta()
            self.assertIn(esperado, self.janela.status.text())
            self.assertEqual(self.janela.selecionada(), anterior)
            self.assertFalse(self.janela.abrir.isEnabled())
            if esperado == 'Tempo':
                with patch('dados.time.monotonic', side_effect=[0, 11]):
                    self.assertEqual(barra(Namespace(real=True, jangada=self.raiz, estado=self.estado))['class'], 'erro')
            else:
                self.assertEqual(barra(Namespace(real=True, jangada=self.raiz, estado=self.estado))['class'], 'erro')

    def test_simulacao_nao_executa(self):
        demo = Janela(False, self.raiz, self.estado)
        try:
            demo.focar()
            self.assertIn('Simulação: abriria', demo.status.text())
            self.assertFalse((self.raiz / 'acao.json').exists())
            for _ in range(3):
                demo.avancar()
            self.assertEqual(len(demo.sessoes), 3)
        finally:
            demo.close()

    def test_atencao_antes_de_projeto(self):
        self.lista.write_text('trabalhando\ta--um\t/tmp/a\thoje\t\tExecutar tarefa\naguardando\tz--um\t/tmp/z\thoje\t\tResponder dúvida\ninterrompido\ta--dois\t/tmp/a\thoje\t\tRetomar revisão\n')
        self.janela.atualizar()
        self.esperar_consulta()
        grupos = [self.janela.lista.topLevelItem(i) for i in range(3)]
        self.assertEqual([g.text(0) for g in grupos], ['Precisa da sua resposta · 1', 'Interrompidas · 1', 'Em execução · 1'])
        self.assertEqual(grupos[0].child(0).text(0), 'Responder dúvida')
        self.assertTrue(grupos[0].child(0).data(0, janela.PAPEL_LINHA2).startswith('z · '))
        self.janela.selecionar_nome('a--dois')
        self.assertEqual(self.janela.abrir.text(), 'Retomar no terminal')

    def test_tooltip_renderiza_html_da_tarefa_como_texto(self):
        tarefa = "<b>Texto</b> & <img src='https://exemplo/imagem'>\n</qt><a href='x'>Outra linha</a>"
        (self.raiz / 'apresentacao.json').write_text(json.dumps({'tarefa': tarefa}))
        self.janela.atualizar()
        self.esperar_consulta()
        item = self.janela.lista.topLevelItem(0).child(0)
        documento = QTextDocument()
        documento.setHtml(item.toolTip(0))
        self.assertEqual(documento.toPlainText(), tarefa)
        self.assertIn(tarefa, self.janela.detalhes.toPlainText())

    def test_formulario_preserva_rascunho_e_valida(self):
        self.janela.nova_tarefa()
        form = self.janela.formulario
        form.projeto.setText(str(self.raiz))
        form.criar()
        self.assertIn('Escreva o pedido', form.erro.text())
        form.pedido.setPlainText('Meu pedido')
        form.projeto.setText(str(self.raiz / 'ausente'))
        form.criar()
        self.assertIn('existente', form.erro.text())
        form.hide()
        self.janela.nova_tarefa()
        self.assertIs(form, self.janela.formulario)
        self.assertEqual(form.pedido.toPlainText(), 'Meu pedido')
        self.assertFalse((self.raiz / 'acao.json').exists())

    @contextlib.contextmanager
    def git_falso(self):
        """git no PATH que registra cada chamada e repassa ao git de verdade."""
        pasta = self.raiz / 'git-falso'
        pasta.mkdir(exist_ok=True)
        registro = pasta / 'chamadas.json'
        script = pasta / 'git'
        script.write_text(f"#!/usr/bin/env python3\nimport json, os, sys\n"
                          f"open({str(registro)!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
                          f"os.execv({GIT!r}, [{GIT!r}, *sys.argv[1:]])\n")
        script.chmod(448)
        with patch.dict(os.environ, {'PATH': f'{pasta}{os.pathsep}{os.environ["PATH"]}'}):
            yield registro

    def exigir_so_leitura(self, registro):
        chamadas = [json.loads(l) for l in registro.read_text().splitlines()] if registro.exists() else []
        self.assertTrue(chamadas)
        for chamada in chamadas:
            self.assertEqual(chamada[0], '-C')
            self.assertEqual(chamada[2], 'rev-parse', chamada)
            self.assertNotIn(chamada[2], ('init', 'commit', 'add', 'config'))

    def rodar_comandos(self, aviso):
        """Faz o que o usuário faz: roda o texto do aviso num shell de verdade."""
        ambiente = {**os.environ, 'GIT_AUTHOR_NAME': 'T', 'GIT_AUTHOR_EMAIL': 't@t',
                    'GIT_COMMITTER_NAME': 'T', 'GIT_COMMITTER_EMAIL': 't@t'}
        subprocess.run(['sh', '-c', aviso.comandos.toPlainText()], check=True, capture_output=True, env=ambiente)

    def test_nova_pasta_cria_so_a_pasta_vazia_e_preenche_o_campo(self):
        base = self.raiz / 'projetos'
        self.janela.e_git = projeto.e_git
        with patch.dict(os.environ, {'JANGADA_PROJETOS': str(base)}):
            self.janela.nova_tarefa()
        form = self.janela.formulario
        form.criar_pasta(' novo ')
        self.esperar_preparo(form)
        self.assertTrue((base / 'novo').is_dir())
        self.assertEqual(list((base / 'novo').iterdir()), [])
        self.assertEqual(form.projeto.text(), str(base / 'novo'))
        self.assertFalse(form.aviso_git.isHidden())
        self.assertIn('ainda não é um repositório git', form.aviso_git.texto.text())
        form.projeto.clear()
        form.criar_pasta('novo')
        self.assertIn('já existe', form.erro.text())
        self.assertEqual(form.projeto.text(), '')
        for invalido in ('', '.oculta', '..', '../fora', 'a/b', 'a\0b'):
            form.criar_pasta(invalido)
            self.assertIn('não pode', form.erro.text())
        self.assertEqual([p.name for p in base.iterdir()], ['novo'])
        self.assertFalse((self.raiz / 'fora').exists())
        self.assertEqual(self.cadastros(), [])

    def test_botoes_do_topo_na_ordem_projeto_coordenador_tarefa(self):
        layout = self.janela.comandos.layout()
        textos = [layout.itemAt(i).widget().text() for i in range(layout.count()) if layout.itemAt(i).widget()]
        self.assertEqual(textos, ['Mais ▾', 'Nova tarefa'])
        self.assertFalse(self.janela.mais_comandos.isHidden())
        self.janela.menu_comandos.aboutToShow.emit()
        acoes = [a.text() for a in self.janela.menu_comandos.actions() if not a.isSeparator()]
        self.assertEqual(acoes[:4], ['Atualizar', 'Novo projeto', 'Novo coordenador', 'Vigia'])
        self.assertIn(acoes[4], ('Modo claro', 'Modo escuro'))

    def test_nova_tarefa_e_o_botao_principal_do_topo(self):
        self.assertEqual(self.janela.nova.property('tipo'), 'principal')

    def test_novo_projeto_cria_so_a_pasta_vazia_e_nao_cria_git(self):
        base = self.raiz / 'projetos'
        with self.git_falso() as registro:
            dialogo = self.abrir_projeto(base)
            dialogo.nome.setText(' alfa ')
            dialogo.criar.click()
            self.esperar_projeto(dialogo)
            pasta = base / 'alfa'
            self.assertTrue(pasta.is_dir())
            self.assertEqual(list(pasta.iterdir()), [])
            self.assertFalse((pasta / '.git').exists())
            self.assertIsNone(dialogo.caminho)
            self.assertFalse(dialogo.aviso.isHidden())
            self.assertTrue(dialogo.criar.isEnabled())
            self.assertEqual(self.cadastros(), [])
            self.assertTrue(dialogo.coordenador.isHidden())
            dialogo.aviso.rodei.click()
            self.esperar_preparo(dialogo)
            self.assertIn('Ainda não é um repositório git', dialogo.aviso.texto.text())
            self.exigir_so_leitura(registro)

    def test_aviso_cita_o_caminho_com_espaco_e_aspas_e_o_comando_funciona(self):
        base = self.raiz / 'meus projetos'
        dialogo = self.abrir_projeto(base)
        dialogo.nome.setText('o "dono\'s" $HOME')
        dialogo.criar.click()
        self.esperar_preparo(dialogo)
        pasta = base / 'o "dono\'s" $HOME'
        alvo = shlex.quote(str(pasta))
        self.assertEqual(dialogo.aviso.texto.text(), 'Esta pasta ainda não é um repositório git. Rode no terminal:')
        comandos = dialogo.aviso.comandos.toPlainText()
        self.assertEqual(comandos, f'git -C {alvo} init\n'
                                   f'git -C {alvo} commit --allow-empty -m "Inicia repositório"')
        dialogo.aviso.copiar.click()
        self.assertEqual(QApplication.clipboard().text(), comandos)
        self.rodar_comandos(dialogo.aviso)
        self.assertEqual(self.git(pasta, 'log', '-1', '--format=%s'), 'Inicia repositório')

    def test_ja_rodei_conferir_cadastra_com_commit_e_mantem_o_aviso_sem_ele(self):
        base = self.raiz / 'projetos'
        dialogo = self.abrir_projeto(base)
        dialogo.nome.setText('beta')
        dialogo.criar.click()
        pasta = base / 'beta'
        dialogo.aviso.rodei.click()
        self.esperar_preparo(dialogo)
        self.assertFalse(dialogo.aviso.isHidden())
        self.git(pasta, 'init', '--quiet')
        dialogo.aviso.rodei.click()
        self.esperar_preparo(dialogo)
        self.assertFalse(dialogo.aviso.isHidden())
        self.assertIn('ao menos um commit', dialogo.aviso.texto.text())
        self.assertEqual(self.cadastros(), [])
        self.rodar_comandos(dialogo.aviso)
        dialogo.aviso.rodei.click()
        self.esperar_preparo(dialogo)
        aguardar(lambda: dialogo.caminho is not None)
        self.assertEqual(dialogo.caminho, str(pasta.resolve()))
        self.assertTrue(dialogo.aviso.isHidden())
        self.assertFalse(dialogo.coordenador.isHidden())
        self.assertEqual(self.cadastros(), [['--projeto', str(pasta.resolve()), 'cadastrar']])

    def test_pasta_git_existente_e_so_cadastrada_e_alimenta_o_coordenador(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna = self.carregar_coordenadores()
        existente = self.raiz / 'existente'
        self.repositorio(existente)
        antes = self.git(existente, 'rev-parse', 'HEAD')
        with self.git_falso() as registro:
            dialogo = self.abrir_projeto(self.raiz / 'projetos')
            dialogo.nome.setText(str(existente))
            dialogo.criar.click()
            aguardar(lambda: dialogo.caminho is not None)
            self.exigir_so_leitura(registro)
        self.assertEqual(dialogo.caminho, str(existente.resolve()))
        self.assertEqual(self.git(existente, 'rev-parse', 'HEAD'), antes)
        self.assertEqual(self.git(existente, 'rev-list', '--count', 'HEAD'), '1')
        self.assertTrue(dialogo.aviso.isHidden())
        self.assertEqual(self.cadastros(), [['--projeto', str(existente.resolve()), 'cadastrar']])
        self.assertFalse(dialogo.coordenador.isHidden())
        dialogo.coordenador.click()
        self.assertEqual(coluna.dialogo.projeto.currentData(), str(existente.resolve()))
        self.assertIn('existente', coluna.dialogo.projeto.currentText())

    def test_nova_tarefa_lista_o_projeto_novo_sem_passar_pela_aba_projetos(self):
        self.janela.nova_tarefa()
        existente = self.raiz / 'beta'
        self.repositorio(existente)
        dialogo = self.abrir_projeto(self.raiz / 'projetos')
        dialogo.nome.setText(str(existente))
        dialogo.criar.click()
        aguardar(lambda: dialogo.caminho is not None)
        self.assertEqual([c for _, c in self.janela.coordenadores.projetos()], [str(existente.resolve())])

    def test_pasta_com_arquivos_e_sem_git_nao_e_tocada(self):
        existente = self.raiz / 'projetos' / 'com-arquivos'
        existente.mkdir(parents=True)
        (existente / 'a.txt').write_text('meu texto\n')
        with self.git_falso() as registro:
            dialogo = self.abrir_projeto(self.raiz / 'projetos')
            dialogo.nome.setText(str(existente))
            dialogo.criar.click()
            self.esperar_preparo(dialogo)
            self.exigir_so_leitura(registro)
        self.assertEqual(sorted(p.name for p in existente.iterdir()), ['a.txt'])
        self.assertEqual((existente / 'a.txt').read_text(), 'meu texto\n')
        self.assertFalse(dialogo.aviso.isHidden())
        self.assertEqual(self.cadastros(), [])

    def test_pasta_dentro_de_outro_repositorio_pede_o_git_proprio(self):
        externo = self.raiz / 'externo'
        self.repositorio(externo)
        sub = externo / 'sub'
        sub.mkdir()
        self.assertFalse(projeto.e_git(sub))
        self.assertTrue(projeto.e_git(externo))
        dialogo = self.abrir_projeto(self.raiz / 'projetos')
        dialogo.nome.setText(str(sub))
        dialogo.criar.click()
        self.esperar_preparo(dialogo)
        self.assertFalse(dialogo.aviso.isHidden())
        self.assertFalse((sub / '.git').exists())
        self.assertEqual(self.cadastros(), [])

    def test_novo_projeto_com_nome_de_pasta_existente_nao_sobrescreve(self):
        base = self.raiz / 'projetos'
        (base / 'gama').mkdir(parents=True)
        (base / 'gama' / 'a.txt').write_text('meu texto\n')
        dialogo = self.abrir_projeto(base)
        dialogo.nome.setText('gama')
        dialogo.criar.click()
        self.assertIn('já existe', dialogo.resultado.text())
        self.assertTrue(dialogo.criar.isEnabled())
        self.assertEqual(sorted(p.name for p in (base / 'gama').iterdir()), ['a.txt'])
        self.assertEqual(self.cadastros(), [])
        for invalido in ('.oculta', 'a\0b'):
            dialogo.nome.setText(invalido)
            dialogo.criar.click()
            self.assertIn('não pode', dialogo.resultado.text())

    def test_novo_projeto_mostra_a_recusa_do_cadastro(self):
        (self.raiz / 'projeto-recusa').touch()
        existente = self.raiz / 'existente'
        self.repositorio(existente)
        dialogo = self.abrir_projeto(self.raiz / 'projetos')
        dialogo.nome.setText(str(existente))
        dialogo.criar.click()
        aguardar(lambda: dialogo.criar.isEnabled())
        self.assertIn('recusou o cadastro', dialogo.resultado.text())
        self.assertIn('cadastro recusado', dialogo.resultado.text())
        self.assertTrue(dialogo.coordenador.isHidden())
        self.assertEqual(self.janela.projetos_novos, {})

    def test_novo_projeto_simulado_nao_cria_pasta_git_nem_processo(self):
        demo = Janela(False, self.raiz, self.estado)
        base = self.raiz / 'simulado'
        try:
            with patch.dict(os.environ, {'JANGADA_PROJETOS': str(base)}):
                demo.novo_projeto.click()
            dialogo = demo.dialogo_projeto
            dialogo.nome.setText('eps')
            with patch('subprocess.run') as git, patch.object(QProcess, 'start') as iniciar, \
                 patch.object(QProcess, 'startDetached') as destacado:
                dialogo.criar.click()
                git.assert_not_called()
                iniciar.assert_not_called()
                destacado.assert_not_called()
            self.assertEqual(dialogo.caminho, str(base / 'eps'))
            self.assertIn('Simulação', dialogo.resultado.text())
            self.assertFalse(base.exists())
            self.assertEqual(self.cadastros(), [])
        finally:
            demo.close()

    def abertura_sem_sessao(self, consulta_presa):
        self.janela.prazo_tarefa_ms = 600
        self.janela.confirmacao_tarefa_ms = 250
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.perfis.state() == QProcess.ProcessState.NotRunning)
        form.projeto.setText(str(self.raiz))
        form.pedido.setPlainText('Fazer')
        inicio = time.monotonic()
        presa = patch.object(self.janela, 'atualizar', side_effect=lambda: None) if consulta_presa else patch.dict(os.environ)
        with presa:
            form.criar()
            aguardar(lambda: 'A tarefa não abriu' in form.erro.text() or 'Não foi possível confirmar' in form.erro.text())
        return time.monotonic() - inicio

    def test_falha_de_abertura_aparece_dentro_do_prazo_total(self):
        tempo = self.abertura_sem_sessao(False)
        self.assertGreaterEqual(tempo, 0.55)
        self.assertLess(tempo, 0.75)

    def test_falha_de_abertura_com_consulta_em_andamento_respeita_o_prazo_total(self):
        tempo = self.abertura_sem_sessao(True)
        self.assertGreaterEqual(tempo, 0.55)
        self.assertLess(tempo, 0.75)

    def test_nova_tarefa_em_pasta_sem_git_avisa_e_nao_abre_nada(self):
        self.janela.e_git = projeto.e_git
        pasta = self.raiz / 'projetos' / 'sem-git'
        pasta.mkdir(parents=True)
        with patch.dict(os.environ, {'JANGADA_PROJETOS': str(self.raiz / 'projetos')}):
            self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.perfis.state() == QProcess.ProcessState.NotRunning)
        form.projeto.setText(str(pasta))
        form.pedido.setPlainText('Fazer algo')
        with self.git_falso() as registro:
            form.criar()
            aguardar(lambda: not form.conferindo)
            self.exigir_so_leitura(registro)
        self.assertIn('A tarefa não foi aberta', form.erro.text())
        self.assertFalse(form.aviso_git.isHidden())
        self.assertIn('Rode no terminal', form.aviso_git.texto.text())
        self.assertIn(' init', form.aviso_git.comandos.toPlainText())
        self.assertFalse((self.raiz / 'terminal.json').exists())
        self.assertEqual(self.janela.aberturas, {})
        self.assertEqual(self.cadastros(), [])
        form.aviso_git.rodei.click()
        self.esperar_preparo(form)
        self.assertFalse(form.aviso_git.isHidden())
        self.assertIn('Ainda não', form.aviso_git.texto.text())
        self.assertEqual(self.cadastros(), [])
        self.rodar_comandos(form.aviso_git)
        form.aviso_git.rodei.click()
        self.esperar_preparo(form)
        aguardar(lambda: 'Projeto pronto' in form.erro.text())
        self.assertTrue(form.aviso_git.isHidden())
        self.assertEqual(form.projeto.text(), str(pasta.resolve()))
        self.assertEqual(self.cadastros(), [['--projeto', str(pasta.resolve()), 'cadastrar']])
        form.criar()
        aguardar((self.raiz / 'terminal-saida.json').exists)
        self.assertIn('Abertura solicitada', form.erro.text())

    def test_abertura_usa_terminal_proprio_e_nao_o_modo_janela(self):
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.perfis.state() == QProcess.ProcessState.NotRunning)
        form.projeto.setText(str(self.raiz))
        form.pedido.setPlainText('Fazer')
        form.criar()
        aguardar((self.raiz / 'terminal-saida.json').exists)
        vetor = json.loads((self.raiz / 'terminal.json').read_text())
        self.assertEqual(vetor[:2], ['--classe', 'org.jangada.agente'])
        self.assertIn('-e', vetor)
        self.assertNotIn('--janela', vetor)
        self.assertEqual(json.loads((self.raiz / 'terminal-saida.json').read_text())[0], 0)
        self.assertEqual(len(self.janela.aberturas), 1)

    def test_abertura_que_falha_deixa_o_motivo_visivel_na_central(self):
        self.criar_comando.write_text(
            "#!/usr/bin/env python3\nimport sys\n"
            "if sys.argv[1] == '--capacidades-json':\n    print('{\"principais\": [{\"nome\": \"claude\", \"instalado\": true}], \"perfis\": []}')\n"
            "else:\n    print('\\x1b[31mSem acesso ao Git\\x1b[0m: falha de teste', file=sys.stderr)\n    sys.exit(3)\n")
        self.janela.prazo_tarefa_ms = 50
        self.janela.confirmacao_tarefa_ms = 50
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.perfis.state() == QProcess.ProcessState.NotRunning)
        form.projeto.setText(str(self.raiz))
        form.pedido.setPlainText('Fazer')
        form.criar()
        self.assertFalse(form.enviar.isEnabled())
        aguardar(lambda: 'A tarefa não abriu' in form.erro.text())
        self.assertIn('Sem acesso ao Git: falha de teste', form.erro.text())
        self.assertNotIn('\x1b', form.erro.text())
        self.assertIn('Sem acesso ao Git', self.janela.status.text())
        self.assertTrue(form.enviar.isEnabled())
        self.assertEqual(self.janela.aberturas, {})
        codigo, _, erro = json.loads((self.raiz / 'terminal-saida.json').read_text())
        self.assertEqual(codigo, 3)
        self.assertIn('A tarefa não abriu. Enter fecha.', erro)

    def test_abertura_que_aparece_na_lista_nao_acusa_falha(self):
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.perfis.state() == QProcess.ProcessState.NotRunning)
        form.projeto.setText(str(self.raiz))
        form.pedido.setPlainText('Fazer')
        form.criar()
        aguardar((self.raiz / 'acao.json').exists)
        nome = json.loads((self.raiz / 'acao.json').read_text())[3]
        arquivo = next((self.raiz / 'jangada-tarefas' / 'aberturas').glob('*.erro'))
        self.assertEqual(arquivo.stat().st_mode & 0o777, 0o600)
        self.lista.write_text(self.lista.read_text() if False else
                              'trabalhando\tprojeto--' + nome + '\t/tmp/projeto\thoje\tagente/x\tFazer\n')
        self.janela.atualizar()
        self.esperar_consulta()
        self.assertEqual(self.janela.aberturas, {})
        self.assertFalse(arquivo.exists())
        self.assertNotIn('não abriu', form.erro.text())

    def test_terminal_atrasado_apos_fechar_a_central_recria_o_erro_so_com_dono_e_e_varrido(self):
        (self.raiz / 'terminal-atraso').write_text('0.5')
        self.criar_comando.write_text(
            "#!/usr/bin/env python3\nimport sys\n"
            "if sys.argv[1] == '--capacidades-json':\n    print('{\"principais\": [{\"nome\": \"claude\", \"instalado\": true}], \"perfis\": []}')\n"
            "else:\n    print('falha de teste', file=sys.stderr)\n    sys.exit(3)\n")
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.perfis.state() == QProcess.ProcessState.NotRunning)
        form.projeto.setText(str(self.raiz))
        form.pedido.setPlainText('Fazer')
        antigo = os.umask(0o022)
        try:
            form.criar()
            aguardar((self.raiz / 'terminal.json').exists)
            pasta = janela.pasta_de_erros()
            arquivo = next(pasta.glob('*.erro'))
            self.janela.close()
            self.assertFalse(arquivo.exists())
            aguardar((self.raiz / 'terminal-saida.json').exists)
        finally:
            os.umask(antigo)
        self.assertTrue(arquivo.exists())
        self.assertEqual(arquivo.stat().st_mode & 0o777, 0o600)
        self.assertIn('falha de teste', arquivo.read_text())
        velho = time.time() - 2 * janela.IDADE_ERRO
        os.utime(arquivo, (velho, velho))
        novo = janela.criar_arquivo_de_erros('outra-tarefa')
        self.assertFalse(arquivo.exists())
        self.assertTrue(novo.exists())
        novo.unlink()

    def test_conferencia_git_lenta_nao_trava_a_interface_nem_o_prazo_da_abertura(self):
        self.repositorio(self.raiz / 'repo')
        self.janela.e_git = projeto.e_git
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.perfis.state() == QProcess.ProcessState.NotRunning)
        form.projeto.setText(str(self.raiz / 'repo'))
        form.pedido.setPlainText('Fazer')
        real = projeto._git

        def lento(*args, **kwargs):
            time.sleep(0.6)
            return real(*args, **kwargs)

        batidas = []
        relogio = QTimer()
        relogio.timeout.connect(lambda: batidas.append(time.monotonic()))
        relogio.start(20)
        try:
            with patch.object(projeto, '_git', lento):
                inicio = time.monotonic()
                form.criar()
                self.assertLess(time.monotonic() - inicio, 0.2)
                self.assertTrue(form.conferindo)
                self.assertFalse(form.enviar.isEnabled())
                self.assertEqual(self.janela.aberturas, {})
                for controle in (form.projeto, form.escolher, form.nova, form.pedido, form.modo,
                                 form.avancadas, form.opcoes, form.aviso_git):
                    self.assertFalse(controle.isEnabled())
                QTest.keyClicks(form.pedido, 'Outro pedido')
                QTest.keyClicks(form.projeto, '/outra')
                self.assertEqual(form.pedido.toPlainText(), 'Fazer')
                self.assertEqual(form.projeto.text(), str(self.raiz / 'repo'))
                aguardar(lambda: not form.conferindo)
                fim = time.monotonic()
        finally:
            relogio.stop()
        durante = [b for b in batidas if inicio <= b <= fim]
        self.assertGreater(len(durante), 20)
        self.assertLess(max(b - a for a, b in zip(durante, durante[1:])), 0.25)
        for controle in (form.projeto, form.escolher, form.nova, form.pedido, form.modo, form.avancadas, form.opcoes):
            self.assertTrue(controle.isEnabled())
        aguardar((self.raiz / 'terminal-saida.json').exists)
        self.assertEqual(len(self.janela.aberturas), 1)
        vetor = json.loads((self.raiz / 'terminal.json').read_text())
        self.assertEqual(vetor[vetor.index('--projeto') + 1], str(self.raiz / 'repo'))
        self.assertEqual(vetor[vetor.index('--prompt') + 1], 'Fazer')

    def test_fechar_o_formulario_durante_a_conferencia_destrava_e_nao_abre_a_tarefa(self):
        self.repositorio(self.raiz / 'repo')
        self.janela.e_git = projeto.e_git
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.perfis.state() == QProcess.ProcessState.NotRunning)
        form.projeto.setText(str(self.raiz / 'repo'))
        form.pedido.setPlainText('Fazer')
        real = projeto._git

        def lento(*args, **kwargs):
            time.sleep(0.3)
            return real(*args, **kwargs)

        with patch.object(projeto, '_git', lento):
            form.criar()
            self.assertTrue(form.conferindo)
            form.hide()
            self.assertFalse(form.conferindo)
            for controle in (form.projeto, form.escolher, form.nova, form.pedido, form.modo, form.avancadas, form.opcoes):
                self.assertTrue(controle.isEnabled())
            self.assertTrue(form.enviar.isEnabled())
            fim = time.monotonic() + 1
            while time.monotonic() < fim:
                APP.processEvents()
                time.sleep(0.01)
        self.assertEqual(self.janela.aberturas, {})
        self.assertFalse((self.raiz / 'terminal.json').exists())

    @contextlib.contextmanager
    def git_preso(self):
        """git lento sob controle do teste: a consulta de uma pasta presa espera até ser solta."""
        presas = {}
        real = projeto._git

        def lento(pasta, *argumentos):
            evento = presas.get(Path(pasta).resolve())
            if evento is not None:
                evento.wait(5)
            return real(pasta, *argumentos)

        def prender(pasta):
            return presas.setdefault(Path(pasta).resolve(), threading.Event())
        try:
            with patch.object(projeto, '_git', lento):
                yield prender
        finally:
            for evento in presas.values():
                evento.set()

    def esperar_eventos(self, segundos=0.4):
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            APP.processEvents()
            time.sleep(0.01)

    def exigir_travado(self, dialogo):
        controles = [c for tipo in (QAbstractButton, QLineEdit, QPlainTextEdit, QComboBox)
                     for c in dialogo.findChildren(tipo) if c is not dialogo.fechar]
        self.assertGreater(len(controles), 3)
        for controle in controles:
            self.assertFalse(controle.isEnabled(), controle.accessibleName() or getattr(controle, 'text', str)())
        self.assertTrue(dialogo.fechar.isEnabled())

    def exigir_destravado(self, dialogo, *controles):
        for controle in controles:
            self.assertTrue(controle.isEnabled())
        self.assertFalse(dialogo.conferindo)

    def formulario_real(self):
        self.janela.e_git = projeto.e_git
        with patch.dict(os.environ, {'JANGADA_PROJETOS': str(self.raiz / 'projetos')}):
            self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.perfis.state() == QProcess.ProcessState.NotRunning)
        return form

    def test_ja_rodei_e_iniciar_passam_pela_mesma_conferencia(self):
        a = self.raiz / 'projetos' / 'a'
        b = self.raiz / 'b'
        a.mkdir(parents=True)
        self.repositorio(b)
        form = self.formulario_real()
        form.projeto.setText(str(a))
        form.pedido.setPlainText('Fazer')
        form.criar()
        self.esperar_preparo(form)
        self.assertFalse(form.aviso_git.isHidden())
        self.rodar_comandos(form.aviso_git)
        with self.git_preso() as prender:
            solta = prender(a)
            form.aviso_git.rodei.click()
            self.assertTrue(form.conferindo)
            self.exigir_travado(form)
            QTest.keyClicks(form.projeto, '/b')
            form.enviar.click()
            form.criar()
            form.criar_pasta('outra')
            form.aviso_git.rodei.click()
            self.esperar_eventos(0.2)
            self.assertTrue(form.conferindo)
            self.assertEqual(form.projeto.text(), str(a.resolve()))
            self.assertEqual(form.pedido.toPlainText(), 'Fazer')
            self.assertFalse((self.raiz / 'projetos' / 'outra').exists())
            self.assertEqual(self.cadastros(), [])
            self.assertEqual(self.janela.aberturas, {})
            solta.set()
            aguardar(lambda: 'Projeto pronto' in form.erro.text())
        self.exigir_destravado(form, form.projeto, form.pedido, form.enviar, form.aviso_git)
        self.assertEqual(form.projeto.text(), str(a.resolve()))
        self.assertEqual(self.cadastros(), [['--projeto', str(a.resolve()), 'cadastrar']])
        form.criar()
        aguardar((self.raiz / 'terminal-saida.json').exists)
        vetor = json.loads((self.raiz / 'terminal.json').read_text())
        self.assertEqual(vetor[vetor.index('--projeto') + 1], str(a.resolve()))
        self.assertEqual(vetor[vetor.index('--prompt') + 1], 'Fazer')
        self.assertEqual(len(self.janela.aberturas), 1)

    def test_resultado_de_geracao_antiga_nao_altera_campo_nem_abre_tarefa(self):
        a, b = self.raiz / 'a', self.raiz / 'b'
        self.repositorio(a)
        self.repositorio(b)
        form = self.formulario_real()
        form.pedido.setPlainText('Fazer')
        with self.git_preso() as prender:
            solta = prender(a)
            form.projeto.setText(str(a))
            form.criar()
            self.assertTrue(form.conferindo)
            antiga = form.conferencia.geracao
            form.hide()
            self.janela.nova_tarefa()
            form.projeto.setText(str(b))
            form.criar()
            aguardar((self.raiz / 'terminal-saida.json').exists)
            texto = form.erro.text()
            self.assertIn('Abertura solicitada', texto)
            solta.set()
            self.esperar_eventos()
            form.conferencia.fim.emit(antiga, False)
            self.esperar_eventos(0.1)
        self.assertEqual(form.projeto.text(), str(b))
        self.assertEqual(form.erro.text(), texto)
        self.assertTrue(form.aviso_git.isHidden())
        self.assertEqual(len(self.janela.aberturas), 1)
        vetor = json.loads((self.raiz / 'terminal.json').read_text())
        self.assertEqual(vetor[vetor.index('--projeto') + 1], str(b))

    def test_fechar_durante_a_conferencia_nao_abre_nem_cadastra_e_reabre_destravado(self):
        a = self.raiz / 'a'
        self.repositorio(a)
        form = self.formulario_real()
        form.projeto.setText(str(a))
        form.pedido.setPlainText('Fazer')
        with self.git_preso() as prender:
            solta = prender(a)
            form.criar()
            form.hide()
            solta.set()
            self.esperar_eventos()
            self.janela.nova_tarefa()
            self.exigir_destravado(form, form.projeto, form.escolher, form.nova, form.pedido, form.modo,
                                   form.avancadas, form.enviar, form.aviso_git)
            self.assertEqual(form.erro.text(), '')
            self.assertEqual(self.janela.aberturas, {})
            self.assertFalse((self.raiz / 'terminal.json').exists())
            solta = prender(self.raiz / 'sem-git')
            (self.raiz / 'sem-git').mkdir()
            form.aviso_git.mostrar(self.raiz / 'sem-git')
            form.aviso_git.rodei.click()
            self.assertTrue(form.conferindo)
            form.hide()
            self.rodar_comandos(form.aviso_git)
            solta.set()
            self.esperar_eventos()
        self.assertEqual(self.cadastros(), [])
        self.janela.nova_tarefa()
        form.criar()
        aguardar((self.raiz / 'terminal-saida.json').exists)
        self.assertEqual(len(self.janela.aberturas), 1)

    def test_novo_projeto_confere_por_uma_porta_so(self):
        a, c = self.raiz / 'a', self.raiz / 'c'
        self.repositorio(a)
        self.repositorio(c)
        dialogo = self.abrir_projeto(self.raiz / 'projetos')
        with self.git_preso() as prender:
            solta = prender(a)
            dialogo.nome.setText(str(a))
            dialogo.criar.click()
            self.assertTrue(dialogo.conferindo)
            self.exigir_travado(dialogo)
            QTest.keyClicks(dialogo.nome, 'x')
            dialogo.criar.click()
            dialogo.confirmar()
            dialogo.aviso.rodei.click()
            self.esperar_eventos(0.2)
            self.assertEqual(dialogo.nome.text(), str(a))
            self.assertEqual(self.cadastros(), [])
            solta.set()
            aguardar(lambda: dialogo.caminho is not None)
        self.exigir_destravado(dialogo, dialogo.nome, dialogo.escolher, dialogo.aviso)
        self.assertEqual(self.cadastros(), [['--projeto', str(a.resolve()), 'cadastrar']])
        with self.git_preso() as prender:
            solta = prender(c)
            dialogo.nome.setText(str(c))
            dialogo.criar.click()
            antiga = dialogo.conferencia.geracao
            dialogo.hide()
            self.janela.novo_projeto.click()
            self.exigir_destravado(dialogo, dialogo.nome, dialogo.escolher, dialogo.criar)
            self.assertEqual(dialogo.resultado.text(), '')
            dialogo.nome.setText('delta')
            solta.set()
            self.esperar_eventos()
            dialogo.conferencia.fim.emit(antiga, True)
            self.esperar_eventos(0.1)
        self.assertEqual(dialogo.nome.text(), 'delta')
        self.assertIsNone(dialogo.caminho)
        self.assertTrue(dialogo.aviso.isHidden())
        self.assertTrue(dialogo.criar.isEnabled())
        self.assertEqual(len(self.cadastros()), 1)

    def test_fechar_com_o_cadastro_em_curso_deixa_o_core_terminar_sem_mudar_o_dialogo(self):
        (self.raiz / 'projeto-atraso').write_text('0.6')
        existente = self.raiz / 'existente'
        self.repositorio(existente)
        dialogo = self.abrir_projeto(self.raiz / 'projetos')
        dialogo.nome.setText(str(existente))
        dialogo.criar.click()
        aguardar(lambda: dialogo.conferencia.processos)
        self.assertTrue(dialogo.conferindo)
        dialogo.hide()
        self.assertFalse(dialogo.conferindo)
        self.janela.novo_projeto.click()
        self.exigir_destravado(dialogo, dialogo.nome, dialogo.escolher, dialogo.criar, dialogo.aviso)
        self.assertEqual(dialogo.resultado.text(), '')
        aguardar(lambda: not dialogo.conferencia.processos)
        self.esperar_eventos(0.1)
        self.assertEqual(self.cadastros(), [['--projeto', str(existente.resolve()), 'cadastrar']])
        self.assertEqual(self.janela.projetos_novos, {str(existente.resolve()): 'existente'})
        self.assertIsNone(dialogo.caminho)
        self.assertEqual(dialogo.nome.text(), str(existente))
        self.assertEqual(dialogo.resultado.text(), '')
        self.assertTrue(dialogo.coordenador.isHidden())
        self.assertTrue(dialogo.criar.isEnabled())
        self.assertFalse(dialogo.conferindo)

    def test_cadastro_que_nao_inicia_destrava_o_novo_projeto(self):
        self.projeto_comando.chmod(0o600)
        existente = self.raiz / 'existente'
        self.repositorio(existente)
        dialogo = self.abrir_projeto(self.raiz / 'projetos')
        dialogo.nome.setText(str(existente))
        dialogo.criar.click()
        aguardar(lambda: not dialogo.conferindo)
        self.assertIn('Não foi possível executar jangada-projeto', dialogo.resultado.text())
        self.exigir_destravado(dialogo, dialogo.nome, dialogo.escolher, dialogo.criar)
        self.assertIsNone(dialogo.caminho)
        self.assertEqual(dialogo.conferencia.processos, {})

    def test_arquivo_de_erros_recusa_link_e_limpa_o_texto(self):
        pasta = janela.pasta_de_erros()
        self.assertEqual(pasta.stat().st_mode & 0o777, 0o700)
        with self.assertRaises(ValueError):
            janela.criar_arquivo_de_erros('../fora')
        alvo = self.raiz / 'alvo'
        alvo.write_text('segredo')
        (pasta / 'ligado.erro').symlink_to(alvo)
        with self.assertRaises(OSError):
            janela.criar_arquivo_de_erros('ligado')
        self.assertEqual(alvo.read_text(), 'segredo')
        self.assertEqual(projeto.ultimas_linhas(pasta / 'ligado.erro'), '')
        arquivo = janela.criar_arquivo_de_erros('limpo')
        arquivo.write_text('\n'.join(f'linha {i}' for i in range(20)) + '\n\x1b[1mfim\x1b[0m\x07\n')
        linhas = projeto.ultimas_linhas(arquivo).splitlines()
        self.assertEqual(len(linhas), 8)
        self.assertEqual(linhas[-1], 'fim')

    def test_nova_pasta_desligada_na_simulacao(self):
        demo = Janela(False, self.raiz, self.estado)
        try:
            demo.nova_tarefa()
            botao = next(b for b in demo.formulario.findChildren(QPushButton) if b.text() == 'Nova pasta')
            self.assertFalse(botao.isEnabled())
        finally:
            demo.close()

    def test_criar_simulada_persiste_entre_cenarios(self):
        demo = Janela(False, self.raiz, self.estado)
        try:
            demo.nova_tarefa()
            form = demo.formulario
            form.projeto.setText(str(self.raiz))
            form.agente.setCurrentText('codex')
            form.pedido.setPlainText('Minha nova tarefa\nDetalhes da execução')
            form.criar()
            nome = demo.selecionada()
            self.assertEqual(demo.sessoes[nome].tarefa, form.pedido.toPlainText())
            self.assertEqual(demo.sessoes[nome].agente, 'codex')
            self.assertFalse(form.enviar.isEnabled())
            for _ in range(4):
                demo.avancar()
            self.assertIn(nome, demo.sessoes)
            self.assertEqual(demo.selecionada(), nome)
            self.assertFalse((self.raiz / 'acao.json').exists())
        finally:
            demo.close()

    def test_criar_real_argumentos_e_pedido_preservados(self):
        self.janela.nova_tarefa()
        form = self.janela.formulario
        self.assertEqual([form.agente.itemText(i) for i in range(form.agente.count())], ['claude', 'codex'])
        form.projeto.setText(str(self.raiz))
        form.agente.setCurrentText('codex')
        pedido = "Confira 'aspas', $(comando) e `texto`\nOutra linha: çã"
        form.pedido.setPlainText(pedido)
        form.criar()
        arquivo = self.raiz / 'acao.json'
        aguardar(arquivo.exists)
        argumentos = json.loads(arquivo.read_text())
        self.assertEqual(argumentos[:2], ['--projeto', str(self.raiz)])
        self.assertEqual(argumentos[2], '--nome')
        self.assertRegex(argumentos[3], '^tarefa-[a-f0-9]{12}$')
        self.assertEqual(argumentos[4:], ['--agente', 'codex', '--prompt', pedido])
        self.assertEqual(form.pedido.toPlainText(), pedido)
        self.assertIn('Abertura solicitada', form.erro.text())
        self.assertFalse(form.enviar.isEnabled())

    def test_perfil_preserva_escolha_de_revisor_e_delegacao_no_lancamento(self):
        (self.raiz / 'perfis.json').write_text(json.dumps([
            {'nome': 'codex-claude', 'descricao': 'Codex implementa, Claude revisa'},
            {'nome': 'claude-codex', 'descricao': 'Claude implementa, Codex revisa'},
        ]))
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.agente.count() == 4)
        form.agente.setCurrentIndex(2)
        form.projeto.setText(str(self.raiz))
        form.pedido.setPlainText('Executar com o perfil escolhido')
        form.criar()
        arquivo = self.raiz / 'acao.json'
        aguardar(arquivo.exists)
        argumentos = json.loads(arquivo.read_text())
        self.assertEqual(argumentos[:2], ['--projeto', str(self.raiz)])
        self.assertEqual(argumentos[4:6], ['--perfil', 'codex-claude'])

    def test_catalogo_de_agentes_vem_do_jangada_agente(self):
        (self.raiz / 'principais.json').write_text(json.dumps([
            {'nome': 'claude', 'instalado': True}, {'nome': 'codex', 'instalado': False},
        ]))
        (self.raiz / 'perfis.json').write_text(json.dumps([{'nome': 'claude-codex', 'descricao': ''}]))
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: form.agente.itemText(1) == 'claude-codex')
        self.assertEqual([form.agente.itemText(i) for i in range(form.agente.count())], ['claude', 'claude-codex'])
        self.assertNotIn('agy', [form.agente.itemText(i) for i in range(form.agente.count())])

    def test_catalogo_com_agente_fora_do_formato_e_recusado(self):
        (self.raiz / 'principais.json').write_text(json.dumps([{'nome': 'agy'}]))
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: 'Não foi possível consultar' in form.aviso.text())
        self.assertEqual([form.agente.itemText(i) for i in range(form.agente.count())], ['claude', 'codex'])

    def test_falha_de_consulta_preserva_agentes_simples(self):
        (self.raiz / 'perfis.json').write_text('inválido')
        self.janela.nova_tarefa()
        form = self.janela.formulario
        aguardar(lambda: 'Não foi possível consultar' in form.aviso.text())
        self.assertEqual([form.agente.itemText(i) for i in range(form.agente.count())], ['claude', 'codex'])

    def test_criar_comando_ausente_permite_tentar_novamente(self):
        self.criar_comando.unlink()
        self.janela.nova_tarefa()
        form = self.janela.formulario
        form.modo.setCurrentText('Personalizado')
        form.projeto.setText(str(self.raiz))
        form.pedido.setPlainText('Pedido preservado')
        form.criar()
        aguardar(lambda: not form.conferindo)
        self.assertIn('Não foi possível iniciar', form.erro.text())
        self.assertEqual(form.pedido.toPlainText(), 'Pedido preservado')
        self.assertTrue(form.enviar.isEnabled())

    def test_waybar_estados_erro_e_texto_escapado(self):
        args = Namespace(real=True, jangada=self.raiz, estado=self.estado)
        resultado = barra(args)
        self.assertEqual(resultado['class'], 'aguardando')
        self.assertIn('Tarefas 2', resultado['text'])
        self.assertIn('1 precisa da sua resposta', resultado['text'])
        self.assertNotIn('<img', resultado['tooltip'])
        self.lista.write_text('')
        self.assertEqual(barra(args)['class'], 'vazio')
        (self.raiz / 'falhar').touch()
        self.assertEqual(barra(args)['class'], 'erro')
        self.assertIn('erro', barra(args)['text'])
        self.assertEqual(resumo_barra({})['text'], 'Tarefas 0')
        prontas = dados.simuladas(0)
        for sessao in prontas.values():
            sessao.estado = 'concluido'
        self.assertEqual(resumo_barra(prontas)['text'], 'Tarefas 4 · 4 prontas para conferir')
        uma = dict(list(prontas.items())[:1])
        self.assertEqual(resumo_barra(uma)['text'], 'Tarefas 1 · 1 pronta para conferir')
        self.assertEqual(resumo_barra(uma)['class'], 'concluido')

    def test_segundo_clique_reutiliza_janela_e_abre_formulario(self):
        servidor = QLocalServer(APP)
        nome = str(self.raiz / ('jangada-teste-' + uuid.uuid4().hex))
        self.assertTrue(servidor.listen(nome))
        servidor.newConnection.connect(lambda: receber(servidor, self.janela))
        try:
            self.assertTrue(encaminhar(nome, nova=True))
            aguardar(lambda: self.janela.formulario is not None)
            form = self.janela.formulario
            form.pedido.setPlainText('Rascunho do primeiro clique')
            form.hide()
            self.assertTrue(encaminhar(nome, nova=True))
            aguardar(form.isVisible)
            self.assertIs(form, self.janela.formulario)
            self.assertEqual(form.pedido.toPlainText(), 'Rascunho do primeiro clique')
        finally:
            servidor.close()
            servidor.deleteLater()

    def test_soquete_sem_confirmacao_nao_indica_sucesso(self):
        servidor = QLocalServer(APP)
        nome = str(self.raiz / 'sem-confirmacao')
        self.assertTrue(servidor.listen(nome))
        try:
            self.assertFalse(encaminhar(nome))
        finally:
            servidor.close()

    def test_pasta_do_soquete_rejeita_link_e_permissao_aberta(self):
        pasta = self.raiz / 'jangada-tarefas'
        pasta.rmdir()
        pasta.symlink_to(self.estado, target_is_directory=True)
        with self.assertRaises(ValueError):
            central.nome_soquete(self.raiz, self.estado, True)
        pasta.unlink()
        pasta.mkdir(mode=0o755)
        with self.assertRaises(ValueError):
            central.nome_soquete(self.raiz, self.estado, True)
        pasta.chmod(0o700)
        nome = central.nome_soquete(self.raiz, self.estado, True)
        self.assertEqual(Path(nome).parent, pasta)

    def test_importacao_interna_informa_causa_sem_pedir_qt(self):
        codigo = ('import sys, types, central; '
                  'sys.modules["janela"] = types.ModuleType("janela"); central.main()')
        resultado = subprocess.run(
            [sys.executable, '-c', codigo, '--real', '--jangada', str(self.raiz),
             '--estado', str(self.estado)], capture_output=True, text=True, timeout=5,
            env=dict(os.environ, PYTHONPATH=str(Path(central.__file__).parent)))
        self.assertNotEqual(resultado.returncode, 0)
        self.assertIn('falha ao importar janela', resultado.stderr)
        self.assertNotIn('instale python-pyqt6', resultado.stderr)

    def test_cli_waybar_sem_display(self):
        ambiente = dict(os.environ, QT_QPA_PLATFORM='inexistente')
        resposta = subprocess.run([sys.executable, str(Path(central.__file__)), '--waybar'], capture_output=True, text=True, env=ambiente, timeout=5)
        self.assertEqual(resposta.returncode, 0, resposta.stderr)
        self.assertEqual(json.loads(resposta.stdout)['class'], 'aguardando')

    def test_previa_da_selecao_antiga_nao_substitui_a_atual(self):
        self.janela.previa_alvo = ('projeto--um', 'hoje', '')
        self.janela.selecionar_nome('projeto--dois')
        self.janela.atividade.setPlainText('Atividade da segunda sessão')
        with patch.object(self.janela.previa, 'readAllStandardOutput', return_value=b'Atividade antiga'):
            self.janela.previa_fim(0, QProcess.ExitStatus.NormalExit)
        self.assertEqual(self.janela.atividade.toPlainText(), 'Atividade da segunda sessão')

    def test_previa_mostra_opcoes_no_fim_sem_perder_leitura_anterior(self):
        aguardar(lambda: self.janela.previa.state() == QProcess.ProcessState.NotRunning)
        self.janela.show()
        APP.processEvents()
        conteudo = '\n'.join([f'Etapa {i}' for i in range(60)] + ['Como continuar?', '1. Ajustar contador', '2. Ajustar janela'])
        self.janela.previa_alvo = ('projeto--um', 'hoje', '')
        with patch.object(self.janela.previa, 'readAllStandardOutput', return_value=conteudo.encode()):
            self.janela.previa_fim(0, QProcess.ExitStatus.NormalExit)
        APP.processEvents()
        barra = self.janela.atividade.verticalScrollBar()
        self.assertGreater(barra.maximum(), 0)
        self.assertEqual(barra.value(), barra.maximum())
        barra.setValue(10)
        with patch.object(self.janela.previa, 'readAllStandardOutput', return_value=(conteudo + '\nEscolha uma opção').encode()):
            self.janela.previa_fim(0, QProcess.ExitStatus.NormalExit)
        APP.processEvents()
        self.assertEqual(barra.value(), 10)

    def test_cli_reutiliza_processo_existente(self):
        pronta = self.raiz / 'pronta'
        nova = self.raiz / 'nova'
        codigo = "\nfrom pathlib import Path\nimport os\nimport janela\nimport central\nmostrar = janela.Janela.show\nformulario = janela.Janela.nova_tarefa\ndef show(self):\n    mostrar(self)\n    Path(os.environ['PILOTO_TESTE_PRONTA']).touch()\ndef nova_tarefa(self):\n    formulario(self)\n    Path(os.environ['PILOTO_TESTE_NOVA']).touch()\njanela.Janela.show = show\njanela.Janela.nova_tarefa = nova_tarefa\ncentral.main()\n"
        argumentos = ['--real', '--jangada', str(self.raiz), '--estado', str(self.estado)]
        ambiente = dict(os.environ, PILOTO_TESTE_PRONTA=str(pronta), PILOTO_TESTE_NOVA=str(nova), PYTHONPATH=str(Path(janela.__file__).parent))
        processo = subprocess.Popen([sys.executable, '-c', codigo, *argumentos], env=ambiente, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            aguardar(pronta.exists)
            resposta = subprocess.run([sys.executable, str(Path(central.__file__)), *argumentos, '--mostrar', '--nova'], capture_output=True, timeout=4, env=dict(os.environ, QT_QPA_PLATFORM='inexistente'))
            self.assertEqual(resposta.returncode, 0, resposta.stderr)
            aguardar(nova.exists)
            self.assertIsNone(processo.poll())
        finally:
            processo.terminate()
            try:
                processo.wait(timeout=4)
            except subprocess.TimeoutExpired:
                processo.kill()
                processo.wait(timeout=4)


    # Onde parou e faixa do último coordenador -------------------------------

    def coordenadores_onde_parou(self, *registros):
        (self.raiz / 'coordenadores.json').write_text(json.dumps(dict(versao=1, coordenadores=list(registros))))

    @staticmethod
    def registro_coordenador(nome, **campos):
        base = dict(sessao=f'{nome}--coordenador', projeto=f'/tmp/{nome}', provedor='claude', estado='encerrado',
                    ultima_linha='Claude encerrado (prompt_input_exit)', atualizado='2026-11-30T10:00:00-03:00',
                    viva=False, ciclo='aberta', atuacao_id=f'{nome}-1', retomavel=True, tarefas=[])
        base.update(campos)
        return base

    def test_onde_parou_campos_validos_e_invalidos(self):
        from coordenadores import ler_coordenadores
        def consulta(**campos):
            return json.dumps(dict(versao=1, coordenadores=[self.registro_coordenador('core', **campos)]))
        lista = ler_coordenadores(consulta(onde_parou='## O que falta\n- etapa 3', onde_parou_em='2026-12-01T09:30:00-03:00'))
        self.assertEqual(lista[0]['onde_parou'], '## O que falta\n- etapa 3')
        self.assertEqual(lista[0]['onde_parou_em'], '2026-12-01T09:30:00-03:00')
        self.assertNotIn('onde_parou', ler_coordenadores(consulta())[0])
        ler_coordenadores(consulta(onde_parou='x' * 2000, onde_parou_em='y' * 64))
        for campo, valor in (('onde_parou', 'x' * 2001), ('onde_parou', 7), ('onde_parou', ['texto']),
                             ('onde_parou_em', 'y' * 65), ('onde_parou_em', 20261201), ('onde_parou_em', {'a': 1})):
            with self.subTest(campo=campo, valor=str(valor)[:20]):
                with self.assertRaisesRegex(ValueError, f'Campo {campo} '):
                    ler_coordenadores(consulta(**{campo: valor}))

    def test_onde_parou_limpo_em_texto_puro_e_com_data(self):
        from coordenadores import texto_limpo
        bruto = '## O que falta\r\n- <b>etapa</b> \x1b[31m3\x07\n\t- revisar ‮abc⁦def⁩ fim'
        esperado = '## O que falta\n- <b>etapa</b> [31m3\n    - revisar abcdef\nfim'
        self.assertEqual(texto_limpo(bruto), esperado)
        self.coordenador_falso()
        self.coordenadores_onde_parou(self.registro_coordenador('core', onde_parou=bruto,
                                                                onde_parou_em='2026-12-01T09:30:00-03:00'))
        coluna = self.carregar_coordenadores()
        self.assertEqual(coluna.atual, 'core--coordenador')
        bloco = coluna.onde_texto
        self.assertIsInstance(bloco, QPlainTextEdit)
        self.assertTrue(bloco.isReadOnly())
        self.assertEqual(bloco.toPlainText(), esperado)
        self.assertIn('<b>etapa</b>', bloco.toPlainText())
        self.assertIn('&lt;b&gt;etapa&lt;/b&gt;', bloco.document().toHtml())
        self.assertEqual(bloco.accessibleName(), 'Onde parou do coordenador')
        flags = bloco.textInteractionFlags()
        self.assertTrue(flags & Qt.TextInteractionFlag.TextSelectableByMouse)
        self.assertTrue(flags & Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.assertFalse(flags & Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self.assertEqual(coluna.onde_titulo.text(), 'Onde parou')
        self.assertEqual(coluna.onde_em.text(), 'Registrado em ' + rodadas.data('2026-12-01T09:30:00-03:00'))
        self.assertFalse(coluna.onde_em.isHidden())
        # Ordem do painel, de cima para baixo: situação, ações, onde parou, última linha e caixa.
        self.janela.resize(1200, 780)
        self.janela.show()
        self.janela.mostrar_coordenadores()
        APP.processEvents()
        def topo(peca):
            return peca.mapTo(coluna, peca.rect().topLeft()).y()
        # Ações na linha do nome; "Registrado em" na linha do título; área compacta abaixo do bloco.
        self.assertLessEqual(abs(topo(coluna.ir) - topo(coluna.nome)), 12)
        self.assertLess(topo(coluna.ir), topo(coluna.situacao))
        self.assertLess(topo(coluna.situacao), topo(coluna.onde_titulo))
        self.assertLessEqual(abs(topo(coluna.onde_titulo) - topo(coluna.onde_em)), 4)
        self.assertLess(topo(coluna.onde_em), topo(bloco))
        self.assertLess(topo(bloco), topo(coluna.ultima))
        self.assertLess(topo(coluna.ultima), topo(coluna.atualizado))
        self.assertLess(topo(coluna.atualizado), topo(coluna.caixa))
        for quando in ('ontem', '2026-12-01T09:30:00', 'z' * 64):
            with self.subTest(quando=quando):
                self.coordenadores_onde_parou(self.registro_coordenador('core', onde_parou='Falta a etapa 3',
                                                                        onde_parou_em=quando))
                self.carregar_coordenadores()
                self.assertEqual(bloco.toPlainText(), 'Falta a etapa 3')
                self.assertTrue(coluna.onde_em.isHidden())
                self.assertNotIn('Registrado', coluna.onde_em.text())

    def test_onde_parou_e_a_maior_area_do_painel_e_rola_sozinho(self):
        self.coordenador_falso()
        exemplo = json.loads((Path(__file__).resolve().parents[1]
                              / 'docs/previas/coordenadores-20261202/exemplo.json').read_text())
        # Horários trazidos para agora, como a prévia faz com --agora: sem o aviso de sinal antigo.
        deslocamento = datetime.now().astimezone() - datetime.fromisoformat('2026-12-02T10:00:00-03:00')
        for c in exemplo['coordenadores']:
            for campo in ('atualizado', 'onde_parou_em'):
                if c.get(campo):
                    c[campo] = (datetime.fromisoformat(c[campo]) + deslocamento).isoformat()
        (self.raiz / 'coordenadores.json').write_text(json.dumps(exemplo, ensure_ascii=False))
        coluna = self.carregar_coordenadores()
        self.escolher_coordenador(coluna, 'horta-comunitaria--coordenador')
        self.janela.resize(1200, 780)
        self.janela.show()
        self.janela.mostrar_coordenadores()
        APP.processEvents()
        self.assertFalse(coluna.estreito)
        self.assertTrue(coluna.titulo.isHidden(), 'na aba o título repetiria o nome da aba')
        # Com o exemplo da prévia, pelo menos 12 linhas de "Onde parou" à vista, sem rolar a aba.
        self.assertGreaterEqual(coluna.onde_texto.linhas_visiveis(), 12)
        self.assertGreater(coluna.onde_texto.verticalScrollBar().maximum(), 0)
        self.assertEqual(coluna.rolagem_painel.verticalScrollBar().maximum(), 0)
        outras = (coluna.caixa, coluna.situacao, coluna.aviso, coluna.ultima, coluna.contagem, coluna.nome)
        self.assertGreater(coluna.onde_texto.height(), 2 * max(peca.height() for peca in outras))
        # Ações no topo e caixa na base, visíveis sem rolar.
        visivel = coluna.rolagem_painel.viewport().height()
        base = coluna.caixa.mapTo(coluna.conteudo, coluna.caixa.rect().bottomLeft()).y()
        self.assertLessEqual(base, visivel)
        self.assertGreater(base, visivel - 40)
        # Área compacta: última linha e contagem numa linha cada, com o texto inteiro na dica.
        self.assertFalse(coluna.ultima.wordWrap() or coluna.contagem.wordWrap())
        self.assertIn('Conferindo o plano', coluna.ultima.toolTip())
        self.assertTrue(coluna.ultima.toolTip().startswith('<qt>'))
        # Sem "Onde parou", o vão ocupa a sobra e a caixa continua na base.
        exemplo['coordenadores'][0].pop('onde_parou')
        (self.raiz / 'coordenadores.json').write_text(json.dumps(exemplo, ensure_ascii=False))
        self.carregar_coordenadores()
        APP.processEvents()
        self.assertTrue(coluna.onde_texto.isHidden())
        self.assertFalse(coluna.vao.isHidden())
        base = coluna.caixa.mapTo(coluna.conteudo, coluna.caixa.rect().bottomLeft()).y()
        self.assertGreater(base, visivel - 40)

    def test_status_da_consulta_abaixo_da_lista_na_aba_larga(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna = self.carregar_coordenadores()
        self.janela.resize(1200, 780)
        self.janela.show()
        self.janela.mostrar_coordenadores()
        APP.processEvents()
        self.assertGreaterEqual(coluna.esquerda.indexOf(coluna.status), 0)
        self.assertGreater(coluna.status.mapTo(coluna, coluna.status.rect().topLeft()).y(),
                           coluna.arvore.mapTo(coluna, coluna.arvore.rect().topLeft()).y())
        self.janela.resize(700, 460)
        APP.processEvents()
        self.assertGreaterEqual(coluna.topo.indexOf(coluna.status), 0)
        self.assertFalse(coluna.status.isHidden())
        self.janela.resize(1440, 900)
        APP.processEvents()
        self.assertTrue(coluna.titulo.isHidden(), 'na aba o título não repete o nome da aba')
        self.assertGreaterEqual(coluna.esquerda.indexOf(coluna.status), 0)

    def test_item_selecionado_tem_barra_lateral(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna = self.carregar_coordenadores()
        self.janela.resize(1200, 780)
        self.janela.show()
        self.janela.mostrar_coordenadores()
        self.escolher_coordenador(coluna, 'caderno--coordenador')
        APP.processEvents()
        imagem = coluna.arvore.viewport().grab().toImage()
        retangulo = coluna.arvore.visualItemRect(coluna.itens[('coord', 'caderno--coordenador')])
        _, primaria, _ = coluna.cores()
        meio = retangulo.center().y()
        self.assertEqual(imagem.pixelColor(retangulo.x() + 1, meio).name(), primaria)
        outro = coluna.arvore.visualItemRect(coluna.itens[('coord', 'horta--coordenador')])
        self.assertNotEqual(imagem.pixelColor(outro.x() + 1, outro.center().y()).name(), primaria)

    def test_onde_parou_sem_registro_e_agy(self):
        self.coordenador_falso()
        for provedor, campos, esperado in (
                ('claude', {}, 'Onde parou: sem registro'),
                ('claude', dict(onde_parou=''), 'Onde parou: sem registro'),
                ('codex', dict(onde_parou=' \x1b‮\n\t\x07 '), 'Onde parou: sem registro'),
                ('agy', {}, 'Onde parou: sem registro (o agy não envia a resposta final)')):
            with self.subTest(provedor=provedor, campos=campos):
                self.coordenadores_onde_parou(self.registro_coordenador('core', provedor=provedor,
                                                                        onde_parou_em='2026-12-01T09:30:00-03:00',
                                                                        **campos))
                coluna = self.carregar_coordenadores()
                self.assertEqual(coluna.onde_titulo.text(), esperado)
                self.assertTrue(coluna.onde_texto.isHidden())
                self.assertTrue(coluna.onde_em.isHidden())

    def test_sem_campos_novos_painel_igual_ao_de_antes(self):
        from coordenadores import ESTADOS_COORD
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna = self.carregar_coordenadores()
        self.escolher_coordenador(coluna, 'horta--coordenador')
        glifo = ESTADOS_COORD['aguardando'][1]
        self.assertEqual(coluna.situacao.text(), f'{glifo} esperando você · sessão horta--coordenador\nProjeto: /tmp/horta')
        self.assertEqual(coluna.ultima.text(), 'Última linha: Pedido de permissão aberto')
        self.assertEqual(coluna.atualizado.text(), 'Atualizado em ' + rodadas.data('2026-10-17T10:00:00-03:00'))
        self.assertEqual(coluna.contagem.accessibleDescription(),
                         '\n'.join(self.janela.operacional.contagem_do_caminho('/tmp/horta')))
        self.assertEqual(coluna.aviso.text().split(' Este registro')[0], 'O coordenador espera resposta no terminal.')
        self.assertEqual(coluna.onde_titulo.text(), 'Onde parou: sem registro')
        self.assertTrue(coluna.onde_texto.isHidden() and coluna.onde_em.isHidden())
        self.assertEqual(coluna.itens[('coord', 'horta--coordenador')].text(0), 'horta · Claude')
        self.assertEqual(coluna.itens[('coord', 'horta--coordenador')].text(1), f'{glifo} esperando você')
        # Sem campos de ciclo, nenhuma atuação aberta: a faixa não aparece.
        self.assertTrue(coluna.faixa_ultimo.isHidden())

    def test_ordem_abertas_mais_recentes_primeiro_e_selecao_inicial(self):
        self.coordenador_falso()
        self.coordenadores_onde_parou(
            self.registro_coordenador('antiga', atualizado='2026-11-28T10:00:00-03:00'),
            self.registro_coordenador('fechada', ciclo='encerrada', retomavel=False,
                                      atualizado='2026-12-01T11:00:00-03:00'),
            self.registro_coordenador('sem-hora', atualizado=None),
            self.registro_coordenador('recente', atualizado='2026-11-30T23:00:00-03:00'))
        coluna = self.carregar_coordenadores()
        ordem = self.coordenadores_na_lista(coluna)
        self.assertEqual(ordem, ['recente--coordenador', 'antiga--coordenador', 'sem-hora--coordenador',
                                 'fechada--coordenador'])
        self.assertEqual(coluna.chave(), ('coord', 'recente--coordenador'))
        self.assertFalse(coluna.painel.isHidden())
        self.escolher_coordenador(coluna, 'fechada--coordenador')
        self.carregar_coordenadores()
        self.assertEqual(coluna.chave(), ('coord', 'fechada--coordenador'))

    def test_ordem_empate_segue_a_consulta(self):
        from coordenadores import ordenar
        mesma = '2026-11-30T10:00:00-03:00'
        lista = [self.registro_coordenador(n, atualizado=mesma) for n in ('b', 'a', 'c')]
        self.assertEqual([c['sessao'] for c in ordenar(lista)], ['b--coordenador', 'a--coordenador', 'c--coordenador'])

    # Grupos, faixa "Só você faz" e coluna única (proposta A+C) ---------------

    def grupos_da_lista(self, coluna):
        """Título, se está aberto e as sessões de cada grupo, na ordem da lista."""
        grupos = []
        for i in range(coluna.arvore.topLevelItemCount()):
            grupo = coluna.arvore.topLevelItem(i)
            grupos.append((grupo.text(0), grupo.isExpanded(),
                           [grupo.child(j).data(0, Qt.ItemDataRole.UserRole)[1] for j in range(grupo.childCount())]))
        return grupos

    @staticmethod
    def sem_ciclo(registro):
        """Registro de um Core sem os campos de ciclo."""
        return {campo: valor for campo, valor in registro.items() if campo not in ('ciclo', 'atuacao_id', 'retomavel')}

    def registros_dos_grupos(self):
        r = self.registro_coordenador
        return (r('ativo', estado='trabalhando', viva=True, retomavel=False, atualizado='2026-12-02T09:57:00-03:00'),
                r('recente', atualizado='2026-11-30T10:00:00-03:00'),
                r('limite', atualizado='2026-11-25T10:00:00-03:00'),
                r('antigo', atualizado='2026-11-25T09:59:00-03:00'),
                r('sem-hora', atualizado=None),
                self.sem_ciclo(r('legado', atualizado='2026-11-01T10:00:00-03:00')),
                r('fechada', ciclo='encerrada', retomavel=False, atualizado='2026-12-01T11:00:00-03:00'))

    def test_grupos_ativos_parados_e_encerrados(self):
        from coordenadores import agrupar, estado_coordenador
        registros = self.registros_dos_grupos()
        self.assertEqual(estado_coordenador(registros[5]), 'parado')
        grupos = agrupar(registros, AGORA_COORDENADORES)
        self.assertEqual({nome: [c['sessao'][:-len('--coordenador')] for c in lista] for nome, lista in grupos.items()},
                         {'ativos': ['ativo', 'recente', 'limite'], 'parados': ['antigo', 'sem-hora', 'legado'],
                          'encerrados': ['fechada']})
        self.coordenador_falso()
        self.coordenadores_onde_parou(*registros)
        coluna = self.carregar_coordenadores()
        self.assertEqual(self.grupos_da_lista(coluna), [
            ('▾ Ativos (3)', True, ['ativo--coordenador', 'recente--coordenador', 'limite--coordenador']),
            ('▸ Parados há mais de 7 dias (3)', False,
             ['antigo--coordenador', 'sem-hora--coordenador', 'legado--coordenador']),
            ('▸ Encerrados (1)', False, ['fechada--coordenador'])])
        grupo = coluna.itens[('grupo', 'parados')]
        self.assertFalse(grupo.flags() & Qt.ItemFlag.ItemIsSelectable)
        # Sem parados nem encerrados, só o grupo Ativos; sem coordenador, nenhum grupo.
        self.coordenadores_onde_parou(registros[0])
        self.carregar_coordenadores()
        self.assertEqual(self.grupos_da_lista(coluna), [('▾ Ativos (1)', True, ['ativo--coordenador'])])
        self.coordenadores_onde_parou()
        self.carregar_coordenadores()
        self.assertEqual(coluna.arvore.topLevelItemCount(), 0)
        self.assertEqual(coluna.seletor.count(), 0)

    def test_grupo_recolhido_pelo_dono_continua_recolhido_na_consulta(self):
        self.coordenador_falso()
        self.coordenadores_onde_parou(*self.registros_dos_grupos())
        coluna = self.carregar_coordenadores()
        self.janela.resize(1200, 780)
        self.janela.show()
        QTest.qWaitForWindowExposed(self.janela)
        self.janela.mostrar_coordenadores()
        APP.processEvents()
        self.escolher_coordenador(coluna, 'antigo--coordenador')
        parados = coluna.itens[('grupo', 'parados')]
        self.assertTrue(parados.isExpanded(), 'a escolha explícita abre o grupo')
        coluna.clicar(parados)
        self.assertFalse(parados.isExpanded())
        self.carregar_coordenadores()
        APP.processEvents()
        parados = coluna.itens[('grupo', 'parados')]
        self.assertFalse(parados.isExpanded(), 'a consulta não desfaz o recolhimento')
        self.assertTrue(parados.text(0).startswith('▸ '))
        self.assertEqual(coluna.atual, 'antigo--coordenador')
        self.assertEqual(coluna.chave(), ('coord', 'antigo--coordenador'))
        # "Ver onde parou" é escolha explícita: abre o grupo de novo.
        coluna.selecionar('antigo--coordenador')
        self.assertTrue(coluna.itens[('grupo', 'parados')].isExpanded())

    def test_coluna_estreita_sem_rolagem_horizontal(self):
        self.coordenador_falso()
        self.coordenadores_onde_parou(*self.registros_dos_grupos())
        coluna = self.carregar_coordenadores()
        self.janela.resize(700, 700)
        self.janela.show()
        self.janela.mostrar_coordenadores()
        QTest.qWaitForWindowExposed(self.janela)
        APP.processEvents()
        self.assertLess(coluna.width(), 900)
        self.assertTrue(coluna.estreito)
        self.assertEqual(coluna.atual, 'ativo--coordenador')
        self.assertTrue(coluna.atualizado.text() and coluna.consultada.text())
        # Horários empilhados, um por linha, com o texto inteiro na dica.
        self.assertGreater(coluna.consultada.mapTo(coluna, coluna.consultada.rect().topLeft()).y(),
                           coluna.atualizado.mapTo(coluna, coluna.atualizado.rect().topLeft()).y())
        self.assertIn(coluna.consultada.accessibleDescription(), coluna.consultada.toolTip())
        self.assertEqual(coluna.rolagem_painel.horizontalScrollBar().maximum(), 0)
        self.assertLessEqual(coluna.conteudo.width(), coluna.rolagem_painel.viewport().width())
        for largura, altura in ((1200, 780), (1440, 900)):
            self.janela.resize(largura, altura)
            self.janela.mostrar_coordenadores()
            APP.processEvents()
            self.assertFalse(coluna.estreito)
            self.assertEqual(coluna.atualizado.mapTo(coluna, coluna.atualizado.rect().topLeft()).y(),
                             coluna.consultada.mapTo(coluna, coluna.consultada.rect().topLeft()).y())

    def test_grupo_recolhido_abre_com_clique_teclado_e_escolha(self):
        self.coordenador_falso()
        self.coordenadores_onde_parou(*self.registros_dos_grupos())
        coluna = self.carregar_coordenadores()
        self.janela.resize(1200, 780)
        self.janela.show()
        QTest.qWaitForWindowExposed(self.janela)
        self.janela.mostrar_coordenadores()
        APP.processEvents()
        parados = coluna.itens[('grupo', 'parados')]
        coluna.clicar(parados)
        self.assertTrue(parados.isExpanded())
        self.assertTrue(parados.text(0).startswith('▾ '))
        self.carregar_coordenadores()
        parados = coluna.itens[('grupo', 'parados')]
        self.assertTrue(parados.isExpanded(), 'o grupo aberto continua aberto entre consultas')
        coluna.arvore.setFocus()
        coluna.arvore.setCurrentItem(parados)
        QTest.keyClick(coluna.arvore, Qt.Key.Key_Return)
        self.assertFalse(parados.isExpanded())
        self.assertTrue(parados.text(0).startswith('▸ '))
        # Item de grupo como atual não troca nem esvazia o painel.
        self.assertEqual(coluna.atual, 'ativo--coordenador')
        self.assertFalse(coluna.painel.isHidden())
        QTest.keyClick(coluna.arvore, Qt.Key.Key_Space)
        self.assertTrue(parados.isExpanded())
        QTest.keyClick(coluna.arvore, Qt.Key.Key_Space)
        encerrados = coluna.itens[('grupo', 'encerrados')]
        self.assertFalse(encerrados.isExpanded())
        self.escolher_coordenador(coluna, 'fechada--coordenador')
        self.assertTrue(encerrados.isExpanded(), 'escolher um coordenador de grupo recolhido abre o grupo')
        self.assertEqual(coluna.atual, 'fechada--coordenador')

    def test_primeiro_ativo_abre_selecionado_e_escolha_continua(self):
        self.coordenador_falso()
        r = self.registro_coordenador
        # Na ordem da Central o parado vem antes (tem horário); a seleção inicial é a do primeiro ativo.
        registros = (r('sem-hora-viva', estado='trabalhando', viva=True, retomavel=False, atualizado=None),
                     r('parado', atualizado='2026-11-10T10:00:00-03:00'))
        self.coordenadores_onde_parou(*registros)
        coluna = self.carregar_coordenadores()
        self.assertEqual([c['sessao'] for c in coluna.lista], ['parado--coordenador', 'sem-hora-viva--coordenador'])
        self.assertEqual(coluna.chave(), ('coord', 'sem-hora-viva--coordenador'))
        self.escolher_coordenador(coluna, 'parado--coordenador')
        self.carregar_coordenadores()
        self.assertEqual(coluna.chave(), ('coord', 'parado--coordenador'))
        self.assertEqual(coluna.seletor.currentData(), 'parado--coordenador')
        self.assertTrue(coluna.itens[('grupo', 'parados')].isExpanded())
        # Sem ativo, nada é escolhido sozinho.
        coluna.ja_escolheu = False
        coluna.atual = None
        coluna.arvore.setCurrentItem(None)
        self.coordenadores_onde_parou(registros[1])
        self.carregar_coordenadores()
        self.assertIsNone(coluna.atual)
        self.assertTrue(coluna.painel.isHidden())
        self.assertFalse(coluna.escolha.isHidden())

    def test_tarefas_filhas_sempre_com_glifo_e_texto(self):
        self.coordenador_falso()
        self.lista.write_text('aguardando\tprojeto--um\t/tmp/projeto\thoje\tagente/um\tTarefa um\n'
                              'trabalhando\tprojeto--dois\t/tmp/projeto\thoje\tagente/dois\tTarefa dois\n'
                              'concluido\tprojeto--tres\t/tmp/projeto\thoje\tagente/tres\tTarefa três\n'
                              'interrompido\tprojeto--quatro\t/tmp/projeto\thoje\tagente/quatro\tTarefa quatro\n')
        self.janela.atualizar()
        self.esperar_consulta()
        tarefas = [dict(sessao=n, viva=True) for n in ('projeto--um', 'projeto--dois', 'projeto--tres',
                                                         'projeto--quatro', 'sem-lista')]
        tarefas.append(dict(sessao='antiga', viva=False))
        self.coordenadores_onde_parou(self.registro_coordenador('core', tarefas=tarefas))
        coluna = self.carregar_coordenadores()
        textos = {t['sessao']: coluna.itens[('tarefa', t['sessao'], 'core--coordenador')].text(1) for t in tarefas}
        self.assertEqual(textos, {'projeto--um': 'Ⅱ Precisa da sua resposta', 'projeto--dois': '↻ Em execução',
                                  'projeto--tres': '⌕ Pronto para conferir', 'projeto--quatro': '× Interrompida',
                                  'sem-lista': '? sem dado', 'antiga': '○ Sem sessão ativa'})
        filho = coluna.itens[('tarefa', 'projeto--um', 'core--coordenador')]
        self.assertEqual(filho.parent(), coluna.itens[('coord', 'core--coordenador')])
        self.assertEqual(filho.data(0, Qt.ItemDataRole.UserRole + 1), 'Ⅱ Precisa da sua resposta')
        self.assertEqual(filho.data(0, Qt.ItemDataRole.AccessibleTextRole), 'projeto--um, Ⅱ Precisa da sua resposta')
        coord = coluna.itens[('coord', 'core--coordenador')]
        self.assertTrue(coord.data(0, Qt.ItemDataRole.UserRole + 1).startswith('○ aguardando retomada · '))
        # A dica do Qt interpreta marcação: o texto do registro vai escapado.
        self.coordenadores_onde_parou(self.registro_coordenador('core', projeto='/tmp/a<i>b', tarefas=tarefas))
        self.carregar_coordenadores()
        dica = coluna.itens[('coord', 'core--coordenador')].toolTip(0)
        self.assertIn('a&lt;i&gt;b · Claude', dica)
        self.assertNotIn('<i>', dica)

    def test_faixa_so_voce_faz_so_com_coordenador_esperando(self):
        self.coordenador_falso()
        r = self.registro_coordenador
        trabalhando = r('caderno', estado='trabalhando', viva=True, retomavel=False)
        esperando = r('horta', estado='aguardando', viva=True, retomavel=False)
        self.coordenadores_onde_parou(trabalhando, esperando)
        coluna = self.carregar_coordenadores()
        self.assertIs(self.janela.faixa, coluna.faixa_voce)
        self.assertFalse(coluna.faixa_voce.isHidden())
        self.assertEqual(coluna.faixa_voce.text(), 'Ⅱ Só você faz: responder ao coordenador de horta')
        self.assertEqual(coluna.faixa_voce.textFormat(), Qt.TextFormat.PlainText)
        self.assertNotIn('commit', coluna.faixa_voce.text())
        self.coordenadores_onde_parou(trabalhando, esperando, r('mapa', estado='aguardando', viva=True))
        self.carregar_coordenadores()
        self.assertEqual(coluna.faixa_voce.text(),
                         'Ⅱ Só você faz: responder a 2 coordenadores (horta, mapa)')
        self.falhar_coordenadores()
        self.carregar_coordenadores()
        self.assertTrue(coluna.faixa_voce.isHidden(), 'com a consulta falha a faixa não afirma nada')
        (self.raiz / 'coordenadores-erro').unlink()
        self.coordenadores_onde_parou(trabalhando)
        self.carregar_coordenadores()
        self.assertTrue(coluna.faixa_voce.isHidden())
        self.assertEqual(coluna.faixa_voce.text(), '')

    def test_retomar_so_aparece_em_coordenador_parado(self):
        self.coordenador_falso()
        r = self.registro_coordenador
        self.coordenadores_onde_parou(r('parado'), r('vivo', estado='trabalhando', viva=True, retomavel=False),
                                      r('fechada', ciclo='encerrada', retomavel=False),
                                      self.sem_ciclo(r('legado', estado='trabalhando', viva=True)))
        coluna = self.carregar_coordenadores()
        for sessao, aparece in (('parado', True), ('vivo', False), ('fechada', False), ('legado', False)):
            with self.subTest(sessao=sessao):
                self.escolher_coordenador(coluna, f'{sessao}--coordenador')
                self.assertEqual(not coluna.retomar.isHidden(), aparece)
                self.assertFalse(coluna.finalizar.isHidden() and not coluna.estreito)
                self.assertNotIn('Retomar', [a.text() for a in coluna.menu.actions()])

    def test_coluna_unica_abaixo_de_900_com_seletor_e_mais(self):
        self.coordenador_falso()
        self.coordenadores_falsos()
        coluna = self.carregar_coordenadores()
        self.escolher_coordenador(coluna, 'horta--coordenador')
        # Altura acima do modo baixo: o painel da coluna única inteiro, sem Detalhes recolhido.
        self.janela.resize(700, 700)
        self.janela.show()
        QTest.qWaitForWindowExposed(self.janela)
        self.janela.activateWindow()
        self.janela.mostrar_coordenadores()
        APP.processEvents()
        self.assertLess(coluna.width(), 900)
        self.assertTrue(coluna.estreito)
        self.assertFalse(coluna.compacto)
        self.assertTrue(coluna.detalhes.isHidden())
        self.assertTrue(coluna.tarefas.isVisible() and coluna.situacao.isVisible() and coluna.nome.isVisible())
        self.assertTrue(coluna.arvore.isHidden())
        self.assertFalse(coluna.seletor.isHidden())
        self.assertEqual(coluna.seletor.accessibleName(), 'Coordenador')
        textos = [coluna.seletor.itemText(i) for i in range(coluna.seletor.count())]
        self.assertEqual(textos, ['Ativos (2)', 'Ⅱ horta · esperando você', '↻ caderno · trabalhando'])
        self.assertFalse(coluna.seletor.model().item(0).isEnabled())
        self.assertEqual(coluna.seletor.currentData(), 'horta--coordenador')
        self.assertFalse(coluna.tarefas.isHidden())
        self.assertIn('projeto--um', coluna.tarefas.text())
        self.assertTrue(coluna.ir.isHidden() and coluna.finalizar.isHidden())
        self.assertFalse(coluna.mais.isHidden())
        self.assertEqual(coluna.mais.accessibleName(), 'Mais ações do coordenador')
        self.assertEqual([a.text() for a in coluna.menu.actions()], ['Ir para a janela', 'Finalizar atuação'])
        self.assertTrue(coluna.menu.actions()[0].isEnabled())
        coluna.seletor.setCurrentIndex(2)
        self.assertEqual(coluna.atual, 'caderno--coordenador')
        self.assertEqual(coluna.chave(), ('coord', 'caderno--coordenador'))
        coluna.menu.actions()[0].trigger()
        aguardar(lambda: (self.raiz / 'acao.json').exists() and coluna.foco.state() == QProcess.ProcessState.NotRunning)
        self.assertEqual(json.loads((self.raiz / 'acao.json').read_text()), ['--focar', 'caderno--coordenador'])
        (self.raiz / 'acao.json').unlink()
        # Atalhos de antes valem com os botões no menu.
        QTest.keyClick(self.janela, Qt.Key.Key_J, Qt.KeyboardModifier.AltModifier)
        aguardar(lambda: (self.raiz / 'acao.json').exists() and coluna.foco.state() == QProcess.ProcessState.NotRunning)
        QTest.keyClick(self.janela, Qt.Key.Key_1, Qt.KeyboardModifier.AltModifier)
        self.assertIs(APP.focusWidget(), coluna.seletor)
        QTest.keyClick(self.janela, Qt.Key.Key_M, Qt.KeyboardModifier.AltModifier)
        self.assertIs(APP.focusWidget(), coluna.caixa)
        self.janela.resize(1200, 780)
        APP.processEvents()
        self.assertFalse(coluna.estreito)
        self.assertFalse(coluna.arvore.isHidden())
        self.assertTrue(coluna.seletor.isHidden() and coluna.mais.isHidden() and coluna.tarefas.isHidden())
        self.assertFalse(coluna.ir.isHidden() or coluna.finalizar.isHidden())
        self.assertEqual(coluna.atual, 'caderno--coordenador')
        QTest.keyClick(self.janela, Qt.Key.Key_1, Qt.KeyboardModifier.AltModifier)
        self.assertIs(APP.focusWidget(), coluna.arvore)
        # Em 1440x900, Coordenadores continua na aba e mantém a visão larga com árvore.
        self.janela.resize(1440, 900)
        APP.processEvents()
        self.assertEqual(self.janela.centrais.indexOf(coluna), 2)
        self.assertGreaterEqual(coluna.width(), 900)
        self.assertFalse(coluna.estreito)

    # Janela baixa -----------------------------------------------------------

    def carregar_exemplo_da_previa(self):
        """Coordenadores do exemplo da prévia, com os horários trazidos para agora, e horta escolhida."""
        self.coordenador_falso()
        exemplo = json.loads((Path(__file__).resolve().parents[1]
                              / 'docs/previas/coordenadores-20261202/exemplo.json').read_text())
        deslocamento = datetime.now().astimezone() - datetime.fromisoformat('2026-12-02T10:00:00-03:00')
        for c in exemplo['coordenadores']:
            for campo in ('atualizado', 'onde_parou_em'):
                if c.get(campo):
                    c[campo] = (datetime.fromisoformat(c[campo]) + deslocamento).isoformat()
        (self.raiz / 'coordenadores.json').write_text(json.dumps(exemplo, ensure_ascii=False))
        coluna = self.carregar_coordenadores()
        self.escolher_coordenador(coluna, 'horta-comunitaria--coordenador')
        return coluna

    def medidas_do_topo(self):
        j = self.janela
        margens = j.layout_principal.contentsMargins()
        pecas = [j.cabecalho, j.marca, j.barra_abas, j.comandos, j.mais_comandos, j.nova,
                 j.centrais, j.faixa_cotas, j.status]
        return ((margens.left(), margens.top(), margens.right(), margens.bottom()), j.layout_principal.spacing(),
                [(p.geometry().getRect(), p.isVisible()) for p in pecas], j.faixa_cotas.text(),
                j.abas.minimumHeight())

    def test_topo_alto_com_cotas_longas(self):
        j = self.janela
        j.resize(1280, 900)
        j.show()
        bruto = self.cotas_dos_provedores()
        for i in range(10):
            extra = dict(bruto['provedores'][0], conta=f'conta-{i}')
            bruto['provedores'].append(extra)
        self.consultar_cotas(j, 'ok', bruto)
        assentar()
        # Cabeçalho único ocupa só uma linha no topo.
        self.assertLessEqual(j.centrais.mapTo(j, j.centrais.rect().topLeft()).y(), 90)
        self.assertGreaterEqual(j.faixa_cotas.mapTo(j, j.faixa_cotas.rect().topLeft()).y(),
                                j.centrais.mapTo(j, j.centrais.rect().bottomLeft()).y())
        self.assertFalse(j.faixa_cotas.wordWrap())
        self.assertLessEqual(j.faixa_cotas.height(), j.faixa_cotas.fontMetrics().lineSpacing() + 12)
        texto = self.faixa_visivel(j)
        self.assertIn('abaixo de 20%', texto)
        self.assertNotIn('jangada-router cotas', texto)
        self.assertIn('jangada-router cotas', j.faixa_cotas.toolTip())

    def test_rotulos_compactos_dos_coordenadores_usam_13_px_e_reticencias(self):
        coluna = self.carregar_exemplo_da_previa()
        j = self.janela
        j.show()
        j.mostrar_coordenadores()
        for largura, altura in ((1280, 900), (1080, 700)):
            with self.subTest(largura=largura):
                j.resize(largura, altura)
                assentar()
                for rotulo in coluna.findChildren(QLabel):
                    self.assertGreaterEqual(rotulo.font().pixelSize(), 13, rotulo.objectName())
                for rotulo in (coluna.ultima, coluna.atualizado, coluna.consultada, coluna.contagem):
                    texto = '<b>Texto longo</b> ' * 100
                    rotulo.definir(texto)
                    assentar()
                    self.assertTrue(rotulo.isVisible(), rotulo.objectName())
                    self.assertEqual(rotulo.textFormat(), Qt.TextFormat.PlainText)
                    self.assertTrue(rotulo.text().endswith('…'), rotulo.objectName())
                    self.assertLessEqual(rotulo.fontMetrics().horizontalAdvance(rotulo.text()),
                                         rotulo.contentsRect().width())
                    self.assertEqual(rotulo.accessibleDescription(), texto)
                    self.assertIn('&lt;b&gt;Texto longo&lt;/b&gt;', rotulo.toolTip())

    def test_coordenadores_priorizam_a_data_de_atualizacao(self):
        self.coordenador_falso()
        horario = datetime(2026, 12, 26, 17, 43).astimezone().isoformat()
        self.coordenadores_onde_parou(self.registro_coordenador('horta', atualizado=horario))
        coluna = self.carregar_coordenadores()
        j = self.janela
        j.show()
        j.mostrar_coordenadores()
        for largura, altura in ((1080, 700), (1280, 900)):
            with self.subTest(largura=largura):
                j.resize(largura, altura)
                assentar()
                self.assertEqual(coluna.atualizado.text(), 'Atualizado em 26/12/2026 17:43')
        coluna.atualizado.definir('Atualizado em ' + 'data longa ' * 100)
        coluna.consultada.definir('Última consulta válida: ' + 'data longa ' * 100)
        assentar()
        self.assertTrue(coluna.atualizado.text().endswith('…'))
        self.assertTrue(coluna.consultada.text().endswith('…'))

    def test_ultima_linha_copia_texto_inteiro_ou_selecao_parcial(self):
        coluna = self.carregar_exemplo_da_previa()
        j = self.janela
        j.resize(1080, 700)
        j.show()
        j.mostrar_coordenadores()
        rotulo = coluna.ultima
        prefixo = 'Última linha: '
        parcial = '<b>saída literal</b>'
        texto = prefixo + parcial + ' trecho longo ' * 100
        rotulo.definir(texto)
        rotulo.setFocus()
        assentar()
        self.assertTrue(rotulo.text().endswith('…'))

        def copiar_pelo_menu():
            menus = []

            def clicar_em_copiar():
                menu = APP.activePopupWidget()
                if isinstance(menu, QMenu):
                    menus.append(menu)
                    QTest.mouseClick(menu, Qt.MouseButton.LeftButton,
                                     pos=menu.actionGeometry(menu.actions()[0]).center())
                    menu.close()

            QTimer.singleShot(0, clicar_em_copiar)
            ponto = rotulo.rect().center()
            APP.sendEvent(rotulo, QContextMenuEvent(QContextMenuEvent.Reason.Keyboard,
                                                   ponto, rotulo.mapToGlobal(ponto)))
            self.assertEqual(len(menus), 1)

        for copiar in (lambda: QTest.keySequence(rotulo, QKeySequence.StandardKey.Copy), copiar_pelo_menu):
            for inteira in (True, False):
                with self.subTest(canal=copiar.__name__, inteira=inteira):
                    if inteira:
                        QTest.keySequence(rotulo, QKeySequence.StandardKey.SelectAll)
                        self.assertEqual(rotulo.selectedText(), rotulo.text())
                    else:
                        rotulo.setSelection(len(prefixo), len(parcial))
                    esperado = texto if inteira else parcial
                    APP.clipboard().setText('anterior')
                    copiar()
                    self.assertEqual(APP.clipboard().text(), esperado)
                    self.assertFalse(APP.clipboard().mimeData().hasHtml())

    def test_modo_baixo_entra_e_sai_pelo_limite_de_640(self):
        j = self.janela
        j.show()
        for altura, baixo in ((640, False), (639, True), (640, False), (460, True), (900, False)):
            with self.subTest(altura=altura):
                j.resize(900, altura)
                assentar()
                self.assertIs(j.baixo, baixo)
                self.assertIs(j.coordenadores.baixo, baixo)
                margens = j.layout_principal.contentsMargins()
                self.assertEqual((margens.top(), margens.bottom()), (8, 8) if baixo else (12, 12))
                self.assertEqual(j.layout_principal.spacing(), 6 if baixo else 12)
                self.assertFalse(j.faixa_cotas.wordWrap())
                self.assertTrue(j.mais_comandos.isVisible())
                self.assertEqual(j.abas.minimumHeight(), 160 if baixo else 200 if altura < 650 else 250)

    def test_1200x780_igual_a_base_antes_e_depois_do_modo_baixo(self):
        self.carregar_exemplo_da_previa()
        j = self.janela
        j.resize(1200, 780)
        j.show()
        j.mostrar_coordenadores()
        assentar()
        self.maxDiff = None
        self.assertEqual(geometria_1200x780(j), GEOMETRIA_BASE_1200X780)
        antes = self.medidas_do_topo()
        self.assertEqual(antes[0], (24, 20, 24, 16))
        self.assertEqual(antes[1], 12)
        self.assertTrue(j.mais_comandos.isVisible())
        for largura, altura in ((700, 460), (900, 600), (1200, 600)):
            j.resize(largura, altura)
            assentar()
        j.resize(1200, 780)
        assentar()
        self.assertEqual(self.medidas_do_topo(), antes)
        j.mostrar_coordenadores()
        assentar()
        self.assertEqual(geometria_1200x780(j), GEOMETRIA_BASE_1200X780)

    def test_700x460_da_espaco_as_abas_e_mostra_acoes_onde_parou_e_caixa(self):
        coluna = self.carregar_exemplo_da_previa()
        j = self.janela
        j.resize(700, 460)
        j.show()
        j.mostrar_coordenadores()
        assentar()
        self.assertGreaterEqual(j.centrais.height(), 250)
        self.assertTrue(coluna.compacto)
        self.assertFalse(coluna.faixa_voce.isHidden(), 'o pior caso tem a faixa Só você faz à vista')
        self.assertEqual(coluna.rolagem_painel.verticalScrollBar().maximum(), 0)
        self.assertGreaterEqual(coluna.onde_texto.linhas_visiveis(), 3)
        visivel = coluna.rolagem_painel.viewport().rect()
        for peca in (coluna.seletor, coluna.mais, coluna.detalhes, coluna.onde_texto, coluna.caixa, coluna.copiar):
            with self.subTest(peca=peca.accessibleName() or peca.text()):
                self.assertTrue(peca.isVisible())
                caixa = peca.rect().translated(peca.mapTo(coluna.rolagem_painel.viewport(), peca.rect().topLeft()))
                self.assertTrue(visivel.contains(caixa))
        # Seletor na linha das ações; nome, situação, tarefas e área compacta atrás de Detalhes.
        topo = lambda p: p.mapTo(coluna, p.rect().topLeft()).y()
        self.assertLessEqual(abs(topo(coluna.seletor) - topo(coluna.mais)), 12)
        for peca in (coluna.nome, coluna.situacao, coluna.tarefas, coluna.ultima, coluna.contagem):
            self.assertFalse(peca.isVisible())
        self.assertFalse(coluna.detalhes.isChecked())
        self.assertEqual(coluna.detalhes.accessibleName(), 'Mostrar detalhes do coordenador')
        coluna.detalhes.click()
        assentar()
        for peca in (coluna.nome, coluna.situacao, coluna.tarefas, coluna.ultima, coluna.contagem):
            self.assertTrue(peca.isVisible())
        self.assertIn('Claude', coluna.nome.text())
        self.assertEqual(coluna.detalhes.accessibleName(), 'Ocultar detalhes do coordenador')
        self.assertGreater(coluna.rolagem_painel.verticalScrollBar().maximum(), 0, 'aberto, a aba rola')
        # Uma nova consulta não fecha Detalhes; trocar de modo fecha.
        self.carregar_coordenadores()
        assentar()
        self.assertTrue(coluna.detalhes.isChecked() and coluna.situacao.isVisible())
        j.resize(700, 700)
        assentar()
        self.assertFalse(coluna.compacto)
        self.assertTrue(coluna.detalhes.isHidden())
        self.assertTrue(coluna.situacao.isVisible() and coluna.nome.isVisible())
        self.assertGreaterEqual(coluna.layout_conteudo.indexOf(coluna.seletor), 0)
        j.resize(700, 460)
        assentar()
        self.assertFalse(coluna.detalhes.isChecked())
        self.assertFalse(coluna.situacao.isVisible())
        # Em 1440x600, a aba Coordenadores segue larga e mostra o painel completo.
        j.resize(1440, 600)
        assentar()
        self.assertEqual(j.centrais.indexOf(coluna), 2)
        self.assertTrue(not coluna.estreito and j.baixo)
        self.assertFalse(coluna.compacto)
        self.assertTrue(coluna.detalhes.isHidden() and coluna.situacao.isVisible())
        self.assertEqual(coluna.rolagem_painel.horizontalScrollBar().maximum(), 0)

    def test_foco_na_ultima_linha_passa_a_detalhes_ao_recolher(self):
        coluna = self.carregar_exemplo_da_previa()
        j = self.janela
        j.resize(700, 700)
        j.show()
        QTest.qWaitForWindowExposed(j)
        j.activateWindow()
        j.mostrar_coordenadores()
        assentar()
        coluna.ultima.setFocus()
        assentar()
        self.assertIs(APP.focusWidget(), coluna.ultima)
        j.resize(700, 639)
        assentar()
        self.assertFalse(coluna.ultima.isVisible())
        self.assertIs(APP.focusWidget(), coluna.detalhes)
        # Aberto Detalhes, o foco volta à última linha e sai do modo baixo com ela.
        coluna.detalhes.click()
        coluna.ultima.setFocus()
        j.resize(700, 640)
        assentar()
        self.assertIs(APP.focusWidget(), coluna.ultima)

    def test_menu_mais_aberto_sobrevive_ao_redimensionamento(self):
        j = self.janela
        j.resize(700, 460)
        j.show()
        QTest.qWaitForWindowExposed(j)
        j.activateWindow()
        assentar()
        j.menu_comandos.popup(j.mais_comandos.mapToGlobal(j.mais_comandos.rect().bottomLeft()))
        assentar()
        self.assertTrue(j.menu_comandos.isVisible())
        acoes = j.menu_comandos.actions()
        QTest.keyClick(j.menu_comandos, Qt.Key.Key_Down)
        QTest.keyClick(j.menu_comandos, Qt.Key.Key_Down)
        escolhida = j.menu_comandos.activeAction()
        self.assertIn(escolhida, acoes)
        for largura, altura in ((800, 500), (900, 600), (700, 460)):
            j.resize(largura, altura)
            assentar()
            self.assertTrue(j.menu_comandos.isVisible())
            self.assertEqual(j.menu_comandos.actions(), acoes)
            self.assertIs(j.menu_comandos.activeAction(), escolhida)
        j.menu_comandos.hide()

    def test_detalhes_no_tab_depois_do_mais(self):
        coluna = self.carregar_exemplo_da_previa()
        j = self.janela
        j.resize(700, 460)
        j.show()
        QTest.qWaitForWindowExposed(j)
        j.activateWindow()
        j.mostrar_coordenadores()
        assentar()
        coluna.mais.setFocus()
        QTest.keyClick(coluna.mais, Qt.Key.Key_Tab)
        self.assertIs(APP.focusWidget(), coluna.detalhes)
        QTest.keyClick(coluna.detalhes, Qt.Key.Key_Space)
        self.assertTrue(coluna.detalhes.isChecked())

    def test_faixa_resumo_isolada_em_aparencia_mantem_modo_baixo(self):
        faixa = aparencia.FaixaResumo()
        cartao = faixa.adicionar('aguardando', 'Precisa da sua resposta', 'Ⅱ', 'Responder')
        cartao.contar(3)
        faixa.resize(500, 60)
        faixa.show()
        self.addCleanup(faixa.close)
        assentar()
        self.assertEqual(cartao.titulo.text(), 'Precisa da sua resposta')
        self.assertEqual(cartao.accessibleName(), 'Precisa da sua resposta: 3. Filtrar sessões')
        faixa.compactar(True)
        assentar()
        self.assertEqual(cartao.titulo.text(), 'Responder')
        self.assertEqual(cartao.toolTip(), 'Precisa da sua resposta')
        self.assertEqual(cartao.accessibleName(), 'Precisa da sua resposta: 3. Filtrar sessões')
        self.assertTrue(cartao.simbolo.isVisible() and cartao.numero.isVisible())
        faixa.compactar(False)
        assentar()
        self.assertEqual(cartao.titulo.text(), 'Precisa da sua resposta')
        self.assertEqual(cartao.toolTip(), '')

    def test_faixa_de_cotas_em_uma_linha_com_a_dica_inteira(self):
        self.consultar_cotas(self.janela, 'ok', self.cotas_dos_provedores())
        completo = self.janela.faixa_cotas.toolTip()
        for largura in (700, 900, 1200):
            with self.subTest(largura=largura):
                self.janela.resize(largura, 460)
                self.janela.show()
                assentar()
                faixa = self.janela.faixa_cotas
                self.assertFalse(faixa.wordWrap())
                self.assertLessEqual(faixa.height(), faixa.fontMetrics().lineSpacing() + 12)
                self.assertEqual(faixa.toolTip(), completo)
                self.assertLessEqual(faixa.fontMetrics().horizontalAdvance(self.faixa_visivel(self.janela)),
                                     faixa.contentsRect().width())
                self.assertLessEqual(faixa.geometry().right(), self.janela.width())
        # Estreita demais para o texto mais curto: corta com reticências e a dica continua inteira.
        from cotas import FaixaCotas
        faixa = FaixaCotas()
        faixa.resize(160, 30)
        faixa.mostrar([[('Cotas: ', False), ('menor 3% (Codex) · 2 sem dado · detalhes na dica', False)]])
        self.assertTrue(faixa.texto_visivel().endswith('…'))
        self.assertEqual(faixa.toolTip(), 'Cotas: menor 3% (Codex) · 2 sem dado · detalhes na dica')


    def test_mais_comandos_reune_acoes_e_tema_em_todas_as_dimensoes(self):
        j = self.janela
        j.show()
        for largura, altura in ((700, 460), (900, 600), (1200, 780), (1280, 900), (1440, 900)):
            with self.subTest(largura=largura, altura=altura):
                j.resize(largura, altura)
                assentar()
                self.assertTrue(j.mais_comandos.isVisible() and j.nova.isVisible())
                for botao in j.secundarios:
                    self.assertTrue(botao.isHidden())
                self.assertLessEqual(j.cabecalho.geometry().right(), j.width())
        j.resize(700, 460)
        assentar()
        self.assertEqual(j.mais_comandos.accessibleName(), 'Mais comandos')
        j.vigia.setEnabled(False)
        j.modo.setCurrentIndex(0)
        j.menu_comandos.aboutToShow.emit()
        acoes = [a for a in j.menu_comandos.actions() if not a.isSeparator()]
        self.assertEqual([a.text() for a in acoes],
                         ['Atualizar', 'Novo projeto', 'Novo coordenador', 'Vigia', 'Modo claro'])
        self.assertEqual(acoes[3].isEnabled(), False)
        self.assertEqual(acoes[1].toolTip(), j.novo_projeto.toolTip())
        acoes[4].trigger()
        self.assertEqual(j.modo.currentIndex(), 1)
        j.menu_comandos.aboutToShow.emit()
        self.assertEqual(j.menu_comandos.actions()[-1].text(), 'Modo escuro')

    def test_foco_e_selecao_preservados_na_troca_de_modo(self):
        coluna = self.carregar_exemplo_da_previa()
        j = self.janela
        j.resize(1200, 780)
        j.show()
        QTest.qWaitForWindowExposed(j)
        j.activateWindow()
        j.centrais.setCurrentIndex(0)
        j.selecionar_nome('projeto--dois')
        j.lista.setFocus()
        assentar()
        for largura, altura in ((1200, 600), (1200, 780)):
            j.resize(largura, altura)
            assentar()
            self.assertEqual(j.selecionada(), 'projeto--dois')
            self.assertIs(APP.focusWidget(), j.lista)
        # Botão do cabeçalho mantém o foco ao cruzar os limites de largura e altura.
        j.mais_comandos.setFocus()
        for largura, altura in ((700, 460), (1280, 900)):
            j.resize(largura, altura)
            assentar()
            self.assertIs(APP.focusWidget(), j.mais_comandos)
        # Seletor muda de linha sem perder foco nem escolha.
        j.resize(700, 700)
        j.mostrar_coordenadores()
        assentar()
        coluna.seletor.setFocus()
        for altura in (460, 700):
            j.resize(700, altura)
            assentar()
            self.assertIs(APP.focusWidget(), coluna.seletor)
            self.assertEqual(coluna.atual, 'horta-comunitaria--coordenador')
            self.assertEqual(coluna.seletor.currentData(), 'horta-comunitaria--coordenador')

    def test_nomes_acessiveis_e_atalhos_de_antes_continuam(self):
        coluna = self.janela.coordenadores
        nomes = {coluna.arvore: 'Coordenadores e as tarefas de cada um', coluna.caixa: 'Mensagem para o coordenador',
                 coluna.retomar: 'Retomar atuação do coordenador',
                 coluna.atualizar_dados: 'Atualizar a lista de coordenadores',
                 coluna.onde_texto: 'Onde parou do coordenador', coluna.ultima: 'Última linha do coordenador',
                 coluna.faixa_ultimo: 'Último coordenador'}
        for peca, nome in nomes.items():
            with self.subTest(nome=nome):
                self.assertEqual(peca.accessibleName(), nome)
        self.assertEqual(coluna.copiar.text(), 'Copiar e ir para a janela')
        self.assertEqual(coluna.ir.text(), 'Ir para a janela')
        self.assertEqual(coluna.finalizar.text(), 'Finalizar atuação')
        self.assertEqual(coluna.novo.text(), 'Novo coordenador')
        teclas = {a.key().toString() for a in self.janela.findChildren(janela.QShortcut)}
        self.assertTrue({'Alt+1', 'Alt+M', 'Alt+J', 'Ctrl+N', 'Ctrl+Return', 'Ctrl+Enter'} <= teclas)
        # A Central continua sem enviar texto ao terminal: Copiar só põe na área e foca.
        self.assertNotIn('send-keys', Path(sys.modules['coordenadores'].__file__).read_text())

    def test_faixa_mostra_o_ultimo_aberto_e_leva_a_ele(self):
        from coordenadores import quando_curto
        self.coordenador_falso()
        for largura in (1440, 1200):
            with self.subTest(largura=largura):
                registros = (self.registro_coordenador('caderno', provedor='agy',
                                                       atualizado='2026-11-29T10:00:00-03:00'),
                             self.registro_coordenador('core', onde_parou='## O que falta\n- etapa 3'),
                             self.registro_coordenador('horta', provedor='codex', ciclo='encerrada',
                                                       atualizado='2026-12-01T11:00:00-03:00'))
                self.coordenadores_onde_parou(*registros)
                self.janela.resize(largura, 900)
                self.janela.show()
                self.janela.activateWindow()
                coluna = self.carregar_coordenadores()
                faixa = coluna.faixa_ultimo
                self.janela.centrais.setCurrentIndex(0)
                self.escolher_coordenador(coluna, 'caderno--coordenador')
                APP.processEvents()
                sessoes = self.janela.centrais.widget(0)
                self.assertIs(sessoes.layout().itemAt(0).widget(), faixa)
                self.assertFalse(faixa.isHidden())
                self.assertTrue(faixa.isVisible())
                esperado = f'Último coordenador: core (Claude), {quando_curto(registros[1])}'
                self.assertEqual(faixa.rotulo.accessibleName(), esperado)
                self.assertEqual(faixa.rotulo.text(), esperado)
                self.assertEqual(faixa.rotulo.textFormat(), Qt.TextFormat.PlainText)
                self.assertEqual(faixa.sessao, 'core--coordenador')
                acoes = self.acoes_coordenador()
                faixa.botao.click()
                APP.processEvents()
                self.assertEqual(coluna.chave(), ('coord', 'core--coordenador'))
                self.assertEqual(coluna.onde_texto.toPlainText(), '## O que falta\n- etapa 3')
                self.assertTrue(coluna.isVisible())
                self.assertIs(self.janela.centrais.currentWidget(), coluna)
                self.assertIs(APP.focusWidget(), coluna.onde_texto)
                # Só lê: nada foi aberto, retomado nem finalizado.
                self.assertEqual(self.acoes_coordenador(), acoes)

    def test_faixa_com_agy_e_texto_cortado(self):
        self.coordenador_falso()
        self.coordenadores_onde_parou(self.registro_coordenador('um-projeto-de-nome-muito-comprido-mesmo' * 3,
                                                               provedor='agy', atualizado=None))
        self.janela.resize(1440, 900)
        self.janela.show()
        coluna = self.carregar_coordenadores()
        faixa = coluna.faixa_ultimo
        self.assertEqual(faixa.rotulo.accessibleName(),
                         'Último coordenador: ' + 'um-projeto-de-nome-muito-comprido-mesmo' * 3 + ' (agy)')
        self.janela.resize(700, 460)
        assentar()
        texto = faixa.rotulo.text()
        self.assertIn('…', texto)
        self.assertTrue(texto.startswith('Último coordenador: '))
        self.assertLessEqual(faixa.rotulo.fontMetrics().horizontalAdvance(texto), faixa.rotulo.contentsRect().width())

    def test_faixa_trata_marcacao_do_projeto_como_texto(self):
        self.coordenador_falso()
        self.coordenadores_onde_parou(self.registro_coordenador('core', projeto='/tmp/<b>teste &amp; <i>'))
        coluna = self.carregar_coordenadores()
        rotulo = coluna.faixa_ultimo.rotulo
        esperado = 'Último coordenador: <b>teste &amp; <i> (Claude)'
        documento = QTextDocument()
        documento.setHtml(rotulo.toolTip())
        self.assertTrue(documento.toPlainText().startswith(esperado))
        self.assertTrue(rotulo.accessibleName().startswith(esperado))
        self.assertTrue(rotulo.text().startswith(esperado))
        self.assertEqual(rotulo.textFormat(), Qt.TextFormat.PlainText)

    def test_faixa_some_sem_aberta_com_falha_e_depois_de_finalizar(self):
        self.coordenador_falso()
        self.coordenadores_onde_parou(self.registro_coordenador('core'))
        coluna = self.carregar_coordenadores()
        faixa = coluna.faixa_ultimo
        self.assertFalse(faixa.isHidden())
        self.falhar_coordenadores()
        self.carregar_coordenadores()
        self.assertTrue(coluna.desatualizado)
        self.assertTrue(faixa.isHidden())
        self.assertTrue(coluna.status.property('falha'))
        (self.raiz / 'coordenadores-erro').unlink()
        self.carregar_coordenadores()
        self.assertFalse(faixa.isHidden())
        self.falhar_coordenadores('invalida')
        self.carregar_coordenadores()
        self.assertTrue(faixa.isHidden())
        self.coordenadores_onde_parou(self.registro_coordenador('core'))
        self.carregar_coordenadores()
        self.assertFalse(faixa.isHidden())
        with patch.object(QMessageBox, 'exec', return_value=QMessageBox.StandardButton.Yes):
            coluna.finalizar_atuacao()
        aguardar(lambda: not coluna.ocupada() and not coluna.consulta.ocupada())
        aguardar(lambda: coluna.coordenador('core--coordenador')['ciclo'] == 'encerrada')
        self.assertTrue(faixa.isHidden())
        self.assertIsNone(faixa.sessao)

    def test_faixa_nao_aparece_sem_core_nem_na_simulacao(self):
        self.coordenadores_onde_parou(self.registro_coordenador('core'))
        coluna = self.carregar_coordenadores()
        self.assertTrue(coluna.faixa_ultimo.isHidden())
        simulada = Janela()
        try:
            from coordenadores import ler_coordenadores
            simulada.coordenadores.mostrar_lista(ler_coordenadores((self.raiz / 'coordenadores.json').read_text()))
            self.assertTrue(simulada.coordenadores.faixa_ultimo.isHidden())
        finally:
            simulada.close()


class Aparencia(unittest.TestCase):
    """Componentes de aparencia.py, montados sem a Central."""

    CORDEL = dict(superficie='#141311', superficie_elevada='#211f1d', texto='#e6e2de', texto_suave='#c1c7ce',
                  primaria='#e6d9be', texto_primario='#37301d', atencao='#dbd8e9')

    def paletas(self):
        from visual.fichas import PADRAO
        return [('dark', self.CORDEL)] + list(PADRAO.items())

    def test_componentes_montam_sem_a_central(self):
        raiz = Path(__file__).resolve().parents[1]
        codigo = """
import sys
from pathlib import Path
from PyQt6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget
import aparencia
from visual.fichas import PADRAO
app = QApplication([])
tela = QWidget()
tela.setStyleSheet(aparencia.folha_de_estilo(PADRAO['dark'], 'dark'))
layout = QVBoxLayout(tela)
cabecalho = aparencia.Cabecalho('Outra janela', Path(sys.argv[1]))
faixa = aparencia.FaixaResumo()
faixa.adicionar('a', 'Bloqueada', '||').contar(2)
celula = aparencia.BotaoComMotivo(aparencia.botao('Seguir', 'principal'))
rotulo = aparencia.RotuloEstado()
rotulo.mostrar('Falhou', 'Falhou', PADRAO['dark'], 'dark')
for parte in (cabecalho, faixa, celula, aparencia.Cartao(), aparencia.separador(), rotulo,
              aparencia.botao('Voltar'), aparencia.botao('Apagar', 'perigo')):
    layout.addWidget(parte)
assert cabecalho.pintar(PADRAO['dark']) is not None
tela.show()
app.processEvents()
centrais = {'janela', 'dados', 'coordenadores', 'operacional', 'cotas', 'indicadores', 'central', 'projeto'}
print(sorted(centrais & set(sys.modules)))
"""
        ambiente = dict(os.environ, QT_QPA_PLATFORM='offscreen',
                        PYTHONPATH=os.pathsep.join([str(raiz / 'menus/tarefas'), str(raiz / 'default')]))
        saida = subprocess.run([sys.executable, '-c', codigo, str(raiz / 'default/logo/jangada-symbolic.svg')],
                               env=ambiente, capture_output=True, text=True, timeout=60)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertEqual(saida.stdout.strip(), '[]')

    def test_botao_principal_usa_primaria_e_texto_primario(self):
        from PyQt6.QtGui import QPalette
        for modo, c in self.paletas():
            with self.subTest(modo=modo, primaria=c['primaria']):
                tela = QWidget()
                tela.setStyleSheet(aparencia.folha_de_estilo(c, modo))
                layout = QVBoxLayout(tela)
                principal = aparencia.botao('Abrir terminal', 'principal')
                layout.addWidget(principal)
                tela.resize(320, 80)
                tela.show()
                APP.processEvents()
                imagem = principal.grab().toImage()
                self.assertEqual(imagem.pixelColor(6, imagem.height() // 2).name(), c['primaria'])
                self.assertEqual(principal.palette().color(QPalette.ColorRole.ButtonText).name(), c['texto_primario'])
                tela.close()

    def test_botao_indisponivel_mostra_o_motivo_ao_lado(self):
        c = self.CORDEL
        folha = aparencia.folha_de_estilo(c, 'dark')
        self.assertRegex(folha, r'QPushButton:disabled \{[^}]*dashed')
        tela = QWidget()
        tela.setStyleSheet(folha)
        layout = QVBoxLayout(tela)
        celula = aparencia.BotaoComMotivo(aparencia.botao('Conferir e integrar', 'principal'))
        layout.addWidget(celula)
        tela.resize(600, 80)
        tela.show()
        celula.indisponivel('Sem entrega para conferir.')
        APP.processEvents()
        self.assertFalse(celula.botao.isEnabled())
        self.assertTrue(celula.motivo.isVisible())
        self.assertEqual(celula.motivo.text(), 'Sem entrega para conferir.')
        self.assertEqual(celula.botao.accessibleDescription(), 'Sem entrega para conferir.')
        self.assertGreaterEqual(celula.motivo.geometry().left(), celula.botao.geometry().right())
        celula.disponivel()
        APP.processEvents()
        self.assertTrue(celula.botao.isEnabled())
        self.assertFalse(celula.motivo.isVisible())
        tela.close()

    def test_contorno_dos_controles_alcanca_3_para_1(self):
        from visual.fichas import contraste
        for modo, c in self.paletas():
            with self.subTest(modo=modo, superficie=c['superficie']):
                self.assertGreaterEqual(contraste(aparencia.contorno(c), c['superficie']), 3)

    def test_tipo_de_botao_desconhecido_e_recusado(self):
        with self.assertRaises(ValueError):
            aparencia.botao('Seguir', 'verde')


class RaizDoCore(unittest.TestCase):
    """Comandos do Core: raiz do ambiente, depois a do jangada-config do Core, depois o PATH."""

    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.base = Path(self.pasta.name)
        dados._raiz_core_da_configuracao.cache_clear()
        self.addCleanup(dados._raiz_core_da_configuracao.cache_clear)

    def ambiente(self, **variaveis):
        anterior = {k: v for k, v in os.environ.items() if k not in ('JANGADA_CORE_PATH', 'PATH')}
        anterior.update(variaveis)
        return patch.dict(os.environ, anterior, clear=True)

    def falso_config(self, raiz):
        pasta = self.base / 'path'
        pasta.mkdir()
        comando = pasta / 'jangada-config'
        comando.write_text(f'#!/bin/sh\necho JANGADA_PATH=/x\necho JANGADA_CORE_PATH={raiz}\n')
        comando.chmod(0o755)
        return str(pasta)

    def test_ambiente_tem_precedencia(self):
        with self.ambiente(JANGADA_CORE_PATH=str(self.base / 'core'), PATH=self.falso_config('/outra')):
            self.assertEqual(dados.raiz_core(), self.base / 'core')
            programa, extra = dados.resolver_comando('jangada-agentes', self.base / 'shell')
        self.assertEqual(programa, str(self.base / 'core/bin/jangada-agentes'))
        self.assertEqual(extra, {'JANGADA_CORE_PATH': str(self.base / 'core')})

    def test_ambiente_vazio_usa_o_jangada_config_do_core(self):
        with self.ambiente(JANGADA_CORE_PATH='', PATH=self.falso_config('/raiz/do/core')):
            self.assertEqual(dados.raiz_core(), Path('/raiz/do/core'))

    def test_sem_raiz_vai_pelo_nome_e_sem_variavel(self):
        with self.ambiente(PATH='/nao/existe'):
            self.assertIsNone(dados.raiz_core())
            self.assertEqual(dados.resolver_comando('jangada-agentes', self.base), ('jangada-agentes', {}))

    def test_comando_do_shell_sai_da_raiz_do_shell(self):
        with self.ambiente(PATH='/nao/existe'):
            programa, extra = dados.resolver_comando('jangada-terminal', self.base / 'shell')
        self.assertEqual(programa, str(self.base / 'shell/bin/jangada-terminal'))
        self.assertEqual(extra, {'JANGADA_PATH': str(self.base / 'shell')})

    def test_comando_de_fora_vai_pelo_nome_mesmo_com_raiz_do_core(self):
        with self.ambiente(JANGADA_CORE_PATH=str(self.base / 'core'), PATH='/nao/existe'), \
             patch.object(dados, 'COMANDOS_DE_FORA', frozenset({'jangada-exemplo'})):
            programa, extra = dados.resolver_comando('jangada-exemplo', self.base / 'shell')
        self.assertEqual(programa, 'jangada-exemplo')
        self.assertEqual(extra, {'JANGADA_CORE_PATH': str(self.base / 'core')})

    def test_comando_disponivel_depende_do_path(self):
        with tempfile.TemporaryDirectory(dir=self.base) as temporaria:
            pasta = Path(temporaria)
            with self.ambiente(PATH=str(pasta)):
                self.assertFalse(dados.comando_disponivel('jangada-indicadores', self.base))
                falso = pasta / 'jangada-indicadores'
                falso.write_text('#!/bin/sh\n')
                falso.chmod(0o755)
                self.assertTrue(dados.comando_disponivel('jangada-indicadores', self.base))
            with self.ambiente(JANGADA_CORE_PATH=str(pasta)):
                (pasta / 'bin').mkdir()
                self.assertFalse(dados.comando_disponivel('jangada-agentes', self.base))
                (pasta / 'bin/jangada-agentes').write_text('#!/bin/sh\n')
                self.assertFalse(dados.comando_disponivel('jangada-agentes', self.base))
                (pasta / 'bin/jangada-agentes').chmod(0o755)
                self.assertTrue(dados.comando_disponivel('jangada-agentes', self.base))

    def test_abas_restantes_sem_indicadores_mesmo_sem_o_core(self):
        estado = self.base / 'estado'
        estado.mkdir()
        for real in (True, False):
            with self.subTest(real=real), self.ambiente(PATH='/nao/existe'):
                aberta = Janela(real, self.base, estado)
                aberta.timer.stop()
                try:
                    aberta.show()
                    for largura in (1440, 900, 1440):
                        with self.subTest(largura=largura):
                            aberta.resize(largura, 900)
                            assentar()
                            nomes = [aberta.centrais.tabText(i) for i in range(aberta.centrais.count())]
                            self.assertTrue(nomes[0].startswith('Tarefas'))
                            self.assertEqual(nomes, [nomes[0], 'Projetos', 'Coordenadores'])
                            self.assertNotIn('Indicadores', nomes)
                            self.assertEqual([aberta.abas.tabText(i) for i in range(aberta.abas.count())],
                                             ['Andamento', 'Entrega', 'Detalhes'])
                            for i in range(aberta.centrais.count()):
                                aberta.centrais.setCurrentIndex(i)
                                self.assertEqual(aberta.centrais.currentIndex(), i)
                    self.assertFalse([b for b in aberta.findChildren(QPushButton) if 'Conversa' in b.text()])
                finally:
                    aberta.close()


class Links(unittest.TestCase):

    def test_visual_e_logo_com_pastas_acessadas_por_link(self):
        repo = Path(__file__).resolve().parents[1]
        codigo = """
import sys
from pathlib import Path
raiz = Path(sys.argv[1])
# Como no lançamento pelo jangada-tarefas: o Python põe em sys.path a pasta física do script.
sys.path.insert(0, str((raiz / 'default/tarefas').resolve()))
from PyQt6.QtWidgets import QApplication, QLabel
app = QApplication([])
import janela
import visual
assert Path(janela.__file__).parent in (raiz / 'menus/tarefas', raiz / 'shell/menus/tarefas'), janela.__file__
assert Path(visual.__file__).parent == raiz / 'default/visual', visual.__file__
central = janela.Janela(False, raiz, raiz / 'estado')
central.timer.stop()
assert any(rotulo.accessibleName() == 'Jangada' and not rotulo.pixmap().isNull()
           for rotulo in central.findChildren(QLabel)), 'logo ausente'
"""
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta).resolve() / 'jangada'
            pasta_tarefas = raiz / 'menus/tarefas'
            pasta_logo = raiz / 'temas/logo'
            shutil.copytree(repo / 'menus/tarefas', pasta_tarefas,
                            ignore=shutil.ignore_patterns('__pycache__'))
            shutil.copytree(repo / 'default/logo', pasta_logo)
            shutil.copytree(repo / 'default/visual', raiz / 'default/visual',
                            ignore=shutil.ignore_patterns('__pycache__'))
            (raiz / 'default').mkdir(parents=True, exist_ok=True)
            (raiz / 'default/tarefas').symlink_to('../menus/tarefas')
            (raiz / 'default/logo').symlink_to('../temas/logo')
            resultado = subprocess.run(
                [sys.executable, '-c', codigo, str(raiz)], capture_output=True, text=True, timeout=30,
                env=dict(os.environ, JANGADA_PATH=str(raiz), XDG_RUNTIME_DIR=pasta))
            self.assertEqual(resultado.returncode, 0, resultado.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
