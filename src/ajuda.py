"""Central local sem HTML externo. Uma ficha por código da aplicação."""
import platform
import sys
import sqlite3
import unicodedata
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QButtonGroup,QCheckBox
from marca import logo,SLOGAN,DESCRICAO
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLineEdit,QComboBox,QListWidget,
    QScrollArea,QDialog,QSplitter,QSpinBox)
from catalogo import CATALOGO,EXTERNOS,ficha
from central_windows import VERSAO
from visual import texto,botao,caixa,icone
from tema import sinal,paleta

AVATARES={"perfil":"Padrão","gato":"Gato","coelho":"Coelho","urso":"Urso"}


def normal(s):
    return "".join(x for x in unicodedata.normalize("NFD",s.casefold()) if not unicodedata.combining(x))


def rotulo(s,nome="nota"):
    b=texto(s,nome)
    b.setWordWrap(True)
    b.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return b


class Ajuda(QWidget):
    def __init__(self):
        super().__init__()
        l=QVBoxLayout(self)
        l.setContentsMargins(18,12,18,18)
        l.addWidget(rotulo("Pesquise pelo código ou descreva o problema. O catálogo inclui situações previstas e não indica que ocorreram."))
        h=QHBoxLayout()
        self.busca=QLineEdit()
        self.busca.setPlaceholderText("Pesquisar por palavra ou código")
        self.busca.setAccessibleName("Buscar orientação")
        self.categoria=QComboBox()
        self.categoria.addItems(["Todas as categorias",*sorted({v[1] for v in CATALOGO.values()} | {v[0] for v in EXTERNOS.values()})])
        self.categoria.setAccessibleName("Categoria da ajuda")
        h.addWidget(self.busca,1)
        h.addWidget(self.categoria)
        l.addLayout(h)
        sp=QSplitter()
        l.addWidget(sp,1)
        self.lista=QListWidget()
        self.lista.setAccessibleName("Códigos do catálogo")
        self.lista.setWordWrap(True)
        self.lista.setSpacing(5)
        sp.addWidget(self.lista)
        area=QScrollArea()
        area.setWidgetResizable(True)
        box,v=caixa("painel",False,18,11)
        area.setWidget(box)
        self.titulo=rotulo("","titulo")
        self.nivel=rotulo("")
        self.corpo=rotulo("","normal")
        v.addWidget(self.titulo)
        v.addWidget(self.nivel)
        v.addWidget(self.corpo)
        v.addStretch()
        self.copiar=botao("Copiar código",lambda:QApplication.clipboard().setText(self.codigo),"copy")
        v.addWidget(self.copiar)
        sp.addWidget(area)
        sp.setSizes([330,620])
        self.lista.currentRowChanged.connect(self.mostrar)
        self.busca.textChanged.connect(self.filtrar)
        self.categoria.currentIndexChanged.connect(self.filtrar)
        self.filtrar()

    def filtrar(self):
        chave=normal(self.busca.text().strip())
        self.lista.clear()
        self.ids=[k for k in sorted((*CATALOGO,*EXTERNOS)) if (not self.categoria.currentIndex() or ficha(k)["categoria"]==self.categoria.currentText())
                and chave in normal(" ".join(ficha(k).values()))]
        for k in self.ids:
            self.lista.addItem(k+"   "+ficha(k)["titulo"])
        self.lista.setCurrentRow(0)
        self.mostrar(self.lista.currentRow())

    def mostrar(self,i):
        self.copiar.setEnabled(i>=0)
        if i<0:
            self.titulo.setText("Nenhuma ficha encontrada")
            self.nivel.clear()
            self.corpo.clear()
            return
        self.codigo=self.ids[i]
        f=ficha(self.codigo)
        self.titulo.setText(self.codigo+"   "+f["titulo"])
        self.nivel.setText(f["rotulo"]+"    /    "+f["modulo"]+"    /    "+f["categoria"])
        sinal(self.nivel,"erro" if "Bloqueio" in f["rotulo"] else {"Erro":"erro","Aviso":"alerta"}.get(f["nivel"],"rotulo"))
        self.corpo.setText("\n\n".join(label+"\n"+f[campo] for label,campo in [
            ("Quando aparece","condicao"),("Impacto","impacto"),("Possibilidades a verificar","causas"),
            ("Próximo passo","passos"),("Como conferir","verificar"),("Suporte","suporte")] if campo in f))

    def abrir(self,k):
        self.categoria.setCurrentIndex(0)
        self.busca.setText(ficha(k)["codigo"])


def detalhes(pai,codigo):
    d=QDialog(pai)
    d.setWindowTitle("EtiqLoja   /   Central de ajuda")
    l=QVBoxLayout(d)
    a=Ajuda()
    a.abrir(codigo)
    l.addWidget(a)
    l.addWidget(botao("Voltar à revisão",d.reject))
    d.resize(860,550)
    d.exec()


class Preferencias(QScrollArea):
    def __init__(self,painel):
        super().__init__()
        self.p=painel
        self.setWidgetResizable(True)
        w,l=caixa("corpo",False,18,15)
        self.setWidget(w)
        box,b=caixa("painel",False,18,12)
        l.addWidget(box)
        b.addWidget(texto("Aparência e navegação","titulo"))
        self.tema=QComboBox()
        self.tema.setAccessibleName("Tema da interface")
        self.tema.addItems(["Tema claro","Tema escuro"])
        self.tema.setCurrentIndex(int(painel.tema=="escuro"))
        self.tema.currentIndexChanged.connect(lambda i:painel.tematizar(("claro","escuro")[i]))
        b.addWidget(self.tema)
        self.pular=QCheckBox("Não mostrar a tela de boas-vindas ao abrir")
        self.pular.setChecked(painel.db.obter("pular_boas_vindas",False) is True)
        self.pular.setToolTip("Desmarque para rever a apresentação na próxima abertura.")
        self.pular.toggled.connect(self.alterar_abertura)
        b.addWidget(self.pular)
        b.addWidget(texto("Avatar do perfil local","rotulo"))
        self.avatares=QButtonGroup(self)
        self.opcoes={}
        linha=QHBoxLayout()
        b.addLayout(linha)
        for chave,nome in AVATARES.items():
            bot=botao(nome,lambda k=chave:self.selecionar(k),chave,"avatar",
                      "Restaurar avatar padrão" if chave=="perfil" else "Usar o avatar "+nome)
            bot.setIconSize(QSize(22,22))
            bot.setCheckable(True)
            self.avatares.addButton(bot)
            self.opcoes[chave]=bot
            linha.addWidget(bot)
        linha.addStretch()
        self.retorno=rotulo("")
        self.retorno.hide()
        b.addWidget(self.retorno)
        salvo=painel.db.obter("avatar","perfil")
        self.exibir_avatar(salvo if isinstance(salvo,str) and salvo in AVATARES else "perfil")
        b.addWidget(rotulo("Ctrl+O  Importar     /     Ctrl+P  Preparar impressão     /     Ctrl+S  Salvar cópia     /     F1  Ajuda"))
        box,b=caixa("painel",False,18,12)
        l.addWidget(box)
        l.insertWidget(1,painel.beta.config)
        b.addWidget(texto("Armazenamento privado","titulo"))
        b.addWidget(rotulo("Eventos técnicos expiram conforme o prazo abaixo, com limite de 5.000 registros. O histórico de impressões e as decisões de autorização ficam separados."))
        linha=QHBoxLayout()
        self.dias=QSpinBox()
        self.dias.setRange(1,365)
        self.dias.setSuffix(" dias")
        self.dias.setAccessibleName("Retenção dos registros técnicos")
        linha.addWidget(texto("Retenção técnica"))
        linha.addWidget(self.dias)
        linha.addWidget(botao("Salvar prazo",self.salvar,"save","leve"))
        linha.addStretch()
        b.addLayout(linha)
        self.status=rotulo("")
        b.addWidget(self.status)
        b.addWidget(rotulo("Pasta local dos dados\n"+str(painel.db.base)+"\nEventos e auditoria em Historico / eventos_v3.sqlite. Exportações em Diagnostico."))
        box,b=caixa("painel",False,18,12)
        l.addWidget(box)
        self.sobre=box
        topo=QHBoxLayout()
        topo.setSpacing(17)
        b.addLayout(topo)
        oficial=logo(96)
        if not oficial.isNull():
            simbolo=texto()
            simbolo.setAccessibleName("Logo oficial EtiqLoja")
            simbolo.setPixmap(oficial)
            topo.addWidget(simbolo)
        detalhe=QVBoxLayout()
        topo.addLayout(detalhe,1)
        detalhe.addWidget(texto("Sobre o EtiqLoja","titulo"))
        self.versao=rotulo("EtiqLoja "+VERSAO,"rotulo")
        detalhe.addWidget(self.versao)
        self.slogan=rotulo(SLOGAN,"destaque")
        detalhe.addWidget(self.slogan)
        self.descricao=rotulo(DESCRICAO,"normal")
        detalhe.addWidget(self.descricao)
        b.addWidget(rotulo(f"Windows · compilação {sys.getwindowsversion().build}   /   Python {platform.python_version()}   /   {platform.machine()}\nProcessamento local de etiquetas. Sem conta ou telemetria."))
        from juridico import SECOES, mostrar

        documentos = QHBoxLayout()
        b.addLayout(documentos)
        for secao in SECOES:
            documentos.addWidget(botao(secao, lambda titulo=secao: mostrar(self, titulo)))
        import versoes
        versoes.montar(self,b)
        
        l.addStretch()

    def persistir(self,chave,valor):
        try:
            self.p.db.definir(chave,valor)
        except (OSError,sqlite3.Error):
            self.p.db.log("EL401")
            sinal(self.retorno,"erro")
            self.retorno.setText("EL401 • Preferência não salva. Verifique o acesso ao perfil local.")
            self.retorno.show()
            return False
        if self.p.db.log("EL007",acao="Perfil"):
            self.retorno.hide()
        else:
            sinal(self.retorno,"alerta")
            self.retorno.setText("EL401 • Preferência salva, mas o registro técnico falhou.")
            self.retorno.show()
        return True

    def alterar_abertura(self,pular):
        if not self.persistir("pular_boas_vindas",pular):
            self.pular.blockSignals(True)
            self.pular.setChecked(not pular)
            self.pular.blockSignals(False)

    def exibir_avatar(self,chave):
        self.atual=chave
        self.opcoes[chave].setChecked(True)
        for k,b in self.opcoes.items():
            b.setText(AVATARES[k]+("  ✓" if k==chave else ""))
            b.setAccessibleName(AVATARES[k]+(" selecionado" if k==chave else ""))
        perfil=self.p.avatar
        perfil.setProperty("desenho",chave)
        perfil.setIcon(QIcon(icone(chave,paleta()["accent"],23)))
        perfil.setAccessibleName("Perfil local • Avatar "+AVATARES[chave])
        perfil.setToolTip("Perfil local, preferências e versão • Avatar "+AVATARES[chave])

    def selecionar(self,chave):
        if chave!=self.atual and self.persistir("avatar",chave):self.exibir_avatar(chave)
        else:self.exibir_avatar(self.atual)

    def salvar(self):
        h=self.p.hist
        h.dias.setValue(self.dias.value())
        h.aplicar()
        self.dias.setValue(self.p.db.obter("dias",30))
        self.status.setText(h.status.text())
