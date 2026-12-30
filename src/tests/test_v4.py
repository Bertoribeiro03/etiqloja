"""RN-01 a RN-06. Entradas sintéticas, diretórios temporários e fila isolada."""
from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtWidgets import QApplication,QLabel
from PySide6.QtGui import QPalette,QColor
from app import Janela
from conferencia import Composicao
from dados import Dados
from embalagem import agrupar,admite_resumo,conferir_linhas,conferir_sequencia
from estudio import Estudio
from impressao import distribuir,complementos,validar_tabela,desenhar
from leitura import Item
from lote import processar
from montagem import Modelo
from plano import selecionar,conferir_plano,construir,Opcoes
from prova import MM,Ajuste,DPIS,raster,limites,W,H
from test_expedicao import pagina,pdf,A,B,C,ET,LS,NF
from test_v2 import lista
from test_v3 import IMP,DEV


class Embalagens(unittest.TestCase):
    def setUp(self):
        self.temp=Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("windows_print.iniciar",side_effect=AssertionError("Fila proibida")))
        self.enterContext(patch("plano.enviar_gdi",side_effect=AssertionError("Fila proibida")))

    def fontes(self,entradas,notas=None):
        envio=self.temp/"envio.pdf"
        fiscal=self.temp/"notas.pdf"
        with pdf.open() as d:
            for r,itens in entradas:
                pagina(d,ET,r)
                pagina(d,LS,r,itens=itens)
            d.save(envio)
        with pdf.open() as d:
            for r in (notas if notas is not None else reversed([r for r,_ in entradas])):
                pagina(d,NF,r)
            d.save(fiscal)
        return [envio,fiscal]

    def test_rn01_identidade_estrita_e_kit(self):
        item=Item("Kit com 2 peças","PRE-M","M","Preto",1)
        grupo=agrupar([item]*9)
        self.assertEqual(grupo,[replace(item,qtd=9)])
        self.assertEqual(grupo[0].pecas,18)
        for troca in [dict(tamanho="G"),dict(variacao="preto"),dict(nome="Kit com 3 peças"),
                      dict(confirmacao=4),dict(variacao="Preto fosco")]:
            with self.assertRaises(ValueError):
                agrupar([item,replace(item,**troca)])
        with self.assertRaises(ValueError):
            agrupar([replace(item,tamanho="")]*2)
        self.assertIsNone(replace(item,nome="Caixa de meias").pecas)

    def test_rn01_nove_unidades_uma_linha(self):
        entradas=self.fontes([(A,[("Kit com 2 peças","Preta, M","ABC",1)]*9)])
        l=processar(entradas)
        self.assertEqual(l.totais,(1,0,9,18,0))
        self.assertEqual(len(l.itens),1)
        self.assertEqual(len(l.paginas),1)

    def test_rn02_encaixe_e_descricao_extensa(self):
        area=Ajuste().area
        for n in [1,2]:
            itens=[Item("Camiseta",str(i),"G","Verde",1) for i in range(n)]
            self.assertTrue(admite_resumo(itens))
            self.assertIsNotNone(distribuir(itens,area,A))
            longos=[replace(i,nome="Manga curta com estampa "*20) for i in itens]
            self.assertIsNone(distribuir(longos,area,A))
            self.assertTrue(complementos(longos,area))
            with self.assertRaisesRegex(ValueError,"Altura insuficiente"):
                complementos(longos,pdf.Rect(0,0,area.width,93))

    def test_rn03_tres_variacoes_e_danfe(self):
        itens=[("Kit com 2 peças",cor+", M",f"REF-{j}",3)
               for j,cor in enumerate(("Preta","Amarela","Cinza"))]
        l=processar(self.fontes([(A,itens)]))
        self.assertEqual(l.totais,(1,0,9,18,0))
        self.assertEqual(len(l.paginas),2)
        self.assertFalse(admite_resumo(l.itens))
        self.assertIsNone(distribuir(l.itens,Ajuste().area,A))
        with pdf.open(stream=l.dados,filetype="pdf") as d:
            self.assertNotIn("REF-",d[0].get_text())
            self.assertIn("Lista: pág. 2/2",d[0].get_text())
            im=max(d[0].get_image_info(),key=lambda f:f["width"]*f["height"])
            caixa=pdf.Rect(im["bbox"])
            # Página retrato. O bloco fiscal acompanha o transporte sem giro isolado.
            self.assertAlmostEqual(caixa.x0/MM,2.5,places=3)
            self.assertAlmostEqual(caixa.height/MM,70.8,places=3)
            self.assertAlmostEqual(caixa.height/caixa.width,im["width"]/im["height"],places=4)
            self.assertLess(caixa.x1/MM,55)
            self.assertLess(caixa.y1,W/2)
            for _,var,sku,_ in itens:
                self.assertEqual(d[1].get_text().count(sku),1)
                self.assertIn(var.split(",")[0],d[1].get_text())
            self.assertIn("Peças físicas: 18",d[1].get_text())
        self.assertFalse(conferir_plano(construir(l,selecionar(l),Opcoes(),DEV)).erros)

    def test_rn04_quatorze_cabecalhos_e_margens(self):
        l=processar(self.fontes([(A,lista(14))]))
        self.assertGreaterEqual(l.complementares,2)
        with pdf.open(stream=l.dados,filetype="pdf") as d:
            textos=[]
            for j,p in enumerate(d):
                txt=p.get_text()
                self.assertIn(A,txt)
                if j:
                    self.assertIn(f"{j} / {len(d)-1}",txt)
                    self.assertIn("Unidades: 105",txt)
                    self.assertIn("Peças físicas: 315",txt)
                    self.assertIn("TESTE-",txt)
                    textos.append(txt)
                for dpi in DPIS:
                    im=raster(p,dpi)
                    x,y,r,b=limites(im)
                    self.assertGreaterEqual(min(x,y,im.width-r,im.height-b)*25.4/dpi,2.5)
            for i in range(14):
                self.assertEqual("".join(textos).count(f"TESTE-{i:02d}"),1)

    def test_rn05_lote_misto_fora_de_ordem(self):
        l=processar(self.fontes([(A,lista(3)),(B,lista(1)),(C,lista(14))]))
        self.assertEqual(list(l.validos),[A,B,C])
        self.assertEqual(l.indices(A),[0,1])
        self.assertEqual(l.indices(B),[2])
        self.assertEqual(l.indices(C),list(range(3,len(l.paginas))))
        with pdf.open(stream=l.dados,filetype="pdf") as d:
            for p,pg in zip(d,l.paginas,strict=True):
                self.assertEqual([r for r in (A,B,C) if r in p.get_text()],[pg.rastreio])
        with self.assertRaises(ValueError):
            conferir_sequencia(l.paginas[::-1],l.validos)
        self.assertEqual(selecionar(l,"Páginas","2").faltantes,(1,))
        self.assertEqual(selecionar(l,"Volumes","2,1").indices,(0,1,2))

    def test_rn06_ausencia_parcial_e_selo(self):
        l=processar(self.fontes([(A,lista(3)),(B,lista(2))],[A]))
        self.assertIn(B,l.retidos)
        self.assertEqual(l.totais,(1,1,6,18,0))
        with pdf.open(stream=l.dados,filetype="pdf") as d:
            for p in d:
                selo,=p.search_for("LOTE PARCIAL")
                self.assertFalse(any(selo.intersects(pdf.Rect(w[:4])) for w in p.get_text("words")
                                     if w[4] not in ("LOTE","PARCIAL")))
                self.assertNotIn(B,p.get_text())

    def test_rn06_detecta_perda_duplicacao_e_adulteracao(self):
        itens=[Item("Kit com 2 peças",f"ABC-{i}","M","Preta",i+1) for i in range(3)]
        area=Ajuste().area+(1,1,-1,-1)
        tab=complementos(itens,area)[0]
        for linhas in (tab.linhas[1:],tab.linhas*2,tab.linhas[::-1]):
            with self.assertRaises(ValueError):
                conferir_linhas(itens,[replace(tab,linhas=linhas)])
        with pdf.open() as d:
            p=d.new_page(width=W,height=H)
            desenhar(p,tab,area,A,itens,1,1)
            validar_tabela(p,tab,itens,A,True)
            p.add_redact_annot(p.search_for("ABC-1")[0])
            p.apply_redactions()
            with self.assertRaises(ValueError):
                validar_tabela(p,tab,itens,A,True)

    def test_rn06_selecao_fila_ficticia_e_pdf(self):
        app=QApplication.instance() or QApplication([])
        j=Janela(Dados(self.temp))
        self.addCleanup(j.close)
        j.lote=processar(self.fontes([(A,lista(3)),(B,lista(1))]))
        j.atualizar()
        jobs=[]
        def aguardar():
            limite=time.monotonic()+35
            while e.sujo or e.worker or e.fila:
                app.processEvents()
                time.sleep(.02)
                self.assertLess(time.monotonic(),limite)
        with patch("estudio.consultar_area",return_value=DEV):
            e=Estudio(j,impressoras=[IMP],backend=lambda a,d,imgs:jobs.append([im.size for im in imgs]))
            self.addCleanup(e.reject)
            e.show()
            e.modo.setCurrentText("Volumes")
            e.entrada.setText("1")
            e.copias.setValue(2)
            aguardar()
            self.assertEqual(e.plano.folhas,4)
            self.assertFalse(e.frente.isEnabled())
            e.prox.click()
            self.assertEqual(e.indice,1)
            with patch("estudio.perguntar",return_value=True):
                e.pdf.click()
            with pdf.open(j.saida) as d:
                self.assertEqual(len(d),4)
                self.assertEqual(["TESTE-00" in p.get_text() for p in d],[False,True]*2)
            with patch("estudio.perguntar",return_value=False):
                e.enviar.click()
            self.assertFalse(jobs)
            e.reabilitar()
            with patch("estudio.perguntar",return_value=True):
                e.enviar.click()
                e.enviar.click()
                aguardar()
            self.assertEqual(jobs,[[DEV.pixels]*4])
            self.assertEqual([r[2] for r in j.dados.listar()],["Enviado à fila","Cancelado","PDF gerado"])

    def test_rn01_dialogo_composicao_contraste(self):
        app=QApplication.instance() or QApplication([])
        antiga=app.palette()
        self.addCleanup(app.setPalette,antiga)
        escura=QPalette(antiga)
        escura.setColor(QPalette.Window,QColor("#1E1E1E"))
        app.setPalette(escura)
        j=Janela(Dados(self.temp))
        self.addCleanup(j.close)
        d=Composicao(j,Item("Pacote","DEMO","M","Cinza",2))
        self.addCleanup(d.reject)
        d.show()
        app.processEvents()
        self.assertEqual(d.palette().window().color().name(),"#ffffff")
        for label in d.findChildren(QLabel):
            self.assertEqual(label.palette().windowText().color().name(),"#1b2b43")
        self.assertFalse(d.ok.isEnabled())
        d.valor.setValue(3)
        self.assertTrue(d.ok.isEnabled())
