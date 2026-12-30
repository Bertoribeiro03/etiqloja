"""Diálogos da sessão. As respostas não são salvas no computador."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QSpinBox,
                               QDoubleSpinBox,QFormLayout,QMessageBox,QDialogButtonBox)
from visual import texto,botao
from lote import salvar_exclusivo
from impressao import calibracao,Ajuste


class Composicao(QDialog):
    def __init__(self,pai,item):
        super().__init__(pai)
        self.setWindowTitle("Confirmar composição")
        self.setObjectName("composicao")
        self.setMinimumWidth(450)
        self.setMaximumWidth(610)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(20,20,20,20)
        layout.setSpacing(12)
        for s,estilo in [("Quantas peças físicas vêm em uma unidade deste produto?","titulo"),
                         (item.nome,"rotulo"),(f"SKU {item.sku}   •   {item.tamanho or '—'}   •   {item.variacao or '—'}",""),
                         ("Exemplo: 2 kits × 3 peças = 6 peças físicas. A resposta vale para este SKU e variação no lote atual.","nota")]:
            t=texto(s,estilo)
            t.setWordWrap(True)
            layout.addWidget(t)
        self.valor=QSpinBox()
        self.valor.setRange(0,999999)
        self.valor.setSpecialValueText("Informe a quantidade")
        self.valor.setAccessibleName("Peças físicas por unidade")
        layout.addWidget(self.valor)
        a=QHBoxLayout()
        self.pular=botao("Não sei / deixar não confirmado",self.reject)
        a.addWidget(self.pular)
        self.ok=botao("Confirmar",self.accept,"check","principal")
        self.ok.setDisabled(True)
        self.valor.valueChanged.connect(lambda v:self.ok.setEnabled(v>0))
        a.addWidget(self.ok)
        layout.addLayout(a)


class Calibrar(QDialog):
    def __init__(self,pai):
        super().__init__(pai)
        self.setWindowTitle("Calibração da impressora")
        self.setMinimumWidth(465)
        self.destino=pai.destino_para(True)
        l=QVBoxLayout(self)
        l.setContentsMargins(20,20,20,20)
        l.setSpacing(12)
        l.addWidget(texto("Ajuste do rolo  •  100 × 150 mm","titulo"))
        m=texto("Use a prévia horizontal como referência. Valores positivos movem para a direita ou para baixo. Para preservar 2,5 mm nas bordas, o conteúdo pode diminuir. O ajuste vale nesta sessão e revalida a fila.","nota")
        m.setWordWrap(True)
        l.addWidget(m)
        form=QFormLayout()
        self.campos=[]
        for nome,valor,minimo,maximo in [("Margem",pai.ajuste.margem,2.5,6),
                                          ("Horizontal",pai.ajuste.x,-2,2),("Vertical",pai.ajuste.y,-2,2)]:
            campo=QDoubleSpinBox()
            campo.setRange(minimo,maximo)
            campo.setDecimals(1)
            campo.setSuffix(" mm")
            campo.setSingleStep(.1)
            campo.setValue(valor)
            campo.setAccessibleName(nome)
            self.campos.append(campo)
            form.addRow(nome,campo)
        l.addLayout(form)
        self.info=texto("A página de teste será salva na pasta de saída. Imprima manualmente a 100%.","nota")
        self.info.setWordWrap(True)
        l.addWidget(self.info)
        a=QHBoxLayout()
        self.prova=botao("Salvar página de teste",self.gerar,"file")
        a.addWidget(self.prova)
        self.fila=botao("Prévia e fila…",self.estudio)
        a.addWidget(self.fila)
        self.parent().painel.beta.mudou.connect(self.proteger)
        self.proteger()
        a.addStretch()
        a.addWidget(botao("Cancelar",self.reject))
        self.ok=botao("Aplicar",self.accept,"check","principal")
        a.addWidget(self.ok)
        l.addLayout(a)

    def ajuste(self):
        return Ajuste(*(campo.value() for campo in self.campos))

    def proteger(self):
        self.fila.suspender(bool(self.parent().painel.beta.bloqueio()))

    def estudio(self):
        if self.parent().painel.beta.bloqueio():return
        from estudio import Estudio
        e=Estudio(self.parent(),True,ajuste_teste=self.ajuste())
        e.exec()
        e.deleteLater()

    def gerar(self):
        try:
            path=salvar_exclusivo(calibracao(self.ajuste()),self.destino,"Calibracao")
            self.parent().dados.registrar("PDF gerado","Calibração",0,1,1,1)
            self.info.setText("Teste salvo em "+str(path))
        except (OSError,ValueError):
            self.info.setText("Não foi possível gerar a prova. Confira o destino e as margens.")


def confirmar(pai,lote,r=None):
    volumes=list(lote.validos) if r is None else [r]
    paginas=[p for p in lote.paginas if p.rastreio in volumes]
    extras=len(paginas)-len(volumes)
    itens=[i for v in volumes for i in lote.validos[v]]
    msg=QMessageBox(pai)
    msg.setTextFormat(Qt.PlainText)
    msg.setWindowTitle("Reimpressão individual" if r else "Conferir antes de gerar")
    msg.setText((f"Rastreio {r}\n" if r else "")+
                f"{len(volumes)} volume(s)  •  {len(paginas)} página(s)\n"
                f"{len(volumes)} principal(is) e {extras} complementar(es)\n"
                f"{sum(i.qtd for i in itens)} unidade(s)  •  {sum(i.pecas or 0 for i in itens)} peça(s) confirmada(s)")
    avisos=list(lote.modelo.avisos)
    if not itens:
        msg.setText(msg.text().rsplit("\n",1)[0]+"\nUnidades e peças não apuradas.")
    if r:
        avisos.append("Reimpressão do volume atual. Não cria outro pedido.")
    if extras and not lote.modelo.separar:
        avisos.append("A lista completa acompanha o volume nas páginas seguintes. Confira o rastreio e mantenha as folhas juntas.")
    if any(i.pecas is None for i in itens):
        avisos.append("Peças físicas não confirmadas. O subtotal inclui apenas as conhecidas.")
    if any(lote.provas[v][2] for v in volumes):
        avisos.append("A simulação térmica mostrou sensibilidade. Veja Divergências e faça a prova em papel.")
    if lote.parcial:
        avisos.append("LOTE PARCIAL. Apenas os volumes liberados serão incluídos.")
    avisos.append("O PDF será salvo sem envio à impressora.")
    msg.setInformativeText("\n\n".join(avisos))
    ok=msg.addButton("Confirmar e gerar",QMessageBox.AcceptRole)
    voltar=msg.addButton("Voltar à prévia",QMessageBox.RejectRole)
    msg.setDefaultButton(voltar)
    msg.exec()
    return msg.clickedButton()==ok
