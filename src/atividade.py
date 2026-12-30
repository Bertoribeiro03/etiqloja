"""Eventos de interface sem texto livre. Decisões de impressão são síncronas em registro."""
from queue import Queue,Full
from shiboken6 import isValid
from threading import Thread
from PySide6.QtCore import QObject,QEvent
from PySide6.QtWidgets import QApplication,QDialog,QPushButton
from registro import ACOES,agora,FALHAS


def comando(b):
    if b.property("pagina") is not None:return "Prévia"
    # O nome do arquivo, rótulo de item ou conteúdo de campos nunca sai daqui.
    partes=(b.text() or b.accessibleName()).replace("&","").split()
    for palavra in partes[:2]:
        if palavra in ACOES:return palavra
        acao={"Preparar":"Impressão","Imprimir":"Impressão","Adicionar":"Importar",
              "Arraste":"Importar","Ver":"Detalhes","Ampliar":"Zoom","Reduzir":"Zoom",
              "Anterior":"Prévia","Próxima":"Prévia","Ajustar":"Zoom","Visualizar":"Prévia",
              "Conferi":"Conferir","Reter":"Revisar","Abrir":"Abrir","Redefinir":"Restaurar"}.get(palavra)
        if acao:return acao
    return "Comando"


def gravar(fila,dados):
    while True:
        ev=fila.get()
        try:
            if ev is None:return
            cod,acao,lote,hora=ev
            try:
                with dados.db() as db:
                    dados._evento(db,cod,acao=acao,origem="Operador" if cod=="EL006" else "Aplicativo",
                                  lote=lote,instante=hora)
            except FALHAS:dados.falha_registro=True
        finally:fila.task_done()


class Atividade(QObject):
    def __init__(self,j):
        super().__init__(j)
        self.j=j
        self.fila=Queue(256)
        self.worker=Thread(target=gravar,args=(self.fila,j.dados),daemon=True)
        self.worker.start()
        QApplication.instance().installEventFilter(self)

    def enviar(self,cod,acao):
        if self.worker:
            try:self.fila.put_nowait((cod,acao,self.j.dados.lote_id,agora()))
            except Full:self.j.dados.falha_registro=True

    def eventFilter(self,obj,evt):
        t=evt.type()
        if t not in (QEvent.Show,QEvent.Hide) or not isinstance(obj,(QDialog,QPushButton)):return False
        if not isValid(self.j) or not isValid(obj):return False
        if not self.j.isAncestorOf(obj):
            w=obj.parent()
            while w is not None and w is not self.j:w=w.parent()
            if w is None:return False
        if isinstance(obj,QDialog):
            if not obj.isWindow():return False
            nome={"Composicao":"Composição","Estudio":"Impressão","Confirmacao":"Confirmação"}.get(type(obj).__name__,"Diálogo")
            self.enviar("EL004" if t==QEvent.Show else "EL005",nome)
        elif t==QEvent.Show and obj.objectName()!="nav" and not obj.property("observado"):
            obj.setProperty("observado",True)
            obj.pressed.connect(lambda a=comando(obj):self.enviar("EL006",a))
        return False

    def encerrar(self):
        if self.worker:
            QApplication.instance().removeEventFilter(self)
            self.fila.put(None)
            self.worker.join()
            self.worker=None

