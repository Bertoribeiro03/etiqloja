"""Bancada de configuração e manutenção. Exclusivamente arquivos temporários."""
from pathlib import Path
import os,sys,subprocess,hashlib,sqlite3,shutil,json,unittest,tempfile
from types import SimpleNamespace
from unittest.mock import patch
from concurrent.futures import Future
v=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(v/"src"),str(v/"scripts")]
os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QCheckBox,QPushButton,QLabel,QMessageBox
from PySide6.QtTest import QTest
import dados,perfil_v6,versoes
from build import compilar
qt=QApplication([])
def resumo(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class Versoes(unittest.TestCase):
    def release(self,v="7.0.1",**campos):
        return dict(tag_name="v"+v,draft=False,prerelease=False,html_url=versoes.SITE+"v"+v,
                    body="Alterações locais")|campos

    def test_ordenacao(self):
        self.assertTrue(versoes.avaliar(self.release("7.10.0"),"7.9.0").link)
        self.assertEqual(versoes.avaliar(self.release()).mensagem,"Você está atualizado")
        self.assertIn("posterior",versoes.avaliar(self.release("6.0.2")).mensagem)

    def test_previas(self):
        for x in [dict(draft=True),dict(prerelease=True)]:
            r=versoes.avaliar(self.release("8.0.0",**x))
            self.assertFalse(r.link or r.versao)

    def test_invalido(self):
        for x in ("7..1","7.2.0.exe","7.1.03","../1","7.0.1-beta"):
            with self.assertRaises(ValueError):versoes.avaliar(self.release(x))
        for x in [dict(html_url="https://example.org"),dict(tag_name=None),dict(draft=0)]:
            with self.assertRaises(ValueError):versoes.avaliar(self.release(**x))

    def test_respostas(self):
        with patch("versoes.HTTPSConnection") as http:
            r=http.return_value.getresponse.return_value.__enter__.return_value
            r.getheader.return_value=None
            for status,esperado in ((404,"404"),(429,"Limite"),(500,"indisponível"),(403,"403"),(302,"302")):
                r.status=status
                self.assertIn(esperado,versoes.consultar().mensagem)
            r.status=200
            for bruto in [b"{}",b"x"*(versoes.MAXIMO+1),b"null"]:
                r.read.return_value=bruto
                self.assertIn("inválida",versoes.consultar().mensagem)
            r.read.return_value=json.dumps(self.release("8.1.0")).encode()
            self.assertEqual(versoes.consultar().link,versoes.SITE+"v8.1.0")
            args,kwargs=http.return_value.request.call_args
            self.assertEqual(args,("GET","/repos/Bertoribeiro03/etiqloja/releases/latest"))
            self.assertEqual(set(kwargs["headers"]),{"User-Agent","Accept"})
            for erro,esperado in [(TimeoutError(),"esgotado"),(OSError(),"Rede")]:
                http.return_value.request.side_effect=erro
                self.assertIn(esperado,versoes.consultar().mensagem)

    def tela(self):
        p=QWidget()
        versoes.montar(p,QVBoxLayout(p))
        p.show()
        qt.processEvents()
        self.addCleanup(p.close)
        return p

    def test_somente_manual_e_limite(self):
        with patch("versoes.consultar",return_value=versoes.avaliar(self.release("8.0.0"))) as obter:
            p=self.tela()
            self.assertIsNone(p.findChild(QCheckBox))
            obter.assert_not_called()
            go,_,abrir=p.findChildren(QPushButton)
            go.click()
            QTest.qWait(310)
            go.click()
            obter.assert_called_once()
            self.assertTrue(abrir.isVisible())
            self.assertIn("Nova versão disponível",p.findChild(QLabel).text())
            with patch("versoes.QDesktopServices.openUrl") as link:
                link.assert_not_called()
                abrir.click()
                self.assertEqual(link.call_args.args[0].toString(),versoes.SITE+"v8.0.0")

    def test_cancelamento_e_timeout(self):
        with patch("versoes.Thread"):
            for cancelar in (False,True):
                p=self.tela()
                go,cancel,_=p.findChildren(QPushButton)
                go.click()
                if cancelar:cancel.click()
                else:p.inicio_busca-=12
                QTest.qWait(230)
                self.assertIsNone(p.pedido)
                self.assertIn("cancelada" if cancelar else "esgotado",p.findChild(QLabel).text())

class Dados(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name)
        self.docs=self.root/"Documentos"
        self.docs.mkdir(mode=0o700)
        self.local=self.root/"Local"
        self.local.mkdir(mode=0o700)
        for obj in (patch.dict(os.environ,LOCALAPPDATA=str(self.local)),patch("PySide6.QtCore.QStandardPaths.writableLocation",return_value=str(self.docs))):
            obj.start()
            self.addCleanup(obj.stop)
    def migrar(self,base):
        antiga=dados.Dados(base/"EtiqLoja")
        antiga.definir("tema","escuro")
        antiga.definir("mdk_beta","indisponivel")
        antiga.definir("perfil/Modelo",dict(x=0,y=0,margem=2.5,duplex=1,dpi=203))
        anterior=antiga.base/"Configuracoes/perfis_v3.sqlite"
        h=resumo(anterior)
        nova=dados.Dados()
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes),patch.object(QMessageBox,'warning',side_effect=AssertionError):
            perfil_v6.oferecer(nova)
        self.assertEqual(h,resumo(anterior))
        self.assertEqual(nova.obter("tema"),"escuro")
        self.assertEqual(nova.obter("perfil/Modelo")["dpi"],203)
        self.assertIsNone(nova.obter("mdk_beta"))
        with patch.object(QMessageBox,'question',side_effect=AssertionError):perfil_v6.oferecer(nova)
    def test_migrar_documentos(self):self.migrar(self.docs)
    def test_migrar_local(self):self.migrar(self.local)
    def test_falha_transacional(self):
        antiga=dados.Dados(self.docs/"EtiqLoja")
        antiga.definir("tema","escuro")
        with antiga.db(True) as db:db.execute("insert into preferencias values ('avatar','{')")
        nova=dados.Dados()
        with self.assertRaises(ValueError):perfil_v6.importar(nova,antiga.base/"Configuracoes/perfis_v3.sqlite")
        self.assertIsNone(nova.obter("tema"))
    def test_backup_restauracao(self):
        d=dados.Dados()
        d.definir("tema","escuro")
        p=d.base/"Configuracoes/perfis_v3.sqlite"
        copia=p.with_suffix(".copia")
        shutil.copyfile(p,copia)
        h=resumo(copia)
        d.definir("tema","claro")
        shutil.copyfile(copia,p)
        self.assertEqual(resumo(p),h)
        self.assertEqual(dados.Dados().obter("tema"),"escuro")
    def test_recibos(self):
        d=dados.Dados()
        p=dados.gravar(d.documentos/"PDFs","Prova_100x150",b"ficticio")
        self.assertEqual((d.base/"Exportacoes"/(p.name+".sha256")).read_text("ascii"),resumo(p))
        self.assertTrue(p.is_relative_to(self.docs))
        self.assertTrue(d.base.is_relative_to(self.local))
        dados.gravar(self.docs/"outra","Amostra",b"externo")
        self.assertEqual(len(list((d.base/"Exportacoes").iterdir())),1)
    def test_assistente_cria_e_limpa_categorias(self):
        s=(v/"instalador/Operacoes.cs").read_text("utf8")
        for folder,alias in [("LocalApplicationData","local"),("MyDocuments","docs")]:
            s=s.replace("Environment.GetFolderPath(Environment.SpecialFolder."+folder+")",'Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"'+alias+'")')
            (self.root/alias).mkdir(mode=0o700,exist_ok=True)
        s=s.replace("Environment.GetFolderPath(desktop?Environment.SpecialFolder.DesktopDirectory:Environment.SpecialFolder.Programs)",'Path.Combine(AppDomain.CurrentDomain.BaseDirectory,desktop?"docs":"local")')
        assert "SpecialFolder.DesktopDirectory" not in s
        assert "SpecialFolder.LocalApplicationData" not in s and "SpecialFolder.MyDocuments" not in s
        f=self.root/"Operacoes.cs"
        f.write_text(s,'utf8')
        alvo=self.root/"verificacao.exe"
        jur=v/"src/assets/juridico"
        compilar(alvo,[v/"testes/Perfil.cs",f,v/"build/Pacote.cs"],dict(termos=jur/"EtiqLoja_Termos_de_Uso.md",privacidade=jur/"EtiqLoja_Politica_de_Privacidade.md"))
        rc=subprocess.run([alvo],timeout=12,cwd=self.root).returncode
        self.assertEqual(rc,0,(self.root/"falha.txt").read_text("utf8") if (self.root/"falha.txt").exists() else "falha")
if __name__=="__main__":unittest.main(verbosity=2)

