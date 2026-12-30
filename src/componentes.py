"""Elementos compartilhados de prévia e navegação. A arte nunca recebe tema."""
from PySide6.QtCore import Qt,QTimer,QSize,Signal
from PySide6.QtWidgets import (QWidget,QLabel,QPushButton,QLineEdit,QComboBox,QTableWidget,QTableWidgetItem,
    QGridLayout,QHBoxLayout,QVBoxLayout,QSizePolicy,QScrollArea,QHeaderView,QAbstractItemView,QFrame)
from PySide6.QtGui import QPixmap,QIcon
from visual import texto,caixa,botao,icone
from impressao import previa
from tema import sinal


def flex(w):
    w.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    return w


def tabela(titulos):
    t=QTableWidget(0,len(titulos))
    t.setHorizontalHeaderLabels(titulos)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignVCenter|Qt.AlignLeft)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(42)
    t.setShowGrid(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    return t


class Miniaturas(QWidget):
    def __init__(self,ir):
        super().__init__()
        self.ir=ir
        self.caixa=QHBoxLayout(self)
        self.caixa.setContentsMargins(0,0,0,0)
        self.caixa.setSpacing(7)
        self.caixa.addStretch()
        self.itens=[]
        for i in range(5):
            b=botao("",lambda i=i:self.ir(self.itens[i].property("pagina")),"","mini","Selecionar página")
            b.setFixedSize(64,48)
            b.setIconSize(QSize(42,39))
            b.setCheckable(True)
            self.itens.append(b)
            self.caixa.addWidget(b)
        self.caixa.addStretch()
        self.chave=None

    def mostrar(self,ref,atual,total,render):
        self.setVisible(total>1)
        if total<2:
            self.chave=None
            for b in self.itens:
                b.setIcon(QIcon())
            return
        n=min(5,total)
        ini=max(0,min(total-n,atual-2))
        for i,b in enumerate(self.itens):
            b.setVisible(i<n)
            if i>=n:
                continue
            j=ini+i
            b.setProperty("pagina",j)
            b.setChecked(j==atual)
            if self.chave!=(ref,ini,n):
                pix=QPixmap()
                pix.loadFromData(render(j))
                b.setIcon(QIcon(pix.scaled(84,78,Qt.KeepAspectRatio,Qt.SmoothTransformation)))
                b.setText(str(j+1))
                b.setAccessibleName(f"Página {j+1} de {total}")
                b.setToolTip(b.accessibleName())
        self.chave=(ref,ini,n)


class Visor(QFrame):
    falhou=Signal()
    mudou=Signal(int)
    def __init__(self,titulo="Prévia da etiqueta"):
        super().__init__()
        self.setObjectName("painel")
        self.indice=0
        self.total=0
        self.zoom=1
        self.render=None
        self.ref=None
        self.cache={}
        self.layout_v=QVBoxLayout(self)
        l=self.layout_v
        l.setContentsMargins(14,14,14,14)
        l.setSpacing(9)
        self.titulo=texto(titulo,"titulo")
        l.addWidget(self.titulo)
        self.area=QScrollArea()
        self.area.setObjectName("viewport")
        self.area.setAlignment(Qt.AlignCenter)
        self.area.setMinimumHeight(132)
        self.area.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.folha=texto("","vazio")
        self.folha.setAlignment(Qt.AlignCenter)
        self.area.setWidget(self.folha)
        l.addWidget(self.area,1)
        nav=QHBoxLayout()
        self.contador=texto("0 de 0","rotulo")
        self.percent=texto("100%","rotulo")
        self.controles=[]
        for i,(ic,desc,fn) in enumerate([("left","Anterior",lambda:self.ir(self.indice-1)),
                ("right","Próxima",lambda:self.ir(self.indice+1)),("minus","Reduzir",lambda:self.ampliar(-.25)),
                ("plus","Ampliar",lambda:self.ampliar(.25)),("fit","Ajustar à tela",lambda:self.ampliar(0))]):
            b=botao("",fn,ic,"mini",desc)
            self.controles.append(b)
            nav.addWidget(b)
            if i==0:nav.addWidget(self.contador)
            if i==1:nav.addStretch()
            if i==2:nav.addWidget(self.percent)
        l.addLayout(nav)
        self.mini=Miniaturas(self.ir)
        l.addWidget(self.mini)
        self.legenda=texto("","nota")
        self.legenda.setAlignment(Qt.AlignCenter)
        self.legenda.setWordWrap(True)
        l.addWidget(self.legenda)
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.pintar)
        self.carregar(None,0,None,lambda i:"")

    def carregar(self,ref,total,render,descricao,indice=0):
        if ref!=self.ref:
            self.cache.clear()
            self.zoom=1
        self.ref,self.total,self.render,self.descricao=ref,total,render,descricao
        self.ir(indice)

    def imagem(self,j):
        if j not in self.cache:
            if len(self.cache)>6:
                self.cache.pop(next(iter(self.cache)))
            try:
                dados=self.render(j)
                if not dados:raise ValueError("EL124")
                self.cache[j]=dados
            except Exception:
                self.cache[j]=b""
                self.falhou.emit()
        return self.cache[j]

    def ir(self,j):
        self.indice=max(0,min(j,self.total-1))
        self.mini.mostrar(self.ref,self.indice,self.total,self.imagem)
        self.pintar()
        if self.total:self.mudou.emit(self.indice)

    def ampliar(self,d):
        self.zoom=max(.5,min(4,self.zoom+d)) if d else 1
        self.pintar()

    def resizeEvent(self,e):
        super().resizeEvent(e)
        self.timer.start(55)

    def pintar(self):
        i=self.indice
        self.contador.setText(f"{i+1 if self.total else 0} de {self.total}")
        self.percent.setText(f"{self.zoom:.0%}")
        for b,ok in zip(self.controles,[i>0,i+1<self.total,self.zoom>.5,self.zoom<4,True]):
            b.setEnabled(bool(self.total and ok))
        if not self.total:
            self.folha.setText(self.descricao(0) or "Aguardando PDFs\n\nA prévia aparecerá após a validação.")
            self.legenda.setText("Transporte   /   DANFE   /   Lista")
            self.folha.adjustSize()
            return
        pix=QPixmap()
        if not pix.loadFromData(self.imagem(i)):
            self.folha.setText("EL124 • Prévia indisponível")
            self.folha.adjustSize()
            self.falhou.emit()
            return
        size=self.area.viewport().size()
        size=QSize(max(100,size.width()-24),max(90,size.height()-24))*self.zoom
        pix=pix.scaled(size,Qt.KeepAspectRatio,Qt.SmoothTransformation)
        self.folha.setPixmap(pix)
        self.folha.resize(pix.size())
        self.legenda.setText(self.descricao(i))
        self.folha.setAccessibleName(self.legenda.text())


class Metrica(QPushButton):
    def __init__(self,label,ic,acao):
        super().__init__()
        self.setObjectName("bloco")
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda:acao())
        self.setMinimumHeight(82)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        l=QHBoxLayout(self)
        l.setContentsMargins(13,10,13,10)
        i=texto()
        i.setPixmap(icone(ic,{"circle":"#2f9e79","warn":"#cd8d2f"}.get(ic,"#6896bf"),26))
        l.addWidget(i)
        col=QVBoxLayout()
        col.setSpacing(1)
        self.nome=label
        self.valor=flex(texto("","numero"))
        self.label=texto(label,"rotulo")
        col.addWidget(self.label)
        col.addWidget(self.valor)
        l.addLayout(col,1)
        for w in self.findChildren(QLabel):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)

    def definir(self,n):
        s=str(n)
        self.setAccessibleName(self.nome+" "+s)
        self.setToolTip(self.accessibleName())
        self.valor.setText(self.valor.fontMetrics().elidedText(s,Qt.ElideRight,max(70,self.width()-67)))


class Inicio(QScrollArea):
    def __init__(self,j):
        super().__init__()
        self.j=j
        self.setWidgetResizable(True)
        corpo,l=caixa("corpo",False,18,14)
        self.setWidget(corpo)
        passos=QHBoxLayout()
        self.passos=[]
        for i,(s,ic,fn) in enumerate([("Importar PDFs","upload",j.selecionar),
                ("Conferir volumes","list",lambda:self.conferir()),("Imprimir etiquetas","printer",self.imprimir)]):
            b=botao(f"{i+1}    {s}",fn,ic,"passo")
            b.setMinimumHeight(42)
            b.setCheckable(True)
            b.setProperty("rotuloCompleto",b.text())
            b.setToolTip(s)
            self.passos.append(b)
            passos.addWidget(b,1)
            if i<2:passos.addWidget(texto("—","nota"))
        l.addLayout(passos)
        self.resumo=QGridLayout()
        self.resumo.setSpacing(12)
        self.cards=[Metrica("Volumes","box",lambda:self.filtro.setCurrentIndex(0) or self.listar()),
                    Metrica("Prontos","circle",lambda:self.filtro.setCurrentIndex(1)),
                    Metrica("Pendências","warn",self.pendencias),
                    Metrica("Impressora","printer",lambda:j.painel.ir(1))]
        l.addLayout(self.resumo)
        self.grade=QGridLayout()
        self.grade.setSpacing(14)
        l.addLayout(self.grade,1)
        self.esq,a=caixa("painel",False,15,10)
        self.esq.setMinimumHeight(345)
        a.addWidget(texto("Importar documentos","titulo"))
        self.importar=botao("  Arraste os PDFs ou clique para selecionar",j.selecionar,"upload","drop")
        self.importar.setMinimumHeight(68)
        self.importar.setIconSize(QSize(28,28))
        a.addWidget(self.importar)
        self.origem=texto("Transporte e lista de embalagem + DANFE separado","nota")
        self.origem.setWordWrap(True)
        a.addWidget(self.origem)
        f=QHBoxLayout()
        self.busca=QLineEdit()
        self.busca.setPlaceholderText("Buscar rastreio ou SKU")
        self.busca.setAccessibleName("Pesquisar volume")
        self.filtro=QComboBox()
        self.filtro.addItems(["Todos os estados","Pronto","Revisar","Retido"])
        self.filtro.setAccessibleName("Filtrar volumes")
        f.addWidget(self.busca,1)
        f.addWidget(self.filtro)
        a.addLayout(f)
        self.tab=tabela(["Rastreio","Páginas","Estado","Ação"])
        self.tab.setMinimumHeight(110)
        self.tab.setAccessibleName("Volumes deste lote")
        a.addWidget(self.tab,1)
        self.vazio=texto("","nota")
        self.vazio.setWordWrap(True)
        a.addWidget(self.vazio)
        self.tab.currentCellChanged.connect(self.selecionado)
        self.filtro.currentIndexChanged.connect(self.listar)
        self.busca.textChanged.connect(self.listar)
        self.visor=Visor()
        self.visor.setMinimumHeight(345)
        self.visor.mudou.connect(self.sincronizar)
        botoes=QHBoxLayout()
        self.conferir_btn=botao("Conferir composição",self.conferir,"layers","leve")
        self.imprimir_btn=botao("Preparar impressão",self.imprimir,"printer","principal")
        from interacao import dica
        dica(self.imprimir_btn,"Confira a seleção e as cópias antes de imprimir.",
             "Selecione um volume liberado para ver as opções de impressão.")
        dica(self.conferir_btn,"Confira produtos, quantidades e páginas do volume.",
             "Importe os documentos para iniciar a conferência.")
        self.visor.area.setToolTip("Prévia da etiqueta. Use os controles abaixo para navegar e ampliar.")
        botoes.addWidget(self.conferir_btn)
        botoes.addWidget(self.imprimir_btn)
        self.visor.layout_v.addLayout(botoes)
        self.estado=texto("","nota")
        self.estado.setWordWrap(True)
        status=QHBoxLayout()
        self.detalhe=botao("Ver detalhes",j.ajudar,"help","mini")
        self.detalhe.hide()
        status.addWidget(self.estado,1)
        status.addWidget(self.detalhe)
        l.addLayout(status)
        self.estreito=None
        self.registros=[]

    def pendencias(self):
        if self.j.lote.parcial:self.conferir(2)
        else:self.filtro.setCurrentIndex(2)

    def sincronizar(self,i):
        if not 0<=i<len(self.j.lote.paginas):return
        ref=self.j.lote.paginas[i].rastreio
        if self.j.indice!=i:self.j.ir(i+1)
        self.tab.blockSignals(True)
        if ref in self.refs:self.tab.selectRow(self.refs.index(ref))
        else:self.tab.clearSelection()
        self.tab.blockSignals(False)

    def selecionar_pagina(self):
        if self.visor.total:self.j.ir(self.visor.indice+1)

    def imprimir(self):
        if not self.visor.total:return
        self.selecionar_pagina()
        self.j.impressao()

    def conferir(self,aba=1):
        if not self.visor.total:aba=2
        self.selecionar_pagina()
        self.j.painel.ir(0)
        self.j.abas.setCurrentIndex(aba)
        if self.j.lote.dados:
            r=self.j.lote.paginas[self.j.indice].rastreio
            self.j.pacotes.selectRow(list(self.j.lote.validos).index(r))
        if aba==1:self.j.composicao_atual()

    def selecionado(self,i,*_):
        lote=self.j.lote
        ref=self.refs[i] if 0<=i<len(self.refs) else None
        ok=ref in lote.validos
        for b in (self.imprimir_btn,self.passos[2]):b.setEnabled(ok)
        if ok:
            primeiro=lote.indices(ref)[0]
            self.visor.carregar(id(lote),len(lote.paginas),lambda k:previa(lote.dados,k,2.6,lote.retrato(k)),
                lambda k:f"{lote.paginas[k].rastreio}   /   {lote.paginas[k].tipo}   /   {lote.paginas[k].ordem} de {lote.paginas[k].total}",primeiro)
        else:
            msg=("Volume retido. Confira as divergências." if ref else
                 "Nenhum volume para este filtro." if self.registros else
                 "Aguardando verificação dos documentos." if self.j.caminhos else "")
            self.visor.carregar(None,0,None,lambda _:msg)

    def listar(self):
        self.tab.blockSignals(True)
        self.tab.setRowCount(0)
        self.refs=[]
        for ref,qtd,estado,itens in self.registros:
            if self.filtro.currentIndex() and estado!=self.filtro.currentText():continue
            if self.busca.text().casefold() not in (ref+" "+itens).casefold():continue
            i=len(self.refs)
            self.refs.append(ref)
            self.tab.insertRow(i)
            for k,v in enumerate((ref,qtd,estado)):
                item=QTableWidgetItem(str(v))
                item.setToolTip(str(v))
                self.tab.setItem(i,k,item)
            def abrir(i=i,estado=estado):
                self.tab.selectRow(i)
                self.conferir(2 if estado=="Retido" else 1)
            self.tab.setCellWidget(i,3,botao("",abrir,"view","mini","Conferir volume"))
        self.tab.blockSignals(False)
        self.vazio.setText(f"{len(self.refs)} de {len(self.registros)} volumes" if self.refs else
                           "Nenhum resultado para este filtro." if self.registros else "Nenhum volume importado.")
        if self.refs:self.tab.selectRow(0)
        else:self.selecionado(-1)

    def atualizar(self):
        lote=self.j.lote
        self.registros=[]
        for r,itens in lote.validos.items():
            ids=lote.indices(r)
            revisar=bool(lote.paginas[ids[0]].motivo)
            self.registros.append((r,len(ids),"Revisar" if revisar else "Pronto"," ".join(i.sku for i in itens)))
        self.registros.extend((r,0,"Retido","") for r in lote.retidos)
        self.metricas()
        self.busca.blockSignals(True)
        self.filtro.blockSignals(True)
        self.busca.clear()
        self.filtro.setCurrentIndex(0)
        self.busca.blockSignals(False)
        self.filtro.blockSignals(False)
        self.listar()
        for b in [self.conferir_btn,self.passos[1]]:b.setEnabled(bool(self.registros or lote.avulsos))
        self.importar.setEnabled(not self.j.trabalho)
        self.passos[0].setEnabled(not self.j.trabalho)
        self.origem.setText(f"{len(self.j.caminhos)} PDFs na fila  /  {len(lote.paginas)} páginas liberadas" if self.j.caminhos else "Transporte e lista de embalagem + DANFE separado")

    def metricas(self):
        n=len(self.registros)
        ok=sum(x[2]=="Pronto" for x in self.registros)
        pend=n-ok+len(self.j.lote.avulsos)
        for c,v in zip(self.cards,[n,ok,pend,getattr(getattr(self.j,"painel",None),"nome","") or "—"]):
            c.definir(v)
        for i,b in enumerate(self.passos):b.setChecked(i==(0 if not n else 1 if pend else 2))

    def resizeEvent(self,e):
        super().resizeEvent(e)
        for i,(b,resumo) in enumerate(zip(self.passos,("Importar","Conferir","Imprimir")),1):
            b.setText(f"{i}   {resumo}" if self.width()<740 else b.property("rotuloCompleto"))
        estreito=self.width()<915
        if self.estreito!=estreito:
            self.estreito=estreito
            n=2 if estreito else 4
            for i,c in enumerate(self.cards):self.resumo.addWidget(c,i//n,i%n)
            self.grade.addWidget(self.esq,0,0)
            self.grade.addWidget(self.visor,int(estreito),int(not estreito))
            self.grade.setColumnStretch(0,48)
            self.grade.setColumnStretch(1,0 if estreito else 52)
        QTimer.singleShot(0,self.metricas)
