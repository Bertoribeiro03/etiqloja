"""V5. Isolamento por diretório e bloqueio de qualquer saída GDI."""
import os
os.environ["QT_QPA_PLATFORM"]="offscreen"
import json
from pathlib import Path
import re
import time
from unittest import TestCase
from tempfile import TemporaryDirectory
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from app import Janela
from dados import Dados
from diagnostico import planilha
from catalogo import CATALOGO,ficha,classificar
from estudio import Estudio
from revisao import Confirmacao,assinatura,estado_fila
from tema import CLARO,ESCURO
from test_confirmacao import luminancia
from test_v3 import DEV,IMP
from test_expedicao import pagina,ET,LS,NF,A,B,pdf


class Base(TestCase):
    def setUp(self):
        self.raiz=Path(self.enterContext(TemporaryDirectory()))
        self.db=Dados(self.raiz)

    def eventos(self):
        with self.db.db() as db:
            return db.execute("SELECT codigo,decisao,plano,opcoes FROM decisoes ORDER BY id").fetchall()


class Registros(Base):
    def test_catalogo_completo(self):
        ids=set()
        for arq in Path(__file__).resolve().parents[1].glob("*.py"):
            if arq.name!="catalogo.py":
                ids.update(re.findall(r"\bEL\d{3}\b",arq.read_text("utf-8")))
        self.assertFalse(ids-set(CATALOGO))
        for codigo in CATALOGO:
            f=ficha(codigo)
            self.assertTrue(all(f[c] for c in ("titulo","categoria","nivel","condicao","impacto","explicacao","causas","passos","suporte","verificar")))
        self.assertEqual(ficha("não catalogado")["codigo"],"EL999")
        self.assertEqual(classificar("SKU conflitante"),"EL112")
        self.assertEqual(classificar("PDF ausente"),"EL104")

    def test_sanitizacao_entrada_e_saida(self):
        s="TOKEN_FAKE 000.000.000-00 C:\\Users\\Teste\\NF.pdf"
        self.assertFalse(self.db.log(s,s,acao=s,decisao=s,origem=s))
        self.assertEqual(self.db.diagnosticos()[0][6],"EL999")
        with self.db.db() as db:
            self.assertNotIn("TOKEN_FAKE",str(db.execute("SELECT * FROM diagnostico").fetchall()))
            db.execute("UPDATE diagnostico SET versao=?,acao=?,origem=?,instante=?",(s,s,s,s))
        x=list(self.db.diagnosticos()[0])
        x[4]=x[8]=x[10]=x[15]=s
        texto=planilha([x])
        self.assertNotIn("TOKEN_FAKE",texto)
        self.assertIn("EL999",texto)

    def test_ativo_preservado_expiracao_separada(self):
        self.db.iniciar_sessao()
        self.db.definir("dias",7)
        self.db.registrar("PDF gerado","Geração",2,3)
        with self.db.db() as db:
            db.execute("UPDATE diagnostico SET data='2000-01-01 00:00:00'")
            db.execute("UPDATE eventos SET data='2000-01-01 00:00:00'")
        self.assertEqual(self.db.expirar(),0)
        self.db.terminar_sessao()
        self.assertEqual(self.db.expirar(),2)
        self.assertEqual(self.db.diagnosticos()[0][6],"EL008")
        self.assertEqual(self.db.diagnosticos()[0][13],"2")
        self.assertEqual(len(self.db.listar(True)),1)
        self.assertEqual(self.db.obter("dias"),7)

    def test_sessao_anormal_e_falha_limpeza(self):
        with self.db.db() as db:
            db.execute("INSERT INTO abertas VALUES(?,?)",(uuid4().hex,77))
        with patch("registro.vivo",return_value=False):self.db.iniciar_sessao()
        self.assertIn("EL003",[r[6] for r in self.db.diagnosticos()])
        with patch.object(self.db,"db",side_effect=PermissionError()):
            self.assertIsNone(self.db.expirar())
            self.assertTrue(self.db.falha_registro)

    def test_migracao_historico_sem_expirar_operacao(self):
        with self.db.db() as db:
            db.execute("DROP TABLE diagnostico")
            db.execute("CREATE TABLE diagnostico(id INTEGER PRIMARY KEY,data TEXT,codigo TEXT,versao TEXT,chave TEXT)")
            db.execute("INSERT INTO diagnostico VALUES(1,datetime('now','localtime'),'EL110','4.1 em teste','')")
            db.execute("INSERT INTO eventos(estado,data) VALUES('PDF gerado','2001-01-01 00:00:00')")
        for _ in range(2):
            dados=Dados(self.raiz)
            self.assertEqual(dados.diagnosticos()[0][6],"EL110")
            self.assertEqual(len(dados.listar(True)),1)
            with dados.db() as db:self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")

    def test_contador_rotacao_e_concorrencia(self):
        for _ in range(8):self.db.log("EL303")
        self.assertEqual(self.db.diagnosticos()[0][12],"8")
        with patch("dados.LIMITE",21),ThreadPoolExecutor(3) as th:
            self.assertTrue(all(th.map(self.db.log,["EL104"]*80)))
            self.assertEqual(len(self.db.diagnosticos()),21)
        with self.db.db() as db:
            self.assertEqual(db.execute("SELECT count(distinct uid) FROM diagnostico").fetchone()[0],21)

    def test_multiplos_produtores_sem_perda(self):
        pares=[Dados(self.raiz) for _ in range(3)]
        with ThreadPoolExecutor(5) as th:
            respostas=list(th.map(lambda i:pares[i%3].log("EL104"),range(180)))
        self.assertTrue(all(respostas))
        self.assertFalse(any(d.falha_registro for d in pares))
        with self.db.db() as db:
            self.assertEqual(db.execute("SELECT count(*),count(distinct uid) FROM diagnostico").fetchone(),(180,180))

    def test_contraste(self):
        for p in (CLARO,ESCURO):
            for a,b in (("ink","panel"),("muted","panel"),("warn","warnbg"),("bad","badbg"),("good","goodbg"),("accent","soft")):
                baixo,alto=sorted(luminancia(QColor(p[ch])) for ch in (a,b))
                self.assertGreaterEqual((alto+.05)/(baixo+.05),4.5)


class Interface(Base):
    def setUp(self):
        super().setUp()
        self.app=QApplication.instance() or QApplication([])
        for k in ("plano.enviar_gdi","windows_print.iniciar"):
            self.enterContext(patch(k,side_effect=AssertionError("Impressão proibida")))
        self.enterContext(patch("sonda.Sonda.iniciar"))
        self.enterContext(patch("estudio.consultar_area",return_value=DEV))
        self.enterContext(patch("estudio.area_limitada",return_value=DEV))
        self.j=Janela(self.db)
        self.j.resize(1366,768)
        self.j.show()
        self.addCleanup(self.j.close)
        self.p=self.j.painel
        self.jobs=[]
        self.vigia=QTimer()
        self.vigia.setInterval(30000)
        self.vigia.timeout.connect(self.fechar_imprevisto)
        self.vigia.start()
        self.addCleanup(self.vigia.stop)

    def fechar_imprevisto(self):
        d=self.app.activeModalWidget()
        if d:
            print("Diálogo inesperado",d.windowTitle(),flush=True)
            d.reject()

    def aguardar(self,cond):
        limite=time.monotonic()+35
        while cond():
            self.app.processEvents()
            time.sleep(.015)
            self.assertLess(time.monotonic(),limite)

    def abrir(self,teste=True):
        def fila(a,d,imgs):
            self.jobs.append([im.tobytes() for im in imgs])
        self.e=e=Estudio(self.j,teste=teste,impressoras=[IMP],backend=fila)
        self.addCleanup(e.reject)
        e.show()
        if not teste:
            e.modo.setCurrentText("Volumes")
            e.entrada.setText("2")
        e.copias.setValue(2)
        self.aguardar(lambda:e.worker or e.sujo)
        self.assertTrue(e.enviar.isEnabled(),e.msg.text())
        return e

    def revisar(self,acao):
        saida=[]
        # O primeiro retorno da fila é assíncrono. O segundo deve ficar pendente
        # para que o teste possa alterar o estado depois de fechar a revisão.
        observador=QTimer()
        def executar():
            d=self.app.activeModalWidget()
            if d is None:return
            observador.stop()
            try:
                self.assertIsInstance(d,Confirmacao)
                self.assertFalse(d.confirmar.isEnabled())
                self.assertFalse(d.compor.isChecked())
                self.assertTrue(d.caixas)
                self.assertFalse(any(c.isChecked() for c in d.caixas))
                d.compor.setChecked(True)
                self.assertFalse(d.confirmar.isEnabled())
                for c in d.caixas:c.setChecked(True)
                self.assertTrue(d.confirmar.isEnabled())
                acao(d)
                saida.append(True)
            except Exception as exc:saida.append(exc)
            finally:
                if d and d.isVisible():d.reject()
        observador.timeout.connect(executar)
        observador.start(20)
        try:
            self.e.enviar.click()
            self.aguardar(lambda:(not saida and self.e.consultando and not self.e.ultima_consulta)
                          or self.e.fila or self.e.worker or self.e.sujo)
        finally:observador.stop()
        self.assertTrue(saida)
        if saida[0] is not True:raise saida[0]

    def test_paginas_temas_teclado_persistencia(self):
        self.assertEqual(self.p.paginas.currentIndex(),5)
        for w,h in ((1920,1080),(1366,768),(860,590)):
            self.j.resize(w,h)
            for i in range(8):
                self.p.ir(i)
                self.app.processEvents()
                self.assertEqual(self.p.paginas.currentIndex(),i)
                self.assertLessEqual(self.j.width(),w)
        self.p.ir(6)
        a=self.p.ajuda
        a.busca.setFocus()
        QTest.keyClicks(a.busca,"EL402")
        self.assertEqual(a.ids,["EL402"])
        QTest.keyClick(a.busca,Qt.Key_Tab)
        self.assertFalse(a.busca.hasFocus())
        a.busca.setText("termica")
        self.assertIn("EL213",a.ids)
        self.p.tematizar("escuro")
        self.assertEqual(Dados(self.raiz).obter("tema"),"escuro")
        self.p.tematizar("claro")
        self.assertEqual(self.db.obter("tema"),"claro")

    def test_logs_busca_e_navegacao_sem_teclas(self):
        self.db.log("EL402")
        self.p.ir(4)
        l=self.p.logs
        l.busca.setText("SIGILO_TEXTO")
        l.filtrar()
        self.assertFalse(l.linhas)
        l.busca.clear()
        l.codigo.setCurrentText("EL402")
        l.filtrar()
        self.assertEqual(len(l.linhas),1)
        self.p.abrir_ajuda("EL402")
        self.assertEqual(self.p.ajuda.codigo,"EL402")
        self.j.close()
        r=self.db.diagnosticos()
        self.assertNotIn("SIGILO_TEXTO",str(r))
        self.assertEqual(r[0][6],"EL002")
        self.assertIn("EL005",[x[6] for x in r])

    def test_aprovacao_unica_e_duplo_clique(self):
        e=self.abrir()
        def acao(d):
            e.imprimir()
            d.confirmar.click()
            d.confirmar.click()
        self.revisar(acao)
        e.imprimir()
        self.assertEqual(len(self.jobs),1)
        linhas=self.eventos()
        self.assertEqual({r[2] for r in linhas},{e.envio.chave})
        self.assertIn(("EL219","aceito"),[r[:2] for r in linhas])
        self.assertEqual(json.loads(linhas[0][3])["copias"],2)
        self.assertEqual([r[0] for r in linhas if r[0] in ("EL220","EL223","EL310")],["EL220","EL223","EL310"])
        self.assertNotIn("EL315",str(linhas))
        with patch("dados.LIMITE",2):
            self.j.close()
        self.assertEqual(self.eventos(),linhas)

    def test_recusa_sem_fila(self):
        self.abrir()
        self.revisar(lambda d:d.voltar.click())
        self.assertFalse(self.jobs)
        self.assertIn(("EL219","recusado"),[r[:2] for r in self.eventos()])

    def test_mudanca_invalida_todas_as_caixas(self):
        e=self.abrir()
        def mudar(d):
            e.copias.setValue(3)
            self.assertFalse(any(c.isChecked() for c in [d.compor,*d.caixas]))
            self.assertFalse(d.confirmar.isEnabled())
            d.voltar.click()
        self.revisar(mudar)
        self.assertIn("invalidado",str(self.eventos()))
        self.assertFalse(self.jobs)

    def test_escopo_snapshot_e_vermelho(self):
        e=self.abrir()
        r={"nome":IMP.nome,"quantidade":0}
        foto=assinatura(e,r)
        self.assertTrue(foto)
        self.assertNotEqual(estado_fila(r),estado_fila(dict(r,quantidade=1)))
        self.assertNotEqual(foto,assinatura(e,dict(r,quantidade=1)))
        self.assertIsNone(assinatura(e,dict(r,bloqueada=True)))
        self.assertFalse(self.db.auditar(e.envio,"aceito",["EL123"]))
        e.lote.dados+=b" "
        self.assertNotEqual(foto,assinatura(e,r))
        e.plano.erros.append("Falha essencial")
        self.assertIsNone(assinatura(e,r))
        e.imprimir()
        self.assertFalse(self.jobs)
        self.assertNotIn("aceito",str(self.eventos()))

    def test_fila_mudou_depois_do_aceite(self):
        e=self.abrir()
        e.real=True
        r=dict(nome=IMP.nome,estado="Simulação",quantidade=0,hora="2026-12-28T01:00:00",flags=0)
        def iniciar(opcoes):
            if not e.ultima_consulta:QTimer.singleShot(0,lambda:e.consultada(r))
        with patch.object(e.sonda,"iniciar",side_effect=iniciar):
            self.revisar(lambda d:d.confirmar.click())
        self.assertTrue(e.ultima_consulta)
        self.assertIsNone(e.permissao)
        e.despachar()
        self.assertFalse(e.fila)
        e.consultada(dict(r,quantidade=1))
        self.aguardar(lambda:e.sujo or e.worker)
        self.assertFalse(self.jobs)
        self.assertIsNone(e.permissao)
        self.assertIn("invalidado",str(self.eventos()))
        self.assertNotIn("solicitado",str(self.eventos()))
        self.assertIn("EL222",e.msg.text())
        self.assertIsNone(e.snapshot)
        e.despachar()
        self.assertFalse(e.fila)
        # Nova solicitação deve mostrar as caixas vazias e uma nova chave.
        anterior=self.eventos()[0][2]
        self.assertNotEqual(e.envio.chave,anterior)
        with patch.object(e.sonda,"iniciar",side_effect=iniciar):
            self.revisar(lambda d:d.confirmar.click())
        e.consultada(dict(r,hora="2026-12-28T01:05:00"))
        self.aguardar(lambda:e.fila)
        self.assertEqual(len(self.jobs),1)
        self.assertEqual([x[2] for x in self.eventos() if x[0]=="EL223"],[e.envio.chave])

    def test_perfil_trabalho_e_timeout_invalidam(self):
        e=self.abrir()
        e.real=True
        r=dict(nome=IMP.nome,estado="Simulação",quantidade=1,hora="2026-12-28T01:00:00",
               preferencias={"paper":1,"orient":1},trabalhos={"local":{"flags":0}},flags=0)
        self.assertEqual(estado_fila(r),estado_fila(dict(r,preferencias={"orient":1,"paper":1})))
        for delta in ({"preferencias":{"paper":2,"orient":1}},{"trabalhos":{"local":{"flags":2}}},
                      {"erro":"EL301"},{"nome":"Outra"},{"bloqueada":True},{"estado":"Pausada"}):
            def iniciar(opcoes):
                if not e.ultima_consulta:QTimer.singleShot(0,lambda:e.consultada(r))
            with patch.object(e.sonda,"iniciar",side_effect=iniciar) as mock:
                self.revisar(lambda d:d.confirmar.click())
                self.assertEqual(mock.call_count,2)
                self.assertEqual(mock.call_args_list[0],mock.call_args_list[1])
            self.assertTrue(e.ultima_consulta)
            e.consultada(dict(r,**delta))
            self.aguardar(lambda:e.sujo or e.worker)
            self.assertIsNone(e.snapshot)
            self.assertFalse(self.jobs)
        self.assertEqual(sum(1 for x in self.eventos() if x[0]=="EL222"),6)

    def test_recusa_nao_autoriza_despacho_posterior(self):
        e=self.abrir()
        self.revisar(lambda d:d.reject())
        e.despachar()
        self.assertFalse(self.jobs)
        self.assertIsNone(e.snapshot)

    def test_confirmacao_humana_independente(self):
        n=self.db.registrar("Enviado à fila","Fila Windows",1,2,1,2)
        chave=self.db.detalhes()[n]["chave"]
        self.db.registrar("Impressão confirmada pelo usuário","Confirmação manual",1,2,1,2,ref=n)
        ev=next(r for r in self.db.diagnosticos() if r[6]=="EL315")
        self.assertEqual((ev[7],ev[10],ev[11]),(chave[:12],"confirmado","Operador"))
        with self.assertRaises(ValueError):
            self.db.registrar("Impressão confirmada pelo usuário","Confirmação manual",1,2,1,2,ref=n)

    def test_falha_transacao_na_tentativa_sem_reuso(self):
        e=self.abrir()
        with self.db.db() as db:
            db.execute("""CREATE TRIGGER recusar BEFORE INSERT ON decisoes
                         WHEN NEW.decisao='solicitado' BEGIN SELECT RAISE(ABORT,'teste'); END""")
        self.revisar(lambda d:d.confirmar.click())
        self.assertIn("EL402",e.msg.text())
        self.assertNotIn("EL223",str(self.eventos()))
        self.assertNotIn("EL223",str(self.db.diagnosticos()))
        e.despachar()
        self.assertFalse(self.jobs)
        self.assertIsNone(e.permissao)
        self.assertIsNone(e.snapshot)
        with self.db.db() as db:db.execute("DROP TRIGGER recusar")
        self.aguardar(lambda:not e.enviar.isEnabled())
        self.revisar(lambda d:d.confirmar.click())
        self.assertEqual(len(self.jobs),1)

    def test_falha_escrita_bloqueia(self):
        e=self.abrir()
        with patch.object(self.db,"auditar",return_value=False):
            self.revisar(lambda d:d.confirmar.click())
        self.assertIn("EL402",e.msg.text())
        self.assertFalse(self.jobs)
        self.assertFalse(e.envio.usado)

    def test_adicionar_pdfs_ordenar_filtrar_revisar_e_repetir_conjunto(self):
        for tipos,nome in [((NF,),"fiscal.pdf"),((ET,LS),"envio.pdf")]:
            caminho=self.raiz/nome
            with pdf.open() as doc:
                for ref,n in [(A,1),(B,3)]:
                    for tipo in tipos:
                        pagina(doc,tipo,ref,itens=[("Kit com 2 peças",f"Cor {i}, M",f"DEMO-{i}",i+1) for i in range(n)])
                doc.save(caminho)
            self.j.incluir([caminho])
            self.aguardar(lambda:self.j.trabalho)
        self.assertEqual(len(self.j.lote.paginas),3)
        ini=self.p.inicio
        ini.busca.setText("FILTRO SEM RESULTADO")
        self.assertFalse(ini.visor.total)
        self.assertFalse(ini.imprimir_btn.isEnabled())
        imagem=ini.visor.folha.pixmap()
        self.assertTrue(imagem is None or imagem.isNull())
        ini.busca.setText(B)
        self.assertEqual(ini.tab.rowCount(),1)
        ini.visor.ir(1)
        ini.visor.mini.itens[2].click()
        self.assertEqual(ini.visor.indice,2)
        self.assertEqual(self.j.indice,2)
        self.assertTrue(ini.imprimir_btn.isEnabled())
        self.abrir(False)
        def conferir(d):
            self.assertEqual(d.visor.total,2)
            self.assertIn(B,d.visor.legenda.text())
            d.visor.ir(1)
            d.rolo.click()
            self.assertEqual(d.visor.indice,1)
            d.visor.ampliar(.25)
            self.assertEqual(d.visor.zoom,1.25)
            self.assertTrue(d.confirmar.isEnabled())
            d.confirmar.click()
        self.revisar(conferir)
        self.assertEqual(len(self.jobs),1)
        x=self.jobs[0]
        self.assertEqual(len(x),4)
        self.assertEqual(x[:2],x[2:])
        self.assertNotEqual(x[0],x[1])
        self.assertNotIn(B,str(self.eventos()))

