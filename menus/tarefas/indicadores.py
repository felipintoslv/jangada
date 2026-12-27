"""Leitura e formatação de jangada-indicadores --json para as consultas da Central."""
import json
import math
import re

from dados import LIMITE, do_modo

SEM_DADO = 'sem dado'
CONTROLE = re.compile('[\x00-\x1f\x7f-\x9f‎‏‪-‮⁦-⁩]')
LISTAS = ('tarefas', 'revisores', 'local_vs_agy')
ORIGENS = {'sessao': 'registro do agente', 'protegida': 'registro protegido'}


def texto(valor, limite=200):
    if not isinstance(valor, str) or not valor:
        return SEM_DADO
    limpo = CONTROLE.sub('', valor)[:limite]
    return limpo or SEM_DADO


def resultado(valor, registro):
    """Texto do resultado de uma rodada ou tarefa; o desconhecido aparece como veio."""
    # Comparação exata: APROVADO_PROVEDOR_UNICO, do parecer, contém APROVADO.
    rotulo = 'aprovada só pelo próprio provedor' if valor == 'aprovado_provedor_unico' else texto(valor)
    return f'{rotulo} (não é independente)' if do_modo(registro) else rotulo


def ultimo_resultado(tarefa):
    valor = tarefa.get('ultimo_resultado')
    return SEM_DADO if texto(valor) == SEM_DADO else resultado(valor, tarefa)


def numero(valor):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor):
        return None
    return valor if valor >= 0 else None


def inteiro(valor):
    n = numero(valor)
    return SEM_DADO if n is None else f'{round(n):,}'.replace(',', '.')


def tempo(segundos):
    s = numero(segundos)
    if s is None:
        return SEM_DADO
    if s < 60:
        return f'{s:.1f} s'.replace('.', ',') if s < 10 and s != int(s) else f'{round(s)} s'
    minutos, resto = divmod(round(s), 60)
    if minutos < 60:
        return f'{minutos} min' + (f' {resto} s' if resto else '')
    horas, minutos = divmod(minutos, 60)
    return f'{horas} h' + (f' {minutos} min' if minutos else '')


def origem(valor):
    return ORIGENS.get(valor, SEM_DADO) if isinstance(valor, str) else SEM_DADO


def finito(texto):
    valor = float(texto)
    if not math.isfinite(valor):
        raise ValueError('número fora do intervalo')
    return valor


def recusar_constante(nome):
    raise ValueError(nome)


def ler(bruto):
    """Valida o contrato da versão 1; devolve as três listas de objetos."""
    if len(bruto) > LIMITE:
        raise ValueError('A saída excedeu o limite de leitura.')
    try:
        dados = json.loads(bruto, parse_float=finito, parse_constant=recusar_constante)
    except (ValueError, RecursionError) as erro:
        raise ValueError('A saída não é JSON válido.') from erro
    if not isinstance(dados, dict) or type(dados.get('versao')) is not int:
        raise ValueError('A saída não traz a versão do contrato.')
    if dados['versao'] != 1:
        raise ValueError(f'Versão {dados["versao"]} do contrato não é lida por esta Central.')
    for campo in LISTAS:
        lista = dados.get(campo)
        if not isinstance(lista, list) or len(lista) > 4096 or any(not isinstance(r, dict) for r in lista):
            raise ValueError('A saída não traz as listas esperadas.')
    return {campo: dados[campo] for campo in LISTAS}


def tokens_da_tarefa(tarefa):
    t = tarefa.get('tokens') if isinstance(tarefa.get('tokens'), dict) else {}
    return t, numero(t.get('entrada')), numero(t.get('saida'))
