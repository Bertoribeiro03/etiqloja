"""Monitoramento opcional da tampa. A consulta nunca dispara uma impressão por conta própria."""
from datetime import datetime
from pathlib import Path
import json
import re
import sqlite3
import sys
import time
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, QProcess, Qt, Signal
from PySide6.QtWidgets import QCheckBox, QMessageBox, QHBoxLayout, QSpinBox
import mdk
import mdk_evidencia as evidencia
from tema import sinal
from visual import caixa, texto, botao, CartaoImpressora


def rotulo(s, estilo="nota"):
    w = texto(s, estilo)
    w.setWordWrap(True)
    return w


class Leitura(QObject):
    """Mantém o processo em quarentena até finished, inclusive depois de kill()."""
    def __init__(self, pai):
        super().__init__(pai)
        self.processo = self.drenando = None
        self.resultado = {}

    def ocupado(self):
        return self.processo is not None or self.drenando is not None

    def iniciar(self, uid, token, fim):
        if self.ocupado():
            fim("ocupada")
            return
        self.resultado = {}
        p = self.processo = QProcess(self)
        self.expirou = False

        def terminar(estado):
            if p is self.drenando:
                self.drenando = None
            elif p is self.processo:
                self.processo = None
                fim("timeout" if self.expirou else estado)
            p.deleteLater()

        def receber(codigo, modo):
            ok = codigo == 0 and modo == QProcess.NormalExit
            bruto=bytes(p.readAllStandardOutput()) if ok else b""
            try:
                item=json.loads(bruto) if len(bruto)<=1024 else None
            except ValueError:
                item=None
            if self.processo is p and isinstance(item,dict):
                self.resultado=item
                terminar(item.get("estado","invalida"))
            else:
                # Mensagens simples não são evidência de sensor. A interface exige o quadro.
                terminar(bruto.decode("ascii","replace") if bruto in (b"aberta",b"fechada") else "indisponivel")

        def prazo():
            if self.processo is p:
                self.expirou = True
                p.kill()

        p.finished.connect(receber)
        p.errorOccurred.connect(lambda e: terminar("indisponivel") if e == QProcess.FailedToStart else None)
        QTimer.singleShot(4200, p, prazo)
        python=Path(sys.executable).with_name("python.exe")
        p.start(str(python), ["-I", "-B", str(Path(__file__).with_name("mdk_usb.py")), "--monitor"])
        p.write(f"{uid} {token}\n".encode("ascii"))

    def cancelar(self):
        p, self.processo = self.processo, None
        if p:
            self.drenando = p
            if p.state() != QProcess.NotRunning:
                p.kill()
            else:
                self.drenando = None
                p.deleteLater()


FALHAS = {
    "desconectado": "MDK-006 desconectada. Aguardando o mesmo vínculo USB.",
    "atrasada": "Resposta fora do prazo. Confira a conexão.",
    "invalida": "Leitura incompleta ou inválida. Confira o equipamento.",
    "ocupada": "Outro envio ou diagnóstico em andamento.",
    "fila": "Aguardando confirmação de fila ociosa.",
    "timeout": "Tempo esgotado. Confira a conexão antes de retomar.",
    "utilitario": "Feche o LabelPrinterTool antes de retomar.",
    "desconhecida": "Resposta fora do padrão observado. Confira a impressora manualmente.",
    "indisponivel": "Confira conexão, perfil e fila antes de retomar."
}


class Diagnostico(QObject):
    mudou = Signal()
    leitura = Signal(str)

    def __init__(self, painel, real):
        super().__init__(painel.j)
        self.painel = painel
        self.db = painel.db
        self.canal = Leitura(self) if real else None
        self.contexto = "automatico"
        self.ultimo_vinculo = None
        self.recuperando = ""
        self.primeira_fechada = False
        self.repouso_ate = 0
        self.manual = self.desconectado = False
        self.falhas = self.retomar_em = 0
        self.falha_evidencia = False
        self.encerrado = self.envio = self.pendente = self.pausa = False
        self.uid = self.token = self.hora = self.nome = self.motivo = ""
        self.vinculo = self.alerta_uid = ""
        self.livre = self.falha_perfil = False
        self.limite = self.validade = self.proxima = self.geracao = self.rever = 0
        self.inicio = self.agendada = self.reler = 0
        self.estado = "desconhecida"
        self.reserva = self.finalizar = None
        self.barreira = False
        self.consulta_final = False
        self.ultimo = None
        self.suspenso = False
        self.indicador = CartaoImpressora(self.monitorar)
        self.ultima = self.ultima_uid = ""
        self.indicador.setMinimumHeight(33)
        self.indicador.hide()
        self.config, b = caixa("painel", False, 18, 10)
        b.addWidget(texto("Impressoras", "titulo"))
        b.addWidget(texto("Diagnóstico avançado (Beta)", "rotulo"))
        self.identidade = rotulo("")
        b.addWidget(self.identidade)
        self.ativar = QCheckBox("Monitorar a tampa automaticamente")
        self.ativar.setToolTip("Lê em segundo plano nas telas do aplicativo e confere novamente antes do envio.")
        self.ativar.clicked.connect(self.alterar)
        b.addWidget(self.ativar)
        linha = QHBoxLayout()
        linha.addWidget(texto("Intervalo em repouso", "rotulo"))
        self.intervalo = QSpinBox()
        self.intervalo.setRange(3, 30)
        self.intervalo.setSuffix(" s")
        self.intervalo.setAccessibleName("Segundos entre consultas automáticas")
        self.intervalo.valueChanged.connect(self.intervalo_mudou)
        linha.addWidget(self.intervalo)
        linha.addStretch()
        self.desligar = botao("Desativar vínculo anterior",lambda:self.alterar(False),"","leve")
        linha.addWidget(self.desligar)
        b.addLayout(linha)
        b.addWidget(rotulo("Selecione a fila em Monitoramento. Com o beta ativo, imprimir exige nova leitura "
                          "de tampa fechada. A fila do Windows continua disponível."))
        self.aviso = rotulo("", "alerta")
        b.addWidget(self.aviso)
        self.monitor, b = caixa("painel", False, 16, 8)
        b.addWidget(texto("Diagnóstico da impressora  ·  Beta", "rotulo"))
        self.conexao = rotulo("")
        self.resultado = rotulo("", "normal")
        self.resultado.setMargin(5)
        self.fonte = rotulo("")
        for w in (self.conexao, self.resultado, self.fonte):
            b.addWidget(w)
        self.acoes = QHBoxLayout()
        b.addLayout(self.acoes)
        self.atualizar = botao("Atualizar diagnóstico", self.consultar, "refresh", "leve",
                              "Retomar a leitura com a fila vazia e o utilitário fechado.")
        self.cancelar = botao("Pausar", self.interromper, "", "leve")
        self.opcoes = botao("Configurar", self.configurar, "", "leve")
        for w in (self.atualizar, self.cancelar, self.opcoes):
            self.acoes.addWidget(w)
        self.acoes.addStretch()
        b.addWidget(rotulo("O sinal foi correlacionado à tampa, mas pode indicar outras condições. "
                          "Não comprova a saída do papel. Mantenha o LabelPrinterTool fechado."))
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.verificar)
        self.receber({})

    def monitorar(self):
        self.painel.ir(2)
        self.painel.paginas.widget(2).ensureWidgetVisible(self.monitor)

    def configurar(self):
        self.painel.ir(7)
        self.painel.preferencias.ensureWidgetVisible(self.config, 0, 8)
        self.ativar.setFocus(Qt.OtherFocusReason)

    def perfil(self):
        """Uma fila aprovada. Uma preferência antiga de leitura avulsa não autoriza o monitor."""
        with self.db.db(True) as db:
            linhas = db.execute("SELECT chave,valor FROM preferencias WHERE chave GLOB ? LIMIT 2",
                                (mdk.PREFIXO+"*",)).fetchall()
        if not linhas:
            return "", ""
        uid = linhas[0][0][len(mdk.PREFIXO):]
        token = json.loads(linhas[0][1])
        if (len(linhas)!=1 or not re.fullmatch("[a-f0-9]{64}",uid) or
                not isinstance(token,str) or not re.fullmatch("[a-f0-9]{32}",token)):
            raise ValueError("Preferência ambígua")
        return uid, token

    def sincronizar(self):
        try:
            vinculo, token = self.perfil()
            self.falha_perfil = False
        except (OSError, sqlite3.Error, ValueError, TypeError):
            self.falha_perfil = True
            self.aviso.setText("EL401 • Preferência inacessível. Revise o armazenamento local.")
            vinculo, token = self.vinculo, ""
        token = token if vinculo == self.uid else ""
        if (vinculo,token) != (self.vinculo,self.token):
            self.vinculo, self.token = vinculo, token
            self.pausa = self.manual
            self.invalidar()
            self.agendada = time.monotonic()+self.intervalo.value()
        self.reler = time.monotonic()+2
        self.desenhar()

    def intervalo_mudou(self,n):
        if self.uid:
            self.agendada = time.monotonic()+n
            try:
                self.db.definir("intervalo_mdk/"+self.uid,n)
            except (OSError,sqlite3.Error):
                self.aviso.setText("EL401 • Intervalo válido somente nesta sessão.")
                self.aviso.show()

    def receber(self,r):
        if self.encerrado:
            return
        uid = mdk.identidade(r)
        self.nome = r.get("nome") or self.painel.nome
        idade = 0
        if uid:
            try:
                idade = (datetime.now().astimezone()-datetime.fromisoformat(r["hora"])).total_seconds()
            except (ValueError, KeyError, TypeError):
                uid = ""
            if not 0 <= idade < 45 or self.painel.nome != self.nome:
                uid = ""
        self.desconectado = not uid and r.get("mdk_erro")=="desconectado"
        mudou = uid != self.uid
        livre = bool(uid and mdk.livre(r))
        if mudou or not livre:
            if self.uid and not uid and self.token:
                self.pausa = True
            self.invalidar("Conexão não confirmada." if not uid else FALHAS["fila"])
        self.uid, self.livre = uid, livre
        self.limite = time.monotonic()+45-idade if uid else 0
        if mudou and uid:
            try:
                n = self.db.obter("intervalo_mdk/"+uid,mdk.INTERVALO)
            except (OSError, sqlite3.Error):
                n = mdk.INTERVALO
            self.intervalo.blockSignals(True)
            self.intervalo.setValue(n if type(n) is int and 3<=n<=30 else mdk.INTERVALO)
            self.intervalo.blockSignals(False)
        if self.nome == mdk.MODELO:
            self.sincronizar()
            if self.ativo():
                motivo=r.get("mdk_erro","indisponivel")
                if not uid:
                    self.motivo = (FALHAS["desconectado"] if motivo=="desconectado" else
                                   "Vínculo USB indisponível. Aguardando identificação segura.")
                if not livre and self.ultimo_vinculo!=(uid,motivo):
                    self.registrar({"erro":motivo},"fila" if uid else "desconectado" if motivo=="desconectado" else "indisponivel","vinculo")
                self.ultimo_vinculo=(uid,motivo) if not livre else None
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.timer.stop()
            self.token = self.vinculo = ""
            self.falha_perfil = False
        self.desenhar()

    def alterar(self,ligar):
        self.ativar.setChecked(bool(self.token))
        uid = self.uid if ligar else self.vinculo
        if not uid or self.canal is None or self.envio or self.finalizar:
            return
        if ligar:
            pedido = QMessageBox.question(self.config,"Ativar diagnóstico avançado (Beta)?",
                mdk.AVISO+"\n\nConsultar a MDK-006 automaticamente em repouso e antes de imprimir? "
                "Mantenha o utilitário fechado. Uma leitura incerta impedirá o envio.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if (pedido != QMessageBox.Yes or uid != self.uid or time.monotonic() >= self.limite
                    or self.vinculo or self.falha_perfil):
                self.db.log("EL320",decisao="recusado")
                return
        self.invalidar()
        try:
            self.db.definir(mdk.chave(uid),uuid4().hex if ligar else None)
        except (OSError,sqlite3.Error):
            self.aviso.setText("EL401 • Não foi possível salvar. Confira a preferência antes de continuar.")
            self.pausa = True
            self.db.log("EL401")
        else:
            self.manual = self.pausa = False
            self.falhas = self.retomar_em = 0
            self.aviso.clear()
            self.db.log("EL320",decisao="aceito" if ligar else "cancelado",origem="Operador")
        self.sincronizar()
        self.desenhar()

    def invalidar(self,motivo="",manter_hora=False):
        self.primeira_fechada = False
        self.geracao += 1
        if self.pendente:
            self.registrar({},"atrasada" if time.monotonic()-self.inicio>=4.5 else "cancelada",self.contexto)
            self.pendente = False
            self.canal.cancelar()
            self.db.log("EL323",decisao="cancelado")
        self.liberar()
        self.estado = "desconhecida"
        self.motivo = motivo
        self.validade = 0
        if not manter_hora:
            self.hora = ""
        fim, self.finalizar = self.finalizar, None
        self.desenhar()
        if fim:
            fim(False)

    def liberar(self):
        if self.reserva:
            self.reserva.fechar()
            self.reserva = None

    def interromper(self):
        self.manual = self.pausa = True
        self.invalidar("Monitoramento pausado. Atualize para retomar.")

    def parar(self):
        self.encerrado = True
        self.timer.stop()
        self.invalidar()

    def ocupado(self):
        return isinstance(self.canal,Leitura) and self.canal.ocupado()

    def ativo(self):
        return self.painel.nome == mdk.MODELO and bool(self.vinculo or self.falha_perfil)

    def bloqueio(self,nome=None):
        if (nome or self.painel.nome) != mdk.MODELO or not self.ativo():
            return ""
        if self.alerta_uid and self.alerta_uid==self.vinculo:
            return mdk.ABERTA_MSG
        if (not self.token or self.pausa or self.falha_perfil or not self.livre or self.envio
                or self.estado!="fechada" or time.monotonic()>=min(self.validade,self.limite)):
            return "Tampa desconhecida. Verifique o diagnóstico antes de imprimir."
        return ""

    def recuar(self, agora):
        # A nova tentativa é só de monitoramento. Nunca repete uma autorização.
        self.falhas = min(4,self.falhas+1)
        self.retomar_em = agora + max(self.intervalo.value(),(10,20,40,60)[self.falhas-1])
        self.pausa = True
        self.hora = ""
        self.primeira_fechada = False

    def verificar(self):
        agora = time.monotonic()
        if self.encerrado:
            return
        if self.uid and agora >= self.limite:
            self.receber({})
        if (self.pendente or agora >= self.reler) and self.painel.nome == mdk.MODELO and not self.envio:
            self.sincronizar()
        if self.validade and agora >= self.validade:
            self.invalidar("Leitura vencida. Aguardando nova consulta.",manter_hora=True)
        if self.pendente and agora-self.inicio >= 4.5:
            self.recuar(agora)
            self.invalidar(FALHAS["timeout"])
        if self.proxima and agora >= self.proxima:
            self.proxima = 0
            self.desenhar()
        if self.envio or self.barreira or self.consulta_final or self.pendente or self.ocupado() or self.suspenso or not self.ativo():
            return
        if mdk.encaminhando():
            if self.livre:
                self.livre=False
                self.invalidar("Encaminhamento em outra instância.")
            self.rever=agora+1
            return
        if self.manual:
            return
        if self.retomar_em:
            if agora < self.retomar_em:
                return
            # O processo anterior terminou. Exigir nova sondagem do Windows
            # antes de readquirir as reservas e abrir um canal independente.
            if self.painel.sonda.processo:
                return
            self.retomar_em = 0
            self.recuperando = self.vinculo
            self.pausa = self.livre = False
            self.rever = 0
            self.desenhar()
        if agora>=self.rever:
            self.rever = agora+6
            if not self.painel.sonda.processo:
                self.painel.atualizar()
        if self.token and self.livre and not self.pausa and agora>=self.agendada and not self.painel.sonda.processo:
            self.iniciar()

    def permitido(self):
        return (time.monotonic()>=self.repouso_ate and not self.encerrado and not self.suspenso and self.canal is not None and self.uid and self.token and self.livre
                and not self.falha_perfil and not self.envio and not self.pendente and not self.ocupado()
                and self.painel.nome==mdk.MODELO and time.monotonic()<self.limite)

    def consultar(self):
        if self.barreira or not self.permitido() or time.monotonic()<self.proxima:
            return
        self.manual = self.pausa = False
        self.retomar_em = 0
        self.iniciar(manual=True)

    def iniciar(self,manual=False,pre=None):
        if not self.permitido() or ((self.barreira or self.consulta_final) and not pre):
            if pre:pre(False)
            return
        self.sincronizar()
        if not self.permitido():
            if pre:pre(False)
            return
        if not pre:
            try:
                # Se uma instância anterior encerrou à força, o kernel ainda pode estar drenando o filho.
                with mdk.Reserva():
                    pass
                self.reserva=mdk.Reserva(".turno")
            except OSError:
                self.livre = False
                self.invalidar(FALHAS["ocupada"])
                self.rever = time.monotonic()+3
                return
        self.contexto = "pre_envio" if pre else "manual" if manual else "automatico"
        if not pre and not manual and self.recuperando==self.uid:
            self.contexto="reconferencia" if self.primeira_fechada else "recuperacao"
        self.finalizar = pre
        self.geracao += 1
        self.pendente = True
        self.inicio = time.monotonic()
        self.proxima = self.agendada = self.inicio+self.intervalo.value()
        self.desenhar()
        if manual or pre:
            self.db.log("EL321",acao="Consulta",decisao="solicitado",
                        origem="Operador")
        seq = self.geracao
        try:
            self.canal.iniciar(self.uid,self.token,lambda r:self.concluir(seq,r))
        except (RuntimeError,OSError):
            self.concluir(seq,"indisponivel")

    def impedir(self):
        # Preserva as mensagens do lote. A faixa já traz o motivo e some na leitura fechada.
        self.indicador.setFocus(Qt.ShortcutFocusReason)
        self.db.log("EL325",decisao="bloqueado")
        self.registrar({},"desconhecida","bloqueio")

    def registrar(self,quadro,estado,contexto):
        if not isinstance(self.canal,Leitura):
            return
        try:
            item=evidencia.evento(quadro,estado,contexto,self.painel.paginas.currentIndex(),
                self.indicador.isVisible() and self.bloqueio()==mdk.ABERTA_MSG,
                bool(self.bloqueio()),bool(self.painel.j.lote.dados))
            evidencia.gravar(self.db.base,item)
        except (OSError,sqlite3.Error):
            if not self.falha_evidencia:
                self.db.log("EL401")
            self.falha_evidencia=True
            self.aviso.setText("EL401 • Não foi possível registrar a leitura local.")
            self.aviso.show()

    def concluir(self,seq,resposta):
        if seq != self.geracao or not self.pendente:
            return
        self.sincronizar()
        if seq != self.geracao:
            return
        agora = time.monotonic()
        if (not self.token or self.ocupado() or not self.livre or self.envio or self.nome!=self.painel.nome
                or agora >= self.limite or agora-self.inicio>=4.5 or (self.validade and agora>=self.validade)):
            self.recuar(agora)
            self.invalidar("Leitura vencida. Aguardando nova consulta.")
            return
        quadro = self.canal.resultado if isinstance(self.canal,Leitura) else {}
        if isinstance(self.canal,Leitura):
            if resposta not in ("timeout","indisponivel") or quadro:
                verificada=evidencia.validar(quadro,self.inicio,agora)
                resposta=verificada if resposta==verificada else "invalida"
        self.pendente = False
        self.liberar()
        self.agendada = max(self.agendada,agora+1)
        anterior = self.estado
        self.estado = "desconhecida"
        self.validade = 0
        # Nunca repetir no mesmo canal ou recuperar automaticamente um pré-envio.
        # A primeira perda ao sair de aberta mantém o repouso específico da bancada.
        recuperar=(resposta=="timeout" and self.contexto=="automatico"
                   and anterior=="aberta" and self.alerta_uid==self.uid and not self.recuperando
                   and evidencia.cancelamento_seguro(quadro))
        if resposta!="fechada":
            self.primeira_fechada=False
        if recuperar:
            self.recuperando=self.uid
            self.falhas=1
            self.agendada=self.proxima=self.repouso_ate=agora+max(6,self.intervalo.value())
            self.hora=""
            self.motivo="Sem resposta. Aguardando repouso para uma nova leitura."
        elif resposta=="fechada" and self.recuperando==self.uid and not self.primeira_fechada:
            # Um quadro isolado após a perda de sincronismo não retira a trava.
            self.primeira_fechada=True
            self.hora=""
            self.motivo="Aguardando confirmação independente do fechamento."
        elif resposta in ("aberta","fechada"):
            if resposta=="fechada":
                self.recuperando=""
                self.primeira_fechada=False
            self.falhas=self.retomar_em=0
            self.estado = resposta
            self.alerta_uid = self.uid if resposta=="aberta" else ""
            self.validade = agora+min(40,max(10,self.intervalo.value()+5))
            self.hora = (datetime.fromisoformat(quadro["instante"]) if quadro else datetime.now()).strftime("%H:%M:%S")
            self.ultima, self.ultima_uid = self.hora,self.uid
            self.motivo = ""
        else:
            self.motivo = "EL323 • "+FALHAS.get(resposta,FALHAS["indisponivel"])
            if resposta=="desconectado":
                self.desconectado=True
                self.livre=False
                self.rever=agora+2
                self.uid=self.token=""
                self.limite=0
                self.pausa=True
            elif resposta in ("fila","ocupada"):
                self.livre = False
                self.rever = agora+3
            elif (not quadro or evidencia.cancelamento_seguro(quadro)
                  or quadro.get("fase")=="identificacao"
                  or (quadro.get("fase")=="concluida" and quadro.get("fechado") is True)):
                if evidencia.cancelamento_seguro(quadro):
                    self.recuperando = self.uid
                self.recuar(agora)
            else:
                # Falha explícita durante escrita, cancelamento ou fechamento.
                self.pausa = True
                self.motivo += " Confira o dispositivo antes de retomar manualmente."
        fim,self.finalizar = self.finalizar,None
        if anterior!=self.estado or fim or not self.validade:
            self.db.log("EL322" if self.validade else "EL323",acao="Consulta",
                        origem="Aplicativo")
        self.desenhar()
        self.registrar(quadro,resposta,self.contexto)
        self.leitura.emit(self.estado if resposta=="fechada" else resposta)
        if fim:
            fim(self.estado=="fechada" and not self.bloqueio())

    def desenhar(self):
        comp = ("USBPRINT identificado  ·  Driver 2.2.0.0  ·  USB PORT:" if self.uid else
                "Compatibilidade não confirmada. Requer uma MDK-006 USB identificada sem ambiguidade.")
        self.identidade.setText((self.nome or "Sem seleção")+"  ·  "+comp)
        self.ativar.setChecked(bool(self.token))
        self.ativar.setEnabled(bool(self.uid and not self.suspenso and self.canal is not None and not self.falha_perfil
                               and self.vinculo in ("",self.uid) and not self.barreira))
        self.intervalo.setEnabled(self.ativar.isEnabled())
        self.desligar.setVisible(bool(self.vinculo and not self.token))
        self.aviso.setVisible(bool(self.aviso.text()))
        self.monitor.setVisible(self.nome == mdk.MODELO)
        self.conexao.setText(comp)
        self.cancelar.setVisible(bool(self.ativo() and not self.manual and not self.barreira))
        self.atualizar.setEnabled(bool(self.permitido() and not self.barreira and not self.proxima))
        self.atualizar.setText("Consultando…" if self.pendente else "Retomar diagnóstico" if self.pausa else "Atualizar diagnóstico")
        alerta = self.bloqueio()==mdk.ABERTA_MSG
        msg = {"fechada":"Tampa fechada observada","aberta":"Tampa aberta indicada"}.get(self.estado,mdk.PAUSA)
        if not self.ativo():
            msg = "Leitura automática desativada."
        elif self.manual:
            msg = "Pausa manual • estado desconhecido"
        elif self.desconectado:
            msg = "USB desconectado • indisponível"
        elif self.pendente:
            msg = "Consulta em andamento"
        elif self.envio or self.barreira or self.consulta_final:
            msg = "Consulta suspensa • envio ou revisão"
        elif not self.uid or not self.token or self.pausa or not self.livre or self.falha_perfil:
            msg = "Estado desconhecido • comunicação indisponível"
        elif self.estado=="desconhecida" and not self.recuperando:
            msg = "Aguardando leitura • estado desconhecido"
        elif self.recuperando==self.uid and not self.pausa and self.livre and self.estado=="desconhecida":
            msg=("Conferindo fechamento" if self.primeira_fechada else "Sem resposta • aguardando nova leitura")
        if self.retomar_em and not self.manual:
            detalhe_recuo = " Nova verificação automática após o intervalo de segurança."
        else:
            detalhe_recuo = ""
        origem = "USBPRINT"
        fonte = origem+("  ·  "+self.hora if self.hora and self.validade else "  ·  Sem leitura válida")
        detalhe = ("Sinal correlacionado à tampa, sem exclusividade comprovada. Não confirma impressão. "
                   "Abra Monitoramento para detalhes.")
        self.fonte.setText(fonte+"  ·  Intervalo em repouso de "+str(self.intervalo.value())+" s")
        self.resultado.setText(mdk.ABERTA_MSG if alerta else msg+(". "+self.motivo if self.motivo else "")+detalhe_recuo)
        self.resultado.setVisible(not alerta)  # O alerta já aparece na faixa global.
        estilo = "erro" if alerta else "sucesso" if self.estado=="fechada" else "alerta"
        if self.resultado.objectName()!=estilo:
            sinal(self.resultado,estilo)
        self.cabecalho(alerta)
        bloqueio = self.bloqueio()
        if self.ultimo!=bloqueio:
            self.ultimo=bloqueio
            self.mudou.emit()

    def cabecalho(self,alerta):
        p=self.painel
        ativo=self.ativo()
        p.j.privado.setVisible(not ativo)
        self.indicador.setVisible(ativo)
        botao=self.indicador if ativo else p.j.privado
        nome=p.nome or "Sem impressora"
        estilo="privado"
        quando=""
        dica="Abrir Monitoramento"
        if ativo:
            if self.ultima_uid==self.vinculo:
                quando=self.ultima
            valida=(self.livre and self.token and not self.pausa and not self.falha_perfil
                    and not self.envio and time.monotonic()<min(self.validade,self.limite))
            if self.manual:
                msg="Pausa manual"
            elif self.desconectado:
                msg="USB desconectado • indisponível"
            elif valida and self.estado=="fechada":
                msg,estilo="Tampa fechada observada","sucesso"
            elif valida and self.estado=="aberta":
                msg,estilo="Tampa aberta indicada","erro"
            else:
                estilo="alerta"
                if self.pendente:
                    msg="Consulta em andamento"
                elif self.envio or self.barreira:
                    msg="Envio em andamento"
                else:
                    msg="Estado desconhecido • indisponível"
            dica="Sinal correlacionado à tampa. Não confirma impressão. Abrir Monitoramento."
        else:
            atual=p.atual
            if p.hora:
                quando=p.hora.strftime("%H:%M:%S")
            if p.hora and (datetime.now().astimezone()-p.hora).total_seconds()>45:
                msg="Leitura desatualizada"
            elif atual.get("nome")==p.nome and not atual.get("erro"):
                msg=atual.get("estado") or "Estado indisponível"
                if atual.get("flags",0)&4194304:
                    estilo="erro"
                elif atual.get("flags",0) and not atual.get("flags",0)&128:
                    estilo="alerta"
                elif p.nome==mdk.MODELO and not atual.get("flags"):
                    msg="Monitoramento desativado"
            else:
                msg="Estado indisponível"
        if botao.objectName()!=estilo:
            sinal(botao,estilo)
        aviso=mdk.ABERTA_MSG if alerta else ""
        if alerta and estilo!="erro":
            aviso="Último alerta • "+aviso
        completo=" • ".join(filter(None,(nome,msg,"Última leitura "+quando if quando else "",aviso)))
        legenda=""
        if aviso:
            legenda="Feche a tampa para continuar." if estilo=="erro" else "Alerta anterior: tampa aberta"
        botao.exibir(nome,msg,quando,legenda)
        botao.setFixedHeight(max(48,botao.fontMetrics().height()+20)+(botao.fontMetrics().height() if aviso else 0))
        botao.setAccessibleName(completo)
        from html import escape
        botao.setToolTip("<qt>"+escape(completo)+"<br>"+dica+"</qt>")
