from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QSpinBox,QCheckBox,
                               QComboBox,QLineEdit,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QAbstractItemView)
from visual import texto,botao
from dados import COLUNAS,ESTADOS
from central_windows import INCERTO
import sqlite3


class Historico(QDialog):
    def __init__(self,pai,embutido=False):
        super().__init__(pai)
        self.dados=pai.dados
        self.janela=pai
        if embutido:
            self.setWindowFlags(Qt.Widget)
        self.embutido=embutido
        self.setWindowTitle("EtiqLoja • Histórico e diagnóstico")
        self.resize(1010,560)
        l=QVBoxLayout(self)
        l.setContentsMargins(18,18,18,18)
        l.addWidget(texto("Histórico local","titulo"))
        aviso=texto("A fila do Windows não comprova que o papel saiu. Selecione um envio e confirme apenas depois de conferir a impressão.","nota")
        aviso.setWordWrap(True)
        l.addWidget(aviso)
        filtros=QHBoxLayout()
        self.filtro=QComboBox()
        self.filtro.addItems(("Todos os estados",*ESTADOS))
        self.filtro.setAccessibleName("Filtrar por estado do histórico")
        self.busca=QLineEdit()
        self.busca.setPlaceholderText("Buscar por data, evento, estado ou versão")
        self.busca.setAccessibleName("Buscar no histórico")
        filtros.addWidget(self.filtro)
        filtros.addWidget(self.busca,1)
        filtros.addWidget(botao("Atualizar",self.atualizar,"list"))
        l.addLayout(filtros)
        self.tabela=QTableWidget(0,14)
        self.tabela.setHorizontalHeaderLabels((*COLUNAS,"Impressora","Envio","Versão","ID Windows","Último estado","Papel"))
        self.tabela.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tabela.verticalHeader().hide()
        self.tabela.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabela.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabela.setAlternatingRowColors(True)
        self.tabela.setEditTriggers(QAbstractItemView.NoEditTriggers)
        l.addWidget(self.tabela)
        self.filtro.currentIndexChanged.connect(self.atualizar)
        self.busca.textChanged.connect(self.atualizar)
        linha=QHBoxLayout()
        self.dias=QSpinBox()
        self.dias.setRange(1,365)
        self.dias.setValue(self.dados.obter("dias",30))
        self.dias.setSuffix(" dias")
        self.dias.setAccessibleName("Guardar eventos")
        self.dias.setMinimumWidth(95)
        self.autorizar=QCheckBox("Guardar nome da fila")
        self.autorizar.setToolTip("Somente em novos eventos. Desmarcado, usa-se um identificador local da fila.")
        self.autorizar.setChecked(self.dados.obter("nome_fila",False))
        linha.addWidget(texto("Logs técnicos por"))
        linha.addWidget(self.dias)
        linha.addWidget(self.autorizar)
        linha.addStretch()
        linha.addWidget(botao("Salvar preferências",self.aplicar))
        l.addLayout(linha)
        a=QHBoxLayout()
        a.addWidget(botao("Papel conferido",self.confirmar,"check","principal"))
        a.addWidget(botao("Exportar CSV",self.exportar,"save"))
        a.addWidget(botao("Limpar",self.limpar,"clear",dica="Limpar histórico e logs"))
        a.addStretch()
        if embutido:
            self.repetir=botao("Reimprimir…",self.reimprimir,"open","leve")
            a.addWidget(self.repetir)
        else:
            a.addWidget(botao("Fechar",self.accept))
        l.addLayout(a)
        self.status=texto("O relatório CSV exclui impressora, documentos, rastreios e caminhos privados.","nota")
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.status.setWordWrap(True)
        l.addWidget(self.status)
        self.atualizar()

    def atualizar(self):
        try:
            eventos=self.dados.listar(True)
            detalhes=self.dados.detalhes()
        except (OSError,sqlite3.Error):
            self.status.setText("EL401 • Histórico indisponível. Verifique a pasta de dados.")
            return
        self.linhas=[]
        self.tabela.clearSelection()
        confirmados={r[9] for r in eventos if r[2]==ESTADOS[-1]}
        for r in eventos:
            if self.filtro.currentIndex() and self.filtro.currentText()!=r[2]:
                continue
            d=detalhes.get(r[0],{})
            papel=("Conferido pelo usuário" if r[0] in confirmados or r[2]==ESTADOS[-1]
                else INCERTO if r[2]==ESTADOS[1] or d.get("job") else "—")
            ident=r[8] or ("Fila "+d["fila"][:8] if d.get("fila") else None)
            item=(*r[:8],ident,r[9],d.get("versao"),d.get("job"),d.get("situacao"),papel)
            if self.busca.text().casefold() in " ".join(str(s or "") for s in item).casefold():
                self.linhas.append(item)
        self.tabela.setRowCount(len(self.linhas))
        for i,r in enumerate(self.linhas):
            for j,v in enumerate(r):
                self.tabela.setItem(i,j,QTableWidgetItem(str(v if v is not None else "—")))

    def reimprimir(self):
        i=self.tabela.currentRow()
        if i<0 or self.dados.sessoes.get(self.linhas[i][0]) !=self.janela.sessao:
            self.status.setText("Reimporte os PDFs originais e selecione o volume em Impressão e PDF. O histórico não guarda pedidos.")
            return
        if perguntar(self,"Confira a fila do Windows e as folhas já produzidas. Abrir a seleção manual, sem repetir o lote?"):
            self.dados.log("EL203")
            self.janela.impressao(repetir=True)

    def aplicar(self):
        if self.dias.value()<self.dados.obter("dias",30) and not perguntar(self,"Reduzir a retenção remove apenas os logs técnicos vencidos. Continuar?"):
            return
        try:
            self.dados.definir("dias",self.dias.value())
            self.dados.definir("nome_fila",self.autorizar.isChecked())
        except (OSError,sqlite3.Error):
            self.status.setText("EL401 • Não foi possível salvar as preferências.")
            return
        self.dados.expirar()
        self.dados.log("EL007")
        self.atualizar()
        self.status.setText("Preferências salvas. Retenção apenas de logs técnicos.")

    def confirmar(self):
        i=self.tabela.currentRow()
        if i<0 or self.linhas[i][2]!=ESTADOS[1]:
            self.status.setText("Selecione uma linha com o estado Enviado à fila.")
            return
        if perguntar(self,"Você verificou a saída física das páginas deste envio?"):
            r=self.linhas[i]
            try:
                self.dados.registrar(ESTADOS[-1],"Confirmação manual",*r[3:7],ref=r[0])
                self.atualizar()
                self.status.setText("Conferência manual registrada separadamente do estado da fila.")
            except (OSError,sqlite3.Error):
                self.status.setText("EL401 • Confirmação não registrada.")
            except ValueError as e:
                self.status.setText(str(e))

    def limpar(self):
        if perguntar(self,"Excluir manualmente o histórico e os logs? As decisões de autorização permanecem. Os PDFs, perfis e diagnósticos exportados serão mantidos."):
            try:
                self.dados.limpar()
                self.dados.log("EL403")
            except (OSError,sqlite3.Error):
                self.status.setText("EL401 • Falha ao limpar o histórico.")
                return
            self.atualizar()

    def exportar(self):
        if not perguntar(self,"Exportar o histórico local completo em CSV? Inclui data, estado, contagens e motivo. Não inclui impressora ou pedidos."):
            return
        try:
            self.status.setText("Relatório anonimizado salvo em "+str(self.dados.relatorio()))
        except (OSError,sqlite3.Error):
            self.status.setText("Erro de gravação. Confira a pasta de dados.")


def perguntar(pai,msg,acao="Confirmar"):
    d=QMessageBox(pai)
    d.setWindowTitle("EtiqLoja • Conferência")
    d.setTextFormat(Qt.PlainText)
    d.setText(msg)
    aceitar=d.addButton(acao,QMessageBox.AcceptRole)
    voltar=d.addButton("Voltar",QMessageBox.RejectRole)
    d.setDefaultButton(voltar)
    d.setEscapeButton(voltar)
    d.exec()
    return d.clickedButton()==aceitar
