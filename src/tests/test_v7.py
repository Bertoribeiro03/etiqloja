import unittest
from unittest.mock import patch
from io import BytesIO
from PIL import Image
import test_expedicao as amostra
import test_monitor_mdk as monitor
from lote import processar
from leitura import TIPOS,ET,NF,LS
from montagem import Modelo
from impressao import previa
from plano import construir,conferir_plano,selecionar,Opcoes,pdf,MM
from estudio import obter_previa

class Folhas(unittest.TestCase):
    def test_retrato_e_plano(self):
        c=amostra.Testes()
        c.setUp()
        self.addCleanup(c.doCleanups)
        orig=c.criar("teste.pdf",*((tipo,amostra.A) for tipo in (ET,NF,LS)))
        l=processar([orig],modelo=Modelo(TIPOS,True))
        self.assertFalse(l.retidos)
        p=conferir_plano(construir(l,selecionar(l),Opcoes()))
        self.assertFalse(p.erros,p.erros)
        self.assertEqual([x.tipo for x in l.paginas],[ET,NF,"Lista 1/1"])
        self.assertEqual([len(x) for x in l.regioes],[3,1,0])
        with pdf.open(stream=p.exportar(),filetype="pdf") as saida:
            for i,folha in enumerate(saida):
                self.assertAlmostEqual(folha.rect.width/MM,100,places=3)
                self.assertAlmostEqual(folha.rect.height/MM,150,places=3)
                self.assertIn(amostra.A,folha.get_text())
                if i==2:continue
                self.assertEqual(folha.get_text("dict",flags=pdf.TEXTFLAGS_TEXT)["blocks"][0]["lines"][0]["dir"],(1,0))
                for data in [previa(l.dados,i,2,l.retrato(i)),obter_previa(p,i)]:
                    with Image.open(BytesIO(data)) as im:
                        self.assertLess(im.width,im.height)
                        self.assertGreater(im.convert("L").point(lambda x:255 if x<128 else 0).getbbox()[2],im.width*.84)

class Cartao(unittest.TestCase):
    def test_estavel_sem_interacao(self):
        c=monitor.Monitor()
        c.setUp()
        self.addCleanup(c.doCleanups)
        b=c.b
        c.ciclo()("fechada")
        self.assertTrue(c.c.j.privado.isHidden())
        self.assertIs(b.indicador.parent(),c.c.j.topo)
        self.assertEqual(b.indicador.objectName(),"sucesso")
        self.assertNotIn("USBPRINT",b.indicador.text())
        self.assertIn(b.hora,b.indicador.text())
        for _ in range(20):
            antes=b.indicador.text()
            fim=c.ciclo()
            self.assertEqual(antes,b.indicador.text())
            fim("fechada")
        c.ciclo()("aberta")
        self.assertEqual(b.indicador.objectName(),"erro")
        c.ciclo()("timeout")
        self.assertEqual(b.indicador.objectName(),"alerta")
        b.interromper()
        self.assertEqual(b.indicador.objectName(),"privado")
        c.p.trocar("Impressora de teste "*10)
        self.assertTrue(b.indicador.isHidden())
        self.assertFalse(c.c.j.privado.isHidden())
        self.assertIn(c.p.nome,c.c.j.privado.toolTip())


class Revisao701(unittest.TestCase):
    def test_fichas_e_filtros(self):
        from ajuda import Ajuda
        from catalogo import CATALOGO,EXTERNOS,ficha
        from PySide6.QtWidgets import QApplication
        qt=QApplication.instance() or QApplication([])
        ajuda=Ajuda()
        self.addCleanup(ajuda.close)
        self.assertTrue(set(CATALOGO).isdisjoint(EXTERNOS))
        for k in (*CATALOGO,*EXTERNOS):
            f=ficha(k)
            ajuda.abrir(k)
            self.assertEqual(ajuda.ids,[k])
            self.assertIn(f["titulo"],ajuda.titulo.text())
            self.assertIn(f["nivel"],ajuda.nivel.text())
            for campo in ("condicao","passos"):
                self.assertTrue(f[campo] and f[campo] in ajuda.corpo.text())
        ajuda.busca.clear()
        ajuda.categoria.setCurrentText("Instalador")
        self.assertEqual(len(ajuda.ids),5)
        ajuda.busca.setText("1618")
        self.assertEqual(ajuda.ids,["MSI 1618"])
        self.assertIn("Bloqueio",ficha("EL325")["rotulo"])
        self.assertEqual(ficha("EL213")["rotulo"],"Aviso")

    def test_versao_no_diagnostico(self):
        from diagnostico import versao_segura,planilha
        from central_windows import VERSAO
        from dados import Dados
        from tempfile import TemporaryDirectory
        from pathlib import Path
        self.assertEqual(VERSAO,"7.0.1")
        self.assertEqual(versao_segura("5.5"),"5.5")
        self.assertEqual(versao_segura("7.0.1 + texto"),"")
        with TemporaryDirectory() as tmp:
            db=Dados(Path(tmp))
            db.log("EL001")
            self.assertIn(";7.0.1;",planilha(db.diagnosticos()))

    def test_eixo_icone_e_colunas(self):
        from PySide6.QtCore import QPoint
        m=monitor.Monitor()
        m.setUp()
        self.addCleanup(m.doCleanups)
        j=m.c.j
        b=m.b.indicador
        chave=b.icon().cacheKey()
        self.assertTrue(chave)
        self.assertEqual(j.windowTitle(),"EtiqLoja 7.0.1 · Expedição")
        def medir(botao):
            for largura in (650,860,1140,1366,1920):
                j.resize(largura,720)
                m.c.qt.processEvents()
                centro=botao.mapTo(j,QPoint(0,0)).x()+botao.width()/2
                self.assertLessEqual(abs(centro-j.width()/2),1)
                ic,margem,x,a,b,r,nome,estado,hora,aviso=botao.colunas()
                medir=botao.fontMetrics().horizontalAdvance
                self.assertLessEqual(x+medir(nome),a)
                self.assertLessEqual(a+medir(estado),b)
                self.assertLessEqual(b+medir(hora),r)
                self.assertTrue(estado and nome)
                self.assertFalse(botao.grab().isNull())
        for tema,estado in (("claro","fechada"),("escuro","aberta"),("claro","timeout")):
            m.p.tematizar(tema)
            m.ciclo()(estado)
            self.assertEqual(b.icon().cacheKey(),chave)
            medir(b)
        m.p.trocar("Fila sintética muito extensa "*9)
        medir(j.privado)
        self.assertIn(m.p.nome,j.privado.accessibleName())
