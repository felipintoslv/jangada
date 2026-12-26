"""Barras do som na base da janela e o pulso das batidas."""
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
GANHO = 4
# Abaixo disso é flutuação: um pulso fraco ocuparia a vez da batida seguinte.
LIMIAR = 0.4
# O piso do pico impede que o quase silêncio vire batida; acima do outro valor,
# a música tem graves bastantes para eles marcarem o ritmo sozinhos.
PICO_MINIMO, PICO_GRAVES = 0.06, 0.10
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


class Energia:
    """Quanto um trecho do som salta da própria média, na escala do pico recente."""

    def __init__(self):
        self.media = None
        self.pico = PICO_MINIMO

    def batida(self, valores):
        agora = sum(valores) / len(valores)
        media = agora if self.media is None else self.media
        self.media = media * 0.92 + agora * 0.08
        self.pico = max(self.pico * 0.996, agora, PICO_MINIMO)
        return limitar((agora - media * 1.15) / self.pico * GANHO)


class Pulso:
    """Batida da música, de 0 a 1: sobe de uma vez e cai aos poucos.

    Os graves marcam a batida; sem eles, como em voz e violão, vale a maior
    entre a deles e a das 48 barras.
    """

    def __init__(self):
        self.valor = 0.0
        self.esquecer()
        self._inicio = float('-inf')
        self._subindo = False

    def medir(self, valores, agora):
        batida, geral = self._graves.batida(valores[:GRAVES]), self._geral.batida(valores)
        if self._graves.pico <= PICO_GRAVES:
            batida = max(batida, geral)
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
        """Depois de pausa ou troca de reprodutor, médias e picos recomeçam."""
        self._graves, self._geral = Energia(), Energia()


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
