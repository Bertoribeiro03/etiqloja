"""Proteções isoladas. Somente insumos sintéticos."""
import io
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from threading import Event, Timer
from contextlib import contextmanager

import dependencias as dep
import isolamento as iso
import privacidade as priv
from dados import Dados, gravar
from limites_windows import limitar
from lote import Ajuste, Modelo, processar
from protocolo import receber, item, decodificar, codificar
from test_expedicao import pdf, pagina, A, B, ET, LS, NF


@contextmanager
def filho(fonte):
    p=subprocess.Popen([sys._base_executable,"-I","-S","-B","-c",fonte],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        yield p
    finally:
        if p.poll() is None:p.kill()
        p.wait(5)
        p.stdout.close()
        p.stdin.close()


class Seguranca(unittest.TestCase):
    def setUp(self):
        self.base=Path(self.enterContext(TemporaryDirectory()))
        self.arq=self.base/"teste.pdf"
        self.arq.write_bytes(b"%PDF-1.7\nincompleto")
        for alvo in ("sonda.Sonda.iniciar","windows_print.iniciar","plano.enviar_gdi"):
            self.enterContext(patch(alvo,side_effect=AssertionError))

    def ler(self,**kwargs):
        return iso.processar_isolado([self.arq],lambda *a:None,Ajuste(),lambda i:2,lambda v:True,Modelo(),**kwargs)

    def test_memoria_e_fechamento_job(self):
        with filho("import sys;sys.stdin.buffer.read(1)\ntry: bytearray(128*1024**2)\nexcept MemoryError: print('limite')") as p:
            with limitar(p,64*1024**2,10) as info:
                self.assertEqual(info.total,64*1024**2)
                p.stdin.write(b"x")
                p.stdin.flush()
                self.assertEqual(p.wait(8),0)
                self.assertEqual(p.stdout.read().strip(),b"limite")
        with filho("import time;print('ativo',flush=True);time.sleep(30);print('concluido')") as p:
            with limitar(p) as info:
                self.assertEqual(info.base.ativos,1)
                self.assertEqual(info.base.tempo,240*10**7)
                self.assertEqual(p.stdout.readline().strip(),b"ativo")
                self.assertIsNone(p.poll())
            # No Windows, a terminação por fechamento do job pode retornar zero.
            inicio=time.monotonic()
            p.wait(5)
            self.assertLess(time.monotonic()-inicio,5)
            self.assertEqual(p.stdout.read(),b"")

    def test_cpu(self):
        with filho("import sys;sys.stdin.buffer.read(1)\nwhile True: pass") as p:
            with limitar(p,128*1024**2,1):
                p.stdin.write(b"x")
                p.stdin.flush()
                self.assertNotEqual(p.wait(15),0)

    def test_timeout_cancelamento_limpeza(self):
        antes=set(self.base.iterdir())
        with self.assertRaises(TimeoutError):self.ler(prazo=.001)
        cancelar=Event()
        timer=Timer(.12,cancelar.set)
        timer.start()
        with self.assertRaises(InterruptedError):self.ler(cancelado=cancelar.is_set)
        timer.join()
        self.assertEqual(set(self.base.iterdir()),antes)

    def test_sem_limite_nao_inicia_leitura(self):
        with patch("isolamento.limitar",side_effect=OSError),patch("isolamento.conversar") as falar:
            with self.assertRaises(OSError):self.ler()
            falar.assert_not_called()

    def test_protocolo_e_bloqueio_de_rede(self):
        from leitor_isolado import sem_rede
        for op in ("socket.connect","socket.getaddrinfo","subprocess.Popen"):
            with self.assertRaises(PermissionError):sem_rede(op,())
        for pacote in (b"",b"\xff"*4,b"\0\0\0\3NaN",b"\0\0\0\x0d"+b'{"a":1,"a":2}'):
            with self.assertRaises(ValueError):receber(io.BytesIO(pacote))
        with self.assertRaises(ValueError):item(["a","b","","",True,None])

    def test_malformado_fechado(self):
        anterior=self.arq.read_bytes()
        l=self.ler()
        self.assertFalse(l.dados or l.validos)
        self.assertTrue(l.avulsos)
        self.assertEqual(self.arq.read_bytes(),anterior)

    def test_equivalencia_itens_copias_visuais(self):
        with pdf.open() as d:
            for tipo in (NF,ET,LS):
                for r in (A,B):
                    itens=[("Caixa","Verde, G" if r==A else "Azul, G","ABC",1)]
                    if r==B:itens+=[("Kit 2 peças","Rosa, P","XYZ",2),("Unidade","Preta, G","XP",3)]
                    pagina(d,tipo,r,itens=itens)
            d.save(self.base/"bruto.pdf")
        self.arq=self.base/"bruto.pdf"
        l=self.ler()
        ref=processar([self.arq],perguntar=lambda i:2,confirmar_conflito=lambda v:True)
        self.assertEqual(len(l.paginas),3)
        for k in ("totais","validos","provas","paginas","regioes","avisos","retidos","arquivos"):
            self.assertEqual(getattr(l,k),getattr(ref,k))
        with pdf.open(stream=l.dados,filetype="pdf") as x,pdf.open(stream=ref.dados,filetype="pdf") as y:
            for a,b in zip(x,y,strict=True):
                for dpi in (203,300,600):
                    self.assertEqual(a.get_pixmap(dpi=dpi).digest,b.get_pixmap(dpi=dpi).digest)
        meta=json.loads(json.dumps(codificar(l)))
        meta[-1]="0"*64
        with self.assertRaises(ValueError):decodificar(meta,io.BytesIO(l.dados),[self.arq],Modelo())

    def test_local_restrito_e_dono(self):
        db=Dados(self.base)
        alvo=gravar(db.base,"teste",b"demonstracao")
        priv.arquivo_privado(alvo)
        self.assertTrue(db.arq.is_file())
        for dono,perms in (("outro",[]),("eu",[("S-1-1-0",1)]),("eu",[("outro",2)])):
            with self.assertRaises(PermissionError):priv.politica(dono,perms,"eu")
        with patch("privacidade.usuario",return_value="outro"):
            with self.assertRaises(PermissionError):Dados(self.base)
        self.assertEqual(alvo.read_bytes(),b"demonstracao")

    def test_caminhos_e_links(self):
        for p in (self.base/"OneDrive"/"doc",self.base/".."/"outra",self.base/"arquivo:outro",
                  r"\\recusado\pasta",self.base/"NUL"):
            with self.assertRaises(PermissionError):priv.caminho(p)
        outro=self.base/"link"
        outro.hardlink_to(self.arq)
        with self.assertRaises(PermissionError):priv.caminho(self.arq)
        with patch.dict(os.environ,{"OneDrive":str(self.base)}):
            with self.assertRaises(PermissionError):priv.caminho(self.base/"filho")

    def test_juncao_temporaria(self):
        import _winapi
        real=self.base/"real"
        real.mkdir()
        link=self.base/"atalho"
        _winapi.CreateJunction(str(real),str(link))
        try:
            self.assertTrue(link.is_junction())
            with self.assertRaises(PermissionError):priv.caminho(link/"teste")
        finally:
            link.rmdir()

    def test_lock_e_adulteracao(self):
        self.assertEqual(len(dep.verificar()),13)
        falso=self.base/"lock"
        falso.write_text(dep.LOCK.read_text().replace("sha256:","sha256:0",1))
        with patch.object(dep,"LOCK",falso):
            with self.assertRaises(ValueError):dep.verificar()
