"""Fluxo Qt automatizado, sem abrir diálogos do sistema nem usar a impressora."""
import os
import time
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtTest import QTest
from PySide6.QtGui import QFontDatabase
from app import QApplication,Janela,QFileDialog,Qt
from dados import Dados
from test_expedicao import pagina, pdf, A,B, NF,ET,LS


class Interface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        for nome in ("segoeui","segoeuib","seguisb"):
            QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{nome}.ttf")

    def aguardar(self,j):
        limite=time.monotonic()+30
        while j.trabalho is not None:
            self.app.processEvents()
            time.sleep(.02)
            self.assertLess(time.monotonic(),limite)
        QTest.qWait(130)

    def test_selecao_geracao_zoom_e_limpeza(self):
        with TemporaryDirectory() as temp:
            raiz=Path(temp)
            arquivos=[raiz/"a.pdf",raiz/"b.pdf"]
            for caminho,tipos in zip(arquivos,[(NF,),(ET,LS)]):
                with pdf.open() as d:
                    for tipo in tipos:
                        for r in ([A,B] if tipo==ET else [B,A]):
                            pagina(d,tipo,r)
                    d.save(caminho,deflate=True)
            j=Janela(Dados(raiz))
            j.destino=raiz
            j.show()
            with patch.object(QFileDialog,"getOpenFileNames",return_value=(list(map(str,arquivos)),"")):
                QTest.mouseClick(j.adicionar,Qt.LeftButton)
            self.aguardar(j)
            self.assertIsNone(j.saida)
            with patch("app.confirmar",return_value=False):
                QTest.mouseClick(j.gerar,Qt.LeftButton)
            self.assertIsNone(j.saida)
            with patch("app.confirmar",return_value=True):
                QTest.mouseClick(j.gerar,Qt.LeftButton)
            saida=j.saida
            self.assertTrue(saida and saida.is_file(),j.lote.retidos)
            self.assertEqual(j.lote.totais,(2,0,10,24,0))
            QTest.mouseClick(j.prox,Qt.LeftButton)
            self.assertEqual(j.indice,1)
            QTest.mouseClick(j.mais,Qt.LeftButton)
            self.assertGreater(j.zoom,1)
            QTest.mouseClick(j.fit,Qt.LeftButton)
            self.assertEqual(j.zoom,1)
            j.resize(690,650)
            self.aguardar(j)
            self.assertTrue(j.compacto)
            self.assertFalse(j.papel.pixmap().isNull())
            QTest.mouseClick(j.limpar,Qt.LeftButton)
            self.assertFalse(j.caminhos)
            self.assertFalse(j.abrir.isEnabled())
            self.assertTrue(saida.exists() and all(p.exists() for p in arquivos))
            j.close()
