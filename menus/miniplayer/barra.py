"""Módulo custom/miniplayer da Waybar: a música em uso, numa linha JSON por mudança.

Um processo por barra, que termina com ela. A escolha do reprodutor é a do
miniplayer (mpris.Monitor). Os cliques e a rolagem chegam pelo D-Bus, e não por
outro processo que escolheria de novo: num empate, ele poderia comandar outro.
"""
import html
import json
import os
from pathlib import Path
import signal
import sys
import time
import traceback

sys.dont_write_bytecode = True
_PASTA = str(Path(__file__).resolve().parent)
if _PASTA not in sys.path:
    sys.path.insert(0, _PASTA)

from PyQt6.QtCore import QCoreApplication, QObject, QSocketNotifier, pyqtClassInfo, pyqtSlot  # noqa: E402
from PyQt6.QtDBus import QDBusAbstractAdaptor, QDBusConnection, QDBusConnectionInterface  # noqa: E402

from dados import Estado  # noqa: E402
from mpris import PRAZO, Monitor  # noqa: E402

SERVICO = 'org.jangada.MiniplayerBarra'
OBJETO = '/org/jangada/MiniplayerBarra'
LIMITE_TITULO = 30
ENTRE_TROCAS = 0.4
ICONES = {'tocando': '\U000f040a', 'pausado': '\U000f03e4'}


def montar(estado):
    """A linha da Waybar. Texto e dica são marcação do Pango, daí o escape."""
    if estado.sem_faixa:
        return json.dumps({'text': '', 'tooltip': '', 'class': '', 'alt': ''})
    faixa = estado.faixa
    titulo = faixa.titulo or 'Faixa sem título'
    if len(titulo) > LIMITE_TITULO:
        titulo = titulo[:LIMITE_TITULO - 1].rstrip() + '…'
    situacao = 'tocando' if estado.tocando else 'pausado'
    dica = [faixa.titulo or 'Faixa sem título', faixa.artista, faixa.album]
    return json.dumps({
        'text': f'{ICONES[situacao]} {html.escape(titulo)}',
        'tooltip': '\n'.join(html.escape(linha) for linha in dica if linha),
        'class': situacao, 'alt': situacao}, ensure_ascii=False)


class Barra(QObject):
    def __init__(self, monitor, escrever, pai=None):
        super().__init__(pai)
        self._monitor = monitor
        self._escrever = escrever
        self._ultima = None
        self._troca = float('-inf')
        monitor.mudou.connect(self._mostrar)
        self._mostrar()

    @property
    def _estado(self):
        return self._monitor.atual.estado if self._monitor.atual else Estado()

    def _mostrar(self):
        linha = montar(self._estado)
        if linha != self._ultima:
            self._ultima = linha
            self._escrever(linha)

    def tocar(self):
        if self._estado.pode_alternar:
            self._monitor.atual.comandar('PlayPause')

    def trocar(self, metodo, pode):
        """Uma rolagem gera vários eventos: só um a cada 400 ms troca de faixa."""
        agora = time.monotonic()
        if pode and agora - self._troca >= ENTRE_TROCAS:
            self._troca = agora
            self._monitor.atual.comandar(metodo)

    def proxima(self):
        self.trocar('Next', self._estado.pode_proxima)

    def anterior(self):
        self.trocar('Previous', self._estado.pode_anterior)


@pyqtClassInfo('D-Bus Interface', SERVICO)
class Porta(QDBusAbstractAdaptor):
    """Os três comandos da barra, sem argumentos."""

    def __init__(self, objeto, barra):
        super().__init__(objeto)
        self._barra = barra

    @pyqtSlot()
    def Tocar(self):
        self._barra.tocar()

    @pyqtSlot()
    def Proxima(self):
        self._barra.proxima()

    @pyqtSlot()
    def Anterior(self):
        self._barra.anterior()


def escrever(linha):
    try:
        sys.stdout.buffer.write(linha.encode('utf-8') + b'\n')
        sys.stdout.buffer.flush()
    except OSError:
        # Sem quem leia, não há barra. O que ficou no buffer falharia de novo na saída.
        os._exit(0)


def vigiar_barra(app):
    """Avisos do fim da barra: a morte do processo dela ou o cano fechado.

    O cano sozinho não basta: uma janela aberta por um clique pode herdá-lo da
    Waybar e mantê-lo aberto depois que ela sai.
    """
    avisos = [QSocketNotifier(sys.stdout.fileno(), QSocketNotifier.Type.Exception, app)]
    pai = os.getppid()
    try:
        avisos.append(QSocketNotifier(os.pidfd_open(pai), QSocketNotifier.Type.Read, app))
    except ProcessLookupError:
        return False
    except OSError:
        # Pai fora do namespace de processos: resta o cano.
        pass
    for aviso in avisos:
        aviso.activated.connect(app.quit)
    return os.getppid() == pai


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    # Com o gancho padrão, o PyQt derruba o processo em qualquer exceção de slot.
    sys.excepthook = traceback.print_exception
    app = QCoreApplication(sys.argv[:1])
    if not vigiar_barra(app):
        return 0
    barramento = QDBusConnection.sessionBus()
    if not barramento.isConnected():
        print('jangada-miniplayer-barra: sem barramento D-Bus de sessão', file=sys.stderr)
        return 1
    monitor = Monitor(barramento, posicao=False)
    barra = Barra(monitor, escrever)
    monitor.definir_visivel(True)
    objeto = QObject()
    porta = Porta(objeto, barra)  # noqa: F841
    barramento.registerObject(OBJETO, objeto)
    # Com duas barras, a segunda espera na fila e assume se a primeira sair.
    interface = barramento.interface()
    interface.setTimeout(PRAZO)
    interface.registerService(SERVICO, QDBusConnectionInterface.ServiceQueueOptions.QueueService,
                              QDBusConnectionInterface.ServiceReplacementOptions.DontAllowReplacement)
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
