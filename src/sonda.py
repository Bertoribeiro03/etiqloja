"""Controla uma consulta assíncrona por janela. Não gerencia processos de impressão."""
import json
from pathlib import Path
import sys
from PySide6.QtCore import QObject,QProcess,QTimer,Signal


class Sonda(QObject):
    resposta=Signal(dict)
    def __init__(self,pai):
        super().__init__(pai)
        self.processo=None
        self.espera=None

    def iniciar(self,pedido):
        if self.processo:
            self.espera=pedido
            return
        p=self.processo=QProcess(self)
        p.finished.connect(lambda *a:self.receber(p))
        p.errorOccurred.connect(lambda erro:self.falhar(p,"EL303") if erro==QProcess.FailedToStart else None)
        p.start(sys.executable,["-B","-X","utf8",str(Path(__file__).with_name("central_windows.py"))])
        p.write(json.dumps(pedido).encode())
        p.closeWriteChannel()
        QTimer.singleShot(7000,p,lambda:self.falhar(p,"EL301"))

    def falhar(self,p,codigo):
        if p==self.processo:
            p.kill()
            self.receber(p,{"erro":codigo})

    def receber(self,p,resultado=None):
        if self.processo!=p:
            return
        self.processo=None
        if resultado is None:
            try:
                resultado=json.loads(bytes(p.readAllStandardOutput()))
            except ValueError:
                resultado={"erro":"EL303"}
        p.deleteLater()
        if self.espera is not None:
            proxima,self.espera=self.espera,None
            self.iniciar(proxima)
        else:
            self.resposta.emit(resultado)

    def parar(self):
        p,self.processo=self.processo,None
        self.espera=None
        if p:
            p.kill()
            p.waitForFinished(250)
            p.deleteLater()
