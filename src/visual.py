"""Identidade visual local, sem webfonts ou recursos remotos."""
from PySide6.QtCore import Qt, QSize, QByteArray
from PySide6.QtGui import QIcon,QPainter,QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame,QLabel,QPushButton,QHBoxLayout,QVBoxLayout

DESENHOS={
    "perfil":"M12 3a4 4 0 1 1 0 8 4 4 0 1 1 0-8 M4 21v-2a7 6 0 0 1 16 0v2z",
    "printer":"M6 7V3h12v4 M6 17H2V8h20v9h-4 M6 14h12v7H6z M17 11h1",
    "clock":"M12 3a9 9 0 1 1-9 9 M3 4v6h6 M12 7v5l3 2",
    "activity":"M2 12h4l3-9 5 18 3-9h5",
    "refresh":"M20 8A9 9 0 1 0 21 15 M20 3v6h-6",
    "box": "M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5",
    "check":"M4 12l5 5L20 6",
    "warn":"M12 3L2 21h20z M12 9v5 M12 17v.2",
    "list":"M8 5h13M8 12h13M8 19h13M3 5h.3M3 12h.3M3 19h.3",
    "pieces":"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "upload":"M12 16V3 M7 8l5-5 5 5 M3 15v5h18v-5",
    "clear":"M3 6h18 M9 6V3h6v3 M5 6l1 15h12l1-15 M10 10v7M14 10v7",
    "left":"M15 5l-7 7 7 7","right":"M9 5l7 7-7 7",
    "minus":"M5 12h14","plus":"M5 12h14M12 5v14",
    "fit":"M3 9V3h6M15 3h6v6M3 15v6h6M15 21h6v-6",
    "file":"M6 2h8l5 5v15H5V2z M14 2v6h5 M9 13h6M9 17h6",
    "open":"M14 3h7v7 M21 3L11 13 M10 5H4v15h15v-6",
    "save":"M12 3v13 M7 11l5 5 5-5 M3 16v5h18v-5",
    "lock":"M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3 M12 14v3",
    "folder":"M2 6V4h8l3 3h9v13H2z M2 10h20",
    "close":"M6 6l12 12 M6 18L18 6",
    "view":"M2 12Q12 -3 22 12Q12 27 2 12 M15 12a3 3 0 1 1 -6 0a3 3 0 1 1 6 0",
}


def icone(nome,cor="#31455F",n=20):
    svg = f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="{DESENHOS[nome]}" stroke="{cor}" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pix=QPixmap(n*2,n*2)
    pix.fill(Qt.transparent)
    painter=QPainter(pix)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    pix.setDevicePixelRatio(2)
    return pix


def texto(s="",estilo=""):
    t=QLabel(s)
    t.setTextFormat(Qt.PlainText)
    t.setObjectName(estilo)
    return t


class Botao(QPushButton):
    """Preserva a disponibilidade definida pelo fluxo mesmo sob bloqueio temporário."""
    permitido = True
    suspenso = False

    def setEnabled(self, valor):
        self.permitido = bool(valor)
        super().setEnabled(self.permitido and not self.suspenso)

    def suspender(self, suspenso):
        self.suspenso = bool(suspenso)
        super().setEnabled(self.permitido and not self.suspenso)


class CartaoImpressora(Botao):
    """Um só alvo de teclado, com colunas independentes para fila, leitura e hora."""
    def __init__(self, acao):
        super().__init__()
        self.setAutoDefault(False)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(acao)
        self.setObjectName("privado")
        self.setIcon(QIcon(termica()))
        self.setIconSize(QSize(34,34))
        self.dados=("Sem impressora","Estado indisponível","","")

    def exibir(self,nome,estado,hora,aviso):
        self.dados=nome,estado,hora,aviso
        self.setText(" · ".join(filter(None,self.dados)).replace("&","&&"))
        self.update()

    def colunas(self):
        nome,estado,hora,aviso=self.dados
        fm=self.fontMetrics()
        medir=fm.horizontalAdvance
        ic=34 if self.width()>=480 else 28
        margem=min(26,max(10,self.width()//42))
        gap=min(28,max(10,self.width()//38))
        direita=self.width()-margem
        x=margem+ic+8
        fim=direita-(medir(hora)+gap if hora else 0)
        util=fim-x-gap
        if medir(estado)>util-max(88,min(120,medir(nome))):
            estado=estado.replace(" • indisponível","").replace("Tampa fechada observada","Fechada observada")
            if medir(estado)>util-114:
                estado=estado.replace("Fechada observada","Tampa fechada").replace("Tampa aberta indicada","Tampa aberta")
        nome=fm.elidedText(nome,Qt.ElideRight,max(min(114,medir(nome)),util-medir(estado)))
        inicio=x+medir(nome)+gap
        estado=fm.elidedText(estado,Qt.ElideRight,max(1,fim-inicio))
        return ic,margem,x,inicio,fim,direita,nome,estado,hora,aviso

    def paintEvent(self,event):
        from PySide6.QtWidgets import QStyleOptionButton,QStyle
        from PySide6.QtGui import QPalette
        opt=QStyleOptionButton()
        self.initStyleOption(opt)
        opt.text=""
        opt.icon=QIcon()
        p=QPainter(self)
        self.style().drawControl(QStyle.CE_PushButton,opt,p,self)
        p.setPen(opt.palette.color(QPalette.ButtonText))
        ic,m,x,a,b,r,nome,estado,hora,aviso=self.colunas()
        linha=self.fontMetrics().height()
        h=self.height()-(linha if aviso else 0)
        self.icon().paint(p,m,(h-ic)//2,ic,ic)
        p.drawText(x,0,a-x,h,Qt.AlignVCenter|Qt.AlignLeft,nome)
        p.drawText(a,0,b-a,h,Qt.AlignCenter,estado)
        if hora:p.drawText(b,0,r-b,h,Qt.AlignVCenter|Qt.AlignRight,hora)
        if aviso:p.drawText(0,h-4,self.width(),linha,Qt.AlignCenter,aviso)
        p.end()


def termica():
    svg="""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
    <defs>
    <linearGradient id="t" x1="0" y1="0" x2="0" y2="1">
      <stop stop-color="#f2f8fc"/><stop offset="1" stop-color="#91a9bc"/>
    </linearGradient>
    <linearGradient id="f" x1="0" y1="0" x2="0" y2="1">
      <stop stop-color="#456177"/><stop offset="1" stop-color="#132b40"/>
    </linearGradient></defs>
    <path d="M4 18L9 7Q10 4 14 4H34Q38 4 39 7L44 18V34H4Z" fill="url(#t)" stroke="#597083"/>
    <path d="M14 7H34L36 13H12Z" fill="#436178"/><path d="M16 9H32" stroke="#b5ddea"/>
    <rect x="3" y="16" width="42" height="21" rx="5" fill="url(#f)" stroke="#91aaba"/>
    <rect x="8" y="24" width="32" height="6" rx="2" fill="#071825"/>
    <circle cx="38" cy="20.5" r="1.8" fill="#6ce0d7"/>
    <path d="M13 27H35L37 44H11Z" fill="white" stroke="#90a5b4"/>
    <path stroke="#213749" stroke-width="2" d="M16 31v7m5-7v7m3-7v7m7-7v7"/>
    <path stroke="#213749" d="M18.5 31v7m9-7v7m1.5-7v7M16 40h16"/>
    </svg>"""
    pix=QPixmap(102,102)
    pix.fill(Qt.transparent)
    painter=QPainter(pix)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    pix.setDevicePixelRatio(3)
    return pix


def botao(s,acao,desenho="",estilo="",dica=""):
    b=Botao(s)
    b.setObjectName(estilo)
    b.setProperty("desenho",desenho)
    b.setAutoDefault(False)
    b.clicked.connect(lambda checked=False:acao())
    b.setCursor(Qt.PointingHandCursor)
    b.setAccessibleName(dica or s)
    if dica:
        b.setToolTip(dica)
    if desenho:
        cor=tinta(estilo)
        b.setIcon(QIcon(icone(desenho,cor)))
        b.setIconSize(QSize(17,17))
    if not s:
        b.setFixedSize(32,32)
    return b


def caixa(nome="",horizontal=False,margem=12,gap=8):
    w=QFrame()
    w.setObjectName(nome)
    lay=(QHBoxLayout if horizontal else QVBoxLayout)(w)
    lay.setContentsMargins(margem,margem,margem,margem)
    lay.setSpacing(gap)
    return w,lay


def card(nome,desenho,cor,fundo):
    c,l=caixa("painel",True,13,11)
    i=texto()
    i.setStyleSheet(f"background:{fundo};border-radius:12px")
    i.setPixmap(icone(desenho,cor,22))
    i.setAlignment(Qt.AlignCenter)
    i.setFixedSize(42,42)
    l.addWidget(i)
    coluna=QVBoxLayout()
    coluna.setSpacing(0)
    v=texto("0","numero")
    titulo=texto(nome,"rotulo")
    coluna.addWidget(titulo)
    coluna.addWidget(v)
    l.addLayout(coluna,1)
    return c,v,titulo,i




def tinta(tipo):
    from tema import tinta as t
    return t(tipo)

CSS=""
