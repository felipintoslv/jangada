"""Faixa inferior reservada às barras do Cava; vazia e sem altura por enquanto."""
from PyQt6.QtWidgets import QWidget


class FaixaAnimacao(QWidget):
    ALTURA = 0

    def __init__(self, pai=None):
        super().__init__(pai)
        self.setFixedHeight(self.ALTURA)
