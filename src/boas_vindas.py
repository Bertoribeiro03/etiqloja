"""Entrada local. O painel operacional só é construído depois da escolha do usuário."""
import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter,QColor
from PySide6.QtWidgets import QCheckBox,QDialog,QFrame,QVBoxLayout,QWidget,QGraphicsDropShadowEffect
from central_windows import VERSAO
from marca import SLOGAN,DESCRICAO,imagem,icone_aplicativo
from tema import aplicar
from visual import botao,texto


class Jornada(QWidget):
    def __init__(self):
        super().__init__()
        self.arte=imagem("banner")
        self.setAccessibleName("EtiqLoja • da preparação do pedido à entrega")

    def paintEvent(self,evento):
        p=QPainter(self)
        if self.arte.isNull():
            p.setPen(self.palette().windowText().color())
            p.drawText(self.rect(),Qt.AlignCenter,"EtiqLoja")
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        alvo=self.arte.rect()
        alvo.setSize(alvo.size().scaled(self.size(),Qt.KeepAspectRatio))
        alvo.moveCenter(self.rect().center())
        p.drawPixmap(alvo,self.arte)


class BoasVindas(QDialog):
    def __init__(self,dados):
        super().__init__()
        self.dados=dados
        self.setWindowTitle("EtiqLoja "+VERSAO)
        self.setWindowIcon(icone_aplicativo())
        self.setObjectName("boasVindas")
        self.setMinimumSize(490,420)
        self.cartao=QFrame(self)
        self.cartao.setObjectName("cartaoMarca")
        sombra=QGraphicsDropShadowEffect(self.cartao)
        sombra.setBlurRadius(35)
        sombra.setOffset(0,7)
        sombra.setColor(QColor(6,49,57,36))
        self.cartao.setGraphicsEffect(sombra)
        layout=QVBoxLayout(self.cartao)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        self.jornada=Jornada()
        layout.addWidget(self.jornada,1)
        self.conteudo=QWidget()
        col=QVBoxLayout(self.conteudo)
        col.setContentsMargins(18,14,18,16)
        col.setSpacing(10)
        layout.addWidget(self.conteudo)
        self.titulo=texto(SLOGAN,"slogan")
        self.descricao=texto(DESCRICAO,"descricao")
        self.descricao.setAlignment(Qt.AlignCenter)
        self.descricao.setWordWrap(True)
        self.descricao.setMaximumWidth(560)
        self.iniciar=botao("Iniciar expedição",self.accept,"","iniciar")
        self.iniciar.setDefault(True)
        self.pular=QCheckBox("Não mostrar esta tela novamente")
        self.pular.setToolTip("Para voltar a exibir esta tela, use Configurações.")
        self.pular.setAccessibleDescription(self.pular.toolTip())
        for widget in (self.titulo,self.descricao,self.iniciar,self.pular):
            col.addWidget(widget,0,Qt.AlignHCenter)
        self.setTabOrder(self.iniciar,self.pular)
        self.iniciar.setFocus()
        aplicar(self,"escuro" if dados.obter("tema")=="escuro" else "claro")
        tela=self.screen().availableGeometry()
        self.resize(min(1090,tela.width()-40),min(795,tela.height()-60))
        self.falha=False

    def resizeEvent(self,event):
        super().resizeEvent(event)
        w,h=self.width(),self.height()
        # Reservar altura para o texto também quando a escala de fonte aumenta.
        largura=min(820,w-32)
        self.descricao.setFixedWidth(min(550,largura-44))
        self.descricao.setFixedHeight(self.descricao.heightForWidth(self.descricao.width())+4)
        conteudo=self.conteudo.sizeHint().height()
        altura=max(80,h-conteudo-36)
        if self.jornada.arte.isNull():
            arte=90
        else:
            proporcao=self.jornada.arte.width()/self.jornada.arte.height()
            largura=min(largura,max(min(530,largura),int(altura*proporcao)))
            self.descricao.setFixedWidth(min(550,largura-44))
            self.descricao.setFixedHeight(self.descricao.heightForWidth(self.descricao.width())+4)
            conteudo=self.conteudo.sizeHint().height()
            arte=min(h-conteudo-30,round(largura/proporcao))
        self.conteudo.setFixedHeight(conteudo)
        total=conteudo+arte
        self.cartao.setGeometry((w-largura)//2,(h-total)//2,largura,total)

    def accept(self):
        if not self.iniciar.isEnabled():return
        self.iniciar.setEnabled(False)
        if self.pular.isChecked():
            try:
                self.dados.definir("pular_boas_vindas",True)
                self.dados.log("EL007",acao="Perfil")
            except (OSError,sqlite3.Error):self.falha=True
        super().accept()


def entrada(dados):
    """Volta somente com a decisão de entrar. Fechar ou Esc cancela a abertura."""
    if dados.obter("pular_boas_vindas",False) is True:return True,False
    from marca import identidade_janela
    tela=BoasVindas(dados)
    identidade_janela(tela)
    return bool(tela.exec()),tela.falha

