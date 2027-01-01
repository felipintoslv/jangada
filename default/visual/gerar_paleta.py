"""Prepara os dez modelos do Matugen, sem publicar nem recarregar a interface."""
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
import zlib

sys.dont_write_bytecode = True
from fichas import diagnosticar, validar

RAIZ = Path(__file__).resolve().parents[2]
DESTINOS = {
    'hypr': 'hypr/cores.lua', 'waybar': 'waybar/cores.css', 'mako': 'mako/config',
    'fuzzel': 'fuzzel/fuzzel.ini', 'hyprlock': 'hyprlock/hyprlock.conf',
    'ghostty': 'ghostty/cores', 'alacritty': 'alacritty/cores.toml',
    'yazi': 'yazi/theme.toml', 'sddm': 'sddm/theme.conf.user', 'fichas': 'fichas.json',
}
PAPEIS = {'surface', 'surface_container', 'on_surface', 'on_surface_variant', 'primary',
          'on_primary', 'primary_container', 'on_primary_container', 'tertiary', 'error',
          'outline_variant', 'shadow'}
EXPRESSAO = re.compile(r'colors\.(\w+)\.(dark|light|default)\.(hex|hex_stripped)')


def paleta(nome):
    if not re.fullmatch(r'[a-z][a-z0-9_-]*', nome):
        raise ValueError('nome de paleta inválido')
    dados = json.loads((RAIZ / 'default/paletas' / (nome + '.json')).read_text())
    if (not isinstance(dados, dict) or set(dados) != {'versao', 'nome', 'padrao', 'dark', 'light'}
            or type(dados['versao']) is not int or dados['versao'] != 1
            or dados['nome'] != nome or dados['padrao'] not in ('dark', 'light')):
        raise ValueError(f'paleta {nome}: formato inválido')
    for modo in ('dark', 'light'):
        cores = dados[modo]
        if not isinstance(cores, dict) or set(cores) != PAPEIS:
            raise ValueError(f'paleta {nome}: papéis inválidos em {modo}')
        for papel, cor in cores.items():
            if not isinstance(cor, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', cor):
                raise ValueError(f'paleta {nome}: cor inválida em {modo}.{papel}: {cor!r}')
    return dados


def modelos():
    cfg = RAIZ / 'default/matugen/config.toml'
    entradas = tomllib.loads(cfg.read_text())['templates']
    if set(entradas) != set(DESTINOS):
        raise ValueError(f'{cfg}: esperados os dez modelos do Jangada')
    resultado = {}
    for nome, relativo in DESTINOS.items():
        entrada = entradas[nome]
        if entrada['output_path'] != '~/.config/jangada/' + relativo:
            raise ValueError(f'{cfg}: destino inesperado para {nome}')
        caminho = (cfg.parent / entrada['input_path']).resolve()
        caminho.relative_to((cfg.parent / 'modelos').resolve())
        texto = caminho.read_text()
        for expressao in re.findall(r'{{(.*?)}}', texto, flags=re.S):
            papel = EXPRESSAO.fullmatch(expressao.strip())
            if expressao.strip() != 'image' and (not papel or papel[1] not in PAPEIS):
                raise ValueError(f'{caminho}: papel não resolvido: {expressao.strip()}')
        resultado[nome] = texto
    return resultado


def caminho_seguro(caminho, arquivo=False):
    caminho = Path(os.path.abspath(caminho))
    for parte in [*reversed(caminho.parents), caminho]:
        if parte.is_symlink():
            raise ValueError(f'{parte}: link simbólico recusado')
        if parte.exists():
            final = parte == caminho and arquivo
            if (final and not parte.is_file()) or (not final and not parte.is_dir()):
                raise ValueError(f'{parte}: tipo de destino inválido')
    pai = caminho.parent
    while not pai.exists():
        pai = pai.parent
    for parte in (pai, caminho) if caminho.exists() else (pai,):
        if not os.access(parte, os.W_OK):
            raise ValueError(f'{parte}: destino sem permissão de escrita')
    return caminho


def destinos(config, estado):
    config = caminho_seguro(config)
    caminho_seguro(Path(estado) / 'tema')
    for relativo in DESTINOS.values():
        caminho_seguro(config / relativo, arquivo=True)


def imagem_contexto(papel, pasta):
    imagem = Path(papel) if papel else None
    # O caminho entra em hyprlang sem aspas. Sem imagem utilizável, o fundo usa cor.
    if (imagem and imagem.is_absolute() and imagem.is_file()
            and not re.search(r'[\x00-\x1f\x7f#{}]', papel) and shutil.which('magick')):
        try:
            teste = subprocess.run(['magick', 'identify', str(imagem) + '[0]'],
                                   capture_output=True, timeout=15)
            if teste.returncode == 0:
                return papel, False
        except subprocess.TimeoutExpired:
            pass
    def bloco(tipo, dados):
        return struct.pack('!I', len(dados)) + tipo + dados + struct.pack('!I', zlib.crc32(tipo + dados))
    imagem = pasta / 'sem-papel.png'
    imagem.write_bytes(b'\x89PNG\r\n\x1a\n'
                       + bloco(b'IHDR', struct.pack('!IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
                       + bloco(b'IDAT', zlib.compress(b'\0\0\0\0')) + bloco(b'IEND', b''))
    return str(imagem), True


def alfa_vidro(ligado, valor):
    if ligado not in ('0', '1'):
        raise ValueError('JANGADA_VIDRO deve ser 0 ou 1')
    if not re.fullmatch(r'(0([.][0-9]+)?|1([.]0+)?)', valor):
        raise ValueError('JANGADA_VIDRO_ALPHA deve estar entre 0 e 1')
    alfa = float(valor) if ligado == '1' else 1.0
    return f'{round(alfa * 255):02x}'


def aplicar_vidro(pasta, interface, alfa):
    if interface != 'componentes':
        return
    for relativo, chave in (('mako/config', 'background-color'), ('fuzzel/fuzzel.ini', 'background')):
        arquivo = pasta / relativo
        padrao = rf'(?m)^({chave}=#?)([0-9a-fA-F]{{6}})(?:[0-9a-fA-F]{{2}})?$'
        texto, n = re.subn(padrao, lambda m: m[1] + m[2] + alfa, arquivo.read_text())
        if not n:
            raise ValueError(f'fundo não reconhecido em {relativo}; use cor hexadecimal')
        arquivo.write_text(texto)


def gerar(nome, pasta, papel, interface, ligado, valor):
    alfa = alfa_vidro(ligado, valor)
    dados, entradas = paleta(nome), modelos()
    imagem, sem_papel = imagem_contexto(papel, pasta)
    contexto = {'image': imagem, 'colors': {
        papel: {modo: {'color': dados[dados['padrao'] if modo == 'default' else modo][papel]}
                for modo in ('dark', 'light', 'default')} for papel in PAPEIS}}
    (pasta / 'contexto.json').write_text(json.dumps(contexto))
    cfg = ['[config]', 'version_check = false', 'caching = false']
    for nome, texto in entradas.items():
        modelo = pasta / ('modelo-' + nome)
        modelo.write_text(texto)
        destino = pasta / DESTINOS[nome]
        destino.parent.mkdir(parents=True, exist_ok=True)
        cfg.extend([f'[templates.{nome}]', 'input_path = ' + json.dumps(str(modelo)),
                    'output_path = ' + json.dumps(str(destino))])
    (pasta / 'config.toml').write_text('\n'.join(cfg) + '\n')
    resposta = subprocess.run(['matugen', '--config', str(pasta / 'config.toml'),
                              'json', str(pasta / 'contexto.json')], capture_output=True, text=True)
    if resposta.returncode:
        raise ValueError('Matugen recusou os modelos:\n' + resposta.stdout + resposta.stderr)
    for relativo in DESTINOS.values():
        arquivo = pasta / relativo
        if arquivo.is_symlink() or not arquivo.is_file() or not arquivo.stat().st_size:
            raise ValueError(f'{relativo}: saída ausente ou inválida do Matugen')
    aplicar_vidro(pasta, interface, alfa)
    for relativo in DESTINOS.values():
        arquivo = pasta / relativo
        texto = arquivo.read_text()
        if '{{' in texto or '}}' in texto:
            expressao = re.search(r'{{[^\n]*|[^\n]*}}', texto)
            raise ValueError(f'{relativo}: papel não resolvido: {expressao[0]}')
        if re.search(r'^\s*path\s*=\s*Null\s*$', texto, flags=re.M):
            raise ValueError(f'{relativo}: papel image não resolvido: Null')
    arquivo = pasta / DESTINOS['hyprlock']
    if sem_papel:
        texto = arquivo.read_text()
        arquivo.write_text('\n'.join(linha for linha in texto.splitlines()
                                     if linha.strip() != 'path = ' + imagem) + '\n')
    fichas = json.loads((pasta / DESTINOS['fichas']).read_text())
    conferidas = validar(fichas)
    if conferidas != fichas:
        detalhes = diagnosticar(fichas)
        raise ValueError('fichas.json: ' + '; '.join(detalhes or ['formato de fichas inválido']))


def main():
    acao, *args = sys.argv[1:]
    if acao == 'plano':
        nome, config, estado, ligado, valor = args
        alfa_vidro(ligado, valor)
        paleta(nome)
        modelos()
        destinos(config, estado)
        print('\n'.join(DESTINOS.values()))
    elif acao == 'destinos':
        destinos(*args)
    elif acao == 'temporario':
        tema = caminho_seguro(Path(args[0]) / 'tema')
        tema.mkdir(parents=True, exist_ok=True)
        print(tempfile.mkdtemp(prefix='paleta-', dir=tema))
    elif acao == 'gerar':
        nome, pasta, papel, interface, ligado, valor = args
        gerar(nome, Path(pasta), papel, interface, ligado, valor)
    else:
        raise ValueError('ação inválida')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as erro:
        sys.exit(f'jangada-tema: {erro}')
