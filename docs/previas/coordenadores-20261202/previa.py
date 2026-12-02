#!/usr/bin/env python3
"""Prévia comparativa da aba Coordenadores: proposta A (lista e detalhe) e B (cartões).

Só desenha: lê o JSON de --dados (formato de `jangada-agentes --coordenadores-json`,
versão 1), não consulta o Core, não lê o estado do jangada e não toca o tmux.
Os botões e a caixa de mensagem são de exibição. A única escrita é o PNG de
--captura, criado só se ainda não existir.
"""
import sys

sys.dont_write_bytecode = True  # antes dos imports: o Python não grava __pycache__ na Central

import argparse
import html
import os
import re
import stat
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / 'menus/tarefas'))
sys.path.insert(0, str(RAIZ / 'default'))

from PyQt6.QtCore import QBuffer, QIODevice, QSize, Qt
from PyQt6.QtGui import QAction, QColor, QFont, QPalette
from PyQt6.QtWidgets import (QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QMenu, QPlainTextEdit,
                             QPushButton, QScrollArea, QSizePolicy, QToolButton, QTreeWidget, QTreeWidgetItem,
                             QVBoxLayout, QWidget)

from aparencia import Cartao, botao, cor_estado, cores_interacao, definir_tipo, folha_de_estilo
from coordenadores import (ESTADOS_COORD, ciclo_aberto, estado_coordenador, idade_sem_sinal, instante,
                           ler_coordenadores, linha_limpa, nome_projeto, ordenar, provedor, texto_limpo)
from dados import LIMITE, idade
from indicadores import SEM_DADO
from visual import fichas
from visual.fichas import ESTADOS, ICONES

TAMANHOS = ('1200x780', '700x460')
PARADO_DIAS = 7
LARGURA_ESTREITA = 900
RESUMO_LINHAS = 6
RESUMO_CARACTERES = 300
HORA = '%d/%m/%Y %H:%M'
AVISO_BOTAO = 'Prévia: o botão só mostra o desenho. Não copia, não foca janela e não chama nada.'
CAIXA = 'Mensagem para o coordenador. Prévia: nada é enviado nem copiado.'
CAIXA_PARADO = 'Coordenador parado: retome antes de escrever.'


# Dados ----------------------------------------------------------------------

def ler_arquivo(caminho):
    """Lê e valida o JSON; qualquer problema sai como ValueError em português."""
    try:
        with open(caminho, 'rb') as arquivo:
            bruto = arquivo.read(LIMITE + 1)
    except OSError as erro:
        raise ValueError(f'Não foi possível ler {caminho}: {erro.strerror or erro}.') from erro
    return ler_coordenadores(bruto)


def parado_antigo(c, agora):
    segundos = instante(c)
    return segundos is None or agora.timestamp() - segundos > PARADO_DIAS * 86400


def agrupar(lista, agora):
    """Ativos, parados há mais de 7 dias e encerrados, cada grupo na ordem da Central."""
    grupos = {'ativos': [], 'parados': [], 'encerrados': []}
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
    rotulo = {'ativos': 'Ativos', 'parados': f'Parados há mais de {PARADO_DIAS} dias',
              'encerrados': 'Encerrados'}[nome]
    return f'{rotulo} ({len(grupos[nome])})'


def situacao(c, agora):
    """Chave, ficha, glifo e texto do estado; o texto traz a idade do sinal quando ele está antigo."""
    chave = estado_coordenador(c)
    ficha, glifo, rotulo = ESTADOS_COORD[chave]
    sinal = idade_sem_sinal(c, agora)
    return chave, ficha, glifo, f'{rotulo} · sem sinal {sinal}' if sinal else rotulo


def quando(c, agora):
    if instante(c) is None:
        return 'sem horário'
    return idade(c['atualizado'], agora).lower()


def data(valor, agora):
    """Data e hora no fuso de `agora`, para a captura não variar de máquina."""
    if not isinstance(valor, str) or len(valor) > 64:
        return SEM_DADO
    try:
        momento = datetime.fromisoformat(valor)
        if momento.tzinfo is None:
            return SEM_DADO
        return momento.astimezone(agora.tzinfo).strftime(HORA)
    except (ValueError, OverflowError, OSError):
        return SEM_DADO


def texto_tarefa(t):
    return f'{ICONES["Executando"]} sessão ativa' if t['viva'] else f'{ICONES["Planejada"]} sem sessão ativa'


def resumir(texto):
    """Primeiras linhas do texto e se algo ficou de fora."""
    linhas = texto.split('\n')
    ficam = []
    for linha in linhas[:RESUMO_LINHAS]:
        if len('\n'.join(ficam + [linha])) > RESUMO_CARACTERES:
            break
        ficam.append(linha)
    cortado = len(ficam) < len(linhas)
    corte = '\n'.join(ficam) if ficam else linhas[0][:RESUMO_CARACTERES]
    return (corte.rstrip() + '…' if cortado else corte), cortado


def faixa_voce(grupos):
    """Texto da faixa "Só você faz"; vazio quando nenhum coordenador espera o dono."""
    esperando = [nome_projeto(c) for c in grupos['ativos'] if estado_coordenador(c) == 'aguardando']
    if not esperando:
        return ''
    if len(esperando) == 1:
        return f'{ICONES["Bloqueada"]} Só você faz: responder ao coordenador de {esperando[0]}'
    return (f'{ICONES["Bloqueada"]} Só você faz: responder a {len(esperando)} coordenadores '
            f'({", ".join(esperando)})')


# Peças ----------------------------------------------------------------------

class Elidido(QLabel):
    """Uma linha em texto puro; corta com reticências e guarda o texto inteiro na dica."""

    def __init__(self, nome=''):
        super().__init__()
        if nome:
            self.setObjectName(nome)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.inteiro = ''

    def definir(self, texto):
        self.inteiro = texto
        self.setToolTip('<qt>' + html.escape(texto) + '</qt>')
        self.setAccessibleName(texto)
        self.cortar()

    def cortar(self):
        largura = max(0, self.contentsRect().width())
        self.setText(self.fontMetrics().elidedText(self.inteiro, Qt.TextElideMode.ElideRight, largura))

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self.cortar()


def rotulo(texto='', nome='', quebra=True):
    r = QLabel(texto)
    if nome:
        r.setObjectName(nome)
    r.setTextFormat(Qt.TextFormat.PlainText)
    r.setWordWrap(quebra)
    return r


def botao_exibicao(texto, tipo='secundario'):
    b = botao(texto, tipo)
    b.setToolTip(AVISO_BOTAO)
    return b


def caixa_mensagem(altura):
    caixa = QPlainTextEdit()
    caixa.setAccessibleName('Mensagem para o coordenador')
    caixa.setPlaceholderText(CAIXA)
    caixa.setTabChangesFocus(True)
    caixa.setFixedHeight(altura)
    return caixa


def css_extra(c, modo):
    i = cores_interacao(c, modo)
    return f"""
        QLabel#coord_nome {{ font-size: 16px; font-weight: 600; }}
        QLabel#coord_hora, QLabel#previa_marca {{ font-size: 13px; color: {c['texto_suave']}; }}
        QLabel#coord_secao {{ font-weight: 600; }}
        QLabel#grupo_titulo {{ font-size: 16px; font-weight: 600; }}
        QPlainTextEdit#coord_onde {{ font-family: Inter; font-size: 14px; background: {c['superficie_elevada']};
            border: 1px solid {i['contorno']}; border-radius: 8px; }}
        QLabel#faixa_voce {{ background: {c['superficie_elevada']}; color: {c['texto']};
            border: 1px solid {i['contorno']}; border-left: 4px solid {c['atencao']};
            border-radius: 8px; padding: 6px 12px; font-weight: 600; }}
        QToolButton {{ background: {c['superficie_elevada']}; border: 1px solid {i['contorno']};
            border-radius: 8px; padding: 8px 12px; }}
        QToolButton:hover {{ border: 1px solid {c['texto_suave']}; }}
        QToolButton::menu-indicator {{ image: none; width: 0; }}
        QMenu {{ background: {c['superficie_elevada']}; border: 1px solid {i['contorno']}; padding: 4px; }}
        QMenu::item {{ padding: 6px 16px; border-radius: 4px; }}
        QMenu::item:selected {{ background: {i['selecionado']}; color: {c['primaria']}; }}
        QMenu::item:disabled {{ color: {c['texto_suave']}; }}
        QComboBox {{ padding: 6px 8px; }}
        QWidget#linha_item {{ background: transparent; }}
        QPushButton#gaveta {{ text-align: left; font-weight: 600; }}
        QPushButton#gaveta:checked {{ border: 1px solid {c['primaria']}; }}
        QFrame#cartao_quadro[selecionado="true"] {{ border: 2px solid {c['primaria']}; }}
        QFrame#linha_gaveta {{ background: transparent; border-bottom: 1px solid {i['linha']}; }}
        QWidget#linha_item[selecionado="true"] {{ border-left: 3px solid {c['primaria']}; }}
        QComboBox::drop-down {{ background: transparent; border: none; width: 24px; }}
    """


class Base(QWidget):
    """Janela da prévia: tema, barra do topo e faixa "Só você faz"."""
    NOME = ''

    def __init__(self, grupos, agora, modo, tamanho):
        super().__init__()
        self.grupos, self.agora, self.modo = grupos, agora, modo
        self.c = fichas.validar({})[modo]
        self.setWindowTitle(f'Prévia dos coordenadores · {self.NOME}')
        self.setStyleSheet(folha_de_estilo(self.c, modo) + css_extra(self.c, modo))
        paleta = self.palette()
        paleta.setColor(QPalette.ColorRole.PlaceholderText, QColor(self.c['texto_suave']))
        self.setPalette(paleta)
        self.raiz = QVBoxLayout(self)
        self.raiz.setContentsMargins(12, 8, 12, 12)
        self.raiz.setSpacing(8)
        topo = QHBoxLayout()
        self.marca = Elidido('previa_marca')
        self.marca.definir(f'Prévia {self.NOME} · os botões só mostram o desenho')
        topo.addWidget(self.marca, 1)
        topo.addWidget(botao_exibicao('Novo coordenador'))
        self.raiz.addLayout(topo)
        texto = faixa_voce(grupos)
        if texto:
            faixa = Elidido('faixa_voce')
            faixa.definir(texto)
            self.raiz.addWidget(faixa)
        self.resize(*(int(n) for n in tamanho.split('x')))

    def cor(self, ficha):
        return cor_estado(ficha, self.c, self.modo)

    def rotulo_estado(self, c):
        _, ficha, glifo, texto = situacao(c, self.agora)
        r = rotulo(f'{glifo} {texto}', 'rotulo_estado', False)
        r.setStyleSheet(f'color: {self.cor(ficha)};')
        return r


# Proposta A+C ------------------------------------------------------------------

class PreviaA(Base):
    NOME = 'A+C'

    def __init__(self, grupos, agora, modo, tamanho):
        super().__init__(grupos, agora, modo, tamanho)
        self.estreito = None
        self.atual = None
        corpo = QHBoxLayout()
        corpo.setSpacing(12)
        self.raiz.addLayout(corpo, 1)
        self.arvore = QTreeWidget()
        self.arvore.setHeaderHidden(True)
        self.arvore.setIndentation(14)
        self.arvore.setRootIsDecorated(False)
        self.arvore.setFixedWidth(330)
        self.arvore.setAccessibleName('Coordenadores por grupo, com as tarefas de cada um')
        self.arvore.currentItemChanged.connect(self.escolher_item)
        self.arvore.itemClicked.connect(self.alternar_grupo)
        corpo.addWidget(self.arvore)
        self.itens = {}
        self.montar_arvore()
        self.detalhe = QWidget()
        corpo.addWidget(self.detalhe, 1)
        self.montar_detalhe()
        primeiro = self.grupos['ativos'][0] if self.grupos['ativos'] else None
        self.escolher(primeiro)
        self.ajustar()

    # Lista

    def linha(self, c):
        _, ficha, glifo, texto = situacao(c, self.agora)
        peca = QWidget()
        peca.setObjectName('linha_item')
        layout = QVBoxLayout(peca)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(0)
        nome = Elidido()
        nome.definir(f'{nome_projeto(c)} · {provedor(c)}')
        estado = Elidido('rotulo_estado')
        estado.definir(f'{glifo} {texto} · {quando(c, self.agora)}')
        estado.setStyleSheet(f'color: {self.cor(ficha)};')
        layout.addWidget(nome)
        layout.addWidget(estado)
        return peca

    def linha_tarefa(self, t):
        peca = QWidget()
        peca.setObjectName('linha_item')
        layout = QVBoxLayout(peca)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(0)
        nome = Elidido()
        nome.definir(t['sessao'])
        estado = Elidido('coord_hora')
        estado.definir(texto_tarefa(t))
        layout.addWidget(nome)
        layout.addWidget(estado)
        return peca

    def montar_arvore(self):
        negrito = QFont()
        negrito.setBold(True)
        for nome in ('ativos', 'parados', 'encerrados'):
            grupo = QTreeWidgetItem(self.arvore, [titulo_grupo(nome, self.grupos)])
            grupo.setData(0, Qt.ItemDataRole.UserRole + 1, titulo_grupo(nome, self.grupos))
            grupo.setFont(0, negrito)
            grupo.setFlags(Qt.ItemFlag.ItemIsEnabled)
            grupo.setData(0, Qt.ItemDataRole.UserRole, None)
            for c in self.grupos[nome]:
                item = QTreeWidgetItem(grupo)
                item.setData(0, Qt.ItemDataRole.UserRole, c['sessao'])
                item.setSizeHint(0, QSize(0, 58))
                self.arvore.setItemWidget(item, 0, self.linha(c))
                self.itens[c['sessao']] = item
                for t in c['tarefas']:
                    filho = QTreeWidgetItem(item)
                    filho.setData(0, Qt.ItemDataRole.UserRole, c['sessao'])
                    filho.setSizeHint(0, QSize(0, 54))
                    self.arvore.setItemWidget(filho, 0, self.linha_tarefa(t))
                item.setExpanded(True)
            grupo.setExpanded(nome == 'ativos')
            self.glifo_grupo(grupo)

    @staticmethod
    def glifo_grupo(grupo):
        grupo.setText(0, ('▾ ' if grupo.isExpanded() else '▸ ') + grupo.data(0, Qt.ItemDataRole.UserRole + 1))

    def alternar_grupo(self, item, *_):
        if item.data(0, Qt.ItemDataRole.UserRole) is None:
            item.setExpanded(not item.isExpanded())
            self.glifo_grupo(item)

    def escolher_item(self, item, *_):
        sessao = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if sessao is not None and sessao != self.atual:
            self.escolher(next(c for g in self.grupos.values() for c in g if c['sessao'] == sessao))

    # Detalhe

    def montar_detalhe(self):
        layout = QVBoxLayout(self.detalhe)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.combo = QComboBox()
        self.combo.setAccessibleName('Coordenador')
        self.combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setMinimumContentsLength(12)
        self.combo.currentIndexChanged.connect(self.escolher_combo)
        self.combo_sessoes = []
        for nome in ('ativos', 'parados', 'encerrados'):
            self.combo.addItem(titulo_grupo(nome, self.grupos))
            self.combo.model().item(self.combo.count() - 1).setEnabled(False)
            self.combo_sessoes.append(None)
            for c in self.grupos[nome]:
                _, _, glifo, texto = situacao(c, self.agora)
                self.combo.addItem(f'{glifo} {nome_projeto(c)} · {texto}')
                self.combo_sessoes.append(c)
        layout.addWidget(self.combo)
        self.vazio = rotulo('Escolha um coordenador na lista.')
        layout.addWidget(self.vazio)
        self.painel = QWidget()
        corpo = QVBoxLayout(self.painel)
        corpo.setContentsMargins(0, 0, 0, 0)
        corpo.setSpacing(8)
        layout.addWidget(self.painel, 1)
        cabeca = QHBoxLayout()
        self.nome = Elidido('coord_nome')
        cabeca.addWidget(self.nome, 1)
        self.estado = QHBoxLayout()
        cabeca.addLayout(self.estado)
        corpo.addLayout(cabeca)
        self.sessao = Elidido('coord_hora')
        corpo.addWidget(self.sessao)
        self.tarefas = Elidido('coord_hora')
        corpo.addWidget(self.tarefas)
        acoes = QHBoxLayout()
        self.retomar = botao_exibicao('Retomar', 'principal')
        self.copiar = botao_exibicao('Copiar e ir para a janela', 'principal')
        self.ir = botao_exibicao('Ir para a janela')
        self.finalizar = botao_exibicao('Finalizar atuação')
        self.mais = QToolButton()
        self.mais.setText('Mais ▾')
        self.mais.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.mais.setAccessibleName('Mais ações')
        self.mais.setToolTip(AVISO_BOTAO)
        self.menu = QMenu(self.mais)
        self.mais.setMenu(self.menu)
        for b in (self.retomar, self.copiar, self.ir, self.finalizar, self.mais):
            acoes.addWidget(b)
        acoes.addStretch()
        corpo.addLayout(acoes)
        topo_onde = QHBoxLayout()
        self.onde_titulo = rotulo('', 'coord_secao', False)
        topo_onde.addWidget(self.onde_titulo)
        self.onde_em = rotulo('', 'coord_hora', False)
        topo_onde.addWidget(self.onde_em)
        topo_onde.addStretch()
        corpo.addLayout(topo_onde)
        self.onde = QPlainTextEdit()
        self.onde.setObjectName('coord_onde')
        self.onde.setReadOnly(True)
        self.onde.setAccessibleName('Onde parou do coordenador')
        corpo.addWidget(self.onde, 1)
        self.caixa = caixa_mensagem(64)
        corpo.addWidget(self.caixa)

    def escolher_combo(self, indice):
        c = self.combo_sessoes[indice] if 0 <= indice < len(self.combo_sessoes) else None
        if c is not None and c['sessao'] != self.atual:
            self.escolher(c)

    def escolher(self, c):
        self.atual = c['sessao'] if c else None
        self.vazio.setVisible(c is None)
        self.painel.setVisible(c is not None)
        if c is None:
            return
        item = self.itens[c['sessao']]
        for sessao, outro in self.itens.items():
            peca = self.arvore.itemWidget(outro, 0)
            peca.setProperty('selecionado', sessao == c['sessao'])
            peca.style().unpolish(peca)
            peca.style().polish(peca)
        self.arvore.blockSignals(True)
        self.arvore.setCurrentItem(item)
        self.arvore.blockSignals(False)
        self.combo.blockSignals(True)
        self.combo.setCurrentIndex(next(i for i, x in enumerate(self.combo_sessoes) if x is c))
        self.combo.blockSignals(False)
        chave, ficha, glifo, texto = situacao(c, self.agora)
        self.nome.definir(f'{nome_projeto(c)} · {provedor(c)}')
        while self.estado.count():
            self.estado.takeAt(0).widget().deleteLater()
        self.estado.addWidget(self.rotulo_estado(c))
        projeto = linha_limpa(c.get('projeto'), 4096) or SEM_DADO
        atualizado = f'atualizado {quando(c, self.agora)} ({data(c.get("atualizado"), self.agora)})'
        self.sessao_textos = (f'Sessão {c["sessao"]} · {atualizado} · {projeto}', atualizado.capitalize())
        self.sessao.definir(self.sessao_textos[bool(self.estreito)])
        tarefas = ', '.join(f'{t["sessao"]} ({texto_tarefa(t)})' for t in c['tarefas'])
        self.tarefas.definir(f'Tarefas: {tarefas}' if tarefas else 'Sem tarefas')
        self.caixa.setEnabled(c['viva'])
        self.caixa.setPlaceholderText(CAIXA if c['viva'] else CAIXA_PARADO)
        onde = texto_limpo(c.get('onde_parou'))
        self.onde_titulo.setText('Onde parou' if onde else 'Onde parou: sem registro')
        em = data(c.get('onde_parou_em'), self.agora)
        self.onde_em.setText(f'Registrado em {em}' if onde and em != SEM_DADO else '')
        self.onde.setPlainText(onde)
        self.onde.setVisible(bool(onde))
        self.aplicar_acoes()

    def aplicar_acoes(self):
        """Retomar só em parado. Em janela estreita, só a ação principal fica solta; o resto vai para "Mais"."""
        c = self.coordenador()
        if c is None:
            return
        parado = estado_coordenador(c) == 'retomada'
        viva = c['viva']
        definir_tipo(self.copiar, 'secundario' if parado else 'principal')
        principal = self.retomar if parado else self.copiar
        self.menu.clear()
        for texto, b, ativo, existe in (('Retomar', self.retomar, True, parado),
                                        ('Copiar e ir para a janela', self.copiar, viva, True),
                                        ('Ir para a janela', self.ir, viva, True),
                                        ('Finalizar atuação', self.finalizar, True, ciclo_aberto(c))):
            solta = existe and (not self.estreito or b is principal)
            b.setVisible(solta)
            b.setEnabled(ativo)
            if existe and not solta:
                acao = QAction(texto, self.menu)
                acao.setEnabled(ativo)
                self.menu.addAction(acao)
        self.mais.setVisible(bool(self.estreito) and not self.menu.isEmpty())

    def coordenador(self):
        return next((c for g in self.grupos.values() for c in g if c['sessao'] == self.atual), None)

    def ajustar(self):
        estreito = self.width() < LARGURA_ESTREITA
        if estreito == self.estreito:
            return
        self.estreito = estreito
        self.arvore.setVisible(not estreito)
        self.combo.setVisible(estreito)
        self.tarefas.setVisible(estreito)
        if self.atual:
            self.sessao.definir(self.sessao_textos[estreito])
        self.caixa.setFixedHeight(48 if estreito else 64)
        self.aplicar_acoes()

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self.ajustar()


# Proposta B+C ------------------------------------------------------------------

class CartaoCoord(Cartao):
    """Um coordenador ativo: estado, ações, onde parou resumido, tarefas e mensagem."""

    def __init__(self, previa, c):
        super().__init__()
        self.previa = previa
        self.setProperty('selecionado', False)
        agora = previa.agora
        chave = estado_coordenador(c)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(8)
        cabeca = QHBoxLayout()
        nome = Elidido('coord_nome')
        nome.definir(f'{nome_projeto(c)} · {provedor(c)}')
        cabeca.addWidget(nome, 1)
        cabeca.addWidget(previa.rotulo_estado(c))
        self.marca = rotulo('Selecionado', 'coord_hora', False)
        self.marca.setVisible(False)
        cabeca.addWidget(self.marca)
        layout.addLayout(cabeca)
        sub = Elidido('coord_hora')
        sub.definir(f'Sessão {c["sessao"]} · atualizado {quando(c, agora)} ({data(c.get("atualizado"), agora)})')
        layout.addWidget(sub)
        acoes = QHBoxLayout()
        parado = chave == 'retomada'
        if parado:
            acoes.addWidget(botao_exibicao('Retomar', 'principal'))
        copiar = botao_exibicao('Copiar e ir para a janela', 'secundario' if parado else 'principal')
        ir = botao_exibicao('Ir para a janela')
        copiar.setEnabled(c['viva'])
        ir.setEnabled(c['viva'])
        acoes.addWidget(copiar)
        acoes.addWidget(ir)
        if ciclo_aberto(c):
            acoes.addWidget(botao_exibicao('Finalizar atuação'))
        acoes.addStretch()
        layout.addLayout(acoes)
        onde = texto_limpo(c.get('onde_parou'))
        topo = QHBoxLayout()
        topo.addWidget(rotulo('Onde parou' if onde else 'Onde parou: sem registro', 'coord_secao', False))
        em = data(c.get('onde_parou_em'), agora)
        if onde and em != SEM_DADO:
            topo.addWidget(rotulo(f'Registrado em {em}', 'coord_hora', False))
        topo.addStretch()
        layout.addLayout(topo)
        if onde:
            resumo, cortado = resumir(onde)
            texto = rotulo(resumo, 'coord_onde_resumo')
            texto.setAccessibleName('Onde parou do coordenador')
            layout.addWidget(texto)
            if cortado:
                expandir = QPushButton('Expandir')
                expandir.setCheckable(True)
                expandir.setAccessibleName('Expandir ou recolher onde parou')
                expandir.toggled.connect(lambda aberto, t=texto, r=resumo, i=onde, b=expandir: (
                    t.setText(i if aberto else r), b.setText('Recolher' if aberto else 'Expandir')))
                layout.addWidget(expandir, 0, Qt.AlignmentFlag.AlignLeft)
        if c['tarefas']:
            layout.addWidget(rotulo(f'Tarefas ({len(c["tarefas"])})', 'coord_secao', False))
            for t in c['tarefas']:
                linha = Elidido()
                linha.definir(f'{t["sessao"]} · {texto_tarefa(t)}')
                layout.addWidget(linha)
        layout.addWidget(caixa_mensagem(56))

    def mousePressEvent(self, evento):
        self.previa.selecionar(self)
        super().mousePressEvent(evento)


class Gaveta(QWidget):
    """Grupo recolhido; o cabeçalho abre e fecha."""

    def __init__(self, titulo, linhas):
        super().__init__()
        self.titulo = titulo
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.botao = QPushButton()
        self.botao.setObjectName('gaveta')
        self.botao.setCheckable(True)
        self.botao.setAccessibleName(titulo)
        self.botao.toggled.connect(self.alternar)
        layout.addWidget(self.botao)
        self.corpo = QWidget()
        corpo = QVBoxLayout(self.corpo)
        corpo.setContentsMargins(0, 0, 0, 0)
        corpo.setSpacing(0)
        for linha in linhas or [rotulo('Nenhum coordenador neste grupo.', 'coord_hora', False)]:
            corpo.addWidget(linha)
        layout.addWidget(self.corpo)
        self.alternar(False)

    def alternar(self, aberta):
        self.botao.setText(('▾ ' if aberta else '▸ ') + self.titulo)
        self.corpo.setVisible(aberta)


class PreviaB(Base):
    NOME = 'B+C'

    def __init__(self, grupos, agora, modo, tamanho):
        super().__init__(grupos, agora, modo, tamanho)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QFrame.Shape.NoFrame)
        conteudo = QWidget()
        coluna = QVBoxLayout(conteudo)
        coluna.setContentsMargins(0, 0, 8, 0)
        coluna.setSpacing(10)
        coluna.addWidget(rotulo(titulo_grupo('ativos', grupos), 'grupo_titulo', False))
        self.cartoes = [CartaoCoord(self, c) for c in grupos['ativos']]
        for cartao in self.cartoes:
            coluna.addWidget(cartao)
        if not self.cartoes:
            coluna.addWidget(rotulo('Nenhum coordenador ativo.'))
        for nome in ('parados', 'encerrados'):
            coluna.addWidget(Gaveta(titulo_grupo(nome, grupos), [self.linha_gaveta(c, nome == 'parados')
                                                                 for c in grupos[nome]]))
        coluna.addStretch()
        rolagem.setWidget(conteudo)
        self.raiz.addWidget(rolagem, 1)
        if self.cartoes:
            self.selecionar(self.cartoes[0])

    def linha_gaveta(self, c, com_retomar):
        quadro = QFrame()
        quadro.setObjectName('linha_gaveta')
        layout = QHBoxLayout(quadro)
        layout.setContentsMargins(8, 6, 8, 6)
        _, ficha, glifo, texto = situacao(c, self.agora)
        resumo = Elidido()
        resumo.definir(f'{glifo} {nome_projeto(c)} · {provedor(c)} · {texto} · {quando(c, self.agora)}')
        resumo.setStyleSheet(f'color: {self.cor(ficha)};')
        layout.addWidget(resumo, 1)
        if com_retomar and estado_coordenador(c) == 'retomada':
            layout.addWidget(botao_exibicao('Retomar'))
        return quadro

    def selecionar(self, escolhido):
        for cartao in self.cartoes:
            cartao.setProperty('selecionado', cartao is escolhido)
            cartao.marca.setVisible(cartao is escolhido)
            cartao.style().unpolish(cartao)
            cartao.style().polish(cartao)


# Execução --------------------------------------------------------------------

PROPOSTAS = {'a': PreviaA, 'b': PreviaB}
MODOS = {'claro': 'light', 'escuro': 'dark'}


def neutralizar_entrada():
    """Impede que o Qt carregue o método de entrada (fcitx, ibus) e use o barramento de sessão.

    O plugin do fcitx grava a própria configuração em XDG_CONFIG_HOME; a caixa de
    mensagem da prévia é só de exibição e não precisa dele.
    """
    for variavel in ('QT_IM_MODULE', 'XMODIFIERS', 'GTK_IM_MODULE'):
        os.environ.pop(variavel, None)
    os.environ['DBUS_SESSION_BUS_ADDRESS'] = 'unix:path=/inexistente'


def criar_app():
    if QApplication.instance() is None:
        neutralizar_entrada()
    return QApplication.instance() or QApplication(sys.argv[:1])


def montar(proposta, tema, tamanho, lista, agora):
    """Janela da prévia, ainda sem exibir. `lista` já passou por ler_coordenadores."""
    return PROPOSTAS[proposta](agrupar(lista, agora), agora, MODOS[tema], tamanho)


def exibir(janela, app):
    janela.show()
    for _ in range(3):
        app.processEvents()
    foco = app.focusWidget()
    if foco is not None:
        foco.clearFocus()
    app.processEvents()


def recusar_captura(caminho):
    """Motivo para recusar o destino da captura, ou None."""
    alvo = Path(caminho)
    if alvo.suffix != '.png':
        return 'A captura precisa terminar em .png.'
    try:
        os.lstat(alvo)
    except FileNotFoundError:
        pass
    except OSError as erro:
        return f'Não foi possível conferir {alvo}: {erro.strerror or erro}.'
    else:
        return f'{alvo} já existe ou é um link simbólico. A prévia não sobrescreve nem segue links.'
    if not alvo.parent.is_dir():
        return f'A pasta {alvo.parent} não existe.'
    return None


def gravar_png(janela, caminho, largura, altura):
    """Grava a janela em PNG de largura x altura, com criação exclusiva e sem seguir link simbólico.

    Com escala do Qt maior que 1 (QT_SCALE_FACTOR, tela de alta densidade), o grab() sai maior
    que a janela; a imagem volta ao tamanho pedido para a captura não variar de máquina.
    """
    imagem = janela.grab().toImage()
    if (imagem.width(), imagem.height()) != (largura, altura):
        imagem = imagem.scaled(largura, altura, Qt.AspectRatioMode.IgnoreAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
    imagem.setDevicePixelRatio(1.0)
    memoria = QBuffer()
    memoria.open(QIODevice.OpenModeFlag.WriteOnly)
    if not imagem.save(memoria, 'PNG'):
        raise OSError('o Qt não conseguiu gerar o PNG')
    dados = bytes(memoria.data())
    descritor = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(descritor, 'wb') as saida:
            saida.write(dados)
    except OSError:
        os.unlink(caminho)
        raise


def principal(argv=None):
    ap = argparse.ArgumentParser(description='Prévia comparativa da aba Coordenadores (só exibição).')
    ap.add_argument('--dados', metavar='ARQ', help='JSON de jangada-agentes --coordenadores-json (padrão: exemplo.json)')
    ap.add_argument('--proposta', choices=sorted(PROPOSTAS), default='a')
    ap.add_argument('--tema', choices=sorted(MODOS), default='escuro')
    ap.add_argument('--tamanho', choices=TAMANHOS, default=TAMANHOS[0])
    ap.add_argument('--captura', metavar='ARQ.png', help='grava a janela num PNG novo e sai')
    ap.add_argument('--agora', metavar='ISO8601', help='horário de referência, com fuso (padrão: agora)')
    args = ap.parse_args(argv)
    if args.agora:
        try:
            agora = datetime.fromisoformat(args.agora)
        except ValueError:
            agora = None
        if agora is None or agora.tzinfo is None:
            sys.exit('previa: --agora precisa de data e hora ISO 8601 com fuso, como 2026-12-02T10:00:00-03:00.')
    else:
        agora = datetime.now().astimezone()
    if args.captura:
        motivo = recusar_captura(args.captura)
        if motivo:
            sys.exit('previa: ' + motivo)
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    caminho = args.dados or str(PASTA / 'exemplo.json')
    try:
        lista = ler_arquivo(caminho)
    except ValueError as erro:
        sys.exit(f'previa: dados inválidos em {caminho}. {erro}')
    app = criar_app()
    janela = montar(args.proposta, args.tema, args.tamanho, lista, agora)
    exibir(janela, app)
    if not args.captura:
        return app.exec()
    pedido = tuple(int(n) for n in args.tamanho.split('x'))
    if (janela.width(), janela.height()) != pedido:
        sys.exit(f'previa: a janela não coube em {args.tamanho}: ficou {janela.width()}x{janela.height()}.')
    try:
        gravar_png(janela, args.captura, *pedido)
    except OSError as erro:
        sys.exit(f'previa: não foi possível gravar {args.captura}: {getattr(erro, "strerror", None) or erro}.')
    return 0


if __name__ == '__main__':
    sys.exit(principal())
