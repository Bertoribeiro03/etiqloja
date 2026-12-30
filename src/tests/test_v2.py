"""Cenários da revisão V2. Todos os símbolos de teste são sintéticos."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
from test_expedicao import A,B,C,pagina,pdf,NF,ET,LS
from leitura import Item
from lote import processar
from impressao import montar,calibracao,distribuir,complementos,desenhar,verificar
from prova import Ajuste,MM,DPIS,raster,limites,conferir,Regiao,W,H


def lista(n):
    return [("Kit com 3 peças",f"Cor {i}, M",f"TESTE-{i:02d}",i+1) for i in range(n)]


class Revisao(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir=Path(temp.name)

    def entrada(self,registros,nome="arbitrario.pdf"):
        path=self.dir/nome
        with pdf.open() as d:
            for tipo,r,*opts in registros:
                pagina(d,tipo,r,**(opts[0] if opts else {}))
            d.save(path,deflate=True)
        return path

    def test_kit_explicito_comercial(self):
        for n,prefixo in enumerate(["Kit com","Pacote de","Conjunto","Kit c/"],2):
            item=Item(f"{prefixo} {n} unidades modelo 70","X9","42","2 cores",4)
            self.assertEqual(item.pecas,4*n)
        for nome in ["Bermuda 42","Produto 4 unidades","Kit modelo 12","Kit 3 ou 4 peças",
                     "Kit com 2 peças ou 5 unidades","Pacote com 2 peças + 1 brinde","Kit 3-5 peças"]:
            self.assertIsNone(Item(nome,"KIT-2","1","4",3).pecas,nome)
        for resposta in [0,-1,2.5,True]:
            with self.assertRaises(ValueError):
                _=Item("Produto","X","","",2,resposta).pecas

    def test_composicao_uma_resposta_por_variacao(self):
        caminho=self.entrada([(LS,r,{"itens":[("Caixa","Verde, G","XYZ",2)]}) for r in (A,B)]+
                             [(tipo,r) for tipo in (ET,NF) for r in (B,A)])
        perguntas=[]
        lote=processar([caminho],perguntar=lambda i:perguntas.append(i) or 3)
        self.assertEqual(len(perguntas),1)
        self.assertEqual(lote.totais,(2,0,4,12,0))
        outro=processar([caminho],perguntar=lambda i:None)
        self.assertEqual(outro.totais,(2,0,4,0,4))
        with pdf.open(stream=outro.dados,filetype="pdf") as doc:
            self.assertIn("Peças físicas não confirmadas",doc[0].get_text())

    def test_conflito_nao_propaga(self):
        caminho=self.entrada([(LS,A,{"itens":[("Camisa","Verde, G","ABC",1)]}),
                              (LS,B,{"itens":[("Camisa","Azul, G","ABC",1)]}),
                              (ET,B),(NF,A),(ET,A),(NF,B)])
        lote=processar([caminho])
        self.assertEqual(len(lote.retidos),2)
        respostas=iter((4,3))
        lote=processar([caminho],perguntar=lambda i:next(respostas),confirmar_conflito=lambda op:True)
        self.assertEqual(lote.totais,(2,0,2,7,0))

    def test_um_dois_quatro_cinco_dez_mais(self):
        for n in (1,2,4,5,10,14):
            with self.subTest(n=n):
                path=self.entrada([(LS,A,{"itens":lista(n)}),(NF,A),(ET,A)])
                lote=processar([path])
                self.assertFalse(lote.retidos,lote.retidos)
                self.assertEqual(lote.totais,(1,0,n*(n+1)//2,3*n*(n+1)//2,0))
                self.assertGreaterEqual(lote.provas[A][1],8)
                with pdf.open(stream=lote.dados,filetype="pdf") as d:
                    texto=" ".join(p.get_text() for p in d)
                    for i in range(n):
                        self.assertEqual(texto.count(f"TESTE-{i:02d}"),1)
                    if n>=4:
                        self.assertNotIn("TESTE-",d[0].get_text())
                        self.assertGreater(len(d),1)
                    for p in d:
                        self.assertIn(A,p.get_text())
                        conferir(p,[])

    def test_complementos_parcial_ordem_reimpressao(self):
        x=self.entrada([(NF,B),(ET,A),(LS,C),(LS,B,{"itens":lista(13)})],"falso.pdf")
        y=self.entrada([(ET,B),(NF,A),(LS,A)],"troca.pdf")
        lote=processar([x,y])
        self.assertTrue(lote.parcial)
        self.assertEqual(list(lote.validos),[B,A])
        self.assertEqual(list(lote.retidos),[C])
        self.assertGreater(len(lote.indices(B)),2)
        self.assertEqual(lote.indices(B),list(range(len(lote.indices(B)))))
        self.assertEqual(lote.indices(A)[0],len(lote.indices(B)))
        with pdf.open(lote.salvar(self.dir,B)) as d:
            self.assertEqual(len(d),len(lote.indices(B)))
            for i,p in enumerate(d):
                self.assertIn(B,p.get_text())
                self.assertIn("LOTE PARCIAL",p.get_text())
                if i:
                    self.assertIn(f"{i} / {len(d)-1}",p.get_text())
                    self.assertNotIn("DESTINATÁRIO",p.get_text())
        with self.assertRaises(ValueError):
            lote.selecionar(C)

    def test_nomes_longos_sem_perda(self):
        area=Ajuste().area+(1,1,-1,-1)
        itens=[Item("Modelo "+"característica "*130+var,f"LINHA-{var}","42","Sem estampa",4)
               for var in ("ECO","ECO-PLUS")]
        self.assertIsNone(distribuir(itens,pdf.Rect(0,0,190,99)))
        paginas=complementos(itens,area)
        self.assertGreater(len(paginas),1)
        with pdf.open() as d:
            for k,tab in enumerate(paginas):
                self.assertGreaterEqual(tab.fonte,8)
                desenhar(d.new_page(width=W,height=H),tab,area,A,itens,k+1,len(paginas))
            texto=" ".join(p.get_text() for p in d)
            self.assertEqual(texto.count("característica"),260)
            self.assertIn("ECO-PLUS",texto)
            self.assertIn("Unidades: 8",texto)

    def test_seguranca(self):
        path=self.dir/"anexo.pdf"
        with pdf.open() as doc:
            doc.new_page()
            doc.embfile_add("arquivo.txt",b"teste")
            doc.save(path)
        self.assertTrue(processar([path]).avulsos)
        with pdf.open() as doc:
            p=doc.new_page(width=2500,height=4000)
            p.insert_text((30,50),"Folha grande")
            doc.save(self.dir/"grande.pdf")
        self.assertTrue(processar([self.dir/"grande.pdf"]).avulsos)

    def test_ajustes_margens_e_cortes(self):
        for config in [(2.4,0,0),(7,0,0),(3,2.2,0),(3,0,-2.5)]:
            with self.assertRaises(ValueError):
                Ajuste(*config)
        for conf in (Ajuste(),Ajuste(3.5,.5,-.5),Ajuste(6,-2,2)):
            with pdf.open(stream=calibracao(conf),filetype="pdf") as d:
                for dpi in DPIS:
                    im=raster(d[0],dpi)
                    x,y,r,b=limites(im)
                    self.assertGreaterEqual(min(x,y,im.width-r,im.height-b),int(2.5*dpi/25.4)-1)
        with pdf.open() as d:
            p=d.new_page(width=H,height=W)
            p.draw_line((1,5),(40,40))
            with self.assertRaisesRegex(ValueError,"Corte"):
                conferir(p,[])

    def test_codigo_trocado_impede_liberacao(self):
        with pdf.open(stream=calibracao(Ajuste()),filetype="pdf") as d:
            with self.assertRaisesRegex(ValueError,"Falha de leitura"):
                conferir(d[0],[Regiao("Símbolo falso",pdf.Rect(25,25,140,100),"Code128",A)])


if __name__=="__main__":
    unittest.main()
