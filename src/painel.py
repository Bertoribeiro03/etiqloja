"""Navegação local e apresentação de leituras independentes do spooler."""
from datetime import datetime
import platform
import sqlite3
import sys
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QMenu,
    QLineEdit,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QScrollArea,
    QPlainTextEdit,QStackedWidget,QMessageBox,QSizePolicy,QTabWidget)
from central_windows import VERSAO,AUSENTE,INCERTO,CONSULTAS,identidade
from diagnostico import CAB,CATALOGO,planilha
from historico import Historico,perguntar
from sonda import Sonda
from mdk_painel import Diagnostico
from dados import gravar
from visual import texto,caixa,botao,icone
from componentes import Inicio
from ajuda import Ajuda,Preferencias
from marca import logo
from PySide6.QtCore import QSize
from tema import aplicar,sinal
from PySide6.QtGui import QIcon


def aviso(s="",estilo="nota"):
    w=texto(s,estilo)
    w.setWordWrap(True)
    w.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return w


def leitura(nome):
    w=QPlainTextEdit()
    w.setReadOnly(True)
    w.setAccessibleName(nome)
    return w


class Logs(QWidget):
    def __init__(self,dados):
        super().__init__()
        self.dados=dados
        l=QVBoxLayout(self)
        l.setContentsMargins(18,18,18,18)
        l.addWidget(texto("Diagnóstico e logs","titulo"))
        l.addWidget(aviso("Registro privado por códigos. A seleção abaixo determina o conteúdo da cópia ou do CSV."))
        self.busca=QLineEdit()
        self.busca.setPlaceholderText("Buscar texto ou código, por exemplo EL101")
        self.busca.setAccessibleName("Pesquisar no diagnóstico")
        self.dia=QLineEdit()
        self.dia.setPlaceholderText("AAAA-MM-DD")
        self.dia.setAccessibleName("Data local no formato ano-mês-dia")
        self.dia.setMaximumWidth(130)
        self.nivel=QComboBox()
        self.nivel.addItems(["Todos os níveis","Informação","Aviso","Erro"])
        self.modulo=QComboBox()
        self.modulo.addItems(["Todos os módulos",*sorted({v[0] for v in CATALOGO.values()})])
        self.codigo=QComboBox()
        self.codigo.addItems(["Todos os códigos",*sorted(CATALOGO)])
        self.categoria=QComboBox()
        self.categoria.addItems(["Todas as categorias",*sorted({v[1] for v in CATALOGO.values()})])
        for lista in ([self.dia,self.nivel,self.modulo,self.codigo,self.categoria,None],[self.busca,botao("Atualizar",self.atualizar,"list")]):
            f=QHBoxLayout()
            for w in lista:
                f.addStretch() if w is None else f.addWidget(w)
            l.addLayout(f)
        self.tabela=QTableWidget(0,11)
        self.tabela.setHorizontalHeaderLabels(["Hora local","Código","Nível","Categoria","Ação","Resultado","Decisão","Origem","Vezes","Módulo","Versão"])
        self.tabela.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tabela.verticalHeader().hide()
        self.tabela.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabela.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabela.setAlternatingRowColors(True)
        self.tabela.setShowGrid(False)
        self.tabela.currentCellChanged.connect(self.descrever)
        l.addWidget(self.tabela,1)
        self.detalhe=aviso("","rotulo")
        l.addWidget(self.detalhe)
        self.status=aviso()
        l.addWidget(self.status)
        b=QHBoxLayout()
        self.tabela.cellDoubleClicked.connect(self.ficha)
        b.addWidget(botao("Ver detalhes",self.ficha,"help","leve"))
        b.addWidget(botao("Copiar código",self.copiar_codigo,"copy"))
        b.addWidget(botao("Copiar evento",self.copiar,"file"))
        b.addWidget(botao("Conferir e exportar CSV…",self.exportar,"save","principal"))
        b.addStretch()
        l.addLayout(b)
        self.linhas=[]
        self.todos=[]
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.filtrar)
        for w in (self.dia,self.busca):
            w.textChanged.connect(lambda:self.timer.start(140))
        for w in (self.nivel,self.modulo,self.codigo,self.categoria):
            w.setAccessibleName(w.currentText())
            w.currentIndexChanged.connect(self.filtrar)

    def atualizar(self):
        try:
            self.todos=self.dados.diagnosticos()
        except (sqlite3.Error,OSError):
            self.dados.falha_registro=True
            self.todos=[]
        self.filtrar()

    def filtrar(self):
        self.timer.stop()
        self.linhas=[r for r in self.todos if r[0].startswith(self.dia.text().strip())
            and all(not w.currentIndex() or w.currentText()==r[j]
                    for w,j in ((self.nivel,3),(self.modulo,1),(self.codigo,6),(self.categoria,2)))
            and self.busca.text().casefold() in " ".join(r).casefold()]
        self.tabela.setUpdatesEnabled(False)
        self.tabela.setRowCount(0)
        self.tabela.setRowCount(len(self.linhas))
        for i,r in enumerate(self.linhas):
            for j,k in enumerate((0,6,3,2,9,4,10,11,12,1,5)):
                self.tabela.setItem(i,j,QTableWidgetItem(r[k]))
        self.tabela.setUpdatesEnabled(True)
        self.status.setText(f"{len(self.linhas)} evento(s) • até 5.000 registros • retenção em Configurações"+
                           (" • EL401 • Há registros indisponíveis." if self.dados.falha_registro else ""))
        if self.linhas:
            self.tabela.setCurrentCell(0,0)
        self.descrever()

    def descrever(self):
        i=self.tabela.currentRow()
        if 0<=i<len(self.linhas):
            r=self.linhas[i]
            info=f"   /   {r[12]} ocorrência(s)   {r[14]}   {r[15]}" if r[12]!="1" else ""
            if r[6]=="EL008": info+=f"   /   {r[13]} removidos"
            self.detalhe.setText(f"{r[6]}  ·  {r[2]}  ·  {r[4]}  ·  {r[7] or 'sem referência'}{info}\n{r[8]}")
        else:
            self.detalhe.setText("Nenhum evento selecionado.")

    def ficha(self,*args):
        i=self.tabela.currentRow()
        if 0<=i<len(self.linhas):
            self.window().painel.abrir_ajuda(self.linhas[i][6])

    def copiar_codigo(self):
        i=self.tabela.currentRow()
        if 0<=i<len(self.linhas):QApplication.clipboard().setText(self.linhas[i][6])

    def copiar(self):
        i=self.tabela.currentRow()
        if 0<=i<len(self.linhas):
            QApplication.clipboard().setText(planilha([self.linhas[i]]))
            self.status.setText("Diagnóstico do evento copiado para a área de transferência.")

    def exportar(self):
        self.filtrar()
        if not self.linhas:
            return
        from PySide6.QtWidgets import QDialog
        d=QDialog(self)
        d.setWindowTitle("Conferir diagnóstico antes de salvar")
        d.resize(810,430)
        v=QVBoxLayout(d)
        area=leitura("Conteúdo completo do CSV")
        csv=planilha(self.linhas)
        area.setPlainText(csv)
        v.addWidget(area)
        f=QHBoxLayout()
        f.addWidget(botao("Cancelar",d.reject))
        f.addWidget(botao("Salvar estes eventos localmente",d.accept,"save","principal"))
        v.addLayout(f)
        if d.exec():
            try:
                arq=gravar(self.dados.base/"Diagnostico","Eventos",csv.encode("utf-8-sig"),"csv")
                self.dados.log("EL204")
                self.status.setText("Salvo em Diagnostico • "+arq.name)
            except OSError:
                self.status.setText("EL202 • Verifique o acesso à pasta de diagnóstico.")
                self.dados.log("EL202")


def par(valores):
    return " × ".join(f"{n:.2f}".rstrip("0").rstrip(".") for n in valores) if valores else AUSENTE


def resumir(r,perfil,escolha=""):
    area=r.get("area",{})
    imp=r.get("perfil",{})
    pref=r.get("preferencias",{})
    papeis=imp.get("papeis",[])
    papel=next((p[1] for p in papeis if p[0]==pref.get("paper")),AUSENTE)
    orient={1:"Retrato",2:"Paisagem"}.get(pref.get("orient"),AUSENTE)
    duplex={1:"Só frente",2:"Duplex longo",3:"Duplex curto"}.get(pref.get("duplex"),AUSENTE)
    escala=f"{pref['scale']}%" if pref.get("scale") else AUSENTE
    papel_mm=area.get("mm")
    b=area.get("bordas")
    util=par((papel_mm[0]-b[0]-b[2],papel_mm[1]-b[1]-b[3])) if papel_mm and b else AUSENTE
    disp=(f"Papel  {papel}    •    {par(papel_mm)} mm    •    {orient}\n"
          f"Resolução efetiva  {par(area.get('dpi'))} dpi    •    Escala  {escala}\n"
          f"Área imprimível  {util} mm    •    Origem  {par(area.get('deslocamento'))} px\n"
          f"Margens E / S / D / I em mm    {' / '.join(f'{x:.2f}' for x in b) if b else AUSENTE}\n"
          f"Duplex  {duplex}    •    Cópias  {pref.get('copies',AUSENTE)}")
    papel_local=perfil.get("papel",(100,150))
    paisagem=perfil.get("paisagem",False)
    orient_local="Paisagem" if paisagem else "Retrato"
    local=(f"{par(papel_local)} mm    •    {orient_local}    •    "+
           ("Ajuste proporcional" if perfil.get("ajustar") else "100%")+
           f"    •    margem {perfil.get('margem',2.5):g} mm\n"+
           ("Perfil salvo" if perfil else "Padrão sugerido")+"    •    "+(par(perfil["dpi"])+" dpi" if perfil.get("dpi") else "Resolução do driver")+
           ("    •    Duplex" if perfil.get('duplex',1)>1 else "    •    Só frente"))
    if escolha:
        local+="\nÚltima prévia nesta sessão    "+escolha
    alertas=[]
    if r.get("bloqueada"):
        alertas.append("Fila bloqueada pelo estado reportado.")
    if imp.get("virtual"):
        alertas.append("Fila virtual. Use Exportar PDF.")
    if papel_mm and any(abs(x-y)>.35 for x,y in zip(papel_mm,papel_local[::-1] if paisagem else papel_local)):
        alertas.append("Papel ou orientação diferentes. Confira risco de corte.")
    if pref.get("scale") not in (None,0,100) or pref.get("orient") not in (None,0,2 if paisagem else 1):
        alertas.append("Escala ou orientação do Windows diferente do perfil.")
    if b and max(b)>perfil.get("margem",2.5):
        alertas.append("Borda do driver maior que a margem local. Verifique a área útil.")
    if not area or not imp:
        alertas.append("Dados incompletos. A compatibilidade ainda não foi verificada.")
    return disp,local," ".join(alertas) or "Sem divergência detectada nos dados disponíveis. Valide a seleção na prévia."


def capacidades(r):
    p=r.get("perfil",{})
    d={0:"Não",1:"Sim"}.get(r.get("duplex"),AUSENTE)
    return "\n".join([f"Fabricante reportado pelo driver    {r['fabricante']}",
        f"Driver    {r['driver']}    •    versão {r['versao']}",f"Porta    {r['porta']}    •    Conexão    {r['conexao']}",
        f"Duplex reportado    {d}    •    No rolo, use só frente.",
        "Resoluções em dpi    "+(", ".join(map(par,p.get("resolucoes",[]))) or AUSENTE),
        "Origens    "+(", ".join(x[1] for x in p.get("bandejas",[])) or AUSENTE),
        "", "Papéis disponíveis segundo o driver",
        *([f"{x[1]}    ·    {par(x[2:])} mm" for x in p.get("papeis",[])] or [AUSENTE])])


class Painel:
    titulos=("Etiquetas","Impressão","Monitoramento","Histórico","Diagnóstico e logs","Início","Central de ajuda","Configurações")
    def __init__(self,j,layout,expedicao,topo,automatico):
        self.j=j
        self.db=j.dados
        self.nome=""
        self.filas=[]
        self.atual={}
        self.escolhas={}
        self.hora=None
        self.erro_anterior=None
        self.sonda=Sonda(j)
        self.sonda.resposta.connect(self.receber)
        self.timer=QTimer(j)
        self.timer.setInterval(20000)
        self.timer.timeout.connect(self.atualizar)
        self.validade=QTimer(j)
        self.validade.setInterval(10000)
        self.validade.timeout.connect(self.verificar_idade)
        self.validade.start()
        self.tema=j.tema
        self.recolhido=bool(self.db.obter("recolhido",False))
        self.offline=texto("Operação local","chip")
        direita=QHBoxLayout()
        self.acoes=QWidget()
        self.acoes.setLayout(direita)
        direita.setContentsMargins(0,0,0,0)
        direita.addStretch()
        direita.addWidget(self.offline)
        self.luz=botao("",lambda:self.tematizar("escuro" if self.tema=="claro" else "claro"),
                       "moon" if self.tema=="claro" else "sun","mini","Alternar tema")
        self.avatar=botao("Perfil local",self.menu,"perfil","cab","Preferências e informações locais")
        direita.addWidget(self.luz)
        direita.addWidget(self.avatar)
        faixa=QHBoxLayout()
        faixa.setSpacing(0)
        layout.addLayout(faixa,1)
        self.lateral,col=caixa("lateral",False,9,5)
        col.setContentsMargins(9,15,9,12)
        topo_nav=QHBoxLayout()
        self.logo=botao("",self.compactar,"","logoOficial","Compactar ou expandir o menu lateral")
        self.logo.setAccessibleName("EtiqLoja • Compactar ou expandir o menu")
        arte=logo(94)
        if arte.isNull():self.logo.setText("EL")
        else:self.logo.setIcon(QIcon(arte))
        topo_nav.addStretch()
        topo_nav.addWidget(self.logo)
        topo_nav.addStretch()
        col.addLayout(topo_nav)
        col.addSpacing(10)
        self.grupos=[]
        self.botoes=[None]*8
        for i,ic in [(5,"home"),(0,"tag"),(1,"printer"),(2,"activity"),(3,"clock"),(4,"list"),(6,"help"),(7,"config")]:
            if i in (5,4):
                if i==4:col.addSpacing(9)
                grupo=texto("  OPERAÇÃO" if i==5 else "  SISTEMA","grupo")
                self.grupos.append(grupo)
                col.addWidget(grupo)
            b=botao(self.titulos[i],lambda i=i:self.ir(i),ic,"nav",self.titulos[i])
            b.setCheckable(True)
            self.botoes[i]=b
            col.addWidget(b)
        col.addStretch()
        self.rodape=aviso("  EtiqLoja "+VERSAO,"grupo")
        col.addWidget(self.rodape)
        faixa.addWidget(self.lateral)
        centro,v=caixa("base",False,0,0)
        faixa.addWidget(centro,1)
        v.addWidget(j.topo)
        self.paginas=QStackedWidget()
        v.addWidget(self.paginas,1)
        self.paginas.addWidget(expedicao)
        self.beta=Diagnostico(self,automatico)
        self.grade_topo=topo
        self.formato_topo=None
        self.lateral.setFixedWidth(62 if j.width()<1140 or self.recolhido else 207)
        self.ajustar_topo(j.width())
        self.seletores=[]
        self.fontes=[]
        for i,nome in enumerate(("Configurações de impressão","Monitoramento")):
            scroll=QScrollArea()
            scroll.setWidgetResizable(True)
            page,l=caixa("corpo",False,20,12)
            scroll.setWidget(page)
            self.paginas.addWidget(scroll)
            l.addWidget(texto(nome,"titulo"))
            acao=QHBoxLayout()
            cb=QComboBox()
            cb.setAccessibleName("Impressora do Windows")
            cb.setMinimumHeight(35)
            cb.setMinimumContentsLength(18)
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.currentIndexChanged.connect(lambda _,cb=cb:self.trocar(cb.currentData()))
            self.seletores.append(cb)
            acao.addWidget(cb,1)
            acao.addWidget(botao("Atualizar",self.atualizar,"refresh","leve"))
            l.addLayout(acao)
            fonte=aviso("Aguardando consulta local.")
            self.fontes.append(fonte)
            l.addWidget(fonte)
            if i==0:
                pain,b=caixa("painel",False,16,9)
                b.addWidget(texto("Configuração atual do Windows","rotulo"))
                self.windows=aviso("—","normal")
                b.addWidget(self.windows)
                l.addWidget(pain)
                pain,b=caixa("painel",False,16,9)
                b.addWidget(texto("EtiqLoja  /  perfil e compatibilidade","rotulo"))
                self.local=aviso("—","normal")
                self.alerta=aviso("","alerta")
                b.addWidget(self.local)
                b.addWidget(self.alerta)
                self.configurar=botao("Ajustar perfil e conferir prévia…",self.configurar_perfil,"printer","leve")
                b.addWidget(self.configurar,0,Qt.AlignLeft)
                l.addWidget(pain)
                h=QHBoxLayout()
                self.acao_imprimir=botao("Preparar impressão e PDF",j.impressao,"printer","principal")
                h.addWidget(self.acao_imprimir)
                h.addWidget(botao("Calibrar",j.calibracao,"fit"))
                h.addWidget(botao("Reimpressão",lambda:self.ir(3),"clock"))
                h.addStretch()
                l.addLayout(h)
                l.addWidget(texto("Capacidades e identificação do driver","rotulo"))
                self.detalhes=leitura("Capacidades do driver e papéis suportados")
                self.detalhes.setMinimumHeight(136)
                l.addWidget(self.detalhes,1)
            else:
                pain,b=caixa("painel",False,16,8)
                b.addWidget(texto("Sinais informados pelo Windows","rotulo"))
                self.fila=aviso("—","titulo")
                b.addWidget(self.fila)
                b.addWidget(aviso("Os sinais dependem do equipamento e do driver. Uma fila vazia não comprova a saída do papel."))
                l.addWidget(pain)
                l.addWidget(self.beta.monitor)
                l.addWidget(texto("Trabalhos do EtiqLoja nesta fila","titulo"))
                self.trabalhos=leitura("Andamento dos envios próprios")
                l.addWidget(self.trabalhos,1)
                l.addWidget(aviso(INCERTO,"alerta"))
                l.addWidget(aviso("Em caso de atolamento ou falta de papel, confira os trabalhos pendentes no Windows e as folhas prontas. O aplicativo nunca reenvia automaticamente."))
                l.addWidget(botao("Conferir papel ou selecionar reimpressão",lambda:self.ir(3),"check","leve"),0,Qt.AlignLeft)
        self.hist=Historico(j,True)
        self.logs=Logs(self.db)
        for w in (self.hist,self.logs):
            sc=QScrollArea()
            sc.setWidgetResizable(True)
            w.setMinimumSize(735,432)
            sc.setWidget(w)
            self.paginas.addWidget(sc)
        self.inicio=Inicio(j)
        self.beta.mudou.connect(self.proteger)
        self.ajuda=Ajuda()
        self.preferencias=Preferencias(self)
        for w in (self.inicio,self.ajuda,self.preferencias):
            self.paginas.addWidget(w)
        self.ir(5)
        if automatico:
            self.atualizar()

    def proteger(self):
        bloqueio=bool(self.beta.bloqueio())
        for b in (self.j.preparar,self.j.unico,self.acao_imprimir,self.inicio.imprimir_btn,self.inicio.passos[2],self.hist.repetir):
            b.suspender(bloqueio)

    def ajustar_topo(self,w):
        # O cabeçalho começa depois da barra lateral. Compensar esse espaço
        # à direita mantém o cartão no eixo central da janela inteira.
        lateral=self.lateral.width()
        g=self.grade_topo
        titulo=self.j.secao
        titulo.setStyleSheet("font-size:16px" if w<930 else "font-size:19px" if w<1250 else "")
        esquerda=max(titulo.fontMetrics().horizontalAdvance(s) for s in (*self.titulos,"Central de expedição"))+8
        borda=max(esquerda,self.acoes.sizeHint().width()-lateral)
        compacto=w<2*(lateral+borda)+530
        formato=(compacto,lateral,borda)
        if formato==self.formato_topo:return
        self.formato_topo=formato
        cartoes=(self.j.privado,self.beta.indicador)
        for item in (titulo,self.acoes,*cartoes):g.removeWidget(item)
        g.setColumnMinimumWidth(0,0 if compacto else borda)
        g.setColumnMinimumWidth(2,0 if compacto else borda+lateral)
        g.setColumnMinimumWidth(3,lateral-8 if compacto else 0)
        g.setColumnStretch(1,1)
        g.addWidget(titulo,0,0,1,2 if compacto else 1)
        g.addWidget(self.acoes,0,2,1,2 if compacto else 1)
        for cartao in cartoes:
            if compacto:g.addWidget(cartao,1,0,1,3)
            else:g.addWidget(cartao,0,1)
            cartao.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)

    def ajustar(self,w):
        estreito=w<1140 or self.recolhido
        self.lateral.setFixedWidth(62 if estreito else 207)
        for ctrl in [self.rodape,*self.grupos]:
            ctrl.setVisible(not estreito)
        for b,s in zip(self.botoes,self.titulos):
            b.setText("" if estreito else "  "+s)
        self.offline.setVisible(w>=1040 and (estreito or w>=1230))
        self.avatar.setText("Perfil local" if w>=930 else "")
        self.avatar.setIconSize(QSize(21,21))
        for b,s in [(self.j.abrir,"Abrir PDF"),(self.j.salvar,"Salvar cópia"),(self.j.escolher,"Pasta de saída"),
                    (self.j.hist,"Histórico"),(self.j.calibrar,"Calibrar")]:
            b.setText(s if w>850 else "")
            b.setToolTip(b.accessibleName())
        self.ajustar_topo(w)
        self.beta.desenhar()
        lado=40 if estreito else 66 if self.j.height()<680 else 92
        self.logo.setFixedSize(lado+4,lado+4)
        self.logo.setIconSize(QSize(lado,lado))
        if self.j.height()<655:self.rodape.hide()

    def compactar(self):
        self.recolhido=not self.recolhido
        self.ajustar(self.j.width())
        try:
            self.db.definir("recolhido",self.recolhido)
            self.db.log("EL007")
        except (OSError,sqlite3.Error):
            self.j.mensagem("EL401 • Preferência disponível somente nesta sessão.",True)

    def tematizar(self,nome):
        self.tema=nome
        self.luz.setProperty("desenho","sun" if nome=="escuro" else "moon")
        aplicar(self.j,nome)
        self.preferencias.tema.blockSignals(True)
        self.preferencias.tema.setCurrentIndex(int(nome=="escuro"))
        self.preferencias.tema.blockSignals(False)
        try:
            self.db.definir("tema",nome)
            self.db.log("EL007")
        except (sqlite3.Error,OSError):
            self.j.mensagem("EL401 • Tema aplicado somente nesta sessão.",True)

    def abrir_ajuda(self,codigo):
        self.ir(6)
        self.ajuda.abrir(codigo)

    def menu(self):
        m=QMenu(self.j)
        m.addAction("Preferências locais",lambda:self.ir(7))
        m.addAction("Informações do sistema",lambda:QMessageBox.information(self.j,"Sistema local",
            f"Windows {sys.getwindowsversion().major} • compilação {sys.getwindowsversion().build}\nPython {platform.python_version()} • {platform.machine()}\nModo local, sem conta."))
        m.addAction("Sobre o EtiqLoja  ·  "+VERSAO,self.sobre)
        m.exec(self.avatar.mapToGlobal(self.avatar.rect().bottomLeft()))
        m.deleteLater()

    def sobre(self):
        self.ir(7)
        QTimer.singleShot(0,self.preferencias,lambda:self.preferencias.ensureWidgetVisible(self.preferencias.sobre,0,8))

    def ir(self,i):
        self.paginas.setCurrentIndex(i)
        self.j.secao.setText("Central de expedição" if i==5 else self.titulos[i])
        self.j.topo.setVisible(True)
        if i==0:self.j.timer.start(75)
        if i==5:
            self.inicio.metricas()
            self.inicio.visor.ir(self.j.indice)
        if i==7:
            self.preferencias.dias.setValue(self.db.obter("dias",30))
            if self.beta.canal is not None:
                self.atualizar()
        if hasattr(self,"anterior") and self.anterior!=i:
            self.db.log("EL005",acao=self.titulos[self.anterior])
        self.anterior=i
        self.db.log("EL004",acao=self.titulos[i])
        for j,b in enumerate(self.botoes):
            b.setChecked(j==i)
        if i==3:
            self.hist.atualizar()
        if i==4:
            self.logs.atualizar()
        if i in (1,2):
            self.beta.desenhar()
            self.atualizar()
            self.timer.start()
        else:
            self.timer.stop()

    def configurar_perfil(self):
        if self.j.trabalho:
            self.alerta.setText("Aguarde o processamento do lote.")
            return
        self.j.impressao(perfil=True)

    def trocar(self,nome):
        if nome and nome!=self.nome:
            self.nome=nome
            self.atual={}
            self.hora=None
            self.erro_anterior=None
            self.limpar("Consultando a fila selecionada…")
            self.atualizar()

    def limpar(self,msg):
        self.beta.receber({})
        self.beta.desenhar()
        self.inicio.metricas()
        from html import escape
        self.j.privado.setToolTip("<qt>"+escape(self.nome+" • "+msg)+"</qt>")
        for f in self.fontes:
            f.setText(msg)
        for w in (self.fila,self.windows,self.local,self.trabalhos,self.detalhes,self.alerta):
            w.clear()
        self.fila.setText("Estado desconhecido")

    def atualizar(self):
        if self.beta.pendente or self.beta.barreira and not self.beta.envio:
            return
        try:
            ids=self.db.pendentes()
        except (OSError,sqlite3.Error):
            self.db.falha_registro=True
            ids={}
        self.sonda.iniciar({"nome":self.nome,"ids":ids,"identificar_mdk":self.beta.canal is not None})

    def verificar_idade(self):
        if not self.atual.get("erro") and self.hora and (datetime.now().astimezone()-self.hora).total_seconds()>45:
            self.beta.desenhar()
            for f in self.fontes:
                f.setText(f"Dados desatualizados • última leitura {self.hora:%H:%M:%S} • atualize antes de usar.")

    def receber(self,r):
        if "filas" in r:
            self.filas=r["filas"]
        self.nome=r.get("nome") or self.nome
        self.inicio.metricas()
        for cb in self.seletores:
            cb.blockSignals(True)
            cb.clear()
            for nome in self.filas:
                cb.addItem(nome+("   •   padrão" if nome==r.get("padrao") else ""),nome)
            cb.setCurrentIndex(cb.findData(self.nome))
            cb.blockSignals(False)
        anterior=self.atual
        self.atual=r
        if r.get("erro") or not r.get("nome"):
            codigo=r.get("erro","EL304")
            if self.erro_anterior!=codigo:
                self.db.log(codigo)
            self.erro_anterior=codigo
            ultima=f" • última leitura válida {self.hora:%H:%M:%S}" if self.hora else ""
            self.limpar(f"{codigo} • {CONSULTAS[codigo]} • tentativa {datetime.now():%H:%M:%S}"+ultima)
            return
        self.hora=datetime.fromisoformat(r["hora"])
        self.beta.receber(r)
        self.erro_anterior=None
        if r["bloqueada"] and anterior.get("flags")!=r["flags"]:
            self.db.log("EL305")
        elif anterior.get("bloqueada") and not r["bloqueada"]:
            self.db.log("EL306")
        try:
            self.db.observar(self.nome,r["trabalhos"])
            detalhes=self.db.detalhes()
            eventos=self.db.listar()
            perfil=self.db.obter("perfil/"+self.nome,{})
        except (OSError,sqlite3.Error):
            self.db.falha_registro=True
            detalhes,eventos,perfil={},[],{}
        self.beta.desenhar()
        for i,f in enumerate(self.fontes):
            fonte="GetPrinter / GetJob" if i else "GetPrinter / DEVMODE / DeviceCapabilities / GetDeviceCaps"
            f.setText(f"Windows  ·  {fonte}  ·  {self.hora:%d/%m %H:%M:%S}  ·  atualização a cada 20 s")
        disp,local,alertas=resumir(r,perfil,self.escolhas.get(self.nome,""))
        self.windows.setText(disp)
        self.local.setText(local)
        self.alerta.setText(alertas)
        sinal(self.alerta,"sucesso" if alertas.startswith("Sem divergência") else "alerta")
        self.detalhes.setPlainText(capacidades(r))
        self.fila.setText(r["estado"]+f"    •    {r['quantidade']} trabalho(s) na fila do Windows")
        confirmados={e[9] for e in eventos if e[9]}
        linhas=[]
        for evento,d in detalhes.items():
            if d["fila"]!=identidade(self.nome) or not d["job"]:
                continue
            contagem=f"{d['paginas']}/{d['total']} pág. reportadas" if d["total"] else "Progresso não informado"
            papel="Papel conferido pelo usuário" if evento in confirmados else INCERTO
            linhas.append(f"Evento {evento}    •    ID {d['job']}    •    {d['situacao']}    •    {d['atualizacao']}\n{contagem}    •    {papel}")
        self.trabalhos.setPlainText("\n\n".join(linhas) or "Nenhum trabalho correlacionado disponível nesta fila.")

    def parar(self):
        self.beta.parar()
        self.timer.stop()
        self.validade.stop()
        self.sonda.parar()
