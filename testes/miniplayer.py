#!/usr/bin/env python3
"""Testa o miniplayer sem tela, sem rede e fora do barramento da sessão em uso.

A primeira parte cobre limpeza dos dados, escolha do reprodutor, cores e busca
da capa, além das barras, da escolha do nó de som e da janela do reprodutor. A segunda roda
dentro de `dbus-run-session`, com reprodutores MPRIS, Cava e `pw-dump` falsos. Sem esse programa ela sai como "pulado"; com `dbus-run-session` em
JANGADA_TESTES_EXIGIR, a falta reprova.
"""
import fcntl
import hashlib
import json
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
from PyQt6.QtCore import (QBuffer, QByteArray, QIODevice, QMetaType, QObject, QPoint, QPointF, QProcess, QRect,  # noqa: E402
                          Qt, pyqtClassInfo, pyqtSignal, pyqtSlot)
from PyQt6.QtDBus import (QDBusAbstractAdaptor, QDBusArgument, QDBusConnection,  # noqa: E402
                          QDBusMessage, QDBusObjectPath, QDBusVariant)
from PyQt6.QtGui import QColor, QImage, QTextDocument, QWheelEvent  # noqa: E402
from PyQt6.QtNetwork import QNetworkReply, QNetworkRequest  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel, QWidget  # noqa: E402

import abrir  # noqa: E402
import animacao  # noqa: E402
import capa  # noqa: E402
import dados  # noqa: E402
import janela as modulo  # noqa: E402
import mpris  # noqa: E402
import pecas  # noqa: E402
import som  # noqa: E402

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


def no(nome, cliente=None, classe=som.CLASSE_DE_SAIDA, **props):
    props = {chave.replace('_', '.'): valor for chave, valor in props.items()}
    return {'id': 900, 'type': 'PipeWire:Interface:Node',
            'info': {'props': {'node.name': nome, 'media.class': classe, 'client.id': cliente, **props}}}


def cliente(numero, pid, **props):
    props = {chave.replace('_', '.'): valor for chave, valor in props.items()}
    return {'id': numero, 'type': 'PipeWire:Interface:Client',
            'info': {'props': {'application.process.id': pid, **props}}}


def testar_no():
    """Só o nó do reprodutor na tela, e só com certeza."""
    q = 'alsa_playback.qobine-gtk'
    dump = [cliente(1, 10, application_name='outro'), no('outro', 1), cliente(2, 20), no(q, 2),
            no('alto-falante', classe='Audio/Sink', application_process_id=20),
            no('microfone', classe='Audio/Source', application_process_id=20),
            no('gravador', classe='Stream/Input/Audio', application_process_id=20)]
    conferir('entre vários, o nó do PID', som.escolher_no(dump, 20, set()) == q)
    conferir('PID em texto e no próprio nó', som.escolher_no([no(q, application_process_id='20')], 20, set()) == q)
    conferir('o PID vence o nome de outro programa', som.escolher_no(dump, 20, {'outro'}) == q)
    conferir('sem PID igual nem nome, repouso', som.escolher_no(dump, 30, {'nada'}) == '')
    conferir('dois nós do mesmo PID, repouso', som.escolher_no(dump + [no('aba-2', 2)], 20, set()) == '')
    for chave in ('application_id', 'application_name', 'application_process_binary'):
        conferir(f'reserva por {chave}', som.escolher_no([no(q, 5), cliente(5, 77, **{chave: 'mpv'})], 20, {'mpv'}) == q)
    conferir('reserva exige igualdade', som.escolher_no([no(q, application_name='mpv 2')], 20, {'mpv'}) == '')
    conferir('dois candidatos pelo nome, repouso',
             som.escolher_no([no('a', application_name='mpv'), no('b', application_id='mpv')], None, {'mpv'}) == '')
    conferir('nome só em nó de outra classe, repouso',
             som.escolher_no([no('m', classe='Audio/Source', application_name='mpv')], None, {'mpv'}) == '')
    conferir('nome de nó repetido, repouso',
             som.escolher_no(dump + [no(q, classe='Audio/Source')], 20, set()) == '')
    for ruim in ('auto', 'auto_input', '', 'saida.monitor', '42', '0x2a', '42.0', '1e2', '-1', 'a\nsource = auto', 'a;b', 'a b', 'a#', 'ç',
                 'a\n', '../x', 'x' * 201, None, 7, ['a']):
        conferir(f'nome de nó recusado: {str(ruim)[:16]!r}',
                 som.escolher_no([no(ruim, application_process_id=20)], 20, set()) == '')
    for ruim in (None, {}, 'x', [1, None, 'x'], [{'type': 'PipeWire:Interface:Node'}],
                 [{'type': 'PipeWire:Interface:Node', 'info': {'props': [1]}}],
                 [no(q, [1], application_process_id=True)], [no(q, {}, application_process_id='1' * 5000)]):
        conferir(f'saída estranha do pw-dump, repouso: {str(ruim)[:30]}', som.escolher_no(ruim, 1, {'x'}) == '')
    conferir('nomes do programa', mpris.nomes_do_programa(P + 'firefox.instance_1_23', 'org.mozilla.firefox')
             == {'firefox.instance_1_23', 'firefox', 'org.mozilla.firefox'}
             and mpris.nomes_do_programa(P + 'mpv', ['x']) == {'mpv'})


def testar_linhas():
    boa = b'0;1000;' + b'7;' * 46
    conferir('linha válida do Cava', som.ler_linha(boa) == [0.0, 1.0] + [0.007] * 46
             and som.ler_linha(boa[:-1]) == som.ler_linha(boa))
    conferir('valor acima do máximo fica em 1', max(som.ler_linha(b'9999;' * 48)) == 1.0)
    for nome, ruim in (('cortada', boa[:-4]), ('longa', boa + b'1;'), ('vazia', b''), ('negativa', b'-1;' * 48),
                       ('com lixo', b'\x1b]0;cava\x07' + boa), ('número enorme', b'99999;' * 48),
                       ('não ASCII', '\u0661;'.encode() * 48), ('com espaço', b' 1;' * 48)):
        conferir(f'linha {nome} é recusada', som.ler_linha(ruim) is None)

    class Cano:
        def __init__(self):
            self.dados = b''

        def readAllStandardOutput(self):
            saida, self.dados = self.dados, b''
            return QByteArray(saida)

    escuta = som.Escuta('/nada')
    quadros = []
    escuta.barras.connect(quadros.append)
    cano = escuta._processo = Cano()

    def chegar(dados):
        quadros.clear()
        cano.dados = dados
        escuta._leu_barras()
        return len(quadros)

    conferir('linha em dois pedaços vira um quadro', chegar(boa[:50]) == 0 and chegar(boa[50:] + b'\n') == 1)
    conferir('várias linhas de uma vez: só a mais nova', chegar(boa + b'\n' + b'5;' * 48 + b'\n') == 1
             and quadros[0] == [0.005] * 48)
    conferir('lixo depois da linha boa não a esconde', chegar(boa + b'\nlixo\n') == 1)
    maior = 0
    for _ in range(50):
        chegar(b'1;' * 32768)
        maior = max(maior, len(escuta._saida))
    conferir('linha sem fim não cresce na memória', maior <= som.LIMITE_LINHA)
    conferir('o fim da linha enorme é recusado e a seguinte vale', chegar(b'\n') == 0 and chegar(boa + b'\n') == 1)
    escuta._processo = None


def testar_vigiado():
    """O auxiliar que liga a vida do Cava e do pw-dump à do miniplayer."""
    comando = som.com_morte_do_pai(['a b', '$(x)', ';'], 7)
    conferir('comando em lista, sem shell', comando[0] == sys.executable
             and comando[-4:] == ['7', 'a b', '$(x)', ';'] and not {'sh', 'bash', '-c'} & set(comando))

    def rodar(pai, *argumentos):
        return subprocess.run(som.com_morte_do_pai(list(argumentos), pai), capture_output=True, text=True, timeout=20)
    literal = rodar(os.getpid(), 'printf', '%s|', 'a b', '$(id)', ';')
    conferir('argumentos chegam literais', (literal.returncode, literal.stdout) == (0, 'a b|$(id)|;|'))
    outro = rodar(os.getppid(), 'printf', 'rodou')
    conferir('com outro pai, o comando nem começa', outro.returncode == 1 and outro.stdout == '')
    # Só os dois que o Python ignora: SIGINT e SIGQUIT podem vir de quem chamou a suíte.
    ignorados = int(rodar(os.getpid(), 'grep', 'SigIgn', '/proc/self/status').stdout.split()[1], 16)
    conferir('o comando não herda o SIGPIPE ignorado pelo Python',
             not any(ignorados >> (sinal - 1) & 1 for sinal in (signal.SIGPIPE, signal.SIGXFSZ)))
    conferir('comando ausente termina com erro', rodar(os.getpid(), '/nao/existe').returncode != 0)


def testar_faixa():
    picos = [0.0] * 48
    picos[20] = 1.0
    altas = animacao.alturas(picos)
    conferir('pico no topo e espalhado até cinco vizinhos', altas[20] == 1.0 and altas[14] == altas[26] == 0
             and all(abs(altas[20 + d] - min(1, (0.68 ** abs(d)) ** 0.62 * 1.05)) < 1e-9 for d in range(-5, 6)))
    conferir('silêncio não levanta barra', animacao.alturas([0.0] * 48) == [0.0] * 48)

    faixa = animacao.FaixaAnimacao(ligada=True)
    faixa.resize(380, 40)
    faixa.aplicar_cores(dados.CORES_PADRAO)

    def colunas():
        """Alturas desenhadas, medidas no meio de cada barra."""
        figura = QImage(380, 40, QImage.Format.Format_ARGB32)
        figura.fill(Qt.GlobalColor.transparent)
        faixa.render(figura, flags=QWidget.RenderFlag.DrawChildren)
        passo = (380 - 24 - faixa.LARGURA_BARRA) / 47
        meios = [round(12 + i * passo + faixa.LARGURA_BARRA / 2 - 0.5) for i in range(48)]
        vazias = all(figura.pixelColor(x, y).alpha() == 0 for x in (*range(12), *range(368, 380)) for y in range(40))
        return [sum(figura.pixelColor(x, y).alpha() > 127 for y in range(40)) for x in meios], vazias
    repouso, vazias = colunas()
    conferir('em repouso, 48 barras de 2 px dentro da margem lateral', repouso == [2] * 48 and vazias)
    faixa.receber([1.0] * 48)
    cheias, vazias = colunas()
    conferir('cheias, as barras cabem na faixa', set(cheias) == {40 - faixa.BASE} and vazias)
    conferir('barra alta tem a cor primária', faixa._cores[-1] == QColor(dados.CORES_PADRAO['primaria'])
             and faixa._cores[0] != faixa._cores[-1])
    vistos = []
    esperar(lambda: vistos.append(faixa.alturas[0]) or not faixa._relogio.isActive())
    degraus = [a for a, b in zip(vistos, vistos[1:]) if a != b]
    conferir('sem quadros novos, as barras descem aos poucos até o repouso',
             len(degraus) > 10 and degraus == sorted(degraus, reverse=True) and not any(faixa.alturas))
    conferir('em repouso, nenhum relógio ligado', not faixa._relogio.isActive())


def testar_capa_parada():
    """Com barras ou sem elas, a capa tem 126 px e o som não a muda."""
    class MonitorParado(QObject):
        mudou = pyqtSignal()
        atual = None

        def definir_visivel(self, _visivel):
            pass

        def tem_qobine(self):
            return False

    figura = QImage.fromData(imagem(300, 300))
    lados = []
    for cava, altura in (('/nada', 190), ('', 150)):
        janela = modulo.Miniplayer(MonitorParado(), capa.BuscaCapa(gerente=GerenteFalso()), cava=cava)
        janela.capa.definir(figura)
        janela.show()
        QTest.qWait(50)
        conferir(f'janela de 380 por {altura}, capa de 126', (janela.width(), janela.height()) == (380, altura)
                 and janela.capa.geometry() == QRect(12, 12, 126, 126))
        lados.append(janela.grab(QRect(0, 0, 380, 150)).toImage())
        if cava:
            conferir('a faixa das barras fica na base', janela.animacao.geometry() == QRect(0, 150, 380, 40))
            for nome, quadro in (('música forte', [1.0] * 48), ('batida de graves', [1.0] * 6 + [0.0] * 42),
                                 ('silêncio', [0.0] * 48)):
                janela.animacao.receber(quadro)
                conferir(f'{nome}: a capa e o que a cerca não mudam',
                         janela.grab(QRect(0, 0, 380, 150)).toImage() == lados[0])
        janela.hide()
    conferir('a capa é a mesma com e sem as barras', lados[0] == lados[1])


def testar_opcao(tmp):
    conf = tmp / 'config/jangada/jangada.conf'
    conf.parent.mkdir(parents=True, exist_ok=True)

    def valor(conteudo=None):
        conf.unlink(missing_ok=True)
        if conteudo is not None:
            conf.write_text(conteudo)
        return subprocess.run(
            ['bash', '-c', '. "$1"; printenv JANGADA_MINIPLAYER_ANIMACAO', '-', str(repo / 'bin/jangada-shell-config')],
            capture_output=True, text=True, env={**os.environ, 'JANGADA_PATH': str(repo)}, timeout=20).stdout.strip()
    conferir('animação ligada por padrão', valor() == '1')
    conferir('jangada.conf de exemplo a mantém ligada', valor((repo / 'config/jangada.conf').read_text()) == '1')
    conferir('jangada.conf a desliga', valor('JANGADA_MINIPLAYER_ANIMACAO=0\n') == '0')
    conf.unlink()
    pasta_falsa = tmp / 'so-cava'
    pasta_falsa.mkdir()
    (pasta_falsa / 'cava').write_text('#!/bin/sh\n')
    (pasta_falsa / 'cava').chmod(0o755)
    guardados = {n: os.environ.get(n) for n in ('PATH', 'JANGADA_MINIPLAYER_ANIMACAO')}
    os.environ.pop('JANGADA_MINIPLAYER_ANIMACAO', None)
    os.environ['PATH'] = str(pasta_falsa)
    conferir('Cava instalado é achado', som.achar_cava() == str(pasta_falsa / 'cava'))
    os.environ['JANGADA_MINIPLAYER_ANIMACAO'] = '0'
    conferir('com a opção em 0, o Cava não é usado', som.achar_cava() == '')
    del os.environ['JANGADA_MINIPLAYER_ANIMACAO']
    os.environ['PATH'] = str(tmp / 'nada')
    conferir('Cava ausente', som.achar_cava() == '')
    for nome, antigo in guardados.items():
        os.environ.pop(nome, None)
        if antigo is not None:
            os.environ[nome] = antigo


MALICIOSOS = ('../x', 'a/b', '/etc/passwd', 'a b', 'a\n', '$(id)', 'a"b', "a'b", 'a;b', '", window = "x', 'á', '',
              'a' * 201, None, 7, ['a'])


def testar_programa(tmp):
    """O que decide para onde o clique leva, sem processo nenhum."""
    conferir('programa pelas propriedades da raiz',
             dados.programa({'Identity': 'Meu\nTocador', 'DesktopEntry': 'org.x_y-z.1', 'CanRaise': True}, 'r')
             == dados.Programa('Meu Tocador', 'org.x_y-z.1', True))
    conferir('sem Identity, o nome é a reserva; CanRaise só com verdadeiro de fato',
             dados.programa({'CanRaise': 1}, 'mpv') == dados.Programa('mpv', '', False))
    conferir('nome longo é cortado', len(dados.programa({'Identity': 'n' * 500}, '').nome) == 40)
    for ruim in MALICIOSOS:
        conferir(f'DesktopEntry recusado: {str(ruim)[:16]!r}', dados.programa({'DesktopEntry': ruim}, '').entrada == '')

    def janela(endereco, classe='q', ordem=0, **outros):
        return {'address': endereco, 'class': classe, 'focusHistoryID': ordem, 'mapped': True, **outros}

    def achar(*clientes, classe='q'):
        return abrir.achar_janela(json.dumps(clientes).encode(), classe)
    conferir('entre várias da mesma classe, a usada por último',
             achar(janela('0xa', ordem=5), janela('0xb', ordem=2), janela('0xc', 'outra')) == '0xb')
    conferir('sem histórico, a janela fica por último', achar(janela('0xa', ordem=-1), janela('0xb', ordem=9)) == '0xb')
    conferir('a classe é comparada por igualdade', achar(janela('0xa', 'q2'), janela('0xb', 'Q'), janela('0xc', 'xq')) == ''
             and achar(janela('0xa', 'qa'), classe='q.') == '')
    conferir('janela não mapeada não conta', achar(janela('0xa', mapped=False)) == '')
    for ruim in ('a', '0xZ', '0xa" })', '0xa\n', '0x' + 'a' * 17, None, 10):
        conferir(f'endereço de janela recusado: {ruim!r}', achar(janela(ruim)) == '')
    for ruim in (None, b'', b'lixo', b'{}', b'[1, null, {}]', b'[' * 100000, b' ' * (abrir.LIMITE_CLIENTES + 1)):
        conferir(f'saída estranha do hyprctl: {str(ruim)[:12]}', abrir.achar_janela(ruim, 'q') == '')
    conferir('sem classe, nenhuma janela serve', achar(janela('0xa', ''), classe='') == '')

    aplicativos = tmp / 'dados/applications'
    aplicativos.mkdir(parents=True)
    (aplicativos / 'certo.desktop').write_text('')
    (aplicativos / 'pasta.desktop').mkdir()
    conferir('.desktop achado na pasta pessoal', abrir.achar_desktop('certo') == str(aplicativos / 'certo.desktop'))
    conferir('.desktop ausente ou que é pasta', not abrir.achar_desktop('nao.existe') and not abrir.achar_desktop('pasta')
             and not abrir.achar_desktop(''))
    shutil.rmtree(aplicativos)
    antes = os.environ.get('XDG_DATA_DIRS')
    os.environ['XDG_DATA_DIRS'] = f"{repo / 'default/aplicativos'}:{tmp / 'dados'}"
    conferir('a entrada do jangada para o qobine não conta como .desktop dele',
             abrir.achar_desktop(abrir.QOBINE.entrada) == ''
             and (repo / f'default/aplicativos/applications/{abrir.QOBINE.entrada}.desktop').is_file())
    os.environ.pop('XDG_DATA_DIRS')
    if antes is not None:
        os.environ['XDG_DATA_DIRS'] = antes

    for nome, caminho in (('io.github.sofusa.qobine', '/io/github/sofusa/qobine'), ('org.x_y.Z1', '/org/x_y/Z1'),
                          ('org.toca-dor', '')):
        conferir(f'nome D-Bus {nome} e o caminho dele', abrir.nome_dbus(nome) == nome and abrir.caminho_dbus(nome) == caminho)
    for ruim in ('', 'mpv', '.org.x', 'org.x.', 'org..x', 'org.1x', 'a.' + 'b' * 254):
        conferir(f'não é nome D-Bus: {ruim[:12]!r}', abrir.nome_dbus(ruim) == '')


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
local regra
hl = {
  window_rule = function(r) if r.name == "miniplayer" then regra = r end end,
  on = function(evento, f) assert(evento == "workspace.active" and not gancho); gancho = f end,
  get_active_window = function() return ativa end,
  dispatch = function(d) table.insert(focos, d.window) end,
  dsp = { focus = function(t) return t end },
}
dofile(arg[1])
print((regra.size == nil and regra.move == "monitor_w-window_w-20 monitor_h-window_h-20"
  and "certo " or "errado ") .. "regra sem altura fixa e com margem de 20")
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
    conferir('gancho de foco roda em todos os casos', saida.returncode == 0 and len(linhas) == REGRAS.count('\ncaso(') + 1)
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


@pyqtClassInfo('D-Bus Interface', mpris.RAIZ)
class Raiz(QDBusAbstractAdaptor):
    def __init__(self, dono):
        super().__init__(dono)
        self.dono = dono

    @pyqtSlot()
    def Raise(self):
        self.dono.comandos.append('Raise')


@pyqtClassInfo('D-Bus Interface', abrir.APLICATIVO)
class Aplicativo(QDBusAbstractAdaptor):
    def __init__(self, dono):
        super().__init__(dono)
        self.dono = dono

    @pyqtSlot('QVariantMap', QDBusMessage)
    def Activate(self, dados_da_plataforma, mensagem):
        self.dono.ativacoes.append((dados_da_plataforma, mensagem.signature()))
        if self.dono.modo == 'recusa':
            self.dono.conexao.send(mensagem.createErrorReply('org.teste.Erro', 'não'))
        elif self.dono.modo == 'preso':
            mensagem.setDelayedReply(True)


class ProgramaFalso(QObject):
    """Dono do nome de um programa, com ou sem o objeto que atende o Activate."""

    def __init__(self, nome, caminho=None, modo='atende'):
        super().__init__()
        self.nome, self.modo, self.ativacoes = nome, modo, []
        self.adaptador = Aplicativo(self)
        self.conexao = QDBusConnection.connectToBus(QDBusConnection.BusType.SessionBus, 'programa ' + nome)
        assert not caminho or self.conexao.registerObject(caminho, self)
        assert self.conexao.registerService(nome)

    def sair(self):
        self.conexao.unregisterService(self.nome)
        QDBusConnection.disconnectFromBus('programa ' + self.nome)


class ReprodutorFalso(QObject):
    """Reprodutor MPRIS numa conexão própria, para entrar e sair do barramento."""

    def __init__(self, nome, **props):
        super().__init__()
        self.nome = P + nome
        self.comandos, self.consultas = [], []
        self.props = {'PlaybackStatus': 'Playing', 'Metadata': {'xesam:title': nome}, 'Volume': 0.5,
                      'Position': 1_000_000, 'CanControl': True, 'CanGoNext': True, 'CanGoPrevious': True,
                      'CanPlay': True, 'CanPause': True, 'DesktopEntry': nome, **props}
        self.propriedades, self._comandos, self._raiz = Propriedades(self), Comandos(self), Raiz(self)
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
             and documento.toPlainText() == hostil.strip() + '\nAbrir teclas')
    conferir('dica não carrega recurso', not recursos and '<img' not in dica)
    conferir('texto que cabe só tem a dica do clique', janela.artista.toolTip() == '<qt>Abrir teclas</qt>')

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


HYPRCTL_FALSO = """#!/bin/sh
printf '%s|' "$@" >>"$CLIQUES/hyprctl.log"; echo >>"$CLIQUES/hyprctl.log"
[ -e "$CLIQUES/preso" ] && exec sleep 60
[ "$1" = clients ] && cat "$CLIQUES/clientes"
"""
# Fica vivo, como o programa aberto: o teste confere que ele não depende do miniplayer.
GIO_FALSO = """#!/bin/sh
echo "$$|$PPID|${0##*/} $*" >>"$CLIQUES/gio.log"
exec sleep 20
"""


def testar_clique(tmp):
    """Capa e textos levam ao reprodutor: foco, Raise ou abertura."""
    with tempfile.TemporaryDirectory(prefix='jangada-cliques-') as nome:
        falsos = Path(nome)
        for programa, conteudo in (('hyprctl', HYPRCTL_FALSO), ('gio', GIO_FALSO)):
            (falsos / programa).write_text(conteudo)
            (falsos / programa).chmod(0o755)
        # Só os falsos no PATH: um qobine-gtk instalado na máquina seria aberto.
        # O resto é do jangada-qobine, que fala só com o barramento deste teste.
        for programa in ('cat', 'sleep', 'bash', 'env', 'dirname', 'sed', 'jq', 'timeout', 'flock', 'setsid', 'busctl'):
            (falsos / programa).symlink_to(shutil.which(programa))
        # A trava é o arquivo do comando: com o do repositório, outro teste ao
        # mesmo tempo, ou um clique de verdade, mudaria o resultado.
        original = Path(abrir.COMANDO_QOBINE)
        conferir('o comando do qobine existe na cópia do jangada', os.access(original, os.X_OK)
                 and original == Path(__file__).resolve().parents[1] / 'bin/jangada-qobine')
        for arquivo in (original, original.with_name('jangada-shell-config')):
            shutil.copy(arquivo, falsos)
        abrir.COMANDO_QOBINE = str(falsos / original.name)
        caminho = os.environ['PATH']
        os.environ.update(CLIQUES=nome, PATH=nome)
        try:
            cliques(tmp, falsos)
        finally:
            abrir.COMANDO_QOBINE = str(original)
            for linha in linhas(falsos / 'gio.log'):
                try:
                    os.kill(int(linha.split('|')[0]), signal.SIGKILL)
                except ProcessLookupError:
                    pass
            os.environ['PATH'] = caminho


def linhas(arquivo):
    return arquivo.read_text().splitlines() if arquivo.exists() else []


def cliques(tmp, falsos):
    aplicativos = tmp / 'dados/applications'
    aplicativos.mkdir(parents=True, exist_ok=True)
    qobine = abrir.QOBINE.entrada
    monitor = mpris.Monitor(QDBusConnection.sessionBus())
    janela = modulo.Miniplayer(monitor, capa.BuscaCapa(gerente=GerenteFalso()))
    pecas_do_clique = (janela.capa, janela.titulo, janela.artista, janela.album)
    esquerdo, mao = Qt.MouseButton.LeftButton, Qt.CursorShape.PointingHandCursor

    def clientes(*classes):
        (falsos / 'clientes').write_text(json.dumps(
            [{'address': f'0x{i + 10:x}', 'class': classe, 'focusHistoryID': i, 'mapped': True}
             for i, classe in enumerate(classes)]))

    def feitos(acao, espera=250):
        """O que hyprctl e gio receberam por causa da ação, sem as consultas de janelas."""
        for registro in ('hyprctl.log', 'gio.log'):
            (falsos / registro).unlink(missing_ok=True)
        falso.comandos.clear()
        acao()
        QTest.qWait(espera)
        return ([linha for linha in linhas(falsos / 'hyprctl.log') if linha != 'clients|-j|'],
                [linha.split('|', 2)[2] for linha in linhas(falsos / 'gio.log')], list(falso.comandos))

    def clicar(peca=janela.titulo, **opcoes):
        return feitos(lambda: QTest.mouseClick(peca, esquerdo, **opcoes))

    def foco(numero):
        return ([f'dispatch|hl.dsp.focus({{ window = "address:0x{numero:x}" }})|'], [], [])
    nada = ([], [], [])

    clientes()
    janela.show()
    falso = ReprodutorFalso('tocador', Identity='Meu <b>Tocador', DesktopEntry='org.tocador', CanRaise=False)
    esperar(lambda: janela.capa.accessibleName().startswith('Abrir'))
    conferir('cursor de mão, dica e nome acessível com o nome escapado',
             all(p.cursor().shape() == mao and p.toolTip() == '<qt>Abrir Meu &lt;b&gt;Tocador</qt>' for p in pecas_do_clique)
             and janela.capa.accessibleName() == 'Abrir Meu <b>Tocador')
    conferir('os botões não têm cursor de mão', janela.proxima.cursor().shape() != mao)

    # Janela existente.
    clientes('outra', 'org.tocador', 'org.tocador', 'org.tocador.x')
    for peca in pecas_do_clique:
        conferir(f'clique em {peca.objectName() or "capa"} foca a janela usada por último', clicar(peca) == foco(11))
    falso.props['CanRaise'] = True
    conferir('com janela, o Raise não é usado', clicar() == foco(11))

    # O que não é clique.
    ponto = QPoint(40, 8)
    conferir('SUPER + clique não vale', clicar(modifier=Qt.KeyboardModifier.MetaModifier) == nada)
    conferir('botão direito não vale', feitos(lambda: QTest.mouseClick(janela.titulo, Qt.MouseButton.RightButton)) == nada)

    def arrastar(*passos, soltar=ponto, tecla=Qt.KeyboardModifier.NoModifier):
        def acao():
            QTest.mousePress(janela.titulo, esquerdo, pos=ponto)
            for passo in passos:
                QTest.mouseMove(janela.titulo, passo)
            QTest.mouseRelease(janela.titulo, esquerdo, tecla, soltar)
        return feitos(acao)
    distancia = QApplication.startDragDistance()
    longe = ponto + QPoint(distancia + 1, 0)
    conferir('apertar sem soltar não vale', feitos(lambda: QTest.mousePress(janela.titulo, esquerdo, pos=ponto)) == nada)
    QTest.mouseRelease(janela.titulo, Qt.MouseButton.RightButton, pos=ponto)
    conferir('arrastar além da distância do Qt não vale', arrastar(longe, soltar=longe) == nada)
    conferir('arrastar e voltar ao ponto também não', arrastar(longe, ponto) == nada)
    conferir('SUPER apertado antes de soltar não vale', arrastar(tecla=Qt.KeyboardModifier.MetaModifier) == nada)
    perto = ponto + QPoint(distancia, 0)
    conferir('tremer até a distância do Qt ainda é clique', arrastar(perto, soltar=perto) == foco(11))
    conferir('botão, volume e barra de posição seguem como estão',
             [feitos(lambda: QTest.mouseClick(peca, esquerdo))[:2] for peca in (janela.proxima, janela.volume, janela.barra)]
             == [([], [])] * 3)

    # Teclado.
    ativar(janela)
    janela.volume.setFocus(Qt.FocusReason.TabFocusReason)
    antes = janela.capa.grab().toImage()
    QTest.keyClick(janela.volume, Qt.Key.Key_Tab)
    conferir('a capa vem depois do volume no Tab, com anel', janela.capa.hasFocus() and janela.capa.grab().toImage() != antes)
    conferir('Espaço na capa leva ao reprodutor', feitos(lambda: QTest.keyClick(janela.capa, Qt.Key.Key_Space)) == foco(11))
    janela.setFocus()
    conferir('sem foco, a capa é a de antes', janela.capa.grab().toImage() == antes)

    # Janela ausente.
    clientes('outra', 'org.tocador.x')
    (aplicativos / 'org.tocador.desktop').write_text('')
    conferir('sem janela e com CanRaise, Raise', clicar() == ([], [], ['Raise']))
    falso.props['CanRaise'] = False
    abriu = ([], [f'gio launch {aplicativos}/org.tocador.desktop'], [])
    conferir('sem CanRaise, abre pelo .desktop', clicar() == abriu)
    solto = linhas(falsos / 'gio.log')[0].split('|')
    conferir('o programa aberto não é filho do miniplayer', int(solto[1]) != os.getpid()
             and os.getsid(int(solto[0])) != os.getsid(0))
    conferir('outro clique logo depois não abre de novo', clicar() == nada)
    janela.abridor._abertos.clear()
    conferir('dois cliques seguidos abrem um só', feitos(lambda: [
        QTest.mouseClick(janela.titulo, esquerdo), QTest.mouseDClick(janela.titulo, esquerdo)]) == abriu)
    janela.abridor._abertos.clear()
    (aplicativos / 'org.tocador.desktop').unlink()
    conferir('sem .desktop, nada é aberto', clicar() == nada)
    (falsos / 'preso').touch()
    prazo, abrir.PRAZO_HYPRCTL = abrir.PRAZO_HYPRCTL, 100
    falso.props['CanRaise'] = True
    conferir('hyprctl preso é encerrado no prazo e o Raise segue', clicar() == ([], [], ['Raise']))
    abrir.PRAZO_HYPRCTL = prazo

    def fechar_no_meio():
        QTest.mouseClick(janela.titulo, esquerdo)
        esperar(lambda: linhas(falsos / 'hyprctl.log'))
        janela.abridor.encerrar()
    conferir('encerrar com o hyprctl em curso não leva a lugar nenhum', feitos(fechar_no_meio) == nada
             and not janela.abridor.findChildren(QProcess))
    janela.abridor._em_curso = False
    (falsos / 'preso').unlink()

    # Sem janela, com o programa rodando: o nome D-Bus igual ao DesktopEntry tem dono.
    entrada, objeto = 'org.tocador', '/org/tocador'
    lancador = aplicativos / f'{entrada}.desktop'
    lancador.write_text('')
    clientes('outra')

    def com_programa(caminho=objeto, modo='atende', nome=entrada, acao=clicar):
        """O que o clique fez e as ativações que o programa recebeu."""
        janela.abridor._abertos.clear()
        programa = ProgramaFalso(nome, caminho, modo)
        try:
            return acao(), programa.ativacoes
        finally:
            programa.sair()
    ativou = [({}, 'a{sv}')]
    for levanta in (True, False):
        falso.props['CanRaise'] = levanta
        conferir(f'nome em uso e CanRaise {levanta}: só o Activate, com a{{sv}} vazio', com_programa() == (nada, ativou))
    conferir('o Activate pode repetir logo depois',
             com_programa(acao=lambda: (clicar(), clicar())) == ((nada, nada), ativou * 2))
    conferir('dois cliques seguidos não abrem nada', com_programa(acao=lambda: feitos(lambda: [
        QTest.mouseClick(janela.titulo, esquerdo), QTest.mouseDClick(janela.titulo, esquerdo)]))[0] == nada)
    conferir('nome em uso sem Activate: não abre outro', com_programa(caminho=None) == (nada, []))
    conferir('nome em uso e Activate recusado: não abre outro', com_programa(modo='recusa') == (nada, ativou))
    conferir('nome em uso e Activate sem resposta: não abre outro no prazo', com_programa(
        modo='preso', acao=lambda: feitos(lambda: QTest.mouseClick(janela.titulo, esquerdo), mpris.PRAZO + 300))
        == (nada, ativou) and not janela.abridor._em_curso)

    def fechar_na_ativacao():
        QTest.mouseClick(janela.titulo, esquerdo)
        esperar(lambda: janela.abridor.findChildren(abrir.QDBusPendingCallWatcher))
        janela.abridor.encerrar()
    falso.props['CanRaise'] = True
    conferir('encerrar com o D-Bus em curso não leva a lugar nenhum', com_programa(caminho=None, acao=lambda: feitos(
        fechar_na_ativacao)) == (nada, []))
    janela.abridor._em_curso = False
    conferir('sem Activate e com CanRaise, Raise', com_programa(caminho=None) == (([], [], ['Raise']), []))
    clientes(entrada)
    conferir('com janela, o Activate não é usado', com_programa() == (foco(10), []))
    clientes('outra')
    falso.props['CanRaise'] = False
    conferir('nome livre: abre o programa', clicar() == abriu)
    com_hifen = 'org.toca-dor'
    falso.props['DesktopEntry'] = com_hifen
    (aplicativos / f'{com_hifen}.desktop').write_text('')
    conferir('nome em uso que não dá caminho válido: nem Activate nem outro programa',
             com_programa(nome=com_hifen) == (nada, []))
    (aplicativos / f'{com_hifen}.desktop').unlink()
    falso.props['DesktopEntry'] = 'simples'
    (aplicativos / 'simples.desktop').write_text('')
    janela.abridor._abertos.clear()
    conferir('DesktopEntry que não é nome D-Bus: abre como antes',
             clicar() == ([], [f'gio launch {aplicativos}/simples.desktop'], []))
    (aplicativos / 'simples.desktop').unlink()
    lancador.unlink()

    # DesktopEntry malicioso: nem com uma janela e um arquivo à espera dele.
    falso.props['CanRaise'] = False
    (tmp / 'dados/fora.desktop').write_text('')
    for ruim in ('../fora', '$(touch x)', 'a" }) os.execute("id") --', 'a;b'):
        clientes(ruim)
        falso.props['DesktopEntry'] = ruim
        conferir(f'DesktopEntry {ruim!r} não foca nem abre nada', clicar() == nada)
    (tmp / 'dados/fora.desktop').unlink()
    conferir('sem ter como chegar ao programa, some a oferta', janela.titulo.toolTip() == ''
             and not janela.capa.isEnabled() and janela.titulo.cursor().shape() != mao
             and janela.capa.accessibleName() == 'Sem capa')

    # Nada tocando: o qobine, se instalado.
    falso.mudar(Metadata={}, PlaybackStatus='Paused')
    esperar(lambda: janela.titulo.text() == 'Nada tocando')
    clientes()
    conferir('nada tocando e sem qobine: sem ação', clicar() == nada and janela.titulo.toolTip() == '')
    (aplicativos / f'{qobine}.desktop').write_text('')
    janela.atualizar()
    conferir('nada tocando: dica do qobine', janela.titulo.toolTip() == '<qt>Abrir qobine</qt>')
    conferir('nada tocando: abre o qobine', clicar() == ([], [f'gio launch {aplicativos}/{qobine}.desktop'], []))
    clientes('org.tocador', qobine)
    conferir('nada tocando e qobine aberto: foca a janela dele', clicar() == foco(11))
    (aplicativos / f'{qobine}.desktop').unlink()
    falso.sair()
    esperar(lambda: monitor.atual is None)
    janela.atualizar()
    conferir('sem reprodutor nem qobine, a capa não aceita foco nem clique', not janela.capa.isEnabled())
    aberto = ReprodutorFalso('io.github.sofusa.qobine', PlaybackStatus='Paused', Metadata={}, DesktopEntry=qobine)
    conferir('qobine aberto sem faixa e sem .desktop: a janela dele serve', esperar(janela.capa.isEnabled))
    falso = aberto
    conferir('e recebe o foco', clicar(janela.capa) == foco(11))
    aberto.sair()
    esperar(lambda: monitor.atual is None)
    janela.atualizar()

    # Sem .desktop, o executável do qobine, e só para ele.
    conferir('sem o executável: sem oferta e sem ação', janela.titulo.toolTip() == '' and not janela.capa.isEnabled()
             and clicar() == nada)
    clientes()
    executavel = falsos / abrir.EXECUTAVEL_QOBINE
    executavel.write_text(GIO_FALSO)
    executavel.chmod(0o755)
    janela.atualizar()
    conferir('com o executável: dica, cursor e nome acessível', janela.titulo.toolTip() == '<qt>Abrir qobine</qt>'
             and janela.titulo.cursor().shape() == mao and janela.capa.accessibleName() == 'Abrir qobine'
             and janela.capa.isEnabled())
    direto = ([], ['qobine-gtk '], [])
    caminho_qobine = '/io/github/sofusa/qobine'

    def trava_livre():
        with open(abrir.COMANDO_QOBINE) as arquivo:
            try:
                fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return False
        return True

    def abrindo(acao, atraso=800):
        """A ação e o que ela abriu; o qobine-gtk falso só tem o nome D-Bus um tempo depois de iniciado."""
        janela.abridor._abertos.clear()
        donos, soltos = [], []

        def acao_ate_o_nome():
            acao()
            esperar(lambda: linhas(falsos / 'gio.log'))
            QTest.qWait(atraso)
            soltos.append(not janela.abridor._em_curso and not trava_livre())
            donos.append(ProgramaFalso(qobine, caminho_qobine))
            esperar(trava_livre)
        feito = feitos(acao_ate_o_nome)
        donos[0].sair()
        return feito, donos[0].ativacoes, soltos[0]

    def lancador():
        subprocess.Popen([abrir.COMANDO_QOBINE], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def clique():
        QTest.mouseClick(janela.titulo, esquerdo)
    conferir('o miniplayer não fica preso enquanto o comando espera o nome', abrindo(clique) == (direto, [], True))
    conferir('outro clique logo depois não abre de novo', clicar() == nada)
    conferir('dois cliques seguidos abrem um qobine-gtk só', abrindo(lambda: [
        clique(), QTest.mouseDClick(janela.titulo, esquerdo)]) == (direto, [], True))
    for pausa in (0, 200):
        for ordem, primeiro, segundo in (('lançador e miniplayer', lancador, clique), ('miniplayer e lançador', clique, lancador)):
            conferir(f'{ordem}, com {pausa} ms entre eles, abrem um qobine-gtk só', abrindo(lambda: [
                primeiro(), QTest.qWait(pausa), segundo()]) == (direto, [], True))
    janela.abridor._abertos.clear()
    (aplicativos / f'{qobine}.desktop').write_text('')
    conferir('com .desktop, ele vale primeiro', clicar() == ([], [f'gio launch {aplicativos}/{qobine}.desktop'], []))
    (aplicativos / f'{qobine}.desktop').unlink()
    falso = ReprodutorFalso('io.github.sofusa.qobine', DesktopEntry=qobine)
    esperar(lambda: monitor.atual is not None and monitor.atual.programa is not None)
    conferir('qobine tocando sem janela e sem o nome dele: abre pelo comando', abrindo(clique) == (direto, [], True))
    conferir('qobine com a janela escondida: Activate, e o qobine-gtk não abre',
             com_programa(caminho_qobine, nome=qobine) == (nada, ativou))
    falso.sair()
    falso = ReprodutorFalso('outro', DesktopEntry='org.outro')
    esperar(lambda: monitor.atual is not None and monitor.atual.nome == falso.nome and monitor.atual.programa is not None)
    janela.abridor._abertos.clear()
    conferir('outro reprodutor não abre o qobine-gtk', clicar() == nada)
    falso.sair()
    janela.hide()

    (falsos / 'gio.log').unlink(missing_ok=True)
    processo = subprocess.Popen(som.com_morte_do_pai([sys.executable, '-B', '-c', CLICA_E_FECHA, str(pasta)], os.getpid()),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    esperar(lambda: processo.poll() is not None, 15000)
    saida = processo.communicate(timeout=10)[0]
    esperar(lambda: linhas(falsos / 'gio.log'))
    QTest.qWait(200)
    abertos = [linha.split('|')[0] for linha in linhas(falsos / 'gio.log')]
    conferir('o qobine aberto continua depois de o miniplayer fechar', (processo.poll(), saida, len(abertos)) == (0, '', 1)
             and Path(f'/proc/{abertos[0]}/cmdline').read_bytes().startswith(b'sleep'))
    # O comando ainda espera o nome: com ele, termina antes de a pasta dos falsos sumir.
    dono = ProgramaFalso(qobine)
    conferir('e o comando termina quando o qobine tem o nome', esperar(trava_livre))
    dono.sair()


PW_DUMP_FALSO = """#!/bin/sh
echo $$ >>"$FALSOS/dumps"
[ "$(cat "$FALSOS/modo")" = preso ] && exec sleep 60
cat "$FALSOS/dump.json"
"""
# No lugar do Python que roda o vigiado.py: nos modos de corrida, só começa
# depois que o pai morre, antes do pedido do sinal.
PYTHON_LENTO = """#!/bin/sh
modo=$(cat "$FALSOS/modo")
case "$modo:$*" in
  corrida-dump:*pw-dump|corrida-cava:*/dev/stdin)
    echo $$ >>"$FALSOS/corridas"
    while kill -0 "$PPID" 2>/dev/null; do sleep 0.02; done ;;
esac
exec "$PYTHON" "$@"
"""
# Como o de verdade, tenta criar a pasta de configuração e escreve sem parar.
CAVA_FALSO = """#!/usr/bin/python3 -SE
import fcntl, json, os, sys, time
pasta = os.environ['FALSOS']
modo = open(pasta + '/modo').read()
# A trava dura a vida do processo: quem não a consegue nasceu com outro vivo.
trava = open(pasta + '/trava', 'w')
try:
    fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    open(pasta + '/dois', 'w').close()
with open(sys.argv[2]) as f, open(sys.argv[2]) as de_novo:
    configuracao = f.read()
    igual = configuracao == de_novo.read()
try:
    os.makedirs(os.environ.get('XDG_CONFIG_HOME', '') + '/cava/shaders')
    criou = True
except OSError:
    criou = False
with open(pasta + '/cavas', 'a') as f:
    f.write(json.dumps({'pid': os.getpid(), 'args': sys.argv[1:], 'config': configuracao, 'igual': igual,
                        'criou': criou, 'env': dict(os.environ)}) + chr(10))
if modo == 'sai':
    sys.exit(1)
while modo == 'mudo':
    time.sleep(1)
i = 0
while True:
    i += 1
    linha = b'lixo' * 20000 if modo == 'lixo' else b'%d;' % (900 if i % 15 < 2 else 200) * 48
    os.write(1, linha + b'\\n')
    time.sleep(1 / 30)
"""


class Falsos:
    """Cava e pw-dump falsos no PATH, com registro fora da pasta vigiada."""

    def __init__(self, pasta):
        self.pasta = pasta
        for nome, conteudo in (('cava', CAVA_FALSO), ('pw-dump', PW_DUMP_FALSO), ('python-lento', PYTHON_LENTO)):
            (pasta / nome).write_text(conteudo)
            (pasta / nome).chmod(0o755)
        self.dump([])
        self.modo('toca')
        os.environ['FALSOS'] = str(pasta)
        os.environ['PYTHON'] = sys.executable
        os.environ['PATH'] = f'{pasta}:{os.environ["PATH"]}'

    def dump(self, objetos):
        (self.pasta / 'dump.json').write_text(objetos if isinstance(objetos, str) else json.dumps(objetos))

    def modo(self, nome):
        (self.pasta / 'modo').write_text(nome)

    def limpar(self):
        for nome in ('cavas', 'dumps', 'corridas'):
            (self.pasta / nome).unlink(missing_ok=True)

    def cavas(self):
        registro = self.pasta / 'cavas'
        return [json.loads(linha) for linha in registro.read_text().splitlines()] if registro.exists() else []

    def dumps(self):
        registro = self.pasta / 'dumps'
        return len(registro.read_text().splitlines()) if registro.exists() else 0

    def abrir(self, comando, **opcoes):
        """Popen que morre com este teste: se ele cair, nenhum miniplayer sobra."""
        return subprocess.Popen(som.com_morte_do_pai(comando, os.getpid()),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **opcoes)

    def dumps_vivos(self, nome='dumps'):
        registro = self.pasta / nome
        return [p for p in registro.read_text().split() if Path(f'/proc/{p}').exists()] if registro.exists() else []

    def vivos(self):
        return [c['pid'] for c in self.cavas() if Path(f'/proc/{c["pid"]}').exists()]


def testar_som(falsos):
    """Começo e fim do Cava em cada mudança da janela e do reprodutor."""
    monitor = mpris.Monitor(QDBusConnection.sessionBus())
    os.environ['PIPEWIRE_RATE'] = '44100'
    janela = modulo.Miniplayer(monitor, capa.BuscaCapa(gerente=GerenteFalso()), cava=str(falsos.pasta / 'cava'))
    faixa = janela.animacao
    # Os dois falsos dividem o PID deste processo; o nome do nó diz de quem é.
    falsos.dump([cliente(1, os.getpid()), no('alsa_playback.certo', 1), cliente(2, 1), no('outro', 2)])
    tocador = ReprodutorFalso('certo')
    esperar(lambda: monitor.atual is not None, 500)
    conferir('escondida, nada é consultado nem ligado', not falsos.dumps() and not falsos.cavas())
    janela.show()
    conferir('à vista e tocando, o Cava liga e as barras sobem',
             esperar(lambda: any(faixa.alturas)) and len(falsos.vivos()) == 1)
    capa_tocando = janela.capa.grab().toImage()
    cava = falsos.cavas()[0]
    conferir('a configuração chega pela entrada padrão e pode ser relida',
             cava['args'] == ['-p', '/dev/stdin'] and cava['igual'])
    linhas = cava['config'].splitlines()
    conferir('o Cava ouve só o nó do reprodutor, sem prender a saída',
             [linha for linha in linhas if linha.startswith('source')] == ['source = alsa_playback.certo']
             and 'active = 0' in linhas and 'method = raw' in linhas)
    conferir('ambiente do Cava: passivo, sem taxa forçada e sem pasta para gravar',
             'PIPEWIRE_RATE' not in cava['env'] and not cava['criou']
             and all(p in cava['env']['PIPEWIRE_PROPS'] for p in ('node.passive = true', 'node.dont-fallback = true',
                                                                  'node.dont-reconnect = true')))
    del os.environ['PIPEWIRE_RATE']
    tocador.mudar(Metadata={'xesam:title': 'faixa 2'})
    esperar(lambda: janela.titulo.accessibleName() == 'faixa 2')
    QTest.qWait(150)
    conferir('trocar de faixa mantém o mesmo Cava', len(falsos.cavas()) == 1 and len(falsos.vivos()) == 1)

    tocador.mudar(PlaybackStatus='Paused')
    conferir('pausar encerra o Cava', esperar(lambda: not falsos.vivos()))
    conferir('pausado, as barras descem ao repouso e a capa é a mesma', esperar(lambda: not any(faixa.alturas))
             and janela.height() == 190 and janela.capa.grab().toImage() == capa_tocando)
    tocador.mudar(PlaybackStatus='Playing')
    conferir('voltar a tocar liga outro', esperar(lambda: len(falsos.vivos()) == 1 and len(falsos.cavas()) == 2))
    janela.alternar()
    conferir('esconder encerra o Cava', esperar(lambda: not falsos.vivos()))
    QTest.qWait(200)
    conferir('escondida, ele não volta', len(falsos.cavas()) == 2)
    janela.alternar()
    conferir('mostrar liga de novo', esperar(lambda: len(falsos.vivos()) == 1 and len(falsos.cavas()) == 3))

    primeiro = falsos.vivos()
    falsos.dump([cliente(1, os.getpid()), no('alsa_playback.segundo', 1)])
    segundo = ReprodutorFalso('qobine')
    conferir('trocar de reprodutor troca o Cava', esperar(
        lambda: len(falsos.cavas()) == 4 and 'source = alsa_playback.segundo' in falsos.cavas()[-1]['config']
        and len(falsos.vivos()) == 1) and falsos.vivos() != primeiro)
    segundo.sair()
    tocador.sair()
    conferir('reprodutor que sai leva o Cava junto', esperar(lambda: not falsos.vivos()))

    # Sem certeza, repouso. As esperas ficam curtas para o teste.
    esperas, som.ESPERAS = som.ESPERAS, (50, 100, 200)
    conferir('três tentativas, com espera crescente', len(esperas) == 3 and list(esperas) == sorted(set(esperas)))
    for descricao, dump in (('dois nós do mesmo programa', [no('a', application_process_id=os.getpid()),
                                                            no('b', application_process_id=os.getpid())]),
                            ('nome de nó malicioso', [no('a\nsource = auto', application_process_id=os.getpid())]),
                            ('nenhum nó', []), ('saída que não é JSON', 'lixo'),
                            ('saída aninhada demais', '[' * 200000), ('saída enorme', ' ' * (som.LIMITE_DUMP + 9))):
        falsos.limpar()
        falsos.dump(dump)
        novo = ReprodutorFalso('duvida')
        conferir(f'{descricao}: quatro consultas e repouso',
                 esperar(lambda: falsos.dumps() == 4 and not any(faixa.alturas)) and not falsos.cavas())
        novo.sair()
        esperar(lambda: monitor.atual is None)

    falsos.limpar()
    falsos.modo('preso')
    prazos, som.PRAZO_DUMP, som.PRAZO_QUADRO = (som.PRAZO_DUMP, som.PRAZO_QUADRO), 100, 400
    novo = ReprodutorFalso('espera')
    conferir('pw-dump que não responde é encerrado no prazo',
             esperar(lambda: falsos.dumps() == 4 and not falsos.dumps_vivos()) and not falsos.cavas())
    som.PRAZO_DUMP = prazos[0]
    novo.sair()
    esperar(lambda: monitor.atual is None)

    falsos.limpar()
    falsos.dump([no('certo', application_process_id=os.getpid())])
    falsos.modo('sai')
    tocador = ReprodutorFalso('cai')
    esperar(lambda: len(falsos.cavas()) == 4)
    QTest.qWait(500)
    conferir('Cava que sai: três novas tentativas e para', len(falsos.cavas()) == 4 and not falsos.vivos())
    falsos.modo('toca')
    tocador.mudar(Metadata={'xesam:title': 'outra faixa'})
    conferir('faixa nova renova as tentativas', esperar(lambda: any(faixa.alturas)))
    QTest.qWait(1000)
    conferir('cada quadro válido renova o prazo', prazos[1] == 5000 and len(falsos.cavas()) == 5
             and len(falsos.vivos()) == 1 and janela.escuta._falhas == 0)
    os.kill(falsos.vivos()[0], signal.SIGKILL)
    conferir('Cava morto é religado', esperar(lambda: len(falsos.cavas()) == 6 and len(falsos.vivos()) == 1))
    for modo, nome in (('mudo', 'vivo e mudo'), ('lixo', 'só com lixo')):
        janela.hide()
        esperar(lambda: not falsos.vivos())
        falsos.limpar()
        falsos.modo(modo)
        janela.show()
        esperar(lambda: len(falsos.cavas()) == 4)
        curta = len(janela.escuta._saida) <= som.LIMITE_LINHA
        conferir(f'Cava {nome}: encerrado no prazo, três novas tentativas e repouso',
                 esperar(lambda: not falsos.vivos() and janela.escuta._processo is None) and curta)
        QTest.qWait(500)
        conferir(f'Cava {nome}: não volta depois da última', len(falsos.cavas()) == 4 and not any(faixa.alturas))
    janela.hide()
    falsos.modo('toca')
    tocador.sair()
    esperar(lambda: monitor.atual is None)
    som.ESPERAS, som.PRAZO_QUADRO = esperas, prazos[1]
    testar_trocas(falsos, janela)


def testar_trocas(falsos, janela):
    """Trocas rápidas: nunca dois Cavas, e o antigo não mexe no novo."""
    escuta, faixa = janela.escuta, janela.animacao
    falsos.limpar()
    a = ReprodutorFalso('a')
    janela.show()
    esperar(lambda: any(faixa.alturas))
    velho = escuta._processo
    janela.hide()
    conferir('esconder não espera o Cava sair', escuta._processo is None and escuta._saindo is velho)
    janela.show()
    conferir('o seguinte espera o antigo sair', escuta._processo is None and escuta._adiada)
    esperar(lambda: escuta._processo is not None)
    conferir('o antigo já saiu quando o novo começa', escuta._saindo is None and not falsos.vivos())
    esperar(lambda: len(falsos.vivos()) == 1)

    velho = escuta._processo
    janela.hide()
    janela.show()
    quadros = []
    escuta.barras.connect(quadros.append)
    velho.readyReadStandardOutput.emit()
    conferir('saída atrasada do antigo é ignorada', not quadros and escuta._saindo is velho and escuta._falhas == 0)
    escuta.barras.disconnect(quadros.append)
    janela.hide()
    esperar(lambda: escuta._saindo is None)
    QTest.qWait(100)
    conferir('esconder de novo cancela a busca adiada', escuta._processo is None and not falsos.vivos())
    janela.show()

    b = None
    for volta in range(40):
        acao = volta % 4
        if acao == 0:
            a.mudar(PlaybackStatus='Paused')
        elif acao == 1:
            janela.alternar()
        elif acao == 2:
            a.mudar(PlaybackStatus='Playing')
            janela.show()
        elif b is None:
            b = ReprodutorFalso('qobine')
        else:
            b.sair()
            b = None
        QTest.qWait((0, 15, 60, 130, 5)[volta % 5])
    if b is not None:
        b.sair()
    janela.show()
    conferir('depois de 40 trocas rápidas, um Cava só e barras no ar',
             esperar(lambda: len(falsos.vivos()) == 1 and any(faixa.alturas)) and len(falsos.cavas()) > 4)
    conferir('em nenhum momento houve dois Cavas', not (falsos.pasta / 'dois').exists())
    conferir('trocas não contam como falha', escuta._falhas == 0)
    janela.hide()
    a.sair()
    conferir('nenhum Cava sobra', esperar(lambda: not falsos.vivos() and escuta._saindo is None))


def testar_quedas(falsos):
    """O comando de verdade: nenhum Cava sobrevive ao miniplayer."""
    falso = ReprodutorFalso('queda')
    falsos.dump([no('certo', application_process_id=os.getpid())])
    conf = Path(os.environ['XDG_CONFIG_HOME']) / 'jangada/jangada.conf'
    conf.unlink(missing_ok=True)
    interface = QDBusConnection.sessionBus().interface()

    def abrir():
        falsos.limpar()
        return falsos.abrir([str(repo / 'bin/jangada-miniplayer')], env={**os.environ, 'JANGADA_PATH': str(repo)})

    for sinal in (signal.SIGKILL, signal.SIGTERM, signal.SIGSEGV):
        processo = abrir()
        ligou = esperar(lambda: len(falsos.vivos()) == 1, 10000)
        processo.send_signal(sinal)
        processo.communicate(timeout=10)
        conferir(f'miniplayer morto por {sinal.name} não deixa Cava', ligou and esperar(lambda: not falsos.vivos()))
        esperar(lambda: not interface.isServiceRegistered(modulo.SERVICO).value())
    falsos.modo('preso')
    processo = abrir()
    ligou = esperar(lambda: falsos.dumps_vivos(), 10000)
    processo.kill()
    processo.communicate(timeout=10)
    conferir('nem um pw-dump preso', ligou and esperar(lambda: not falsos.dumps_vivos()))
    esperar(lambda: not interface.isServiceRegistered(modulo.SERVICO).value())
    for modo, dumps in (('corrida-dump', 0), ('corrida-cava', 1)):
        falsos.modo(modo)
        falsos.limpar()
        processo = falsos.abrir([sys.executable, '-B', '-c', COM_PYTHON_LENTO, str(pasta)])
        chegou = esperar(lambda: falsos.dumps_vivos('corridas'), 10000)
        processo.kill()
        processo.communicate(timeout=10)
        conferir(f'{modo}: pai morto antes do sinal, o comando nem começa',
                 chegou and esperar(lambda: not falsos.dumps_vivos('corridas'))
                 and falsos.dumps() == dumps and not falsos.cavas())
        esperar(lambda: not interface.isServiceRegistered(modulo.SERVICO).value())
    falsos.modo('toca')
    falsos.limpar()
    processo = falsos.abrir([sys.executable, '-B', '-c', FECHA_SOZINHO, str(pasta)])
    esperar(lambda: processo.poll() is not None, 15000)
    conferir('fechar a janela com o Cava ligado sai limpo', processo.poll() == 0
             and processo.communicate(timeout=10)[0] == '' and len(falsos.cavas()) == 1 and not falsos.vivos())
    conf.write_text('JANGADA_MINIPLAYER_ANIMACAO=0\n')
    processo = abrir()
    falso.consultas.clear()
    apareceu = esperar(lambda: falso.consultas, 10000)
    QTest.qWait(500)
    conferir('com a opção em 0, nem Cava nem pw-dump', apareceu and not falsos.cavas() and not falsos.dumps())
    processo.terminate()
    conferir('com a opção em 0, nada na saída de erro', processo.communicate(timeout=10)[0] == '')
    esperar(lambda: not interface.isServiceRegistered(modulo.SERVICO).value())
    conf.unlink()
    falso.sair()


def testar_comando(tmp, falsos):
    """O comando de verdade: uma instância só, alternar e nenhuma escrita."""
    comando = [str(repo / 'bin/jangada-miniplayer')]
    ambiente = {**os.environ, 'JANGADA_PATH': str(repo)}
    interface = QDBusConnection.sessionBus().interface()
    falso = ReprodutorFalso('visto', Metadata={'xesam:title': 't', 'mpris:length': 100_000_000,
                                              'mpris:artUrl': 'https://exemplo.com/a.jpg'})

    def chamar(*args):
        return falsos.abrir(comando + list(args), env=ambiente, cwd=tmp / 'casa')

    def terminar(processo):
        esperar(lambda: processo.poll() is not None, 10000)
        return processo.poll()

    def consulta_em(ms):
        falso.consultas.clear()
        return esperar(lambda: falso.consultas, ms)

    falsos.limpar()
    falsos.dump([no('certo', application_process_id=os.getpid())])
    antes = retrato(tmp, pasta)
    primeiro = chamar()
    try:
        conferir('primeira chamada fica com o nome',
                 esperar(lambda: interface.isServiceRegistered(modulo.SERVICO).value(), 10000))
        dono = interface.serviceOwner(modulo.SERVICO).value()
        conferir('primeira chamada mostra a janela', consulta_em(3000))
        conferir('com a janela, um Cava', esperar(lambda: len(falsos.vivos()) == 1))
        conferir('segunda chamada termina bem', terminar(chamar()) == 0)
        QTest.qWait(200)
        conferir('segunda chamada esconde', not consulta_em(1500) and not falsos.vivos())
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


COM_PYTHON_LENTO = '''
import os, sys
sys.path.insert(0, sys.argv[1])
import janela
sys.executable = os.environ['FALSOS'] + '/python-lento'
sys.exit(janela.main())
'''
FECHA_SOZINHO = '''
import sys
sys.path.insert(0, sys.argv[1])
import janela, som
def montar(monitor, cava):
    peca = janela_original(monitor, cava=cava)
    peca.escuta.barras.connect(lambda _: peca.close())
    return peca
janela_original, janela.Miniplayer = janela.Miniplayer, montar
sys.exit(janela.main())
'''
CLICA_E_FECHA = '''
import os, sys
sys.path.insert(0, sys.argv[1])
import abrir, janela
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
abrir.COMANDO_QOBINE = os.environ['CLIQUES'] + '/jangada-qobine'
def montar(monitor, cava):
    peca = janela_original(monitor, cava='')
    def fechar():
        # Assim que o comando sai, antes de ele iniciar o qobine-gtk.
        if peca.abridor._abertos:
            peca.close()
    peca.relogio = QTimer(peca, interval=5)
    peca.relogio.timeout.connect(fechar)
    peca.relogio.start()
    QTimer.singleShot(200, lambda: QTest.mouseClick(peca.titulo, Qt.MouseButton.LeftButton))
    return peca
janela_original, janela.Miniplayer = janela.Miniplayer, montar
sys.exit(janela.main())
'''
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
                          ('XDG_DATA_HOME', 'dados'), ('XDG_DATA_DIRS', 'dados-sistema'),
                          ('XDG_STATE_HOME', 'estado'), ('XDG_RUNTIME_DIR', 'execucao')):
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
        testar_clique(tmp)
        with tempfile.TemporaryDirectory(prefix='jangada-cava-falso-') as nome:
            falsos = Falsos(Path(nome))
            testar_som(falsos)
            testar_quedas(falsos)
            testar_comando(tmp, falsos)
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
        testar_no()
        testar_linhas()
        testar_vigiado()
        testar_faixa()
        testar_capa_parada()
        testar_programa(tmp)
        testar_opcao(tmp)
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
