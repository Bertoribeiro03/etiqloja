"""Gera dois originais inventados só para homologação em VM. Fora da entrega."""
import sys
from pathlib import Path
v=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(v/"src"),str(v/"src/tests")]
from test_expedicao import A,B,C,ET,NF,LS,pdf,pagina
dest=v/"evidencias"/"NAO_EXPEDIR"
dest.mkdir(exist_ok=False)
for nome,tipos in [("fiscal",[NF]),("transporte",[ET,LS])]:
    with pdf.open() as doc:
        for tipo in tipos:
            for r,n in ([(C,14),(B,3),(A,1)] if tipo==NF else [(A,1),(B,3),(C,14)]):
                itens=[("Kit com 2 peças",f"Cor {i}, M",f"TEST-{i}",i+1) for i in range(n)]
                pagina(doc,tipo,r,itens=itens)
        doc.save(dest/("NAO_EXPEDIR_"+nome+".pdf"))
print("Amostras sintéticas em evidencias/NAO_EXPEDIR")

