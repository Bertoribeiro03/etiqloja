"""Imposição, seleção e verificação da mesma arte usada pelo Windows e pelo PDF."""
from dataclasses import dataclass,field,replace
from io import BytesIO
from uuid import uuid4
from threading import Lock
import sqlite3
from math import ceil,floor
import re
import pymupdf as pdf
from PIL import Image,ImageFilter
from prova import MM,W,H,DPIS,comparar,recortar,limites
from windows_print import enviar_gdi


@dataclass(frozen=True)
class Selecao:
    indices:tuple
    volumes:tuple
    faltantes:tuple
    principais:int
    extras:int
    modo:str

    @property
    def rotulo(self):
        seq=[]
        for j in self.indices:
            if seq and seq[-1][1]==j:
                seq[-1][1]+=1
            else:
                seq.append([j+1,j+1])
        return ", ".join(str(a) if a==b else f"{a}-{b}" for a,b in seq)


def selecionar(lote,modo="Todas",entrada="",atual=0):
    n=len(lote.paginas)
    if n==0:
        raise ValueError("Nenhuma página liberada.")
    if modo=="Todas":
        ids=list(range(n))
    elif modo=="Atual":
        ids=[atual]
    elif modo=="Páginas":
        ids=[]
        for trecho in entrada.split(","):
            m=re.fullmatch(r"\s*([0-9]{1,5})(?:\s*-\s*([0-9]{1,5}))?\s*",trecho)
            if not m:
                raise ValueError("Informe páginas como 1,3,8-10.")
            a,b=int(m[1]),int(m[2] or m[1])
            if a<1 or a>b or b>n:
                raise ValueError(f"Use páginas de 1 a {n} em ordem crescente no intervalo.")
            ids.extend(range(a-1,b))
            if len(ids)>n:
                raise ValueError("Seleção com páginas repetidas.")
    elif modo=="Volumes":
        refs=[s.strip() for s in entrada.split(",")]
        if len(set(refs))!=len(refs):
            raise ValueError("Volume repetido.")
        ids=[]
        for ref in refs:
            if ref in lote.retidos:
                raise ValueError("Volume retido. Confira as divergências.")
            if ref in lote.validos:
                r=ref
            elif re.fullmatch(r"[0-9]{1,4}",ref) and 1<=int(ref)<=len(lote.validos):
                r=list(lote.validos)[int(ref)-1]
            else:
                raise ValueError("Digite o número de um volume liberado ou o rastreio completo.")
            ids.extend(lote.indices(r))
    else:
        raise ValueError("Seleção desconhecida.")
    if not ids or min(ids)<0 or max(ids)>=n or len(ids)!=len(set(ids)):
        raise ValueError("Seleção vazia, fora do lote ou repetida.")
    ids=tuple(sorted(ids))
    volumes=tuple(dict.fromkeys(lote.paginas[j].rastreio for j in ids))
    falta=tuple(j+1 for j,p in enumerate(lote.paginas) if p.rastreio in volumes and j not in ids)
    princ=sum(lote.paginas[j].ordem==1 for j in ids)
    return Selecao(ids,volumes,falta,princ,len(ids)-princ,modo)


@dataclass(frozen=True)
class Opcoes:
    papel:tuple=(100.,150.)
    paisagem:bool=False
    ajustar:bool=False
    margem:float=2.5
    x:float=0
    y:float=0
    copias:int=1
    por_face:int=1
    duplex:int=1

    def __post_init__(self):
        a,b=self.papel
        if not (80<=a<=320 and 100<=b<=450):
            raise ValueError("Papel fora da área validada. Experimente 100 × 150 mm.")
        if not (2.5<=self.margem<=15 and abs(self.x)<=5 and abs(self.y)<=5):
            raise ValueError("Margem ou deslocamento fora do limite.")
        if self.por_face not in (1,2,4) or self.duplex not in (1,2,3) or not 1<=self.copias<=99:
            raise ValueError("Opções de folha ou cópias inválidas.")
        if min(a,b)<180 and (self.por_face!=1 or self.duplex!=1):
            raise ValueError("No rolo use uma página por face e impressão simples.")

    @property
    def mm(self):
        return self.papel[::-1] if self.paisagem else self.papel


@dataclass
class Plano:
    opc:Opcoes
    sel:Selecao
    faces:list
    dados:bytes=field(repr=False)
    regioes:list=field(repr=False)
    escala:float=1
    dispositivo:object=None
    avisos:list=field(default_factory=list)
    erros:list=field(default_factory=list)
    resultados:list=field(default_factory=list)
    revisado:bool=False

    @property
    def folhas(self):
        return ceil(len(self.faces)/(1 if self.opc.duplex==1 else 2))*self.opc.copias

    @property
    def dpis(self):
        return sorted(set(DPIS)|({self.dispositivo.dpi[0]} if self.dispositivo else set()))

    @property
    def bordas(self):
        return self.dispositivo.bordas if self.dispositivo else (0,0,0,0)

    def exportar(self):
        if not self.revisado or self.erros:
            raise ValueError("A arte ainda não passou na conferência.")
        if self.opc.copias==1:
            return self.dados
        with pdf.open(stream=self.dados,filetype="pdf") as src,pdf.open() as d:
            d.insert_pdf(src)
            ordem=[]
            for k in range(self.opc.copias):
                if self.opc.duplex!=1 and len(self.faces)%2 and k:
                    if len(d)==len(self.faces):
                        d.new_page(width=src[0].rect.width,height=src[0].rect.height)
                    ordem.append(len(self.faces))
                ordem.extend(range(len(self.faces)))
            d.select(ordem)
            d.set_metadata(src.metadata)
            return d.tobytes(garbage=3,deflate=True)


def construir(lote,sel,opc,dev=None):
    fw,fh=opc.mm
    giro=fw<fh
    largura,altura=max(fw,fh),min(fw,fh)
    if dev and (max(abs(a-b) for a,b in zip(dev.mm,opc.mm))>.35 or dev.duplex!=opc.duplex):
        raise ValueError("Dispositivo e página incompatíveis.")
    if dev and (dev.dpi[0]!=dev.dpi[1] or not 100<=dev.dpi[0]<=1200):
        raise ValueError("Resolução não validada para este equipamento.")
    if largura*altura*(max(600,dev.dpi[0] if dev else 0)/25.4)**2>65000000:
        raise ValueError("Folha grande demais para validação segura nesta resolução.")
    b=dev.bordas if dev else (0,0,0,0)
    if giro:
        b=(b[3],b[0],b[1],b[2])
    mx=max(opc.margem,b[0]+.3,b[2]+.3)+abs(opc.x)
    my=max(opc.margem,b[1]+.3,b[3]+.3)+abs(opc.y)
    cols=2 if opc.por_face==4 else 1
    rows=2 if opc.por_face>=2 else 1
    cw,ch=largura/cols,altura/rows
    limite=min((cw-2*mx)/145,(ch-2*my)/95)
    if not opc.ajustar and limite<.99999:
        raise ValueError("Não cabe em 100%. Escolha ajuste proporcional, reduza deslocamentos ou use papel maior.")
    escala=min(1,limite) if opc.ajustar else 1
    if escala<.90 or any(0<lote.provas[r][1]*escala<7.999 for r in sel.volumes):
        raise ValueError("A redução prejudica a leitura. Use folha maior ou menos páginas por face.")
    faces=[sel.indices[i:i+opc.por_face] for i in range(0,len(sel.indices),opc.por_face)]
    if len(faces)*opc.copias>2000:
        raise ValueError("Divida a seleção em até 2.000 faces por envio.")
    regioes=[]
    with pdf.open(stream=lote.dados,filetype="pdf") as src,pdf.open() as dst:
        for grupo in faces:
            regs=[]
            p=dst.new_page(width=fw*MM,height=fh*MM)
            for k,j in enumerate(grupo):
                cx=(k%cols+.5)*cw+opc.x
                cy=(k//cols+.5)*ch+opc.y
                x,y=cx-75*escala,cy-50*escala
                alvo=pdf.Rect(x*MM,y*MM,(x+150*escala)*MM,(y+100*escala)*MM)
                pos=pdf.Rect(alvo.y0,fh*MM-alvo.x1,alvo.y1,fh*MM-alvo.x0) if giro else alvo
                p.show_pdf_page(pos,src,j,rotate=0 if giro else -90)
                matriz=pdf.Rect(0,0,W,H).torect(alvo)
                for r in lote.regioes[j]:
                    regs.append((j,replace(r,area=r.area*matriz)))
            regioes.append(regs)
        dst.set_metadata({"title":"EtiqLoja • "+("PARCIAL" if lote.parcial else "Conferência"),
                          "producer":"PyMuPDF / MuPDF (AGPLv3)"})
        dados=dst.tobytes(garbage=3,deflate=True)
    return Plano(opc,sel,faces,dados,regioes,escala,dev)


def imagem(p,plano,dpi):
    """Os mesmos pixels passam pela verificação, pela prévia e pela fila."""
    vertical=plano.opc.mm[0]<plano.opc.mm[1]
    mat=pdf.Matrix(dpi/72,dpi/72).prerotate(90 if vertical else 0)
    im=p.get_pixmap(matrix=mat,colorspace=pdf.csGRAY).pil_image()
    if vertical:
        im=im.transpose(Image.Transpose.ROTATE_90)
    d=plano.dispositivo
    if d and dpi==d.dpi[0] and im.size!=d.pixels:
        base=Image.new("L",d.pixels,255)
        base.paste(im,(0,0))
        im=base
    return im


def sinal(rec,tipo,dpi):
    """Verifica recorte e transições no símbolo. Não é graduação ISO."""
    lo,hi=rec.getextrema()
    if hi-lo<100:
        return "contraste insuficiente"
    preto=rec.point(lambda v:0 if v<128 else 255)
    if tipo=="QRCode":
        # Buscar uma faixa de papel clara de cada lado, dentro da região
        # do símbolo. A moldura do documento pode tocar a borda do recorte.
        for rot in range(4):
            w,h=preto.size
            faixa=preto.crop((w//8,0,w-w//8,max(1,h//7)))
            linhas=faixa.tobytes()
            if not any(linhas[k:k+faixa.width]==b"\xff"*faixa.width
                       for k in range(0,len(linhas),faixa.width)):
                return "sem faixa livre ao redor do QR"
            preto=preto.transpose(Image.Transpose.ROTATE_90)
    else:
        if preto.height>preto.width:
            preto=preto.transpose(Image.Transpose.ROTATE_90)
        w,h=preto.size
        for y in (h//2,2*h//3,h//3):
            row=preto.crop((0,y,w,y+1)).tobytes()
            # O quadro externo pode entrar no recorte. Só considerar como
            # moldura a linha periférica fina isolada por mais de 1 mm livre.
            for _ in range(2):
                inicio=row.find(b"\x00")
                final=row.find(b"\xff",inicio)
                if 0<=inicio<dpi/80 and inicio<final<=inicio+dpi/70 and row[final:].startswith(b"\xff"*ceil(dpi/25.4)):
                    row=row[final:]
                row=row[::-1]
            barras=re.findall(b"\x00+",row)
            if len(barras)>=12 and min(row.find(b"\x00"),row[::-1].find(b"\x00"))>=max(1,dpi//100):
                return ""
        return "barras cortadas ou sem espaço livre"
    return ""


def conferir_plano(plano,progresso=lambda *a:None):
    plano.revisado=False
    plano.avisos.clear()
    plano.erros.clear()
    plano.resultados.clear()
    with pdf.open(stream=plano.dados,filetype="pdf") as doc:
        for i,p in enumerate(doc):
            for d in plano.dpis:
                progresso(i+1,len(doc),d)
                im=imagem(p,plano,d)
                box=limites(im)
                if not box or any(valor<floor(max(m,plano.opc.margem)*d/25.4)-1 for valor,m in
                         zip((box[0],box[1],im.width-box[2],im.height-box[3]),plano.bordas)):
                    plano.erros.append(f"Face {i+1} • margem insuficiente ou corte a {d} dpi. Ajuste o papel.")
                    continue
                if plano.opc.mm[0]<plano.opc.mm[1]:
                    im=im.transpose(Image.Transpose.ROTATE_270)
                for j,r in plano.regioes[i]:
                    rec=recortar(im,r.area,d/72)
                    nome=f"Pág. {j+1} • {r.nome} • {d} dpi"
                    problema=sinal(rec,r.tipo,d)
                    if problema or not comparar(rec,r.tipo,r.valor):
                        plano.erros.append(nome+" • "+(problema or "ilegível ou valor divergente")+". Revise a escala e a origem.")
                        continue
                    mov=rec.transform(rec.size,Image.Transform.AFFINE,(1,0,-.32,0,1,.25),
                                      resample=Image.Resampling.BILINEAR,fillcolor=255)
                    calor=mov.filter(ImageFilter.GaussianBlur(.31*d/203)).point(lambda v:255 if v>=143 else 0)
                    if not comparar(calor,r.tipo,r.valor):
                        plano.avisos.append(nome+" • sensível ao calor. Faça prova física.")
                    else:
                        plano.resultados.append(nome+" • aprovado digitalmente")
    plano.revisado=True
    return plano


def imagens_fila(plano):
    with pdf.open(stream=plano.dados,filetype="pdf") as doc:
        for n in range(plano.opc.copias):
            if n and plano.opc.duplex!=1 and len(doc)%2:
                yield Image.new("L",plano.dispositivo.pixels,255)
            for p in doc:
                yield imagem(p,plano,plano.dispositivo.dpi[0])


class Envio:
    """Uma tentativa por revisão, inclusive se o spooler interromper o trabalho."""
    def __init__(self,plano,args,historico,backend=None):
        self.plano=plano
        self.args=args
        self.dados=historico
        self.backend=backend
        self.chave=uuid4().hex
        self.job=None
        self.evento=None
        self.trava=Lock()
        self.reimpressao=False
        self.iniciado=None
        self.usado=False

    def registrar(self,estado,motivo):
        p=self.plano
        try:
            self.evento=None
            self.evento=self.dados.registrar(estado,motivo,len(p.sel.volumes),len(p.sel.indices),p.opc.copias,p.folhas,
                              self.args[0].nome if self.args else None,
                              chave=self.chave if self.usado and estado in ("Erro","Enviado à fila","Envio iniciado") else None,
                              job=self.job if estado in ("Erro","Enviado à fila","Envio iniciado") else None)
        except (OSError,sqlite3.Error):
            self.dados.falha_registro=True

    def inicio(self,numero):
        self.job=numero
        self.registrar("Envio iniciado",self.motivo())
        self.iniciado=self.evento
        if not self.iniciado:
            raise OSError("Não foi possível registrar o início do envio.")

    def motivo(self):
        return "Reimpressão" if self.reimpressao else "Seleção incompleta" if self.plano.sel.faltantes else "Fila Windows"

    def finalizar(self,ok):
        if self.iniciado:
            try:
                self.dados.concluir_envio(self.iniciado,self.chave,ok)
            except (sqlite3.Error,OSError):
                self.dados.falha_registro=True
        else:
            self.registrar("Enviado à fila" if ok else "Erro",self.motivo() if ok else "Falha na fila ou no driver")

    def executar(self,confirmado=False):
        p=self.plano
        if self.usado:
            raise ValueError("Tentativa já realizada. Consulte a fila antes de reimprimir.")
        if not confirmado:
            self.registrar("Cancelado","Fila Windows")
            return False
        if not self.args or not p.revisado or not p.dispositivo or p.erros:
            raise ValueError("Fila ou arte sem validação. Refaça a conferência.")
        with self.trava:
            if self.usado:
                raise ValueError("Tentativa já realizada.")
            self.usado=True
        try:
            if self.backend is None:
                self.job=enviar_gdi(self.args,p.dispositivo,imagens_fila(p),chave=self.chave,
                                    ao_iniciar=self.inicio)
            else:
                retorno=self.backend(self.args,p.dispositivo,imagens_fila(p))
                if type(retorno)==int and retorno>0:
                    self.job=retorno
        except Exception as e:
            self.finalizar(False)
            raise OSError("Falha de fila. Confira os trabalhos no Windows antes de tentar novamente.") from e
        self.finalizar(True)
        return True
