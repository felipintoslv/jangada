"""Janela Qt da conversa com o Vigia, sobre o motor de conversa.py.

O retrato e as chamadas ao agy rodam em outra linha de execução. A linha
principal mostra as respostas em Markdown sem HTML, sem imagem e sem recurso
carregado; o resto é texto puro. Abre pelo `jangada-vigia janela`.
"""
import argparse
import fcntl
import html
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import threading
import time

RAIZ = Path(__file__).resolve().parents[2]
for _pasta in (RAIZ / 'menus/vigia', RAIZ / 'menus/tarefas', RAIZ / 'default'):
    if str(_pasta) not in sys.path:
        sys.path.insert(0, str(_pasta))
sys.dont_write_bytecode = True

from PyQt6.QtCore import QObject, QTimer, QUrl, Qt, pyqtSignal  # noqa: E402
from PyQt6.QtGui import (QColor, QDesktopServices, QFont, QGuiApplication, QKeySequence, QShortcut,  # noqa: E402
                         QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument,
                         QTextDocumentFragment, QTextFormat, QTextImageFormat)
from PyQt6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLabel, QPlainTextEdit,  # noqa: E402
                             QSizePolicy, QTextBrowser, QVBoxLayout, QWidget)
from aparencia import AvisoReserva, BotaoComMotivo, Cabecalho, botao, folha_de_estilo  # noqa: E402
from conversa import Conversa, ErroConversa, filtrar  # noqa: E402
from visual.fichas import carregar_com_diagnostico  # noqa: E402

LOGO = RAIZ / 'default/logo/jangada-symbolic.svg'
RISCOS = RAIZ / 'docs/vigia/riscos.md'
CLASSE = 'org.jangada.vigia'
# hyprctl dispatch só aceita expressão Lua; na string Lua a barra vai dobrada
# para chegar como \. na expressão regular da classe.
FOCO_LUA = 'hl.dsp.focus({ window = "class:^(' + CLASSE.replace('.', '\\\\.') + ')$" })'
TEMPO_RETRATO = 300
AVISO_SAIDA = ('Sai da máquina: o retrato do sistema, já mascarado, e as suas perguntas, '
               'enviados ao agy (serviço do Google). Nada é aplicado no sistema.')
SEM_PROPOSTA = 'Peça uma proposta primeiro.'
LINK_RECUSADO = 'o link não foi aberto: só endereços http e https públicos abrem no navegador.'
LINK_NAO_PUBLICO = 'o link não foi aberto: o nome aponta para endereço local ou privado, ou não foi resolvido.'
SUFIXOS_LOCAIS = ('local', 'localhost', 'lan', 'home', 'internal', 'intranet', 'corp', 'home.arpa')
MARKDOWN = QTextDocument.MarkdownFeature.MarkdownDialectGitHub | QTextDocument.MarkdownFeature.MarkdownNoHTML
TAMANHO_TITULO = {1: 20, 2: 18}
FONTE_CODIGO = ['JetBrains Mono', 'JetBrainsMono Nerd Font', 'monospace']
# Os mesmos caracteres que filtrar() tira; o leitor de Markdown pode recriá-los por entidade (&#x202E;).
INVISIVEIS = re.compile('[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]')
ENTIDADE_NUMERICA = re.compile(r'&#(?:[xX]([0-9a-fA-F]{1,6})|([0-9]{1,7}));')
PARTE_NUMERICA = re.compile(r'0x[0-9a-f]*|[0-9]+')


def endereco_publico(ip):
    enderecos = [ip]
    if ip.version == 6:
        enderecos += [ip.ipv4_mapped, ip.sixtofour, ip.teredo[1] if ip.teredo else None]
    return all(e.is_global and not e.is_multicast for e in enderecos if e is not None)


def nome_do_link(url):
    return url.host(QUrl.ComponentFormattingOption.FullyEncoded).lower().rstrip('.')


def link_permitido(url):
    """Só http e https de endereço público: nada local, privado ou de enlace local.

    Confere só o texto do endereço; o nome é resolvido no clique, por nome_publico.
    """
    if not url.isValid() or url.scheme().lower() not in ('http', 'https'):
        return False
    host = nome_do_link(url)
    if not host:
        return False
    try:
        return endereco_publico(ipaddress.ip_address(host))
    except ValueError:
        pass
    partes = host.split('.')
    if len(partes) < 2 or any(host == sufixo or host.endswith('.' + sufixo) for sufixo in SUFIXOS_LOCAIS):
        return False
    # O navegador lê 127.1, 0x7f.1 e 2130706433 como IP.
    return not all(PARTE_NUMERICA.fullmatch(parte) for parte in partes)


def nome_publico(host, resolver):
    """Todos os endereços do nome são públicos; falha de resolução recusa."""
    try:
        enderecos = {resposta[4][0].split('%')[0] for resposta in resolver(host, None)}
        return bool(enderecos) and all(endereco_publico(ipaddress.ip_address(e)) for e in enderecos)
    except (OSError, UnicodeError, ValueError, TypeError, IndexError):
        return False


class DocumentoSemRecursos(QTextDocument):
    """Documento que não carrega imagem, folha de estilo nem HTML, local ou remoto."""

    def loadResource(self, tipo, url):
        return None


def _decodificar(entidade):
    numero = int(entidade.group(1), 16) if entidade.group(1) else int(entidade.group(2))
    return chr(numero) if numero <= 0x10FFFF and not 0xD800 <= numero <= 0xDFFF else ''


def limpar_endereco(endereco):
    """Destino de link ou imagem sem controle nem direção, também os escritos por entidade.

    O Qt deixa as entidades do destino por extenso; o CommonMark as decodifica.
    """
    return INVISIVEIS.sub('', ENTIDADE_NUMERICA.sub(_decodificar, endereco))


def _limpar_documento(doc):
    """Tira controle, direção e invisíveis do texto, dos destinos de link e das imagens já lidos."""
    trocas = []
    bloco = doc.begin()
    while bloco.isValid():
        iterador = bloco.begin()
        while not iterador.atEnd():
            trecho = iterador.fragment()
            iterador += 1
            formato = trecho.charFormat()
            novo = QTextImageFormat(formato.toImageFormat()) if formato.isImageFormat() else QTextCharFormat(formato)
            mudou = False
            if formato.isAnchor():
                limpo = limpar_endereco(formato.anchorHref())
                mudou |= limpo != formato.anchorHref()
                novo.setAnchorHref(limpo)
            if formato.isImageFormat():
                limpo = limpar_endereco(novo.name())
                mudou |= limpo != novo.name()
                novo.setName(limpo)
            for propriedade in (QTextFormat.Property.ImageAltText, QTextFormat.Property.ImageTitle):
                valor = formato.property(propriedade)
                if isinstance(valor, str) and INVISIVEIS.search(valor):
                    novo.setProperty(propriedade, INVISIVEIS.sub('', valor))
                    mudou = True
            texto = INVISIVEIS.sub('', trecho.text())
            if mudou or texto != trecho.text():
                trocas.append((trecho.position(), trecho.position() + trecho.length(), texto, novo))
        bloco = bloco.next()
    cursor = QTextCursor(doc)
    for inicio, fim, texto, formato in reversed(trocas):
        cursor.setPosition(inicio)
        cursor.setPosition(fim, QTextCursor.MoveMode.KeepAnchor)
        if texto:
            cursor.insertText(texto, formato)
        else:
            cursor.removeSelectedText()


def _formato_suave(c):
    formato = QTextCharFormat()
    formato.setForeground(QColor(c['texto_suave']))
    return formato


def _formatar_markdown(doc, c):
    """Aplica a identidade ao documento lido do Markdown.

    Imagem vira texto e o destino de cada link aparece por extenso ao lado.
    """
    blocos, trechos, imagens, links = [], [], [], []
    bloco = doc.begin()
    while bloco.isValid():
        formato_bloco = bloco.blockFormat()
        nivel = formato_bloco.headingLevel()
        codigo = formato_bloco.hasProperty(QTextFormat.Property.BlockCodeFence)
        citacao = formato_bloco.hasProperty(QTextFormat.Property.BlockQuoteLevel)
        if codigo or citacao:
            novo_bloco = QTextBlockFormat(formato_bloco)
            if codigo:
                novo_bloco.setBackground(QColor(c['superficie_elevada']))
                novo_bloco.setLeftMargin(8)
                novo_bloco.setRightMargin(8)
            else:
                novo_bloco.setLeftMargin(16)
                novo_bloco.setRightMargin(0)
            blocos.append((bloco.position(), novo_bloco))
        iterador = bloco.begin()
        while not iterador.atEnd():
            trecho = iterador.fragment()
            iterador += 1
            formato = trecho.charFormat()
            inicio, fim = trecho.position(), trecho.position() + trecho.length()
            if formato.isAnchor():
                destino = formato.anchorHref()
                if links and links[-1][1] == inicio and links[-1][2] == destino:
                    links[-1][1] = fim
                    links[-1][3] += trecho.text()
                else:
                    links.append([inicio, fim, destino, trecho.text()])
            if formato.isImageFormat():
                imagem = formato.toImageFormat()
                alt = str(formato.property(QTextFormat.Property.ImageAltText) or '').strip()
                imagens.append((inicio, f'[imagem não exibida: {alt or "sem descrição"} ({imagem.name()})]'))
                continue
            novo = QTextCharFormat(formato)
            if nivel:
                novo.clearProperty(QTextFormat.Property.FontSizeAdjustment)
                novo.setProperty(QTextFormat.Property.FontPixelSize, TAMANHO_TITULO.get(nivel, 16))
                novo.setFontWeight(QFont.Weight.DemiBold)
            if codigo or formato.fontFixedPitch():
                novo.setFontFamilies(FONTE_CODIGO)
                novo.setFontFixedPitch(True)
                novo.setProperty(QTextFormat.Property.FontPixelSize, 13)
                novo.setBackground(QColor(c['superficie_elevada']))
            if citacao:
                novo.setForeground(QColor(c['texto_suave']))
            if formato.isAnchor():
                novo.setForeground(QColor(c['primaria']))
                novo.setFontUnderline(True)
            trechos.append((inicio, fim, novo))
        bloco = bloco.next()
    cursor = QTextCursor(doc)
    for posicao, formato_bloco in blocos:
        cursor.setPosition(posicao)
        cursor.setBlockFormat(formato_bloco)
    for inicio, fim, formato in trechos:
        cursor.setPosition(inicio)
        cursor.setPosition(fim, QTextCursor.MoveMode.KeepAnchor)
        cursor.setCharFormat(formato)
    # De trás para a frente, para as posições guardadas continuarem certas;
    # no empate, a imagem sai antes do destino do link que termina ali.
    insercoes = [(posicao, 1, texto) for posicao, texto in imagens]
    insercoes += [(fim, 0, f' ({destino})') for _, fim, destino, texto in links if texto.strip() != destino]
    for posicao, imagem, texto in sorted(insercoes, reverse=True):
        cursor.setPosition(posicao)
        if imagem:
            cursor.setPosition(posicao + 1, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(texto, _formato_suave(c))


def documento_mensagem(quem, texto, formatado, c):
    """Rótulo em texto puro e, abaixo, a fala: Markdown formatado ou texto puro."""
    doc = DocumentoSemRecursos()
    if formatado:
        doc.setMarkdown(filtrar(texto), MARKDOWN)
        _limpar_documento(doc)
        _formatar_markdown(doc, c)
    cursor = QTextCursor(doc)
    if formatado:
        # O primeiro bloco é dividido no início: o texto dele fica com o formato original.
        cursor.insertBlock(doc.begin().blockFormat(), QTextCharFormat())
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        cursor.setBlockFormat(QTextBlockFormat())
    else:
        cursor.insertBlock(QTextBlockFormat(), QTextCharFormat())
        cursor.insertText(texto, QTextCharFormat())
        cursor.movePosition(QTextCursor.MoveOperation.Start)
    rotulo = _formato_suave(c)
    rotulo.setFontWeight(QFont.Weight.DemiBold)
    cursor.insertText(f'{quem}:', rotulo)
    return doc


class Historico(QTextBrowser):
    """Histórico da conversa: seleciona e copia, sem carregar recurso nem seguir link."""

    def __init__(self):
        super().__init__()
        self.setDocument(DocumentoSemRecursos(self))
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setSearchPaths([])
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction
                                     | Qt.TextInteractionFlag.TextSelectableByKeyboard)

    def loadResource(self, tipo, url):
        return None


class Pendentes:
    """Chamadas em curso (retrato e agy), cada uma com seu processo e grupo.

    Cancelar não descarta nada: a chamada só sai depois que o processo foi
    colhido, e fechar a janela espera por todas.
    """

    def __init__(self):
        self._condicao = threading.Condition()
        self._sinais = {}

    def entrar(self, processo, sinal_cancelar):
        with self._condicao:
            self._sinais[processo] = sinal_cancelar

    def sair(self, processo):
        with self._condicao:
            self._sinais.pop(processo, None)
            self._condicao.notify_all()

    def lista(self):
        with self._condicao:
            return list(self._sinais)

    def cancelar(self):
        """Manda a cada grupo o sinal de cancelar; devolve os processos sinalizados."""
        with self._condicao:
            for processo, sinal in self._sinais.items():
                _sinalizar(processo, sinal)
            return list(self._sinais)

    def sinalizar(self, sinal, processos=None):
        """Sinaliza o grupo dos processos que seguem pendentes."""
        with self._condicao:
            for processo in self._sinais if processos is None else processos:
                if processo in self._sinais:
                    _sinalizar(processo, sinal)

    def esperar(self, prazo):
        with self._condicao:
            return self._condicao.wait_for(lambda: not self._sinais, prazo)


def _sinalizar(processo, sinal):
    # Vale com o pai já encerrado: um filho com a saída aberta segura a chamada.
    try:
        os.killpg(processo.pid, sinal)
    except OSError:
        pass


class Tentativa:
    """Retrato e conversa de uma abertura; cancelar pode vir de outra linha."""

    def __init__(self, vigia, argumentos, conversa, pendentes):
        self.vigia = vigia
        self.argumentos = list(argumentos)
        self.conversa = conversa
        self.pendentes = pendentes
        self._trava = threading.Lock()
        self.cancelada = False

    def abrir(self):
        return self.conversa.iniciar(self._retrato())

    def _retrato(self):
        with self._trava:
            if self.cancelada:
                raise ErroConversa('a conversa foi cancelada')
            try:
                processo = subprocess.Popen([self.vigia, 'retrato-conversa', *self.argumentos],
                                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE, start_new_session=True)
            except OSError as erro:
                raise ErroConversa(f'não foi possível gerar o retrato: {erro}') from None
            # TERM no cancelar deixa o jangada-vigia apagar os temporários do diagnóstico.
            self.pendentes.entrar(processo, signal.SIGTERM)
        try:
            saida, erros = processo.communicate(timeout=TEMPO_RETRATO)
        except subprocess.TimeoutExpired:
            _sinalizar(processo, signal.SIGKILL)
            processo.communicate()
            raise ErroConversa(f'o retrato não ficou pronto em {TEMPO_RETRATO} s') from None
        finally:
            if processo.returncode is not None:
                self.pendentes.sair(processo)
        if self.cancelada:
            raise ErroConversa('a conversa foi cancelada')
        if processo.returncode != 0:
            detalhe = filtrar(erros.decode('utf-8', errors='replace'))[-300:]
            raise ErroConversa('não foi possível gerar o retrato' + (f': {detalhe}' if detalhe else ''))
        try:
            retrato = json.loads(saida.decode('utf-8', errors='replace'))
        except ValueError:
            raise ErroConversa('o retrato gerado não é JSON') from None
        if not isinstance(retrato, dict):
            raise ErroConversa('o retrato não é um objeto JSON')
        return retrato

    def cancelar(self):
        """Impede chamadas novas e apaga a pasta; os processos ficam com a janela."""
        with self._trava:
            self.cancelada = True
        self.conversa.encerrar()


class Ponte(QObject):
    """Leva o resultado da linha de trabalho para a linha da interface."""
    terminou = pyqtSignal(int, str, str, str)
    link_resolvido = pyqtSignal(QUrl, bool)


class Janela(QWidget):

    def __init__(self, vigia, pasta, retrato=None, ambiente=None, agy='agy'):
        super().__init__()
        self.vigia = str(vigia)
        self.pasta = Path(pasta)
        self.argumentos_retrato = ['--retrato', retrato] if retrato else []
        self.ambiente = ambiente
        self.agy = agy
        self.tentativa = None
        self.pendentes = Pendentes()
        self.linha = None
        self.linhas = []
        self.mensagens = []
        self.abridor = QDesktopServices.openUrl
        self.resolver = socket.getaddrinfo
        self.geracao = 0
        self.segundos = 0
        self.espera = ''
        self.fichas, self.diagnostico_fichas = carregar_com_diagnostico()
        self.ponte = Ponte()
        self.ponte.terminou.connect(self.receber)
        self.ponte.link_resolvido.connect(self.abrir_resolvido)
        self.setWindowTitle('Jangada · Vigia')
        self.resize(1000, 720)
        self.setMinimumSize(700, 460)

        layout = self.layout_principal = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)
        self.cabecalho = Cabecalho('Vigia', LOGO)
        self.modo = QComboBox()
        self.modo.addItems(['Escuro', 'Claro'])
        self.modo.setAccessibleName('Modo de cor')
        self.modo.setCurrentIndex(1 if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Light else 0)
        self.modo.currentIndexChanged.connect(self.aplicar_tema)
        self.cabecalho.linha.addWidget(self.modo)
        layout.addWidget(self.cabecalho)
        self.aviso_reserva = AvisoReserva()
        layout.addWidget(self.aviso_reserva)

        # Único texto rico da janela, e é fixo: nada do agy nem do retrato passa por aqui.
        self.aviso = QLabel(f'{html.escape(AVISO_SAIDA)} <a href="riscos">Riscos e contenção</a>')
        self.aviso.setObjectName('aviso_saida')
        self.aviso.setTextFormat(Qt.TextFormat.RichText)
        self.aviso.setWordWrap(True)
        self.aviso.setAccessibleName(AVISO_SAIDA)
        self.aviso.linkActivated.connect(self.abrir_riscos)
        layout.addWidget(self.aviso)

        self.historico = Historico()
        self.historico.setObjectName('historico')
        self.historico.setAccessibleName('Conversa com o Vigia')
        self.historico.anchorClicked.connect(self.abrir_link)
        layout.addWidget(self.historico, 1)

        situacao = QHBoxLayout()
        situacao.setSpacing(8)
        self.situacao = QLabel()
        self.situacao.setObjectName('situacao')
        self.situacao.setTextFormat(Qt.TextFormat.PlainText)
        self.situacao.setWordWrap(True)
        situacao.addWidget(self.situacao, 1)
        self.cancelar_botao = botao('Cancelar', 'perigo')
        self.cancelar_botao.setToolTip('Interrompe a espera, encerra a conversa e apaga a pasta temporária.')
        self.cancelar_botao.clicked.connect(self.cancelar)
        situacao.addWidget(self.cancelar_botao)
        self.recomecar_botao = botao('Nova conversa')
        self.recomecar_botao.setToolTip('Gera um retrato novo e abre outra conversa com o agy.')
        self.recomecar_botao.clicked.connect(self.iniciar)
        situacao.addWidget(self.recomecar_botao)
        layout.addLayout(situacao)

        self.erro = QLabel()
        self.erro.setObjectName('erro')
        self.erro.setTextFormat(Qt.TextFormat.PlainText)
        self.erro.setWordWrap(True)
        self.erro.hide()
        layout.addWidget(self.erro)

        self.pergunta = QPlainTextEdit()
        self.pergunta.setObjectName('pergunta')
        self.pergunta.setPlaceholderText('Pergunte sobre o retrato do sistema. Ctrl+Enter envia.')
        self.pergunta.setAccessibleName('Pergunta ao Vigia')
        self.pergunta.setTabChangesFocus(True)
        self.pergunta.setFixedHeight(72)
        layout.addWidget(self.pergunta)

        acoes = QHBoxLayout()
        acoes.setSpacing(8)
        self.proposta_botao = botao('Pedir proposta')
        self.proposta_botao.setToolTip('Pede ao agy a proposta final: o que mudar, por quê, o que testar e como desfazer.')
        self.proposta_botao.clicked.connect(self.pedir_proposta)
        acoes.addWidget(self.proposta_botao)
        self.salvar_botao = botao('Salvar proposta')
        self.salvar_botao.clicked.connect(self.salvar_proposta)
        self.salvar_botao.setSizePolicy(QSizePolicy.Policy.Maximum, self.salvar_botao.sizePolicy().verticalPolicy())
        self.salvar_motivo = BotaoComMotivo(self.salvar_botao)
        self.salvar_motivo.layout().setAlignment(self.salvar_botao, Qt.AlignmentFlag.AlignLeft)
        acoes.addWidget(self.salvar_motivo, 1)
        self.fechar_botao = botao('Fechar')
        self.fechar_botao.setToolTip('Encerra a conversa e apaga a pasta temporária.')
        self.fechar_botao.clicked.connect(self.close)
        acoes.addWidget(self.fechar_botao)
        self.enviar_botao = botao('Enviar', 'principal')
        self.enviar_botao.setToolTip('Ctrl+Enter')
        self.enviar_botao.clicked.connect(self.enviar)
        acoes.addWidget(self.enviar_botao)
        layout.addLayout(acoes)
        for tecla in ('Ctrl+Return', 'Ctrl+Enter'):
            QShortcut(QKeySequence(tecla), self).activated.connect(self.enviar)

        self.relogio = QTimer(self)
        self.relogio.setInterval(1000)
        self.relogio.timeout.connect(self.contar)
        self.aplicar_tema()
        self.iniciar()

    def aplicar_tema(self):
        modo = 'light' if self.modo.currentIndex() == 1 else 'dark'
        c = self.fichas[modo]
        self.aviso_reserva.atualizar(self.diagnostico_fichas, modo)
        self.setStyleSheet(folha_de_estilo(c, modo) + f"""
            QTextBrowser#historico, QPlainTextEdit#pergunta {{ font-family: Inter; font-size: 14px; }}
            QTextBrowser#historico:focus {{ border: 2px solid {c['primaria']}; }}
            QLabel#aviso_saida {{ background: {c['superficie_elevada']}; padding: 8px 12px;
                border-radius: 8px; font-size: 13px; }}
            QLabel#situacao {{ color: {c['texto_suave']}; }}
            QLabel#erro {{ color: {c['atencao']}; font-weight: 600; }}
        """)
        # Cor do link no aviso: a folha não alcança o texto rico do rótulo.
        self.aviso.setText(f'{html.escape(AVISO_SAIDA)} <a href="riscos" style="color:{c["primaria"]}">'
                           'Riscos e contenção</a>')
        self.cabecalho.pintar(c)
        self.mostrar_historico()

    def cores(self):
        return self.fichas['light' if self.modo.currentIndex() == 1 else 'dark']

    def mostrar_historico(self):
        """Refaz o histórico com as cores do modo atual, na mesma rolagem."""
        barra = self.historico.verticalScrollBar()
        valor = barra.value()
        self.historico.document().clear()
        for mensagem in self.mensagens:
            self._acrescentar(*mensagem)
        barra.setValue(valor)

    def _acrescentar(self, quem, texto, formatado):
        cursor = QTextCursor(self.historico.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        bloco = QTextBlockFormat()
        if self.historico.document().isEmpty():
            cursor.setBlockFormat(bloco)
        else:
            bloco.setTopMargin(12)
            cursor.insertBlock(bloco, QTextCharFormat())
        cursor.insertFragment(QTextDocumentFragment(documento_mensagem(quem, texto, formatado, self.cores())))

    def abrir_link(self, url):
        """Abre no navegador só por clique do dono e só http e https públicos.

        O nome é resolvido aqui, no clique, fora da linha da interface; o
        navegador resolve de novo, então isso reduz sem eliminar a troca de endereço.
        """
        if not link_permitido(url):
            self.mostrar_erro(LINK_RECUSADO)
            return
        self.mostrar_erro('')
        host = nome_do_link(url)
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            self.abridor(url)
            return
        resolver = self.resolver

        def resolver_nome():
            publico = nome_publico(host, resolver)
            try:
                self.ponte.link_resolvido.emit(url, publico)
            except RuntimeError:
                pass

        threading.Thread(target=resolver_nome, name='vigia-link', daemon=True).start()

    def abrir_resolvido(self, url, publico):
        if publico:
            self.abridor(url)
        else:
            self.mostrar_erro(LINK_NAO_PUBLICO)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        larga = self.width() >= 1080
        self.layout_principal.setContentsMargins(*((24, 20, 24, 16) if larga else (16, 12, 16, 12)))
        self.cabecalho.compactar(not larga)

    def abrir_riscos(self, _):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(RISCOS)))

    # Estados: espera (retrato ou agy), pronta (conversa aberta) e encerrada.
    def mostrar_estado(self):
        esperando = self.linha is not None
        aberta = self.tentativa is not None and not self.tentativa.cancelada and bool(self.tentativa.conversa.id)
        self.cancelar_botao.setVisible(esperando)
        self.recomecar_botao.setVisible(not esperando and not aberta)
        for controle in (self.enviar_botao, self.proposta_botao, self.pergunta):
            controle.setEnabled(aberta and not esperando)
        if self.tentativa is not None and self.tentativa.conversa.ultima_proposta:
            self.salvar_motivo.disponivel()
        else:
            self.salvar_motivo.indisponivel(SEM_PROPOSTA)
        if esperando:
            self.situacao.setText(f'{self.espera} {self.segundos} s')
        elif aberta:
            self.situacao.setText('Pronto para a próxima pergunta.')
        else:
            self.situacao.setText('Conversa encerrada. A pasta temporária foi apagada.')

    def contar(self):
        self.segundos += 1
        self.mostrar_estado()

    def falar(self, quem, texto, formatado=False):
        self.mensagens.append((quem, texto, formatado))
        self._acrescentar(quem, texto, formatado)
        barra = self.historico.verticalScrollBar()
        barra.setValue(barra.maximum())

    def mostrar_erro(self, texto):
        self.erro.setText(f'Erro: {texto}' if texto else '')
        self.erro.setVisible(bool(texto))

    def trabalhar(self, tipo, funcao, espera):
        """Roda funcao fora da linha da interface; o resultado volta por receber."""
        self.geracao += 1
        geracao = self.geracao
        self.espera = espera
        self.segundos = 0
        self.mostrar_erro('')

        def rodar():
            try:
                resultado = ('ok', funcao())
            except ErroConversa as erro:
                resultado = ('erro', str(erro))
            except Exception as erro:  # a linha não pode morrer calada
                resultado = ('erro', f'falha inesperada: {filtrar(str(erro))[:300]}')
            try:
                self.ponte.terminou.emit(geracao, tipo, *resultado)
            except RuntimeError:
                pass

        self.linha = threading.Thread(target=rodar, name=f'vigia-{tipo}', daemon=True)
        self.linha.start()
        self.linhas = [linha for linha in self.linhas if linha.is_alive()] + [self.linha]
        self.relogio.start()
        self.mostrar_estado()

    def receber(self, geracao, tipo, resultado, texto):
        if geracao != self.geracao:
            return
        self.linha = None
        self.relogio.stop()
        if resultado == 'ok':
            self.falar('Vigia', texto, formatado=True)
        else:
            self.mostrar_erro(texto)
            if tipo == 'abertura' and self.tentativa is not None:
                self.tentativa.cancelar()
        self.mostrar_estado()
        if self.pergunta.isEnabled():
            self.pergunta.setFocus()

    def iniciar(self):
        if self.linha is not None:
            return
        conversa = Conversa(pasta_propostas=self.pasta / 'propostas',
                            pasta_conversas=self.pasta / 'conversas',
                            agy=self.agy, ambiente=self.ambiente, registro=self.pendentes)
        self.tentativa = Tentativa(self.vigia, self.argumentos_retrato, conversa, self.pendentes)
        if self.historico.toPlainText():
            self.falar('Jangada', 'Nova conversa.')
        self.trabalhar('abertura', self.tentativa.abrir,
                       'Gerando o retrato do sistema e abrindo a conversa com o agy (de 20 a 35 s por resposta)...')

    def enviar(self):
        if self.linha is not None or not self.pergunta.isEnabled():
            return
        texto = self.pergunta.toPlainText().strip()
        if not texto:
            self.mostrar_erro('escreva a pergunta antes de enviar')
            return
        self.pergunta.clear()
        self.falar('Você', filtrar(texto))
        conversa = self.tentativa.conversa
        self.trabalhar('pergunta', lambda: conversa.perguntar(texto), 'Aguardando o agy...')

    def pedir_proposta(self):
        if self.linha is not None or not self.proposta_botao.isEnabled():
            return
        self.falar('Você', '(pediu a proposta final)')
        self.trabalhar('proposta', self.tentativa.conversa.pedir_proposta, 'Aguardando a proposta do agy...')

    def salvar_proposta(self):
        if self.tentativa is None:
            return
        conversa = self.tentativa.conversa
        # Grava o Markdown original, nunca o texto formatado, e sem controle nem marca de direção.
        if conversa.ultima_proposta:
            conversa.ultima_proposta = filtrar(conversa.ultima_proposta)
        try:
            destino = conversa.salvar_proposta()
        except ErroConversa as erro:
            self.mostrar_erro(str(erro))
            return
        self.mostrar_erro('')
        self.falar('Jangada', f'Proposta salva em {destino}')

    def cancelar(self):
        if self.tentativa is not None:
            self.tentativa.cancelar()
        pendentes = self.pendentes
        sinalizados = pendentes.cancelar()
        if sinalizados:
            QTimer.singleShot(5000, lambda: pendentes.sinalizar(signal.SIGKILL, sinalizados))
        self.geracao += 1
        self.linha = None
        self.relogio.stop()
        self.falar('Jangada', 'Conversa cancelada.')
        self.mostrar_estado()

    def encerrar(self, espera=5):
        """Encerra o motor e apaga a pasta; só volta depois de colher os processos."""
        self.geracao += 1
        self.linha = None
        self.relogio.stop()
        if self.tentativa is not None:
            self.tentativa.cancelar()
        self.pendentes.sinalizar(signal.SIGTERM)
        if not self.pendentes.esperar(espera):
            self.pendentes.sinalizar(signal.SIGKILL)
            self.pendentes.esperar(1)
        prazo = time.monotonic() + 2
        for linha in self.linhas:
            linha.join(max(0, prazo - time.monotonic()))
        self.linhas = [linha for linha in self.linhas if linha.is_alive()]

    def closeEvent(self, evento):
        self.encerrar()
        super().closeEvent(evento)


def travar(pasta):
    """Trava da janela única; None quando outra janela do Vigia já está aberta."""
    fd = os.open(Path(pasta) / 'janela.trava', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    return fd


def trazer_existente():
    if not os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'):
        return
    try:
        subprocess.run(['hyprctl', 'dispatch', FOCO_LUA],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=2, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(prog='jangada-vigia janela')
    ap.add_argument('--vigia', required=True)
    ap.add_argument('--pasta', required=True)
    ap.add_argument('--retrato')
    args = ap.parse_args(argv)
    try:
        trava = travar(args.pasta)
    except OSError as erro:
        print(f'erro: não foi possível abrir a trava da janela: {erro}', file=sys.stderr)
        return 1
    if trava is None:
        print('O Vigia já está aberto.', file=sys.stderr)
        trazer_existente()
        return 0
    app = QApplication(sys.argv[:1])
    app.setApplicationName(CLASSE)
    app.setDesktopFileName(CLASSE)
    janela = Janela(args.vigia, args.pasta, args.retrato)
    for numero in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(numero, lambda *_: app.quit())
    # O Python só trata o sinal quando volta a rodar; o relógio o acorda.
    acordar = QTimer()
    acordar.timeout.connect(lambda: None)
    acordar.start(250)
    janela.show()
    try:
        return app.exec()
    finally:
        janela.encerrar()


if __name__ == '__main__':
    sys.exit(main())
