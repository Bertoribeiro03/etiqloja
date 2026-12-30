"""PDFs e identificadores fictícios gerados inteiramente em memória."""
import io
import tempfile
import unittest
from pathlib import Path
import pymupdf as pdf
import zxingcpp as zx
from PIL import Image,ImageDraw,ImageFont
from leitura import Item, atributos, identificar, ler_lista, ET, NF, LS
from lote import Lote, processar, conciliar
from impressao import H,W,previa

A="1"+"0"*13+"1"
B="1"+"0"*13+"2"
C="1"+"0"*13+"3"
ITENS=[("Kit com 3 peças","Verde, M","ALFA-M",2),("Kit com 2 peças","Azul, G","BETA-G",3)]


def codigo(v,qr=False):
    obj=zx.create_barcode(v,zx.BarcodeFormat.QRCode if qr else zx.BarcodeFormat.Code128)
    img=zx.write_barcode_to_image(obj,3)
    return Image.frombytes("L",tuple(memoryview(img).shape[::-1]),bytes(img))


def png(im):
    b=io.BytesIO()
    im.save(b,format="PNG")
    return b.getvalue()


def pagina(d,tipo,r=A,*,itens=None,extra="",total=None,chave=None,qr=True,carimbo=False):
    p=d.new_page(width=298,height=420)
    key=chave or "7"*29+r
    def txt(x,y,s,n=8):
        p.insert_text((x,y),str(s),fontsize=n)
    if tipo==LS:
        txt(10,18,"Packing List")
        txt(10,30,"Order ID: DEMO"+r[-1])
        txt(10,42,"Package ID: CAIXA"+r[-1])
        txt(10,54,"Tracking Number: "+r)
        for x,s in zip((10,128,188,265),("Product Name","SKU","Seller SKU","Qty")):
            txt(x,72,s)
        y=90
        itens=itens or ITENS
        for item in itens:
            for x,s in zip((10,128,188,265),item):
                txt(x,y,s)
            y+=18
        txt(221,y,"Qty Total: "+str(total if total is not None else sum(i[3] for i in itens)))
    elif tipo==NF:
        im=Image.new("RGB",(1100,1600),"white")
        pen=ImageDraw.Draw(im)
        font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf",42)
        pen.text((150,50),"DANFE SIMPLIFICADO",font=font,fill="black")
        pen.rectangle((45,135,1055,785),outline="black",width=3)
        pen.text((90,190),"CHAVE DE ACESSO",font=font,fill="black")
        barras=codigo(key)
        im.paste(barras,((1100-barras.width)//2,270))
        pen.text((100,520),"CANCELADA" if carimbo else "DOCUMENTO FICTICIO",font=font,fill="black")
        p.insert_image((10,0,285,400),stream=png(im))
        txt(10,414,"Tracking Number: "+r)
    else:
        p.draw_rect((20,10,275,406))
        txt(30,30,"DESTINATÁRIO")
        txt(30,50,"Pedido: "+r)
        txt(30,70,r)
        p.insert_image((35,90,260,160),stream=png(codigo(r)))
        if qr:
            p.insert_image((100,175,200,275),stream=png(codigo(r,True)))
        p.insert_image((26,310,270,365),stream=png(codigo(key)))
        txt(31,390,key)
    if extra:
        txt(20,290,extra)
    return p


class Testes(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta=Path(self.tmp.name)

    def criar(self,nome,*specs):
        caminho=self.pasta/nome
        with pdf.open() as d:
            for tipo,r,*kw in specs:
                pagina(d,tipo,r,**(kw[0] if kw else {}))
            d.save(caminho,deflate=True)
        return caminho

    def lote(self,*especificacoes):
        return processar([self.criar("aleatorio.pdf",*especificacoes)])

    def test_separacao_pecas(self):
        self.assertEqual(Item("Kit com 7 peças","XYZ","","",3).pecas,21)
        for nome in ("Produto","Pacote","Kit 2 a 5 peças","2 peças ou 3 peças"):
            self.assertIsNone(Item(nome,"KIT-4","","",2).pecas)

    def test_atributos(self):
        self.assertEqual(atributos(""),("",""))
        self.assertEqual(atributos("Florido"),("","Florido"))
        self.assertEqual(atributos("Tamanho: 12, Coral"),("12","Coral"))

    def test_lista(self):
        with pdf.open() as d:
            p=pagina(d,LS)
            itens=ler_lista(p,p.get_text())
            self.assertEqual(itens,[Item("Kit com 3 peças","ALFA-M","M","Verde",2),
                                    Item("Kit com 2 peças","BETA-G","G","Azul",3)])

    def test_quantidade_errada(self):
        lote=self.lote((LS,A,{"total":12}))
        self.assertIn("Soma",lote.retidos[A])

    def test_sku_incompativel(self):
        lote=self.lote((LS,A,{"itens":[ITENS[0],("Outro","Rosa, P","ALFA-M",1)]}))
        self.assertIn("Mesmo SKU",lote.retidos[A])

    def test_cancelado(self):
        self.assertIn("Cancelamento",self.lote((LS,A,{"extra":"Status: CANCELLED"})).retidos[A])
        self.assertIn("Cancelamento",self.lote((NF,A,{"carimbo":True})).retidos[A])

    def test_ausente(self):
        lote=self.lote((ET,A),(LS,A))
        self.assertIn("DANFE ausente",lote.retidos[A])
        self.assertFalse(lote.dados)

    def test_rastreio_divergente(self):
        lote=self.lote((ET,A),(LS,A),(NF,B,{"chave":"7"*29+A}))
        self.assertEqual(set(lote.retidos),{A,B})
        self.assertIn("Rastreios divergentes",lote.retidos[A])

    def test_codigo_ilegivel(self):
        self.assertIn("ilegível",self.lote((ET,A,{"qr":False})).retidos[A])

    def test_campos_adicionais(self):
        for s,erro in [("Order ID: OUTRO","Order ID"),("Package ID: OUTRO","Package ID"),
                       ("SKU: ALFA-M Qty: 7","SKU ou quantidade"),("SKU: INEXISTENTE","SKU ou quantidade")]:
            with self.subTest(s=s):
                self.assertIn(erro,self.lote((LS,A),(ET,A,{"extra":s})).retidos[A])

    def test_em_branco(self):
        caminho=self.pasta/"inacessivel.pdf"
        caminho.write_bytes(b"invalido")
        self.assertTrue(processar([caminho]).avulsos)

    def test_ordem_imagem_dimensoes_e_multiplos_itens(self):
        x=self.criar("x.pdf",(LS,B),(ET,A),(NF,B))
        y=self.criar("y.pdf",(NF,A),(LS,A),(ET,B))
        antes=x.read_bytes()
        lote=processar([y,x])
        self.assertEqual(lote.totais,(2,0,10,24,0),lote.retidos)
        with pdf.open(stream=lote.dados,filetype="pdf") as d:
            self.assertEqual(len(d),2)
            for p,r in zip(d,lote.validos):
                self.assertAlmostEqual(p.rect.width,H,3)
                self.assertAlmostEqual(p.rect.height,W,3)
                self.assertEqual(p.rotation,0)
                self.assertIn(r,p.get_text())
                self.assertIn("BETA-G",p.get_text())
                self.assertIn("ALFA-M",p.get_text())
                self.assertGreater(len(previa(lote.dados,p.number)),1000)
        self.assertNotEqual(lote.salvar(self.pasta),lote.salvar(self.pasta))
        self.assertEqual(x.read_bytes(),antes)

    def test_parcial_duplicado(self):
        lote=self.lote((LS,A),(ET,A),(NF,A),(LS,B),(ET,B),(NF,B),(NF,B))
        self.assertTrue(lote.parcial)
        self.assertEqual(list(lote.validos),[A],lote.retidos)
        self.assertIn("duplicidade",lote.retidos[B])
        with pdf.open(lote.salvar(self.pasta)) as d:
            self.assertEqual(len(d),1)
            self.assertIn("LOTE PARCIAL",d[0].get_text())

    def test_excesso_de_itens(self):
        itens=[("Produto diferente","Creme, P",f"A-{i}",3) for i in range(12)]
        lote=self.lote((LS,A,{"itens":itens}),(NF,A),(ET,A))
        # Na V2 o excesso de linhas migra integralmente para complementos.
        self.assertFalse(lote.retidos)
        self.assertGreaterEqual(lote.complementares,2)
        with pdf.open(stream=lote.dados,filetype="pdf") as d:
            self.assertNotIn("A-0",d[0].get_text())
            self.assertIn("LISTA EM SEPARADO",d[0].get_text())
            self.assertIn("pág. a seguir",d[0].get_text())
            texto=" ".join(d[j].get_text() for j in range(1,len(d)))
            self.assertTrue(all(f"A-{i}" in texto for i in range(12)))

    def test_ambiguidade(self):
        lote=self.lote((LS,A,{"extra":"Tracking Number: "+B}),(LS,B))
        self.assertTrue(lote.avulsos)
        self.assertIn("ambíguo",lote.retidos[B])


if __name__=="__main__":
    unittest.main()
