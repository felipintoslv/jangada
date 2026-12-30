#!/usr/bin/env python3
"""Bloqueio e retomada com programas falsos, sem acesso à sessão gráfica."""
import json
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]


class Retomada(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        self.bin = self.p / 'bin'
        self.bin.mkdir()
        self.env = dict(PATH=f'{self.bin}:/usr/bin:/bin', HOME=str(self.p),
                        XDG_CONFIG_HOME=str(self.p / 'config'), XDG_STATE_HOME=str(self.p),
                        XDG_RUNTIME_DIR=str(self.p / 'runtime'), PASTA=str(self.p))
        self.falso('pidof', 'exit 1')
        self.falso('hyprlock', 'printf "%s" "${__NV_DISABLE_EXPLICIT_SYNC-ausente}" >"$PASTA/valor"')

    def falso(self, nome, corpo):
        arq = self.bin / nome
        arq.write_text('#!/bin/bash\n' + corpo + '\n')
        arq.chmod(0o755)

    def test_ambiente(self):
        cfg = self.p / 'config/jangada/hyprlock'
        cfg.mkdir(parents=True)
        for caminho in range(4):
            if caminho == 1:
                (cfg / 'hyprlock.conf').write_text('background {\n}\n')
            if caminho == 2:
                (cfg / 'papeis.conf').write_text('background {\n}\n')
            if caminho == 3:
                self.env['XDG_RUNTIME_DIR'] = str(self.p / 'inseguro')
                (self.p / 'inseguro').symlink_to(self.p)
            for valor in (None, '0', '1', ''):
                env = self.env | ({} if valor is None else {'__NV_DISABLE_EXPLICIT_SYNC': valor})
                r = subprocess.run([REPO / 'bin/jangada-bloquear'], env=env, capture_output=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual((self.p / 'valor').read_text(), '1' if valor is None else valor)

    def renovar(self, modo='', anterior=0, pids='10 9'):
        self.env['MODO'] = modo
        (self.p / 'opcao').write_text(str(anterior))
        (self.p / 'pids').write_text(pids)
        (self.p / 'eventos').write_text('')
        self.falso('mountpoint', 'exit ' + ('0' if modo == 'montagem' else '1'))
        self.falso('pidof', 'cat "$PASTA/pids"; test -s "$PASTA/pids"')
        self.falso('hyprctl', '''exec /usr/bin/python3 - "$@" <<'PY'
import json, os, sys, time
from pathlib import Path
p = Path(os.environ['PASTA']); modo = os.environ['MODO']; a = sys.argv[1:]
if a[0] == 'instances':
    print(json.dumps([{'pid': 100, 'instance': 'falsa'}] * (0 if modo == 'zero' else 2 if modo == 'duas' else 1)))
    sys.exit(0)
assert a[:2] == ['-i', 'falsa']; a = a[2:]
with (p / 'eventos').open('a') as f: f.write(a[0] + (str(int('true' in a[1])) if a[0] == 'eval' else '') + '\\n')
if modo == 'mudo': time.sleep(10)
if a[0] == 'getoption': print(json.dumps({'option': 'misc:allow_session_lock_restore', 'bool': bool(int((p / 'opcao').read_text())), 'set': False}))
elif a[0] == 'locked':
    if modo == 'sem-resposta': sys.exit(7)
    print(json.dumps({'locked': modo != 'desbloqueada' and bool((p / 'pids').read_text())}))
elif a[0] == 'eval':
    if modo == 'eval': sys.exit(1)
    valor = str(int('true' in a[1]))
    if modo != 'ignorada': (p / 'opcao').write_text(valor)
    if modo == 'restauro' and valor == '0': sys.exit(1)
elif a[0] == 'dispatch':
    assert a[1] == 'hl.dsp.exec_cmd("jangada-bloquear")'
    if modo == 'erro': sys.exit(1)
    if modo != 'nao-sobe': (p / 'pids').write_text('20 9')
PY''')
        stat, ler = Path.stat, Path.read_bytes
        def falso_stat(p, *a, **kw):
            return SimpleNamespace(st_uid=2000 if str(p) == '/proc/9' else 1000) if str(p).startswith('/proc/') else stat(p, *a, **kw)
        def matar(fd, sinal):
            self.assertEqual(sinal, signal.SIGKILL)
            with (self.p / 'eventos').open('a') as f: f.write('kill9\n')
            if modo == 'interrupcao': raise KeyboardInterrupt()
            if modo != 'preso': (self.p / 'pids').write_text('9')
        saida = io.StringIO()
        with ExitStack() as ctx:
            ctx.enter_context(patch.dict(os.environ, self.env | ({'JANGADA_ISOLADO': '1'} if modo == 'isolado' else {}), clear=True))
            for alvo, novo in {
                'sys.argv': ['jangada-bloqueio-renovar'], 'os.getuid': lambda: 1000,
                'os.geteuid': lambda: 0 if modo == 'root' else 1000,
                'pathlib.Path.stat': falso_stat,
                'pathlib.Path.read_bytes': lambda p: (b'OUTRO=1' if modo == 'outra-sessao' else b'JANGADA_PATH=/falso\0') if str(p).startswith('/proc/') else ler(p),
                'pathlib.Path.read_text': lambda p, **kw: 'hyprlock' if str(p).startswith('/proc/') else p.read_bytes().decode(),
                'os.pidfd_open': lambda pid: os.open('/dev/null', os.O_RDONLY),
                'signal.pidfd_send_signal': matar, 'signal.signal': lambda *a: None,
                'socket.socket': lambda *a: SimpleNamespace(bind=lambda *a: None),
                'select.select': lambda r, w, x, t: (r if t and modo != 'preso' else [], [], []),
                'time.sleep': lambda s: None,
            }.items(): ctx.enter_context(patch(alvo, novo))
            ctx.enter_context(redirect_stderr(saida)); ctx.enter_context(redirect_stdout(saida))
            fonte = (REPO / 'bin/jangada-bloqueio-renovar').read_text().split("<<'PY'\n", 1)[1].rsplit('\nPY', 1)[0]
            with self.assertRaises(SystemExit) as fim: exec(compile(fonte, 'renovar', 'exec'), {})
        return fim.exception.code, saida.getvalue(), (self.p / 'eventos').read_text().splitlines()

    def test_renovar(self):
        for anterior in (0, 1):
            rc, _, eventos = self.renovar(anterior=anterior)
            self.assertEqual(rc, 0)
            self.assertEqual([e for e in eventos if e not in ('getoption', 'locked')], ['eval1', 'kill9', 'dispatch', f'eval{anterior}'])
            self.assertEqual((self.p / 'opcao').read_text(), str(anterior))
        for modo in ('zero', 'duas', 'isolado', 'montagem', 'root', 'outra-sessao', 'mudo', 'eval', 'ignorada'):
            rc, _, eventos = self.renovar(modo)
            self.assertNotEqual(rc, 0, modo)
            self.assertNotIn('kill9', eventos, modo)
        for modo in ('erro', 'nao-sobe', 'interrupcao', 'preso', 'restauro'):
            rc, saida, eventos = self.renovar(modo)
            self.assertNotEqual(rc, 0, modo)
            self.assertEqual(eventos[-2:] if modo != 'restauro' else eventos[-1:], ['eval0', 'getoption'] if modo != 'restauro' else ['eval0'])
            self.assertIn('ATENÇÃO' if modo == 'restauro' else 'segue bloqueada', saida)
        rc, _, eventos = self.renovar(pids='')
        self.assertEqual(rc, 0)
        self.assertNotIn('kill9', eventos)
        rc, saida, _ = self.renovar('nao-sobe', pids='')
        self.assertNotEqual(rc, 0)
        self.assertIn('NÃO está bloqueada', saida)
        for modo, mensagem in [('desbloqueada', 'NÃO está bloqueada'), ('sem-resposta', 'Não foi possível confirmar')]:
            rc, saida, _ = self.renovar(modo)
            self.assertNotEqual(rc, 0)
            self.assertIn(mensagem, saida)
            self.assertNotIn('Novo hyprlock em execução.', saida)

    def test_importacao(self):
        (self.p / 'json.py').write_text("open('carregado', 'w').close()\nraise RuntimeError('json da pasta atual')\n")
        self.falso('mountpoint', 'exit 1')
        self.falso('hyprctl', "echo '[]'")
        subprocess.run([REPO / 'bin/jangada-bloqueio-renovar'], cwd=self.p, env=self.env, capture_output=True)
        self.assertFalse((self.p / 'carregado').exists())


if __name__ == '__main__':
    unittest.main()
