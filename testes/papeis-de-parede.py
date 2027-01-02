#!/usr/bin/env python3
"""Confere os papéis de parede: Crepúsculo (PNG contra o documento, fontes SVG em lista fechada) e Vento (JPEG)."""
import hashlib
import json
from pathlib import Path
import re
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[1]
PASTA = REPO / 'temas/papeis-de-parede/crepusculo'
DOCUMENTO = REPO / 'docs/papeis-de-parede.md'
DESENHOS = ('estratos', 'horizonte-mineral', 'prisma-noturno')
PNGS = {f'{nome}{sufixo}.png': dimensoes
        for nome in (*DESENHOS, 'mare-lunar')
        for sufixo, dimensoes in (('', (3840, 2160)), ('-21x9', (5120, 2160)))}
TURQUESA = REPO / 'temas/papeis-de-parede/turquesa'
IDENTIDADE = REPO / 'docs/identidade-visual.md'
JPEGS = {'vento.jpg': (3840, 2160), 'vento-21x9.jpg': (5120, 2160)}
SVGS = {f'{nome}.svg' for nome in DESENHOS}
PAPEIS = REPO / 'temas/papeis-de-parede'
CATALOGO = PAPEIS / 'catalogo.tsv'
TEMAS = {item['slug'] for item in json.loads((REPO / 'temas/temas.json').read_text(encoding='utf-8'))}
LICENCAS = {'CC0-1.0', 'MIT'}

ESPACO = '{http://www.w3.org/2000/svg}'
NUMERO = r'-?\d+(?:\.\d+)?'
COR = r'#[0-9A-F]{6}'
# Todo elemento e atributo fora desta lista é recusado, e o valor precisa casar por inteiro.
PERMITIDOS = {
    'svg': {'viewBox': '0 0 5120 2160'},
    'g': {'fill': COR},
    'rect': {'fill': COR, 'x': NUMERO, 'y': NUMERO, 'width': NUMERO, 'height': NUMERO},
    'circle': {'fill': COR, 'cx': NUMERO, 'cy': NUMERO, 'r': NUMERO},
    'path': {'fill': COR, 'd': r'[MLHVCSQTAZ0-9 .,-]+'},
    'polygon': {'fill': COR, 'points': rf'{NUMERO},{NUMERO}(?: {NUMERO},{NUMERO})+'},
}
# Recusados no texto cru, antes de o analisador XML ver o arquivo. '<!' cobre
# DOCTYPE, ENTITY, CDATA e comentário; '&' cobre toda referência a entidade.
PROIBIDOS = ('<!', '<?', '&', 'xmlns:', 'href', 'url(', 'style', 'data:', 'script')


def erros_svg(caminho):
    try:
        texto = Path(caminho).read_bytes().decode('utf-8')
    except UnicodeDecodeError:
        return ['não é UTF-8']
    erros = [f'trecho proibido: {trecho}' for trecho in PROIBIDOS if trecho in texto.lower()]
    if erros:
        return erros
    try:
        raiz = ET.fromstring(texto)
    except ET.ParseError as erro:
        return [f'XML inválido: {erro}']
    if raiz.tag != ESPACO + 'svg':
        return ['a raiz não é svg']
    if 'viewBox' not in raiz.attrib:
        erros.append('svg sem viewBox')
    for elemento in raiz.iter():
        nome = elemento.tag.removeprefix(ESPACO)
        if elemento.tag != ESPACO + nome or nome not in PERMITIDOS:
            erros.append(f'elemento fora da lista: {elemento.tag}')
            continue
        if nome == 'svg' and elemento is not raiz:
            erros.append('svg dentro de svg')
        for atributo, valor in elemento.attrib.items():
            formato = PERMITIDOS[nome].get(atributo)
            if formato is None:
                erros.append(f'atributo fora da lista: {nome} {atributo}')
            elif not re.fullmatch(formato, valor, re.ASCII):
                erros.append(f'valor recusado: {nome} {atributo}="{valor}"')
        if (elemento.text or '').strip() or (elemento.tail or '').strip():
            erros.append(f'texto em {nome}')
    return erros


def somas_do_documento(texto):
    """Devolve {arquivo: [SHA-256, ...]} das linhas da tabela de imagens."""
    somas = {}
    linha = (r'^\| [^|]+ \| \[([^\]]+\.png)\]'
             r'\(\.\./temas/papeis-de-parede/crepusculo/\1\) \| `([0-9a-f]{64})` \|$')
    for nome, soma in re.findall(linha, texto, re.MULTILINE):
        somas.setdefault(nome, []).append(soma)
    return somas


def erros_png(caminho, dimensoes, somas):
    dados = Path(caminho).read_bytes()
    if len(dados) < 33 or dados[:16] != b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR':
        return ['cabeçalho PNG inválido']
    largura, altura, bits, cor = struct.unpack('>IIBB', dados[16:26])
    erros = []
    if (largura, altura) != dimensoes:
        erros.append(f'dimensões {largura} x {altura}')
    if (bits, cor) != (8, 2):
        erros.append(f'não é RGB de 8 bits sem transparência: bits {bits}, tipo {cor}')
    if somas != [hashlib.sha256(dados).hexdigest()]:
        erros.append('SHA-256 diferente do documento, ausente ou repetido')
    return erros


def dimensoes_jpeg(dados):
    """Largura e altura do primeiro segmento SOF, ou None."""
    if dados[:2] != b'\xff\xd8':
        return None
    i = 2
    while i + 9 <= len(dados) and dados[i] == 0xFF:
        marca, tamanho = dados[i + 1], int.from_bytes(dados[i + 2:i + 4], 'big')
        if 0xC0 <= marca <= 0xCF and marca not in (0xC4, 0xC8, 0xCC):
            altura, largura = struct.unpack('>HH', dados[i + 5:i + 9])
            return largura, altura
        i += 2 + tamanho
    return None


def tabela_do_vento(texto):
    """Devolve [(arquivo, (largura, altura), SHA-256), ...] da tabela de imagens."""
    linha = (r'^\| [^|]+ \| \[([^\]]+\.jpg)\]\(\.\./temas/papeis-de-parede/turquesa/\1\)'
             r' \| (\d+) x (\d+) \| `([0-9a-f]{64})` \|$')
    return [(nome, (int(l), int(a)), soma) for nome, l, a, soma in re.findall(linha, texto, re.MULTILINE)]


def arquivos_comuns(pasta):
    """Nomes dos arquivos da pasta; link simbólico e subpasta aparecem marcados."""
    return {p.name if p.is_file() and not p.is_symlink() else f'{p.name} (não é arquivo comum)'
            for p in Path(pasta).iterdir()}


def catalogo():
    """Linhas do catálogo das imagens de terceiros, sem o cabeçalho."""
    cabecalho, *linhas = CATALOGO.read_text(encoding='utf-8').splitlines()
    if cabecalho.split('\t') != ['arquivo', 'licenca', 'autor', 'origem', 'sha256']:
        raise ValueError('cabeçalho do catálogo')
    return [linha.split('\t') for linha in linhas]


def do_catalogo(tema):
    return {linha[0].split('/')[1] for linha in catalogo() if linha[0].startswith(f'{tema}/')}


class Entregues(unittest.TestCase):
    def test_catalogo(self):
        linhas = catalogo()
        self.assertEqual(len({linha[0] for linha in linhas}), len(linhas))
        for arquivo, licenca, autor, origem, soma in linhas:
            with self.subTest(arquivo):
                self.assertRegex(arquivo, r'\A[a-z-]+/[a-z0-9-]+\.(png|jpg)\Z')
                self.assertIn(arquivo.split('/')[0], TEMAS)
                self.assertIn(licenca, LICENCAS)
                self.assertTrue(autor)
                self.assertRegex(origem, r'\Ahttps://')
                caminho = PAPEIS / arquivo
                dados = caminho.read_bytes()
                if arquivo.endswith('.png'):
                    self.assertEqual(erros_png(caminho, (3840, 2160), [soma]), [])
                else:
                    self.assertEqual(dimensoes_jpeg(dados), (3840, 2160))
                    self.assertEqual(hashlib.sha256(dados).hexdigest(), soma)
        for tema in ('lumon', 'tokyo-night'):
            self.assertEqual(arquivos_comuns(PAPEIS / tema), do_catalogo(tema))

    def test_pngs(self):
        self.assertEqual(arquivos_comuns(PASTA),
                         {*PNGS, *do_catalogo('crepusculo'), 'fontes (não é arquivo comum)'})
        somas = somas_do_documento(DOCUMENTO.read_text(encoding='utf-8'))
        self.assertEqual(set(somas), set(PNGS))
        for nome, dimensoes in PNGS.items():
            with self.subTest(nome):
                self.assertEqual(erros_png(PASTA / nome, dimensoes, somas[nome]), [])

    def test_fontes(self):
        self.assertFalse((PASTA / 'fontes').is_symlink())
        self.assertEqual(arquivos_comuns(PASTA / 'fontes'), SVGS)
        for nome in sorted(SVGS):
            with self.subTest(nome):
                self.assertEqual(erros_svg(PASTA / 'fontes' / nome), [])


    def test_vento(self):
        self.assertEqual(arquivos_comuns(TURQUESA), set(JPEGS) | do_catalogo('turquesa'))
        esperado = []
        for nome, dimensoes in JPEGS.items():
            dados = (TURQUESA / nome).read_bytes()
            self.assertEqual(dimensoes_jpeg(dados), dimensoes)
            esperado.append((nome, dimensoes, hashlib.sha256(dados).hexdigest()))
        self.assertEqual(tabela_do_vento(IDENTIDADE.read_text(encoding='utf-8')), esperado)


class Recusas(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name)

    def svg(self, corpo='', raiz='viewBox="0 0 5120 2160"', antes=''):
        caminho = self.pasta / 'caso.svg'
        caminho.write_text(f'{antes}<svg xmlns="http://www.w3.org/2000/svg" {raiz}>{corpo}</svg>',
                           encoding='utf-8')
        return erros_svg(caminho)

    def test_svg_bom(self):
        self.assertEqual(self.svg('<g fill="#180F1B"><rect x="0" y="0" width="1" height="1.5"/></g>'
                                  '<circle cx="1" cy="1" r="2" fill="#180F1B"/>'
                                  '<path d="M0 1 Q2 3 4 5 V6 H0 Z" fill="#180F1B"/>'
                                  '<polygon points="0,1 2,-3 4,5" fill="#180F1B"/>'), [])

    def test_svg_ruim(self):
        # Cada caso traz o trecho do motivo esperado, para não passar por outra recusa.
        casos = {
            'doctype': (dict(antes='<!DOCTYPE svg>'), '<!'),
            'entidade': (dict(antes='<!DOCTYPE svg [<!ENTITY e "x">]>', corpo='&e;'), '&'),
            'instrução': (dict(antes='<?xml-stylesheet href="a.css"?>'), '<?'),
            'evento na raiz': (dict(raiz='viewBox="0 0 5120 2160" onload="a()"'), 'svg onload'),
            'evento na forma': (dict(corpo='<rect onclick="a()"/>'), 'rect onclick'),
            'href': (dict(corpo='<rect href="a"/>'), 'href'),
            'xlink': (dict(raiz='viewBox="0 0 5120 2160" xmlns:x="http://www.w3.org/1999/xlink"'),
                      'xmlns:'),
            'url': (dict(corpo='<rect fill="url(#a)"/>'), 'url('),
            'url em maiúsculas': (dict(corpo='<rect fill="URL(#a)"/>'), 'url('),
            'atributo style': (dict(corpo='<rect style="fill:red"/>'), 'style'),
            'elemento style': (dict(corpo='<style>a</style>'), 'style'),
            'data': (dict(corpo='<rect fill="data:a"/>'), 'data:'),
            'script': (dict(corpo='<script>a</script>'), 'script'),
            'imagem': (dict(corpo='<image/>'), 'elemento fora da lista'),
            'use': (dict(corpo='<use/>'), 'elemento fora da lista'),
            'texto': (dict(corpo='<text>a</text>'), 'elemento fora da lista'),
            'texto solto': (dict(corpo='a'), 'texto em svg'),
            'texto após forma': (dict(corpo='<rect/>a'), 'texto em rect'),
            'outro espaço de nomes': (dict(corpo='<rect xmlns="http://a"/>'),
                                      'elemento fora da lista'),
            'svg aninhado': (dict(corpo='<svg/>'), 'svg dentro de svg'),
            'atributo desconhecido': (dict(corpo='<rect opacity="1"/>'), 'rect opacity'),
            'atributo de outra forma': (dict(corpo='<rect r="1"/>'), 'rect r'),
            'cor por nome': (dict(corpo='<rect fill="red"/>'), 'valor recusado'),
            'número com unidade': (dict(corpo='<rect x="1px"/>'), 'valor recusado'),
            'viewBox ausente': (dict(raiz=''), 'sem viewBox'),
            'viewBox diferente': (dict(raiz='viewBox="0 0 1600 900"'), 'valor recusado'),
            'XML quebrado': (dict(corpo='<rect>'), 'XML inválido'),
        }
        for nome, (partes, motivo) in casos.items():
            with self.subTest(nome):
                self.assertIn(motivo, ' | '.join(self.svg(**partes)))

    def test_svg_em_outra_codificacao(self):
        caminho = self.pasta / 'caso.svg'
        caminho.write_text('<!DOCTYPE svg><svg/>', encoding='utf-16')
        self.assertEqual(erros_svg(caminho), ['não é UTF-8'])

    def test_raiz_que_nao_e_svg(self):
        caminho = self.pasta / 'caso.svg'
        for texto in ('<html/>', '<svg viewBox="0 0 5120 2160"/>',
                      '<g xmlns="http://www.w3.org/2000/svg"/>'):
            with self.subTest(texto):
                caminho.write_text(texto, encoding='utf-8')
                self.assertEqual(erros_svg(caminho), ['a raiz não é svg'])

    def test_link_e_pasta_nao_sao_arquivo_comum(self):
        (self.pasta / 'a.svg').write_text('')
        (self.pasta / 'b.svg').symlink_to('a.svg')
        (self.pasta / 'c.svg').mkdir()
        self.assertEqual(arquivos_comuns(self.pasta),
                         {'a.svg', 'b.svg (não é arquivo comum)', 'c.svg (não é arquivo comum)'})

    def png(self, largura=3840, altura=2160, bits=8, cor=2):
        caminho = self.pasta / 'caso.png'
        dados = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                 + struct.pack('>IIBBBBB', largura, altura, bits, cor, 0, 0, 0) + b'\x00' * 4)
        caminho.write_bytes(dados)
        return caminho, [hashlib.sha256(dados).hexdigest()]

    def test_png(self):
        caminho, somas = self.png()
        self.assertEqual(erros_png(caminho, (3840, 2160), somas), [])
        for ruins in (['0' * 64], [], somas * 2):
            self.assertIn('SHA-256', erros_png(caminho, (3840, 2160), ruins)[0])
        for campos, motivo in ((dict(largura=1600, altura=900), 'dimensões 1600 x 900'),
                               (dict(cor=6), 'tipo 6'), (dict(cor=4), 'tipo 4'),
                               (dict(cor=3), 'tipo 3'), (dict(bits=16), 'bits 16')):
            with self.subTest(motivo):
                caminho, somas = self.png(**campos)
                erros = erros_png(caminho, (3840, 2160), somas)
                self.assertEqual(len(erros), 1)
                self.assertIn(motivo, erros[0])
        caminho.write_bytes(b'GIF89a')
        self.assertEqual(erros_png(caminho, (3840, 2160), []), ['cabeçalho PNG inválido'])

    def test_tabela_do_documento(self):
        linha = ('| A | [a.png](../temas/papeis-de-parede/crepusculo/{}.png) | `' + '0' * 64 + '` |')
        self.assertEqual(somas_do_documento(linha.format('a')), {'a.png': ['0' * 64]})
        self.assertEqual(somas_do_documento(linha.format('b')), {})


if __name__ == '__main__':
    unittest.main()
