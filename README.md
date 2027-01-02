<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/imagens/logo-tema-escuro.svg" />
  <img src="docs/imagens/logo-tema-claro.svg" alt="Jangada" height="96" />
</picture>

# jangada

[![verificar](https://github.com/felipintoslv/jangada/actions/workflows/verificar.yml/badge.svg)](https://github.com/felipintoslv/jangada/actions/workflows/verificar.yml)

Configuração de Arch Linux com Hyprland em Lua (0.55 ou mais novo),
com área de trabalho e ferramentas para abrir, acompanhar e revisar
sessões de agentes de IA. Usa waybar, fuzzel, mako e cores do matugen.

## O que é o Shell

O Shell é a camada de área de trabalho do jangada: sessão Hyprland, barra,
temas, menus, atalhos, tema de login e a Central de Tarefas (PyQt6). O
jangada tem dois repositórios: o Shell (este) e o
[Core](https://github.com/felipintoslv/jangada-core) (sessões de agentes,
isolamento, revisão e delegação), **instalado separadamente**. Os indicadores
de consumo e revisão saem no comando `jangada-indicadores` do Core. O Shell
chama os comandos do Core só pelo nome, via `PATH`, e funciona sem ele, sem os dados de
sessões. A raiz do Core, quando a Central precisa dela, vem de
`JANGADA_CORE_PATH`.

## Imagens do sistema

Capturas com a paleta turquesa. A Central de tarefas usa dados sintéticos no modo de simulação.

![Central de tarefas no modo escuro com a paleta turquesa](docs/imagens/central-sessoes-escuro.png)

![Central de tarefas no modo claro com a paleta turquesa](docs/imagens/central-sessoes-claro.png)

![Aba Coordenadores da Central de tarefas com a paleta turquesa](docs/imagens/central-coordenadores-escuro.png)

![Janela de conversa do Jangada Vigia com a paleta turquesa](docs/imagens/vigia-conversa-escuro.png)

![Arquitetura do Jangada Shell e fronteira com o Core](docs/imagens/arquitetura-shell.svg)

## Princípios

- **Isolamento:** sessão própria; configuração em `~/.config/jangada`,
  instalação em `~/.local/share/jangada` e estado em `~/.local/state/jangada`.
  As outras sessões e suas configurações são preservadas.
- **Cópia antes de alterar:** arquivos existentes recebem cópia de segurança;
  ajustes pessoais são criados somente quando ausentes.
- **Instalação repetível:** cada etapa pode rodar novamente e respeita a simulação.
- **Padrões separados dos ajustes:** padrões no repositório; preferências
  pessoais em `~/.config/jangada`.

## Instalação

Em cada máquina, faça o inventário antes de instalar:

```sh
git clone https://github.com/felipintoslv/jangada.git ~/.local/share/jangada
cd ~/.local/share/jangada
bin/jangada-mapear
JANGADA_SIMULAR=1 ./install.sh
./install.sh
```

Confira a simulação antes de aplicar. Depois, encerre a sessão atual e
escolha **jangada** no gerenciador de login. A instalação efetiva recusa
worktrees e a cópia de desenvolvimento, que são graváveis pelo agente.

Consulte [instalação e uso](docs/instalacao-e-uso.md) para importar ajustes
do niri, escolher GPU, preparar outras máquinas ou usar o roteiro completo em
[montar outro computador](docs/instalacao-e-uso.md#montar-outro-computador)
(`montar-maquina.sh`).
A interface alternativa do Noctalia ainda exige `qs -c noctalia-shell`;
use `componentes` quando essa interface antiga não estiver disponível.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `bin/` | comandos do Shell (`jangada-shell-config`, `jangada-sistema-update`, `jangada-shell-migrar`, barra, tema, menus) |
| `hyprland/`, `waybar/`, `temas/`, `menus/`, `integracoes/` | configuração e interface |
| `install/`, `config/`, `migrations/` | instalação, modelos pessoais e migrações |
| `docs/` | guias por assunto; `docs/historico/` guarda estudos e planos encerrados |
| `testes/` | verificação estática e testes (`testes/verificar.sh`) |

## Documentação

Antes de alterar arquivos, leia o guia do assunto da tarefa e as regras do
[AGENTS.md](AGENTS.md). Para desenvolver, rode `testes/verificar.sh` e
`jangada-validar`; veja as condições em [boas práticas](docs/boas-praticas.md).
O [índice da documentação](docs/README.md) lista todos os documentos.

| Assunto | Documento |
|---|---|
| Instalação, GPU, várias máquinas e assinatura | [Instalação e uso](docs/instalacao-e-uso.md) |
| Comandos disponíveis | [Comandos](docs/comandos.md) |
| Interface, cores, terminal, login e atalhos | [Interface](docs/interface.md) |
| Central de Tarefas: tarefas, coordenadores e cotas | [Central de tarefas](docs/central-de-tarefas.md) |
| Abas e botões da Central: real, simulado ou ausente | [O que funciona na Central](docs/central-o-que-funciona.md) |
| Abertura, revisão, encerramento, worktrees e skills | [Ciclo da tarefa](docs/ciclo-da-tarefa.md) |
| Permissões, credenciais e modelo de ameaça | [Isolamento](docs/isolamento.md) |
| Papéis, Ollama, agy e fila persistente | [Subagentes e delegação](docs/subagentes-e-delegacao.md) |
| Codex como executor e revisor | [Codex](docs/codex.md) |
| Registro de provedores | [Provedores](docs/provedores.md) |
| Atualização e migrações | [Atualização e migrações](docs/atualizacao-e-migracoes.md) |
| Indicadores pelo comando e diagnóstico do sistema | [Comandos](docs/comandos.md) e [Vigia](docs/vigia/README.md) |
| Campos e limites dos registros | [Registros](docs/registros.md) |
| Código, testes, textos e commits | [Boas práticas](docs/boas-praticas.md) |
| Música: miniplayer, indicador na barra e taxas de som | [Miniplayer](docs/miniplayer.md) |
| Cores, estados e componentes das janelas | [Identidade visual](docs/identidade-visual.md) |
| Papéis de parede, bloqueio e login | [Papéis de parede](docs/papeis-de-parede.md) |
| Transparência e desfoque | [Vidro fosco](docs/vidro-fosco.md) |
| Teclado da bandeja e escalas | [Teclado na Waybar](docs/teclado-waybar.md) |
| Estudos, auditorias e planos encerrados | [Histórico](docs/historico/README.md) |
