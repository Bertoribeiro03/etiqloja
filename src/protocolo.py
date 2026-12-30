"""Protocolo privado v1. JSON limitado para metadados e bloco PDF separado."""
from collections import Counter
from dataclasses import astuple
import hashlib
import json
import math
import struct

MIB = 1024**2
MAX_PDF = 160*MIB
MAX_META = 12*MIB
MAX_MSG = 128*1024
ETAPAS = ("Leitura dos PDFs","Identificação e códigos de origem","Cruzamento por rastreio",
          "Análise da lista","Montagem das páginas","Validação em 203, 300 e 600 dpi",
          "Geração da prévia")


def exigir(ok):
    if not ok:
        raise ValueError("Protocolo inválido")


def inteiro(v, minimo=0, maximo=10**9):
    exigir(type(v) is int and minimo <= v <= maximo)
    return v


def numero(v):
    exigir(type(v) in (float,int) and math.isfinite(v) and abs(v)<10**7)
    return v


def texto(v, limite=32000):
    exigir(type(v) is str and len(v)<=limite and "\0" not in v)
    v.encode("utf8")
    return v


def lista(v, n):
    exigir(type(v) is list and len(v)<=n)
    return v


def objeto(pares):
    d = dict(pares)
    exigir(len(d)==len(pares))
    return d


def enviar(f, mensagem, teto=MAX_MSG):
    b = json.dumps(mensagem, ensure_ascii=False, allow_nan=False, separators=(",",":")).encode()
    exigir(len(b)<=teto)
    f.write(struct.pack(">I",len(b)))
    f.write(b)
    f.flush()


def receber(f,teto=MAX_MSG):
    cab = f.read(4)
    exigir(len(cab)==4)
    n, = struct.unpack(">I",cab)
    exigir(0<n<=teto)
    corpo = f.read(n)
    exigir(len(corpo)==n)
    return json.loads(corpo.decode("utf8"), object_pairs_hook=objeto,
                      parse_constant=lambda _: exigir(False))


def item(v):
    from leitura import Item
    nome,sku,tam,var,q,c = lista(v,6)
    return Item(texto(nome),texto(sku),texto(tam),texto(var),inteiro(q,1),
                None if c is None else inteiro(c,1))


def codificar(l):
    return [list(l.arquivos.values()),{r:[astuple(i) for i in itens] for r,itens in l.validos.items()},
            l.retidos,l.avulsos,l.avisos,[astuple(p) for p in l.paginas],l.provas,l.refinamentos,
            [[[g.nome,list(g.area),g.tipo,g.valor] for g in regs] for regs in l.regioes],
            len(l.dados),hashlib.sha256(l.dados).hexdigest()]


def decodificar(meta, f, caminhos, modelo):
    from lote import Lote, Pagina
    from prova import Regiao, pdf
    from embalagem import conferir_sequencia
    arqs,validos,retidos,avulsos,avisos,paginas,provas,refinamentos,regioes,n,digest = lista(meta,11)
    exigir(len(lista(arqs,48))==len(caminhos))
    l = Lote(modelo=modelo)
    for p,contagens in zip(caminhos,arqs):
        l.arquivos[p] = Counter({texto(k,80):inteiro(v,0,500) for k,v in contagens.items()})
    exigir(len(validos)<=750 and not set(validos).intersection(retidos))
    l.validos = {texto(r,256):[item(x) for x in lista(itens,10000)] for r,itens in validos.items()}
    l.retidos = {texto(r,256):texto(m,200000) for r,m in retidos.items()}
    l.avulsos = [(texto(a),texto(m)) for a,m in lista(avulsos,800)]
    l.avisos = [(texto(r),texto(m,200000)) for r,m in lista(avisos,750)]
    exigir(all(r in validos for r,_ in l.avisos))
    for r,v,k,t,e,m,d in lista(paginas,3000):
        exigir(e in ("Pendente","Aprovado digitalmente"))
        l.paginas.append(Pagina(texto(r),inteiro(v,1),inteiro(k,1),inteiro(t,1),e,texto(m,200000),texto(d)))
    conferir_sequencia(l.paginas,l.validos)
    exigir(len(lista(regioes,3000))==len(l.paginas) and set(provas)==set(validos))
    for regs in regioes:
        grupo = []
        for nome,area,tipo,valor in lista(regs,128):
            exigir(len(lista(area,4))==4 and tipo in ("QRCode","Code128"))
            rect=pdf.Rect(*map(numero,area))
            exigir(not rect.is_empty and not rect.is_infinite)
            grupo.append(Regiao(texto(nome),rect,tipo,texto(valor)))
        l.regioes.append(grupo)
    for r,(q,t,avisos) in provas.items():
        l.provas[r]=(inteiro(q),numero(t),[texto(x) for x in lista(avisos,10000)])
    for r,(largura,avisos) in refinamentos.items():
        exigir(r in validos)
        l.refinamentos[r]=(numero(largura),[texto(x) for x in lista(avisos,10000)])
    inteiro(n,0,MAX_PDF)
    exigir(bool(n)==bool(validos))
    l.dados=f.read(n)
    exigir(len(l.dados)==n and hashlib.sha256(l.dados).hexdigest()==digest)
    exigir(not n or (l.dados.startswith(b"%PDF-") and l.dados.rstrip().endswith(b"%%EOF")))
    return l
