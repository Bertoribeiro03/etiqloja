using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Diagnostics;
using Microsoft.Win32;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Globalization;

internal static class Operacoes {
    internal const string VersaoDocumentos="0.5";
    const string chave=@"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\EtiqLoja.Desktop";
    public static readonly string Programas=Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
    public static readonly string Local=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),@"EtiqLoja\V6");
    public static readonly string Documentos=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),@"EtiqLoja\V6");
    public static string Registro(string campo) {
        using(var k=Registry.LocalMachine.OpenSubKey(chave))return k==null?"":Convert.ToString(k.GetValue(campo,""));
    }
    public static bool Admin() {
        return new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator);
    }
    public static string Hash(Stream f) {
        using(var a=SHA256.Create())return BitConverter.ToString(a.ComputeHash(f)).Replace("-","").ToLowerInvariant();
    }
    public static Stream Recurso(string nome) {
        var s=Assembly.GetExecutingAssembly().GetManifestResourceStream(nome);
        if(s==null)throw new InvalidDataException("Recurso ausente. Obtenha o pacote completo.");
        return s;
    }
    public static string Texto(string nome) {
        using(var r=new StreamReader(Recurso(nome),new UTF8Encoding(false,true)))return r.ReadToEnd();
    }
    static void Exigir(bool cond,string causa) {if(!cond)throw new InvalidOperationException(causa);}
    public static string Destino(string nome) {
        Exigir(Regex.IsMatch(nome,@"\AEtiqLoja(?:-[a-zA-Z0-9]{1,18})?\z"),"Use EtiqLoja ou EtiqLoja seguido de hífen e até 18 letras ou números.");
        var path=Path.Combine(Programas,nome);
        Exigir(Path.IsPathRooted(path)&&Path.GetFullPath(path)==path,"Diretório de programas inválido.");
        return path;
    }
    public static string Existente() {
        string d=Registro("InstallLocation").TrimEnd('\\');
        if(d=="")return "";
        Exigir(string.Equals(d,Destino(Path.GetFileName(d)),StringComparison.OrdinalIgnoreCase),"Instalação anterior fora da pasta prevista. Confira o registro do produto.");
        return d;
    }
    public static void SemLinks(string p) {
        var raiz=Path.GetPathRoot(p);
        Exigir(raiz.Length==3 && new DriveInfo(raiz).DriveType==DriveType.Fixed && Path.GetFullPath(p)==p,"Use um caminho local.");
        string atual=raiz;
        foreach(string parte in p.Substring(3).Split('\\')){
            atual=Path.Combine(atual,parte);
            try{Exigir((File.GetAttributes(atual)&FileAttributes.ReparsePoint)==0,"Não são permitidos vínculos ou pastas redirecionadas.");}
            catch(FileNotFoundException){break;}catch(DirectoryNotFoundException){break;}
        }
    }
    internal const string RequisitoVC="O EtiqLoja requer Microsoft Visual C++ v14 Redistributable x64 (14.51.36247 ou mais recente). A instalação está ausente, incompleta ou não pôde ser confirmada. Consulte a Microsoft em https://aka.ms/vc14/vc_redist.x64.exe e execute o assistente novamente após instalar ou reparar o componente. Nenhuma instalação automática.";
    internal static bool VersaoVC(string texto) {
        Version versao;
        return Version.TryParse((texto??"").TrimStart('v','V'),out versao) &&
               versao.Major==14 && versao>=new Version(14,51,36247);
    }
    internal static bool RuntimeVC() {
        try {
            using(var lm=RegistryKey.OpenBaseKey(RegistryHive.LocalMachine,RegistryView.Registry64))
            using(var vc=lm.OpenSubKey(@"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64")) {
                if(vc==null || !object.Equals(vc.GetValue("Installed"),1) ||
                   !VersaoVC(vc.GetValue("Version") as string))return false;
            }
            // Assistente x64. Examinar os arquivos do sistema sem carregá-los.
            foreach(string nome in new[]{"msvcp140","msvcp140_1","msvcp140_2","vcruntime140","vcruntime140_1"}) {
                string arquivo=Path.Combine(Environment.SystemDirectory,nome+".dll");
                if(!File.Exists(arquivo)||!VersaoVC(FileVersionInfo.GetVersionInfo(arquivo).FileVersion))return false;
            }
            return true;
        }catch(Exception ex) {
            if(ex is IOException || ex is UnauthorizedAccessException || ex is System.Security.SecurityException ||
               ex is System.ComponentModel.Win32Exception || ex is ArgumentException)return false;
            throw;
        }
    }
    public static void Verificar(string dir,bool remover) {
        if(!remover)Exigir(RuntimeVC(),RequisitoVC);
        SemLinks(dir);
        string antes=Existente();
        Exigir(antes==""||antes==dir,"A manutenção deve usar o destino já registrado.");
        Exigir(!remover||antes==dir,"Não há instalação reconhecida do EtiqLoja.");
        if(antes=="")Exigir(!File.Exists(dir)&&!Directory.Exists(dir),"Destino já ocupado. Escolha outro nome.");
        else {
            string codigo=Registro("ProductCode");
            string versao=Registro("DisplayVersion");
            // Permitir somente os pacotes internos anteriores de mesma versão.
            bool anterior701=Pacote.Versao=="7.0.1" && versao=="7.0.1" &&
                (codigo=="{9F3FD365-1BD8-5844-BF50-2AB57C4051FF}" ||
                 codigo=="{8B60A366-FDC1-5B84-87A6-3B065759D9A2}" ||
                 codigo=="{771CA6F2-AF31-5060-843F-BD32D9EA85D8}");
            Exigir(codigo==Pacote.Produto || (!remover && (anterior701 ||
                new Version(versao)<new Version(Pacote.Versao))),"Versão diferente. Use o assistente correspondente.");
            if(Directory.Exists(dir))ConferirArvore(dir);
        }
        Exigir(Process.GetProcessesByName("EtiqLoja").Length==0,"Feche o EtiqLoja antes de continuar.");
        if(!remover)Exigir(new DriveInfo(Path.GetPathRoot(dir)).AvailableFreeSpace>=Pacote.Espaco,"Libere espaço no disco do sistema.");
    }
    static void ConferirArvore(string dir) {
        foreach(string p in Directory.EnumerateFileSystemEntries(dir)){
            var attr=File.GetAttributes(p);
            Exigir((attr&FileAttributes.ReparsePoint)==0,"Vínculo inesperado na instalação. Operação interrompida.");
            if((attr&FileAttributes.Directory)!=0)ConferirArvore(p);
        }
    }
    static int Executar(string caminho,string args,bool elevar) {
        var psi=new ProcessStartInfo(caminho,args){UseShellExecute=true,WorkingDirectory=Environment.SystemDirectory};
        if(elevar)psi.Verb="runas";
        using(var p=Process.Start(psi)){p.WaitForExit();return p.ExitCode;}
    }
    static string MSI {get{return Path.Combine(Environment.SystemDirectory,"msiexec.exe");}}
    const int Falha=0x10000000,Motor=0x20000000,Residuo=0x40000000;
    static readonly string[] fases={"desconhecida","identidade administrativa","destino","pré-verificação","criar área temporária","extrair MSI","validar SHA-256","iniciar msiexec","aguardar msiexec","limpar área temporária","verificar registro","perfil e atalhos","pedido de elevação"};
    static string Mensagem(Exception ex){
        var cod=ex as System.ComponentModel.Win32Exception;
        return ex.GetType().Name+" HRESULT=0x"+ex.HResult.ToString("X8")+(cod==null?"":" Win32="+cod.NativeErrorCode);
    }
    public static void RegistrarEtapa(int fase,string texto,Exception ex=null){
        try{
            string d=Path.Combine(Path.GetTempPath(),"EtiqLoja-Manutencao-"+Process.GetCurrentProcess().Id);
            SemLinks(d);
            CriarPrivada(d);
            string path=Path.Combine(d,Guid.NewGuid().ToString("N")+".txt");
            using(var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.Read))
            using(var w=new StreamWriter(f))w.WriteLine(DateTimeOffset.Now.ToString("O")+" "+fases[fase]+" | "+texto+(ex==null?"":" | "+Mensagem(ex)));
        }catch(Exception){ /* O código numérico também é transportado pelo processo. */ }
    }
    static int Codigo(int fase,Exception ex){
        var wi=ex as System.ComponentModel.Win32Exception;
        int tipo=wi!=null?1:ex is UnauthorizedAccessException?2:ex is IOException?3:ex is InvalidOperationException?4:5;
        return Falha|(fase<<20)|(tipo<<16)|((wi==null?ex.HResult:wi.NativeErrorCode)&65535);
    }
    public static bool Restos;
    public static int InstalarElevado(string folha){
        int etapa=1,resultado=0;
        string arquivo=null,temp=null;
        bool criado=false;
        try{
            RegistrarEtapa(1,"Auxiliar iniciado. MSI não iniciado.");
            Exigir(Admin(),"Permissão necessária.");
            etapa=2;
            string destino=Destino(folha);
            etapa=3;
#if REMOVER
            Verificar(destino,true);
            string args="/x "+Pacote.Produto+" ETIQDIR=\""+destino+"\"";
#else
            Verificar(destino,false);
            etapa=4;
            temp=Path.Combine(Programas,"EtiqLoja-Setup-"+Guid.NewGuid().ToString("N"));
            arquivo=Path.Combine(temp,"EtiqLoja.msi");
            Directory.CreateDirectory(temp);
            criado=true;
            SemLinks(temp);
            etapa=5;
            using(var saida=new FileStream(arquivo,FileMode.CreateNew,FileAccess.Write,FileShare.None))
            using(var s=Recurso("produto"))s.CopyTo(saida);
            etapa=6;
            using(var origem=File.OpenRead(arquivo))Exigir(Hash(origem)==Pacote.Sha,"Integridade do MSI inválida.");
            string op=Registro("ProductCode")==Pacote.Produto?" REINSTALL=ALL REINSTALLMODE=vamus":"";
            string args="/i \""+arquivo+"\" ETIQDIR=\""+destino+"\""+op;
#endif
            etapa=7;
            RegistrarEtapa(etapa,"Verificações concluídas. Solicitando início.");
            using(var p=Process.Start(new ProcessStartInfo(MSI,args+" /qn /norestart"){UseShellExecute=false,WorkingDirectory=Environment.SystemDirectory,CreateNoWindow=true})){
                etapa=8;
                RegistrarEtapa(etapa,"MSI iniciado.");
                p.WaitForExit();
                int rc=p.ExitCode;
                RegistrarEtapa(etapa,"Retorno do MSI "+rc);
                resultado=Motor|(rc&0x0fffffff);
            }
        }catch(Exception ex){
            RegistrarEtapa(etapa,etapa==8?"MSI iniciado, retorno não confirmado.":"Falha interna. MSI não iniciado.",ex);
            resultado=Codigo(etapa,ex);
        }finally{
            if(criado)try{
                SemLinks(temp);
                if(File.Exists(arquivo))File.Delete(arquivo);
                Directory.Delete(temp,false);
            }catch(Exception ex){
                RegistrarEtapa(9,"Falha de limpeza. Preservado o resultado original.",ex);
                resultado|=Residuo;
            }
        }
        return resultado;
    }
    public static string Situacao(string destino,bool tinha){
        try{
            bool reg=Registro("ProductCode")!="";
            bool exe=File.Exists(Path.Combine(destino,"EtiqLoja.exe"));
            if(!reg&&!Directory.Exists(destino))return tinha?"Instalação anterior ausente. Confira a recuperação com o pacote anterior.":"Sem instalação registrada nem pasta de destino.";
            if(reg&&exe)return "Há programa e registro. Confira a versão antes de reparar. Reversão não comprovada.";
        }catch(Exception){}
        return "Estado parcial ou incerto. Não apague arquivos. Confira o registro e o destino com o suporte.";
    }
    public static string Explicar(int ret){
        if((ret&Falha)!=0 && ((ret>>20)&15)<fases.Length && ((ret>>16)&7)<6){
            int i=(ret>>20)&15;
            string tipo=new[]{"","Win32Exception","UnauthorizedAccessException","IOException","InvalidOperationException","Exception"}[(ret>>16)&7];
            return "Auxiliar iniciado • "+fases[i]+" • "+tipo+" • código "+(ret&65535)+". "+(i==8?"MSI iniciado, retorno desconhecido.":"MSI não iniciado.")+
               (i==1?" O Windows não concedeu privilégio administrativo. Use o modo de manutenção na conta administradora e conclua o perfil na conta comum.":"");
        }
        if((ret&Motor)==0)return "Auxiliar sem resultado reconhecido ("+ret+"). Início do MSI não confirmado.";
        int rc=ret&0x0fffffff;
        return "Windows Installer • código "+rc+". "+(rc==1602?"Operação cancelada.":rc==1618?"Outra instalação está em andamento.":rc==1603?"Instalação interrompida. Confira espaço e permissões.":"Falha na manutenção.");
    }
    public static void Conferir(string destino,bool remover){
        if(remover)Exigir(Registro("ProductCode")==""&&!File.Exists(Path.Combine(destino,"EtiqLoja.exe")),"Remoção não confirmada. Confira Aplicativos instalados.");
        else Exigir(Existente()==destino&&Registro("ProductCode")==Pacote.Produto&&Registro("DisplayVersion")==Pacote.Versao&&
            File.Exists(Path.Combine(destino,"EtiqLoja.exe"))&&File.Exists(Path.Combine(destino,@"runtime\pythonw.exe"))&&File.Exists(Path.Combine(destino,@"workers\leitor_isolado.py"))&&File.Exists(Path.Combine(destino,@"uninstall\Remover.exe")),"Instalação incompleta ou ausente. Confira o pacote e a pasta de destino.");
    }
    public static int Aplicar(string destino,bool remover) {
        Verificar(destino,remover);
        bool tinha=Existente()!="";
        int ret;
        Restos=false;
        RegistrarEtapa(12,"Início da manutenção.");
        try{
            ret=Admin()?InstalarElevado(Path.GetFileName(destino)):
                Executar(Assembly.GetExecutingAssembly().Location,"--aplicar "+Path.GetFileName(destino),true);
        }catch(System.ComponentModel.Win32Exception e){
            RegistrarEtapa(12,"Falha ao obter autorização.",e);
            throw new InvalidOperationException(e.NativeErrorCode==1223?"Autorização cancelada. O auxiliar não iniciou.":"Não foi possível abrir o auxiliar. "+Mensagem(e));
        }
        Restos=(ret&Residuo)!=0;
        ret&=~Residuo;
        if(ret!=Motor&&ret!=(Motor|3010)){
            string msg=Explicar(ret)+" "+Situacao(destino,tinha)+(Restos?" Limpeza pendente.":"");
            RegistrarEtapa(10,msg);
            throw new InvalidOperationException(msg);
        }
        if(ret==Motor||!remover)Conferir(destino,remover);
        RegistrarEtapa(10,"Confirmado. MSI="+(ret&65535)+(Restos?" Limpeza pendente.":""));
        return ret&65535;
    }
    static string Id(string doc) {
        using(var s=Recurso(doc))return Hash(s);
    }
    static string PastaCiencia {get{return Path.Combine(Local,"Ciencia");}}
    static string Recibo(string doc){return Path.Combine(PastaCiencia,doc+"-"+Id(doc)+".txt");}
    public static bool Valido(string doc) {
        string path=Recibo(doc);
        SemLinks(path);
        if(!File.Exists(path)||new FileInfo(path).Length>400)return false;
        Privado(path);
        string[] l=File.ReadAllLines(path);
        DateTimeOffset when;
        return l.Length==4&&l[0]==doc&&l[1]==VersaoDocumentos&&l[2]==Id(doc)&&DateTimeOffset.TryParseExact(l[3],"O",CultureInfo.InvariantCulture,DateTimeStyles.None,out when)&&when<=DateTimeOffset.UtcNow;
    }
    static void CriarPrivada(string p){
        SemLinks(p);
        if(!Directory.Exists(p)){
            var acl=new DirectorySecurity();
            var sid=WindowsIdentity.GetCurrent().User;
            acl.SetAccessRuleProtection(true,false);
            acl.AddAccessRule(new FileSystemAccessRule(sid,FileSystemRights.FullControl,InheritanceFlags.ContainerInherit|InheritanceFlags.ObjectInherit,PropagationFlags.None,AccessControlType.Allow));
            Directory.CreateDirectory(p,acl);
        }
        Privado(p);
    }
    static void Privado(string p) {
        SemLinks(p);
        FileSystemSecurity acl=Directory.Exists(p)?(FileSystemSecurity)Directory.GetAccessControl(p):File.GetAccessControl(p);
        var sid=WindowsIdentity.GetCurrent().User;
        Exigir(acl.GetOwner(typeof(SecurityIdentifier)).Equals(sid),"Confira o proprietário da pasta privada.");
        foreach(FileSystemAccessRule a in acl.GetAccessRules(true,true,typeof(SecurityIdentifier))){
            string quem=a.IdentityReference.Value;
            Exigir(a.AccessControlType!=AccessControlType.Allow || quem==sid.Value || quem=="S-1-5-18" || quem=="S-1-5-32-544"||quem=="S-1-3-0"||quem=="S-1-3-4","Permissões da pasta impedem uso privado.");
        }
    }
    public static void Registrar(string doc) {
        CriarPrivada(Path.GetDirectoryName(Local));CriarPrivada(Local);CriarPrivada(PastaCiencia);
        if(Valido(doc))return;
        string path=Recibo(doc);
        if(File.Exists(path))File.Move(path,path+".anterior-"+Guid.NewGuid().ToString("N"));
        using(var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
        using(var w=new StreamWriter(f)){
            w.WriteLine(doc);w.WriteLine(VersaoDocumentos);w.WriteLine(Id(doc));w.WriteLine(DateTimeOffset.Now.ToString("O"));
        }
        Exigir(Valido(doc),"Não foi possível conferir o registro local.");
    }
    public static string Link(bool desktop) {
        string pasta=Environment.GetFolderPath(desktop?Environment.SpecialFolder.DesktopDirectory:Environment.SpecialFolder.Programs);
        Exigir(Path.IsPathRooted(pasta),"Pasta de atalhos indisponível.");
        return Path.Combine(pasta,"EtiqLoja.lnk");
    }
    // O shell agrupa os atalhos do lançador e as janelas Qt pelo mesmo AppUserModelID.
    [StructLayout(LayoutKind.Sequential)]
    struct Key { public Guid id; public uint pid; }
    [StructLayout(LayoutKind.Explicit,Size=24)]
    struct Prop { [FieldOffset(0)] public ushort type; [FieldOffset(8)] public IntPtr value; }
    [ComImport,Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Store {
        void GetCount(out uint count);
        void GetAt(uint i,out Key key);
        void GetValue(ref Key key,out Prop value);
        void SetValue(ref Key key,ref Prop value);
        void Commit();
    }
    static void IdentificarAtalho(string caminho){
        var link=Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("00021401-0000-0000-C000-000000000046")));
        var arquivo=(System.Runtime.InteropServices.ComTypes.IPersistFile)link;
        arquivo.Load(caminho,2);
        var store=(Store)link;
        var key=new Key{id=new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"),pid=5};
        var valor=new Prop{type=31,value=Marshal.StringToCoTaskMemUni("EtiqLoja.Desktop")};
        try {
            store.SetValue(ref key,ref valor);
            store.Commit();
            arquivo.Save(caminho,true);
        } finally {
            Marshal.FreeCoTaskMem(valor.value);
            Marshal.FinalReleaseComObject(link);
        }
    }
    public static void Atalho(string dir,bool desktop,bool manter,bool remover) {
        string caminho=Link(desktop),exe=Path.Combine(dir,"EtiqLoja.exe");
        SemLinks(caminho);
        if(!File.Exists(caminho)&&!manter)return;
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic l=shell.CreateShortcut(caminho);
        if(File.Exists(caminho)){
            if(!String.Equals((string)l.TargetPath,exe,StringComparison.OrdinalIgnoreCase)||(string)l.Description!="EtiqLoja • Expedição"){
                Exigir(remover||!manter,"Já existe outro atalho com esse nome. Ele foi preservado.");return;
            }
            if(!manter)File.Delete(caminho);
            else if(!remover){l.IconLocation=exe+",0";l.Save();IdentificarAtalho(caminho);}
            return;
        }
        if(manter&&!remover){
            l.TargetPath=exe;l.WorkingDirectory=dir;l.Description="EtiqLoja • Expedição";l.IconLocation=exe+",0";l.Save();IdentificarAtalho(caminho);
        }
    }
    public static void Limpar(bool prefs,bool hist,bool pdf){
        if(prefs){
            Apagar(Local,"Configuracoes","^perfis_v3[.]sqlite$");
            Apagar(Local,"Ciencia","^(termos|privacidade)-[0-9a-f]{64}[.]txt$");
        }
        if(hist){
            Apagar(Local,"Historico","^eventos_v3[.]sqlite$");
            Apagar(Local,"Diagnostico","^mdk006_v55[.]sqlite$");
        }
        if(pdf)foreach(string sub in new[]{"PDFs","Reimpressoes","Calibracao"})
            Apagar(Documentos,sub,@"^EtiqLoja_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d_\d{6}_[\w.-]+_[0-9a-f]{6}\.pdf$");
    }
    static void Apagar(string raiz,string sub,string padrao){
        string dir=Path.Combine(raiz,sub);
        if(!Directory.Exists(dir))return;
        Exigir(!Regex.IsMatch(dir,"onedrive|dropbox|google drive|googledrive|icloud|megasync|box sync",RegexOptions.IgnoreCase),"Pasta sincronizada. Dados preservados.");
        Privado(raiz);Privado(dir);
        foreach(string p in Directory.GetFiles(dir)){
            if(!Regex.IsMatch(Path.GetFileName(p),padrao))continue;
            Privado(p);
            if(p.EndsWith(".sqlite")){
                using(var f=File.OpenRead(p)){
                    byte[] cab=new byte[16];
                    if(f.Read(cab,0,16)!=16||Encoding.ASCII.GetString(cab)!="SQLite format 3\0")continue;
                }
            }
            string comprovante=null;
            if(raiz==Documentos){
                comprovante=Path.Combine(Local,"Exportacoes",Path.GetFileName(p)+".sha256");
                SemLinks(comprovante);
                if(!File.Exists(comprovante))continue;
                Privado(comprovante);
                using(var stream=File.OpenRead(p))
                    if(new FileInfo(comprovante).Length!=64||File.ReadAllText(comprovante)!=Hash(stream))continue;
            }
            foreach(string ext in new[]{"-shm","-wal","-journal"})Exigir(!File.Exists(p+ext),"Base em uso. Dados preservados.");
            using(var stream=File.Open(p,FileMode.Open,FileAccess.Read,FileShare.None)){}
            File.Delete(p);
            if(comprovante!=null)File.Delete(comprovante);
        }
    }
}

