"""Leitura local do spooler. O processo auxiliar não recebe PDFs nem envia trabalhos."""
import ctypes as c
from ctypes import wintypes as w
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import windows_print as win

VERSAO="7.0.1"
INCERTO="Resultado não confirmado — confira a impressora e a fila"
AUSENTE="Não informado pelo driver"
FILA={
 1:"Pausada",2:"Erro",4:"Remoção pendente",8:"Atolamento",16:"Sem papel",
 32:"Alimentação manual",64:"Problema no papel",128:"Offline",256:"Entrada e saída ativas",
 512:"Ocupada",1024:"Imprimindo",2048:"Saída cheia",4096:"Indisponível",
 8192:"Aguardando",16384:"Processando",32768:"Inicializando",65536:"Aquecendo",
 131072:"Pouco toner",262144:"Sem toner",524288:"Página pendente",1048576:"Intervenção",
 2097152:"Sem memória",4194304:"Tampa aberta",8388608:"Estado desconhecido",16777216:"Economia de energia"}
JOB={1:"Pausado",2:"Erro",4:"Em remoção",8:"Processando",16:"Imprimindo",32:"Offline",
     64:"Sem papel",128:"PRINTED",256:"Removido",512:"Bloqueado",1024:"Intervenção",
     2048:"Reiniciando",4096:"COMPLETE",8192:"Retido",16384:"Renderização local"}
ESTADOS_JOB=("Aceito","Não localizado","Identidade não confirmada","Sem permissão","Indisponível","Enfileirado")
CONSULTAS={"EL301":"Tempo de consulta excedido","EL302":"Acesso à fila negado",
           "EL303":"Consulta indisponível","EL304":"Fila não localizada"}
U,D,P=win.U,win.D,win.P
getjob=win.api(win.sp,"GetJobW",win.I,P,D,D,P,D,P)
getdriver=win.api(win.sp,"GetPrinterDriverW",win.I,P,U,D,P,D,P)
enum=win.api(win.sp,"EnumPrintersW",win.I,D,U,D,P,D,P,P)
padrao=win.api(win.sp,"GetDefaultPrinterW",win.I,P,P)


class FilaLocal(c.Structure):
    _fields_=[("nome",U),("servidor",U),("atributos",D)]


class FilaInfo(win.PI):
    _fields_=[("quantidade",D),("minuto",D)]


class Driver(c.Structure):
    _fields_=[("versao",D)]+[(x,P) for x in "nome ambiente caminho dados config ajuda dependentes monitor formato anteriores".split()]+[
        ("data",w.FILETIME),("numero",c.c_ulonglong),("fabricante",U),("url",P),("hardware",P),("provedor",P)]


class Trabalho(c.Structure):
    _fields_=[("id",D)]+[(x,P) for x in "fila maquina usuario".split()]+[("documento",U)]+[
        (x,P) for x in "aviso formato processo parametros driver modo descricao seguranca".split()]+[
        (x,D) for x in "status prioridade posicao inicio fim total tamanho".split()]+[
        ("data",w.WORD*8),("tempo",D),("paginas",D)]


def identidade(nome):
    return hashlib.sha256(nome.casefold().encode()).hexdigest()


def rotulo(chave):
    if not re.fullmatch("[a-f0-9]{32}",chave):
        raise ValueError("Correlação inválida.")
    return "EtiqLoja-"+chave


def nomes():
    # Nível 4 consulta o cadastro local, sem enumerar trabalhos.
    tam=D()
    n=D()
    atual=c.create_unicode_buffer(1024)
    capacidade=D(len(atual))
    default=atual.value if padrao(atual,c.byref(capacidade)) else ""
    enum(2|4,None,4,None,0,c.byref(tam),c.byref(n))
    if not tam.value:
        if c.get_last_error() not in (0,122):
            raise OSError()
        return [],default
    if tam.value>8*1024**2:
        raise ValueError()
    b=c.create_string_buffer(tam.value)
    if not enum(2|4,None,4,b,len(b),c.byref(tam),c.byref(n)) or n.value*c.sizeof(FilaLocal)>len(b):
        raise OSError()
    filas=[v.nome for v in (FilaLocal*n.value).from_buffer(b) if v.nome]
    return sorted(filas,key=lambda x:(x!=default,x.casefold())),default


def ler(func,estrutura):
    tam=D()
    func(None,0,c.byref(tam))
    if not c.sizeof(estrutura)<=tam.value<=16*1024**2:
        raise c.WinError(c.get_last_error())
    dados=c.create_string_buffer(tam.value)
    if not func(dados,len(dados),c.byref(tam)):
        raise c.WinError(c.get_last_error())
    return estrutura.from_buffer(dados)


def estado(bits,nomes):
    return " · ".join(v for m,v in nomes.items() if bits&m) or AUSENTE


def interpretar_job(t,numero,chave):
    if t.id!=numero or t.documento!=rotulo(chave):
        return {"situacao":"Identidade não confirmada"}
    return dict(situacao=estado(t.status,JOB) if t.status else "Enfileirado",
                flags=t.status,paginas=t.paginas,total=t.total)


def acompanhar(h,numero,chave):
    rotulo(chave)
    if type(numero)!=int or not 1<=numero<2**32:
        raise ValueError()
    try:
        t=ler(lambda *a:getjob(h,numero,2,*a),Trabalho)
        return interpretar_job(t,numero,chave)
    except OSError as e:
        return {"situacao":{5:"Sem permissão",87:"Não localizado",2:"Não localizado",
                             1168:"Não localizado"}.get(e.winerror,"Indisponível")}


def detalhes(nome,default,ids):
    h=P()
    if not win.abrir(nome,c.byref(h),None):
        raise c.WinError(c.get_last_error())
    try:
        pi=ler(lambda *a:win.get(h,2,*a),FilaInfo)
        status=estado(pi.status,FILA)
        if pi.attributes&0x400:
            status="Uso offline · "+status
        port=pi.port or ""
        info=dict(nome=nome,padrao=nome==default,estado=status,bloqueada=win.estado(pi)[1],
                  driver=pi.driver or AUSENTE,porta=port if re.fullmatch(r"[\w .:-]{1,100}",port) else AUSENTE,
                  conexao="Porta USB lógica" if re.fullmatch(r"USB(?:\d+| PORT:)",port,re.I) else AUSENTE,
                  bidi=bool(pi.attributes & 0x800),quantidade=pi.quantidade,flags=pi.status,versao=AUSENTE,fabricante=AUSENTE,
                  trabalhos={k:acompanhar(h,i,k) for i,k in ids[:30]})
        try:
            dr=ler(lambda *a:getdriver(h,None,6,*a),Driver)
            if dr.numero:
                info["versao"]=".".join(str(dr.numero>>n&65535) for n in (48,32,16,0))
            info["fabricante"]=dr.fabricante or AUSENTE
        except OSError:
            pass
    finally:
        win.fechar(h)
    return info


def coleta(nome,default,ids,diagnostico=False):
    info=detalhes(nome,default,ids)
    if diagnostico:
        import mdk
        if mdk.perfil(info):
            import mdk_pnp
            try:
                info["mdk_id"]=mdk.assinatura(mdk_pnp.identificar())
            except mdk_pnp.Parar as exc:
                info["mdk_erro"]=str(exc)
            except (OSError,ValueError):
                info["mdk_erro"]="cadastro"
    try:
        imp=win.consultar(nome,nome==default)
        info["perfil"]=asdict(imp)
        with win.contexto(nome) as (_,pi,b,dm):
            info["preferencias"]={k:getattr(dm,k) for k,m in
                (("orient",1),("scale",16),("copies",256),("source",512),("duplex",4096),("paper",2))
                if dm.fields&m}
            dc=win.criar("WINSPOOL",nome,None,b)
            if dc:
                try:
                    info["area"]=asdict(win.dimensoes(dc))
                finally:
                    win.excluir(dc)
            info["duplex"]=win.caps(nome,pi.port,7,None,b)
    except (OSError,ValueError):
        info["parcial"]=True
    return info


def impressora(d):
    p=dict(d)
    for k in ("papeis","bandejas","resolucoes"):
        p[k]=tuple(tuple(it) for it in p.get(k,()))
    p["atual"]=tuple(p.get("atual",()))
    return win.Impressora(**p)


def executar(pedido):
    filas,default=nomes()
    nome=pedido.get("nome") or next((x for x in filas if not x.startswith("\\\\")),"")
    resposta=dict(filas=filas,padrao=default)
    if not nome:
        return resposta
    if nome not in filas or nome.startswith(("\\\\","//")):
        return dict(resposta,erro="EL304")
    if pedido.get("area"):
        a=pedido["area"]
        try:
            imp=win.consultar(nome,nome==default)
            dev=win.consultar_area(imp,tuple(a[0]),a[1],a[2],a[3],tuple(a[4]) if a[4] else None)
            return {"dispositivo":asdict(dev)}
        except ValueError as e:
            return {"recusa":str(e)}
    ids=pedido.get("ids",{}).get(identidade(nome),[])
    try:
        resposta.update(coleta(nome,default,ids,pedido.get("identificar_mdk") is True))
    except OSError as e:
        resposta["erro"]="EL302" if e.winerror==5 else "EL303"
    return resposta


def consultar(pedido,timeout=7):
    """Chamado fora da thread gráfica. Somente consultas podem expirar."""
    try:
        r=subprocess.run([sys.executable,"-B","-X","utf8",str(Path(__file__).resolve())],
            input=json.dumps(pedido).encode(),capture_output=True,timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW,check=True)
        return json.loads(r.stdout)
    except subprocess.TimeoutExpired:
        return {"erro":"EL301"}
    except (OSError,ValueError,subprocess.SubprocessError):
        return {"erro":"EL303"}


def area_limitada(imp,*params):
    r=consultar(dict(nome=imp.nome,area=params))
    if "dispositivo" not in r:
        codigo=r.get("erro")
        raise ValueError(r.get("recusa") or f"{codigo} • {CONSULTAS.get(codigo,'Consulte o driver.')}")
    return win.Dispositivo(**{k:tuple(v) if isinstance(v,list) else v for k,v in r["dispositivo"].items()})


if __name__=="__main__":
    try:
        saida=executar(json.load(sys.stdin))
    except Exception:
        saida={"erro":"EL303"}
    saida["hora"]=datetime.now().astimezone().isoformat(timespec="seconds")
    print(json.dumps(saida))
