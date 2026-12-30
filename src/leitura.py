"""Leitura sem persistência de dados pessoais. Cada fonte vale por uma página."""
import re
import time
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from embalagem import agrupar

import pymupdf as pdf
import zxingcpp as zx
from PIL import ImageOps
from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

ET, NF, LS = "Etiqueta", "DANFE", "Lista"
TIPOS = (ET, NF, LS)
CANCEL = re.compile(r"\b(?:cancelad[ao]s?|cancell?ed|cancelamento confirmado|voided)\b", re.I)
CHAVE = re.compile(r"(?<!\d)\d{44}(?!\d)")
TRACK = re.compile(r"(?:Tracking\s*(?:number|no\.?|ID)|(?:código de )?rastreio)\s*[:#]\s*([A-Z0-9-]+)", re.I)


@dataclass(frozen=True)
class Item:
    nome: str
    sku: str
    tamanho: str
    variacao: str
    qtd: int
    confirmacao: int | None = None

    @property
    def identidade(self):
        return (self.sku,self.tamanho,self.variacao,self.nome)

    @property
    def pecas(self):
        if self.confirmacao is not None:
            if type(self.confirmacao) is not int or self.confirmacao<=0:
                raise ValueError("Confirme uma quantidade inteira positiva.")
            return self.confirmacao*self.qtd
        unidade=r"(?:pe[çc]as?|p[çc]s?|unidades?|unid\.?|un)\b"
        valores=re.findall(r"\b(?:kit|pacote|conjunto|combo|pack)\s*(?:(?:de|com|c/)\s*)?[:\-]?\s*(\d{1,6})\s*"+unidade,self.nome,re.I)
        if (len(valores)==1 and int(valores[0])>0 and len(re.findall(r"\d+\s*"+unidade,self.nome,re.I))==1
                and not re.search(r"\d\s*(?:a|até|ou|/|\+)\s*\d|\bou\b|\+\s*\d",self.nome,re.I)):
            return int(valores[0])*self.qtd
        return None


@dataclass
class Fonte:
    caminho: Path
    pagina: int
    tipo: str = "Desconhecido"
    rastreio: str = ""
    chave: str = ""
    ids: dict = field(default_factory=dict)
    erros: list = field(default_factory=list)
    itens: list = field(default_factory=list)
    imagem: bytes = b""
    recorte: tuple = ()
    extras: set = field(default_factory=set)
    referencias: set = field(default_factory=set)
    declarados: list = field(default_factory=list)
    quantidade: int | None = None
    duplicado_horizontal: bool = False

    @property
    def origem(self):
        return f"{self.caminho.name} · pág. {self.pagina + 1}" if self.pagina >= 0 else self.caminho.name


def ocr(im):
    motor = OcrEngine.try_create_from_user_profile_languages()
    if not motor:
        raise RuntimeError("OCR indisponível")
    writer = DataWriter()
    writer.write_bytes(im.convert("L").tobytes())
    bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.GRAY8, *im.size)
    try:
        job = motor.recognize_async(bitmap)
        for _ in range(1000):
            if job.status:
                return job.get_results().text
            time.sleep(.01)
        job.cancel()
        raise TimeoutError
    finally:
        bitmap.close()


def ler_codigos(im):
    return {(c.format.name, c.text) for c in zx.read_barcodes(
        im, formats=(zx.BarcodeFormat.Code128,zx.BarcodeFormat.QRCode), try_invert=False)}


def render(p, escala, clip=None):
    return p.get_pixmap(matrix=pdf.Matrix(escala, escala), clip=clip, colorspace=pdf.csGRAY).pil_image()


def limites(im):
    return im.convert("L").point(lambda x: 255 if x < 245 else 0).getbbox()


def barras_repetidas(im):
    # Conferência adicional do símbolo horizontal do modelo J&T. A borda do
    # quadro original fica muito perto das barras para a busca em página cheia.
    # O recorte serve apenas para reler, jamais para atribuir um rastreio.
    x,y,r,b = limites(im)
    w,h = r-x,b-y
    caixa = x+.01*w,y+.65*h,x+.595*w,y+.735*h
    faixa = im.crop(tuple(round(v) for v in caixa))
    return {v for fmt,v in ler_codigos(ImageOps.expand(faixa,50,fill=255)) if fmt=="Code128"}


def ler_fiscal(p, fonte, texto):
    # O perfil simplificado contém uma imagem principal e um rodapé de rastreio.
    imgs = p.get_image_info(xrefs=True)
    if (len(imgs) == 1 and imgs[0]["xref"] and not imgs[0]["has-mask"]
            and imgs[0]["transform"][0] > 0 and imgs[0]["transform"][3] > 0):
        im = pdf.Pixmap(p.parent, imgs[0]["xref"]).pil_image()
        if not re.sub(r"\s", "", TRACK.sub("", texto)):
            # Qualquer sobreposição adicional precisa ser considerada, inclusive carimbos.
            if any(t in ("stroke-path", "fill-path") and r[1] > 1 and r[1] < imgs[0]["bbox"][3]
                   for t,r in p.get_bboxlog()):
                im = render(p, 4)
        else:
            im = render(p, 4)
    else:
        im = render(p, 4)
    caixa = limites(im)
    if not caixa:
        fonte.erros.append("Imagem fiscal vazia.")
        return
    x,y,r,b = caixa
    borda = max(4, round((r-x)*.023))
    im = im.crop((x-borda, y-4, r+borda, b+4)) if min(x,im.width-r) >= borda and y>=4 and b+4<=im.height else ImageOps.expand(im.crop(caixa), (borda,4), fill="white")
    try:
        lido = ocr(im)
    except Exception:
        fonte.erros.append("OCR indisponível. Verifique o reconhecimento de texto do Windows.")
        return
    if CANCEL.search(lido):
        fonte.erros.append("Cancelamento identificado na imagem fiscal.")
    if "DANFE" not in texto.upper():
        conferir_declaracoes(fonte,lido)
    if not re.search(r"DANFE|DOCUMENTO AUXILIAR", lido+" "+texto, re.I):
        fonte.erros.append("DANFE não reconhecido pelo OCR. Baixe novamente o PDF fiscal.")
    codigos = ler_codigos(im)
    chaves = {t for _, t in codigos if CHAVE.fullmatch(t)}
    if len(chaves) != 1:
        fonte.erros.append("Chave fiscal ilegível ou ambígua no código de barras.")
    else:
        fonte.chave = chaves.pop()
        if set(CHAVE.findall(texto)) - {fonte.chave}:
            fonte.erros.append("Chave fiscal impressa divergente.")
    fonte.extras = {t for _,t in codigos if t != fonte.chave}
    if not fonte.extras and re.search("simplificado",lido,re.I) and "CPF" in lido.upper():
        fonte.erros.append("Código secundário do DANFE ilegível.")
    buf = BytesIO()
    # Conservar integralmente os pixels quando os canais RGB são iguais.
    if im.mode == "RGB" and len(set(c.tobytes() for c in im.split())) == 1:
        im = im.getchannel(0)
    im.save(buf, format="PNG")
    fonte.imagem = buf.getvalue()


def ler_etiqueta(p, fonte, texto):
    chaves = set(CHAVE.findall(texto))
    if len(chaves) == 1:
        fonte.chave = next(iter(chaves))
    if len(chaves)>1:
        fonte.erros.append("Mais de uma chave fiscal na etiqueta.")
    # Desconsiderar Pedido como fonte de Order ID e de rastreio.
    sem_pedido = re.sub(r"\bPedido\s*:\s*\S+", "", texto, flags=re.I)
    impressos = set(re.findall(r"(?m)^\s*(\d{15})\s*$", sem_pedido))
    for escala in (3,5):
        im = render(p, escala)
        codes = ler_codigos(im)
        barras = {t for fmt,t in codes if fmt=="Code128" and not CHAVE.fullmatch(t)}
        qr = {t for fmt,t in codes if fmt=="QRCode"}
        fiscais = {t for fmt,t in codes if CHAVE.fullmatch(t)}
        if barras and qr and (not chaves or fiscais):
            break
    fonte.referencias.update(impressos | barras | qr)
    if not (barras and qr):
        fonte.erros.append("QR ou código de barras do rastreio ilegível.")
    if len(fonte.referencias)>1:
        fonte.erros.append("Rastreios divergentes no texto, QR ou barras.")
    if fiscais:
        if len(fiscais)!=1 or (chaves and fiscais!=chaves):
            fonte.erros.append("Chave fiscal divergente na etiqueta.")
        elif not chaves:
            fonte.chave = next(iter(fiscais))
    elif chaves:
        fonte.erros.append("Barras da chave fiscal ilegíveis na etiqueta.")
    caixa = limites(im)
    if caixa:
        fonte.recorte = tuple(c/escala for c in caixa)
        if "SW:" in texto and "SD:" in texto and "Pedido:" in texto and chaves:
            fonte.duplicado_horizontal = True
            if barras_repetidas(im) != barras:
                fonte.erros.append("Barras horizontais divergentes ou ilegíveis.")
    else:
        fonte.erros.append("Etiqueta sem conteúdo.")


def atributos(variacao):
    # O perfil da lista usa o segundo atributo após a vírgula como tamanho.
    campos = [t.strip() for t in variacao.split(",")]
    size = re.compile(r"^(?:tamanho|tam\.?|size)\s*[:=]\s*(.*)",re.I)
    marcados = [c for c in campos if size.match(c)]
    if len(marcados)==1:
        campos.remove(marcados[0])
        return size.match(marcados[0])[1], ", ".join(campos)
    if len(campos)==2 and re.match(r"^(?:(?i:[úu]nic[oa]\b)|[A-Z]$|([A-Z])\1{1,3}$|\d{1,3}(?:/\d{1,3})?$|\d+\s*(?:meses|anos)\b)",campos[1]):
        return campos[1], campos[0]
    return "", variacao


def ler_lista(p, texto):
    words = p.get_text("words")
    total = re.findall(r"(?:Qty\s*Total|Total\s*(?:de\s*)?(?:itens|qtd))\s*:\s*(\d+)\b", texto, re.I)
    if len(total)!=1:
        raise ValueError("Total da lista ausente ou ambíguo.")
    cab = next((w for w in words if w[4].lower() in ("product","produto")), None)
    if not cab:
        raise ValueError("Cabeçalho de produtos ausente.")
    linha = sorted((w for w in words if abs(w[1]-cab[1])<2),key=lambda w:w[0])
    def inicio(*nomes):
        return next(w[0] for w in linha if w[4].lower() in nomes)
    try:
        cortes = [inicio("sku","variação"), inicio("seller","vendedor"), inicio("qty","qtd")]
        fim = next(w[1] for w in words if w[4].lower().startswith("total") and w[1]>cab[3] and w[0]>cortes[1])
    except StopIteration:
        raise ValueError("Colunas da lista não reconhecidas.")
    if not cab[0] < cortes[0] < cortes[1] < cortes[2]:
        raise ValueError("Colunas fora do modelo conhecido.")
    corpo = sorted((w for w in words if cab[3]<w[1]<fim-2), key=lambda w:(round(w[1]),w[0]))
    def col(w):
        return sum(w[0]>=x-4 for x in cortes)
    ancoras = [w for w in corpo if col(w)==3]
    if not ancoras or any(not w[4].isdigit() or int(w[4])<1 for w in ancoras):
        raise ValueError("Quantidade ilegível ou inválida.")
    if sum(int(w[4]) for w in ancoras)!=int(total[0]):
        raise ValueError("Soma das quantidades diverge do total impresso.")
    linhas = []
    for i, a in enumerate(ancoras):
        topo = a[1]-2
        base = ancoras[i+1][1]-2 if i+1<len(ancoras) else fim-2
        celulas = [[],[],[],[]]
        for w in corpo:
            if w[1]<ancoras[0][1]-2:
                raise ValueError("Item sem quantidade correspondente.")
            if topo<=w[1]<base:
                celulas[col(w)].append(w[4])
        nome,var,sku,qtd = [re.sub(r"(?<=\w-) +","", " ".join(c)) for c in celulas]
        if not nome or sku in ("","-","—") or " " in qtd:
            raise ValueError("Produto, SKU ou quantidade ausente ou ambíguo.")
        tam,cor = atributos(var)
        linhas.append(Item(nome,sku,tam,cor,int(qtd)))
    return agrupar(linhas)


def conferir_declaracoes(fonte,texto):
    # Somente campos identificados. Peso, número da nota e volumes não são Qty.
    for sku, qtd in re.findall(r"\b(?:Seller\s+)?SKU\s*:\s*([^\s,;]+)(?:[,; ]*\s*(?:Qtd|Qty|Quantidade)\s*:\s*(\d+))?",texto,re.I):
        fonte.declarados.append((sku,int(qtd) if qtd else None))
    totais=set(re.findall(r"\b(?:Qty Total|Total de itens|Qtd Total)\s*:\s*(\d+)\b",texto,re.I))
    if len(totais)>1:
        fonte.erros.append("Totais comerciais incompatíveis.")
    elif totais:
        fonte.quantidade=int(totais.pop())


def identificar(p, caminho, selecionados=TIPOS):
    fonte = Fonte(caminho,p.number)
    texto = p.get_text()
    fonte.referencias.update(TRACK.findall(texto))
    if CANCEL.search(texto):
        fonte.erros.append("Cancelamento explícito no documento.")
    for campo in ("Order","Package"):
        valores = set(re.findall(rf"\b{campo}\s*ID\s*:\s*([\w-]+)",texto,re.I))
        if len(valores)>1:
            fonte.erros.append(f"{campo} ID divergente dentro do documento.")
        if valores:
            fonte.ids[campo] = sorted(valores)[0]
    try:
        if re.search(r"Packing\s*(?:List|Slip)|Lista de embalagem",texto,re.I):
            fonte.tipo = LS
            if LS not in selecionados:
                return fonte
            fonte.itens = ler_lista(p,texto)
        elif re.search(r"DESTINATÁRIO|DESTINATARIO|SHIP TO",texto,re.I) and not re.search("DANFE",texto,re.I):
            fonte.tipo = ET
            if ET not in selecionados:
                return fonte
            ler_etiqueta(p,fonte,texto)
        elif re.search("DANFE",texto,re.I) or (p.get_images() and fonte.referencias):
            fonte.tipo = NF
            if NF not in selecionados:
                return fonte
            ler_fiscal(p, fonte, texto)
        else:
            fonte.erros.append("Formato desconhecido. Use a exportação original.")
    except ValueError as exc:
        fonte.erros.append(str(exc) if fonte.tipo==LS else "Falha ao ler imagem ou código.")
    except Exception:
        fonte.erros.append("Página danificada ou incompatível.")
    if fonte.tipo in (ET,NF):
        conferir_declaracoes(fonte,texto)
    refs = fonte.referencias
    if len(refs)>1:
        fonte.erros.append("Associação ambígua entre rastreios.")
    elif not refs or not re.fullmatch(r"(?:\d{15}|(?=[A-Za-z0-9-]*[A-Za-z])[A-Za-z0-9-]{8,35})",next(iter(refs))):
        fonte.erros.append("Rastreio ausente, incompleto ou ilegível.")
    else:
        fonte.rastreio = next(iter(refs))
    return fonte

