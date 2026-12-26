"""Limpeza do que vem de fora: propriedades do MPRIS e cores do tema.

Título, artista, álbum e endereço da capa são dado de terceiros. Tudo passa
por aqui antes de chegar à janela; valor de tipo errado vira ausência.
"""
from dataclasses import dataclass, field, replace
import math
import os
from pathlib import Path
import re
import stat

LIMITE_TEXTO = 300
LIMITE_ARTISTAS = 20
LIMITE_CORES = 65536
# Cem horas: acima disso o valor é lixo e o relógio não caberia na janela.
LIMITE_TEMPO = 360000
STATUS = ('Playing', 'Paused', 'Stopped')
# Controles, separadores de linha e marcas invisíveis ou de direção do texto.
INVISIVEIS = re.compile('[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff\ud800-\udfff]+')
COR = re.compile(r'^\s*@define-color\s+([a-z_]+)\s+(#[0-9a-fA-F]{6})\s*;', re.M | re.A)
# O DesktopEntry vira nome de arquivo e classe de janela: fora disto, é recusado.
ENTRADA = re.compile(r'[A-Za-z0-9_.-]{1,200}', re.A)
LIMITE_NOME = 40
CORES_PADRAO = {
    'superficie': '#14171a',
    'texto': '#e0e3e8',
    'texto_suave': '#9da4ae',
    'primaria': '#95cdf7',
    'texto_primario': '#00344e',
}


@dataclass(frozen=True)
class Faixa:
    id: str = ''
    titulo: str = ''
    artista: str = ''
    album: str = ''
    capa: str = ''
    duracao: float | None = None  # segundos


@dataclass(frozen=True)
class Estado:
    status: str = 'Stopped'
    faixa: Faixa = field(default_factory=Faixa)
    posicao: float | None = None  # segundos
    volume: float | None = None  # de 0 a 1
    controla: bool = False
    proxima: bool = False
    anterior: bool = False
    toca: bool = False
    pausa: bool = False

    @property
    def tocando(self):
        return self.status == 'Playing'

    @property
    def sem_faixa(self):
        """Aberto sem música escolhida: o qobine fica Paused, outros Stopped."""
        f = self.faixa
        return not (self.tocando or f.titulo or f.artista or f.album or f.duracao)

    @property
    def pode_proxima(self):
        return self.controla and self.proxima and not self.sem_faixa

    @property
    def pode_anterior(self):
        return self.controla and self.anterior and not self.sem_faixa

    @property
    def pode_alternar(self):
        return self.controla and (self.pausa if self.tocando else self.toca) and not self.sem_faixa

    @property
    def pode_volume(self):
        return self.controla and self.volume is not None


@dataclass(frozen=True)
class Programa:
    """O programa do reprodutor, para levar à janela dele."""
    nome: str = ''
    entrada: str = ''
    levanta: bool = False

    @property
    def alcancavel(self):
        return bool(self.entrada or self.levanta)


def texto(valor):
    if not isinstance(valor, str):
        return ''
    # O primeiro corte evita varrer um texto enorme; a folga cobre o que a limpeza tira.
    limpo = INVISIVEIS.sub(' ', valor[:LIMITE_TEXTO * 4])
    return ' '.join(limpo.split())[:LIMITE_TEXTO]


def artistas(valor):
    if isinstance(valor, str):
        return texto(valor)
    if not isinstance(valor, (list, tuple)):
        return ''
    nomes = [texto(nome) for nome in valor[:LIMITE_ARTISTAS]]
    return ', '.join(nome for nome in nomes if nome)[:LIMITE_TEXTO]


def endereco(valor):
    """Endereço longo demais é recusado: cortado, seria outro endereço."""
    return valor if isinstance(valor, str) and len(valor) <= LIMITE_TEXTO else ''


def numero(valor):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    try:
        valor = float(valor)
    except OverflowError:
        return None
    return valor if math.isfinite(valor) else None


def tempo(valor):
    """Microssegundos do MPRIS para segundos."""
    valor = numero(valor)
    if valor is None or not 0 <= valor <= LIMITE_TEMPO * 1e6:
        return None
    return valor / 1e6


def volume(valor):
    valor = numero(valor)
    return None if valor is None else min(1.0, max(0.0, valor))


def faixa(metadados):
    if not isinstance(metadados, dict):
        return Faixa()
    return Faixa(
        id=texto(metadados.get('mpris:trackid')),
        titulo=texto(metadados.get('xesam:title')),
        artista=artistas(metadados.get('xesam:artist')),
        album=texto(metadados.get('xesam:album')),
        capa=endereco(metadados.get('mpris:artUrl')),
        duracao=tempo(metadados.get('mpris:length')) or None,
    )


def programa(propriedades, reserva):
    """Programa pelas propriedades da raiz do MPRIS; sem Identity, o nome é a reserva."""
    entrada = propriedades.get('DesktopEntry')
    return Programa(
        nome=(texto(propriedades.get('Identity')) or reserva)[:LIMITE_NOME],
        entrada=entrada if isinstance(entrada, str) and ENTRADA.fullmatch(entrada) else '',
        levanta=propriedades.get('CanRaise') is True,
    )


CAMPOS = {
    'PlaybackStatus': ('status', lambda v: v if isinstance(v, str) and v in STATUS else 'Stopped'),
    'Metadata': ('faixa', faixa),
    'Position': ('posicao', tempo),
    'Volume': ('volume', volume),
    'CanControl': ('controla', lambda v: v is True),
    'CanGoNext': ('proxima', lambda v: v is True),
    'CanGoPrevious': ('anterior', lambda v: v is True),
    'CanPlay': ('toca', lambda v: v is True),
    'CanPause': ('pausa', lambda v: v is True),
}


def aplicar(estado, propriedades):
    """Estado novo com as propriedades recebidas; as ausentes ficam como estavam."""
    if not isinstance(propriedades, dict):
        return estado
    mudancas = {campo: limpar(propriedades[nome])
                for nome, (campo, limpar) in CAMPOS.items() if nome in propriedades}
    nova = mudancas.get('faixa', estado.faixa)
    trocou = (nova.id, nova.titulo) != (estado.faixa.id, estado.faixa.titulo)
    if trocou and 'posicao' not in mudancas:
        mudancas['posicao'] = 0.0
    return replace(estado, **mudancas)


def relogio(segundos):
    if segundos is None:
        return '-:--'
    minutos, s = divmod(int(segundos), 60)
    horas, m = divmod(minutos, 60)
    return f'{horas}:{m:02}:{s:02}' if horas else f'{m}:{s:02}'


def arquivo_cores():
    base = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
    return Path(base) / 'jangada/waybar/cores.css'


def carregar_cores():
    cores = dict(CORES_PADRAO)
    try:
        # Sem O_NONBLOCK, um FIFO nesse caminho travaria a janela.
        with open(os.open(arquivo_cores(), os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC),
                  encoding='utf-8', errors='replace') as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                return cores
            conteudo = f.read(LIMITE_CORES)
    except OSError:
        return cores
    cores.update((nome, valor) for nome, valor in COR.findall(conteudo) if nome in cores)
    return cores
