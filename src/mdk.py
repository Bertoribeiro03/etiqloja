"""Contrato local do diagnóstico experimental. Nenhum acesso a dispositivo ao importar."""
import ctypes as c
from ctypes import wintypes as w
from hashlib import sha256
import re

MODELO = "MDK-006"
PORTA = "USB PORT:"
VERSAO_DRIVER = "2.2.0.0"
AVISO = ("Recurso beta, validado experimentalmente em uma unidade MDK-006. "
         "Pode apresentar limitações e receber melhorias futuras. Desative se observar comportamento inesperado.")
FECHADA = bytes.fromhex("1F 1B 1A 04 05 01 00 00 00 00")
ABERTA = bytes.fromhex("1F 1B 1A 04 05 01 04 00 00 00")
VALIDADE = 10
INTERVALO = 3
ABERTA_MSG = "Tampa da impressora aberta. Feche a tampa para continuar."
PAUSA = "Estado desconhecido • consulta pausada"
PREFIXO = "mdk_auto_1/"


def interpretar(resposta):
    if type(resposta) is bytes:
        if resposta == FECHADA:
            return "fechada"
        if resposta == ABERTA:
            return "aberta"
    return "desconhecida"


def perfil(r):
    return (r.get("nome") == r.get("driver") == MODELO and r.get("porta") == PORTA
            and r.get("versao") == VERSAO_DRIVER and r.get("bidi") is True
            and not r.get("erro") and not r.get("parcial"))


def assinatura(caminho):
    return sha256("|".join(("beta1", MODELO, PORTA, VERSAO_DRIVER, caminho.upper())).encode()).hexdigest()


def identidade(r):
    valor = r.get("mdk_id")
    if perfil(r) and isinstance(valor, str) and re.fullmatch("[0-9a-f]{64}", valor):
        return valor
    return ""


def livre(r):
    return bool(identidade(r) and r.get("bloqueada") is False
                and all(type(r.get(k)) is int and r[k] == 0 for k in ("quantidade", "flags")))


def chave(uid):
    return PREFIXO + uid


class Reserva:
    """Existência exclusiva do objeto Windows, sem espera nem posse ligada à thread."""
    nome = r"Global\EtiqLoja.MDK006.USBPRINT.0FE6811E.v1"

    def __init__(self, finalidade=""):
        nome = self.nome + finalidade
        k = c.WinDLL("kernel32", use_last_error=True, winmode=0x800)
        criar = k.CreateMutexW
        criar.argtypes, criar.restype = [w.LPVOID, w.BOOL, w.LPCWSTR], w.HANDLE
        self._fechar = k.CloseHandle
        self._fechar.argtypes, self._fechar.restype = [w.HANDLE], w.BOOL
        c.set_last_error(0)
        self.h = criar(None, False, nome)
        erro = c.get_last_error()
        if not self.h or erro:
            self.fechar()
            raise BlockingIOError("Reserva indisponível")

    def fechar(self):
        if self.h:
            self._fechar(self.h)
            self.h = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.fechar()


def encaminhando():
    """Somente observa a reserva de envio. A exclusão é feita por Reserva."""
    k = c.WinDLL("kernel32",use_last_error=True,winmode=0x800)
    abrir = k.OpenMutexW
    abrir.argtypes, abrir.restype = [w.DWORD,w.BOOL,w.LPCWSTR],w.HANDLE
    h = abrir(0x100000,False,Reserva.nome+".envio")
    if not h:
        return c.get_last_error()!=2
    k.CloseHandle(w.HANDLE(h))
    return True
