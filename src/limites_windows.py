"""Job Object privado. Sem permissões especiais e sem alterações globais."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager

P, D, Q, S = c.c_void_p, w.DWORD, c.c_longlong, c.c_size_t
K = c.WinDLL("kernel32", use_last_error=True)


class Basico(c.Structure):
    _fields_ = [("processo", Q), ("tempo", Q), ("flags", D), ("min", S), ("max", S),
                ("ativos", D), ("afinidade", S), ("prioridade", D), ("classe", D)]


class Estendido(c.Structure):
    _fields_ = [("base", Basico), ("io", Q*6), ("processo", S), ("total", S),
                ("pico_processo", S), ("pico_total", S)]


def api(nome, retorno, *args):
    f = getattr(K, nome)
    f.restype, f.argtypes = retorno, args
    return f


criar = api("CreateJobObjectW", P, P, P)
definir = api("SetInformationJobObject", w.BOOL, P, D, P, D)
consultar = api("QueryInformationJobObject", w.BOOL, P, D, P, D, P)
associar = api("AssignProcessToJobObject", w.BOOL, P, P)
contem = api("IsProcessInJob", w.BOOL, P, P, c.POINTER(w.BOOL))
fechar = api("CloseHandle", w.BOOL, P)
# KILL_ON_JOB_CLOSE | JOB_MEMORY | ACTIVE_PROCESS | JOB_TIME
FLAGS = 0x2000 | 0x200 | 8 | 4
MEMORIA = 1536 * 1024**2
CPU = 240


def exigir(ok):
    if not ok:
        raise OSError("Limites de execução indisponíveis.")


@contextmanager
def limitar(processo, memoria=MEMORIA, cpu=CPU):
    job = criar(None,None)
    exigir(job)
    try:
        limites = Estendido()
        limites.base.flags = FLAGS
        limites.base.ativos = 1
        limites.base.tempo = cpu * 10_000_000
        limites.total = memoria
        exigir(definir(job,9,c.byref(limites),c.sizeof(limites)))
        h = int(processo._handle)  # CPython Windows. Sem fallback sem contenção.
        exigir(associar(job,h))
        dentro = w.BOOL()
        exigir(contem(h,job,c.byref(dentro)) and dentro.value)
        atual = Estendido()
        exigir(consultar(job,9,c.byref(atual),c.sizeof(atual),None))
        exigir(atual.base.flags & FLAGS == FLAGS and atual.base.ativos == 1
               and atual.total == memoria and atual.base.tempo == limites.base.tempo)
        yield atual
    finally:
        fechar(job)
