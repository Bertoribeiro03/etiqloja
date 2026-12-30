using System;
using System.IO;
using System.Linq;
using System.Text;
using O=Operacoes;
class Perfil {
    static int n;
    static void Exigir(bool b){n++;if(!b)throw new Exception();}
    static string Criar(string dir,string nome,string conteudo){
        string p=Path.Combine(dir,nome);
        Directory.CreateDirectory(dir);
        File.WriteAllText(p,conteudo,new UTF8Encoding(false));return p;
    }
    [STAThread] public static int Main(){
        try {
            Exigir(O.VersaoVC("v14.52.37025.0") && O.VersaoVC("14.51.36247.0"));
            Exigir(!O.VersaoVC("14.51.36246.0") && !O.VersaoVC(null) && !O.VersaoVC("x64"));
            Exigir(!O.VersaoVC("14.40.33810.0") && !O.VersaoVC("15.0.0.0"));
            if(!O.Local.StartsWith(AppDomain.CurrentDomain.BaseDirectory)||!O.Documentos.StartsWith(AppDomain.CurrentDomain.BaseDirectory)||O.Admin())return 100;
            foreach(var bad in new[]{@"..\invalido",@"EtiqLoja\arquivo","EtiqLoja:ADS","EtiqLoja. ","Outra","EtiqLoja-Loja 2"}){
                bool barred=false;
                try{O.Destino(bad);}catch(InvalidOperationException){barred=true;}
                Exigir(barred);
            }
            Exigir(O.Destino("EtiqLoja-Loja2")==Path.Combine(O.Programas,"EtiqLoja-Loja2"));
            string alvo=AppDomain.CurrentDomain.BaseDirectory;
            File.Copy(System.Reflection.Assembly.GetExecutingAssembly().Location,Path.Combine(alvo,"EtiqLoja.exe"));
            foreach(bool desktop in new[]{true,false}){
                Exigir(O.Link(desktop).StartsWith(alvo));
                O.Atalho(alvo,desktop,true,false);
                O.Atalho(alvo,desktop,true,false);
                Exigir(File.Exists(O.Link(desktop)));
                Exigir(Encoding.Unicode.GetString(File.ReadAllBytes(O.Link(desktop))).Contains("EtiqLoja.Desktop") ||
                       Encoding.Unicode.GetString(File.ReadAllBytes(O.Link(desktop)),1,(int)new FileInfo(O.Link(desktop)).Length-1).Contains("EtiqLoja.Desktop"));
                O.Atalho(alvo,desktop,false,true);
                Exigir(!File.Exists(O.Link(desktop)));
            }
            Exigir(!O.Valido("termos")&&!O.Valido("privacidade"));
            O.Registrar("termos");
            Exigir(O.Valido("termos")&&!O.Valido("privacidade"));
            string p=Directory.GetFiles(Path.Combine(O.Local,"Ciencia")).Single();
            string inicial=File.ReadAllText(p);
            O.Registrar("termos");
            Exigir(File.ReadAllText(p)==inicial);
            Exigir(File.ReadAllLines(p)[1]=="0.5");
            var linhas=File.ReadAllLines(p);
            linhas[1]="0.4";
            File.WriteAllLines(p,linhas);
            Exigir(!O.Valido("termos"));
            O.Registrar("termos");O.Registrar("privacidade");
            Exigir(O.Valido("termos")&&O.Valido("privacidade"));
            string dados="SQLite format 3\0teste";
            string pref=Criar(Path.Combine(O.Local,"Configuracoes"),"perfis_v3.sqlite",dados);
            string historico=Criar(Path.Combine(O.Local,"Historico"),"eventos_v3.sqlite",dados);
            string outro=Criar(Path.Combine(O.Local,"Historico"),"terceiro.sqlite",dados);
            string mdk=Criar(Path.Combine(O.Local,"Diagnostico"),"mdk006_v55.sqlite",dados);
            string pasta=Path.Combine(O.Documentos,"PDFs");
            string nome="EtiqLoja_2026-12-28_13-30-11_234567_Prova_100x150_123abc.pdf";
            string original=Criar(pasta,nome,"amostra");
            string copia=Criar(pasta,nome.Replace("abc","fff"),"alterado");
            string sem=Criar(pasta,nome.Replace("abc","000"),"amostra");
            string externo=Criar(Path.Combine(O.Documentos,"externo"),nome,"amostra");
            string hash;
            using(var s=File.OpenRead(original))hash=O.Hash(s);
            foreach(string c in new[]{original,copia})
                Criar(Path.Combine(O.Local,"Exportacoes"),Path.GetFileName(c)+".sha256",hash);
            O.Limpar(false,false,false);
            Exigir(new[]{pref,historico,mdk,original,copia,sem,externo}.All(File.Exists));
            O.Limpar(false,false,true);
            Exigir(!File.Exists(original)&&File.Exists(copia)&&File.Exists(sem)&&File.Exists(externo));
            Exigir(File.Exists(pref)&&File.Exists(historico)&&File.Exists(mdk));
            O.Limpar(false,true,false);
            Exigir(!File.Exists(historico)&&!File.Exists(mdk)&&File.Exists(pref)&&File.Exists(outro));
            Exigir(O.Valido("privacidade"));
            O.Limpar(true,false,false);
            Exigir(!O.Valido("privacidade")&&!O.Valido("termos")&&!File.Exists(pref)&&File.Exists(outro));
            return 0;
        }catch(Exception ex){File.WriteAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"falha.txt"),n+" "+ex.GetType().Name+" "+ex.Message);return 1;}
    }
}
