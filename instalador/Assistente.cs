using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Markup;
using System.Windows.Threading;
using System.Security.Cryptography;
using System.Reflection;
using System.Diagnostics;
using System.Threading.Tasks;
using Microsoft.Win32;
using O=Operacoes;
[assembly:AssemblyVersion(Pacote.Versao+".0")]
[assembly:AssemblyProduct("EtiqLoja")]
[assembly:AssemblyCompany("EtiqLoja")]
class Assistente : Window {
#if REMOVER
    static readonly bool remover=true;
#else
    static readonly bool remover=false;
#endif
    static string captura;
    static bool galeria {get{return captura!=null;}}
    readonly string[] passos=remover?new[]{"O que remover","Revisão","Remoção","Conclusão"}:
        new[]{"Boas-vindas","Documentos","Local e atalhos","Revisão","Instalação","Conclusão"};
    string pasta="EtiqLoja", antes="",atencao="";
    int etapa;
    bool bloqueado,concluido,reinicio,aceito,ciente,jaTermos,jaPolitica,menu=true,desktop=true,abrir=true;
    readonly bool administrativo=O.Admin();
    bool soPerfil;
    bool prefs,hist,pdfs,confirmou;
    StackPanel corpo,rail;
    ScrollViewer scroll;
    Button proximo,voltar,sair;
    TextBlock aviso;
    TextBox campo;
    ProgressBar barra;
    static Brush Cor(string v){return (Brush)new BrushConverter().ConvertFromString(v);}
    static TextBlock T(string s,int size=14,string cor="#425E67",bool peso=false){
        return new TextBlock{Text=s,FontSize=size,Foreground=Cor(cor),TextWrapping=TextWrapping.Wrap,
            FontWeight=peso?FontWeights.SemiBold:FontWeights.Normal,Margin=new Thickness(0,2,0,5)};
    }
    static Button Bot(string s,Action acao,bool forte=false){
        var b=new Button{Content=s,Margin=new Thickness(0,0,8,0)};
        if(forte){b.Background=Cor("#0B4A55");b.Foreground=Brushes.White;b.BorderBrush=b.Background;}
        b.Click+=(a,e)=>{try{acao();}catch(Exception ex){Erro(ex);}};
        return b;
    }
    static void Erro(Exception e) {
        MessageBox.Show(e is InvalidOperationException?e.Message:"Não foi possível concluir. Confira o acesso à pasta e os arquivos do aplicativo. Nenhuma operação será repetida automaticamente.","EtiqLoja",MessageBoxButton.OK,MessageBoxImage.Warning);
    }
    static BitmapImage Img(string id){
        var pic=new BitmapImage();
        using(Stream s=O.Recurso(id)){
            pic.BeginInit();pic.CacheOption=BitmapCacheOption.OnLoad;pic.StreamSource=s;pic.EndInit();pic.Freeze();
        }
        return pic;
    }
    static CheckBox Check(Panel painel,string titulo,bool valor,Action<bool> atribuir){
        var c=new CheckBox{IsChecked=valor,Content=titulo};
        c.Click+=(s,e)=>atribuir(c.IsChecked==true);
        painel.Children.Add(c);
        return c;
    }
    static Border Caixa(UIElement filho,string fundo="#FFFFFF",int margem=8){
        return new Border{Child=filho,Padding=new Thickness(16,12,16,12),BorderBrush=Cor("#D4E3E4"),
          Background=Cor(fundo),BorderThickness=new Thickness(1),CornerRadius=new CornerRadius(10),Margin=new Thickness(0,margem,0,4)};
    }
    static StackPanel H(){return new StackPanel{Orientation=Orientation.Horizontal};}
    static void Dockar(DockPanel dp,UIElement elem,Dock dock){
        DockPanel.SetDock(elem,dock);dp.Children.Add(elem);
    }
    public Assistente(){
        Title="EtiqLoja "+Pacote.Versao+" · "+(remover?"Desinstalação":"Instalação");
        WindowStartupLocation=WindowStartupLocation.CenterScreen;
        Width=Math.Min(980,SystemParameters.WorkArea.Width-24);Height=Math.Min(712,SystemParameters.WorkArea.Height-24);
        MinWidth=Math.Min(780,Width);MinHeight=Math.Min(500,Height);
        Icon=Img("icone");FontFamily=new FontFamily("Segoe UI");FontSize=14;
        Background=Cor("#F5F9FA");UseLayoutRounding=true;
        using(var s=O.Recurso("estilo"))Resources=(ResourceDictionary)XamlReader.Load(s);
        if(!galeria){
            antes=O.Existente();
            if(antes!="")pasta=Path.GetFileName(antes);
            soPerfil=!administrativo&&!remover&&antes!=""&&O.Registro("ProductCode")==Pacote.Produto;
            if(remover && antes=="")throw new InvalidOperationException("Instalação não encontrada neste computador.");
            if(!remover&&!administrativo){
                jaTermos=aceito=O.Valido("termos");
                jaPolitica=ciente=O.Valido("privacidade");
                if(antes!=""){
                    menu=File.Exists(O.Link(false));desktop=File.Exists(O.Link(true));
                }
            }
        }
        var baseUI=new DockPanel{Background=Background};
        Content=baseUI;
        var esquerda=new DockPanel{Background=Cor("#083D48"),Width=214};
        Dockar(baseUI,esquerda,Dock.Left);
        var brand=H();brand.Margin=new Thickness(16,22,0,26);
        brand.Children.Add(new Image{Source=Icon,Width=48,Height=48});
        var nome=T("EtiqLoja",25,"White",true);nome.Margin=new Thickness(8,4,0,0);brand.Children.Add(nome);
        Dockar(esquerda,brand,Dock.Top);
        var badge=T(Pacote.Versao+"   ·   x64",12,"#C4E5E6");
        badge.Margin=new Thickness(24,10,0,22);
        Dockar(esquerda,badge,Dock.Bottom);
        rail=new StackPanel{Margin=new Thickness(14,0,14,0)};
        esquerda.Children.Add(new ScrollViewer{Content=rail,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
        var dir=new DockPanel();baseUI.Children.Add(dir);
        var rodape=new DockPanel{Margin=new Thickness(20,14,12,14),LastChildFill=false};
        voltar=Bot("_Voltar",()=>{etapa--;Mostrar();});
        sair=Bot("_Cancelar",Close);
        proximo=Bot("_Continuar  →",Seguir,true);
        Dockar(rodape,proximo,Dock.Right);Dockar(rodape,voltar,Dock.Right);Dockar(rodape,sair,Dock.Left);
        var rod=new Border{Child=rodape,BorderThickness=new Thickness(0,1,0,0),BorderBrush=Cor("#D7E4E6"),Background=Brushes.White};
        Dockar(dir,rod,Dock.Bottom);
        aviso=T("",13,"#943E11",true);aviso.Margin=new Thickness(28,3,25,8);
        Dockar(dir,aviso,Dock.Bottom);
        corpo=new StackPanel{Margin=new Thickness(30,22,30,10)};
        scroll=new ScrollViewer{Content=corpo,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        dir.Children.Add(scroll);
        Closing+=(s,e)=>{if(bloqueado)e.Cancel=true;};
        PreviewKeyDown+=(s,e)=>{if(e.Key==System.Windows.Input.Key.Escape&&!bloqueado)Close();};
        SizeChanged+=(s,e)=>esquerda.Width=ActualWidth<880?186:214;
        Loaded+=(s,e)=>{Mostrar();if(galeria)Dispatcher.BeginInvoke(new Action(Galeria),DispatcherPriority.ApplicationIdle);};
    }
    void Avisar(string t){
        aviso.Text=t;aviso.Visibility=t==""?Visibility.Collapsed:Visibility.Visible;
        System.Windows.Automation.AutomationProperties.SetLiveSetting(aviso,System.Windows.Automation.AutomationLiveSetting.Assertive);
    }
    void Mostrar(){
        rail.Children.Clear();corpo.Children.Clear();scroll.ScrollToTop();
        for(int i=0;i<passos.Length;i++){
            var line=H();bool ativo=i==etapa;
            var numero=T(i<etapa?"✓":(i+1).ToString(),14,ativo?"#073F47":"#E1F6F5",true);
            numero.HorizontalAlignment=HorizontalAlignment.Center;numero.VerticalAlignment=VerticalAlignment.Center;
            line.Children.Add(new Border{Width=26,Height=26,CornerRadius=new CornerRadius(13),Background=Cor(ativo?"#74E7D1":"#245B66"),Child=numero});
            var rot=T(passos[i],14,ativo?"White":"#D1E9EC",ativo);rot.Margin=new Thickness(10,3,0,0);
            line.Children.Add(rot);
            rail.Children.Add(new Border{Background=ativo?Cor("#11606A"):Brushes.Transparent,Padding=new Thickness(10,10,4,10),
                      CornerRadius=new CornerRadius(8),Margin=new Thickness(0,0,0,4),Child=line});
        }
        bool fim=etapa==passos.Length-1;
        bool exec=etapa==passos.Length-2;
        bool revisao=etapa==passos.Length-3;
        Avisar(atencao);atencao="";
        voltar.Visibility=etapa>0&&!fim&&!exec?Visibility.Visible:Visibility.Collapsed;
        sair.Visibility=fim?Visibility.Collapsed:Visibility.Visible;
        proximo.IsEnabled=sair.IsEnabled=!exec;
        proximo.Content=fim?"_Concluir":revisao?(remover?"_Desinstalar":soPerfil?"_Configurar":"_Instalar"):exec?"Aguarde…":"_Continuar    →";
        proximo.ToolTip=revisao?"O Windows poderá solicitar permissão para a instalação ou remoção.":"Avançar nesta etapa";
        corpo.Children.Add(T("ETAPA "+(etapa+1)+" DE "+passos.Length+"     /     "+passos[etapa].ToUpperInvariant()+(galeria?"     •     VISUALIZAÇÃO SEM ALTERAÇÕES":""),12,"#08675F",true));
        if(exec){
            Titulo(remover?"Removendo o EtiqLoja":"Instalando o EtiqLoja");
            Nota("Aguarde a conclusão do Windows Installer. Mantenha o computador ligado.");
            barra=new ProgressBar{Height=9,Margin=new Thickness(0,32,0,20),Foreground=Cor("#09796F"),IsIndeterminate=!galeria};
            corpo.Children.Add(barra);
            Nota("Em andamento   /   "+(remover?"Remoção dos componentes registrados":"Aplicação do pacote x64 e registro do programa"));
            Nota("A operação não altera impressoras ou drivers.");
        }else if(fim){
            Titulo(remover?"Remoção concluída":soPerfil?"Perfil verificado":"Instalação concluída");
            if(reinicio)Nota("O Windows solicitou reinicialização. Reinicie manualmente antes de usar o programa.");
            if(administrativo)Nota(remover?"Os perfis foram preservados.":"Abra o instalador sem elevação na conta de uso e escolha configurar apenas o perfil para criar os atalhos e abrir o EtiqLoja.");
            else if(remover)Nota("Confira os itens preservados. Documentos de origem e arquivos externos não fazem parte da remoção.");
            else{
                Nota("O EtiqLoja é executado no seu perfil local, sem precisar de uma conta online.");
                var c=Grupo("Ao concluir");
                Check(c,"Abrir o EtiqLoja ao concluir",abrir&&!reinicio,v=>abrir=v).IsEnabled=!reinicio;
                Check(c,"Criar atalho na área de trabalho",desktop,v=>desktop=v);
                Check(c,"Adicionar ao Menu Iniciar",menu,v=>menu=v);
                var l=H();l.Margin=new Thickness(0,14,0,0);corpo.Children.Add(l);
                l.Children.Add(Bot("_Manual",()=>Ler("Manual","manual")));
                l.Children.Add(Bot("_Licenças e créditos",()=>Ler("Licenças e créditos","avisos")));
            }
        }else if(revisao)Revisar();
        else if(remover)Escolher();
        else if(etapa==0){
            if(administrativo)Nota("Manutenção administrativa • somente o programa. Dados, ciência e atalhos são gerenciados na conta comum.");
            var img=new Image{Source=Img("banner"),Stretch=Stretch.Uniform,MaxHeight=302,HorizontalAlignment=HorizontalAlignment.Center};
            System.Windows.Automation.AutomationProperties.SetName(img,"Jornada de expedição EtiqLoja");
            corpo.Children.Add(new Border{Child=img,Margin=new Thickness(0,10,0,12)});
            Titulo("Sua expedição, mais simples.");
            Nota("Organize etiquetas, DANFEs e listas de embalagem em um só lugar, com agilidade e controle.");
            var l=H();l.Margin=new Thickness(0,13,0,0);
            l.Children.Add(Bot("Licenças e _créditos",()=>Ler("Licenças e créditos","avisos")));
            corpo.Children.Add(l);
        }else if(etapa==1)Documentos();
        else Local();
        proximo.Focus();
    }
    void Titulo(string s){var t=T(s,28,"#0B3E48",true);t.Margin=new Thickness(0,7,0,6);corpo.Children.Add(t);}
    void Nota(string s){corpo.Children.Add(T(s));}
    StackPanel Grupo(string t){
        var c=new StackPanel();
        c.Children.Add(T(t,16,"#0B4A55",true));corpo.Children.Add(Caixa(c));return c;
    }
    TextBox Leitor(string nome){
        return new TextBox{Text=O.Texto(nome),IsReadOnly=true,TextWrapping=TextWrapping.Wrap,
          VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Padding=new Thickness(14),BorderThickness=new Thickness(0),
          Background=Brushes.White,Foreground=Cor("#173C47"),FontSize=14,AcceptsReturn=true};
    }
    void Ler(string titulo,string nome) {
        var pop=new Window{Title="EtiqLoja  •  "+titulo,Owner=this,Icon=Icon,WindowStartupLocation=WindowStartupLocation.CenterOwner,
            Width=Math.Min(800,ActualWidth),Height=Math.Min(640,ActualHeight),FontFamily=FontFamily,FontSize=14,Background=Background};
        var d=new DockPanel{Margin=new Thickness(18)};pop.Content=d;
        Dockar(d,T(titulo,21,"#0B4A55",true),Dock.Top);
        var botoes=H();botoes.Margin=new Thickness(0,14,0,0);
        if(!administrativo)botoes.Children.Add(Bot("_Salvar cópia",()=>Salvar(nome)));
        botoes.Children.Add(Bot("_Fechar",pop.Close,true));
        Dockar(d,botoes,Dock.Bottom);d.Children.Add(Leitor(nome));pop.ShowDialog();
    }
    void Salvar(string nome) {
        var d=new SaveFileDialog{Filter="Texto UTF-8|*.txt",FileName="EtiqLoja-"+nome+".txt",OverwritePrompt=true};
        if(d.ShowDialog()==true)File.WriteAllText(d.FileName,O.Texto(nome),Encoding.UTF8);
    }
    TabControl abas;
    void Documentos(){
        Titulo("Termos e privacidade");
        Nota("Documentos "+O.VersaoDocumentos+"   •   Leia cada documento. A ciência da política não constitui consentimento geral.");
        abas=new TabControl{Height=245,Margin=new Thickness(0,10,0,10)};
        foreach(var id in new[]{"termos","privacidade","avisos"})
            abas.Items.Add(new TabItem{Header=id=="termos"?"Termos de uso":id=="privacidade"?"Privacidade":"Licenças e créditos",Content=Leitor(id)});
        corpo.Children.Add(abas);
        var botoes=H();
        Func<string> atual=()=>new[]{"termos","privacidade","avisos"}[abas.SelectedIndex];
        botoes.Children.Add(Bot("_Ampliar",()=>Ler(((TabItem)abas.SelectedItem).Header.ToString(),atual())));
        if(administrativo){
            corpo.Children.Add(botoes);
            Nota("Somente leitura. Registros pessoais são feitos na conta comum.");
            return;
        }
        botoes.Children.Add(Bot("_Salvar cópia",()=>Salvar(atual())));
        corpo.Children.Add(botoes);
        Check(corpo,"Confirmo os termos de uso"+(jaTermos?"  •  Registro atual válido":""),aceito,v=>aceito=v).IsEnabled=!jaTermos;
        Check(corpo,"Estou ciente da política de privacidade"+(jaPolitica?"  •  Registro atual válido":""),ciente,v=>ciente=v).IsEnabled=!jaPolitica;
        Nota("A AGPL v3 preserva seus direitos. Você pode seguir sem registrar uma opção.");
    }
    void Local(){
        Titulo("Local e atalhos");
        Nota(administrativo?"Instalação do programa sem configurar perfis pessoais.":"Instalação para o computador. As opções pessoais ficam no seu perfil.");
        var c=Grupo("Pasta em Arquivos de Programas");
        c.Children.Add(T(O.Programas+@"\",13));
        campo=new TextBox{Text=pasta,Padding=new Thickness(10,7,10,7),MaxLength=27,IsReadOnly=antes!=""};
        System.Windows.Automation.AutomationProperties.SetName(campo,"Nome da pasta de instalação");
        c.Children.Add(campo);
        c.Children.Add(T(antes==""?"Use EtiqLoja ou um sufixo, por exemplo EtiqLoja-Loja2. Reserve "+(Pacote.Espaco/1048576)+" MiB para a operação.":"Manutenção da versão "+O.Registro("DisplayVersion")+" no destino registrado.",13));
        if(administrativo)return;
        var a=Grupo("Acesso neste perfil");
        if(!galeria&&antes!=""&&O.Registro("ProductCode")==Pacote.Produto)
            Check(a,"Configurar apenas este perfil, sem reparar o programa",soPerfil,v=>soPerfil=v);
        Check(a,"Criar atalho na área de trabalho",desktop,v=>desktop=v);
        Check(a,"Adicionar ao Menu Iniciar",menu,v=>menu=v);
        Nota("Os PDFs ficam em Documentos. Preferências, histórico e registros ficam no AppData local.");
    }
    void Escolher(){
        Titulo("O que deseja remover?");
        if(administrativo){Nota("Somente o programa em "+antes+" será removido. Os perfis e seus atalhos serão preservados.");return;}
        Nota("Somente o programa e seus atalhos são removidos por padrão. Confira os destinos antes de escolher dados adicionais.");
        var a=Grupo("Programa e atalhos");
        a.Children.Add(T(antes==""?O.Destino(pasta):antes));
        var c=Grupo("Opcional   /   Excluir deste perfil");
        Check(c,"Preferências e registros de aceite e ciência",prefs,v=>prefs=v);
        Check(c,"Histórico, auditoria e registros técnicos",hist,v=>hist=v);
        c.Children.Add(T(@"%LOCALAPPDATA%\EtiqLoja\V6",13));
        Check(c,"PDFs exportados pelo EtiqLoja neste perfil (inclui V6 e V7)",pdfs,v=>pdfs=v);
        c.Children.Add(T(@"Documentos\EtiqLoja\V6  •  Somente exportações com recibo e integridade confirmada.",13));
        Nota("Arquivos modificados, importações, pastas externas e outros perfis permanecem intactos.");
    }
    void Revisar(){
        Titulo(remover?"Confirme a remoção":"Confira antes de instalar");
        var a=Grupo(remover?(administrativo?"Remover o programa":"Remover o programa e os atalhos"):"EtiqLoja   /   "+Pacote.Versao+"   •   64 bits");
        a.Children.Add(T(O.Destino(pasta)));
        if(administrativo){Nota("Modo administrativo. Nenhum perfil será configurado, aberto ou apagado.");return;}
        if(!remover){
            a.Children.Add(T("Área de trabalho: "+(desktop?"sim":"não")+"    •    Menu Iniciar: "+(menu?"sim":"não")));
            var c=Grupo("Registros locais");
            c.Children.Add(T("Termos: "+(aceito?"confirmados":"sem registro")+"    •    Política: "+(ciente?"ciência informada":"sem registro")));
            c.Children.Add(T("Suporte e privacidade   /   etiqloja@gmail.com"));
            if(soPerfil)Nota("O programa já está instalado. Somente as opções deste perfil serão aplicadas.");
            else Nota("O Windows poderá solicitar permissão. O pacote não instala drivers, não configura impressoras e não inicia a leitura USB.");
        }else{
            var c=Grupo("Dados deste perfil");
            foreach(var x in new[]{Tuple.Create(prefs,"Preferências e ciência"),Tuple.Create(hist,"Histórico e registros"),Tuple.Create(pdfs,"PDFs verificados")})
                c.Children.Add(T((x.Item1?"Excluir   /   ":"Preservar   /   ")+x.Item2,14,x.Item1?"#983813":"#156459",true));
            if(prefs||hist) c.Children.Add(T(galeria?@"%LOCALAPPDATA%\EtiqLoja\V6":O.Local,12));
            if(pdfs)c.Children.Add(T(galeria?@"Documentos\EtiqLoja\V6":O.Documentos,12));
            confirmou=false;
            if(prefs||hist||pdfs)
                Check(corpo,"Confirmo a exclusão definitiva das categorias selecionadas",false,v=>confirmou=v);
            Nota("A remoção dos dados é definitiva. Feche o programa antes de continuar.");
        }
    }

    async void Seguir(){
        if(bloqueado||galeria)return;
        try{
            if(concluido){
                if(!remover&&!administrativo){
                    O.Atalho(O.Destino(pasta),false,menu,false);
                    O.Atalho(O.Destino(pasta),true,desktop,false);
                    if(abrir&&!reinicio)Process.Start(new ProcessStartInfo(Path.Combine(O.Destino(pasta),"EtiqLoja.exe")){UseShellExecute=false,WorkingDirectory=O.Destino(pasta)});
                }
                Close();return;
            }
            if(!administrativo&&!remover&&etapa==1&&(!aceito||!ciente)){
                string falta=!aceito&&!ciente?"a confirmação dos termos e a ciência da política":!aceito?"a confirmação dos termos":"a ciência da política";
                if(MessageBox.Show(this,"Falta "+falta+". Leia os documentos e marque apenas o que deseja registrar. Continuar sem registrar a opção ausente?","Documentos • EtiqLoja",MessageBoxButton.YesNo,MessageBoxImage.Information,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
            }
            if(!remover&&etapa==2){
                pasta=campo.Text.Trim();
                O.Verificar(O.Destino(pasta),false);
            }
            if(etapa!=passos.Length-3){etapa++;Mostrar();return;}
            if(remover&&(prefs||hist||pdfs)&&!confirmou){Avisar("Para excluir dados, confirme a escolha ou volte e desmarque as categorias.");return;}
            string destino=O.Destino(pasta);
            O.Verificar(destino,remover);
            bloqueado=true;
            int rc=0;
            if(soPerfil){
                O.Conferir(destino,false);
                etapa++;
            }else{
                etapa++;Mostrar();
                rc=await Task.Run(()=>O.Aplicar(destino,remover));
                if(O.Restos)atencao="O Windows confirmou a operação, mas restaram arquivos temporários. Consulte o suporte.";
            }
            concluido=true;reinicio=rc==3010;
            if(!administrativo&&remover){
                O.Atalho(destino,false,false,true);
                O.Atalho(destino,true,false,true);
                O.Limpar(prefs,hist,pdfs);
            }else if(!administrativo){
                if(aceito&&!jaTermos)O.Registrar("termos");
                if(ciente&&!jaPolitica)O.Registrar("privacidade");
            }
            etapa++;Mostrar();
        }catch(Exception e){
            if(concluido)O.RegistrarEtapa(11,"Manutenção de perfil incompleta.",e);
            if(concluido&&etapa!=passos.Length-1){
                etapa=passos.Length-1;
                atencao="Programa processado. Confira os dados pessoais e atalhos. A etapa do perfil não terminou.";
                Mostrar();
            }else if(!concluido&&etapa==passos.Length-2){etapa--;Mostrar();}
            Erro(e);
        }finally{bloqueado=false;}
    }
    void Foto(string nome){
        UpdateLayout();
        var visual=(FrameworkElement)Content;
        double escala=nome.EndsWith("125")?1.25:nome.EndsWith("150")?1.5:1;
        var dst=new RenderTargetBitmap((int)Math.Ceiling(visual.ActualWidth*escala),(int)Math.Ceiling(visual.ActualHeight*escala),96*escala,96*escala,PixelFormats.Pbgra32);
        dst.Render(visual);
        var enc=new PngBitmapEncoder();enc.Frames.Add(BitmapFrame.Create(dst));
        using(var s=new FileStream(Path.Combine(captura,(remover?"remover-":"instalar-")+nome+".png"),FileMode.CreateNew,FileAccess.Write))enc.Save(s);
    }
    async void Galeria(){
        for(int i=0;i<passos.Length;i++){
            etapa=i;Mostrar();await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);Foto((i+1).ToString("00"));
            if(!remover&&i==1){
                for(int t=1;t<3;t++){abas.SelectedIndex=t;await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);Foto("02-"+t);}
                aceito=ciente=true;
            }
            if(remover&&i==1){
                pdfs=prefs=hist=true;Mostrar();await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);Foto("02-impacto");
                pdfs=prefs=hist=false;
            }
        }
        Width=800;Height=540;etapa=remover?0:1;Mostrar();await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);Foto("compacta");Foto("compacta-125");Foto("compacta-150");
        Close();
    }
    [STAThread] public static int Main(string[] args){
        try{
            if(args.Length==2&&args[0]=="--aplicar")return O.InstalarElevado(args[1]);
            if(O.Admin() && args.Length!=0)return 87;
            if(args.Length==2&&args[0]=="--capturas"&&Directory.Exists(args[1])){
                captura=Path.GetFullPath(args[1]);
                O.SemLinks(captura);
            }else if(args.Length!=0)return 87;
            var app=new Application();
            return app.Run(new Assistente());
        }catch(Exception e){if(args.Length==0)Erro(e);return 101;}
    }
}
