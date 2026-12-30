"""Aplicativo nativo para o posto de expedição."""
import sys
from uuid import uuid4
from painel import Painel
from marca import agrupar_windows,identificar,icone_aplicativo
from boas_vindas import entrada
from central_windows import VERSAO
from threading import Event
from pathlib import Path
from collections import defaultdict
from PySide6.QtCore import Qt,QThread,Signal,QTimer,QUrl
from PySide6.QtGui import QPixmap,QDesktopServices,QShortcut,QKeySequence
from PySide6.QtWidgets import (QApplication,QFrame,QMainWindow,QVBoxLayout,QHBoxLayout,
    QTabWidget,QScrollArea,QProgressBar,QTableWidget,QTableWidgetItem,
    QAbstractItemView,QHeaderView,QFileDialog,QCheckBox,QSpinBox,QMessageBox,
    QSizePolicy,QGridLayout)
from visual import CartaoImpressora,CSS,icone,botao,texto,caixa,card
from lote import Lote
from isolamento import processar_isolado
from leitura import TIPOS,ET,LS,NF
from montagem import Modelo
from dados import Dados,local,nuvem
from estudio import Estudio
from historico import Historico,perguntar
import sqlite3
from impressao import previa,Ajuste
from conferencia import Composicao,Calibrar,confirmar

RAIZ=Path(__file__).resolve().parent


class Trabalho(QThread):
    etapa=Signal(str,int,int)

    consulta=Signal(object)
    def __init__(self,caminhos,ajuste,respostas,modelo):
        super().__init__()
        self.caminhos=list(caminhos)
        self.lote=None
        self.ajuste=ajuste
        self.respostas=respostas
        self.modelo=modelo
        self.pronto=Event()
        self.cancelar=Event()
        self.prazo=None
        self.falha="EL103 • Leitura interrompida. Confira o tamanho e a origem dos PDFs."

    def interromper(self):
        self.cancelar.set()
        self.pronto.set()

    def aguardar_resposta(self):
        import time
        while not self.pronto.wait(.1):
            if time.monotonic()>=self.prazo:
                raise TimeoutError
        if self.cancelar.is_set():
            raise InterruptedError

    def perguntar(self,item):
        if item.identidade not in self.respostas:
            self.pronto.clear()
            if self.cancelar.is_set(): raise InterruptedError
            self.consulta.emit(item)
            self.aguardar_resposta()
        return self.respostas.get(item.identidade)

    def conflito(self,versoes):
        self.pronto.clear()
        if self.cancelar.is_set(): raise InterruptedError
        self.autorizado=False
        self.consulta.emit(versoes)
        self.aguardar_resposta()
        return self.autorizado

    def run(self):
        try:
            import time
            from isolamento import PRAZO
            self.prazo=time.monotonic()+PRAZO
            self.lote=processar_isolado(self.caminhos,self.etapa.emit,self.ajuste,
                                         self.perguntar,self.conflito,self.modelo,self.cancelar.is_set)
        except InterruptedError:
            self.falha="Leitura cancelada. Nenhum volume liberado."
        except TimeoutError:
            self.falha="EL103 • Tempo de leitura excedido. Divida o lote e revalide."
        except Exception:
            self.lote=None


def tabela(titulos,nome):
    t=QTableWidget(0,len(titulos))
    t.setAccessibleName(nome)
    t.setHorizontalHeaderLabels(titulos)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(len(titulos)-1,QHeaderView.Stretch)
    t.verticalHeader().hide()
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    t.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    return t


def linha(t,*campos):
    r=t.rowCount()
    t.insertRow(r)
    for j,s in enumerate(campos):
        item=QTableWidgetItem(str(s))
        item.setToolTip(str(s))
        t.setItem(r,j,item)
    return r


class Janela(QMainWindow):
    def __init__(self,dados=None,*,consultar_windows=False):
        super().__init__()
        self.dados=dados or Dados()
        self.dados.iniciar_sessao()
        from atividade import Atividade
        self.atividade=Atividade(self)
        self.limpeza=QTimer(self)
        self.limpeza.setInterval(3600000)
        self.limpeza.timeout.connect(self.dados.expirar)
        self.limpeza.start()
        self.modelo=Modelo()
        self.setWindowTitle(f"EtiqLoja {VERSAO} · Expedição")
        self.sessao=uuid4().hex
        self.setWindowIcon(icone_aplicativo())
        self.setMinimumSize(650,580)
        self.setAcceptDrops(True)
        self.ajuste=Ajuste()
        self.respostas={}
        self.caminhos=[]
        self.destino=self.dados.documentos/"PDFs"
        self.personalizado=False
        self.saida=None
        self.trabalho=None
        self.lote=Lote()
        self.indice=0
        self.zoom=1
        self.compacto=None
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.desenhar)
        from tema import aplicar
        self.tema="escuro" if self.dados.obter("tema")=="escuro" else "claro"
        aplicar(self,self.tema)
        base,layout=caixa("base",False,0,0)
        self.setCentralWidget(base)
        topo=QFrame()
        topo.setObjectName("topo")
        t=QGridLayout(topo)
        t.setSpacing(8)
        t.setContentsMargins(18,14,18,2)
        self.topo=topo
        self.secao=texto("Central de expedição","secao")
        self.privado=CartaoImpressora(lambda:self.painel.ir(2))
        self.hist=botao("Histórico",self.historico,"clock")
        self.calibrar=botao("Calibrar",self.calibracao,"fit")
        self.limpar=botao("Limpar lote",self.zerar,"clear")
        expedicao,conteudo=caixa("base",False,0,0)
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        corpo,l=caixa("corpo",False,17,13)
        self.scroll.setWidget(corpo)
        conteudo.addWidget(self.scroll,1)
        resumo=QHBoxLayout()
        resumo.setSpacing(12)
        self.cards=[]
        for args in [("Válidos","check","#087369","#DDF7F0"),("Retidos","warn","#AC5413","#FFF1D8"),
                     ("Unidades","list","#305DB6","#E5EEFF"),("Peças confirmadas","pieces","#7141AA","#F1E9FC")]:
            c,*partes=card(*args)
            resumo.addWidget(c,1)
            self.cards.append(partes)
        l.addLayout(resumo)
        self.grade=QGridLayout()
        self.grade.setSpacing(14)
        l.addLayout(self.grade,1)
        self.esq,self.el=caixa("painel",False,13,9)
        self.dir,self.dl=caixa("painel",False,13,9)
        self.fila()
        self.visualizador()
        self.rodape(conteudo)
        from interacao import dica
        dica(self.preparar,"Ajustar papel, páginas e impressora (Ctrl+P)","Aguarde a validação de ao menos um volume.")
        dica(self.gerar,"Conferir antes de gerar o PDF local.","É necessário ter um volume liberado.")
        dica(self.abrir,"Abrir o último PDF salvo.","Gere um PDF para poder abri-lo.")
        self.painel=Painel(self,layout,expedicao,t,dados is None or consultar_windows)
        for tecla,acao in [("Ctrl+P",lambda:self.painel.inicio.imprimir() if self.painel.paginas.currentIndex()==5 else self.impressao()),("Ctrl+O",self.selecionar),("Ctrl+S",self.salvar_como),
                          ("Ctrl+0",lambda:self.zoom_atalho(0)),("Ctrl++",lambda:self.zoom_atalho(.25)),
                          ("Ctrl+-",lambda:self.zoom_atalho(-.25)),("PgDown",lambda:self.navegar(1)),
                          ("PgUp",lambda:self.navegar(-1))]:
            QShortcut(QKeySequence(tecla),self,activated=acao)
        QShortcut(QKeySequence("F1"),self,activated=lambda:self.painel.ir(6))
        self.resize(1320,850)
        self.atualizar()

    def fila(self):
        cab=QHBoxLayout()
        self.titulo=texto("Fila de documentos","titulo")
        cab.addWidget(self.titulo)
        cab.addStretch()
        cab.addWidget(self.limpar)
        self.adicionar=botao("Adicionar PDFs",self.selecionar,"upload","principal","Adicionar PDFs (Ctrl+O)")
        cab.addWidget(self.adicionar)
        self.el.addLayout(cab)
        self.drop,area=caixa("drop",True,14,11)
        upload=texto()
        upload.setPixmap(icone("file","#0C7C70",28))
        area.addWidget(upload)
        desc=QVBoxLayout()
        desc.setSpacing(3)
        desc.addWidget(texto("Arraste os PDFs para esta janela","dropTitulo"))
        desc.addWidget(texto("Inclua os originais dos documentos marcados.","nota"))
        area.addLayout(desc,1)
        self.el.addWidget(self.drop)
        op=QHBoxLayout()
        self.fontes={}
        for tipo,label in zip(TIPOS,("Transporte","DANFE","Lista")):
            c=QCheckBox(label)
            c.setChecked(True)
            c.setToolTip("Incluir "+label+" na validação e no PDF")
            self.fontes[tipo]=c
            c.toggled.connect(self.mudar_modelo)
            op.addWidget(c)
        self.separar=QCheckBox("Separar")
        self.separar.setToolTip("Um documento por página, agrupado por volume")
        self.separar.toggled.connect(self.mudar_modelo)
        op.addWidget(self.separar)
        op.addStretch()
        self.padrao=botao("",self.restaurar_modelo,"fit","mini","Restaurar transporte, DANFE e lista juntos")
        op.addWidget(self.padrao)
        self.el.addLayout(op)
        self.omitidos=texto("","alerta")
        self.omitidos.setWordWrap(True)
        self.el.addWidget(self.omitidos)
        from PySide6.QtWidgets import QLineEdit,QComboBox
        filtros=QHBoxLayout()
        self.pesquisa=QLineEdit()
        self.pesquisa.setPlaceholderText("Buscar rastreio ou SKU")
        self.pesquisa.setAccessibleName("Filtrar pacotes")
        self.filtro=QComboBox()
        self.filtro.addItems(["Todos","Aprovado","Pendente","Retido"])
        self.filtro.setAccessibleName("Estado do pacote")
        filtros.addWidget(self.pesquisa,1)
        filtros.addWidget(self.filtro)
        self.el.addLayout(filtros)
        self.pesquisa.textChanged.connect(self.filtrar)
        self.filtro.currentIndexChanged.connect(self.filtrar)
        self.abas=QTabWidget()
        self.abas.setMinimumHeight(188)
        self.el.addWidget(self.abas,1)
        self.arquivos=tabela(["Arquivo","Conteúdo",""],"Documentos na fila")
        h=self.arquivos.horizontalHeader()
        h.setSectionResizeMode(2,QHeaderView.Fixed)
        h.resizeSection(2,39)
        h.setSectionResizeMode(0,QHeaderView.Stretch)
        self.pacotes=tabela(["Rastreio","Estado","Páginas e itens comerciais"],"Pacotes por rastreio")
        self.pacotes.cellClicked.connect(self.ir_pacote)
        self.pacotes.cellActivated.connect(self.ir_pacote)
        self.abas.currentChanged.connect(lambda _:self.timer.start(50))
        self.alertas=tabela(["Tipo","Rastreio / origem","Diagnóstico"],"Diagnósticos do lote")
        self.alertas.horizontalHeader().setSectionResizeMode(1,QHeaderView.Fixed)
        self.alertas.setColumnWidth(1,159)
        self.skus=tabela(["SKU","Unid.","Peças","Tamanho · Variação"],"Totais por SKU dos válidos")
        for tela,titulo in zip([self.arquivos,self.pacotes,self.alertas,self.skus],["Arquivos","Pacotes","Divergências","Por SKU"]):
            self.abas.addTab(tela,titulo)
        checklist,cl=caixa("",False,3,1)
        self.checks=[]
        for s in ("Etiquetas válidas conferidas","Volumes fechados conferidos","Volumes aceitos no balcão","Separados / não levar"):
            linha_cl=QHBoxLayout()
            check=QCheckBox(s)
            qtd=QSpinBox()
            qtd.setRange(0,99999)
            qtd.setAccessibleName("Quantidade · "+s)
            linha_cl.addWidget(check,1)
            linha_cl.addWidget(qtd)
            cl.addLayout(linha_cl)
            self.checks.append((check,qtd))
        cl.addStretch()
        self.abas.addTab(checklist,"Checklist")
        for i,dica_aba in enumerate(("Confira os tipos de documento identificados.",
                "Selecione um rastreio para ver sua etiqueta.","Revise as retenções e os avisos do lote.",
                "Compare quantidades de cada SKU e variação.","Confira a contagem antes da saída.")):
            self.abas.setTabToolTip(i,dica_aba)
        self.progresso=QProgressBar()
        self.progresso.setTextVisible(False)
        progresso=QHBoxLayout()
        progresso.addWidget(self.progresso,1)
        self.cancelar_leitura=botao("Cancelar leitura",self.cancelar_importacao)
        progresso.addWidget(self.cancelar_leitura)
        self.el.addLayout(progresso)
        QShortcut(QKeySequence("Esc"),self,activated=self.cancelar_importacao)
        self.status=texto("","status")
        self.status.setWordWrap(True)
        self.status.setAccessibleName("Situação do lote")
        rod=QHBoxLayout()
        rod.addWidget(self.status,1)
        self.ver=botao("Ver detalhes",self.ajudar,"help","mini")
        rod.addWidget(self.ver)
        self.el.addLayout(rod)
        self.alertas.cellDoubleClicked.connect(lambda i,_:self.ajudar(i))
        self.abas.currentChanged.connect(self.filtrar)
        self.resumo=texto("","rotulo")
        self.resumo.setWordWrap(True)
        self.el.addWidget(self.resumo)

    def visualizador(self):
        cab=QHBoxLayout()
        cab.addWidget(texto("Prévia da etiqueta","titulo"))
        cab.addStretch()
        cab.addWidget(texto("ROLO    100 × 150 mm","rotulo"))
        self.dl.addLayout(cab)
        self.area=QScrollArea()
        self.area.setObjectName("viewport")
        self.area.setAlignment(Qt.AlignCenter)
        self.area.setAccessibleName("Prévia em paisagem")
        self.area.setMinimumHeight(224)
        self.papel=texto("","vazio")
        self.papel.setAlignment(Qt.AlignCenter)
        self.area.setWidget(self.papel)
        self.area.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.dl.addWidget(self.area,1)
        nav=QHBoxLayout()
        nav.setSpacing(4)
        self.ant=botao("",lambda:self.navegar(-1),"left","mini","Página anterior (PgUp)")
        self.pag=QSpinBox()
        self.pag.setAccessibleName("Ir para página")
        self.pag.setButtonSymbols(QSpinBox.NoButtons)
        self.pag.setAlignment(Qt.AlignCenter)
        self.pag.setKeyboardTracking(False)
        self.pag.valueChanged.connect(self.ir)
        self.de=texto("de 0","rotulo")
        self.prox=botao("",lambda:self.navegar(1),"right","mini","Próxima página (PgDown)")
        self.menos=botao("",lambda:self.ampliar(-.25),"minus","mini","Reduzir")
        self.percentual=texto("100%","rotulo")
        self.mais=botao("",lambda:self.ampliar(.25),"plus","mini","Ampliar")
        self.fit=botao("",lambda:self.ampliar(0),"fit","mini","Ajustar à janela (Ctrl+0)")
        for w in (self.ant,self.pag,self.de,self.prox,None,self.menos,self.percentual,self.mais,self.fit):
            nav.addWidget(w) if w else nav.addStretch()
        self.dl.addLayout(nav)
        from componentes import Miniaturas
        self.mini=Miniaturas(lambda i:self.ir(i+1))
        self.dl.addWidget(self.mini)
        self.dl.addWidget(botao("Conferir composição",self.composicao_atual,"layers","leve"))
        self.info=texto("","nota")
        self.info.setAlignment(Qt.AlignCenter)
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.dl.addWidget(self.info)
        op=QHBoxLayout()
        self.resumo_pag=texto("","nota")
        self.resumo_pag.setWordWrap(True)
        op.addWidget(self.resumo_pag,1)
        self.unico=botao("Reimprimir volume",self.reimprimir,"file","leve","Gerar PDF apenas deste volume e seus complementos")
        op.addWidget(self.unico)
        self.dl.addLayout(op)

    def rodape(self,layout):
        rod,b=caixa("barra",False,11,7)
        b.setContentsMargins(20,10,20,12)
        pasta=QHBoxLayout()
        self.escolher=botao("Pasta de saída",self.pasta,"folder")
        self.local=texto("","pasta")
        self.local.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        pasta.addWidget(self.escolher)
        pasta.addWidget(self.calibrar)
        pasta.addWidget(self.hist)
        pasta.addWidget(self.local,1)
        b.addLayout(pasta)
        a=QHBoxLayout()
        self.dica=texto("Confira os códigos no papel antes de expedir.","nota")
        self.dica.setWordWrap(True)
        a.addWidget(self.dica,1)
        self.abrir=botao("Abrir PDF",self.abrir_pdf,"open")
        self.salvar=botao("Salvar cópia",self.salvar_como,"save",dica="Salvar cópia datada em outra pasta (Ctrl+S)")
        self.gerar=botao("Gerar PDF",self.gerar_pdf,"file")
        self.preparar=botao("Impressão e PDF",self.impressao,"open","principal","Ajustar papel, páginas e impressora (Ctrl+P)")
        for w in (self.abrir,self.salvar,self.gerar,self.preparar):
            a.addWidget(w)
        b.addLayout(a)
        layout.addWidget(rod)

    def resizeEvent(self,e):
        super().resizeEvent(e)
        if not hasattr(self,"painel"):return
        self.painel.ajustar(self.width())
        compacto=self.width()<1060
        if compacto!=self.compacto:
            self.compacto=compacto
            self.grade.addWidget(self.esq,0,0)
            self.grade.addWidget(self.dir,int(compacto),int(not compacto))
            self.grade.setColumnStretch(0,46)
            self.grade.setColumnStretch(1,0 if compacto else 54)
            self.dir.setMinimumHeight(436 if compacto else 350)
            self.esq.setMinimumHeight(415 if compacto else 350)
        self.privado.setVisible(not self.painel.beta.ativo())
        self.secao.setVisible(True)
        self.dica.setVisible(self.width()>880)
        for _,_,i in self.cards:
            i.setVisible(self.width()>=920)
        self.cards[3][1].setText("Peças conf." if self.width()<820 else "Peças confirmadas")
        self.timer.start(100)
        self.caminho_visivel()

    def caminho_visivel(self):
        s=str(self.saida or self.destino)
        self.local.setText(self.local.fontMetrics().elidedText(s,Qt.ElideMiddle,max(160,self.width()-435)))
        self.local.setToolTip(s)

    def dragEnterEvent(self,e):
        if not self.trabalho and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self,e):
        if not self.trabalho:
            self.incluir([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
            e.acceptProposedAction()

    def selecionar(self):
        if not self.trabalho:
            caminhos,_=QFileDialog.getOpenFileNames(self,"Selecionar documentos",str(Path.home()/"Downloads"),"PDF (*.pdf)")
            if caminhos:
                self.incluir(caminhos)

    def incluir(self,paths):
        if self.trabalho:
            return
        if self.painel.paginas.currentIndex()!=5:self.painel.ir(0)
        anteriores=len(self.caminhos)
        for p in paths:
            if str(p).startswith("\\\\"):
                self.dados.log("EL205")
                self.mensagem("EL205 • Escolha arquivos em uma pasta local.",True)
                continue
            try:
                caminho=local(p)
            except (OSError,ValueError):
                self.dados.log("EL205")
                self.mensagem("EL205 • Use PDF em pasta local privada, sem links ou sincronização.",True)
                continue
            if caminho.suffix.lower()==".pdf" and caminho not in self.caminhos:
                self.caminhos.append(caminho)
        if len(self.caminhos)>anteriores:
            self.iniciar()
        else:
            self.dados.log("EL107")
            self.mensagem("EL107 • Nenhum PDF novo. Arquivos repetidos são ignorados.",True)

    def remover(self,c):
        self.caminhos.remove(c)
        self.iniciar()

    def zerar(self):
        self.respostas.clear()
        self.caminhos=[]
        self.iniciar()

    def historico(self):
        self.painel.ir(3)

    def impressao(self,teste=False,repetir=False,perfil=False):
        if self.trabalho or (not teste and not perfil and not self.lote.dados):
            return
        if not perfil and self.painel.beta.bloqueio():
            self.painel.beta.impedir()
            return
        e=Estudio(self,teste,perfil=perfil,repetir=repetir)
        e.exec()
        e.deleteLater()
        self.painel.atualizar()
        if self.painel.paginas.currentIndex()==3:
            self.painel.hist.atualizar()

    def mudar_modelo(self):
        fontes=tuple(k for k,v in self.fontes.items() if v.isChecked())
        if not fontes:
            remetente=self.sender()
            remetente.blockSignals(True)
            remetente.setChecked(True)
            remetente.blockSignals(False)
            self.mensagem("Mantenha pelo menos um documento selecionado.",True)
            return
        self.modelo=Modelo(fontes,self.separar.isChecked())
        self.iniciar()

    def restaurar_modelo(self):
        for controle in [*self.fontes.values(),self.separar]:
            controle.blockSignals(True)
            controle.setChecked(controle!=self.separar)
            controle.blockSignals(False)
        self.mudar_modelo()

    def calibracao(self):
        d=Calibrar(self)
        if d.exec() and d.ajuste()!=self.ajuste:
            self.ajuste=d.ajuste()
            self.calibrar.setToolTip(f"Margem {self.ajuste.margem:g} mm • X {self.ajuste.x:+g} • Y {self.ajuste.y:+g}")
            if self.caminhos:
                self.iniciar()
            else:
                self.mensagem("Calibração aplicada nesta sessão.")

    def consultar(self,item):
        trabalho=self.trabalho
        if not trabalho or trabalho.cancelar.is_set() or self.sender() is not trabalho:return
        self.mensagem("Aguardando resposta sobre a composição física.",True)
        try:
            if isinstance(item,list):
                msg=QMessageBox(self)
                msg.setTextFormat(Qt.PlainText)
                msg.setWindowTitle("Conferência de SKU")
                msg.setText("Mesmo SKU com dados diferentes entre volumes. Confirma que cada descrição está correta?")
                msg.setInformativeText("\n".join(" • ".join(v) for v in item)+"\nAs composições serão tratadas separadamente.")
                aceitar=msg.addButton("Conferi os produtos",QMessageBox.AcceptRole)
                msg.setDefaultButton(msg.addButton("Reter volumes",QMessageBox.RejectRole))
                trabalho.finished.connect(msg.reject)
                msg.exec()
                if self.trabalho is not trabalho:return
                trabalho.autorizado=msg.clickedButton()==aceitar
                self.dados.log("EL108",decisao="aceito" if self.trabalho.autorizado else "recusado",origem="Operador")
                return
            dialogo=Composicao(self,item)
            trabalho.finished.connect(dialogo.reject)
            resposta=dialogo.valor.value() if dialogo.exec() else None
            if self.trabalho is not trabalho:return
            self.respostas[item.identidade]=resposta
            ok=self.respostas[item.identidade] is not None
            self.dados.log("EL108" if ok else "EL109",decisao="aceito" if ok else "recusado",origem="Operador")
        finally:
            trabalho.pronto.set()

    def iniciar(self):
        if self.trabalho:
            return
        self.sessao=uuid4().hex
        self.dados.sessoes.clear()
        self.dados.lote_id=self.sessao
        self.dados.log("EL125",self.sessao)
        self.pesquisa.clear()
        self.filtro.setCurrentIndex(0)
        self.saida=None
        if not self.caminhos:
            self.respostas.clear()
        self.lote=Lote()
        self.indice=0
        self.zoom=1
        self.abas.setCurrentIndex(0)
        for c,n in self.checks:
            c.setChecked(False)
            n.setValue(0)
        if self.caminhos:
            self.dados.log("EL100",self.sessao)
            self.trabalho=Trabalho(self.caminhos,self.ajuste,self.respostas,self.modelo)
            self.trabalho.consulta.connect(self.consultar)
            self.trabalho.etapa.connect(self.andamento)
            self.trabalho.finished.connect(self.concluir)
            self.trabalho.start()
        self.atualizar()

    def cancelar_importacao(self):
        if self.trabalho:
            self.cancelar_leitura.setEnabled(False)
            self.trabalho.interromper()
            self.mensagem("Cancelando a leitura…")

    def andamento(self,etapa,n,total):
        self.progresso.setRange(0,total)
        self.progresso.setValue(n)
        self.mensagem(f"{etapa}   ·   {n} de {total}")

    def concluir(self):
        cancelado=self.trabalho.cancelar.is_set()
        falha=self.trabalho.falha
        resultado=None if cancelado else self.trabalho.lote
        self.trabalho.deleteLater()
        self.trabalho=None
        self.lote=resultado or Lote()
        self.atualizar()
        if resultado is None:
            self.respostas.clear()
            if not cancelado:self.dados.log("EL103",self.sessao)
            self.mensagem("Leitura cancelada. Nenhum volume liberado." if cancelado else falha,True)
        elif resultado.parcial:
            self.abas.setCurrentIndex(2)
        elif resultado.dados:
            self.mensagem("EL122 • Conferência digital concluída. Revise antes de gerar o PDF."+
                          (" Confira os avisos antes de liberar." if resultado.avisos else ""),bool(resultado.avisos))
        if resultado:
            self.dados.log("EL101" if resultado.avulsos else "EL102",self.sessao)
            from collections import Counter
            from catalogo import classificar
            for codigo,n in Counter(classificar(m) for m in resultado.retidos.values()).items():
                self.dados.log(codigo,self.sessao,decisao="bloqueado",quantidade=n)
            if resultado.retidos or resultado.validos:
                self.dados.log("EL111" if resultado.retidos else "EL110",self.sessao)
            if resultado.dados:
                self.dados.log("EL120",self.sessao)
                self.dados.log("EL121" if resultado.avisos else "EL122",self.sessao)
            if resultado.parcial:
                self.mensagem(("EL101 • PDF ilegível ou não reconhecido. " if resultado.avulsos else "EL111 • Volume retido. ")+
                              "Consulte Divergências e Diagnóstico e logs.",True)
        if resultado and resultado.avisos and not resultado.parcial:
            self.mensagem("EL121 • Revise os avisos em Etiquetas antes de liberar.",True)
            self.abas.setCurrentIndex(2)
        elif resultado and not resultado.parcial:self.abas.setCurrentIndex(1)

    def atualizar(self):
        lote=self.lote
        livre=self.trabalho is None
        self.limpar.setEnabled(livre and bool(self.caminhos))
        self.adicionar.setEnabled(livre)
        self.escolher.setEnabled(livre)
        self.calibrar.setEnabled(livre)
        self.hist.setEnabled(livre)
        self.preparar.setEnabled(livre and bool(lote.dados))
        for ctrl in [*self.fontes.values(),self.separar,self.padrao]:
            ctrl.setEnabled(livre)
        self.omitidos.setText(" ".join(self.modelo.avisos))
        self.omitidos.setVisible(bool(self.modelo.avisos))
        self.unico.setEnabled(bool(lote.dados))
        self.resumo.setVisible(bool(lote.dados))
        self.resumo.setText(f"Volumes {len(lote.validos)}   •   Páginas {len(lote.paginas)}   •   Principais {len(lote.validos)}   •   Extras {lote.complementares}")
        self.abrir.setEnabled(bool(self.saida))
        self.gerar.setEnabled(bool(lote.dados))
        self.salvar.setEnabled(bool(lote.dados))
        self.gerar.setText("Gerar PDF parcial" if lote.parcial and lote.dados else "Gerar PDF")
        self.progresso.setVisible(not livre)
        self.cancelar_leitura.setVisible(not livre)
        self.cancelar_leitura.setEnabled(not livre)
        self.titulo.setText("Fila de documentos"+(f"  ({len(self.caminhos)})" if self.caminhos else ""))
        for t in (self.arquivos,self.pacotes,self.skus,self.alertas):
            t.setRowCount(0)
        for c in self.caminhos:
            grupos=lote.arquivos.get(c,{})
            s="  ·  ".join(f"{n} {t}{'s' if n>1 else ''}" for t,n in grupos.items()) or ("Falha" if livre else "Lendo…")
            r=linha(self.arquivos,c.name,s,"")
            self.arquivos.item(r,0).setToolTip(str(c))
            b=botao("",lambda caminho=c:self.remover(caminho),"close","mini","Remover "+c.name)
            b.setEnabled(livre)
            self.arquivos.setCellWidget(r,2,b)
            self.arquivos.setRowHeight(r,43)
        if not self.caminhos:
            linha(self.arquivos,"Aguardando documentos","","")
        grupos=defaultdict(list)
        for r,itens in lote.validos.items():
            paginas=lote.indices(r)
            inicio=lote.paginas[paginas[0]]
            estado="Pendente" if inicio.motivo else "Aprovado"
            rotulo=f"{len(paginas)} pág.  •  "+", ".join(f"{i.qtd} × {i.sku}" for i in itens)
            row=linha(self.pacotes,r,estado,rotulo)
            self.pacotes.item(row,1).setToolTip(inicio.estado+" "+inicio.motivo)
            self.pacotes.item(row,2).setToolTip("\n".join(f"{i.nome} • {i.sku} • {i.tamanho} • {i.variacao} • {i.qtd} un." for i in itens))
            for i in itens:
                grupos[(i.sku,i.tamanho,i.variacao)].append(i)
        for (sku,tam,var),itens in sorted(grupos.items()):
            pcs=sum(i.pecas or 0 for i in itens) if all(i.pecas for i in itens) else "Pendente"
            linha(self.skus,sku,sum(i.qtd for i in itens),pcs,(tam or "—")+" · "+(var or "—"))
        from catalogo import classificar
        for r,msg in lote.retidos.items():
            linha(self.pacotes,r,"Erro" if msg.startswith("Erro") else "Retido","Ver divergências")
            linha(self.alertas,classificar(msg)+" Retido",r,msg)
        for orig,msg in lote.avulsos:
            linha(self.alertas,"EL101 Avulso",orig,msg)
        for r,msg in lote.avisos:
            linha(self.alertas,("EL213" if "térmica" in msg else "EL121")+" Aviso",r,msg)
        n=self.alertas.rowCount()
        self.abas.setTabText(2,"Divergências"+(f" ({n})" if n else ""))
        if not n:
            linha(self.alertas,"—","—","Sem divergências.")
        for t in (self.alertas,self.pacotes,self.skus):
            t.resizeRowsToContents()
        totais=lote.totais
        for (v,_,_),qtd in zip(self.cards,totais):
            v.setText(str(qtd))
        self.cards[3][0].setText(str(totais[3])+(" *" if totais[4] else ""))
        if LS not in self.modelo.fontes:
            self.cards[2][0].setText("—")
            self.cards[3][0].setText("—")
        self.checks[0][1].setValue(totais[0])
        self.checks[3][1].setValue(totais[1])
        if lote.parcial:
            self.mensagem(("Lote parcial" if lote.dados else "Geração bloqueada")+f"  ·  {totais[1]} retido(s) e {len(lote.avulsos)} avulso(s). Confira as divergências.",True)
        else:
            self.mensagem("Inclua os documentos para validar o lote." if livre else "Iniciando leitura…")
        self.caminho_visivel()
        self.filtrar()
        self.desenhar()
        self.painel.inicio.atualizar()
        self.painel.acao_imprimir.setEnabled(self.preparar.permitido)

    def mensagem(self,s,aviso=False):
        if self.dados.falha_registro:
            s+=" • EL401 • Registro local indisponível."
            aviso=True
        import re
        from catalogo import CATALOGO
        from tema import sinal
        codigo=re.search(r"EL[0-9]{3}",s)
        self.codigo=codigo[0] if codigo else "EL121" if aviso else "EL100"
        tipo="erro" if aviso and CATALOGO.get(self.codigo,("","",""))[2]=="Erro" else "alerta" if aviso else "rotulo"
        if not aviso and s.startswith(("PDF salvo","Reimpressão salva","EL122")):tipo="sucesso"
        sinal(self.status,tipo)
        self.ver.setVisible(aviso)
        if hasattr(self,"painel"):
            sinal(self.painel.inicio.estado,tipo)
            self.painel.inicio.estado.setText(s)
            self.painel.inicio.detalhe.setVisible(aviso)
        self.status.setText(s)

    def desenhar(self):
        total=len(self.lote.paginas)
        self.mini.mostrar(id(self.lote),self.indice,total,lambda i:previa(self.lote.dados,i,.6,self.lote.retrato(i)))
        self.pag.blockSignals(True)
        self.pag.setRange(int(bool(total)),total)
        self.pag.setValue(self.indice+1 if total else 0)
        self.pag.blockSignals(False)
        self.pag.setEnabled(bool(total))
        self.de.setText(f"de {total}")
        self.ant.setEnabled(self.indice>0)
        self.prox.setEnabled(self.indice+1<total)
        self.menos.setEnabled(bool(total) and self.zoom>.5)
        self.mais.setEnabled(bool(total) and self.zoom<4)
        self.fit.setEnabled(bool(total))
        self.percentual.setText(f"{self.zoom:.0%}")
        if not total:
            self.resumo_pag.clear()
            self.papel.setToolTip("")
            self.papel.setAccessibleName("Prévia vazia")
            self.papel.clear()
            self.papel.setText("Validando documentos…" if self.trabalho else "A prévia aparecerá aqui")
            self.papel.adjustSize()
            self.info.setText("Etiqueta de transporte   •   DANFE   •   Lista de embalagem")
        else:
            janela=self.area.viewport().size()
            w=int(max(200,min(janela.width()-28,(janela.height()-28)*1.5))*self.zoom)
            imagem=QPixmap()
            imagem.loadFromData(previa(self.lote.dados,self.indice,max(2.5,w/425*1.15),self.lote.retrato(self.indice)))
            pix=imagem.scaledToWidth(w,Qt.SmoothTransformation)
            self.papel.setPixmap(pix)
            self.papel.resize(pix.size())
            pag=self.lote.paginas[self.indice]
            r=pag.rastreio
            self.info.setText(("PARCIAL   •   " if self.lote.parcial else "")+f"Volume {pag.volume}/{len(self.lote.validos)}   •   {pag.tipo}   •   {r}")
            local=f"  •  Neste volume {pag.ordem}/{pag.total}" if pag.total>1 else ""
            self.resumo_pag.setText(f"Pág. {self.indice+1} de {total}{local}   •   {pag.estado}")
            self.resumo_pag.setToolTip(pag.motivo or "Leitura digital concluída nas três resoluções.")
            self.papel.setToolTip("\n".join(f"{i.nome}  |  {i.sku}  |  {i.tamanho}  |  {i.variacao}  |  {i.qtd} un." for i in self.lote.validos[r]))
            self.papel.setAccessibleName("Etiqueta do rastreio "+r)
        for t in (self.alertas,self.pacotes,self.skus):
            t.resizeRowsToContents()

    def zoom_atalho(self,delta):
        if self.painel.paginas.currentIndex()==5:self.painel.inicio.visor.ampliar(delta)
        else:self.ampliar(delta)

    def ampliar(self,delta):
        if self.lote.dados:
            self.zoom=min(4,max(.5,self.zoom+delta)) if delta else 1
            self.desenhar()

    def navegar(self,delta):
        if self.painel.paginas.currentIndex()==5:
            self.painel.inicio.visor.ir(self.indice+delta)
            return
        self.ir(self.indice+1+delta)

    def filtrar(self,*_):
        ativo=self.abas.currentIndex()==1
        self.pesquisa.setVisible(ativo)
        self.filtro.setVisible(ativo)
        for i in range(self.pacotes.rowCount()):
            ref,estado,itens=[self.pacotes.item(i,k).text() for k in range(3)]
            mostrar=(not self.filtro.currentIndex() or estado.replace("Erro","Retido")==self.filtro.currentText())
            self.pacotes.setRowHidden(i,not mostrar or self.pesquisa.text().casefold() not in (ref+" "+itens).casefold())

    def ajudar(self,i=None):
        c=self.codigo
        if i is not None and self.alertas.item(i,0):
            c=self.alertas.item(i,0).text().split()[0]
        self.painel.abrir_ajuda(c)

    def composicao_atual(self):
        if not self.lote.dados:
            self.abas.setCurrentIndex(2 if self.lote.parcial else 0)
            return
        from PySide6.QtWidgets import QDialog,QPlainTextEdit
        pg=self.lote.paginas[self.indice]
        d=QDialog(self)
        d.setWindowTitle("Conferir composição")
        v=QVBoxLayout(d)
        v.addWidget(texto("Volume "+str(pg.volume)+"   /   "+pg.rastreio,"titulo"))
        itens=self.lote.validos[pg.rastreio]
        area=QPlainTextEdit()
        area.setReadOnly(True)
        area.setPlainText("\n\n".join(f"{i.qtd} × {i.nome}\n{i.sku}   /   {i.variacao}   /   {i.tamanho}   /   Peças: {i.pecas or 'pendente'}" for i in itens) or "Lista não selecionada")
        v.addWidget(area)
        v.addWidget(texto(f"{len(itens)} linhas   /   {sum(i.qtd for i in itens)} unidades   /   {pg.total} páginas","rotulo"))
        v.addWidget(botao("Voltar à prévia",d.accept,"left"))
        d.resize(535,390)
        d.exec()

    def ir_pacote(self,r,col):
        if r<len(self.lote.validos):
            self.ir(self.lote.indices(list(self.lote.validos)[r])[0]+1)

    def ir(self,n):
        if 1<=n<=len(self.lote.paginas):
            self.indice=n-1
            self.desenhar()

    def destino_para(self,teste=False,reimpressao=False):
        if self.personalizado or self.destino!=self.dados.documentos/"PDFs":
            return self.destino
        return self.dados.documentos/("Calibracao" if teste else "Reimpressoes" if reimpressao else "PDFs")

    def registrar_saida(self,arq):
        self.saida=arq
        self.caminho_visivel()
        self.abrir.setEnabled(True)

    def validar_pasta(self,p):
        try:
            alvo=local(p)
            if nuvem(alvo):
                self.dados.log("EL205")
                self.mensagem("EL205 • Esta pasta parece sincronizada. Escolha outra pasta local privada.",True)
                return None
            return alvo
        except OSError:
            self.dados.log("EL205")
            self.mensagem("EL205 • Use pasta local privada, sem links ou sincronização. Escolha uma pasta local.",True)

    def pasta(self):
        p=QFileDialog.getExistingDirectory(self,"Pasta de saída",str(self.destino))
        if p:
            alvo=self.validar_pasta(p)
            if alvo is None:
                return
            self.destino=alvo
            self.personalizado=True
            self.saida=None
            self.abrir.setEnabled(False)
            self.caminho_visivel()
            if self.lote.dados:
                self.mensagem("Destino alterado. Clique em Gerar PDF para salvar nesta pasta.")

    def gerar_pdf(self):
        self.gravar(self.destino)

    def salvar_como(self):
        if self.lote.dados:
            p=QFileDialog.getExistingDirectory(self,"Salvar cópia datada nesta pasta",str(self.destino))
            if p:
                alvo=self.validar_pasta(p)
                if alvo:
                    self.gravar(alvo)

    def reimprimir(self):
        if self.painel.beta.bloqueio():
            self.painel.beta.impedir()
            return
        if self.lote.dados:
            self.gravar(self.destino_para(False,True),self.lote.paginas[self.indice].rastreio)

    def gravar(self,pasta,rastreio=None):
        n=len(self.lote.indices(rastreio)) if rastreio else len(self.lote.paginas)
        vol=1 if rastreio else len(self.lote.validos)
        tipo="Reimpressão" if rastreio else "Geração"
        if not confirmar(self,self.lote,rastreio):
            try:
                self.dados.registrar("Cancelado",tipo,vol,n,1,n)
            except (sqlite3.Error,OSError):
                self.dados.falha_registro=True
            self.mensagem("Prévia mantida. Nenhum novo arquivo foi gravado.")
            return
        self.mensagem("Gravando PDF…")
        self.status.repaint()
        try:
            self.saida=self.lote.salvar(pasta,rastreio)
            evento=self.dados.registrar("PDF gerado",tipo,vol,n,1,n)
            self.dados.sessoes[evento]=self.sessao
        except sqlite3.Error:
            self.dados.log("EL401")
            self.mensagem("EL401 • PDF salvo. Verifique a pasta antes de repetir. Histórico indisponível.",True)
            return
        except OSError:
            try:
                self.dados.registrar("Erro","Falha ao gravar",vol,n,1,n)
            except (sqlite3.Error,OSError):
                self.dados.falha_registro=True
            self.mensagem("EL202 • Confira o espaço e use pasta privada, sem links ou sincronização.",True)
            return
        self.caminho_visivel()
        self.abrir.setEnabled(True)
        s="PDF parcial salvo. Retidos e avulsos ficaram de fora." if self.lote.parcial else "PDF salvo. Imprima em tamanho real, 100%."
        if rastreio:
            s=f"Reimpressão salva • {len(self.lote.indices(rastreio))} pág. Nenhum envio à impressora."
        faltas=self.lote.totais[4] if not rastreio else sum(i.qtd for i in self.lote.validos[rastreio] if i.pecas is None)
        if faltas:
            s+=f"  * {faltas} un. sem composição confirmada."
        self.mensagem(s,self.lote.parcial or bool(faltas))

    def abrir_pdf(self):
        if not self.saida.is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.saida))):
            self.dados.log("EL206")
            self.mensagem("EL206 • Não foi possível abrir o arquivo. Verifique o leitor de PDF e o caminho.",True)

    def closeEvent(self,e):
        if self.trabalho:
            self.cancelar_importacao()
            self.mensagem("Cancelando a leitura. Feche novamente após a conclusão.",True)
            e.ignore()
        else:
            self.painel.parar()
            self.dados.log("EL005",acao=self.painel.titulos[self.painel.paginas.currentIndex()])
            self.atividade.encerrar()
            self.dados.terminar_sessao()
            e.accept()


def abrir(qt,dados,*,consultar_windows=False):
    identificar(qt)
    entrar,falha=entrada(dados)
    if not entrar:return None
    j=Janela(dados,consultar_windows=consultar_windows)
    if falha:j.mensagem("EL401 • Não foi possível salvar a preferência de abertura.",True)
    tela=qt.primaryScreen().availableGeometry()
    j.resize(min(1360,tela.width()-40),min(865,tela.height()-70))
    from marca import identidade_janela
    identidade_janela(j)
    j.show()
    return j


if __name__=="__main__":
    if sys.argv[1:2]==["--verificar"]:
        from verificar_v6 import executar
        sys.exit(executar())
    agrupar_windows()
    app=QApplication(sys.argv[:1])
    try:
        from perfil_v6 import oferecer
        dados=Dados()
        oferecer(dados)
        from leitura import OcrEngine
        try:tem_ocr=bool(OcrEngine.try_create_from_user_profile_languages())
        except (OSError,RuntimeError):tem_ocr=False
        if not tem_ocr:
            QMessageBox.warning(None,"Reconhecimento de texto","OCR indisponível para os idiomas deste perfil do Windows. Documentos que exigem reconhecimento podem ficar retidos. Confira os recursos de idioma do Windows.")
        janela=abrir(app,dados,consultar_windows=True)
        if janela is None:sys.exit(0)
    except (OSError,sqlite3.Error):
        QMessageBox.critical(None,"EtiqLoja","Use uma pasta local privada em Documentos ou AppData, sem links ou sincronização. Confira as permissões.")
        sys.exit(1)
    def inesperado(tipo,erro,rastro):
        janela.dados.log("EL999")
        janela.mensagem("EL999 • Falha inesperada. Pare a operação e confira a fila antes de repetir.",True)
    sys.excepthook=inesperado
    # O CMD normal pode receber PDFs locais arrastados. Nenhum argumento envia à fila.
    arquivos=[Path(s) for s in sys.argv[1:] if Path(s).suffix.lower()==".pdf" and Path(s).is_absolute()]
    if arquivos:
        QTimer.singleShot(0,janela,lambda:janela.incluir(arquivos))
    sys.exit(app.exec())
