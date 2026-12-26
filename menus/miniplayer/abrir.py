"""Leva à janela do reprodutor: foco pelo Hyprland, Raise do MPRIS ou abertura
do programa, nessa ordem.

O DesktopEntry vem do reprodutor, já conferido em dados.programa; aqui ele só é
comparado por igualdade ou usado como nome de arquivo.
"""
import json
import os
from pathlib import Path
import re
import shutil
import time

from PyQt6.QtCore import QObject, QProcess, QTimer

from dados import Programa

QOBINE = Programa('qobine', 'io.github.sofusa.qobine')
# O pacote qobine não instala .desktop: só para ele, vale também o executável.
EXECUTAVEL_QOBINE = 'qobine-gtk'
PRAZO_HYPRCTL = 1000
LIMITE_CLIENTES = 4 * 1024 * 1024
# Até a janela aparecer, outro clique não acharia nada e abriria o programa de novo.
ESPERA_ABRIR = 10.0
ENDERECO = re.compile(r'0x[0-9a-f]{1,16}', re.A)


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
        if pasta.startswith('/') and arquivo.is_file():
            return str(arquivo)
    return ''


def como_abrir(entrada):
    """O comando que abre o programa, em lista, ou vazia se não houver como."""
    arquivo = achar_desktop(entrada)
    if arquivo:
        return ['gio', 'launch', arquivo]
    executavel = shutil.which(EXECUTAVEL_QOBINE) if entrada == QOBINE.entrada else None
    return [executavel] if executavel else []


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
        for processo in self.findChildren(QProcess):
            processo.blockSignals(True)
            processo.kill()
            processo.waitForFinished(1000)
            processo.setParent(None)

    def _chegou(self, programa, levantar, saida):
        self._em_curso = False
        endereco = achar_janela(saida, programa.entrada)
        if endereco:
            rodar(self, ['hyprctl', 'dispatch', f'hl.dsp.focus({{ window = "address:{endereco}" }})'],
                  lambda _: None)
        elif programa.levanta and levantar:
            levantar()
        else:
            self._abrir(programa.entrada)

    def _abrir(self, entrada):
        agora = time.monotonic()
        comando = como_abrir(entrada)
        if comando and agora - self._abertos.get(entrada, float('-inf')) >= ESPERA_ABRIR and abrir_solto(comando):
            self._abertos[entrada] = agora
