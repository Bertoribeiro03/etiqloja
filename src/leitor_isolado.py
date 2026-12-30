"""Ponto de entrada interno. Nenhum PDF antes do sinal do supervisor."""
import os
import sys


def sem_rede(evento, args):
    if evento.startswith(("socket.","subprocess.","os.system","os.startfile")):
        raise PermissionError("Operação indisponível no leitor.")


def principal():
    entrada = sys.stdin.buffer
    if entrada.read(4)!=b"EL53":
        return 2
    sys.addaudithook(sem_rede)
    # Reservar o pipe exclusivamente ao protocolo, inclusive diante de mensagens nativas.
    saida=os.fdopen(os.dup(sys.stdout.fileno()),"wb")
    os.dup2(sys.stderr.fileno(),sys.stdout.fileno())
    sys.path.extend(sys.argv[1:3])
    from dataclasses import astuple
    from pathlib import Path
    from protocolo import (exigir, receber, enviar, lista, texto, numero, inteiro,
                            codificar, MAX_META, MAX_PDF)
    from lote import processar, Modelo, Ajuste
    caminhos, fontes, separar, parametros = lista(receber(entrada),4)
    exigir(type(separar) is bool and len(lista(parametros,3))==3)
    modelo=Modelo(tuple(texto(x,24) for x in lista(fontes,3)),separar)
    ajuste=Ajuste(*map(numero,parametros))
    arquivos=[Path(texto(c,4096)) for c in lista(caminhos,48)]
    exigir(arquivos and all(p.is_absolute() and p.suffix.lower()==".pdf" for p in arquivos))

    def etapa(*args):
        enviar(saida,["etapa",args])

    def perguntar(i):
        enviar(saida,["item",astuple(i)])
        valor=receber(entrada,128)
        return None if valor is None else inteiro(valor,1)

    def conflito(versoes):
        enviar(saida,["conflito",versoes])
        valor=receber(entrada,128)
        exigir(type(valor) is bool)
        return valor

    resultado=processar(arquivos,etapa,ajuste,perguntar,conflito,modelo)
    exigir(len(resultado.dados)<=MAX_PDF)
    enviar(saida,["fim",1])
    enviar(saida,codificar(resultado),MAX_META)
    saida.write(resultado.dados)
    saida.write(b"EL53-OK")
    saida.close()
    return 0


if __name__=="__main__":
    sys.exit(principal())
