"""Banco de instalação x64 e gabinete privado."""
import ctypes as c
from pathlib import Path
import os,uuid,subprocess,hashlib,json
from contextlib import contextmanager
V=Path(__file__).resolve().parents[1]
B=V/'build'
R=B/'imagem'
M=B/'msi'
TARGET=M/'EtiqLoja.msi'
VERSION="7.0.1"
UPGRADE="{A1D3F647-5E5B-48D9-B3FD-C1D1BA17955B}"
def guid(s):return "{"+str(uuid.uuid5(uuid.UUID(UPGRADE),s)).upper()+"}"
# A retirada de componentes exige um ProductCode novo, mesmo na 7.0.1.
PRODUCT=guid("product:"+VERSION+":sem-imagemath-vc-externo-avisos")
INCLUI_ANTERIOR_MESMA_VERSAO=512 if VERSION=="7.0.1" else 0
MSI=c.WinDLL('msi.dll',winmode=0x800)
def ok(rc):
    if rc:raise OSError(rc,c.FormatError(rc))
@contextmanager
def handle(func,*a):
    h=c.c_uint()
    ok(func(*a,c.byref(h)))
    try:yield h
    finally:MSI.MsiCloseHandle(h)
def table(db,name,fields,types,key,rows):
    assert len(fields.split())==len(types.split()),name
    with (M/(name+'.idt')).open("w",encoding='ascii',newline="") as t:
        for line in [fields.split(),types.split(),[name]+key.split(),*rows]:
            t.write('\t'.join(map(str,line))+'\r\n')
    try:ok(MSI.MsiDatabaseImportW(db,str(M),name+'.idt'))
    except Exception:
        print("Tabela",name)
        raise
def embed(db):
    with handle(MSI.MsiDatabaseOpenViewW,db,"INSERT INTO ~_Streams~ (~Name~, ~Data~) VALUES (?, ?)".replace("~",chr(96))) as query:
        record=MSI.MsiCreateRecord(2)
        try:
            ok(MSI.MsiRecordSetStringW(record,1,"payload.cab"))
            ok(MSI.MsiRecordSetStreamW(record,2,str(M/'payload.cab')))
            ok(MSI.MsiViewExecute(query,record))
        finally:MSI.MsiCloseHandle(record)
def summary(db,package):
    with handle(MSI.MsiGetSummaryInformationW,db,None,15) as info:
        for pid,s in [(2,'Installation Database'),(3,'EtiqLoja'),(4,'EtiqLoja'),(7,'x64;1046'),(9,package),(18,'EtiqLoja Build')]:
            ok(MSI.MsiSummaryInfoSetPropertyW(info,pid,30,0,None,s))
        for pid,n in [(1,1252),(14,500),(15,2),(19,2)]:
            ok(MSI.MsiSummaryInfoSetPropertyW(info,pid,2 if pid==1 else 3,n,None,None))
        ok(MSI.MsiSummaryInfoPersist(info))
def versao_pe(p):
    if p.suffix.lower() not in {".exe", ".dll", ".pyd"}:
        return ""
    buf=c.create_unicode_buffer(64)
    n=c.c_uint(len(buf))
    rc=MSI.MsiGetFileVersionW(str(p),buf,c.byref(n),None,None)
    if rc==1006:  # ERROR_FILE_INVALID, PE sem informação de versão
        return ""
    ok(rc)
    return buf.value

def make():
    M.mkdir(exist_ok=True)
    files=sorted(p.relative_to(R) for p in R.rglob("*") if p.is_file())
    assert not any(p.suffix.lower() in (".log",".pyc",".pdf",".sqlite",".docx",".lnk") or "tests" in p.parts or (R/p).resolve()!=R/p for p in files)
    assert Path("uninstall/Remover.exe") in files
    tree={str(p):hashlib.sha256((R/p).read_bytes()).hexdigest() for p in files}
    (V/'evidencias/imagem.json').write_text(json.dumps(tree,indent=1),"utf8")
    package=guid(json.dumps(tree))
    directories=[('TARGETDIR','','SourceDir'),('ProgramFiles64Folder','TARGETDIR','.'),('ETIQDIR','ProgramFiles64Folder','EtiqLoja')]
    dirs={Path('.'):'ETIQDIR'}
    components=[]
    records=[]
    ddf=['.OPTION EXPLICIT','.Set CabinetNameTemplate=payload.cab','.Set DiskDirectoryTemplate=..\\msi','.Set MaxDiskSize=0','.Set Cabinet=on','.Set Compress=on','.Set CompressionType=MSZIP','.Set RptFileName=..\\msi\\pack.rpt','.Set InfFileName=..\\msi\\pack.inf']
    for i,p in enumerate(files,1):
        for d in reversed(p.parents):
            if d in dirs:continue
            idx=len(dirs)
            dirs[d]="D"+str(idx)
            directories.append((dirs[d],dirs[d.parent],f"ELD{idx:05}|{d.name}"))
        name="F%05d"%i
        if p.name=="EtiqLoja.exe":principal=name
        components.append((name,guid("file:"+str(p).lower()),dirs[p.parent],256,"",name))
        short=("EL%06d"%i)+p.suffix[:4].upper()
        records.append((name,name,short+"|"+p.name,(R/p).stat().st_size,versao_pe(R/p),"","512",i))
        ddf.append(f'"{p}" {name}')
    (M/'pack.ddf').write_text("\n".join(ddf)+"\n",'ascii')
    subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/makecab.exe'),'/F',r'..\msi\pack.ddf'],cwd=R,check=True,stdout=subprocess.DEVNULL)
    with handle(MSI.MsiOpenDatabaseW,str(TARGET),c.c_void_p(3)) as db:
        summary(db,package)
        def put(*a):table(db,*a)
        put("Property","Property Value","s72 l0","Property",[
            ("ProductCode",PRODUCT),("ProductLanguage",1046),("ProductName","EtiqLoja"),
            ("ProductVersion",VERSION),("Manufacturer","EtiqLoja"),("UpgradeCode",UPGRADE),
            # Custo calculado antes de RemoveExistingProducts. A versão anterior
            # desaparece dentro da transação. Repor também os PE de mesma versão.
            ("REINSTALLMODE","amus"),("ALLUSERS",1),("ARPSYSTEMCOMPONENT",1),("REBOOT","ReallySuppress"),
            ("MSIRESTARTMANAGERCONTROL","Disable"),("SecureCustomProperties","ANTERIOR;MAISNOVA;ETIQDIR")])
        put("Directory","Directory Directory_Parent DefaultDir","s72 S72 l255","Directory",directories)
        put("Feature","Feature Feature_Parent Title Description Display Level Directory_ Attributes","s38 S38 L64 L255 I2 i2 S72 i2","Feature",
            [("Principal","","EtiqLoja","",1,1,"ETIQDIR",0)])
        put("Component","Component ComponentId Directory_ Attributes Condition KeyPath","s72 S38 s72 i2 S255 S72","Component",components)
        put("FeatureComponents","Feature_ Component_","s38 s72","Feature_ Component_",[("Principal",x[0]) for x in components])
        put("File","File Component_ FileName FileSize Version Language Attributes Sequence","s72 s72 l255 i4 S72 S20 I2 i2","File",records)
        put("Media","DiskId LastSequence DiskPrompt Cabinet VolumeLabel Source","i2 i4 L64 S255 S32 S72","DiskId",[(1,len(files),"","#payload.cab","","")])
        key=r"Software\Microsoft\Windows\CurrentVersion\Uninstall\EtiqLoja.Desktop"
        put("Registry","Registry Root Key Name Value Component_","s72 i2 l255 L255 L0 s72","Registry",
            [("Reg"+str(n),2,key,k,v,principal) for n,(k,v) in enumerate([
                ("DisplayName","EtiqLoja"),("DisplayVersion",VERSION),("Publisher","EtiqLoja"),
                ("InstallLocation","[ETIQDIR]"),("ProductCode",PRODUCT),
                ("DisplayIcon","[ETIQDIR]EtiqLoja.exe"),("UninstallString",r'"[ETIQDIR]uninstall\Remover.exe"'),
                ("NoModify","#1"),("NoRepair","#1"),("EstimatedSize","#"+str(sum(x[3] for x in records)//1024))])])
        put("Upgrade","UpgradeCode VersionMin VersionMax Language Attributes Remove ActionProperty","s38 S20 S20 S255 i4 S255 s72",
            "UpgradeCode VersionMin VersionMax Language Attributes",[(UPGRADE,"",VERSION,"",INCLUI_ANTERIOR_MESMA_VERSAO,"","ANTERIOR"),(UPGRADE,VERSION,"","",2,"","MAISNOVA")])
        put("LaunchCondition","Condition Description","s255 l255","Condition",[("VersionNT64 AND NOT MAISNOVA","Requer Windows x64 e versao compativel.")])
        seq="""FindRelatedProducts 25
LaunchConditions 100
CostInitialize 800
FileCost 900
CostFinalize 1000
InstallValidate 1400
InstallInitialize 1500
RemoveExistingProducts 1510
ProcessComponents 1600
UnpublishFeatures 1800
RemoveRegistryValues 2600
RemoveFiles 3500
InstallFiles 4000
WriteRegistryValues 5000
RegisterUser 6000
RegisterProduct 6100
PublishFeatures 6300
PublishProduct 6400
InstallFinalize 6600"""
        put("InstallExecuteSequence","Action Condition Sequence","s72 S255 I2","Action",[(a,"ANTERIOR AND NOT Installed" if a=="RemoveExistingProducts" else "",i) for a,i in (s.split() for s in seq.splitlines())])
        embed(db)
        ok(MSI.MsiDatabaseCommit(db))
    print("MSI",len(files),TARGET.stat().st_size,PRODUCT)
if __name__=='__main__':make()

