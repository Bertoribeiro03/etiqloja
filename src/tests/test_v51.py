"""Identidade visual V5.1. Somente banco temporário, sem fila."""
import os
os.environ["QT_QPA_PLATFORM"]="offscreen"
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PySide6.QtCore import QSize,QTimer,Qt
from PySide6.QtGui import QColor,QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QAbstractButton,QToolTip
import app,marca
from boas_vindas import BoasVindas
from dados import Dados
from central_windows import VERSAO
from test_confirmacao import luminancia


class Identidade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt=QApplication.instance() or QApplication([])
        for f in ("segoeui","seguisb","segoeuib"):
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/"+f+".ttf")

    def setUp(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.dados=Dados(tmp)
        for n in ("sonda.Sonda.iniciar","windows_print.iniciar","plano.enviar_gdi","app.Janela.incluir"):
            mock=self.enterContext(patch(n,side_effect=AssertionError("Sem operação automática")))
            self.addCleanup(mock.assert_not_called)
        self.addCleanup(QToolTip.hideText)

    def exibir(self,w):
        self.addCleanup(w.close)
        w.show()
        self.qt.processEvents()
        return w

    def test_artes_intactas_e_ico(self):
        assinaturas={
          "logo":"914fb337e0ed855f86418d4bed8435e42477da1688e86f47f64bb5725c8776b5",
          "banner":"284eb26d92208e90a9e77eae90d96f6a4216a298d43145502aee6e4614ded52a",
          "icone":"11eb37141208f5c77ae39d98a7d7b09c54897c907a376f492a0433f7d0a99f80",
          "windows":"e30519a8780f2e6ac6402fa0297a1a694fbbd9a3d8679c57db455d83b61db805"}
        for k,dig in assinaturas.items():
            self.assertEqual(hashlib.sha256(marca.caminho(k).read_bytes()).hexdigest(),dig)
        self.assertEqual(marca.imagem("banner").size(),QSize(1672,941))
        self.assertEqual(marca.imagem("logo").size(),QSize(2048,2048))
        ic=marca.icone_aplicativo()
        for n in (16,24,32,48,64,128,256,512):
            self.assertIn(QSize(n,n),ic.availableSizes())
            self.assertEqual(ic.pixmap(QSize(n,n),1.).size(),QSize(n,n))

    def test_fallback_sem_recursos(self):
        with patch.object(marca,"PASTA",Path(self.dados.base)/"nao_existe"):
            b=self.exibir(BoasVindas(self.dados))
            self.assertTrue(b.jornada.arte.isNull())
            self.assertEqual(b.titulo.text(),marca.SLOGAN)
            self.assertTrue(b.iniciar.isEnabled())
            b.close()
            j=self.exibir(app.Janela(self.dados))
            self.assertEqual(j.painel.logo.text(),"EL")
            self.assertIn(VERSAO,j.painel.preferencias.versao.text())

    def test_disposicao_textos_teclado_e_cancelamento(self):
        for tema in ("claro","escuro"):
            self.dados.definir("tema",tema)
            b=self.exibir(BoasVindas(self.dados))
            self.assertEqual(self.qt.property("tema"),tema)
            self.assertEqual(b.descricao.text(),marca.DESCRICAO)
            self.assertTrue(b.iniciar.hasFocus())
            for w,h in ((490,420),(650,580),(900,610),(1366,768),(1920,1080)):
                b.resize(w,h)
                self.qt.processEvents()
                self.assertTrue(b.rect().contains(b.cartao.geometry()))
                self.assertGreaterEqual(b.descricao.height(),b.descricao.heightForWidth(b.descricao.width()))
                self.assertTrue(b.conteudo.rect().contains(b.pular.geometry()))
                self.assertGreater(b.jornada.height(),85)
                self.assertLess(b.descricao.geometry().bottom(),b.iniciar.y())
            QTest.keyClick(b.iniciar,Qt.Key_Tab)
            self.assertTrue(b.pular.hasFocus())
            QTest.keyClick(b.pular,Qt.Key_Space)
            self.assertTrue(b.pular.isChecked())
            QTest.keyClick(b.pular,Qt.Key_Escape)
            self.assertFalse(b.isVisible())
            self.assertFalse(self.dados.obter("pular_boas_vindas",False))

    def test_entrada_perfil_e_reversao(self):
        def entrar():
            b=self.qt.activeModalWidget()
            b.pular.click()
            QTest.keyClick(b.iniciar,Qt.Key_Return)
        QTimer.singleShot(30,entrar)
        j=app.abrir(self.qt,self.dados)
        self.addCleanup(j.close)
        self.assertFalse(j.caminhos)
        self.assertEqual(j.painel.paginas.currentIndex(),5)
        j.close()
        novo=Dados(self.dados.base)
        self.assertIs(novo.obter("pular_boas_vindas"),True)
        with patch("boas_vindas.BoasVindas",side_effect=AssertionError("Não reabrir")):
            k=app.abrir(self.qt,novo)
        k.painel.ir(7)
        k.painel.preferencias.pular.click()
        k.close()
        QTimer.singleShot(20,lambda:self.qt.activeModalWidget().reject())
        self.assertIsNone(app.abrir(self.qt,Dados(novo.base)))

    def test_sobre_avatar_tema_e_restauracao(self):
        j=self.exibir(app.Janela(self.dados))
        p=j.painel
        p.sobre()
        self.qt.processEvents()
        self.assertEqual(p.paginas.count(),8)
        conf=p.preferencias
        self.assertEqual(conf.slogan.text(),marca.SLOGAN)
        self.assertEqual(conf.descricao.text(),marca.DESCRICAO)
        self.assertIn(VERSAO,conf.versao.text())
        self.assertEqual(conf.atual,"perfil")
        for tema in ("escuro","claro"):
            p.tematizar(tema)
            for k in ("gato","urso","coelho"):
                bot=conf.opcoes[k]
                bot.setFocus()
                QTest.keyClick(bot,Qt.Key_Space)
                self.assertTrue(bot.isChecked())
                self.assertEqual(p.avatar.property("desenho"),k)
                self.assertEqual(sum(b.isChecked() for b in conf.opcoes.values()),1)
                self.assertFalse(p.avatar.icon().isNull())
        j.close()
        k=self.exibir(app.Janela(Dados(self.dados.base)))
        self.assertEqual(k.painel.preferencias.atual,"coelho")
        k.painel.preferencias.opcoes["perfil"].click()
        self.assertEqual(self.dados.obter("avatar"),"perfil")

    def test_preferencias_invalidas_ou_sem_escrita(self):
        self.dados.definir("avatar",["invalido"])
        self.dados.definir("pular_boas_vindas","true")
        with patch.object(self.dados,"definir",side_effect=PermissionError):
            b=self.exibir(BoasVindas(self.dados))
            b.pular.click()
            b.iniciar.click()
            self.assertTrue(b.falha)
            j=self.exibir(app.Janela(self.dados))
            conf=j.painel.preferencias
            conf.opcoes["gato"].click()
            conf.pular.click()
            self.assertTrue(conf.opcoes["perfil"].isChecked())
            self.assertFalse(conf.pular.isChecked())
            self.assertIn("EL401",conf.retorno.text())

    def test_mouse_foco_e_travas(self):
        j=self.exibir(app.Janela(self.dados))
        p=j.painel
        b=p.inicio.imprimir_btn
        self.assertFalse(b.isEnabled())
        self.assertIn("liberado",b.toolTip())
        self.assertEqual(b.cursor().shape(),Qt.ArrowCursor)
        self.assertTrue(p.logo.toolTip())
        self.assertEqual(p.logo.cursor().shape(),Qt.PointingHandCursor)
        QTest.mouseMove(p.logo,p.logo.rect().center())
        self.assertFalse(p.recolhido)
        QTest.mouseClick(p.logo,Qt.LeftButton)
        self.assertTrue(p.recolhido)
        self.assertEqual(p.lateral.width(),62)
        p.luz.setFocus(Qt.TabFocusReason)
        self.qt.processEvents()
        self.assertTrue(p.luz.hasFocus())
        self.assertTrue(p.luz.toolTip())
        self.assertFalse(j.caminhos)
        self.assertFalse(j.trabalho)
        self.assertFalse(self.dados.listar())

    def test_contraste_da_marca(self):
        for a,b in [("#0B4A55","#ffffff"),("#385b5c","#ffffff"),("#eaf7f5","#173b42"),
                    ("#c4e4e2","#173b42"),("#14b8a6","#08292e"),("#106471","#ffffff"),
                    ("#0f9f92","#08292e")]:
            x,y=sorted(luminancia(QColor(t)) for t in (a,b))
            self.assertGreaterEqual((y+.05)/(x+.05),4.5)

