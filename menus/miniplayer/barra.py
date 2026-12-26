"""Módulo custom/miniplayer da Waybar: a música em uso, numa linha JSON por mudança.

Um processo por barra, que termina com ela. A escolha do reprodutor é a do
miniplayer (mpris.Monitor). Os cliques e a rolagem chegam pelo D-Bus, e não por
outro processo que escolheria de novo: num empate, ele poderia comandar outro.
Com várias barras, uma é dona do nome no D-Bus: recebe os comandos e publica a
escolha, que as outras mostram.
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

from PyQt6.QtCore import QCoreApplication, QObject, QSocketNotifier, pyqtClassInfo, pyqtSignal, pyqtSlot  # noqa: E402
from PyQt6.QtDBus import (QDBusAbstractAdaptor, QDBusConnection, QDBusConnectionInterface,  # noqa: E402
                          QDBusMessage)

from dados import Estado  # noqa: E402
from mpris import DBUS, PRAZO, Monitor, chamar  # noqa: E402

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
    """Os três comandos da barra, sem argumentos, e a escolha da dona do nome."""

    Escolha = pyqtSignal(str)

    def __init__(self, objeto, barra, monitor):
        super().__init__(objeto)
        self._barra = barra
        self._monitor = monitor

    @pyqtSlot(result=str)
    def Atual(self):
        return self._monitor.atual.nome if self._monitor.atual else ''

    @pyqtSlot()
    def Tocar(self):
        self._barra.tocar()

    @pyqtSlot()
    def Proxima(self):
        self._barra.proxima()

    @pyqtSlot()
    def Anterior(self):
        self._barra.anterior()


class Fila(QObject):
    """A vez no nome do D-Bus: a dona publica a escolha dela, as outras a seguem."""

    def __init__(self, barramento, monitor, porta, pai=None):
        super().__init__(pai)
        self._barramento = barramento
        self._monitor = monitor
        self._porta = porta
        self._dona = ''
        self._publicada = None
        barramento.connect(DBUS, '/org/freedesktop/DBus', DBUS, 'NameOwnerChanged', self._mudou_dona)
        # De qualquer remetente: com o nome, o Qt perguntaria a dona de forma
        # síncrona. Quem publicou é conferido em _recebeu.
        barramento.connect('', OBJETO, SERVICO, 'Escolha', self._recebeu)
        monitor.mudou.connect(self._publicar)
        chamar(barramento, self, DBUS, '/org/freedesktop/DBus', DBUS, 'GetNameOwner', (SERVICO,),
               lambda resposta: self._chegou_dona(resposta[0]) if resposta and not self._dona else None)

    @property
    def _minha_vez(self):
        return self._dona == self._barramento.baseService()

    @pyqtSlot(QDBusMessage)
    def _mudou_dona(self, mensagem):
        argumentos = mensagem.arguments()
        if len(argumentos) == 3 and argumentos[0] == SERVICO:
            self._chegou_dona(argumentos[2])

    def _chegou_dona(self, dona):
        if dona == self._dona:
            return
        self._dona = dona
        # O que a dona anterior escolheu continua na tela: no empate, fica o atual.
        self._monitor.seguir(None)
        if dona and not self._minha_vez:
            chamar(self._barramento, self, dona, OBJETO, SERVICO, 'Atual', (),
                   lambda resposta: self._seguir(resposta) if dona == self._dona else None)

    def _seguir(self, argumentos):
        """O nome só tem efeito no Monitor se for de um reprodutor que ele conhece."""
        if argumentos and isinstance(argumentos[0], str):
            self._monitor.seguir(argumentos[0])

    @pyqtSlot(QDBusMessage)
    def _recebeu(self, mensagem):
        if not self._minha_vez and self._dona and mensagem.service() == self._dona:
            self._seguir(mensagem.arguments())

    def _publicar(self):
        nome = self._porta.Atual()
        if self._minha_vez and nome != self._publicada:
            self._publicada = nome
            self._porta.Escolha.emit(nome)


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
    porta = Porta(objeto, barra, monitor)
    barramento.registerObject(OBJETO, objeto)
    # Com duas barras, a segunda espera na fila e assume se a primeira sair.
    interface = barramento.interface()
    interface.setTimeout(PRAZO)
    interface.registerService(SERVICO, QDBusConnectionInterface.ServiceQueueOptions.QueueService,
                              QDBusConnectionInterface.ServiceReplacementOptions.DontAllowReplacement)
    fila = Fila(barramento, monitor, porta)  # noqa: F841
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
