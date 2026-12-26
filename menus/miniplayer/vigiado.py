"""Executa um comando que morre junto com o pai.

Uso: python3 -I -S -B vigiado.py PID_DO_PAI COMANDO [ARGUMENTO...]
"""
import ctypes
import os
import signal
import sys

PR_SET_PDEATHSIG = 1

if ctypes.CDLL(None).prctl(PR_SET_PDEATHSIG, ctypes.c_ulong(signal.SIGKILL)) != 0:
    sys.exit('vigiado: o sinal de morte do pai não foi aceito')
# Se o pai morreu antes do pedido acima, o sinal nunca viria.
if os.getppid() != int(sys.argv[1]):
    sys.exit('vigiado: o pai já morreu')
# O Python ignora estes dois, e o exec passaria isso ao comando: sem o padrão,
# ele não cairia ao escrever num cano fechado.
signal.signal(signal.SIGPIPE, signal.SIG_DFL)
signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
os.execvp(sys.argv[2], sys.argv[2:])
