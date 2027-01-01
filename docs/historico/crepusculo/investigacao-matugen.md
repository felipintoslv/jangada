# Entrada de paleta pronta no Matugen

O `/usr/bin/matugen` 4.2.0 aceita os doze papéis dos dois modos sem derivar
cores. O caminho comprovado é `matugen --config ENSAIO.toml json CORES.json`,
com objetos `{"color":"#RRGGBB"}` em `colors.PAPEL.dark`, `light` e `default`.
Os nove modelos atuais funcionaram sem alteração, inclusive `.hex_stripped`.
Recomendo o caminho 1 da seção 8 da [especificação](especificacao.md).
A escolha final do gerador pertence ao dono.

O arquivo da seção 8.1 exige adaptação de estrutura. Passá-lo diretamente ao
subcomando `json` não resolve os nomes dos modelos. Também falhou usar somente
cadeias hexadecimais nas folhas `dark`, `light` e `default`.
Essas falhas são de representação dos dados, não ausência do mecanismo.

## Base e limites

Investigação em 29/11/2026, na base limpa
`9bde1520cbca55208eec23de7d23461db31285fe`, após integração da S2 informada
pelo coordenador. Caminhos conferidos com `pwd`, `git status --short`,
`git rev-parse HEAD`, `jangada-mapa` e leitura dos arquivos.
`default/matugen` aponta para `../temas/matugen`.

Foram lidos AGENTS.md, README.md, identidade visual, guia de interface,
boas práticas e o pacote arquivado: especificação, roteiro, linha de base e
progresso. Esta entrega altera somente este relatório e `progresso.md`.
A cópia anterior do progresso está em `.jangada/s1/seguranca/`.
`.jangada/` está excluída pelo `.git/info/exclude` local.

Identificação reproduzível:

```sh
command -v matugen
/usr/bin/matugen --version
/usr/bin/matugen --help
/usr/bin/matugen json --help
sha256sum /usr/bin/matugen
```

Resultados: `/usr/bin/matugen`, `matugen 4.2.0`, retorno `0` nas consultas.
SHA-256: `16b66ac120c27f4e0c38fec2ec2b5bb8109462af611dd5270ba455956422d575`.
A ajuda lista `json`, `--import-json`, `--import-json-string`, `--config`,
`--mode`, `--dry-run`, `--prefix` e `--old-json-output`.
A conclusão abaixo vem dos ensaios, não dessa lista.

As entradas, cópias dos modelos, configurações, saídas e registros estão em
`.jangada/s1/ensaio/`. Cada tentativa tem pasta própria, `comando.json`,
`stdout.log`, `stderr.log` e `retorno.txt`. Nenhuma tentativa foi sobreposta.
Os destinos foram conferidos antes de chamar o binário.

As configurações de ensaio usam caminhos absolutos dentro do clone,
`version_check = false` e `caching = false`. Não contêm ganchos, comandos de
recarga nem configuração de papel de parede. Configuração, cache, estado,
dados, runtime e temporários usam pastas próprias por tentativa, pelas
variáveis XDG e `TMPDIR`. Não se executou `jangada-tema`.
Nos quatro contextos prontos, `image` é um caminho sintético; nenhum papel de
parede foi lido. Os nove modelos foram conferidos nesses cenários. O controle
por cor também gerou os nove modelos, mas só a sonda RGB foi comparada.
Em `hyprlock/hyprlock.conf`, `path = Null`: o retorno zero desse controle não
prova um tema utilizável. Nenhuma saída foi aplicada.
O binário, a configuração original e os nove modelos conservaram seus SHA-256.

## Fontes oficiais e apoio

Todas as consultas desta investigação ocorreram em 29/11/2026.
O repositório oficial foi aberto antes das consultas de código. Ele aponta
para `iniox.github.io/docs/matugen`, confirmando os dois destinos autorizados.
O código consultado abaixo está fixado na tag `v4.2.0`, associada pela página
de lançamento a `bb27a35`. Não se instalou, compilou ou atualizou a ferramenta.

| Fonte aberta | Evidência e limite |
|---|---|
| [Repositório oficial](https://github.com/InioX/matugen) | O README atual descreve importação JSON e uso independente do mecanismo de modelos. É pista atual, sem provar o binário instalado. |
| [Lançamento v4.2.0](https://github.com/InioX/matugen/releases/tag/v4.2.0) | Liga a tag a `bb27a35`. A página consultada mostra `17 Aug`; não sustenta o ano 2024 informado pelo apoio. |
| [Wiki Home](https://github.com/InioX/matugen/wiki) | Informa mudança para iniox.github.io e fim das atualizações nessa wiki. Não contém as citações longas atribuídas pelo apoio. |
| [Documentação indicada pelo projeto](https://iniox.github.io/docs/matugen) | A ferramenta de navegação retornou acesso indisponível. Não é fonte lida nem prova de indisponibilidade geral do sítio. |
| [v4.2.0, main.rs, State::init_engine](https://github.com/InioX/matugen/blob/v4.2.0/src/main.rs#L228-L292) | `Source::Json` carrega o arquivo; outras fontes seguem a composição dos esquemas. Importações suplementares são mescladas depois. |
| [v4.2.0, helpers.rs, leitura JSON](https://github.com/InioX/matugen/blob/v4.2.0/src/helpers.rs#L203-L214) e [geração dos esquemas](https://github.com/InioX/matugen/blob/v4.2.0/src/helpers.rs#L79-L147) | `json_from_file` lê e interpreta JSON. `generate_schemes_and_theme` trata a fonte JSON sem gerar os esquemas. |
| [v4.2.0, util/color.rs](https://github.com/InioX/matugen/blob/v4.2.0/src/util/color.rs#L103-L147) | `color_entry` produz objeto com chave `color`; `format_schemes` cria `dark`, `light`, `default`. `old_json_output` atua na exportação JSON. |
| [v4.2.0, parser/engine/replace.rs](https://github.com/InioX/matugen/blob/v4.2.0/src/parser/engine/replace.rs#L22-L75) | A lista de formatos e `format_color` incluem `hex` e `hex_stripped`. Obtido pela rota de arquivo bruto oficial após falha da página na navegação. |
| [v4.2.0, util/config.rs](https://github.com/InioX/matugen/blob/v4.2.0/src/util/config.rs#L16-L39) e [template.rs](https://github.com/InioX/matugen/blob/v4.2.0/src/template.rs#L208-L245) | A configuração admite cache, importações e papel de parede; modelos podem executar ganchos. Esses recursos foram excluídos das configurações sintéticas. |

Após a falha de DNS na primeira consulta pelo terminal, o dono aprovou em
29/11/2026, na janela do Codex, a execução pontual fora da proteção do Codex
do comando abaixo, com saída em `.jangada/s1/fontes/main.rs`.

```sh
curl --fail --silent --show-error --location --max-time 30 https://github.com/InioX/matugen/raw/refs/tags/v4.2.0/src/main.rs -o .jangada/s1/fontes/main.rs
```

O pedido foi registrado às 10:24:23 -03. O horário da aprovação é
desconhecido. As demais leituras pelo terminal tiveram pedidos pontuais na
mesma tag.

A lista inicial não mencionava `raw.githubusercontent.com`. O coordenador
conferiu que a URL em `github.com` redireciona para
`https://raw.githubusercontent.com/InioX/matugen/refs/tags/v4.2.0/src/main.rs`.
Em 29/11/2026, aceitou as cópias em `.jangada/s1/fontes/` como fontes do
repositório oficial `InioX/matugen` na tag `v4.2.0`, obtidas pelo comando de
leitura com redirecionamento aprovado pelo dono. O aceite se limita a essas
cópias. O escopo de futuras pesquisas e as proteções da sessão permanecem
os mesmos. O código copiado foi apenas lido.

A tentativa de `src/parser.rs` retornou HTTP 404;
o módulo está em `src/parser/mod.rs`. Algumas páginas de árvore e de código
retornaram `Cache miss` na navegação; não foram consideradas fontes lidas
por esse acesso.

O apoio agy pesquisador Flash foi recebido em
`.jangada/s1-pesquisa-preparo.md`, com a conferência do coordenador em
`.jangada/s1-conferencia-pesquisa.md`. Recebeu somente URLs oficiais, sem
arquivos locais. Sua pista sobre importação foi aproveitada após conferência
no README, no código da tag e nos ensaios. Foram rejeitados o sentido inverso
da migração da wiki, o ano 2024 e as citações não localizadas.
Não foi necessária nova chamada de pesquisa. O apoio não certifica esta
entrega nem substitui sua revisão independente.

## Formato comprovado

Exemplo parcial do contexto aceito para `default` escuro:

```json
{
  "image": "/CAMINHO/DO/CLONE/.jangada/s1/ensaio/imagem-sintetica.png",
  "colors": {
    "surface": {
      "dark": {"color": "#300A24"},
      "light": {"color": "#F7EEE4"},
      "default": {"color": "#300A24"}
    }
  }
}
```

Cada um dos doze papéis recebe os três ramos. `hex` e `hex_stripped` são
formatos acessíveis pelo modelo; não são chaves adicionais a preencher.
Os valores são RGB de seis dígitos precedidos por `#`, sem transparência.
O Matugen normalizou as letras hexadecimais para minúsculas, preservando RGB.
Transparências e cores ANSI fixas dos modelos permaneceram como nos originais.

O formato normativo da seção 8.1 tem metadados `versao`, `nome`, `padrao` e
mapas `dark` e `light`. A adaptação necessária é transpor esses dois mapas
para `colors.PAPEL.MODO.color`, duplicando o modo escolhido em `default`.
O Matugen não interpreta os metadados portugueses como contrato da paleta.
A futura S4 teria de validar esse contrato antes da transposição.

`--mode light` não troca o ramo `default` fornecido por `json`: o ensaio
`objetos-dark-flag-light` conservou os valores escuros de `default`.
Não foi necessária opção de compatibilidade para os modelos atuais.
`--old-json-output` não foi usado; a fonte o liga à exportação, não à leitura
do contexto. `--import-json-string` e `--prefix` foram apenas consultados na
ajuda, sem inferir sua operação por isso.

## Ensaios e preservação

Em todos os comandos abaixo, `C` é o `config.toml` conferido da pasta da
tentativa. Os caminhos dos JSON são os de `.jangada/s1/ensaio/`.
Entrada padrão: `/dev/null`; sem `--continue-on-error` ou `--dry-run`.

| Tentativa | Argumentos após `/usr/bin/matugen --config C` | Retorno | Resultado |
|---|---|---|---|
| `direta` | `json paleta.json` | 1 | Arquivo idêntico à seção 8.1; sonda falha ao resolver `colors.surface.dark.hex`. Nenhuma saída. |
| `escalares` | `json escalares-dark.json` | 1 | Ramos `colors.PAPEL.MODO` com cadeia hexadecimal; `.hex` não resolve. Nenhuma saída. |
| `objetos-dark` | `--mode dark json cores-dark.json` | 0 | Objetos com chave `color`; nove modelos e sonda preservados. |
| `objetos-light` | `--mode light json cores-light.json` | 0 | Mesmo mecanismo com `default` claro; nove modelos e sonda preservados. |
| `objetos-dark-flag-light` | `--mode light json cores-dark.json` | 0 | A opção não reescreve o `default` escuro declarado. |
| `importar` | `--import-json cores-dark.json json vazio.json` | 0 | `vazio.json` contém `{}`. Importação suplementar também preserva nove modelos e sonda. |
| `cor` | `--type scheme-fidelity --mode dark color hex '#E08AA8'` | 0 | Gera esquema derivado; 22 dos 24 valores diferem da paleta pronta. |

Nas duas falhas, o diagnóstico foi `ResolveError` e
`Value does not exist in the context`, com indicação do modelo e expressão.
Não se conclui que toda cadeia importada seja inútil: esses ramos escalares
não atendem aos acessos `.hex` exigidos pelos modelos atuais.

Cada execução com objetos conferiu 36 valores na sonda: doze `dark`, doze
`light` e doze `default`. Os 24 valores abaixo coincidiram com a entrada,
comparados numericamente como RGB; `default` coincidiu com o modo declarado.

| Papel | Escuro, entrada = saída RGB | Claro, entrada = saída RGB |
|---|---|---|
| `surface` | `#300A24` | `#F7EEE4` |
| `surface_container` | `#442035` | `#EADBC9` |
| `on_surface` | `#EADBC9` | `#300A24` |
| `on_surface_variant` | `#A3A8BD` | `#5A4654` |
| `primary` | `#E08AA8` | `#9C3A62` |
| `on_primary` | `#180F1B` | `#FFFFFF` |
| `primary_container` | `#6B2D4E` | `#F2CFDC` |
| `on_primary_container` | `#F7D9E4` | `#3A0A22` |
| `tertiary` | `#FFC857` | `#7A5400` |
| `error` | `#FF7168` | `#A12D2B` |
| `outline_variant` | `#8A6680` | `#9A8090` |
| `shadow` | `#180F1B` | `#000000` |

Foram conferidas as 62 ocorrências cromáticas dos nove modelos por execução,
mais a variável sintética `image` do hyprlock. A comparação usou o conteúdo
esperado dos modelos, admitindo normalização hexadecimal, e não apenas
existência de arquivos. Nenhuma saída ficou vazia ou reteve `{{` ou `}}`.

| Modelo original | Ocorrências cromáticas | Escuro e claro |
|---|---:|---|
| `hypr.lua` | 4 | Valores preservados |
| `waybar.css` | 6 | Valores preservados |
| `mako` | 5 | Valores preservados |
| `fuzzel.ini` | 7 | Valores preservados, incluindo sufixos de transparência |
| `hyprlock.conf` | 6 | Valores preservados e `image` sintético resolvido |
| `ghostty` | 6 | Valores preservados; ANSI fixa |
| `alacritty.toml` | 6 | Valores preservados; ANSI fixa |
| `sddm.conf` | 8 | Valores preservados, incluindo transparência antes do RGB |
| `fichas.json` | 14 | Sete fichas em cada modo, aceitas por `fichas.validar()` sem reserva |

Saídas relevantes do modelo real `hypr.lua`:

| Campo | Escuro | Claro |
|---|---|---|
| `borda_ativa` | `rgba(e08aa8ee)` | `rgba(9c3a62ee)` |
| `borda_inativa` | `rgba(8a6680aa)` | `rgba(9a8090aa)` |
| `borda_agente` | `rgba(ffc857ee)` | `rgba(7a5400ee)` |
| `sombra` | `rgba(180f1bee)` | `rgba(000000ee)` |

No controle por cor, a sonda mostrou `primary.dark = #ffb0ca`,
`surface.dark = #181213` e `tertiary.dark = #9ad596`. Só dois valores
coincidiram com a paleta pronta: `on_primary.light = #ffffff` e
`shadow.light = #000000`. O coordenador conferiu `path = Null` na saída
`hyprlock/hyprlock.conf` do ensaio original e da reprodução independente.

## Reprodução independente dos registros locais

Na raiz desta base, o trecho abaixo cria uma pasta nova, extrai os dados
versionados da seção 8.1 e repete as sete tentativas. Não usa os registros
anteriores nem escreve configuração ativa. A pasta deve estar ausente.
O código serve somente ao ensaio, sem criar comando ou adaptador de produto.

```sh
python3 - <<'PY'
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib

sys.dont_write_bytecode = True
raiz = Path.cwd().resolve()
base = raiz / '.jangada/s1-repro'
base.mkdir(parents=True, exist_ok=False)
doc = (raiz / 'docs/crepusculo/especificacao.md').read_text()
secao = doc.split('### 8.1 Arquivo de paleta', 1)[1]
p = json.loads(secao.split('```json\n', 1)[1].split('```', 1)[0])
assert len(p['dark']) == len(p['light']) == 12
shutil.copytree(raiz / 'temas/matugen/modelos', base / 'modelos')
orig = tomllib.loads((raiz / 'temas/matugen/config.toml').read_text())
assert len(orig['templates']) == 9
def gravar(nome, valor):
    (base / nome).write_text(json.dumps(valor, indent=2) + '\n')
gravar('paleta.json', p)
gravar('vazio.json', {})
imagem = str(base / 'imagem-sintetica.png')
for modo in ('dark', 'light'):
    cores = {r: {m: {'color': p[modo if m == 'default' else m][r]}
                 for m in ('dark', 'light', 'default')} for r in p['dark']}
    gravar(f'cores-{modo}.json', {'colors': cores, 'image': imagem})
    if modo == 'dark':
        escalares = {r: {m: v['color'] for m, v in ms.items()}
                     for r, ms in cores.items()}
        gravar('escalares-dark.json', {'colors': escalares, 'image': imagem})
sonda = '\n'.join(f'{r} {m} {{{{colors.{r}.{m}.hex}}}}'
                  for r in p['dark'] for m in ('dark', 'light', 'default'))
(base / 'modelos/sonda.txt').write_text(sonda + '\n')
spec = importlib.util.spec_from_file_location('fichas', raiz / 'default/visual/fichas.py')
fichas = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fichas)
padrao = re.compile(r'\{\{colors\.(\w+)\.(dark|light|default)\.(hex|hex_stripped)\}\}')
casos = {
    'direta': ['json', str(base / 'paleta.json')],
    'escalares': ['json', str(base / 'escalares-dark.json')],
    'objetos-dark': ['--mode', 'dark', 'json', str(base / 'cores-dark.json')],
    'objetos-light': ['--mode', 'light', 'json', str(base / 'cores-light.json')],
    'objetos-dark-flag-light': ['--mode', 'light', 'json', str(base / 'cores-dark.json')],
    'importar': ['--import-json', str(base / 'cores-dark.json'), 'json', str(base / 'vazio.json')],
    'cor': ['--type', 'scheme-fidelity', '--mode', 'dark', 'color', 'hex', '#E08AA8'],
}
for nome, args in casos.items():
    pasta = base / nome
    pasta.mkdir()
    ambiente = os.environ.copy()
    for chave in ('XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_STATE_HOME',
                  'XDG_DATA_HOME', 'XDG_RUNTIME_DIR', 'TMPDIR'):
        destino = pasta / chave
        destino.mkdir(mode=0o700)
        ambiente[chave] = str(destino)
    modelos = {'sonda': {'input_path': 'sonda.txt', 'output_path': 'sonda.txt'}}
    if nome not in ('direta', 'escalares'):
        modelos.update(orig['templates'])
    conf = '[config]\nversion_check = false\ncaching = false\n\n'
    caminhos = {}
    for chave, modelo in modelos.items():
        entrada = base / 'modelos' / Path(modelo['input_path']).name
        relativo = (Path('sonda.txt') if chave == 'sonda' else
                    Path(modelo['output_path']).relative_to('~/.config/jangada'))
        saida = pasta / 'saida' / relativo
        assert entrada.is_file() and entrada.resolve().is_relative_to(base)
        assert saida.resolve().is_relative_to(pasta / 'saida')
        caminhos[chave] = (entrada, saida)
        conf += (f'[templates.{chave}]\ninput_path = {json.dumps(str(entrada))}\n'
                 f'output_path = {json.dumps(str(saida))}\n\n')
    config = pasta / 'config.toml'
    config.write_text(conf)
    assert set(tomllib.loads(conf)['config']) == {'version_check', 'caching'}
    cmd = ['/usr/bin/matugen', '--config', str(config)] + args
    (pasta / 'comando.json').write_text(json.dumps(cmd))
    with (pasta / 'stdout.log').open('wb') as out, (pasta / 'stderr.log').open('wb') as err:
        rc = subprocess.run(cmd, env=ambiente, stdin=subprocess.DEVNULL,
                            stdout=out, stderr=err, timeout=30).returncode
    (pasta / 'retorno.txt').write_text(str(rc) + '\n')
    print(nome, 'retorno', rc)
    if nome in ('direta', 'escalares'):
        assert rc == 1 and not caminhos['sonda'][1].exists()
        continue
    assert rc == 0
    modo = 'light' if nome == 'objetos-light' else 'dark'
    linhas = caminhos['sonda'][1].read_text().splitlines()
    assert len(linhas) == 36
    diferentes = 0
    for linha in linhas:
        papel, variante, valor = linha.split()
        esperado = p[modo if variante == 'default' else variante][papel]
        igual = int(valor[1:], 16) == int(esperado[1:], 16)
        if variante != 'default' and not igual:
            diferentes += 1
        if nome != 'cor':
            assert igual, linha
    if nome == 'cor':
        print('Diferenças por cor:', diferentes, 'de 24')
        assert diferentes == 22
        continue
    ocorrencias = 0
    for chave, (entrada, saida) in caminhos.items():
        if chave == 'sonda':
            continue
        texto = entrada.read_text()
        ocorrencias += len(padrao.findall(texto))
        def substituir(c):
            papel, variante, formato = c.groups()
            valor = p[modo if variante == 'default' else variante][papel].lower()
            return valor[1:] if formato == 'hex_stripped' else valor
        esperado = padrao.sub(substituir, texto).replace('{{image}}', imagem)
        obtido = saida.read_text()
        assert obtido and '{{' not in obtido and '}}' not in obtido
        assert obtido == esperado, chave
    assert ocorrencias == 62
    dados = json.loads(caminhos['fichas'][1].read_text())
    assert fichas.validar(dados) == dados
    print('36 cores; 9 modelos; 62 ocorrências; sem resíduos ou reserva')
PY
```

## Comparação dos caminhos e trabalho futuro

| Caminho da seção 8 | Evidência | Limites para S4 |
|---|---|---|
| 1, Matugen com contexto pronto | Comprovado no binário instalado e nos nove modelos atuais, com os dois modos | Exige validar e transpor a paleta, preencher `default` e `image`, preparar configuração sem efeitos externos e conferir todas as saídas. Versões diferentes precisam de nova conferência. |
| 2, substituição própria em Python | Alternativa descrita pela especificação, sem implementação nesta tarefa | Evita depender da interpretação JSON do Matugen, mas cria outro mecanismo de modelos e exige definir suas regras, erros e compatibilidade. |

A recomendação pelo caminho 1 evita criar um segundo interpretador para os
modelos que já funcionam. Não depende de aproximar a paleta por uma cor.
Não há evidência de impedimento que obrigue o caminho 2 nesta versão.

A futura S4 ainda teria de gerar tudo numa pasta temporária, recusar
marcadores residuais e contraste inválido antes de publicar qualquer saída.
O retorno zero do Matugen não substitui essas travas. Também permanecem
simulação, cópia de segurança, retorno ao tema por imagem e recarga
autorizada, conforme a seção 8.2. O ensaio não implementa esses requisitos.
A conferência visual em tela real permanece na S6.

## Suíte do Shell e portão de revisão

Foi executada uma única suíte isolada, sem sobreposição, com entrada
`/dev/null`. O comando efetivo foi:

```sh
pasta="$PWD/.jangada/s1/suite-01"
mkdir "$pasta"
mkdir "$pasta/tmp" "$pasta/config" "$pasta/cache" "$pasta/state" "$pasta/data"
env -u JANGADA_ISOLADO -u JANGADA_DELEGAR -u JANGADA_PAPEL -u JANGADA_PAPEL_AJUSTE \
  JANGADA_PATH="$PWD" PYTHONDONTWRITEBYTECODE=1 TMPDIR="$pasta/tmp" \
  XDG_CONFIG_HOME="$pasta/config" XDG_CACHE_HOME="$pasta/cache" \
  XDG_STATE_HOME="$pasta/state" XDG_DATA_HOME="$pasta/data" \
  bash testes/verificar.sh </dev/null >"$pasta/verificar.log" 2>&1
resultado=$?
printf '%s\n' "$resultado" >"$pasta/verificar.rc"
```

A execução ocorreu pelo invólucro `.jangada/s1/rodar-suite.sh`, apresentado
por `jangada-filtrar`. O log íntegro tem 1150 linhas e nenhum byte NUL;
`verificar.rc` contém `1`. Não se repetiu a suíte para obter resultado verde.
SHA-256 do log: `36e773b4908530903bbbcd7541b0f6d37a1ef293ece4728bde289fc2a1520ccc`.

| Etapa | S1 isolada | Comparação com S0 |
|---|---|---|
| Capacidades | `bwrap`, `shellcheck`, `jq`, `zsh` presentes; `sem-rede` ausente, linhas 2 a 7 | A medição externa principal da S0 tinha todas as capacidades. |
| Sintaxe, modelos Lua, vidro, JSONC/TOML e fichas | Sem falhas; seis testes de fichas passaram, linhas 9 a 36 | Compatível com o resultado principal da S0. |
| Hyprland aninhado | Pulado por ausência de Wayland/Hyprland, linha 39 | Passou na medição externa da S0. |
| Barra e integração com Core | Sete falhas em `barra-comandos-core.sh`, linhas 95 a 152 | O `mktemp` tenta `$HOME/.cache/teste-barra.XXXX`, recebe sistema somente leitura e deixa caminhos como `/entrada.jsonc`. Sintoma também registrado nas tentativas locais da S0. |
| Interface Qt | 242 testes, quatro falhas, linhas 451 a 492 | Casos de reutilização e abertura de soquete; a S0 externa passou nos 242. A S0 local também registrou quatro falhas ligadas a soquetes e prazo. |
| Utilitários, Vigia, regras e fronteira com Core | Sem falha de etapa registrada, linhas 507 a 1055 | Compatível com S0; não compensa as etapas que falharam. |
| Atualização | Cinco falhas em 14 testes de `update-codigo.py`, linhas 1094 a 1148 | `bwrap: loopback: Failed to create NETLINK_ROUTE socket: Operation not permitted`. A medição externa da S0 passou nos 14. |
| Total | Três etapas com falha; retorno 1, linha 1150 | S0 externa: retorno 0, 1026 linhas, todos os testes passaram. |

Os quatro casos Qt foram `test_cli_reutiliza_processo_existente`,
`test_importacao_interna_informa_causa_sem_pedir_qt`,
`test_segundo_clique_reutiliza_janela_e_abre_formulario` e
`test_soquete_sem_confirmacao_nao_indica_sucesso`. O log mostra prazo
esgotado ou impossibilidade de abrir o soquete. A comparação documental com
S0 não demonstra sozinha a causa única de cada falha.

As mensagens de escrita recusada e NETLINK mostram restrições do ambiente.
Como nenhum executável mudou, não se atribuem essas falhas à investigação;
também não se declara ausência de regressão sem a conferência externa.
O coordenador informou que a suíte externa da cabeça anterior `8139703`
terminou com código 0. A conferência externa da cabeça corrigida está pendente.

O trecho de reprodução acima também foi executado, em pasta nova:
retornos `1, 1, 0, 0, 0, 0, 0`, 36 cores e 62 ocorrências conferidas nas
quatro execuções com objetos, com 22 diferenças no controle por cor.

S1 fica em revisão. A r1 retornou `REVISAR`. As duas correções documentais
aguardam o aval do coordenador para a r2.
Nenhuma integração ou publicação foi realizada.
