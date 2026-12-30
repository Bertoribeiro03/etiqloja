"""Regressões da prova espelhada. GDI só desenha em uma superfície de memória."""
import ctypes as c
from contextlib import contextmanager, nullcontext
from dataclasses import replace
from io import BytesIO
import struct
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

import windows_print as win
from estudio import lote_teste, obter_previa
from plano import Opcoes, construir, conferir_plano, selecionar, imagens_fila


def dispositivo(tamanho):
    return win.Dispositivo((203,203), tamanho, (0,0,0,0), (0,0),
                           tuple(n*25.4/203 for n in tamanho))


def assimetrica(tamanho):
    im=Image.new("L",tamanho,255)
    d=ImageDraw.Draw(im)
    d.text((14,9),"TOPO  F  123 >",fill=0)
    d.polygon([(8,40),(47,50),(8,57)],fill=31)
    for canto,tom in zip(((0,0),(-1,0),(0,-1),(-1,-1)),(0,83,157,213)):
        im.putpixel(canto,tom)
    return im


@contextmanager
def tela_em_memoria(tamanho):
    """Destino RGB de 32 bits independente da paleta e da ordem das linhas da fonte."""
    largura,altura=tamanho
    criar=win.api(win.gdi,"CreateCompatibleDC",win.P,win.P)
    secao=win.api(win.gdi,"CreateDIBSection",win.P,win.P,win.P,win.D,win.P,win.P,win.D)
    selecionar_obj=win.api(win.gdi,"SelectObject",win.P,win.P,win.P)
    liberar=win.api(win.gdi,"DeleteObject",win.I,win.P)
    flush=win.api(win.gdi,"GdiFlush",win.I)
    cab=struct.pack("<IiiHHIIiiII",40,largura,-altura,1,32,0,0,0,0,0,0)
    dc=criar(None)
    if not dc:
        raise c.WinError()
    ptr=win.P()
    bitmap=anterior=None
    try:
        bitmap=secao(dc,cab,0,c.byref(ptr),None,0)
        if not bitmap or not ptr.value:
            raise c.WinError()
        anterior=selecionar_obj(dc,bitmap)
        if not anterior:
            raise c.WinError()

        def ler():
            if not flush():
                raise c.WinError()
            pixels=c.string_at(ptr,4*largura*altura)
            return Image.frombytes("RGB",tamanho,pixels,"raw","BGRX")
        yield dc,ler
    finally:
        if anterior:
            selecionar_obj(dc,anterior)
        if bitmap:
            liberar(bitmap)
        win.excluir(dc)


class OrientacaoGDI(unittest.TestCase):
    def setUp(self):
        for nome in ("iniciar","pagina","fim_pag","fim","abortar","abrir","criar"):
            self.enterContext(patch.object(win,nome,side_effect=AssertionError("Fila proibida")))

    def conferir_desenho(self,im):
        with tela_em_memoria(im.size) as (dc,ler):
            win.transferir(dc,im,dispositivo(im.size))
            obtida=ler()
        base=im.convert("RGB")
        self.assertTrue(obtida==base,"A imagem exibida pelo GDI diverge da prévia")
        for transformacao in Image.Transpose:
            self.assertFalse(obtida==base.transpose(transformacao),transformacao.name)

    def test_gdi_real_em_memoria_sem_reflexao_ou_giro(self):
        for tamanho in ((799,1199),(1199,799),(97,97)):
            with self.subTest(tamanho=tamanho):
                self.conferir_desenho(assimetrica(tamanho))

    def test_previa_calibracao_igual_ao_raster_e_ao_gdi(self):
        lote=lote_teste()
        for girar in (False,True):
            dev=dispositivo((1199,799) if girar else (799,1199))
            p=conferir_plano(construir(lote,selecionar(lote),Opcoes(paisagem=girar),dev))
            self.assertFalse(p.erros,p.erros)
            previa=Image.open(BytesIO(obter_previa(p,0)))
            im,=imagens_fila(p)
            self.assertTrue(im==previa.copy())
            self.conferir_desenho(im)

    def test_dib_positivo_linhas_paleta_padding_e_extensoes(self):
        for largura in (5,6,7,8,799):
            with self.subTest(largura=largura):
                altura=3
                im=Image.frombytes("L",(largura,altura),bytes(i%251 for i in range(largura*altura)))
                dev=replace(dispositivo(im.size),deslocamento=(2,1))
                with patch.object(win,"desenhar",return_value=altura) as draw:
                    win.transferir(77,im,dev)
                draw.assert_called_once()
                args=draw.call_args.args
                self.assertEqual(args[:9],(77,-2,-1,largura,altura,0,0,largura,altura))
                self.assertEqual(args[11:],(0,0x00CC0020))
                raw,cab=args[9:11]
                padding=(-largura)%4
                self.assertEqual(struct.unpack("<IiiHHIIiiII",cab[:40]),
                                 (40,largura,altura,1,8,0,(largura+padding)*altura,0,0,256,0))
                self.assertEqual(cab[40:],b"".join(bytes((v,v,v,0)) for v in range(256)))
                linhas=[im.crop((0,y,largura,y+1)).tobytes()+bytes(padding) for y in (2,1,0)]
                self.assertEqual(raw,b"".join(linhas))

    def test_eixos_invertidos_rotacionados_ou_indisponiveis(self):
        dev=dispositivo((799,1199))
        with patch.object(win,"layout_dc",return_value=0) as layout, \
             patch.object(win,"mapear_pontos",return_value=1) as mapa:
            win.verificar_eixos(88,dev)
            for valor in (1,0xffffffff):
                layout.return_value=valor
                with self.assertRaisesRegex(ValueError,"PDF"):
                    win.verificar_eixos(88,dev)
            layout.return_value=0
            mapa.return_value=0
            with self.assertRaisesRegex(ValueError,"PDF"):
                win.verificar_eixos(88,dev)
            for ponto,x,y in ((1,-798,0),(2,0,-1198),(1,0,798),(1,399,0),(0,1,0)):
                def alterar(dc,pts,n):
                    pts[ponto].x=x
                    pts[ponto].y=y
                    return 1
                mapa.side_effect=alterar
                with self.assertRaisesRegex(ValueError,"PDF"):
                    win.verificar_eixos(88,dev)

    def test_transferencia_recusada_parcial_ou_negativa_aborta_sem_repetir(self):
        im=assimetrica((97,97))
        dev=dispositivo(im.size)
        for linhas in (0,50,-97,98):
            with self.subTest(linhas=linhas), \
                 patch.object(win,"preparar",return_value=nullcontext((88,dev))), \
                 patch.object(win,"layout_dc",return_value=0), \
                 patch.object(win,"mapear_pontos",return_value=1), \
                 patch.object(win,"iniciar",return_value=1) as iniciar, \
                 patch.object(win,"pagina",return_value=1), \
                 patch.object(win,"desenhar",return_value=linhas) as desenhar, \
                 patch.object(win,"abortar") as abortar:
                with self.assertRaisesRegex(OSError,"Transferência"):
                    win.enviar_gdi((),dev,[im,im])
                iniciar.assert_called_once()
                desenhar.assert_called_once()
                abortar.assert_called_once_with(88)

    def test_eixos_alterados_ao_abrir_pagina_impedem_desenho(self):
        im=assimetrica((97,97))
        dev=dispositivo(im.size)
        with patch.object(win,"preparar",return_value=nullcontext((88,dev))), \
             patch.object(win,"layout_dc",return_value=1), \
             patch.object(win,"iniciar",return_value=1), \
             patch.object(win,"pagina",return_value=1), \
             patch.object(win,"desenhar") as desenhar, \
             patch.object(win,"abortar") as abortar:
            with self.assertRaisesRegex(ValueError,"PDF"):
                win.enviar_gdi((),dev,[im])
            desenhar.assert_not_called()
            abortar.assert_called_once_with(88)
