"""Primeiro uso após V4.1. Não altera a pasta antiga ou as permissões do Windows."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from privacidade import (caminho, privado, controle_acl, politica, exigir, pasta_privada,
                         arquivo_privado)

BASES = ("Configuracoes/perfis_v3.sqlite", "Historico/eventos_v3.sqlite")
MARCA = "origem_v55.json"


def somente_origem(p):
    # Exceção restrita à importação de um banco legado que só o titular pode modificar.
    dono, acessos, atual = controle_acl(caminho(p))
    outros = []
    for quem, mascara in acessos:
        if quem.startswith("S-1-5-21-") and not mascara & ~0x1200a9:
            continue
        outros.append((quem,mascara))
    politica(dono,outros,atual)


def conferir(f):
    somente_origem(f.parent)
    somente_origem(f)
    exigir(f.is_file() and 0 < f.stat().st_size <= 128*1024*1024)
    for ext in ("-journal","-wal","-shm"):
        aux=Path(str(f)+ext)
        exigir(not aux.exists() and not aux.is_symlink())
    with f.open("rb") as src:
        return sha256(src.read()).hexdigest()


def escolher(anterior, local):
    anterior=caminho(anterior)
    if anterior==local:
        return anterior
    local=caminho(local)
    if (local/MARCA).exists():
        privado(local)
        arquivo_privado(local/MARCA)
        for nome in BASES:
            exigir(arquivo_privado(local/nome).is_file())
        return local
    if not anterior.exists():
        return anterior
    try:
        privado(anterior)
        return anterior
    except PermissionError:
        somente_origem(anterior)
    exigir(not local.exists())
    hashes={n:conferir(anterior/n) for n in BASES}
    # Publica as duas cópias juntas no mesmo volume, sem substituir um perfil concorrente.
    with TemporaryDirectory(dir=local.parent,prefix="Etiq-perfil-") as tmp:
        destino=pasta_privada(Path(tmp))
        for nome in BASES:
            alvo=destino/nome
            pasta_privada(alvo.parent)
            shutil.copyfile(anterior/nome,alvo)
            exigir(sha256(arquivo_privado(alvo).read_bytes()).hexdigest()==hashes[nome])
            with closing(sqlite3.connect(alvo.as_uri()+"?mode=ro",uri=True)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                exigir(db.execute("PRAGMA quick_check").fetchall()==[("ok",)])
        exigir(hashes=={n:conferir(anterior/n) for n in BASES})
        (destino/MARCA).write_text(json.dumps(hashes),"utf8")
        arquivo_privado(destino/MARCA)
        destino.rename(local)
    return local
