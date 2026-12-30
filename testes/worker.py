"""PDF sintético gerado fora do produto. Comparação dentro do runtime extraído."""
from pathlib import Path
import os,sys,subprocess, tempfile, json,time
from hashlib import sha256
v=Path(__file__).resolve().parents[1]
if sys.argv[1]!="--interno":
    root=Path(sys.argv[1]).resolve()
    sys.path[:0]=[str(v/"src"),str(v/"src/tests")]
    from test_expedicao import A,B,C,ET,NF,LS,pdf,pagina
    with tempfile.TemporaryDirectory() as t:
        fontes=[]
        for arq,tipos in (("fiscal.pdf",[NF]),("envio.pdf",[ET,LS])):
            caminho=Path(t)/arq
            with pdf.open() as doc:
                for tipo in tipos:
                    for r,n in ([(C,14),(B,3),(A,1)] if tipo==NF else [(A,1),(B,3),(C,14)]):
                        itens=[("Kit com 2 peças",f"Cor {i}, M",f"TEST-{i}",i+1) for i in range(n)]
                        pagina(doc,tipo,r,itens=itens)
                doc.save(caminho)
            fontes.append(caminho)
        env={k:val for k,val in os.environ.items() if k.upper() in ("TEMP","TMP","SYSTEMROOT","WINDIR","USERPROFILE","LOCALAPPDATA","APPDATA","COMSPEC")}
        env.update(PATH=os.path.join(os.environ["SystemRoot"],"System32"),QT_QPA_PLATFORM="offscreen")
        subprocess.run([root/"runtime/python.exe","-I","-S","-B",str(Path(__file__).resolve()),"--interno",*fontes],cwd=t,env=env,check=True,timeout=110)
    sys.exit()
root=Path(sys.executable).parent.parent
assert all(Path(p).resolve().is_relative_to(root) for p in sys.path)
import isolamento,pymupdf as pdf
import ssl, sqlite3, PIL.Image, PySide6.QtWidgets, winrt.windows.media.ocr, zxingcpp
assert Path(zxingcpp.__file__).resolve().is_relative_to(root/"runtime")
for fmt in (zxingcpp.BarcodeFormat.Code128,zxingcpp.BarcodeFormat.QRCode):
    code=zxingcpp.create_barcode("123456789012345",fmt)
    decoded=zxingcpp.read_barcode(zxingcpp.write_barcode_to_image(code,scale=3))
    assert decoded and decoded.format==fmt and decoded.text=="123456789012345"
print("7 importações e ciclo de geração/leitura Code128 e QR verificados",flush=True)
import juridico,marca,versoes
assert all(juridico.ler(t) for t in juridico.ACERVO)
assert all((marca.PASTA/n).is_file() for n in marca.ARQUIVOS.values())
assert versoes.VERSAO=="7.0.1" and not (root/"app/versoes_demo.json").exists()
print("Documentos íntegros",len(juridico.ACERVO),"artes",len(marca.ARQUIVOS),"e versão",flush=True)
from leitura import ocr
from lote import Modelo,Ajuste
from PIL import Image,ImageDraw,ImageFont
from importlib.util import find_spec
from io import BytesIO
assert find_spec("PIL.ImageMath") is None
assert find_spec("PIL._imagingmath") is None
assert isolamento.RAIZ==root/"app"
im=Image.new("RGB",(690,120),"white")
fonte=ImageFont.truetype(str(Path(os.environ["WINDIR"])/"Fonts/arial.ttf"),54)
ImageDraw.Draw(im).text((35,20),"ETIQUETA 12345",font=fonte,fill="black")
for formato in ("PNG","TIFF"):
    arquivo=BytesIO()
    im.save(arquivo,format=formato)
    with Image.open(arquivo) as aberta:
        assert aberta.convert("L").tobytes()==im.convert("L").tobytes()
        if formato=="PNG":
            assert "12345" in ocr(aberta)
print("PNG, TIFF e ausência de ImageMath no runtime conferidos",flush=True)
print("OCR WinRT reconheceu a sequência sintética",flush=True)
abrir=subprocess.Popen
processos=[]
def monitor(cmd,**kw):
    assert Path(cmd[0])==Path(sys.executable) and Path(cmd[-1])==root/"workers/leitor_isolado.py"
    p=abrir(cmd,**kw)
    processos.append(p)
    return p
subprocess.Popen=monitor
def ler(**kw):
    return isolamento.processar_isolado(sys.argv[2:],lambda *a:None,Ajuste(),lambda i:None,lambda v:False,Modelo(),**kw)
for erro,kwargs in [(TimeoutError,{"prazo":.035}),(InterruptedError,{"cancelado":lambda:bool(processos and processos[-1] not in anteriores)})]:
    anteriores=list(processos)
    try:ler(**kwargs)
    except erro:pass
    else:raise AssertionError("Limite ausente")
    assert len(processos)==len(anteriores)+1 and processos[-1].poll()!=None and processos[-1].stdout.closed and processos[-1].stdin.closed
    print(erro.__name__,"worker encerrado e canais fechados",flush=True)
l=ler()
assert processos[-1].returncode==0
with pdf.open(stream=l.dados,filetype="pdf") as doc:
    resultado=dict(totais=l.totais,ordem=[(p.volume,p.ordem,p.total) for p in l.paginas],provas=list(l.provas.values()),
        texto=[sha256(p.get_text().encode()).hexdigest() for p in doc],
        pixels={dpi:[sha256(p.get_pixmap(dpi=dpi).samples).hexdigest() for p in doc] for dpi in (203,300,600)})
    assert len(doc)==7
ref=json.loads((v/"testes/referencia55.json").read_text("utf8"))
assert json.loads(json.dumps(resultado))==ref
assert [v[0] for v in resultado["provas"]]==[4,4,4]
print("12 símbolos nas três principais, provas digitais preservadas",flush=True)
(v/"evidencias/equivalencia.json").write_text(json.dumps(resultado,indent=1),"utf8")
print("V5.5 = V7 em ordem, totais, provas, texto e 21 rasters")

