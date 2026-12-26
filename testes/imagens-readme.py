#!/usr/bin/env python3
"""Confere as versões da logo e os arquivos locais citados no README."""
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[1]
LOGO_OFICIAL = REPO / 'temas/logo/jangada-symbolic.svg'
LOGO_ESCURA = 'docs/imagens/logo-tema-escuro.svg'
LOGO_CLARA = 'docs/imagens/logo-tema-claro.svg'


class ImagensReadme(unittest.TestCase):
    def test_svg(self):
        original = LOGO_OFICIAL.read_bytes()
        self.assertEqual(original.count(b'fill="#000000"'), 1)
        for caminho, cor in ((LOGO_ESCURA, b'#84ffe1'), (LOGO_CLARA, b'#006b59')):
            with self.subTest(caminho):
                esperado = original.replace(b'fill="#000000"', b'fill="' + cor + b'"')
                self.assertEqual((REPO / caminho).read_bytes(), esperado)

    def test_referencias(self):
        readme = (REPO / 'README.md').read_text(encoding='utf-8')
        bloco = re.match(r'<picture>.*?</picture>', readme, re.DOTALL)
        self.assertIsNotNone(bloco, 'Falta a logo no topo do README')
        picture = ET.fromstring(bloco.group())
        self.assertEqual([elemento.tag for elemento in picture], ['source', 'img'])
        escura, clara = picture
        self.assertEqual(escura.get('media'), '(prefers-color-scheme: dark)')
        self.assertEqual(escura.get('srcset'), LOGO_ESCURA)
        self.assertEqual(clara.get('src'), LOGO_CLARA)
        self.assertEqual(clara.get('alt'), 'Jangada')
        self.assertEqual(clara.get('height'), '96')

        destinos = re.findall(r'\]\(([^\s)]+)\)', readme)
        destinos.extend([escura.get('srcset'), clara.get('src')])
        for destino in destinos:
            url = urlsplit(destino)
            if not (url.scheme or url.netloc) and url.path:
                with self.subTest(destino):
                    self.assertTrue((REPO / unquote(url.path)).exists())


if __name__ == '__main__':
    unittest.main()
