import time
from unittest import TestCase
from unittest.mock import patch
from PySide6.QtCore import QTimer,Qt
from PySide6.QtTest import QTest
import test_monitor_mdk as monitor
import test_v5 as ui
import mdk

class Revisao(TestCase):
    def test_reserva_durante_consulta_final(self):
        c=monitor.Envio()
        self.addCleanup(c.doCleanups)
        c.setUp()
        def iniciar(opcoes):
            if not c.e.ultima_consulta:QTimer.singleShot(0,lambda:c.e.consultada(c.r))
        with patch.object(c.e.sonda,"iniciar",side_effect=iniciar):
            c.c.revisar(lambda d:d.confirmar.click())
        self.assertTrue(c.e.ultima_consulta)
        c.b.proxima=c.b.agendada=0
        c.b.rever=time.monotonic()+60
        c.b.verificar()
        iniciou=c.b.pendente
        c.e.consultada(c.r)
        print("automatico",iniciou,"invalidacao",c.e.snapshot is None,flush=True)
        self.assertFalse(c.c.jobs)
        if iniciou:
            c.b.canal.iniciar.call_args.args[-1]("fechada")
            c.c.aguardar(lambda:c.e.worker or c.e.sujo)
        else:
            self.assertTrue(c.b.pendente)
            c.b.canal.iniciar.call_args.args[-1]("aberta")
            c.c.aguardar(lambda:c.e.worker or c.e.sujo)
        self.assertFalse(c.c.jobs)
        self.assertFalse(iniciou)
        self.assertFalse(c.b.barreira)

    def test_dimensoes(self):
        c=ui.Interface()
        self.addCleanup(c.doCleanups)
        c.setUp()
        c.abrir()
        def conferir(d):
            for w,h in [(640,400),(800,450),(1024,540),(1280,720),(1900,970)]:
                c.p.tematizar("escuro" if w in (640,1024) else "claro")
                d.resize(w,h)
                c.app.processEvents()
                print("janela",w,h,d.width(),d.height(),d.minimumSizeHint().toTuple(),d.confirmar.geometry().getRect())
                self.assertLessEqual(d.height(),h)
                self.assertLessEqual(d.width(),w)
                for x in d.caixas:
                    x.setFocus(Qt.TabFocusReason)
                    c.app.processEvents()
                    self.assertTrue(d.sc.viewport().rect().intersects(x.visibleRegion().boundingRect().translated(x.mapTo(d.sc.viewport(),x.rect().topLeft()))))
                    d.compor.setFocus()
                for b in [d.compor,d.voltar,d.confirmar]:
                    self.assertTrue(d.rect().contains(b.geometry()))
                    self.assertTrue(b.isVisible())
                    self.assertGreaterEqual(b.width(),b.minimumSizeHint().width())
            d.reject()
        c.revisar(conferir)

import test_v55 as real
import test_v54 as base

class Recuperacao(TestCase):
    def setUp(self):
        self.c=real.MonitorRealIsolado()
        self.addCleanup(self.c.doCleanups)
        self.c.setUp()
        self.b=self.c.b
        self.b.rever=time.monotonic()+30

    def test_inatividade_e_retorno_apos_timeout_do_processo(self):
        b=self.b
        self.c.ler("fechada")
        b.agendada=0
        b.verificar()
        self.assertIn("Consulta em andamento",b.resultado.text())
        self.assertTrue(b.pendente)
        self.assertIn("Tampa fechada observada",b.indicador.text())
        b.canal.resultado={}
        self.c.iniciar.call_args.args[-1]("timeout")
        self.assertTrue(b.bloqueio())
        self.assertIn("indisponível",b.indicador.accessibleName())
        self.assertGreater(b.retomar_em-time.monotonic(),9)
        b.agendada=0
        b.verificar()
        self.assertFalse(b.pendente)
        b.retomar_em=time.monotonic()-1
        with patch.object(b.painel,"atualizar") as sondar:
            b.verificar()
            sondar.assert_called_once()
        self.assertFalse(b.pendente)
        b.receber(base.exemplo(quantidade=1))
        b.verificar()
        self.assertFalse(b.pendente)
        b.receber(base.exemplo())
        self.c.ler("fechada")
        self.assertTrue(b.bloqueio())
        self.c.ler("fechada")
        self.assertFalse(b.bloqueio())

    def test_manual_persiste_apos_reconexao(self):
        b=self.b
        self.c.ler("fechada")
        b.interromper()
        b.receber(base.exemplo(mdk_id="",mdk_erro="desconectado"))
        b.receber(base.exemplo())
        b.agendada=b.proxima=0
        b.verificar()
        self.assertIn("Pausa manual",b.indicador.text())
        self.assertFalse(b.pendente)
        b.consultar()
        self.assertTrue(b.pendente)

    def test_apos_envio_e_concorrencia(self):
        b=self.b
        self.c.ler("fechada")
        b.envio=True
        b.livre=False
        b.invalidar()
        b.agendada=0
        b.verificar()
        self.assertFalse(b.pendente)
        self.assertTrue(b.bloqueio())
        b.envio=False
        b.receber(base.exemplo(quantidade=1))
        b.verificar()
        self.assertFalse(b.pendente)
        b.receber(base.exemplo())
        with patch("mdk.encaminhando",return_value=True):
            b.verificar()
        self.assertFalse(b.pendente)
        b.receber(base.exemplo())
        self.c.ler("aberta")
        self.assertIn("Tampa aberta",b.indicador.text())

    def test_ociosa_sem_interacao(self):
        b=self.b
        self.assertTrue(b.timer.isActive())
        for _ in range(5):
            b.agendada=time.monotonic()-1
            b.timer.timeout.emit()
            self.assertTrue(b.pendente)
            b.canal.resultado=real.amostra()
            self.c.iniciar.call_args.args[-1]("fechada")
            self.assertFalse(b.bloqueio())
        self.assertEqual(self.c.iniciar.call_count,5)

    def test_recuo_progressivo_e_interrupcao(self):
        b=self.b
        self.c.ler("fechada")
        for n in [10,20,40,60,60]:
            self.c.perder()
            self.assertTrue(n-1<b.retomar_em-time.monotonic()<=n)
            b.retomar_em=time.monotonic()-1
            b.verificar()
            b.receber(base.exemplo())
        b.interromper()
        b.agendada=0
        b.verificar()
        self.assertFalse(b.pendente)
