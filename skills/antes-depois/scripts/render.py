"""Etapas 2 e 3: gera a prévia ou o vídeo a partir de _CLAUDE/plano.json (estilos "anotacoes" e "mapa").

Uso:
  python render.py <caso> --previa     imagem(ns) com as marcações, zonas do Reels e ordem
  python render.py <caso> --teste      vídeo curto para conferir no celular
  python render.py <caso>              vídeo completo 1080x1920 30 fps
Saídas versionadas em _CLAUDE/ (previa_vNN.jpg, render/teste_vNN.mp4, render/antes-depois_vNN.mp4)
e uma folha de contato de cada vídeo. No Claude do celular, o resultado também vai para a pasta de entrega,
e o vídeo é desenhado em etapas de uns 45 s (--limite): se a saída disser CONTINUA, rode de novo.

O quadro sempre sai do arquivo ORIGINAL (foto ou vídeo) com a transformação gravada pelo preparar.py,
composta com a câmera virtual do plano: zoom não perde nitidez.
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from comum import (FONTES, FPS, H, NUVEM, W, ZONAS, entregar, entrelinha, ffmpeg, fonte, gravar_json, ler_json,
                   pasta_trabalho, proxima_versao, utf8)

SS = 2  # desenho em 2x e redução: traço e texto suaves
TRACO, PONTO, SETA = 4.5, 7.5, 16.0
DUR_TRACO, PONTILHADO = 0.7, 9.0
COR_AREA = (232, 72, 58)  # vermelho das áreas do estilo mapa
CPS = 18.0                # letras por segundo do texto digitado


# ---------- geometria ----------

def suavizar(pts, fechado=False):
    pts = [np.asarray(p, float) for p in pts]
    if fechado:
        pts = pts + [pts[0]]
    if len(pts) < 3:
        return np.array([pts[0] + (pts[-1] - pts[0]) * t for t in np.linspace(0, 1, 24)])
    ext = ([pts[-2]] if fechado else [2 * pts[0] - pts[1]]) + pts + ([pts[1]] if fechado else [2 * pts[-1] - pts[-2]])
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for t in np.linspace(0, 1, 10, endpoint=False):
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1])
    return np.array(out)


def parcial(dens, f):
    if f <= 0:
        return dens[:1]
    seg = np.linalg.norm(np.diff(dens, axis=0), axis=1)
    acc = np.r_[0, np.cumsum(seg)]
    alvo = acc[-1] * min(f, 1.0)
    k = int(np.searchsorted(acc, alvo))
    if k >= len(dens):
        return dens
    if k == 0:
        return dens[:1]
    t = (alvo - acc[k - 1]) / max(seg[k - 1], 1e-9)
    return np.vstack([dens[:k], dens[k - 1] + (dens[k] - dens[k - 1]) * t])


def ponta(draw, pts, tam, alfa=255):
    if len(pts) < 2:
        return
    fim = pts[-1]
    d = fim - pts[max(0, len(pts) - 4)]
    d = d / (np.linalg.norm(d) + 1e-9)
    n = np.array([-d[1], d[0]])
    a, b = fim + d * tam * 0.55, fim - d * tam * 0.45
    draw.polygon([tuple(a * SS), tuple((b + n * tam * 0.45) * SS), tuple((b - n * tam * 0.45) * SS)], fill=(255, 255, 255, alfa))


def linha(draw, pts, larg, alfa=255):
    if len(pts) < 2:
        return
    xy = [tuple(p * SS) for p in pts]
    draw.line(xy, fill=(255, 255, 255, alfa), width=int(larg * SS), joint="curve")
    r = larg * SS / 2
    for x, y in (xy[0], xy[-1]):
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, alfa))


def pontilhado(draw, dens, f, alfa=235, seta=True):
    seg = np.linalg.norm(np.diff(dens, axis=0), axis=1)
    acc = np.r_[0, np.cumsum(seg)]
    limite = acc[-1] * min(f, 1.0)
    r = 1.9 * SS
    for s in np.arange(0, limite, PONTILHADO):
        x, y = ponto_em(dens, acc, s) * SS  # pontinhos sempre com o mesmo espaço
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, alfa))
    if f >= 1 and seta:
        ponta(draw, dens, 11, alfa)


def ponto_em(dens, acc, s):
    """Ponto do caminho no comprimento s (interpolado entre os pontos vizinhos)."""
    i = int(np.clip(np.searchsorted(acc, s, "right"), 1, len(dens) - 1))
    k = (s - acc[i - 1]) / max(acc[i] - acc[i - 1], 1e-9)
    return dens[i - 1] + (dens[i] - dens[i - 1]) * min(max(k, 0.0), 1.0)


def tracejar(draw, dens, f, cor=(255, 255, 255), alfa=255, larg=3.5, traco=13.0, vao=8.0, seta=False, redondo=False):
    """Tracejado (traços curtos) ao longo do caminho, até a fração f; seta no fim quando completo."""
    seg = np.linalg.norm(np.diff(dens, axis=0), axis=1)
    acc = np.r_[0, np.cumsum(seg)]
    limite = acc[-1] * min(f, 1.0)
    s0 = 0.0
    while s0 < limite:
        s1 = min(s0 + traco, limite)
        # o traço começa e termina exatamente em s0 e s1 (antes, em trechos retos longos, os pontos
        # vizinhos alongavam cada traço até fechar o vão e a linha parecia contínua)
        i0, i1 = int(np.searchsorted(acc, s0, "right")), int(np.searchsorted(acc, s1, "left"))
        meio = [dens[i] for i in range(i0, i1) if 0 < i < len(dens)]
        pts = [ponto_em(dens, acc, s0)] + meio + [ponto_em(dens, acc, s1)]
        if len(pts) >= 2:
            draw.line([tuple(q * SS) for q in pts], fill=(*cor, alfa), width=int(larg * SS), joint="curve")
            if redondo:  # pontas arredondadas (traço de caneta, estilo contorno)
                r = larg * SS / 2
                for q in (pts[0], pts[-1]):
                    x, y = q * SS
                    draw.ellipse([x - r, y - r, x + r, y + r], fill=(*cor, alfa))
        s0 += traco + vao
    if f >= 1 and seta and len(dens) >= 2:
        fim = dens[-1]
        d = fim - dens[max(0, len(dens) - 4)]
        d = d / (np.linalg.norm(d) + 1e-9)
        n = np.array([-d[1], d[0]])
        a, b = fim + d * 8, fim - d * 6
        draw.polygon([tuple(a * SS), tuple((b + n * 7) * SS), tuple((b - n * 7) * SS)], fill=(*cor, alfa))


def reta_densa(pts):
    pts = np.array(pts, float)  # trechos retos: o "L" mantém os cantos
    return np.vstack([np.linspace(a, b, 20) for a, b in zip(pts[:-1], pts[1:])])


def bolinha(draw, p, raio=PONTO, alfa=255, cor=(255, 255, 255)):
    x, y = np.array(p) * SS
    draw.ellipse([x - raio * SS, y - raio * SS, x + raio * SS, y + raio * SS], fill=(*cor, alfa))


def pontinhos(draw, pts, f, raio, cor=(255, 255, 255)):
    """Os pontinhos do Botox, entrando um a um da esquerda para a direita."""
    for q in pts[:math.ceil(round(len(pts) * min(f, 1.0), 3))]:
        bolinha(draw, q, raio, cor=cor)


_SPRITES = {}


def sprite_realce(linhas, papel, cx, topo):
    """Sombra pequena e macia logo atrás das letras (2 px para baixo, desfoque curto): separa o texto
    da pele sem escurecer a imagem nem virar mancha (estilo doses)."""
    chave = ("realce", tuple(linhas), papel)
    if chave not in _SPRITES:
        _, al, folga = sprite(linhas, papel)
        m = 10
        a = np.pad(al, m)
        a = np.roll(a, 2, axis=0)  # a luz vem de cima
        a = cv2.GaussianBlur(a, (0, 0), 2.6)
        a = np.clip(a * 1.15, 0, 1).astype(np.float32)
        _SPRITES[chave] = (np.zeros(a.shape + (3,), np.float32), a, folga + m)
    prgb, a, deslocado = _SPRITES[chave]
    h, w = a.shape
    return prgb, a, int(round(cx - w / 2)), int(round(topo - deslocado))


COR_SOMBRA = np.array([34, 25, 20], np.float32) / 255  # marrom bem escuro: some na pele e na parede melhor que o preto


def sombra_das_letras(a, nivel):
    """Sombra leve e rente às letras, um pouco mais presente quando o fundo é claro (0 = escuro, 1 = parede
    branca). Nunca vira mancha em volta do texto (dono, 07/12): quem segura a leitura é o peso da letra."""
    return np.clip(cv2.GaussianBlur(np.roll(a, 1, axis=0), (0, 0), 2.2) * (0.16 + 0.29 * nivel), 0, 1)


def nivel_do_fundo(img, linhas, papel, cx, topo):
    """Quanto o fundo atrás do texto é claro (0 a 1): diz a força da sombra."""
    f = fonte(papel)
    larg = max([f.getlength(l) for l in linhas] + [1])
    x0, x1 = int(max(0, cx - larg / 2)), int(min(W, cx + larg / 2))
    y0, y1 = int(max(0, topo)), int(min(H, topo + entrelinha(papel) * len(linhas)))
    if x1 <= x0 or y1 <= y0:
        return 0.5
    claro = float(np.percentile(cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY), 80))
    return round(min(max((claro - 80) / 110, 0.0), 1.0), 2)


def sprite(linhas, papel, forte=False, nivel=None):
    """Bloco de texto com sombra, pronto em 1x: (rgb pré-multiplicado, alpha, folga). Com 'nivel', a sombra
    é a que o fundo pede (sombra_das_letras)."""
    chave = (tuple(linhas), papel, forte, nivel)
    if chave in _SPRITES:
        return _SPRITES[chave]
    f = fonte(papel, SS)
    passo = entrelinha(papel) * SS
    larg = max([f.getbbox(l)[2] for l in linhas if l] + [1])
    folga = (24 if nivel is None else 44) * SS
    w, h = int(larg + 2 * folga), int(passo * len(linhas) + 2 * folga)
    sombra, claro = Image.new("L", (w, h), 0), Image.new("L", (w, h), 0)
    ds, dc = ImageDraw.Draw(sombra), ImageDraw.Draw(claro)
    for i, l in enumerate(linhas):
        y = folga + i * passo
        ds.text((w / 2, y + SS), l, font=f, fill=255, anchor="ma")
        dc.text((w / 2, y), l, font=f, fill=255, anchor="ma")
    w1, h1 = w // SS, h // SS
    if nivel is not None:
        ca = np.asarray(claro.resize((w1, h1), Image.LANCZOS), np.float32) / 255
        sa = sombra_das_letras(ca, nivel)
        _SPRITES[chave] = (ca[..., None] + COR_SOMBRA * (sa * (1 - ca))[..., None], ca + sa * (1 - ca), folga // SS)
        return _SPRITES[chave]
    sombra = sombra.filter(ImageFilter.GaussianBlur((10 if forte else 6) * SS / 2))
    sa = np.asarray(sombra.resize((w1, h1), Image.LANCZOS), np.float32) / 255 * (0.55 if forte else 0.35)
    ca = np.asarray(claro.resize((w1, h1), Image.LANCZOS), np.float32) / 255
    a = ca + sa * (1 - ca)
    rgb = np.repeat(ca[..., None], 3, axis=2)  # branco pré-multiplicado; sombra preta não soma cor
    _SPRITES[chave] = (rgb, a, folga // SS)
    return _SPRITES[chave]


ESTRELA = "\u2728"
COR_CAIXA, OPAC_CAIXA, COR_ESTRELA = (36, 36, 36), 0.74, (255, 204, 64)


def estrela4(d, cx, cy, r, cor):
    pts = []
    for j in range(8):
        ang = -math.pi / 2 + j * math.pi / 4
        rr = r if j % 2 == 0 else r * 0.3
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    d.polygon(pts, fill=cor)


def brilho(d, x, cy, tam, cor):
    """O ✨ desenhado (a fonte não tem emoji): uma estrela grande e duas pequenas em 0,95 do tamanho."""
    estrela4(d, x + 0.40 * tam, cy + 0.10 * tam, 0.34 * tam, cor)
    estrela4(d, x + 0.78 * tam, cy - 0.26 * tam, 0.16 * tam, cor)
    estrela4(d, x + 0.80 * tam, cy + 0.30 * tam, 0.11 * tam, cor)


def sprite_caixa(linhas, papel):
    """Frase em caixa escura translúcida (estilo contorno): (rgb pré-multiplicado, alpha, folga=0)."""
    chave = ("caixa", tuple(linhas), papel)
    if chave in _SPRITES:
        return _SPRITES[chave]
    f = fonte(papel, SS)
    tam = FONTES[papel][1] * SS
    le = 0.95 * tam
    medir = lambda l: sum(f.getlength(p) for p in l.split(ESTRELA)) + le * (l.count(ESTRELA))
    passo, px, py = tam * 1.22, 0.42 * tam, 0.28 * tam
    w = int(max(medir(l) for l in linhas) + 2 * px)
    h = int(passo * len(linhas) + 2 * py)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, h - 1], fill=(*COR_CAIXA, int(255 * OPAC_CAIXA)))
    cap = -f.getbbox("H", anchor="ls")[1]
    for i, l in enumerate(linhas):
        cy = py + passo * (i + 0.5)
        x = (w - medir(l)) / 2
        for j, parte in enumerate(l.split(ESTRELA)):
            if j:
                brilho(d, x, cy, tam, (*COR_ESTRELA, 255))
                x += le
            if parte:
                d.text((x, cy + cap / 2), parte, font=f, fill=(255, 255, 255, 255), anchor="ls")
                x += f.getlength(parte)
    arr = np.asarray(img.reduce(SS), np.float32) / 255
    a = arr[..., 3].copy()
    _SPRITES[chave] = (arr[..., :3] * a[..., None], a, 0)
    return _SPRITES[chave]


def sprite_brilho(linhas, papel, nivel=0.0):
    """Frase solta com o ✨ desenhado (estilo foco): branca, com uma sombra pequena e macia logo atrás
    (2 px para baixo, desfoque curto), sem caixa. (rgb pré-multiplicado, alpha, folga)."""
    chave = ("brilho", tuple(linhas), papel, nivel)
    if chave in _SPRITES:
        return _SPRITES[chave]
    f = fonte(papel, SS)
    tam = FONTES[papel][1] * SS
    le = 0.95 * tam
    medir = lambda l: sum(f.getlength(p) for p in l.split(ESTRELA)) + le * l.count(ESTRELA)
    passo, folga = tam * 1.08, 44 * SS
    w = int(max(medir(l) for l in linhas) + 2 * folga)
    h = int(passo * len(linhas) + 2 * folga)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cap = -f.getbbox("H", anchor="ls")[1]
    for i, l in enumerate(linhas):
        cy = folga + passo * (i + 0.5)
        x = (w - medir(l)) / 2
        for j, parte in enumerate(l.split(ESTRELA)):
            if j:
                brilho(d, x, cy, tam, (*COR_ESTRELA, 255))
                x += le
            if parte:
                d.text((x, cy + cap / 2), parte, font=f, fill=(255, 255, 255, 255), anchor="ls")
                x += f.getlength(parte)
    arr = np.asarray(img.reduce(SS), np.float32) / 255
    a = arr[..., 3].copy()
    s = sombra_das_letras(a, nivel)
    A = a + s * (1 - a)
    _SPRITES[chave] = (arr[..., :3] * a[..., None] + COR_SOMBRA * (s * (1 - a))[..., None], A, folga // SS)
    return _SPRITES[chave]


CREME, TINTA = (251, 250, 202), (15, 13, 8)
ESTREITA, JUNTA, ESPACO, CONTORNO = 0.83, -0.03, 0.72, 3.2  # a letra do estilo roleta, medida na referência


def passos_contornada(linha, papel, escala=1.0):
    """Onde começa cada letra da frase estreita do estilo roleta, e a largura dela antes de estreitar."""
    f, tam = fonte(papel, escala), FONTES[papel][1] * escala
    x, onde = 0.0, []
    for k, ch in enumerate(linha):
        onde.append(x)
        anda = f.getlength(linha[k:k + 2]) - f.getlength(linha[k + 1]) if k + 1 < len(linha) else f.getlength(ch)
        x += anda * (ESPACO if ch == " " else 1) + JUNTA * tam
    return onde, x - JUNTA * tam


def largura_contornada(linha, papel):
    return passos_contornada(linha, papel)[1] * ESTREITA


def sprite_contornado(linhas, papel):
    """Frase em creme com contorno preto fino e letras estreitas e juntas (estilo roleta), como na referência. O
    contorno segura a leitura nas duas fotos, que trocam sem parar. (rgb pré-multiplicado, alpha, folga)."""
    chave = ("contornado", tuple(linhas), papel)
    if chave in _SPRITES:
        return _SPRITES[chave]
    f, tam = fonte(papel, SS), FONTES[papel][1] * SS
    passo, folga = tam * 0.92, 24 * SS
    medidas = [passos_contornada(l, papel, SS) for l in linhas]
    w = int(max(m[1] for m in medidas)) + 2 * folga
    h = int(passo * len(linhas)) + 2 * folga
    dentro, fora = Image.new("L", (w, h), 0), Image.new("L", (w, h), 0)
    dd, df = ImageDraw.Draw(dentro), ImageDraw.Draw(fora)
    for i, (l, (onde, larg)) in enumerate(zip(linhas, medidas)):
        y = folga + passo * i + tam * 0.70
        for ch, x in zip(l, onde):
            p = ((w - larg) / 2 + x, y)
            dd.text(p, ch, font=f, fill=255, anchor="ls")
            df.text(p, ch, font=f, fill=255, anchor="ls", stroke_width=round(CONTORNO * SS))
    w1, h1 = int(w * ESTREITA) // SS, h // SS
    c, b = (np.asarray(z.resize((w1, h1), Image.LANCZOS), np.float32) / 255 for z in (dentro, fora))
    b = np.maximum(b, c)
    rgb = c[..., None] * np.array(CREME, np.float32) / 255 + (b - c)[..., None] * np.array(TINTA, np.float32) / 255
    _SPRITES[chave] = (rgb, b, folga // SS)
    return _SPRITES[chave]


def colar(prgb, alpha, spr, cx, topo, opac=1.0, alinhar="centro"):
    """Sobrepõe o sprite (operador 'over', pré-multiplicado) na camada 1x."""
    rgb, a, folga = spr
    h, w = a.shape
    x0 = int(round(cx - w / 2)) if alinhar == "centro" else int(round(cx - folga))
    y0 = int(round(topo - folga))
    X0, Y0, X1, Y1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if X1 <= X0 or Y1 <= Y0:
        return
    sa = a[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0] * opac
    sr = rgb[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0] * opac
    prgb[Y0:Y1, X0:X1] = sr + prgb[Y0:Y1, X0:X1] * (1 - sa[..., None])
    alpha[Y0:Y1, X0:X1] = sa + alpha[Y0:Y1, X0:X1] * (1 - sa)


def quebrar(frase, papel, larg_max):
    """Quebra a frase no menor número de linhas, com larguras parecidas (nunca uma palavra sozinha no fim)."""
    f = fonte(papel)

    def guloso(lim):
        linhas, atual = [], ""
        for p in frase.split():
            teste = (atual + " " + p).strip()
            if f.getbbox(teste)[2] <= lim or not atual:
                atual = teste
            else:
                linhas.append(atual)
                atual = p
        return linhas + ([atual] if atual else [])
    n = len(guloso(larg_max))
    lo, hi = larg_max * 0.3, larg_max
    for _ in range(16):
        meio = (lo + hi) / 2
        lo, hi = (lo, meio) if len(guloso(meio)) <= n else (meio, hi)
    return guloso(hi)


# ---------- câmera e quadro base ----------

def suave(k):
    return 4 * k ** 3 if k < 0.5 else 1 - (-2 * k + 2) ** 3 / 2


def camera_em(seg, t):
    """(cx, cy, s) no espaço 1080x1920 do quadro: o ponto (cx, cy) vai para o centro, ampliado s vezes."""
    k = 0.0 if seg["fim"] <= seg["ini"] else min(max((t - seg["ini"]) / (seg["fim"] - seg["ini"]), 0.0), 1.0)
    if "camera" in seg:
        de, para = seg["camera"]["de"], seg["camera"]["para"]
        cv = seg["camera"].get("curva")
        e = k if cv == "linear" else (1 - (1 - k) ** 3 if cv == "sai" else suave(k))  # "sai": freada suave
        s = math.exp(math.log(de[2]) + (math.log(para[2]) - math.log(de[2])) * e)
        return de[0] + (para[0] - de[0]) * e, de[1] + (para[1] - de[1]) * e, s
    z0, z1 = seg.get("zoom", [1.0, 1.0])
    return W / 2, H / 2, z0 + (z1 - z0) * k


def matriz_camera(cx, cy, s, centro=(W / 2, H / 2)):
    return np.array([[s, 0, centro[0] - s * cx], [0, s, centro[1] - s * cy], [0, 0, 1]], np.float64)


def desfocar(im, sig):
    """Desfoque gaussiano de 'sig' px; os fortes saem numa cópia reduzida (mesmo visual, bem mais rápido)."""
    d = max(1, int(sig // 4))
    if d == 1:
        return cv2.GaussianBlur(im, (0, 0), sig)
    p = cv2.resize(im, (W // d, H // d), interpolation=cv2.INTER_AREA)
    p = cv2.GaussianBlur(p, (0, 0), sig / d)
    return cv2.resize(p, (W, H), interpolation=cv2.INTER_LINEAR)


class Base:
    """Lê os originais e devolve o quadro 1080x1920 de cada segmento no tempo t."""
    NIVEIS = (1.0, 1.5, 2.25)  # densidades guardadas (px do original por px do quadro 1080)

    def __init__(self, trab, estado):
        self.trab, self.caso, self.estado = trab, trab.parent, estado
        self.piramide, self.cap, self.pos, self.niveis = {}, {}, {}, {}

    def info(self, ang, est):
        if ang == "durante":  # foto do dia do procedimento (estilo rapido)
            return self.estado["durante"]
        return self.estado["angulos"][ang][est]

    def M(self, ang, est):
        i = self.info(ang, est)
        if "recorte" not in i:  # caso preparado por versão antiga: usa o quadro 1080 pronto
            return np.eye(3)
        return np.vstack([np.array(i["recorte"], np.float64), [0, 0, 1]])

    def _original_parado(self, ang, est):
        i = self.info(ang, est)
        if "recorte" not in i:
            return cv2.cvtColor(cv2.imread(str(self.trab / i["quadro"])), cv2.COLOR_BGR2RGB)
        p = self.caso / i["arquivo"]
        if i.get("tipo") == "video":
            cap = cv2.VideoCapture(str(p))
            f = None
            for _ in range(i["quadro_usado"] + 1):
                ok, nf = cap.read()
                if not ok:
                    break
                f = nf
            return cv2.cvtColor(f, cv2.COLOR_BGR2RGB)
        from preparar import ler_imagem
        return ler_imagem(p)

    def _nivel(self, ang, est, zoom):
        """Versão do original com densidade suficiente para o zoom (evita serrilhado e lentidão)."""
        if (ang, est) not in self.piramide:
            src, M = self._original_parado(ang, est), self.M(ang, est)
            nativa = 1.0 / math.sqrt(abs(np.linalg.det(M[:2, :2])))  # px do original por px do quadro
            niveis = []
            for d in self.NIVEIS:
                if d >= nativa * 0.95:
                    niveis.append((nativa, src, M))
                    break
                r = d / nativa
                img = cv2.resize(src, (max(1, int(src.shape[1] * r)), max(1, int(src.shape[0] * r))), interpolation=cv2.INTER_AREA)
                niveis.append((d, img, M @ np.diag([1 / r, 1 / r, 1])))
            self.piramide[(ang, est)] = niveis
        niveis = self.piramide[(ang, est)]
        for d, img, M in niveis:
            if d >= zoom * 0.95:
                return img, M
        return niveis[-1][1], niveis[-1][2]

    @staticmethod
    def interp(M, zoom):
        """Ampliando (original com menos px que o quadro pede): bicúbica; reduzindo: linear."""
        densidade = 1.0 / math.sqrt(abs(np.linalg.det(M[:2, :2])))
        return cv2.INTER_CUBIC if densidade < zoom else cv2.INTER_LINEAR

    def parado(self, ang, est, cam, centro=(W / 2, H / 2), escuro=False):
        img, M = self._nivel(ang, est, cam[2])
        A = matriz_camera(*cam, centro) @ M
        if escuro:
            return self.no_escuro(img, A, self.interp(M, cam[2]))
        return cv2.warpAffine(img, A[:2], (W, H), flags=self.interp(M, cam[2]), borderMode=cv2.BORDER_REPLICATE)

    @staticmethod
    def no_escuro(img, A, flags):
        """A foto (ou o vídeo) com a câmera afastada: onde ela acaba, esmaece suave para um fundo escuro,
        em vez de esticar a borda (estilo doses: rosto pequeno, com respiro escuro em volta)."""
        h0, w0 = img.shape[:2]
        # os 4 cantos da tela voltam para dentro da foto? (vale também para o depois girado no alinhamento)
        inv = np.linalg.inv(np.vstack([A[:2], [0, 0, 1]]))
        cs = np.array([[0, 0, 1], [W, 0, 1], [0, H, 1], [W, H, 1]], float) @ inv[:2].T
        if cs.min() >= -1.5 and cs[:, 0].max() <= w0 + 0.5 and cs[:, 1].max() <= h0 + 0.5:
            # a foto cobre a tela toda: nada a esmaecer (é o caso comum; conferir pela conta é barato)
            return cv2.warpAffine(img, A[:2], (W, H), flags=flags, borderMode=cv2.BORDER_REPLICATE)
        nit = cv2.warpAffine(img, A[:2], (W, H), flags=flags, borderMode=cv2.BORDER_REPLICATE)
        # máscara e fundo em 1/8 do tamanho: o desfoque é tão largo que não se vê a diferença
        w8, h8 = W // 8, H // 8
        quad = (np.array([[0, 0, 1], [w0, 0, 1], [w0, h0, 1], [0, h0, 1]], float) @ A[:2].T) / 8
        m = np.zeros((h8, w8), np.uint8)
        cv2.fillConvexPoly(m, np.round(quad).astype(np.int32), 255)
        # fundo: a própria foto desfocada e escura (vira luz ambiente, sem moldura de retângulo), com vinheta
        x0, y0 = np.clip(np.floor(quad.min(0)).astype(int), 0, [w8 - 1, h8 - 1])
        x1, y1 = np.clip(np.ceil(quad.max(0)).astype(int), [x0 + 1, y0 + 1], [w8, h8])
        p_ = cv2.resize(nit[y0 * 8:y1 * 8, x0 * 8:x1 * 8], (w8, h8), interpolation=cv2.INTER_AREA).astype(np.float32)
        p_ = cv2.GaussianBlur(p_, (0, 0), 5)
        yy, xx = np.mgrid[0:h8, 0:w8].astype(np.float32)
        vin = 1 - 0.55 * np.clip(np.hypot((xx - w8 / 2) / w8, (yy - h8 / 2) / h8) * 1.6, 0, 1)
        fundo = cv2.resize((p_ * 0.32 * vin[..., None]).clip(0, 255).astype(np.uint8), (W, H), interpolation=cv2.INTER_CUBIC)
        m = cv2.GaussianBlur(cv2.erode(m, np.ones((5, 5), np.uint8)), (0, 0), 5)
        m = cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255
        return cv2.blendLinear(nit, fundo, m, 1 - m)

    def ao_vivo(self, seg, t, cam):
        """Quadro do vídeo original (leitura só para frente; pular direto não é exato em H.264)."""
        ang, est = seg["angulo"], seg["estado"]
        i = self.info(ang, est)
        alvo = int(round((seg.get("src_ini", 0.0) + (t - seg["ini"])) * i["fps"]))
        teto = int(round(seg["src_fim"] * i["fps"])) if seg.get("src_fim") is not None else i.get("quadros", 10 ** 9) - 1
        alvo = min(max(alvo, 0), teto)
        chave = (ang, est)
        if chave not in self.cap or alvo < self.pos[chave][0]:
            self.cap[chave], self.pos[chave] = cv2.VideoCapture(str(self.caso / i["arquivo"])), (-1, None)
        idx, f = self.pos[chave]
        while idx < alvo:
            ok, nf = self.cap[chave].read()
            if not ok:
                break
            idx, f = idx + 1, nf
        self.pos[chave] = (idx, f)
        rgb = cv2.cvtColor(f, cv2.COLOR_BGR2RGB)
        M = self.M(ang, est)
        nativa = 1.0 / math.sqrt(abs(np.linalg.det(M[:2, :2])))
        if nativa > cam[2] * 1.5:  # vídeo 4K com pouco zoom: reduz antes para não serrilhar
            r = cam[2] * 1.2 / nativa
            rgb = cv2.resize(rgb, (int(rgb.shape[1] * r), int(rgb.shape[0] * r)), interpolation=cv2.INTER_AREA)
            M = M @ np.diag([1 / r, 1 / r, 1])
        A = matriz_camera(*cam) @ M
        if seg.get("escuro"):
            return self.no_escuro(rgb, A, self.interp(M, cam[2]))
        return cv2.warpAffine(rgb, A[:2], (W, H), flags=self.interp(M, cam[2]), borderMode=cv2.BORDER_REPLICATE)

    def quadro(self, segs, t):
        s = next((x for x in segs if x["ini"] <= t < x["fim"]), segs[-1])
        im = self._quadro(s, t)
        if s.get("desfoque"):  # estilo foco: a imagem desfocada entra em foco (desfoque em px a 1080)
            r0, r1 = s["desfoque"]
            k = 0.0 if s["fim"] <= s["ini"] else min(max((t - s["ini"]) / (s["fim"] - s["ini"]), 0.0), 1.0)
            e = 1 - (1 - k) ** 3 if r1 < r0 else k  # o foco chega rápido e assenta
            sig = r0 + (r1 - r0) * e
            if sig > 0.4:
                im = desfocar(im, sig)
        if s.get("escurecer"):  # mergulho no preto: brilho vai de a0 a a1 ao longo do trecho
            a0, a1 = s["escurecer"]
            k = 0.0 if s["fim"] <= s["ini"] else min(max((t - s["ini"]) / (s["fim"] - s["ini"]), 0.0), 1.0)
            im = (im.astype(np.float32) * (a0 + (a1 - a0) * k)).astype(np.uint8)
        return im

    def _lado_a_lado(self, s):
        """Antes | depois com o rosto completo. Onde as fotos acabam fica preto, igual nos dois lados."""
        l = s["lados"]
        z = l["zoom"]
        meia, out = W // 2, np.zeros((H, W, 3), np.uint8)
        for est, x in (("antes", 0), ("depois", meia)):
            img, M = self._nivel(s["angulo"], est, z)
            A = matriz_camera(l[est], l["cy"], z, (meia / 2, H / 2)) @ M
            out[:, x:x + meia] = cv2.warpAffine(img, A[:2], (meia, H), flags=self.interp(M, z), borderMode=cv2.BORDER_CONSTANT)
        y0, y1 = (int(np.clip(round((y - l["cy"]) * z + H / 2), 0, H)) for y in l["y"])
        out[:y0], out[y1:] = 0, 0
        out[y0:y1, meia - 2:meia + 2] = 255
        return out

    def _dividida(self, s, k):
        if s.get("lados"):
            return self._lado_a_lado(s)
        cx, cy, sc = s["rosto"]
        z = sc * (s.get("zoom", [1.0, 1.0])[0] + (s.get("zoom", [1.0, 1.0])[1] - s.get("zoom", [1.0, 1.0])[0]) * k)
        if s.get("orientacao") == "horizontal":  # depois em cima, antes embaixo (como na referência)
            cima = self._metade(s["angulo"], "depois", cx, cy, z, H / 4)
            baixo = self._metade(s["angulo"], "antes", cx, cy, z, 3 * H / 4)
            out = np.concatenate([cima[:H // 2], baixo[H // 2:]], axis=0)
            out[H // 2 - 2:H // 2 + 2, :] = 255
            return out
        esq = self.parado(s["angulo"], "antes", (cx, cy, z), (W / 4, H / 2))
        dir_ = self.parado(s["angulo"], "depois", (cx, cy, z), (3 * W / 4, H / 2))
        out = np.concatenate([esq[:, :W // 2], dir_[:, W // 2:]], axis=1)
        out[:, W // 2 - 2:W // 2 + 2] = 255
        return out

    def _metade(self, ang, est, cx, cy, z, centro_y):
        """Meia tela com o rosto inteiro: se precisar afastar (z < 1), as laterais vazias ganham a
        própria foto ampliada e desfocada, em vez de bordas esticadas."""
        if z >= 1.0:
            return self.parado(ang, est, (W / 2, cy, z), (W / 2, centro_y))
        img, M = self._nivel(ang, est, z)
        A = matriz_camera(W / 2, cy, z, (W / 2, centro_y)) @ M
        nitida = cv2.warpAffine(img, A[:2], (W, H), flags=self.interp(M, z), borderMode=cv2.BORDER_REPLICATE)
        h0, w0 = img.shape[:2]
        quad = np.array([[0, 0, 1], [w0, 0, 1], [w0, h0, 1], [0, h0, 1]], float) @ A[:2].T
        valido = np.zeros((H, W), np.uint8)
        cv2.fillConvexPoly(valido, np.round(quad * 16).astype(np.int32), 255, lineType=cv2.LINE_AA, shift=4)
        # o fundo é só um desfoque largo: montado em 1/8 do tamanho, sai igual e muito mais rápido
        A8 = np.diag([1 / 8, 1 / 8, 1]) @ matriz_camera(W / 2, cy, max(1.0, z * 1.6), (W / 2, centro_y)) @ M
        fundo = cv2.warpAffine(img, A8[:2], (W // 8, H // 8), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        fundo = cv2.resize(cv2.convertScaleAbs(cv2.GaussianBlur(fundo, (0, 0), 4), alpha=0.85), (W, H))
        m = valido.astype(np.float32) / 255
        return cv2.blendLinear(nitida, fundo, m, 1 - m)

    def _quadro(self, s, t):
        k = 0.0 if s["fim"] <= s["ini"] else min(max((t - s["ini"]) / (s["fim"] - s["ini"]), 0.0), 1.0)
        cam = camera_em(s, t)
        if s["tipo"] == "video":
            return self.ao_vivo(s, t, cam)
        if s["tipo"] == "fusao":
            a, d = self.parado(s["angulo"], "antes", cam), self.parado(s["angulo"], "depois", cam)
            return cv2.addWeighted(a, 1 - k, d, k, 0)
        if s["tipo"] == "iris":  # fecha sobre o antes e abre no depois
            est = "antes" if k < 0.5 else "depois"
            im = self.parado(s["angulo"], est, cam).astype(np.float32)
            raio = math.hypot(W, H) * 0.62 * abs(1 - 2 * k)
            cx, cy = s.get("centro", [W / 2, H / 2])
            yy, xx = np.ogrid[:H, :W]
            dist = np.sqrt(((xx - cx) / 0.82) ** 2 + (yy - cy) ** 2)
            mask = np.clip((raio - dist) / 40.0 + 0.5, 0, 1)[..., None]
            return (im * mask).astype(np.uint8)
        if s["tipo"] == "empurra":  # cortina: a comparação entra da esquerda e empurra o depois
            atual = self._quadro(dict(s, tipo="tira", x=[s["x"], s["x"]]), t)
            if getattr(self, "_fim_empurra", (None,))[0] != s["ini"]:
                self._fim_empurra = (s["ini"], self._dividida(s["para"], 0.0))
            xi = int(round(W * suave(k)))
            return np.concatenate([self._fim_empurra[1][:, W - xi:], atual[:, :W - xi]], axis=1)
        if s["tipo"] == "dividida":  # antes e depois juntos
            return self._dividida(s, k)
        if s["tipo"] == "tira":  # estilo cortina: antes | depois lado a lado, e a tela corre por cima
            e = k if s.get("curva") == "linear" else suave(k)
            xi = int(round(s["x"][0] + (s["x"][1] - s["x"][0]) * e))
            a = self.parado(s["angulo"], "antes", cam, escuro=True)
            if xi <= 0:
                return a
            d = self.parado(s["angulo"], "depois", cam, escuro=True)
            if xi >= W:
                return d
            out = np.empty_like(a)
            out[:, :W - xi], out[:, W - xi:] = a[:, xi:], d[:, :xi]
            return out
        if s["tipo"] == "preto":
            return np.zeros((H, W, 3), np.uint8)
        if s["tipo"] == "mistura":  # fusão entre duas fotos quaisquer (ex.: procedimento -> depois)
            a = self.parado(s["de"]["angulo"], s["de"]["estado"], cam)
            b = self.parado(s["para"]["angulo"], s["para"]["estado"], cam)
            return cv2.addWeighted(a, 1 - k, b, k, 0)
        if s["tipo"] == "clarao":  # clarão de luz de filme cruzando do depois para a tela dividida
            a = self.parado(s["angulo"], "depois", cam)
            if getattr(self, "_fim_clarao", (None,))[0] != s["ini"]:  # a tela dividida não muda durante o clarão
                self._fim_clarao = (s["ini"], self._dividida(dict(s["para"], ini=s["ini"], fim=s["fim"]), 0.0))
            mist = cv2.addWeighted(a, 1 - k, self._fim_clarao[1], k, 0)
            yy, xx = np.mgrid[0:H // 8, 0:W // 8].astype(np.float32)
            d = np.clip(((xx * 8 / W) * 0.6 + (yy * 8 / H) * 0.4 - (k * 1.6 - 0.3)) * -2.2 + 1.0, 0, 1)
            # vermelho -> laranja -> amarelo (luz de filme), sem estourar em branco
            cor = np.stack([np.ones_like(d) * 0.98, 0.22 + 0.5 * d, 0.05 + 0.22 * d * d], axis=-1)
            forca = math.sin(math.pi * k) * 0.8
            luz = cor * (forca * (0.35 + 0.65 * d))[..., None]
            luz = cv2.resize((luz.clip(0, 1) * 255).astype(np.uint8), (W, H), interpolation=cv2.INTER_CUBIC)
            return 255 - cv2.multiply(255 - mist, 255 - luz, scale=1 / 255)  # mistura "tela": clareia como luz
        return self.parado(s["angulo"], s["estado"], cam, escuro=bool(s.get("escuro")))


def fundo_claro(img, an):
    return nivel_do_fundo(img, an["texto"], "anotacao", *an["texto_centro_topo"])


# ---------- estilo "anotacoes" ----------

def estado_anotacoes(plano, t):
    if t >= plano["eventos"]["saida"]:
        return ()
    chave = []
    for an in plano.get("anotacoes", []):
        if t < an["ini"]:
            chave.append(None)
            continue
        f_tr = min(1.0, (t - an["ini"]) / DUR_TRACO) if an["tracos"] or an.get("pontos") else 1.0
        ini_tc = an["ini"] + (DUR_TRACO + 0.05 if an["tracos"] else 0.1)
        dur_tc = min(0.6, max(0.3, an["texto_em"] - ini_tc - 0.05))
        f_tc = min(1.0, max(0.0, (t - ini_tc) / dur_tc)) if an["tracejado"] else 1.0
        chave.append((round(f_tr, 3), round(f_tc, 3), t >= an["texto_em"]))
    return tuple(chave)


def desenhar_anotacoes(plano, chave, claros):
    cam = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(cam)
    textos = []
    for an, st, claro in zip(plano.get("anotacoes", []), chave, claros):
        if st is None:
            continue
        f_tr, f_tc, txt = st
        if an["ponto"]:
            bolinha(d, an["ponto"])
        for tr in an["tracos"]:
            dens = suavizar(tr)
            linha(d, parcial(dens, f_tr), TRACO)
            if f_tr >= 1 and an.get("seta", an["area"] not in ("mandibula", "queixo", "labios_queixo")):
                ponta(d, dens, SETA)
        pontinhos(d, an.get("pontos", []), f_tr, an.get("raio", PONTO))
        for ex in an.get("extras", []):  # pontos extras da mesma anotação (ex.: lábios e queixo)
            bolinha(d, ex["ponto"])
        tracejados = ([an["tracejado"]] if an["tracejado"] else []) + [ex["tracejado"] for ex in an.get("extras", []) if ex.get("tracejado")]
        if f_tr >= 1:
            for tc in tracejados:
                pontilhado(d, reta_densa(tc), f_tc)
        if txt:
            textos.append((an, claro))
    arr = np.asarray(cam.reduce(SS), np.float32) / 255
    alpha = arr[..., 3].copy()
    prgb = arr[..., :3] * alpha[..., None]
    for an, claro in textos:
        cx, topo = an["texto_centro_topo"]
        colar(prgb, alpha, sprite(an["texto"], "anotacao", nivel=claro), cx, topo)
    return prgb, alpha


# ---------- estilo "mapa" ----------
# Cada região é desenhada só dentro do retângulo que ocupa (rápido): área pintada (máscara fixa,
# opacidade pulsando), traços (redesenhados só enquanto se desenham), vetores (camada fixa, piscando)
# e a dose digitada. Tudo é misturado direto no quadro.

def misturar(frame, x0, y0, prgb, a, opac=1.0):
    """frame (uint8, no lugar) = frame*(1-a) + prgb, numa janela a partir de (x0, y0)."""
    h, w = a.shape
    X0, Y0, X1, Y1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if X1 <= X0 or Y1 <= Y0 or opac <= 0:
        return
    aa = a[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0, None] * opac
    pp = prgb[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0] * opac
    f = frame[Y0:Y1, X0:X1].astype(np.float32) / 255
    frame[Y0:Y1, X0:X1] = ((f * (1 - aa) + pp).clip(0, 1) * 255).astype(np.uint8)


def caixa_regiao(r):
    pts = [q for pl in r["preenchimentos"] for q in pl] + [q for c in r["contornos"] for q in c["pontos"]]
    pts += [q for v in r["vetores"] for q in v]
    pts += r.get("pontos", [])
    d = r.get("dose")
    if d and d["ponto"]:
        pts += [d["ponto"]] + (d["tracejado"] or [])
    pts = np.array(pts) if pts else np.array([[W / 2, H / 2]])
    x0, y0 = np.floor(pts.min(0) - 40).astype(int)
    x1, y1 = np.ceil(pts.max(0) + 40).astype(int)
    return max(0, x0), max(0, y0), min(W, x1), min(H, y1)


def _tela_local(caixa):
    x0, y0, x1, y1 = caixa
    cam = Image.new("RGBA", ((x1 - x0) * SS, (y1 - y0) * SS), (0, 0, 0, 0))
    return cam, ImageDraw.Draw(cam), np.array([x0, y0], float)


def _reduzir(cam):
    arr = np.asarray(cam.reduce(SS), np.float32) / 255
    a = arr[..., 3].copy()
    return arr[..., :3] * a[..., None], a


def preparar_regiao(r, i, cache):
    """O que não muda dentro da região: caixa, máscara da área e camada dos vetores."""
    k = ("reg", i)
    if k in cache:
        return cache[k]
    caixa = caixa_regiao(r)
    x0, y0, x1, y1 = caixa
    mask = None
    if r["preenchimentos"]:
        m = Image.new("L", (x1 - x0, y1 - y0), 0)
        dm = ImageDraw.Draw(m)
        for pl in r["preenchimentos"]:
            dm.polygon([(q[0] - x0, q[1] - y0) for q in pl], fill=255)
        mask = np.asarray(m.filter(ImageFilter.GaussianBlur(6)), np.float32) / 255
    vet = None
    if r["vetores"]:
        cam, d, off = _tela_local(caixa)
        for v in r["vetores"]:
            dens = reta_densa([np.array(v[0]) - off, np.array(v[1]) - off])
            linha(d, dens, 3.0)
            ponta(d, dens, 13)
        vet = _reduzir(cam)
    cache[k] = (caixa, mask, vet)
    return cache[k]


def tracos_regiao(r, caixa, f_cont, f_conn, ponto, cache):
    k = ("tr", id(r), round(f_cont, 3), round(f_conn, 3), ponto)
    if cache.get("tr_k") == k:
        return cache["tr_v"]
    cam, d, off = _tela_local(caixa)
    for c in r["contornos"]:
        pts = [np.array(q) - off for q in c["pontos"]]
        dens = suavizar(pts, c.get("fechado", False))
        if c.get("tracejado"):
            pontilhado(d, dens, f_cont, seta=c.get("seta", False))
        else:
            linha(d, parcial(dens, f_cont), 3.5)
            if f_cont >= 1 and c.get("seta"):
                ponta(d, dens, 14)
        if c.get("ponto_inicio"):
            bolinha(d, pts[0], 6)
    pontinhos(d, [np.array(q) - off for q in r.get("pontos", [])], f_cont, r.get("raio", 8))
    dose = r.get("dose")
    if dose and ponto and dose["ponto"]:
        bolinha(d, np.array(dose["ponto"]) - off, 7)
        if dose.get("tracejado"):
            pontilhado(d, reta_densa([np.array(q) - off for q in dose["tracejado"]]), f_conn)
    cache["tr_k"], cache["tr_v"] = k, _reduzir(cam)
    return cache["tr_v"]


def regiao_ativa(plano, t):
    for i, r in enumerate(plano.get("regioes", [])):
        if r["chegada"] - 0.05 <= t < r["fim"]:
            return i, r
    return None, None


def aplicar_mapa(frame, plano, t, cache):
    """Desenha no quadro a região ativa no tempo t."""
    i, r = regiao_ativa(plano, t)
    if r is None:
        return
    a = r["chegada"]
    clamp = lambda x: max(0.0, min(1.0, x))
    saida = clamp((r["fim"] - t) / 0.3)                       # some com fade nos últimos 0,3 s
    pulso = 0.5 + 0.5 * math.sin(2 * math.pi * (t - a) / plano.get("pulso", 1.2))
    dose = r.get("dose")
    if dose and ("nivel", i) not in cache:  # antes de pintar a área: o fundo de verdade atrás da dose
        cache[("nivel", i)] = nivel_do_fundo(frame, [dose["texto"]], "dose", *dose["texto_centro_topo"])
    caixa, mask, vet = preparar_regiao(r, i, cache)
    x0, y0 = caixa[0], caixa[1]
    if mask is not None:  # vermelho translúcido: a pele continua aparecendo
        op = 0.42 * clamp((t - a) / 0.3) * (0.62 + 0.38 * pulso) * saida
        cor = np.array(COR_AREA, np.float32) / 255
        misturar(frame, x0, y0, cor * mask[..., None], mask, op)
    f_cont = clamp((t - a - 0.1) / 0.7) if r["contornos"] or r.get("pontos") else 0.0
    f_conn = clamp((t - a - 1.0) / 0.3) if dose else 0.0
    ponto = bool(dose) and t >= a + 1.0
    if r["contornos"] or r.get("pontos") or ponto:
        prgb, al = tracos_regiao(r, caixa, f_cont, f_conn, ponto, cache)
        misturar(frame, x0, y0, prgb, al, saida)
    if vet is not None:
        misturar(frame, x0, y0, vet[0], vet[1], clamp((t - a - 0.8) / 0.3) * (0.65 + 0.35 * pulso) * saida)
    if dose:
        letras = min(len(dose["texto"]), int(max(0.0, (t - dose["digitar_em"]) * CPS)))
        if letras:
            rgb, al, folga = sprite([dose["texto"][:letras]], "dose", nivel=cache[("nivel", i)])
            cx, topo = dose["texto_centro_topo"]
            esquerda = cx - fonte("dose").getbbox(dose["texto"])[2] / 2  # cresce para a direita sem "andar"
            misturar(frame, int(round(esquerda - folga)), int(round(topo - folga)), rgb, al, saida)


# ---------- estilo "rapido" ----------
# Marcações tracejadas que entram de uma vez na batida e saem quando entra a próxima; setas que crescem.

def chave_rapido(plano, t):
    out = []
    for i, g in enumerate(plano.get("marcas", [])):
        if g["ini"] <= t < g["fim"]:
            dur = g.get("crescer", 0.0)
            f = 1.0 if dur <= 0 else round(min(1.0, (t - g["ini"]) / dur), 2)
            pisca = g.get("piscar")
            visivel = not (pisca and pisca[0] <= t < pisca[1])
            entra = round(min(1.0, (t - g["ini"]) / 0.07), 2)  # 2 quadros de entrada
            out.append((i, f, visivel, entra))
    return tuple(out)


def aplicar_rapido(frame, plano, chave, cache):
    for i, f, visivel, entra in chave:
        if not visivel:
            continue
        g = plano["marcas"][i]
        guardadas = cache.setdefault("rap", {})
        if guardadas.get(i, (None,))[0] != f:
            pts = np.array([q for it in g["itens"] for q in it["pontos"]])
            caixa = (max(0, int(pts[:, 0].min()) - 30), max(0, int(pts[:, 1].min()) - 30),
                     min(W, int(pts[:, 0].max()) + 30), min(H, int(pts[:, 1].max()) + 30))
            cam, d, off = _tela_local(caixa)
            for it in g["itens"]:
                if it.get("bolinhas"):
                    pontinhos(d, [np.array(q) - off for q in it["pontos"]], f, it["raio"], tuple(it["cor"]))
                    continue
                dens = suavizar([np.array(q) - off for q in it["pontos"]], it.get("fechado", False)) if it.get("suave", True) \
                    else reta_densa([np.array(q) - off for q in (it["pontos"] + ([it["pontos"][0]] if it.get("fechado") else []))])
                tracejar(d, dens, f, tuple(it.get("cor", (255, 255, 255))), larg=it.get("larg", 4.0), seta=it.get("seta", False),
                         traco=it.get("traco", 13.0), vao=it.get("vao", 8.0), redondo=it.get("redondo", False))
                for q in it.get("destaques", []):
                    bolinha(d, np.array(q) - off, 5)
            guardadas[i] = (f, caixa, _reduzir(cam))
        _, caixa, (prgb, al) = guardadas[i]
        misturar(frame, caixa[0], caixa[1], prgb, al, entra)


# ---------- textos fixos e composição ----------

def sombra_em(plano, t):
    """Quanto o antes está escurecido (0..1) no instante t (estilo doses)."""
    sb = plano.get("sombra")
    if not sb or not (sb["ini"] <= t < sb["fim"]):
        return 0.0
    return max(0.0, min(1.0, (t - sb["ini"]) / sb["entra"], (sb["fim"] - t) / sb["sai"]))


def letreiros_em(plano, t):
    """Textos de tela inteira do estilo mapa (gancho, resposta): (índice, opacidade) visíveis."""
    out = []
    for i, l in enumerate(plano.get("letreiros", [])):
        if l["ini"] <= t < l["fim"]:
            fd = l.get("fade", 0.2)  # 0 = entra e sai seco, com o corte da cena
            fe, fs = l.get("entra", fd), l.get("sai", fd)  # estilo doses: entra em 0,4 s e sai em 0,25 s
            op = min(1.0, (t - l["ini"]) / fe if fe > 0 else 1.0, (l["fim"] - t) / fs if fs > 0 else 1.0)
            out.append((i, round(op, 2)))
    return tuple(out)


def textos_fixos_frame(plano, t, frame, base):
    """Abertura, letreiros, tempo entre as fotos e @ final, direto no quadro."""
    e = plano["eventos"]

    def nivel(linhas, papel, cx, topo, ini, fim):
        """A força da sombra, medida uma vez por texto, sempre no mesmo instante (não pisca nem muda de
        uma parte do vídeo para a outra)."""
        chave = (tuple(linhas), papel, round(topo), round(ini, 2))
        if chave not in base.niveis:
            base.niveis[chave] = nivel_do_fundo(base.quadro(plano["segmentos"], ini + 0.35 * (fim - ini)), linhas, papel, cx, topo)
        return base.niveis[chave]

    def por(linhas, papel, cx, topo, quando, op=1.0, l={}):
        if l.get("caixa"):
            rgb, al, folga = sprite_caixa(linhas, papel)
        elif l.get("contornado"):
            rgb, al, folga = sprite_contornado(linhas, papel)
        elif l.get("realce"):  # doses: a sombra própria já foi posta
            rgb, al, folga = sprite(linhas, papel, l.get("forte", False))
        else:
            n = nivel(linhas, papel, cx, topo, *quando)
            rgb, al, folga = (sprite_brilho if l.get("brilho") else lambda a_, b_, c_: sprite(a_, b_, nivel=c_))(linhas, papel, n)
        h, w = al.shape
        misturar(frame, int(round(cx - w / 2)), int(round(topo - folga)), rgb, al, op)
    if plano.get("abertura") and e.get("abertura") and e["abertura"][0] <= t < e["abertura"][1]:
        linhas = quebrar(plano["abertura"], "abertura", W * 0.84)
        por(linhas, "abertura", W / 2, H * 0.745 - entrelinha("abertura") * len(linhas) / 2, e["abertura"])
    for i, op in letreiros_em(plano, t):
        l = plano["letreiros"][i]
        if l.get("realce"):  # sombra escura que acompanha as letras: o texto lê bem em pele clara
            prgb, al, x0, y0 = sprite_realce(l["linhas"], l["papel"], l["centro_topo"][0], l["centro_topo"][1])
            misturar(frame, x0, y0, prgb, al, op * l["realce"])
        por(l["linhas"], l["papel"], l["centro_topo"][0], l["centro_topo"][1], (l["ini"], l["fim"]), op, l)
    if plano.get("tempo_texto") and e.get("primeira_fusao", 1e9) <= t < e.get("primeiro_corte", e["fim"]):
        por([plano["tempo_texto"]], "tempo", W / 2, H * 0.115, (e["primeira_fusao"], e.get("primeiro_corte", e["fim"])))
    if plano.get("final") and t >= e["fim"] - 2.0:
        por([plano["final"]], "final", W / 2, plano.get("final_topo", H * 0.72), (e["fim"] - 2.0, e["fim"]),
            min(1.0, (t - (e["fim"] - 2.0)) / 0.5))


def chave_fixos(plano, t):
    e = plano["eventos"]
    return (letreiros_em(plano, t),
            bool(plano.get("abertura") and e.get("abertura") and e["abertura"][0] <= t < e["abertura"][1]),
            bool(plano.get("tempo_texto") and e.get("primeira_fusao", 1e9) <= t < e.get("primeiro_corte", e["fim"])),
            round(min(1.0, max(0.0, (t - (e["fim"] - 2.0)) / 0.5)), 2) if plano.get("final") else 0)


def compor(base, prgb, alpha):
    return (base.astype(np.float32) / 255 * (1 - alpha[..., None]) + prgb).clip(0, 1).__mul__(255).astype(np.uint8)


def quadro_final(base, plano, t, claros, cache):
    """Quadro completo do tempo t; repete o anterior quando nada mudou."""
    if plano.get("estilo") == "cartao":  # tudo dentro do cartão de vidro: render próprio
        from cartao_render import quadro_cartao
        return quadro_cartao(base, plano, t, cache)
    segs = plano["segmentos"]
    si = next((j for j, x in enumerate(segs) if x["ini"] <= t < x["fim"]), len(segs) - 1)
    sg = segs[si]
    cam = sg.get("camera")
    muda = (sg["tipo"] in ("fusao", "video", "iris", "clarao", "mistura", "empurra") or bool(sg.get("escurecer"))
            or (bool(sg.get("desfoque")) and sg["desfoque"][0] != sg["desfoque"][1])
            or (sg["tipo"] == "tira" and sg["x"][0] != sg["x"][1])
            or sg.get("zoom", [1, 1])[0] != sg.get("zoom", [1, 1])[1]
            or (cam is not None and cam["de"] != cam["para"]))
    kb = (si, round(t, 3) if muda else -1)
    if cache.get("base_k") != kb:
        cache["base_k"], cache["base_v"] = kb, base.quadro(segs, t)
    if plano.get("estilo") == "mapa":
        i, r = regiao_ativa(plano, t)
        km = None if r is None else (i, round(t, 3))
    elif plano.get("estilo") in ("rapido", "contorno", "foco"):
        km = chave_rapido(plano, t)
    elif plano.get("estilo") == "doses":
        km = ("sombra", round(sombra_em(plano, t), 2))  # as doses vão com os textos fixos
    elif plano.get("estilo") in ("cortina", "ritmo", "roleta"):
        km = ("cortina",)  # só as frases e o @, que vão com os textos fixos
    else:
        km = estado_anotacoes(plano, t)
    chave = (kb, km, chave_fixos(plano, t))
    if cache.get("q_k") == chave:
        return cache["q_v"]
    frame = cache["base_v"].copy()
    if plano.get("estilo") == "mapa":
        aplicar_mapa(frame, plano, t, cache)
    elif plano.get("estilo") in ("rapido", "contorno", "foco"):
        aplicar_rapido(frame, plano, km, cache)
    elif plano.get("estilo") == "doses":
        # luz de estúdio: vinheta suave e igual em todas as cenas (antes e depois com o mesmo tratamento)
        if "vinheta_estudio" not in _SPRITES:
            yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
            d = np.hypot((xx - W / 2) / (W * 0.62), (yy - H * 0.42) / (H * 0.6))
            v = (1 - 0.28 * np.clip(d - 0.4, 0, 1) ** 1.5).astype(np.float32)  # bem leve: só tira o brilho das bordas
            _SPRITES["vinheta_estudio"] = np.ascontiguousarray(np.repeat(v[..., None], 3, 2))
        frame = cv2.multiply(frame, _SPRITES["vinheta_estudio"], dtype=cv2.CV_8U)
        if km[1] > 0:  # escurece de leve (mais nas bordas) enquanto as doses estão na tela
            if "vinheta" not in _SPRITES:
                yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
                d = np.hypot((xx - W / 2) / (W * 0.7), (yy - H * 0.45) / (H * 0.62))
                _SPRITES["vinheta"] = (0.7 + 0.3 * np.clip(d, 0, 1))[..., None]
            f_ = 1 - plano["sombra"]["forca"] * km[1] * _SPRITES["vinheta"]
            frame = (frame.astype(np.float32) * f_).astype(np.uint8)
    elif plano.get("estilo") in ("cortina", "ritmo", "roleta"):
        pass
    else:
        if cache.get("anot_k") != km:
            cache["anot_k"], cache["anot_v"] = km, desenhar_anotacoes(plano, km, claros)
        prgb, al = cache["anot_v"]
        if al.any():
            frame = compor(frame, prgb, al)
    textos_fixos_frame(plano, t, frame, base)
    cache["q_k"], cache["q_v"] = chave, frame
    return frame


# ---------- modos ----------

def marcar_zonas(out):
    marc = Image.new("RGBA", out.size, (0, 0, 0, 0))
    dm = ImageDraw.Draw(marc)
    for x0, y0, x1, y1 in ZONAS:
        dm.rectangle([x0 * W, y0 * H, x1 * W, y1 * H], fill=(230, 40, 40, 70))
    return marc, dm


def juntar(quadros):
    """Os quadros lado a lado numa imagem só (2 colunas quando são 4, para não sobrar buraco)."""
    n = len(quadros)
    colunas = 2 if n == 4 else min(3, max(1, n))
    folha = Image.new("RGB", (colunas * W // 3, -(-n // colunas) * H // 3), (24, 22, 21))
    for j, q in enumerate(quadros):
        folha.paste(q, ((j % colunas) * W // 3, (j // colunas) * H // 3))
    return folha


def previa(trab, estado, plano):
    """Imagem com as faixas do Instagram e os tempos, só para conferir antes de desenhar o vídeo."""
    base = Base(trab, estado)
    if plano.get("estilo") in ("mapa", "rapido", "contorno", "cartao", "doses", "foco", "cortina", "ritmo", "roleta"):
        # mapa: uma prévia por região; rapido: uma por marcação (capa, cada área, setas, depois, tela dividida)
        if plano["estilo"] == "mapa":
            momentos = [(r["fim"] - 0.35, f"{i + 1}. {r['area']}  {r['chegada']:.1f}s") for i, r in enumerate(plano["regioes"])]
            momentos.append((plano["eventos"]["fim"] - 0.05, "lado a lado"))
        elif plano["estilo"] == "cartao":
            from cartao_render import momentos_previa
            momentos = momentos_previa(plano)
        elif plano["estilo"] == "doses":
            momentos = [(plano["eventos"]["corte"] - 0.4, "doses: " + ", ".join(plano["areas"]))]
            momentos += [((sg["ini"] + sg["fim"]) / 2, f"{sg['angulo']} {sg['estado']}  {sg['ini']:.1f}s")
                         for sg in plano["segmentos"] if sg["ini"] >= plano["eventos"]["corte"]]
        elif plano["estilo"] == "ritmo":
            e = plano["eventos"]
            momentos = [(e["doses"] + 0.02, "1ª dose"), (e["somem"] - 0.05, "doses: " + ", ".join(plano["areas"])),
                        *((sg["ini"] + 0.1, f"depois  {sg['angulo']}  {sg['ini']:.2f}s")
                          for sg in plano["segmentos"] if sg["estado"] == "depois")]
        elif plano["estilo"] == "roleta":
            fim = plano["eventos"]["fim"]
            momentos = [(0.0, "antes"), (fim - 0.05, f"depois  {plano['eventos']['corte']:.2f}s"), (None, "os dois juntos")]
        elif plano["estilo"] == "cortina":
            e = plano["eventos"]
            momentos = [(e["corte"] - 0.4, "antes + 1ª frase"), (e["corte"] + 1.2, f"depois + 2ª frase  {e['corte']:.1f}s"),
                        (e["desliza"] + 0.2, f"comparação  {e['volta']:.1f}s"), (e["fim"] - 0.1, "fim, com o @")]
        elif plano["estilo"] == "foco":
            e = plano["eventos"]
            momentos = [(e["foco"] - 0.3, "objeção (desfocado)")]
            momentos += [(m["fim"] - 0.05, f"{m['area']}  {m['ini']:.1f}s") for m in plano["marcas"]]
            momentos += [(e["corte"] + 1.0, f"depois  {e['corte']:.1f}s")]
            momentos += [((sg["ini"] + sg["fim"]) / 2, f"{sg['angulo']} {sg['estado']}  {sg['ini']:.1f}s")
                         for sg in plano["segmentos"] if sg["ini"] > e["corte"] + 2 and sg["fim"] - sg["ini"] > 0.6]
        elif plano["estilo"] == "contorno":
            momentos = [(plano["eventos"]["corte"] - 0.05, "linhas: " + ", ".join(plano["areas"]))]
            momentos += [((sg["ini"] + sg["fim"]) / 2, f"{sg['angulo']} {sg['estado']}  {sg['ini']:.1f}s")
                         for sg in plano["segmentos"] if sg["ini"] >= plano["eventos"]["corte"]]
        else:
            momentos = []
            for m in plano["marcas"]:
                nome = m.get("area") or ("capa" if m["ini"] == 0 else "setas" if m.get("crescer") == 0.4 else "depois")
                t = {"depois": m["ini"] + 0.8, "setas": min(m["ini"] + 0.45, m["fim"] - 0.15)}.get(nome, m["fim"] - 0.05)
                momentos.append((t, f"{nome}  {m['ini']:.1f}s"))  # setas antes do escurecer do mergulho
            momentos.append((plano["eventos"]["fim"] - 0.05, "tela dividida"))
        quadros = []
        for t, rotulo in momentos:
            if t is None:  # roleta: as duas fotos sobrepostas, para conferir se os olhos ficam no mesmo lugar
                a_, b_ = (quadro_final(base, plano, x, [], {}) for x, _ in momentos[:2])
                la, lb = (cv2.resize(x, (270, 480), interpolation=cv2.INTER_AREA).astype(np.float32) / 255 for x in (a_, b_))
                la, lb = ((x ** 2.2) @ np.array([0.2126, 0.7152, 0.0722], np.float32) for x in (la, lb))
                pisca = float(((np.abs(la - lb) >= 0.1) & (np.minimum(la, lb) < 0.8)).mean())
                if pisca > 0.25:  # o limite usado para quem é sensível a luz piscando
                    print(f"AVISO: a luz das duas fotos é bem diferente e a troca rápida pisca em {pisca:.0%} da tela: "
                          "diga numa linha que pode incomodar quem é sensível a luz piscando")
                out = Image.fromarray(cv2.addWeighted(a_, 0.5, b_, 0.5, 0)).convert("RGBA")
            else:
                out = Image.fromarray(quadro_final(base, plano, t, [], {})).convert("RGBA")
            marc, dm = marcar_zonas(out)
            dm.text((40, 200) if plano["estilo"] != "cartao" else (40, 120), rotulo, font=fonte("tempo"), fill=(255, 196, 0, 255))
            out.alpha_composite(marc)
            quadros.append(out.convert("RGB").resize((W // 3, H // 3), Image.LANCZOS))
        dest = proxima_versao(trab, "previa", ".jpg")
        juntar(quadros).save(dest, quality=88)
        return dest
    t = plano["eventos"]["saida"] - 0.01
    img = base.quadro(plano["segmentos"], t)
    claros = [fundo_claro(img, an) for an in plano["anotacoes"]]
    prgb, alpha = desenhar_anotacoes(plano, estado_anotacoes(plano, t), claros)
    out = Image.fromarray(compor(img, prgb, alpha)).convert("RGBA")
    marc, dm = marcar_zonas(out)
    f = fonte("tempo", 0.8)
    for i, an in enumerate(plano["anotacoes"], 1):
        ref = an["ponto"] or (an["tracos"][0][0] if an["tracos"] else an["pontos"][0])
        x, y = ref[0] - 34, ref[1] - 34
        dm.ellipse([x - 17, y - 17, x + 17, y + 17], fill=(255, 196, 0, 255))
        dm.text((x, y), str(i), font=f, fill=(0, 0, 0, 255), anchor="mm")
        dm.text((x + 22, y - 12), f"{an['texto_em']:.1f}s", font=f, fill=(255, 196, 0, 255))
    out.alpha_composite(marc)
    dest = proxima_versao(trab, "previa", ".jpg")
    out.convert("RGB").save(dest, quality=88)
    return dest


def plano_de_teste(plano, estado):
    if plano.get("estilo") == "doses":  # o antes com as doses e o corte para o depois
        segs = [sg for sg in plano["segmentos"] if sg["ini"] < plano["eventos"]["corte"] + 0.01][:3]
        fim = round(min(segs[-1]["fim"], plano["eventos"]["corte"] + 1.5), 2)
        segs[-1] = dict(segs[-1], fim=fim)
        return dict(plano, segmentos=segs, eventos=dict(plano["eventos"], fim=fim, saida=fim), final=None, musica_embutida=False)
    if plano.get("estilo") == "cartao":  # só o primeiro ângulo do antes, com anel e rótulos
        fim = plano["aneis"][0]["fim"] + 0.1 if plano["aneis"] else plano["segmentos"][0]["fim"]
        segs = [dict(sg, fim=min(sg["fim"], fim)) for sg in plano["segmentos"] if sg["ini"] < fim]
        return dict(plano, segmentos=segs, brilhos=[], eventos=dict(plano["eventos"], fim=round(fim, 2), saida=round(fim, 2)),
                    musica_embutida=False)
    if plano.get("estilo") == "foco":  # a objeção, o foco e a primeira área
        fim = round(plano["marcas"][0]["fim"], 2) if plano["marcas"] else plano["eventos"]["corte"]
        segs = [dict(sg, fim=min(sg["fim"], fim)) for sg in plano["segmentos"] if sg["ini"] < fim]
        return dict(plano, segmentos=segs, eventos=dict(plano["eventos"], fim=fim, saida=fim), final=None, musica_embutida=False)
    if plano.get("estilo") == "contorno":
        segs = [sg for sg in plano["segmentos"] if sg["ini"] < plano["eventos"]["corte"] + 0.01][:2]
        return dict(plano, segmentos=segs, eventos=dict(plano["eventos"], fim=segs[-1]["fim"], saida=segs[-1]["fim"]),
                    final=None, musica_embutida=False)
    if plano.get("estilo") in ("rapido", "cortina", "ritmo", "roleta"):
        return dict(plano, musica_embutida=False)  # já é curto: o teste é o próprio vídeo, sem música
    if plano.get("estilo") == "mapa":
        from mapa import plano_teste
        return plano_teste(plano)
    from plano import linha_do_tempo
    tl = linha_do_tempo(len(plano["anotacoes"]), plano["angulos"], estado, curta=False, teste=True)
    return dict(plano, anotacoes=[dict(plano["anotacoes"][0], **tl["anotacoes"][0])] if plano["anotacoes"] else [],
                segmentos=tl["segmentos"], eventos=tl["eventos"], final=None, musica_embutida=False)


# quadros por parte: o vídeo é desenhado em pedaços (menores nos servidores, para nenhum comando demorar demais)
PARTE = FPS if NUVEM else 2 * FPS
# nos servidores há poucos processadores: a gravação leve é ~4 vezes mais rápida e compensa com menos compressão
QUALIDADE = ["-preset", "veryfast", "-crf", "16"] if NUVEM else ["-preset", "medium", "-crf", "17"]


def divisao(n):
    """[(primeiro, último + 1)] de cada parte. A última leva a sobra: uma parte de 1 ou 2 quadros faria o
    arquivo final anunciar um ritmo diferente de 30 quadros por segundo."""
    k = max(1, n // PARTE)
    return [(i * PARTE, n if i == k - 1 else (i + 1) * PARTE) for i in range(k)]


def processadores():
    """Quantos processos desenham ao mesmo tempo (nos servidores, o limite real está no cgroup)."""
    if os.environ.get("AD_PROCESSOS"):
        return max(1, int(os.environ["AD_PROCESSOS"]))
    n = os.cpu_count() or 2
    try:
        cota, periodo = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        if cota != "max":
            n = min(n, max(1, round(int(cota) / int(periodo))))
    except Exception:
        pass
    return n if n <= 3 else min(4, n // 2)


def desenhar_partes(pasta, trab, estado, limite=0):
    """Trabalho de um processo: pega a próxima parte livre, desenha, grava e repete até acabar (ou até o
    limite de tempo, mas sempre terminando a parte em que está: assim todo comando avança)."""
    t0 = time.time()
    cv2.setNumThreads(2)
    plano = ler_json(pasta / "plano.json")
    n = int(round(plano["eventos"]["fim"] * FPS))
    base, cache, claros = Base(trab, estado), {}, []
    if plano.get("estilo") in (None, "anotacoes"):
        img0 = base.quadro(plano["segmentos"], plano["eventos"]["saida"] - 0.01)
        claros = [fundo_claro(img0, an) for an in plano["anotacoes"]]
    for i, (q0, q1) in enumerate(divisao(n)):
        pronta = pasta / f"p{i:04d}.mp4"
        if pronta.exists():
            continue
        if limite and time.time() - t0 > limite:
            return
        try:
            os.close(os.open(pasta / f"p{i:04d}.trava", os.O_CREAT | os.O_EXCL))
        except FileExistsError:
            continue  # outro processo está nela
        tmp = pasta / f"p{i:04d}.{os.getpid()}.tmp.mp4"
        proc = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                 "-r", str(FPS), "-i", "-", "-c:v", "libx264", *QUALIDADE,
                                 "-threads", "2", "-pix_fmt", "yuv420p", str(tmp)], stdin=subprocess.PIPE)
        try:
            for q in range(q0, q1):
                proc.stdin.write(quadro_final(base, plano, q / FPS, claros, cache).tobytes())
            proc.stdin.close()
        except BrokenPipeError:
            pass
        if proc.wait() != 0:
            sys.exit("o FFmpeg falhou ao gravar uma parte do vídeo")
        os.replace(tmp, pronta)


def limpar(pasta):
    shutil.rmtree(pasta, ignore_errors=True)


def video(trab, caso, estado, plano, teste=False, limite=0):
    """Desenha o vídeo em partes e junta. Com 'limite' (segundos), para antes de o servidor interromper o
    comando e devolve None: rodar de novo continua de onde parou. O mesmo vale se algo cair no meio."""
    if teste:
        plano = plano_de_teste(plano, estado)
    saida = trab / "render"
    saida.mkdir(exist_ok=True)
    # a pasta das partes leva a assinatura do que está sendo desenhado: mudou o plano, começa outra
    fontes = [[p.name, p.stat().st_mtime_ns, p.stat().st_size] for p in sorted(caso.iterdir()) if p.is_file()]
    codigo = [p.stat().st_mtime_ns for p in sorted(Path(__file__).parent.glob("*.py"))]
    chave = json.dumps([plano, {k: v for k, v in estado.items() if k != "etapas"}, fontes, codigo], sort_keys=True, default=str)
    pasta = saida / ("partes-" + hashlib.sha1(chave.encode("utf-8")).hexdigest()[:12])
    for velha in saida.glob("partes-*"):
        if velha != pasta:
            limpar(velha)
    pasta.mkdir(exist_ok=True)
    gravar_json(pasta / "plano.json", plano)
    for resto in list(pasta.glob("*.trava")) + list(pasta.glob("*.tmp.mp4")):
        try:
            resto.unlink()
        except OSError:
            pass
    fim = plano["eventos"]["fim"]
    n = int(round(fim * FPS))
    partes = [pasta / f"p{i:04d}.mp4" for i in range(len(divisao(n)))]
    faltam = lambda: [p for p in partes if not p.exists()]
    if faltam():
        erros = tempfile.TemporaryFile()
        procs = [subprocess.Popen([sys.executable, str(Path(__file__).resolve()), str(caso), "--partes", str(pasta),
                                   "--limite", str(limite)], stderr=erros)
                 for _ in range(min(processadores(), len(faltam())))]
        falhou = any([p.wait() != 0 for p in procs])
        if faltam() and not falhou:
            print(f"CONTINUA: {100 * (len(partes) - len(faltam())) // len(partes)}% do vídeo pronto. "
                  "Rode o mesmo comando de novo para continuar.")
            return None
        if faltam():
            erros.seek(0)
            sys.exit("Não consegui desenhar o vídeo:\n" + erros.read().decode("utf-8", "ignore").strip()[-1500:])

    dest = proxima_versao(saida, "teste" if teste else "antes-depois", ".mp4")
    (pasta / "lista.txt").write_text("".join(f"file '{p.name}'\n" for p in partes), encoding="utf-8")
    cmd = [ffmpeg(), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(pasta / "lista.txt")]
    mus = estado.get("musica", {}).get("arquivo") if plano.get("musica_embutida") else None
    if mus:
        mp = Path(mus) if Path(mus).is_absolute() else caso / mus
        # música mais curta que o vídeo: repete; o corte é sempre na duração exata do vídeo
        some = plano.get("musica_saida", 1.0)  # quanto a música leva para sumir no fim
        ini_m = float(plano.get("musica_inicio") or 0.0)  # a faixa pode começar adiantada (virada no depois)
        cmd += ["-stream_loop", "-1", "-ss", f"{ini_m:.3f}", "-i", str(mp), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k",
                "-af", f"afade=t=out:st={max(0, fim - some):.2f}:d={some}"]
    cmd += ["-t", f"{n / FPS:.3f}", "-c:v", "copy", "-movflags", "+faststart", str(dest)]
    if subprocess.run(cmd).returncode != 0:
        sys.exit("FFmpeg falhou ao juntar o vídeo.")
    limpar(pasta)
    folha = dest.with_name(dest.stem + "_folha.jpg")
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(dest), "-vf", f"fps=2,scale=180:-1,tile=8x{max(1, -(-int(fim * 2) // 8))}",
                    "-frames:v", "1", "-q:v", "3", str(folha)], check=False)
    return dest, folha


def main():
    utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("caso")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--previa", action="store_true")
    g.add_argument("--teste", action="store_true")
    g.add_argument("--partes", help=argparse.SUPPRESS)  # uso interno: um dos processos que desenham
    ap.add_argument("--limite", type=float, default=float(os.environ.get("AD_LIMITE") or (45 if NUVEM else 0)),
                    help="segundos de desenho por vez (0 = até o fim)")
    a = ap.parse_args()
    caso = Path(a.caso).expanduser().resolve()
    trab = pasta_trabalho(caso)
    if a.partes:
        desenhar_partes(Path(a.partes), trab, ler_json(trab / "estado.json"), a.limite)
        return
    estado, plano = ler_json(trab / "estado.json"), ler_json(trab / "plano.json")
    if not plano:
        sys.exit("Rode o plano.py antes.")
    if a.previa:
        print("prévia (só para você conferir; faixas vermelhas = botões do Instagram):", previa(trab, estado, plano))
        return
    feito = video(trab, caso, estado, plano, teste=a.teste, limite=a.limite)
    if feito is None:
        return
    dest, folha = feito
    estado.setdefault("etapas", {})["render" if not a.teste else "teste"] = dest.name
    gravar_json(trab / "estado.json", estado)
    print("vídeo:", entregar(dest))
    print("folha (só para você conferir):", folha)
    if estado.get("musica", {}).get("origem") == "app" and not a.teste:
        ini_m = float(plano.get("musica_inicio") or 0.0)
        quando = f" + {int(ini_m // 60)}:{ini_m % 60:04.1f}" if ini_m > 0 else ""
        print(f"sem música no arquivo: no Instagram, comece a faixa no ponto em que começa a gravação de tela{quando}.")


if __name__ == "__main__":
    main()
