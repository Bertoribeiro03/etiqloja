"""Perfil independente por usuário. Nenhum vínculo de hardware importado."""
from contextlib import closing
from pathlib import Path
import os, sqlite3, json
from hashlib import sha256
from privacidade import arquivo_privado,pasta_privada,caminho,privado,exigir

def raiz():
    anterior=caminho(Path(os.environ["LOCALAPPDATA"])/"EtiqLoja")
    if not anterior.exists():pasta_privada(anterior)
    privado(anterior)
    return pasta_privada(anterior/"V6")

def saidas():
    from PySide6.QtCore import QStandardPaths
    docs=QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
    exigir(bool(docs))
    p=caminho(Path(docs)/"EtiqLoja")
    if not p.exists():pasta_privada(p)
    from perfil_local import somente_origem
    somente_origem(p)
    return pasta_privada(p/"V6")

def importar(dados,origem):
    arquivo_privado(origem)
    privado(origem.parent)
    exigir(origem.is_file() and 0<origem.stat().st_size<=4194304)
    def conferir():
        for ext in ("-journal","-wal","-shm"):
            anexo=Path(str(origem)+ext)
            exigir(not anexo.exists() and not anexo.is_symlink())
        return sha256(arquivo_privado(origem).read_bytes()).digest()
    ref=conferir()
    with closing(sqlite3.connect(origem.as_uri()+"?mode=ro&immutable=1",uri=True)) as c:
        c.execute("PRAGMA trusted_schema=OFF")
        exigir(c.execute("PRAGMA quick_check").fetchall()==[("ok",)])
        linhas=c.execute("""select chave,valor from preferencias where
            (chave in ('tema','avatar','recolhido','dias') or chave glob 'perfil/*')
            and length(valor)<8192 and length(chave)<256 limit 101""").fetchall()
    exigir(len(linhas)<=100 and conferir()==ref)
    with dados.db(True) as db:
        for k,v in linhas:
            x=json.loads(v)
            if k.startswith("perfil/"):
                if not isinstance(x,dict) or any(type(x.get(i)) not in (float,int) or not -100<=x[i]<=100 for i in ("x","y","margem")):continue
                if any(type(x[i])!=bool for i in ("paisagem","ajustar") if i in x):continue
                if any(type(x[i])!=int or not 1<=x[i]<=16 for i in ("por_face","duplex") if i in x):continue
                v=json.dumps({i:x[i] for i in ("x","y","margem","paisagem","ajustar","por_face","duplex","dpi","bandeja","papel") if i in x})
            elif k=="tema" and x not in ("claro","escuro"):continue
            elif k=="avatar" and not isinstance(x,str):continue
            elif k=="dias" and not (type(x)==int and 1<=x<=365):continue
            elif k=="recolhido" and type(x)!=bool:continue
            db.execute("insert or ignore into preferencias values(?,?)",(k,v))
        exigir(conferir()==ref)

def oferecer(dados):
    from PySide6.QtWidgets import QMessageBox as M
    if dados.obter("migracao_v6"):return
    from perfil_local import MARCA
    local=dados.base.parent
    docs=dados.documentos.parent
    origem=(local if (local/MARCA).is_file() else docs)/"Configuracoes"/"perfis_v3.sqlite"
    if not origem.is_file():origem=local/"Configuracoes"/"perfis_v3.sqlite"
    if not origem.is_file():return
    if M.question(None,"Configurações anteriores","Copiar aparência e perfis de impressão da V5.5? "
        "Os originais permanecem intactos. Histórico, autorizações e monitoramento USB ficam separados.",
        M.Yes|M.No,M.No)==M.Yes:
        try:importar(dados,origem)
        except (ValueError,sqlite3.Error,OSError,RecursionError):
            M.warning(None,"Preferências","Cópia interrompida. Confira se a V5.5 foi fechada e se a pasta é privada.")
            return
    dados.definir("migracao_v6",True)

