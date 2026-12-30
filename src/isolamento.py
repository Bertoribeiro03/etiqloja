"""Supervisor do leitor no Windows. Não há execução alternativa dentro da UI."""
from dataclasses import astuple
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
from threading import Event, Thread
import time

from limites_windows import limitar
from protocolo import (enviar, receber, exigir, lista, item, texto, inteiro, decodificar,
                        ETAPAS, MAX_META)

RAIZ=Path(__file__).resolve().parent
PRAZO=600


def conversar(p, arquivos, progresso, ajuste, perguntar, conflito, modelo):
    p.stdin.write(b"EL53")
    enviar(p.stdin,[[str(x) for x in arquivos],modelo.fontes,modelo.separar,astuple(ajuste)])
    orcamento=16*1024*1024
    for _ in range(12000):
        tipo,v=lista(receber(p.stdout,min(131072,orcamento)),2)
        orcamento-=len(str(v).encode())+8
        exigir(orcamento>=0)
        if tipo=="etapa":
            etapa,n,total=lista(v,3)
            exigir(etapa in ETAPAS)
            progresso(etapa,inteiro(n,1,750),inteiro(total,1,750))
        elif tipo=="item":
            enviar(p.stdin,perguntar(item(v)),128)
        elif tipo=="conflito":
            exigir(len(lista(v,750))>=2)
            for grupo in v:
                exigir(len(lista(grupo,4))==4)
                for campo in grupo:
                    texto(campo)
            enviar(p.stdin,conflito([tuple(g) for g in v]),128)
        elif tipo=="fim":
            inteiro(v,1,1)
            lote=decodificar(receber(p.stdout,MAX_META),p.stdout,arquivos,modelo)
            exigir(p.stdout.read(7)==b"EL53-OK" and not p.stdout.read(1) and p.wait()==0)
            return lote
        else:
            raise ValueError("Resposta inválida")
    raise ValueError("Excesso de mensagens")


def processar_isolado(caminhos, progresso, ajuste, perguntar, conflito, modelo,
                      cancelado=lambda:False, prazo=PRAZO):
    arquivos=list(dict.fromkeys(Path(p).absolute() for p in caminhos))
    exigir(0<len(arquivos)<=48 and 0<prazo<=PRAZO)
    if cancelado():
        raise InterruptedError
    ambiente={k:v for k,v in os.environ.items() if k.upper() in
              {"SYSTEMROOT","WINDIR","TEMP","TMP","LOCALAPPDATA","USERPROFILE",
               "ONEDRIVE","ONEDRIVECOMMERCIAL","ONEDRIVECONSUMER"}}
    ambiente["PATH"]=str(Path(os.environ["SystemRoot"])/"System32")
    empacotado=Path(sys.executable).resolve().parent==RAIZ.parent/"runtime" and RAIZ.name=="app"
    if empacotado:
        comando=[str(RAIZ.parent/"runtime"/"python.exe"),"-I","-S","-B",
                 str(RAIZ.parent/"workers"/"leitor_isolado.py")]
    else:
        comando=[sys._base_executable,"-I","-S","-B",str(RAIZ/"leitor_isolado.py"),
             str(RAIZ),sysconfig.get_path("purelib")]
    limite=time.monotonic()+prazo
    fim=Event()
    expirado=Event()
    p=subprocess.Popen(comando,cwd=RAIZ,env=ambiente,stdin=subprocess.PIPE,
                       stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                       creationflags=subprocess.CREATE_NO_WINDOW,close_fds=True)
    def vigiar():
        while not fim.wait(.05):
            if cancelado() or time.monotonic()>=limite:
                expirado.set()
                p.kill()
                return
    try:
        with limitar(p):
            vigia=Thread(target=vigiar,daemon=True)
            vigia.start()
            try:
                resultado=conversar(p,arquivos,progresso,ajuste,perguntar,conflito,modelo)
            finally:
                fim.set()
                vigia.join()
    finally:
        if p.poll() is None:
            p.kill()
        p.wait(timeout=5)
        p.stdout.close()
        try:
            p.stdin.close()
        except BrokenPipeError:
            pass
        if cancelado():
            raise InterruptedError
        if expirado.is_set() or time.monotonic()>=limite:
            raise TimeoutError
    return resultado
