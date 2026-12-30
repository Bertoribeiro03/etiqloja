"""Leitura offline sem perfil real, navegador, clipboard do sistema ou envio."""
import os
os.environ["QT_QPA_PLATFORM"]="offscreen"
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QPushButton
from app import Janela
from dados import Dados
import juridico as j


class Publicacoes(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt=QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp=Path(self.enterContext(TemporaryDirectory()))
        for n in ("socket.socket.connect","sonda.Sonda.iniciar","plano.enviar_gdi",
                  "windows_print.iniciar","PySide6.QtGui.QDesktopServices.openUrl"):
            m=self.enterContext(patch(n,side_effect=AssertionError(n)))
            self.addCleanup(m.assert_not_called)

    def tela(self,secao=2):
        d=j.Leitor(None,j.SECOES[secao])
        self.addCleanup(d.close)
        d.show()
        self.qt.processEvents()
        return d

    def test_integrais(self):
        self.assertEqual(len(j.ACERVO),26)
        for i,t in enumerate(j.SECOES):
            d=self.tela(i)
            self.assertTrue(d.corpo.isReadOnly())
            self.assertEqual(d.aviso.text(),"EtiqLoja "+j.VERSAO)
            self.assertIn(j.CONTATO,d.corpo.toPlainText())
            import re
            esperado = re.sub(r"^#{1,2} ", "", j.ler(t), flags=re.MULTILINE).replace("**","")
            self.assertEqual(d.corpo.toPlainText(),esperado.replace("\r\n","\n"))
            d.original.click()
            for k in range(d.lista.count()):
                d.lista.setCurrentIndex(k)
                atual=d.lista.currentText()
                self.assertEqual(d.corpo.toPlainText(),j.ler(atual).replace("\r\n","\n").replace("\r","\n"))
                self.assertNotIn("Ferramentas",j.ACERVO[atual][0])
                if "Commercial.txt" in j.ACERVO[atual][0]:
                    self.assertIn("não adquirida",d.detalhe.text())
        self.assertEqual(len([p for p in (j.BASE/"assets/juridico").rglob("*") if p.is_file()]),26)

    def test_busca_creditos_e_avisos(self):
        d=self.tela()
        d.busca.setText("licença")
        QTest.keyClick(d.busca,Qt.Key_Return)
        self.assertEqual(d.corpo.textCursor().selectedText().lower(),"licença")
        d.lista.setCurrentIndex(d.lista.count()-1)
        self.assertFalse(d.busca.text())
        d.busca.setText("GNU")
        d.proximo.click()
        self.assertEqual(d.corpo.textCursor().selectedText(),"GNU")
        d.busca.setText("___inexistente___")
        d.proximo.click()
        self.assertIn("Nenhuma",d.retorno.text())

    def test_contato(self):
        d=self.tela()
        with patch.object(j,"QApplication") as app:
            app.clipboard.return_value.text.return_value=j.CONTATO
            d.copiar.click()
            app.clipboard.return_value.setText.assert_called_once_with("etiqloja@gmail.com")
            self.assertIn("copiado",d.retorno.text())

    def test_ausente_corrompido_recuperacao(self):
        d=self.tela()
        with patch.object(j,"BASE",self.tmp):
            d.lista.setCurrentIndex(1)
            self.assertIn("indisponível",d.retorno.text())
            destino=self.tmp/"assets/juridico"/j.ACERVO[d.lista.currentText()][0]
            destino.parent.mkdir(parents=True)
            destino.write_bytes(b"alterado")
            d.abrir(d.lista.currentText())
            self.assertFalse(d.corpo.toPlainText())
            self.assertFalse(d.busca.isEnabled())
        d.lista.setCurrentIndex(0)
        self.assertTrue(d.busca.isEnabled())

    def test_sem_travessia(self):
        for n in ("../dados.py","C:/Windows/win.ini",r"..\outro","file:///arquivo","https://exemplo.invalid"):
            with self.assertRaises(ValueError):j.ler(n)
        alvo=self.tmp/"assets/juridico"/j.ACERVO[j.SECOES[0]][0]
        alvo.parent.mkdir(parents=True)
        externo=self.tmp/"fora"
        externo.write_text("restrito")
        alvo.hardlink_to(externo)
        with patch.object(j,"BASE",self.tmp),patch.object(Path,"read_bytes",side_effect=AssertionError):
            with self.assertRaises(ValueError):j.ler(j.SECOES[0])

    def test_sobre_temas_retorno(self):
        w=Janela(Dados(self.tmp))
        self.addCleanup(w.close)
        w.show()
        for tema in ("claro","escuro"):
            w.painel.tematizar(tema)
            w.painel.sobre()
            self.qt.processEvents()
            botoes=w.painel.preferencias.sobre.findChildren(QPushButton)
            for titulo in j.SECOES:
                visto=[]
                def fechar():
                    d=self.qt.activeModalWidget()
                    visto.append(d.lista.currentText())
                    QTest.keyClick(d,Qt.Key_Escape)
                QTimer.singleShot(35,fechar)
                next(b for b in botoes if b.text()==titulo).click()
                self.assertEqual(visto,[titulo])
                self.assertEqual(w.painel.paginas.currentIndex(),7)
