"""Reprodutores MPRIS do barramento de sessão: quais existem, estado e comandos.

Toda chamada é assíncrona, com prazo de 500 ms. Os reprodutores são tratados
pelo nome único da conexão, que já se conhece: usar o nome público faria o Qt
perguntar o dono de forma síncrona a cada assinatura.
"""
import math
import re
import time

from PyQt6.QtCore import QObject, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import (QDBusMessage, QDBusPendingCallWatcher, QDBusPendingReply,
                          QDBusVariant)

from dados import Estado, aplicar, programa, tempo, texto

PRAZO = 500
INTERVALO = 1.0
TENTATIVAS = 5
PREFIXO = 'org.mpris.MediaPlayer2.'
CAMINHO = '/org/mpris/MediaPlayer2'
RAIZ = 'org.mpris.MediaPlayer2'
IFACE = RAIZ + '.Player'
PROPRIEDADES = 'org.freedesktop.DBus.Properties'
DBUS = 'org.freedesktop.DBus'
# O playerctld repete outro reprodutor da lista; contá-lo duplicaria a música.
IGNORADOS = (PREFIXO + 'playerctld',)


def do_qobine(nome):
    return 'qobine' in nome[len(PREFIXO):].lower()


def sem_instancia(nome):
    """Nome MPRIS sem o prefixo e sem o número da instância."""
    return re.sub(r'\.instance[\w-]*$', '', nome[len(PREFIXO):])


def escolher(candidatos, atual=None):
    """Nome do reprodutor a mostrar, entre trios (nome, está tocando, tem faixa).

    Ordem: qobine com faixa, o que toca, um com faixa, o primeiro. No empate
    fica o atual: sem isso, pausar pela janela faria ela pular para outro.
    """
    com_faixa = [nome for nome, _, tem in candidatos if tem]
    preferidos = [nome for nome in com_faixa if do_qobine(nome)]
    tocando = [nome for nome, toca, _ in candidatos if toca]
    for grupo in (preferidos, tocando, com_faixa, [nome for nome, _, _ in candidatos]):
        if grupo:
            return atual if atual in grupo else grupo[0]
    return None


def nomes_do_programa(nome, entrada):
    """Como o programa pode se chamar no PipeWire, pelo nome MPRIS e pelo DesktopEntry."""
    return {n for n in (nome[len(PREFIXO):], sem_instancia(nome), texto(entrada)) if n}


def chamar(barramento, pai, destino, caminho, interface, metodo, argumentos=(), retorno=None):
    """Chamada assíncrona; retorno recebe os argumentos da resposta ou None."""
    mensagem = QDBusMessage.createMethodCall(destino, caminho, interface, metodo)
    mensagem.setAutoStartService(False)
    mensagem.setArguments(list(argumentos))
    vigia = QDBusPendingCallWatcher(barramento.asyncCall(mensagem, PRAZO), pai)

    def terminou(chamada):
        resposta = QDBusPendingReply(chamada)
        argumentos_da_resposta = None if resposta.isError() else resposta.reply().arguments()
        chamada.deleteLater()
        if retorno is not None:
            retorno(argumentos_da_resposta)

    vigia.finished.connect(terminou)


class Reprodutor(QObject):
    mudou = pyqtSignal()

    def __init__(self, barramento, nome, dono, pai):
        super().__init__(pai)
        self.nome = nome
        self.dono = dono
        self.estado = Estado()
        self.pronto = False
        self._barramento = barramento
        self._visivel = False
        self._acompanhar = False
        self._completa = True
        self._em_curso = False
        self._encerrado = False
        self._tentativas = 0
        self._ultima = -math.inf
        self._volume_pedido = None
        self._volume_em_curso = False
        self._identidade = None
        self.programa = None
        self._pedidos_do_programa = 0
        self._pedindo_programa = False
        self._relogio = QTimer(self, singleShot=True, timerType=Qt.TimerType.PreciseTimer)
        self._relogio.timeout.connect(self._consultar)
        barramento.connect(dono, CAMINHO, PROPRIEDADES, 'PropertiesChanged', self._recebeu)
        # O MPRIS não anuncia a posição por PropertiesChanged, só por Seeked.
        barramento.connect(dono, CAMINHO, IFACE, 'Seeked', self._buscou)

    def encerrar(self):
        self._encerrado = True
        self._relogio.stop()
        self._barramento.disconnect(self.dono, CAMINHO, PROPRIEDADES, 'PropertiesChanged', self._recebeu)
        self._barramento.disconnect(self.dono, CAMINHO, IFACE, 'Seeked', self._buscou)
        self.deleteLater()

    def definir_visivel(self, visivel):
        self._visivel = visivel
        if visivel:
            self._completa = True
            self._tentativas = 0
            self._agendar()
        else:
            self._relogio.stop()

    def acompanhar(self, ligado):
        """Só o reprodutor na tela tem a posição consultada."""
        if ligado != self._acompanhar:
            self._acompanhar = ligado
            self._agendar()

    def identificar(self, retorno):
        """Entrega o PID do dono, ou None, e os nomes do programa."""
        def com_pid(resposta):
            pid = resposta[0] if resposta and isinstance(resposta[0], int) and resposta[0] > 0 else None
            self._chamar('Get', (RAIZ, 'DesktopEntry'), lambda r: pronto(pid, r))

        def pronto(pid, resposta):
            self._identidade = pid, nomes_do_programa(self.nome, resposta[0] if resposta else '')
            if not self._encerrado:
                retorno(*self._identidade)

        if self._identidade:
            retorno(*self._identidade)
        else:
            chamar(self._barramento, self, DBUS, '/org/freedesktop/DBus', DBUS,
                   'GetConnectionUnixProcessID', (self.dono,), com_pid)

    def conhecer(self):
        """Pede o programa uma vez, com a janela à vista; se falhar, tenta de novo depois."""
        if (self.programa is None and self._visivel and self.pronto and not self._pedindo_programa
                and self._pedidos_do_programa < TENTATIVAS):
            self._pedindo_programa = True
            self._pedidos_do_programa += 1
            self.consultar_programa(lambda _: None)

    def consultar_programa(self, retorno):
        """Entrega o programa como está agora; sem resposta, o último conhecido."""
        def chegou(resposta):
            self._pedindo_programa = False
            if self._encerrado:
                return
            if resposta and isinstance(resposta[0], dict):
                novo = programa(resposta[0], texto(sem_instancia(self.nome)))
                if novo != self.programa:
                    self.programa = novo
                    self.mudou.emit()
            if self.programa is not None:
                retorno(self.programa)

        self._chamar('GetAll', (RAIZ,), chegou)

    # Consultas: um relógio só para as completas e as de posição, para que a
    # posição nunca seja pedida mais de uma vez por segundo.

    def _agendar(self):
        falta = self._completa or (self._acompanhar and self.pronto and self.estado.tocando)
        if self._encerrado or not self._visivel or self._em_curso or not falta:
            self._relogio.stop()
            return
        if not self._relogio.isActive():
            espera = max(0.0, self._ultima + INTERVALO - time.monotonic())
            self._relogio.start(math.ceil(espera * 1000))

    def _consultar(self):
        self._ultima = time.monotonic()
        self._em_curso = True
        if self._completa:
            self._completa = False
            self._chamar('GetAll', (IFACE,), self._chegou_tudo)
        else:
            faixa = self.estado.faixa
            self._chamar('Get', (IFACE, 'Position'), lambda r: self._chegou_posicao(faixa, r))

    def _chamar(self, metodo, argumentos, retorno):
        chamar(self._barramento, self, self.dono, CAMINHO, PROPRIEDADES, metodo, argumentos, retorno)

    def _chegou_tudo(self, resposta):
        self._em_curso = False
        if self._encerrado:
            return
        if resposta and isinstance(resposta[0], dict):
            self._tentativas = 0
            self.pronto = True
            self._trocar(aplicar(Estado(), resposta[0]))
        else:
            # O nome aparece no barramento antes de o reprodutor atender.
            self._tentativas += 1
            self._completa = self._completa or self._tentativas < TENTATIVAS
        self._agendar()

    def _chegou_posicao(self, faixa, resposta):
        self._em_curso = False
        if self._encerrado:
            return
        if resposta and faixa == self.estado.faixa:
            self._trocar(aplicar(self.estado, {'Position': resposta[0]}))
        self._agendar()

    @pyqtSlot(QDBusMessage)
    def _recebeu(self, mensagem):
        argumentos = mensagem.arguments()
        if self._encerrado or len(argumentos) != 3 or argumentos[0] != IFACE:
            return
        if not self.pronto or argumentos[2]:
            self._completa = True
            self._tentativas = 0
        self._trocar(aplicar(self.estado, argumentos[1]))
        self._agendar()

    @pyqtSlot(QDBusMessage)
    def _buscou(self, mensagem):
        argumentos = mensagem.arguments()
        if self._encerrado or not self.pronto or len(argumentos) != 1 or tempo(argumentos[0]) is None:
            return
        self._trocar(aplicar(self.estado, {'Position': argumentos[0]}))

    def _trocar(self, estado):
        self.estado = estado
        self.mudou.emit()

    # Comandos

    def comandar(self, metodo):
        chamar(self._barramento, self, self.dono, CAMINHO, IFACE, metodo)

    def levantar(self):
        if not self._encerrado:
            chamar(self._barramento, self, self.dono, CAMINHO, RAIZ, 'Raise')

    @property
    def ajustando_volume(self):
        return self._volume_em_curso

    def definir_volume(self, valor):
        """Um pedido por vez; durante o arrasto só o último valor é enviado."""
        self._volume_pedido = min(1.0, max(0.0, float(valor)))
        if not self._volume_em_curso:
            self._enviar_volume()

    def _enviar_volume(self):
        valor, self._volume_pedido = self._volume_pedido, None
        self._volume_em_curso = True
        self._chamar('Set', (IFACE, 'Volume', QDBusVariant(valor)),
                     lambda resposta: self._volume_respondido(valor, resposta))

    def _volume_respondido(self, valor, resposta):
        self._volume_em_curso = False
        if self._encerrado:
            return
        if self._volume_pedido is not None:
            self._enviar_volume()
        elif resposta is not None:
            self._trocar(aplicar(self.estado, {'Volume': valor}))
        else:
            self.mudou.emit()


class Monitor(QObject):
    """Acompanha a entrada e a saída dos reprodutores e mantém o escolhido."""

    mudou = pyqtSignal()

    def __init__(self, barramento, pai=None, posicao=True):
        """Sem a posição, não há consulta periódica: só os avisos dos reprodutores."""
        super().__init__(pai)
        self._barramento = barramento
        self._posicao = posicao
        self._visivel = False
        self._reprodutores = {}
        self._guia = None
        self.atual = None
        # Antes da lista, para não perder quem entrar no meio.
        barramento.connect(DBUS, '/org/freedesktop/DBus', DBUS, 'NameOwnerChanged', self._dono_mudou)
        self._perguntar('ListNames', (), self._chegou_lista)

    def tem_qobine(self):
        return any(map(do_qobine, self._reprodutores))

    def definir_visivel(self, visivel):
        self._visivel = visivel
        for reprodutor in self._reprodutores.values():
            reprodutor.definir_visivel(visivel)

    def seguir(self, nome):
        """Mostra o reprodutor dado, enquanto ele for conhecido; None volta à própria escolha."""
        self._guia = nome
        self._escolher()

    def _perguntar(self, metodo, argumentos, retorno):
        chamar(self._barramento, self, DBUS, '/org/freedesktop/DBus', DBUS, metodo, argumentos, retorno)

    def _chegou_lista(self, resposta):
        nomes = resposta[0] if resposta and isinstance(resposta[0], list) else []
        for nome in sorted(n for n in nomes if self._interessa(n)):
            self._perguntar('GetNameOwner', (nome,), lambda r, nome=nome: self._chegou_dono(nome, r))

    def _chegou_dono(self, nome, resposta):
        if resposta and nome not in self._reprodutores:
            self._entrar(nome, resposta[0])

    @staticmethod
    def _interessa(nome):
        return isinstance(nome, str) and nome.startswith(PREFIXO) and nome not in IGNORADOS

    @pyqtSlot(QDBusMessage)
    def _dono_mudou(self, mensagem):
        argumentos = mensagem.arguments()
        if len(argumentos) != 3 or not self._interessa(argumentos[0]):
            return
        nome, _, novo = argumentos
        antigo = self._reprodutores.pop(nome, None)
        if antigo is not None:
            antigo.encerrar()
        if novo:
            self._entrar(nome, novo)
        self._escolher()

    def _entrar(self, nome, dono):
        reprodutor = Reprodutor(self._barramento, nome, dono, self)
        self._reprodutores[nome] = reprodutor
        reprodutor.mudou.connect(self._escolher)
        if self._visivel:
            reprodutor.definir_visivel(True)

    def _escolher(self):
        candidatos = [(r.nome, r.estado.tocando, not r.estado.sem_faixa)
                      for r in self._reprodutores.values() if r.pronto]
        if any(nome == self._guia for nome, _, _ in candidatos):
            nome = self._guia
        else:
            nome = escolher(candidatos, self.atual.nome if self.atual else None)
        self.atual = self._reprodutores.get(nome)
        for reprodutor in self._reprodutores.values():
            reprodutor.acompanhar(self._posicao and reprodutor is self.atual)
        self.mudou.emit()
