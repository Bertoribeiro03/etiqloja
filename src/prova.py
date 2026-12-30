"""Geometria física e leituras locais por símbolo. Nenhum dado é registrado."""
from dataclasses import dataclass, field
from collections import Counter
import math
from io import BytesIO

import pymupdf as pdf
from PIL import Image, ImageFilter, ImageOps
import zxingcpp as zx

from leitura import ET,NF,limites,render

MM=72/25.4
W,H=150*MM,100*MM
DPIS=(203,300,600)


@dataclass(frozen=True)
class Ajuste:
    margem: float=2.5
    x: float=0
    y: float=0

    def __post_init__(self):
        if not (2.5<=self.margem<=6 and abs(self.x)<=2 and abs(self.y)<=2):
            raise ValueError("Use margem de 2,5 a 6 mm e deslocamentos de até 2 mm.")

    @property
    def area(self):
        # Reserva bilateral para que até um ajuste na margem mínima fique dentro do papel.
        mx=max(2.5+abs(self.x),self.margem)
        my=max(2.5+abs(self.y),self.margem)
        return pdf.Rect((mx+self.x)*MM,(my+self.y)*MM,W-(mx-self.x)*MM,H-(my-self.y)*MM)


@dataclass
class Regiao:
    nome:str
    area:pdf.Rect
    tipo:str
    valor:str=field(repr=False)


def recortar(im,box,escala):
    return im.crop((max(0,math.floor(box.x0*escala)),max(0,math.floor(box.y0*escala)),
                    min(im.width,math.ceil(box.x1*escala)),min(im.height,math.ceil(box.y1*escala))))


def comparar(im,tipo,valor):
    formato=zx.BarcodeFormat.QRCode if tipo=="QRCode" else zx.BarcodeFormat.Code128
    for metodo in (zx.Binarizer.LocalAverage,zx.Binarizer.FixedThreshold,zx.Binarizer.GlobalHistogram):
        codigos=zx.read_barcodes(im,formats=(formato,),binarizer=metodo,try_invert=False)
        if codigos:
            return {(c.format.name,c.text) for c in codigos}=={(tipo,valor)}
    # Interpolação uniforme só na cópia de leitura. Não toca no PDF.
    if im.width<1100:
        ampliada=im.resize((im.width*3,im.height*3),Image.Resampling.BICUBIC)
        codigos=zx.read_barcodes(ampliada,formats=(formato,),try_invert=False)
        return {(c.format.name,c.text) for c in codigos}=={(tipo,valor)}
    return False


def mapear(im,area,prefixo,esperados,*,individual=False):
    """Outros perfis e DANFE. Localizar em pixels, validar e projetar na página."""
    regs=[]
    for code in zx.read_barcodes(im,formats=(zx.BarcodeFormat.Code128,zx.BarcodeFormat.QRCode)):
        pos=code.position
        pts=[pos.top_left,pos.top_right,pos.bottom_right,pos.bottom_left]
        x0,x1=min(p.x for p in pts),max(p.x for p in pts)+1
        y0,y1=min(p.y for p in pts),max(p.y for p in pts)+1
        # Na folha individual a moldura ampliada não faz parte da chave.
        # Só muda a região de inspeção. O desenho e o teste de folga são integrais.
        chave=individual and code.format.name=="Code128" and len(code.text)==44
        extra=(x1-x0)*(.05 if chave else .065)
        box=pdf.Rect(max(0,x0-extra),max(0,y0-6),min(im.width,x1+extra),min(im.height,y1+6))
        if code.format.name=="QRCode":
            box=pdf.Rect(x0-extra,y0-extra,x1+extra,y1+extra)&pdf.Rect(0,0,*im.size)
        destino=box*pdf.Rect(0,0,*im.size).torect(area)
        nome="QR" if code.format.name=="QRCode" else "chave" if len(code.text)==44 else "linear"
        regs.append(Regiao(prefixo+" "+nome,destino,code.format.name,code.text))
    if Counter((r.tipo,r.valor) for r in regs)!=Counter(esperados):
        raise ValueError(f"{prefixo} com códigos ausentes, extras ou conflitantes.")
    return regs


def fiscal(nf,area):
    im=Image.open(BytesIO(nf.imagem)).convert("L")
    if 72*im.width/area.width < 260:
        raise ValueError("DANFE com baixa resolução. Reexporte a imagem original.")
    return mapear(im,area,"DANFE",[("Code128",v) for v in [nf.chave,*nf.extras]])


def perfil_jt(a,et):
    if not et.duplicado_horizontal or a.rotation or abs(a.rect.width-298)>.1 or abs(a.rect.height-420)>.1:
        return False
    imagens=a.get_image_info()
    if len(imagens)!=2 or any(abs(v-w)>1 for im,esperada in zip(imagens,[(22,12,150,53),(187,21,261,43)])
                             for v,w in zip(im["bbox"],esperada)):
        return False
    paths=a.get_drawings()
    if len(paths)!=23:
        return False
    caixas=[(225,107,251,228),(25,272,158,298),(164,239,268,343),(30,360,260,389)]
    if not all(any(max(abs(x-y) for x,y in zip(p["rect"],alvo))<1 for p in paths) for alvo in caixas):
        return False
    for x,y,r,b,*_ in a.get_text("words"):
        if y<53 or x<22 or r>270 or b>405 or (y<81 and (x<64 or r>227)):
            return False
        if y<346 and b>235 and r>159:
            return False
    return True


def cabecalho_jt(a):
    """Só troca a faixa decorativa conhecida. Nunca usa o texto de um destinatário."""
    faixa=pdf.Rect(21.90,99.48,111.88,116.87)
    fundos=[d for d in a.get_drawings() if d['type']=='f' and len(d['items'])==4
            and max(abs(x-y) for x,y in zip(d['rect'],faixa))<.02 and not any(d['fill'])]
    spans=[s for b in a.get_text("dict",flags=pdf.TEXTFLAGS_TEXT)["blocks"]
           for l in b["lines"] for s in l["spans"] if faixa.intersects(s["bbox"])]
    if len(fundos)!=1 or len(spans)!=1:
        return None
    s=spans[0]
    if s['text']!="DESTINATÁRIO" or s['color']!=0xffffff or not faixa.contains(s['bbox']):
        return None
    return s


def ampliar_linear(a):
    """Caixas em pontos da fonte. Escala única para todo o vetor, sem recriar barras."""
    janela=pdf.Rect(22.45,235.3,160,300)
    desenhos=[d for d in a.get_drawings() if janela.intersects(d['rect']) and not d['rect'].contains(janela)]
    if len(desenhos)!=1 or a.get_text("words",clip=janela):
        return None
    barras=desenhos[0]["rect"]
    if not janela.contains(barras) or max(abs(x-y) for x,y in zip(barras,(24.61,272.03,157.75,298.25)))>.02:
        return None
    # O espaço à esquerda continua branco até a borda do papel. À direita,
    # manter pelo menos o respiro original até o QR, sem mover o QR.
    fator=141.5/barras.width
    dest=pdf.Rect(10,298.25-barras.height*fator,151.5,298.25)
    return barras+(-.4,-.4,.4,.4),dest+(-.4*fator,-.4*fator,.4*fator,.4*fator)


def transporte(p,doc,et,alvo,*,individual=False):
    """Encaixa blocos do perfil aferido, preservando o conteúdo vetorial."""
    a=doc[0]
    especial=perfil_jt(a,et)
    if et.duplicado_horizontal and not especial:
        raise ValueError("Geometria de transporte diferente do perfil validado. Confira a exportação.")
    if not especial:
        clip=(pdf.Rect(et.recorte)+(-.5,-.5,.5,.5)) & a.rect
        fator=min(alvo.width/clip.width,alvo.height/clip.height)
        if fator<.60:
            raise ValueError("Transporte grande demais para a área segura.")
        margem=(alvo.width-clip.width*fator)/2
        dy=(alvo.height-clip.height*fator)/2
        caixa=alvo+(margem,dy,-margem,-dy)
        im=render(a,4,clip)
        esperados=[("QRCode",et.rastreio),("Code128",et.rastreio)]
        if et.chave:
            esperados.append(("Code128",et.chave))
        regs=mapear(im,caixa,"Transporte",esperados,individual=individual)
        a.recolor(1)
        p.show_pdf_page(caixa,doc,0,clip=clip)
        return regs
    # O limite vertical impede aumentar a largura indefinidamente.
    quadro=pdf.Rect(8,53.15,280,405.5)
    s=min((alvo.width-1.2)/quadro.width,(alvo.height-1.2)/quadro.height)
    if s<.65:
        raise ValueError("Calibração reduz demais o transporte. Diminua a margem.")
    tx=(alvo.x0+alvo.x1-(quadro.x0+quadro.x1)*s)/2
    ty=(alvo.y0+alvo.y1-(quadro.y0+quadro.y1)*s)/2
    matriz=pdf.Matrix(s,0,0,s,tx,ty)
    campos=Counter(a.get_text().split())
    titulo=cabecalho_jt(a)
    linear=ampliar_linear(a)
    im=render(a,4)
    regs=[]
    for nome,rect,delta,tipo,valor in [
        ("Linear lateral",(216,100,254,234),0,"Code128",et.rastreio),
        ("Linear junto ao QR",(22,259,160,301),-6,"Code128",et.rastreio),
        ("QR",(160,235,270,345),1,"QRCode",et.rastreio),
        ("Barras fiscais do transporte",(22,348,270,391),0,"Code128",et.chave)]:
        original=recortar(im,pdf.Rect(rect),4)
        if not comparar(original,tipo,valor) and not comparar(ImageOps.expand(original,52,fill=255),tipo,valor):
            raise ValueError(f"{nome} ilegível ou divergente na origem.")
        livre={"Linear lateral":(216,100,254,234),"Linear junto ao QR":(8.6,260,164.2,301),
               "QR":(159,235,279.4,345),"Barras fiscais do transporte":(9,348,279,391)}[nome]
        if linear and nome=="Linear junto ao QR":
            livre=(0,259,164.2,301)
        regs.append(Regiao(nome,pdf.Rect(livre)*matriz,tipo,valor))
    if titulo:
        # Documento de trabalho isolado. Retirar só os glifos brancos do título.
        a.add_redact_annot(titulo["bbox"],fill=False)
        a.apply_redactions(images=0,graphics=0)
    a.recolor(1)
    def bloco(origem,delta=0,destino=None):
        clip=pdf.Rect(origem)
        dest=(clip+(delta,0,delta,0)) if destino is None else pdf.Rect(destino)
        with pdf.open() as parte:
            parte.insert_pdf(doc,from_page=0,to_page=0,links=False,annots=False,widgets=False)
            parte[0].clip_to_rect(clip)
            p.show_pdf_page(dest*matriz,parte,0,clip=clip)
    bloco((22.45,53.6,269.8,235.3))
    if titulo:
        p.draw_rect(pdf.Rect(22,99.8,112.2,116.89)*matriz,color=None,fill=(1,))
        p.insert_text(pdf.Point(25.5,112)*matriz,titulo['text'],fontsize=10.6*s,fontname="hebo",color=(0,))
    if linear:
        bloco(linear[0],destino=linear[1])
        bloco((22.45,300,160,345.3),-6)
    else:
        bloco((22.45,235.3,160,345.3),-6)
    bloco((160,235.3,269.8,345.3),1)
    bloco((22.45,345.3,269.8,404.85))
    bloco((21.75,11.5,150,52.83),destino=(12,57.8,60,77.1))
    bloco((186,21,262,43.7),destino=(231,57.8,276,77.1))
    if linear:
        # Interromper apenas a moldura decorativa junto às barras. A faixa
        # branca não contém filete preto que possa parecer uma barra extra.
        p.draw_polyline([pdf.Point(x,y)*matriz for x,y in
                         [(8,259),(8,53.15),(280,53.15),(280,405.5),(8,405.5),(8,301)]],width=.52,closePath=False)
    else:
        p.draw_rect(quadro*matriz,width=.52)
    for y in (81.66,99.48,234.76,345.85):
        for x1,x2 in [(8,22.85),(269.7,280)]:
            p.draw_line(pdf.Point(x1,y)*matriz,pdf.Point(x2,y)*matriz,width=.42)
    if campos!=Counter(p.get_text().split()):
        raise ValueError("Campo de transporte não preservado. Revise o formato de origem.")
    return regs


def raster(p,dpi):
    return p.get_pixmap(matrix=pdf.Matrix(dpi/72,dpi/72).prerotate(90),colorspace=pdf.csGRAY).pil_image()


def conferir(p,regs,simular=True):
    if p.rotation or abs(p.rect.width-H)>.001 or abs(p.rect.height-W)>.001:
        raise ValueError("Dimensões do rolo divergentes.")
    falhas=[]
    avisos=[]
    for dpi in DPIS:
        im=raster(p,dpi)
        bordas=limites(im)
        if not bordas or min(*bordas[:2],im.width-bordas[2],im.height-bordas[3])<math.floor(2.5*dpi/25.4)-1:
            raise ValueError("Corte ou margem abaixo de 2,5 mm. Revise a calibração.")
        for r in regs:
            reg=recortar(im,r.area,dpi/72)
            if not comparar(reg,r.tipo,r.valor):
                falhas.append(f"{r.nome} a {dpi} dpi")
            if simular:
                # Um pequeno avanço do papel mais difusão do calor e limiar binário.
                mov=reg.transform(reg.size,Image.Transform.AFFINE,(1,0,-.32,0,1,.25),
                                  resample=Image.Resampling.BILINEAR,fillcolor=255)
                termica=mov.filter(ImageFilter.GaussianBlur(.31*dpi/203)).point(lambda v: 255 if v>=143 else 0)
                if not comparar(termica,r.tipo,r.valor):
                    avisos.append(f"{r.nome} a {dpi} dpi")
    if falhas:
        raise ValueError("Falha de leitura digital em "+", ".join(falhas)+". Revise a margem e a origem.")
    return avisos
