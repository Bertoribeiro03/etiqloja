"""Autoverificação local sem consultar fila, impressora ou perfil do usuário."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import time

def executar():
    import app,windows_print,plano,sonda
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from leitura import OcrEngine
    from dados import Dados
    def bloqueado(*args,**kwargs):
        raise RuntimeError("Dispositivo bloqueado")
    windows_print.iniciar=windows_print.abrir=plano.enviar_gdi=sonda.Sonda.iniciar=bloqueado
    qt=QApplication(sys.argv[:1])
    if not OcrEngine.try_create_from_user_profile_languages():return 20
    with TemporaryDirectory() as t:
        db=Dados(Path(t))
        db.definir("pular_boas_vindas",True)
        j=app.abrir(qt,db,consultar_windows=False)
        j.setEnabled(False)
        j.setWindowTitle("EtiqLoja • Verificação offline")
        if j.painel.beta.canal is not None:return 21
        if len(sys.argv)==3:
            j.incluir([Path(sys.argv[2])])
        inicio=time.monotonic()
        def conferir():
            if qt.activeModalWidget():
                qt.activeModalWidget().reject()
            if j.trabalho:
                if time.monotonic()-inicio>60:j.cancelar_importacao()
                return
            ok=(len(sys.argv)==2 or (j.lote.dados and len(j.lote.validos)>0
                 and not j.lote.retidos and j.lote.provas))
            if ok and len(sys.argv)==3:
                from impressao import previa
                import pymupdf
                from lote import salvar_exclusivo
                try:
                    lote=j.lote
                    destino=Path(t)/"PDFs"
                    destino.mkdir(mode=0o700,exist_ok=True)
                    arquivo=salvar_exclusivo(lote.dados,destino,"Teste")
                    with pymupdf.open(arquivo) as pdf:
                        ok=(len(pdf)==len(lote.paginas) and bool(previa(lote.dados,0)))
                except Exception:
                    ok=False
            j.close()
            qt.exit(0 if ok else 22)
        timer=QTimer()
        timer.timeout.connect(conferir)
        timer.start(100)
        return qt.exec()

