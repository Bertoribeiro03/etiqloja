"""Verificação offline por padrão. --conferir-pypi consulta somente os projetos fixados."""
import argparse
import hashlib
import importlib.metadata as md
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler

RAIZ = Path(__file__).resolve().parent
ALVO = "CPython 3.15.3 win_amd64"
LOCK = RAIZ / "requirements.lock"
INVENTARIO = RAIZ / "dependencias.json"


def exigir(ok):
    if not ok:
        raise ValueError("Inventário incompatível")


def normal(nome):
    return re.sub(r"[-_.]+", "-", nome.lower())


def locais():
    exigir(sys.platform == "win32" and sys.version_info[:3] == (3,15,3)
           and sys.maxsize == 2**63-1 and sys.implementation.name == "cpython")
    itens = {}
    exigir((RAIZ/"requirements.txt").read_text("utf8").strip()=="-r requirements.lock")
    for linha in LOCK.read_text("utf8").splitlines():
        if linha.startswith("--"):
            continue
        linha = linha.split(" --hash=",1)[0]
        exigir(re.fullmatch(r"[\w.-]+==[0-9.!]+", linha))
        nome, versao = linha.split("==")
        dist = md.distribution(nome)
        exigir(dist.version == versao and normal(dist.name) == normal(nome))
        tags = re.findall(r"^Tag: (.+)$", dist.read_text("WHEEL"), re.M)
        exigir(len(tags)==1 and tags[0] in ("cp315-cp315-win_amd64","cp310-abi3-win_amd64",
                                           "cp312-abi3-win_amd64","py3-none-any"))
        deps = [x for x in dist.requires or () if "extra ==" not in x]
        itens[normal(nome)] = dict(nome=nome, versao=versao, tag=tags[0], requer=sorted(deps))
    exigir(len(itens)==13)
    for item in itens.values():
        for dep in item["requer"]:
            exigir(normal(re.match(r"[\w.-]+",dep).group()) in itens)
    return list(itens.values())


class SemRedirecionar(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def oficial(item):
    http = build_opener(SemRedirecionar())
    url = "https://pypi.org/pypi/{}/{}/json".format(quote(item["nome"]),quote(item["versao"]))
    with http.open(url, timeout=20) as r:
        doc = json.loads(r.read(4_000_000))
    exigir(normal(doc["info"]["name"])==normal(item["nome"]) and doc["info"]["version"]==item["versao"])
    rodas = [a for a in doc["urls"] if a["packagetype"]=="bdist_wheel"
             and not a["yanked"] and a["filename"].endswith("-"+item["tag"]+".whl")]
    exigir(len(rodas)==1)
    a = rodas[0]
    u = urlsplit(a["url"])
    exigir(u.scheme=="https" and u.netloc=="files.pythonhosted.org" and
           0<a["size"]<=250_000_000)
    digest = hashlib.sha256()
    n = 0
    with http.open(a["url"], timeout=35) as r:
        while bloco := r.read(524288):
            n += len(bloco)
            exigir(n<=a["size"])
            digest.update(bloco)
    exigir(n==a["size"] and digest.hexdigest()==a["digests"]["sha256"])
    return dict(item, arquivo=a["filename"], origem=a["url"], bytes=n, sha256=digest.hexdigest())


def trava(itens):
    linhas = ["--require-hashes", "--only-binary=:all:", "--index-url https://pypi.org/simple"]
    for x in itens:
        exigir(re.fullmatch("[0-9a-f]{64}",x["sha256"]))
        linhas.append("{nome}=={versao} --hash=sha256:{sha256}".format(**x))
    return "\n".join(linhas)+"\n"


def verificar():
    doc = json.loads(INVENTARIO.read_text("utf8"))
    exigir(doc["ambiente"]==ALVO)
    itens = doc["pacotes"]
    exigir([{k:x[k] for k in ("nome","versao","tag","requer")} for x in itens]==locais())
    exigir(LOCK.read_text("utf8")==trava(itens))
    return itens


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--conferir-pypi", action="store_true")
    args = parser.parse_args()
    itens = verificar()
    if args.conferir_pypi:
        for item in itens:
            exigir(oficial({k:item[k] for k in ("nome","versao","tag","requer")})==item)
    print(ALVO, len(itens), "pacotes. Conferência PyPI:", args.conferir_pypi)
