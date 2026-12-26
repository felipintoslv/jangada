"""Janela do miniplayer e a coordenação entre as chamadas pelo D-Bus.

Abre pelo `jangada-miniplayer`. A primeira chamada fica com o nome
org.jangada.Miniplayer; as seguintes pedem Alternar a ela e saem. Nada é
gravado em disco.
"""
from pathlib import Path
import signal
import sys
import traceback

sys.dont_write_bytecode = True
_PASTA = str(Path(__file__).resolve().parent)
if _PASTA not in sys.path:
    sys.path.insert(0, _PASTA)

from PyQt6.QtCore import QObject, Qt, pyqtClassInfo, pyqtSlot  # noqa: E402
from PyQt6.QtDBus import QDBusAbstractAdaptor, QDBusConnection, QDBusMessage  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QProgressBar,  # noqa: E402
                             QVBoxLayout, QWidget)

from animacao import FaixaAnimacao  # noqa: E402
from capa import BuscaCapa  # noqa: E402
from dados import Estado, carregar_cores, relogio  # noqa: E402
from mpris import PRAZO, Monitor  # noqa: E402
from pecas import BotaoMidia, Capa, Deslizador, Icone, Rotulo, mistura  # noqa: E402

CLASSE = 'org.jangada.miniplayer'
SERVICO = 'org.jangada.Miniplayer'
OBJETO = '/org/jangada/Miniplayer'
LARGURA, ALTURA, MARGEM = 380, 150, 12


class Miniplayer(QWidget):
    def __init__(self, monitor, busca=None):
        super().__init__()
        self.monitor = monitor
        self.busca = busca or BuscaCapa(self)
        self._endereco_capa = ''
        self.setObjectName('Miniplayer')
        self.setWindowTitle('Miniplayer Jangada')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        # A dica precisa aparecer também com a janela sem foco.
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        # O foco neutro é a própria janela: sem ela aceitar foco, o Qt o põe no
        # primeiro botão ao ativar, e Espaço mandaria um comando sem aviso.
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setFixedSize(LARGURA, ALTURA + FaixaAnimacao.ALTURA)
        self._montar()
        self.aplicar_cores()
        self.atualizar()
        self.monitor.mudou.connect(self.atualizar)
        self.busca.pronta.connect(self._capa_pronta)

    def _montar(self):
        self.capa = Capa(ALTURA - 2 * MARGEM)
        self.titulo = Rotulo('Titulo')
        self.artista = Rotulo('Artista')
        self.album = Rotulo('Album')
        self.decorrido = QLabel(objectName='Tempo', textFormat=Qt.TextFormat.PlainText)
        self.duracao = QLabel(objectName='Tempo', textFormat=Qt.TextFormat.PlainText)
        self.barra = QProgressBar(maximum=1000, textVisible=False)
        self.barra.setFixedHeight(4)
        self.barra.setAccessibleName('Posição na faixa')
        self.anterior = BotaoMidia('anterior', 'Faixa anterior')
        self.alternar_musica = BotaoMidia('tocar', 'Tocar', principal=True)
        self.proxima = BotaoMidia('proxima', 'Próxima faixa')
        self.icone_volume = Icone('volume')
        self.volume = Deslizador(Qt.Orientation.Horizontal, maximum=100, singleStep=5, pageStep=5)
        self.volume.setAccessibleName('Volume do reprodutor')

        self.anterior.clicked.connect(lambda: self._comandar('Previous'))
        self.alternar_musica.clicked.connect(lambda: self._comandar('PlayPause'))
        self.proxima.clicked.connect(lambda: self._comandar('Next'))
        self.volume.valueChanged.connect(self._volume_mudou)
        self.volume.sliderReleased.connect(self.atualizar)

        tempos = QHBoxLayout()
        tempos.setSpacing(8)
        tempos.addWidget(self.decorrido)
        tempos.addWidget(self.barra, 1)
        tempos.addWidget(self.duracao)

        comandos = QHBoxLayout()
        comandos.setSpacing(4)
        for botao in (self.anterior, self.alternar_musica, self.proxima):
            comandos.addWidget(botao)
        comandos.addSpacing(8)
        comandos.addWidget(self.icone_volume)
        comandos.addWidget(self.volume, 1)

        textos = QVBoxLayout()
        textos.setSpacing(2)
        for rotulo in (self.titulo, self.artista, self.album):
            textos.addWidget(rotulo)
        textos.addStretch(1)
        textos.addLayout(tempos)
        textos.addSpacing(4)
        textos.addLayout(comandos)

        corpo = QHBoxLayout()
        corpo.setContentsMargins(MARGEM, MARGEM, MARGEM, MARGEM)
        corpo.setSpacing(MARGEM)
        corpo.addWidget(self.capa)
        corpo.addLayout(textos, 1)

        self.animacao = FaixaAnimacao()
        tudo = QVBoxLayout(self)
        tudo.setContentsMargins(0, 0, 0, 0)
        tudo.setSpacing(0)
        tudo.addLayout(corpo, 1)
        tudo.addWidget(self.animacao)

    def aplicar_cores(self):
        cores = self.cores = carregar_cores()
        linha = mistura(cores['texto'], cores['superficie'], 0.22).name()
        trilho = mistura(cores['texto'], cores['superficie'], 0.4).name()
        apagado = mistura(cores['texto_suave'], cores['superficie'], 0.45).name()
        self.setStyleSheet(f"""
            #Miniplayer {{ background: {cores['superficie']}; }}
            QLabel {{ color: {cores['texto_suave']}; font-family: 'Inter', sans-serif; font-size: 13px; }}
            #Titulo {{ color: {cores['texto']}; font-size: 14px; font-weight: 600; }}
            #Tempo {{ font-family: 'JetBrains Mono', 'JetBrainsMono Nerd Font', monospace; }}
            QToolTip {{ color: {cores['texto']}; background: {cores['superficie']};
                        border: 1px solid {linha}; }}
            QProgressBar {{ background: {trilho}; border: none; border-radius: 2px; }}
            QProgressBar::chunk {{ background: {cores['primaria']}; border-radius: 2px; }}
            QSlider {{ min-height: 20px; }}
            QSlider::groove:horizontal {{ background: {trilho}; height: 4px; border-radius: 2px; }}
            QSlider::sub-page:horizontal {{ background: {cores['primaria']}; border-radius: 2px; }}
            QSlider::groove:horizontal:disabled, QSlider::sub-page:horizontal:disabled {{ background: {linha}; }}
            QSlider::handle:horizontal {{ background: {cores['texto']}; width: 12px; margin: -4px 0;
                                          border-radius: 6px; }}
            QSlider::handle:horizontal:focus {{ background: {cores['superficie']}; width: 8px;
                                                border: 2px solid {cores['texto']}; }}
            QSlider::handle:horizontal:disabled {{ background: {apagado}; }}
        """)
        for peca in (self.capa, self.anterior, self.alternar_musica, self.proxima):
            peca.aplicar_cores(cores)
        self._pintar_volume()

    def _pintar_volume(self):
        cores = self.cores
        self.icone_volume.definir_cor(cores['texto_suave'] if self.volume.isEnabled()
                                      else mistura(cores['texto_suave'], cores['superficie'], 0.45))

    def atualizar(self):
        atual = self.monitor.atual
        estado = atual.estado if atual else Estado()
        faixa = estado.faixa
        sem_faixa = not faixa.titulo and estado.status == 'Stopped'
        self.titulo.definir('Nada tocando' if sem_faixa else faixa.titulo or 'Faixa sem título')
        self.artista.definir(faixa.artista)
        self.album.definir(faixa.album)
        self._mostrar_tempo(estado)

        self._ligar(self.anterior, estado.pode_anterior)
        self._ligar(self.proxima, estado.pode_proxima)
        self._ligar(self.alternar_musica, estado.pode_alternar)
        self.alternar_musica.definir(*(('pausar', 'Pausar') if estado.tocando else ('tocar', 'Tocar')))

        self._ligar(self.volume, estado.pode_volume)
        if not (self.volume.isSliderDown() or (atual and atual.ajustando_volume)):
            self.volume.blockSignals(True)
            self.volume.setValue(round((estado.volume or 0.0) * 100))
            self.volume.blockSignals(False)
        self._dica_do_volume()
        self._pintar_volume()
        self._atualizar_capa(faixa.capa)

    def _ligar(self, peca, ligada):
        # O Qt passaria o foco da peça desligada ao botão seguinte.
        if not ligada and self.focusWidget() is peca:
            self.setFocus()
        peca.setEnabled(ligada)

    def _mostrar_tempo(self, estado):
        posicao, duracao = estado.posicao, estado.faixa.duracao
        if posicao is not None and duracao is not None:
            posicao = min(posicao, duracao)
        self.decorrido.setText(relogio(posicao))
        self.duracao.setText(relogio(duracao))
        # Sem a reserva, a barra encolheria quando o decorrido ganha dígitos.
        self.decorrido.setMinimumWidth(self.duracao.sizeHint().width())
        self.decorrido.setAccessibleName(f'Tempo decorrido: {relogio(posicao)}')
        self.duracao.setAccessibleName(f'Duração: {relogio(duracao)}')
        self.barra.setValue(round(1000 * posicao / duracao) if posicao is not None and duracao else 0)

    def _atualizar_capa(self, endereco):
        if endereco == self._endereco_capa:
            return
        self._endereco_capa = endereco
        self.busca.cancelar()
        self.capa.definir(None)
        if self.isVisible():
            self.busca.pedir(endereco)

    def _capa_pronta(self, endereco, imagem):
        if endereco == self._endereco_capa:
            self.capa.definir(imagem)

    def _comandar(self, metodo):
        if self.monitor.atual:
            self.monitor.atual.comandar(metodo)

    def _dica_do_volume(self):
        valor = f': {self.volume.value()}%' if self.volume.isEnabled() else ''
        self.volume.setToolTip(f'Volume do reprodutor{valor}')

    def _volume_mudou(self, valor):
        self._dica_do_volume()
        if self.monitor.atual:
            self.monitor.atual.definir_volume(valor / 100)

    def alternar(self):
        self.setVisible(not self.isVisible())

    def showEvent(self, evento):
        super().showEvent(evento)
        if evento.spontaneous():
            return
        self.setFocus()
        self.aplicar_cores()
        self.monitor.definir_visivel(True)
        if self.capa.imagem is None:
            self.busca.pedir(self._endereco_capa)

    def hideEvent(self, evento):
        super().hideEvent(evento)
        if not evento.spontaneous():
            self.monitor.definir_visivel(False)
            self.busca.cancelar()

    def closeEvent(self, evento):
        super().closeEvent(evento)
        QApplication.quit()


@pyqtClassInfo('D-Bus Interface', SERVICO)
class Porta(QDBusAbstractAdaptor):
    """A interface pública: só o método Alternar, sem argumentos."""

    def __init__(self, objeto, janela):
        super().__init__(objeto)
        self._janela = janela

    @pyqtSlot()
    def Alternar(self):
        self._janela.alternar()


def pedir_alternar(barramento):
    """Pede à instância em uso; o prazo cobre só a espera da resposta."""
    mensagem = QDBusMessage.createMethodCall(SERVICO, OBJETO, SERVICO, 'Alternar')
    mensagem.setAutoStartService(False)
    resposta = barramento.call(mensagem, timeout=PRAZO)
    if resposta.type() != QDBusMessage.MessageType.ErrorMessage:
        return 0
    print(f'jangada-miniplayer: a janela aberta não respondeu ({resposta.errorName()})', file=sys.stderr)
    return 1


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    # Com o gancho padrão, o PyQt derruba o processo em qualquer exceção de slot.
    sys.excepthook = traceback.print_exception
    app = QApplication(sys.argv[:1])
    app.setApplicationName('jangada-miniplayer')
    app.setDesktopFileName(CLASSE)
    app.setQuitOnLastWindowClosed(False)
    barramento = QDBusConnection.sessionBus()
    if not barramento.isConnected():
        print('jangada-miniplayer: sem barramento D-Bus de sessão', file=sys.stderr)
        return 1
    interface = barramento.interface()
    interface.setTimeout(PRAZO)
    if interface.isServiceRegistered(SERVICO).value():
        return pedir_alternar(barramento)
    janela = Miniplayer(Monitor(barramento))
    objeto = QObject()
    porta = Porta(objeto, janela)  # noqa: F841
    # O objeto vem antes do nome: quem achar o nome já consegue chamar.
    barramento.registerObject(OBJETO, objeto)
    if not barramento.registerService(SERVICO):
        return pedir_alternar(barramento)
    janela.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
