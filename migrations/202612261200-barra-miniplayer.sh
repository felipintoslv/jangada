#!/usr/bin/env bash
# A barra ganhou em 26/12/2026 o custom/miniplayer, que mostra a música em uso.
# Esta migração põe o módulo na cópia pessoal da barra, depois do
# custom/agentes ou, sem ele, no fim da lista da esquerda. Comentários, ordem e
# módulos próprios ficam como estão.
# Um custom/midia que só chame o jangada-midia, comando que não existe, é
# trocado no mesmo lugar. Se o comando existir na máquina, ou se o módulo
# chamar outra coisa, ele é pessoal e fica.
# Barra que já cita o custom/miniplayer não muda, então roda de novo sem
# efeito. Formato que não for entendido, ou arquivo que na verdade fica fora da
# pasta do jangada (link simbólico), sai com aviso, sem mudar nada.
set -euo pipefail
# shellcheck source=install/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/../install/lib.sh"
alvo="$JANGADA_CONFIG/waybar/config.jsonc"
[[ -f "$alvo" ]] || { ok "sem cópia própria da barra; nada a migrar"; exit 0; }
novo="$(mktemp)"
trap 'rm -f "$novo"' EXIT
if ! motivo="$(python3 -I - "$alvo" "$novo" <<'PY' 2>&1
import json
import os
from pathlib import Path
import re
import shutil
import sys

# Posições dos tokens preservam comentários, espaços e comandos pessoais.
PADRAO = r'\s+|//[^\r\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|[{}\[\]:,]|[^\s{}\[\]:,"]+|"'
MODULO, MIDIA, VIZINHO = 'custom/miniplayer', 'custom/midia', 'custom/agentes'
LISTAS = ('modules-left', 'modules-center', 'modules-right')
DEFINICAO = {
    'exec': 'exec $JANGADA_PATH/bin/jangada-miniplayer-barra',
    'return-type': 'json',
    'format': '{}',
    'on-click': 'setsid -f $JANGADA_PATH/bin/jangada-miniplayer',
    'on-click-right': 'setsid -f $JANGADA_PATH/bin/jangada-miniplayer-barra tocar',
    'on-scroll-up': '$JANGADA_PATH/bin/jangada-miniplayer-barra proxima',
    'on-scroll-down': '$JANGADA_PATH/bin/jangada-miniplayer-barra anterior',
    'tooltip': True,
}
COMENTARIO = (
    '// Música em uso, no mesmo reprodutor do miniplayer. Clique mostra ou esconde',
    '// o miniplayer, botão direito toca ou pausa e a rolagem troca de faixa. Sem',
    '// música o texto fica vazio e a waybar recolhe o módulo. O exec na frente',
    '// faz da waybar o pai do processo, que assim termina junto com ela.',
)
# Só a chamada direta; dentro de outro comando, com ; & | ou $( ), é pessoal.
CHAMADA = re.compile(r'\s*(?:exec +|setsid +-f +)?"?((?:[\w.$~{}-]*/)*jangada-midia)"?(?: +[\w-]+)*\s*')


def comentario(token):
    return token[0].startswith(('//', '/*'))


def ler(texto):
    """Tokens com significado e os dados, aceitando vírgula antes de fechar."""
    tokens = [m for m in re.finditer(PADRAO, texto) if not m[0].isspace() and not comentario(m)]
    limpo = ''.join(t[0] for i, t in enumerate(tokens)
                    if not (t[0] == ',' and i + 1 < len(tokens) and tokens[i + 1][0] in ('}', ']')))
    return tokens, json.loads(limpo, object_pairs_hook=sem_repeticao)


def sem_repeticao(pares):
    dados = dict(pares)
    if len(dados) != len(pares):
        raise ValueError('há uma chave repetida')
    return dados


def barras(tokens):
    """Para cada barra, os campos: chave -> (chave, primeiro e último token do valor)."""
    pilha, fins, raizes = [], {}, []
    for i, token in enumerate(tokens):
        if token[0] in ('{', '['):
            if token[0] == '{' and (not pilha or pilha == [0] and tokens[0][0] == '['):
                raizes.append(i)
            pilha.append(i)
        elif token[0] in ('}', ']'):
            fins[pilha.pop()] = i
    saida = []
    for raiz in raizes:
        campos, i = {}, raiz + 1
        while i < fins[raiz]:
            if tokens[i][0] == ',':
                i += 1
                continue
            fim = fins.get(i + 2, i + 2)
            campos[json.loads(tokens[i][0])] = (i, i + 2, fim)
            i = fim + 1
        saida.append((raiz, campos))
    return saida


def midia_morta(definicao):
    """Só chama o jangada-midia, e ele não existe nesta máquina."""
    if not isinstance(definicao, dict) or not isinstance(definicao.get('exec'), str):
        return False
    comandos = [v for k, v in definicao.items() if k.startswith(('exec', 'on-')) and k != 'exec-on-event']
    for comando in comandos:
        chamada = CHAMADA.fullmatch(comando) if isinstance(comando, str) else None
        if not chamada:
            return False
        caminho = os.path.expanduser(os.path.expandvars(chamada[1]))
        if shutil.which(caminho) or os.path.exists(caminho):
            return False
    return True


def recuo(texto, posicao):
    """O espaço antes da posição, ou None se ela não abre a linha."""
    antes = texto[texto.rfind('\n', 0, posicao) + 1:posicao]
    return antes if not antes.strip() else None


def depois_do_comentario(texto, posicao):
    """Fim da linha, se até lá só há espaço e comentário; senão, a própria posição."""
    fim = posicao
    for token in re.compile(PADRAO).finditer(texto, posicao):
        if '\n' in token[0]:
            return fim if token[0].isspace() else posicao
        if not token[0].isspace() and not comentario(token):
            return posicao
        if comentario(token):
            fim = token.end()
    return posicao


def acrescentar(texto, tokens, ultimo, novo):
    """Edições que põem um elemento, em linha própria, depois de tokens[ultimo]."""
    fim = tokens[ultimo].end()
    if tokens[ultimo + 1][0] == ',':
        return [(p := depois_do_comentario(texto, tokens[ultimo + 1].end()), p, novo + ',')]
    p = depois_do_comentario(texto, fim)
    # Sem comentário no meio, a vírgula e o elemento entram juntos.
    return [(p, p, ',' + novo)] if p == fim else [(fim, fim, ','), (p, p, novo)]


def bloco(margem, nl):
    corpo = json.dumps({MODULO: DEFINICAO}, ensure_ascii=False, indent=2).split('\n')[1:-1]
    return (nl + margem).join([*COMENTARIO, *(linha[2:] for linha in corpo)])


def editar(texto, dados):
    """Edições do texto e, nos dados, o resultado que elas precisam dar."""
    tokens, _ = ler(texto)
    nl = '\r\n' if '\r\n' in texto else '\n'
    lista = [b for b in (dados if isinstance(dados, list) else [dados]) if isinstance(b, dict)]
    edicoes, sem_lista = [], False
    for (raiz, campos), barra in zip(barras(tokens), lista, strict=True):
        nomes = {chave: barra[chave] for chave in LISTAS if isinstance(barra.get(chave), list)}
        if MODULO in barra or any(MODULO in itens for itens in nomes.values()):
            continue
        morta = midia_morta(barra.get(MIDIA))
        antigo = MIDIA if morta and any(MIDIA in itens for itens in nomes.values()) else None
        ancora = antigo or VIZINHO
        chave = next((c for c, itens in nomes.items() if ancora in itens), None)
        if chave is None:
            if not nomes.get('modules-left'):
                sem_lista = True
                continue
            chave, ancora = 'modules-left', nomes['modules-left'][-1]
        _, inicio, fim = campos[chave]
        if any(not isinstance(item, str) for item in nomes[chave]):
            raise ValueError(f'há um item que não é texto em {chave}')
        posicoes = [k for k in range(inicio + 1, fim) if tokens[k][0] != ',']
        indice = nomes[chave].index(ancora)
        if ancora == antigo:
            alvo = tokens[posicoes[indice]]
            edicoes.append((alvo.start(), alvo.end(), json.dumps(MODULO)))
            barra[chave][indice] = MODULO
        else:
            if chave == 'modules-left' and ancora != VIZINHO:
                indice = len(posicoes) - 1
            alvo = tokens[posicoes[indice]]
            margem = recuo(texto, alvo.start())
            if margem is None:
                edicoes.append((alvo.end(), alvo.end(), f', {json.dumps(MODULO)}'))
            else:
                edicoes += acrescentar(texto, tokens, posicoes[indice], nl + margem + json.dumps(MODULO))
            barra[chave].insert(indice + 1, MODULO)

        if morta:
            primeiro, _, ultimo = campos[MIDIA]
            margem = recuo(texto, tokens[primeiro].start()) or '  '
            edicoes.append((tokens[primeiro].start(), tokens[ultimo].end(), bloco(margem, nl)))
            del barra[MIDIA]
        elif VIZINHO in campos:
            primeiro, _, ultimo = campos[VIZINHO]
            margem = recuo(texto, tokens[primeiro].start()) or '  '
            edicoes += acrescentar(texto, tokens, ultimo, nl * 2 + margem + bloco(margem, nl))
        else:
            p = depois_do_comentario(texto, tokens[raiz].end())
            edicoes.append((p, p, f'{nl}  {bloco("  ", nl)},{nl}'))
        barra[MODULO] = DEFINICAO
    return edicoes, sem_lista


try:
    original = texto = Path(sys.argv[1]).read_bytes().decode('utf-8')
    esperado = ler(original)[1]
    if not isinstance(esperado, (dict, list)):
        raise ValueError('a configuração não é um objeto nem uma lista')
    edicoes, sem_lista = editar(original, esperado)
    # De trás para a frente; na mesma posição, a última vai primeiro.
    for _, (inicio, fim, conteudo) in sorted(enumerate(edicoes), key=lambda e: (e[1][0], e[0]), reverse=True):
        texto = texto[:inicio] + conteudo + texto[fim:]
    # Garantia contra estragar a cópia: lido como JSON, o resultado só pode
    # diferir do original pelo módulo novo.
    if ler(texto)[1] != esperado:
        raise ValueError('a edição mudaria mais do que o módulo novo')
except (ValueError, LookupError, RecursionError, OSError) as erro:
    print(erro)
    sys.exit(3)
if edicoes:
    Path(sys.argv[2]).write_bytes(texto.encode('utf-8'))
elif sem_lista:
    print('não há lista de módulos na esquerda, talvez por estar em outro arquivo')
    sys.exit(3)
PY
)"; then
  aviso "não entendi $alvo e nada mudou: ${motivo##*$'\n'}"
  aviso "para ter a música na barra, copie o custom/miniplayer de $JANGADA_PATH/waybar/config.jsonc"
  exit 0
fi
[[ -s "$novo" ]] || { ok "a barra já tem o miniplayer; nada a migrar"; exit 0; }
# Pelo caminho real: a cópia de um link apontaria para o arquivo já mudado.
real="$(realpath "$alvo")"
if [[ "$real" != "$(realpath "$JANGADA_CONFIG")"/* ]]; then
  aviso "$alvo leva a $real, fora de $JANGADA_CONFIG, e nada mudou"
  aviso "para ter a música na barra, copie o custom/miniplayer de $JANGADA_PATH/waybar/config.jsonc"
  exit 0
fi
copia_seguranca "$real"
executar gravar_atomico "$novo" "$real"
ok "miniplayer posto na barra: $alvo"
