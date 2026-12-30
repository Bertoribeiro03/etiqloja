"""Ajustes da V3. Só documentos e códigos fictícios, sem fila de impressão."""
import os
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"]="offscreen"
from PIL import Image,ImageDraw,ImageFilter
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from app import Janela
from dados import Dados
from estudio import Estudio
from impressao import area_transporte,encaixar_par,inserir_fiscal
from lote import processar
from montagem import Modelo
from plano import Opcoes,conferir_plano,construir,selecionar
from prova import Ajuste,MM,W,H,DPIS,ampliar_linear,cabecalho_jt,comparar,limites
from test_expedicao import pdf,pagina,A,B,NF,ET,LS,codigo,png
from test_v2 import lista


class AjusteFino(unittest.TestCase):
    def setUp(self):
        self.pasta=Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("windows_print.iniciar",side_effect=AssertionError("Sem fila")))
        self.area=Ajuste().area
        self.et=SimpleNamespace(duplicado_horizontal=True,rastreio=A,chave="7"*29+A)

    def test_fiscal_branco_verificado_tinta_alinhada_e_pixels_preservados(self):
        im=Image.new("L",(1046,832),255)
        ImageDraw.Draw(im).rectangle((23,4,1022,827),outline=0)
        et=area_transporte(self.area,self.et)
        ret,tab=encaixar_par(self.area,et,im,70.8*MM)
        self.assertGreater(et.width,self.area.width/2)
        self.assertGreater(ret.width,70.8*MM)
        self.assertAlmostEqual(ret.width/ret.height,1046/832)
        self.assertGreaterEqual(tab.x0-et.x1,2.5*MM)
        self.assertAlmostEqual(tab.x0,ret.x0+23*ret.width/1046)
        self.assertAlmostEqual(tab.x1,ret.x1-23*ret.width/1046)
        with pdf.open() as doc,patch("impressao.fiscal",return_value=[]):
            p=doc.new_page(width=W,height=H)
            inserir_fiscal(p,SimpleNamespace(imagem=png(im)),ret,self.area)
            xref=p.get_image_info(xrefs=True)[0]["xref"]
            self.assertEqual(pdf.Pixmap(doc,xref).pil_image().convert("L").tobytes(),im.tobytes())
            for dpi in DPIS:
                img=p.get_pixmap(dpi=dpi,colorspace=pdf.csGRAY).pil_image()
                x,y,r,b=limites(img)
                self.assertLessEqual(abs(r-tab.x1*dpi/72),2)
                self.assertLessEqual(abs(x-tab.x0*dpi/72),2)
                self.assertGreaterEqual(min(x,y,img.width-r,img.height-b)*25.4/dpi,2.5)
        im.putpixel((1044,502),254)
        sem_corte,_=encaixar_par(self.area,et,im,70.8*MM)
        self.assertLessEqual(sem_corte.x1,self.area.x1)

    def test_linear_proporcional_sem_invadir_qr_ou_campos(self):
        with pdf.open() as doc:
            a=doc.new_page(width=298,height=420)
            a.draw_rect((24.61,272.03,157.75,298.25),color=None,fill=(0,))
            fonte,novo=ampliar_linear(a)
            self.assertAlmostEqual(fonte.width/fonte.height,novo.width/novo.height)
            self.assertGreater(novo.width,fonte.width*1.05)
            self.assertGreater(164.5-novo.x1,12)
            self.assertGreater(novo.x0,8)
            self.assertLess(novo.y1,300)
            a.insert_text((26,255),"Campo adicional",fontsize=7)
            self.assertIsNone(ampliar_linear(a))

    def test_cabecalho_exato_e_faixa_desconhecida_intacta(self):
        for titulo in ("DESTINATÁRIO","OUTRO TÍTULO"):
            with pdf.open() as doc:
                a=doc.new_page(width=298,height=420)
                s=a.new_shape()
                s.draw_polyline([(21.90,99.48),(111.88,99.48),(111.88,116.87),(21.90,116.87),(21.90,99.48)])
                s.finish(fill=(0,),color=None,closePath=False)
                s.commit()
                a.insert_text((30,111),titulo,fontsize=9,color=(1,))
                self.assertEqual(bool(cabecalho_jt(a)),titulo=="DESTINATÁRIO")
                a.insert_text((98,110),"X",fontsize=7)
                self.assertIsNone(cabecalho_jt(a))

    def test_arte_linear_ficticia_legivel_sob_ganho_adicional(self):
        im=codigo(A)
        for dpi in DPIS:
            imagem=im.resize((round(45*dpi/25.4),round(9*dpi/25.4)),Image.Resampling.LANCZOS)
            for dx,dy in ((.32,-.25),(-.25,.32),(.5,0),(0,.5)):
                desloc=imagem.transform(imagem.size,Image.Transform.AFFINE,(1,0,dx,0,1,dy),
                                        resample=Image.Resampling.BILINEAR,fillcolor=255)
                forte=desloc.filter(ImageFilter.GaussianBlur(.42*dpi/203)).point(lambda v:255 if v>=160 else 0)
                self.assertTrue(comparar(forte,"Code128",A))
                self.assertFalse(comparar(forte,"Code128",B))

    def test_parcial_lista_multipla_e_selecao_completa(self):
        path=self.pasta/"sintetico.pdf"
        with pdf.open() as d:
            for t in (NF,ET,LS):
                pagina(d,t,A,itens=lista(14))
            pagina(d,LS,B)
            d.save(path)
        for modelo in (Modelo(),Modelo((ET,LS))):
            l=processar([path],modelo=modelo)
            self.assertTrue(l.parcial)
            self.assertEqual(list(l.validos),[A])
            self.assertGreater(l.complementares,1)
            sel=selecionar(l,"Volumes","1")
            self.assertEqual(sel.indices,tuple(range(len(l.paginas))))
            self.assertEqual(sel.principais,1)
            p=conferir_plano(construir(l,sel,Opcoes()))
            self.assertFalse(p.erros,p.erros)
            with pdf.open(stream=p.exportar(),filetype="pdf") as d:
                textos=[q.get_text() for q in d]
                self.assertTrue(all("LOTE PARCIAL" in t for t in textos))
                self.assertTrue(all(B not in t for t in textos))
                for i in range(14):
                    self.assertNotIn(f"TESTE-{i:02d}",textos[0])
                    self.assertEqual("".join(textos[1:]).count(f"TESTE-{i:02d}"),1)

    def test_menu_contraste_normal_e_selecionado(self):
        app=QApplication.instance() or QApplication([])
        j=Janela(Dados(self.pasta))
        self.addCleanup(j.close)
        e=Estudio(j,impressoras=[])
        self.addCleanup(e.reject)
        e.show()
        e.modo.showPopup()
        QTest.qWait(80)
        view=e.modo.view()
        self.assertEqual([e.modo.itemText(i) for i in range(4)],["Todas","Atual","Páginas","Volumes"])
        p=view.palette()
        self.assertEqual([cor.color().name() for cor in (p.text(),p.base(),p.highlightedText(),p.highlight())],
                         ["#1b2b43","#ffffff","#ffffff","#075e56"])
        e.modo.hidePopup()
