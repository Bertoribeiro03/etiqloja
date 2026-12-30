"""Fila totalmente simulada. Nenhum teste chama o spooler para enviar dados."""
import os
import sys
import time
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from itertools import combinations

os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from test_expedicao import A,B,C,pagina,ET,NF,LS,pdf
from test_v2 import lista
from montagem import Modelo
from lote import processar,Lote,Pagina
from leitura import TIPOS
from plano import selecionar,Opcoes,construir,conferir_plano,Envio,imagens_fila,sinal
from dados import Dados,gravar,local,nuvem
from windows_print import Impressora,Dispositivo,transferir,preparar
from PIL import Image
from app import Janela
from estudio import Estudio
from historico import Historico


IMP=Impressora("Fila sintética",True,resolucoes=((203,203),),termica=True)
DEV=Dispositivo((203,203),(799,1199),(0,0,0,0),(0,0),(99.97,150.02))
ARGS=(IMP,(100,150),False,0,1,None)


class Casos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory()
        cls.path=Path(cls.tmp.name)/"fontes.pdf"
        with pdf.open() as d:
            for t in (NF,ET,LS):
                for r in (B,A):
                    pagina(d,t,r,itens=lista(12) if r==B else lista(1))
            d.save(cls.path,deflate=True)
        cls.l=processar([cls.path])
        assert len(cls.l.validos)==2 and cls.l.complementares>=2
        cls.individual=selecionar(cls.l,"Volumes",A)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db=Dados(temp.name)

    def test_sete_combinacoes_sem_exigir_outras_fontes(self):
        for n in range(1,4):
            for fontes in combinations(TIPOS,n):
                with self.subTest(fontes=fontes):
                    path=self.db.base/"entrada.pdf"
                    with pdf.open() as doc:
                        for t in fontes:
                            pagina(doc,t,A)
                        doc.save(path,deflate=True)
                    lote=processar([path],modelo=Modelo(fontes))
                    self.assertEqual(list(lote.validos),[A],lote.retidos)
                    self.assertEqual(bool(lote.itens),LS in fontes)
                    self.assertEqual(len(lote.paginas),1)
                    self.assertEqual(lote.provas[A][0],3*int(ET in fontes)+int(NF in fontes))
                    self.assertEqual(bool(lote.modelo.avisos),n<3)
        with self.assertRaises(ValueError):
            Modelo(())

    def test_documento_omitido_nao_chama_ocr(self):
        with patch("leitura.ocr",side_effect=AssertionError) as mock:
            self.assertEqual(len(processar([self.path],modelo=Modelo((LS,))).validos),2)
            mock.assert_not_called()

    def test_documentos_separados(self):
        l=processar([self.path],modelo=Modelo(TIPOS,True))
        self.assertEqual(l.totais,self.l.totais)
        self.assertEqual([p.tipo for p in l.paginas if p.rastreio==A],[ET,NF,"Lista 1/1"])
        self.assertEqual(l.indices(B),list(range(len(l.indices(B)))))
        self.assertEqual(sum(map(len,l.regioes)),8)
        self.assertFalse(conferir_plano(construir(l,selecionar(l),Opcoes())).erros)

    def test_selecao_ordinal_e_complementos(self):
        s=selecionar(self.l,"Atual",atual=1)
        self.assertEqual(s.principais,0)
        self.assertIn(1,s.faltantes)
        self.assertEqual(s.volumes,(B,))
        self.assertEqual(selecionar(self.l,"Volumes","1").indices,tuple(self.l.indices(B)))
        self.assertEqual(selecionar(self.l,"Volumes","2,1").indices,tuple(range(len(self.l.paginas))))
        self.assertEqual(selecionar(self.l,"Páginas","1,3-4").indices,(0,2,3))
        self.assertEqual(selecionar(self.l,"Páginas","1-3").rotulo,"1-3")
        outro=Lote(paginas=[Pagina(str(i//2),i//2+1,1+i%2,2,"","") for i in range(50)])
        self.assertEqual(selecionar(outro,"Páginas","44").volumes,("21",))

    def test_invalida(self):
        for s in ("","0","3-1","1,1","1-3,3","44","1,","3.2","-1","1:2"):
            with self.assertRaises(ValueError):
                selecionar(self.l,"Páginas",s)
        with self.assertRaises(ValueError):
            selecionar(self.l,"Volumes",A+",2")
        with self.assertRaisesRegex(ValueError,"retido"):
            selecionar(Lote(paginas=self.l.paginas,retidos={C:"erro"}),"Volumes",C)

    def test_tamanho_orientacao_e_escala(self):
        for op in (Opcoes(),Opcoes(paisagem=True),Opcoes((100,140),ajustar=True),
                   Opcoes((210,297),por_face=2),Opcoes(margem=3,x=.3,y=-.3,ajustar=True)):
            with self.subTest(op=op):
                p=conferir_plano(construir(self.l,self.individual,op))
                self.assertFalse(p.erros,p.erros)
                with pdf.open(stream=p.exportar(),filetype="pdf") as doc:
                    for med,v in zip((doc[0].rect.width,doc[0].rect.height),op.mm):
                        self.assertAlmostEqual(med*25.4/72,v,3)

    def test_bloqueios(self):
        for kwargs in (dict(copias=0),dict(copias=100),dict(duplex=2),dict(por_face=4),dict(margem=2)):
            with self.assertRaises(ValueError):
                Opcoes(**kwargs)
        for op in (Opcoes((100,140)),Opcoes((80,100),ajustar=True),Opcoes(margem=5)):
            with self.assertRaises(ValueError):
                construir(self.l,self.individual,op)
        with self.assertRaises(ValueError):
            construir(self.l,self.individual,Opcoes(),Dispositivo((203,203),(799,1199),(5,5,5,5),(40,40),(100,150)))
        self.assertTrue(sinal(Image.new("L",(200,40),240),"Code128",203))

    def test_folhas_e_duplex(self):
        p=construir(self.l,selecionar(self.l),Opcoes((210,297),copias=3,por_face=2,duplex=2))
        self.assertEqual(p.folhas,3*((len(p.faces)+1)//2))
        p=conferir_plano(construir(self.l,self.individual,Opcoes((210,297),copias=2,duplex=2)))
        with pdf.open(stream=p.exportar(),filetype="pdf") as d:
            self.assertEqual(len(d),3)
            self.assertEqual(d[1].get_text(),"")
        self.assertEqual(p.folhas,2)

    def test_fila_simulada_cancelar_erro_e_clique_duplo(self):
        p=conferir_plano(construir(self.l,self.individual,Opcoes(copias=2),DEV))
        self.assertFalse(p.erros,p.erros)
        recebidas=[]
        envio=Envio(p,ARGS,self.db,lambda args,dev,imagens:recebidas.extend(im.size for im in imagens))
        self.assertFalse(envio.executar(False))
        self.assertFalse(recebidas)
        self.assertTrue(envio.executar(True))
        self.assertEqual(recebidas,[DEV.pixels]*2)
        with self.assertRaises(ValueError):
            envio.executar(True)
        def falhar(*args):
            raise OSError("sensível")
        ruim=Envio(p,ARGS,self.db,falhar)
        with self.assertRaises(OSError):
            ruim.executar(True)
        with self.assertRaises(ValueError):
            ruim.executar(True)
        self.assertEqual([r[2] for r in self.db.listar()],["Erro","Enviado à fila","Cancelado"])

    def test_gdi_sem_enviar_e_sem_iniciar_documento(self):
        with patch("windows_print.desenhar",return_value=1199) as mock,patch("windows_print.iniciar") as start:
            transferir(1,Image.new("L",DEV.pixels,255),DEV)
            raw=mock.call_args.args[9]
            self.assertEqual(len(raw),800*1199)
            start.assert_not_called()
        with self.assertRaisesRegex(ValueError,"indisponível"):
            with preparar(Impressora("Simulada",bloqueada=True),(100,150)):
                self.fail("Não deve consultar a fila")

    def test_falha_de_codigo_e_bloqueio(self):
        p=construir(self.l,self.individual,Opcoes(),DEV)
        p.regioes[0][0][1].valor=C
        conferir_plano(p)
        self.assertTrue(p.erros)
        with self.assertRaises(ValueError):
            p.exportar()
        with self.assertRaises(ValueError):
            Envio(p,ARGS,self.db,lambda *args:self.fail()).executar(True)

    def test_historico_privado(self):
        nome="Fila privada"
        j=self.db.registrar("Enviado à fila","Fila Windows",1,2,1,2,nome)
        self.assertIsNone(self.db.listar()[0][8])
        self.db.registrar("Impressão confirmada pelo usuário","Confirmação manual",1,2,1,2,ref=j)
        with self.assertRaises(ValueError):
            self.db.registrar("Impressão confirmada pelo usuário","Confirmação manual",ref=j)
        self.db.definir("nome_fila",True)
        self.db.registrar("Enviado à fila","Fila Windows",1,1,1,1,nome)
        self.assertEqual(self.db.listar()[0][8],nome)
        out=self.db.relatorio()
        for dado in (nome,A,B,str(self.path),"sensível"):
            self.assertNotIn(dado,out.read_text(encoding="utf-8-sig"))
        with self.assertRaises(ValueError):
            self.db.registrar("Erro",A)
        self.db.limpar()
        self.assertEqual(self.db.listar(),[])
        self.assertTrue(out.exists())

    def test_retencao_e_arquivos(self):
        self.db.registrar("Erro","Falha ao gravar")
        with self.db.db() as db:
            db.execute("UPDATE eventos SET data='2000-01-01 00:00:00'")
        self.assertEqual(self.db.listar(),[])
        self.assertNotEqual(gravar(self.db.base,"Teste",b"a"),gravar(self.db.base,"Teste",b"b"))
        with self.assertRaises(ValueError):
            gravar(self.db.base,"../Teste",b"a")
        with self.assertRaises(OSError):
            local(r"\\servidor\pasta")
        self.assertTrue(nuvem(Path("C:/OneDrive/Documentos")))

    def test_interface_sem_fila_e_com_fila_simulada(self):
        app=QApplication.instance() or QApplication([])
        j=Janela(self.db)
        j.lote=self.l
        j.atualizar()
        def aguarde(e):
            t=time.monotonic()
            while e.sujo or e.worker or e.fila:
                app.processEvents()
                time.sleep(.015)
                self.assertLess(time.monotonic()-t,35)
        e=Estudio(j,impressoras=[])
        e.show()
        aguarde(e)
        self.assertFalse(e.enviar.isEnabled())
        self.assertTrue(e.pdf.isEnabled())
        e.modo.setCurrentIndex(2)
        e.entrada.setText("44")
        aguarde(e)
        self.assertFalse(e.pdf.isEnabled())
        e.reject()
        jobs=[]
        with patch("estudio.consultar_area",return_value=DEV),patch("windows_print.iniciar") as inicio:
            e=Estudio(j,impressoras=[IMP],backend=lambda a,d,imgs:jobs.append(sum(1 for _ in imgs)))
            e.show()
            e.modo.setCurrentIndex(1)
            aguarde(e)
            self.assertTrue(e.plano.sel.faltantes)
            e.completar.click()
            aguarde(e)
            self.assertFalse(e.plano.sel.faltantes)
            self.assertIn("rastreios",e.instrucao.text())
            e.prox.click()
            self.assertEqual(e.indice,1)
            e.guardar()
            self.assertTrue(self.db.obter("perfil/"+IMP.nome))
            with patch("estudio.perguntar",return_value=True):
                e.enviar.click()
                e.enviar.click()
                aguarde(e)
            self.assertEqual(jobs,[len(self.l.indices(B))])
            inicio.assert_not_called()
            e.reject()
        h=Historico(j)
        self.assertEqual(h.tabela.rowCount(),1)
        h.reject()
        j.close()


if __name__=="__main__":
    unittest.main()
