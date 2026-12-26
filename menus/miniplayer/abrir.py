"""Leva à janela do reprodutor: foco pelo Hyprland, Activate do programa que já
roda, Raise do MPRIS ou abertura do programa, nessa ordem.

O DesktopEntry vem do reprodutor, já conferido em dados.programa; aqui ele só é
comparado por igualdade ou usado como nome de arquivo e, se for válido para o
D-Bus, como nome e caminho do programa no barramento.
"""
import json
import os
from pathlib import Path
import re
import shutil
import time

from PyQt6.QtCore import QObject, QProcess, QTimer
from PyQt6.QtDBus import QDBusConnection, QDBusPendingCallWatcher

from dados import Programa
from mpris import DBUS, chamar

QOBINE = Programa('qobine', 'io.github.sofusa.qobine')
# O pacote qobine não instala .desktop: só para ele, vale também o executável.
# Quem o inicia é o jangada-qobine, o mesmo comando do lançador: a trava dele
# impede que os dois caminhos abram um qobine cada um.
EXECUTAVEL_QOBINE = 'qobine-gtk'
JANGADA = Path(__file__).resolve().parents[2]
COMANDO_QOBINE = str(JANGADA / 'bin/jangada-qobine')
# A entrada do jangada existe mesmo sem o qobine instalado: na busca do .desktop
# ela não conta.
APLICATIVOS_JANGADA = str(JANGADA / 'default/aplicativos')
PRAZO_HYPRCTL = 1000
LIMITE_CLIENTES = 4 * 1024 * 1024
# Até a janela aparecer, outro clique não acharia nada e abriria o programa de novo.
ESPERA_ABRIR = 10.0
ENDERECO = re.compile(r'0x[0-9a-f]{1,16}', re.A)
APLICATIVO = 'org.freedesktop.Application'
NOME_DBUS = re.compile(r'[A-Za-z_-][A-Za-z0-9_-]*(\.[A-Za-z_-][A-Za-z0-9_-]*)+', re.A)
LIMITE_NOME_DBUS = 255
CAMINHO_DBUS = re.compile(r'(/[A-Za-z0-9_]+)+', re.A)


def achar_janela(saida, classe):
    """Endereço da janela da classe usada por último, ou vazio."""
    if not classe or not saida or len(saida) > LIMITE_CLIENTES:
        return ''
    try:
        clientes = json.loads(saida)
    except (ValueError, RecursionError):
        return ''
    achadas = []
    for cliente in clientes if isinstance(clientes, list) else ():
        if not isinstance(cliente, dict) or cliente.get('class') != classe or cliente.get('mapped') is False:
            continue
        endereco, ordem = cliente.get('address'), cliente.get('focusHistoryID')
        if isinstance(endereco, str) and ENDERECO.fullmatch(endereco):
            # 0 é o foco mais recente; sem histórico, a janela fica por último.
            sem_historico = not isinstance(ordem, int) or ordem < 0
            achadas.append((sem_historico, 0 if sem_historico else ordem, endereco))
    return min(achadas)[2] if achadas else ''


def achar_desktop(entrada):
    """Caminho do .desktop do programa nas pastas de aplicativos, ou vazio."""
    if not entrada:
        return ''
    pessoal = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    sistema = os.environ.get('XDG_DATA_DIRS') or '/usr/local/share:/usr/share'
    for pasta in (pessoal, *sistema.split(':')):
        arquivo = Path(pasta) / 'applications' / f'{entrada}.desktop'
        if pasta.startswith('/') and os.path.realpath(pasta) != APLICATIVOS_JANGADA and arquivo.is_file():
            return str(arquivo)
    return ''


def nome_dbus(entrada):
    """O DesktopEntry como nome do D-Bus, ou vazio se não servir."""
    return entrada if len(entrada) <= LIMITE_NOME_DBUS and NOME_DBUS.fullmatch(entrada) else ''


def caminho_dbus(nome):
    """O objeto do programa, com "/" no lugar de ".", ou vazio se não for válido."""
    caminho = '/' + nome.replace('.', '/')
    return caminho if CAMINHO_DBUS.fullmatch(caminho) else ''


def como_abrir(entrada):
    """O comando que abre o programa, em lista, ou vazia se não houver como."""
    arquivo = achar_desktop(entrada)
    if arquivo:
        return ['gio', 'launch', arquivo]
    return [COMANDO_QOBINE] if entrada == QOBINE.entrada and shutil.which(EXECUTAVEL_QOBINE) else []


def rodar(pai, comando, retorno):
    """Comando assíncrono e com prazo; retorno recebe a saída, ou None se falhou."""
    processo = QProcess(pai)
    processo.setStandardInputFile(QProcess.nullDevice())
    processo.setStandardErrorFile(QProcess.nullDevice())
    prazo = QTimer(processo, singleShot=True)
    prazo.timeout.connect(processo.kill)

    def acabou():
        prazo.stop()
        certo = (processo.error() == QProcess.ProcessError.UnknownError
                 and processo.exitStatus() == QProcess.ExitStatus.NormalExit and processo.exitCode() == 0)
        saida = bytes(processo.readAllStandardOutput()) if certo else None
        processo.deleteLater()
        retorno(saida)

    processo.finished.connect(acabou)
    # Sem ter começado, o processo não emite finished.
    processo.errorOccurred.connect(
        lambda erro: acabou() if erro == QProcess.ProcessError.FailedToStart else None)
    prazo.start(PRAZO_HYPRCTL)
    processo.start(comando[0], comando[1:])


def abrir_solto(comando):
    """Abre o programa num processo que continua se o miniplayer fechar."""
    processo = QProcess()
    processo.setProgram(comando[0])
    processo.setArguments(comando[1:])
    processo.setWorkingDirectory(os.path.expanduser('~'))
    for definir in (processo.setStandardInputFile, processo.setStandardOutputFile, processo.setStandardErrorFile):
        definir(QProcess.nullDevice())
    return processo.startDetached()[0]


class Abridor(QObject):
    def __init__(self, pai=None):
        super().__init__(pai)
        self._em_curso = False
        self._abertos = {}

    def levar(self, programa, levantar=None):
        """Leva ao programa; levantar é a chamada do Raise do reprodutor."""
        if self._em_curso:
            return
        self._em_curso = True
        rodar(self, ['hyprctl', 'clients', '-j'], lambda saida: self._chegou(programa, levantar, saida))

    def encerrar(self):
        """Só para o fim do programa: destruído em curso, o processo ainda
        emitiria finished, e o clique abriria algo com a janela já fechada."""
        for chamada in self.findChildren(QDBusPendingCallWatcher):
            chamada.blockSignals(True)
        for processo in self.findChildren(QProcess):
            processo.blockSignals(True)
            processo.kill()
            processo.waitForFinished(1000)
            processo.setParent(None)

    def _chegou(self, programa, levantar, saida):
        endereco = achar_janela(saida, programa.entrada)
        nome = nome_dbus(programa.entrada)
        if endereco:
            self._em_curso = False
            rodar(self, ['hyprctl', 'dispatch', f'hl.dsp.focus({{ window = "address:{endereco}" }})'],
                  lambda _: None)
        elif nome:
            self._chamar(DBUS, '/org/freedesktop/DBus', DBUS, 'NameHasOwner', (nome,),
                         lambda resposta: self._chegou_dono(programa, levantar, nome, resposta))
        else:
            self._sem_janela(programa, levantar)

    def _chegou_dono(self, programa, levantar, nome, resposta):
        """Só a resposta de que o nome está livre deixa abrir o programa: um
        segundo qobine toma o nome MPRIS do primeiro, e a música some daqui."""
        if resposta == [False]:
            self._sem_janela(programa, levantar)
            return

        def ativou(resposta):
            if resposta is None:
                self._sem_janela(programa, levantar, abrir=False)
            else:
                self._em_curso = False

        caminho = caminho_dbus(nome) if resposta == [True] else ''
        if caminho:
            self._chamar(nome, caminho, APLICATIVO, 'Activate', ({},), ativou)
        else:
            ativou(None)

    def _sem_janela(self, programa, levantar, abrir=True):
        self._em_curso = False
        if programa.levanta and levantar:
            levantar()
        elif abrir:
            self._abrir(programa.entrada)

    def _chamar(self, *argumentos):
        """Chamada assíncrona, com prazo e sem iniciar serviço."""
        chamar(QDBusConnection.sessionBus(), self, *argumentos)

    def _abrir(self, entrada):
        agora = time.monotonic()
        comando = como_abrir(entrada)
        if comando and agora - self._abertos.get(entrada, float('-inf')) >= ESPERA_ABRIR and abrir_solto(comando):
            self._abertos[entrada] = agora
