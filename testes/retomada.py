#!/usr/bin/env python3
"""Bloqueio e retomada com programas falsos, sem acesso à sessão gráfica."""
import json
import fcntl
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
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
        self.falso('hyprctl', 'exit 1')
        self.falso('journalctl', 'exit 1')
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

    def test_bloquear(self):
        self.falso('pidof', 'echo 10')
        self.falso('readlink', '[[ "$MODO" != ilegivel ]] || exit 1; echo "mnt:[$([[ "$MODO" == externo && "$1" == /proc/10/* ]] && echo 2 || echo 1)]"')
        self.falso('ps', '[[ "$MODO" != sumiu && -f "$PASTA/consultou" ]] || exit 1; echo "${DONO} ${NOME} ${ESTADO}"')
        ctl = '''touch "$PASTA/consultou"
case "$MODO" in
  mudo) exec /usr/bin/sleep 10;; erro) exit 1;; invalido) echo '{"locked": "true"}';;
  falso) echo '{"locked": false}';; *) echo '{"locked": true}';;
esac'''
        self.falso('hyprctl', ctl)
        for modo in ('externo', 'verdadeiro', 'falso', 'sem-cliente', 'mudo', 'erro', 'invalido', 'ausente', 'ilegivel', 'sumiu', 'zumbi', 'outro-uid', 'outro-nome'):
            with self.subTest(modo=modo):
                for nome in ('valor', 'consultou'): (self.p / nome).unlink(missing_ok=True)
                self.falso('pidof', 'exit 1' if modo == 'sem-cliente' else 'echo 10')
                env = self.env | dict(MODO=modo, DONO=str(os.getuid() + (modo == 'outro-uid')),
                                      NOME='outro' if modo == 'outro-nome' else 'hyprlock', ESTADO='Z' if modo == 'zumbi' else 'S')
                if modo == 'ausente':
                    (self.bin / 'hyprctl').unlink()
                    for nome in ('python3', 'env', 'bash'): (self.bin / nome).symlink_to('/usr/bin/' + nome)
                    env['PATH'] = str(self.bin)
                r = subprocess.run([REPO / 'bin/jangada-bloquear'], env=env, capture_output=True, timeout=3)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual((self.p / 'valor').exists(), modo != 'verdadeiro')
                if modo == 'ausente': self.falso('hyprctl', ctl)
        conf = (REPO / 'hyprland/hypridle/hypr/hypridle.conf').read_text()
        self.assertEqual([l.split('=', 1)[1].strip() for l in conf.splitlines() if l.strip().startswith('lock_cmd')], ['jangada-bloquear'])

    def renovar(self, modo='', anterior=0, pids='10 9', programa='jangada-bloqueio-renovar', pidof_lento=False,
                env_extra=None, runtime_comp=None, fstat_custom=None):
        runtime = self.p / 'runtime'
        runtime.mkdir(exist_ok=True)
        runtime.chmod(0o700)
        self.env['MODO'] = modo
        (self.p / 'opcao').write_text(str(anterior))
        (self.p / 'pids').write_text(pids)
        (self.p / 'eventos').write_text('')
        self.falso('mountpoint', 'exit ' + ('0' if modo == 'montagem' else '1'))
        self.falso('pidof', '[[ "$MODO" != ausente ]] || exit 1; cat "$PASTA/pids"; test -s "$PASTA/pids"; codigo=$?; '
                   + ('exec 1>&- 2>&-; /usr/bin/sleep 0.06; ' if pidof_lento else '') + 'exit "$codigo"')
        self.falso('hyprctl', '''exec /usr/bin/python3 - "$@" <<'PY'
import json, os, sys, time
from pathlib import Path
p = Path(os.environ['PASTA']); modo = os.environ['MODO']; a = sys.argv[1:]
if a[0] == 'version': sys.exit(1 if modo == 'ausente' else 0)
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
    if modo == 'morre-restauro' and valor == '0': (p / 'pids').write_text('9')
elif a[0] == 'dispatch':
    assert a[1] == 'hl.dsp.exec_cmd("jangada-bloquear")'
    if modo == 'erro': sys.exit(1)
    if modo not in ('nao-sobe', 'lento'): (p / 'pids').write_text('20 9')
PY''')
        stat, ler, uid = Path.stat, Path.read_bytes, os.getuid()
        dormir = time.sleep
        relogio, amostra = [0], [0]
        fds = {}; self.tratadores = {}; self.estabilidade = []
        def falso_stat(p, *a, **kw):
            if modo == 'sai-listagem' and str(p) == '/proc/10': raise ProcessLookupError()
            return SimpleNamespace(st_uid=uid + 1 if str(p) == '/proc/9' else uid) if str(p).startswith('/proc/') else stat(p, *a, **kw)
        def falso_texto(p, **kw):
            if str(p).startswith('/sys/module/nvidia/'):
                return '' if modo == 'ausente' else '620.85.02'
            if str(p).startswith('/proc/'):
                amostra[0] += 100
                return '10 (hyprlock) ' + ' '.join(str(amostra[0] if i == 11 else 0) for i in range(20)) if p.name == 'stat' else 'hyprlock'
            return ler(p).decode()
        def falso_link(p):
            if modo == 'ilegivel' and str(p).startswith('/proc/10/'): raise PermissionError()
            return Path('externo' if str(p).startswith('/proc/10/') and modo == 'externo' or str(p).startswith('/proc/20/') and modo == 'novo-externo' else 'proprio')
        def matar(fd, sinal):
            self.assertEqual(sinal, signal.SIGKILL)
            self.assertEqual(fds[fd], 10)
            with (self.p / 'eventos').open('a') as f: f.write('kill9\n')
            if modo == 'interrupcao': raise KeyboardInterrupt()
            if modo in ('SIGHUP', 'SIGQUIT', 'SIGINT', 'SIGTERM'): self.tratadores[getattr(signal, modo)][-1](None, None)
            if modo != 'preso': (self.p / 'pids').write_text('9')
            if modo in ('sai-sinal', 'sai-depois'): raise ProcessLookupError()
        def abrir_pid(pid):
            fd = os.open('/dev/null', os.O_RDONLY); fds[fd] = pid
            if modo == 'sai-depois' and pid == 10: (self.p / 'pids').write_text('9')
            return fd
        def selecionar(r, w, x, prazo):
            if prazo == 2:
                self.estabilidade.append(fds[r[0]])
                if modo == 'morre-cedo': (self.p / 'pids').write_text('9')
            mortos = [fd for fd in r if str(fds[fd]) not in (self.p / 'pids').read_text().split()]
            if prazo and not mortos: relogio[0] += prazo
            return mortos, [], []
        def pausar(segundos):
            if segundos < 0.2:
                dormir(segundos)
                return
            relogio[0] += segundos
            if modo == 'lento' and relogio[0] >= 7: (self.p / 'pids').write_text('20 9')
        saida = io.StringIO()
        env = self.env | ({'JANGADA_ISOLADO': '1'} if modo == 'isolado' else {}) | (env_extra or {})
        if env.get('XDG_RUNTIME_DIR') is None: env.pop('XDG_RUNTIME_DIR', None)
        environ_proc = (b'OUTRO=1' if modo == 'outra-sessao' else b'JANGADA_PATH=/falso\0' + (
            b'XDG_RUNTIME_DIR=' + os.fsencode(str(runtime)) + b'\0' if runtime_comp is None else runtime_comp))
        with ExitStack() as ctx:
            ctx.enter_context(patch.dict(os.environ, env, clear=True))
            for alvo, novo in {
                'sys.argv': [programa] + ([str(self.p / 'estado')] if programa == 'jangada-retomada' else []), 'os.getuid': lambda: uid,
                'os.geteuid': lambda: 0 if modo == 'root' else 1000,
                'pathlib.Path.stat': falso_stat,
                'pathlib.Path.readlink': falso_link,
                'pathlib.Path.read_bytes': lambda p: environ_proc if str(p).startswith('/proc/') else ler(p),
                'pathlib.Path.read_text': falso_texto,
                'os.pidfd_open': abrir_pid,
                'signal.pidfd_send_signal': matar, 'signal.signal': lambda s, h: self.tratadores.setdefault(s, []).append(h),
                'select.select': selecionar,
                'time.sleep': pausar,
                'time.monotonic': lambda: relogio[0],
                **({'os.fstat': fstat_custom} if fstat_custom else {}),
            }.items(): ctx.enter_context(patch(alvo, novo))
            ctx.enter_context(redirect_stderr(saida)); ctx.enter_context(redirect_stdout(saida))
            fonte = (REPO / 'bin' / programa).read_text().split("<<'PY'\n", 1)[1].rsplit('\nPY', 1)[0]
            codigo = 0
            try: exec(compile(fonte, programa, 'exec'), {})
            except SystemExit as fim: codigo = fim.code
        self.tempo = relogio[0]
        return codigo, saida.getvalue(), (self.p / 'eventos').read_text().splitlines()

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

    def test_trava_runtime(self):
        runtime = self.p / 'runtime'
        rc, _, eventos = self.renovar(anterior=0)
        self.assertEqual((rc, list(runtime.iterdir())), (0, []))
        self.assertEqual(eventos, ['getoption', 'eval1', 'getoption', 'kill9', 'dispatch', 'eval0', 'getoption', 'locked'])
        fd = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            rc, saida, eventos = self.renovar()
            self.assertNotEqual(rc, 0)
            self.assertEqual((eventos, (self.p / 'opcao').read_text(), list(runtime.iterdir())), ([], '0', []))
            self.assertIn('trava está ocupada', saida)
        finally:
            os.close(fd)
        (self.p / 'link-final').symlink_to(runtime)
        (self.p / 'link-meio').symlink_to(self.p)
        for nome, val in [('ausente', None), ('vazia', ''), ('relativa', 'runtime'),
                          ('link-final', str(self.p / 'link-final')), ('link-meio', str(self.p / 'link-meio/runtime'))]:
            with self.subTest(ambiente=nome):
                rc, saida, eventos = self.renovar(env_extra={'XDG_RUNTIME_DIR': val})
                self.assertNotEqual(rc, 0); self.assertEqual(eventos, [])
                if nome.startswith('link-'): self.assertIn('link simbólico ou componente que não é pasta', saida)
        for perm in (0o750, 0o705):
            pasta = self.p / f'perm-{perm:o}'; pasta.mkdir(); pasta.chmod(perm)
            rc, saida, eventos = self.renovar(env_extra={'XDG_RUNTIME_DIR': str(pasta)},
                                              runtime_comp=b'XDG_RUNTIME_DIR=' + os.fsencode(str(pasta)) + b'\0')
            self.assertNotEqual(rc, 0); self.assertEqual(eventos, []); self.assertIn('permissão', saida)
        fstat_real = os.fstat
        for modo_perm in (0o40700, 0o40777):
            def falso_fstat(d, _m=modo_perm):
                st = fstat_real(d)
                return SimpleNamespace(st_uid=os.getuid() + 1, st_mode=_m, st_dev=st.st_dev, st_ino=st.st_ino)
            rc, saida, eventos = self.renovar(fstat_custom=falso_fstat)
            self.assertNotEqual(rc, 0); self.assertEqual(eventos, []); self.assertIn('usuário', saida)
        outro = self.p / 'outro-runtime'; outro.mkdir(); outro.chmod(0o700)
        b_rt = os.fsencode(str(runtime))
        for nome, rc_bytes in [
            ('ausente', b''), ('vazio', b'XDG_RUNTIME_DIR=\0'), ('relativo', b'XDG_RUNTIME_DIR=runtime\0'),
            ('duplicado', b'XDG_RUNTIME_DIR=' + b_rt + b'\0XDG_RUNTIME_DIR=' + b_rt + b'\0'),
            ('link-final', b'XDG_RUNTIME_DIR=' + os.fsencode(str(self.p / 'link-final')) + b'\0'),
            ('link-meio', b'XDG_RUNTIME_DIR=' + os.fsencode(str(self.p / 'link-meio/runtime')) + b'\0'),
            ('divergente', b'XDG_RUNTIME_DIR=' + os.fsencode(str(outro)) + b'\0'),
        ]:
            with self.subTest(compositor=nome):
                rc, saida, eventos = self.renovar(runtime_comp=rc_bytes)
                self.assertNotEqual(rc, 0); self.assertEqual(eventos, [])
                if nome.startswith('link-'): self.assertIn('link simbólico ou componente que não é pasta', saida)
        self.assertEqual((list(runtime.iterdir()), list(outro.iterdir())), ([], []))

    def test_sem_soquete_abstrato(self):
        runtime = self.p / 'runtime'; runtime.mkdir(exist_ok=True); runtime.chmod(0o700)
        self.falso('mountpoint', 'exit 1')
        self.falso('python3', '''shift 2
exec /usr/bin/python3 -I -c '
import errno, os, socket, sys
def bloquear(self, *a):
    open(os.environ["PASTA"] + "/bind", "w").close()
    raise OSError(errno.EADDRINUSE, "soquete ocupado")
socket.socket.bind = bloquear
sys.argv = ["-"] + sys.argv[1:]
exec(compile(sys.stdin.read(), "jangada-bloqueio-renovar", "exec"), {"__name__": "__main__"})
' "$@"''')
        comp = subprocess.Popen(['/usr/bin/sleep', '30'], env={'JANGADA_PATH': '/falso', 'XDG_RUNTIME_DIR': str(runtime)})
        self.addCleanup(lambda: (comp.kill(), comp.wait()))
        self.falso('hyprctl', f'''exec /usr/bin/python3 - "$@" <<'PY'
import fcntl, json, os, sys
from pathlib import Path
p = Path(os.environ['PASTA']); a = sys.argv[1:]
if a[0] == 'instances':
    with (p / 'eventos').open('a') as f: f.write('instances\\n')
    print(json.dumps([{{'pid': {comp.pid}, 'instance': 'falsa'}}])); sys.exit(0)
fd = os.open(os.environ['XDG_RUNTIME_DIR'], os.O_RDONLY | os.O_DIRECTORY)
try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); estado = 'livre'
except BlockingIOError: estado = 'ocupada'
finally: os.close(fd)
with (p / 'eventos').open('a') as f: f.write(f'{{a[2]}}:{{estado}}\\n')
sys.exit(1)
PY''')
        (self.p / 'eventos').write_text('')
        r = subprocess.run([REPO / 'bin/jangada-bloqueio-renovar'], env=self.env, capture_output=True, text=True, timeout=5)
        self.assertFalse((self.p / 'bind').exists(), r.stderr)
        self.assertNotIn('soquete ocupado', r.stderr)
        self.assertEqual((self.p / 'eventos').read_text().splitlines(), ['instances', 'getoption:ocupada', 'locked:ocupada'])
        self.assertEqual(list(runtime.iterdir()), [])
        (self.p / 'eventos').write_text('')
        fd = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = subprocess.run([REPO / 'bin/jangada-bloqueio-renovar'], env=self.env, capture_output=True, text=True, timeout=5)
            self.assertNotEqual(r.returncode, 0); self.assertIn('trava está ocupada', r.stderr)
            self.assertEqual(((self.p / 'eventos').read_text().splitlines(), list(runtime.iterdir())), ([], []))
        finally:
            os.close(fd)

    def test_importacao(self):
        (self.p / 'json.py').write_text("open('carregado', 'w').close()\nraise RuntimeError('json da pasta atual')\n")
        self.falso('mountpoint', 'exit 1')
        self.falso('hyprctl', "echo '[]'")
        subprocess.run([REPO / 'bin/jangada-bloqueio-renovar'], cwd=self.p, env=self.env, capture_output=True)
        self.assertFalse((self.p / 'carregado').exists())

    def test_prazo_total(self):
        self.falso('hyprctl', 'echo \'{"locked": true}\'')
        self.falso('pidof', 'printf "%s " {10..109}')
        self.falso('readlink', '/usr/bin/sleep 0.1; [[ "$1" == /proc/self/* ]] && echo proprio || echo externo')
        r = subprocess.run([REPO / 'bin/jangada-bloquear'], env=self.env, capture_output=True, timeout=4)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.p / 'valor').exists())

    def test_espaco_montagem(self):
        for modo in ('externo', 'ilegivel', 'novo-externo'):
            rc, _, eventos = self.renovar(modo)
            self.assertEqual(rc, 1 if modo == 'novo-externo' else 0)
            if modo != 'novo-externo': self.assertNotIn('kill9', eventos)
            rc, _, _ = self.renovar(modo, programa='jangada-retomada')
            self.assertEqual(rc, 0)
            dado = json.loads((self.p / 'estado/retomadas.jsonl').read_text().splitlines()[-1])
            self.assertEqual(dado['hyprlock_pid'], 10 if modo == 'novo-externo' else None)

    def test_corridas(self):
        for modo in ('sai-listagem', 'sai-sinal', 'sai-depois', 'lento'):
            with self.subTest(modo=modo):
                rc, saida, eventos = self.renovar(modo)
                self.assertEqual(rc, 0, saida)
                self.assertEqual(self.estabilidade, [20])
                self.assertEqual(eventos[-1], 'locked')
                self.assertLess(eventos.index('eval0'), eventos.index('locked'))
        self.assertGreaterEqual(self.tempo, 9)

    def test_queda_terminal(self):
        for s in (signal.SIGHUP, signal.SIGQUIT, signal.SIGINT, signal.SIGTERM):
            rc, saida, eventos = self.renovar(s.name)
            self.assertNotEqual(rc, 0)
            self.assertIn('jangada-bloqueio-renovar: interrompido\n', saida)
            self.assertIn(s, self.tratadores)
            self.assertTrue(callable(self.tratadores[s][0]))
            self.assertEqual(self.tratadores[s][-1], signal.SIG_IGN)
            self.assertEqual((self.p / 'opcao').read_text(), '0')
            self.assertNotIn('dispatch', eventos)

    def test_morte_do_novo(self):
        for modo in ('morre-cedo', 'morre-restauro', 'nao-sobe'):
            rc, saida, _ = self.renovar(modo)
            self.assertNotEqual(rc, 0, modo)
            self.assertNotIn('Novo hyprlock em execução.', saida)
        self.assertGreaterEqual(self.tempo, 8)
        self.assertLess(self.tempo, 8.3)

    def test_espera_de_subprocesso(self):
        rc, saida, _ = self.renovar('nao-sobe', pidof_lento=True)
        self.assertNotEqual(rc, 0)
        self.assertIn('não apareceu um novo hyprlock estável', saida)
        self.assertGreaterEqual(self.tempo, 8)
        self.assertLess(self.tempo, 8.3)

    def test_registro(self):
        estado = self.p / 'estado'; estado.mkdir()
        registro = estado / 'retomadas.jsonl'
        registro.write_text('{}\n' * 350)
        kernel = self.p / 'kernel'
        erro = 'Failed to register auto-value-update on pre-wait value for sync FD semaphore surface'
        kernel.write_text('\n'.join(json.dumps({'MESSAGE': m}) for m in [erro, 'PM: suspend entry (deep)']))
        self.falso('journalctl', '[[ "$MODO" != ausente ]] || exit 1; cat "$PASTA/kernel"')
        def rodar(modo=''): return self.renovar(modo, programa='jangada-retomada')[0]
        self.assertEqual(rodar(), 0)
        linhas = registro.read_text().splitlines(); dados = [json.loads(l) for l in linhas[-3:]]
        self.assertEqual(len(linhas), 300)
        self.assertEqual(set(dados[0]), {'hora', 'segundos_desde_retomada', 'erro_sync_kernel', 'hyprlock_pid', 'hyprlock_cpu_percentual', 'hyprctl_respondeu', 'driver_nvidia'})
        self.assertEqual([d['segundos_desde_retomada'] for d in dados], [3, 15, 60])
        self.assertEqual((dados[0]['erro_sync_kernel'], dados[0]['hyprlock_pid'], dados[0]['hyprctl_respondeu'], dados[0]['driver_nvidia']), (True, 10, True, '620.85.02'))
        self.assertGreater(dados[0]['hyprlock_cpu_percentual'], 0)
        self.assertEqual(registro.stat().st_mode & 0o777, 0o600)
        kernel.write_text(json.dumps({'MESSAGE': 'PM: suspend entry (deep)'}) + '\n' + json.dumps({'MESSAGE': erro}))
        self.assertEqual(rodar(), 0); self.assertFalse(json.loads(registro.read_text().splitlines()[-1])['erro_sync_kernel'])
        self.assertEqual(rodar('ausente'), 0)
        self.assertTrue(all(v is None for k, v in json.loads(registro.read_text().splitlines()[-1]).items() if k not in ('hora', 'segundos_desde_retomada')))
        with (estado / 'retomadas.lock').open() as trava:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            antes = registro.read_bytes(); self.assertEqual(rodar(), 0); self.assertEqual(registro.read_bytes(), antes)
        protegido = self.p / 'protegido'; protegido.write_text('intacto')
        for nome in ('retomadas.jsonl', 'retomadas.lock'):
            arq = estado / nome; arq.unlink(); arq.symlink_to(protegido)
            self.assertNotEqual(rodar(), 0); self.assertEqual(protegido.read_text(), 'intacto')
            arq.unlink()


    def test_juncao(self):
        cfg = self.p / 'config/jangada/hyprlock'; cfg.mkdir(parents=True)
        (cfg / 'hyprlock.conf').write_text('background {\n}\n')
        (cfg / 'papeis.conf').write_text('background {\n monitor = DP-1\n}\n')
        self.falso('hyprlock', 'printf "%s" "$*" >"$PASTA/argumentos"')
        for comando in ('awk', 'cat', 'mv'):
            with self.subTest(comando=comando):
                self.falso(comando, 'echo incompleto; exit 1')
                r = subprocess.run([REPO / 'bin/jangada-bloquear'], env=self.env, capture_output=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual((self.p / 'argumentos').read_text(), f'-c {cfg}/hyprlock.conf')
                self.assertEqual(list((self.p / 'runtime').iterdir()), [])
                (self.bin / comando).unlink()
        self.falso('awk', 'echo inicio; /usr/bin/sleep 0.1; echo fim')
        self.falso('hyprlock', '''[[ $(cat "$2") == $'inicio\\nfim\\nbackground {\\n monitor = DP-1\\n}' ]]''')
        processos = [subprocess.Popen([REPO / 'bin/jangada-bloquear'], env=self.env,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
        for processo in processos:
            _, erro = processo.communicate(timeout=3)
            self.assertEqual(processo.returncode, 0, erro)
        self.assertEqual([p.name for p in (self.p / 'runtime').iterdir()], ['jangada-hyprlock.conf'])


if __name__ == '__main__':
    unittest.main()
