"""Falhas de manutenção. Substituições só no fonte temporário de teste."""
from pathlib import Path
import sys, unittest, tempfile, subprocess
v=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(v/"scripts"))
from build import compilar
class Manutencao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.t.cleanup)
        root=Path(cls.t.name)
        cls.exe=root/"diagnostico.exe"
        s=(v/"instalador/Operacoes.cs").read_text("utf8")
        s=s[:s.index("    public static string Registro")] + """
    public static string Registro(string nome){return "";}
    public static bool Admin(){return false;}
""" + s[s.index("    public static string Hash"):]
        s=s[:s.index("    public static void Verificar")] + """
    public static void Verificar(string p,bool remover){}
    public static int teste;
    static int Executar(string caminho,string args,bool elevar){
        if(teste==1223)throw new System.ComponentModel.Win32Exception(1223);
        return teste;
    }
""" + s[s.index("    static string MSI"):]
        s=s[:s.index("    public static int InstalarElevado")] + """
    public static int InstalarElevado(string folha){throw new Exception();}
""" + s[s.index("    public static string Situacao"):]
        s=s[:s.index("    public static void RegistrarEtapa")]+"""
    public static void RegistrarEtapa(int fase,string texto,Exception ex=null){}
""" +s[s.index("    static int Codigo"):]
        s=s[:s.index("    static string Id(")]+"""
    public static int Main(string[] a){
        teste=int.Parse(a[0]);
        try{
            int rc=Aplicar(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"ausente"),true);
            return rc==int.Parse(a[1]) && Restos==(a.Length==3)?0:2;
        }catch(InvalidOperationException e){return e.Message.Contains(a[1])?0:1;}
    }
}
"""
        assert "Process.Start(" not in s and "File.Delete(" not in s
        f=root/"Caso.cs";f.write_text(s,"utf8")
        compilar(cls.exe,[f,v/"build/Pacote.cs"])
    def caso(self,rc,esperado,*args):
        self.assertEqual(subprocess.run([self.exe,str(rc),str(esperado),*args],timeout=8).returncode,0)
    def test_helper_sem_admin(self):self.caso(0x10141509,"identidade administrativa")
    def test_retorno_antigo_nao_inventa_msi(self):self.caso(13,"Início do MSI não confirmado")
    def test_13_nativo(self):self.caso(0x2000000d,"Windows Installer • código 13")
    def test_cancelamento_uac(self):self.caso(1223,"Autorização cancelada")
    def test_falha_msi(self):self.caso(0x20000000+1603,"Instalação interrompida")
    def test_reinicio(self):self.caso(0x20000000+3010,3010)
    def test_limpeza_separada(self):self.caso(0x60000000,0,"limpeza")
    def test_residuo_mais_falha(self):self.caso(0x60000000+1618,"Limpeza pendente")
if __name__=="__main__":unittest.main(verbosity=2)

