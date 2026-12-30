"""Monta a imagem MSI em diretório novo. Não instala pacotes."""
from pathlib import Path
import sys,os,zipfile,shutil,hashlib,base64,json,importlib.metadata as md,struct
V=Path(__file__).resolve().parents[1]
S=V/"src"
sys.path.insert(0,str(S))
from dependencias import verificar
B=V/"build"
R=B/"imagem"
PY=Path(sys.base_prefix)
LIB=Path(sys.prefix)/"Lib"/"site-packages"
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def copiar(p,d):
    assert p.is_file() and not p.is_symlink() and p.resolve()==p
    d.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(p,d)

def imports(p):
    data=p.read_bytes()
    def n(pos):return struct.unpack_from("<I",data,pos)[0]
    def w(pos):return struct.unpack_from("<H",data,pos)[0]
    pos=n(60)
    assert data[pos:pos+4]==b"PE\0\0" and w(pos+4)==0x8664,p
    header=pos+24
    start=header+w(pos+20)
    def raw(rva):
        for sec in range(start,start+40*w(pos+6),40):
            if n(sec+12)<=rva<n(sec+12)+n(sec+16):
                return rva-n(sec+12)+n(sec+20)
        raise ValueError(p.name)
    for ix,size,offset in [(1,20,12),(13,32,4)]:
        table=n(header+112+ix*8)
        if not table:continue
        off=raw(table)
        while n(off+offset):
            addr=raw(n(off+offset))
            yield data[addr:data.index(b"\0",addr)].decode("ascii").lower(),ix==13
            off+=size

def zxing_local(rt):
    item=json.loads((S/"dependencias.json").read_text("utf8"))["distribuicao"]["zxing-cpp"]
    roda=V/"preparacao-vc"/item["arquivo"]
    if not roda.is_file() or roda.resolve()!=roda or digest(roda)!=item["sha256"]:
        raise ValueError("Roda ZXing ausente ou divergente. Confira scripts/zxing_build.py.")
    with zipfile.ZipFile(roda) as z:
        for nome in ("zxingcpp/__init__.py","zxingcpp/zxingcpp.pyd"):
            p=rt/"packages"/nome
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(z.read(nome))
    for dep,_ in imports(p):
        if dep not in {"kernel32.dll","python3.dll"} and not dep.startswith("api-ms-win-crt-"):
            raise ValueError("Dependência inesperada do ZXing: "+dep)

def dll_vc(nome):
    return nome.lower().startswith(("msvcp","vcruntime","concrt","vcomp","vccorlib")) and nome.lower().endswith(".dll")

def audit():
    bins=[p for p in R.rglob("*") if p.suffix.lower() in (".pyd",".dll",".exe")]
    names={p.name.lower() for p in bins}
    if any(map(dll_vc,names)):
        raise ValueError("O Visual C++ é pré-requisito externo.")
    info={}
    for p in bins:
        vals={}
        for dep,delay in imports(p):
            if dll_vc(dep) and dep not in {"msvcp140.dll","msvcp140_1.dll","msvcp140_2.dll","vcruntime140.dll","vcruntime140_1.dll"}:
                raise ValueError("Rever pré-requisito Visual C++: "+dep)
            tipo=("privado" if dep in names else "Windows/API" if dep.startswith(("api-","ext-")) or
                  (Path(os.environ["WINDIR"])/"System32"/dep).exists() else "verificar")
            vals[dep]=tipo+(" (sob demanda)" if delay else "")
        info[p.relative_to(R).as_posix()]=vals
    (V/"evidencias/pe.json").write_text(json.dumps(info,indent=1),"utf8")
    print("PE x64",len(bins),"rever",set(k for d in info.values() for k,v in d.items() if v.startswith("verificar")))

def montar():
    pacotes=verificar()
    # GHSA-rr9w-vmjp-9cg9. A roda de desenvolvimento continua íntegra.
    exclusoes=json.loads((S/"dependencias.json").read_text("utf8"))["exclusoes_empacotamento"]
    assert exclusoes=={"pillow":["PIL/ImageMath.py","PIL/_imagingmath.cp315-win_amd64.pyd"]}
    R.mkdir(exist_ok=False)
    rt=R/"runtime"
    for n in ["python.exe","pythonw.exe","python315.dll","python3.dll"]:
        copiar(PY/n,rt/n)
    for p in (PY/"DLLs").iterdir():
        if p.suffix in (".dll",".pyd") and p.stem not in {"_tkinter","tcl90","tk90","tcl9tk90","libtommath","_remote_debugging","_wmi","winsound"}:
            copiar(p,rt/p.name)
    excluir={"test","tests","idlelib","turtledemo","tkinter","ensurepip","venv","site-packages","config","lib2to3","turtle.py","antigravity.py","__pycache__"}
    with zipfile.ZipFile(rt/"python315.zip","w",zipfile.ZIP_DEFLATED) as z:
        for p in sorted((PY/"Lib").rglob("*.py")):
            rel=p.relative_to(PY/"Lib")
            if not set(rel.parts)&excluir:
                z.writestr(zipfile.ZipInfo(rel.as_posix()),p.read_bytes(),zipfile.ZIP_DEFLATED)
    (rt/"python315._pth").write_text("python315.zip\n.\npackages\n../app\n","ascii")
    modules={"QtCore","QtGui","QtWidgets","QtPrintSupport","QtSvg"}
    qt_dll={s.replace("Qt","Qt6")+".dll" for s in modules}
    for item in pacotes:
        if item["nome"]=="zxing-cpp":
            zxing_local(rt)
            continue
        dist=md.distribution(item["nome"])
        omitir=set(exclusoes.get(item["nome"], ()))
        count=0
        for entry in dist.files:
            rel=Path(entry)
            if rel.suffix.lower() not in (".py",".dll",".pyd",".pywinrt") or ".." in rel.parts:continue
            if "__pyinstaller" in rel.parts:continue
            top=rel.parts[0]
            if top=="PySide6":
                if len(rel.parts)==2:
                    if rel.suffix==".pyd" and rel.stem not in modules:continue
                    if rel.suffix==".dll" and rel.name not in qt_dll|{"pyside6.abi3.dll"}:continue
                elif rel.as_posix() not in {"PySide6/plugins/platforms/qwindows.dll","PySide6/plugins/platforms/qoffscreen.dll","PySide6/plugins/imageformats/qico.dll","PySide6/plugins/imageformats/qjpeg.dll","PySide6/plugins/imageformats/qsvg.dll","PySide6/plugins/styles/qmodernwindowsstyle.dll","PySide6/plugins/iconengines/qsvgicon.dll"}:continue
            elif top=="shiboken6" and rel.suffix==".dll" and rel.name!="shiboken6.abi3.dll":continue
            elif top not in {"shiboken6","PIL","winrt","pymupdf","typing_extensions.py"}:continue
            p=LIB/rel
            assert entry.hash and entry.hash.mode=='sha256' and base64.urlsafe_b64encode(bytes.fromhex(digest(p))).rstrip(b'=').decode()==entry.hash.value,p.name
            if rel.as_posix() in omitir:
                omitir.remove(rel.as_posix())
                continue
            copiar(p,rt/"packages"/rel)
            count+=1
        print(item["nome"],count)
        assert count
        assert not omitir, f"Rever exclusões da roda {dist.name}: {omitir}"
    for p in S.glob("*.py"):
        if p.name in {"regressao_segura.py","revisar_interface.py","dependencias.py"}:continue
        copiar(p,R/("workers" if p.name=="leitor_isolado.py" else "app")/p.name)
    for n in ["conferido.svg"]:copiar(S/n,R/"app"/n)
    for p in (S/"assets").rglob("*"):
        if p.is_file():
            rel=p.relative_to(S/"assets")
            copiar(p,R/("licenses" if rel.parts[0]=="juridico" else "assets")/rel)
    for n in ["LICENSE","LICENCAS.md","LICENCA_ETIQLOJA.md","dependencias.json","requirements.lock"]:copiar(S/n,R/"licenses"/n)
    copiar(S/"MANUAL.md",R/"docs"/"Manual.txt")
    audit()
if __name__=="__main__":montar()

