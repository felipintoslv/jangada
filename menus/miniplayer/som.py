"""O som do reprodutor na tela: acha o nó dele no PipeWire e o entrega ao Cava.

O Cava ouve um nó só, escolhido com certeza, ou não é ligado. Nada vai a disco:
a configuração segue por memfd na entrada padrão.
"""
import json
import os
import re
import shutil

from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, pyqtSignal

BARRAS = 48
MAXIMO = 1000
CLASSE_DE_SAIDA = 'Stream/Output/Audio'
# Começar por letra afasta 42, 0x2a e 1e2, que o WirePlumber leria como número de série.
NOME_DE_NO = re.compile(r'[A-Za-z_][A-Za-z0-9_.-]{0,199}', re.A)
LINHA = re.compile(rb'(?:[0-9]{1,4};){%d}[0-9]{1,4};?' % (BARRAS - 1))
LIMITE_LINHA = 1024
LIMITE_DUMP = 4 * 1024 * 1024
PRAZO_DUMP = 3000
# Em silêncio o Cava segue mandando zeros: ficar sem quadro válido é defeito.
PRAZO_QUADRO = 5000
ESPERAS = (1000, 2000, 4000)

# active=0 torna a captura passiva: ela não segura a saída nem a taxa dela.
CONFIGURACAO = f"""[general]
bars = {BARRAS}
framerate = 30
[input]
method = pipewire
source = %s
active = 0
virtual = 1
[output]
method = raw
raw_target = /dev/stdout
data_format = ascii
ascii_max_range = {MAXIMO}
channels = mono
"""
# Sem dont-fallback e dont-reconnect, o WirePlumber liga o Cava ao microfone
# quando o nó do reprodutor some. A latência é a que não reduz o bloco da saída.
PROPRIEDADES = ('{ node.passive = true node.dont-fallback = true node.dont-reconnect = true '
                'node.dont-move = true node.latency = "2048/48000" }')


# O pai pode morrer antes de o setpriv pedir o sinal, que então nunca viria. O
# sh nasce depois do pedido, e o PPID dele diz se o pai ainda é o miniplayer.
CONFERE_PAI = '[ "$PPID" = "$1" ] || exit 1; shift; exec "$@"'


def com_morte_do_pai(comando, pai):
    """O comando, que morre com o pai ou nem começa se ele já morreu."""
    return ['setpriv', '--pdeathsig', 'KILL', '--', 'sh', '-c', CONFERE_PAI, 'sh', str(pai), *comando]


def achar_cava():
    """Caminho do Cava, ou vazio se ele faltar ou a animação estiver desligada."""
    if os.environ.get('JANGADA_MINIPLAYER_ANIMACAO') == '0':
        return ''
    return shutil.which('cava') or ''


def nome_permitido(nome):
    """O Cava lê "auto" e o fim ".monitor" como outra fonte."""
    return (isinstance(nome, str) and NOME_DE_NO.fullmatch(nome) is not None
            and nome not in ('auto', 'auto_input') and not nome.endswith('.monitor'))


def _propriedades(objeto):
    info = objeto.get('info')
    props = info.get('props') if isinstance(info, dict) else None
    return props if isinstance(props, dict) else {}


def _inteiro(valor):
    texto = str(valor) if isinstance(valor, (int, str)) and not isinstance(valor, bool) else ''
    return int(texto) if re.fullmatch('[0-9]{1,10}', texto, re.A) else None


def escolher_no(objetos, pid, nomes):
    """Nome do único nó de som do programa, ou vazio se houver dúvida.

    O PID decide; os nomes do programa só valem quando nenhum nó tem o PID.
    """
    if not isinstance(objetos, list):
        return ''
    objetos = [o for o in objetos if isinstance(o, dict)]
    clientes = {_inteiro(o.get('id')): _propriedades(o) for o in objetos
                if o.get('type') == 'PipeWire:Interface:Client'}
    clientes.pop(None, None)
    todos = [_propriedades(o) for o in objetos if o.get('type') == 'PipeWire:Interface:Node']
    # O PID e o nome do programa costumam estar só no cliente, dono do nó.
    nos = [{**clientes.get(_inteiro(p.get('client.id')), {}), **p}
           for p in todos if p.get('media.class') == CLASSE_DE_SAIDA]
    achados = [n for n in nos if pid and _inteiro(n.get('application.process.id')) == pid]
    if not achados:
        achados = [n for n in nos if any(
            isinstance(n.get(chave), str) and n[chave] in nomes
            for chave in ('application.id', 'application.name', 'application.process.binary'))]
    if len(achados) != 1:
        return ''
    nome = achados[0].get('node.name')
    if not nome_permitido(nome) or [p.get('node.name') for p in todos].count(nome) != 1:
        return ''
    return nome


def ler_linha(linha):
    """As 48 alturas, de 0 a 1, ou None se a linha não for exatamente isso."""
    if not LINHA.fullmatch(linha):
        return None
    return [min(int(valor), MAXIMO) / MAXIMO for valor in linha.rstrip(b';').split(b';')]


def ambiente_do_cava():
    ambiente = QProcessEnvironment.systemEnvironment()
    # PIPEWIRE_RATE e parecidas forçariam a taxa ou o destino.
    for nome in ambiente.keys():
        if nome.startswith('PIPEWIRE_') and nome not in ('PIPEWIRE_REMOTE', 'PIPEWIRE_RUNTIME_DIR'):
            ambiente.remove(nome)
    ambiente.insert('PIPEWIRE_PROPS', PROPRIEDADES)
    # O Cava cria shaders e temas na pasta de configuração mesmo com -p.
    ambiente.insert('XDG_CONFIG_HOME', '/dev/null')
    return ambiente


class Escuta(QObject):
    """Mantém um Cava ligado enquanto houver reprodutor a seguir.

    Há no máximo um processo por vez: o encerrado fica em _saindo até sair de
    fato, e só então a busca adiada começa.
    """

    barras = pyqtSignal(list)

    def __init__(self, cava, pai=None):
        super().__init__(pai)
        self._cava = cava
        self._alvo = None
        self._faixa = None
        self._processo = None
        self._saindo = None
        self._adiada = False
        self._pedido = 0
        self._falhas = 0
        self._saida = bytearray()
        self._espera = QTimer(self, singleShot=True)
        self._espera.timeout.connect(self._procurar)
        self._prazo = QTimer(self, singleShot=True)
        self._prazo.timeout.connect(self._falhou)

    def seguir(self, reprodutor, faixa=None):
        """Reprodutor a ouvir, ou None. Faixa nova renova as tentativas."""
        if reprodutor is self._alvo and (reprodutor is None or faixa == self._faixa):
            return
        if reprodutor is not self._alvo:
            self._parar()
        self._alvo, self._faixa, self._falhas = reprodutor, faixa, 0
        if reprodutor is not None and self._processo is None:
            self._procurar()

    def _parar(self):
        self._pedido += 1
        self._adiada = False
        self._espera.stop()
        self._prazo.stop()
        self._saida.clear()
        processo, self._processo = self._processo, None
        if processo is None:
            return
        if processo.state() == QProcess.ProcessState.NotRunning:
            processo.deleteLater()
        else:
            self._saindo = processo
            processo.kill()

    def encerrar(self):
        """Só para o fim do programa, com a janela já fechada: aqui se espera.

        Sem isso, o Qt destruiria o processo ainda em saída e emitiria finished.
        """
        self._parar()
        if self._saindo is not None:
            self._saindo.waitForFinished(1000)

    def _acabou(self, processo, atual):
        if processo is self._saindo:
            self._saindo = None
            processo.deleteLater()
            if self._adiada:
                self._procurar()
        elif processo is self._processo:
            atual()

    def _falhou(self):
        self._parar()
        if self._alvo is not None and self._falhas < len(ESPERAS):
            self._espera.start(ESPERAS[self._falhas])
            self._falhas += 1

    def _procurar(self):
        self._parar()
        if self._saindo is not None:
            self._adiada = True
            return
        pedido = self._pedido

        def identificado(pid, nomes):
            if pedido == self._pedido:
                self._prazo.start(PRAZO_DUMP)
                self._lancar(['pw-dump'], self._leu_dump, lambda: self._chegou_dump(pid, nomes))
        self._alvo.identificar(identificado)

    def _lancar(self, comando, leu, acabou, no=None):
        programa, *argumentos = com_morte_do_pai(comando, os.getpid())
        processo = self._processo = QProcess(self)
        processo.setStandardErrorFile(QProcess.nullDevice())
        # Um sinal atrasado do processo encerrado não chega ao seguinte.
        processo.readyReadStandardOutput.connect(lambda: leu() if processo is self._processo else None)
        processo.finished.connect(lambda: self._acabou(processo, acabou))
        # Sem ter começado, o processo não emite finished.
        processo.errorOccurred.connect(
            lambda erro: self._acabou(processo, self._falhou)
            if erro == QProcess.ProcessError.FailedToStart else None)
        if no is None:
            processo.start(programa, argumentos)
            return
        processo.setProcessEnvironment(ambiente_do_cava())
        # Memfd, e não um cano: o Cava abre a configuração mais de uma vez.
        memoria = os.memfd_create('jangada-cava')
        try:
            os.write(memoria, (CONFIGURACAO % no).encode())
            processo.setStandardInputFile(f'/proc/self/fd/{memoria}')
            processo.start(programa, argumentos)
        finally:
            os.close(memoria)

    def _leu_dump(self):
        self._saida += bytes(self._processo.readAllStandardOutput())
        if len(self._saida) > LIMITE_DUMP:
            self._falhou()

    def _chegou_dump(self, pid, nomes):
        self._leu_dump()
        if self._processo is None:
            return
        conteudo = bytes(self._saida)
        self._parar()
        try:
            no = escolher_no(json.loads(conteudo), pid, nomes)
        except (ValueError, RecursionError):
            no = ''
        if not no:
            self._falhou()
            return
        self._prazo.start(PRAZO_QUADRO)
        self._lancar([self._cava, '-p', '/dev/stdin'], self._leu_barras, self._falhou, no)

    def _leu_barras(self):
        *linhas, resto = (bytes(self._saida) + bytes(self._processo.readAllStandardOutput())).split(b'\n')
        # O pedaço guardado de uma linha enorme já basta para ela ser recusada.
        self._saida = bytearray(resto[:LIMITE_LINHA])
        # Se a janela atrasar, só o quadro mais novo interessa.
        valores = next(filter(None, map(ler_linha, reversed(linhas))), None)
        if valores is not None:
            self._prazo.start(PRAZO_QUADRO)
            self.barras.emit(valores)
