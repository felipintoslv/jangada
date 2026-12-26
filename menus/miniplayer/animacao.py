"""Barras do som na base da janela e o pulso dos graves."""
import time

from PyQt6.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QWidget

from pecas import mistura
from som import BARRAS

QUADRO = 33
SEM_SOM = 150
ESPALHA, ALCANCE = 0.68, 5
QUEDA = 0.82
GRAVES = 6
GANHO = 7
# Abaixo disso é flutuação: um pulso fraco ocuparia a vez da batida seguinte.
LIMIAR = 0.25
INTERVALO_PULSOS = 0.333
SUBIDA = 0.08


def limitar(valor):
    return min(1.0, max(0.0, valor))


def alturas(valores):
    """Cada pico se espalha pelos vizinhos; a curva realça os sons fracos."""
    pesos = [ESPALHA ** d for d in range(ALCANCE + 1)]
    fim = len(valores)
    return [min(1.0, max(valores[j] * pesos[abs(i - j)]
                         for j in range(max(0, i - ALCANCE), min(fim, i + ALCANCE + 1))) ** 0.62 * 1.05)
            for i in range(fim)]


class Pulso:
    """Batida dos graves, de 0 a 1: sobe de uma vez e cai aos poucos."""

    def __init__(self):
        self.valor = 0.0
        self._media = None
        self._inicio = float('-inf')
        self._subindo = False

    def medir(self, valores, agora):
        grave = sum(valores[:GRAVES]) / GRAVES
        media = grave if self._media is None else self._media
        self._media = media * 0.92 + grave * 0.08
        batida = limitar((grave - media * 1.15) * GANHO)
        self.cair()
        desde = agora - self._inicio
        if desde >= INTERVALO_PULSOS and batida >= LIMIAR and batida > self.valor:
            self._inicio, self._subindo, self.valor = agora, True, batida
        elif self._subindo and desde <= SUBIDA and batida > self.valor:
            # O Cava leva dois ou três quadros até o topo: ainda é o mesmo pulso.
            self.valor = batida
        else:
            self._subindo = False
        return self.valor

    def cair(self):
        self.valor = self.valor * QUEDA if self.valor > 0.01 else 0.0

    def esquecer(self):
        self._media = None


class FaixaAnimacao(QWidget):
    """Faixa inferior das barras; desligada, não ocupa altura."""

    pulsou = pyqtSignal(float)

    ALTURA = 40
    MARGEM = 12
    BASE = 8
    MINIMA = 2
    LARGURA_BARRA = 4.5
    TONS = 24

    def __init__(self, ligada=False, pai=None):
        super().__init__(pai)
        self.setFixedHeight(self.ALTURA if ligada else 0)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.alturas = [0.0] * BARRAS
        self.pulso = Pulso()
        self._cores = []
        self._relogio = QTimer(self)
        self._relogio.timeout.connect(self._descer)

    def aplicar_cores(self, cores):
        self._cores = [mistura(cores['primaria'], cores['superficie'], 0.35 + 0.65 * tom / self.TONS)
                       for tom in range(self.TONS + 1)]
        self.update()

    def receber(self, valores):
        # Se os quadros pararem, por qualquer motivo, as barras descem.
        self._relogio.start(SEM_SOM)
        self._mostrar(alturas(valores), self.pulso.medir(valores, time.monotonic()))

    def _descer(self):
        self._relogio.start(QUADRO)
        self.pulso.esquecer()
        self.pulso.cair()
        self._mostrar([a * QUEDA if a > 0.01 else 0.0 for a in self.alturas], self.pulso.valor)
        if not any(self.alturas) and not self.pulso.valor:
            self._relogio.stop()

    def _mostrar(self, novas, pulso):
        if novas != self.alturas:
            self.alturas = novas
            self.update()
        self.pulsou.emit(pulso)

    def paintEvent(self, _evento):
        if not self._cores:
            return
        passo = (self.width() - 2 * self.MARGEM - self.LARGURA_BARRA) / (BARRAS - 1)
        base = self.height() - self.BASE
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        pintor.setPen(Qt.PenStyle.NoPen)
        for i, parte in enumerate(self.alturas):
            altura = max(self.MINIMA, parte * base)
            raio = min(self.LARGURA_BARRA, altura) / 2
            pintor.setBrush(self._cores[round(parte * self.TONS)])
            pintor.drawRoundedRect(QRectF(self.MARGEM + i * passo, base - altura, self.LARGURA_BARRA, altura),
                                   raio, raio)
        pintor.end()
