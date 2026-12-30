"""Bancada local. Sem perfil operacional, rede ou trabalhos de impressão."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import defaultTestLoader, TextTestRunner
from unittest.mock import patch
from contextlib import ExitStack

base=Path(__file__).resolve().parent
os.chdir(base)
sys.path.insert(0,str(base))
os.environ["QT_QPA_PLATFORM"]="offscreen"


def proibido(*a,**kw):
    raise AssertionError("Operação não permitida na bancada")


if __name__=="__main__":
    # Cada módulo tem sua própria QApplication e perfil. Falha de processo também reprova.
    if len(sys.argv)==1 or sys.argv[1]=="test*.py":
        import subprocess,re
        arquivos=sorted((base/"tests").glob("test*.py"),reverse=True)
        falhas=[]
        total=0
        for modulo in arquivos:
            p=subprocess.run([sys.executable,"-B","-X","utf8","-X","faulthandler",__file__,modulo.name],
                             stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            sys.stdout.buffer.write(p.stdout)
            m=re.search(rb"Ran (\d+) tests? in ",p.stdout)
            if p.returncode or not m or not p.stdout.strip().endswith(b"OK"):
                falhas.append(modulo.name)
            else:
                total+=int(m[1])
            print(modulo.name,"exit",p.returncode,flush=True)
        print("Aprovados:",total,"Módulos com falhas:",falhas,flush=True)
        sys.exit(bool(falhas) or not arquivos)
    with TemporaryDirectory() as t, ExitStack() as stack:
        for alvo in ("socket.socket.connect","socket.getaddrinfo","windows_print.iniciar",
                     "windows_print.abrir","windows_print.criar","windows_print.props",
                     "windows_print.caps","central_windows.enum","central_windows.padrao",
                     "mdk_usb.ABRIR","mdk_usb.transferir","mdk_pnp.fila","mdk_pnp.caminho","mdk_pnp.porta_unica",
                     "mdk_pnp.ferramenta_aberta","mdk_painel.QProcess","central_windows.getjob","sonda.QProcess","PySide6.QtGui.QDesktopServices.openUrl"):
            stack.enter_context(patch(alvo,proibido))
        stack.enter_context(patch("dados.raiz",lambda:Path(t)))
        testes=defaultTestLoader.discover("tests",pattern=sys.argv[1] if len(sys.argv)>1 else "test*.py")
        resultado=TextTestRunner(verbosity=2).run(testes)
        # A bancada não entra em QApplication.exec(). Drenar widgets e filtros
        # antes de desmontar os mocks e o perfil temporário, ainda sob o GIL.
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QEvent
        import gc
        qt=QApplication.instance()
        if qt is not None:
            # Fechar pode apenas ocultar janelas. Destrua as raízes e seus
            # filhos com o dispatcher ainda ativo, antes do shutdown global.
            from PySide6.QtWidgets import QMainWindow, QDialog
            qt.closeAllWindows()
            def liberar_janelas():
                for janela in qt.topLevelWidgets():
                    if janela.parent() is None and isinstance(janela, (QMainWindow, QDialog)):
                        janela.deleteLater()
            liberar_janelas()
            qt.sendPostedEvents(None,QEvent.DeferredDelete)
            gc.collect()
            qt.shutdown()
            gc.collect()
            if QApplication.instance() is not None:
                raise RuntimeError("A aplicação Qt permaneceu ativa")
        sys.exit(not resultado.wasSuccessful())
