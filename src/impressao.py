"""Paginação física V4. Todas as medidas internas estão em pontos PDF."""
from dataclasses import dataclass
from io import BytesIO
import math
import pymupdf as pdf
from PIL import Image
from leitura import ET,NF,LS,limites
from prova import MM,W,H,Ajuste,transporte,fiscal,conferir
from embalagem import admite_resumo,conferir_linhas

FONTES={nome:pdf.Font(nome) for nome in ("helv","hebo")}


def largura(s,tam,fonte="helv"):
    return FONTES[fonte].text_length(s,fontsize=tam)


def escrever(p,x,y,s,tam=9,negrito=False,limite=None):
    fonte="hebo" if negrito else "helv"
    if limite is not None and largura(s,tam,fonte)>limite+.06:
        raise ValueError("Texto maior que a célula. Verifique a descrição.")
    p.insert_text((x,y),s,fontname=fonte,fontsize=tam,color=(0,))


def quebrar(s,w,tam,fonte="helv"):
    linhas=[]
    atual=""
    for token in (s or "-").split():
        uniao=(atual+" "+token).strip()
        if largura(uniao,tam,fonte)<=w:
            atual=uniao
            continue
        if atual:
            linhas.append(atual)
        atual=""
        for letra in token:
            if largura(atual+letra,tam,fonte)>w:
                if not atual:
                    raise ValueError("Largura insuficiente para o texto.")
                linhas.append(atual)
                atual=""
            atual+=letra
    return linhas+[atual]


@dataclass
class Tabela:
    fonte:float
    colunas:list
    linhas:list
    cabecalhos:tuple
    @property
    def altura(self):
        return sum(self.altura_linha(l) for l in self.linhas)
    def altura_linha(self,l):
        return max(map(len,l))*self.fonte*1.16+5


def medir(itens,w,t,principal):
    cab=("Produto / SKU","Tam.","Variação","Qtd") if principal else ("Produto / SKU","Tamanho","Cor / Variação","Qtd")
    mins=[largura(c,t,"hebo")+6 for c in cab]
    qtd=max(mins[3],max(largura(str(i.qtd),t+1,"hebo")+6 for i in itens))
    def tamanho(valores,idx,fracao):
        melhor=max(largura(s or "-",t)+6 for s in valores)
        return max(mins[idx],min(melhor,w*fracao))
    tam=tamanho([i.tamanho for i in itens],1,.18)
    var=tamanho([i.variacao for i in itens],2,.235)
    if principal:
        tam=min(tam,max(mins[1],6+max(largura(a,t) for i in itens for a in (i.tamanho or "-").split())))
        var=min(var,max(mins[2],6+max(largura(a,t) for i in itens for a in (i.variacao or "-").replace("-","- ").split())))
    nome=w-tam-var-qtd
    if nome<mins[0]:
        return None
    linhas=[]
    for i in itens:
        nomes=quebrar(i.nome,nome-6,t)
        if principal and len(nomes)>3:
            return None
        sku=quebrar(i.sku,nome-6,t,"hebo")
        linhas.append([[(s,False) for s in nomes]+[(s,True) for s in sku],
                        [(s,False) for s in quebrar(i.tamanho,tam-6,t)],
                        [(s,False) for s in quebrar(i.variacao,var-6,t)],
                        [(str(i.qtd),True)]])
    return Tabela(t,[nome,tam,var,qtd],linhas,cab)


def total(itens):
    un=sum(i.qtd for i in itens)
    pcs=sum(i.pecas or 0 for i in itens)
    if any(i.pecas is None for i in itens):
        return [f"Unidades: {un}    |    Confirmadas: {pcs}","Peças físicas não confirmadas"]
    return [f"Unidades: {un}    |    Peças físicas: {pcs}"]


def reserva(t,itens):
    return 2*t+10+len(total(itens))*(t*1.16)+5


def distribuir(itens,area,r=""):
    """Nenhuma linha parcial fica na etiqueta de transporte."""
    if not admite_resumo(itens):
        return None
    for t in (11,10.5,10,9.5,9,8.5,8):
        tab=medir(itens,area.width,t,True)
        if tab and largura("LISTA   /   "+r,t,"hebo")<=area.width-67 and tab.altura+reserva(t,itens)<=area.height and all(
            largura(s,t,"hebo")<=area.width-5 for s in total(itens)):
            return tab
    return None


TOPO_LISTA=56
RODAPE_LISTA=35


def complementos(itens,area):
    for t in (12,11,10,9,8):
        tab=medir(itens,area.width,t,False)
        if not tab:
            continue
        capacidade=area.height-TOPO_LISTA-RODAPE_LISTA
        if tab.altura<=capacidade or t<=10:
            break
    if not tab:
        raise ValueError("Colunas da lista sem largura segura.")
    max_linhas=math.floor((capacidade-5)/(t*1.16))
    if max_linhas<1:
        raise ValueError("Altura insuficiente para uma linha da lista.")
    paginas=[]
    def nova():
        pagina=Tabela(t,tab.colunas,[],tab.cabecalhos)
        paginas.append(pagina)
        return pagina
    atual=nova()
    for linha in tab.linhas:
        if atual.altura+tab.altura_linha(linha)>capacidade and atual.linhas:
            atual=nova()
        # Um campo pode ser maior que a página inteira. A quantidade só aparece
        # uma vez. Na continuação a referência fica no cabeçalho.
        while max(map(len,linha))>max_linhas:
            atual.linhas.append([c[:max_linhas] for c in linha])
            linha=[c[max_linhas:] for c in linha]
            atual=nova()
        atual.linhas.append(linha)
    conferir_linhas(itens,paginas)
    return paginas


def desenhar(p,tab,area,r,itens,numero=0,n=0,pacote=""):
    if numero:
        return detalhar(p,tab,area,r,itens,numero,n,pacote)
    conferir_linhas(itens,[tab])
    t=tab.fonte
    x,y=area.x0,area.y0
    p.draw_line((x,y),(area.x1,y),width=.7)
    texto="LISTA   /   "+r
    escrever(p,x+2,y+t+2,texto,t,True,area.width-4)
    y+=t+5
    p.draw_rect((x,y,area.x1,y+t+5),color=None,fill=(.9,))
    for nome,w in zip(tab.cabecalhos,tab.colunas):
        escrever(p,x+3,y+t+1,nome,t,True,w-6)
        x+=w
    y+=t+5
    for linha in tab.linhas:
        x=area.x0
        h=tab.altura_linha(linha)
        for j,(cel,w) in enumerate(zip(linha,tab.colunas)):
            if j:
                p.draw_line((x,y),(x,y+h),width=.35,color=(.6,))
            cy=y+(h-len(cel)*t*1.16)/2+t*.92
            for s,b in cel:
                tam=t+1 if j==3 else t
                pad=(w-largura(s,tam,"hebo"))/2 if j==3 else 3
                escrever(p,x+pad,cy,s,tam,b,w-6)
                cy+=t*1.16
            x+=w
        y+=h
        p.draw_line((area.x0,y),(area.x1,y),width=.5)
    y+=2
    for s in total(itens):
        y+=t*1.16
        escrever(p,area.x0+2,y,s,t,True,area.width-4)
    if y>area.y1-1.5:
        raise ValueError("Lista fora da margem de segurança.")


def detalhar(p,tab,area,r,itens,numero,n,pacote):
    """Folha de separação. Os totais sempre abrangem o volume inteiro."""
    x,y,fim,base=area
    t=tab.fonte
    def direita(texto,borda,linha,tam):
        escrever(p,borda-largura(texto,tam,"hebo"),linha,texto,tam,True)
    p.draw_rect((x,y,x+3,y+30),color=None,fill=(0,))
    titulo="LISTA DE EMBALAGEM"
    if not tab.linhas[0][-1]:
        titulo+="  (continuação)"
    escrever(p,x+10,y+12,titulo,13,True,area.width-100)
    direita(f"Lista  {numero} / {n}",fim-2,y+12,11)
    rastreio="Rastreio   "+r
    tam=min(10,(area.width-80)/largura(rastreio,1,"hebo"))
    if tam<8:
        raise ValueError("Rastreio longo demais para o cabeçalho.")
    escrever(p,x+10,y+27,rastreio,tam,True,area.width-78)
    y+=TOPO_LISTA
    p.draw_rect((x,y-20,fim,y),fill=(.90,),color=None)
    p.draw_line((x,y-20),(fim,y-20),width=.8)
    for nome,w in zip(tab.cabecalhos,tab.colunas):
        escrever(p,x+3,y-6,nome,t,True,w-6)
        x+=w
    # Distribuir a folga entre as linhas, sem separar o SKU da quantidade.
    folga=max(0,(base-RODAPE_LISTA-y-tab.altura)/len(tab.linhas))
    for linha in tab.linhas:
        h=tab.altura_linha(linha)+min(folga,22)
        x=area.x0
        for j,(celula,w) in enumerate(zip(linha,tab.colunas)):
            if j:
                p.draw_line((x,y),(x,y+h),color=(.6,),width=.4)
            linha_y=y+(h-len(celula)*t*1.16)/2+t*.92
            for s,forte in celula:
                tam=t+1 if j==3 else t
                pad=(w-largura(s,tam,"hebo"))/2 if j==3 else 3
                escrever(p,x+pad,linha_y,s,tam,forte,w-6)
                linha_y+=t*1.16
            x+=w
        y+=h
        p.draw_line((area.x0,y),(fim,y),width=.45,color=(.45,))
    if y>base-RODAPE_LISTA+.01:
        raise ValueError("Linhas sobre o rodapé da lista.")
    p.draw_line((area.x0,base-31),(fim,base-31),width=.8)
    escrever(p,area.x0+2,base-18,f"TOTAL DO VOLUME    /    {len(itens)} linha(s)",9,True)
    resumo=total(itens)
    direita(resumo[0],fim-2,base-18,10)
    if len(resumo)>1:
        direita(resumo[1],fim-2,base-5,9)
    nota="Confira SKU, variação e quantidade."
    if pacote and pacote.isascii() and largura("Pacote  "+pacote,8)<area.width/2:
        nota="Pacote  "+pacote
    escrever(p,area.x0+2,base-5,nota,8)


def fiscal_alinhado(p,nf,area,ret,folga):
    """Usa a largura aferida da metade direita e mantém o quadro completo no topo."""
    if ret.width < 65*MM or ret.y1 > area.y1-15 or ret.x1>W:
        raise ValueError("DANFE fora da área segura. Confira o formato e a margem.")
    # O encaixe J&T só pode avançar pela borda branca verificada. Manter
    # inclusive esses pixels no PDF da principal, sem clip ou giro adicional.
    # Na borda branca J&T, 0,05 mm adicionais reduzem a sensibilidade do
    # linear à grade de 203 dpi. Preservar 2,5 mm de vão entre as tintas.
    if ret.x1>area.x1 and folga>=2.55*MM:
        ret=ret+(-.05*MM,0,-.05*MM,0)
    p.insert_image(ret,stream=nf.imagem)
    return fiscal(nf,ret)


def indicar_lista(p,area,n):
    # Linha única. A área final fica reservada ao eventual selo de lote parcial.
    x=area.x0+area.width/2+6
    aviso="Lista: pág. 2/2" if n==1 else f"LISTA EM SEPARADO {n} pág. a seguir"
    if largura(aviso,8)>area.x1-x-61:
        aviso=f"Lista: {n} pág. a seguir"
    escrever(p,x,area.y1-4,aviso,8,False,area.x1-x-61)


def validar_tabela(p,tab,itens,r,detalhada=False):
    """Confere os textos efetivamente incorporados, na ordem de cada célula."""
    def juntar(s):
        return "".join(s.split())
    texto=juntar(p.get_text())
    inicio=juntar("".join(tab.cabecalhos))
    cabecalho,achou,resto=texto.partition(inicio)
    if not achou or not cabecalho.endswith(("Rastreio" if detalhada else "LISTA/")+r):
        raise ValueError("Cabeçalho ou rastreio ausente na lista.")
    fim="TOTALDOVOLUME" if detalhada else "Unidades:"
    corpo,marca,rodape=resto.rpartition(fim)
    esperado="".join(juntar(s) for linha in tab.linhas for cel in linha for s,_ in cel)
    if not marca or corpo!=esperado:
        raise ValueError("Itens divergentes no PDF. Revise a lista de origem.")
    totais=juntar("".join(total(itens)))
    if detalhada:
        prefixo="TOTALDOVOLUME/"+str(len(itens))+"linha(s)"+totais
        correto=(marca+rodape).startswith((prefixo+"Pacote",prefixo+"ConfiraSKU,"))
    else:
        correto=marca+rodape==totais
    if not correto:
        raise ValueError("Totais da lista divergentes no PDF.")


def impor(rolo,doc):
    p=rolo.new_page(width=H,height=W)
    # O MuPDF pode encontrar uma fonte homônima dentro do XObject sem
    # registrá-la na página externa. Reservar a fonte do selo primeiro.
    p.insert_font(fontname="hebo")
    p.show_pdf_page(p.rect,doc,0,rotate=90)
    return p


def encaixar_par(area,et_area,imagem,largura,itens=None,rastreio=""):
    """Perfil J&T. Medir a tinta, manter o PNG completo e reservar o vão central."""
    tinta=limites(imagem)
    if not tinta:
        raise ValueError("Imagem fiscal vazia.")
    x,_,direita,_=tinta
    fator=area.width/(145*MM)
    def calcular(w,fim):
        escala=w/imagem.width
        ret=pdf.Rect(fim-w,area.y0,fim,area.y0+imagem.height*escala)
        tabela=pdf.Rect(ret.x0+x*escala,ret.y1+4,ret.x0+direita*escala,area.y1-1)
        return ret,tabela
    base=calcular(largura,area.x1)
    # Usar somente as colunas comprovadamente brancas da margem do PNG.
    # O teto de ampliação acompanha a área disponível e o mínimo de 260 dpi.
    w=min(largura+.60*MM*fator,imagem.width*72/260)
    branco=(imagem.width-direita)*w/imagem.width
    fim=area.x1+max(0,branco-.3*MM)
    ret,tabela=calcular(w,fim)
    if (w<=largura or ret.x0<et_area.x1+.2 or ret.height>area.height-50
            or tabela.x0-et_area.x1<2.5*MM or fim>W):
        return base
    if fim>area.x1:
        faixa=imagem.crop((direita,0,imagem.width,imagem.height))
        if any(minimo!=255 for minimo,_ in faixa.convert("RGB").getextrema()):
            return base
    if itens:
        anterior=distribuir(itens,base[1],rastreio)
        nova=distribuir(itens,tabela,rastreio)
        if anterior and (not nova or nova.fonte<anterior.fonte):
            return base
    return ret,tabela


def inserir_fiscal(p,nf,ret,area):
    if ret.x1<=area.x1:
        p.insert_image(ret,stream=nf.imagem)
    else:
        # Limitar o desenho à área útil sem reamostrar os pixels ou as barras.
        with pdf.open() as camada:
            folha=camada.new_page(width=W,height=H)
            folha.insert_image(ret,stream=nf.imagem)
            visivel=ret & area
            p.show_pdf_page(visivel,camada,0,clip=visivel)
    return fiscal(nf,ret)


def area_transporte(area,et):
    # A altura do quadro de 352,35 pt limita a largura do perfil de 272 pt.
    ganho=1.0*MM*area.width/W if et.duplicado_horizontal else 0
    return pdf.Rect(area.x0,area.y0,area.x0+area.width*.5+ganho,area.y1)


def montar(fontes,docs,ajuste=Ajuste(),largura_fiscal=70.8):
    et,nf,lista=(fontes[t] for t in (ET,NF,LS))
    itens=lista.itens
    for i in itens:
        for s in (i.nome,i.sku,i.tamanho,i.variacao):
            if any(ord(c)>255 or not FONTES["helv"].has_glyph(ord(c)) for c in s):
                raise ValueError("Caractere sem representação na fonte latina. Confira a lista original.")
    area=ajuste.area
    et_area=area_transporte(area,et)
    if not 70.6<=largura_fiscal<=70.8:
        raise ValueError("Largura fiscal fora do intervalo aferido.")
    w=area.width*largura_fiscal/145
    imagem=Image.open(BytesIO(nf.imagem))
    h=w*imagem.height/imagem.width
    if w<65*MM:
        raise ValueError("DANFE fora da área segura. Confira o formato e a margem.")
    fiscal_area=pdf.Rect(area.x1-w,area.y0,area.x1,area.y0+h)
    # Alinhar a tabela à tinta da imagem, excluindo o branco lateral da chave.
    dx=round(imagem.width*.022)*w/imagem.width
    tabela_area=pdf.Rect(fiscal_area.x0+dx,fiscal_area.y1+4,fiscal_area.x1-dx,area.y1-1)
    if et.duplicado_horizontal:
        fiscal_area,tabela_area=encaixar_par(area,et_area,imagem,w,itens,et.rastreio)
        h=fiscal_area.height
    tab=distribuir(itens,tabela_area,et.rastreio) if h<=area.height-50 else None
    comp_area=area+(1,1,-1,-1)
    extras=[] if tab else complementos(itens,comp_area)
    with pdf.open() as rolo,pdf.open() as original,pdf.open() as paisagem:
        original.insert_pdf(docs[et.caminho],from_page=et.pagina,to_page=et.pagina,
                            links=False,annots=False,widgets=False)
        p=paisagem.new_page(width=W,height=H)
        p.insert_font(fontname="helv")
        p.insert_font(fontname="hebo")
        regs=transporte(p,original,et,et_area)
        if tab:
            regs+=inserir_fiscal(p,nf,fiscal_area,area)
            desenhar(p,tab,tabela_area,et.rastreio,itens)
        else:
            regs+=fiscal_alinhado(p,nf,area,fiscal_area,tabela_area.x0-et_area.x1)
            indicar_lista(p,area,len(extras))
        q=impor(rolo,paisagem)
        if tab:
            validar_tabela(q,tab,itens,et.rastreio)
        for numero,pag in enumerate(extras,1):
            with pdf.open() as d:
                desenhar(d.new_page(width=W,height=H),pag,comp_area,et.rastreio,itens,
                         numero,len(extras),lista.ids.get("Package",""))
                validar_tabela(impor(rolo,d),pag,itens,et.rastreio,True)
        dados=rolo.tobytes(garbage=3,deflate=True)
        return dados,regs,tab.fonte if tab else extras[0].fonte


def verificar(doc,grupo,regs):
    alertas=[]
    for j,p in enumerate(doc):
        if grupo[ET].rastreio not in p.get_text():
            raise ValueError("Rastreio ausente da página final.")
        alertas.extend(conferir(p,regs if j==0 else []))
    texto="".join("".join(p.get_text().split()) for p in doc)
    for i in grupo[LS].itens:
        if len(i.sku)<20 and "".join(i.sku.split()) not in texto:
            raise ValueError("SKU ausente na renderização final.")
    return alertas


def previa(dados,indice,escala=2.5,retrato=False):
    with pdf.open(stream=dados,filetype="pdf") as d:
        return d[indice].get_pixmap(matrix=pdf.Matrix(escala,escala).prerotate(0 if retrato else 90)).tobytes("png")


def calibracao(ajuste):
    with pdf.open() as d,pdf.open() as rolo:
        p=d.new_page(width=W,height=H)
        a=ajuste.area+(.5,.5,-.5,-.5)
        p.draw_rect(a,width=.7)
        x,y=a.x0+13,a.y0+22
        escrever(p,x,y,"CALIBRAÇÃO   /   ROLO 100 × 150 mm",14,True)
        escrever(p,x,y+20,f"Margem {ajuste.margem:g} mm     Horizontal {ajuste.x:+g} mm     Vertical {ajuste.y:+g} mm",10)
        escrever(p,x,y+40,"Use tamanho real (100%). Desative o ajuste à página.",10)
        escrever(p,x,y+59,"Confira a moldura e meça a linha de 100 mm entre as marcas.",10)
        for n in range(101):
            xx=x+n*MM
            p.draw_line((xx,y+95),(xx,y+95-(12 if n%10==0 else 5)),width=.6)
            if n%10==0:
                escrever(p,xx-3,y+109,str(n),8)
        p.draw_line((x,y+95),(x+100*MM,y+95),width=.7)
        p.draw_rect((x,y+125,x+20*MM,y+125+20*MM),width=.65)
        escrever(p,x+68,y+150,"Quadrado de 20 × 20 mm",10,True)
        escrever(p,x+68,y+168,"Os quatro lados devem ficar visíveis e iguais.",10)
        for tam in [8,9,10,11]:
            escrever(p,x+80*(tam-8),y+210,f"Teste {tam} pt",tam,True)
        conferir(impor(rolo,d),[])
        return rolo.tobytes(deflate=True)
