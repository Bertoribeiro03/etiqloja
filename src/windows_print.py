"""Consulta e impressão GDI. Nunca grava DEVMODE no sistema."""
import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass
from contextlib import contextmanager
from PySide6.QtPrintSupport import QPrinterInfo

sp=c.WinDLL("winspool.drv",use_last_error=True)
gdi=c.WinDLL("gdi32",use_last_error=True)
P=c.c_void_p
U=c.c_wchar_p
I=c.c_int
D=w.DWORD
S=c.c_short


def api(lib,func,ret,*args):
    f=getattr(lib,func)
    f.argtypes=list(args)
    f.restype=ret
    return f


abrir=api(sp,"OpenPrinterW",I,U,P,P)
fechar=api(sp,"ClosePrinter",I,P)
get=api(sp,"GetPrinterW",I,P,D,P,D,P)
props=api(sp,"DocumentPropertiesW",I,P,P,U,P,P,D)
caps=api(gdi,"DeviceCapabilitiesW",I,U,U,w.WORD,P,P) if hasattr(gdi,"DeviceCapabilitiesW") else api(sp,"DeviceCapabilitiesW",I,U,U,w.WORD,P,P)
criar=api(gdi,"CreateDCW",P,U,U,U,P)
excluir=api(gdi,"DeleteDC",I,P)
medida=api(gdi,"GetDeviceCaps",I,P,I)
layout_dc=api(gdi,"GetLayout",D,P)
mapear_pontos=api(gdi,"LPtoDP",I,P,P,I)
iniciar=api(gdi,"StartDocW",I,P,P)
pagina=api(gdi,"StartPage",I,P)
fim_pag=api(gdi,"EndPage",I,P)
fim=api(gdi,"EndDoc",I,P)
abortar=api(gdi,"AbortDoc",I,P)
desenhar=api(gdi,"StretchDIBits",I,P,I,I,I,I,I,I,I,I,P,P,D,D)


class DM(c.Structure):
    _fields_=[("device",c.c_wchar*32),("spec",w.WORD),("driver",w.WORD),("size",w.WORD),
              ("extra",w.WORD),("fields",D)]+[(n,S) for n in ("orient","paper","length","width","scale","copies",
              "source","quality","color","duplex","yres","tt","collate")]+[("form",c.c_wchar*32)]


class PI(c.Structure):
    _fields_=[(n,U) for n in ("server","name","share","port","driver","comment","location")]+[
        ("mode",P),("sep",P),("proc",P),("datatype",P),("params",P),("security",P),
        ("attributes",D),("priority",D),("default",D),("start",D),("end",D),("status",D)]


class DocInfo(c.Structure):
    _fields_=[("size",I),("name",U),("output",U),("datatype",U),("type",D)]


@dataclass(frozen=True)
class Impressora:
    nome:str
    padrao:bool=False
    estado:str="Sem alerta do driver"
    bloqueada:bool=False
    papeis:tuple=()
    bandejas:tuple=()
    resolucoes:tuple=()
    duplex:bool=False
    copias:int=1
    giro:int=0
    atual:tuple=()
    termica:bool=False
    virtual:bool=False
    custom:bool=False
    origem:int=0
    versor:int=1


@dataclass(frozen=True)
class Dispositivo:
    dpi:tuple
    pixels:tuple
    bordas:tuple
    deslocamento:tuple
    mm:tuple
    bandeja:int=0
    duplex:int=1


@contextmanager
def contexto(nome):
    h=P()
    if not abrir(nome,c.byref(h),None):
        raise ValueError("Fila inacessível. Confira a conexão e as permissões.")
    try:
        n=D()
        get(h,2,None,0,c.byref(n))
        if not 0<n.value<16*1024*1024:
            raise ValueError("Sem resposta do driver.")
        info=c.create_string_buffer(n.value)
        if not get(h,2,info,len(info),c.byref(n)):
            raise ValueError("Não foi possível consultar o estado da fila.")
        tam=props(None,h,nome,None,None,0)
        if not c.sizeof(DM)<=tam<=4*1024*1024:
            raise ValueError("Configuração do driver indisponível.")
        dados=c.create_string_buffer(tam)
        if props(None,h,nome,dados,None,2)!=1:
            raise ValueError("Preferências do driver indisponíveis.")
        yield h,PI.from_buffer(info),dados,DM.from_buffer(dados)
    finally:
        fechar(h)


def estado(pi):
    flags=[(1,"Pausada"),(2,"Erro na fila"),(4,"Em remoção"),(8,"Papel preso"),(16,"Sem papel"),
           (64,"Problema no papel"),(128,"Offline"),(0x800,"Saída cheia"),(0x1000,"Indisponível"),
           (0x40000,"Sem toner"),(0x100000,"Requer intervenção"),(0x400000,"Tampa aberta")]
    if pi.attributes&0x400:
        return "Uso offline",True
    for mask,label in flags:
        if pi.status&mask:
            return label,True
    return ("Fila ocupada" if pi.status&0x600 else "Sem alerta do driver"),False


def dimensoes(dc):
    dx,dy,pw,ph,ox,oy,ww,hh=[medida(dc,n) for n in (88,90,110,111,112,113,8,10)]
    if min(dx,dy,pw,ph,ww,hh)<=0 or min(ox,oy)<0 or ww+ox>pw+2 or hh+oy>ph+2:
        raise ValueError("DPI ou área imprimível inconsistente. Use PDF até revisar o driver.")
    b=(ox*25.4/dx,oy*25.4/dy,max(0,pw-ww-ox)*25.4/dx,max(0,ph-hh-oy)*25.4/dy)
    return Dispositivo((dx,dy),(pw,ph),b,(ox,oy),(pw*25.4/dx,ph*25.4/dy))


def consultar(nome,padrao=False):
    with contexto(nome) as (_,pi,buf,dm):
        def cap(n,alvo=None):
            return caps(nome,pi.port,n,alvo,buf)
        def lista(n,tipo):
            qtd=cap(n)
            if not 0<qtd<=4096:
                return []
            v=(tipo*max(4096,qtd))()
            m=cap(n,v)
            return list(v[:m]) if 0<m<=4096 else []
        papeis=tuple((i,t.value.strip(),round(s.x/10,1),round(s.y/10,1))
                     for i,t,s in zip(lista(2,w.WORD),lista(16,c.c_wchar*64),lista(3,w.POINT))
                     if min(s.x,s.y)>0)
        bandejas=tuple((i,b.value.strip()) for i,b in zip(lista(6,w.WORD),lista(12,c.c_wchar*24)))
        resol=tuple((p.x,p.y) for p in lista(13,w.POINT) if min(p.x,p.y)>0)
        atual=()
        dc=criar("WINSPOOL",nome,None,buf)
        if dc:
            try:
                d=dimensoes(dc)
                atual=(*d.mm,dm.orient,*d.dpi,dm.scale if dm.fields&16 else 100,dm.copies,dm.paper)
                if d.dpi not in resol:
                    resol+=(d.dpi,)
            finally:
                excluir(dc)
        msg,bloq=estado(pi)
        virtual=(pi.port or "").upper() in ("FILE:","PORTPROMPT:","NUL:") or (pi.driver or "").lower().startswith(("microsoft print to pdf","microsoft xps"))
        pequena=bool(atual and min(atual[:2])<130) or all(min(p[2:])<130 for p in papeis)
        return Impressora(nome,padrao,msg,bloq,papeis,bandejas,resol,cap(7)==1,max(1,cap(18)),cap(17),
                          atual,pequena,virtual,(cap(1)&12)==12,dm.source,dm.duplex)


def detectar():
    saida=[]
    padrao=QPrinterInfo.defaultPrinterName()
    for nome in QPrinterInfo.availablePrinterNames():
        try:
            saida.append(consultar(nome,nome==padrao))
        except (OSError,ValueError):
            saida.append(Impressora(nome,nome==padrao,"Driver inacessível",True))
    return sorted(saida,key=lambda p:(p.bloqueada or p.virtual,not p.padrao))


def compativel(imp,papel):
    encontrados=[p[0] for p in imp.papeis if max(abs(p[2]-papel[0]),abs(p[3]-papel[1]))<.31]
    if imp.atual and imp.atual[-1] in encontrados:
        return imp.atual[-1]
    return next(iter(encontrados),0)


def verificar_eixos(dc,dev):
    """A prévia usa pixels 1:1, com origem superior esquerda no DC imprimível."""
    largura,altura=dev.pixels
    referencia=((0,0),(largura-1,0),(0,altura-1))
    pontos=(w.POINT*3)(*referencia)
    if (layout_dc(dc)!=0 or not mapear_pontos(dc,pontos,len(pontos))
            or tuple((p.x,p.y) for p in pontos)!=referencia):
        raise ValueError("Orientação ou escala do driver incompatível. Use Exportar PDF.")


@contextmanager
def preparar(imp,papel,paisagem=False,bandeja=0,duplex=1,dpi=None):
    if imp.bloqueada or imp.virtual:
        raise ValueError("Fila indisponível ou virtual. Use a exportação de PDF.")
    if duplex!=1 and (imp.termica or not imp.duplex or duplex not in (2,3)):
        raise ValueError("Frente e verso incompatível com esta impressora.")
    if bandeja and not any(i==bandeja for i,_ in imp.bandejas):
        raise ValueError("Bandeja não disponível.")
    if dpi and dpi not in imp.resolucoes:
        raise ValueError("Resolução não disponível.")
    nome=imp.nome
    with contexto(nome) as (h,pi,buf,dm):
        alerta,erro=estado(pi)
        if erro:
            raise ValueError(alerta+". Verifique a fila antes de continuar.")
        codigo=compativel(imp,papel)
        if not codigo and not imp.custom:
            raise ValueError("Papel não informado pelo driver. Selecione outro ou exporte PDF.")
        dm.fields|=1|2|16|256
        dm.fields&=~(0x10000|4|8)
        dm.orient=2 if paisagem else 1
        dm.copies=1
        dm.scale=100
        if codigo and codigo!=256:
            dm.paper=codigo
        else:
            dm.fields|=4|8
            dm.paper=256
            dm.width,dm.length=(round(v*10) for v in papel)
        if bandeja:
            dm.fields|=512
            dm.source=bandeja
        if imp.duplex or dm.fields&0x1000:
            dm.fields|=0x1000
            dm.duplex=duplex
        if dpi:
            dm.fields|=1024|8192
            dm.quality,dm.yres=dpi
        saida=c.create_string_buffer(len(buf))
        if props(None,h,nome,saida,buf,10)!=1:
            raise ValueError("O driver recusou a configuração. Confira o papel.")
        efetivo=DM.from_buffer(saida)
        if (efetivo.fields&16 and efetivo.scale not in (0,100)) or (efetivo.fields&256 and efetivo.copies not in (0,1)):
            raise ValueError("O driver alterou escala ou cópias. Corrija nas preferências.")
        if bandeja and efetivo.source!=bandeja:
            raise ValueError("O driver não aceitou a bandeja.")
        if efetivo.duplex not in (0,duplex) or (duplex!=1 and efetivo.duplex!=duplex):
            raise ValueError("O driver não confirmou o modo de frente e verso.")
        dc=criar("WINSPOOL",nome,None,saida)
        if not dc:
            raise ValueError("Não foi possível preparar o dispositivo.")
        try:
            d=dimensoes(dc)
            alvo=papel[::-1] if paisagem else papel
            if max(abs(x-y) for x,y in zip(d.mm,alvo))>.35:
                raise ValueError("O driver devolveu outro tamanho ou orientação. Selecione papel compatível ou exporte PDF.")
            if dpi and d.dpi!=dpi:
                raise ValueError("A resolução efetiva foi alterada pelo driver.")
            if d.dpi[0]!=d.dpi[1]:
                raise ValueError("Resolução assimétrica não validada. Use PDF.")
            verificar_eixos(dc,d)
            yield dc,Dispositivo(d.dpi,d.pixels,d.bordas,d.deslocamento,d.mm,efetivo.source,duplex)
        finally:
            excluir(dc)


def consultar_area(*args):
    with preparar(*args) as (_,dev):
        return dev


def transferir(dc,im,dev):
    import struct
    if im.size!=dev.pixels or im.mode!="L":
        raise ValueError("Raster incompatível com a resolução confirmada.")
    largura,altura=im.size
    passo=(largura+3)&~3
    # DIB BI_RGB convencional. A altura positiva exige a última linha primeiro.
    # Só a ordem de armazenamento muda. Os dois retângulos continuam positivos.
    raw=im.tobytes("raw","L",passo,-1)
    cab=struct.pack("<IiiHHIIiiII",40,largura,altura,1,8,0,len(raw),0,0,256,0)
    cab+=b"".join(bytes((i,i,i,0)) for i in range(256))
    ox,oy=dev.deslocamento
    linhas=desenhar(dc,-ox,-oy,largura,altura,0,0,largura,altura,raw,cab,0,0x00CC0020)
    if linhas!=altura:
        raise OSError("Transferência incompleta ou invertida. Confira a fila antes de usar o PDF.")


def enviar_gdi(args,esperado,imagens,*,chave=None,ao_iniciar=None):
    """Somente após confirmação explícita. Uma chamada de StartDoc por pedido."""
    with preparar(*args) as (dc,dev):
        if dev!=esperado:
            raise ValueError("A configuração mudou. Refaça a prévia.")
        from central_windows import rotulo
        titulo=rotulo(chave) if chave else "EtiqLoja"
        info=DocInfo(c.sizeof(DocInfo),titulo,None,None,0)
        job=iniciar(dc,c.byref(info))
        if job<=0:
            raise OSError("Fila não iniciada.")
        try:
            if ao_iniciar:
                ao_iniciar(job)
            for im in imagens:
                if pagina(dc)<=0:
                    raise OSError
                verificar_eixos(dc,dev)
                transferir(dc,im,dev)
                if fim_pag(dc)<=0:
                    raise OSError
            if fim(dc)<=0:
                raise OSError
            return job
        except Exception:
            abortar(dc)
            raise
