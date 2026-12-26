"""Barras do som na base da janela."""
from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QWidget

from pecas import mistura
from som import BARRAS

QUADRO = 33
SEM_SOM = 150
ESPALHA, ALCANCE = 0.68, 5
QUEDA = 0.82


def alturas(valores):
    """Cada pico se espalha pelos vizinhos; a curva realça os sons fracos."""
    pesos = [ESPALHA ** d for d in range(ALCANCE + 1)]
    fim = len(valores)
    return [min(1.0, max(valores[j] * pesos[abs(i - j)]
                         for j in range(max(0, i - ALCANCE), min(fim, i + ALCANCE + 1))) ** 0.62 * 1.05)
            for i in range(fim)]


class FaixaAnimacao(QWidget):
    """Faixa inferior das barras; desligada, não ocupa altura."""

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
        self._mostrar(alturas(valores))

    def _descer(self):
        self._relogio.start(QUADRO)
        self._mostrar([a * QUEDA if a > 0.01 else 0.0 for a in self.alturas])
        if not any(self.alturas):
            self._relogio.stop()

    def _mostrar(self, novas):
        if novas != self.alturas:
            self.alturas = novas
            self.update()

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
