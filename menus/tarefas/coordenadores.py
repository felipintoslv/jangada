"""Coluna de coordenadores: lista de jangada-agentes --coordenadores-json, painel e caixa de texto.

A caixa não envia nada ao coordenador: copia o texto para a área de
transferência e foca a janela, e o dono cola no terminal. Um envio pelo tmux
podia responder uma permissão aberta no lugar dele.
"""
import html
import json
import math
import shlex
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QEvent, QProcess, QSize, QTimer, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QFontMetricsF, QGuiApplication, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QApplication, QBoxLayout, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                             QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
                             QStackedWidget, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolButton,
                             QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)
from aparencia import definir_tipo
from cotas import ATUALIZAR_COTA, COTA_MINIMA, cota_coordenador_agy, renova_mais_cedo, texto_percentual
from dados import LIMITE, NOME, ROTULOS, comando_disponivel, estado_exibido, idade
from indicadores import SEM_DADO
from rodadas import CONTROLE, Consulta, data
from visual.fichas import ESTADOS, ICONES

AGENTES = 'jangada-agentes'
COORDENADOR = 'jangada-coordenador'
SUFIXO = '--coordenador'
MENSAGEM_MAX = 8 * 1024
LINHA_MAX = 200
LISTA_MAX = 4096
PROVEDORES = ('claude', 'codex', 'agy')
# Texto de cada provedor no seletor; o agy abre com modelo fixo no Core.
ROTULOS_PROVEDOR = {'claude': 'claude', 'codex': 'codex', 'agy': 'agy (Hydrogen High)'}
SEM_COTA = 'Cota Gemini sem dado: o Core confere antes de abrir.'
SOLICITADA = 'Abertura ou retomada solicitada. Confira o resultado na janela.'
CAUSAS_SEM_ABERTURA = {
    'agy': 'Para agy, a causa provável é cota Gemini ou catálogo do Hydrogen; ',
    'claude': 'Para claude, confira se o cliente está instalado e com login; ',
    'codex': 'Para codex, confira se o cliente está instalado e com login; '}
SEM_PROVEDOR = ('Provedor não reconhecido por esta Central. Retomar e Finalizar atuação ficam '
                'desligados neste registro; as demais informações continuam visíveis.')
SEM_CORE = 'Coordenadores ainda não disponíveis no Core instalado.'
SEM_CICLO = ('Este registro não informa o ciclo da atuação. Retomar e Finalizar atuação '
             'não estão disponíveis neste registro; as ações anteriores continuam disponíveis.')
SEM_RETOMADA = 'O Core informa que a retomada está indisponível neste momento.'
# Estado mostrado: ficha de cor, glifo e texto. Cor sempre vem com texto e glifo.
ESTADOS_COORD = {'aguardando': ('Bloqueada', ICONES['Bloqueada'], 'esperando você'),
                 'trabalhando': ('Executando', ICONES['Executando'], 'trabalhando'),
                 'concluido': ('Concluída', ICONES['Concluída'], 'resposta pronta'),
                 'retomada': (None, ICONES['Planejada'], 'aguardando retomada'),
                 'encerrada': (None, ICONES['Cancelada'], 'atuação encerrada'),
                 'parado': (None, ICONES['Planejada'], 'parado'),
                 'sem': (None, '?', 'estado sem dado')}
AVISOS = {'aguardando': 'O coordenador espera resposta no terminal.',
          'trabalhando': 'O coordenador está trabalhando.',
          'concluido': 'O coordenador terminou a resposta.',
          'retomada': 'A atuação continua aberta. Retome para continuar o trabalho e as tarefas pendentes.',
          'encerrada': 'A atuação foi encerrada explicitamente. Novo coordenador inicia outra atuação.',
          'parado': 'O coordenador está parado. Ir para a janela fica desligado; '
                    'consulte Novo coordenador para abrir no projeto.',
          'sem': 'O Core não informou o estado do coordenador.'}
DESATUALIZADO = ('Não foi possível confirmar a situação agora. O que está na tela é a última '
                 'situação conhecida. Use Atualizar para consultar de novo.')
SEM_CONSULTA = 'Nenhuma consulta válida desde que a Central abriu.'
# Esc, erro do provedor e, no agy, /exit e pedido de permissão não chamam hook:
# o registro fica em trabalhando com a sessão viva. Passado este prazo sem
# sinal, a Central mostra a idade do último sinal em vez de afirmar atividade.
SEM_SINAL_MIN = 15
SEM_SINAL = ('O último sinal do coordenador foi {idade}. O cliente pode ter parado sem avisar '
             '(Esc ou erro do provedor); confira a janela.')
HORA = '%d/%m/%Y %H:%M'
ONDE_PAROU_MAX = 2000
# Linhas de "Onde parou" que ficam visíveis mesmo quando falta altura; com sobra, o bloco cresce.
ONDE_LINHAS_MIN = 4
ONDE_LINHAS_MIN_BAIXO = 3
SEM_ONDE = 'Onde parou: sem registro'
SEM_ONDE_AGY = 'Onde parou: sem registro (o agy não envia a resposta final)'
NOMES_PROVEDOR = {'claude': 'Claude', 'codex': 'Codex', 'agy': 'agy'}
# Ficha (cor e glifo) de cada estado de sessão; a janela usa a mesma tabela.
FICHA_SESSAO = {'aguardando': 'Bloqueada', 'trabalhando': 'Executando',
                'concluido': 'Em revisão', 'interrompido': 'Falhou'}
PARADO_DIAS = 7
GRUPOS = ('ativos', 'parados', 'encerrados')
ROTULOS_GRUPO = {'ativos': 'Ativos', 'parados': f'Parados há mais de {PARADO_DIAS} dias',
                 'encerrados': 'Encerrados'}
# Abaixo desta largura do próprio widget, a aba vira coluna única com seletor e menu Mais.
LARGURA_ESTREITA = 900
LISTA_LARGURA = 330
CAIXA_ALTURA = {False: 48, True: 48}
# Segunda linha de cada item da lista (estado com glifo) e título do grupo sem o glifo de recolher.
LINHA2 = Qt.ItemDataRole.UserRole + 1
TITULO = Qt.ItemDataRole.UserRole + 2


def linha_limpa(valor, maximo=LINHA_MAX):
    """Texto de uma linha, sem caracteres de controle nem troca de direção."""
    if not isinstance(valor, str):
        return ''
    return ' '.join(CONTROLE.sub('', valor.replace('\t', ' ').replace('\n', ' ')).split())[:maximo]


def texto_limpo(valor, maximo=ONDE_PAROU_MAX):
    """Texto de várias linhas, sem caracteres de controle nem troca de direção; mantém as quebras."""
    if not isinstance(valor, str):
        return ''
    valor = valor.replace('\r\n', '\n').replace('\r', '\n').replace('\u2028', '\n').replace('\u2029', '\n')
    return CONTROLE.sub('', valor.replace('\t', '    ')).strip()[:maximo]


def texto_curto(valor, maximo):
    return isinstance(valor, str) and len(valor) <= maximo


def ler_coordenadores(bruto):
    """Valida jangada-agentes --coordenadores-json versão 1; devolve a lista de coordenadores."""
    if len(bruto) > LIMITE:
        raise ValueError('A saída excedeu o limite de leitura.')
    try:
        dados = json.loads(bruto)
    except (ValueError, RecursionError) as erro:
        raise ValueError('A saída não é JSON válido.') from erro
    if not isinstance(dados, dict) or type(dados.get('versao')) is not int:
        raise ValueError('A saída não traz a versão do contrato.')
    if dados['versao'] != 1:
        raise ValueError(f'Versão {dados["versao"]} do contrato não é lida por esta Central.')
    lista = dados.get('coordenadores')
    if not isinstance(lista, list) or len(lista) > LISTA_MAX:
        raise ValueError('A saída não traz a lista de coordenadores.')
    vistos = set()
    for c in lista:
        if not isinstance(c, dict):
            raise ValueError('Coordenador em formato inesperado.')
        sessao = c.get('sessao')
        if (not isinstance(sessao, str) or not NOME.fullmatch(sessao) or len(sessao) > 255
                or not sessao.endswith(SUFIXO) or sessao in vistos):
            raise ValueError('A lista traz um nome de coordenador inválido ou repetido.')
        vistos.add(sessao)
        if c.get('projeto') is not None and not (texto_curto(c['projeto'], 4096)
                                                 and c['projeto'].startswith('/') and '\x00' not in c['projeto']):
            raise ValueError('Projeto do coordenador em formato inesperado.')
        if c.get('provedor') is not None and not texto_curto(c['provedor'], 64):
            raise ValueError('Provedor do coordenador em formato inesperado.')
        for campo, maximo in (('estado', 64), ('ultima_linha', 16000), ('atualizado', 64),
                              ('onde_parou', ONDE_PAROU_MAX), ('onde_parou_em', 64)):
            if c.get(campo) is not None and not texto_curto(c[campo], maximo):
                raise ValueError(f'Campo {campo} do coordenador em formato inesperado.')
        if type(c.get('viva')) is not bool:
            raise ValueError('Campo viva do coordenador em formato inesperado.')
        if 'ciclo' in c and (not isinstance(c['ciclo'], str) or c['ciclo'] not in ('aberta', 'encerrada')):
            raise ValueError('Campo ciclo do coordenador em formato inesperado.')
        if 'atuacao_id' in c and c['atuacao_id'] is not None and not (
                texto_curto(c['atuacao_id'], 4096) and c['atuacao_id']):
            raise ValueError('Campo atuacao_id do coordenador em formato inesperado.')
        if 'retomavel' in c and type(c['retomavel']) is not bool:
            raise ValueError('Campo retomavel do coordenador em formato inesperado.')
        tarefas = c.get('tarefas')
        if not isinstance(tarefas, list) or len(tarefas) > LISTA_MAX or any(
                not isinstance(t, dict) or not isinstance(t.get('sessao'), str)
                or not NOME.fullmatch(t['sessao']) or type(t.get('viva')) is not bool for t in tarefas):
            raise ValueError('Tarefas do coordenador em formato inesperado.')
    return lista


def tem_ciclo(c):
    return all(campo in c for campo in ('ciclo', 'atuacao_id', 'retomavel'))


def ciclo_aberto(c):
    return tem_ciclo(c) and c['ciclo'] == 'aberta'


def instante(c):
    """Segundos do `atualizado` com fuso; None quando ausente ou inválido."""
    valor = c.get('atualizado')
    if not isinstance(valor, str):
        return None
    try:
        quando = datetime.fromisoformat(valor)
        return quando.timestamp() if quando.tzinfo is not None else None
    except (ValueError, OverflowError, OSError):
        return None


def ordenar(lista):
    """Ciclo aberto primeiro, do mais recente ao mais antigo; sem horário e empates na ordem da consulta."""
    def chave(c):
        segundos = instante(c)
        return (not ciclo_aberto(c), segundos is None, -(segundos or 0))
    return sorted(lista, key=chave)


def ultimo_aberto(lista):
    ordenada = ordenar(lista)
    return ordenada[0] if ordenada and ciclo_aberto(ordenada[0]) else None


def estado_coordenador(c):
    """Chave de ESTADOS_COORD para um coordenador validado."""
    if tem_ciclo(c):
        if c['ciclo'] == 'encerrada':
            return 'encerrada'
        if not c['viva']:
            return 'retomada'
    if not c['viva'] or (not tem_ciclo(c) and c.get('estado') == 'encerrado'):
        return 'parado'
    estado = c.get('estado')
    if estado in ('trabalhando', 'iniciado'):
        return 'trabalhando'
    return estado if estado in ('aguardando', 'concluido') else 'sem'


def idade_sem_sinal(c, agora=None):
    """Idade do último sinal ("há N min") de um coordenador trabalhando, se passou do prazo."""
    if estado_coordenador(c) != 'trabalhando' or not isinstance(c.get('atualizado'), str):
        return None
    try:
        quando = datetime.fromisoformat(c['atualizado'])
        agora = agora or datetime.now().astimezone()
        if quando.tzinfo is None or (agora - quando).total_seconds() < SEM_SINAL_MIN * 60:
            return None
    except (ValueError, OverflowError):
        return None
    return idade(c['atualizado'], agora).lower()


def rotulo_coordenador(c):
    """Chave, glifo e rótulo da situação, com a idade do sinal quando ele está antigo."""
    chave = estado_coordenador(c)
    _, glifo, rotulo = ESTADOS_COORD[chave]
    sinal = idade_sem_sinal(c)
    return chave, glifo, (f'{rotulo} · sem sinal {sinal}' if sinal else rotulo), sinal


def nome_projeto(c):
    if c.get('projeto'):
        return linha_limpa(Path(c['projeto']).name, 255) or c['sessao']
    return c['sessao'][:-len(SUFIXO)]


def provedor_conhecido(c):
    return c.get('provedor') in PROVEDORES


def provedor_desconhecido(c):
    """Um Core mais novo pode trazer provedor que esta Central não conhece."""
    return bool(c.get('provedor')) and not provedor_conhecido(c)


def provedor(c):
    if provedor_desconhecido(c):
        return 'provedor não reconhecido por esta Central'
    if c.get('provedor') == 'agy':
        return ROTULOS_PROVEDOR['agy']
    return c['provedor'].capitalize() if c.get('provedor') else 'provedor sem dado'


def provedor_curto(c):
    """Nome do provedor sem o modelo, para a faixa da aba Sessões."""
    if provedor_desconhecido(c):
        return 'provedor não reconhecido'
    return NOMES_PROVEDOR.get(c.get('provedor'), 'provedor sem dado')


def parado_antigo(c, agora):
    """Sem `atualizado` válido conta como parado há muito tempo."""
    segundos = instante(c)
    return segundos is None or agora.timestamp() - segundos > PARADO_DIAS * 86400


def agrupar(lista, agora):
    """Ativos, parados há mais de 7 dias e encerrados, cada grupo na ordem de `ordenar`."""
    grupos = {nome: [] for nome in GRUPOS}
    for c in ordenar(lista):
        chave = estado_coordenador(c)
        if chave == 'encerrada':
            grupos['encerrados'].append(c)
        elif chave in ('retomada', 'parado') and parado_antigo(c, agora):
            grupos['parados'].append(c)
        else:
            grupos['ativos'].append(c)
    return grupos


def titulo_grupo(nome, grupos):
    return f'{ROTULOS_GRUPO[nome]} ({len(grupos[nome])})'


def faixa_voce(lista):
    """Texto da faixa "Só você faz"; vazio quando nenhum coordenador espera o dono.

    O contrato versão 1 não informa commits locais não enviados: o texto fala só da resposta.
    """
    esperando = [nome_projeto(c) for c in ordenar(lista) if estado_coordenador(c) == 'aguardando']
    if not esperando:
        return ''
    if len(esperando) == 1:
        return f'{ICONES["Bloqueada"]} Só você faz: responder ao coordenador de {esperando[0]}'
    return (f'{ICONES["Bloqueada"]} Só você faz: responder a {len(esperando)} coordenadores '
            f'({", ".join(esperando)})')


def quando_curto(c):
    """"há N" do `atualizado`; None quando a idade não diz nada útil."""
    if instante(c) is None:
        return None
    texto = idade(c['atualizado'])
    return texto.lower() if texto == 'Agora' or texto.startswith('Há ') else None


class TextoOndeParou(QPlainTextEdit):
    """Texto puro, só de leitura; ocupa a sobra do painel e rola sozinho quando o texto passa."""

    def __init__(self):
        super().__init__()
        self.setObjectName('coord_onde')
        self.setReadOnly(True)
        # Depois de setReadOnly, que deixa só a seleção por mouse.
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                     | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.setTabChangesFocus(True)
        self.setAccessibleName('Onde parou do coordenador')
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.linhas_min = ONDE_LINHAS_MIN
        self.document().documentLayout().documentSizeChanged.connect(lambda *_: self.updateGeometry())

    def altura(self, linhas):
        """Altura do quadro para `linhas` linhas de texto, com a moldura e as margens do documento."""
        moldura = self.height() - self.viewport().height() if self.viewport().height() > 0 else 0
        moldura = max(moldura, self.contentsMargins().top() + self.contentsMargins().bottom())
        return (math.ceil(linhas * QFontMetricsF(self.font()).lineSpacing() + 2 * self.document().documentMargin())
                + moldura + 2)

    def sizeHint(self):
        # Altura preferida pequena: quem dá a altura é o espaço que sobra no painel (fator de estica 1).
        return QSize(super().sizeHint().width(), self.altura(self.linhas_min))

    def minimumSizeHint(self):
        return QSize(super().minimumSizeHint().width(), self.altura(self.linhas_min))

    def linhas_visiveis(self):
        """Linhas inteiras que cabem na área visível agora."""
        return int((self.viewport().height() - 2 * self.document().documentMargin())
                   // QFontMetricsF(self.font()).lineSpacing())

    def changeEvent(self, evento):
        super().changeEvent(evento)
        if evento.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.updateGeometry()


class LinhaDupla(QStyledItemDelegate):
    """Coordenador e tarefa em duas linhas: nome e, embaixo, glifo e estado; corta com reticências.

    O texto do item continua no modelo (coluna 0, coluna 1 escondida e LINHA2) para leitores de tela.
    """
    MARGEM = 8

    def __init__(self, coluna):
        super().__init__(coluna.arvore)
        self.coluna = coluna

    @staticmethod
    def menor(fonte):
        fonte = QFont(fonte)
        fonte.setPixelSize(13)
        return fonte

    def item(self, indice):
        item = self.coluna.arvore.itemFromIndex(indice)
        chave = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        return item if chave and chave[0] != 'grupo' and indice.column() == 0 else None

    def sizeHint(self, opcao, indice):
        dica = super().sizeHint(opcao, indice)
        if self.item(indice) is None:
            return dica
        altura = (2 * self.MARGEM + QFontMetrics(opcao.font).lineSpacing()
                  + QFontMetrics(self.menor(opcao.font)).lineSpacing())
        return QSize(dica.width(), altura)

    def paint(self, pintor, opcao, indice):
        item = self.item(indice)
        if item is None:
            super().paint(pintor, opcao, indice)
            return
        opt = QStyleOptionViewItem(opcao)
        self.initStyleOption(opt, indice)
        opt.text = ''
        estilo = opt.widget.style() if opt.widget else QApplication.style()
        estilo.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, pintor, opt.widget)
        texto, primaria, suave = self.coluna.cores()
        selecionado = bool(opt.state & QStyle.StateFlag.State_Selected)
        tarefa = item.data(0, Qt.ItemDataRole.UserRole)[0] == 'tarefa'
        area = opt.rect.adjusted(6, self.MARGEM, -4, -self.MARGEM)
        pintor.save()
        if selecionado and not tarefa:
            pintor.fillRect(opt.rect.x(), opt.rect.y(), 3, opt.rect.height(), QColor(primaria))
        metrica = QFontMetrics(opt.font)
        pintor.setFont(opt.font)
        pintor.setPen(QColor(primaria if selecionado else texto))
        topo = area.adjusted(0, 0, 0, -(area.height() - metrica.lineSpacing()))
        pintor.drawText(topo, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                        metrica.elidedText(item.text(0), Qt.TextElideMode.ElideRight, area.width()))
        fonte = self.menor(opt.font)
        metrica2 = QFontMetrics(fonte)
        pintor.setFont(fonte)
        pintor.setPen(QColor(suave) if tarefa else item.foreground(1).color())
        baixo = area.adjusted(0, metrica.lineSpacing(), 0, 0)
        pintor.drawText(baixo, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop),
                        metrica2.elidedText(item.data(0, LINHA2) or '', Qt.TextElideMode.ElideRight, area.width()))
        pintor.restore()


class RotuloCompacto(QLabel):
    def __init__(self, nome):
        super().__init__()
        self.inteiro = ''
        self.setObjectName(nome)
        self.setTextFormat(Qt.TextFormat.PlainText)

    def definir(self, texto):
        self.inteiro = texto
        self.setToolTip('<qt>' + html.escape(texto).replace('\n', '<br>') + '</qt>' if texto else '')
        self.setAccessibleDescription(texto)
        self.updateGeometry()
        self.cortar()

    def cortar(self):
        metrica = self.fontMetrics()
        largura = max(0, self.contentsRect().width())
        texto = '\n'.join(metrica.elidedText(linha, Qt.TextElideMode.ElideRight, largura)
                          for linha in self.inteiro.split('\n'))
        if texto != self.text():
            self.setText(texto)

    def copiar_selecao(self):
        trecho = self.selectedText()
        if trecho:
            QGuiApplication.clipboard().setText(self.inteiro if trecho == self.text() else trecho)

    def keyPressEvent(self, evento):
        if evento.matches(QKeySequence.StandardKey.Copy) and self.hasSelectedText():
            self.copiar_selecao()
            evento.accept()
            return
        super().keyPressEvent(evento)

    def contextMenuEvent(self, evento):
        if not self.textInteractionFlags() & (Qt.TextInteractionFlag.TextSelectableByMouse
                                              | Qt.TextInteractionFlag.TextSelectableByKeyboard):
            super().contextMenuEvent(evento)
            return
        menu = QMenu(self)
        copiar = menu.addAction('Copiar')
        copiar.setShortcut(QKeySequence.StandardKey.Copy)
        copiar.setEnabled(self.hasSelectedText())
        copiar.triggered.connect(self.copiar_selecao)
        menu.addSeparator()
        selecionar = menu.addAction('Selecionar tudo')
        selecionar.setShortcut(QKeySequence.StandardKey.SelectAll)
        selecionar.setEnabled(bool(self.text()))
        selecionar.triggered.connect(
            lambda: self.setSelection(0, len(self.text().encode('utf-16-le')) // 2))
        menu.exec(evento.globalPos())
        menu.deleteLater()

    def sizeHint(self):
        metrica = QFontMetricsF(self.font())
        largura = math.ceil(max(map(metrica.horizontalAdvance, self.inteiro.split('\n'))))
        margens = self.contentsMargins()
        return QSize(largura + margens.left() + margens.right(), super().sizeHint().height())

    def minimumSizeHint(self):
        margens = self.contentsMargins()
        largura = math.ceil(QFontMetricsF(self.font()).horizontalAdvance('…'))
        largura += margens.left() + margens.right()
        return QSize(largura, super().sizeHint().height())

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self.cortar()

    def changeEvent(self, evento):
        super().changeEvent(evento)
        if evento.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.cortar()


class RotuloCortado(QLabel):
    """Uma linha; corta projeto e provedor com reticências quando não cabem."""

    def __init__(self):
        super().__init__()
        self.setObjectName('faixa_ultimo_texto')
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.partes = None

    @staticmethod
    def montar(projeto, provedor, quando):
        return f'Último coordenador: {projeto} ({provedor})' + (f', {quando}' if quando else '')

    def definir(self, projeto, provedor, quando):
        self.partes = (projeto, provedor, quando)
        inteiro = self.montar(projeto, provedor, quando)
        # A dica do Qt interpreta marcação; o nome vem do registro e vai como dado.
        self.setToolTip('<qt>' + html.escape(inteiro) + '</qt>')
        self.setAccessibleName(inteiro)
        self.cortar()

    def cortar(self):
        if self.partes is None:
            return
        projeto, provedor, quando = self.partes
        metrica = self.fontMetrics()
        sobra = self.contentsRect().width() - metrica.horizontalAdvance(self.montar('', '', quando))
        largura_projeto = metrica.horizontalAdvance(projeto)
        largura_provedor = metrica.horizontalAdvance(provedor)
        if largura_projeto + largura_provedor > sobra:
            parte_provedor = min(largura_provedor, max(0, sobra) // 2)
            projeto = metrica.elidedText(projeto, Qt.TextElideMode.ElideRight, max(0, sobra - parte_provedor))
            provedor = metrica.elidedText(provedor, Qt.TextElideMode.ElideRight,
                                          max(0, sobra - metrica.horizontalAdvance(projeto)))
        self.setText(self.montar(projeto, provedor, quando))

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self.cortar()


class FaixaUltimo(QFrame):
    """Faixa da aba Sessões com o coordenador de ciclo aberto mais recente. Só lê."""

    def __init__(self):
        super().__init__()
        self.setObjectName('faixa_ultimo')
        self.setAccessibleName('Último coordenador')
        self.sessao = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 4, 8, 4)
        layout.setSpacing(8)
        self.rotulo = RotuloCortado()
        layout.addWidget(self.rotulo, 1)
        self.botao = QPushButton('Ver onde parou')
        self.botao.setToolTip('Abre os coordenadores com este selecionado. Não abre nem retoma nada.')
        layout.addWidget(self.botao)

    def mostrar(self, c):
        self.sessao = c['sessao'] if c else None
        if c is None:
            self.rotulo.partes = None
            self.rotulo.clear()
            self.hide()
            return
        self.rotulo.definir(nome_projeto(c), provedor_curto(c), quando_curto(c))
        self.botao.setAccessibleName(f'Ver onde parou: {nome_projeto(c)}')
        self.show()


def aviso_sem_abertura(provedor, caminho, conferida=True):
    """Aviso do prazo vencido; sem uma lista válida ao fim, a Central não afirma que o Core não abriu."""
    comando = f'jangada-coordenador --projeto {shlex.quote(caminho)} --provedor {provedor}'
    if not conferida:
        return linha_limpa('Não foi possível conferir se o Core abriu o coordenador. '
                           f'Rode `{comando}` no terminal para ver o motivo.', 4400)
    return linha_limpa('O Core não abriu o coordenador. ' + CAUSAS_SEM_ABERTURA.get(provedor, '')
                       + f'rode `{comando}` no terminal para ver o motivo.', 4400)


class CotaCoordenadorAgy:
    """Cota Gemini do coordenador agy, da consulta única de cotas.py, para o diálogo Novo coordenador.

    O estado é 'consultando', 'ok' (alguma conta com 20% ou mais), 'baixa' (todas
    as contas com dado abaixo de 20%) ou 'sem_dado' (nenhuma conta com dado).
    Conta sem dado não desliga nada. Qualquer falha vira 'sem_dado': o Core
    confere de novo antes de abrir.
    """

    def __init__(self, janela, ao_mudar):
        self.consulta = janela.cotas
        self.consulta.ouvir(ao_mudar)

    @property
    def prazo_ms(self):
        return self.consulta.prazo_ms

    @prazo_ms.setter
    def prazo_ms(self, valor):
        self.consulta.prazo_ms = valor

    @property
    def contas(self):
        if self.consulta.estado != 'ok':
            return ()
        return cota_coordenador_agy(self.consulta.cotas)

    @property
    def estado(self):
        if self.consulta.estado == 'consultando':
            return 'consultando'
        medidas = [p for _, p, _ in self.contas if p is not None]
        if not medidas:
            return 'sem_dado'
        return 'ok' if max(medidas) >= COTA_MINIMA else 'baixa'

    def ocupada(self):
        return self.consulta.ocupada()

    def consultar(self):
        self.consulta.consultar()

    def texto(self):
        estado = self.estado
        if estado == 'consultando':
            return 'Conferindo a cota Gemini.'
        if estado == 'sem_dado':
            return SEM_COTA + ' ' + ATUALIZAR_COTA
        contas = self.contas
        if len(contas) == 1:
            valores = texto_percentual(contas[0][1]) + '%'
        else:
            valores = ', '.join(f'{conta or "agy"} ' + (f'{texto_percentual(p)}%' if p is not None else 'sem dado')
                                for conta, p, _ in contas)
        if estado == 'ok':
            return f'Cota Gemini: {valores}.'
        quando = renova_mais_cedo(contas)
        renova = f' Renova em {data(quando)}.' if quando and data(quando) != SEM_DADO else ''
        return f'Cota Gemini abaixo de {COTA_MINIMA}%: {valores}.' + renova

    def fechar(self):
        self.consulta.fechar()


class NovoCoordenador(QDialog):
    """Projeto e provedor; o Core decide entre criar e retomar a atuação."""

    def __init__(self, coluna):
        super().__init__(coluna)
        self.coluna = coluna
        self.setWindowTitle('Novo coordenador' + ('' if coluna.janela.real else ' · Simulação'))
        layout = QVBoxLayout(self)
        formulario = QFormLayout()
        self.projeto = QComboBox()
        self.projeto.setAccessibleName('Projeto do coordenador')
        formulario.addRow('Projeto', self.projeto)
        self.provedor = QComboBox()
        for escolha in PROVEDORES:
            self.provedor.addItem(ROTULOS_PROVEDOR[escolha], escolha)
        self.provedor.setAccessibleName('Provedor do coordenador')
        self.projeto_anterior = None
        formulario.addRow('Provedor', self.provedor)
        layout.addLayout(formulario)
        self.cota = QLabel()
        self.cota.setTextFormat(Qt.TextFormat.PlainText)
        self.cota.setWordWrap(True)
        self.cota.setAccessibleName('Cota Gemini')
        layout.addWidget(self.cota)
        self.aviso = QLabel()
        self.aviso.setTextFormat(Qt.TextFormat.PlainText)
        self.aviso.setWordWrap(True)
        layout.addWidget(self.aviso)
        botoes = QHBoxLayout()
        fechar = QPushButton('Fechar')
        fechar.clicked.connect(self.hide)
        self.abrir = definir_tipo(QPushButton('Abrir coordenador'), 'principal')
        self.abrir.clicked.connect(self.confirmar)
        botoes.addWidget(fechar)
        botoes.addStretch()
        botoes.addWidget(self.abrir)
        layout.addLayout(botoes)
        self.projeto.currentIndexChanged.connect(self.conferir)
        self.provedor.currentIndexChanged.connect(self.conferir)
        self.carregar()

    def carregar(self):
        self.projeto.clear()
        for nome, caminho in self.coluna.projetos():
            self.projeto.addItem(f'{nome} · {caminho}', caminho)
        self.conferir()

    def conferir(self, *_):
        cota = self.coluna.cota
        indice = self.provedor.findData('agy')
        self.cota.setText(cota.texto())
        self.provedor.model().item(indice).setEnabled(cota.estado != 'baixa')
        self.provedor.setItemData(indice, cota.texto(), Qt.ItemDataRole.ToolTipRole)
        caminho = self.projeto.currentData()
        if caminho is None:
            self.aviso.setText('Nenhum projeto cadastrado. Crie um com Novo projeto.')
            self.abrir.setEnabled(False)
            return
        self.abrir.setEnabled(not self.coluna.ocupada())
        existente = self.coluna.coordenador_do_projeto(caminho)
        if caminho != self.projeto_anterior:
            self.projeto_anterior = caminho
            if existente and provedor_conhecido(existente):
                self.provedor.setCurrentIndex(self.provedor.findData(existente['provedor']))
        self.provedor.setEnabled(not (existente and existente['viva']))
        self.abrir.setText('Abrir coordenador')
        viva = bool(existente and existente['viva'])
        if viva:
            self.aviso.setText(f'Este projeto já tem coordenador: {existente["sessao"]}. '
                               'Abrir coordenador leva a ele.')
        elif existente and provedor_desconhecido(existente) and (
                not tem_ciclo(existente) or existente['ciclo'] == 'aberta'):
            self.abrir.setEnabled(False)
            self.aviso.setText('O coordenador deste projeto tem ' + provedor(existente) + '. '
                               'Abrir e retomar ficam desligados aqui; consulte o registro na coluna.')
        elif existente and tem_ciclo(existente) and existente['ciclo'] == 'aberta':
            self.abrir.setText('Retomar atuação')
            self.aviso.setText('Este projeto tem atuação aberta, aguardando retomada. '
                               'Retoma a mesma atuação e preserva suas tarefas. Você pode escolher '
                               'outro provedor após ter saído voluntariamente do anterior.')
            if not existente['retomavel']:
                self.abrir.setEnabled(False)
                self.aviso.setText(SEM_RETOMADA)
        elif existente and not tem_ciclo(existente):
            self.aviso.setText(SEM_CICLO + ' Abrir coordenador usa a ação anterior do Core.')
        else:
            self.aviso.setText('Abre o coordenador numa janela de terminal, na pasta do projeto, '
                               'sem isolamento.')
        if not viva and self.provedor.currentData() == 'agy' and cota.estado == 'baixa':
            self.abrir.setEnabled(False)
            self.aviso.setText('Abrir fica desligado com agy. ' + cota.texto())

    def confirmar(self):
        caminho = self.projeto.currentData()
        if caminho is None:
            return
        if self.coluna.abrir_coordenador(caminho, self.provedor.currentData()):
            self.hide()


class Coordenadores(QWidget):

    def __init__(self, janela):
        super().__init__(janela)
        self.janela = janela
        self.lista = []
        self.itens = {}
        self.rascunhos = {}
        self.atual = None
        # Depois da primeira escolha, a lista nunca seleciona sozinha: uma escolha perdida fica vazia.
        self.ja_escolheu = False
        # Horário de referência dos grupos; None usa o relógio.
        self.agora = None
        self.abertos = {'ativos': True, 'parados': False, 'encerrados': False}
        self.estreito = None
        # Janela baixa (a janela avisa) e, com a coluna única, o painel compacto com Detalhes recolhível.
        self.baixo = False
        self.compacto = False
        self.detalhes_abertos = False
        self.disponivel = False
        self.pendente = False
        self.fechando = False
        # Horário da última consulta válida e se a última consulta falhou depois dela.
        self.ultima_valida = None
        self.desatualizado = False
        self.dialogo = None
        self.pedido = None
        self.prazo_acao_ms = 30000
        self.expirou_acao = False
        self.aviso_saida = None
        self.abertura = None
        self.prazo_abertura_ms = 20000
        self.cota = CotaCoordenadorAgy(janela, self.cota_mudou)
        # A janela põe a faixa no alto da aba Sessões.
        self.faixa_ultimo = FaixaUltimo()
        self.faixa_ultimo.hide()
        self.faixa_ultimo.botao.clicked.connect(self.ver_ultimo)
        externo = QVBoxLayout(self)
        externo.setContentsMargins(0, 0, 0, 0)
        self.conteudo = QWidget()
        layout = QVBoxLayout(self.conteudo)
        layout.setContentsMargins(0, 0, 12, 0)
        layout.setSpacing(6)
        self.layout_conteudo = layout
        topo = QHBoxLayout()
        # Na aba, o nome já está na barra de abas; o título só aparece na coluna lateral.
        self.titulo = self.rotulo('coord_titulo')
        self.titulo.setText('Coordenadores')
        self.titulo.setWordWrap(False)
        topo.addWidget(self.titulo)
        self.status = self.rotulo('coord_status')
        topo.addWidget(self.status, 1)
        self.topo = topo
        # A janela põe o botão na barra de comandos do topo.
        self.novo = QPushButton('Novo coordenador')
        self.novo.setToolTip('Escolhe projeto e provedor e abre o coordenador. Atalho: Ctrl+N.')
        self.novo.clicked.connect(self.novo_coordenador)
        layout.addLayout(topo)
        self.faixa_voce = self.rotulo('faixa')
        self.faixa_voce.setAccessibleName('Só você faz')
        self.faixa_voce.hide()
        layout.addWidget(self.faixa_voce)
        self.resultado = self.rotulo('coord_aviso')
        self.resultado.hide()
        layout.addWidget(self.resultado)
        self.seletor = QComboBox()
        self.seletor.setAccessibleName('Coordenador')
        self.seletor.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.seletor.setMinimumContentsLength(12)
        self.seletor.currentIndexChanged.connect(self.escolher_seletor)
        layout.addWidget(self.seletor)
        corpo = QHBoxLayout()
        corpo.setSpacing(12)
        layout.addLayout(corpo, 1)
        self.arvore = QTreeWidget()
        self.arvore.setColumnCount(2)
        self.arvore.setHeaderHidden(True)
        self.arvore.setColumnHidden(1, True)
        self.arvore.setIndentation(14)
        self.arvore.setRootIsDecorated(False)
        self.arvore.setExpandsOnDoubleClick(False)
        self.arvore.setFixedWidth(LISTA_LARGURA)
        self.arvore.setMinimumHeight(190)
        self.arvore.setAccessibleName('Coordenadores e as tarefas de cada um')
        self.arvore.setItemDelegate(LinhaDupla(self))
        self.arvore.currentItemChanged.connect(self.escolha_explicita)
        self.arvore.itemActivated.connect(self.ativar)
        self.arvore.itemClicked.connect(self.clicar)
        self.arvore.itemExpanded.connect(self.grupo_mudou)
        self.arvore.itemCollapsed.connect(self.grupo_mudou)
        for tecla in ('Return', 'Enter', 'Space'):
            atalho = QShortcut(QKeySequence(tecla), self.arvore)
            atalho.setContext(Qt.ShortcutContext.WidgetShortcut)
            atalho.activated.connect(self.tecla_lista)
        # Na aba larga, a linha de estado da consulta fica abaixo da lista, para o painel ganhar altura.
        self.esquerda = QVBoxLayout()
        self.esquerda.setSpacing(6)
        self.esquerda.addWidget(self.arvore, 1)
        corpo.addLayout(self.esquerda)
        direita = QVBoxLayout()
        direita.setContentsMargins(0, 0, 0, 0)
        self.escolha = self.rotulo()
        self.escolha.setText('Escolha um coordenador na lista.')
        direita.addWidget(self.escolha)
        self.painel = QWidget()
        painel = QVBoxLayout(self.painel)
        painel.setContentsMargins(0, 0, 0, 0)
        painel.setSpacing(4)
        # Nome e ações fixas na mesma linha, no topo do painel.
        cabeca = QHBoxLayout()
        cabeca.setSpacing(8)
        self.nome = self.rotulo('coord_nome')
        cabeca.addWidget(self.nome, 1)
        self.retomar = definir_tipo(QPushButton('Retomar'), 'principal')
        self.retomar.setAccessibleName('Retomar atuação do coordenador')
        self.retomar.clicked.connect(self.retomar_atuacao)
        self.ir = QPushButton('Ir para a janela')
        self.ir.setToolTip('Foca a janela do coordenador. Atalho: Alt+J.')
        self.ir.clicked.connect(self.ir_para_janela)
        self.finalizar = QPushButton('Finalizar atuação')
        self.finalizar.clicked.connect(self.finalizar_atuacao)
        self.atualizar_dados = QPushButton('Atualizar')
        self.atualizar_dados.setAccessibleName('Atualizar a lista de coordenadores')
        self.atualizar_dados.setToolTip('Consulta o Core de novo, sem perder a seleção.')
        self.atualizar_dados.clicked.connect(self.atualizar_agora)
        self.mais = QToolButton()
        self.mais.setObjectName('coord_mais')
        self.mais.setText('Mais ▾')
        self.mais.setAccessibleName('Mais ações do coordenador')
        self.mais.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu = QMenu(self.mais)
        self.mais.setMenu(self.menu)
        # Coluna única em janela baixa: nome, situação, tarefas e a área compacta ficam atrás deste botão.
        self.detalhes = QToolButton()
        self.detalhes.setObjectName('coord_detalhes')
        self.detalhes.setCheckable(True)
        self.detalhes.setText('Detalhes ▸')
        self.detalhes.setAccessibleName('Mostrar detalhes do coordenador')
        self.detalhes.setToolTip('Nome e provedor, situação, tarefas, última linha, horários e contagens.')
        self.detalhes.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.detalhes.hide()
        self.detalhes.toggled.connect(self.abrir_detalhes)
        for b in (self.retomar, self.ir, self.finalizar, self.atualizar_dados, self.mais, self.detalhes):
            b.setProperty('acao_coordenador', True)
            cabeca.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        self.cabeca = cabeca
        painel.addLayout(cabeca)
        self.bloco_estado = QWidget()
        bloco = QVBoxLayout(self.bloco_estado)
        bloco.setContentsMargins(0, 0, 0, 0)
        bloco.setSpacing(4)
        self.bloco_estado_layout = bloco
        # Situação e aviso lado a lado: a altura economizada vai para o "Onde parou".
        estado = QHBoxLayout()
        estado.setSpacing(16)
        self.situacao = self.rotulo('coord_situacao')
        estado.addWidget(self.situacao, 1, Qt.AlignmentFlag.AlignTop)
        self.aviso = self.rotulo('coord_aviso')
        estado.addWidget(self.aviso, 1, Qt.AlignmentFlag.AlignTop)
        bloco.addLayout(estado)
        # Na coluna única a lista some; as tarefas do coordenador aparecem aqui.
        self.tarefas = self.rotulo('coord_hora')
        bloco.addWidget(self.tarefas)
        painel.addWidget(self.bloco_estado)
        onde = QHBoxLayout()
        onde.setSpacing(8)
        self.onde_titulo = self.rotulo('coord_secao')
        self.onde_titulo.setWordWrap(False)
        onde.addWidget(self.onde_titulo)
        self.onde_em = self.rotulo('coord_hora')
        onde.addWidget(self.onde_em, 1)
        painel.addLayout(onde)
        # O "Onde parou" fica com a sobra do painel e rola sozinho quando o texto passa.
        self.onde_texto = TextoOndeParou()
        painel.addWidget(self.onde_texto, 1)
        self.vao = QWidget()
        self.vao.hide()
        painel.addWidget(self.vao, 1)
        # Área compacta, em letra menor, em duas linhas: à esquerda a última linha e os horários,
        # à direita as contagens do projeto.
        dados = QHBoxLayout()
        dados.setSpacing(16)
        esquerda = QVBoxLayout()
        esquerda.setSpacing(2)
        self.ultima = RotuloCompacto('coord_linha')
        self.ultima.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.ultima.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                            | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        # Depois das flags, que deixam o rótulo só com foco por clique e o tiram do Tab.
        self.ultima.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.ultima.setAccessibleName('Última linha do coordenador')
        esquerda.addWidget(self.ultima)
        # Lado a lado na aba larga; empilhados na coluna única, onde também se cortam na largura.
        self.horas = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.horas.setSpacing(16)
        self.atualizado = RotuloCompacto('coord_meta')
        # A data de atualização pede a largura inteira e a consulta recebe a sobra.
        self.horas.addWidget(self.atualizado)
        self.consultada = RotuloCompacto('coord_meta')
        self.horas.addWidget(self.consultada, 1)
        esquerda.addLayout(self.horas)
        dados.addLayout(esquerda, 3)
        # Uma linha por contagem, cortada na largura; o texto inteiro fica na dica.
        self.contagem = RotuloCompacto('coord_meta')
        self.contagem.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        dados.addWidget(self.contagem, 2, Qt.AlignmentFlag.AlignTop)
        self.bloco_dados = QWidget()
        self.bloco_dados.setLayout(dados)
        dados.setContentsMargins(0, 0, 0, 0)
        painel.addWidget(self.bloco_dados)
        base = QHBoxLayout()
        base.setSpacing(8)
        self.caixa = QPlainTextEdit()
        self.caixa.setTabChangesFocus(True)
        self.caixa.setAccessibleName('Mensagem para o coordenador')
        self.caixa.setPlaceholderText('Mensagem para o coordenador. Ctrl+Enter copia e leva à janela.')
        self.caixa.setToolTip('Ctrl+Enter copia o texto e leva à janela do coordenador; lá você cola e aperta Enter. '
                              'Nada é enviado pela Central.')
        self.caixa.setFixedHeight(CAIXA_ALTURA[False])
        self.caixa.textChanged.connect(self.editar)
        base.addWidget(self.caixa, 1)
        self.copiar = definir_tipo(QPushButton('Copiar e ir para a janela'), 'principal')
        self.copiar.setToolTip('Põe o texto na área de transferência e foca a janela. Nada é enviado. '
                               'Atalho: Ctrl+Enter na caixa.')
        self.copiar.clicked.connect(self.copiar_e_ir)
        base.addWidget(self.copiar, 0, Qt.AlignmentFlag.AlignBottom)
        painel.addLayout(base)
        self.copia = self.rotulo('coord_copia')
        self.copia.hide()
        painel.addWidget(self.copia)
        direita.addWidget(self.painel, 1)
        corpo.addLayout(direita, 1)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QScrollArea.Shape.NoFrame)
        rolagem.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        rolagem.setWidget(self.conteudo)
        self.rolagem_painel = rolagem
        externo.addWidget(rolagem)
        for antes, depois in ((self.novo, self.seletor), (self.seletor, self.arvore), (self.arvore, self.retomar),
                              (self.retomar, self.ir), (self.ir, self.finalizar),
                              (self.finalizar, self.atualizar_dados), (self.atualizar_dados, self.mais),
                              (self.mais, self.detalhes), (self.detalhes, self.onde_texto),
                              (self.onde_texto, self.ultima),
                              (self.ultima, self.caixa), (self.caixa, self.copiar)):
            QWidget.setTabOrder(antes, depois)
        for tecla in ('Ctrl+Return', 'Ctrl+Enter'):
            atalho = QShortcut(QKeySequence(tecla), self.caixa)
            atalho.setContext(Qt.ShortcutContext.WidgetShortcut)
            atalho.activated.connect(self.copiar_e_ir)
        for tecla, acao in (('Alt+1', self.focar_lista), ('Alt+M', self.focar_caixa),
                            ('Alt+J', self.ir_para_janela), ('Ctrl+N', self.novo_coordenador)):
            QShortcut(QKeySequence(tecla), janela).activated.connect(acao)
        self.consulta = Consulta(janela, AGENTES, self.consulta_fim, prazo_ms=10000)
        self.reconferencia = Consulta(janela, AGENTES, self.reconferencia_fim, prazo_ms=10000)
        self.acao = QProcess(self)
        self.acao.finished.connect(self.acao_fim)
        self.acao.errorOccurred.connect(self.acao_erro)
        self.acao.readyReadStandardOutput.connect(self.ler_saida_acao)
        self.acao.readyReadStandardError.connect(self.ler_saida_acao)
        self.saida_acao = b''
        self.prazo_acao = QTimer(self)
        self.prazo_acao.setSingleShot(True)
        self.prazo_acao.timeout.connect(self.expirar_acao)
        self.relogio_abertura = QTimer(self)
        self.relogio_abertura.timeout.connect(self.tique_abertura)
        self.vencimento_abertura = QTimer(self)
        self.vencimento_abertura.setSingleShot(True)
        self.vencimento_abertura.timeout.connect(self.vencer_abertura)
        self.intervalo_abertura_ms = 1000
        self.foco = QProcess(self)
        self.foco.finished.connect(self.foco_fim)
        self.foco.errorOccurred.connect(self.foco_erro)
        self.prazo_foco = QTimer(self)
        self.prazo_foco.setSingleShot(True)
        self.prazo_foco.timeout.connect(self.foco.kill)
        self.avisar(self.status, 'Simulação: coordenadores não são consultados.' if not janela.real
                    else 'Consultando os coordenadores.')
        self.ajustar()

    def rotulo(self, nome=''):
        rotulo = QLabel()
        if nome:
            rotulo.setObjectName(nome)
        rotulo.setTextFormat(Qt.TextFormat.PlainText)
        rotulo.setWordWrap(True)
        return rotulo

    def avisar(self, rotulo, mensagem, falha=False):
        if rotulo is self.resultado:
            self.aviso_saida = None
        rotulo.setText(mensagem)
        if rotulo in (self.resultado, self.copia):
            rotulo.setVisible(bool(mensagem))
        if rotulo.property('falha') != falha:
            rotulo.setProperty('falha', falha)
            rotulo.style().unpolish(rotulo)
            rotulo.style().polish(rotulo)

    # Consulta ---------------------------------------------------------------

    def atualizar(self):
        if self.fechando or not self.janela.real:
            self.novo.setEnabled(False)
            return
        self.disponivel = comando_disponivel(COORDENADOR, self.janela.jangada)
        self.novo.setEnabled(self.disponivel and not self.ocupada())
        if not self.disponivel:
            self.sem_core()
            return
        if self.consulta.ocupada():
            self.pendente = True
            return
        self.pendente = False
        falha = self.consulta.iniciar(['--coordenadores-json'], None)
        if falha:
            self.consulta_sem_dado(falha)
        self.botao_atualizar()

    def atualizar_agora(self):
        if not self.consulta.ocupada():
            self.atualizar()

    def botao_atualizar(self):
        self.atualizar_dados.setEnabled(self.janela.real and self.disponivel and not self.consulta.ocupada())
        self.aplicar_acoes()

    def aplicar_acoes(self):
        """Retomar só em parado. Na coluna única, Ir, Finalizar e Atualizar vão para o menu Mais."""
        c = self.coordenador(self.atual) if self.atual else None
        parado = c is not None and estado_coordenador(c) == 'retomada'
        self.retomar.setVisible(parado)
        definir_tipo(self.copiar, 'secundario' if parado else 'principal')
        self.menu.clear()
        for botao, existe in ((self.ir, True), (self.finalizar, True),
                              (self.atualizar_dados, self.desatualizado and c is not None)):
            botao.setVisible(existe and not self.estreito)
            if existe and self.estreito:
                acao = self.menu.addAction(botao.text())
                acao.setEnabled(botao.isEnabled())
                acao.triggered.connect(lambda _=False, b=botao: b.click())
        self.mais.setVisible(bool(self.estreito) and c is not None and not self.menu.isEmpty())

    def registrar_consulta_valida(self):
        self.ultima_valida = datetime.now().astimezone()
        self.desatualizado = False

    def sem_core(self):
        self.disponivel = False
        self.ultima_valida = None
        self.desatualizado = False
        self.novo.setEnabled(False)
        self.mostrar_lista([])
        self.avisar(self.status, SEM_CORE)

    def consulta_fim(self, _alvo, falha, bruto):
        if self.fechando:
            return
        valida = False
        if self.consulta.desconhecida:
            self.sem_core()
        elif falha:
            self.consulta_sem_dado(falha)
        else:
            try:
                lista = ler_coordenadores(bruto)
            except ValueError as erro:
                self.consulta_sem_dado(f'Saída inválida. {erro}')
            else:
                self.registrar_consulta_valida()
                self.mostrar_lista(lista)
                self.avisar(self.status, f'{len(lista)} ' + ('coordenador' if len(lista) == 1
                            else 'coordenadores') + '. Linhas lidas do registro, mostradas como dado.'
                            if lista else 'Nenhum coordenador aberto. Use Novo coordenador.')
                valida = True
        self.conferir_abertura(valida)
        if self.pendente:
            self.atualizar()

    def consulta_sem_dado(self, motivo):
        """Falha ou saída inválida: a lista fica, marcada como última situação conhecida."""
        fim = ' Últimos dados preservados.' if self.ultima_valida else ' Ainda não houve consulta válida.'
        self.avisar(self.status, motivo + fim, True)
        self.marcar_desatualizado()

    def marcar_desatualizado(self):
        self.desatualizado = True
        self.mostrar_painel()

    # Lista ------------------------------------------------------------------

    def instante_atual(self):
        return self.agora or datetime.now().astimezone()

    def mostrar_lista(self, lista):
        anterior = self.chave()
        if anterior is not None and anterior[0] == 'grupo':
            anterior = ('coord', self.atual) if self.atual else None
        self.lista = ordenar(lista)
        grupos = agrupar(self.lista, self.instante_atual())
        self.arvore.blockSignals(True)
        self.arvore.clear()
        self.itens = {}
        negrito = QFont(self.arvore.font())
        negrito.setBold(True)
        for nome in self.grupos_mostrados(grupos):
            grupo = QTreeWidgetItem(self.arvore)
            grupo.setData(0, Qt.ItemDataRole.UserRole, ('grupo', nome))
            grupo.setData(0, TITULO, titulo_grupo(nome, grupos))
            grupo.setFont(0, negrito)
            grupo.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.itens[('grupo', nome)] = grupo
            for c in grupos[nome]:
                chave, glifo, rotulo, _ = rotulo_coordenador(c)
                nome_c = f'{nome_projeto(c)} · {provedor(c)}'
                quando = idade(c['atualizado']).lower() if instante(c) is not None else 'sem horário'
                item = QTreeWidgetItem(grupo, [nome_c, f'{glifo} {rotulo}'])
                item.setData(0, Qt.ItemDataRole.UserRole, ('coord', c['sessao']))
                item.setData(1, Qt.ItemDataRole.UserRole, chave)
                self.linha2(item, f'{glifo} {rotulo} · {quando}')
                self.itens[('coord', c['sessao'])] = item
                for t in c['tarefas']:
                    filho = QTreeWidgetItem(item, [t['sessao'], ''])
                    filho.setData(0, Qt.ItemDataRole.UserRole, ('tarefa', t['sessao'], c['sessao']))
                    self.estado_no_item(filho, t)
                    self.itens[('tarefa', t['sessao'], c['sessao'])] = filho
                item.setExpanded(True)
            grupo.setExpanded(self.abertos[nome])
            self.glifo_grupo(grupo)
        self.pintar()
        # A escolha anterior volta sem mexer nos grupos: um grupo que o dono recolheu continua recolhido.
        alvo = self.itens.get(anterior)
        if alvo is None and not self.ja_escolheu and grupos['ativos']:
            # Escolha que sumiu não pula para outro coordenador: a caixa e o envio iriam junto.
            alvo = self.itens[('coord', grupos['ativos'][0]['sessao'])]
            self.abrir_grupo_de(alvo)
        if alvo is not None:
            # Sem rolagem automática: o QTreeView abriria os grupos acima do item para mostrá-lo.
            self.arvore.setAutoScroll(False)
            self.arvore.setCurrentItem(alvo)
            self.arvore.setAutoScroll(True)
        self.arvore.blockSignals(False)
        self.montar_seletor(grupos)
        self.escolher()

    @staticmethod
    def grupos_mostrados(grupos):
        """Ativos sempre que há coordenador; parados e encerrados só quando têm algum."""
        if not any(grupos.values()):
            return ()
        return tuple(nome for nome in GRUPOS if nome == 'ativos' or grupos[nome])

    @staticmethod
    def linha2(item, texto):
        item.setData(0, LINHA2, texto)
        inteiro = f'{item.text(0)}, {texto}'
        item.setData(0, Qt.ItemDataRole.AccessibleTextRole, inteiro)
        # A dica do Qt interpreta marcação; o texto vem do registro e vai como dado.
        item.setToolTip(0, '<qt>' + html.escape(inteiro) + '</qt>')

    @staticmethod
    def glifo_grupo(grupo):
        grupo.setText(0, ('▾ ' if grupo.isExpanded() else '▸ ') + grupo.data(0, TITULO))

    def grupo_mudou(self, item):
        chave = item.data(0, Qt.ItemDataRole.UserRole)
        if chave and chave[0] == 'grupo':
            self.abertos[chave[1]] = item.isExpanded()
            self.glifo_grupo(item)

    def abrir_grupo_de(self, item):
        grupo = item
        while grupo.parent() is not None:
            grupo = grupo.parent()
        chave = grupo.data(0, Qt.ItemDataRole.UserRole)
        if grupo is not item and chave and chave[0] == 'grupo' and not grupo.isExpanded():
            grupo.setExpanded(True)
            self.abertos[chave[1]] = True
            self.glifo_grupo(grupo)

    def alternar_grupo(self, item):
        item.setExpanded(not item.isExpanded())
        self.grupo_mudou(item)

    def clicar(self, item, *_):
        chave = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if chave and chave[0] == 'grupo':
            self.alternar_grupo(item)
        else:
            self.ativar(item)

    def tecla_lista(self):
        self.clicar(self.arvore.currentItem())

    def montar_seletor(self, grupos):
        self.seletor.blockSignals(True)
        self.seletor.clear()
        for nome in self.grupos_mostrados(grupos):
            self.seletor.addItem(titulo_grupo(nome, grupos))
            self.seletor.model().item(self.seletor.count() - 1).setEnabled(False)
            for c in grupos[nome]:
                _, glifo, rotulo, _ = rotulo_coordenador(c)
                self.seletor.addItem(f'{glifo} {nome_projeto(c)} · {rotulo}', c['sessao'])
        self.seletor.setCurrentIndex(self.seletor.findData(self.atual) if self.atual else -1)
        self.seletor.blockSignals(False)

    def escolher_seletor(self, indice):
        sessao = self.seletor.itemData(indice)
        if sessao and sessao != self.atual:
            self.selecionar(sessao)

    def primeiro_coordenador(self):
        grupos = agrupar(self.lista, self.instante_atual())
        primeiro = next((c for nome in GRUPOS for c in grupos[nome]), None)
        return self.itens.get(('coord', primeiro['sessao'])) if primeiro else None

    def estado_tarefa(self, t):
        s = self.janela.sessoes.get(t['sessao'])
        if not t['viva']:
            texto = f'{ICONES["Planejada"]} Sem sessão ativa'
            if s:
                texto += ' · Último estado: ' + ROTULOS.get(estado_exibido(s), estado_exibido(s))
            return texto
        if not s:
            return f'? {SEM_DADO}'
        estado = estado_exibido(s)
        glifo = ICONES[FICHA_SESSAO[estado]] if estado in FICHA_SESSAO else '?'
        return f'{glifo} {ROTULOS.get(estado, estado)}'

    def estado_no_item(self, item, t):
        texto = self.estado_tarefa(t)
        item.setText(1, texto)
        self.linha2(item, texto)

    def estados_das_tarefas(self):
        """Refaz o estado das tarefas penduradas quando a lista de sessões muda."""
        for c in self.lista:
            for t in c['tarefas']:
                item = self.itens.get(('tarefa', t['sessao'], c['sessao']))
                if item is not None:
                    self.estado_no_item(item, t)
        self.mostrar_tarefas()

    def mostrar_tarefas(self):
        c = self.coordenador(self.atual) if self.atual else None
        self.tarefas.setVisible(bool(self.estreito) and c is not None)
        if c is None:
            self.tarefas.clear()
            return
        lista = ', '.join(f'{t["sessao"]} ({self.estado_tarefa(t)})' for t in c['tarefas'])
        self.tarefas.setText(f'Tarefas: {lista}' if lista else 'Sem tarefas')

    def cores(self):
        """Texto, destaque e texto suave do tema atual, para a lista desenhada à mão."""
        modo = 'light' if self.janela.modo.currentIndex() == 1 else 'dark'
        fichas = self.janela.fichas[modo]
        return fichas['texto'], fichas['primaria'], fichas['texto_suave']

    def pintar(self):
        modo = 'light' if self.janela.modo.currentIndex() == 1 else 'dark'
        suave = self.janela.fichas[modo]['texto_suave']
        for chave, item in self.itens.items():
            if chave[0] != 'coord':
                continue
            ficha = ESTADOS_COORD[item.data(1, Qt.ItemDataRole.UserRole)][0]
            item.setForeground(1, QColor(ESTADOS[modo][ficha] if ficha else suave))
        self.arvore.viewport().update()

    # Largura ----------------------------------------------------------------

    def ajustar(self):
        estreito = self.width() < LARGURA_ESTREITA
        # A aba do QTabWidget fica num QStackedWidget; lá o título repetiria o nome da aba.
        self.titulo.setVisible(not isinstance(self.parentWidget(), QStackedWidget))
        if estreito == self.estreito:
            self.aplicar_compacto()
            return
        origem, destino = (self.esquerda, self.topo) if estreito else (self.topo, self.esquerda)
        if destino.indexOf(self.status) < 0:
            origem.removeWidget(self.status)
            destino.addWidget(self.status, 1 if estreito else 0)
        self.estreito = estreito
        self.arvore.setVisible(not estreito)
        self.seletor.setVisible(estreito)
        self.caixa.setFixedHeight(CAIXA_ALTURA[estreito])
        self.horas.setDirection(QBoxLayout.Direction.TopToBottom if estreito else QBoxLayout.Direction.LeftToRight)
        self.horas.setSpacing(0 if estreito else 16)
        self.aplicar_compacto()
        self.mostrar_painel()

    def definir_baixo(self, baixo):
        """A janela avisa quando entra ou sai do modo baixo; só a coluna única muda."""
        if baixo == self.baixo:
            return
        self.baixo = baixo
        self.aplicar_compacto()

    def aplicar_compacto(self):
        """Coluna única da aba em janela baixa: seletor na linha das ações e Detalhes recolhido.

        A coluna lateral de 300 pixels fica como antes: lá seletor, Retomar, Mais e Detalhes não
        cabem numa linha. Os mesmos widgets mudam de lugar; o foco volta para onde estava. O
        estado de Detalhes vale enquanto o modo não muda.
        """
        compacto = bool(self.estreito) and self.baixo and isinstance(self.parentWidget(), QStackedWidget)
        if compacto == self.compacto:
            return
        foco = QApplication.focusWidget()
        if compacto and foco is not None and (self.bloco_estado.isAncestorOf(foco)
                                              or self.bloco_dados.isAncestorOf(foco)):
            # O que vai recolher não segura o foco: ele passa ao botão que reabre.
            foco = self.detalhes
        self.compacto = compacto
        if compacto:
            self.layout_conteudo.removeWidget(self.seletor)
            self.cabeca.insertWidget(0, self.seletor, 1)
            self.cabeca.removeWidget(self.nome)
            self.bloco_estado_layout.insertWidget(0, self.nome)
        else:
            self.cabeca.removeWidget(self.seletor)
            self.layout_conteudo.insertWidget(self.layout_conteudo.indexOf(self.resultado) + 1, self.seletor)
            self.bloco_estado_layout.removeWidget(self.nome)
            self.cabeca.insertWidget(0, self.nome, 1)
        self.seletor.setVisible(bool(self.estreito))
        # Só o espaçamento interno; fundo, borda e cor continuam os da folha da janela.
        self.faixa_voce.setStyleSheet('padding: 1px 12px;' if compacto else '')
        self.detalhes.setVisible(compacto)
        # Na janela baixa, o mínimo do "Onde parou" cai para 3 linhas; a sobra do painel continua sendo dele.
        self.onde_texto.linhas_min = ONDE_LINHAS_MIN_BAIXO if compacto else ONDE_LINHAS_MIN
        self.onde_texto.updateGeometry()
        self.detalhes.blockSignals(True)
        self.detalhes.setChecked(False)
        self.detalhes.blockSignals(False)
        self.abrir_detalhes(False)
        if foco is not None and foco.isVisible() and not foco.hasFocus():
            foco.setFocus()

    def abrir_detalhes(self, abertos):
        self.detalhes_abertos = abertos
        self.detalhes.setText('Detalhes ▾' if abertos else 'Detalhes ▸')
        self.detalhes.setAccessibleName('Ocultar detalhes do coordenador' if abertos
                                        else 'Mostrar detalhes do coordenador')
        recolhido = self.compacto and not abertos
        self.bloco_estado.setVisible(not recolhido)
        self.bloco_dados.setVisible(not recolhido)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self.ajustar()

    def chave(self):
        item = self.arvore.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item else None

    def coordenador(self, sessao):
        return next((c for c in self.lista if c['sessao'] == sessao), None)

    def coordenador_do_projeto(self, caminho):
        try:
            alvo = Path(caminho).resolve()
        except (OSError, ValueError):
            return None
        candidatos = [c for c in self.lista if c.get('projeto') and Path(c['projeto']) == alvo]
        return next((c for c in candidatos if c['viva'] or c.get('ciclo') == 'aberta'),
                    next(iter(candidatos), None))

    def projetos(self):
        """Projetos cadastrados, da consulta de Projetos e fila: nome e caminho absoluto."""
        lista = []
        for p in self.janela.operacional.dados.get('projetos', []):
            caminho = p.get('caminho') if isinstance(p, dict) else None
            if isinstance(caminho, str) and caminho.startswith('/') and not any(c in caminho for c in ('\n', '\x00')):
                nome = p.get('nome') if isinstance(p.get('nome'), str) else Path(caminho).name
                lista.append((linha_limpa(nome, 255) or Path(caminho).name, caminho))
        # Projeto recém-criado vale antes de a consulta de Projetos e fila voltar.
        conhecidos = {self.resolvido(caminho) for _, caminho in lista}
        for caminho, nome in self.janela.projetos_novos.items():
            if self.resolvido(caminho) not in conhecidos:
                lista.append((linha_limpa(nome, 255) or Path(caminho).name, caminho))
        return lista

    @staticmethod
    def resolvido(caminho):
        try:
            return Path(caminho).resolve()
        except (OSError, RuntimeError):
            return Path(caminho)

    def escolha_explicita(self, *_):
        """Clique, teclado ou escolha pelo programa: abre o grupo do item; a reconstrução da lista não passa aqui."""
        item = self.arvore.currentItem()
        if item is not None:
            self.abrir_grupo_de(item)
        self.escolher()

    def escolher(self, *_):
        chave = self.chave()
        if chave is not None and chave[0] != 'grupo':
            self.ja_escolheu = True
            sessao = chave[1] if chave[0] == 'coord' else chave[2]
            if sessao != self.atual:
                self.atual = sessao
                self.caixa.blockSignals(True)
                self.caixa.setPlainText(self.rascunhos.get(sessao, ''))
                self.caixa.blockSignals(False)
                self.avisar(self.copia, '')
        elif chave is None and self.atual is not None and self.coordenador(self.atual) is None:
            self.atual = None
        self.mostrar_painel()

    def ativar(self, item, *_):
        chave = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if not chave or chave[0] != 'tarefa':
            return
        nome = chave[1]
        alvo = self.janela.itens.get(nome)
        if alvo is None or nome not in self.janela.sessoes:
            self.avisar(self.status, f'A tarefa {nome} não está na lista de sessões.')
            return
        self.janela.centrais.setCurrentIndex(0)
        self.janela.encerrada = None
        self.janela.selecionar_nome(nome)
        self.janela.lista.scrollToItem(alvo)
        if self.janela.width() >= 940:
            self.janela.lista.setFocus()

    # Painel -----------------------------------------------------------------

    def mostrar_painel(self):
        c = self.coordenador(self.atual) if self.atual else None
        self.painel.setVisible(c is not None)
        self.escolha.setVisible(c is None)
        indice = self.seletor.findData(c['sessao']) if c else -1
        if self.seletor.currentIndex() != indice:
            self.seletor.blockSignals(True)
            self.seletor.setCurrentIndex(indice)
            self.seletor.blockSignals(False)
        self.mostrar_tarefas()
        if self.aviso_saida is not None and (c is None or not c['viva'] or c.get('ciclo') != 'aberta'
                or self.aviso_saida != (c['sessao'], c.get('atuacao_id'))):
            self.avisar(self.resultado, '')
        if c is None:
            self.nome.setText('Escolha um coordenador na lista.')
            for rotulo in (self.ultima, self.atualizado, self.consultada, self.contagem):
                rotulo.definir('')
            for rotulo in (self.situacao, self.onde_titulo, self.onde_em, self.aviso):
                rotulo.clear()
            self.onde_texto.clear()
            self.vao.hide()
            self.botao_atualizar()
            self.atualizar_faixa()
            self.caixa.setEnabled(False)
            self.copiar.setEnabled(False)
            self.ir.setEnabled(False)
            self.retomar.setEnabled(False)
            self.finalizar.setEnabled(False)
            return
        chave, glifo, rotulo, sinal = rotulo_coordenador(c)
        self.nome.setText(f'{nome_projeto(c)} · {provedor(c)}')
        projeto = linha_limpa(c.get('projeto'), 4096) or SEM_DADO
        antigo = self.desatualizado
        self.situacao.setText(('Última situação conhecida: ' if antigo else '')
                              + f'{glifo} {rotulo} · sessão {c["sessao"]}\nProjeto: {projeto}')
        self.mostrar_onde_parou(c)
        self.ultima.definir('Última linha: ' + (linha_limpa(c.get('ultima_linha')) or SEM_DADO))
        self.atualizado.definir('Atualizado em ' + data(c.get('atualizado')))
        self.consultada.definir('Última consulta válida: ' + self.ultima_valida.strftime(HORA)
                                if self.ultima_valida else SEM_CONSULTA)
        operacional = getattr(self.janela, 'operacional', None)
        self.contagem.definir('\n'.join(operacional.contagem_do_caminho(c.get('projeto'))) if operacional else '')
        base = DESATUALIZADO if antigo else SEM_SINAL.format(idade=sinal) if sinal else AVISOS[chave]
        self.avisar(self.aviso, base)
        self.caixa.setEnabled(True)
        ocupado = self.foco.state() != QProcess.ProcessState.NotRunning or self.ocupada()
        self.copiar.setEnabled(c['viva'] and not ocupado)
        self.ir.setEnabled(c['viva'] and not ocupado)
        aberta = tem_ciclo(c) and c['ciclo'] == 'aberta'
        if aberta and not c['viva'] and not c['retomavel'] and not antigo:
            self.avisar(self.aviso, base + ' ' + SEM_RETOMADA)
        if not tem_ciclo(c):
            self.avisar(self.aviso, base + ' ' + SEM_CICLO)
        desconhecido = provedor_desconhecido(c)
        if desconhecido:
            self.avisar(self.aviso, self.aviso.text() + ' ' + SEM_PROVEDOR)
        permitido = self.janela.real and self.disponivel and not ocupado
        self.retomar.setEnabled(permitido and aberta and not c['viva'] and c['retomavel']
                                and bool(c.get('projeto')) and provedor_conhecido(c))
        self.finalizar.setEnabled(permitido and aberta and not desconhecido)
        self.botao_atualizar()
        self.atualizar_faixa()

    def mostrar_onde_parou(self, c):
        texto = texto_limpo(c.get('onde_parou'))
        self.onde_texto.setVisible(bool(texto))
        self.vao.setVisible(not texto)
        if not texto:
            self.onde_titulo.setText(SEM_ONDE_AGY if c.get('provedor') == 'agy' else SEM_ONDE)
            self.onde_texto.clear()
            self.onde_em.clear()
            self.onde_em.hide()
            return
        self.onde_titulo.setText('Onde parou')
        # Refazer o mesmo texto a cada consulta perderia a seleção e a rolagem.
        if self.onde_texto.toPlainText() != texto:
            self.onde_texto.setPlainText(texto)
        quando = data(c.get('onde_parou_em'))
        self.onde_em.setText('Registrado em ' + quando if quando != SEM_DADO else '')
        self.onde_em.setVisible(quando != SEM_DADO)

    def atualizar_faixa(self):
        """Só com a última consulta válida: com falha, o erro já aparece na coluna."""
        valida = self.ultima_valida is not None and not self.desatualizado
        self.faixa_ultimo.mostrar(ultimo_aberto(self.lista) if valida else None)
        texto = faixa_voce(self.lista) if valida else ''
        self.faixa_voce.setText(texto)
        self.faixa_voce.setVisible(bool(texto))

    def ver_ultimo(self):
        item = self.itens.get(('coord', self.faixa_ultimo.sessao))
        if item is None:
            return
        self.janela.mostrar_coordenadores()
        self.selecionar(self.faixa_ultimo.sessao)
        self.arvore.scrollToItem(item)
        lista = self.seletor if self.estreito else self.arvore
        alvo = self.onde_texto if not self.onde_texto.isHidden() else lista
        self.rolagem_painel.ensureWidgetVisible(self.onde_titulo)
        alvo.setFocus()

    def editar(self):
        if self.atual:
            self.rascunhos[self.atual] = self.caixa.toPlainText()
        self.avisar(self.copia, '')

    def focar_lista(self):
        self.janela.mostrar_coordenadores()
        (self.seletor if self.estreito else self.arvore).setFocus()
        primeiro = self.primeiro_coordenador()
        if self.arvore.currentItem() is None and primeiro is not None:
            self.arvore.setCurrentItem(primeiro)

    def focar_caixa(self):
        self.janela.mostrar_coordenadores()
        if self.caixa.isEnabled():
            self.caixa.setFocus()
        else:
            self.escolha.setText('Escolha um coordenador antes de escrever.')
            self.avisar(self.copia, 'Escolha um coordenador antes de escrever.')

    def ir_para_janela(self):
        c = self.coordenador(self.atual) if self.atual else None
        if c is None or not self.ir.isEnabled():
            return False
        sessao = c['sessao']
        if not NOME.fullmatch(sessao) or not sessao.endswith(SUFIXO) or sessao.startswith('-'):
            return False
        if not self.janela.real:
            self.avisar(self.copia, f'Simulação: iria para a janela de {sessao}.')
            return True
        self.janela.preparar(self.foco, ['--focar', sessao], AGENTES)
        self.foco.start()
        self.prazo_foco.start(30000)
        self.mostrar_painel()
        return True

    def copiar_e_ir(self):
        c = self.coordenador(self.atual) if self.atual else None
        if c is None or not self.copiar.isEnabled():
            return
        texto = self.caixa.toPlainText()
        if not texto.strip():
            self.avisar(self.copia, 'Escreva a mensagem antes de copiar.', True)
            return
        if len(texto.encode('utf-8')) > MENSAGEM_MAX:
            self.avisar(self.copia, 'A mensagem passa de 8 KiB. Encurte o texto antes de copiar.', True)
            return
        QGuiApplication.clipboard().setText(texto)
        if self.ir_para_janela():
            self.avisar(self.copia, 'Copiado; cole no terminal do coordenador.')
        else:
            self.avisar(self.copia, 'Copiado; a janela não pôde ser focada. Cole no terminal do coordenador.')

    def foco_fim(self, codigo, tipo):
        self.prazo_foco.stop()
        erro = bytes(self.foco.readAllStandardError()).decode('utf-8', 'replace')[:500]
        self.foco.readAllStandardOutput()
        if self.fechando:
            return
        if codigo != 0 or tipo != QProcess.ExitStatus.NormalExit:
            self.avisar(self.copia, 'Não foi possível focar a janela. ' + linha_limpa(erro, 500), True)
        self.mostrar_painel()

    def foco_erro(self, erro):
        if erro == QProcess.ProcessError.FailedToStart:
            self.prazo_foco.stop()
            self.avisar(self.copia, f'Não foi possível executar {AGENTES}.', True)
            self.mostrar_painel()

    # Novo coordenador -------------------------------------------------------

    def novo_coordenador(self):
        if not self.novo.isEnabled():
            if self.janela.real and not self.ocupada():
                self.avisar(self.status, SEM_CORE)
            return
        self.cota.consultar()
        if self.dialogo is None:
            self.dialogo = NovoCoordenador(self)
        else:
            self.dialogo.carregar()
        self.dialogo.show()
        self.dialogo.raise_()
        self.dialogo.activateWindow()

    def novo_coordenador_em(self, caminho):
        """Abre o diálogo de Novo coordenador já no projeto indicado."""
        self.novo_coordenador()
        if self.dialogo is not None:
            indice = self.dialogo.projeto.findData(caminho)
            if indice >= 0:
                self.dialogo.projeto.setCurrentIndex(indice)

    def cota_mudou(self):
        if self.dialogo is not None:
            self.dialogo.conferir()

    def selecionar(self, sessao):
        item = self.itens.get(('coord', sessao))
        if item is not None:
            # Já atual, o Qt não avisa a troca; o grupo recolhido abre do mesmo jeito.
            self.abrir_grupo_de(item)
            self.arvore.setCurrentItem(item)

    def abrir_coordenador(self, caminho, escolhido):
        """Reconsulta antes de focar, criar ou retomar; não envia texto ao cliente."""
        if (escolhido not in PROVEDORES or not isinstance(caminho, str) or not caminho.startswith('/')
                or '\x00' in caminho):
            return False
        return self.pedir_acao(dict(tipo='abrir', caminho=caminho, provedor=escolhido))

    def ocupada(self):
        return self.pedido is not None

    def controles_acao(self):
        self.novo.setEnabled(self.janela.real and self.disponivel and not self.ocupada())
        self.mostrar_painel()
        if self.dialogo is not None:
            self.dialogo.conferir()

    def pedir_acao(self, pedido):
        if self.fechando or not self.janela.real or not self.disponivel or self.ocupada():
            return False
        self.pedido = pedido
        self.controles_acao()
        self.avisar(self.resultado, 'Reconferindo a atuação no Core.')
        falha = self.reconferencia.iniciar(['--coordenadores-json'], None)
        if falha:
            self.terminar_acao(falha, True)
            return False
        return True

    def retomar_atuacao(self):
        c = self.coordenador(self.atual) if self.atual else None
        if c is not None and self.retomar.isEnabled():
            self.pedir_acao(dict(tipo='retomar', caminho=c['projeto'], provedor=c['provedor'],
                                sessao=c['sessao'], atuacao_id=c['atuacao_id']))

    def finalizar_atuacao(self):
        c = self.coordenador(self.atual) if self.atual else None
        if c is None or not self.finalizar.isEnabled():
            return
        if c['viva']:
            self.orientar_saida(c)
            return
        pedido = dict(tipo='finalizar', sessao=c['sessao'], atuacao_id=c['atuacao_id'])
        # O diálogo modal processa eventos; reserve a ação antes da confirmação.
        self.pedido = pedido
        self.controles_acao()
        confirmacao = QMessageBox(self)
        confirmacao.setWindowTitle('Finalizar atuação')
        confirmacao.setTextFormat(Qt.TextFormat.PlainText)
        confirmacao.setText(f'Finalizar a atuação de {nome_projeto(c)}?\n'
                             'Confirme que salvou o estado e o diário e saiu voluntariamente. '
                             'As tarefas pendentes serão preservadas e o checkpoint será arquivado pelo Core.')
        confirmacao.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        confirmacao.setDefaultButton(QMessageBox.StandardButton.Cancel)
        confirmacao.button(QMessageBox.StandardButton.Yes).setText('Finalizar atuação')
        confirmacao.button(QMessageBox.StandardButton.Cancel).setText('Cancelar')
        resposta = confirmacao.exec()
        self.pedido = None
        self.controles_acao()
        if resposta == QMessageBox.StandardButton.Yes:
            self.pedir_acao(pedido)

    def orientar_saida(self, c):
        self.selecionar(c['sessao'])
        self.avisar(self.resultado, 'A sessão está viva. Salve o estado e o diário e saia voluntariamente. '
                    'Use Ir para a janela; depois, finalize a atuação.', True)
        self.aviso_saida = (c['sessao'], c.get('atuacao_id'))

    def reconferencia_fim(self, _alvo, falha, bruto):
        if self.fechando or self.pedido is None:
            return
        if falha:
            self.desatualizado = True
            self.terminar_acao('Não foi possível reconferir a atuação. ' + falha, True)
            return
        try:
            lista = ler_coordenadores(bruto)
        except ValueError as erro:
            self.desatualizado = True
            self.terminar_acao(f'Não foi possível reconferir a atuação. {erro}', True)
            return
        pedido = self.pedido
        self.registrar_consulta_valida()
        self.mostrar_lista(lista)
        if pedido['tipo'] == 'abrir':
            c = self.coordenador_do_projeto(pedido['caminho'])
        else:
            c = self.coordenador(pedido['sessao'])
            if (c is None or not tem_ciclo(c) or c['ciclo'] != 'aberta'
                    or c['atuacao_id'] != pedido['atuacao_id']):
                self.terminar_acao('A atuação mudou. Confira os dados atualizados e tente novamente.', True)
                return
            if pedido['tipo'] == 'retomar' and (c.get('projeto') != pedido['caminho']
                                                or c.get('provedor') != pedido['provedor']):
                self.terminar_acao('O projeto ou provedor mudou. Confira a atuação e tente novamente.', True)
                return
        if c and c['viva']:
            self.terminar_acao('A sessão já está viva.')
            self.selecionar(c['sessao'])
            if pedido['tipo'] == 'finalizar':
                self.orientar_saida(c)
            else:
                self.ir_para_janela()
            return
        if pedido['tipo'] != 'finalizar':
            if c and tem_ciclo(c) and c['ciclo'] == 'aberta' and not c['retomavel']:
                self.terminar_acao(SEM_RETOMADA, True)
                return
            self.abrir_janela(pedido)
            return
        self.expirou_acao = False
        self.saida_acao = b''
        self.janela.preparar(self.acao, ['--finalizar', c['sessao']], COORDENADOR)
        self.acao.start()
        self.prazo_acao.start(self.prazo_acao_ms)
        self.avisar(self.resultado, 'Aguardando o resultado do Core.')

    def abrir_janela(self, pedido):
        # --janela pode manter o terminal em primeiro plano; seus canais não pertencem à Central.
        processo = QProcess(self)
        self.janela.preparar(processo, ['--projeto', pedido['caminho'], '--provedor', pedido['provedor'],
                                      '--janela'], COORDENADOR)
        processo.setStandardInputFile(QProcess.nullDevice())
        processo.setStandardOutputFile(QProcess.nullDevice())
        processo.setStandardErrorFile(QProcess.nullDevice())
        iniciado, _pid = processo.startDetached()
        processo.deleteLater()
        self.terminar_acao(SOLICITADA if iniciado else f'Não foi possível executar {COORDENADOR}.',
                           not iniciado)
        if iniciado:
            self.abertura = dict(caminho=pedido['caminho'], provedor=pedido['provedor'], visto=False,
                                 anterior=self.consulta.ocupada())
            self.relogio_abertura.start(self.intervalo_abertura_ms)
            self.vencimento_abertura.start(self.prazo_abertura_ms)
            self.atualizar()

    def tique_abertura(self):
        if self.abertura is None:
            self.relogio_abertura.stop()
        else:
            self.atualizar()

    def conferir_abertura(self, lista_valida):
        """Uma lista válida lida depois do pedido com a sessão viva encerra o acompanhamento."""
        pedido = self.abertura
        if pedido is None:
            return
        if pedido['anterior']:
            pedido['anterior'] = False
            return
        if not lista_valida:
            return
        pedido['visto'] = True
        try:
            alvo = Path(pedido['caminho']).resolve()
        except (OSError, ValueError):
            alvo = None
        if any(c['viva'] and c.get('provedor') == pedido['provedor'] and c.get('projeto')
               and Path(c['projeto']) == alvo for c in self.lista):
            self.encerrar_abertura()

    def vencer_abertura(self):
        """O prazo é só deste relógio: uma consulta em curso ou tardia não o adia nem muda o aviso."""
        pedido = self.abertura
        if pedido is None:
            return
        self.encerrar_abertura()
        if self.resultado.text() == SOLICITADA:
            self.avisar(self.resultado, aviso_sem_abertura(pedido['provedor'], pedido['caminho'],
                                                           pedido['visto']), True)

    def encerrar_abertura(self):
        self.abertura = None
        self.relogio_abertura.stop()
        self.vencimento_abertura.stop()

    def ler_saida_acao(self):
        for canal in (self.acao.readAllStandardError, self.acao.readAllStandardOutput):
            trecho = bytes(canal())
            self.saida_acao = (self.saida_acao + trecho)[-8192:]

    def expirar_acao(self):
        self.expirou_acao = True
        self.acao.kill()

    def acao_erro(self, erro):
        if erro == QProcess.ProcessError.FailedToStart:
            self.prazo_acao.stop()
            self.terminar_acao(f'Não foi possível executar {COORDENADOR}.', True)

    def acao_fim(self, codigo, tipo):
        self.prazo_acao.stop()
        self.ler_saida_acao()
        if self.fechando or self.pedido is None:
            return
        detalhe = linha_limpa(self.saida_acao.decode('utf-8', 'replace'), 2000)
        if self.expirou_acao:
            self.terminar_acao('Tempo esgotado. Confira o estado no Core antes de tentar novamente. ' + detalhe, True)
        elif codigo != 0 or tipo != QProcess.ExitStatus.NormalExit:
            self.terminar_acao('O Core recusou ou falhou na ação. ' + detalhe, True)
        else:
            self.terminar_acao('Atuação finalizada pelo Core. ' + detalhe)
            self.atualizar()

    def terminar_acao(self, mensagem, falha=False):
        self.pedido = None
        self.avisar(self.resultado, mensagem, falha)
        self.controles_acao()

    def fechar(self):
        self.fechando = True
        self.relogio_abertura.stop()
        self.vencimento_abertura.stop()
        self.cota.fechar()
        self.consulta.fechar()
        self.reconferencia.fechar()
        self.prazo_acao.stop()
        if self.acao.state() != QProcess.ProcessState.NotRunning:
            self.acao.blockSignals(True)
            self.acao.kill()
            self.acao.waitForFinished(1000)
        self.prazo_foco.stop()
        if self.foco.state() != QProcess.ProcessState.NotRunning:
            self.foco.blockSignals(True)
            self.foco.kill()
            self.foco.waitForFinished(1000)
