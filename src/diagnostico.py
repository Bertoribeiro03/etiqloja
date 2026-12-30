"""Catálogo fechado. O registro nunca recebe texto de PDFs, do driver ou de exceções."""
import csv
from io import StringIO
import re
from uuid import UUID

LIMITE=5000
CAB=("Data local","Módulo","Categoria","Nível","Resultado","Versão","Código","Correlação","Orientação")
from catalogo import CATALOGO

def correlacao(chave):
    try:
        x=UUID(chave)
        return x.hex if x.hex==chave and x.version==4 else ""
    except (TypeError,ValueError,AttributeError):
        return ""


def versao_segura(valor):
    # Dois segmentos nos perfis antigos, três nas versões instaladas.
    return valor if isinstance(valor,str) and re.fullmatch(r"[0-9]{1,2}(?:\.[0-9]{1,2}){1,2}(?: em teste)?",valor) else ""


def linha(data,codigo,versao,chave):
    modulo,categoria,nivel,resultado,acao=CATALOGO[codigo]
    return (data,modulo,categoria,nivel,resultado,versao,codigo,correlacao(chave)[:12],acao)


def planilha(linhas):
    texto=StringIO()
    csvout=csv.writer(texto,delimiter=";")
    from registro import ACOES,DECISOES,FONTES
    csvout.writerow((*CAB,"Ação","Decisão","Origem","Vezes","Quantidade","Início com fuso","Último com fuso"))
    for r in linhas:
        # Reconstruir por código inclusive ao exportar. Não serializar valores da interface.
        if r[6] not in CATALOGO or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d",r[0]):
            continue
        v=versao_segura(r[5])
        ref=r[7] if re.fullmatch("[a-f0-9]{12}",r[7]) else ""
        safe=list(linha(r[0],r[6],v,""))
        safe[7]=ref
        if len(r)>=16:
            safe.extend([r[9] if r[9] in ACOES else safe[2],r[10] if r[10] in DECISOES else "",
                         r[11] if r[11] in FONTES else "",
                         *(v if re.fullmatch(r"[0-9]{1,9}",v) else "" for v in r[12:14]),
                         *(v if re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}[+-]\d\d:\d\d",v) else "" for v in r[14:16])])
        csvout.writerow(safe)
    return texto.getvalue()
