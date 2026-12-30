"""Identidade Windows da unidade de bancada. Sem acesso de leitura/escrita à porta."""
import ctypes as c
from ctypes import wintypes as w
from datetime import datetime
import uuid
import winreg

K = c.WinDLL("kernel32", use_last_error=True)
S = c.WinDLL("winspool.drv", use_last_error=True, winmode=0x800)
CM = c.WinDLL("cfgmgr32", use_last_error=True, winmode=0x800)
H,D,P,W = w.HANDLE,w.DWORD,c.c_void_p,w.LPCWSTR
ALVO = "MDK-006"
VID = r"USB\VID_0FE6&PID_811E"
FILHO = r"USBPRINT\LABELPRINTER4XXA2"
HW = FILHO + "FEFD"
GUID = c.create_string_buffer(uuid.UUID("28d78fad-5a12-11d1-ae5b-0000f803a8c2").bytes_le)
INVALID = H(-1).value


def api(lib, nome, res, *tipos):
    f = getattr(lib,nome)
    f.restype, f.argtypes = res, tipos
    return f


def hora():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


class Parar(Exception):
    pass


def exigir(condicao, erro):
    if not condicao:
        raise Parar(erro)


def fechar(h):
    api(K,"CloseHandle",w.BOOL,H)(h)


def registro(chave, nome):
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, chave, 0, winreg.KEY_READ) as k:
        return winreg.QueryValueEx(k,nome)[0]


def ferramenta_aberta():
    class Processo(c.Structure):
        _fields_ = [("size",D),("usage",D),("pid",D),("heap",c.c_size_t),
                    ("module",D),("threads",D),("parent",D),("priority",w.LONG),
                    ("flags",D),("exe",w.WCHAR*260)]
    h = api(K,"CreateToolhelp32Snapshot",H,D,D)(2,0)
    exigir(h != INVALID,"processos_indisponiveis")
    try:
        p = Processo()
        p.size = c.sizeof(p)
        exigir(api(K,"Process32FirstW",w.BOOL,H,P)(h,c.byref(p)),"processos_indisponiveis")
        prox = api(K,"Process32NextW",w.BOOL,H,P)
        while True:
            if "labelprintertool" in p.exe.casefold():
                return True
            if not prox(h,c.byref(p)):
                exigir(c.get_last_error()==18,"processos_indisponiveis")
                return False
    finally:
        fechar(h)


def fila(r):
    class Info(c.Structure):
        _fields_ = [(n,P) for n in "server nome share porta driver comentario local modo sep proc tipo params sd".split()] + [
            (n,D) for n in "attrs prio padrao inicio fim status jobs media".split()]
    h = H()
    if not api(S,"OpenPrinterW",w.BOOL,W,P,P)(ALVO,c.byref(h),None):
        raise c.WinError(c.get_last_error())
    try:
        buf = c.create_string_buffer(65536)
        n = D()
        if not api(S,"GetPrinterW",w.BOOL,H,D,P,D,P)(h,2,buf,len(buf),c.byref(n)):
            raise c.WinError(c.get_last_error())
        info = Info.from_buffer(buf)
        exigir(info.nome and info.porta and info.driver and c.wstring_at(info.nome)==ALVO
               and c.wstring_at(info.driver)==ALVO and c.wstring_at(info.porta)=="USB PORT:"
               and not (info.attrs & 0x410),"fila_divergente_ou_offline")
        chave = r"SYSTEM\CurrentControlSet\Control\Print\Printers\MDK-006\PnPData"
        exigir(registro(chave,"HardwareID").upper()==HW,"hardware_divergente")
        r["windows"] = dict(hora=hora(),driver=ALVO,porta="USB PORT:",trabalhos=info.jobs,
                            flags=info.status, bidi=bool(info.attrs & 0x800))
    finally:
        api(S,"ClosePrinter",w.BOOL,H)(h)


def caminho():
    # Enumerar somente interfaces presentes. Nunca abrir dispositivo por ordem ou índice.
    buf = c.create_unicode_buffer(32768)
    listar = api(CM,"CM_Get_Device_Interface_ListW",D,P,W,P,D,D)
    exigir(listar(GUID,None,buf,len(buf),0)==0,"enumeracao_usb")
    prefixo = "\\\\?\\"+VID.replace("\\","#")+"#"
    match = [s for s in buf[:].split("\0") if s.upper().startswith(prefixo)]
    exigir(match,"desconectado")
    exigir(len(match)==1,"ambiguo")
    ids = api(CM,"CM_Get_Device_ID_ListW",D,W,P,D,D)
    exigir(ids("USBPRINT",buf,len(buf),0x101)==0,"enumeracao_pnp")
    filhos = [x for x in buf[:].split("\0\0")[0].split("\0")
              if x.upper().startswith(FILHO+"\\")]
    exigir(len(filhos)==1,"associacao_pnp")
    chave = "SYSTEM\\CurrentControlSet\\Enum\\"
    exigir(HW in [x.upper() for x in registro(chave+filhos[0],"HardwareID")],"modelo")
    dev,pai = D(),D()
    exigir(api(CM,"CM_Locate_DevNodeW",D,P,W,D)(c.byref(dev),filhos[0],0)==0,"filho")
    exigir(api(CM,"CM_Get_Parent",D,P,D,D)(c.byref(pai),dev,0)==0,"pai")
    exigir(api(CM,"CM_Get_Device_IDW",D,D,P,D,D)(pai,buf,len(buf),0)==0,"instancia")
    inst = buf.value
    exigir(inst.upper().startswith(VID+"\\") and
           registro(chave+inst,"Service").lower()=="usbprint" and
           r"USB\CLASS_07&SUBCLASS_01&PROT_02" in
           [x.upper() for x in registro(chave+inst,"CompatibleIDs")],"classe")
    exigir(listar(GUID,inst,buf,len(buf),0)==0 and buf.value==match[0],"associacao_usb")
    return match[0]


def ociosa(r):
    exigir(not ferramenta_aberta(),"utilitario_aberto")
    fila(r)
    exigir(r["windows"]["trabalhos"]==0,"fila_ocupada")
    exigir(r["windows"]["flags"]==0,"sinal_windows")




def porta_unica():
    """Nível 5 local, sem listar trabalhos ou consultar filas remotas."""
    class Porta(c.Structure):
        _fields_ = [("nome",W),("portas",W),("attrs",D),("timeout",D),("retry",D)]
    enum = api(S,"EnumPrintersW",w.BOOL,D,W,D,P,D,P,P)
    tam, n = D(), D()
    enum(2,None,5,None,0,c.byref(tam),c.byref(n))
    exigir(0 < tam.value <= 8388608,"cadastro")
    b = c.create_string_buffer(tam.value)
    exigir(enum(2,None,5,b,len(b),c.byref(tam),c.byref(n)) and
           n.value*c.sizeof(Porta)<=len(b),"cadastro")
    filas = [x.nome for x in (Porta*n.value).from_buffer(b)
             if "USB PORT:" in [v.strip().upper() for v in (x.portas or "").split(",")]]
    exigir(filas==[ALVO],"porta_ambigua")


def identificar():
    r = {}
    fila(r)
    exigir(r["windows"]["bidi"],"bidi_desativado")
    porta_unica()
    return caminho()
