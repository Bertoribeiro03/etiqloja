"""Sonda com interfaces substituídas. Nenhuma comunicação com equipamentos."""
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock
import subprocess
import sys
import time
import os
import uuid
os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtCore import Qt, QProcess, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtTest import QTest
from app import Janela
from dados import Dados
import mdk, mdk_pnp, mdk_usb, mdk_painel
import central_windows
import estudio

ID = mdk.assinatura("FICTICIO")
TOKEN = "a"*32


def exemplo(**campos):
    return dict(nome="MDK-006", driver="MDK-006", versao="2.2.0.0", porta="USB PORT:",
                bidi=True, bloqueada=False, flags=0, quantidade=0, mdk_id=ID,
                hora=datetime.now().astimezone().isoformat()) | campos


class Contrato(TestCase):
    def test_apenas_duas_respostas(self):
        for hex_, nome in [("1f1b1a04050100000000","fechada"),("1f1b1a04050104000000","aberta")]:
            b=bytes.fromhex(hex_)
            self.assertEqual(mdk.interpretar(b),nome)
            for i in range(len(b)):
                for invalida in (b[:i],b[:i]+b"\xff"+b[i+1:],b+b"\x00"):
                    self.assertEqual(mdk.interpretar(invalida),"desconhecida")
        for valor in (None,0,bytearray(mdk.FECHADA),b"\x18"):
            self.assertEqual(mdk.interpretar(valor),"desconhecida")

    def test_perfil_exato(self):
        self.assertEqual(mdk.identidade(exemplo()),ID)
        for k,v in dict(nome="B",driver="B",versao="3",porta="COM1",bidi=False,erro="X",
                        parcial=True,mdk_id="?",).items():
            self.assertFalse(mdk.identidade(exemplo(**{k:v})))
        for k in ("quantidade","flags","bloqueada"):
            for v in (1,None,"0"):
                self.assertFalse(mdk.livre(exemplo(**{k:v})))

    def test_mutex_entre_processos_sem_espera(self):
        chave="Local\\Teste"+uuid.uuid4().hex
        with patch.object(mdk.Reserva,"nome",chave):
            with mdk.Reserva():
                with self.assertRaises(BlockingIOError):
                    mdk.Reserva()
                script=f"""import mdk
mdk.Reserva.nome={chave!r}
try:
    mdk.Reserva()
except BlockingIOError:
    print('bloqueado')
"""
                res=subprocess.run([sys.executable,"-B","-c",script],cwd=Path(mdk.__file__).parent,
                    timeout=5,capture_output=True,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
                self.assertEqual(res.stdout.strip(),b"bloqueado")
            with mdk.Reserva():
                pass

    def test_despacho_sob_reserva_nao_envia(self):
        e=Mock()
        e.consultando=e.ultima_consulta=e.fila=False
        e.snapshot=e.permissao="teste"
        e.imp.currentData.return_value.nome="MDK-006"
        with patch.object(mdk.Reserva,"nome","Local\\Teste"+uuid.uuid4().hex),mdk.Reserva(), \
             patch.object(estudio,"assinatura",return_value="teste"),patch("estudio.TrabalhoFila") as envio:
            estudio.Estudio.despachar(e)
            e.invalidar.assert_called_once()
            e.dados.auditar.assert_not_called()
            envio.assert_not_called()
            self.assertIsNone(e.permissao)

    def test_spooler_sem_perda_se_identificacao_ambigua(self):
        with patch.object(central_windows,"detalhes",side_effect=lambda *a: exemplo(mdk_id="")), \
             patch("windows_print.consultar",side_effect=OSError), \
             patch.object(mdk_pnp,"identificar",side_effect=mdk_pnp.Parar("ambiguo")) as ident:
            central_windows.coleta("MDK-006",None,[])
            ident.assert_not_called()
            r=central_windows.coleta("MDK-006",None,[],True)
            ident.assert_called_once()
            self.assertFalse(mdk.identidade(r))
            self.assertEqual(r["quantidade"],0)


class Transporte(TestCase):
    def setUp(self):
        self.enterContext(patch.object(mdk.Reserva,"nome","Local\\Teste"+uuid.uuid4().hex))
        self.consent=self.enterContext(patch.object(mdk_usb,"consentimento",return_value=True))
        self.dados=self.enterContext(patch.object(central_windows,"detalhes",return_value=exemplo()))
        self.id=self.enterContext(patch.object(mdk_pnp,"identificar",return_value="FICTICIO"))
        self.fila=self.enterContext(patch.object(mdk_pnp,"ociosa"))
        self.abrir=self.enterContext(patch.object(mdk_usb,"ABRIR",return_value=99))
        self.close=Mock(return_value=True)
        self.enterContext(patch.object(mdk_pnp,"api",return_value=self.close))
        self.io=self.enterContext(patch.object(mdk_usb,"transferir",side_effect=self.trocar))
        self.resposta=mdk.ABERTA

    def trocar(self,h,entrada,buf):
        self.assertEqual(h,99)
        if entrada:
            buf[:len(self.resposta)]=self.resposta
            return len(self.resposta)
        self.assertEqual(buf.raw,bytes.fromhex("1F 1B 1A 04 01 01"))
        return 6

    def test_uma_troca_quatro_verificacoes(self):
        self.assertEqual(mdk_usb.consultar(ID,TOKEN),"aberta")
        self.assertEqual(self.fila.call_count,4)
        self.assertEqual(self.io.call_count,2)
        self.close.assert_called_once_with(99)
        self.assertEqual(self.abrir.call_args.args[:3],("FICTICIO",0xc0000000,3))

    def test_bloqueio_antes_da_abertura(self):
        for erro in ("ambiguo","desconectado","porta_ambigua","classe"):
            self.id.side_effect=mdk_pnp.Parar(erro)
            with self.assertRaises(mdk_pnp.Parar):
                mdk_usb.consultar(ID,TOKEN)
        self.id.side_effect=None
        self.fila.side_effect=mdk_pnp.Parar("utilitario_aberto")
        with self.assertRaises(mdk_pnp.Parar):
            mdk_usb.consultar(ID,TOKEN)
        self.abrir.assert_not_called()
        self.io.assert_not_called()

    def test_revogado_ou_trocado_antes_da_escrita(self):
        self.consent.side_effect=[True,False]
        with self.assertRaises(mdk_pnp.Parar):
            mdk_usb.consultar(ID,TOKEN)
        self.consent.side_effect=None
        self.id.side_effect=["FICTICIO","outra"]
        with self.assertRaises(mdk_pnp.Parar):
            mdk_usb.consultar(ID,TOKEN)
        self.assertEqual(self.close.call_count,2)
        self.io.assert_not_called()

    def test_mudanca_da_fila_durante_e_apos(self):
        for i in range(4):
            self.dados.side_effect=[exemplo()]*i+[exemplo(quantidade=1)]
            with self.assertRaises(mdk_pnp.Parar):
                mdk_usb.consultar(ID,TOKEN)
            self.assertEqual(self.io.call_count,2 if i>=2 else 0)
            self.io.reset_mock()
        self.assertEqual(self.close.call_count,3)

    def test_timeout_desconexao_sem_repeticao_e_recuperacao_manual(self):
        for erro in (mdk_pnp.Parar("timeout_in"),OSError()):
            self.io.side_effect=[6,erro]
            with self.assertRaises(type(erro)):
                mdk_usb.consultar(ID,TOKEN)
            self.assertEqual(self.io.call_count,2)
            self.io.reset_mock()
        self.assertEqual(self.close.call_count,2)
        self.resposta=b"\x00"
        self.io.side_effect=self.trocar
        self.assertEqual(mdk_usb.consultar(ID,TOKEN),"desconhecida")
        self.resposta=mdk.FECHADA
        self.assertEqual(mdk_usb.consultar(ID,TOKEN),"fechada")

    def test_escrita_curta_nao_repete(self):
        self.io.side_effect=[5]
        with self.assertRaises(mdk_pnp.Parar):
            mdk_usb.consultar(ID,TOKEN)
        self.assertEqual(self.io.call_count,1)
        self.close.assert_called_once()


class InterfaceMDK(TestCase):
    def setUp(self):
        self.qt=QApplication.instance() or QApplication([])
        self.tmp=Path(self.enterContext(TemporaryDirectory()))
        self.db=Dados(self.tmp)
        self.enterContext(patch("sonda.Sonda.iniciar"))
        self.j=Janela(self.db)
        self.j.resize(860,590)
        self.j.show()
        self.addCleanup(self.j.close)
        self.p=self.j.painel
        self.p.nome=mdk.MODELO
        self.b=self.p.beta
        self.canal=Mock()
        self.b.canal=self.canal
        self.b.simulado=True
        self.p.ir(2)
        self.b.receber(exemplo())

    def ativar(self):
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes) as pedido:
            self.b.ativar.click()
            self.assertIn(mdk.AVISO,pedido.call_args.args[2])
            self.assertEqual(pedido.call_args.args[-1],QMessageBox.No)
        self.assertTrue(self.b.ativar.isChecked())

    def iniciar(self):
        self.ativar()
        self.b.atualizar.click()
        return self.canal.iniciar.call_args.args[-1]

    def test_desligado_recusa_e_previa_sem_canal(self):
        self.assertFalse(self.b.ativar.isChecked())
        self.b.consultar()
        with patch.object(QMessageBox,"question",return_value=QMessageBox.No):
            self.b.ativar.click()
        self.b.consultar()
        self.assertFalse(self.db.obter(mdk.chave(ID)))
        self.canal.iniciar.assert_not_called()
        self.b.canal=None
        self.db.definir(mdk.chave(ID),TOKEN)
        self.b.receber(exemplo())
        self.b.consultar()
        self.assertFalse(self.b.atualizar.isEnabled())

    def test_persistencia_por_vinculo_e_revogacao(self):
        self.ativar()
        with patch("dados.raiz",return_value=self.tmp):
            self.assertTrue(mdk_usb.consentimento(ID,self.b.token))
        self.b.receber(exemplo(mdk_id="f"*64))
        self.assertFalse(self.b.ativar.isChecked())
        self.b.receber(exemplo())
        self.assertTrue(self.b.ativar.isChecked())
        self.b.ativar.click()
        self.assertIsNone(Dados(self.tmp).obter(mdk.chave(ID)))
        self.canal.iniciar.assert_not_called()

    def test_cancelar_e_desativar(self):
        fin=self.iniciar()
        self.b.consultar()
        self.canal.iniciar.assert_called_once()
        self.b.ativar.click()
        self.canal.cancelar.assert_called_once()
        fin("fechada")
        self.assertEqual(self.b.estado,"desconhecida")

    def test_mudanca_selecao_e_fallback(self):
        fin=self.iniciar()
        self.p.trocar("Outra")
        fin("fechada")
        self.assertFalse(self.b.uid)
        self.assertTrue(self.b.monitor.isHidden())
        self.assertEqual(self.b.estado,"desconhecida")
        self.canal.cancelar.assert_called_once()

    def test_fila_insegura_e_dado_vencido(self):
        self.ativar()
        antigo=(datetime.now().astimezone()-timedelta(seconds=55)).isoformat()
        for r in (exemplo(quantidade=2),exemplo(flags=1),exemplo(hora=antigo),{},exemplo(erro="EL303")):
            self.b.receber(r)
            self.b.consultar()
            self.assertFalse(self.b.atualizar.isEnabled())
        self.canal.iniciar.assert_not_called()

    def test_prazo_erro_e_expiracao(self):
        fim=self.iniciar()
        fim("fechada")
        self.assertEqual(self.b.estado,"fechada")
        self.b.validade=time.monotonic()-1
        self.b.verificar()
        self.assertEqual(self.b.estado,"desconhecida")
        self.assertIn("vencida",self.b.resultado.text())
        self.b.proxima=0
        self.b.consultar()
        self.canal.iniciar.call_args.args[-1]("timeout")
        self.assertIn("Tempo esgotado",self.b.resultado.text())
        self.assertNotIn(ID,str(self.db.diagnosticos()))
        self.assertNotIn(self.b.token,str(self.db.diagnosticos()))

    def test_teclado_e_temas(self):
        for nome in ("claro","escuro"):
            self.p.tematizar(nome)
            self.b.configurar()
            with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
                QTest.keyClick(self.b.ativar,Qt.Key_Space)
            self.p.ir(2)
            self.qt.processEvents()
            self.b.atualizar.setFocus()
            QTest.keyClick(self.b.atualizar,Qt.Key_Space)
            self.assertTrue(self.b.pendente)
            self.canal.iniciar.call_args.args[-1]("aberta")
            self.assertIn("Feche a tampa",self.b.resultado.text())
            self.assertLessEqual(self.j.width(),860)
            self.b.ativar.click()
            self.b.proxima=0

    def test_cancelamento_de_processo_simulado(self):
        canal=mdk_painel.Leitura(self.j)
        p=Mock()
        p.state.return_value=QProcess.Running
        canal.processo=p
        with patch.object(mdk_painel,"QProcess",NotRunning=QProcess.NotRunning):
            canal.cancelar()
        p.kill.assert_called_once()
        self.assertIsNone(canal.processo)


    def test_processo_real_com_filho_ficticio_sem_usb(self):
        # Só o supervisor Qt é real. O filho não importa o aplicativo nem o driver.
        script=self.tmp/"mdk_usb.py"
        script.write_text("""import os, sys, re, time
pedido=sys.stdin.buffer.readline(101)
assert re.fullmatch(rb'[a-f0-9]{64} [a-f0-9]{32}\\n',pedido)
if pedido.startswith(b'b'):
    time.sleep(8)
os.write(1,b'aberta')
""",encoding="utf8")
        class ProcessoSeguro(QProcess):
            def start(self,exe,args):
                if Path(args[2])!=script:
                    raise AssertionError("Somente filho fictício")
                super().start(exe,args)
        canal=mdk_painel.Leitura(self.j)
        respostas=[]
        with patch.object(mdk_painel,"__file__",str(self.tmp/"janela.py")), \
             patch.object(mdk_painel,"QProcess",ProcessoSeguro):
            canal.iniciar("a"*64,TOKEN,respostas.append)
            for _ in range(80):
                QTest.qWait(25)
                if respostas:break
            self.assertEqual(respostas,["aberta"])
            canal.iniciar("b"*64,TOKEN,respostas.append)
            QTest.qWait(120)
            canal.cancelar()
            QTest.qWait(150)
            self.assertIsNone(canal.processo)
            self.assertEqual(respostas,["aberta"])
            canal.iniciar("b"*64,TOKEN,respostas.append)
            QTest.qWait(4700)
            self.assertEqual(respostas,["aberta","timeout"])

    def test_revogacao_em_outra_janela_e_resposta_atrasada(self):
        fin=self.iniciar()
        Dados(self.tmp).definir(mdk.chave(ID),None)
        self.b.verificar()
        self.canal.cancelar.assert_called_once()
        fin("fechada")
        self.assertFalse(self.b.ativar.isChecked())
        self.assertEqual(self.b.estado,"desconhecida")

    def test_apenas_spooler_atualiza_sem_clique(self):
        self.ativar()
        for _ in range(5):
            self.b.receber(exemplo())
            self.b.verificar()
            self.p.atualizar()
        self.canal.iniciar.assert_not_called()
        self.b.atualizar.click()
        fim=self.canal.iniciar.call_args.args[-1]
        self.b.receber(exemplo(quantidade=1))
        fim("fechada")
        self.assertEqual(self.b.estado,"desconhecida")
        self.canal.cancelar.assert_called_once()

    def test_armazenamento_indisponivel(self):
        with patch.object(self.db,"definir",side_effect=OSError()), \
             patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            self.b.ativar.click()
        self.assertIn("EL401",self.b.aviso.text())
        self.assertFalse(self.b.ativar.isChecked())
        self.b.consultar()
        self.canal.iniciar.assert_not_called()
