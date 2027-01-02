#!/usr/bin/env bash
# Testa jangada-perfil (exportar e importar) em casas temporárias e PATH fechado.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -I - "$PWD" <<'PY'
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import pty
import select
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib

sys.dont_write_bytecode = True
RAIZ = Path(sys.argv.pop())

ESPERADOS_LISTA_FECHADA = {
    'config/jangada/jangada.conf',
    'config/jangada/fichas.json',
    'config/jangada/hypr/usuario.lua',
    'config/jangada/hypr/monitores.lua',
    'config/jangada/hypr/cores.lua',
    'config/jangada/waybar/config.jsonc',
    'config/jangada/waybar/style.css',
    'config/jangada/waybar/cores.css',
    'config/jangada/alacritty/alacritty.toml',
    'config/jangada/ghostty/config',
    'config/jangada/fuzzel/fuzzel.ini',
    'config/jangada/mako/config',
    'config/jangada/yazi/theme.toml',
    'config/jangada/hyprlock/hyprlock.conf',
    'config/jangada/modos/foco.sh',
    'home/.zshrc',
    'config/starship.toml',
    'local/bin/janelas.sh',
    'local/bin/ditado.sh',
    'local/bin/assistente.sh',
    'papel/mar.png',
}


def montar_cabecalho_chave(tipo: str = '') -> str:
    meio = f'{tipo} ' if tipo else ''
    return '-----BEG' + 'IN ' + meio + 'PRIV' + 'ATE KEY-----'


def montar_token_gh() -> str:
    return 'gh' + 'p_' + ''.join(chr(ord('A') + (i % 26)) for i in range(36))


def criar_png(caminho: Path, cor: tuple[int, int, int] = (40, 120, 180)) -> bytes:
    def bloco(tipo: bytes, dados: bytes) -> bytes:
        return struct.pack('!I', len(dados)) + tipo + dados + struct.pack('!I', zlib.crc32(tipo + dados))

    dados = (
        b'\x89PNG\r\n\x1a\n'
        + bloco(b'IHDR', struct.pack('!IIBBBBB', 8, 8, 8, 2, 0, 0, 0))
        + bloco(b'IDAT', zlib.compress((b'\0' + bytes(cor) * 8) * 8))
        + bloco(b'IEND', b'')
    )
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(dados)
    return dados


def ler_ate(fd: int, marcador: bytes | None = None, timeout: float = 15.0) -> bytes:
    buf = bytearray()
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        espera = max(0.05, min(0.2, limite - time.monotonic()))
        prontos, _, _ = select.select([fd], [], [], espera)
        if not prontos:
            if marcador and marcador in buf:
                return bytes(buf)
            continue
        try:
            pedaco = os.read(fd, 4096)
        except OSError:
            break
        if not pedaco:
            break
        buf.extend(pedaco)
        if marcador and marcador in buf:
            return bytes(buf)
    return bytes(buf)


class TestePerfil(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix='jangada-perfil-')
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name).resolve()
        self.tmp_limpo = self.raiz / 'temporario'
        self.tmp_limpo.mkdir()
        self.repo = self.raiz / 'repo'
        (self.repo / 'bin').mkdir(parents=True)
        (self.repo / 'install').mkdir(parents=True)
        for nome in ('jangada-perfil', 'jangada-shell-config'):
            shutil.copy2(RAIZ / 'bin' / nome, self.repo / 'bin' / nome)
        shutil.copy2(RAIZ / 'install/lib.sh', self.repo / 'install/lib.sh')

        self.falsos = self.raiz / 'falsos'
        self.falsos.mkdir()
        for util in (
            'bash', 'sh', 'env', 'python3', 'sed', 'cp', 'stat', 'cmp',
            'date', 'dirname', 'mkdir', 'rm', 'mv', 'mktemp', 'chmod', 'cat',
        ):
            real = shutil.which(util)
            if real:
                (self.falsos / util).symlink_to(real)

        self.drive_pai = self.raiz / 'DriveMontado'
        self.drive_pai.mkdir()
        self.pasta_perfil = self.drive_pai / 'Jangada-perfil'

        self.casa_a = self.raiz / 'ana'
        self.casa_b = self.raiz / 'bia'
        self.casa_a.mkdir()
        self.casa_b.mkdir()

    def env_casa(self, casa: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
        env = {
            'HOME': str(casa),
            'XDG_CONFIG_HOME': str(casa / '.config'),
            'XDG_STATE_HOME': str(casa / '.local/state'),
            'JANGADA_PATH': str(self.repo),
            'PATH': str(self.falsos),
            'LC_ALL': 'C.UTF-8',
            'PYTHONDONTWRITEBYTECODE': '1',
            'JANGADA_SIMULAR': '0',
        }
        if extra:
            env.update(extra)
        return env

    def comando_exec(
        self, prog: list[str], *, forcar_marcador: bool = False
    ) -> list[str]:
        em_isolamento = any(
            os.path.ismount(p)
            for p in ('/tmp/.jangada-isolado', '/tmp/.jangada-sem-autoridade')
        )
        if not em_isolamento and not forcar_marcador:
            return prog
        bwrap = shutil.which('bwrap')
        self.assertIsNotNone(bwrap, 'bwrap ausente para isolar o /tmp do teste')
        cmd = [
            bwrap,
            '--die-with-parent',
            '--unshare-net',
            '--ro-bind', '/', '/',
            '--bind', str(self.tmp_limpo), '/tmp',
            '--bind', str(self.raiz), str(self.raiz),
            '--proc', '/proc',
            '--dev', '/dev',
        ]
        if forcar_marcador:
            cmd += ['--ro-bind', '/dev/null', '/tmp/.jangada-isolado']
        return [*cmd, '--', *prog]

    def rodar(
        self,
        casa: Path,
        *args: str,
        extra: dict[str, str] | None = None,
        entrada: str | None = None,
        forcar_marcador: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        env = self.env_casa(casa, extra)
        self.assertEqual(env['PATH'], str(self.falsos))
        cmd = self.comando_exec(
            [str(self.repo / 'bin/jangada-perfil'), *args],
            forcar_marcador=forcar_marcador,
        )
        return subprocess.run(
            cmd,
            env=env,
            cwd=self.raiz,
            input=entrada,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def rodar_pty(
        self,
        casa: Path,
        *args: str,
        resposta: str | None = None,
        extra: dict[str, str] | None = None,
        ao_prompt=None,
    ) -> tuple[int, str]:
        env = self.env_casa(casa, extra)
        self.assertEqual(env['PATH'], str(self.falsos))
        mestre, escravo = pty.openpty()
        cmd = self.comando_exec([str(self.repo / 'bin/jangada-perfil'), *args])
        proc = subprocess.Popen(
            cmd,
            env=env,
            cwd=self.raiz,
            stdin=escravo,
            stdout=escravo,
            stderr=escravo,
            close_fds=True,
        )
        os.close(escravo)
        saida = bytearray()
        try:
            if resposta is not None or ao_prompt is not None:
                antes = ler_ate(mestre, b'[s/N] ', timeout=15.0)
                saida.extend(antes)
                if ao_prompt is not None:
                    ao_prompt()
                if resposta is not None:
                    os.write(mestre, resposta.encode('utf-8'))
            saida.extend(ler_ate(mestre, None, timeout=15.0))
            rc = proc.wait(timeout=15)
        finally:
            try:
                os.close(mestre)
            except OSError:
                pass
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
        return rc, saida.decode('utf-8', errors='replace')

    def popular_casa_a(self) -> bytes:
        cfg = self.casa_a / '.config/jangada'
        papel = self.casa_a / 'Imagens/mar.png'
        img_bytes = criar_png(papel)

        arquivos = {
            cfg / 'jangada.conf': (
                f'JANGADA_VIDRO_ALPHA=0.75\n'
                f'JANGADA_PERFIL_PASTA={self.pasta_perfil}\n'
                f'JANGADA_GPU=/dev/dri/by-path/pci-maquina-a\n'
                f'JANGADA_PROJETOS={self.casa_a}/ProjetosA\n'
                f'JANGADA_REPO={self.casa_a}/repoA\n'
                f'JANGADA_WORKTREES={self.casa_a}/wtA\n'
                f'JANGADA_ISOLAR_ESCRITA={self.casa_a}/dadosA\n'
                f'JANGADA_PAPEL={papel}\n'
            ),
            cfg / 'fichas.json': '{"dark": {"primaria": "#112233"}}\n',
            cfg / 'hypr/usuario.lua': (
                f'-- config pessoal\n'
                f'local pasta = "{self.casa_a}/docs"\n'
                f'local uri = "file://{self.casa_a}/uri"\n'
                f'local vizinha = "{self.casa_a}bela/nao-trocar"\n'
            ),
            cfg / 'hypr/monitores.lua': 'hl.config("monitor", "DP-1,preferred,0x0,1")\n',
            cfg / 'hypr/cores.lua': 'return { borda = "0xff112233" }\n',
            cfg / 'waybar/config.jsonc': (
                f'{{\n  "custom/teste": {{"exec": "{self.casa_a}/.local/bin/janelas.sh"}}\n}}\n'
            ),
            cfg / 'waybar/style.css': 'window#waybar { font-size: 13px; }\n',
            cfg / 'waybar/cores.css': '@define-color primaria #112233;\n',
            cfg / 'alacritty/alacritty.toml': f'[general]\nworking_directory = "{self.casa_a}/notas"\n',
            cfg / 'ghostty/config': 'font-size = 12\n',
            cfg / 'fuzzel/fuzzel.ini': '[main]\nfont=monospace:size=12\n',
            cfg / 'mako/config': f'background-color=#112233\n# fundo ~/Imagens/mar.png\n',
            cfg / 'yazi/theme.toml': '[manager]\n',
            cfg / 'hyprlock/hyprlock.conf': f'background {{\n  path = {papel}\n}}\n',
            cfg / 'modos/foco.sh': '#!/bin/sh\necho foco\n',
            self.casa_a / '.zshrc': (
                f'export MEU_DIR="{self.casa_a}/meus"\n'
                f'export OUTRO="{self.casa_a}bela/fica"\n'
                '# >>> jangada >>>\n'
                'export JANGADA_PATH="/opt/jangada-origem"\n'
                '[ -f "$JANGADA_PATH/jangada.sh" ] && . "$JANGADA_PATH/jangada.sh"\n'
                '# <<< jangada <<<\n'
            ),
            self.casa_a / '.config/starship.toml': 'add_newline = false\n',
            self.casa_a / '.local/bin/janelas.sh': '#!/bin/sh\necho janelas\n',
            self.casa_a / '.local/bin/ditado.sh': '#!/bin/sh\necho ditado\n',
            self.casa_a / '.local/bin/assistente.sh': '#!/bin/sh\necho assistente\n',
        }
        for arq, texto in arquivos.items():
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_text(texto, encoding='utf-8')
        for sc in ('janelas.sh', 'ditado.sh', 'assistente.sh'):
            (self.casa_a / '.local/bin' / sc).chmod(0o755)

        # Arquivos proibidos e restos antigos de cada tipo ao lado dos permitidos.
        proibidos = {
            cfg / 'jangada.conf.jangada-20270101-120000.bak': 'backup antigo\n',
            cfg / 'alacritty/alacritty.toml.bak': 'backup interno\n',
            cfg / 'alacritty/alacritty.toml.jangada-20270101': 'resto jangada\n',
            cfg / 'hyprlock/hyprlock.conf.antes-fixo-20261111': 'resto antes\n',
            cfg / 'hyprlock/papeis.conf': 'background { monitor = DP-1 }\n',
            cfg / 'modos/x.json.anterior': '{}\n',
            cfg / 'mako/config.orig': 'orig\n',
            cfg / 'fuzzel/fuzzel.ini.old': 'old\n',
            cfg / 'yazi/theme.toml.importado': 'importado\n',
            cfg / 'ghostty/config~': 'til\n',
            cfg / 'calendario.url': 'https://exemplo.invalid/cal.ics\n',
            cfg / 'eventos.json': '[]\n',
            cfg / 'agenda.json': '[]\n',
            cfg / 'allowed_signers': 'usuario namespaces="git" ssh-ed25519 AAAA\n',
            cfg / 'id_ed25519': montar_cabecalho_chave('OPENSSH') + '\nabc\n',
            cfg / 'modos/chave.key': montar_cabecalho_chave() + '\nabc\n',
            cfg / 'alacritty/.env': 'TOK' + 'EN=' + '1234' + '567890\n',
            cfg / 'login.json': '{"sess' + 'ion": "valor_' + 'falso_12345"}\n',
            cfg / 'token.txt': montar_token_gh() + '\n',
            cfg / 'extra-nao-listado.conf': 'fora da lista\n',
            self.casa_a / '.bashrc': 'echo nao-entra\n',
            self.casa_a / '.config/outro.toml': 'fora = true\n',
            self.casa_a / '.local/bin/outro.sh': '#!/bin/sh\necho fora\n',
        }
        for arq, texto in proibidos.items():
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_text(texto, encoding='utf-8')
        return img_bytes

    def arvore_arquivos(self, pasta: Path) -> set[str]:
        return {
            p.relative_to(pasta).as_posix()
            for p in pasta.rglob('*')
            if p.is_file() or p.is_symlink()
        }

    def subpasta_unica(self) -> Path:
        subs = sorted(p for p in self.pasta_perfil.iterdir() if p.is_dir())
        self.assertEqual(len(subs), 1, subs)
        return subs[0]

    def test_lista_fechada_ida_volta_preservacao_permissoes_e_idempotencia(self) -> None:
        img_bytes = self.popular_casa_a()

        # Simulação da exportação não cria nada.
        r_sim = self.rodar(self.casa_a, 'exportar', extra={'JANGADA_SIMULAR': '1'})
        self.assertEqual(r_sim.returncode, 0, r_sim.stdout + r_sim.stderr)
        self.assertIn('[simulação]', r_sim.stdout)
        self.assertFalse(self.pasta_perfil.exists())

        # Exportação real usando JANGADA_PERFIL_PASTA do jangada.conf.
        r_exp = self.rodar(self.casa_a, 'exportar')
        self.assertEqual(r_exp.returncode, 0, r_exp.stdout + r_exp.stderr)
        self.assertIn('1 exportação(ões) completa(s)', r_exp.stdout)
        # Restos antigos resumidos em uma linha por pasta; hyprlock/papeis.conf fora.
        self.assertIn('alacritty: 2 cópias ou restos antigos ignorados', r_exp.stderr)
        self.assertIn('hyprlock: 1 cópia ou resto antigo ignorado', r_exp.stderr)
        self.assertIn('modos: 1 cópia ou resto antigo ignorado', r_exp.stderr)
        self.assertNotIn('hyprlock.conf.antes-fixo-20261111', r_exp.stderr)
        self.assertIn('hyprlock/papeis.conf', r_exp.stderr)

        sub = self.subpasta_unica()
        encontrados = self.arvore_arquivos(sub)
        self.assertEqual(encontrados, ESPERADOS_LISTA_FECHADA | {'manifesto.json'})

        # Confere marcador só como componente inteiro (inclusive em file://) e imagem byte a byte.
        usuario_exp = (sub / 'config/jangada/hypr/usuario.lua').read_text(encoding='utf-8')
        self.assertIn('@JANGADA_HOME@/docs', usuario_exp)
        self.assertIn('file://@JANGADA_HOME@/uri', usuario_exp)
        self.assertIn(f'{self.casa_a}bela/nao-trocar', usuario_exp)
        self.assertEqual((sub / 'papel/mar.png').read_bytes(), img_bytes)
        self.assertEqual(stat.S_IMODE(sub.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((sub / 'manifesto.json').stat().st_mode), 0o600)

        # Prepara casa B com configurações próprias.
        cfg_b = self.casa_b / '.config/jangada'
        (cfg_b / 'hypr').mkdir(parents=True)
        (cfg_b / 'waybar').mkdir(parents=True)
        (cfg_b / 'hypr/monitores.lua').write_text('hl.config("monitor", "HDMI-A-1,preferred,0x0,1")\n', encoding='utf-8')
        (cfg_b / 'waybar/config.jsonc').write_text('{"antigo": true}\n', encoding='utf-8')
        conf_b = cfg_b / 'jangada.conf'
        conf_b.write_text(
            f'JANGADA_VIDRO_ALPHA=0.90\n'
            f'JANGADA_GPU=/dev/dri/by-path/pci-maquina-b\n'
            f'JANGADA_PROJETOS={self.casa_b}/ProjetosB\n'
            f'JANGADA_REPO={self.casa_b}/repoB\n'
            f'JANGADA_WORKTREES={self.casa_b}/wtB\n'
            f'JANGADA_ISOLAR_ESCRITA={self.casa_b}/dadosB\n'
            f'JANGADA_ISOLAR_CASA=minima\n',
            encoding='utf-8',
        )
        conf_b.chmod(0o600)
        (self.casa_b / '.zshrc').write_text(
            'export VELHO=1\n'
            '# >>> jangada >>>\n'
            'export JANGADA_PATH="/opt/jangada-destino"\n'
            '[ -f "$JANGADA_PATH/jangada.sh" ] && . "$JANGADA_PATH/jangada.sh"\n'
            '# <<< jangada <<<\n',
            encoding='utf-8',
        )

        # Simulação da importação não cria nem altera nada.
        r_sim_imp = self.rodar(
            self.casa_b, 'importar', str(self.pasta_perfil), extra={'JANGADA_SIMULAR': '1'}
        )
        self.assertEqual(r_sim_imp.returncode, 0, r_sim_imp.stdout + r_sim_imp.stderr)
        self.assertIn('[simulação]', r_sim_imp.stdout)
        self.assertEqual((cfg_b / 'waybar/config.jsonc').read_text(encoding='utf-8'), '{"antigo": true}\n')
        self.assertFalse(list(cfg_b.rglob('*.bak')))

        # Importação real com confirmação no pseudoterminal.
        rc, saida = self.rodar_pty(self.casa_b, 'importar', str(self.pasta_perfil), resposta='s\n')
        self.assertEqual(rc, 0, saida)
        # Diff inteiro mostrado para todos os arquivos de texto (inclusive waybar, alacritty, starship).
        self.assertIn('waybar/config.jsonc', saida)
        self.assertIn('alacritty/alacritty.toml', saida)
        self.assertIn('starship.toml', saida)
        self.assertIn('JANGADA_GPU: local=/dev/dri/by-path/pci-maquina-b', saida)
        # Orienta a rodar jangada-tema --aplicar-papel quando há papel.
        self.assertIn('jangada-tema --aplicar-papel', saida)
        # Ordem do resumo/escrita: imagem primeiro, jangada.conf por último.
        pos_papel = saida.index('[novo] ' + str(cfg_b / 'papeis/mar.png'))
        pos_waybar = saida.index('[alterado] ' + str(cfg_b / 'waybar/config.jsonc'))
        pos_conf = saida.index('[alterado] ' + str(conf_b))
        self.assertLess(pos_papel, pos_waybar)
        self.assertLess(pos_waybar, pos_conf)

        # Monitores preservado; perfil foi para .importado.
        self.assertIn('HDMI-A-1', (cfg_b / 'hypr/monitores.lua').read_text(encoding='utf-8'))
        self.assertIn('DP-1', (cfg_b / 'hypr/monitores.lua.importado').read_text(encoding='utf-8'))

        # Chaves de máquina preservadas em jangada.conf, papel apontado para papeis/.
        papel_b = cfg_b / 'papeis/mar.png'
        self.assertEqual(papel_b.read_bytes(), img_bytes)
        conf_b_txt = conf_b.read_text(encoding='utf-8')
        self.assertIn('JANGADA_VIDRO_ALPHA=0.75', conf_b_txt)
        self.assertIn('JANGADA_GPU=/dev/dri/by-path/pci-maquina-b', conf_b_txt)
        self.assertIn(f'JANGADA_PROJETOS={self.casa_b}/ProjetosB', conf_b_txt)
        self.assertIn(f'JANGADA_REPO={self.casa_b}/repoB', conf_b_txt)
        self.assertIn(f'JANGADA_WORKTREES={self.casa_b}/wtB', conf_b_txt)
        self.assertIn(f'JANGADA_ISOLAR_ESCRITA={self.casa_b}/dadosB', conf_b_txt)
        self.assertIn('JANGADA_ISOLAR_CASA=minima', conf_b_txt)
        self.assertIn(f'JANGADA_PAPEL={papel_b}', conf_b_txt)

        # Caminho antigo do papel trocado em outros textos (hyprlock e mako).
        self.assertIn(f'path = {papel_b}', (cfg_b / 'hyprlock/hyprlock.conf').read_text(encoding='utf-8'))
        self.assertIn(f'# fundo {papel_b}', (cfg_b / 'mako/config').read_text(encoding='utf-8'))

        # Marcador trocado para casa B (inclusive em file://) sem tocar em anabela.
        usuario_b = (cfg_b / 'hypr/usuario.lua').read_text(encoding='utf-8')
        self.assertIn(f'"{self.casa_b}/docs"', usuario_b)
        self.assertIn(f'"file://{self.casa_b}/uri"', usuario_b)
        self.assertIn(f'"{self.casa_a}bela/nao-trocar"', usuario_b)

        # Bloco do zshrc preservado do destino.
        zshrc_b = (self.casa_b / '.zshrc').read_text(encoding='utf-8')
        self.assertIn(f'export MEU_DIR="{self.casa_b}/meus"', zshrc_b)
        self.assertIn('/opt/jangada-destino', zshrc_b)
        self.assertNotIn('/opt/jangada-origem', zshrc_b)

        # Permissões: destino existente manteve 0600, novos 0644 e scripts 0755.
        self.assertEqual(stat.S_IMODE(conf_b.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((cfg_b / 'fichas.json').stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(papel_b.stat().st_mode), 0o644)
        for sc in ('janelas.sh', 'ditado.sh', 'assistente.sh'):
            self.assertEqual(stat.S_IMODE((self.casa_b / '.local/bin' / sc).stat().st_mode), 0o755)

        # Cópias de segurança criadas para os arquivos existentes que mudaram.
        self.assertTrue(list(cfg_b.glob('jangada.conf.jangada-*.bak')))
        self.assertTrue(list((cfg_b / 'waybar').glob('config.jsonc.jangada-*.bak')))
        self.assertTrue(list(self.casa_b.glob('.zshrc.jangada-*.bak')))

        # Segunda importação: nenhuma mudança, não pede confirmação e não gera novas reservas.
        baks_antes = sorted(self.casa_b.rglob('*.bak'))
        r_imp2 = self.rodar(self.casa_b, 'importar', str(self.pasta_perfil))
        self.assertEqual(r_imp2.returncode, 0, r_imp2.stdout + r_imp2.stderr)
        self.assertIn('nenhuma mudança a aplicar', r_imp2.stdout)
        self.assertEqual(sorted(self.casa_b.rglob('*.bak')), baks_antes)

        # Volta: exportar da casa B e importar na casa A.
        (cfg_b / 'ghostty/config').write_text('font-size = 15\n', encoding='utf-8')
        r_exp_b = self.rodar(self.casa_b, 'exportar', str(self.pasta_perfil))
        self.assertEqual(r_exp_b.returncode, 0, r_exp_b.stdout + r_exp_b.stderr)
        self.assertIn('2 exportação(ões) completa(s)', r_exp_b.stdout)

        rc_volta, saida_volta = self.rodar_pty(
            self.casa_a, 'importar', str(self.pasta_perfil), resposta='s\n'
        )
        self.assertEqual(rc_volta, 0, saida_volta)
        self.assertEqual(
            (self.casa_a / '.config/jangada/ghostty/config').read_text(encoding='utf-8'),
            'font-size = 15\n',
        )
        self.assertIn(
            f'JANGADA_PAPEL={self.casa_a}/.config/jangada/papeis/mar.png',
            (self.casa_a / '.config/jangada/jangada.conf').read_text(encoding='utf-8'),
        )

    def test_recusas_exportacao_segredos_marcador_utf8_drive_e_isolamento(self) -> None:
        cfg = self.casa_a / '.config/jangada'
        (cfg / 'alacritty').mkdir(parents=True)
        (cfg / 'jangada.conf').write_text('JANGADA_VIDRO=1\n', encoding='utf-8')

        # 1. Pasta pai do Drive ausente; e ~/GoogleDrive local sem montagem.
        r = self.rodar(self.casa_a, 'exportar', str(self.raiz / 'DriveNaoMontado/Jangada-perfil'))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('monte o Google Drive', r.stderr)

        drive_local = self.casa_a / 'GoogleDrive'
        drive_local.mkdir()
        r_nao_montado = self.rodar(self.casa_a, 'exportar')
        self.assertNotEqual(r_nao_montado.returncode, 0)
        self.assertIn('ponto de montagem', r_nao_montado.stderr)
        # Com PASTA explícita dentro de ~/GoogleDrive, não exige ponto de montagem.
        pasta_exp_local = drive_local / 'Jangada-perfil'
        r_explicita = self.rodar(self.casa_a, 'exportar', str(pasta_exp_local))
        self.assertEqual(r_explicita.returncode, 0, r_explicita.stdout + r_explicita.stderr)
        shutil.rmtree(drive_local)

        # 2. Isolamento recusado (tanto por variável quanto pelo marcador montado).
        r_iso = self.rodar(
            self.casa_a, 'exportar', str(self.pasta_perfil), extra={'JANGADA_ISOLADO': '1'}
        )
        self.assertNotEqual(r_iso.returncode, 0)
        self.assertIn('isolamento', r_iso.stderr)
        if shutil.which('bwrap'):
            r_iso_m = self.rodar(
                self.casa_a, 'exportar', str(self.pasta_perfil), forcar_marcador=True
            )
            self.assertNotEqual(r_iso_m.returncode, 0)
            self.assertIn('isolamento', r_iso_m.stderr)

        # 3. Texto já contém o marcador @JANGADA_HOME@.
        arq = cfg / 'alacritty/alacritty.toml'
        arq.write_text('dir = "@JANGADA_HOME@/x"\n', encoding='utf-8')
        r_marc = self.rodar(self.casa_a, 'exportar', str(self.pasta_perfil))
        self.assertNotEqual(r_marc.returncode, 0)
        self.assertIn('@JANGADA_HOME@', r_marc.stderr)

        # 4. Texto não-UTF-8 recusado com o nome.
        arq.write_bytes(b'\xff\xfe\x00invalido')
        r_utf = self.rodar(self.casa_a, 'exportar', str(self.pasta_perfil))
        self.assertNotEqual(r_utf.returncode, 0)
        self.assertIn('UTF-8', r_utf.stderr)
        self.assertIn('alacritty.toml', r_utf.stderr)

        # 5. Segredos recusados sem vazar o valor, com arquivo e linha (inclusive chave/token comentados).
        cab_rsa = montar_cabecalho_chave('RSA')
        cab_ssh = montar_cabecalho_chave('OPENSSH')
        tok_gh = montar_token_gh()
        val_senha = 'Minha' + 'Falsa' + '99'
        val_api = 'valor_' + 'falso_' + '12345'
        val_url = 'Falsa$' + '987654'
        casos_segredo = [
            ('pem', f'linha1\n{cab_rsa}\nMIIEow\n', 2, 'MIIEow'),
            ('pem-comentada', f'# {cab_ssh}\n# b3BlbnNzaA\n', 1, 'b3BlbnNzaA'),
            ('openssh', f'{cab_ssh}\nb3BlbnNzaA\n', 1, 'b3BlbnNzaA'),
            ('token-prefixo', f'ok\nvalor = "{tok_gh}"\n', 2, tok_gh[:10]),
            ('token-comentado', f'ok\n-- {tok_gh}\n', 2, tok_gh[:10]),
            ('atribuicao-senha', 'x=1\n' + 'sen' + f'ha="{val_senha}"\n', 2, val_senha),
            ('atribuicao-api-key', 'export MY_' + 'API_' + f'KEY={val_api}\n', 1, val_api),
            ('url-senha-cifrao', 'url = "https://' + f'user:{val_url}@exemplo.invalid"\n', 1, val_url),
        ]
        for nome, conteudo, linha_esp, trecho_sigiloso in casos_segredo:
            with self.subTest(segredo=nome):
                arq.write_text(conteudo, encoding='utf-8')
                r_seg = self.rodar(self.casa_a, 'exportar', str(self.pasta_perfil))
                self.assertNotEqual(r_seg.returncode, 0)
                self.assertIn(f'alacritty.toml:{linha_esp}', r_seg.stderr)
                self.assertNotIn(trecho_sigiloso, r_seg.stderr)
                self.assertNotIn(trecho_sigiloso, r_seg.stdout)

        # 6. Falsos positivos permitidos: atribuição comentada, vazia, curta e referência a variável;
        # também aviso se caminho da casa sobrar como componente inteiro (ex.: prefixado).
        arq.write_text(
            '# pass' + 'word = valor_' + 'comentado_123456\n'
            '// tok' + 'en = valor_' + 'duas_barras_12345\n'
            '-- api_' + 'key = valor_' + 'lua_12345678\n'
            'API_' + 'KEY=\n'
            'tok' + 'en = "curto7"\n'
            'export GITHUB_' + 'TOKEN=$OUTRO_REF\n'
            'export SEC' + 'RET_KEY="${MINHA_VAR:-}"\n'
            'local pass' + 'word = os.getenv("SENHA")\n'
            f'backup = "/mnt/copia{self.casa_a}/resto"\n',
            encoding='utf-8',
        )
        r_ok = self.rodar(self.casa_a, 'exportar', str(self.pasta_perfil))
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
        self.assertIn('alacritty.toml:9', r_ok.stderr)

        # 7. Limite de 5 MiB em texto; 600 cópias ignoradas não contam no limite de 500 itens;
        # 501 arquivos válidos excedem o limite.
        arq.write_bytes(b'a' * (5 * 1024 * 1024 + 1))
        r_tam = self.rodar(self.casa_a, 'exportar', str(self.pasta_perfil))
        self.assertNotEqual(r_tam.returncode, 0)
        self.assertIn('acima do limite', r_tam.stderr)
        arq.write_text('ok\n', encoding='utf-8')

        pasta_cheia = cfg / 'modos'
        pasta_cheia.mkdir(parents=True, exist_ok=True)
        for i in range(600):
            (pasta_cheia / f'm{i:03d}.jangada-20270101-120000.bak').write_text('bak\n', encoding='utf-8')
        (pasta_cheia / 'valido.conf').write_text('modo=ok\n', encoding='utf-8')
        pasta_600 = self.drive_pai / 'Perfil600'
        r_600 = self.rodar(self.casa_a, 'exportar', str(pasta_600))
        self.assertEqual(r_600.returncode, 0, r_600.stdout + r_600.stderr)
        self.assertIn('modos: 600 cópias ou restos antigos ignorados', r_600.stderr)
        self.assertEqual(r_600.stderr.count('modos:'), 1)
        subs_600 = sorted(p for p in pasta_600.iterdir() if p.is_dir())
        self.assertEqual(len(subs_600), 1)
        arqs_modos = sorted(
            p.name for p in (subs_600[0] / 'config/jangada/modos').iterdir()
        )
        self.assertEqual(arqs_modos, ['valido.conf'])
        shutil.rmtree(pasta_cheia)
        shutil.rmtree(pasta_600)

        pasta_cheia.mkdir(parents=True, exist_ok=True)
        for i in range(501):
            (pasta_cheia / f'm{i:03d}.txt').write_text('x\n', encoding='utf-8')
        r_500 = self.rodar(self.casa_a, 'exportar', str(self.pasta_perfil))
        self.assertNotEqual(r_500.returncode, 0)
        self.assertIn('500 itens', r_500.stderr)
        shutil.rmtree(pasta_cheia)

        # 8. Link simbólico na origem recusado (direto e pasta intermediária).
        fora = self.raiz / 'fora.txt'
        fora.write_text('externo\n', encoding='utf-8')
        arq.unlink()
        arq.symlink_to(fora)
        r_lnk = self.rodar(self.casa_a, 'exportar', str(self.pasta_perfil))
        self.assertNotEqual(r_lnk.returncode, 0)
        self.assertIn('link simbólico', r_lnk.stderr)
        arq.unlink()

        pasta_fora = self.raiz / 'pasta_fora'
        pasta_fora.mkdir()
        (pasta_fora / 'cores.lua').write_text('return {}\n', encoding='utf-8')
        (cfg / 'hypr').symlink_to(pasta_fora)
        r_lnk_dir = self.rodar(self.casa_a, 'exportar', str(self.pasta_perfil))
        self.assertNotEqual(r_lnk_dir.returncode, 0)
        self.assertIn('link simbólico', r_lnk_dir.stderr)

    def test_confirmacao_recusa_sem_terminal_controle_e_mudanca_concorrente(self) -> None:
        cfg_a = self.casa_a / '.config/jangada'
        cfg_a.mkdir(parents=True)
        (cfg_a / 'jangada.conf').write_text('JANGADA_VIDRO=1\n', encoding='utf-8')
        (cfg_a / 'fichas.json').write_text(
            '{"texto": "linha \x1b[31mvermelha\x1b[0m\u202e\u200b\ufeff\rfalsa"}\n',
            encoding='utf-8',
        )
        # Arquivo com \f e U+2028 e sem quebra final no .zshrc para testar mescla e diff.
        (self.casa_a / '.zshrc').write_text(
            'export A="um\fdois\u2028tres"\n', encoding='utf-8'
        )
        (cfg_a / 'ghostty').mkdir(parents=True)
        (cfg_a / 'ghostty/config').write_text('sem-quebra', encoding='utf-8')
        (cfg_a / 'mako').mkdir(parents=True)
        (cfg_a / 'mako/config').write_text('cr-aqui\r\n', encoding='utf-8')

        r_exp = self.rodar(self.casa_a, 'exportar', str(self.pasta_perfil))
        self.assertEqual(r_exp.returncode, 0, r_exp.stdout + r_exp.stderr)

        cfg_b = self.casa_b / '.config/jangada'
        (cfg_b / 'ghostty').mkdir(parents=True)
        (cfg_b / 'mako').mkdir(parents=True)
        (cfg_b / 'fichas.json').write_text('{"texto": "antes"}\n', encoding='utf-8')
        (cfg_b / 'ghostty/config').write_text('sem-quebra\n', encoding='utf-8')
        (cfg_b / 'mako/config').write_text('cr-aqui\n', encoding='utf-8')

        # 1. Sem terminal (mesmo enviando "s\n" por pipe): não altera nada.
        r_pipe = self.rodar(self.casa_b, 'importar', str(self.pasta_perfil), entrada='s\n')
        self.assertNotEqual(r_pipe.returncode, 0)
        self.assertIn('sem terminal interativo', r_pipe.stderr)
        self.assertEqual((cfg_b / 'fichas.json').read_text(encoding='utf-8'), '{"texto": "antes"}\n')
        # Caracteres de controle, bidi, separadores Unicode e largura zero limpos no diff exibido.
        for proibido in ('\x1b', '\r', '\u202e', '\u200b', '\ufeff', '\u2028'):
            self.assertNotIn(proibido, r_pipe.stdout)
        # Mudança só de quebra final e mudança só de \r aparecem no diff.
        self.assertIn('Sem quebra de linha no final', r_pipe.stdout)
        self.assertIn('+cr-aqui?', r_pipe.stdout)
        # .zshrc com \f e U+2028 não perdeu conteúdo na mescla e exibe ? no terminal.
        self.assertIn('um?dois?tres', r_pipe.stdout)

        # 2. Resposta vazia, "n" e "não" no pty: não alteram nada.
        for resp in ('\n', 'n\n', 'não\n'):
            with self.subTest(resposta=resp.strip() or 'vazia'):
                rc, out = self.rodar_pty(
                    self.casa_b, 'importar', str(self.pasta_perfil), resposta=resp
                )
                self.assertEqual(rc, 0, out)
                self.assertIn('cancelada', out)
                self.assertEqual(
                    (cfg_b / 'fichas.json').read_text(encoding='utf-8'),
                    '{"texto": "antes"}\n',
                )
                self.assertFalse(list(cfg_b.glob('*.bak')))

        # 3. Destino alterado entre o diff e a confirmação: para sem sobrescrever.
        def alterar_no_meio() -> None:
            (cfg_b / 'fichas.json').write_text('{"texto": "editado-agora"}\n', encoding='utf-8')

        rc_conc, out_conc = self.rodar_pty(
            self.casa_b,
            'importar',
            str(self.pasta_perfil),
            resposta='s\n',
            ao_prompt=alterar_no_meio,
        )
        self.assertNotEqual(rc_conc, 0, out_conc)
        self.assertIn('destino mudou', out_conc)
        self.assertEqual(
            (cfg_b / 'fichas.json').read_text(encoding='utf-8'),
            '{"texto": "editado-agora"}\n',
        )
        self.assertFalse((cfg_b / 'jangada.conf').exists())

    def test_recusas_importacao_manifesto_adulterado_caminhos_links_e_extra(self) -> None:
        cfg_a = self.casa_a / '.config/jangada'
        (cfg_a / 'waybar').mkdir(parents=True)
        (cfg_a / 'waybar/style.css').write_text('body {}\n', encoding='utf-8')
        r_exp = self.rodar(self.casa_a, 'exportar', str(self.pasta_perfil))
        self.assertEqual(r_exp.returncode, 0, r_exp.stdout + r_exp.stderr)
        sub = self.subpasta_unica()
        man_path = sub / 'manifesto.json'
        man_orig = man_path.read_bytes()

        # Arquivo extra na subpasta que não está no manifesto: aviso e ignorado.
        extra = sub / 'nao-listado.txt'
        extra.write_text('extra\n', encoding='utf-8')
        r_sim = self.rodar(
            self.casa_b, 'importar', str(self.pasta_perfil), extra={'JANGADA_SIMULAR': '1'}
        )
        self.assertEqual(r_sim.returncode, 0, r_sim.stdout + r_sim.stderr)
        self.assertIn('arquivo fora do manifesto ignorado', r_sim.stderr)
        extra.unlink()

        # Manifesto adulterado: hash errado.
        (sub / 'config/jangada/waybar/style.css').write_text('adulterado\n', encoding='utf-8')
        r_hash = self.rodar(self.casa_b, 'importar', str(self.pasta_perfil))
        self.assertNotEqual(r_hash.returncode, 0)
        self.assertIn('tamanho diverge', r_hash.stderr)
        (sub / 'config/jangada/waybar/style.css').write_text('body {}\n', encoding='utf-8')

        # Hash com mesmo tamanho mas bytes trocados.
        (sub / 'config/jangada/waybar/style.css').write_text('xody {}\n', encoding='utf-8')
        r_sha = self.rodar(self.casa_b, 'importar', str(self.pasta_perfil))
        self.assertNotEqual(r_sha.returncode, 0)
        self.assertIn('SHA-256 diverge', r_sha.stderr)
        (sub / 'config/jangada/waybar/style.css').write_text('body {}\n', encoding='utf-8')

        # Esquema do manifesto: chave extra, duplicada, tipo bool, .., absoluto, fora da lista, imagem inválida.
        def testar_manifesto(conteudo: bytes, esperado: str) -> None:
            man_path.write_bytes(conteudo)
            r = self.rodar(self.casa_b, 'importar', str(self.pasta_perfil))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(esperado, r.stderr)
            man_path.write_bytes(man_orig)

        base = json.loads(man_orig.decode('utf-8'))
        testar_manifesto(b'{"versao": 1, "versao": 1}', 'chave repetida')

        com_extra = dict(base, extra=1)
        testar_manifesto(json.dumps(com_extra).encode('utf-8'), 'esquema')

        com_bool = dict(base, versao=True)
        testar_manifesto(json.dumps(com_bool).encode('utf-8'), 'versão')

        sha_ok = hashlib.sha256(b'x').hexdigest()
        for cam_ruim, trecho in (
            ('../fora', 'relativo inválido'),
            ('/etc/passwd', 'caminho proibido'),
            ('config/jangada/allowed_signers', 'arquivo proibido'),
            ('config/jangada/alacritty/a.bak', 'arquivo proibido'),
            ('config/jangada/hyprlock/hyprlock.conf.antes-fixo-1', 'arquivo proibido'),
            ('config/jangada/modos/x.json.anterior', 'arquivo proibido'),
            ('config/jangada/hyprlock/papeis.conf', 'fora da lista'),
            ('config/jangada/desconhecido.conf', 'fora da lista'),
        ):
            with self.subTest(caminho=cam_ruim):
                m = dict(base, arquivos=[{'caminho': cam_ruim, 'sha256': sha_ok, 'tamanho': 1}])
                testar_manifesto(json.dumps(m).encode('utf-8'), trecho)

        m_img = dict(
            base,
            papel={
                'caminho': 'papel/mau.sh',
                'nome': 'mau.sh',
                'origem': '/tmp/mau.sh',
                'sha256': sha_ok,
                'tamanho': 1,
            },
        )
        testar_manifesto(json.dumps(m_img).encode('utf-8'), 'extensão de imagem')

        m_img_meta = dict(
            base,
            papel={
                'caminho': 'papel/$(id).png',
                'nome': '$(id).png',
                'origem': '/tmp/ok.png',
                'sha256': sha_ok,
                'tamanho': 1,
            },
        )
        testar_manifesto(json.dumps(m_img_meta).encode('utf-8'), 'caractere proibido')

        m_img_orig = dict(
            base,
            papel={
                'caminho': 'papel/ok.png',
                'nome': 'ok.png',
                'origem': 'export',
                'sha256': sha_ok,
                'tamanho': 1,
            },
        )
        testar_manifesto(json.dumps(m_img_orig).encode('utf-8'), 'caminho completo')

        # Surrogate alto no JSON recusado sem erro de codificação.
        surr = (
            '{"versao": 1, "criado_em": "2027-01-01T00:00:00", '
            '"marcador_home": "@JANGADA_HOME@", '
            '"arquivos": [{"caminho": "config/jangada/\\ud800.conf", '
            f'"sha256": "{sha_ok}", "tamanho": 1}}], "papel": null}}'
        ).encode('utf-8')
        testar_manifesto(surr, 'UTF-8')

        # Link simbólico na origem (arquivo do perfil).
        alvo_orig = self.raiz / 'alvo-orig.css'
        alvo_orig.write_text('body {}\n', encoding='utf-8')
        arq_orig = sub / 'config/jangada/waybar/style.css'
        arq_orig.unlink()
        arq_orig.symlink_to(alvo_orig)
        r_lnk_o = self.rodar(self.casa_b, 'importar', str(self.pasta_perfil))
        self.assertNotEqual(r_lnk_o.returncode, 0)
        self.assertIn('link simbólico', r_lnk_o.stderr)
        arq_orig.unlink()
        arq_orig.write_text('body {}\n', encoding='utf-8')

        # Link simbólico no destino (pasta intermediária).
        cfg_b = self.casa_b / '.config/jangada'
        cfg_b.mkdir(parents=True)
        pasta_externa = self.raiz / 'pasta-externa'
        pasta_externa.mkdir()
        (cfg_b / 'waybar').symlink_to(pasta_externa)
        r_lnk_d = self.rodar(self.casa_b, 'importar', str(self.pasta_perfil))
        self.assertNotEqual(r_lnk_d.returncode, 0)
        self.assertIn('link simbólico', r_lnk_d.stderr)

    def test_falha_no_meio_da_exportacao_e_da_importacao(self) -> None:
        cfg_a = self.casa_a / '.config/jangada'
        cfg_a.mkdir(parents=True)
        papel_a = self.casa_a / 'Imagens/topo.png'
        img_bytes = criar_png(papel_a)
        (cfg_a / 'fichas.json').write_text('{"v": 1}\n', encoding='utf-8')
        (cfg_a / 'jangada.conf').write_text(
            f'JANGADA_VIDRO=1\nJANGADA_PAPEL={papel_a}\n', encoding='utf-8'
        )

        # 1. Exportação completa seguida de uma subpasta mais recente incompleta (sem manifesto).
        r_exp = self.rodar(self.casa_a, 'exportar', str(self.pasta_perfil))
        self.assertEqual(r_exp.returncode, 0, r_exp.stdout + r_exp.stderr)
        incompleta = self.pasta_perfil / '20991231-235959'
        (incompleta / 'config/jangada').mkdir(parents=True)
        (incompleta / 'config/jangada/fichas.json').write_text('{"v": 999}\n', encoding='utf-8')

        rc, out = self.rodar_pty(self.casa_b, 'importar', str(self.pasta_perfil), resposta='s\n')
        self.assertEqual(rc, 0, out)
        self.assertIn('incompleta ignorada', out)
        self.assertEqual(
            (self.casa_b / '.config/jangada/fichas.json').read_text(encoding='utf-8'),
            '{"v": 1}\n',
        )

        # 2. Falha no meio da publicação da importação:
        # Ordem é: 1º imagem (papeis/topo.png), 2º fichas.json (falha), 3º jangada.conf (não tocado).
        (self.casa_b / '.config/jangada/papeis/topo.png').unlink()
        (self.casa_b / '.config/jangada/fichas.json').write_text('{"v": "antes-1"}\n', encoding='utf-8')
        (self.casa_b / '.config/jangada/jangada.conf').write_text('JANGADA_VIDRO=0\n', encoding='utf-8')
        for bak in list((self.casa_b / '.config/jangada').glob('*.bak')):
            bak.unlink()

        codigo_py = (self.repo / 'bin/jangada-perfil').read_text(encoding='utf-8').split("3<<'PY'\n", 1)[1]
        codigo_py = codigo_py.rsplit('\nPY', 1)[0]

        driver = self.raiz / 'simular_falha_meio.py'
        driver.write_text(
            'import os, sys, types\n'
            'mod = types.ModuleType("jangada_perfil_teste")\n'
            'sys.modules[mod.__name__] = mod\n'
            'codigo = open(sys.argv[1], encoding="utf-8").read()\n'
            'exec(compile(codigo, sys.argv[1], "exec"), mod.__dict__)\n'
            'orig_replace = os.replace\n'
            'chamadas = {"n": 0}\n'
            'def replace_falha_segundo(src, dst):\n'
            '    chamadas["n"] += 1\n'
            '    if chamadas["n"] == 2:\n'
            '        raise OSError("falha simulada no disco")\n'
            '    return orig_replace(src, dst)\n'
            'mod.os.replace = replace_falha_segundo\n'
            'sys.exit(mod.main(sys.argv[2:]))\n',
            encoding='utf-8',
        )
        arq_codigo = self.raiz / 'miolo.py'
        arq_codigo.write_text(codigo_py, encoding='utf-8')

        env_b = self.env_casa(self.casa_b)
        mestre, escravo = pty.openpty()
        cmd_f = self.comando_exec([
            str(self.falsos / 'python3'),
            '-I',
            str(driver),
            str(arq_codigo),
            'importar',
            str(self.pasta_perfil),
        ])
        proc = subprocess.Popen(
            cmd_f,
            env=env_b,
            cwd=self.raiz,
            stdin=escravo,
            stdout=escravo,
            stderr=escravo,
            close_fds=True,
        )
        os.close(escravo)
        try:
            saida_f = bytearray(ler_ate(mestre, b'[s/N] ', timeout=15.0))
            os.write(mestre, b's\n')
            saida_f.extend(ler_ate(mestre, None, timeout=15.0))
            rc_f = proc.wait(timeout=15)
        finally:
            try:
                os.close(mestre)
            except OSError:
                pass
        texto_f = saida_f.decode('utf-8', errors='replace')
        self.assertNotEqual(rc_f, 0, texto_f)
        self.assertIn('arquivos já alterados antes da falha', texto_f)
        self.assertIn('cópias de segurança criadas', texto_f)
        self.assertIn('topo.png', texto_f)
        self.assertIn('.bak', texto_f)
        # 1º arquivo (imagem) foi publicado; 2º (fichas.json) e último (jangada.conf) ficaram intactos.
        self.assertEqual((self.casa_b / '.config/jangada/papeis/topo.png').read_bytes(), img_bytes)
        self.assertEqual(
            (self.casa_b / '.config/jangada/fichas.json').read_text(encoding='utf-8'),
            '{"v": "antes-1"}\n',
        )
        self.assertEqual(
            (self.casa_b / '.config/jangada/jangada.conf').read_text(encoding='utf-8'),
            'JANGADA_VIDRO=0\n',
        )
        self.assertFalse(list((self.casa_b / '.config/jangada').glob('*.tmp')))
        # Ambas as cópias de segurança já haviam sido criadas antes da primeira escrita.
        self.assertTrue(list((self.casa_b / '.config/jangada').glob('fichas.json.jangada-*.bak')))
        self.assertTrue(list((self.casa_b / '.config/jangada').glob('jangada.conf.jangada-*.bak')))


unittest.main(verbosity=2)
PY
