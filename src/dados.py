"""Persistência local. O histórico só admite estados e contagens definidos aqui."""
import csv
from diagnostico import CATALOGO,LIMITE,correlacao,linha
from central_windows import VERSAO,identidade,ESTADOS_JOB,JOB,estado as descrever
import json
import os
import re
import sqlite3
import ctypes
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from threading import RLock

# Uma gravação por vez no processo, inclusive para a fila assíncrona da interface.
# Preferências usam outro arquivo. Uma consulta do histórico pode consultá-las.
_HISTORICO=RLock()
_PREFERENCIAS=RLock()
from PySide6.QtCore import QStandardPaths

ESTADOS=("PDF gerado","Enviado à fila","Erro","Cancelado","Envio iniciado","Impressão confirmada pelo usuário")
MOTIVOS=("Geração","Reimpressão","Fila Windows","Calibração","Configuração incompatível",
         "Falha na fila ou no driver","Falha ao gravar","Confirmação manual","Seleção incompleta")
COLUNAS=("Evento","Data local","Estado","Volumes","Páginas","Cópias","Folhas","Diagnóstico")


from privacidade import caminho as local, sincronizado as nuvem, pasta_privada, arquivo_privado


def raiz_anterior():
    docs=QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
    path=Path(docs or Path.home()/"Documents")/"EtiqLoja"
    if nuvem(path):
        path=Path(os.environ["LOCALAPPDATA"])/"EtiqLoja"
    return local(path)


def raiz():
    from perfil_v6 import raiz as local_v6
    return local_v6()


def gravar(pasta,tipo,dados,sufixo="pdf"):
    if not re.fullmatch(r"[\w.-]+",tipo) or sufixo not in ("pdf","csv"):
        raise ValueError("Nome de saída inválido.")
    pasta=pasta_privada(pasta)
    agora=datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
    alvo=pasta/f"EtiqLoja_{agora}_{tipo}_{uuid4().hex[:6]}.{sufixo}"
    with alvo.open("xb") as arq:
        try:
            arquivo_privado(alvo)
            arq.write(dados)
            arq.flush()
            os.fsync(arq.fileno())
        except OSError:
            arq.close()
            alvo.unlink(missing_ok=True)
            raise
    if sufixo=="pdf" and pasta.parent.name=="V6":
        # Sem recibo, o desinstalador preserva o arquivo.
        try:
            from hashlib import sha256
            docs=QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
            if docs and pasta.parent==Path(docs)/"EtiqLoja"/"V6" and pasta.name in ("PDFs","Calibracao","Reimpressoes"):
                local_recibo=pasta_privada(raiz()/"Exportacoes")/(alvo.name+".sha256")
                with arquivo_privado(local_recibo).open("x",encoding="ascii") as recibo:
                    recibo.write(sha256(dados).hexdigest())
        except OSError:
            pass
    return alvo


from registro import preparar,Eventos

class Dados(Eventos):
    def __init__(self,pasta=None):
        self.base=pasta_privada(pasta or raiz())
        from perfil_v6 import saidas
        self.documentos=self.base if pasta else saidas()
        for sub in ["PDFs","Reimpressoes","Calibracao"]:
            pasta_privada(self.documentos/sub)
        for sub in ["Configuracoes","Historico","Diagnostico"]:
            pasta_privada(self.base/sub)
        self.falha_registro=False
        self.sessao_id=uuid4().hex
        self.lote_id=''
        self.removidos=0
        self.sessoes={}
        self.arq=self.base/"Historico"/"eventos_v3.sqlite"
        with self.db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS eventos(id INTEGER PRIMARY KEY AUTOINCREMENT,data TEXT,estado TEXT,vol INTEGER,pag INTEGER,cop INTEGER,fol INTEGER,motivo TEXT,impressora TEXT,ref INTEGER)")
            db.execute("""CREATE TABLE IF NOT EXISTS detalhe(
                evento INTEGER PRIMARY KEY, versao TEXT, fila TEXT, chave TEXT UNIQUE, job INTEGER,
                situacao TEXT, atualizacao TEXT, paginas INTEGER, total INTEGER, finalizado INTEGER DEFAULT 0)""")
            db.execute("""CREATE TABLE IF NOT EXISTS diagnostico(
                id INTEGER PRIMARY KEY, data TEXT, codigo TEXT, versao TEXT, chave TEXT)""")
            preparar(db)
        with self.db(True) as db:
            db.execute("CREATE TABLE IF NOT EXISTS preferencias(chave TEXT PRIMARY KEY,valor TEXT)")
        self.expirar()

    @contextmanager
    def db(self,config=False):
        arquivo=self.base/"Configuracoes"/"perfis_v3.sqlite" if config else self.arq
        with _PREFERENCIAS if config else _HISTORICO:
            pasta_privada(arquivo.parent)
            arquivo_privado(arquivo)
            for ext in ("-journal","-wal","-shm"):
                anexo=Path(str(arquivo)+ext)
                if anexo.exists() or anexo.is_symlink():
                    arquivo_privado(anexo)
            db=sqlite3.connect(arquivo,timeout=.25)
            try:
                arquivo_privado(arquivo)
                db.execute("PRAGMA temp_store=MEMORY")
                db.execute("PRAGMA secure_delete=ON")
                with db:
                    yield db
            finally:
                db.close()

    def obter(self,k,padrao=None):
        with self.db(True) as db:
            linha=db.execute("SELECT valor FROM preferencias WHERE chave=?",(k,)).fetchone()
        try:
            valor=json.loads(linha[0]) if linha else padrao
            if k.startswith("perfil/") and valor is not None:
                if not isinstance(valor,dict) or any(type(valor.get(s)) not in (float,int) for s in ("margem","x","y")):
                    return padrao
                if valor.get("duplex",1) not in (1,2,3) or type(valor.get("duplex",1))!=int:
                    return padrao
            if k=="dias" and (type(valor)!=int or not 1<=valor<=365):
                return padrao
            if k=="nome_fila" and type(valor)!=bool:
                return padrao
            return valor
        except (ValueError,TypeError):
            return padrao

    def definir(self,k,v):
        with self.db(True) as db:
            if v is None:
                db.execute("DELETE FROM preferencias WHERE chave=?",(k,))
            else:
                db.execute("INSERT OR REPLACE INTO preferencias VALUES(?,?)",(k,json.dumps(v)))

    def registrar(self,estado,motivo,vol=0,pag=0,cop=1,fol=0,impressora=None,ref=None,*,chave=None,job=None):
        if job is not None and (type(job)!=int or not 0<job<2**32):
            raise ValueError("ID de trabalho inválido.")
        if estado not in ESTADOS or motivo not in MOTIVOS or any(type(n)!=int or not 0<=n<=99999 for n in (vol,pag,cop,fol)):
            raise ValueError("Evento inválido.")
        nome=impressora if self.obter("nome_fila",False) else None
        with self.db() as db:
            if estado==ESTADOS[-1]:
                if not db.execute("SELECT 1 FROM eventos WHERE id=? AND estado=?",(ref,ESTADOS[1])).fetchone():
                    raise ValueError("Selecione um envio à fila.")
                if db.execute("SELECT 1 FROM eventos WHERE ref=?",(ref,)).fetchone():
                    raise ValueError("Envio já confirmado.")
                origem=db.execute("SELECT chave FROM detalhe WHERE evento=?",(ref,)).fetchone()
            evento=db.execute("INSERT INTO eventos VALUES(NULL,datetime('now','localtime'),?,?,?,?,?,?,?,?)",
                              (estado,vol,pag,cop,fol,motivo,nome,ref)).lastrowid
            chave=correlacao(chave) or uuid4().hex
            situacao="Enfileirado" if estado=="Envio iniciado" else "Aceito" if estado==ESTADOS[1] else "Indisponível" if job else ""
            db.execute("""INSERT INTO detalhe VALUES(?,?,?,?,?,?,datetime('now','localtime'),0,0,0)""",
                       (evento,VERSAO,identidade(impressora) if impressora else "",chave,job,situacao))
        codigo={"Envio iniciado":"EL309","PDF gerado":"EL201","Enviado à fila":"EL310","Cancelado":"EL312",
                "Erro":"EL311" if motivo=="Falha na fila ou no driver" else "EL202",
                ESTADOS[-1]:"EL315"}[estado]
        if codigo=="EL315":
            self.log(codigo,origem[0] if origem else chave,origem="Operador",decisao="confirmado")
        else:self.log(codigo,chave,origem="Windows" if codigo in ("EL309","EL310") else "Aplicativo")
        if motivo=="Reimpressão":
            self.log("EL317",chave)
        return evento

    def concluir_envio(self,evento,chave,sucesso):
        with self.db() as db:
            if sucesso:
                db.execute("UPDATE eventos SET estado=? WHERE id=? AND estado='Envio iniciado'",(ESTADOS[1],evento))
            else:
                db.execute("UPDATE eventos SET estado='Erro',motivo='Falha na fila ou no driver' WHERE id=? AND estado='Envio iniciado'",(evento,))
        self.log("EL310" if sucesso else "EL311",chave)

    def listar(self,completo=False):
        # A vista curta omite falhas técnicas antigas, sem excluir o histórico.
        with self.db() as db:
            if completo:return db.execute("SELECT * FROM eventos ORDER BY id DESC").fetchall()
            return db.execute("""SELECT * FROM eventos WHERE estado!='Erro' OR motivo!='Falha ao gravar'
               OR data>=datetime('now','localtime',?) ORDER BY id DESC""",(f"-{self.obter('dias',30)} days",)).fetchall()

    def limpar(self):
        with self.db() as db:
            if db.execute("SELECT 1 FROM detalhe WHERE job>0 AND finalizado=0").fetchone():
                raise OSError("Envio ativo")
            db.execute("DELETE FROM eventos")
            db.execute("DELETE FROM detalhe")
            db.execute("DELETE FROM diagnostico")
        self.sessoes.clear()

    def detalhes(self):
        with self.db() as db:
            db.row_factory=sqlite3.Row
            return {r["evento"]:dict(r) for r in db.execute("SELECT * FROM detalhe ORDER BY evento DESC")}

    def pendentes(self):
        ids={}
        with self.db() as db:
            for fila,job,chave in db.execute("""SELECT fila,job,chave FROM detalhe
                    WHERE job>0 AND finalizado=0 ORDER BY evento DESC"""):
                grupo=ids.setdefault(fila,[])  # Apenas IDs criados por este aplicativo.
                if len(grupo)<30 and correlacao(chave):
                    grupo.append((job,chave))
        return ids

    def observar(self,nome,retornos):
        for chave,r in retornos.items():
            if not correlacao(chave):
                continue
            flags=int(r.get("flags",0))
            novo=descrever(flags,JOB) if flags else r["situacao"]
            if not flags and novo not in ESTADOS_JOB:
                continue
            fim=bool(flags & (128|256|4096)) or novo in ("Não localizado","Identidade não confirmada")
            with self.db() as db:
                atual=db.execute("""SELECT situacao,paginas,total FROM detalhe
                    WHERE chave=? AND fila=? AND job>0 AND finalizado=0""",(chave,identidade(nome))).fetchone()
                if not atual:
                    continue
                dados=(novo,r.get("paginas",atual[1]),r.get("total",atual[2]))
                db.execute("""UPDATE detalhe SET situacao=?,paginas=?,total=?,finalizado=?,
                    atualizacao=datetime('now','localtime') WHERE chave=?""",(*dados,int(fim),chave))
            if atual!=dados:
                self.log("EL316" if flags&(1|2|32|64|512|1024) else
                         "EL314" if fim or "flags" not in r else "EL313",chave)

    def relatorio(self):
        import io
        buf=io.StringIO()
        writer=csv.writer(buf,delimiter=";")
        writer.writerow(COLUNAS)
        for r in self.listar(True):
            writer.writerow(r[:8])
        return gravar(self.base/"Diagnostico","Diagnostico",buf.getvalue().encode("utf-8-sig"),"csv")
