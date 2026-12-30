"""V5.5. Apenas perfil temporário, mensagens e transporte controlados."""
from datetime import datetime
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
from unittest import TestCase
from unittest.mock import Mock,patch
from uuid import uuid4

from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtCore import Qt
from app import Janela
from dados import Dados
import mdk
from mdk_painel import Leitura
import mdk_evidencia as ev
from perfil_local import escolher
import test_v54 as base
import test_monitor_mdk as monitor


def amostra(estado="fechada"):
    quadro=mdk.ABERTA if estado=="aberta" else mdk.FECHADA
    return dict(estado=estado,bytes=10,hex=quadro.hex(" ").upper(),fase="concluida",
                instante=datetime.now().astimezone().isoformat(),fim=time.monotonic(),
                io_ms=.41,fechado=True,verificacoes=4)


class Integridade(TestCase):
    def test_dados_estritos(self):
        t=time.monotonic()
        q=amostra()
        self.assertEqual(ev.validar(q,t,time.monotonic()),"fechada")
        for campo,valor in dict(hex="",fechado=False,verificacoes=2,bytes=9,estado="aberta",
                               io_ms=float("nan"),fase="leitura",fim=t-1,erro="win32_31").items():
            self.assertNotIn(ev.validar(q|{campo:valor},t,time.monotonic()),("fechada","aberta"))
        self.assertEqual(ev.validar(q,t,t+5),"atrasada")
        self.assertEqual(ev.validar("fechada",t,t+1),"invalida")

    def test_minimizacao(self):
        r=ev.evento({"hex":"NOME_FICTICIO","erro":"NOME_FICTICIO","bytes":9},
                    "invalida","automatico",5,False,True,False)
        self.assertNotIn("NOME_FICTICIO",str(r))
        self.assertNotIn("hex",r)
        self.assertEqual(r["bytes"],9)

    def test_perfil_anterior_copia_fechada_reabertura(self):
        with TemporaryDirectory() as t:
            origem=Path(t)/"origem"
            destino=Path(t)/"privado"
            db=Dados(origem)
            db.definir("perfil/ABC",dict(margem=2.5,x=0,y=0))
            antes=db.arq.read_bytes()
            with patch("perfil_local.privado",side_effect=PermissionError()):
                self.assertEqual(escolher(origem,destino),destino)
            self.assertEqual(escolher(origem,destino),destino)
            self.assertEqual(Dados(destino).obter("perfil/ABC")["margem"],2.5)
            self.assertEqual(antes,db.arq.read_bytes())

    def test_perfil_em_uso_e_escrita_externa_bloqueados(self):
        with TemporaryDirectory() as t:
            origem=Path(t)/"origem"
            destino=Path(t)/"privado"
            db=Dados(origem)
            with patch("perfil_local.privado",side_effect=PermissionError()):
                with patch("perfil_local.controle_acl",return_value=("eu",[("S-1-5-21-9",2)],"eu")):
                    with self.assertRaises(PermissionError):escolher(origem,destino)
                Path(str(db.arq)+"-wal").touch()
                with self.assertRaises(PermissionError):escolher(origem,destino)
                self.assertFalse(destino.exists())

    def test_sem_controles_de_simulacao(self):
        fonte=Path(__file__).resolve().parents[1]
        for nome in ("mdk_painel.py","mdk_usb.py","painel.py","app.py"):
            s=(fonte/nome).read_text("utf8")
            for excluido in ("Simular •","ETIQ_ENSAIO_MDK","--ensaio","Simulador","revisar_interface"):
                self.assertNotIn(excluido,s)


class MonitorRealIsolado(TestCase):
    def setUp(self):
        self.qt=QApplication.instance() or QApplication([])
        self.enterContext(patch("sonda.Sonda.iniciar"))
        self.enterContext(patch.object(mdk.Reserva,"nome","Local\\Teste"+uuid4().hex))
        self.path=Path(self.enterContext(TemporaryDirectory()))
        self.abrir()
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            self.b.ativar.click()

    def abrir(self):
        self.j=Janela(Dados(self.path))
        self.addCleanup(self.j.close)
        self.j.show()
        self.p=self.j.painel
        self.p.nome=mdk.MODELO
        self.b=self.p.beta
        self.b.canal=Leitura(self.b)
        self.iniciar=self.enterContext(patch.object(self.b.canal,"iniciar"))
        self.b.receber(base.exemplo())

    def ler(self,estado,**extras):
        self.b.agendada=self.b.proxima=0
        self.b.verificar()
        self.assertTrue(self.b.pendente)
        self.b.canal.resultado=amostra(estado)|extras
        self.iniciar.call_args.args[-1](estado)

    def test_reabertura_conserva_opcao_mas_nao_sinal(self):
        self.ler("fechada")
        self.j.close()
        self.abrir()
        self.assertTrue(self.b.ativar.isChecked())
        self.assertFalse(self.b.hora)
        self.assertTrue(self.b.bloqueio())
        self.ler("aberta")
        self.assertEqual(self.b.bloqueio(),mdk.ABERTA_MSG)

    def test_conexao_perdida_e_retorno_automatico(self):
        self.ler("fechada")
        self.b.receber(base.exemplo(mdk_id="",mdk_erro="desconectado"))
        self.assertTrue(self.b.bloqueio())
        self.assertIn("indisponível",self.b.indicador.accessibleName())
        self.b.receber(base.exemplo(mdk_id="d"*64))
        self.assertFalse(self.b.token)
        self.b.receber(base.exemplo())
        self.assertTrue(self.b.bloqueio())
        self.ler("fechada")
        self.assertFalse(self.b.bloqueio())

    def test_nao_aceita_texto_fechada_sem_bytes(self):
        self.ler("fechada",hex="")
        self.assertTrue(self.b.bloqueio())
        self.assertFalse(self.b.hora)
        self.assertTrue(self.b.pausa)

    def test_alerta_e_prova_oito_telas(self):
        for i in range(8):
            self.p.ir(i)
            self.ler("aberta")
            self.assertIn(mdk.ABERTA_MSG,self.b.indicador.accessibleName())
            self.ler("fechada")
            self.assertNotIn(mdk.ABERTA_MSG,self.b.indicador.accessibleName())
        with closing(sqlite3.connect(self.path/"Diagnostico"/"mdk006_v55.sqlite")) as db:
            rows=[json.loads(x[0]) for x in db.execute("SELECT dados FROM leituras ORDER BY id")]
        self.assertEqual(len(rows),16)
        for i,r in enumerate(rows):
            self.assertEqual(r["tela"],i//2)
            self.assertEqual(r["alerta"],i%2==0)
            self.assertTrue(r["canal_fechado"])
            self.assertEqual(r["hex"],(mdk.FECHADA if i%2 else mdk.ABERTA).hex(" ").upper())

    def test_aviso_bloqueio_sem_estudio_nem_duplicata(self):
        self.ler("aberta")
        with patch("app.Estudio") as estudio:
            self.j.impressao(teste=True)
            estudio.assert_not_called()
        with closing(sqlite3.connect(self.path/"Diagnostico"/"mdk006_v55.sqlite")) as db:
            r=json.loads(db.execute("SELECT dados FROM leituras ORDER BY id DESC LIMIT 1").fetchone()[0])
        self.assertTrue(r["alerta"] and r["bloqueio"])
        self.assertEqual(r["origem"],"Interface")
        self.ler("fechada")
        self.assertNotIn(mdk.ABERTA_MSG,self.j.status.text())
        self.assertNotIn(mdk.ABERTA_MSG,self.b.indicador.accessibleName())

    def test_troca_antes_do_retorno_descarta(self):
        self.b.consultar()
        fim=self.iniciar.call_args.args[-1]
        self.p.trocar("Outra")
        self.b.canal.resultado=amostra()
        fim("fechada")
        self.assertFalse(self.b.hora)
        self.assertFalse(self.b.ativo())


    def perder(self,**troca):
        self.b.agendada=self.b.proxima=0
        self.b.verificar()
        self.assertTrue(self.b.pendente)
        self.b.canal.resultado=dict(erro="timeout_in",estado="timeout",cancelada=True,fechado=True,
                                     verificacoes=4,fase="cancelamento_confirmado")|troca
        self.iniciar.call_args.args[-1]("timeout")

    def test_recuo_timeout_transicao_sem_liberar_primeiro_quadro(self):
        self.ler("aberta")
        self.perder()
        self.assertTrue(self.b.bloqueio())
        self.assertFalse(self.b.pausa)
        self.assertGreater(self.b.repouso_ate-time.monotonic(),5)
        self.b.consultar()
        self.b.verificar()
        self.assertEqual(self.iniciar.call_count,2)
        self.b.repouso_ate=0
        self.ler("fechada")
        self.assertTrue(self.b.bloqueio())
        self.assertEqual(self.b.estado,"desconhecida")
        self.assertFalse(self.b.hora)
        self.ler("fechada")
        self.assertFalse(self.b.bloqueio())
        self.assertFalse(self.b.recuperando)

    def test_segundo_timeout_para_sem_loop(self):
        self.ler("aberta")
        self.perder()
        self.b.repouso_ate=0
        self.perder()
        self.assertTrue(self.b.pausa)
        self.b.proxima=self.b.agendada=0
        self.b.verificar()
        self.assertEqual(self.iniciar.call_count,3)
        self.assertTrue(self.b.bloqueio())

    def test_cancelamento_nao_confirmado_nao_recupera(self):
        self.ler("aberta")
        self.perder(cancelada=False)
        self.assertTrue(self.b.pausa)
        self.assertFalse(self.b.recuperando)
        self.assertTrue(self.b.bloqueio())

    def test_desligar_durante_recuo(self):
        self.ler("aberta")
        self.perder()
        self.b.ativar.click()
        self.b.repouso_ate=self.b.agendada=self.b.proxima=0
        self.b.verificar()
        self.assertEqual(self.iniciar.call_count,2)
        self.assertFalse(self.b.ativo())


class Protocolo(TestCase):
    def test_leitura_cancelada_fecha_e_confere_sem_repetir(self):
        import mdk_usb
        c=base.Transporte()
        self.addCleanup(c.doCleanups)
        c.setUp()
        c.io.side_effect=[6,mdk_usb.LeituraCancelada("timeout_in")]
        quadro={}
        with self.assertRaises(mdk_usb.LeituraCancelada):
            mdk_usb.consultar(base.ID,base.TOKEN,quadro)
        self.assertTrue(ev.cancelamento_seguro(quadro|dict(estado="timeout",erro="timeout_in")))
        self.assertEqual(c.io.call_count,2)
        self.assertEqual(c.fila.call_count,4)
        c.close.assert_called_once_with(99)

    def test_cancelamento_concorrente_com_retorno_tardio(self):
        import mdk_usb as usb
        import ctypes
        for tardia in (False,True):
            def retorno(*args):
                ctypes.set_last_error(995)
                return tardia
            with self.assertRaises(usb.u.Parar) as e:
                usb.aguardar(77,True,None,usb.u.D(),45,lambda *a:258,lambda *a:True,retorno)
            self.assertEqual(isinstance(e.exception,usb.LeituraCancelada),not tardia)


class UltimaLeitura(TestCase):
    def test_abertura_na_ultima_consulta_sem_reuso(self):
        c=monitor.Envio()
        self.addCleanup(c.doCleanups)
        c.setUp()
        fim=c.aprovar()
        fim("aberta")
        c.c.aguardar(lambda:c.e.worker or c.e.sujo)
        self.assertFalse(c.c.jobs)
        self.assertIsNone(c.e.snapshot)
        self.assertIn("invalidado",str(c.c.eventos()))
        c.e.despachar()
        self.assertFalse(c.c.jobs)
