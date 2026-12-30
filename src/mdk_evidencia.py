"""Prova mínima da transação USBPRINT. Campos fechados, sem PDF, nome de fila ou ID USB."""
from contextlib import closing
from datetime import datetime
import json
import re
import sqlite3

import mdk
from privacidade import arquivo_privado, pasta_privada

FALHAS = frozenset(("ocupada","fila","desconhecida","indisponivel","desconectado",
                     "timeout","utilitario","invalida","atrasada","cancelada"))
ERROS = frozenset("""revogado indisponivel troca desconectado ambiguo porta_ambigua fila_ocupada
 sinal_windows utilitario_aberto processos_indisponiveis fila_divergente_ou_offline
 hardware_divergente enumeracao_usb enumeracao_pnp associacao_pnp modelo filho pai instancia
 classe associacao_usb bidi_desativado cadastro comprimento escrita_incompleta fechamento
 timeout_in timeout_out interno""".split())
HEX_VALIDOS = {q.hex(" ").upper():mdk.interpretar(q) for q in (mdk.FECHADA,mdk.ABERTA)}


def validar(d,inicio,agora):
    """Somente dados da própria transação, já terminada e com as quatro verificações."""
    if not isinstance(d,dict):
        return "invalida"
    estado=d.get("estado")
    if not isinstance(estado,str):
        return "invalida"
    if estado in FALHAS:
        return estado
    try:
        instante=datetime.fromisoformat(d["instante"])
        fim=d["fim"]
        if not (type(fim) in (float,int) and inicio<=fim<=agora<inicio+4.5):
            return "atrasada"
        if (instante.tzinfo and d["fechado"] is True and d["fase"]=="concluida"
                and d["verificacoes"]==4 and d["bytes"]==10 and not d.get("erro")
                and type(d["io_ms"]) in (float,int) and 0<=d["io_ms"]<=1600
                and estado in ("aberta","fechada") and HEX_VALIDOS.get(d["hex"])==estado):
            return estado
    except (TypeError,KeyError,ValueError,OverflowError):
        pass
    return "invalida"


def cancelamento_seguro(d):
    return (d.get("erro")=="timeout_in" and d.get("estado")=="timeout"
            and d.get("fase")=="cancelamento_confirmado" and d.get("verificacoes")==4
            and d.get("fechado") is True and d.get("cancelada") is True and "hex" not in d)


def evento(d,estado,contexto,tela,alerta,bloqueio,pdf):
    d=d if isinstance(d,dict) else {}
    erro=d.get("erro","")
    if not isinstance(erro,str) or (erro not in ERROS and not re.fullmatch(r"win32_\d{1,10}",erro)):
        erro=""
    item=dict(hora=datetime.now().astimezone().isoformat(timespec="milliseconds"),
              origem={"vinculo":"Windows/PnP","bloqueio":"Interface"}.get(contexto,"USBPRINT"),
              contexto=contexto if contexto in ("vinculo","automatico","manual","pre_envio","bloqueio","recuperacao","reconferencia") else "outro",
              tela=tela if type(tela) is int and 0<=tela<=7 else None,alerta=bool(alerta),
              bloqueio=bool(bloqueio),pdf=bool(pdf),erro=erro,
              estado=estado if isinstance(estado,str) and estado in FALHAS.union(("aberta","fechada")) else "invalida")
    if item["estado"] in ("aberta","fechada"):
        item.update(hex=d["hex"],io_ms=d["io_ms"],instante=datetime.fromisoformat(d["instante"]).isoformat(timespec="milliseconds"),
                    fila_vazia=d["verificacoes"],canal_fechado=d["fechado"])
    elif estado=="timeout" and cancelamento_seguro(d):
        item.update(cancelada=True,canal_fechado=True,fila_vazia=4)
    elif type(d.get("bytes")) is int and 0<=d["bytes"]<=64:
        item["bytes"]=d["bytes"]
    return item


def gravar(base,item):
    path=pasta_privada(base/"Diagnostico")/"mdk006_v55.sqlite"
    for ext in ("","-journal","-wal","-shm"):
        arquivo_privado(path.with_name(path.name+ext))
    with closing(sqlite3.connect(path,timeout=.08)) as con, con:
        arquivo_privado(path)
        con.execute("CREATE TABLE IF NOT EXISTS leituras(id INTEGER PRIMARY KEY, hora INTEGER, dados TEXT)")
        con.execute("DELETE FROM leituras WHERE hora < unixepoch()-604800 OR id <= (SELECT max(id)-1199 FROM leituras)")
        con.execute("INSERT INTO leituras(hora,dados) VALUES(unixepoch(),?)",(json.dumps(item,ensure_ascii=False),))
