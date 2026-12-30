"""Conciliação, revisão local e exportação exclusiva sem substituir arquivos."""
from collections import Counter,defaultdict
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
import os
import pymupdf as pdf
from leitura import Fonte,identificar,ET,NF,LS,TIPOS
from impressao import W,Ajuste
from montagem import gerar,Modelo
from embalagem import conferir_sequencia
from dados import gravar,local
from central_windows import VERSAO


def salvar_exclusivo(dados,pasta,nome):
    if not dados:
        raise ValueError("Nenhuma página liberada.")
    return gravar(pasta,nome+"_100x150",dados)


@dataclass(frozen=True)
class Pagina:
    rastreio:str
    volume:int
    ordem:int
    total:int
    estado:str
    motivo:str
    descricao:str=""
    @property
    def tipo(self):
        return self.descricao or ("Principal" if self.ordem==1 else f"Lista {self.ordem-1}/{self.total-1}")


@dataclass
class Lote:
    modelo:Modelo=field(default_factory=Modelo)
    regioes:list=field(default_factory=list,repr=False)
    arquivos:dict=field(default_factory=dict)
    validos:dict=field(default_factory=dict)
    retidos:dict=field(default_factory=dict)
    avulsos:list=field(default_factory=list)
    avisos:list=field(default_factory=list)
    paginas:list=field(default_factory=list)
    provas:dict=field(default_factory=dict)
    refinamentos:dict=field(default_factory=dict)
    dados:bytes=field(default=b"",repr=False)

    def retrato(self,i):
        return self.modelo.separar and self.paginas[i].tipo in (ET,NF)

    @property
    def parcial(self):
        return bool(self.retidos or self.avulsos)

    @property
    def itens(self):
        return [i for itens in self.validos.values() for i in itens]

    @property
    def totais(self):
        return (len(self.validos),len(self.retidos),sum(i.qtd for i in self.itens),
                sum(i.pecas or 0 for i in self.itens),sum(i.qtd for i in self.itens if i.pecas is None))

    @property
    def complementares(self):
        return len(self.paginas)-len(self.validos)

    def indices(self,r):
        return [j for j,p in enumerate(self.paginas) if p.rastreio==r]

    def selecionar(self,r):
        indices=self.indices(r)
        if not indices:
            raise ValueError("Rastreio não liberado.")
        with pdf.open(stream=self.dados,filetype="pdf") as src,pdf.open() as dst:
            dst.insert_pdf(src,from_page=indices[0],to_page=indices[-1],links=False,annots=False,widgets=False)
            dst.set_metadata({"producer":"PyMuPDF / MuPDF (AGPLv3)","title":f"Reimpressão individual V{VERSAO}"})
            return dst.tobytes(garbage=3,deflate=True)

    def salvar(self,pasta,rastreio=None,prova=False):
        tipo="PARCIAL" if self.parcial else "completo"
        if rastreio is not None:
            return salvar_exclusivo(self.selecionar(rastreio),pasta,f"Reimpressao_{tipo}_1vol")
        return salvar_exclusivo(self.dados,pasta,("PROVA_" if prova else "")+f"{tipo}_{len(self.validos)}vol")


def conciliar(fontes,lote,confirmar_conflito=None):
    grupos = defaultdict(lambda:defaultdict(list))
    conflitos = defaultdict(list)
    indices = defaultdict(set)
    for f in fontes:
        if not f.rastreio:
            lote.avulsos.append((f.origem," ".join(f.erros)))
            for r in f.referencias:
                conflitos[r].append(f"Documento ambíguo em {f.origem}.")
            continue
        r = f.rastreio
        grupos[r][f.tipo].append(f)
        if f.chave:
            indices["chave fiscal",f.chave].add(r)
        if "Package" in f.ids:
            indices["Package ID",f.ids["Package"]].add(r)
        for i in f.itens:
            indices["SKU",i.sku,i.nome,i.tamanho,i.variacao].add(r)
    skus=defaultdict(list)
    for chave,tracks in indices.items():
        if chave[0]=="SKU":
            skus[chave[1]].append(tracks)
        elif len(tracks)>1:
            for t in tracks:
                conflitos[t].append(f"Rastreios divergentes para a mesma referência de {chave[0]}.")
    for sku,grupos_sku in skus.items():
        if len(grupos_sku)>1:
            versoes=list(dict.fromkeys(item.identidade for f in fontes for item in f.itens if item.sku==sku))
            if confirmar_conflito and confirmar_conflito(versoes):
                continue
            for t in set.union(*grupos_sku):
                conflitos[t].append(f"Produto ou variação incompatível para o SKU {sku}. Confirme os itens e reimporte.")
    for r,tipos in grupos.items():
        erros = conflitos[r]
        todas = [a for lista in tipos.values() for a in lista]
        for f in todas:
            erros.extend(f"{e} ({f.origem})" for e in f.erros)
        for tipo in lote.modelo.fontes:
            if not tipos[tipo]:
                erros.append(f"{tipo} ausente. Confira o rastreio e os documentos.")
            elif len(tipos[tipo])>1:
                erros.append(f"{tipo} em duplicidade em "+", ".join(f.origem for f in tipos[tipo])+".")
        for campo in ("Order","Package"):
            if len({a.ids[campo] for a in todas if campo in a.ids})>1:
                erros.append(f"{campo} ID divergente.")
        if len({a.chave for a in todas if a.chave})>1:
            erros.append("Chave fiscal da etiqueta diferente do DANFE.")
        if len(tipos[LS])==1:
            itens={i.sku:i.qtd for i in tipos[LS][0].itens}
            for f in todas:
                if f.quantidade is not None and sum(itens.values())!=f.quantidade:
                    erros.append(f"Total comercial incompatível em {f.origem}.")
                for sku,qtd in f.declarados:
                    if sku not in itens or (qtd is not None and qtd!=itens[sku]):
                        erros.append(f"SKU ou quantidade incompatível em {f.origem}.")
        if erros:
            lote.retidos[r]=" ".join(dict.fromkeys(erros))
        else:
            yield r,{t:tipos[t][0] for t in lote.modelo.fontes}




def conferir_entrada(doc):
    if not doc.is_pdf or doc.needs_pass or not 1<=len(doc)<=500 or doc.embfile_count() or doc.xref_length()>200000:
        raise ValueError
    catalogo=doc.pdf_catalog()
    for campo in ("OpenAction","AA","Names/JavaScript","AcroForm/XFA"):
        if doc.xref_get_key(catalogo,campo)[0]!="null":
            raise ValueError


def ler_seguro(d,j,caminho,selecionados=TIPOS):
    p=d[j]
    if (p.rotation or min(p.rect.width,p.rect.height)<90 or max(p.rect.width,p.rect.height)>1000
        or p.rect.get_area()>550000 or d.xref_get_key(p.xref,"AA")[0]!="null"
        or p.first_widget or p.first_annot or p.first_link):
        return Fonte(caminho,j,erros=["Página com dimensões, rotação ou conteúdo interativo incompatível. Reexporte."])
    imgs=p.get_images(full=True)
    if (len(imgs)>80 or sum(i[2]*i[3] for i in imgs)>18000000
            or any(max(i[2:4])>6500 for i in imgs) or len(p.get_text())>30000):
        return Fonte(caminho,j,erros=["Página acima dos limites de leitura. Divida a exportação."])
    return identificar(p,caminho,selecionados)


def marcar_parcial(doc,ajuste,lote):
    for p in doc:
        if lote.retrato(p.number):
            p.insert_text((ajuste.area.y0+1,W-ajuste.area.x1+9),"LOTE PARCIAL",fontname="hebo",fontsize=8)
            continue
        if lote.paginas[p.number].tipo in (ET,NF):
            p.insert_text((ajuste.area.y0+11,W-ajuste.area.x0-3),"LOTE PARCIAL",fontname="hebo",fontsize=8,rotate=90)
            continue
        spans=[s for b in p.get_text("dict",flags=pdf.TEXTFLAGS_TEXT)["blocks"] for l in b["lines"]
               for s in l["spans"] if s["text"].startswith(("LISTA   /","LISTA EM SEPARADO","Lista: ","Rastreio   "))]
        if not spans:
            raise ValueError("Título parcial ausente.")
        s=spans[-1]
        aviso=s["text"].startswith(("LISTA EM SEPARADO","Lista: "))
        pos=(s["origin"][0],W-ajuste.area.x1+(59 if aviso else 65))
        if s["bbox"][1]<pos[1]+1:
            raise ValueError("Sem espaço para sinalizar o lote parcial.")
        p.insert_text(pos,"LOTE PARCIAL",fontname="helv" if aviso else "hebo",fontsize=8,rotate=90)


def processar(caminhos,progresso=lambda *a:None,ajuste=Ajuste(),perguntar=None,confirmar_conflito=None,modelo=Modelo()):
    lote=Lote(modelo=modelo)
    fontes=[]
    docs={}
    arquivos=list(dict.fromkeys(Path(c) for c in caminhos))
    with ExitStack() as stack:
        paginas=0
        tamanho=0
        for j,caminho in enumerate(arquivos):
            progresso("Leitura dos PDFs",j+1,len(arquivos))
            lote.arquivos[caminho]=Counter()
            try:
                if str(caminho).startswith("\\\\") or caminho.suffix.lower()!=".pdf":
                    raise ValueError
                origem=local(caminho)
                if j>=48 or origem.suffix.lower()!=".pdf" or not origem.is_file():
                    raise ValueError
                tamanho_atual=origem.stat().st_size
                tamanho+=tamanho_atual
                if tamanho>150*1024**2 or tamanho_atual>60*1024**2:
                    raise ValueError
                # Uma cópia limitada em memória. Não reabrir o caminho durante a montagem.
                with origem.open("rb") as entrada:
                    bruto=entrada.read(tamanho_atual+1)
                if len(bruto)!=tamanho_atual or not bruto.startswith(b"%PDF-"):
                    raise ValueError
                doc=stack.enter_context(pdf.open(stream=bruto,filetype="pdf"))
                conferir_entrada(doc)
                if paginas+len(doc)>750:
                    raise ValueError
                paginas+=len(doc)
                docs[caminho]=doc
            except Exception:
                lote.avulsos.append((caminho.name,"PDF inacessível, protegido, ativo ou acima do limite. Use originais locais e divida lotes grandes."))
        for caminho,d in docs.items():
            for j in range(len(d)):
                progresso("Identificação e códigos de origem",sum(sum(c.values()) for c in lote.arquivos.values())+1,paginas)
                try:
                    fonte=ler_seguro(d,j,caminho,modelo.fontes)
                except Exception:
                    fonte=Fonte(caminho,j,erros=["Página ilegível. Reexporte o PDF."])
                if fonte.tipo in modelo.fontes or fonte.tipo not in TIPOS:
                    fontes.append(fonte)
                lote.arquivos[caminho][fonte.tipo]+=1
        if not fontes and not lote.avulsos:
            lote.avulsos.append(("Fila","Nenhum documento solicitado foi encontrado. Confira as opções de montagem."))
        progresso("Cruzamento por rastreio",1,1)
        candidatos=list(conciliar(fontes,lote,confirmar_conflito))
        respostas={}
        for j,(r,grupo) in enumerate(candidatos):
            progresso("Análise da lista",j+1,len(candidatos))
            itens=grupo[LS].itens if LS in grupo else []
            for k,item in enumerate(itens):
                if item.pecas is None and perguntar:
                    if item.identidade not in respostas:
                        respostas[item.identidade]=perguntar(item)
                    resp=respostas[item.identidade]
                    if resp is not None:
                        itens[k]=replace(item,confirmacao=resp)
                        if type(resp) is not int or resp<1:
                            lote.retidos[r]="Confirme uma quantidade inteira e positiva."
        saida=stack.enter_context(pdf.open())
        for j,(r,grupo) in enumerate(candidatos):
            if r in lote.retidos:
                continue
            try:
                progresso("Montagem das páginas",j+1,len(candidatos))
                progresso("Validação em 203, 300 e 600 dpi",j+1,len(candidatos))
                dados,regs,fonte,stress,descricoes=gerar(grupo,docs,ajuste,modelo)
                qtd=len(regs)
                if any(s.startswith("DANFE") for s in stress):
                    for largura_mm in (70.7,70.6):
                        try:
                            novo,regioes,tamanho_fonte,novos_avisos,tipos=gerar(grupo,docs,ajuste,modelo,largura_mm)
                            if not novos_avisos and len(regioes)==qtd and tamanho_fonte>=fonte:
                                lote.refinamentos[r]=(largura_mm,stress)
                                dados,regs,fonte,stress,descricoes=novo,regioes,tamanho_fonte,novos_avisos,tipos
                                break
                        except ValueError:
                            continue
                with pdf.open(stream=dados,filetype="pdf") as final:
                    saida.insert_pdf(final,links=False,annots=False,widgets=False)
            except ValueError as exc:
                lote.retidos[r]=str(exc)
                continue
            except Exception:
                lote.retidos[r]="Erro na montagem ou leitura. Reexporte o documento."
                continue
            lote.validos[r]=grupo[LS].itens if LS in grupo else []
            lote.regioes.extend(regs)
            lote.provas[r]=(sum(map(len,regs)),fonte,stress)
            motivos=[]
            if stress:
                motivos.append("Sensível na simulação térmica em "+", ".join(stress)+". Confira em papel antes de expedir.")
            for item in lote.validos[r]:
                faltas=[]
                if item.pecas is None:
                    faltas.append("peças físicas não confirmadas")
                if not item.tamanho:
                    faltas.append("tamanho não informado")
                if not item.variacao:
                    faltas.append("variação não informada")
                if faltas:
                    motivos.append(f"{item.sku} • "+", ".join(faltas)+". Confira na separação.")
            if motivos:
                lote.avisos.append((r," ".join(motivos)))
            for k in range(qtd):
                pendente=bool(motivos) or qtd>1
                motivo=" ".join(motivos)+(" Confira as páginas do volume." if qtd>1 else "")
                lote.paginas.append(Pagina(r,len(lote.validos),k+1,qtd,
                                     "Pendente" if pendente else "Aprovado digitalmente",motivo.strip(),descricoes[k]))
        if lote.validos:
            conferir_sequencia(lote.paginas,lote.validos)
            if len(saida)!=len(lote.paginas):
                raise ValueError("Número de páginas incompatível com os volumes.")
            progresso("Geração da prévia",1,1)
            if lote.parcial:
                marcar_parcial(saida,ajuste,lote)
            saida.set_metadata({"producer":"PyMuPDF / MuPDF (AGPLv3)","title":f"EtiqLoja V{VERSAO} 100 x 150 mm"+(" | PARCIAL" if lote.parcial else "")})
            lote.dados=saida.tobytes(garbage=3,deflate=True)
    return lote
