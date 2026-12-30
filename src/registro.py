"""Extensão do banco do EtiqLoja. Somente vocabulário fechado e contagens."""
from datetime import datetime
from uuid import uuid4
import json
import sqlite3
import re
import os
import ctypes
from diagnostico import CATALOGO,linha,correlacao,versao_segura
from central_windows import VERSAO

ACOES=("Início","Etiquetas","Impressão","Monitoramento","Histórico","Diagnóstico e logs",
       "Central de ajuda","Configurações","Importar","Exportar","Reimprimir","Calibrar",
       "Salvar","Limpar","Confirmar","Revisar","Copiar","Cancelar","Alterar","Selecionar",
       "Conferir","Atualizar","Fechar","Abrir","Restaurar","Voltar","Gerar","Prévia","Detalhes",
       "Composição","Perfil","Zoom","Lote","Validação","Sessão","Consulta","Retenção",
       "Calibração","Impressão e PDF","Diálogo","Confirmação","Checklist","Pasta","Remover","Comando")
DECISOES=("aceito","recusado","invalidado","bloqueado","cancelado","solicitado","registrado","incerto","confirmado")
FONTES=("Aplicativo","Windows","Operador","Motor","Simulação")
FALHAS=(OSError,sqlite3.Error)


def agora():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def preparar(db):
    cols={r[1] for r in db.execute("PRAGMA table_info(diagnostico)")}
    for k in ("uid","sessao","lote","acao","decisao","origem","instante","ultimo","vezes","quantidade"):
        if k not in cols:
            db.execute("ALTER TABLE diagnostico ADD COLUMN "+k+(" INTEGER" if k in ("vezes","quantidade") else " TEXT"))
    db.execute("""CREATE TABLE IF NOT EXISTS decisoes (
       id INTEGER PRIMARY KEY, instante TEXT NOT NULL, versao TEXT NOT NULL, sessao TEXT,
       lote TEXT, plano TEXT NOT NULL, codigo TEXT NOT NULL, decisao TEXT NOT NULL,
       origem TEXT, opcoes TEXT NOT NULL, evento TEXT NOT NULL UNIQUE)""")
    db.execute("CREATE TABLE IF NOT EXISTS abertas(sessao TEXT PRIMARY KEY,pid INTEGER)")


def vivo(pid):
    if not isinstance(pid,int) or not 0<pid<2**32:return True
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.OpenProcess.restype=ctypes.c_void_p
    h=k.OpenProcess(0x1000,False,pid)
    if not h:return ctypes.get_last_error()!=87
    k.CloseHandle(ctypes.c_void_p(h))
    return True


class Eventos:
    def iniciar_sessao(self):
        try:
            with self.db() as db:
                for sid,pid in db.execute("SELECT * FROM abertas").fetchall():
                    if not vivo(pid):
                        self._evento(db,"EL003",sid)
                        db.execute("DELETE FROM abertas WHERE sessao=?",(sid,))
                db.execute("INSERT OR IGNORE INTO abertas VALUES(?,?)",(self.sessao_id,os.getpid()))
                self._evento(db,"EL001")
        except FALHAS:self.falha_registro=True

    def terminar_sessao(self):
        try:
            with self.db() as db:
                self._evento(db,"EL002")
                db.execute("DELETE FROM abertas WHERE sessao=?",(self.sessao_id,))
                self._rodar(db)
        except FALHAS:self.falha_registro=True

    def _evento(self,db,codigo,chave="",acao="",decisao="",origem="",quantidade=0,lote=None,instante=None):
        import dados
        codigo=codigo if codigo in CATALOGO else "EL999"
        modulo,cat,nivel,*_=CATALOGO[codigo]
        origem=origem if origem in FONTES else ("Windows" if modulo=="Windows" else "Motor" if modulo in ("Montagem","Conferência") else "Aplicativo")
        acao=acao if acao in ACOES else cat
        decisao=decisao if decisao in DECISOES else ""
        quantidade=quantidade if type(quantidade) is int and 0<=quantidade<=10**8 else 0
        chave=correlacao(chave)
        t=instante or agora()
        uid=uuid4().hex
        if codigo in ("EL301","EL302","EL303","EL304","EL305","EL226") and not decisao:
            r=db.execute("""SELECT id,uid FROM diagnostico WHERE id=(SELECT max(id) FROM diagnostico)
                AND sessao=? AND lote=? AND codigo=? AND chave=? AND acao=?
                AND julianday(?)-julianday(ultimo) BETWEEN 0 AND 60.0/86400""",
                (self.sessao_id,self.lote_id,codigo,chave,acao,t)).fetchone()
            if r:
                db.execute("UPDATE diagnostico SET vezes=vezes+1,ultimo=?,data=datetime('now','localtime') WHERE id=?",(t,r[0]))
                return r[1]
        db.execute("""INSERT INTO diagnostico(data,codigo,versao,chave,uid,sessao,lote,acao,decisao,origem,instante,ultimo,vezes,quantidade)
          VALUES(datetime('now','localtime'),?,?,?,?,?,?,?,?,?,?,?,1,?)""",
          (codigo,VERSAO,chave,uid,self.sessao_id,correlacao(self.lote_id if lote is None else lote),acao,decisao,origem,t,t,quantidade))
        self._rodar(db)
        return uid

    @staticmethod
    def _rodar(db):
        import dados
        db.execute("""DELETE FROM diagnostico WHERE id <= (SELECT max(id)-? FROM diagnostico)
           AND coalesce(sessao,'') NOT IN (SELECT sessao FROM abertas)""",(dados.LIMITE,))

    def log(self,codigo,chave="",**kwargs):
        try:
            with self.db() as db:self._evento(db,codigo,chave,**kwargs)
            return codigo in CATALOGO
        except FALHAS:
            self.falha_registro=True
            return False

    def auditar(self,envio,decisao,avisos=(),*,origem="Operador"):
        """Uma transação durável para todas as decisões da revisão, antes da fila."""
        if decisao not in DECISOES or origem not in FONTES or not correlacao(envio.chave):return False
        p=envio.plano
        if decisao=="aceito" and (not p.revisado or not p.dispositivo or p.erros):return False
        codigos={"aceito":"EL220","recusado":"EL312","invalidado":"EL222","bloqueado":"EL224",
                 "solicitado":"EL223","incerto":"EL311","registrado":"EL310","cancelado":"EL312"}
        if decisao not in codigos:return False
        if any(c not in {"EL109","EL114","EL115","EL211","EL213","EL215","EL216","EL219","EL225"} or CATALOGO[c][2]!="Aviso" for c in avisos):return False
        from central_windows import identidade
        resumo=dict(papel=p.opc.mm,margem=p.opc.margem,ajuste=[p.opc.x,p.opc.y],
                    paisagem=p.opc.paisagem,escala=p.escala,duplex=p.opc.duplex,
                    copias=p.opc.copias,por_face=p.opc.por_face,folhas=p.folhas,
                    paginas=len(p.sel.indices),volumes=len(p.sel.volumes),
                    resolucao=p.dispositivo.dpi if p.dispositivo else None,
                    fila=identidade(envio.args[0].nome) if envio.args else "",
                    selecao=p.sel.modo if p.sel.modo in ("Todas","Atual","Volumes","Páginas") else "",
                    alertas=list(avisos),reimpressao=bool(envio.reimpressao))
        if hasattr(envio,"parametros_revisao"):
            extra=envio.parametros_revisao
            resumo["revisao"]={k:extra[k] for k in ("bandeja","calibracao","faces","principais","extras","ajuste_automatico")
                                if type(extra.get(k)) in (bool,int)}
        try:
            with self.db() as db:
                db.execute("BEGIN IMMEDIATE")
                for cod in [codigos[decisao],*avisos]:
                    uid=self._evento(db,cod,envio.chave,"Confirmação",decisao,origem)
                    db.execute("INSERT INTO decisoes VALUES(NULL,?,?,?,?,?,?,?,?,?,?)",
                        (agora(),VERSAO,self.sessao_id,correlacao(self.lote_id),envio.chave,cod,decisao,origem,
                         json.dumps(resumo,allow_nan=False),uid))
            return True
        except (OSError,sqlite3.Error,ValueError,TypeError):
            self.falha_registro=True
            return False

    def expirar(self):
        try:
            dias=self.obter("dias",30)
            with self.db() as db:
                qtd=db.execute("""DELETE FROM diagnostico WHERE data<datetime('now','localtime',?)
                  AND coalesce(sessao,'') NOT IN (SELECT sessao FROM abertas)""",(f"-{dias} days",)).rowcount
            if qtd:self.log("EL008",quantidade=qtd)
            self.removidos=qtd
            return qtd
        except FALHAS:
            self.falha_registro=True
            self.log("EL009")
            return None

    def diagnosticos(self):
        import dados
        with self.db() as db:
            rows=db.execute("""SELECT data,codigo,versao,chave,acao,decisao,origem,vezes,quantidade,instante,ultimo
                   FROM diagnostico WHERE data>=datetime('now','localtime',?) OR sessao IN (SELECT sessao FROM abertas)
                   ORDER BY id DESC LIMIT ?""",(f"-{self.obter('dias',30)} days",dados.LIMITE)).fetchall()
        ret=[]
        for data,cod,v,k,acao,dec,orig,n,q,t,u in rows:
            if not isinstance(data,str) or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d",data):continue
            cod=cod if cod in CATALOGO else "EL999"
            v=versao_segura(v)
            ret.append((*linha(data,cod,v,k),acao if acao in ACOES else CATALOGO[cod][1],
                dec if dec in DECISOES else "",orig if orig in FONTES else "Aplicativo",
                str(n if type(n)==int else 1),str(q if type(q)==int else 0),
                *(x if isinstance(x,str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}[+-]\d\d:\d\d",x) else "" for x in (t,u))))
        return ret

