"""Peças da janela: rótulo cortado, botões desenhados, capa e ícone de volume."""
import html

from PyQt6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, QSizeF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import (QAbstractButton, QApplication, QLabel, QSizePolicy, QSlider, QStyle,
                             QStyleOptionSlider, QWidget)


def mistura(cor, fundo, parte):
    """Cor sobre o fundo, com a parte dada (de 0 a 1)."""
    a, b = QColor(cor), QColor(fundo)
    return QColor(*(round(x * parte + y * (1 - parte))
                    for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


def contraste(a, b):
    """Razão de contraste da WCAG entre duas cores."""
    def luz(cor):
        partes = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                  for c in (x / 255 for x in QColor(cor).getRgb()[:3])]
        return 0.2126 * partes[0] + 0.7152 * partes[1] + 0.0722 * partes[2]
    clara, escura = sorted((luz(a), luz(b)), reverse=True)
    return (clara + 0.05) / (escura + 0.05)


def cor_do_trilho(cores):
    """A mistura mais leve, a partir de 40%, com 3:1 sobre a superfície."""
    for parte in range(40, 101):
        cor = mistura(cores['texto'], cores['superficie'], parte / 100)
        if contraste(cor, cores['superficie']) >= 3:
            break
    return cor


def dica(*linhas):
    """Dica com o texto de fora literal: <qt> fixa a leitura como marcação, que
    a dica decidiria sozinha, e o escape cobre o conteúdo."""
    linhas = [html.escape(linha) for linha in linhas if linha]
    return f'<qt>{"<br>".join(linhas)}</qt>' if linhas else ''


class Clique(QObject):
    """Clique simples nas peças dadas, contado ao soltar.

    Arrastar além da distância do Qt não conta, nem com SUPER, que move a janela.
    """

    feito = pyqtSignal()

    def __init__(self, pecas, pai=None):
        super().__init__(pai)
        self._inicio = None
        for peca in pecas:
            peca.installEventFilter(self)

    def _vale(self, evento):
        return (evento.button() == Qt.MouseButton.LeftButton
                and not evento.modifiers() & Qt.KeyboardModifier.MetaModifier)

    def _parado(self, evento):
        return (evento.position() - self._inicio).manhattanLength() <= QApplication.startDragDistance()

    def eventFilter(self, peca, evento):
        tipo = evento.type()
        if tipo in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            self._inicio = evento.position() if self._vale(evento) else None
        elif tipo == QEvent.Type.MouseMove:
            if self._inicio is not None and not self._parado(evento):
                self._inicio = None
        elif tipo == QEvent.Type.MouseButtonRelease:
            valeu = self._inicio is not None and self._vale(evento) and self._parado(evento)
            self._inicio = None
            if valeu and peca.isEnabled():
                self.feito.emit()
        else:
            return super().eventFilter(peca, evento)
        return True


class Rotulo(QLabel):
    """Texto puro numa linha, com reticências quando não cabe."""

    def __init__(self, nome, pai=None):
        super().__init__(pai)
        self.setObjectName(nome)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._inteiro = ''
        self._acao = ''

    def definir(self, texto):
        self._inteiro = texto
        self.setAccessibleName(texto)
        self._cortar()

    def definir_acao(self, acao):
        self._acao = acao
        self._cortar()

    def _cortar(self):
        largura = self.contentsRect().width()
        cortado = self.fontMetrics().elidedText(self._inteiro, Qt.TextElideMode.ElideRight, largura)
        self.setText(cortado)
        self.setToolTip(dica(self._inteiro if cortado != self._inteiro else '', self._acao))

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._cortar()


def triangulo(x, y, largura, altura):
    """Triângulo deitado; largura negativa aponta para a esquerda."""
    caminho = QPainterPath()
    caminho.addPolygon(QPolygonF([QPointF(x, y), QPointF(x + largura, y + altura / 2), QPointF(x, y + altura)]))
    caminho.closeSubpath()
    return caminho


def desenho(nome):
    """Contorno do símbolo num quadro de 16 por 16."""
    caminho = QPainterPath()
    if nome == 'tocar':
        caminho = triangulo(4.5, 2, 10, 12)
    elif nome == 'pausar':
        caminho.addRoundedRect(QRectF(3.5, 2.5, 3, 11), 1, 1)
        caminho.addRoundedRect(QRectF(9.5, 2.5, 3, 11), 1, 1)
    elif nome == 'proxima':
        caminho = triangulo(3, 3, 8, 10)
        caminho.addRect(QRectF(11, 3, 2, 10))
    elif nome == 'anterior':
        caminho = triangulo(13, 3, -8, 10)
        caminho.addRect(QRectF(3, 3, 2, 10))
    elif nome == 'nota':
        caminho.setFillRule(Qt.FillRule.WindingFill)
        caminho.addEllipse(QRectF(2, 10.5, 5, 4))
        caminho.addEllipse(QRectF(9, 9, 5, 4))
        # As hastes começam abaixo da barra, para não formar dente no canto.
        caminho.addRect(QRectF(5.8, 4, 1.2, 8.5))
        caminho.addRect(QRectF(12.8, 2.5, 1.2, 8.5))
        caminho.addPolygon(QPolygonF([QPointF(5.8, 3), QPointF(14, 1.5), QPointF(14, 4), QPointF(5.8, 5.5),
                                      QPointF(5.8, 3)]))
    elif nome == 'volume':
        caminho.addPolygon(QPolygonF([QPointF(1.5, 6), QPointF(4.5, 6), QPointF(8.5, 2.5), QPointF(8.5, 13.5),
                                      QPointF(4.5, 10), QPointF(1.5, 10), QPointF(1.5, 6)]))
        caminho.addRect(QRectF(11, 6.2, 0.2, 3.6))
        caminho.addRect(QRectF(13.6, 4.2, 0.2, 7.6))
    return caminho


def pintar(pintor, nome, centro, lado, cor):
    pintor.save()
    pintor.translate(centro.x() - lado / 2, centro.y() - lado / 2)
    pintor.scale(lado / 16, lado / 16)
    traco = QPen(QColor(cor), 0.8)
    traco.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pintor.setPen(traco)
    pintor.setBrush(QColor(cor))
    pintor.drawPath(desenho(nome))
    pintor.restore()


class BotaoMidia(QAbstractButton):
    LADO = 32

    def __init__(self, simbolo, nome, principal=False, pai=None):
        super().__init__(pai)
        self.principal = principal
        self.cores = {}
        self.definir(simbolo, nome)
        self.setFixedSize(self.LADO, self.LADO)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def definir(self, simbolo, nome):
        self.simbolo = simbolo
        self.setAccessibleName(nome)
        self.setToolTip(nome)
        self.update()

    def aplicar_cores(self, cores):
        self.cores = cores
        self.update()

    def enterEvent(self, evento):
        super().enterEvent(evento)
        self.update()

    def leaveEvent(self, evento):
        super().leaveEvent(evento)
        self.update()

    def paintEvent(self, _evento):
        cores = self.cores
        if not cores:
            return
        fundo = QColor(cores['superficie'])
        cor = QColor(cores['texto'])
        circulo = None
        if not self.isEnabled():
            cor = mistura(cores['texto_suave'], fundo, 0.45)
            if self.principal:
                circulo = mistura(cores['texto'], fundo, 0.1)
        elif self.principal:
            circulo, cor = QColor(cores['primaria']), QColor(cores['texto_primario'])
            if self.isDown() or self.underMouse():
                circulo = mistura(circulo, cores['texto'], 0.8)
        elif self.isDown() or self.underMouse():
            circulo = mistura(cores['texto'], fundo, 0.2 if self.isDown() else 0.12)
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        pintor.setPen(Qt.PenStyle.NoPen)
        # O clique não dá foco ao botão: quem tem foco chegou pelo teclado.
        anel = self.hasFocus()
        if circulo is not None:
            # Com foco, um vão separa o anel do círculo: as duas cores podem ser parecidas.
            folga = 4 if anel else 0
            pintor.setBrush(circulo)
            pintor.drawEllipse(area.adjusted(folga, folga, -folga, -folga))
        pintar(pintor, self.simbolo, area.center(), 16, cor)
        if anel:
            pintor.setBrush(Qt.BrushStyle.NoBrush)
            pintor.setPen(QPen(QColor(cores['texto']), 2))
            pintor.drawEllipse(area)
        pintor.end()


class Deslizador(QSlider):
    """Controle horizontal em que o clique no trilho vai ao ponto clicado."""

    def mousePressEvent(self, evento):
        if evento.button() == Qt.MouseButton.LeftButton:
            opcao = QStyleOptionSlider()
            self.initStyleOption(opcao)
            alca = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opcao,
                                               QStyle.SubControl.SC_SliderHandle, self)
            x = evento.position().toPoint().x()
            if not alca.left() <= x <= alca.right():
                self.setValue(QStyle.sliderValueFromPosition(
                    self.minimum(), self.maximum(), x - alca.width() // 2, self.width() - alca.width()))
        # A alça já está sob o ponteiro: o Qt segue daqui com o arrasto.
        super().mousePressEvent(evento)


class Icone(QWidget):
    def __init__(self, simbolo, pai=None):
        super().__init__(pai)
        self.simbolo = simbolo
        self.cor = QColor()
        self.setFixedSize(QSize(16, 16))

    def definir_cor(self, cor):
        self.cor = QColor(cor)
        self.update()

    def paintEvent(self, _evento):
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        pintar(pintor, self.simbolo, QRectF(self.rect()).center(), 16, self.cor)
        pintor.end()


class Capa(QAbstractButton):
    """Capa do álbum, ou uma nota musical quando não há imagem aceita.

    É botão para levar à janela do reprodutor também pelo teclado.
    """

    RAIO = 8

    def __init__(self, lado, pai=None):
        super().__init__(pai)
        self.setFixedSize(lado, lado)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._acao = ''
        self.definir(None)
        self.cores = {}

    def definir(self, imagem):
        self.imagem = imagem
        self._nomear()
        self.update()

    def definir_acao(self, acao):
        self._acao = acao
        self.setToolTip(dica(acao))
        self._nomear()

    def _nomear(self):
        figura = 'Sem capa' if self.imagem is None else 'Capa do álbum'
        self.setAccessibleName(self._acao or figura)
        self.setAccessibleDescription(figura if self._acao else '')

    def aplicar_cores(self, cores):
        self.cores = cores
        self.update()

    def paintEvent(self, _evento):
        if not self.cores:
            return
        area = QRectF(self.rect())
        recorte = QPainterPath()
        recorte.addRoundedRect(area, self.RAIO, self.RAIO)
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        pintor.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        fundo = mistura(self.cores['texto'], self.cores['superficie'], 0.1)
        pintor.fillPath(recorte, fundo)
        if self.imagem is None:
            pintar(pintor, 'nota', area.center(), 40, mistura(self.cores['texto_suave'], fundo, 0.6))
        else:
            tamanho = QSizeF(self.imagem.size()).scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
            alvo = QRectF(0, 0, max(1, tamanho.width()), max(1, tamanho.height()))
            alvo.moveCenter(area.center())
            pintor.setClipPath(recorte)
            pintor.drawImage(alvo, self.imagem)
            pintor.setClipping(False)
        fio = QColor(self.cores['texto'])
        fio.setAlphaF(0.14)
        pintor.setPen(QPen(fio, 1))
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.drawRoundedRect(area.adjusted(0.5, 0.5, -0.5, -0.5), self.RAIO - 0.5, self.RAIO - 0.5)
        if self.hasFocus():
            # Duas cores: uma delas se destaca, qualquer que seja a capa.
            for recuo, cor in ((1, 'texto'), (3, 'superficie')):
                pintor.setPen(QPen(QColor(self.cores[cor]), 2))
                pintor.drawRoundedRect(area.adjusted(recuo, recuo, -recuo, -recuo), self.RAIO - recuo, self.RAIO - recuo)
        pintor.end()
