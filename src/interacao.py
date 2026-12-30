"""Feedback imediato e dicas locais, sem emitir comandos ou ler texto de campos."""
from PySide6.QtCore import QObject,QEvent,Qt,QPoint
from PySide6.QtWidgets import (QAbstractButton,QApplication,QComboBox,QTabBar,QToolTip,
                               QAbstractItemView,QAbstractSpinBox,QLineEdit)


class Interacao(QObject):
    def eventFilter(self,w,e):
        t=e.type()
        if t not in (QEvent.Show,QEvent.EnabledChange,QEvent.FocusIn,QEvent.FocusOut):return False
        if not isinstance(w,(QAbstractButton,QTabBar,QComboBox,QLineEdit,QAbstractSpinBox,QAbstractItemView)):
            return False
        if t in (QEvent.Show,QEvent.EnabledChange):
            if isinstance(w,(QAbstractButton,QTabBar,QComboBox)):
                w.setCursor(Qt.PointingHandCursor if w.isEnabled() else Qt.ArrowCursor)
            if isinstance(w,QAbstractItemView):w.setMouseTracking(True)
            if isinstance(w,QAbstractButton) and w.property("bloqueio"):
                w.setToolTip(w.property("explicacao") if w.isEnabled() else w.property("bloqueio"))
            if not w.toolTip() and (isinstance(w,(QComboBox,QAbstractSpinBox)) or
                                    isinstance(w,QAbstractButton) and not w.text()):
                w.setToolTip(w.accessibleName())
            if w.toolTip():w.setToolTipDuration(3200)
        elif t==QEvent.FocusOut:
            if w.property("dicaTeclado"):
                QToolTip.hideText()
                w.setProperty("dicaTeclado",False)
        elif (e.reason() in (Qt.TabFocusReason,Qt.BacktabFocusReason)
              and w.toolTip() and w.isVisible() and w.isEnabled()
              and (not isinstance(w,QAbstractButton) or w.text().strip()!=w.toolTip())):
            w.setProperty("dicaTeclado",True)
            QToolTip.showText(w.mapToGlobal(QPoint(2,w.height()+2)),w.toolTip(),w,w.rect(),2500)
        return False


def preparar_dicas():
    app=QApplication.instance()
    if not hasattr(app,"dicas_etiqloja"):
        app.dicas_etiqloja=Interacao(app)
        app.installEventFilter(app.dicas_etiqloja)


def dica(w,explicacao,bloqueio=""):
    w.setProperty("explicacao",explicacao)
    w.setProperty("bloqueio",bloqueio)
    w.setToolTip(explicacao if w.isEnabled() or not bloqueio else bloqueio)
    w.setAccessibleDescription(explicacao)

