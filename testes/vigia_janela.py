#!/usr/bin/env python3
"""Testa a janela Qt da conversa do Vigia fora da tela, com agy e jangada-vigia falsos."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
repo = Path(__file__).resolve().parents[1]
pasta_vigia = repo / 'menus/vigia' if (repo / 'menus/vigia').exists() else repo / 'shell/menus/vigia'
sys.path.insert(0, str(pasta_vigia))
try:
    import PyQt6  # noqa: F401
except ImportError:
    print('PyQt6 ausente; testes da janela do vigia ignorados')
    sys.exit(1 if os.environ.get('CI') else 0)
from PyQt6.QtCore import QPoint, QTimer, QUrl, Qt  # noqa: E402
from PyQt6.QtGui import QTextCursor, QTextDocument, QTextFormat  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QTextBrowser  # noqa: E402
import janela as modulo  # noqa: E402

AGY_FALSO = r'''#!@PYTHON@
import json, os, sys, time
log = os.environ["AGY_FALSO_LOG"]
try:
    with open(log) as f:
        n = sum(1 for _ in f)
except FileNotFoundError:
    n = 0
modos = os.environ.get("AGY_FALSO_MODOS", "ok").split(",")
modo = modos[min(n, len(modos) - 1)]
with open(log, "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd(), "pid": os.getpid()}) + "\n")
if modo == "falha":
    sys.stderr.write("sem login\x1b[2J no agy\n")
    sys.exit(3)
if modo == "lento":
    time.sleep(30)
if modo == "orfao":
    import subprocess
    filho = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    with open(log, "a") as f:
        f.write(json.dumps({"filho": filho.pid}) + "\n")
    sys.exit(0)
resposta = f"resposta {n + 1}"
if modo == "html":
    resposta = "<b>negrito</b> <img src='file:///etc/passwd'> \x1b[31mvermelho\x1b[0m \x1b]0;titulo\x07fim"
if modo == "arquivo":
    with open(os.environ["AGY_FALSO_RESPOSTA"], encoding="utf-8") as f:
        resposta = f.read()
print(json.dumps({"conversation_id": "conv-abc123", "status": "SUCCESS", "response": resposta}))
'''

VIGIA_FALSO = r'''#!@PYTHON@
import json, os, sys, time
pasta = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(pasta, "vigia.log"), "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "pid": os.getpid()}) + "\n")
modo = os.environ.get("VIGIA_FALSO_MODO", "ok")
if modo == "falha":
    sys.stderr.write("erro: retrato JSON não encontrado\x1b[2J\n")
    sys.exit(1)
if modo == "lento":
    time.sleep(30)
if modo == "orfao":
    import subprocess
    filho = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    with open(os.path.join(pasta, "vigia.log"), "a") as f:
        f.write(json.dumps({"filho": filho.pid}) + "\n")
    sys.exit(0)
if modo == "teimoso":
    import signal, subprocess
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    filho = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    with open(os.path.join(pasta, "vigia.log"), "a") as f:
        f.write(json.dumps({"filho": filho.pid, "grupo": os.getpgid(0)}) + "\n")
    time.sleep(60)
print(json.dumps({"versao": 1, "gerado_em": "2026-10-26T10:00:00-03:00", "servicos": {"falhas": "nenhuma"}}))
'''

# Abre a janela em processo próprio, espera o retrato deixar o filho,
# opcionalmente clica em Cancelar e fecha; o processo sai em seguida.
MOTORISTA = r'''
import os, sys, time
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, sys.argv[1])
from PyQt6.QtWidgets import QApplication
app = QApplication([])
import janela
vigia, estado, log, modo = sys.argv[2:6]
j = janela.Janela(vigia, estado)
j.show()
limite = time.monotonic() + 20
while time.monotonic() < limite and not (Path(log).exists() and '"filho"' in Path(log).read_text()):
    app.processEvents()
    time.sleep(0.01)
if modo == "cancelar":
    j.cancelar_botao.click()
j.close()
'''

falhas = 0
APP = QApplication([])


def conferir(descricao, condicao):
    global falhas
    if condicao:
        print(f'ok    {descricao}')
    else:
        print(f'FALHA {descricao}')
        falhas += 1


def aguardar(condicao, prazo=15):
    limite = time.monotonic() + prazo
    while not condicao() and time.monotonic() < limite:
        APP.processEvents()
        time.sleep(0.01)
    APP.processEvents()
    return condicao()


def membros_do_grupo(grupo):
    """Processos vivos (não zumbis) cujo grupo é o indicado."""
    membros = []
    for entrada in Path('/proc').iterdir():
        if not entrada.name.isdigit():
            continue
        try:
            campos = (entrada / 'stat').read_text().split(')')[-1].split()
        except OSError:
            continue
        if campos[0] != 'Z' and int(campos[2]) == grupo:
            membros.append(int(entrada.name))
    return membros


def vivo(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # Zumbi ainda responde ao kill 0; conta como encerrado.
    try:
        with open(f'/proc/{pid}/stat') as arq:
            return arq.read().split(')')[-1].split()[0] != 'Z'
    except OSError:
        return False


with tempfile.TemporaryDirectory() as pasta:
    tmp = Path(pasta)
    bin_falso = tmp / 'bin'
    bin_falso.mkdir()
    agy = bin_falso / 'agy'
    agy.write_text(AGY_FALSO.replace('@PYTHON@', sys.executable))
    agy.chmod(0o755)
    vigia = bin_falso / 'jangada-vigia'
    vigia.write_text(VIGIA_FALSO.replace('@PYTHON@', sys.executable))
    vigia.chmod(0o755)
    log_agy = tmp / 'agy.log'
    log_vigia = bin_falso / 'vigia.log'
    estado = tmp / 'estado/jangada/vigia'
    estado.mkdir(parents=True)
    conversas = estado / 'conversas'
    propostas = estado / 'propostas'
    os.environ['XDG_CONFIG_HOME'] = str(tmp / 'config')

    def chamadas(log=log_agy):
        try:
            return [json.loads(linha) for linha in log.read_text().splitlines()]
        except FileNotFoundError:
            return []

    resposta_falsa = tmp / 'resposta.md'

    def nova(modos='ok', modo_vigia='ok', retrato=None):
        log_agy.unlink(missing_ok=True)
        log_vigia.unlink(missing_ok=True)
        os.environ['VIGIA_FALSO_MODO'] = modo_vigia
        ambiente = dict(os.environ, PATH=f'{bin_falso}:/usr/bin:/bin', AGY_FALSO_LOG=str(log_agy),
                        AGY_FALSO_MODOS=modos, AGY_FALSO_RESPOSTA=str(resposta_falsa))
        j = modulo.Janela(vigia, estado, retrato, ambiente=ambiente)
        j.show()
        return j

    def conversa_vazia():
        return not conversas.exists() or list(conversas.iterdir()) == []

    def texto(j):
        return j.historico.toPlainText()

    def trechos(j):
        """(texto, formato do caractere, formato do bloco) de cada trecho do histórico."""
        lista = []
        bloco = j.historico.document().begin()
        while bloco.isValid():
            iterador = bloco.begin()
            while not iterador.atEnd():
                trecho = iterador.fragment()
                lista.append((trecho.text(), trecho.charFormat(), bloco))
                iterador += 1
            bloco = bloco.next()
        return lista

    def formatos(j, contendo=''):
        return [formato for parte, formato, _ in trechos(j) if contendo in parte]

    # Abre, mostra a espera e a primeira resposta
    j = nova()
    conferir('ao abrir mostra "Gerando o retrato do sistema..."',
             j.situacao.text().startswith('Gerando o retrato do sistema'))
    conferir('ao abrir, Cancelar visível e Enviar desligado',
             not j.cancelar_botao.isHidden() and not j.enviar_botao.isEnabled())
    conferir('primeira resposta aparece no histórico', aguardar(lambda: 'resposta 1' in texto(j)))
    conferir('cabeçalho com título Vigia e logo', j.cabecalho.titulo.text() == 'Vigia'
             and not j.cabecalho.marca.pixmap().isNull())
    conferir('aviso fixo do que sai da máquina, com link para riscos.md',
             'agy' in j.aviso.text() and 'retrato' in j.aviso.text()
             and modulo.RISCOS == repo / 'docs/vigia/riscos.md' and modulo.RISCOS.exists())
    conferir('retrato pedido ao jangada-vigia com argumentos em lista',
             chamadas(log_vigia)[0]['argv'] == ['retrato-conversa'])
    conferir('depois da resposta, Enviar ligado e Cancelar escondido',
             j.enviar_botao.isEnabled() and j.cancelar_botao.isHidden())
    conferir('Salvar proposta desligado sem proposta, com o motivo ao lado',
             not j.salvar_botao.isEnabled() and j.salvar_motivo.motivo.text() == modulo.SEM_PROPOSTA)

    # Pergunta por Ctrl+Enter, numa linha de trabalho
    linhas = []
    chamar = j.tentativa.conversa._chamar

    def registrar(argumento):
        linhas.append(threading.current_thread() is threading.main_thread())
        return chamar(argumento)
    j.tentativa.conversa._chamar = registrar
    j.pergunta.setPlainText('Por que a barra falhou?')
    j.pergunta.setFocus()
    QTest.keyClick(j.pergunta, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    conferir('Ctrl+Enter envia a pergunta', aguardar(lambda: 'resposta 2' in texto(j)))
    conferir('pergunta aparece no histórico e o campo esvazia',
             'Você:\nPor que a barra falhou?' in texto(j) and j.pergunta.toPlainText() == '')
    conferir('chamada ao motor fora da linha principal', linhas == [False])
    conferir('pergunta segue com --conversation', '--conversation' in chamadas()[-1]['argv'])

    # Salvar só grava quando clicado, dentro de vigia/propostas
    conferir('nenhuma proposta gravada antes de pedir', not propostas.exists() or not list(propostas.iterdir()))
    j.proposta_botao.click()
    conferir('proposta aparece no histórico', aguardar(lambda: 'resposta 3' in texto(j)))
    conferir('Salvar proposta liga depois da proposta', j.salvar_botao.isEnabled()
             and j.salvar_motivo.motivo.isHidden())
    conferir('pedir a proposta não grava nada', not propostas.exists() or not list(propostas.iterdir()))
    j.salvar_botao.click()
    salvas = list(propostas.iterdir()) if propostas.exists() else []
    conferir('Salvar grava um arquivo em $JANGADA_ESTADO/vigia/propostas',
             len(salvas) == 1 and salvas[0].parent == propostas and 'resposta 3' in salvas[0].read_text())
    conferir('caminho da proposta salva aparece no histórico', str(salvas[0]) in texto(j) if salvas else False)
    pasta_conversa = chamadas()[0]['cwd']
    conferir('pasta temporária existe durante a conversa', os.path.isdir(pasta_conversa))
    j.fechar_botao.click()
    conferir('Fechar apaga a pasta temporária', not os.path.exists(pasta_conversa) and conversa_vazia())
    conferir('Fechar fecha a janela', not j.isVisible())

    # Aviso de paleta de reserva: aparece só no modo cuja ficha não foi aceita
    from visual.fichas import PADRAO, contraste
    config_fichas = tmp / 'config/jangada'
    config_fichas.mkdir(parents=True, exist_ok=True)
    arquivo_fichas = config_fichas / 'fichas.json'

    def vigia_com_fichas(conteudo):
        arquivo_fichas.unlink(missing_ok=True)
        if conteudo is not None:
            arquivo_fichas.write_text(conteudo if isinstance(conteudo, str) else json.dumps(conteudo))
        janela = nova()
        janela.resize(1100, 720)
        return janela

    def aviso_do_modo(janela, indice):
        janela.modo.setCurrentIndex(indice)
        APP.processEvents()
        return janela.aviso_reserva

    def copia_padrao():
        return {modo: dict(cores) for modo, cores in PADRAO.items()}

    j = vigia_com_fichas(copia_padrao())
    conferir('fichas aceitas: sem aviso de reserva nos dois modos',
             aviso_do_modo(j, 0).isHidden() and aviso_do_modo(j, 1).isHidden())
    conferir('fichas aceitas: a paleta é a do arquivo e o diagnóstico está limpo',
             j.fichas == PADRAO and j.diagnostico_fichas == {'dark': None, 'light': None})
    j.close()
    valida = copia_padrao()
    valida['dark']['primaria'] = '#a0d0f8'
    j = vigia_com_fichas(valida)
    conferir('paleta válida diferente da reserva: sem aviso', aviso_do_modo(j, 0).isHidden()
             and j.fichas['dark']['primaria'] == '#a0d0f8')
    j.close()

    j = vigia_com_fichas(None)
    aviso = aviso_do_modo(j, 0)
    conferir('arquivo ausente: aviso no topo, com símbolo, texto e modo',
             not aviso.isHidden() and aviso.text().startswith('⚠ Paleta de reserva em uso no modo escuro:')
             and 'não existe' in aviso.text() and aviso.accessibleName() == aviso.text())
    conferir('aviso fica logo abaixo do cabeçalho, antes do aviso de saída',
             j.layout_principal.indexOf(j.aviso_reserva) == j.layout_principal.indexOf(j.cabecalho) + 1
             and j.layout_principal.indexOf(j.aviso) == j.layout_principal.indexOf(j.aviso_reserva) + 1)
    aviso = aviso_do_modo(j, 1)
    conferir('arquivo ausente: a troca de modo mantém o aviso, agora no modo claro',
             not aviso.isHidden() and 'no modo claro:' in aviso.text())
    conferir('o aviso usa as cores da reserva do modo e passa no contraste',
             j.fichas == PADRAO and contraste(PADRAO['light']['texto'], PADRAO['light']['superficie_elevada']) >= 4.5
             and PADRAO['light']['atencao'] in j.styleSheet())
    j.close()

    j = vigia_com_fichas('{inválido')
    conferir('JSON inválido: aviso diz que o conteúdo não é JSON válido',
             'JSON válido' in aviso_do_modo(j, 0).text() and not aviso_do_modo(j, 0).isHidden())
    j.close()
    j = vigia_com_fichas('[]')
    conferir('modos ausentes: aviso de formato nos dois modos',
             'não é um objeto JSON' in aviso_do_modo(j, 0).text() and 'não é um objeto JSON' in aviso_do_modo(j, 1).text())
    j.close()

    so_escuro = copia_padrao()
    so_escuro['dark']['texto_suave'] = so_escuro['dark']['superficie_elevada']
    j = vigia_com_fichas(so_escuro)
    aviso = aviso_do_modo(j, 0)
    conferir('contraste em um modo: aviso aponta o par e os valores',
             not aviso.isHidden() and 'texto_suave (#1c2024) e superficie (#101417)' in aviso.text()
             and '1,12:1, mínimo 4,5:1' in aviso.text())
    conferir('contraste em um modo: o outro modo fica sem aviso', aviso_do_modo(j, 1).isHidden())
    conferir('voltar ao modo afetado mostra o aviso de novo', not aviso_do_modo(j, 0).isHidden())
    conferir('contraste: o modo afetado usa a reserva e o outro mantém o arquivo',
             j.fichas['dark'] == PADRAO['dark'] and j.fichas['light'] == PADRAO['light'])
    j.close()

    campos = copia_padrao()
    del campos['light']['texto']
    j = vigia_com_fichas(campos)
    conferir('campo ausente em um modo: aviso de formato só no modo claro',
             aviso_do_modo(j, 0).isHidden() and 'campos ausentes ou fora do formato #RRGGBB: texto' in aviso_do_modo(j, 1).text())
    j.close()
    arquivo_fichas.unlink(missing_ok=True)

    # A interface responde enquanto o agy demora; Cancelar mata o agy e apaga a pasta
    j = nova('ok,lento')
    aguardar(lambda: 'resposta 1' in texto(j))
    j.pergunta.setPlainText('pergunta demorada')
    j.enviar_botao.click()
    conferir('agy lento foi chamado', aguardar(lambda: len(chamadas()) == 2))
    disparou = []
    QTimer.singleShot(50, lambda: disparou.append(True))
    inicio = time.monotonic()
    conferir('relógio da interface dispara enquanto o agy demora',
             aguardar(lambda: disparou, 2) and time.monotonic() - inicio < 1.5 and j.linha is not None)
    conferir('contador de espera avança', aguardar(lambda: j.situacao.text().endswith(' 1 s'), 3))
    conferir('espera mostra Cancelar e desliga Enviar e Pedir proposta',
             not j.cancelar_botao.isHidden() and not j.enviar_botao.isEnabled()
             and not j.proposta_botao.isEnabled())
    pid = chamadas()[-1]['pid']
    pasta_conversa = chamadas()[-1]['cwd']
    j.cancelar_botao.click()
    conferir('Cancelar apaga a pasta temporária', not os.path.exists(pasta_conversa) and conversa_vazia())
    conferir('Cancelar encerra o agy', aguardar(lambda: not vivo(pid), 5))
    conferir('depois de Cancelar, Nova conversa visível e Enviar desligado',
             not j.recomecar_botao.isHidden() and not j.enviar_botao.isEnabled())
    aguardar(lambda: False, 0.3)
    conferir('resposta cancelada não aparece depois', 'Erro' not in j.erro.text() and 'resposta 2' not in texto(j))
    j.close()

    # Cancelar durante o retrato
    j = nova(modo_vigia='lento')
    conferir('retrato lento foi pedido', aguardar(lambda: chamadas(log_vigia)))
    pid_vigia = chamadas(log_vigia)[0]['pid']
    j.cancelar_botao.click()
    conferir('Cancelar no retrato encerra o jangada-vigia', aguardar(lambda: not vivo(pid_vigia), 5))
    aguardar(lambda: j.tentativa.conversa.pasta is not None, 0.5)
    conferir('Cancelar no retrato não chama o agy nem deixa pasta', chamadas() == [] and conversa_vazia())
    j.close()

    # Pai que sai deixando um filho com a saída aberta: Cancelar mata o grupo
    j = nova('ok,orfao')
    aguardar(lambda: 'resposta 1' in texto(j))
    j.pergunta.setPlainText('pergunta com filho')
    j.enviar_botao.click()
    conferir('agy que deixa filho foi chamado', aguardar(lambda: len(chamadas()) == 3))
    pid, filho = chamadas()[1]['pid'], chamadas()[2]['filho']
    pasta_conversa = chamadas()[1]['cwd']
    conferir('agy sai e o filho segura a espera',
             aguardar(lambda: not vivo(pid), 5) and vivo(filho) and j.linha is not None)
    j.cancelar_botao.click()
    conferir('Cancelar com o agy já encerrado mata o filho', aguardar(lambda: not vivo(filho), 5))
    conferir('Cancelar com filho apaga a pasta temporária', not os.path.exists(pasta_conversa) and conversa_vazia())
    j.close()

    j = nova(modo_vigia='orfao')
    conferir('retrato que deixa filho foi pedido', aguardar(lambda: len(chamadas(log_vigia)) == 2))
    pid_vigia, filho = chamadas(log_vigia)[0]['pid'], chamadas(log_vigia)[1]['filho']
    conferir('retrato sai e o filho segura a espera',
             aguardar(lambda: not vivo(pid_vigia), 5) and vivo(filho) and j.linha is not None)
    j.cancelar_botao.click()
    conferir('Cancelar com o retrato já encerrado mata o filho', aguardar(lambda: not vivo(filho), 5))
    aguardar(lambda: j.linha is None, 5)
    conferir('Cancelar no retrato com filho não chama o agy nem deixa pasta', chamadas() == [] and conversa_vazia())
    j.close()

    # Fechar durante a espera do agy
    j = nova('lento')
    conferir('abertura lenta chamou o agy', aguardar(lambda: chamadas()))
    pid = chamadas()[0]['pid']
    pasta_conversa = chamadas()[0]['cwd']
    j.close()
    conferir('Fechar na espera apaga a pasta e encerra o agy',
             not os.path.exists(pasta_conversa) and conversa_vazia() and aguardar(lambda: not vivo(pid), 5))

    # HTML e sequência de controle aparecem como texto
    j = nova('html')
    conferir('resposta com HTML chega', aguardar(lambda: 'negrito' in texto(j)))
    conferir('histórico não segue link nem tem caminho de busca',
             isinstance(j.historico, QTextBrowser) and not j.historico.openLinks()
             and not j.historico.openExternalLinks() and j.historico.searchPaths() == [])
    conferir('HTML aparece literal', "<b>negrito</b> <img src='file:///etc/passwd'>" in texto(j))
    conferir('HTML não vira negrito nem imagem', formatos(j, '<b>negrito</b>')
             and not any(f.fontWeight() > 400 for f in formatos(j, '<b>negrito</b>'))
             and not any(f.isImageFormat() for f in formatos(j)))
    conferir('sequência de controle removida', '\x1b' not in texto(j) and '\x07' not in texto(j)
             and 'vermelho' in texto(j))
    conferir('rótulos de situação e erro em texto simples',
             j.situacao.textFormat() == Qt.TextFormat.PlainText and j.erro.textFormat() == Qt.TextFormat.PlainText)
    j.close()

    # Markdown formatado nas respostas do Vigia; falas do dono e rótulos em texto puro
    resposta_falsa.write_text(
        '## Título da proposta\n\n'
        'Texto com **negrito**, *itálico* e `jangada-vigia lista`.\n\n'
        '- primeiro item\n- segundo item\n\n'
        '```sh\njangada-vigia diagnostico\n```\n\n'
        '> citação do retrato\n\n'
        'Veja [a documentação](https://exemplo.org/doc) e <https://exemplo.org/igual>.\n\n'
        f'![mapa local](file://{tmp}/imagem.png) ![mapa relativo](imagem.png) '
        '![mapa remoto](https://exemplo.org/x.png)\n\n'
        '<b>cru</b> <img src="file:///etc/passwd"> <a href="https://exemplo.org">ancora</a> '
        '<script>alert(1)</script> <style>body{}</style>\n\n'
        '[arquivo](file:///etc/passwd) [script](javascript:alert(1)) [local](http://localhost:8080/) '
        '[privado](http://192.168.0.1/) [dados](data:text/html,oi) [correio](mailto:a@b.org)\n\n'
        'Fim\x1b[31m vermelho\x1b[0m ‮direção‬ ⁦isolado⁩.\n', encoding='utf-8')
    (tmp / 'imagem.png').write_bytes(b'\x89PNG\r\n\x1a\n')
    (tmp / 'folha.css').write_text('body { color: red }')
    pedidos_base = []
    originais = {classe: classe.loadResource for classe in (QTextBrowser, QTextDocument)}
    for classe in originais:
        classe.loadResource = lambda self, tipo, url: pedidos_base.append((tipo, url.toString()))
    try:
        j = nova('arquivo,ok,arquivo')
        abertos = []
        resolvidos = []
        tabela = {'exemplo.org': ['93.184.215.14'], 'nome-local.com.br': ['127.0.0.1'],
                  'nome-privado.com.br': ['192.168.0.10'], 'nome-ipv6.com.br': ['fe80::1%eth0', 'fd00::5'],
                  'nome-misto.com.br': ['8.8.8.8', '10.0.0.1'],
                  'nome-publico.com.br': ['8.8.8.8', '2001:4860:4860::8888']}

        def resolver_falso(host, porta, *args, **kwargs):
            resolvidos.append(host)
            if host not in tabela:
                raise socket.gaierror(socket.EAI_NONAME, 'nome desconhecido')
            return [(0, 0, 0, '', (endereco, 0)) for endereco in tabela[host]]
        j.abridor = lambda url: abertos.append(url.toString())
        j.resolver = resolver_falso
        conferir('resposta em Markdown chega', aguardar(lambda: 'Título da proposta' in texto(j)))
        j.historico.viewport().grab()
        conferir('sem símbolos crus de Markdown', not any(marca in texto(j) for marca in ('##', '**', '```', '`jangada', '> citação', '- primeiro')))
        titulo = [(f, b) for parte, f, b in trechos(j) if parte == 'Título da proposta']
        conferir('título em fonte maior e com peso',
                 titulo and titulo[0][1].blockFormat().headingLevel() == 2
                 and titulo[0][0].intProperty(QTextFormat.Property.FontPixelSize) > 14
                 and titulo[0][0].fontWeight() >= 600)
        conferir('negrito com peso', formatos(j, 'negrito') and formatos(j, 'negrito')[0].fontWeight() >= 700)
        conferir('itálico inclinado', formatos(j, 'itálico') and formatos(j, 'itálico')[0].fontItalic())
        conferir('itens de lista', all(b.textList() is not None for parte, _, b in trechos(j) if 'item' in parte)
                 and 'primeiro item\nsegundo item' in texto(j))
        conferir('código em bloco e em linha em fonte monoespaçada',
                 all(f.fontFixedPitch() and 'JetBrains Mono' in (f.fontFamilies() or [])
                     for f in formatos(j, 'jangada-vigia diagnostico') + formatos(j, 'jangada-vigia lista'))
                 and len(formatos(j, 'jangada-vigia')) == 2)
        conferir('citação recuada e em texto suave',
                 [b.blockFormat().hasProperty(QTextFormat.Property.BlockQuoteLevel)
                  and f.foreground().color().name() == j.cores()['texto_suave']
                  for parte, f, b in trechos(j) if parte == 'citação do retrato'] == [True])
        conferir('rótulo Vigia em texto puro, sem link nem imagem',
                 'Vigia:\nTítulo da proposta' in texto(j)
                 and not any(f.isAnchor() or f.isImageFormat() for f in formatos(j, 'Vigia:')))
        conferir('link com texto diferente mostra o destino ao lado',
                 'a documentação (https://exemplo.org/doc)' in texto(j)
                 and formatos(j, 'a documentação')[0].anchorHref() == 'https://exemplo.org/doc'
                 and not formatos(j, '(https://exemplo.org/doc)')[0].isAnchor())
        conferir('link igual ao destino não repete o endereço', texto(j).count('https://exemplo.org/igual') == 1)
        conferir('esquemas recusados também mostram o destino',
                 all(f'{rotulo} ({destino})' in texto(j) for rotulo, destino in (
                     ('arquivo', 'file:///etc/passwd'), ('script', 'javascript:alert(1)'),
                     ('dados', 'data:text/html,oi'), ('correio', 'mailto:a@b.org'))))
        conferir('imagem local, relativa e remota viram texto, sem imagem no documento',
                 f'[imagem não exibida: mapa local (file://{tmp}/imagem.png)]' in texto(j)
                 and '[imagem não exibida: mapa relativo (imagem.png)]' in texto(j)
                 and '[imagem não exibida: mapa remoto (https://exemplo.org/x.png)]' in texto(j)
                 and not any(f.isImageFormat() for f in formatos(j)))
        conferir('HTML do agy aparece como texto',
                 all(cru in texto(j) for cru in ('<b>cru</b>', '<img src="file:///etc/passwd">',
                                                 '<a href="https://exemplo.org">ancora</a>',
                                                 '<script>alert(1)</script>', '<style>body{}</style>'))
                 and not any(f.isAnchor() for f in formatos(j, 'ancora'))
                 and not any(f.fontWeight() > 400 for f in formatos(j, 'cru')))
        conferir('controle e caracteres de direção removidos antes de formatar',
                 'vermelho' in texto(j) and 'direção' in texto(j)
                 and not any(ch in texto(j) for ch in '\x1b‪‫‬‭‮⁦⁧⁨⁩'))

        historico = j.historico
        recursos = [(QTextDocument.ResourceType.ImageResource, QUrl.fromLocalFile(str(tmp / 'imagem.png'))),
                    (QTextDocument.ResourceType.ImageResource, QUrl('imagem.png')),
                    (QTextDocument.ResourceType.ImageResource, QUrl('https://exemplo.org/x.png')),
                    (QTextDocument.ResourceType.StyleSheetResource, QUrl.fromLocalFile(str(tmp / 'folha.css'))),
                    (QTextDocument.ResourceType.HtmlResource, QUrl.fromLocalFile(str(tmp / 'folha.css')))]
        conferir('carregamento de recurso devolve vazio para imagem, folha de estilo e HTML',
                 all(historico.loadResource(tipo, url) is None
                     and historico.document().loadResource(tipo, url) is None
                     and historico.document().resource(tipo, url) is None for tipo, url in recursos))
        conferir('nenhum carregador do Qt foi chamado (contador no carregador falso)', pedidos_base == [])

        def clicar_link(rotulo):
            cursor = historico.document().find(rotulo)
            posicao = QTextCursor(historico.document())
            posicao.setPosition(cursor.selectionStart() + 1)
            historico.setTextCursor(posicao)
            historico.ensureCursorVisible()
            APP.processEvents()
            ponto = historico.cursorRect(posicao).center() + QPoint(2, 0)
            QTest.mouseClick(historico.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, ponto)
            APP.processEvents()

        conferir('exibir a resposta não resolve nenhum nome', resolvidos == [])
        clicar_link('a documentação')
        conferir('clique em link https abre no navegador pelo abridor',
                 aguardar(lambda: abertos, 5) and abertos == ['https://exemplo.org/doc']
                 and resolvidos == ['exemplo.org'] and j.erro.isHidden())
        for nome in ('nome-local', 'nome-privado', 'nome-ipv6', 'nome-misto', 'nome-falha'):
            abertos.clear()
            j.mostrar_erro('')
            j.abrir_link(QUrl(f'https://{nome}.com.br/x'))
            conferir(f'nome resolvido para endereço não público não abre ({nome})',
                     aguardar(lambda: j.erro.text() == f'Erro: {modulo.LINK_NAO_PUBLICO}', 5)
                     and abertos == [] and resolvidos[-1] == f'{nome}.com.br')
        j.abrir_link(QUrl('https://nome-publico.com.br/x'))
        conferir('nome resolvido só para endereços públicos abre',
                 aguardar(lambda: abertos, 5) and abertos == ['https://nome-publico.com.br/x'] and j.erro.isHidden())
        resolvidos.clear()
        for rotulo, destino in (('arquivo', 'file:///etc/passwd'), ('script', 'javascript:alert(1)'),
                                ('local', 'http://localhost:8080/'), ('privado', 'http://192.168.0.1/'),
                                ('dados', 'data:text/html,oi'), ('correio', 'mailto:a@b.org')):
            abertos.clear()
            j.mostrar_erro('')
            clicar_link(f'{rotulo} ({destino})')
            conferir(f'clique em link {rotulo} não abre e avisa',
                     abertos == [] and j.erro.text() == f'Erro: {modulo.LINK_RECUSADO}')
        conferir('link recusado pelo endereço não chega a resolver nome', resolvidos == [])

        historico.selectAll()
        historico.copy()
        copiado = APP.clipboard().text()
        conferir('texto formatado pode ser selecionado e copiado',
                 historico.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
                 and 'Título da proposta' in copiado and 'jangada-vigia diagnostico' in copiado
                 and '## ' not in copiado)

        j.pergunta.setPlainText('**não formata** `nada` <b>x</b>')
        j.enviar_botao.click()
        conferir('fala do dono em texto puro',
                 aguardar(lambda: 'resposta 2' in texto(j))
                 and 'Você:\n**não formata** `nada` <b>x</b>' in texto(j)
                 and not any(f.fontWeight() > 400 for f in formatos(j, 'não formata')))
        j.modo.setCurrentIndex(1 - j.modo.currentIndex())
        conferir('troca de modo refaz o histórico com as cores do modo',
                 formatos(j, 'a documentação')[0].foreground().color().name() == j.cores()['primaria']
                 and 'Você:\n**não formata**' in texto(j) and texto(j).count('Título da proposta') == 1)
        j.proposta_botao.click()
        conferir('proposta em Markdown chega', aguardar(lambda: texto(j).count('Título da proposta') == 2))
        j.salvar_botao.click()
        salvas = sorted(propostas.iterdir(), key=lambda arq: arq.stat().st_mtime) if propostas.exists() else []
        gravado = salvas[-1].read_text(encoding='utf-8') if salvas else ''
        conferir('proposta salva é o Markdown original',
                 '## Título da proposta' in gravado and '**negrito**' in gravado
                 and '```sh\njangada-vigia diagnostico\n```' in gravado
                 and '[a documentação](https://exemplo.org/doc)' in gravado)
        conferir('proposta salva sem controle nem caractere de direção',
                 'vermelho' in gravado and not any(
                     ch in gravado for ch in '\x1b\x07‪‫‬‭‮⁦⁧⁨⁩'))
        j.historico.viewport().grab()
        conferir('nenhum recurso carregado ao desenhar o histórico', pedidos_base == [])
        j.close()
    finally:
        for classe, original in originais.items():
            classe.loadResource = original

    # Entidades numéricas não trazem de volta controle nem direção
    resposta_falsa.write_text(
        'Corpo &#8238;um&#x202E;dois&#x2066;tres&#x1b;quatro&#x7;cinco.\n\n'
        '[li&#8238;nk](https://exemplo.org/a&#x202E;b&#8238;c) [lo&#x2066;cal](http://local&#x1b;host&#x7;/)\n\n'
        '![al&#x202E;t&#x7;](https://exemplo.org/i&#x2066;m&#8238;.png)\n', encoding='utf-8')
    j = nova('arquivo')
    abertos = []
    j.abridor = lambda url: abertos.append(url.toString())
    j.resolver = lambda host, *args, **kwargs: [(0, 0, 0, '', ('93.184.215.14', 0))]
    conferir('resposta com entidades chega', aguardar(lambda: 'cinco' in texto(j)))
    proibidos = '\x00\x07\x1b‎‏‪‫‬‭‮⁦⁧⁨⁩'
    hrefs = [f.anchorHref() for f in formatos(j) if f.isAnchor()]
    conferir('entidades de controle e direção não aparecem no texto', 'Corpo umdoistresquatrocinco.' in texto(j)
             and not any(ch in texto(j) for ch in proibidos))
    conferir('destino do link e da imagem limpos, exibidos e guardados',
             hrefs == ['https://exemplo.org/abc', 'http://localhost/']
             and '(https://exemplo.org/abc)' in texto(j) and '(http://localhost/)' in texto(j)
             and '(https://exemplo.org/im.png)' in texto(j) and '&#' not in texto(j)
             and not any(ch in ''.join(hrefs) for ch in proibidos))
    historico = j.historico
    for destino, aberto in (('https://exemplo.org/abc', ['https://exemplo.org/abc']), ('http://localhost/', [])):
        abertos.clear()
        j.mostrar_erro('')
        # O Qt parte o texto do link na entidade: o link se acha pelo destino, sem supor onde fica o texto.
        cursor = QTextCursor()
        bloco = historico.document().begin()
        while bloco.isValid() and cursor.isNull():
            iterador = bloco.begin()
            while not iterador.atEnd():
                trecho = iterador.fragment()
                if trecho.charFormat().isAnchor() and trecho.charFormat().anchorHref() == destino:
                    cursor = QTextCursor(historico.document())
                    cursor.setPosition(trecho.position())
                    cursor.setPosition(trecho.position() + trecho.length(), QTextCursor.MoveMode.KeepAnchor)
                    break
                iterador += 1
            bloco = bloco.next()
        conferir(f'link com entidade achado pelo destino ({destino})', not cursor.isNull())
        if cursor.isNull():
            continue
        posicao = QTextCursor(historico.document())
        posicao.setPosition(cursor.selectionStart() + 1)
        historico.setTextCursor(posicao)
        historico.ensureCursorVisible()
        APP.processEvents()
        ponto = historico.cursorRect(posicao).center() + QPoint(2, 0)
        conferir(f'clique cai sobre o link ({destino})', historico.anchorAt(ponto) == destino)
        QTest.mouseClick(historico.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, ponto)
        aguardar(lambda: abertos, 2)
        conferir(f'link com entidade segue a regra pelo destino limpo ({destino})', abertos == aberto
                 and (bool(aberto) or j.erro.text() == f'Erro: {modulo.LINK_RECUSADO}'))
    conferir('entidade inválida no destino some', modulo.limpar_endereco('https://e.org/&#xD800;a&#x110000;b') ==
             'https://e.org/ab')
    j.close()

    # Endereços que o clique abre ou recusa
    for endereco in ('https://exemplo.org/x', 'http://exemplo.org:8080/a?b=1', 'https://8.8.8.8/'):
        conferir(f'link permitido: {endereco}', modulo.link_permitido(QUrl(endereco)))
    for endereco in ('http://localhost/', 'http://LOCALHOST./', 'https://a.localhost/', 'http://127.0.0.1/',
                     'http://127.1/', 'http://2130706433/', 'http://0x7f.1/', 'http://[::1]/',
                     'http://[::ffff:127.0.0.1]/', 'http://10.0.0.1/', 'http://172.16.0.1/', 'http://192.168.1.1/',
                     'http://169.254.169.254/', 'http://[fe80::1]/', 'http://[fd00::1]/', 'http://0.0.0.0/',
                     'http://100.64.0.1/', 'http://224.0.0.1/', 'file:///etc/passwd', 'javascript:alert(1)',
                     'data:text/html,oi', 'mailto:a@b.org', 'ftp://exemplo.org/', 'https://',
                     'http://roteador/', 'http://roteador./', 'http://impressora.local/', 'http://nas.lan/',
                     'http://x.home/', 'http://x.internal/', 'http://x.intranet/', 'http://x.corp/',
                     'http://x.home.arpa/', 'http://a.b.localhost/'):
        conferir(f'link recusado: {endereco}', not modulo.link_permitido(QUrl(endereco)))

    # Erro do agy aparece na janela, sem fechar
    j = nova('falha')
    conferir('erro do agy na abertura aparece na janela',
             aguardar(lambda: 'código 3' in j.erro.text()) and j.isVisible() and not j.erro.isHidden())
    conferir('erro sem sequência de controle', '\x1b' not in j.erro.text())
    conferir('erro na abertura apaga a pasta e oferece Nova conversa',
             conversa_vazia() and not j.recomecar_botao.isHidden())
    os.environ['VIGIA_FALSO_MODO'] = 'ok'
    j.ambiente['AGY_FALSO_MODOS'] = 'ok'
    log_agy.unlink()
    j.recomecar_botao.click()
    conferir('Nova conversa abre outra conversa', aguardar(lambda: 'resposta 1' in texto(j))
             and j.erro.isHidden() and j.enviar_botao.isEnabled())
    j.close()

    j = nova('ok,falha')
    aguardar(lambda: 'resposta 1' in texto(j))
    j.pergunta.setPlainText('outra')
    j.enviar_botao.click()
    conferir('erro numa pergunta aparece e a conversa continua',
             aguardar(lambda: 'código 3' in j.erro.text()) and j.enviar_botao.isEnabled()
             and os.path.isdir(chamadas()[0]['cwd']))
    j.close()

    j = nova(modo_vigia='falha')
    conferir('erro do retrato aparece na janela',
             aguardar(lambda: 'não foi possível gerar o retrato' in j.erro.text())
             and '\x1b' not in j.erro.text() and chamadas() == [])
    j.close()

    j = nova(retrato='retrato-20261026-100000-abc.json')
    aguardar(lambda: 'resposta 1' in texto(j))
    conferir('--retrato segue para o retrato-conversa',
             chamadas(log_vigia)[0]['argv'] == ['retrato-conversa', '--retrato', 'retrato-20261026-100000-abc.json'])
    j.close()

    # Retrato que ignora TERM e deixa um filho: depois que o processo da
    # janela sai, nada do grupo segue vivo, com ou sem Cancelar antes
    for acao in ('cancelar', 'fechar'):
        log_vigia.unlink(missing_ok=True)
        motorista = subprocess.run(
            [sys.executable, '-I', '-c', MOTORISTA, str(pasta_vigia), str(vigia), str(estado), str(log_vigia), acao],
            env=dict(os.environ, PATH=f'{bin_falso}:/usr/bin:/bin', VIGIA_FALSO_MODO='teimoso'),
            capture_output=True, text=True, timeout=60)
        registros = chamadas(log_vigia)
        if len(registros) < 2:
            conferir(f'retrato teimoso começou ({acao})', False)
            continue
        pid_vigia, filho, grupo = registros[0]['pid'], registros[1]['filho'], registros[1]['grupo']
        conferir(f'janela sai sem erro depois de {acao} com retrato teimoso',
                 motorista.returncode == 0 and 'Traceback' not in motorista.stderr)
        conferir(f'{acao} com retrato teimoso: pai e filho encerrados ao sair',
                 not vivo(pid_vigia) and not vivo(filho))
        conferir(f'{acao} com retrato teimoso: nenhum processo do grupo segue vivo',
                 grupo == pid_vigia and membros_do_grupo(grupo) == [])
        for pid in (pid_vigia, filho):
            if vivo(pid):
                os.kill(pid, signal.SIGKILL)
        conferir(f'{acao} com retrato teimoso não deixa pasta', conversa_vazia())

    # Uma segunda janela não abre: a trava avisa e a primeira continua
    ambiente = dict(os.environ, PATH=f'{bin_falso}:{os.environ["PATH"]}', AGY_FALSO_LOG=str(log_agy),
                    AGY_FALSO_MODOS='ok', VIGIA_FALSO_MODO='lento')
    ambiente.pop('HYPRLAND_INSTANCE_SIGNATURE', None)
    log_vigia.unlink(missing_ok=True)
    comando = [sys.executable, '-I', str(pasta_vigia / 'janela.py'), '--vigia', str(vigia), '--pasta', str(estado)]
    primeira = subprocess.Popen(comando, env=ambiente, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    def travada():
        try:
            with open(estado / 'janela.trava') as arq:
                fcntl.flock(arq, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return False
        except BlockingIOError:
            return True
        except FileNotFoundError:
            return False
    conferir('primeira janela segura a trava', aguardar(lambda: travada() and chamadas(log_vigia), 20))
    log_hyprctl = tmp / 'hyprctl.log'
    hyprctl = bin_falso / 'hyprctl'
    hyprctl.write_text('#!/usr/bin/env python3\nimport json, os, sys\n'
                       'with open(os.environ["HYPRCTL_FALSO_LOG"], "a") as arq:\n'
                       '    arq.write(json.dumps(sys.argv[1:]) + "\\n")\n')
    hyprctl.chmod(0o755)
    segunda = subprocess.run(comando, env=dict(ambiente, HYPRLAND_INSTANCE_SIGNATURE='teste',
                                               HYPRCTL_FALSO_LOG=str(log_hyprctl)),
                             capture_output=True, text=True, timeout=20)
    conferir('segunda chamada não abre outra janela e avisa',
             segunda.returncode == 0 and 'já está aberto' in segunda.stderr and primeira.poll() is None)
    expressao = 'hl.dsp.focus({ window = "class:^(org\\\\.jangada\\\\.vigia)$" })'
    conferir('segunda chamada traz a janela por expressão Lua do hyprctl',
             chamadas(log_hyprctl) == [['dispatch', expressao]])
    lua = shutil.which('lua5.4') or shutil.which('lua')
    if lua:
        foco = subprocess.run([lua, '-e', 'hl = { dsp = { focus = function(t) io.write(t.window) end } }; '
                               + expressao], capture_output=True, text=True, timeout=10)
        conferir('expressão de foco é Lua válida e chega com a classe escapada',
                 foco.returncode == 0 and foco.stdout == 'class:^(org\\.jangada\\.vigia)$')
    pid_vigia = chamadas(log_vigia)[0]['pid']
    primeira.send_signal(signal.SIGTERM)
    try:
        _, erros = primeira.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        primeira.kill()
        _, erros = primeira.communicate()
    conferir('SIGTERM fecha a janela sem traceback', primeira.returncode == 0 and 'Traceback' not in erros.decode())
    conferir('SIGTERM encerra o retrato em curso', aguardar(lambda: not vivo(pid_vigia), 10))
    conferir('trava liberada ao fechar', not travada())
    conferir('nenhuma pasta de conversa sobrou', conversa_vazia())

    # retrato-conversa: o mesmo mascaramento da conversa no terminal
    casa = tmp / 'casa'
    real = dict(os.environ, HOME=str(casa), XDG_STATE_HOME=str(tmp / 'estado-real'), JANGADA_PATH=str(repo))
    pasta_real = tmp / 'estado-real/jangada/vigia'
    pasta_real.mkdir(parents=True)
    (pasta_real / 'retrato-20261026-100000-abc.json').write_text(json.dumps(
        {'versao': 1, 'log': f'falha em {casa}/.config/x'}))
    r = subprocess.run([str(repo / 'bin/jangada-vigia'), 'retrato-conversa', '--retrato',
                        'retrato-20261026-100000-abc.json'], capture_output=True, text=True, env=real)
    conferir('retrato-conversa imprime o retrato mascarado',
             r.returncode == 0 and json.loads(r.stdout)['log'].startswith('falha em ~/.config/x')
             and str(casa) not in r.stdout)
    r = subprocess.run([str(repo / 'bin/jangada-vigia'), 'retrato-conversa', '--retrato', '../retrato-x.json'],
                       capture_output=True, text=True, env=real)
    conferir('retrato-conversa recusa caminho fora da pasta do Vigia', r.returncode == 1 and r.stdout == '')
    r = subprocess.run([str(repo / 'bin/jangada-vigia'), 'janela', '--x'], capture_output=True, text=True, env=real)
    conferir('jangada-vigia janela recusa argumento inesperado', r.returncode == 1 and 'inesperado' in r.stderr)

if falhas:
    print(f'{falhas} teste(s) da janela do vigia falharam')
    sys.exit(1)
print('todos os testes da janela do vigia passaram')
