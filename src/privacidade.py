"""Validação local sem alterar DACL, proprietário ou permissões existentes."""
import ctypes as c
from ctypes import wintypes as w
from functools import lru_cache
import os
from pathlib import Path
import stat

P = c.c_void_p
D = w.DWORD
k = c.WinDLL("kernel32",use_last_error=True)
a = c.WinDLL("advapi32",use_last_error=True)


def api(lib, nome, resultado, *args):
    f = getattr(lib,nome)
    f.argtypes, f.restype = args, resultado
    return f


abrir = api(a,"OpenProcessToken",w.BOOL,P,D,c.POINTER(P))
token_info = api(a,"GetTokenInformation",w.BOOL,P,D,P,D,c.POINTER(D))
sid_texto = api(a,"ConvertSidToStringSidW",w.BOOL,P,c.POINTER(w.LPWSTR))
seguranca = api(a,"GetNamedSecurityInfoW",D,w.LPCWSTR,D,D,c.POINTER(P),P,c.POINTER(P),P,c.POINTER(P))
ace = api(a,"GetAce",w.BOOL,P,D,c.POINTER(P))
liberar = api(k,"LocalFree",P,P)
fechar = api(k,"CloseHandle",w.BOOL,P)
unidade = api(k,"GetDriveTypeW",w.UINT,w.LPCWSTR)
AVISO = "Use uma pasta privada local, sem sincronização, links ou acesso compartilhado."


def exigir(ok):
    if not ok:
        raise PermissionError(AVISO)


def sid(ptr):
    s = w.LPWSTR()
    exigir(sid_texto(ptr,c.byref(s)))
    try:
        return s.value
    finally:
        liberar(s)


@lru_cache(maxsize=1)
def usuario():
    token = P()
    exigir(abrir(P(-1),8,c.byref(token)))
    try:
        n = D()
        token_info(token,1,None,0,c.byref(n))
        exigir(0<n.value<=65536)
        buf = c.create_string_buffer(n.value)
        exigir(token_info(token,1,buf,n,c.byref(n)))
        return sid(P.from_buffer(buf).value)
    finally:
        fechar(token)


def politica(dono, permissoes, atual):
    # Critério conservador. Não calcular acesso efetivo de grupos ou exceções.
    permitidos = {atual,"S-1-5-18","S-1-5-32-544"}
    exigir(dono == atual)
    for quem, mascara in permissoes:
        exigir(not mascara or quem in permitidos or quem in ("S-1-3-0","S-1-3-4"))


def controle_acl(p):
    dono, acl, desc = P(), P(), P()
    exigir(seguranca(str(p),1,5,c.byref(dono),None,c.byref(acl),None,c.byref(desc))==0)
    try:
        exigir(dono.value and acl.value)
        permissoes = []
        for i in range(c.c_ushort.from_address(acl.value+4).value):
            ptr = P()
            exigir(ace(acl,i,c.byref(ptr)))
            tipo = c.c_ubyte.from_address(ptr.value).value
            if tipo==1:  # Negação não concede acesso.
                continue
            exigir(tipo==0)
            permissoes.append((sid(ptr.value+8),D.from_address(ptr.value+4).value))
        return sid(dono),permissoes,usuario()
    finally:
        liberar(desc)


def privado(p):
    politica(*controle_acl(p))


def sincronizado(p):
    nome = str(p).casefold()
    if any(x in nome for x in ("onedrive","dropbox","google drive","googledrive","icloud","megasync","box sync")):
        return True
    return any(p==Path(v) or Path(v) in p.parents for k,v in os.environ.items()
               if v and k.lower().startswith("onedrive"))


def caminho(p):
    bruto = str(p)
    exigir(bruto.strip() and not bruto.startswith(("\\\\","//")) and ".." not in Path(p).parts)
    alvo = Path(p).absolute()
    exigir(len(alvo.anchor)==3 and unidade(alvo.anchor)==3)
    exigir(not sincronizado(alvo))
    for parte in alvo.parts[1:]:
        exigir(parte and not parte.endswith((" ",".")) and not os.path.isreserved(parte))
    for parte in (*reversed(alvo.parents),alvo):
        try:
            info = parte.lstat()
        except FileNotFoundError:
            break
        atributos = getattr(info,"st_file_attributes",0)
        exigir(not atributos & (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_OFFLINE |
                                 0x40000 | 0x400000))
        if stat.S_ISREG(info.st_mode):
            exigir(getattr(info,"st_nlink",1)==1)
    exigir(alvo.resolve()==alvo)
    return alvo


def pasta_privada(p):
    alvo = caminho(p)
    if not alvo.exists():
        exigir(alvo.parent.is_dir())
        alvo.mkdir(mode=0o700,exist_ok=True)
    exigir(caminho(alvo).is_dir())
    privado(alvo)
    return alvo


def arquivo_privado(p):
    alvo = caminho(p)
    if alvo.exists():
        exigir(alvo.is_file())
        privado(alvo)
    return alvo
