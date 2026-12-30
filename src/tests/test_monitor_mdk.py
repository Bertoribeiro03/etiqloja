"""Reprodução local do monitor. Hardware e GDI substituídos em toda a bancada."""
import time
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock,patch
from uuid import uuid4
from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QTimer
import test_v5 as ui
import test_v54 as base
import mdk


class Monitor(TestCase):
    def setUp(self):
        self.c=base.InterfaceMDK()
        self.addCleanup(self.c.doCleanups)
        self.c.setUp()
        self.b=self.c.b
        self.p=self.c.p
        self.enterContext(patch.object(mdk.Reserva,"nome","Local\\Teste"+uuid4().hex))
        self.c.ativar()

    def ciclo(self):
        self.b.agendada=self.b.proxima=0
        self.b.verificar()
        self.assertTrue(self.b.pendente)
        return self.c.canal.iniciar.call_args.args[-1]

    def test_inicio_etiquetas_global_e_regras_originais(self):
        for tema in ("claro","escuro"):
            self.p.tematizar(tema)
            for i in (5,0,1,2,3,4,6,7):
                self.p.ir(i)
                self.c.j.preparar.setEnabled(True)
                self.p.inicio.imprimir_btn.setEnabled(False)
                self.ciclo()("aberta")
                self.assertFalse(self.b.indicador.isHidden())
                self.assertIn(mdk.ABERTA_MSG,self.b.indicador.accessibleName())
                self.assertIn("Tampa aberta",self.b.indicador.text())
                self.assertFalse(self.c.j.preparar.isEnabled())
                self.assertFalse(self.p.hist.repetir.isEnabled())
                self.c.j.preparar.setEnabled(True)
                self.assertFalse(self.c.j.preparar.isEnabled())
                self.ciclo()("fechada")
                self.assertTrue(self.c.j.preparar.isEnabled())
                self.assertFalse(self.p.inicio.imprimir_btn.isEnabled())
                self.assertEqual(self.c.db.listar(),[])

    def test_pausa_na_falha_e_alerta_persistente(self):
        self.ciclo()("aberta")
        self.ciclo()("timeout")
        self.assertIn(mdk.ABERTA_MSG,self.b.indicador.accessibleName())
        self.assertIn("desconhecido",self.b.indicador.accessibleName())
        self.b.proxima=self.b.agendada=0
        for _ in range(5):self.b.verificar()
        self.assertEqual(self.c.canal.iniciar.call_count,2)
        self.b.consultar()
        self.c.canal.iniciar.call_args.args[-1]("fechada")
        self.assertFalse(self.b.bloqueio())

    def test_desativacao_reativacao_mesma_unidade_descarta_hora(self):
        retorno=self.ciclo()
        token=self.b.token
        self.b.ativar.click()
        self.c.ativar()
        self.assertNotEqual(token,self.b.token)
        novo=self.ciclo()
        retorno("fechada")
        self.assertEqual(self.b.hora,"")
        self.assertTrue(self.b.pendente)
        novo("aberta")
        self.assertTrue(self.b.hora)
        retorno("fechada")
        self.assertEqual(self.b.estado,"aberta")

    def test_fila_pausa_retomada_e_outra_instancia(self):
        self.ciclo()("fechada")
        self.b.receber(base.exemplo(quantidade=2))
        self.b.agendada=0
        self.b.verificar()
        self.assertFalse(self.b.pendente)
        self.assertTrue(self.b.bloqueio())
        self.b.receber(base.exemplo())
        with mdk.Reserva(".turno"):
            self.b.verificar()
            self.assertFalse(self.b.pendente)
            self.assertFalse(self.b.livre)
        self.c.canal.iniciar.assert_called_once()
        self.b.receber(base.exemplo())
        self.ciclo()("fechada")
        self.assertFalse(self.b.bloqueio())

    def test_tempo_limite_mudanca_e_desconexao(self):
        retorno=self.ciclo()
        self.b.inicio-=6
        retorno("fechada")
        self.assertFalse(self.b.hora)
        self.assertTrue(self.b.bloqueio())
        self.assertTrue(self.b.pausa)
        self.b.agendada=self.b.proxima=0
        self.b.verificar()
        self.assertFalse(self.b.pendente)
        self.c.canal.iniciar.assert_called_once()
        self.b.consultar()  # Retomada manual obrigatória após timeout
        self.assertTrue(self.b.pendente)
        retorno=self.c.canal.iniciar.call_args.args[-1]
        self.b.receber({})
        retorno("fechada")
        self.assertFalse(self.b.hora)
        self.assertTrue(self.b.bloqueio())
        self.b.receber(base.exemplo(mdk_id="e"*64))
        self.assertTrue(self.b.bloqueio())
        self.assertFalse(self.b.token)
        self.p.trocar("Outra")
        self.assertFalse(self.b.bloqueio())
        self.assertTrue(self.b.indicador.isHidden())

    def test_outro_encaminhamento_invalida_antes_do_proximo_ciclo(self):
        self.ciclo()("fechada")
        with mdk.Reserva(".envio"):
            self.b.verificar()
            self.assertTrue(self.b.bloqueio())
            self.assertFalse(self.b.livre)
            self.b.consultar()
            self.c.canal.iniciar.assert_called_once()

    def test_intervalo_e_ausencia_de_sobreposicao(self):
        self.assertEqual(self.b.intervalo.value(),3)
        self.b.intervalo.setValue(8)
        self.assertEqual(self.c.db.obter("intervalo_mdk/"+base.ID),8)
        fim=self.ciclo()
        self.assertGreater(self.b.agendada-time.monotonic(),7)
        self.b.agendada=0
        self.b.verificar()
        self.c.canal.iniciar.assert_called_once()
        fim("fechada")

    def test_cancelamento_drenando_sem_novo_processo(self):
        from mdk_painel import Leitura
        self.b.canal=Leitura(self.c.j)
        self.b.canal.drenando=Mock()
        self.b.agendada=0
        self.b.verificar()
        self.assertFalse(self.b.pendente)

    def test_atalho_e_historico(self):
        self.ciclo()("aberta")
        with patch("app.Estudio") as abrir:
            self.c.j.impressao(teste=True)
            self.c.j.impressao(repetir=True)
            abrir.assert_not_called()
        self.assertTrue(self.b.indicador.toolTip())
        self.assertFalse(self.p.hist.repetir.isEnabled())

    def test_preferencia_antiga_nao_autoriza_automatico(self):
        self.b.ativar.click()
        self.c.db.definir("mdk_beta_1/"+base.ID,"a"*32)
        self.b.receber(base.exemplo())
        self.b.agendada=0
        self.b.verificar()
        self.assertFalse(self.b.ativo())
        self.c.canal.iniciar.assert_not_called()


class Envio(TestCase):
    def setUp(self):
        self.c=ui.Interface()
        self.addCleanup(self.c.doCleanups)
        self.c.setUp()
        self.enterContext(patch.object(mdk.Reserva,"nome","Local\\Etiq"+uuid4().hex))
        self.enterContext(patch.object(ui,"IMP",replace(ui.IMP,nome=mdk.MODELO)))
        self.e=self.c.abrir()
        self.c.p.nome=mdk.MODELO
        self.b=self.c.p.beta
        self.b.canal=Mock()
        self.b.simulado=True
        self.r=base.exemplo(estado="Simulação")
        self.b.receber(self.r)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            self.b.ativar.click()
        self.b.consultar()
        self.b.canal.iniciar.call_args.args[-1]("fechada")
        self.e.real=True
        self.b.agendada=time.monotonic()+60

    def aprovar(self):
        def iniciar(opcoes):
            if not self.e.ultima_consulta:QTimer.singleShot(0,lambda:self.e.consultada(self.r))
        with patch.object(self.e.sonda,"iniciar",side_effect=iniciar):
            self.c.revisar(lambda d:d.confirmar.click())
        self.e.consultada(self.r)
        self.assertTrue(self.b.pendente)
        self.assertFalse(self.c.jobs)
        with self.assertRaises(BlockingIOError):
            mdk.Reserva(".turno")
        return self.b.canal.iniciar.call_args.args[-1]

    def test_fechada_consulta_nova_envio_unico(self):
        fim=self.aprovar()
        fim("fechada")
        self.assertTrue(self.b.envio)
        self.assertTrue(self.b.bloqueio())
        fim("fechada")
        self.c.aguardar(lambda:self.e.fila)
        self.assertEqual(len(self.c.jobs),1)
        self.assertFalse(self.b.envio)
        self.assertFalse(self.b.livre)

    def test_aberta_apos_aceite_exige_nova_revisao(self):
        fim=self.aprovar()
        fim("aberta")
        self.c.aguardar(lambda:self.e.worker or self.e.sujo)
        self.assertFalse(self.e.enviar.isEnabled())
        self.assertIn("invalidado",str(self.c.eventos()))
        self.b.proxima=0
        self.b.consultar()
        self.b.canal.iniciar.call_args.args[-1]("fechada")
        fim("fechada")
        self.e.despachar()
        self.assertFalse(self.c.jobs)
        self.assertNotIn("solicitado",str(self.c.eventos()))

    def test_timeout_apos_aceite(self):
        self.aprovar()("timeout")
        self.assertFalse(self.e.snapshot)
        self.assertFalse(self.c.jobs)
        self.assertTrue(self.b.bloqueio())
        self.c.aguardar(lambda:self.e.worker or self.e.sujo)

    def test_abertura_no_dialogo_anula_confirmacao(self):
        self.e.real=False
        def abrir(d):
            self.b.proxima=0
            self.b.consultar()
            self.b.canal.iniciar.call_args.args[-1]("aberta")
            self.assertFalse(d.confirmar.isEnabled())
            self.assertFalse(d.compor.isChecked())
            d.reject()
        self.c.revisar(abrir)
        self.assertFalse(self.c.jobs)
