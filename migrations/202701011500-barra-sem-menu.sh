#!/usr/bin/env bash
# O jangada-menu e o botão custom/menu saíram do padrão em 01/01/2027: o
# SUPER + Esc abre o jangada-energia e o histórico da área de transferência é o
# jangada-area-transferencia. Esta migração tira o botão das listas de módulos
# e o bloco de definição da cópia pessoal da barra. Comentários, espaços e
# módulos próprios ficam como estão.
# Só sai a definição padrão: clique que apenas chama o jangada-menu, botão
# direito ausente ou que apenas chama o jangada-terminal, e nenhum outro
# comando. Outra definição, ou a que falta na barra, fica com aviso.
# Roda de novo sem efeito. Formato que não for entendido, ou arquivo que na
# verdade fica fora da pasta do jangada (link simbólico), sai com aviso, sem
# mudar nada.
set -euo pipefail
# shellcheck source=install/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../install/lib.sh"
alvo="$JANGADA_CONFIG/waybar/config.jsonc"
[[ -f "$alvo" ]] || { ok "sem cópia própria da barra; nada a migrar"; exit 0; }
# Conferido antes de abrir: conteúdo de fora da pasta não é lido.
if ! real="$(realpath -- "$alvo")" || ! raiz="$(realpath -- "$JANGADA_CONFIG")"; then
  aviso "não consegui resolver $alvo; nada mudou"
  exit 0
fi
if [[ "$real" != "$raiz"/* ]]; then
  aviso "$alvo leva a $real, fora de $JANGADA_CONFIG, e nada mudou"
  exit 0
fi
novo="$(mktemp)"
trap 'rm -f "$novo"' EXIT
if ! saida="$(python3 -I - "$real" "$novo" <<'PY' 2>&1
import json
from pathlib import Path
import re
import sys

# Posições dos tokens preservam comentários, espaços e comandos pessoais.
PADRAO = r'\s+|//[^\r\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|[{}\[\]:,]|[^\s{}\[\]:,"/]+|["/]'
MODULO = 'custom/menu'
LISTAS = ('modules-left', 'modules-center', 'modules-right')
# Comentário que o padrão punha logo acima do bloco, nas duas versões.
COMENTARIOS = [[f'// Ponto de entrada do menu central do jangada na barra{fim}.',
                '// Clique abre o menu fuzzel; clique direito abre o terminal.']
               for fim in ('', ' (Omarchy best practice)')]


def chamada(programa):
    """Só a chamada direta, sem argumentos; com ; & | ou $( ) é pessoal."""
    nome = r'(?:[\w.$~{}/+@,%s-]*/)?' + programa
    solto, aspas = nome % '', nome % ' '
    return re.compile(rf'\s*(?:setsid +-f +)?(?:{solto}|"{aspas}"|\'{aspas}\')\s*')


MENU, TERMINAL = chamada('jangada-menu'), chamada('jangada-terminal')


def sem_repeticao(pares):
    dados = dict(pares)
    if len(dados) != len(pares):
        raise ValueError('há uma chave repetida')
    return dados


def ler(texto):
    """Tokens com significado e os dados, aceitando vírgula antes de fechar."""
    tokens = [m for m in re.finditer(PADRAO, texto)
              if not m[0].isspace() and not m[0].startswith(('//', '/*'))]
    limpo = ' '.join(t[0] for i, t in enumerate(tokens)
                     if not (t[0] == ',' and i + 1 < len(tokens) and tokens[i + 1][0] in ('}', ']')))
    dados = json.loads(limpo, object_pairs_hook=sem_repeticao)
    if not isinstance(dados, (dict, list)):
        raise ValueError('a configuração não é um objeto nem uma lista')
    return tokens, dados


def barras(dados):
    return [b for b in (dados if isinstance(dados, list) else [dados]) if isinstance(b, dict)]


def listas(barra):
    """As listas de módulos da barra e dos grupos dela, por caminho."""
    saida = {(c,): barra[c] for c in LISTAS if isinstance(barra.get(c), list)}
    for chave, valor in barra.items():
        if chave.startswith('group/') and isinstance(valor, dict) and isinstance(valor.get('modules'), list):
            saida[chave, 'modules'] = valor['modules']
    return saida


def posicoes(tokens):
    """Para cada barra, caminho -> (primeiro token da chave, início e fim do valor)."""
    pilha, fins, raizes = [], {}, []
    for i, token in enumerate(tokens):
        if token[0] in ('{', '['):
            if token[0] == '{' and (not pilha or pilha == [0] and tokens[0][0] == '['):
                raizes.append(i)
            pilha.append(i)
        elif token[0] in ('}', ']'):
            fins[pilha.pop()] = i

    def campos(abre, antes=()):
        saida, i = {}, abre + 1
        while i < fins[abre]:
            if tokens[i][0] == ',':
                i += 1
                continue
            fim = fins.get(i + 2, i + 2)
            caminho = (*antes, json.loads(tokens[i][0]))
            saida[caminho] = (i, i + 2, fim)
            if not antes and tokens[i + 2][0] == '{':
                saida |= campos(i + 2, caminho)
            i = fim + 1
        return saida

    return [campos(raiz) for raiz in raizes]


def definicao_padrao(definicao):
    if not isinstance(definicao, dict):
        return False
    cliques = {'on-click': MENU, 'on-click-right': TERMINAL}
    if any(c.startswith(('exec', 'on-', 'menu')) and c not in cliques for c in definicao):
        return False
    return 'on-click' in definicao and all(
        isinstance(definicao[c], str) and regra.fullmatch(definicao[c])
        for c, regra in cliques.items() if c in definicao)


def linha_inteira(texto, inicio, fim):
    """Amplia o trecho à linha toda quando ele está sozinho na linha."""
    comeco = texto.rfind('\n', 0, inicio) + 1
    final = texto.find('\n', fim)
    final = len(texto) if final < 0 else final
    if texto[comeco:inicio].strip() or texto[fim:final].strip():
        return inicio, fim
    return comeco, min(final + 1, len(texto))


def com_comentario(texto, inicio):
    """Inclui no corte o comentário do padrão logo acima do bloco."""
    linhas = texto[:inicio].split('\n')
    # O que sobra na linha do bloco só pode ser o recuo.
    if linhas.pop().strip():
        return inicio
    for comentario in COMENTARIOS:
        acima = linhas[-len(comentario):]
        if [linha.strip() for linha in acima] == comentario:
            return texto.rfind('\n', 0, inicio) + 1 - sum(len(linha) + 1 for linha in acima)
    return inicio


def trecho(texto, tokens, primeiro, ultimo):
    """Cortes do item tokens[primeiro..ultimo] com a vírgula vizinha."""
    inicio, fim = tokens[primeiro].start(), tokens[ultimo].end()
    if tokens[ultimo + 1][0] == ',':
        virgula = tokens[ultimo + 1]
        if texto[fim:virgula.start()].strip():
            return [(virgula.start(), virgula.end()), linha_inteira(texto, inicio, fim)]
        inicio, fim = linha_inteira(texto, inicio, virgula.end())
        if fim == virgula.end():
            while texto[fim] in ' \t':
                fim += 1
        return [(inicio, fim)]
    if tokens[primeiro - 1][0] == ',':
        virgula = tokens[primeiro - 1]
        if not texto[virgula.end():inicio].strip():
            return [(virgula.start(), fim)]
        return [(virgula.start(), virgula.end()), linha_inteira(texto, inicio, fim)]
    return [linha_inteira(texto, inicio, fim)]


def linha_em_branco_antes(texto, inicio):
    if inicio == 0 or texto[inicio - 1] != '\n':
        return False
    comeco = texto.rfind('\n', 0, inicio - 1) + 1
    return not texto[comeco:inicio - 1].strip()


def ultima_ocorrencia(texto, limpar):
    """Cortes da última ocorrência nas barras a limpar, ou [] quando não há."""
    tokens, dados = ler(texto)
    ocorrencias = []
    for n, (campos, barra) in enumerate(zip(posicoes(tokens), barras(dados), strict=True)):
        if n not in limpar:
            continue
        if (MODULO,) in campos:
            primeiro, _, ultimo = campos[MODULO,]
            ocorrencias.append((primeiro, ultimo, True))
        for caminho in listas(barra):
            _, inicio, fim = campos[caminho]
            # Item da lista que não é texto pode ter tokens próprios iguais.
            fundo = 0
            for k in range(inicio + 1, fim):
                fundo += (tokens[k][0] in ('{', '[')) - (tokens[k][0] in ('}', ']'))
                if not fundo and tokens[k][0].startswith('"') and json.loads(tokens[k][0]) == MODULO:
                    ocorrencias.append((k, k, False))
    if not ocorrencias:
        return []
    primeiro, ultimo, bloco = max(ocorrencias)
    cortes = trecho(texto, tokens, primeiro, ultimo)
    if bloco:
        inicio, fim = cortes[-1]
        cortes[-1] = (com_comentario(texto, inicio), fim)
    return cortes


try:
    original = texto = Path(sys.argv[1]).read_bytes().decode('utf-8')
    esperado = ler(original)[1]
    limpar, pessoal, falta = set(), False, False
    for n, barra in enumerate(barras(esperado)):
        usado = any(MODULO in itens for itens in listas(barra).values())
        if MODULO in barra:
            if not definicao_padrao(barra[MODULO]):
                pessoal = True
                continue
            limpar.add(n)
            del barra[MODULO]
            for itens in listas(barra).values():
                itens[:] = [m for m in itens if m != MODULO]
        elif usado:
            falta = True
    # Uma ocorrência por vez: com o módulo repetido, os cortes vizinhos
    # dividiriam a mesma vírgula se saíssem todos do texto original.
    while cortes := ultima_ocorrencia(texto, limpar):
        for inicio, fim in sorted(cortes, reverse=True):
            # Sem o bloco, as linhas em branco de antes e de depois ficariam juntas.
            vazia = re.compile(r'\r?\n').match(texto, fim)
            if vazia and texto[fim - 1] == '\n' and linha_em_branco_antes(texto, inicio):
                fim = vazia.end()
            texto = texto[:inicio] + texto[fim:]
    # Garantia contra apagar módulo pessoal: lido como JSON, o resultado só
    # pode diferir do original pela falta do custom/menu das barras limpas.
    if json.dumps(ler(texto)[1]) != json.dumps(esperado):
        raise ValueError('a edição mudaria mais do que o custom/menu')
    if texto != original:
        Path(sys.argv[2]).write_bytes(texto.encode('utf-8'))
except (ValueError, LookupError, RecursionError, OSError) as erro:
    print(erro)
    sys.exit(3)
if pessoal:
    print('custom/menu pessoal mantido; o jangada-menu não existe mais, confira se o botão ainda serve')
if falta:
    print('custom/menu mantido sem definição na barra, talvez por estar em outro arquivo (include)')
PY
)"; then
  aviso "não entendi $alvo e nada mudou: ${saida##*$'\n'}"
  aviso "se a barra ainda tem o botão do jangada-menu, retire o custom/menu à mão"
  exit 0
fi
[[ -z "$saida" ]] || while IFS= read -r linha; do aviso "$linha: $alvo"; done <<<"$saida"
[[ -s "$novo" ]] || { ok "nenhum botão padrão do jangada-menu na barra; nada a migrar"; exit 0; }
gravar_configuracao "$novo" "$alvo" || {
  codigo=$?
  ((codigo == 2)) && exit 0
  exit "$codigo"
}
if simulando; then
  ok "[simulação] o botão do jangada-menu sairia da barra: $alvo"
else
  ok "botão do jangada-menu retirado da barra: $alvo"
fi
