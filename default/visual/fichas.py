"""Paleta validada; contraste insuficiente usa a reserva do mesmo modo."""

import json
import os
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
PADRAO = json.loads(Path(__file__).with_name('padrao.json').read_text())
ESTADOS = {
    'dark': {'Executando': '#85baff', 'Em revisão': '#c9b6f2', 'Concluída': '#96d6a8',
             'Bloqueada': '#f2c66d', 'Falhou': '#f09d93'},
    'light': {'Executando': '#005a9c', 'Em revisão': '#65408f', 'Concluída': '#22633a',
              'Bloqueada': '#715400', 'Falhou': '#a12d2b'}}
ICONES = {'Planejada': '○', 'Pronta': '●', 'Executando': '↻', 'Em revisão': '⌕',
          'Concluída': '✓', 'Bloqueada': 'Ⅱ', 'Falhou': '×', 'Cancelada': '−'}


def contraste(a, b):
    def luminancia(cor):
        canais = [int(cor[i:i+2], 16) / 255 for i in (1, 3, 5)]
        canais = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in canais]
        return sum(v * peso for v, peso in zip(canais, (0.2126, 0.7152, 0.0722)))
    menor, maior = sorted((luminancia(a), luminancia(b)))
    return (maior + 0.05) / (menor + 0.05)


def _pares(modo, cores):
    pares = [('texto', 'superficie'), ('texto_suave', 'superficie'),
             ('texto', 'superficie_elevada'), ('texto_suave', 'superficie_elevada'),
             ('primaria', 'superficie'), ('texto_primario', 'primaria'), ('atencao', 'superficie')]
    valores = [(a, cores[a], b, cores[b]) for a, b in pares]
    valores.extend((estado, cor, fundo, cores[fundo])
                   for estado, cor in ESTADOS[modo].items()
                   for fundo in ('superficie', 'superficie_elevada'))
    return valores


def _analisar(dados):
    """Por modo: None se aceito, ('formato', motivo) ou ('contraste', pares reprovados)."""
    achados = {}
    for modo, reserva in PADRAO.items():
        cores = dados.get(modo) if isinstance(dados, dict) else None
        if not isinstance(dados, dict):
            achados[modo] = ('formato', 'o conteúdo do arquivo não é um objeto JSON com os modos dark e light')
            continue
        if not isinstance(cores, dict):
            achados[modo] = ('formato', 'o arquivo não tem o objeto de cores deste modo')
            continue
        ruins = [k for k in reserva if not isinstance(cores.get(k), str)
                 or not re.fullmatch('#[0-9a-fA-F]{6}', cores[k])]
        if ruins:
            achados[modo] = ('formato', 'campos ausentes ou fora do formato #RRGGBB: ' + ', '.join(ruins))
            continue
        reprovados = [(a, cor_a, b, cor_b, contraste(cor_a, cor_b)) for a, cor_a, b, cor_b in _pares(modo, cores)]
        reprovados = [par for par in reprovados if par[4] < 4.5]
        achados[modo] = ('contraste', reprovados) if reprovados else None
    return achados


def diagnosticar(dados):
    erros = []
    for modo, achado in _analisar(dados).items():
        if achado is None:
            continue
        if achado[0] == 'formato':
            erros.append(f'{modo}: formato de cores inválido')
            continue
        for a, cor_a, b, cor_b, razao in achado[1]:
            erros.append(f'{modo}: {a} ({cor_a}) / {b} ({cor_b}): '
                         f'contraste {razao:.3f}:1, mínimo 4.5:1')
    return erros


def _razao(valor):
    # Trunca em vez de arredondar: uma razão abaixo de 4,5 nunca aparece como 4,50.
    return f'{int(valor * 100) / 100:.2f}'.replace('.', ',')


def diagnosticar_modos(dados):
    """Por modo: None se aceito ou {'causa': 'formato' | 'contraste', 'texto': motivo legível}."""
    diagnostico = {}
    for modo, achado in _analisar(dados).items():
        if achado is None:
            diagnostico[modo] = None
        elif achado[0] == 'formato':
            diagnostico[modo] = {'causa': 'formato', 'texto': achado[1]}
        else:
            a, cor_a, b, cor_b, razao = achado[1][0]
            texto = (f'contraste insuficiente entre {a} ({cor_a}) e {b} ({cor_b}): '
                     f'{_razao(razao)}:1, mínimo 4,5:1')
            if len(achado[1]) > 1:
                outros = len(achado[1]) - 1
                texto += f'; mais {outros} {"par reprovado" if outros == 1 else "pares reprovados"}'
            diagnostico[modo] = {'causa': 'contraste', 'texto': texto}
    return diagnostico


def validar(dados):
    erros = diagnosticar(dados)
    return {modo: dict(reserva) if any(erro.startswith(modo + ':') for erro in erros)
            else {k: dados[modo][k] for k in reserva}
            for modo, reserva in PADRAO.items()}


def _caminho_padrao():
    return Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'jangada/fichas.json'


def carregar_com_diagnostico(caminho=None):
    """Cores aceitas, como carregar(), e o diagnóstico de cada modo vindo da mesma leitura.

    Diagnóstico por modo: None quando as fichas do modo foram aceitas; senão
    {'causa': 'ausente' | 'leitura' | 'formato' | 'contraste', 'texto': motivo}.
    Só o estado do arquivo agora conta: fichas válidas, mesmo iguais à reserva, não geram aviso.
    """
    caminho = Path(caminho or _caminho_padrao())
    falha = None
    try:
        dados = json.loads(caminho.read_text())
    except FileNotFoundError:
        dados, falha = {}, {'causa': 'ausente', 'texto': f'o arquivo {caminho.name} não existe'}
    except OSError:
        dados, falha = {}, {'causa': 'leitura', 'texto': f'não foi possível ler o arquivo {caminho.name}'}
    except ValueError:
        dados, falha = {}, {'causa': 'leitura', 'texto': f'o arquivo {caminho.name} não contém JSON válido'}
    diagnostico = {modo: dict(falha) for modo in PADRAO} if falha else diagnosticar_modos(dados)
    return validar(dados), diagnostico


def carregar(caminho=None):
    return carregar_com_diagnostico(caminho)[0]


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('uso: fichas.py ARQUIVO | --json')
    if sys.argv[1:] == ['--json']:
        print(json.dumps(carregar()))
        sys.exit(0)
    caminho = Path(sys.argv[1])
    try:
        originais = json.loads(caminho.read_text())
    except (OSError, ValueError):
        originais = {}
    dados = validar(originais)
    if dados != originais:
        caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + '\n')
        print('jangada-tema: paleta inválida ou contraste insuficiente; usada paleta de reserva.', file=sys.stderr)
