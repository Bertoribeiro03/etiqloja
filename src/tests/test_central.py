"""Somente substitutos da fila e perfis sintéticos. Nenhum StartDoc real."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4
from contextlib import nullcontext
import os
import sqlite3
import subprocess

os.environ["QT_QPA_PLATFORM"]="offscreen"
import central_windows as cw
from dados import Dados
from diagnostico import planilha
from plano import Opcoes,construir,selecionar,conferir_plano,Envio
from lote import processar
from test_v3 import ARGS,DEV,IMP
from test_v2 import lista
from test_expedicao import A,B,C,pdf,pagina,ET,LS,NF
import windows_print as win


class Central(TestCase):
    def setUp(self):
        self.tmp=Path(self.enterContext(TemporaryDirectory()))
        self.db=Dados(self.tmp)
        self.fila=self.enterContext(patch("windows_print.iniciar",side_effect=AssertionError("Sem fila")))

    def test_estados_de_fila(self):
        for bit,msg in [(1,"Pausada"),(2,"Erro"),(8,"Atolamento"),(16,"Sem papel"),
                        (128,"Offline"),(4194304,"Tampa aberta"),(4096,"Indisponível"),
                        (16384,"Processando"),(0,cw.AUSENTE)]:
            self.assertEqual(cw.estado(bit,cw.FILA),msg)
        self.assertIn("Atolamento",cw.estado(8|16,cw.FILA))
        with patch.object(cw,"nomes",return_value=(["A"],"A")):
            self.assertEqual(cw.executar({"nome":"B"})["erro"],"EL304")
            with patch.object(cw,"coleta",side_effect=OSError(0,"",None,5)):
                self.assertEqual(cw.executar({})["erro"],"EL302")
        with patch("central_windows.subprocess.run",side_effect=subprocess.TimeoutExpired([],7)):
            self.assertEqual(cw.consultar({})["erro"],"EL301")
        with patch("central_windows.subprocess.run",side_effect=OSError()):
            self.assertEqual(cw.consultar({})["erro"],"EL303")

    def test_job_id_reciclado_e_estado(self):
        chave=uuid4().hex
        t=cw.Trabalho(id=77,documento="Outro",status=2,total=999)
        self.assertEqual(cw.interpretar_job(t,77,chave),{"situacao":"Identidade não confirmada"})
        t.documento=cw.rotulo(chave)
        self.assertNotIn("total",cw.interpretar_job(t,78,chave))
        for bit in (0,1,2,8,16,32,64,128,256,512,1024,4096):
            t.status=bit
            self.assertEqual(cw.interpretar_job(t,77,chave)["situacao"],cw.JOB.get(bit,"Enfileirado"))

    def test_gdi_id_sem_reenvio(self):
        chave=uuid4().hex
        ids=[]
        with patch.object(win,"preparar",return_value=nullcontext((5,DEV))), \
             patch.object(win,"iniciar",return_value=723) as inicio, \
             patch.object(win,"fim",return_value=1),patch.object(win,"abortar"):
            self.assertEqual(win.enviar_gdi(ARGS,DEV,[],chave=chave,ao_iniciar=ids.append),723)
            self.assertEqual(inicio.call_args.args[1]._obj.name,cw.rotulo(chave))
            self.assertEqual(ids,[723])
            inicio.assert_called_once()

    def test_recuperacao_e_desaparecimento(self):
        for status in ("Não localizado","COMPLETE","PRINTED","Identidade não confirmada"):
            k=uuid4().hex
            id=self.db.registrar("Enviado à fila","Fila Windows",1,1,1,1,"A",chave=k,job=43)
            self.db.observar("B",{k:{"situacao":"Não localizado"}})
            self.assertEqual(self.db.detalhes()[id]["situacao"],"Aceito")
            for bit in (64,32,8,16):
                self.db.observar("A",{k:{"flags":bit,"paginas":0}})
                self.assertIn(cw.identidade("A"),self.db.pendentes())
            self.db.observar("A",{k:{"situacao":status,"flags":{"COMPLETE":4096,"PRINTED":128}.get(status,0)}})
            self.assertFalse(self.db.pendentes())
            self.assertEqual(self.db.listar()[0][2],"Enviado à fila")
            self.assertEqual(self.db.detalhes()[id]["situacao"],status)
            self.db.registrar("Impressão confirmada pelo usuário","Confirmação manual",ref=id)
        self.fila.assert_not_called()


    def test_fila_conferida_antes_da_reimpressao(self):
        from estudio import Estudio
        from PySide6.QtTest import QTest
        import time
        j=self.janela()
        jobs=[]
        e=Estudio(j,teste=True,impressoras=[IMP],backend=lambda *args:jobs.append(1))
        self.addCleanup(e.reject)
        with patch("estudio.consultar_area",return_value=DEV):
            e.show()
            limite=time.monotonic()+20
            while e.worker or e.sujo:
                QTest.qWait(25)
                self.assertLess(time.monotonic(),limite)
        e.real=True
        with patch.object(e.sonda,"iniciar") as consulta,patch("estudio.perguntar",return_value=False) as confirmar:
            e.enviar.click()
            e.enviar.click()
            consulta.assert_called_once()
            self.assertFalse(jobs)
            e.consultada(dict(nome=IMP.nome,estado="Atolamento",bloqueada=True))
            confirmar.assert_not_called()
            self.assertIn("EL305",e.msg.text())
            e.enviar.click()
            e.consultada(dict(nome=IMP.nome,estado=cw.AUSENTE,quantidade=1,hora="2026-12-27T23:00:00"))
            self.assertIn("folhas já produzidas",confirmar.call_args.args[1])
            self.assertEqual(self.db.listar()[0][2],"Cancelado")
            self.assertFalse(jobs)
        self.fila.assert_not_called()

    def test_sonda_responsiva_e_resposta_antiga_descartada(self):
        from sonda import Sonda
        from PySide6.QtCore import QTimer
        from PySide6.QtTest import QTest
        from unittest.mock import MagicMock
        j=self.janela()
        s=Sonda(j)
        resultados=[]
        s.resposta.connect(resultados.append)
        batidas=[]
        with patch("sonda.QProcess") as proc:
            antigo,novo=MagicMock(),MagicMock()
            proc.side_effect=[antigo,novo]
            # Substituir apenas o prazo ligado ao processo fictício.
            with patch("sonda.QTimer.singleShot"):
                s.iniciar({"nome":"A"})
                s.iniciar({"nome":"B"})
                s.receber(antigo,{"nome":"A"})
            QTimer.singleShot(10,lambda:batidas.append(1))
            QTest.qWait(65)
            self.assertTrue(batidas)
            self.assertFalse(resultados)
            s.falhar(novo,"EL301")
            self.assertEqual(resultados,[{"erro":"EL301"}])
            novo.kill.assert_called_once()

    def test_pdf_interativo_e_tamanho_excessivo(self):
        arq=self.tmp/"links.pdf"
        with pdf.open() as d:
            p=d.new_page()
            p.insert_link({"kind":pdf.LINK_GOTO,"from":pdf.Rect(10,10,150,70),"page":0,"to":pdf.Point(0,0)})
            d.save(arq)
        antes=arq.read_bytes()
        l=processar([arq])
        self.assertFalse(l.validos)
        self.assertTrue(l.avulsos)
        self.assertEqual(antes,arq.read_bytes())
        with patch("lote.pdf.open",wraps=pdf.open) as abrir:
            with patch("pathlib.Path.stat",return_value=type("Info",(),{"st_size":61*1024**2,"st_mode":0o100644})()):
                l=processar([arq])
                self.assertTrue(l.avulsos)
                self.assertFalse(any(call.args for call in abrir.call_args_list))

    def test_misto_copias_e_reimpressao(self):
        arqs=[]
        for nome,tipos in (("exp",(ET,LS)),("fis",(NF,))):
            arqs.append(self.tmp/(nome+".pdf"))
            with pdf.open() as d:
                for tipo in tipos:
                    for r in ((C,A,B) if tipo==NF else (A,B,C)):
                        pagina(d,tipo,r,itens=lista({A:1,B:3,C:5}[r]))
                d.save(arqs[-1])
        lote=processar(arqs)
        self.assertEqual([p.rastreio for p in lote.paginas],[A,B,B,C,C])
        from prova import raster
        from plano import imagem
        with pdf.open(stream=lote.dados,filetype="pdf") as doc:
            self.assertEqual(["TESTE-02" in pg.get_text() for pg in doc],[False,False,True,False,True])
        for modo,ref,copias,ordem in (("Volumes",B,2,[0,1,0,1]),("Páginas","3",1,[0])):
            p=conferir_plano(construir(lote,selecionar(lote,modo,ref),Opcoes(copias=copias),DEV))
            self.assertEqual(p.sel.faltantes,() if copias==2 else (2,))
            with pdf.open(stream=p.dados,filetype="pdf") as d:
                esperado=[imagem(d[i],p,203).tobytes() for i in ordem]
            recebido=[]
            def simular(args,dev,imgs):
                recebido.extend(img.tobytes() for img in imgs)
                return 99
            e=Envio(p,ARGS,self.db,simular)
            self.assertTrue(e.executar(True))
            self.assertEqual(esperado,recebido)
            self.assertEqual(self.db.detalhes()[e.evento]["job"],99)
            with self.assertRaises(ValueError):
                e.executar(True)
        self.fila.assert_not_called()

    def test_diagnostico_limite_retencao_privacidade(self):
        segredo="CLIENTE TESTE token=NAOEXIBIR CPF 000.000.000-00 C:\\Users\\Alguem"
        self.assertFalse(self.db.log(segredo))
        with patch("dados.LIMITE",3):
            for i in range(7):
                self.assertTrue(self.db.log("EL101",segredo))
            self.assertEqual(len(self.db.diagnosticos()),3)
        texto=planilha(self.db.diagnosticos())
        self.assertIn("EL101",texto)
        for s in ("CLIENTE","token","CPF","Users",A):
            self.assertNotIn(s,texto)
        with self.db.db() as d:
            d.execute("UPDATE diagnostico SET data='2001-01-01 12:00:00'")
        self.assertFalse(self.db.diagnosticos())
        with patch.object(self.db,"db",side_effect=sqlite3.OperationalError(segredo)):
            self.assertFalse(self.db.log("EL201"))
            self.assertTrue(self.db.falha_registro)


    def test_correlacao_antes_do_fim_do_envio(self):
        from estudio import lote_teste
        l=lote_teste()
        p=conferir_plano(construir(l,selecionar(l),Opcoes(),DEV))
        def backend(args,dev,imagens,*,chave,ao_iniciar):
            ao_iniciar(28)
            self.assertEqual(self.db.pendentes()[cw.identidade(IMP.nome)],[(28,chave)])
            self.assertEqual(self.db.listar()[0][2],"Envio iniciado")
            raise OSError("Falha simulada depois do StartDoc")
        with patch("plano.enviar_gdi",side_effect=backend) as enviar:
            e=Envio(p,ARGS,self.db)
            with self.assertRaises(OSError):
                e.executar(True)
            self.assertEqual(self.db.listar()[0][2],"Erro")
            self.assertEqual(self.db.detalhes()[e.evento]["job"],28)
            with self.assertRaises(ValueError):
                e.executar(True)
            enviar.assert_called_once()
        self.fila.assert_not_called()

    def janela(self):
        from app import Janela,QApplication
        self.app=QApplication.instance() or QApplication([])
        j=Janela(self.db)
        j.show()
        self.addCleanup(j.close)
        self.app.processEvents()
        return j

    def test_navegacao_preferencias_e_filtros(self):
        from PySide6.QtWidgets import QDialog
        from PySide6.QtCore import QTimer
        j=self.janela()
        a=j.painel
        with patch.object(a.sonda,"iniciar"):
            for i,b in enumerate(a.botoes):
                b.click()
                self.assertEqual(a.paginas.currentIndex(),i)
                self.assertTrue(b.isChecked())
            a.hist.dias.setValue(45)
            a.hist.aplicar()
            self.assertEqual(self.db.obter("dias"),45)
            self.db.registrar("Enviado à fila","Fila Windows",1,2,1,2,"Local")
            a.ir(3)
            a.hist.tabela.selectRow(0)
            with patch("historico.perguntar",return_value=True):
                a.hist.confirmar()
            a.hist.filtro.setCurrentText("Enviado à fila")
            self.assertEqual(len(a.hist.linhas),1)
            self.assertIn("Conferido",a.hist.linhas[0][-1])
            a.hist.busca.setText("inexistente")
            self.assertFalse(a.hist.linhas)
            a.ir(4)
            self.db.log("EL101",uuid4().hex)
            a.logs.atualizar()
            a.logs.nivel.setCurrentText("Erro")
            a.logs.modulo.setCurrentText("Importação")
            a.logs.codigo.setCurrentText("EL101")
            a.logs.busca.setText("ilegível")
            a.logs.dia.setText(a.logs.todos[0][0][:10])
            a.logs.filtrar()
            self.assertEqual(len(a.logs.linhas),1)
            self.assertIn("EL101",a.logs.detalhe.text())
            with patch.object(QDialog,"exec",return_value=0):
                a.logs.exportar()
            self.assertFalse(list((self.tmp/"Diagnostico").glob("*.csv")))
            with patch.object(QDialog,"exec",return_value=1):
                a.logs.exportar()
            csv=next((self.tmp/"Diagnostico").glob("*.csv")).read_text(encoding="utf-8-sig")
            self.assertIn("EL101",csv)
            self.assertNotIn(str(self.tmp),csv)
            self.assertNotIn("EL310",csv)
        self.fila.assert_not_called()

    def test_pdf_malformado_nao_chega_ao_log(self):
        from PySide6.QtTest import QTest
        import time
        j=self.janela()
        arq=self.tmp/"NOME_TESTE_CPF_00000000000.pdf"
        arq.write_bytes(b"%PDF-1.4\nCLIENTE_CREDENCIAL_NAO_REGISTRAR")
        j.incluir([arq])
        prazo=time.monotonic()+8
        while j.trabalho and time.monotonic()<prazo:
            QTest.qWait(25)
        self.assertFalse(j.trabalho)
        self.assertIn("EL101",j.status.text())
        texto=planilha(self.db.diagnosticos())
        self.assertIn("EL101",texto)
        for s in ("NOME_TESTE","CLIENTE_CREDENCIAL",str(self.tmp),"00000000000"):
            self.assertNotIn(s,texto)

    def test_dois_perfis_troca_desconexao_e_recuperacao(self):
        from datetime import datetime,timedelta
        j=self.janela()
        a=j.painel
        base=dict(filas=["A","B"],padrao="A",hora=datetime.now().astimezone().isoformat(),
                  estado=cw.AUSENTE,driver="Simulado",versao="1",porta="USB001",
                  conexao="USB",fabricante=cw.AUSENTE,quantidade=0,flags=0,trabalhos={},
                  bloqueada=False,perfil={"nome":"A"},preferencias={"orient":1,"scale":100})
        with patch.object(a.sonda,"iniciar") as iniciar:
            a.ir(1)
            a.receber(dict(base,nome="A",area=dict(mm=(100,150),dpi=(203,203),bordas=(0,0,0,0))))
            self.assertIn("203",a.windows.text())
            self.assertNotIn("risco de corte",a.alerta.text())
            a.seletores[0].setCurrentIndex(1)
            self.assertEqual(iniciar.call_args.args[0]["nome"],"B")
            self.assertNotIn("203",a.windows.text())
            b=dict(base,nome="B",perfil={"nome":"B"},area=dict(mm=(210,297),dpi=(600,600),bordas=(5,5,5,5)))
            a.receber(b)
            self.assertIn("600",a.windows.text())
            self.assertIn("risco de corte",a.alerta.text())
            a.receber(dict(b,estado="Atolamento",flags=8,bloqueada=True))
            self.assertIn("Atolamento",a.fila.text())
            a.receber(b)
            self.assertEqual(self.db.diagnosticos()[0][6],"EL306")
            a.hora-=timedelta(seconds=60)
            a.verificar_idade()
            self.assertIn("desatualizada",j.privado.text())
            for codigo in ("EL301","EL302","EL303","EL304"):
                a.receber({"erro":codigo})
                self.assertIn(codigo,a.fontes[0].text())
                self.assertNotIn("600",a.windows.text())
        self.fila.assert_not_called()
