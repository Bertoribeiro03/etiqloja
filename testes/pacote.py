"""Inspeção do EXE, MSI e CAB. Não usa msiexec ou ações de instalação."""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
import sys, subprocess, json, os, ctypes as c, shutil, zipfile, re
v=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(v/"scripts"))
from msi import MSI,ok,handle,TARGET,PRODUCT,VERSION,UPGRADE,R
exe=v/"entrega/EtiqLoja-7.0.1-x64.exe"
def digest(p):return sha256(p.read_bytes()).hexdigest()
def ler(db,sql,campos,saida=None):
    with handle(MSI.MsiDatabaseOpenViewW,db,sql.replace('~',chr(96))) as view:
        ok(MSI.MsiViewExecute(view,None))
        while True:
            h=c.c_uint()
            rc=MSI.MsiViewFetch(view,c.byref(h))
            if rc==259:break
            ok(rc)
            try:
                linha=[]
                if saida:
                    buf=c.create_string_buffer(131072)
                    with saida.open("xb") as dst:
                        while True:
                            n=c.c_uint(len(buf))
                            ok(MSI.MsiRecordReadStream(h,1,buf,c.byref(n)))
                            if not n.value:break
                            dst.write(buf.raw[:n.value])
                else:
                    for ix in range(1,campos+1):
                        buf=c.create_unicode_buffer(1024)
                        n=c.c_uint(1024)
                        ok(MSI.MsiRecordGetStringW(h,ix,buf,c.byref(n)))
                        linha.append(buf.value)
                yield linha
            finally:MSI.MsiCloseHandle(h)

def conferir(tmp):
    msi=tmp/"produto.msi"
    cab=tmp/"produto.cab"
    ex=tmp/"extraido"
    ex.mkdir()
    ps="""$ErrorActionPreference='Stop'
$a=[Reflection.Assembly]::LoadFile($env:V6EXE)
$s=$a.GetManifestResourceStream('produto')
$f=[IO.File]::Open($env:V6DEST,[IO.FileMode]::CreateNew)
try{$s.CopyTo($f)}finally{$s.Dispose();$f.Dispose()}"""
    sistema=Path(os.environ["SystemRoot"])/"System32"
    subprocess.run([sistema/"WindowsPowerShell/v1.0/powershell.exe","-NoProfile","-NonInteractive","-Command",ps],check=True,timeout=30,
                   env=dict(os.environ,V6EXE=str(exe),V6DEST=str(msi)))
    assert digest(msi)==digest(TARGET)
    with handle(MSI.MsiOpenDatabaseW,str(msi),None) as db:
        assert len(list(ler(db,"SELECT ~Data~ FROM ~_Streams~ WHERE ~Name~='payload.cab'",1,cab)))==1
        assert digest(cab)==digest(TARGET.with_name("payload.cab"))
        def linhas(nome,campos):
            return list(ler(db,"SELECT "+",".join("~"+k+"~" for k in campos.split())+" FROM ~"+nome+"~",len(campos.split())))
        prop=dict(linhas("Property","Property Value"))
        assert prop["ProductCode"]==PRODUCT and prop["UpgradeCode"]==UPGRADE and prop["ProductVersion"]==VERSION
        assert prop["ALLUSERS"]=="1" and prop["REBOOT"]=="ReallySuppress"
        assert prop["REINSTALLMODE"]=="amus"
        versions=dict(linhas("File","File Version"))
        assert len([x for x in versions.values() if x])==41
        seq={a:int(i) for a,i in linhas("InstallExecuteSequence","Action Sequence")}
        assert seq["InstallInitialize"]<seq["RemoveExistingProducts"]<seq["InstallFiles"]<seq["InstallFinalize"]
        assert {x[0] for x in linhas("Upgrade","ActionProperty")}=={"ANTERIOR","MAISNOVA"}
        assert dict(linhas("Registry","Name Value"))["UninstallString"]=='"[ETIQDIR]uninstall\\Remover.exe"'
        meta={k:(p,n.split("|")[-1]) for k,p,n in linhas('Directory','Directory Directory_Parent DefaultDir')}
        comps=dict(linhas("Component","Component Directory_"))
        arqs=linhas("File","File Component_ FileName FileSize Sequence")
        assert len(arqs)==len(comps)==len(linhas("FeatureComponents","Component_"))
        assert dict(linhas("Media","Cabinet LastSequence"))=={"#payload.cab":str(len(arqs))}
    subprocess.run([sistema/"expand.exe",cab,"-F:*",ex],check=True,stdout=subprocess.DEVNULL,timeout=60)
    assert len(list(ex.iterdir()))==len(arqs)
    root=tmp/"Arquivos de Programas"/"EtiqLoja"
    dados=json.loads((v/"evidencias/imagem.json").read_text("utf8"))
    real={}
    for k,comp,n,t,i in arqs:
        parts=[n.split("|")[-1]]
        d=comps[comp]
        while d!="ETIQDIR":
            d,dirnome=meta[d]
            parts.insert(0,dirnome)
            assert len(parts)<24
        assert all(re.fullmatch(r"[A-Za-z0-9_.!+ -]+",x) and x not in [".",".."] for x in parts),parts
        rel=Path(*parts)
        p=root/rel
        assert p.resolve().is_relative_to(root) and not p.exists()
        assert k=="F%05d"%int(i) and (ex/k).stat().st_size==int(t)
        p.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ex/k,p)
        from msi import versao_pe
        assert versions[k]==versao_pe(p),rel
        real[str(rel)]=digest(p)
    assert real==dados
    def afetado(nome):
        from runtime import dll_vc
        return dll_vc(Path(nome).name) or Path(nome).name.lower().startswith(("imagemath.", "_imagingmath."))
    assert not any(map(afetado,real))
    for arquivo in root.rglob("*.zip"):
        with zipfile.ZipFile(arquivo) as z:
            assert not any(map(afetado,z.namelist()))
    assert [p.name for p in root.iterdir() if p.is_file()]==['EtiqLoja.exe']
    assert all(p.suffix.lower() not in {'.db','.pfx','.pem','.sqlite','.pdf','.docx','.lnk','.pyc','.cmd','.bat','.log'} for p in root.rglob('*'))
    with zipfile.ZipFile(root/"runtime/python315.zip") as z:
        assert not any(n.split('/')[0] in {"venv","ensurepip","site-packages","pip","test"} or ".." in n.split("/") for n in z.namelist())
    for p in root.rglob('*'):
        if p.is_file():
            b=p.read_bytes().lower()
            for s in (os.environ['USERPROFILE'].lower(),'github'+'_pat_','-----begin private'+' key-----'):
                assert all(s.encode(cod) not in b for cod in ('utf8','utf-16-le')),p.name
    print('MSI e CAB idênticos. Arquivos e hashes conferidos:',len(real),flush=True)
    for teste in ("entrada.py","worker.py"):
        subprocess.run([sys.executable,'-B','-X','utf8',str(v/'testes'/teste),str(root)],check=True,timeout=170)
    (v/"evidencias/pacote.json").write_text(json.dumps(dict(exe=digest(exe),msi=digest(msi),cab=digest(cab),arquivos=len(real)),indent=2),"utf8")
if __name__=="__main__":
    with TemporaryDirectory() as t:conferir(Path(t))

