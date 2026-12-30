from pathlib import Path
import subprocess,sys,tempfile,os
v=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(v/'src'),str(v/'src/tests')]
from test_expedicao import pdf,pagina,NF,ET,LS
root=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else v/'build/imagem'
with tempfile.TemporaryDirectory() as temp:
    p=Path(temp)/"amostra sintética.pdf"
    with pdf.open() as d:
        for tipo in [NF,ET,LS]:pagina(d,tipo,itens=[("Kit com 2 peças","Azul, M","TEST-M",3)])
        d.save(p)
    env={k:val for k,val in os.environ.items() if k.upper() in ("WINDIR","SYSTEMROOT","TEMP","TMP","USERPROFILE","LOCALAPPDATA","APPDATA","COMSPEC")}
    env["PATH"]=os.path.join(os.environ["SystemRoot"],"System32")
    run=subprocess.run([str(root/"EtiqLoja.exe"),"--verificar",str(p)],cwd=temp,env=env,timeout=85)
    print("Launcher, Qt, PDF sintético, worker e OCR:",run.returncode)
    assert run.returncode==0

