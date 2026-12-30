"""Paleta local e traços originais do EtiqLoja, sem fontes ou imagens externas."""
from PySide6.QtWidgets import QPushButton, QApplication
from PySide6.QtGui import QIcon, QPalette, QColor
from visual import DESENHOS,icone

DESENHOS.update({
 # Avatares originais, separados dos recursos da marca.
 "gato":"M4 10L4 3l5 4a14 14 0 0 1 6 0l5-4v7c4 15-20 15-16 0Z M8 12v1m8-1v1m-5 3 1 1 1-1M2 15l3 1m14 0 3-1",
 "coelho":"M7 11C2 1 8-3 10 9l4 0C16-3 22 1 17 11c7 12-17 12-10 0Z M9 14v1m6-1v1m-4 2 1 1 1-1",
 "urso":"M4 10C-2 6 5 0 9 6a11 11 0 0 1 6 0c4-6 11 0 5 4 5 16-21 16-16 0Z M9 12v.4m6-.4v.4M9 17a3 2.5 0 1 1 6 0 3 2.5 0 1 1-6 0Z M11 15h2",
 "home":"M3 11L12 3l9 8M5 10v11h5v-7h4v7h5V10",
 "tag":"M3 3h9l9 9-9 9-9-9z M7 7h1v1H7z",
 "help":"M12 21a9 9 0 1 0 0-18 9 9 0 1 0 0 18 M9 9a3 3 0 1 1 4 3q-1 0-1 2M12 17v.2",
 "menu":"M3 5h18v14H3z M9 5v14",
 "config":"M3 7h5M12 7h9M3 17h10M17 17h4M8 4h4v6H8zM13 14h4v6h-4z",
 "moon":"M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12z",
 "sun":"M17 12a5 5 0 1 0-10 0 5 5 0 1 0 10 0M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1 1M18 18l1 1M5 19l1-1M18 6l1-1",
 "circle":"M12 22a10 10 0 1 0 0-20 10 10 0 1 0 0 20M7 12l3 3 7-7",
 "offline":"M3 3l18 18M6 7Q4 8 2 10M10 6q7-1 12 4M6 14q3-3 6-3M10 18l2-1 2 1M12 21v.1",
 "copy":"M8 8h12v13H8z M4 16V3h11",
 "search":"M17 10a7 7 0 1 0-14 0 7 7 0 1 0 14 0 M15 15l6 6",
 "layers":"M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
})
CLARO=dict(bg="#f2f5f9",panel="#ffffff",sub="#f6f8fb",line="#d7e0eb",ink="#1b2b43",muted="#50637a",
 accent="#305b87",soft="#e7eff9",nav="#132538",active="#305779",focus="#1474c2",selected="#075e56",
 good="#096248",goodbg="#e4f5ee",warn="#80510b",warnbg="#fff3d9",bad="#a52a36",badbg="#ffe9ea",paper="#e2e9f1")
ESCURO=dict(bg="#101923",panel="#1b2938",sub="#152230",line="#394d62",ink="#eef5ff",muted="#b4c5d9",
 accent="#a1cfff",soft="#263f58",nav="#0b1521",active="#345b82",focus="#85c6ff",selected="#265e82",
 good="#8ae3bf",goodbg="#163e38",warn="#ffcf76",warnbg="#47371f",bad="#ffb1b8",badbg="#502932",paper="#101b29")


def paleta():
    app=QApplication.instance()
    return ESCURO if app and app.property("tema")=="escuro" else CLARO


def tinta(tipo):
    return "#ffffff" if tipo in ("nav","principal","marca") else paleta()["accent"]


def estilo(p):
    # Chaves curtas evitam tratar nomes ou valores de documentos como CSS.
    marca=("#10252b","#173b42","#eaf7f5","#c4e4e2","#14B8A6","#08292e","#49d4c2","#0f9f92") if p is ESCURO else (
        "#EAF7F5","#ffffff","#0B4A55","#385b5c","#0B4A55","#ffffff","#106471","#073943")
    css="""
    QWidget {font-family:'Segoe UI'; font-size:13px;color:@ink;}
    QMainWindow,QDialog,#base,#corpo,#pagina,QStackedWidget,QScrollArea>QWidget>QWidget#corpo {background:@bg;}
    QDialog#composicao,QDialog#composicao QLabel,QMessageBox,QMessageBox QLabel {background:@panel;color:@ink;}
    QLabel,QCheckBox,QGroupBox {background:transparent;}
    #lateral {background:@nav;}
    #marca {font-size:21px;color:white;font-weight:700;}
    #grupo {font-size:11px;color:#adc1d9;letter-spacing:1px;font-weight:700;}
    #secao {font-size:23px;font-weight:700;}
    #topo {background:@bg;}
    #barra {background:@panel;border-top:1px solid @line;}
    #titulo {font-size:16px;font-weight:700;}
    #numero {font-size:25px;font-weight:700;}
    #rotulo,#pasta,#nota,#vazio {color:@muted;}
    #rotulo {font-weight:600;}
    #painel,#bloco {background:@panel;border-radius:13px;border:1px solid @line;}
    #drop {background:@soft;border:1px dashed @accent;border-radius:11px;}
    #dropTitulo {color:@accent;font-size:14px;font-weight:700;}
    #privado,#chip {color:@muted;background:@panel;border:1px solid @line;padding:6px 9px;border-radius:8px;font-weight:600;}
    #status {color:@good;font-weight:600;}
    #alerta,#erro,#sucesso {padding:7px;border-radius:7px;font-weight:600;}
    #alerta {color:@warn;background:@warnbg;}
    #erro {color:@bad;background:@badbg;}
    #sucesso {color:@good;background:@goodbg;}
    QPushButton {background:@panel;border:1px solid @line;border-radius:8px;padding:7px 11px;font-weight:600;}
    QPushButton:hover,QPushButton#leve:hover,#bloco:hover {background:@soft;border-color:@accent;}
    QPushButton:pressed {background:@line;}
    QPushButton#principal {background:#305b87;color:white;border-color:#305b87;padding:8px 14px;}
    QPushButton#principal:hover {background:#22466b;}
    QPushButton#principal:pressed {background:#192f4b;}
    QPushButton#leve {background:@soft;color:@accent;}
    QPushButton#mini {padding:2px;}
    QPushButton#nav {text-align:left;color:#dfebf7;border:1px solid transparent;background:transparent;padding:10px 8px;}
    QPushButton#nav:hover {background:#213e59;}
    QPushButton#nav:checked {background:@active;color:white;}
    QPushButton#mini:checked,QPushButton#passo:checked {color:@accent;background:@soft;border:1px solid @accent;}
    QPushButton:disabled,QPushButton#principal:disabled,QPushButton#leve:disabled {color:@muted;background:@sub;border-color:@line;}
    QTableView,QListView {background:@panel;alternate-background-color:@sub;selection-color:@ink;selection-background-color:@soft;border:1px solid @line;border-radius:8px;gridline-color:@line;}
    QTableWidget::item {padding:4px 6px;}
    QTableWidget::item:hover {background:@soft;}
    QHeaderView::section,QTableCornerButton::section {background:@sub;color:@muted;border:0;border-bottom:1px solid @line;font-weight:600;padding:7px;}
    QTabWidget::pane {border:0;}
    QTabBar::tab {color:@muted;border-bottom:2px solid transparent;padding:8px 7px;font-weight:600;}
    QTabBar::tab:selected {color:@accent;border-bottom-color:@accent;}
    QTabBar::tab:hover {background:@soft;}
    QScrollArea {border:0;background:transparent;}
    #viewport {background:@paper;border-radius:10px;border:1px solid @line;}
    QScrollBar:vertical {width:12px;background:@sub;}
    QScrollBar:horizontal {height:12px;background:@sub;}
    QScrollBar::handle {background:@muted;border:3px solid @sub;border-radius:5px;min-width:22px;min-height:22px;}
    QScrollBar::add-line,QScrollBar::sub-line {width:0;height:0;}
    QProgressBar {background:@line;border:0;max-height:6px;border-radius:3px;}
    QProgressBar::chunk {background:@accent;border-radius:3px;}
    QMenu,QComboBox,QPlainTextEdit,QTextBrowser,QLineEdit,QSpinBox,QDoubleSpinBox {background:@panel;color:@ink;border:1px solid @line;border-radius:7px;padding:6px;selection-background-color:@selected;selection-color:white;}
    QComboBox {padding-right:16px;}
    QComboBox QAbstractItemView {color:@ink;background-color:@panel;selection-background-color:@selected;selection-color:#ffffff;}
    QComboBox QAbstractItemView::item:selected {background:@selected;color:white;}
    QMenu::item {padding:9px 15px;}
    QMenu::item:selected {background:@selected;color:white;}
    QCheckBox {spacing:6px;padding:4px;border:1px solid transparent;}
    QCheckBox::indicator {width:15px;height:15px;border:1px solid @muted;border-radius:4px;background:@panel;}
    QCheckBox::indicator:checked {background:#246484;border:2px solid @accent;image:url(etiq:conferido.svg);}
    QCheckBox:checked {font-weight:600;color:@accent;background:@soft;border-radius:6px;}
    QToolTip {padding:6px;color:white;background:#172940;border:1px solid #65809c;}
    QPushButton:focus,QPushButton#nav:focus,QPushButton#principal:focus,QLineEdit:focus,QSpinBox:focus,QCheckBox:focus,QDoubleSpinBox:focus,QTableView:focus,QComboBox:focus,QTabBar::tab:focus {border:2px solid @focus;}
    """
    css+="""
    QDialog#boasVindas {background:@fundoMarca;}
    #cartaoMarca {background:@papelMarca;border-bottom-left-radius:18px;border-bottom-right-radius:18px;}
    #slogan {font-size:27px;font-weight:700;color:@tituloMarca;}
    #destaque {font-size:16px;font-weight:600;color:@tituloMarca;}
    #descricao {font-size:15px;color:@textoMarca;}
    QPushButton#iniciar {font-size:16px;font-weight:600;border-radius:10px;padding:11px 32px;
                         color:@letraMarca;background:@botaoMarca;border:2px solid transparent;}
    QPushButton#iniciar:hover {background:@sobreMarca;}
    QPushButton#iniciar:pressed {background:@pressionadoMarca;}
    QPushButton#iniciar:focus {border-color:@focoMarca;}
    QPushButton#iniciar:focus:!pressed {text-decoration:underline;}
    QPushButton#logoOficial {padding:0;background:transparent;border:2px solid transparent;}
    QPushButton#logoOficial:hover {border-color:#14B8A6;}
    QPushButton#logoOficial:pressed {border-color:#C69B73;}
    QPushButton#logoOficial:focus,QPushButton#nav:focus {border:2px solid #6de7d8;}
    QPushButton#avatar:checked {background:@soft;color:@accent;border:1px solid @accent;}
    QPushButton#avatar:hover,QPushButton#passo:hover,QPushButton#mini:hover {border-color:@accent;}
    QPushButton#avatar:focus,QPushButton#mini:focus,QPushButton#passo:focus,#drop:focus,#bloco:focus {border:2px solid @focus;}
    QPushButton#nav:checked:hover {background:#366787;}
    QPushButton#nav:pressed,QPushButton#nav:checked:pressed {background:#0b4a55;}
    #drop:hover {border:1px solid @accent;}
    QPushButton#mini:pressed,QPushButton#passo:pressed,#drop:pressed,#bloco:pressed,
    QPushButton#avatar:pressed,QPushButton#leve:pressed {background:@line;}
    QPushButton#passo:disabled,QPushButton#mini:disabled,#drop:disabled,
    QCheckBox:disabled,QRadioButton:disabled,QLineEdit:disabled,QSpinBox:disabled,
    QDoubleSpinBox:disabled,QComboBox:disabled,QTabBar::tab:disabled,QMenu::item:disabled
        {color:@muted;background:@sub;border-color:@line;}
    QLineEdit:enabled:hover,QSpinBox:enabled:hover,QDoubleSpinBox:enabled:hover,
    QComboBox:enabled:hover,QPlainTextEdit:enabled:hover {border-color:@accent;}
    QComboBox:on {background:@soft;border-color:@accent;}
    QComboBox::drop-down:hover {background:@soft;}
    QSpinBox::up-button:hover,QSpinBox::down-button:hover,QDoubleSpinBox::up-button:hover,
    QDoubleSpinBox::down-button:hover,QMenu::item:pressed {background:@line;color:@ink;}
    QTabBar::tab:pressed,QListView::item:pressed,QTableView::item:pressed {background:@line;color:@ink;}
    QTabBar::tab:selected {font-weight:700;}
    QListView::item:hover:!selected,QTableView::item:hover:!selected {background:@soft;}
    QTableView::item:selected,QListWidget::item:selected {color:white;background:@selected;}
    QListView:focus,QPlainTextEdit:focus,QRadioButton:focus {border:2px solid @focus;}
    QCheckBox:enabled:hover,QRadioButton:enabled:hover {background:@soft;border-color:@accent;border-radius:6px;}
    QCheckBox:enabled:pressed,QRadioButton:enabled:pressed {background:@line;}
    QCheckBox::indicator:disabled {border-color:@line;}
    QScrollBar::handle:hover {background:@accent;}
    QScrollBar::handle:pressed {background:@ink;}
    """
    css=css.replace("@focoMarca","#b2fff5" if p is ESCURO else "#14b8a6")
    for nome,cor in zip(("fundo","papel","titulo","texto","botao","letra","sobre","pressionado"),marca):
        css=css.replace("@"+nome+"Marca",cor)
    for nome,cor in sorted(p.items(),key=lambda x:-len(x[0])):
        css=css.replace("@"+nome,cor)
    return css


def aplicar(janela,tema):
    from interacao import preparar_dicas
    preparar_dicas()
    app=QApplication.instance()
    from PySide6.QtCore import QDir
    from pathlib import Path
    QDir.setSearchPaths("etiq",[str(Path(__file__).resolve().parent)])
    app.setProperty("tema",tema)
    p=paleta()
    pal=app.style().standardPalette()
    for role,n in [(QPalette.Window,"panel"),(QPalette.WindowText,"ink"),(QPalette.Text,"ink"),
                   (QPalette.ButtonText,"ink"),(QPalette.Base,"panel"),(QPalette.Button,"panel"),
                   (QPalette.PlaceholderText,"muted"),(QPalette.Highlight,"selected"),(QPalette.HighlightedText,None)]:
        pal.setColor(role,QColor(p[n] if n else "#ffffff"))
    app.setPalette(pal)
    janela.setStyleSheet(estilo(p))
    for b in janela.findChildren(QPushButton):
        desenho=b.property("desenho")
        if desenho:
            b.setIcon(QIcon(icone(desenho,tinta(b.objectName()))))


def sinal(w,nome):
    w.setObjectName(nome)
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()
