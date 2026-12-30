"""Recursos de marca locais. Os arquivos originais ficam em assets junto ao módulo."""
import ctypes
from pathlib import Path
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon,QPixmap

SLOGAN="Sua expedição, mais simples."
DESCRICAO=("Organize etiquetas, DANFEs e listas de embalagem em um só lugar, "
           "com agilidade e controle.")
APP_ID="EtiqLoja.Desktop"
PASTA=Path(__file__).resolve().parent/"assets"
if not PASTA.is_dir():PASTA=PASTA.parent.parent/"assets"
ARQUIVOS={
    "banner":"EtiqLoja_banner_jornada.png",
    "logo":"EtiqLoja_logo_realista_2048.png",
    "icone":"EtiqLoja_icone_realista_512.png",
    "windows":"EtiqLoja_icone_realista_Windows.ico",
}


def caminho(chave):
    nome=ARQUIVOS[chave]
    p=PASTA/nome
    if not p.is_file() and getattr(sys,"frozen",False) and hasattr(sys,"_MEIPASS"):
        p=Path(sys._MEIPASS)/"assets"/nome
    return p


def imagem(chave):
    p=caminho(chave)
    return QPixmap(str(p)) if p.is_file() else QPixmap()


def logo(tamanho):
    pix=imagem("logo")
    if pix.isNull():return pix
    pix=pix.scaled(tamanho*2,tamanho*2,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    pix.setDevicePixelRatio(2)
    return pix


def icone_aplicativo():
    # O ICO fornece os tamanhos nativos exatos. O PNG completa o conjunto de alta resolução.
    p=caminho("windows")
    ic=QIcon(str(p)) if p.is_file() else QIcon()
    grande=imagem("icone")
    if not grande.isNull():ic.addPixmap(grande)
    if ic.isNull():ic.addPixmap(logo(128))
    return ic


def agrupar_windows():
    """Identidade explícita por processo antes da primeira janela. Sem gravação no sistema."""
    if sys.platform!="win32":return False
    try:
        func=ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        func.argtypes=[ctypes.c_wchar_p]
        func.restype=ctypes.c_long
        return func(APP_ID)==0
    except (AttributeError,OSError):
        return False


def identificar(qt):
    from central_windows import VERSAO
    qt.setApplicationName("EtiqLoja")
    qt.setApplicationVersion(VERSAO)
    qt.setWindowIcon(icone_aplicativo())



def identidade_janela(janela):
    """Define a identidade da janela do runtime antes de mostrá-la ao shell."""
    from PySide6.QtGui import QGuiApplication
    if sys.platform!="win32" or QGuiApplication.platformName()!="windows":
        return False
    exe=PASTA.parent/"EtiqLoja.exe"
    if not exe.is_file():
        return False
    from uuid import UUID
    import ctypes as c
    guid=c.c_ubyte*16
    iid=guid.from_buffer_copy(UUID("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99").bytes_le)
    fmtid=guid.from_buffer_copy(UUID("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3").bytes_le)
    class Chave(c.Structure):
        _fields_=[("id",guid),("pid",c.c_uint)]
    class Valor(c.Structure):
        _fields_=[("tipo",c.c_ulonglong),("texto",c.c_wchar_p),("extra",c.c_void_p)]
    ptr=c.c_void_p
    store=ptr()
    obter=c.windll.shell32.SHGetPropertyStoreForWindow
    obter.argtypes=[ptr,ptr,ptr]
    obter.restype=c.c_long
    if obter(int(janela.winId()),c.byref(iid),c.byref(store))<0 or not store:
        return False
    tabela=c.cast(store,c.POINTER(c.POINTER(ptr))).contents
    definir=c.WINFUNCTYPE(c.c_long,ptr,ptr,ptr)(tabela[6])
    liberar=c.WINFUNCTYPE(c.c_ulong,ptr)(tabela[2])
    try:
        from central_windows import VERSAO
        for pid,dado in ((2,f'"{exe}"'),(3,str(exe)+",0"),(4,"EtiqLoja "+VERSAO),(5,APP_ID)):
            if definir(store,c.byref(Chave(fmtid,pid)),c.byref(Valor(31,dado,None)))<0:
                return False
        return True
    finally:
        liberar(store)
