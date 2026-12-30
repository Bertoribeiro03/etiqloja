"""Leitor offline. Nenhum parâmetro externo é interpretado como caminho ou URL."""
import re
from hashlib import sha256
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QKeySequence, QShortcut, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QHBoxLayout,
                               QLineEdit, QPlainTextEdit, QVBoxLayout)
from acervo import ACERVO
from central_windows import VERSAO
from visual import botao, texto

BASE = Path(__file__).resolve().parent
CONTATO = "etiqloja@gmail.com"
SECOES = tuple(ACERVO)[:3]


def ler(titulo):
    if titulo not in ACERVO:
        raise ValueError("Documento fora do acervo")
    nome, esperado, _ = ACERVO[titulo]
    raiz = BASE / "assets" / "juridico"
    if not (BASE/"assets").is_dir() and BASE.name=="app":raiz=BASE.parent/"licenses"/"juridico"
    alvo = raiz / nome
    # Rejeitar também junções de diretório, links em assets e nomes absolutos.
    if (not alvo.is_relative_to(raiz) or alvo.resolve(strict=True) != alvo
            or not alvo.is_file() or alvo.stat().st_nlink != 1 or alvo.stat().st_size > 512_000):
        raise ValueError("Recurso inválido")
    dados = alvo.read_bytes()
    if sha256(dados).hexdigest() != esperado:
        raise ValueError("Integridade divergente")
    return dados.decode("utf-8-sig")


class Leitor(QDialog):
    def __init__(self, pai, secao):
        super().__init__(pai)
        if secao not in SECOES:
            raise ValueError("Seção inválida")
        self.setWindowTitle("EtiqLoja  ·  " + secao)
        self.setMinimumSize(480, 398)
        area = self.screen().availableGeometry()
        self.resize(min(890, area.width()-44), min(720, area.height()-80))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(texto(secao, "titulo"))
        self.aviso = texto("EtiqLoja "+VERSAO, "nota")
        layout.addWidget(self.aviso)
        self.lista = QComboBox()
        self.lista.setAccessibleName("Documento, biblioteca ou texto GNU")
        self.lista.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.lista.addItems(tuple(ACERVO)[2:] if secao == SECOES[2] else [secao])
        self.lista.setVisible(self.lista.count() > 1)
        layout.addWidget(self.lista)
        self.detalhe = texto("", "nota")
        self.detalhe.setWordWrap(True)
        fonte = QHBoxLayout()
        fonte.addWidget(self.detalhe, 1)
        self.original = QCheckBox("Texto original")
        self.original.setToolTip("Mostrar as marcações do arquivo de referência.")
        self.original.toggled.connect(self.exibir)
        fonte.addWidget(self.original)
        layout.addLayout(fonte)
        linha = QHBoxLayout()
        self.busca = QLineEdit()
        self.busca.setPlaceholderText("Buscar neste texto  ·  Ctrl+F")
        self.busca.setAccessibleName("Buscar no texto aberto")
        self.busca.setClearButtonEnabled(True)
        linha.addWidget(self.busca, 1)
        self.proximo = botao("Próximo", self.buscar, dica="Próxima ocorrência (Enter ou F3)")
        linha.addWidget(self.proximo)
        layout.addLayout(linha)
        self.corpo = QPlainTextEdit()
        self.corpo.setReadOnly(True)
        self.corpo.setAcceptDrops(False)
        self.corpo.setTabChangesFocus(True)
        self.corpo.document().setDocumentMargin(13)
        layout.addWidget(self.corpo, 1)
        self.retorno = texto("", "nota")
        self.retorno.setWordWrap(True)
        layout.addWidget(self.retorno)
        rodape = QHBoxLayout()
        rodape.addWidget(texto(CONTATO, "normal"))
        self.copiar = botao("Copiar contato", self.copiar_contato)
        rodape.addWidget(self.copiar)
        rodape.addStretch()
        rodape.addWidget(botao("Voltar", self.reject, estilo="principal", dica="Voltar para Sobre (Esc)"))
        layout.addLayout(rodape)
        self.lista.currentTextChanged.connect(self.abrir)
        self.busca.returnPressed.connect(self.buscar)
        self.busca.textChanged.connect(self.reiniciar)
        QShortcut(QKeySequence.Find, self, activated=self.focar)
        QShortcut(QKeySequence("F3"), self, activated=self.buscar)
        self.abrir(secao)

    def focar(self):
        self.busca.setFocus(Qt.ShortcutFocusReason)
        self.busca.selectAll()

    def abrir(self, titulo):
        self.busca.clear()
        self.detalhe.setText(ACERVO[titulo][2])
        self.corpo.setAccessibleName(titulo)
        self.formatavel = titulo in SECOES
        self.original.setVisible(self.formatavel)
        self.original.setEnabled(False)
        self.conteudo = ""
        try:
            conteudo = ler(titulo)
        except (OSError, ValueError, RuntimeError):
            self.corpo.clear()
            self.retorno.setText("Texto indisponível. Recurso ausente, inválido ou alterado. Confira a cópia local.")
            self.busca.setEnabled(False)
            self.proximo.setEnabled(False)
            return
        self.busca.setEnabled(True)
        self.original.setEnabled(self.formatavel)
        self.conteudo = conteudo
        self.exibir()

    def exibir(self):
        # Apenas títulos e negrito dos documentos. Nenhuma interpretação de HTML ou links.
        self.busca.clear()
        self.corpo.setPlainText(self.conteudo)
        if self.formatavel and not self.original.isChecked():
            cursor = self.corpo.textCursor()
            cursor.beginEditBlock()
            for padrao, tamanho in ((r"^#{1,2} (.+)$", 12), (r"\*\*(.+?)\*\*", 0)):
                conteudo = self.corpo.toPlainText()
                estilo = QTextCharFormat()
                estilo.setFontWeight(QFont.DemiBold)
                if tamanho:
                    estilo.setFontPointSize(tamanho)
                for m in reversed(list(re.finditer(padrao, conteudo, re.MULTILINE))):
                    # As posições do Qt são medidas em unidades UTF-16.
                    a, b = (len(conteudo[:i].encode("utf-16-le")) // 2 for i in m.span())
                    cursor.setPosition(a)
                    cursor.setPosition(b, QTextCursor.KeepAnchor)
                    cursor.insertText(m.group(1), estilo)
            cursor.endEditBlock()
        self.reiniciar()

    def reiniciar(self):
        self.corpo.moveCursor(QTextCursor.Start)
        self.proximo.setEnabled(bool(self.busca.text().strip()))
        self.retorno.clear()

    def buscar(self):
        if not self.proximo.isEnabled():
            return
        termo = self.busca.text().strip()
        self.retorno.clear()
        if not self.corpo.find(termo):
            self.corpo.moveCursor(QTextCursor.Start)
            self.retorno.setText("Busca reiniciada no início do texto." if self.corpo.find(termo)
                                 else "Nenhuma ocorrência neste texto.")

    def copiar_contato(self):
        QApplication.clipboard().setText(CONTATO)
        self.retorno.setText("Contato copiado." if QApplication.clipboard().text() == CONTATO
                             else "Não foi possível copiar. Use o endereço abaixo.")


def mostrar(pai, secao):
    leitor = Leitor(pai, secao)
    leitor.exec()
    leitor.deleteLater()
