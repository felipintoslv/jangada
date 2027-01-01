#!/usr/bin/env python3
"""Confere os links relativos dos .md rastreados e o índice de docs/, sem usar a rede."""
from pathlib import Path
import posixpath
import re
import subprocess
import unicodedata
import unittest
from urllib.parse import unquote, urlsplit

REPO = Path(__file__).resolve().parents[1]
INDICE = 'docs/README.md'
FORA = {'CHANGELOG.md'}
# (arquivo, destino como está escrito): motivo. Só para link já quebrado em
# arquivo que não pode mudar; entrada que deixa de ser usada também reprova.
EXCECOES = {}

CERCA = re.compile(r'\s*(?:>\s*)*(?:(?:[-*+]|\d+[.)])\s+)*(`{3,}|~{3,})(.*)')
ITEM = re.compile(r'\s*(?:[-*+]|\d+[.)])\s')
CRASES = re.compile(r'(?<![`\\])(`+)(?!`)(.+?)(?<!`)\1(?!`)', re.S)
# Uma crase sem par não pode esconder os links do item, da linha de tabela ou do título seguinte.
BLOCO = re.compile(r'\n(?=[ \t]*(?:\n|\||#|(?:[-*+]|\d+[.)])\s))')
DESTINO = r'(<[^<>\n]*>|[^\s()<>]*(?:\([^\s()]*\)[^\s()]*)*)'
LINK = re.compile(r'(?<!\\)\]\(\s*' + DESTINO + r'''(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*\)''')
REFERENCIA = re.compile(r'^ {0,3}\[[^\]]+\]:\s*(<[^<>\n]*>|\S+)', re.M)
HTML = re.compile(r'''<[a-zA-Z][^<>]*?\s(?:href|src|srcset)\s*=\s*["']([^"']+)["']''')
ANCORA_HTML = re.compile(r'''<[a-zA-Z][^<>]*?\s(?:id|name)\s*=\s*["']([^"']+)["']''')


def sem_blocos(texto):
    """O texto sem comentários HTML nem blocos de código, cercados ou recuados."""
    linhas, cerca, lista, vazia = [], None, False, True
    for linha in texto.splitlines():
        achado = CERCA.fullmatch(linha)
        if cerca:
            if achado and achado[1].startswith(cerca) and not achado[2].strip():
                cerca = None
            linhas.append('')
            continue
        if achado and not (achado[1][0] == '`' and '`' in achado[2]):
            cerca = achado[1]
            linhas.append('')
            vazia = True
            continue
        if ITEM.match(linha):
            lista = True
        elif linha.strip() and not linha[0].isspace():
            lista = False
        if vazia and not lista and re.match(r'(?: {4}|\t)\s*\S', linha):
            linhas.append('')
            continue
        vazia = not linha.strip()
        linhas.append(linha)
    return re.sub(r'<!--.*?-->', '', '\n'.join(linhas), flags=re.S)


def destinos(texto):
    """Destinos dos links e das imagens, fora de código."""
    limpo = '\n'.join(CRASES.sub('código', bloco) for bloco in BLOCO.split(sem_blocos(texto)))
    achados = [d for padrao in (LINK, REFERENCIA, HTML) for d in padrao.findall(limpo)]
    return [d.strip('<>') for d in achados if d.strip('<>')]


def ancora(titulo):
    """Âncora que o GitHub dá ao título, antes de numerar os repetidos."""
    partes = re.split(r'(`+[^`]+`+)', titulo)
    for i in range(0, len(partes), 2):
        partes[i] = re.sub(r'!?\[([^\]]*)\]\([^)]*\)', r'\1', partes[i])
        partes[i] = re.sub(r'(?<!\w)(_+)(.+?)\1(?!\w)', r'\2', partes[i])
    # Ficam letras, marcas, dígitos, sublinhado e similares, hífen e espaço.
    mantidos = (c for c in ''.join(partes).strip().lower()
                if c in ' -' or unicodedata.category(c)[0] in 'LM' or unicodedata.category(c) in ('Nd', 'Nl', 'Pc'))
    return ''.join(mantidos).replace(' ', '-')


def ancoras(texto):
    """Âncoras dos títulos, com -1, -2... nos repetidos, e as escritas em HTML."""
    limpo = sem_blocos(texto)
    linhas, titulos = limpo.split('\n'), []
    for i, linha in enumerate(linhas):
        achado = re.fullmatch(r' {0,3}#{1,6}[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*', linha)
        if achado:
            titulos.append(achado[1])
        elif i and re.fullmatch(r' {0,3}(?:=+|-+)[ \t]*', linha) and linhas[i - 1].strip() \
                and not re.match(r'\s*(?:[|#>]|[-*+]\s|\d+[.)]\s|[-=]+\s*$)', linhas[i - 1]):
            titulos.append(linhas[i - 1].strip())
    usadas = {}
    for titulo in titulos:
        base = nome = ancora(titulo)
        while nome in usadas:
            usadas[base] += 1
            nome = f'{base}-{usadas[base]}'
        usadas[nome] = 0
    return set(usadas) | set(ANCORA_HTML.findall(limpo))


def resolver(origem, destino):
    """(caminho no repositório, trecho) de um link relativo, ou None se for externo."""
    url = urlsplit(destino)
    if url.scheme or url.netloc:
        return None
    caminho = unquote(url.path)
    if not caminho:
        return origem, unquote(url.fragment)
    base = '' if caminho.startswith('/') else posixpath.dirname(origem)
    return posixpath.normpath(posixpath.join(base, caminho.lstrip('/'))), unquote(url.fragment)


def erros_links(rastreados, ler, excecoes=None):
    """Erros dos links de todo .md de RASTREADOS; LER devolve o texto de um caminho."""
    restantes = dict(excecoes or {})
    pastas = {'.'} | {str(p) for caminho in rastreados for p in Path(caminho).parents}
    conhecidas, erros = {}, []
    for origem in sorted(rastreados):
        if not origem.endswith('.md') or origem in FORA:
            continue
        for destino in destinos(ler(origem)):
            resolvido = resolver(origem, destino)
            if resolvido is None:
                continue
            caminho, trecho = resolvido
            erro = None
            if caminho not in rastreados and caminho not in pastas:
                erro = f'{origem}: destino não rastreado pelo git: {destino}'
            elif trecho and caminho.endswith('.md'):
                if caminho not in conhecidas:
                    conhecidas[caminho] = ancoras(ler(caminho))
                if trecho not in conhecidas[caminho]:
                    erro = f'{origem}: título ausente no destino: {destino}'
            if erro and (origem, destino) in (excecoes or {}):
                restantes.pop((origem, destino), None)
            elif erro:
                erros.append(erro)
    return erros + [f'{origem}: exceção sem uso: {destino}' for origem, destino in restantes]


def fora_do_indice(rastreados, ler):
    """Os .md diretos de docs/ que o índice não cita por link."""
    citados = {r[0] for r in (resolver(INDICE, d) for d in destinos(ler(INDICE))) if r}
    return sorted(c for c in rastreados if re.fullmatch(r'docs/[^/]+\.md', c) and c != INDICE and c not in citados)


class Repositorio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        saida = subprocess.run(['git', '-C', str(REPO), 'ls-files', '-z'], capture_output=True, check=True).stdout
        cls.rastreados = {c for c in saida.decode().split('\0') if c and (REPO / c).exists()}

    def ler(self, caminho):
        return (REPO / caminho).read_text(encoding='utf-8')

    def test_links(self):
        self.assertIn(INDICE, self.rastreados)
        self.assertEqual(erros_links(self.rastreados, self.ler, EXCECOES), [])

    def test_indice(self):
        self.assertEqual(fora_do_indice(self.rastreados, self.ler), [])


class Casos(unittest.TestCase):
    def erros(self, texto, excecoes=None, **outros):
        arquivos = {'docs/a.md': texto, 'docs/b.md': '# Título\n\n## Ação: já\n\n## Ação: já\n', 'img/c.png': ''}
        arquivos.update({nome.replace('__', '/') + '.md': t for nome, t in outros.items()})
        return erros_links(set(arquivos), arquivos.__getitem__, excecoes)

    def test_bons(self):
        for texto in ('[b](b.md)', '[b](./b.md#ação-já)', '[b](b.md#ação-já-1)', '[b](b.md#a%C3%A7%C3%A3o-j%C3%A1)',
                      '[b](<b.md> "dica")', '![c](../img/c.png)', '[pasta](../img/)', '[raiz](/img/c.png)',
                      '# Eu\n[eu](#eu)', '[r]: b.md', '[x](https://exemplo.org/nada.md#x)', '[x](mailto:a@b.c)',
                      '<a href="b.md">b</a>'):
            with self.subTest(texto):
                self.assertEqual(self.erros(texto), [])

    def test_arquivo_ausente(self):
        for texto in ('[x](nada.md)', '![x](../img/nada.png)', '[x](../../fora.md)', '[`x`](nada.md)',
                      '[duas\nlinhas](nada.md)', '[r]: nada.md', '<img src="nada.png">', '[x](nada.md "dica")'):
            with self.subTest(texto):
                erros = self.erros(texto)
                self.assertEqual(len(erros), 1)
                self.assertIn('destino não rastreado', erros[0])

    def test_ancora_ausente(self):
        for texto in ('[b](b.md#nada)', '[b](b.md#acao-ja)', '[b](b.md#ação-já-2)', '[eu](#nada)',
                      '```\n# Falso\n```\n[eu](#falso)'):
            with self.subTest(texto):
                erros = self.erros(texto)
                self.assertEqual(len(erros), 1)
                self.assertIn('título ausente', erros[0])

    def test_codigo_ignorado(self):
        for texto in ('`[li&#8238;nk](url)`', '``[a](x) ` b``', 'com `[a](x)\nem duas` linhas', '```\n[a](x)\n```',
                      '- item\n\n  ~~~md\n  [a](x)\n  ~~~', '````\n```\n[a](x)\n````', 'texto\n\n    [a](x)',
                      '<!-- [a](x) -->', r'\[a\](x)'):
            with self.subTest(texto):
                self.assertEqual(self.erros(texto), [])

    def test_codigo_nao_esconde_link(self):
        for texto in ('`a` [x](nada.md) `b`', '- crase ` solta\n- [x](nada.md) `b`', '```\na\n```\n[x](nada.md)',
                      '- item\n\n    [x](nada.md)'):
            with self.subTest(texto):
                self.assertEqual(len(self.erros(texto)), 1)

    def test_ancoras(self):
        for titulo, esperada in (('Central de tarefas v0.1', 'central-de-tarefas-v01'),
                                 ('1. `validar.jsonl` (novo)', '1-validarjsonl-novo'),
                                 ('4.2 Não é "só" isso, é?', '42-não-é-só-isso-é'),
                                 ('A / B', 'a--b'), ('[Link](x.md) e _ênfase_', 'link-e-ênfase'),
                                 ('`nome_com_sublinhado`', 'nome_com_sublinhado')):
            with self.subTest(titulo):
                self.assertEqual(ancoras('## ' + titulo), {esperada})
        self.assertEqual(ancoras('# A\n# A\n# A-1\n# A'), {'a', 'a-1', 'a-1-1', 'a-2'})
        self.assertEqual(ancoras('Um\n==\n\nDois ##\n---\n\n## Três ##\n'), {'um', 'dois-', 'três'})

    def test_changelog_fica_fora(self):
        self.assertEqual(self.erros('', CHANGELOG='[x](nada.md)'), [])
        self.assertEqual(len(self.erros('', docs__CHANGELOG='[x](nada.md)')), 1)

    def test_excecoes(self):
        self.assertEqual(self.erros('[x](nada.md)', {('docs/a.md', 'nada.md'): 'motivo'}), [])
        self.assertIn('exceção sem uso', self.erros('[b](b.md)', {('docs/a.md', 'b.md'): 'motivo'})[0])

    def test_fora_do_indice(self):
        arquivos = {INDICE: '[a](a.md) `[b](b.md)`', 'docs/a.md': '', 'docs/b.md': '', 'docs/sub/c.md': ''}
        self.assertEqual(fora_do_indice(set(arquivos), arquivos.__getitem__), ['docs/b.md'])


if __name__ == '__main__':
    unittest.main()
