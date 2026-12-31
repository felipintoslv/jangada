#!/usr/bin/env python3
"""Confere as cores da barra: função de cada estado, contraste e cores.css antigo."""
import json
from pathlib import Path
import re
import sys
import unittest

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'default/visual'))
from fichas import contraste

CSS = re.sub(r'/\*.*?\*/', '', (REPO / 'waybar/base.css').read_text(), flags=re.S)
FIXAS = dict(re.findall(r'@define-color (\w+) (#[0-9A-Fa-f]{6});', CSS))
MODELO = (REPO / 'temas/matugen/modelos/waybar.css').read_text()
# Nomes que todo cores.css já gerado define, inclusive os anteriores às cores de estado.
ANTIGAS = {'superficie', 'texto', 'texto_suave', 'primaria', 'texto_primario', 'atencao'}
REGRAS = [([s.strip() for s in seletores.split(',')], dict(re.findall(r'([\w-]+)\s*:\s*([^;]+);', corpo)))
          for seletores, corpo in re.findall(r'([^{};]+)\{([^{}]*)\}', CSS)]


def estilo(*seletores):
    """Propriedades de um módulo que casa com os seletores; a regra posterior vence."""
    resultado = {}
    for nomes, propriedades in REGRAS:
        if set(nomes) & set(seletores):
            resultado.update(propriedades)
    return resultado


def misturar(cor, fundo, alfa):
    return '#' + ''.join(f'{round(int(cor[i:i + 2], 16) * alfa + int(fundo[i:i + 2], 16) * (1 - alfa)):02x}'
                         for i in (1, 3, 5))


def resolver(valor, cores, fundo):
    """Cor final de @nome ou alpha(@nome, n) sobre o fundo."""
    if valor == 'transparent':
        return fundo
    achado = re.fullmatch(r'@(\w+)|alpha\(@(\w+), ([0-9.]+)\)', valor)
    if not achado:
        raise ValueError(f'cor fora do formato: {valor}')
    return misturar(cores[achado[1] or achado[2]], fundo, float(achado[3] or 1))


def cores_da_paleta(nome):
    escuro = json.loads((REPO / f'default/paletas/{nome}.json').read_text())['dark']
    return FIXAS | {cor: escuro[papel] for cor, papel in
                    re.findall(r'@define-color (\w+) \{\{colors\.(\w+)\.default\.hex\}\};', MODELO)}


class Cores(unittest.TestCase):
    def test_cores_de_estado_fixas(self):
        self.assertEqual(FIXAS, {'atividade': '#B9A8FF', 'falha': '#FF7168', 'sucesso': '#96D6A8'})

    def test_cores_css_antigo_nao_deixa_cor_indefinida(self):
        self.assertEqual(set(re.findall(r'@define-color (\w+)', MODELO)), ANTIGAS)
        usadas = set(re.findall(r'@(\w+)', re.sub(r'@define-color \w+', '', CSS)))
        self.assertLessEqual(usadas, ANTIGAS | set(FIXAS))

    def test_funcao_de_cada_estado(self):
        cheio = {'aguardando': '@atencao', 'concluido': '@sucesso', 'erro': '@falha', 'interrompido': '@falha'}
        for estado, fundo in cheio.items():
            with self.subTest(estado):
                regra = estilo('#custom-agentes', f'#custom-agentes.{estado}')
                self.assertEqual((regra['color'], regra['background']), ('@texto_primario', fundo))
        regra = estilo('#custom-agentes', '#custom-agentes.trabalhando')
        self.assertEqual((regra['color'], regra['background'], regra['border']),
                         ('@atividade', 'alpha(@atividade, 0.12)', '1px solid alpha(@atividade, 0.35)'))
        botao = '#workspaces button'
        for classe, fundo in {'.active': '@primaria', '.urgent': '@atencao', ':hover': '@primaria'}.items():
            with self.subTest(classe):
                regra = estilo(botao, botao + classe)
                self.assertEqual((regra['color'], regra['background']), ('@texto_primario', fundo))
        # Com aviso e crítico juntos no módulo, vale o crítico.
        for seletores, cor in {('#temperature.critical',): '@falha', ('#battery.aviso',): '@atencao',
                               ('#battery.aviso', '#battery.critico'): '@falha', ('#disk.aviso',): '@atencao',
                               ('#disk.aviso', '#disk.critico'): '@falha',
                               ('#systemd-failed-units.degraded',): '@falha', ('#privacy-item',): '@atencao',
                               ('#pulseaudio.microfone.source-muted',): '@atencao',
                               ('#custom-menu',): '@primaria', ('#custom-menu:hover',): '@atencao',
                               ('#custom-sessao:hover',): '@atencao', ('#idle_inhibitor.activated',): '@atencao',
                               ('#custom-atualizacoes.pendente',): '@atencao'}.items():
            with self.subTest(seletores):
                self.assertEqual(estilo(*seletores)['color'], cor)
        for seletor in ('#battery.critico', '#disk.critico'):
            self.assertEqual(estilo(seletor)['font-weight'], 'bold')

    def test_primaria_so_em_marca_area_ativa_e_mouse(self):
        com_primaria = {nome for nomes, propriedades in REGRAS for nome in nomes
                        if any(re.search(r'@primaria\b', valor) for valor in propriedades.values())}
        self.assertEqual(com_primaria, {'#custom-menu', '#workspaces button.active', '#workspaces button:hover'})

    def test_contraste_de_cada_texto(self):
        textos = [nome for nomes, propriedades in REGRAS if 'color' in propriedades for nome in nomes]
        self.assertGreater(len(textos), 20)
        for paleta in ('turquesa', 'crepusculo', 'lumon', 'tokyo-night'):
            cores = cores_da_paleta(paleta)
            for alfa, papel in ((1, '#ffffff'), (0.88, '#ffffff'), (0.88, '#000000')):
                ilha = misturar(cores['superficie'], papel, alfa)
                for nome in textos:
                    with self.subTest(paleta=paleta, alfa=alfa, papel=papel, texto=nome):
                        regra = estilo(nome)
                        fundo = resolver(regra.get('background', 'transparent'), cores, ilha)
                        self.assertGreaterEqual(contraste(resolver(regra['color'], cores, fundo), fundo), 4.5)


if __name__ == '__main__':
    unittest.main()
