"""Contraste da confirmação e saída em PDF quando o driver recusa os eixos."""
import os
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor,QPalette
from PySide6.QtWidgets import QApplication,QLabel,QMessageBox
from app import Janela
from dados import Dados
from estudio import Estudio
from windows_print import Impressora


def luminancia(cor):
    def linear(v):
        return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
    return sum(k*linear(v) for k,v in zip((.2126,.7152,.0722),cor.getRgbF()))


class Confirmacao(unittest.TestCase):
    def setUp(self):
        self.app=QApplication.instance() or QApplication([])
        pasta=self.enterContext(TemporaryDirectory())
        self.dados=Dados(Path(pasta))
        self.enterContext(patch("windows_print.iniciar",side_effect=AssertionError("Fila proibida")))
        self.enterContext(patch("plano.enviar_gdi",side_effect=AssertionError("Fila proibida")))
        self.janela=Janela(self.dados)
        self.addCleanup(self.janela.close)
        self.imp=Impressora("Térmica simulada",True,termica=True)

    def abrir(self):
        e=Estudio(self.janela,teste=True,impressoras=[self.imp])
        self.addCleanup(e.reject)
        e.show()
        limite=time.monotonic()+20
        while e.worker or e.fila or e.sujo:
            self.app.processEvents()
            time.sleep(.015)
            self.assertLess(time.monotonic(),limite)
        return e

    def test_driver_incompativel_mantem_so_pdf(self):
        with patch("estudio.consultar_area",side_effect=ValueError("Orientação incompatível.")):
            e=self.abrir()
        self.assertFalse(e.enviar.isEnabled())
        self.assertTrue(e.pdf.isEnabled())
        self.assertIn("Apenas PDF",e.msg.text())
        with patch("estudio.perguntar",return_value=True):
            e.pdf.click()
        self.assertEqual(len(list((self.dados.base/"Calibracao").glob("*.pdf"))),1)
        self.assertEqual([r[2] for r in self.dados.listar()],["PDF gerado"])

    def test_confirmacao_em_tema_escuro_com_voltar_padrao(self):
        from windows_print import Dispositivo
        dev=Dispositivo((203,203),(799,1199),(0,0,0,0),(0,0),(99.97,150.02))
        antiga=self.app.palette()
        self.addCleanup(self.app.setPalette,antiga)
        escura=QPalette(antiga)
        escura.setColor(QPalette.Window,QColor("#1E1E1E"))
        self.app.setPalette(escura)
        with patch("estudio.consultar_area",return_value=dev):
            e=self.abrir()
        self.assertTrue(e.enviar.isEnabled())
        resultados=[]
        def examinar():
            msg=self.app.activeModalWidget()
            if not isinstance(msg,QMessageBox):
                return
            try:
                for label in msg.findChildren(QLabel):
                    if "Leitura física" in label.text():
                        pal=label.palette()
                        a,b=sorted((luminancia(pal.windowText().color()),luminancia(pal.window().color())))
                        resultados.append(((b+.05)/(a+.05),msg.defaultButton().text(),label.text()))
            finally:
                msg.reject()
        QTimer.singleShot(100,examinar)
        e.enviar.click()
        self.assertEqual(len(resultados),1)
        contraste,padrao,texto=resultados[0]
        self.assertGreaterEqual(contraste,4.5)
        self.assertEqual(padrao,"Voltar")
        self.assertIn("Leitura física pendente",texto)
        self.assertIn("espelhada",texto)
        self.assertEqual([r[2] for r in self.dados.listar()],["Cancelado"])
