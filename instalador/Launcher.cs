using System;
using System.IO;
using System.Diagnostics;
using System.Security.Principal;
using System.Windows;
using System.Reflection;
[assembly:AssemblyVersion("7.0.1.0")]
[assembly:AssemblyProduct("EtiqLoja")]
class Launcher {
 [STAThread] static int Main(string[] args){
   bool teste=args.Length>0 && args[0]=="--verificar";
   try {
     if(new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator))
       throw new InvalidOperationException("Abra o EtiqLoja com uma conta comum, sem elevação.");
     string root=AppDomain.CurrentDomain.BaseDirectory;
     string script=Path.Combine(root,@"app\app.py");
     string exe=Path.Combine(root,@"runtime\pythonw.exe");
     string cmd="-I -S -B \""+script+"\""+(teste?" --verificar":"");
     foreach(string arg in args){
       if(arg.IndexOf('"')<0 && arg.EndsWith(".pdf",StringComparison.OrdinalIgnoreCase)
           && Path.IsPathRooted(arg) && !arg.StartsWith(@"\") && !arg.StartsWith("/"))
           cmd+=" \""+Path.GetFullPath(arg)+"\"";
     }
     var info=new ProcessStartInfo(exe,cmd){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true};
     foreach(string key in new System.Collections.ArrayList(info.EnvironmentVariables.Keys)){
       if(key.StartsWith("QT",StringComparison.OrdinalIgnoreCase)||key.StartsWith("PYTHON",StringComparison.OrdinalIgnoreCase)
         ||key.StartsWith("QML",StringComparison.OrdinalIgnoreCase)) info.EnvironmentVariables.Remove(key);
     }
     info.EnvironmentVariables["PATH"]=Environment.SystemDirectory;
     if(teste) info.EnvironmentVariables["QT_QPA_PLATFORM"]="offscreen";
     using(var p=Process.Start(info)){
       p.WaitForExit();
       if(!teste && p.ExitCode!=0)MessageBox.Show("A aplicação foi interrompida. Confira o perfil local, o idioma de OCR e a integridade da instalação. Confira a fila antes de repetir.","EtiqLoja");
       return p.ExitCode;
     }
   }catch(Exception ex){
     if(!teste) MessageBox.Show(ex is InvalidOperationException?ex.Message:"Confira o runtime e os componentes do Windows. Repare a instalação se necessário.","EtiqLoja");
     return 23;
   }
 }
}

