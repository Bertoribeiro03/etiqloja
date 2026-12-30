"""Uma transação supervisionada, sem interface de comandos livres."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import sys
import re
import time
import json
import os
import threading

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import mdk_pnp as u
import mdk
import central_windows

ABRIR = u.api(u.K,"CreateFileW",u.H,u.W,u.D,u.D,u.P,u.D,u.D,u.H)
OUT = bytes.fromhex("1F 1B 1A 04 01 01")
PRAZO_MS = 800


class LeituraCancelada(u.Parar):
    """Somente WAIT_TIMEOUT seguido de conclusão ERROR_OPERATION_ABORTED."""


class Operacao(c.Structure):
    _fields_=[("interno",c.c_size_t),("total",c.c_size_t),("pos",u.D),
              ("alto",u.D),("evento",u.H)]


def aguardar(h,entrada,ptr,n,evento,esperar,cancelar,obter):
    espera=esperar(evento,PRAZO_MS)
    if espera==0:
        return
    solicitado=cancelar(h,ptr)
    # Descartar mesmo quando o kernel entrega dados na corrida com CancelIoEx.
    ok=obter(h,ptr,c.byref(n),True)
    erro_final=c.get_last_error()
    if entrada and espera==258 and solicitado and not ok and erro_final==995:
        raise LeituraCancelada("timeout_in")
    raise u.Parar("timeout_in" if entrada else "timeout_out")


def transferir(h,entrada,buf):
    op=Operacao()
    n=u.D()
    op.evento=u.api(u.K,"CreateEventW",u.H,u.P,w.BOOL,w.BOOL,u.W)(None,True,False,None)
    if not op.evento:
        raise c.WinError(c.get_last_error())
    try:
        func=u.api(u.K,"ReadFile" if entrada else "WriteFile",w.BOOL,u.H,u.P,u.D,u.P,u.P)
        obter=u.api(u.K,"GetOverlappedResult",w.BOOL,u.H,u.P,u.P,w.BOOL)
        esperar=u.api(u.K,"WaitForSingleObject",u.D,u.H,u.D)
        cancelar=u.api(u.K,"CancelIoEx",w.BOOL,u.H,u.P)
        ptr=c.byref(op)
        if not func(h,buf,len(buf),c.byref(n),ptr):
            erro=c.get_last_error()
            if erro!=997:
                raise c.WinError(erro)
            aguardar(h,entrada,ptr,n,op.evento,esperar,cancelar,obter)
        if not obter(h,ptr,c.byref(n),False):
            raise c.WinError(c.get_last_error())
        u.exigir(n.value<=len(buf),"comprimento")
        return n.value
    finally:
        u.fechar(op.evento)




def consentimento(uid, token):
    # A autorização continua válida? Acesso somente ao registro do perfil local.
    import json
    import sqlite3
    from dados import raiz
    from privacidade import arquivo_privado
    base = raiz()
    arq = base / "Configuracoes" / "perfis_v3.sqlite"
    arquivo_privado(arq)
    db = sqlite3.connect(arq.as_uri()+"?mode=ro", uri=True, timeout=.1)
    try:
        linha = db.execute("SELECT valor FROM preferencias WHERE chave=?", (mdk.chave(uid),)).fetchone()
        return bool(linha and json.loads(linha[0]) == token)
    finally:
        db.close()


def conferir(uid, token):
    u.exigir(consentimento(uid, token), "revogado")
    dados = central_windows.detalhes(mdk.MODELO, None, [])
    path = u.identificar()
    dados["mdk_id"] = mdk.assinatura(path)
    u.exigir(mdk.identidade(dados) == uid, "troca")
    u.exigir(mdk.livre(dados), "fila_ocupada")
    u.ociosa({})
    return path


def consultar(uid, token, registro=None):
    if registro is None:
        registro = {}
    u.exigir(re.fullmatch("[0-9a-f]{64}",uid) and re.fullmatch("[0-9a-f]{32}",token),"revogado")
    with mdk.Reserva():
        path = conferir(uid, token)
        # GENERIC_READ | GENERIC_WRITE, compartilhado R/W, EXISTING, OVERLAPPED.
        h = ABRIR(path, 0xC0000000, 3, None, 3, 0x40000000, None)
        if h in (None, u.INVALID):
            raise c.WinError(c.get_last_error())
        cancelada=False
        try:
            u.exigir(conferir(uid, token) == path, "troca")
            saida = c.create_string_buffer(OUT, len(OUT))
            entrada = c.create_string_buffer(64)
            registro["fase"]="escrita"
            inicio=time.monotonic()
            u.exigir(transferir(h, False, saida) == len(OUT), "escrita_incompleta")
            registro["fase"]="leitura"
            try:
                tamanho = transferir(h, True, entrada)
            except LeituraCancelada:
                # Sem segunda escrita. Só confirmar recuperação se o vínculo continuar seguro.
                u.exigir(conferir(uid,token)==path,"troca")
                cancelada=True
                raise
            fim=time.monotonic()
            bruto=entrada.raw[:tamanho]
            estado = mdk.interpretar(bruto)
            registro.update(instante=u.hora(),fim=fim,bytes=tamanho,io_ms=round(1000*(fim-inicio),3),
                            fase="validacao",hex=bruto.hex(" ").upper() if estado!="desconhecida" else "")
            u.exigir(conferir(uid, token) == path, "troca")
        finally:
            u.exigir(u.api(u.K,"CloseHandle",w.BOOL,u.H)(h), "fechamento")
            registro["fechado"]=True
            if cancelada:
                u.exigir(conferir(uid,token)==path,"troca")
                registro.update(verificacoes=4,fase="cancelamento_confirmado",cancelada=True)
        u.exigir(conferir(uid, token) == path, "troca")
        registro.update(fase="concluida",fechado=True,verificacoes=4)
        return estado


def executar(registro):
    if sys.argv[1:] != ["--monitor"]:
        return "indisponivel"
    try:
        pedido = sys.stdin.buffer.readline(101)
        if not re.fullmatch(rb"[a-f0-9]{64} [a-f0-9]{32}\n", pedido):
            return "indisponivel"
        # A janela mantém o pipe aberto. Se ela morrer, o kernel encerra a E/S.
        def vigiar():
            os.read(0, 1)
            os._exit(1)
        threading.Thread(target=vigiar, daemon=True).start()
        # O monitor e a pré-impressão possuem a reserva externa até o fim do filho.
        return consultar(*pedido.decode("ascii").split(), registro=registro)
    except BlockingIOError:
        return "ocupada"
    except u.Parar as erro:
        registro["erro"]=str(erro)
        if str(erro)=="desconectado":
            return "desconectado"
        if str(erro).startswith("timeout_"):
            return "timeout"
        if str(erro) in ("fila_ocupada", "sinal_windows"):
            return "fila"
        if str(erro) == "utilitario_aberto":
            return "utilitario"
        return "indisponivel"
    except OSError as erro:
        registro["erro"]="win32_"+str(getattr(erro,"winerror",0) or 0)
        return "indisponivel"
    except Exception:
        registro["erro"]="interno"
        return "indisponivel"


if __name__ == "__main__":
    threading.Timer(4, lambda: os._exit(1)).start()
    dados={"fase":"identificacao"}
    dados["estado"]=executar(dados)
    os.write(1,json.dumps(dados).encode("ascii"))
    os._exit(0)
