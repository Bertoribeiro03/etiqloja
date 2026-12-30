"""Compila só a partir de fontes locais. Não invoca instalação nem UAC."""
from pathlib import Path
import os,sys,subprocess,json,hashlib,zipfile
import msi
from runtime import V,R,S,B,montar,audit,digest,copiar

C=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319"
I=V/'instalador'
AS=S/'assets'
EXE=V/'entrega'/'EtiqLoja-7.0.1-x64.exe'
def compilar(destino,classes,recursos={},flags=[]):
    destino.parent.mkdir(parents=True,exist_ok=True)
    cmd=[C/'csc.exe','/nologo','/target:winexe','/platform:x64','/codepage:65001','/optimize+',
        '/win32icon:'+str(AS/'EtiqLoja_icone_realista_Windows.ico'),'/win32manifest:'+str(I/'windows.manifest'),
        '/out:'+str(destino),'/r:System.Xaml.dll','/r:Microsoft.CSharp.dll']
    for ref in ('WindowsBase','PresentationCore','PresentationFramework','System.Xaml'):
        if ref!='System.Xaml':cmd.append('/r:'+str(C/'WPF'/(ref+'.dll')))
    cmd+=['/resource:'+str(p)+','+n for n,p in recursos.items()]
    subprocess.run(cmd+flags+classes,check=True,cwd=V)
def assistente(remover):
    jur=AS/'juridico'
    avisos=B/'Avisos.txt'
    from acervo import ACERVO
    blocos=[]
    for titulo,(nome,sha,autoria) in ACERVO.items():
        assert digest(jur/nome)==sha,nome
        if nome in ("EtiqLoja_Termos_de_Uso.md","EtiqLoja_Politica_de_Privacidade.md"):
            versao=(jur/nome).read_text("utf-8-sig").splitlines()[1].split(" |")[0]
            assert versao=="Versão 0.5" and 'VersaoDocumentos="0.5"' in (I/"Operacoes.cs").read_text("utf8")
        if 'Termos' not in titulo and 'Política' not in titulo:
            blocos.append(titulo+' • '+autoria+'\n\n'+(jur/nome).read_text('utf8'))
    blocos.insert(1,(S/'LICENSE').read_text('utf8'))
    avisos.write_text('\n\n'.join(blocos),'utf8')
    recursos=dict(icone=AS/'EtiqLoja_icone_realista_512.png',banner=AS/'EtiqLoja_banner_jornada.png',
        estilo=I/'Estilo.xaml',termos=jur/'EtiqLoja_Termos_de_Uso.md',privacidade=jur/'EtiqLoja_Politica_de_Privacidade.md',
        avisos=avisos,manual=S/'MANUAL.md')
    cfg=B/'Pacote.cs'
    sha="" if remover else digest(msi.TARGET)
    cfg.write_text('internal static class Pacote { public const string Versao="'+msi.VERSION+'", Produto="'+msi.PRODUCT+'", Sha="'+sha+'"; public const long Espaco=536870912L; }','utf8')
    if not remover:recursos['produto']=msi.TARGET
    compilar(R/'uninstall/Remover.exe' if remover else EXE,[I/'Assistente.cs',I/'Operacoes.cs',cfg],recursos,['/define:REMOVER'] if remover else [])

def conferir_imagem():
    itens=json.loads((V/'scripts/insumos.json').read_text('utf8'))
    destinos={}
    for origem,ref in itens.items():
        p=Path(origem)
        if p.parts[0]=="runtime":
            destino=p
        else:
            arq=V/p
            assert p.parts[0]=="src" and arq.resolve()==arq and digest(arq)==ref,origem
            if p.parts[1]=="assets":
                destino=Path("licenses")/Path(*p.parts[2:]) if p.parts[2]=="juridico" else Path("assets")/p.name
            elif p.name=="MANUAL.md":destino=Path("docs/Manual.txt")
            elif p.name=="leitor_isolado.py":destino=Path("workers")/p.name
            else:destino=Path("app" if p.suffix in (".py",".svg") else "licenses")/p.name
        assert destino not in destinos and destino.is_relative_to(".") and ".." not in destino.parts
        destinos[destino]=ref
    presentes={p.relative_to(R) for p in R.rglob("*") if p.is_file()}
    assert presentes==set(destinos)|{Path('EtiqLoja.exe'),Path('uninstall/Remover.exe')},presentes.symmetric_difference(destinos)
    for p,ref in destinos.items():
        assert (R/p).resolve()==R/p and digest(R/p)==ref,p

def construir():
    if not __debug__:raise RuntimeError("Execute sem -O para habilitar as verificações.")
    for pasta in (B,V/"entrega",V/"evidencias"):
        pasta.mkdir(exist_ok=True)
        assert pasta.resolve()==pasta
    if not R.exists():montar()
    elif '--continuar' not in sys.argv:raise SystemExit('Use uma pasta build nova ou --continuar após conferir a imagem.')
    for p in S.glob('*.py'):
        if p.name not in ('dependencias.py','regressao_segura.py','revisar_interface.py'):
            copiar(p,R/('workers' if p.name=='leitor_isolado.py' else 'app')/p.name)
    for arq in ["LICENCAS.md","LICENSE","LICENCA_ETIQLOJA.md","requirements.lock","dependencias.json"]:copiar(S/arq,R/"licenses"/arq)
    for arq in (S/"assets").rglob("*"):
        if arq.is_file():
            rel=arq.relative_to(S/"assets")
            copiar(arq,R/("licenses" if rel.parts[0]=="juridico" else "assets")/rel)
    copiar(S/'MANUAL.md',R/'docs/Manual.txt')
    compilar(R/'EtiqLoja.exe',[I/'Launcher.cs'])
    assistente(True)
    conferir_imagem()
    audit()
    msi.make()
    assistente(False)
    print(EXE.name,EXE.stat().st_size,digest(EXE))
if __name__=='__main__':construir()

