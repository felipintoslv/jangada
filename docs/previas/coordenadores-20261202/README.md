# Prévia comparativa da aba Coordenadores (02/12/2026)

Duas formas de organizar a aba Coordenadores, em Qt, para o dono comparar e
escolher antes de qualquer implementação. A Central não muda: a prévia é um
programa à parte, não é instalada nem chamada pelo jangada, e a aprovação de
uma delas não autoriza integração.

Os dados do `exemplo.json` são **fictícios**: projetos, tarefas e o texto de
"Onde parou" foram inventados para esta prévia e não vêm de nenhum registro real.

## As duas propostas

Em ambas valem os grupos da proposta C: **Ativos**, **Parados há mais de 7
dias (N)** e **Encerrados (N)**, com os dois últimos recolhidos. O primeiro
ativo já abre selecionado. A faixa "Só você faz" só aparece quando algum
coordenador espera resposta. "Retomar" só aparece em coordenador parado.

- **A+C (`--proposta a`)**: lista à esquerda com a altura toda e as tarefas
  embaixo de cada coordenador. À direita, as ações fixas no topo, "Onde parou"
  no meio, com rolagem própria, e a caixa de mensagem fixa na base. Abaixo de
  900 px de largura vira coluna única: um seletor de coordenador no topo e as
  ações secundárias no menu "Mais".
- **B+C (`--proposta b`)**: um cartão por coordenador ativo, com estado, ações,
  "Onde parou" resumido (até 6 linhas ou 300 caracteres, com Expandir), tarefas
  filhas e mensagem. Parados e encerrados ficam em gavetas recolhidas, abaixo
  dos cartões.

## Como rodar

```
python3 docs/previas/coordenadores-20261202/previa.py                    # janela, com o exemplo
python3 docs/previas/coordenadores-20261202/previa.py --proposta b --tema claro
python3 docs/previas/coordenadores-20261202/previa.py --tamanho 700x460 --captura /tmp/a.png
```

| Opção | Efeito |
|---|---|
| `--dados ARQ` | JSON de `jangada-agentes --coordenadores-json`, versão 1, validado pela `ler_coordenadores` da Central. Padrão: `exemplo.json`. |
| `--proposta a\|b` | Proposta mostrada. Padrão: `a`. |
| `--tema claro\|escuro` | Tema. Padrão: `escuro`. |
| `--tamanho 1200x780\|700x460` | Tamanho da janela. Padrão: `1200x780`. |
| `--captura ARQ.png` | Grava a janela num PNG novo e sai. Recusa arquivo que já existe, link simbólico e extensão diferente de `.png`. |
| `--agora ISO8601` | Horário de referência, com fuso, para "parado há mais de 7 dias" e "há N min". Padrão: o horário atual. As capturas usam `2026-12-02T10:00:00-03:00`. |

A prévia só lê o arquivo de `--dados`. Não chama `jangada-agentes`, não lê o
estado do jangada nem usa o tmux. A única escrita é o PNG de `--captura`
(`AGENTS.md`, exceções à regra 1). As cores e a folha de estilo são as da Central, com a
paleta de reserva das fichas nos dois temas; as fichas pessoais do dono não entram. Os botões e a caixa de
mensagem são de exibição: não copiam, não focam janela e não chamam nada.

Fora do isolamento, o plugin de entrada do Qt (fcitx) grava a própria configuração em `XDG_CONFIG_HOME`; por isso a prévia retira `QT_IM_MODULE`, `XMODIFIERS` e `GTK_IM_MODULE` e não usa o barramento de sessão, e o teste a roda com esse ambiente herdado.

## Com dados reais

```
jangada-agentes --coordenadores-json > /tmp/coordenadores.json
python3 docs/previas/coordenadores-20261202/previa.py --dados /tmp/coordenadores.json
```

Capturas feitas com dados reais **não vão para o repositório**. Grave o JSON real
e essas capturas em `.jangada/` do projeto ou numa pasta temporária, nunca em `docs/`.
As capturas desta pasta saem só do `exemplo.json`.

## Limites que a prévia respeita

- A Central não responde permissões nem envia texto ao terminal: copia o texto e
  foca a janela do coordenador.
- Cor vem sempre com glifo e texto; os dois temas valem.
- A janela pode ser estreita: o menor tamanho conferido é 700x460.
- Texto do JSON é mostrado como texto puro. Caracteres de controle e de troca de
  direção (bidi) saem, como na Central; dicas escapam o HTML.
- Limites de leitura e exibição da Central: arquivo de até 1 MiB; até 4096
  coordenadores e 4096 tarefas por coordenador; nome de sessão com letras, números,
  `_`, `.` e `-`, até 255 caracteres, terminado em `--coordenador`; caminho do projeto
  absoluto, até 4096 caracteres; "Onde parou" com até 2000 caracteres; texto de uma
  linha (nome, projeto) cortado em 200 caracteres.
- Ficam fora desta prévia: "Última linha", a hora da última consulta e os avisos de
  falha da consulta.

## O que as capturas mostram

- A+C a 700x460: o seletor ocupa o lugar da lista e "Onde parou" fica com poucas linhas
  visíveis (rolagem própria); as ações cabem em "Copiar e ir para a janela" e "Mais".
- B+C: o cartão do primeiro ativo ocupa quase toda a altura de 700x460; o segundo
  ativo e as gavetas de parados e encerrados ficam abaixo da dobra e aparecem rolando.
  A proposta A não tem esse custo, porque a lista fica sempre visível ou no seletor.

## Diferenças em relação à Central

- **Só você faz:** o contrato versão 1 não informa commits locais não enviados. A faixa
  aparece quando há coordenador esperando resposta, e o texto não promete mais que isso.
- **Tarefas filhas:** o JSON traz só o nome e se a sessão está viva. Mostra-se "sessão ativa"
  ou "sem sessão ativa", sempre com glifo e texto. O estado detalhado da tarefa vem da
  lista de sessões da Central, que a prévia não tem.
- **Parados:** coordenador em `retomada` ou `parado` com `atualizado` mais velho que 7
  dias ou sem horário. Encerrados são os de ciclo encerrado. O resto é ativo.

## Capturas do exemplo

Nome do arquivo: `PROPOSTA-TEMA-LARGURAxALTURA.png`.

### A+C

| | Claro | Escuro |
|---|---|---|
| 1200x780 | ![A, claro, 1200x780](a-claro-1200x780.png) | ![A, escuro, 1200x780](a-escuro-1200x780.png) |
| 700x460 | ![A, claro, 700x460](a-claro-700x460.png) | ![A, escuro, 700x460](a-escuro-700x460.png) |

### B+C

| | Claro | Escuro |
|---|---|---|
| 1200x780 | ![B, claro, 1200x780](b-claro-1200x780.png) | ![B, escuro, 1200x780](b-escuro-1200x780.png) |
| 700x460 | ![B, claro, 700x460](b-claro-700x460.png) | ![B, escuro, 700x460](b-escuro-700x460.png) |

## Teste

`testes/previa-coordenadores.sh` gera as 8 combinações, confere tamanho e cores, recusa
destino existente, link simbólico e dados inválidos, confere o texto puro e confirma que
`exemplo.json` e este arquivo não trazem caminho de casa nem nome de projeto real.
