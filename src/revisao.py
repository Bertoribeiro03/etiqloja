"""Revisão local imutável durante o consentimento, sem API de envio."""
from dataclasses import dataclass
from hashlib import sha256
import json
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QApplication,QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QScrollArea,
                              QCheckBox,QMessageBox,QSizePolicy,QWidget,QSplitter,QPushButton)
from visual import texto,botao,caixa,icone
from componentes import Visor
from ajuda import rotulo,detalhes
from tema import paleta,sinal
from impressao import Ajuste
from central_windows import identidade
from historico import perguntar as pergunta_simples


@dataclass(frozen=True)
class Alerta:
    codigo:str
    texto:str


def alertas(e,r):
    p=e.plano
    a=[]
    termicos=[]
    if p.sel.faltantes:
        a.append(Alerta("EL211","Seleção incompleta. Confira se já produziu as páginas "+", ".join(map(str,p.sel.faltantes))+"."))
    if e.repetir or p.sel.modo!="Todas" or p.opc.copias>1 or e.parent().saida:
        a.append(Alerta("EL219","Possível repetição. Confira as folhas já produzidas e as cópias."))
    if r and r.get("quantidade"):
        a.append(Alerta("EL225",f"Há {r['quantidade']} trabalho(s) no Windows. Confira a fila e evite duplicar o envio."))
    if e.lote.parcial:
        a.append(Alerta("EL114","Somente os volumes liberados serão enviados. Separe os retidos e avulsos."))
    if not e.teste:
        a.extend(Alerta("EL115",s) for s in e.lote.modelo.avisos)
        for ref,msg in e.lote.avisos:
            if ref in p.sel.volumes:
                n=list(e.lote.validos).index(ref)+1
                if "Sensível" in msg:termicos.append(str(n))
                if "não confirmadas" in msg or "não informad" in msg:
                    a.append(Alerta("EL109",f"Volume {n} com atributos ou peças pendentes. Confira a composição na origem."))
    if p.avisos or termicos:
        dados="Volumes "+", ".join(termicos)+". " if termicos else ""
        if p.avisos:dados+=f"{len(p.avisos)} alertas no plano. "
        a.append(Alerta("EL213",dados+"Sensibilidade térmica. Confira uma prova no leitor antes de expedir."))
    if p.opc.duplex!=1:a.append(Alerta("EL216","Duplex permitido apenas em papel comum, sem adesivo."))
    if e.parent().ajuste!=Ajuste():a.append(Alerta("EL215","Confira os ajustes de calibração já aplicados."))
    return tuple(a)


def estado_fila(r):
    # Só a fila selecionada. Horário e enumeração das outras filas não
    # alteram o plano. Os únicos trabalhos consultados são os do EtiqLoja.
    if not isinstance(r,dict) or not r:return None
    campos=("nome","erro","bloqueada","quantidade","flags","estado","perfil","area",
            "preferencias","porta","versao","driver","parcial","duplex","trabalhos","mdk_id","bidi")
    try:return json.dumps({k:r.get(k) for k in campos},sort_keys=True,allow_nan=False)
    except (TypeError,ValueError):return None


def assinatura(e,r):
    try:return _assinatura(e,r)
    except (AttributeError,IndexError,KeyError,TypeError,ValueError,RuntimeError):
        return None


def _assinatura(e,r):
    p=e.plano
    if not e.envio or not p or e.envio.plano is not p or e.envio.usado or not p.dispositivo or not p.revisado or p.erros:
        return None
    pai=e.parent()
    if not e.teste and (e.lote is not pai.lote or pai.trabalho or not e.lote.dados):
        return None
    imp=e.imp.currentData()
    if not imp or isinstance(imp,str) or imp.virtual or imp.bloqueada or not e.envio.args or e.envio.args[0]!=imp:
        return None
    if e.real and (not estado_fila(r) or type(r.get("quantidade")) is not int or r["quantidade"]<0):return None
    if r and (r.get("erro") or r.get("bloqueada") or r.get("nome")!=imp.nome):return None
    if any(ref in e.lote.retidos or ref not in e.lote.validos for ref in p.sel.volumes):
        return None
    if not p.sel.indices or any(i<0 or i>=len(e.lote.paginas) for i in p.sel.indices):return None
    if tuple(dict.fromkeys(e.lote.paginas[i].rastreio for i in p.sel.indices))!=p.sel.volumes:return None
    # Somente em memória. Não registrar dados de pedido ou a impressão digital do PDF.
    campos=(e.envio.chave,e.ler(),e.imp.currentData(),e.dpi.currentData(),e.bandeja.currentData(),
            e.modo.currentText(),e.entrada.text(),e.atual,p.sel,p.opc,p.dispositivo,p.escala,p.faces,
            p.avisos,p.resultados,p.regioes,e.envio.args,pai.sessao,pai.ajuste,pai.modelo,
            e.lote.validos,e.lote.avisos,e.lote.retidos,e.lote.paginas,e.lote.modelo,
            e.teste,e.repetir,e.real,e.perfil,alertas(e,r),estado_fila(r))
    h=sha256(repr(campos).encode("utf8"))
    h.update(p.dados)
    h.update(e.lote.dados)
    return h.digest()


def contexto(e):
    p=e.plano
    op=e.ler()
    return {"papel":list(op.papel),"margem":op.margem,"x":op.x,"y":op.y,
            "bandeja":e.bandeja.currentIndex(),"calibracao":bool(e.teste),
            "faces":len(p.faces),"principais":p.sel.principais,"extras":p.sel.extras,
            "ajuste_automatico":bool(op.ajustar),"perfil":identidade(e.imp.currentData().nome)}


class Confirmacao(QDialog):
    def __init__(self,e):
        super().__init__(e)
        self.e=e
        self.setWindowTitle("EtiqLoja   /   Confirmar impressão")
        self.setMinimumSize(600,360)
        disp=e.screen().availableGeometry()
        self.resize(min(1220,disp.width()-36),min(860,disp.height()-54))
        self.invalidada=False
        p=e.plano
        l=QVBoxLayout(self)
        l.setContentsMargins(12,9,12,9)
        l.setSpacing(7)
        top=QHBoxLayout()
        logo=texto()
        logo.setPixmap(icone("printer",paleta()["accent"],34))
        top.addWidget(logo)
        col=QVBoxLayout()
        col.addWidget(texto("Confirmar impressão","secao"))
        col.addWidget(rotulo(e.numeros()))
        top.addLayout(col,1)
        top.addWidget(rotulo("Prova local   /   Não expedir","chip"))
        l.addLayout(top)
        split=QSplitter()
        split.setChildrenCollapsible(False)
        l.addWidget(split,1)
        self.visor=Visor("Ordem de impressão")
        # A prévia pode ter controles mais largos que metade de um notebook.
        # Sua área mínima não pode deslocar o rodapé para fora da janela.
        self.painel_previa=QScrollArea()
        self.painel_previa.setWidgetResizable(True)
        self.painel_previa.setWidget(self.visor)
        self.painel_previa.setMinimumSize(170,100)
        split.addWidget(self.painel_previa)
        from estudio import obter_previa
        def descrever(i):
            if e.teste:return "Calibração sem pedidos"
            return "   /   ".join(f"{e.lote.paginas[j].rastreio} · {e.lote.paginas[j].tipo} · {e.lote.paginas[j].ordem} de {e.lote.paginas[j].total}" for j in p.faces[i])
        self.rolo=QCheckBox("Mostrar no sentido do rolo")
        termica=not e.teste and tuple(p.opc.mm)==(100,150) and p.opc.por_face==1
        self.rolo.setVisible(termica and (e.teste or any(not e.lote.retrato(f[0]) for f in p.faces)))
        self.visor.layout_v.addWidget(self.rolo)
        def render(i):
            png=obter_previa(p,i)
            if not termica or self.rolo.isChecked() or (not e.teste and e.lote.retrato(p.faces[i][0])):return png
            from io import BytesIO
            from PIL import Image
            with Image.open(BytesIO(png)) as im:
                buf=BytesIO()
                im.transpose(Image.Transpose.ROTATE_270).save(buf,format="PNG",compress_level=1)
                return buf.getvalue()
        def carregar():
            try:
                self.visor.carregar((e.envio.chave,self.rolo.isChecked()),len(p.faces),render,descrever,self.visor.indice)
            except Exception:self.falha_previa()
        self.rolo.toggled.connect(carregar)
        self.visor.carregar((e.envio.chave,False),len(p.faces),render,descrever)
        if not all(self.visor.cache.values()):raise ValueError("EL124")
        self.visor.falhou.connect(self.falha_previa)
        self.sc=QScrollArea()
        self.sc.setWidgetResizable(True)
        self.sc.setMinimumSize(270,100)
        self.sc.setAccessibleName("Configuração e avisos da impressão")
        split.addWidget(self.sc)
        split.setSizes([520,550])
        corpo,v=caixa("corpo",False,3,8)
        self.sc.setWidget(corpo)
        g=QGridLayout()
        v.addLayout(g)
        mm=" × ".join(f"{x:g}" for x in p.opc.mm)
        dpi=" × ".join(map(str,p.dispositivo.dpi))
        qtd=[sum(e.lote.paginas[i].rastreio==r for i in p.sel.indices) for r in p.sel.volumes]
        valores=[("Impressora",e.imp.currentData().nome,"printer"),("Papel",mm+" mm","file"),
                 ("Resolução",dpi+" dpi","pieces"),("Escala e margem",f"{p.escala:.1%}   /   {e.mm[0].value():g} mm","fit"),
                 ("Cópias",str(p.opc.copias),"copy"),("Orientação",e.orient.currentText(),"refresh"),
                 ("Frente e verso",e.frente.currentText(),"layers"),
                 ("Folhas físicas",str(p.folhas),"tag")]
        for i,(nome,valor,ic) in enumerate(valores):
            c,h=caixa("painel",True,10,9)
            pict=texto()
            pict.setPixmap(icone(ic,paleta()["accent"],22))
            h.addWidget(pict)
            info=QVBoxLayout()
            info.setSpacing(1)
            info.addWidget(texto(nome,"nota"))
            t=rotulo(valor,"titulo")
            t.setToolTip(valor)
            info.addWidget(t)
            h.addLayout(info,1)
            g.addWidget(c,i//2,i%2)
        g.setColumnStretch(0,1)
        g.setColumnStretch(1,1)
        v.addWidget(rotulo(f"{p.sel.modo}   /   Páginas {p.sel.rotulo}   /   {p.opc.por_face} por face","rotulo"))
        if not e.teste:
            v.addWidget(rotulo("Páginas por volume    "+"    ".join(f"V{list(e.lote.validos).index(r)+1} · {n}" for r,n in zip(p.sel.volumes,qtd))))
        r=e.consulta_revisada
        if r:v.addWidget(rotulo(f"Windows   /   {r['hora'][11:19]}   /   {r['estado']}   /   {r['quantidade']} na fila"))
        if e.dados.falha_registro:
            v.addWidget(rotulo("EL401   /   Houve falha no registro. Sem auditoria a impressão será bloqueada.","erro"))
        v.addWidget(rotulo("Resultado físico não confirmado. Confira a impressora e a fila.","chip"))
        self.caixas=[]
        for aviso in e.riscos:
            v.addWidget(rotulo("Atenção   /   "+aviso.codigo+"   "+aviso.texto,"alerta"))
            h=QHBoxLayout()
            check=QCheckBox("Conferi este aviso\ne aceito continuar")
            check.setAccessibleName(aviso.codigo+" "+aviso.texto+" Conferi e aceito continuar")
            self.caixas.append(check)
            h.addWidget(check,1)
            h.addWidget(botao("",lambda c=aviso.codigo:detalhes(self,c),"help","mini","Ver detalhes de "+aviso.codigo))
            v.addLayout(h)
        v.addStretch()
        self.compor=QCheckBox("Conferi a composição, a quantidade e a ordem das páginas")
        self.compor.setAccessibleName(self.compor.text())
        self.compor.setSizePolicy(QSizePolicy.Minimum,QSizePolicy.Preferred)
        l.addWidget(self.compor)
        self.aviso=rotulo("O Windows poderá iniciar a impressão imediatamente. Se a página sair espelhada, pare e use o PDF.")
        v.addWidget(self.aviso)
        self.aviso.setMinimumHeight(32)
        ac=QHBoxLayout()
        self.voltar=botao("Voltar para revisão",self.reject,"left")
        self.voltar.setDefault(True)
        self.confirmar=botao("Confirmar impressão",self.aceitar,"printer","principal")
        self.confirmar.setEnabled(False)
        from interacao import dica
        dica(self.confirmar,"Validar a fila novamente antes de enviar.",
             "Confira o plano e marque as confirmações pendentes.")
        self.rolo.setToolTip("Muda apenas a orientação da prévia. A saída permanece igual.")
        ac.setSpacing(8)
        ac.addWidget(self.voltar)
        ac.addWidget(self.confirmar)
        l.addLayout(ac)
        for c in [self.compor,*self.caixas]:c.toggled.connect(self.atualizar)
        for c in self.caixas:
            c.installEventFilter(self)
        self.relogio=QTimer(self)
        self.relogio.setInterval(500)
        self.relogio.timeout.connect(self.atualizar)
        self.relogio.start()
        e.dialogo_confirmacao=self

    def resizeEvent(self,evento):
        super().resizeEvent(evento)
        titulo=self.compor.accessibleName()
        if self.width()<840:
            titulo=titulo.replace(" e a ordem", "\ne a ordem")
        self.compor.setText(titulo)

    def eventFilter(self,controle,evento):
        from PySide6.QtCore import QEvent
        if evento.type()==QEvent.FocusIn and controle in self.caixas:
            self.sc.ensureWidgetVisible(controle,8,35)
        return super().eventFilter(controle,evento)

    def falha_previa(self):
        self.invalidar()
        self.e.snapshot=None
        self.e.dados.log("EL124",decisao="bloqueado")
        self.aviso.setText("EL124   /   Falha na prévia. Refaça a validação.")

    def invalidar(self):
        if self.invalidada:return
        self.invalidada=True
        self.relogio.stop()
        for c in [self.compor,*self.caixas]:
            c.setChecked(False)
            c.setEnabled(False)
        self.confirmar.setEnabled(False)
        sinal(self.aviso,"erro")
        self.aviso.setText("EL222   /   Plano alterado. Volte à revisão e valide novamente.")
        self.sc.ensureWidgetVisible(self.aviso)

    def atualizar(self):
        if self.invalidada:return
        if self.e.bloqueio():
            self.invalidar()
            self.aviso.setText(self.e.bloqueio())
            return
        if not self.e.snapshot or assinatura(self.e,self.e.consulta_revisada)!=self.e.snapshot:
            self.invalidar()
            return
        beta=self.e.painel.beta
        lendo=self.e.imp.currentData().nome.casefold()=="mdk-006" and (beta.pendente or beta.ocupado())
        self.confirmar.setText("Aguarde a leitura" if lendo else "Confirmar impressão")
        self.confirmar.setEnabled(not lendo and all(c.isChecked() for c in [self.compor,*self.caixas]))

    def aceitar(self):
        self.atualizar()
        if self.confirmar.isEnabled() and not self.invalidada:
            self.confirmar.setEnabled(False)
            self.accept()


def perguntar(pai,msg,acao="Confirmar"):
    if acao!="Confirmar envio à fila":
        return pergunta_simples(pai,msg,acao)
    if pai.teste and not pai.riscos:
        # A calibração usa uma folha sem pedidos e mantém o aviso físico com Voltar padrão.
        box=QMessageBox(pai)
        box.setWindowTitle("Confirmar impressão")
        box.setTextFormat(Qt.PlainText)
        box.setText(msg)
        check=QCheckBox("Conferi a composição, a quantidade e a ordem das páginas")
        box.setCheckBox(check)
        voltar=box.addButton("Voltar",QMessageBox.RejectRole)
        enviar=box.addButton("Confirmar impressão",QMessageBox.AcceptRole)
        box.setDefaultButton(voltar)
        box.setEscapeButton(voltar)
        enviar.setEnabled(False)
        def verificar():
            if pai.bloqueio():
                box.setText(pai.bloqueio())
                check.setChecked(False)
                check.setEnabled(False)
            enviar.setEnabled(check.isChecked() and check.isEnabled() and not pai.bloqueio())
        check.toggled.connect(verificar)
        pai.painel.beta.mudou.connect(verificar)
        try:
            verificar()
            box.exec()
            return box.clickedButton()==enviar and check.isChecked() and not pai.bloqueio()
        finally:
            pai.painel.beta.mudou.disconnect(verificar)
    d=Confirmacao(pai)
    try:
        return bool(d.exec() and not d.invalidada and all(c.isChecked() for c in [d.compor,*d.caixas]))
    finally:
        d.relogio.stop()
        pai.dialogo_confirmacao=None
        d.deleteLater()
