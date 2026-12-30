"""Seleção das fontes e geração das páginas lógicas de cada volume."""
from dataclasses import dataclass
from io import BytesIO
from PIL import Image
import pymupdf as pdf
from leitura import ET,NF,LS,TIPOS
from impressao import (W,H,MM,impor,escrever,desenhar,distribuir,complementos,
                      montar,verificar,transporte,inserir_fiscal,encaixar_par,area_transporte,
                      conferir,validar_tabela)


@dataclass(frozen=True)
class Modelo:
    fontes:tuple=TIPOS
    separar:bool=False

    def __post_init__(self):
        if not self.fontes or len(set(self.fontes))!=len(self.fontes) or not set(self.fontes)<=set(TIPOS):
            raise ValueError("Escolha pelo menos um documento.")

    @property
    def avisos(self):
        ausentes=[t for t in TIPOS if t not in self.fontes]
        avisos=[]
        if ausentes:
            avisos.append("Fora da conferência e da saída • "+", ".join(ausentes)+".")
        if NF in ausentes:
            avisos.append("Omitir o DANFE da impressão não dispensa as obrigações fiscais do envio.")
        if LS in ausentes:
            avisos.append("Unidades e peças não apuradas sem a lista.")
        return avisos


def individual(rolo,grupo,docs,tipo,area,rastreio):
    # A área calibrada e as regiões de validação usam coordenadas paisagem.
    # O conteúdo desta folha é desenhado diretamente no espaço físico do rolo.
    alvo=pdf.Rect(area.y0,W-area.x1+13,area.y1,W-area.x0)
    p=rolo.new_page(width=H,height=W)
    p.insert_font(fontname="hebo")
    fonte=grupo[tipo]
    if tipo==ET:
        with pdf.open() as original:
            original.insert_pdf(docs[fonte.caminho],from_page=fonte.pagina,to_page=fonte.pagina,
                                links=False,annots=False,widgets=False)
            regs=transporte(p,original,fonte,alvo+(.6,.6,-.6,-.6),individual=True)
    else:
        with Image.open(BytesIO(fonte.imagem)) as im:
            fator=min((alvo.width-1)/im.width,(alvo.height-21)/im.height,72/260)
            w,h=im.width*fator,im.height*fator
        x=alvo.x0+(alvo.width-w)/2
        y=alvo.y0+(alvo.height-h-20)/2
        regs=inserir_fiscal(p,fonte,pdf.Rect(x,y,x+w,y+h),alvo)
        escrever(p,x+2,y+h+14,"Rastreio   "+rastreio,9,True,w-4)
    for g in regs:
        g.area=g.area*pdf.Matrix(0,1,-1,0,W,0)
    return regs


def gerar(grupo,docs,ajuste,modelo,largura=70.8):
    if not modelo.separar and set(modelo.fontes)==set(TIPOS):
        data,regs,t=montar(grupo,docs,ajuste,largura)
        with pdf.open(stream=data,filetype="pdf") as d:
            avisos=verificar(d,grupo,regs)
            return data,[regs]+[[] for _ in range(len(d)-1)],t,avisos,["Principal"]+[f"Lista {i}/{len(d)-1}" for i in range(1,len(d))]
    area=ajuste.area
    r=next(iter(grupo.values())).rastreio
    regs=[]
    tipos=[]
    t=0
    avisos=[]
    itens=grupo[LS].itens if LS in grupo else []
    if any(ord(c)>255 for i in itens for campo in i.identidade for c in campo):
        raise ValueError("Confira os caracteres da lista original.")
    with pdf.open() as rolo:
        blocos=[(tipo,) for tipo in TIPOS if tipo in grupo] if modelo.separar else [modelo.fontes]
        for bloco in blocos:
            if modelo.separar and bloco[0] in (ET,NF):
                regs.append(individual(rolo,grupo,docs,bloco[0],area,r))
                tipos.append(bloco[0])
                continue
            if ET in bloco or NF in bloco:
                with pdf.open() as d,pdf.open() as original:
                    p=d.new_page(width=W,height=H)
                    p.insert_font(fontname="helv")
                    p.insert_font(fontname="hebo")
                    par=len(bloco)>1
                    meio=(area.x0+area.x1)/2
                    esquerda=pdf.Rect(area.x0 if par else meio-area.width/4,area.y0,
                                       meio if par else meio+area.width/4,area.y1)
                    direita=pdf.Rect(meio+5,area.y0+1,area.x1-1,area.y1-1)
                    simbolos=[]
                    if ET in bloco:
                        et=grupo[ET]
                        esquerda=area_transporte(area,et)
                        if not par:
                            centro=meio-(esquerda.x0+esquerda.x1)/2
                            esquerda+= (centro,0,centro,0)
                        elif LS in bloco and et.duplicado_horizontal:
                            direita.x0=max(direita.x0,esquerda.x1+2.5*MM)
                        original.insert_pdf(docs[et.caminho],from_page=et.pagina,to_page=et.pagina,links=False,annots=False,widgets=False)
                        simbolos+=transporte(p,original,et,esquerda)
                    if NF in bloco:
                        nf=grupo[NF]
                        im=Image.open(BytesIO(nf.imagem))
                        w=area.width*largura/145
                        h=w*im.height/im.width
                        x=area.x1-w if ET in bloco else esquerda.x0+(esquerda.width-w)/2
                        if ET in bloco and grupo[ET].duplicado_horizontal:
                            caixa,_=encaixar_par(area,esquerda,im,w)
                            x,w,h=caixa.x0,caixa.width,caixa.height
                        if h>area.height-32:
                            raise ValueError("DANFE não cabe inteiro. Confira a exportação.")
                        y=area.y0+(area.height-h-22)/2
                        ret=pdf.Rect(x,y,x+w,y+h)
                        simbolos+=inserir_fiscal(p,nf,ret,area)
                        escrever(p,x+4,y+h+15,"Rastreio   "+r,9,True,w-8)
                    if LS in bloco:
                        tab=distribuir(itens,direita,r)
                        if tab:
                            t=tab.fonte
                            desenhar(p,tab,direita,r,itens)
                        else:
                            escrever(p,direita.x0,direita.y0+16,"Lista: veja a próxima página",8)
                    saida=impor(rolo,d)
                    if LS in bloco and tab:
                        validar_tabela(saida,tab,itens,r)
                    regs.append(simbolos)
                    tipos.append(" + ".join(v for v in TIPOS if v in bloco and (v!=LS or tab)))
                    if LS not in bloco or tab:
                        continue
            if LS in bloco:
                a=area+(1,1,-1,-1)
                paginas=complementos(itens,a)
                for i,tab in enumerate(paginas,1):
                    with pdf.open() as d:
                        t=tab.fonte
                        desenhar(d.new_page(width=W,height=H),tab,a,r,itens,i,len(paginas),
                                 grupo[LS].ids.get("Package",""))
                        validar_tabela(impor(rolo,d),tab,itens,r,True)
                    regs.append([])
                    tipos.append(f"Lista {i}/{len(paginas)}")
        data=rolo.tobytes(garbage=3,deflate=True)
    with pdf.open(stream=data,filetype="pdf") as d:
        for j,p in enumerate(d):
            if r not in p.get_text():
                raise ValueError("Rastreio ausente na saída. Confira a fonte.")
            avisos.extend(conferir(p,regs[j]))
    return data,regs,t,avisos,tipos
