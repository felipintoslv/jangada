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


def diagnosticar(dados):
    erros = []
    for modo, reserva in PADRAO.items():
        cores = dados.get(modo) if isinstance(dados, dict) else None
        if (not isinstance(cores, dict) or any(not isinstance(cores.get(k), str)
                or not re.fullmatch('#[0-9a-fA-F]{6}', cores[k]) for k in reserva)):
            erros.append(f'{modo}: formato de cores inválido')
            continue
        pares = [('texto', 'superficie'), ('texto_suave', 'superficie'),
                 ('texto', 'superficie_elevada'), ('texto_suave', 'superficie_elevada'),
                 ('primaria', 'superficie'), ('texto_primario', 'primaria'), ('atencao', 'superficie')]
        valores = [(a, cores[a], b, cores[b]) for a, b in pares]
        valores.extend((estado, cor, fundo, cores[fundo])
                       for estado, cor in ESTADOS[modo].items()
                       for fundo in ('superficie', 'superficie_elevada'))
        for a, cor_a, b, cor_b in valores:
            razao = contraste(cor_a, cor_b)
            if razao < 4.5:
                erros.append(f'{modo}: {a} ({cor_a}) / {b} ({cor_b}): '
                             f'contraste {razao:.3f}:1, mínimo 4.5:1')
    return erros


def validar(dados):
    erros = diagnosticar(dados)
    return {modo: dict(reserva) if any(erro.startswith(modo + ':') for erro in erros)
            else {k: dados[modo][k] for k in reserva}
            for modo, reserva in PADRAO.items()}


def carregar(caminho=None):
    caminho = caminho or Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'jangada/fichas.json'
    try:
        dados = json.loads(Path(caminho).read_text())
    except (OSError, ValueError):
        dados = {}
    return validar(dados)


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
