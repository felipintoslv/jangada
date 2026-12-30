#!/usr/bin/env python3
"""Bloqueio e retomada com programas falsos, sem acesso à sessão gráfica."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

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
                runtime = self.p / 'runtime'
                runtime.rmdir() if runtime.is_dir() and not list(runtime.iterdir()) else None
                self.env['XDG_RUNTIME_DIR'] = str(self.p / 'inseguro')
                (self.p / 'inseguro').symlink_to(self.p)
            for valor in (None, '0', '1', ''):
                env = self.env | ({} if valor is None else {'__NV_DISABLE_EXPLICIT_SYNC': valor})
                r = subprocess.run([REPO / 'bin/jangada-bloquear'], env=env, capture_output=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual((self.p / 'valor').read_text(), '1' if valor is None else valor)


if __name__ == '__main__':
    unittest.main()
