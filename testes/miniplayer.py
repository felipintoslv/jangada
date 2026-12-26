#!/usr/bin/env python3
"""Testa o miniplayer sem tela, sem rede e fora do barramento da sessão em uso.

A primeira parte cobre limpeza dos dados, escolha do reprodutor, cores e busca
da capa. A segunda roda dentro de `dbus-run-session`, com reprodutores MPRIS
falsos. Sem esse programa ela sai como "pulado"; com `dbus-run-session` em
JANGADA_TESTES_EXIGIR, a falta reprova.
"""
import hashlib
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.dont_write_bytecode = True
repo = Path(__file__).resolve().parents[1]
pasta = repo / 'menus/miniplayer'
sys.path.insert(0, str(pasta))
BARRAMENTO = '--barramento' in sys.argv
if not BARRAMENTO:
    # O endereço da sessão em uso não chega a nenhum código deste teste.
    os.environ.pop('DBUS_SESSION_BUS_ADDRESS', None)
try:
    import PyQt6  # noqa: F401
except ImportError:
    print('PyQt6 ausente; testes do miniplayer ignorados')
    sys.exit(1 if os.environ.get('CI') else 0)
from PyQt6.QtCore import (QBuffer, QByteArray, QIODevice, QMetaType, QObject, QPoint, QPointF, Qt,  # noqa: E402
                          pyqtClassInfo, pyqtSignal, pyqtSlot)
from PyQt6.QtDBus import (QDBusAbstractAdaptor, QDBusArgument, QDBusConnection,  # noqa: E402
                          QDBusMessage, QDBusObjectPath, QDBusVariant)
from PyQt6.QtGui import QColor, QImage, QTextDocument, QWheelEvent  # noqa: E402
from PyQt6.QtNetwork import QNetworkReply, QNetworkRequest  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel, QWidget  # noqa: E402

import capa  # noqa: E402
import dados  # noqa: E402
import janela as modulo  # noqa: E402
import mpris  # noqa: E402
import pecas  # noqa: E402

falhas = 0
P = mpris.PREFIXO
CAPA_A = 'https://static.qobuz.com/images/covers/a_600.jpg'
CAPA_B = 'https://i.scdn.co/image/b'


def conferir(descricao, condicao):
    global falhas
    print(('ok    ' if condicao else 'FALHA ') + descricao, flush=True)
    falhas += not condicao


def esperar(condicao, prazo=5000):
    limite = time.monotonic() + prazo / 1000
    while not condicao():
        if time.monotonic() > limite:
            return False
        QTest.qWait(10)
    return True


def imagem(largura, altura, formato='PNG', cor='#c03030'):
    figura = QImage(largura, altura, QImage.Format.Format_RGB32)
    figura.fill(QColor(cor))
    memoria = QBuffer()
    memoria.open(QIODevice.OpenModeFlag.WriteOnly)
    figura.save(memoria, formato)
    return bytes(memoria.data())


def retrato(*raizes):
    """Caminho, tamanho, data e resumo de tudo o que há nas pastas."""
    itens = {}
    for raiz in raizes:
        for item in sorted(raiz.rglob('*')):
            info = item.lstat()
            resumo = hashlib.sha256(item.read_bytes()).hexdigest() if item.is_file() else ''
            itens[str(item)] = (info.st_size, info.st_mtime_ns, resumo)
    return itens


class RespostaFalsa(QObject):
    readyRead = pyqtSignal()
    finished = pyqtSignal()

    def __init__(self, pedido):
        super().__init__()
        self.pedido = pedido
        self.status = 200
        self.erro = QNetworkReply.NetworkError.NoError
        self.pendente = b''
        self.abortada = False

    def attribute(self, _nome):
        return self.status

    def error(self):
        return self.erro

    def bytesAvailable(self):
        return len(self.pendente)

    def setReadBufferSize(self, _tamanho):
        pass

    def read(self, maximo):
        saida, self.pendente = self.pendente[:maximo], self.pendente[maximo:]
        return saida

    def abort(self):
        self.abortada = True
        self.finished.emit()

    def deleteLater(self):
        pass

    def entregar(self, conteudo, fim=True):
        self.pendente += conteudo
        self.readyRead.emit()
        if fim:
            self.finished.emit()


class GerenteFalso:
    def __init__(self):
        self.pedidos = []

    def get(self, pedido):
        self.pedidos.append(RespostaFalsa(pedido))
        return self.pedidos[-1]


# Parte 1: sem D-Bus.

def testar_dados():
    limpa = dados.faixa({'xesam:title': 'a\x00b\u202e\nc', 'xesam:artist': ['x', 3, 'y'],
                         'xesam:album': 'z' * 5000, 'mpris:length': 61_000_000})
    conferir('texto perde controle, direção e quebra de linha', limpa.titulo == 'a b c')
    conferir('artista de tipo errado sai da lista', limpa.artista == 'x, y')
    conferir('campo cortado em 300 caracteres', len(limpa.album) == 300)
    conferir('lista longa de artistas cortada em 300', len(dados.artistas(['k' * 90] * 5000)) == 300)
    conferir('duração em segundos', limpa.duracao == 61)
    conferir('endereço longo é recusado, não cortado',
             dados.faixa({'mpris:artUrl': 'https://i.scdn.co/' + 'a' * 400}).capa == '')
    for ruim in (None, 7, 'x', [], {'xesam:title': 9, 'xesam:artist': {'a': 1}, 'xesam:album': [1],
                                    'mpris:length': 'longa', 'mpris:artUrl': 5, 'mpris:trackid': 1.5}):
        conferir(f'metadados ruins viram faixa vazia ({type(ruim).__name__})', dados.faixa(ruim) == dados.Faixa())
    for ruim in (-1, float('nan'), float('inf'), -float('inf'), '5', None, True, [5], 10 ** 400, 2 ** 63):
        conferir(f'tempo ignorado: {str(ruim)[:12]!r}', dados.tempo(ruim) is None)
    conferir('volume preso entre 0 e 1', (dados.volume(7), dados.volume(-3), dados.volume(0.4)) == (1.0, 0.0, 0.4))
    conferir('volume não finito ou de tipo errado é ignorado',
             [dados.volume(v) for v in (float('nan'), float('inf'), 'a', None, True)] == [None] * 5)
    cheio = dados.aplicar(dados.Estado(), {'Metadata': {'xesam:title': 'a'}, 'Position': 9_000_000, 'Volume': 0.5})
    trocada = dados.aplicar(cheio, {'Metadata': {'xesam:title': 'b'}})
    conferir('trocar de faixa zera a posição e mantém o volume', (trocada.posicao, trocada.volume) == (0.0, 0.5))
    conferir('propriedades que não são dicionário não mudam nada', dados.aplicar(cheio, ['x']) == cheio)
    falsos = dados.aplicar(cheio, {'CanControl': 1, 'CanGoNext': 'sim'})
    conferir('Can* só vale com verdadeiro de fato', not falsos.controla and not falsos.proxima)
    conferir('relógio', [dados.relogio(v) for v in (None, 5, 65, 3661)] == ['-:--', '0:05', '1:05', '1:01:01'])


def testar_sem_faixa():
    def estado(status, **metadados):
        return dados.aplicar(dados.Estado(), {'PlaybackStatus': status, 'Metadata': metadados,
                                              'CanControl': True, 'CanPlay': True})
    conferir('parado ou pausado sem dados: sem faixa',
             estado('Paused').sem_faixa and estado('Stopped').sem_faixa and not estado('Paused').pode_alternar)
    conferir('tocando sem dados: há faixa', not estado('Playing').sem_faixa)
    for campo, valor in (('xesam:title', 'a'), ('xesam:artist', ['a']), ('xesam:album', 'a'), ('mpris:length', 9)):
        conferir(f'pausado só com {campo}: há faixa',
                 not estado('Paused', **{campo: valor}).sem_faixa and estado('Paused', **{campo: valor}).pode_alternar)


def testar_escolha():
    q, a, b = P + 'Qobine.instance1', P + 'a', P + 'b'
    conferir('sem reprodutor, nada escolhido', mpris.escolher([]) is None)
    conferir('qobine com faixa vence mesmo pausado', mpris.escolher([(a, True, True), (q, False, True)], a) == q)
    conferir('qobine vazio perde para o que toca', mpris.escolher([(q, False, False), (a, True, True)], q) == a)
    conferir('qobine vazio perde para um com faixa', mpris.escolher([(q, False, False), (a, False, True)], q) == a)
    conferir('só vazios, o primeiro', mpris.escolher([(a, False, False), (q, False, False)]) == a)
    conferir('sem qobine, vence o que toca', mpris.escolher([(a, False, True), (b, True, True)], a) == b)
    conferir('nenhum tocando, o primeiro com faixa',
             mpris.escolher([(q, False, False), (a, False, True), (b, False, True)]) == a)
    conferir('no empate fica o atual', mpris.escolher([(a, False, True), (b, False, True)], b) == b)


def testar_trilho():
    claras = {'superficie': '#f7f3ee', 'texto': '#2a2320', 'texto_suave': '#5c5450'}
    crepusculo = {'superficie': '#300a24', 'texto': '#eadbc9', 'texto_suave': '#a3a8bd'}
    for nome, cores in (('padrão', dados.CORES_PADRAO), ('atual', crepusculo), ('claro', claras)):
        cor = pecas.cor_do_trilho(cores)
        base = pecas.mistura(cores['texto'], cores['superficie'], 0.4)
        conferir(f'trilho com 3:1 ou mais, tema {nome}', pecas.contraste(cor, cores['superficie']) >= 3
                 and pecas.contraste(cor, cores['superficie']) >= pecas.contraste(base, cores['superficie']))
    conferir('contraste de preto e branco', round(pecas.contraste('#000000', '#ffffff'), 2) == 21)

def testar_cores(tmp):
    arquivo = tmp / 'config/jangada/waybar/cores.css'
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.unlink(missing_ok=True)
    conferir('sem arquivo, cores padrão', dados.carregar_cores() == dados.CORES_PADRAO)
    arquivo.write_text('@define-color texto #ABCDEF;\n@define-color superficie #fff;\n'
                       '@define-color primaria #112233aa;\n@define-color texto_suave red;\n'
                       '@define-color texto_primario #000000; } * { color: red\n@define-color outra #111111;\n')
    cores = dados.carregar_cores()
    conferir('cor #rrggbb aceita', cores['texto'] == '#ABCDEF' and cores['texto_primario'] == '#000000')
    conferir('outros formatos usam o padrão', all(cores[n] == dados.CORES_PADRAO[n]
                                                 for n in ('superficie', 'primaria', 'texto_suave')))
    conferir('nome desconhecido não entra', set(cores) == set(dados.CORES_PADRAO))
    arquivo.write_bytes(b'\xff\xfe\x00lixo')
    conferir('arquivo ilegível como texto usa o padrão', dados.carregar_cores() == dados.CORES_PADRAO)
    arquivo.unlink()
    os.mkfifo(arquivo)
    signal.alarm(5)
    conferir('FIFO no lugar do arquivo não trava', dados.carregar_cores() == dados.CORES_PADRAO)
    signal.alarm(0)
    arquivo.unlink()


def testar_capa():
    for bom in (CAPA_A, CAPA_B, 'https://i.scdn.co:443/image/x'):
        conferir(f'capa aceita: {bom}', capa.endereco_permitido(bom) is not None)
    for ruim in ('http://i.scdn.co/a', 'file:///etc/passwd', 'data:image/png;base64,AA', '', None,
                 'https://i.scdn.co.exemplo.com/a', 'https://x.i.scdn.co/a', 'https://i.scdn.co./a',
                 'https://eu@i.scdn.co/a', 'https://eu:x@i.scdn.co/a', 'https://@i.scdn.co/a',
                 'https://i.scdn.co:8443/a', 'https://i.scdn.co:80/a', 'https://127.0.0.1/a',
                 'https://i.scdn.co\\@exemplo.com/a', 'https://i.scdn.co/a b', 'https://i.scdn.co/a\n',
                 'https://exemplo.com/https://i.scdn.co/a', 'https://i.scdn.co'):
        conferir(f'capa recusada: {ruim!r}', capa.endereco_permitido(ruim) is None)

    gerente = GerenteFalso()
    busca = capa.BuscaCapa(gerente=gerente)
    recebidas = []
    busca.pronta.connect(lambda endereco, figura: recebidas.append((endereco, figura)))
    conferir('endereço recusado não gera pedido', not busca.pedir('http://i.scdn.co/a') and not gerente.pedidos)

    busca.pedir(CAPA_A)
    pedido = gerente.pedidos[-1].pedido
    conferir('pedido não segue redirecionamento',
             pedido.attribute(QNetworkRequest.Attribute.RedirectPolicyAttribute)
             in (QNetworkRequest.RedirectPolicy.ManualRedirectPolicy,
                 QNetworkRequest.RedirectPolicy.ManualRedirectPolicy.value))
    conferir('prazo total de 10 segundos', busca._prazo.isActive() and busca._prazo.interval() == 10000)
    gerente.pedidos[-1].entregar(imagem(600, 300, 'JPEG'))
    conferir('capa entregue e reduzida, com a proporção', len(recebidas) == 1 and recebidas[0][0] == CAPA_A
             and (recebidas[0][1].width(), recebidas[0][1].height()) == (384, 192))
    conferir('prazo parado depois da entrega', not busca._prazo.isActive())

    def recusada(descricao, preparar):
        antes = len(recebidas)
        busca.pedir(CAPA_A)
        preparar(gerente.pedidos[-1])
        conferir(descricao, len(recebidas) == antes and busca._resposta is None and not busca._conteudo)

    def com_status(status):
        def preparar(resposta):
            resposta.status = status
            resposta.entregar(imagem(10, 10))
        return preparar

    def com_erro(resposta):
        resposta.erro = QNetworkReply.NetworkError.SslHandshakeFailedError
        resposta.finished.emit()

    def grande(resposta):
        for _ in range(6):
            resposta.entregar(b'\x89PNG\r\n\x1a\n' + b'0' * 1024 * 1024, fim=False)
        conferir('leitura interrompida ao passar de 5 MB', resposta.abortada)

    recusada('redirecionamento recusado', com_status(302))
    recusada('erro do servidor recusado', com_status(404))
    recusada('erro de TLS recusado', com_erro)
    recusada('corpo acima de 5 MB recusado', grande)
    recusada('SVG recusado', lambda r: r.entregar(b'<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>'))
    recusada('conteúdo truncado sem tamanho recusado', lambda r: r.entregar(b'\x89PNG\r\n\x1a\nxx'))
    recusada('lado acima de 3000 pixels recusado', lambda r: r.entregar(imagem(3001, 1)))
    recusada('prazo esgotado abandona o pedido', lambda r: busca._prazo.timeout.emit())
    conferir('lado de 3000 pixels aceito', not capa.decodificar(imagem(3000, 1)).isNull())

    recebidas.clear()
    busca.pedir(CAPA_A)
    atrasada = gerente.pedidos[-1]
    busca.pedir(CAPA_B)
    conferir('pedido novo aborta o anterior', atrasada.abortada)
    atrasada.entregar(imagem(10, 10))
    conferir('resposta atrasada é descartada', not recebidas)
    gerente.pedidos[-1].entregar(imagem(10, 10))
    conferir('só a capa atual chega', [e for e, _ in recebidas] == [CAPA_B])


REGRAS = r"""
local gancho
local function janela(classe, ordem, extra)
  local w = { class = classe, focus_history_id = ordem, mapped = true, hidden = false }
  for k, v in pairs(extra or {}) do w[k] = v end
  return w
end
local function area(...)
  local lista = { ... }
  return { last_window = lista[1], get_windows = function() return lista end }
end
local MINI = janela("org.jangada.miniplayer", 0)
local A, B = janela("terminal", 2), janela("terminal", 1)
local ativa, focos = nil, {}
j = { opcional = function() end }
hl = {
  window_rule = function() end,
  on = function(evento, f) assert(evento == "workspace.active" and not gancho); gancho = f end,
  get_active_window = function() return ativa end,
  dispatch = function(d) table.insert(focos, d.window) end,
  dsp = { focus = function(t) return t end },
}
dofile(arg[1])
local function caso(nome, atual, ws, esperado)
  ativa, focos = atual, {}
  gancho(ws)
  local certo = focos[1] == esperado and #focos == (esperado and 1 or 0)
  print((certo and "certo " or "errado ") .. nome)
end
caso("miniplayer mais recente que o terminal", MINI, area(MINI, A), A)
caso("dois terminais, vence o mais recente", MINI, area(MINI, A, B), B)
caso("a ordem da lista não importa", MINI, area(B, A, MINI), B)
caso("área vazia", MINI, area(), nil)
caso("área só com o miniplayer", MINI, area(MINI), nil)
caso("janela oculta não recebe o foco", MINI, area(janela("x", 1, { hidden = true }), A), A)
caso("janela não mapeada não recebe o foco", MINI, area(janela("x", 1, { mapped = false }), A), A)
caso("só janela oculta", MINI, area(janela("x", 1, { hidden = true })), nil)
caso("sem histórico, a janela fica por último", MINI, area(janela("x", nil), janela("y", -1), A), A)
local solta = janela("x", nil)
caso("só janela sem histórico", MINI, area(solta, MINI), solta)
caso("lista ausente", MINI, { get_windows = function() end }, nil)
caso("não mexe com outra janela ativa", A, area(B, MINI), nil)
caso("nenhuma janela ativa", nil, area(A), nil)
caso("sem área", MINI, nil, nil)
"""


def testar_gancho(tmp):
    lua = shutil.which('lua5.4') or shutil.which('lua')
    if not lua:
        print('pulado: lua ausente; faltou o gancho de foco do Hyprland')
        return
    (tmp / 'gancho.lua').write_text(REGRAS)
    saida = subprocess.run([lua, str(tmp / 'gancho.lua'), str(repo / 'hyprland/regras.lua')],
                           capture_output=True, text=True, timeout=20)
    linhas = saida.stdout.splitlines()
    conferir('gancho de foco roda em todos os casos', saida.returncode == 0 and len(linhas) == REGRAS.count('\ncaso('))
    for linha in linhas:
        conferir('gancho de foco: ' + linha.split(' ', 1)[1], linha.startswith('certo '))


# Parte 2: dentro do dbus-run-session.

@pyqtClassInfo('D-Bus Interface', mpris.PROPRIEDADES)
class Propriedades(QDBusAbstractAdaptor):
    PropertiesChanged = pyqtSignal(str, 'QVariantMap', 'QStringList')

    def __init__(self, dono):
        super().__init__(dono)
        self.dono = dono

    @pyqtSlot(str, result='QVariantMap')
    def GetAll(self, _iface):
        self.dono.consultas.append(('GetAll', time.monotonic()))
        return self.dono.props

    @pyqtSlot(str, str, result=QDBusVariant)
    def Get(self, _iface, nome):
        self.dono.consultas.append((nome, time.monotonic()))
        return QDBusVariant(self.dono.props[nome])

    @pyqtSlot(str, str, QDBusVariant)
    def Set(self, _iface, nome, valor):
        self.dono.comandos.append((nome, valor.variant()))
        self.dono.mudar(**{nome: valor.variant()})


@pyqtClassInfo('D-Bus Interface', mpris.IFACE)
class Comandos(QDBusAbstractAdaptor):
    def __init__(self, dono):
        super().__init__(dono)
        self.dono = dono

    @pyqtSlot()
    def Next(self):
        self.dono.comandos.append('Next')

    @pyqtSlot()
    def Previous(self):
        self.dono.comandos.append('Previous')

    @pyqtSlot()
    def PlayPause(self):
        self.dono.comandos.append('PlayPause')
        self.dono.mudar(PlaybackStatus='Paused' if self.dono.props['PlaybackStatus'] == 'Playing' else 'Playing')


class ReprodutorFalso(QObject):
    """Reprodutor MPRIS numa conexão própria, para entrar e sair do barramento."""

    def __init__(self, nome, **props):
        super().__init__()
        self.nome = P + nome
        self.comandos, self.consultas = [], []
        self.props = {'PlaybackStatus': 'Playing', 'Metadata': {'xesam:title': nome}, 'Volume': 0.5,
                      'Position': 1_000_000, 'CanControl': True, 'CanGoNext': True, 'CanGoPrevious': True,
                      'CanPlay': True, 'CanPause': True, **props}
        self.propriedades, self._comandos = Propriedades(self), Comandos(self)
        self.conexao = QDBusConnection.connectToBus(QDBusConnection.BusType.SessionBus, nome)
        assert self.conexao.registerObject(mpris.CAMINHO, self)
        assert self.conexao.registerService(self.nome)

    def mudar(self, **props):
        self.props.update(props)
        self.propriedades.PropertiesChanged.emit(mpris.IFACE, props, [])

    def buscar(self, *argumentos):
        """Anuncia uma busca de posição, com os argumentos dados."""
        aviso = QDBusMessage.createSignal(mpris.CAMINHO, mpris.IFACE, 'Seeked')
        aviso.setArguments(list(argumentos))
        self.conexao.send(aviso)

    def sair(self):
        self.conexao.unregisterService(self.nome)
        QDBusConnection.disconnectFromBus(self.nome[len(P):])


def estrutura():
    valor = QDBusArgument()
    valor.beginStructure()
    valor.add(1, QMetaType.Type.Int.value)
    valor.add('x')
    valor.endStructure()
    return valor


def testar_janela(tmp):
    barramento = QDBusConnection.sessionBus()
    gerente = GerenteFalso()
    monitor = mpris.Monitor(barramento)
    janela = modulo.Miniplayer(monitor, capa.BuscaCapa(gerente=gerente))
    botoes = (janela.anterior, janela.alternar_musica, janela.proxima, janela.volume)

    def titulo():
        return janela.titulo.accessibleName()

    janela.show()
    QTest.qWait(200)
    conferir('sem reprodutor: "Nada tocando" e tudo desligado',
             titulo() == 'Nada tocando' and not any(b.isEnabled() for b in botoes))
    conferir('janela de 380 por 150', (janela.width(), janela.height()) == (380, 150))
    conferir('faixa da animação sem altura', janela.animacao.height() == 0)

    # Entrada, preferência e saída.
    parado = ReprodutorFalso('parado', PlaybackStatus='Paused')
    conferir('reprodutor que entra aparece', esperar(lambda: titulo() == 'parado'))
    conferir('botões ligados', all(b.isEnabled() for b in botoes))
    tocando = ReprodutorFalso('tocando')
    conferir('o que toca passa à frente', esperar(lambda: titulo() == 'tocando'))
    qobine = ReprodutorFalso('qobine.instance7', PlaybackStatus='Paused')
    conferir('qobine passa à frente mesmo pausado', esperar(lambda: titulo() == 'qobine.instance7'))
    qobine.sair()
    conferir('qobine sai, volta o que toca', esperar(lambda: titulo() == 'tocando'))
    segundo = mpris.Monitor(barramento)
    segundo.definir_visivel(True)
    conferir('reprodutores que já estavam são achados',
             esperar(lambda: segundo.atual is not None and segundo.atual.nome == tocando.nome))
    segundo.definir_visivel(False)

    # Os quatro comandos.
    for botao, comando in ((janela.anterior, 'Previous'), (janela.proxima, 'Next'),
                           (janela.alternar_musica, 'PlayPause')):
        QTest.mouseClick(botao, Qt.MouseButton.LeftButton)
        conferir(f'{comando} chega ao reprodutor', esperar(lambda: comando in tocando.comandos))
    conferir('pausado pela janela, o reprodutor continua na tela',
             esperar(lambda: janela.alternar_musica.accessibleName() == 'Tocar') and titulo() == 'tocando')
    janela.volume.setValue(80)
    conferir('volume chega ao reprodutor', esperar(lambda: ('Volume', 0.8) in tocando.comandos))
    conferir('nenhum comando foi ao outro reprodutor', not parado.comandos)
    tocando.mudar(Volume=0.3)
    conferir('volume mudado no reprodutor aparece', esperar(lambda: janela.volume.value() == 30))
    conferir('mostrar o volume não o reenvia', ('Volume', 0.3) not in tocando.comandos)
    tocando.mudar(Volume=9.0)
    conferir('volume acima de 1 fica em 100', esperar(lambda: janela.volume.value() == 100))
    tocando.mudar(CanGoNext=False)
    conferir('botão sem suporte fica desligado',
             esperar(lambda: not janela.proxima.isEnabled()) and janela.anterior.isEnabled())
    tocando.mudar(CanControl=False)
    conferir('sem CanControl, tudo desligado', esperar(lambda: not any(b.isEnabled() for b in botoes)))
    tocando.mudar(CanControl=True, CanGoNext=True)

    # Conteúdo hostil ou quebrado.
    tocando.mudar(Metadata={'xesam:title': '<b>oi</b> &amp; &x', 'xesam:artist': ['<img src=x>'],
                            'xesam:album': '<a href="http://x">y</a>'})
    conferir('marcação aparece literalmente', esperar(lambda: janela.titulo.text() == '<b>oi</b> &amp; &x')
             and janela.artista.text() == '<img src=x>')
    conferir('todo rótulo é texto puro',
             all(r.textFormat() == Qt.TextFormat.PlainText for r in janela.findChildren(QLabel)))
    tocando.mudar(Metadata={'xesam:title': 'W' * 1000})
    conferir('texto longo recebe reticências', esperar(lambda: janela.titulo.text().endswith('…'))
             and len(titulo()) == 300 and janela.width() == 380)
    tocando.mudar(PlaybackStatus='Playing', Metadata={'xesam:title': 5, 'xesam:artist': 7, 'xesam:album': estrutura(),
                            'mpris:length': 'x', 'mpris:artUrl': ['y']}, Position=-5, Volume='alto')
    conferir('metadados de tipo errado não derrubam a janela',
             esperar(lambda: titulo() == 'Faixa sem título') and janela.artista.text() == '')
    conferir('volume de tipo errado desliga o controle', not janela.volume.isEnabled())
    conferir('posição negativa e duração errada são ignoradas',
             (janela.decorrido.text(), janela.duracao.text(), janela.barra.value()) == ('-:--', '-:--', 0))
    tocando.mudar(Metadata={}, Volume=0.5)
    conferir('metadados ausentes', esperar(janela.volume.isEnabled) and titulo() == 'Faixa sem título')

    # Sem faixa no outro, para que ele não passe à frente do que fica vazio.
    parado.mudar(Metadata={})
    for status in ('Stopped', 'Paused'):
        tocando.mudar(PlaybackStatus=status, Metadata={'xesam:title': status})
        esperar(lambda: titulo() == status)
        tocando.mudar(Metadata={})
        conferir(f'{status} e sem faixa: "Nada tocando", só o volume ligado',
                 esperar(lambda: titulo() == 'Nada tocando')
                 and [b.isEnabled() for b in botoes] == [False, False, False, True])

    # O que o qobine 2026.12.03 publica aberto, sem música escolhida.
    tocando.mudar(PlaybackStatus='Playing', Metadata={'xesam:title': 'do outro'})
    esperar(lambda: titulo() == 'do outro')
    vazio = ReprodutorFalso('io.github.sofusa.qobine', PlaybackStatus='Paused', Metadata={}, Position=0,
                            Volume=1.0, CanControl=True, CanPlay=True, CanPause=True, CanGoPrevious=True,
                            CanGoNext=False)
    esperar(lambda: vazio.consultas)
    QTest.qWait(200)
    conferir('qobine vazio com outro tocando mostra o outro', titulo() == 'do outro')
    tocando.mudar(PlaybackStatus='Paused')
    esperar(lambda: janela.alternar_musica.accessibleName() == 'Tocar')
    conferir('pausar o outro não passa ao qobine vazio', titulo() == 'do outro')
    vazio.mudar(PlaybackStatus='Paused', CanGoNext=True, Metadata={'xesam:title': 'escolhida'})
    conferir('qobine que ganha faixa passa à frente',
             esperar(lambda: titulo() == 'escolhida') and all(b.isEnabled() for b in botoes))
    altura = janela.barra.mapTo(janela, QPoint()).y()
    tocando.mudar(Metadata={})
    parado.mudar(Metadata={})
    vazio.mudar(CanGoNext=False, Metadata={})
    conferir('qobine sem música: "Nada tocando", só o volume ligado',
             esperar(lambda: titulo() == 'Nada tocando') and janela.monitor.atual.nome == vazio.nome
             and [b.isEnabled() for b in botoes] == [False, False, False, True] and janela.volume.value() == 100)
    QTest.qWait(50)
    conferir('sem faixa: convite, tempos invisíveis e barra na mesma altura',
             janela.artista.text() == 'Escolha uma música' and not janela.decorrido.isVisible()
             and not janela.duracao.isVisible() and janela.barra.mapTo(janela, QPoint()).y() == altura)
    vazio.sair()
    parado.mudar(Metadata={'xesam:title': 'parado'})
    tocando.mudar(PlaybackStatus='Playing', Metadata={'xesam:title': 't'})
    esperar(lambda: janela.monitor.atual is not None and janela.monitor.atual.nome == tocando.nome)

    # Posição.
    tocando.mudar(PlaybackStatus='Playing', Metadata={'xesam:title': 't', 'mpris:length': 100_000_000})
    tocando.props['Position'] = 25_000_000
    conferir('posição e duração na tela', esperar(lambda: janela.barra.value() == 250)
             and (janela.decorrido.text(), janela.duracao.text()) == ('0:25', '1:40'))
    tocando.mudar(Metadata={'xesam:title': 't', 'mpris:length': 350_000_000_000})
    esperar(lambda: janela.duracao.text() == '97:13:20')
    QTest.qWait(50)
    conferir('tempos cabem inteiros na janela', all(
        r.width() >= r.sizeHint().width()
        and r.mapTo(janela, r.rect().topRight()).x() <= janela.width() - modulo.MARGEM
        for r in (janela.decorrido, janela.duracao)))
    tocando.consultas.clear()
    QTest.qWait(3300)
    horas = [t for _, t in tocando.consultas]
    conferir('posição consultada no máximo uma vez por segundo',
             2 <= len(horas) <= 4 and all(b - a > 0.95 for a, b in zip(horas, horas[1:])))
    conferir('só o reprodutor na tela tem a posição consultada',
             not any(nome == 'Position' for nome, _ in parado.consultas))
    tocando.mudar(PlaybackStatus='Paused')
    esperar(lambda: janela.alternar_musica.accessibleName() == 'Tocar')
    QTest.qWait(100)
    tocando.consultas.clear()
    QTest.qWait(1500)
    conferir('pausado, a posição não é consultada', not tocando.consultas)

    def faixa_igual(numero):
        return {'mpris:trackid': QDBusObjectPath(f'/faixa/{numero}'), 'xesam:title': 'igual',
                'mpris:length': 100_000_000}
    tocando.mudar(Metadata=faixa_igual(1))
    esperar(lambda: titulo() == 'igual')
    tocando.consultas.clear()
    parado.consultas.clear()
    tocando.buscar(50_000_000)
    conferir('busca com a música pausada aparece', esperar(lambda: janela.decorrido.text() == '0:50')
             and janela.barra.value() == 500)
    for ruins in ((-5,), ('x',), (float('nan'),), (), (1, 2)):
        tocando.buscar(*ruins)
    parado.buscar(70_000_000)
    QTest.qWait(200)
    conferir('busca inválida ou de outro reprodutor não mexe na tela', janela.decorrido.text() == '0:50')
    conferir('busca não gera consulta', not tocando.consultas and not parado.consultas)
    tocando.mudar(Metadata=faixa_igual(2))
    conferir('faixa de mesmo título e outro identificador zera a posição',
             esperar(lambda: janela.decorrido.text() == '0:00')
             and janela.monitor.atual.estado.faixa.id == '/faixa/2')
    tocando.mudar(PlaybackStatus='Playing')
    janela.hide()
    QTest.qWait(100)
    tocando.consultas.clear()
    QTest.qWait(1500)
    conferir('escondido, nada é consultado', not tocando.consultas)

    # Capa.
    tocando.mudar(Metadata={'xesam:title': 'a', 'mpris:artUrl': CAPA_A})
    QTest.qWait(200)
    conferir('escondido, a capa não é buscada', not gerente.pedidos)
    janela.show()
    conferir('à vista, a capa é buscada', esperar(lambda: len(gerente.pedidos) == 1))
    atrasada = gerente.pedidos[0]
    tocando.mudar(Metadata={'xesam:title': 'b', 'mpris:artUrl': CAPA_B})
    conferir('faixa nova pede a capa nova', esperar(lambda: len(gerente.pedidos) == 2))
    atrasada.entregar(imagem(10, 10, cor='#ff0000'))
    janela._capa_pronta(CAPA_A, QImage(1, 1, QImage.Format.Format_RGB32))
    conferir('capa atrasada da faixa anterior é descartada', janela.capa.imagem is None)
    gerente.pedidos[1].entregar(imagem(10, 10, cor='#00ff00'))
    conferir('capa da faixa atual aparece', janela.capa.imagem is not None
             and janela.capa.imagem.pixelColor(5, 5) == QColor('#00ff00'))
    tocando.mudar(Metadata={'xesam:title': 'c', 'mpris:artUrl': 'file:///etc/passwd'})
    conferir('capa fora das regras dá lugar ao ícone',
             esperar(lambda: titulo() == 'c') and janela.capa.imagem is None and len(gerente.pedidos) == 2)

    # Cores relidas ao reaparecer.
    arquivo = tmp / 'config/jangada/waybar/cores.css'
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text('@define-color superficie #123456;\n')
    conferir('cores antigas enquanto a janela está à vista', '#123456' not in janela.styleSheet())
    janela.alternar()
    janela.alternar()
    conferir('cores relidas quando a janela reaparece', '#123456' in janela.styleSheet()
             and janela.grab().toImage().pixelColor(2, 2) == QColor('#123456'))

    tocando.sair()
    parado.sair()
    conferir('todos saem: "Nada tocando"', esperar(lambda: titulo() == 'Nada tocando')
             and not any(b.isEnabled() for b in botoes) and janela.capa.imagem is None)
    janela.hide()


def ativar(janela):
    janela.activateWindow()
    return esperar(janela.isActiveWindow)


def testar_teclado():
    """Foco, teclas, volume pelo mouse, dicas e largura da barra."""
    monitor = mpris.Monitor(QDBusConnection.sessionBus())
    janela = modulo.Miniplayer(monitor, capa.BuscaCapa(gerente=GerenteFalso()))
    falso = ReprodutorFalso('teclas', Metadata={'xesam:title': 't', 'mpris:length': 700_000_000})
    outra = QWidget()
    outra.show()
    janela.show()
    esperar(lambda: janela.titulo.accessibleName() == 't')

    def espaco():
        falso.comandos.clear()
        QTest.keyClick(janela.focusWidget() or janela, Qt.Key.Key_Space)
        QTest.qWait(150)
        return list(falso.comandos)

    def com_anel(botao):
        """Compara com o mesmo botão desenhado sem foco."""
        com = botao.grab().toImage()
        foco = janela.focusWidget()
        janela.setFocus()
        sem = botao.grab().toImage()
        foco.setFocus(Qt.FocusReason.TabFocusReason)
        return com != sem

    # Ativada de novo já com os botões ligados: é quando o Qt escolhe um foco.
    conferir('janela ativa', ativar(outra) and ativar(janela) and janela.anterior.isEnabled())
    conferir('ao ativar, o foco é neutro', janela.focusWidget() is janela)
    conferir('Espaço logo após ativar não envia comando', espaco() == [])
    QTest.mouseClick(janela.alternar_musica, Qt.MouseButton.LeftButton)
    esperar(lambda: falso.comandos)
    conferir('Espaço após um clique não envia comando', espaco() == [])
    QTest.keyClick(janela, Qt.Key.Key_Tab)
    conferir('Tab escolhe o primeiro botão, com anel', janela.anterior.hasFocus() and com_anel(janela.anterior))
    conferir('Espaço envia o comando do botão com anel', espaco() == ['Previous'])
    QTest.keyClick(janela.anterior, Qt.Key.Key_Tab)
    conferir('outro Tab, outro botão', janela.alternar_musica.hasFocus() and espaco() == ['PlayPause'])
    ativar(outra)
    conferir('em outra janela, o botão perde o foco', not janela.alternar_musica.hasFocus())
    ativar(janela)
    conferir('ao voltar, o botão escolhido tem o anel',
             janela.alternar_musica.hasFocus() and com_anel(janela.alternar_musica))
    falso.mudar(CanPlay=False, CanPause=False)
    esperar(lambda: not janela.alternar_musica.isEnabled())
    conferir('botão em foco que é desligado devolve o foco neutro',
             janela.focusWidget() is janela and espaco() == [])
    falso.mudar(CanPlay=True, CanPause=True)
    janela.proxima.setFocus(Qt.FocusReason.TabFocusReason)
    janela.alternar()
    janela.alternar()
    ativar(janela)
    conferir('ao reaparecer, o foco volta a ser neutro', janela.focusWidget() is janela and espaco() == [])

    # Volume.
    volume = janela.volume
    meio = volume.height() // 2
    esperar(volume.isEnabled)
    for parte in (0.9, 0.2):
        x = round(5 + (volume.width() - 10) * parte)
        falso.comandos.clear()
        QTest.mouseClick(volume, Qt.MouseButton.LeftButton, pos=QPoint(x, meio))
        conferir(f'clique no trilho vai a {parte:.0%}', abs(volume.value() - parte * 100) <= 2
                 and esperar(lambda: ('Volume', volume.value() / 100) in falso.comandos))
    esperar(lambda: not monitor.atual.ajustando_volume)
    falso.mudar(Volume=0.5)
    esperar(lambda: volume.value() == 50)
    centro = QPointF(volume.width() / 2, meio)
    for giro, valor in ((120, 55), (-120, 50)):
        QApplication.sendEvent(volume, QWheelEvent(
            centro, volume.mapToGlobal(centro), QPoint(), QPoint(0, giro), Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
        conferir(f'roda leva o volume a {valor}', volume.value() == valor)
    for tecla, valor in ((Qt.Key.Key_Right, 55), (Qt.Key.Key_Left, 50)):
        QTest.keyClick(volume, tecla)
        conferir(f'seta leva o volume a {valor}', volume.value() == valor)
    esperar(lambda: not monitor.atual.ajustando_volume)
    falso.mudar(Volume=0.6)
    conferir('dica do volume com o valor',
             esperar(lambda: volume.toolTip() == 'Volume do reprodutor: 60%'))
    falso.mudar(Volume='x')
    conferir('sem volume, dica sem valor', esperar(lambda: volume.toolTip() == 'Volume do reprodutor'))

    # Dica do texto cortado.
    recursos = []

    class Documento(QTextDocument):
        def loadResource(self, tipo, url):
            recursos.append(url.toString())
            return None

    hostil = '<b>oi</b> &amp; "x" <img src=file:///etc/passwd> ' + 'fim ' * 20
    falso.mudar(Metadata={'xesam:title': hostil, 'xesam:artist': ['a & b']})
    esperar(lambda: janela.artista.text() == 'a & b')
    dica = janela.titulo.toolTip()
    documento = Documento()
    documento.setHtml(dica)
    documento.setTextWidth(200)
    conferir('dica mostra o texto inteiro, com a marcação literal', Qt.mightBeRichText(dica)
             and documento.toPlainText() == hostil.strip())
    conferir('dica não carrega recurso', not recursos and '<img' not in dica)
    conferir('texto que cabe não tem dica', janela.artista.toolTip() == '')

    # Largura da barra.
    larguras = set()
    for segundos in (5, 65, 599, 600, 690):
        falso.props['Position'] = segundos * 1_000_000
        falso.mudar(Metadata={'xesam:title': 't', 'mpris:length': 700_000_000}, Position=segundos * 1_000_000)
        esperar(lambda: janela.decorrido.text() == dados.relogio(segundos))
        QTest.qWait(30)
        larguras.add(janela.barra.width())
    conferir('a barra não muda de largura com o tempo', len(larguras) == 1)
    janela.hide()
    outra.close()
    falso.sair()


def testar_comando(tmp):
    """O comando de verdade: uma instância só, alternar e nenhuma escrita."""
    comando = [str(repo / 'bin/jangada-miniplayer')]
    ambiente = {**os.environ, 'JANGADA_PATH': str(repo)}
    interface = QDBusConnection.sessionBus().interface()
    falso = ReprodutorFalso('visto', Metadata={'xesam:title': 't', 'mpris:length': 100_000_000,
                                              'mpris:artUrl': 'https://exemplo.com/a.jpg'})

    def chamar(*args):
        return subprocess.Popen(comando + list(args), env=ambiente, cwd=tmp / 'casa',
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def terminar(processo):
        esperar(lambda: processo.poll() is not None, 10000)
        return processo.poll()

    def consulta_em(ms):
        falso.consultas.clear()
        return esperar(lambda: falso.consultas, ms)

    antes = retrato(tmp, pasta)
    primeiro = chamar()
    try:
        conferir('primeira chamada fica com o nome',
                 esperar(lambda: interface.isServiceRegistered(modulo.SERVICO).value(), 10000))
        dono = interface.serviceOwner(modulo.SERVICO).value()
        conferir('primeira chamada mostra a janela', consulta_em(3000))
        conferir('segunda chamada termina bem', terminar(chamar()) == 0)
        QTest.qWait(200)
        conferir('segunda chamada esconde', not consulta_em(1500))
        conferir('"alternar" mostra de novo', terminar(chamar('alternar')) == 0 and consulta_em(3000))
        conferir('uma instância só', primeiro.poll() is None
                 and interface.serviceOwner(modulo.SERVICO).value() == dono)
        errada = chamar('--outra')
        conferir('argumento desconhecido é recusado', terminar(errada) == 1)
        descricao = subprocess.run(
            [sys.executable, '-c', INTROSPECCAO, modulo.SERVICO, modulo.OBJETO],
            capture_output=True, text=True, env=ambiente, timeout=20).stdout
        trecho = descricao.split(f'<interface name="{modulo.SERVICO}">')[-1].split('</interface>')[0]
        conferir('a interface só tem Alternar, sem argumentos',
                 trecho.count('<method') == 1 and 'name="Alternar"' in trecho
                 and not any(m in trecho for m in ('<arg', '<signal', '<property')))
        conferir('a música não foi tocada nem parada', not falso.comandos)
    finally:
        primeiro.terminate()
        saida = primeiro.communicate(timeout=10)[0]
    conferir('nada na saída de erro', saida == '')
    esperar(lambda: not interface.isServiceRegistered(modulo.SERVICO).value())

    simultaneas = [chamar(), chamar()]
    try:
        esperar(lambda: any(p.poll() is not None for p in simultaneas), 10000)
        QTest.qWait(300)
        conferir('duas chamadas simultâneas deixam uma instância',
                 [p.poll() for p in simultaneas].count(None) == 1
                 and [p.poll() for p in simultaneas].count(0) == 1)
    finally:
        for processo in simultaneas:
            if processo.poll() is None:
                processo.terminate()
            processo.communicate(timeout=10)
    depois = retrato(tmp, pasta)
    mudou = sorted(k for k in antes.keys() | depois.keys() if antes.get(k) != depois.get(k))
    conferir(f'nenhuma escrita em disco {mudou or ""}'.rstrip(), not mudou)
    falso.sair()


INTROSPECCAO = '''
import sys
from PyQt6.QtCore import QCoreApplication
from PyQt6.QtDBus import QDBusConnection, QDBusMessage
app = QCoreApplication([])
m = QDBusMessage.createMethodCall(sys.argv[1], sys.argv[2], "org.freedesktop.DBus.Introspectable", "Introspect")
print(QDBusConnection.sessionBus().call(m, timeout=5000).arguments()[0])
'''


def ambiente_temporario(tmp):
    for nome, destino in (('HOME', 'casa'), ('XDG_CONFIG_HOME', 'config'), ('XDG_CACHE_HOME', 'cache'),
                          ('XDG_DATA_HOME', 'dados'), ('XDG_STATE_HOME', 'estado'), ('XDG_RUNTIME_DIR', 'execucao')):
        (tmp / destino).mkdir(mode=0o700, exist_ok=True)
        os.environ[nome] = str(tmp / destino)


def principal():
    if BARRAMENTO:
        tmp = Path(sys.argv[sys.argv.index('--barramento') + 1])
        app = QApplication([])  # noqa: F841
        if not QDBusConnection.sessionBus().isConnected():
            conferir('barramento próprio acessível', False)
            return
        testar_janela(tmp)
        testar_teclado()
        testar_comando(tmp)
        return
    with tempfile.TemporaryDirectory(prefix='jangada-miniplayer-') as nome:
        tmp = Path(nome)
        ambiente_temporario(tmp)
        app = QApplication([])  # noqa: F841
        testar_dados()
        testar_sem_faixa()
        testar_escolha()
        testar_trilho()
        testar_cores(tmp)
        testar_capa()
        testar_gancho(tmp)
        lancador = shutil.which('dbus-run-session')
        if lancador and subprocess.run([lancador, '--', 'true'], capture_output=True).returncode == 0:
            codigo = subprocess.run([lancador, '--', sys.executable, __file__, '--barramento', nome]).returncode
            conferir('parte do D-Bus', codigo == 0)
        elif 'dbus-run-session' in os.environ.get('JANGADA_TESTES_EXIGIR', '').split():
            conferir('dbus-run-session disponível (exigido)', False)
        else:
            print('pulado: dbus-run-session ausente ou sem funcionar aqui; faltou a parte do D-Bus')


if __name__ == '__main__':
    principal()
    if not BARRAMENTO:
        print('miniplayer: tudo certo' if not falhas else f'miniplayer: {falhas} falha(s)')
    sys.exit(1 if falhas else 0)
