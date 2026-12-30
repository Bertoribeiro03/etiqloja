"""Tela de conferência das folhas físicas. A validação não chama StartDoc."""
import sqlite3
import time
import mdk
from pathlib import Path
from dataclasses import asdict,replace
from io import BytesIO
from PySide6.QtCore import Qt,QTimer,QThread,Signal,QRectF
from PySide6.QtGui import QPixmap,QPainter,QColor,QPen
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QComboBox,
    QDoubleSpinBox,QSpinBox,QScrollArea,QPlainTextEdit,QLineEdit,QApplication,
    QSplitter,QMessageBox,QProgressBar,QCheckBox,QPushButton,QSizePolicy)
from visual import texto,caixa,botao
from revisao import perguntar,alertas as avisos_plano,assinatura,estado_fila,contexto
from tema import sinal
from ajuda import detalhes as detalhe_codigo
from windows_print import consultar_area
from sonda import Sonda
from central_windows import area_limitada,impressora,INCERTO,CONSULTAS,VERSAO
from dados import gravar
from lote import Lote,Pagina
from impressao import calibracao,Ajuste
from montagem import Modelo
from leitura import LS,NF,ET
from plano import Opcoes,Envio,selecionar,construir,conferir_plano,imagem,pdf


def lote_teste(ajuste=Ajuste()):
    return Lote(validos={"teste":[]},paginas=[Pagina("teste",1,1,1,"Teste","","Calibração")],
                regioes=[[]],provas={"teste":(0,0,[])},dados=calibracao(ajuste))


def obter_previa(plano,indice):
    dpi=plano.dispositivo.dpi[0] if plano.dispositivo else 203
    with pdf.open(stream=plano.dados,filetype="pdf") as doc:
        im=imagem(doc[indice],plano,dpi)
        im.thumbnail((2400,2400))
        buf=BytesIO()
        im.save(buf,format="PNG",compress_level=1)
        return buf.getvalue()


class Revisao(QThread):
    progresso=Signal(int,int,int)
    previa=Signal(object,bytes)

    def __init__(self,lote,sel,opc,args,isolada=False):
        super().__init__()
        self.isolada=isolada
        self.lote,self.sel,self.opc,self.args=lote,sel,opc,args
        self.plano=None
        self.falha=""
        self.driver=""

    def informar(self,i,n,d):
        if self.isInterruptionRequested():
            raise InterruptedError
        self.progresso.emit(i,n,d)

    def run(self):
        try:
            dev=None
            if self.args:
                try:
                    dev=(area_limitada if self.isolada else consultar_area)(*self.args)
                except (ValueError,OSError) as e:
                    self.driver=str(e) if isinstance(e,ValueError) else "Driver sem resposta."
            p=construir(self.lote,self.sel,self.opc,dev)
            self.previa.emit(p,obter_previa(p,0))
            self.plano=conferir_plano(p,self.informar)
        except InterruptedError:
            pass
        except ValueError as e:
            self.falha=str(e)
        except Exception:
            self.falha="Não foi possível conferir as folhas. Tente outra configuração."


class TrabalhoFila(QThread):
    def __init__(self,envio):
        super().__init__()
        self.envio=envio
        self.ok=False

    def run(self):
        try:
            self.ok=self.envio.executar(True)
        except Exception:
            self.ok=False


class Estudio(QDialog):
    def __init__(self,pai,teste=False,impressoras=None,backend=None,ajuste_teste=Ajuste(),perfil=False,repetir=False):
        super().__init__(pai)
        self.setWindowTitle("EtiqLoja • "+("Calibração" if teste else "Impressão e PDF"))
        self.setMinimumSize(660,510)
        tela=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1210,tela.width()-46),min(870,tela.height()-70))
        self.teste=teste
        self.perfil=perfil
        self.repetir=repetir
        self.reserva_mdk=self.turno_mdk=self.sinal_mdk=None
        self.perfil_mdk=("", "")
        self.real=impressoras is None
        self.dialogo_confirmacao=None
        self.reconferir=False
        self.snapshot=None
        self.autorizando=False
        self.permissao=None
        self.ultima_consulta=False
        self.consultando=False
        self.fechando=False
        self.sonda=Sonda(self)
        self.sonda.resposta.connect(self.consultada)
        self.painel=pai.painel
        self.observacao=QTimer(self)
        self.observacao.setInterval(5000)
        self.observacao.timeout.connect(self.painel.atualizar)
        if perfil:
            self.setWindowTitle("EtiqLoja • Perfil local • somente prévia")
        self.ajuste_teste=ajuste_teste
        self.lote=lote_teste(ajuste_teste) if teste or (perfil and not pai.lote.dados) else pai.lote
        self.atual=0 if teste else pai.indice
        self.dados=pai.dados
        self.backend=backend
        self.worker=None
        self.fila=None
        self.plano=None
        self.envio=None
        self.indice=0
        self.zoom=1.
        self.pix=None
        self.sujo=False
        self.carregando=True
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.revisar)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(14,14,14,14)
        layout.setSpacing(9)
        split=QSplitter()
        layout.addWidget(split,1)
        sc=QScrollArea()
        sc.setWidgetResizable(True)
        painel,l=caixa("painel",False,13,9)
        sc.setWidget(painel)
        sc.setMinimumWidth(335)
        split.addWidget(sc)
        self.controles=sc
        l.addWidget(texto("1   Impressora e papel","titulo"))
        def caixa_opcoes(help):
            cb=QComboBox()
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(7)
            cb.setToolTip(help)
            cb.setAccessibleName(help)
            cb.setMinimumHeight(29)
            return cb
        self.imp=caixa_opcoes("Selecione a fila do Windows ou trabalhe apenas com o PDF.")
        self.imp.addItem("Somente PDF • sem impressora",None)
        for imp in (impressoras or []):
            self.imp.addItem(imp.nome+("  •  padrão" if imp.padrao else "")+("  •  virtual" if imp.virtual else ""),imp)
        local=next((i for i in range(1,self.imp.count()) if not self.imp.itemData(i).virtual and not self.imp.itemData(i).bloqueada),0)
        self.imp.setCurrentIndex(local)
        l.addWidget(self.imp)
        self.situacao=texto("","nota")
        self.situacao.setWordWrap(True)
        l.addWidget(self.situacao)
        self.papel=caixa_opcoes("Escolha o tamanho físico instalado. Para rolo, prefira 100 × 150 mm.")
        self.orient=caixa_opcoes("Retrato coloca a arte deitada dentro do rolo. Paisagem inverte as dimensões.")
        self.orient.addItems(["Retrato","Paisagem"])
        self.dpi=caixa_opcoes("Pontos por polegada informados pelo Windows. Mais pontos permitem mais detalhe.")
        self.bandeja=caixa_opcoes("Origem do papel. Mantenha o padrão se não precisar trocar.")
        self.escala=caixa_opcoes("100% mantém o tamanho. Ajustar reduz proporcionalmente quando há espaço insuficiente.")
        self.escala.addItems(["Tamanho real • 100%","Ajuste proporcional"])
        form=QFormLayout()
        for nome,w in [("Papel",self.papel),("Orientação",self.orient),("Resolução",self.dpi),
                       ("Bandeja",self.bandeja),("Escala",self.escala)]:
            form.addRow(nome,w)
        l.addLayout(form)
        linha=QHBoxLayout()
        self.mm=[]
        for nome,minimo,maximo,valor,dica in [("Margem",2.5,15,2.5,"Mínimo 2,5 mm por lado."),
                         ("Horizontal",-5,5,0,"Positivo move à direita na arte horizontal."),
                         ("Vertical",-5,5,0,"Positivo move para baixo na arte horizontal.")]:
            col=QVBoxLayout()
            col.addWidget(texto(nome,"nota"))
            sp=QDoubleSpinBox()
            if teste:
                minimo,maximo=(2.5,6) if nome=="Margem" else (-2,2)
            sp.setRange(minimo,maximo)
            sp.setDecimals(1)
            sp.setSingleStep(.1)
            sp.setSuffix(" mm")
            sp.setValue(valor)
            sp.setToolTip(dica)
            sp.setAccessibleName(nome)
            self.mm.append(sp)
            col.addWidget(sp)
            linha.addLayout(col)
        l.addLayout(linha)
        pref=QHBoxLayout()
        self.salvar_perfil=botao("Salvar perfil",self.guardar,"save","leve","Guardar papel e ajustes desta impressora no computador")
        pref.addWidget(self.salvar_perfil)
        pref.addWidget(botao("Restaurar",self.restaurar,"fit",dica="Excluir perfil salvo e voltar aos padrões seguros"))
        l.addLayout(pref)
        l.addWidget(texto("2   Seleção e cópias","titulo"))
        self.modo=caixa_opcoes("Página é uma posição no PDF. Volume reúne todos os documentos do rastreio.")
        self.modo.addItems(["Todas","Atual","Páginas","Volumes"])
        self.entrada=QLineEdit()
        self.entrada.setMaxLength(4000)
        self.entrada.setAccessibleName("Páginas ou números de volumes")
        self.entrada.setMinimumHeight(30)
        self.instrucao=texto("","nota")
        self.instrucao.setWordWrap(True)
        for w in (self.modo,self.entrada,self.instrucao):
            l.addWidget(w)
        self.completar=botao("Incluir páginas que faltam",self.completar_volume,"plus","leve")
        self.completar.hide()
        l.addWidget(self.completar)
        self.copias=QSpinBox()
        self.copias.setRange(1,99)
        self.copias.setToolTip("Repete a seleção inteira em ordem. Comece com uma cópia.")
        self.por=caixa_opcoes("Em folhas grandes, agrupe 2 ou 4 páginas em uma face. No rolo use 1.")
        self.frente=caixa_opcoes("Use frente e verso apenas em papel comum compatível, nunca em etiquetas adesivas.")
        self.por.addItems(["1","2","4"])
        self.frente.addItems(["Só frente","Frente e verso • lado longo","Frente e verso • lado curto"])
        form=QFormLayout()
        for nome,w in [("Cópias",self.copias),("Páginas por face",self.por),("Lados",self.frente)]:
            form.addRow(nome,w)
        l.addLayout(form)
        help=texto("No rolo, use 1 por face e só frente. Para reposicionar, escolha ajuste proporcional. Passe o mouse nas opções para ver exemplos.","nota")
        help.setWordWrap(True)
        l.addWidget(help)
        l.addStretch()
        painel,v=caixa("painel",False,12,7)
        split.addWidget(painel)
        split.setSizes([396,720])
        self.cabecalho=texto("Prévia da folha","titulo")
        v.addWidget(self.cabecalho)
        self.area=QScrollArea()
        self.area.setObjectName("viewport")
        self.area.setAlignment(Qt.AlignCenter)
        self.area.setMinimumHeight(160)
        self.tela=texto("Preparando…","nota")
        self.tela.setAlignment(Qt.AlignCenter)
        self.area.setWidget(self.tela)
        v.addWidget(self.area,1)
        nav=QHBoxLayout()
        self.ant=botao("",lambda:self.navegar(-1),"left","mini","Face anterior")
        self.prox=botao("",lambda:self.navegar(1),"right","mini","Próxima face")
        self.face=texto("—","rotulo")
        self.guias=QCheckBox("Margens")
        self.guias.setChecked(True)
        self.guias.setToolTip("Verde delimita a área segura. Vermelho mostra o limite do driver. As guias não saem no papel.")
        self.guias.toggled.connect(self.pintar)
        for w in [self.ant,self.face,self.prox,None,self.guias,botao("",lambda:self.ampliar(-.25),"minus","mini","Reduzir"),
                  botao("",lambda:self.ampliar(0),"fit","mini","Encaixar"),botao("",lambda:self.ampliar(.25),"plus","mini","Ampliar")]:
            nav.addStretch() if w is None else nav.addWidget(w)
        v.addLayout(nav)
        self.contagem=texto("","rotulo")
        self.contagem.setWordWrap(True)
        v.addWidget(self.contagem)
        self.detalhe=texto("","nota")
        self.detalhe.setWordWrap(True)
        v.addWidget(self.detalhe)
        self.progress=QProgressBar()
        self.progress.setTextVisible(False)
        v.addWidget(self.progress)
        self.msg=texto("","status")
        self.msg.setWordWrap(True)
        hmsg=QHBoxLayout()
        hmsg.addWidget(self.msg,1)
        self.ajuda=botao("",lambda:detalhe_codigo(self,self.codigo),"help","mini","Ver detalhes do aviso")
        hmsg.addWidget(self.ajuda)
        v.addLayout(hmsg)
        self.aviso=texto("Confira a leitura no papel. Guias verdes indicam margens, vermelho indica área não imprimível.","nota")
        self.aviso.setWordWrap(True)
        v.addWidget(self.aviso)
        a=QHBoxLayout()
        self.detalhes=botao("Ver conferência",self.informacoes,"list")
        self.pdf=botao("Exportar PDF",self.exportar,"save")
        self.enviar=botao("Imprimir…",self.imprimir,"check","principal")
        from interacao import dica
        dica(self.enviar,"Abrir a revisão antes do envio.","Requer uma fila compatível e plano validado. Confira o estado da revisão.")
        dica(self.pdf,"Salvar a seleção atual após conferir.","Aguarde a validação de uma seleção compatível.")
        self.sair=botao("Fechar",self.reject)
        for w in (self.detalhes,None,self.sair,self.pdf,self.enviar):
            a.addStretch() if w is None else a.addWidget(w)
        layout.addLayout(a)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
            b.setDefault(False)
        self.imp.currentIndexChanged.connect(self.trocar)
        self.modo.currentIndexChanged.connect(self.mudar_selecao)
        self.entrada.textChanged.connect(self.agendar)
        for w in [self.papel,self.dpi,self.orient,self.bandeja,self.escala,self.por,self.frente]:
            w.currentIndexChanged.connect(self.agendar)
        for sp in [*self.mm,self.copias]:
            sp.valueChanged.connect(self.agendar)
        self.modo.setEnabled(not teste)
        if self.repetir:
            self.modo.setCurrentText("Páginas")
        self.painel.beta.mudou.connect(self.proteger)
        self.mudar_selecao()
        self.trocar()
        if self.perfil:
            self.enviar.hide()
            self.pdf.hide()
        if self.real:
            self.carregar(self.painel.nome)

    def carregar(self,nome):
        self.imp.setEnabled(False)
        self.enviar.setEnabled(False)
        self.situacao.setText("Consultando configuração do Windows…")
        self.sonda.iniciar({"nome":nome})

    def consultada(self,r):
        if not isinstance(r,dict):r={"erro":"EL303"}
        if self.ultima_consulta:
            self.painel.beta.consulta_final=False
            self.ultima_consulta=False
            self.consultando=False
            if (not self.snapshot or not self.estado_revisado or estado_fila(r)!=self.estado_revisado
                    or assinatura(self,r)!=self.snapshot):
                codigo=r.get("erro") if isinstance(r,dict) else "EL303"
                if codigo:self.dados.log(codigo,self.revisao_envio.chave,decisao="bloqueado")
                self.invalidar()
            else:
                self.permissao=self.snapshot
                self.despachar()
            return
        if self.consultando:
            self.consultando=False
            self.sair.setEnabled(True)
            self.controles.setEnabled(True)
            if not self.envio or not self.plano:
                return
            if (not r.get("erro") and not r.get("bloqueada") and
                    (type(r.get("quantidade")) is not int or r["quantidade"]<0 or
                     not isinstance(r.get("hora"),str) or not isinstance(r.get("estado"),str))):
                r={"erro":"EL303"}
            if r.get("erro") or r.get("nome")!=self.imp.currentData().nome or r.get("bloqueada"):
                codigo=r.get("erro","EL305")
                self.dados.log(codigo)
                self.mensagem(f"{codigo} • "+CONSULTAS.get(codigo,r.get("estado","Revise a fila"))+
                              ". Confira o papel e a fila. Nada enviado.",True)
                self.pdf.setEnabled(True)
                self.reabilitar()
                return
            self.confirmar_envio(r)
            return
        self.imp.blockSignals(True)
        self.imp.clear()
        self.imp.addItem("Somente PDF • sem impressora",None)
        for nome in r.get("filas",self.painel.filas):
            imp=impressora(r["perfil"]) if nome==r.get("nome") and r.get("perfil") else nome
            self.imp.addItem(nome+("  •  padrão" if nome==r.get("padrao") else ""),imp)
        self.imp.setCurrentIndex(0)
        if r.get("perfil"):
            self.imp.setCurrentIndex(r["filas"].index(r["nome"])+1)
            self.painel.trocar(r["nome"])
        self.imp.blockSignals(False)
        self.imp.setEnabled(True)
        self.trocar()
        if r.get("erro") or r.get("parcial"):
            codigo=r.get("erro","EL303")
            self.dados.log(codigo)
            self.situacao.setText(codigo+" • "+CONSULTAS[codigo]+". PDF disponível.")

    def mudar_selecao(self):
        m=self.modo.currentText()
        self.entrada.setVisible(m in ("Páginas","Volumes"))
        self.entrada.clear()
        self.instrucao.setText({"Todas":"Inclui toda a fila liberada. Para a primeira prova, escolha Atual.",
          "Atual":f"Somente página {self.atual+1} da prévia principal.",
          "Páginas":"Digite 44 para a página 44 ou 1,3,8-10 para uma seleção. Página não é número do pedido.",
          "Volumes":"Digite números de volumes ou rastreios completos separados por vírgulas. Inclui os complementos."}[m])
        self.agendar()

    def trocar(self):
        self.proteger()
        self.carregando=True
        imp=self.imp.currentData()
        if isinstance(imp,str):
            self.imp.blockSignals(True)
            self.imp.setCurrentIndex(0)
            self.imp.blockSignals(False)
            self.trocar()
            self.carregar(imp)
            return
        self.papel.clear()
        self.dpi.clear()
        self.bandeja.clear()
        self.bandeja.addItem("Padrão do Windows",0)
        self.dpi.addItem("Do driver" if imp else "Não confirmada",None)
        papeis=[(100.,150.),(100.,140.),(210.,297.)]
        if imp:
            for _,nome,x,y in imp.papeis:
                if 80<=x<=320 and 100<=y<=450 and (x,y) not in papeis:
                    papeis.append((x,y))
            for dp in imp.resolucoes:
                self.dpi.addItem(f"{dp[0]} × {dp[1]} dpi",dp)
            if len(imp.bandejas)>1:
                for id,nome in imp.bandejas:
                    self.bandeja.addItem(nome,id)
        for a,b in papeis:
            self.papel.addItem(f"{a:g} × {b:g} mm"+(" • A4" if a==210 and b==297 else ""),(a,b))
        self.orient.setCurrentIndex(0)
        self.por.setCurrentIndex(0)
        self.frente.setCurrentIndex(0)
        self.escala.setCurrentIndex(0)
        self.copias.setValue(1)
        for sp,v in zip(self.mm,(2.5,0,0)):
            sp.setValue(v)
        self.salvar_perfil.setEnabled(bool(imp and not imp.virtual))
        self.dpi.setEnabled(bool(imp and imp.resolucoes))
        self.bandeja.setEnabled(self.bandeja.count()>1)
        estado="Sem impressora selecionada. PDF disponível."
        if self.imp.count()==1:
            estado="Nenhuma fila instalada foi encontrada. PDF disponível."
        if imp:
            estado=imp.estado+". "
            if imp.atual:
                x,y,o,dx,dy,esc,cop,cod=imp.atual
                estado+=f"Windows • {x:.1f} × {y:.1f} mm, {dx} dpi, {esc}%, {cop} cópia(s). "
                if abs(min(x,y)-100)<.35 and abs(max(x,y)-150)<.35 and esc==100:
                    self.orient.setCurrentIndex(int(o==2))
                else:
                    estado+="Preferência diferente. Para etiqueta, sugerimos 100 × 150 mm a 100%. "
            if imp.virtual:
                estado+="Fila virtual • use Exportar PDF."
            elif len(imp.bandejas)==1:
                estado+="Origem única • "+imp.bandejas[0][1]+"."
            pr=self.dados.obter("perfil/"+imp.nome,{})
            if pr:
                for cb,k in [(self.papel,"papel"),(self.dpi,"dpi"),(self.bandeja,"bandeja")]:
                    for i in range(cb.count()):
                        if cb.itemData(i)==(tuple(pr[k]) if isinstance(pr.get(k),list) else pr.get(k)):
                            cb.setCurrentIndex(i)
                            break
                self.orient.setCurrentIndex(int(pr.get("paisagem",False)))
                self.escala.setCurrentIndex(int(pr.get("ajustar",False)))
                self.por.setCurrentText(str(pr.get("por_face",1)))
                self.frente.setCurrentIndex(pr.get("duplex",1)-1)
                for w,k in zip(self.mm,("margem","x","y")):
                    w.setValue(pr[k])
                estado+=" Perfil local aplicado."
        if self.teste:
            self.escala.setCurrentIndex(0)
            self.escala.setEnabled(False)
            self.papel.setCurrentIndex(0)
            if not imp or not self.dados.obter("perfil/"+imp.nome):
                for a,k in zip(self.mm,("margem","x","y")):
                    a.setValue(getattr(self.ajuste_teste,k))
            estado+=" Régua a 100%. Ajuste a moldura abaixo."
        self.situacao.setText(estado)
        self.carregando=False
        self.agendar()

    def ler(self):
        return Opcoes(self.papel.currentData(),bool(self.orient.currentIndex()),bool(self.escala.currentIndex()),
                  *(sp.value() for sp in self.mm),self.copias.value(),int(self.por.currentText()),self.frente.currentIndex()+1)

    def guardar(self):
        imp=self.imp.currentData()
        if imp and self.plano and self.plano.dispositivo and not self.plano.erros and self.plano.revisado:
            prefs=asdict(self.ler())
            prefs.pop("copias")
            if self.teste:
                prefs["ajustar"]=bool(prefs["margem"]>2.5 or prefs["x"] or prefs["y"])
            prefs.update(dpi=self.dpi.currentData(),bandeja=self.bandeja.currentData())
            self.dados.definir("perfil/"+imp.nome,prefs)
            self.dados.log("EL007",acao="Perfil")
            self.situacao.setText("Perfil local salvo. Cópias e seleção sempre reiniciam.")
        else:
            self.mensagem("Aguarde a validação e escolha uma configuração compatível.",True)

    def restaurar(self):
        imp=self.imp.currentData()
        if imp and self.dados.obter("perfil/"+imp.nome):
            if not perguntar(self,"Remover o perfil local desta impressora e restaurar os padrões?"):
                return
            self.dados.definir("perfil/"+imp.nome,None)
            self.dados.log("EL007",acao="Restaurar")
        self.ajuste_teste=Ajuste()
        self.trocar()
        self.orient.setCurrentIndex(0)
        self.modo.setCurrentIndex(0)

    def completar_volume(self):
        if self.plano:
            refs=[str(list(self.lote.validos).index(r)+1) for r in self.plano.sel.volumes]
            self.modo.setCurrentText("Volumes")
            self.entrada.setText(",".join(refs))

    def mensagem(self,s,erro=False):
        import re
        from catalogo import CATALOGO
        cod=re.search(r"EL[0-9]{3}",s)
        self.codigo=cod[0] if cod else "EL212" if erro else "EL210"
        sinal(self.msg,("erro" if CATALOGO.get(self.codigo,("","","Erro"))[2]=="Erro" else "alerta") if erro else "rotulo")
        self.ajuda.setVisible(erro)
        self.msg.setText(s)

    def agendar(self):
        if self.carregando or self.fila:
            return
        if self.dialogo_confirmacao:
            self.dialogo_confirmacao.invalidar()
        if self.envio:
            self.dados.log("EL226",self.envio.chave)
        self.carregando=True
        imp=self.imp.currentData()
        grande=(min(self.papel.currentData())>=180 and not self.teste and not (imp and imp.termica)
                and not self.lote.complementares)
        if self.lote.complementares:
            self.por.setToolTip("Mantenha cada página do volume em uma folha independente.")
            self.frente.setToolTip("Volumes com complementos usam somente a frente de cada folha.")
        self.por.setEnabled(grande)
        self.frente.setEnabled(bool(grande and imp and imp.duplex and not imp.virtual))
        if not grande:
            self.por.setCurrentIndex(0)
        if not self.frente.isEnabled():
            self.frente.setCurrentIndex(0)
        self.carregando=False
        self.sujo=True
        self.enviar.setEnabled(False)
        self.pdf.setEnabled(False)
        self.detalhes.setEnabled(False)
        self.completar.hide()
        self.ant.setEnabled(False)
        self.prox.setEnabled(False)
        self.plano=None
        self.envio=None
        self.pix=None
        self.cabecalho.setText("Prévia da folha")
        self.cabecalho.setToolTip("")
        self.tela.setText("Atualizando a prévia…")
        self.tela.adjustSize()
        self.contagem.clear()
        self.detalhe.clear()
        self.face.clear()
        self.mensagem("Conferindo as opções…")
        if self.worker:
            self.worker.requestInterruption()
        self.timer.start(320)

    def revisar(self):
        if self.worker or not self.sujo:
            return
        self.sujo=False
        self.progress.hide()
        try:
            sel=selecionar(self.lote,self.modo.currentText(),self.entrada.text(),self.atual)
            op=self.ler()
            imp=self.imp.currentData()
            if self.teste:
                self.lote=lote_teste(Ajuste(op.margem,op.x,op.y))
                op=replace(op,margem=2.5,x=0,y=0,ajustar=False)
            args=(imp,op.papel,op.paisagem,self.bandeja.currentData(),op.duplex,self.dpi.currentData()) if imp else None
            self.worker=Revisao(self.lote,sel,op,args,self.real)
            self.worker.previa.connect(self.mostrar)
            self.worker.progresso.connect(self.progresso)
            self.worker.finished.connect(self.concluiu)
            self.worker.start()
        except ValueError as e:
            self.dados.log("EL214")
            self.mensagem("EL214 • "+str(e),True)
            self.tela.setText("Revise as opções")
            self.tela.adjustSize()

    def progresso(self,n,total,d):
        if not self.sujo:
            self.progress.show()
            self.progress.setRange(0,total)
            self.progress.setValue(n-1)
            self.mensagem(f"Conferindo face {n} de {total} • {d} dpi")

    def mostrar(self,p,png):
        if self.sujo or self.fechando:
            return
        self.plano=p
        self.indice=0
        self.pix=QPixmap()
        self.pix.loadFromData(png)
        self.contagem.setText(self.numeros())
        self.detalhe.setText(self.configuracao())
        self.completar.setVisible(bool(p.sel.faltantes))
        self.pintar()

    def numeros(self):
        p=self.plano
        s=p.sel
        if self.teste:
            return f"Calibração   •   {p.folhas} folha(s)"
        return (f"{len(s.volumes)} vol.  •  {len(s.indices)} pág. ({s.principais} principais + {s.extras} extras)  •  "
                f"{p.opc.copias} cópia(s)  •  {p.folhas} folha(s) estimadas")

    def configuracao(self):
        p=self.plano
        dispo=p.dispositivo
        w,h=p.opc.mm
        l,t,r,b=p.bordas
        m=self.mm[0].value()
        dpi=f"{dispo.dpi[0]} dpi" if dispo else "DPI do equipamento não confirmado"
        return (f"{w:g} × {h:g} mm  •  {p.escala:.2%}  •  {dpi}\n"
                f"Área segura {w-max(l,m)-max(r,m):.1f} × {h-max(t,m)-max(b,m):.1f} mm  •  "
                f"{p.opc.por_face} por face  •  {self.frente.currentText()}")

    def concluiu(self):
        w=self.worker
        self.worker=None
        w.deleteLater()
        if self.fechando:
            super().reject()
            return
        if self.sujo:
            self.revisar()
            return
        self.progress.hide()
        p=w.plano
        if w.falha or not p:
            self.dados.log("EL212")
            self.mensagem("EL212 • "+(w.falha or "Falha de conferência."),True)
            self.tela.setText("Revise a configuração")
            self.tela.adjustSize()
            return
        self.plano=p
        self.envio=Envio(p,w.args,self.dados,self.backend)
        self.envio.reimpressao=self.repetir
        if p.erros:
            from catalogo import classificar
            for motivo in p.erros:
                cod=classificar(motivo)
                self.dados.log("EL123" if cod=="EL111" else cod,self.envio.chave,decisao="bloqueado")
            self.dados.auditar(self.envio,"bloqueado",origem="Motor")
        if self.real and w.args:
            self.painel.escolhas[w.args[0].nome]=self.configuracao().replace("\n","  ·  ")
        if w.driver[:5] in CONSULTAS:
            self.dados.log(w.driver[:5],self.envio.chave)
        self.dados.log("EL212" if w.driver or p.erros else "EL211" if p.sel.faltantes else "EL210",self.envio.chave)
        if p.avisos:
            self.dados.log("EL213",self.envio.chave)
        self.detalhes.setEnabled(True)
        self.pintar()
        self.pdf.setEnabled(not p.erros)
        self.enviar.setEnabled(bool(p.dispositivo and not p.erros))
        avisos=self.alertas()
        estado=f"{len(p.resultados)} leituras aprovadas" if p.resultados else "Geometria conferida"
        if p.erros:
            estado="Bloqueado • "+p.erros[0]
        elif w.driver:
            estado=w.driver+" Apenas PDF disponível."
        elif p.avisos:
            estado=f"{len(p.avisos)} alerta(s) térmico(s). Veja a conferência antes da prova."
        elif p.sel.faltantes:
            estado=avisos[0]
        elif not self.teste and self.lote.modelo.avisos:
            estado=self.lote.modelo.avisos[0]
        codigo="EL212" if w.driver or p.erros else "EL213" if p.avisos else "EL211" if p.sel.faltantes else ""
        if self.reconferir and not w.driver and not p.erros:
            self.mensagem("EL222 • Revisão anterior sem validade. Confira o novo plano. "+estado,True)
        else:self.mensagem((codigo+" • " if codigo else "")+estado,bool(codigo))

    def alertas(self):
        p=self.plano
        if self.teste:
            return ["Página de teste • não contém dados de pedidos."]
        a=[]
        if p.sel.faltantes:
            a.append("Volume incompleto. Faltam as páginas "+", ".join(map(str,p.sel.faltantes))+".")
        if p.sel.modo!="Todas" or p.opc.copias>1 or getattr(self.parent(),"saida",None):
            a.append("Possível reimpressão. Não conte cópias como novos pedidos.")
        if self.lote.parcial:
            a.append("LOTE PARCIAL. Os retidos não serão enviados.")
        a.extend(self.lote.modelo.avisos)
        if any(r in p.sel.volumes for r,_ in self.lote.avisos):
            a.append("Há avisos nos volumes. Veja os detalhes da conferência.")
        if p.avisos:
            a.append(f"{len(p.avisos)} alerta(s) na simulação térmica. Faça uma prova física.")
        if p.opc.duplex!=1:
            a.append("Frente e verso somente em papel comum, sem adesivo.")
        if self.parent().ajuste!=Ajuste():
            a.append("A calibração da montagem já foi aplicada. Os ajustes desta tela são adicionais.")
        return a

    def pintar(self):
        p=self.plano
        if not p or not self.pix:
            return
        self.ant.setEnabled(not self.worker and self.indice>0)
        self.prox.setEnabled(not self.worker and self.indice+1<len(p.faces))
        self.face.setText(f"Face {self.indice+1}/{len(p.faces)}")
        detalhe=" · ".join(f"Pág. {j+1} / vol. {self.lote.paginas[j].volume} / {self.lote.paginas[j].tipo}" for j in p.faces[self.indice])
        self.cabecalho.setText("Calibração" if self.teste else detalhe)
        self.cabecalho.setWordWrap(True)
        self.cabecalho.setToolTip(detalhe)
        self.cabecalho.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        size=self.area.viewport().size()
        w,h=self.pix.width(),self.pix.height()
        f=max(.04,min((size.width()-24)/w,(size.height()-24)/h)*self.zoom)
        pix=self.pix.scaledToWidth(round(w*f),Qt.SmoothTransformation)
        if self.guias.isChecked():
            painter=QPainter(pix)
            a,b=p.opc.mm
            rx,ry=pix.width()/a,pix.height()/b
            for zona in [True,False]:
                bordas=p.bordas if zona else [max(self.mm[0].value(),v) for v in p.bordas]
                l,t,r,baixo=bordas
                if zona:
                    cor=QColor(210,50,30,100)
                    for box in [(0,0,l,b),(a-r,0,r,b),(0,0,a,t),(0,b-baixo,a,baixo)]:
                        x,y,c,d=box
                        painter.fillRect(QRectF(x*rx,y*ry,c*rx,d*ry),cor)
                else:
                    painter.setPen(QPen(QColor("#078475"),1.25,Qt.DashLine))
                    painter.drawRect(QRectF(l*rx,t*ry,(a-l-r)*rx,(b-t-baixo)*ry))
            painter.end()
        self.tela.setPixmap(pix)
        self.tela.resize(pix.size())

    def resizeEvent(self,e):
        super().resizeEvent(e)
        if hasattr(self,"tela"):
            QTimer.singleShot(0,self.pintar)

    def ampliar(self,d):
        self.zoom=max(.5,min(5,self.zoom+d)) if d else 1
        self.pintar()

    def navegar(self,n):
        if self.plano and not self.worker and 0<=self.indice+n<len(self.plano.faces):
            self.indice+=n
            self.pix.loadFromData(obter_previa(self.plano,self.indice))
            self.pintar()

    def informacoes(self):
        p=self.plano
        if not p:
            return
        d=QDialog(self)
        d.setWindowTitle("Conferência por página")
        d.resize(675,510)
        l=QVBoxLayout(d)
        area=QPlainTextEdit()
        area.setReadOnly(True)
        itens=[f"Pág. {j+1} • {self.lote.paginas[j].tipo} • {self.lote.paginas[j].estado} • {self.lote.paginas[j].motivo}" for j in p.sel.indices]
        area.setPlainText("\n".join([self.configuracao(),self.numeros(),*self.alertas(),*p.erros,*p.avisos,*itens,*p.resultados]))
        l.addWidget(area)
        l.addWidget(botao("Fechar",d.accept))
        d.exec()

    def resumo(self,fila):
        p=self.plano
        nome=self.imp.currentData().nome if fila else "Salvar PDF privado"
        s=f"{nome}\n{self.configuracao()}\n{self.numeros()}\nPáginas selecionadas • {p.sel.rotulo}\n"
        if p.resultados or p.avisos:
            s+=f"Leitura nominal aprovada • {len(p.resultados)+len(p.avisos)} verificações. "
        s+="Leitura física pendente.\n"+"\n".join(self.alertas())
        if fila:
            s+=f"\nEtiqLoja {VERSAO} • Não expedir."
            s+="\n\nConfira o rolo e a fila. O Windows pode imprimir assim que você confirmar."
            s+="\nAntes do lote, teste uma página. Se sair espelhada, pare e use Exportar PDF."
        return s

    def exportar(self):
        p=self.plano
        if self.perfil or not p or not p.revisado or p.erros:
            return
        if not perguntar(self,self.resumo(False),"Salvar PDF"):
            self.envio.registrar("Cancelado","Geração")
            return
        reimp=p.sel.modo!="Todas"
        tipo="Calibracao" if self.teste else "Reimpressao" if reimp else "Lote"
        if self.lote.parcial:
            tipo+="_PARCIAL"
        a,b=p.opc.mm
        try:
            arq=gravar(self.parent().destino_para(self.teste,reimp),f"{tipo}_{a:g}x{b:g}",p.exportar())
            self.parent().registrar_saida(arq)
            self.envio.registrar("PDF gerado","Calibração" if self.teste else "Reimpressão" if reimp else "Geração")
            self.associar()
            self.mensagem("Salvo em "+str(arq))
        except (OSError,ValueError,sqlite3.Error):
            self.mensagem("EL202 • Confira a pasta e o histórico antes de tentar novamente.",True)
            self.envio.registrar("Erro","Falha ao gravar")

    def associar(self):
        if not self.teste and self.envio.evento:
            self.dados.sessoes[self.envio.evento]=self.parent().sessao

    def bloqueio(self):
        imp=self.imp.currentData()
        return self.painel.beta.bloqueio(imp.nome) if hasattr(imp,"nome") else ""

    def proteger(self):
        msg=self.bloqueio()
        self.enviar.suspender(bool(msg))
        if msg and not self.fila:
            self.mensagem(msg,True)
            if self.dialogo_confirmacao:
                self.dialogo_confirmacao.invalidar()
                self.dialogo_confirmacao.aviso.setText(msg)
        elif not msg and self.msg.text() in (mdk.ABERTA_MSG,"Tampa desconhecida. Verifique o diagnóstico antes de imprimir."):
            self.mensagem("Revise a seleção antes de confirmar. Nada enviado.")

    def imprimir(self):
        if self.bloqueio():
            self.proteger()
            return
        if self.autorizando or self.perfil or self.consultando or self.fila or not self.envio or self.envio.usado or not self.enviar.isEnabled():
            return
        self.enviar.setEnabled(False)
        if self.real:
            self.consultando=True
            self.controles.setEnabled(False)
            self.pdf.setEnabled(False)
            self.sair.setEnabled(False)
            self.mensagem("Verificando a fila antes da confirmação…")
            try:
                ids=self.dados.pendentes()
            except (OSError,sqlite3.Error):
                ids={}
                self.dados.falha_registro=True
            self.ids_revisao=ids
            self.sonda.iniciar({"nome":self.imp.currentData().nome,"ids":ids,"identificar_mdk":self.painel.beta.ativo()})
            return
        self.confirmar_envio()

    def confirmar_envio(self,r=None):
        if self.bloqueio():
            self.proteger()
            self.reabilitar()
            return
        if self.imp.currentData().nome.casefold()=="mdk-006":
            beta=self.painel.beta
            beta.sincronizar()
            self.perfil_mdk=(beta.vinculo,beta.token)
            if beta.falha_perfil or (beta.vinculo and (self.bloqueio() or beta.uid!=beta.vinculo
                    or beta.painel.nome!=mdk.MODELO or (self.real and not mdk.livre(r or {})))):
                self.mensagem("EL325 • Confira o diagnóstico e a fila antes de confirmar.",True)
                self.reabilitar()
                return
        resumo=self.resumo(True)
        if r is not None:
            resumo+=f"\nWindows • {r['estado']} • {r['quantidade']} trabalho(s) • {r['hora'][11:19]}."
        if self.repetir or self.plano.sel.faltantes or (r and r["quantidade"]):
            resumo+="\nConfira a fila e as folhas já produzidas antes de prosseguir. Não repita páginas prontas."
        if self.dados.falha_registro:
            resumo+="\nEL401 • Registro local indisponível. Confira manualmente a fila antes de continuar."
        envio=self.envio
        if self.autorizando or self.fila or not envio or envio.usado:return
        self.permissao=None
        self.consulta_revisada=r
        self.estado_revisado=estado_fila(r)
        self.riscos=avisos_plano(self,r)
        self.snapshot=assinatura(self,r)
        self.revisao_envio=envio
        self.codigos=tuple(a.codigo for a in self.riscos)
        if not self.snapshot:
            envio.dados.auditar(envio,"bloqueado",origem="Motor")
            self.mensagem("EL224 • Refaça a validação antes de enviar.",True)
            return
        self.reconferir=False
        self.autorizando=True
        self.dados.log("EL227",envio.chave)
        for cod in set(self.codigos):self.dados.log(cod,envio.chave,acao="Revisar")
        envio.parametros_revisao=contexto(self)
        try:
            aceita=perguntar(self,resumo,"Confirmar envio à fila")
        except Exception:
            self.autorizando=False
            self.dados.log("EL124",envio.chave,decisao="bloqueado")
            self.mensagem("EL124 • Não foi possível abrir a prévia. Nada enviado.",True)
            self.reabilitar()
            return
        self.autorizando=False
        if not self.snapshot or self.snapshot!=assinatura(self,r):
            self.invalidar()
            return
        if not aceita:
            self.snapshot=None
            self.pdf.setEnabled(True)
            registrado=self.dados.auditar(envio,"recusado",self.codigos)
            envio.executar(False)
            self.mensagem("Envio cancelado. Nada foi enviado à fila." if registrado else "EL402 • Cancelado sem registro completo. Nada enviado.",not registrado)
            QTimer.singleShot(700,self.reabilitar)
            return
        # Preservar a decisão humana mesmo quando a última leitura a invalidar.
        if not self.dados.auditar(envio,"aceito",self.codigos):
            self.bloquear_registro()
            return
        if self.real:
            self.consultando=True
            self.ultima_consulta=True
            self.controles.setEnabled(False)
            self.sair.setEnabled(False)
            self.mensagem("Conferindo se a fila e o perfil continuam iguais…")
            # Não iniciar uma leitura periódica entre o aceite e a reserva.
            # Nenhuma reserva alheia ou leitura já iniciada é interrompida.
            beta=self.painel.beta
            if self.imp.currentData().nome.casefold()=="mdk-006":
                beta.consulta_final=True
            try:
                self.sonda.iniciar({"nome":self.imp.currentData().nome,"ids":self.ids_revisao,"identificar_mdk":beta.ativo()})
            except OSError:
                self.consultada({"erro":"EL303"})
            return
        self.permissao=self.snapshot
        self.despachar()

    def invalidar(self):
        self.reconferir=True
        self.permissao=None
        self.dados.auditar(self.revisao_envio,"invalidado",self.codigos,origem="Motor")
        self.snapshot=None
        self.controles.setEnabled(True)
        self.sair.setEnabled(True)
        self.agendar()
        self.mensagem("EL222 • A seleção ou a fila mudou. Revise novamente.",True)

    def despachar(self):
        if self.consultando or self.ultima_consulta or self.fila or not self.snapshot or self.permissao!=self.snapshot:return
        self.permissao=None
        if self.snapshot!=assinatura(self,self.consulta_revisada):
            self.invalidar()
            return
        if self.imp.currentData().nome.casefold()=="mdk-006":
            try:
                self.reserva_mdk=mdk.Reserva()
                self.turno_mdk=mdk.Reserva(".turno")
                self.sinal_mdk=mdk.Reserva(".envio")
            except OSError:
                self.liberar_mdk()
                self.invalidar()
                self.dados.log("EL324",decisao="bloqueado")
                self.mensagem("EL324 • Acesso à MDK indisponível. Nada enviado. Aguarde e revise novamente.",True)
                return
            beta=self.painel.beta
            beta.barreira=True
            beta.sincronizar()
            if beta.falha_perfil or (beta.vinculo,beta.token)!=self.perfil_mdk or self.bloqueio():
                self.recusar_mdk()
                return
            if beta.vinculo:
                if (beta.uid!=beta.vinculo or beta.painel.nome!=mdk.MODELO or not beta.token
                        or (self.real and mdk.identidade(self.consulta_revisada)!=beta.uid)):
                    self.recusar_mdk()
                    return
                # A reserva externa permanece contínua. O filho obtém a interna durante a E/S.
                self.reserva_mdk.fechar()
                self.reserva_mdk=None
                self.ultima_consulta=True
                self.sair.setEnabled(False)
                self.controles.setEnabled(False)
                self.mensagem("Conferindo a tampa antes do envio…")
                beta.iniciar(pre=self.apos_leitura)
                return
        self.iniciar_fila()

    def recusar_mdk(self):
        self.ultima_consulta=False
        self.liberar_mdk()
        self.invalidar()
        self.dados.log("EL325",decisao="bloqueado")
        self.mensagem("EL325 • "+(self.bloqueio() or "Leitura não confirmada. Revise novamente.")+" Nada enviado.",True)

    def apos_leitura(self,ok):
        if not self.ultima_consulta or not self.turno_mdk:return
        self.ultima_consulta=False
        beta=self.painel.beta
        try:
            self.reserva_mdk=mdk.Reserva()
            ok=(ok and self.snapshot and self.snapshot==assinatura(self,self.consulta_revisada)
                and self.perfil_mdk==beta.perfil() and not self.bloqueio() and beta.estado=="fechada"
                and beta.uid==self.perfil_mdk[0] and time.monotonic()-beta.inicio<4.5)
        except (ValueError,TypeError,sqlite3.Error,OSError):
            ok=False
        if not ok:
            self.recusar_mdk()
            return
        self.iniciar_fila()

    def iniciar_fila(self):
        if self.turno_mdk:
            beta=self.painel.beta
            beta.envio=True
            beta.livre=False
            beta.invalidar("Envio em andamento.")
        self.snapshot=None
        if not self.dados.auditar(self.envio,"solicitado",origem="Aplicativo"):
            self.bloquear_registro()
            return
        self.controles.setEnabled(False)
        self.sair.setEnabled(False)
        self.pdf.setEnabled(False)
        self.ant.setEnabled(False)
        self.prox.setEnabled(False)
        self.mensagem("Enviando à fila. Aguarde sem repetir a operação.")
        self.fila=TrabalhoFila(self.envio)
        self.fila.finished.connect(self.enviado)
        if self.real:
            self.observacao.start()
        self.fila.start()

    def liberar_mdk(self):
        if self.sinal_mdk:
            self.sinal_mdk.fechar()
            self.sinal_mdk=None
        if self.turno_mdk:
            self.turno_mdk.fechar()
            self.turno_mdk=None
            beta=self.painel.beta
            beta.barreira=beta.envio=False
            beta.rever=time.monotonic()+3
            beta.desenhar()
        if self.reserva_mdk:
            self.reserva_mdk.fechar()
            self.reserva_mdk=None

    def bloquear_registro(self):
        self.liberar_mdk()
        self.snapshot=self.permissao=None
        self.dados.log("EL402",self.envio.chave,decisao="bloqueado")
        self.mensagem("EL402 • Envio bloqueado. Confira o armazenamento e reabra a revisão.",True)
        self.sair.setEnabled(True)
        self.controles.setEnabled(True)
        self.pdf.setEnabled(True)
        QTimer.singleShot(700,self.reabilitar)

    def reabilitar(self):
        if self.envio and not self.envio.usado and self.plano and self.plano.dispositivo and not self.plano.erros:
            self.enviar.setEnabled(True)

    def enviado(self):
        self.liberar_mdk()
        self.observacao.stop()
        ok=self.fila.ok
        self.dados.auditar(self.envio,"registrado" if ok else "incerto",origem="Windows" if self.backend is None else "Simulação")
        self.fila.deleteLater()
        self.fila=None
        self.associar()
        aviso=" EL401 • Confira o histórico local." if self.dados.falha_registro else ""
        self.mensagem(("Aceito pelo Windows. " if ok else "EL311 • Envio incerto. ")+INCERTO+aviso,not ok)
        if self.real:
            self.painel.atualizar()
        self.sair.setEnabled(True)
        self.pdf.setEnabled(True)
        self.pintar()

    def reject(self):
        if self.fila or self.ultima_consulta:
            return
        self.snapshot=self.permissao=None
        self.sonda.parar()
        self.timer.stop()
        if self.worker:
            self.fechando=True
            self.worker.requestInterruption()
            self.setEnabled(False)
            self.mensagem("Encerrando a conferência em andamento…")
            return
        super().reject()
