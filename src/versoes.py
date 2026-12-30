"""Verificação manual. O cliente não usa credenciais, cookies ou redirecionamentos."""
from dataclasses import dataclass
from datetime import datetime
from http.client import HTTPSConnection, HTTPException
import json
from queue import SimpleQueue, Empty
import re
from threading import Thread
from time import monotonic

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout
from central_windows import VERSAO
from visual import botao, texto

REPO = "Bertoribeiro03/etiqloja"
API = "/repos/" + REPO + "/releases/latest"
SITE = "https://github.com/" + REPO + "/releases/tag/"
MAXIMO = 512 * 1024
INTERVALO = 65


@dataclass(frozen=True)
class Resultado:
    mensagem: str
    versao: str = ""
    link: str = ""
    resumo: str = ""


def numero(s):
    if not isinstance(s,str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:[.](?:0|[1-9][0-9]{0,4})){2}",s):
        raise ValueError
    return tuple(map(int,s.split(".")))


def avaliar(d, atual=VERSAO):
    if not isinstance(d,dict) or not all(type(d.get(k)) is bool for k in ("draft","prerelease")):
        raise ValueError
    if d["draft"] or d["prerelease"]:
        return Resultado("Nenhuma versão estável confirmada.")
    tag=d.get("tag_name")
    if not isinstance(tag,str) or not tag.startswith("v"):
        raise ValueError
    v=tag[1:]
    remota,local=numero(v),numero(atual)
    url=SITE+tag
    if d.get("html_url")!=url:
        raise ValueError
    if remota==local:
        return Resultado("Você está atualizado",v)
    if remota<local:
        return Resultado("A versão instalada é posterior à última estável.",v)
    corpo=d.get("body")
    if corpo is not None and not isinstance(corpo,str):
        raise ValueError
    nota=" ".join("".join(c if c.isprintable() else " " for c in corpo or "").split())
    return Resultado("Nova versão disponível",v,url,nota[:300]+("…" if len(nota)>300 else ""))


def consultar():
    conexao=HTTPSConnection("api.github.com",timeout=6)
    try:
        conexao.request("GET",API,headers={"User-Agent":"EtiqLoja","Accept":"application/vnd.github+json"})
        with conexao.getresponse() as r:
            if r.status==404:
                return Resultado("Sem release pública ou repositório inacessível (404).")
            if r.status==429 or (r.status==403 and (r.getheader("X-RateLimit-Remaining")=="0" or r.getheader("Retry-After"))):
                return Resultado("Limite de consultas do GitHub atingido. Tente mais tarde.")
            if r.status!=200:
                return Resultado(f"Repositório indisponível (HTTP {r.status}).")
            bloco=r.read(MAXIMO+1)
            if len(bloco)>MAXIMO:
                raise ValueError
            return avaliar(json.loads(bloco.decode("utf8")))
    except TimeoutError:
        return Resultado("Tempo de consulta esgotado.")
    except (OSError,HTTPException):
        return Resultado("Rede indisponível ou conexão segura não estabelecida.")
    except (ValueError,TypeError,RecursionError):
        return Resultado("Resposta inválida do GitHub.")
    finally:
        conexao.close()


def montar(p,b):
    linha=QHBoxLayout()
    status=texto("","nota")
    status.setTextFormat(Qt.PlainText)
    status.setWordWrap(True)
    timer=QTimer(p)
    timer.setInterval(120)
    p.pedido=p.tarefa=None
    p.proxima_busca=0
    p.estavel=""
    p.link=""

    def exibir(hora,msg):
        status.setText(f"Instalada {VERSAO}   ·   Última estável encontrada: {p.estavel or '—'}   ·   {hora}\n"+msg)

    def fim(r):
        p.pedido=None
        cancelar.hide()
        p.link=r.link
        abrir.setVisible(bool(r.link))
        if r.versao:
            p.estavel=r.versao
        exibir(datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
               ("" if r.versao else "Consulta indisponível • ")+r.mensagem+("\n"+r.resumo if r.resumo else ""))

    def verificar():
        agora=monotonic()
        if p.pedido is not None:
            if agora-p.inicio_busca>=9:
                fim(Resultado("Tempo de consulta esgotado."))
            else:
                try:
                    fim(p.pedido.get_nowait())
                except Empty:
                    pass
        if agora>=p.proxima_busca and not p.tarefa.is_alive():
            timer.stop()
            btn.setEnabled(True)
            btn.setText("Verificar atualizações")
        elif p.pedido is None:
            btn.setText(f"Aguarde {max(1,int(p.proxima_busca-agora)+1)} s")

    def iniciar():
        if p.pedido is not None or monotonic()<p.proxima_busca or (p.tarefa and p.tarefa.is_alive()):
            return
        p.inicio_busca=monotonic()
        p.proxima_busca=p.inicio_busca+INTERVALO
        btn.setEnabled(False)
        abrir.hide()
        cancelar.show()
        status.setText("Consultando a última versão estável no GitHub…")
        fila=p.pedido=SimpleQueue()
        p.tarefa=Thread(target=lambda:fila.put(consultar()),daemon=True)
        p.tarefa.start()
        timer.start()

    def visitar():
        if p.link and p.link==SITE+"v"+p.estavel:
            QDesktopServices.openUrl(QUrl(p.link))

    timer.timeout.connect(verificar)
    btn=botao("Verificar atualizações",iniciar,"refresh","leve","Consulta manual ao GitHub. Intervalo de 65 segundos.")
    cancelar=botao("Cancelar",lambda:fim(Resultado("Consulta cancelada.")),"","leve")
    abrir=botao("Abrir release oficial",visitar,"","leve")
    abrir.hide()
    cancelar.hide()
    for w in (btn,cancelar,abrir):
        linha.addWidget(w)
    linha.addStretch()
    b.addLayout(linha)
    b.addWidget(status)
    exibir("Sem consulta nesta sessão","Consulta manual pela internet. O GitHub recebe o IP da conexão. Nenhum documento é enviado.")
