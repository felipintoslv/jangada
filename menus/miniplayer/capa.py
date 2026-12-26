"""Busca da capa do álbum: só https, só de dois domínios, só em memória."""
import re

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QSize, QTimer, QUrl, Qt, pyqtSignal
from PyQt6.QtGui import QImage, QImageReader
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

DOMINIOS = ('static.qobuz.com', 'i.scdn.co')
ENDERECO = re.compile(r'https://(?:%s)(?::443)?/[!-\[\]-~]*' % '|'.join(map(re.escape, DOMINIOS)), re.I | re.A)
LIMITE_BYTES = 5 * 1024 * 1024
LIMITE_LADO = 3000
LADO_EM_MEMORIA = 384
PRAZO = 10000
# Pela assinatura do conteúdo, para não acionar outros leitores do Qt (SVG etc.).
FORMATOS = ((b'\xff\xd8\xff', b'jpeg'), (b'\x89PNG\r\n\x1a\n', b'png'))


def endereco_permitido(texto):
    """QUrl do endereço da capa, ou None se ele sair das regras."""
    if not isinstance(texto, str) or not ENDERECO.fullmatch(texto):
        return None
    url = QUrl(texto, QUrl.ParsingMode.StrictMode)
    if (not url.isValid() or url.scheme() != 'https' or url.host() not in DOMINIOS
            or url.userInfo() or url.port(443) != 443):
        return None
    return url


def decodificar(conteudo):
    """QImage reduzida ao tamanho de uso; nula se o conteúdo for recusado."""
    formato = next((nome for marca, nome in FORMATOS if conteudo.startswith(marca)), None)
    if formato is None:
        return QImage()
    memoria = QBuffer()
    memoria.setData(QByteArray(conteudo))
    memoria.open(QIODevice.OpenModeFlag.ReadOnly)
    leitor = QImageReader(memoria, QByteArray(formato))
    leitor.setAutoDetectImageFormat(False)
    tamanho = leitor.size()
    if not tamanho.isValid() or tamanho.isEmpty() or max(tamanho.width(), tamanho.height()) > LIMITE_LADO:
        return QImage()
    if max(tamanho.width(), tamanho.height()) > LADO_EM_MEMORIA:
        menor = tamanho.scaled(LADO_EM_MEMORIA, LADO_EM_MEMORIA, Qt.AspectRatioMode.KeepAspectRatio)
        leitor.setScaledSize(menor.expandedTo(QSize(1, 1)))
    return leitor.read()


class BuscaCapa(QObject):
    """Um pedido por vez. Pedir outra capa abandona a anterior."""

    pronta = pyqtSignal(str, QImage)

    def __init__(self, pai=None, gerente=None):
        super().__init__(pai)
        self._gerente = gerente or QNetworkAccessManager(self)
        self._resposta = None
        self._endereco = ''
        self._conteudo = bytearray()
        self._prazo = QTimer(self, singleShot=True, interval=PRAZO)
        self._prazo.timeout.connect(self.cancelar)

    def pedir(self, endereco):
        self.cancelar()
        url = endereco_permitido(endereco)
        if url is None:
            return False
        pedido = QNetworkRequest(url)
        atributo = QNetworkRequest.Attribute
        pedido.setAttribute(atributo.RedirectPolicyAttribute,
                            QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        for nome in (atributo.CookieLoadControlAttribute, atributo.CookieSaveControlAttribute,
                     atributo.AuthenticationReuseAttribute):
            pedido.setAttribute(nome, QNetworkRequest.LoadControl.Manual)
        # Sem compressão, o corte por tamanho vale para o que chega de fato.
        pedido.setRawHeader(b'Accept-Encoding', b'identity')
        self._endereco = endereco
        self._conteudo = bytearray()
        resposta = self._resposta = self._gerente.get(pedido)
        resposta.setReadBufferSize(256 * 1024)
        resposta.readyRead.connect(lambda: self._ler(resposta))
        resposta.finished.connect(lambda: self._terminou(resposta))
        self._prazo.start()
        return True

    def cancelar(self):
        """Abandona o pedido em curso, sem avisar ninguém."""
        self._prazo.stop()
        resposta, self._resposta = self._resposta, None
        if resposta is not None:
            resposta.abort()
            resposta.deleteLater()

    def _ler(self, resposta):
        if resposta is not self._resposta:
            return False
        if resposta.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) != 200:
            self.cancelar()
            return False
        while resposta.bytesAvailable() > 0:
            pedaco = resposta.read(LIMITE_BYTES + 1 - len(self._conteudo))
            if not pedaco:
                break
            self._conteudo += bytes(pedaco)
            if len(self._conteudo) > LIMITE_BYTES:
                self.cancelar()
                return False
        return True

    def _terminou(self, resposta):
        if resposta is not self._resposta:
            return
        if resposta.error() != QNetworkReply.NetworkError.NoError:
            self.cancelar()
            return
        if not self._ler(resposta):
            return
        self._prazo.stop()
        self._resposta = None
        resposta.deleteLater()
        conteudo, self._conteudo = bytes(self._conteudo), bytearray()
        imagem = decodificar(conteudo)
        if not imagem.isNull():
            self.pronta.emit(self._endereco, imagem)
