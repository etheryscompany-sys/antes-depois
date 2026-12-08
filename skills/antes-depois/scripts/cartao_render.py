"""Render do estilo cartao: o plano está no espaço do quadro 1080x1920; aqui tudo é desenhado já no
tamanho do cartão (65%: menos da metade dos pixels) e composto sobre o fundo preto com grade.

Linguagem de movimento copiada da referência (02/12/2026, quadro a quadro): tudo entra e sai com
desfoque + opacidade + escala, com freada suave; rótulos = cápsula pontilhada em volta da área que se
desenha, linha pontilhada em S que corre do texto até a área com uma seta na ponta, e o texto que se
digita com letras embaralhadas na frente; anel que cai grande e desfocado e encaixa no rosto; clarões
de luz com manchas coloridas que sobem rápido e somem devagar, com a imagem nova ganhando foco.
Chamado pelo render.py (quadro_final)."""
import math
import random
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from comum import FONTES, H, W, fonte

SS = 2
_C = {}  # caches de módulo: fundo, máscara, aro, textos, logo
EMBARALHO = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz0123456789#%&*+=?"


def clamp(x):
    return max(0.0, min(1.0, x))


def suave(k):
    k = clamp(k)
    return k * k * (3 - 2 * k)


def sai(k):
    """Freada suave (ease-out cúbico): rápido no começo, assenta no fim."""
    k = clamp(k)
    return 1 - (1 - k) ** 3


# ---------- peças fixas da tela ----------

def mascara(w, h, raio):
    """Máscara do retângulo arredondado (0..1), com borda suave."""
    k = ("mask", w, h, raio)
    if k not in _C:
        im = Image.new("L", (w * 4, h * 4), 0)
        ImageDraw.Draw(im).rounded_rectangle([0, 0, w * 4 - 1, h * 4 - 1], radius=raio * 4, fill=255)
        _C[k] = np.asarray(im.resize((w, h), Image.LANCZOS), np.float32) / 255
    return _C[k]


def fundo(c, lateral):
    """Preto com grade fina, vinheta, o halo do cartão e o @ na vertical ao lado (uint8)."""
    k = ("fundo", lateral)
    if k in _C:
        return _C[k]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    base = np.full((H, W, 3), 9.0, np.float32)
    grade = ((xx % 60) < 1.2) | ((yy % 60) < 1.2)
    base[grade] += 9.0
    d = np.hypot((xx - W / 2) / W, (yy - H / 2) / H)
    base *= (1.0 - 0.55 * np.clip(d, 0, 1))[..., None]
    img = Image.fromarray(base.clip(0, 255).astype(np.uint8)).convert("RGBA")
    halo = Image.new("L", (W, H), 0)
    ImageDraw.Draw(halo).rounded_rectangle([c["x0"], c["y0"], c["x0"] + c["w"], c["y0"] + c["h"]], radius=c["raio"],
                                           outline=255, width=6)
    halo = halo.filter(ImageFilter.GaussianBlur(18))
    img.alpha_composite(Image.merge("RGBA", (*[Image.new("L", (W, H), 255)] * 3, halo.point(lambda v: int(v * 0.35)))))
    if lateral:
        # @ na vertical, os três pontos e um traço, à direita do cartão (acima dos botões do Reels)
        f = fonte("rotulo", 0.62)
        larg = int(f.getlength(lateral)) + 8
        tx = Image.new("RGBA", (larg, 40), (0, 0, 0, 0))
        ImageDraw.Draw(tx).text((4, 20), lateral, font=f, fill=(255, 255, 255, 200), anchor="lm")
        tx = tx.rotate(-90, expand=True)
        x, y = c["x0"] + c["w"] + 22, c["y0"] + 70
        img.alpha_composite(tx, (int(x), int(y)))
        d2 = ImageDraw.Draw(img)
        yb = y + tx.size[1] + 26
        for i in range(3):
            d2.ellipse([x + 17, yb + i * 13, x + 23, yb + i * 13 + 6], fill=(255, 255, 255, 200))
        d2.line([x + 20, yb + 56, x + 20, min(H * 0.46, yb + 360)], fill=(255, 255, 255, 120), width=2)
    _C[k] = np.asarray(img.convert("RGB"), np.uint8)
    return _C[k]


def aro(c):
    """Aro de vidro: borda branca fina, brilho interno, reflexo forte no alto e um mais fraco embaixo."""
    k = ("aro", c["w"], c["h"])
    if k in _C:
        return _C[k]
    w, h, r = c["w"] * SS, c["h"] * SS, c["raio"] * SS
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(lay).rounded_rectangle([SS, SS, w - SS - 1, h - SS - 1], radius=r, outline=(255, 255, 255, 200),
                                          width=int(2.4 * SS))
    brilho = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(brilho).rounded_rectangle([6 * SS, 6 * SS, w - 6 * SS, h - 6 * SS], radius=r,
                                             outline=(255, 255, 255, 80), width=int(12 * SS))
    lay.alpha_composite(brilho.filter(ImageFilter.GaussianBlur(10 * SS)))
    reflexo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(reflexo)
    dr.rounded_rectangle([int(w * 0.28), 0, int(w * 0.72), int(8 * SS)], radius=4 * SS, fill=(255, 255, 255, 245))
    dr.rounded_rectangle([int(w * 0.36), h - int(5 * SS), int(w * 0.64), h], radius=3 * SS, fill=(255, 255, 255, 110))
    lay.alpha_composite(reflexo.filter(ImageFilter.GaussianBlur(4 * SS)))
    arr = np.asarray(lay.reduce(SS), np.float32) / 255
    a = arr[..., 3].copy()
    _C[k] = (arr[..., :3] * a[..., None], a)
    return _C[k]


# ---------- textos ----------

def sprite_titulo(linhas, papel, cor=(255, 255, 255), desfoque=0.0, espaco=0.06, escala=1.0, sombra=True):
    """Texto com espaço entre as letras, sombra leve e desfoque de entrada; (rgb pré-mult., alpha)."""
    k = ("tit", tuple(linhas), papel, tuple(cor), round(desfoque), espaco, escala, sombra)
    if k in _C:
        return _C[k]
    f = fonte(papel, SS * escala)
    tam = FONTES[papel][1] * SS * escala
    esp = tam * espaco
    medir = lambda s: f.getlength(s) + esp * max(len(s) - 1, 0)
    passo = tam * (1.12 if espaco else 1.2)
    folga = int(tam * 0.5 + desfoque * SS * escala * 3)
    w = int(max([medir(l) for l in linhas] + [1]) + 2 * folga)
    h = int(passo * len(linhas) + 2 * folga)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sb = Image.new("L", (w, h), 0)
    d, ds = ImageDraw.Draw(im), ImageDraw.Draw(sb)
    for i, l in enumerate(linhas):
        x = (w - medir(l)) / 2
        y = folga + passo * (i + 0.5)
        if espaco:
            for ch in l:
                d.text((x, y), ch, font=f, fill=(*cor, 255), anchor="lm")
                ds.text((x, y + SS * 2), ch, font=f, fill=170, anchor="lm")
                x += f.getlength(ch) + esp
        else:
            d.text((x, y), l, font=f, fill=(*cor, 255), anchor="lm")
            ds.text((x, y + SS * 2), l, font=f, fill=150, anchor="lm")
    base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if sombra:
        base.putalpha(sb.filter(ImageFilter.GaussianBlur(5 * SS * escala)))
    base.alpha_composite(im)
    if desfoque > 0.5:
        base = base.filter(ImageFilter.GaussianBlur(desfoque * SS * escala))
    arr = np.asarray(base.reduce(SS), np.float32) / 255
    a = arr[..., 3].copy()
    _C[k] = (arr[..., :3] * a[..., None], a)
    if len(_C) > 4000:  # textos digitados geram muitas variações: não deixa o cache crescer sem fim
        for kk in [x for x in _C if isinstance(x, tuple) and x and x[0] == "tit"][:2000]:
            _C.pop(kk, None)
    return _C[k]


def misturar(frame, x0, y0, prgb, a, opac=1.0):
    """frame float (0..255) = frame*(1-a) + prgb*255, numa janela a partir de (x0, y0)."""
    h, w = a.shape
    X0, Y0, X1, Y1 = max(0, x0), max(0, y0), min(frame.shape[1], x0 + w), min(frame.shape[0], y0 + h)
    if X1 <= X0 or Y1 <= Y0 or opac <= 0:
        return
    aa = np.ascontiguousarray(a[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0], np.float32)
    pp = np.ascontiguousarray(prgb[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0], np.float32)
    inv = cv2.merge([1.0 - aa * np.float32(opac)] * 3)
    reg = np.ascontiguousarray(frame[Y0:Y1, X0:X1], np.float32)
    frame[Y0:Y1, X0:X1] = cv2.scaleAdd(pp, float(opac * 255), cv2.multiply(reg, inv))


def escalar(prgb, a, z, sig=0.0):
    """Sprite ampliado/reduzido (z) e desfocado (sig px), para entradas com escala e desfoque."""
    if abs(z - 1) > 0.003:
        w, h = max(1, int(a.shape[1] * z)), max(1, int(a.shape[0] * z))
        prgb, a = cv2.resize(prgb, (w, h), interpolation=cv2.INTER_LINEAR), cv2.resize(a, (w, h), interpolation=cv2.INTER_LINEAR)
    if sig > 0.4:
        prgb, a = cv2.GaussianBlur(prgb, (0, 0), sig), cv2.GaussianBlur(a, (0, 0), sig)
    return prgb, a


def ler_logo(trab, nome, s):
    k = ("logo", nome, s)
    if k not in _C:
        im = Image.open(Path(trab).parent / nome).convert("RGBA")
        esc = min(W * 0.62 / im.width, H * 0.16 / im.height) * s
        im = im.resize((max(1, int(im.width * esc)), max(1, int(im.height * esc))), Image.LANCZOS)
        arr = np.asarray(im, np.float32) / 255
        a = arr[..., 3].copy()
        _C[k] = (arr[..., :3] * a[..., None], a)
    return _C[k]


# ---------- conteúdo (já no tamanho do cartão) ----------

def no_cartao(img, c):
    return cv2.resize(img, (c["w"], c["h"]), interpolation=cv2.INTER_AREA).astype(np.float32)


def fundo_desfocado(base, ang, est, tinta, c):
    """Depois bem de perto e bem desfocado (vira luz e cor, sem dar para reconhecer o rosto), tingido."""
    kk = ("desf", ang, est, tuple(tinta))
    if kk not in _C:
        img = base.parado(ang, est, (W * 0.42, H * 0.36, 2.4)).astype(np.float32)
        p = cv2.resize(img, (W // 24, H // 24), interpolation=cv2.INTER_AREA)
        p = cv2.GaussianBlur(p, (0, 0), 2.6)
        img = cv2.resize(p, (c["w"], c["h"]), interpolation=cv2.INTER_CUBIC)
        lum = img.mean(axis=2, keepdims=True)
        t = np.array(tinta, np.float32) / 255
        if t[2] > t[0]:  # azul: frio e escuro, como na referência
            img = lum * np.array([0.25, 0.42, 0.95]) * 0.9 + img * 0.12
        else:
            img = lum * t * 0.75 + img * 0.25
        yy = np.linspace(0, 1, c["h"], dtype=np.float32)[:, None, None]
        img *= 0.55 + 0.45 * (1 - yy)
        _C[kk] = img.clip(0, 255).astype(np.float32)
    return _C[kk]


def luz_viva(frame, t, tinta, forca=0.32):
    """Manchas de luz que passeiam devagar no fundo (o fundo nunca fica parado, como na referência)."""
    h, w = frame.shape[:2]
    if ("gm", h, w) not in _C:
        yy, xx = np.mgrid[0:h:6, 0:w:6].astype(np.float32)
        _C[("gm", h, w)] = (xx, yy)
    xx, yy = _C[("gm", h, w)]
    azul = tinta[2] > tinta[0]
    cores = ([(170, 205, 255), (255, 255, 255), (120, 160, 255)] if azul else [(255, 225, 190), (255, 245, 230), (255, 190, 150)])
    luz = np.zeros(xx.shape + (3,), np.float32)
    for i, cor in enumerate(cores):
        cx = w * (0.5 + 0.38 * math.sin(0.33 * t + i * 2.1))
        cy = h * (0.42 + 0.3 * math.cos(0.27 * t + i * 1.7))
        rr = (0.22 + 0.06 * i) * h
        g = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * rr * rr)) * (0.9 if i == 1 else 0.6)
        luz += g[..., None] * (np.array(cor, np.float32) / 255)
    luz = cv2.resize(np.clip(luz * forca, 0, 1), (w, h), interpolation=cv2.INTER_LINEAR)
    frame[:] = 255 - (255 - frame) * (1 - luz)


def tela_dividida(base, s, t, c, e):
    """Antes em cima e depois embaixo num cartão menor, sobre o depois desfocado (azul) com luz viva.
    O cartão menor entra encolhendo e ganhando foco, de dentro do clarão."""
    wi, hi = int(c["w"] * 0.8), int(c["h"] * 0.78) // 2 * 2
    x0, y0 = (c["w"] - wi) // 2, int(c["h"] * 0.095)
    kk = ("div", s["angulo"], tuple(s["rosto"]))
    if kk not in _C:
        cx, cy, z = s["rosto"]
        metades = []
        for est, cen in (("antes", H / 4), ("depois", 3 * H / 4)):
            m = base._metade(s["angulo"], est, cx, cy, z, cen)
            m = m[:H // 2] if est == "antes" else m[H // 2:]
            larg = int(round((H / 2) * wi / (hi / 2)))
            xc = max(0, (W - larg) // 2)
            metades.append(cv2.resize(m[:, xc:xc + larg], (wi, hi // 2), interpolation=cv2.INTER_AREA))
        _C[kk] = [mm.astype(np.float32) for mm in metades]
    k = clamp((t - s["ini"]) / max(s["fim"] - s["ini"], 1e-6))
    zk = s["zoom"][0] + (s["zoom"][1] - s["zoom"][0]) * k
    partes = []
    for mm in _C[kk]:
        h2, w2 = mm.shape[:2]
        cw, ch = int(round(w2 / zk)), int(round(h2 / zk))
        xa, ya = (w2 - cw) // 2, (h2 - ch) // 2
        partes.append(cv2.resize(mm[ya:ya + ch, xa:xa + cw], (w2, h2), interpolation=cv2.INTER_LINEAR))
    dentro = np.concatenate(partes, axis=0)
    tam = FONTES["cartao_apoio"][1] * e
    meio = hi // 2
    for texto, topo in (("ANTES", meio - tam * 1.55), ("DEPOIS", meio + tam * 0.15)):
        prgb, a = sprite_titulo([texto], "cartao_apoio", espaco=0.08, escala=e)
        misturar(dentro, int(12 - tam * 0.5), int(topo - tam * 0.35), prgb, a, 0.95)
    msk = mascara(wi, hi, int(c["w"] * 0.07))
    out = fundo_desfocado(base, s["angulo"], "depois", (205, 226, 255), c).copy()
    luz_viva(out, t, (205, 226, 255))
    ke = sai((t - s["ini"]) / s.get("entra", 0.8))
    z, sig = 1.0 + 0.2 * (1 - ke), 7.0 * (1 - ke)
    sombra = cv2.GaussianBlur(msk, (0, 0), 14) * 0.45
    pr, al = escalar(np.zeros_like(dentro), sombra, z, sig)
    misturar(out, int(c["w"] / 2 - al.shape[1] / 2), int(y0 + hi / 2 - al.shape[0] / 2 + 14), pr, al)
    pr, al = escalar(dentro / 255 * msk[..., None], msk, z, sig)
    misturar(out, int(c["w"] / 2 - al.shape[1] / 2), int(y0 + hi / 2 - al.shape[0] / 2), pr, al)
    return out


def conteudo(base, plano, t, cache):
    c = plano["cartao"]
    segs = plano["segmentos"]
    s = next((x for x in segs if x["ini"] <= t < x["fim"]), segs[-1])
    i = segs.index(s)
    tipo = s["tipo"]
    if tipo == "cartao_div":
        return tela_dividida(base, s, t, c, c["w"] / W), (i, round(t, 3)), s
    if tipo == "cartao_fundo":
        fr = fundo_desfocado(base, s["angulo"], s["estado"], s["tinta"], c).copy()
        luz_viva(fr, t, s["tinta"])
        return fr, (i, round(t, 3)), s
    cam = s.get("camera")
    muda = tipo in ("video", "mistura") or (cam is not None and cam["de"] != cam["para"])
    kb = (i, round(t, 3) if muda else -1)
    if cache.get("cart_k") != kb:
        im = no_cartao(base.quadro([s], t), c)
        if s.get("angulo") == "durante":  # o nome do procedimento fica no alto: escurece o topo para ler
            yy = np.linspace(0, 1, c["h"], dtype=np.float32)
            im *= (1 - 0.68 * np.clip(1 - yy / 0.36, 0, 1) ** 1.2)[:, None, None]
        cache["cart_k"], cache["cart_v"] = kb, im
    return cache["cart_v"].copy(), kb, s


# ---------- rótulos: cápsula, linha com seta e texto digitado ----------

def pontilhado(d, pts, f, e, raio=2.6, passo=10.0, alfa=235, fechado=False):
    """Pontos ao longo do caminho até a fração f; devolve a ponta (posição e direção) para a seta."""
    pts = np.array(pts, float) * e
    if fechado:
        pts = np.vstack([pts, pts[:1]])
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    acc = np.r_[0, np.cumsum(seg)]
    total = acc[-1] * clamp(f)
    raio, passo = raio * e * SS, passo * e
    s, ponta, direc = 0.0, pts[0], np.array([1.0, 0.0])
    while s <= total:
        i = int(np.clip(np.searchsorted(acc, s, "right"), 1, len(pts) - 1))
        k = (s - acc[i - 1]) / max(acc[i] - acc[i - 1], 1e-9)
        q = pts[i - 1] + (pts[i] - pts[i - 1]) * k
        x, y = q * SS
        d.ellipse([x - raio, y - raio, x + raio, y + raio], fill=(255, 255, 255, alfa))
        ponta, direc = q, (pts[i] - pts[i - 1]) / max(np.linalg.norm(pts[i] - pts[i - 1]), 1e-9)
        s += passo
    return ponta, direc


def seta(d, ponta, direc, e, alfa):
    tam = 15 * e
    n = np.array([-direc[1], direc[0]])
    a = ponta + direc * tam * 0.55
    b = ponta - direc * tam * 0.45
    d.polygon([tuple(a * SS), tuple((b + n * tam * 0.5) * SS), tuple((b - n * tam * 0.5) * SS)], fill=(255, 255, 255, alfa))


def sprite_digitado(linhas, n, extra, escala):
    """Texto já na posição final (cada linha centrada como no texto completo), com só as n primeiras
    letras visíveis e 'extra' letras embaralhadas logo depois: o texto não anda enquanto é digitado."""
    k = ("dig", tuple(linhas), n, extra, escala)
    if k in _C:
        return _C[k]
    f = fonte("rotulo", SS * escala)
    tam = FONTES["rotulo"][1] * SS * escala
    passo, folga = tam * 1.2, int(tam * 0.5)
    w = int(max(f.getlength(l) for l in linhas) + 2 * folga)
    h = int(passo * len(linhas) + 2 * folga)
    im, sb = Image.new("RGBA", (w, h), (0, 0, 0, 0)), Image.new("L", (w, h), 0)
    d, ds = ImageDraw.Draw(im), ImageDraw.Draw(sb)
    cont = 0
    for i, l in enumerate(linhas):
        x = (w - f.getlength(l)) / 2
        y = folga + passo * (i + 0.5)
        for ch in l:
            if cont < n:
                vis, alfa = ch, 255
            elif cont < n + len(extra):
                vis, alfa = (" " if ch == " " else extra[cont - n]), 200
            else:
                vis, alfa = None, 0
            if vis:
                d.text((x, y), vis, font=f, fill=(255, 255, 255, alfa), anchor="lm")
                ds.text((x, y + SS * 2), vis, font=f, fill=150, anchor="lm")
            x += f.getlength(ch)
            cont += 1
    base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    base.putalpha(sb.filter(ImageFilter.GaussianBlur(5 * SS * escala)))
    base.alpha_composite(im)
    arr = np.asarray(base.reduce(SS), np.float32) / 255
    a = arr[..., 3].copy()
    _C[k] = (arr[..., :3] * a[..., None], a)
    if len(_C) > 4000:
        for kk in [x for x in _C if isinstance(x, tuple) and x and x[0] in ("dig", "tit")][:2000]:
            _C.pop(kk, None)
    return _C[k]


def texto_digitado(linhas, f, quadro, semente):
    """Linhas até f (0..1) com 2 letras embaralhadas na frente do que já foi digitado (efeito de decodificar)."""
    total = sum(len(l) for l in linhas)
    n = int(total * clamp(f))
    rnd = random.Random(semente * 1000 + quadro)
    out, resto = [], n
    embaralha = 0 if n >= total else min(2, total - n)
    for l in linhas:
        if resto >= len(l):
            out.append(l)
            resto -= len(l)
            continue
        vis = l[:resto]
        extra = "".join(" " if ch == " " else rnd.choice(EMBARALHO) for ch in l[resto:resto + embaralha])
        out.append(vis + extra)
        embaralha, resto = 0, 0
        out += [""] * (len(linhas) - len(out))
        break
    return out


def estado_rotulos(plano, t):
    itens = []
    for i, r in enumerate(plano["rotulos"]):
        if r["ini"] <= t < r["fim"]:
            tau = t - r["ini"]
            fc = round(sai(tau / 0.6), 2) if r.get("contorno") else 1.0
            fl = round(sai((tau - 0.1) / 0.55), 2)
            ft = round(clamp((t - r["texto_em"]) / 0.5), 2) if t >= r["texto_em"] else -1.0
            saida = round(clamp((r["fim"] - t) / 0.3), 2)
            itens.append((i, fc, fl, ft, saida))
    return tuple(itens)


def aplicar_rotulos(frame, plano, chave, quadro, cache):
    if not chave:
        return
    c = plano["cartao"]
    e = c["w"] / W
    k_linhas = tuple((i, fc, fl, saida) for i, fc, fl, ft, saida in chave)
    if cache.get("rot_k") != k_linhas:
        pts = []
        for i, *_ in chave:
            r = plano["rotulos"][i]
            pts += r["caminho"] + (r.get("contorno") or []) + [r["ancora"]]
        pts = np.array(pts) * e
        bx0, by0 = int(max(0, pts[:, 0].min() - 24)), int(max(0, pts[:, 1].min() - 24))
        bx1, by1 = int(min(c["w"], pts[:, 0].max() + 24)), int(min(c["h"], pts[:, 1].max() + 24))
        lay = Image.new("RGBA", (max(1, bx1 - bx0) * SS, max(1, by1 - by0) * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        off = np.array([bx0, by0]) / e
        for i, fc, fl, saida in k_linhas:
            r = plano["rotulos"][i]
            al = int(240 * saida)
            if r.get("contorno"):
                pontilhado(d, np.array(r["contorno"]) - off, fc, e, raio=2.2, passo=8.5, alfa=al, fechado=True)
            if fl > 0 and r["caminho"]:
                ponta, direc = pontilhado(d, np.array(r["caminho"]) - off, fl, e, alfa=al)
                seta(d, ponta, direc, e, al)
        arr = np.asarray(lay.reduce(SS), np.float32) / 255
        a = arr[..., 3].copy()
        cache["rot_k"], cache["rot_v"] = k_linhas, (arr[..., :3] * a[..., None], a, bx0, by0)
    prgb, a, bx0, by0 = cache["rot_v"]
    misturar(frame, bx0, by0, prgb, a)
    for i, fc, fl, ft, saida in chave:
        if ft < 0:
            continue
        r = plano["rotulos"][i]
        total = sum(len(l) for l in r["linhas"])
        n = int(total * ft)
        rnd = random.Random(i * 1000 + quadro)  # as letras embaralhadas trocam a cada quadro
        extra = "" if n >= total else "".join(rnd.choice(EMBARALHO) for _ in range(min(2, total - n)))
        rgb, al = sprite_digitado(r["linhas"], n, extra, e)
        cx, topo = r["texto_centro_topo"]
        folga = int(FONTES["rotulo"][1] * e * 0.5)
        misturar(frame, int(round(cx * e - al.shape[1] / 2)), int(round(topo * e - folga)), rgb, al, saida)


# ---------- anel ----------

def camada_anel(an, e, escala, alfa):
    """Anel tracejado inteiro (traços grossos), na escala pedida; (rgb pré-mult., alpha, x0, y0)."""
    k = ("anel", tuple(an["centro"]), tuple(an["raios"]), round(escala, 3), alfa)
    if k in _C:
        return _C[k]
    rx, ry = an["raios"][0] * e * escala, an["raios"][1] * e * escala
    cx, cy = an["centro"][0] * e, an["centro"][1] * e
    m = 16
    w, h = int(2 * rx + 2 * m), int(2 * ry + 2 * m)
    lay = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    ox, oy = rx + m, ry + m
    perim = math.pi * (3 * (rx + ry) - math.sqrt((3 * rx + ry) * (rx + 3 * ry)))
    traco, vao = 40.0 * e * escala, 26.0 * e * escala
    passo_g, traco_g = 360.0 * (traco + vao) / perim, 360.0 * traco / perim
    g = an["a0"]
    while g < an["a0"] + 360 - passo_g * 0.5:
        angs = np.radians(np.linspace(g, g + traco_g, 6))
        d.line([((ox + rx * math.cos(q)) * SS, (oy + ry * math.sin(q)) * SS) for q in angs],
               fill=(238, 238, 238, alfa), width=int(10 * e * escala * SS), joint="curve")
        g += passo_g
    arr = np.asarray(lay.reduce(SS), np.float32) / 255
    a = arr[..., 3].copy()
    _C[k] = (arr[..., :3] * a[..., None], a, int(cx - ox), int(cy - oy))
    return _C[k]


def estado_aneis(plano, t):
    out = []
    for i, an in enumerate(plano["aneis"]):
        if an["ini"] <= t < an["fim"]:
            out.append((i, round(sai((t - an["ini"]) / 0.3), 2), round(clamp((an["fim"] - t) / 0.3), 2)))
    return tuple(out)


def aplicar_aneis(frame, plano, chave):
    e = plano["cartao"]["w"] / W
    for i, k, saida in chave:
        an = plano["aneis"][i]
        # cai grande e desfocado e encaixa no rosto (como na referência); sai desfocando
        escala = 1.0 + 0.38 * (1 - k)
        prgb, a, x0, y0 = camada_anel(an, e, escala, 160)
        sig = 9.0 * (1 - k) + 5.0 * (1 - saida)
        if sig > 0.4:
            prgb, a = cv2.GaussianBlur(prgb, (0, 0), sig), cv2.GaussianBlur(a, (0, 0), sig)
        misturar(frame, x0, y0, prgb, a, k * saida)


# ---------- títulos ----------

def estado_titulos(plano, t):
    out = []
    for i, tt in enumerate(plano["titulos"]):
        if tt["ini"] <= t < tt["fim"]:
            k = sai((t - tt["ini"]) / tt.get("entra", 0.5))
            fora = clamp((tt["fim"] - t) / 0.3)
            out.append((i, round(k, 2), round(fora, 2)))
    return tuple(out)


def aplicar_titulos(frame, plano, chave, trab):
    e = plano["cartao"]["w"] / W
    for i, k, fora in chave:
        tt = plano["titulos"][i]
        entrada = tt.get("entrada", "foco")
        op = k * fora
        desf = 22 * (1 - k) ** 2 + 10 * (1 - fora)  # entra e sai pelo desfoque
        z = 1.0 + 0.07 * (1 - k)                       # e assenta de leve
        dy = 0.0
        if entrada == "zoom":
            z, desf = 1.0 + 1.6 * (1 - k), 26 * (1 - k) ** 1.5 + 10 * (1 - fora)
        elif entrada == "sobe":
            dy = 26 * e * (1 - k)
        cy = tt["centro_y"] * e + dy
        if tt.get("logo"):
            prgb, a = ler_logo(trab, tt["logo"], e)
            prgb, a = escalar(prgb, a, z, desf * e)
            misturar(frame, int(frame.shape[1] / 2 - a.shape[1] / 2), int(cy - a.shape[0] - 14), prgb, a, op)
            cy += 34
        if tt["linhas"]:
            prgb, a = sprite_titulo(tt["linhas"], tt["papel"], tuple(tt.get("cor", (255, 255, 255))), round(desf), escala=e)
            prgb, a = escalar(prgb, a, z)
            misturar(frame, int(frame.shape[1] / 2 - a.shape[1] / 2), int(cy - a.shape[0] / 2), prgb, a, op)


# ---------- luzes ----------

def envelope(b, t):
    """Sobe rápido até o pico e some devagar (luz de filme)."""
    pico = b.get("pico", (b["ini"] + b["fim"]) / 2)
    if t < pico:
        return sai((t - b["ini"]) / max(pico - b["ini"], 1e-6)) ** 1.8
    return (1 - clamp((t - pico) / max(b["fim"] - pico, 1e-6))) ** 2.4  # o pico é curto; o rastro é longo


def chave_luzes(plano, t):
    v = next(((i, round((t - x["ini"]) / (x["fim"] - x["ini"]), 3)) for i, x in enumerate(plano["varreduras"])
              if x["ini"] <= t < x["fim"] + 0.25), None)
    b = next(((i, round(t, 3)) for i, x in enumerate(plano["brilhos"]) if x["ini"] <= t < x["fim"]), None)
    return v, b


def desfoque_clarao(frame, plano, kl):
    """A imagem desfoca quando a luz sobe e ganha foco quando ela some (como a referência)."""
    _, b = kl
    if b is None:
        return
    i, t = b
    sig = 15 * envelope(plano["brilhos"][i], t)
    if sig < 0.6:
        return
    h, w = frame.shape[:2]
    p = cv2.resize(frame, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    p = cv2.GaussianBlur(p, (0, 0), sig / 4)
    frame[:] = cv2.resize(p, (w, h), interpolation=cv2.INTER_LINEAR)


def aplicar_luzes(frame, plano, chave):
    """Faixa de luz que varre o cartão e acende a borda de baixo; clarões com manchas de luz coloridas."""
    v, b = chave
    h, w = frame.shape[:2]
    if v is not None:
        i, k = v
        if k <= 1:
            yc = -0.06 * h + 1.12 * h * k
            yy = np.arange(h, dtype=np.float32)
            esc = h / H
            g = (1.0 * np.exp(-((yy - yc) / (8 * esc)) ** 2) + 0.42 * np.exp(-((yy - yc) / (55 * esc)) ** 2)
                 + 0.14 * np.exp(-((yy - yc) / (200 * esc)) ** 2))
            linhas = np.nonzero(g > 0.004)[0]
            if len(linhas):
                a0, a1 = linhas[0], linhas[-1] + 1
                faixa = frame[a0:a1]
                faixa += (255 - faixa) * g[a0:a1, None, None]
        # quando chega embaixo, a borda de baixo acende e apaga
        dur = plano["varreduras"][i]["fim"] - plano["varreduras"][i]["ini"]
        fl = clamp((k - 0.88) / 0.12) if k <= 1 else 1 - clamp((k - 1) * dur / 0.25)
        if fl > 0:
            n = int(70 * h / H * 2)
            prof = np.linspace(0, 1, n, dtype=np.float32) ** 2 * 0.9 * fl
            frame[h - n:] += (255 - frame[h - n:]) * prof[:, None, None]
    if b is None:
        return 0.0, None
    i, t = b
    br = plano["brilhos"][i]
    env = envelope(br, t)
    if env <= 0.002:
        return 0.0, None
    rnd = random.Random(br.get("semente", i) * 7919)
    base = np.array(br["cor"], np.float32) / 255
    azul = base[2] > base[0]
    # cores saturadas nas bordas e um núcleo claro que atravessa: luz de filme, não névoa cinza
    paleta = ([(0.35, 0.55, 1.0), (0.55, 0.75, 1.0), (0.2, 0.35, 0.95), (0.7, 0.85, 1.0), (0.4, 0.5, 0.9)] if azul else
              [(1.0, 0.5, 0.15), (1.0, 0.7, 0.35), (1.0, 0.38, 0.3), (1.0, 0.82, 0.45), (0.95, 0.45, 0.4)])
    if ("gl", h, w) not in _C:
        yy, xx = np.mgrid[0:h:8, 0:w:8].astype(np.float32)
        _C[("gl", h, w)] = (xx, yy)
    xx, yy = _C[("gl", h, w)]
    k = clamp((t - br["ini"]) / (br["fim"] - br["ini"]))
    luz = np.zeros(xx.shape + (3,), np.float32)
    for j, cor in enumerate(paleta):  # manchas coloridas que entram por um lado e atravessam
        x0, y0 = rnd.uniform(-0.3, 0.6) * w, rnd.uniform(-0.15, 0.75) * h
        vx, vy = rnd.uniform(0.4, 1.0) * w * rnd.choice((-1, 1)), rnd.uniform(-0.3, 0.4) * h
        cx, cy = x0 + vx * k, y0 + vy * k
        rr = rnd.uniform(0.16, 0.3) * h * (0.8 + 0.5 * env)
        g = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * rr * rr))
        luz += (g * rnd.uniform(0.7, 1.1))[..., None] * np.array(cor, np.float32)
    # núcleo claro (o "estouro"), que nasce num canto e passa pelo meio no pico
    nx, ny = w * (0.25 + 0.5 * k), h * (0.2 + 0.35 * k)
    nr = h * (0.12 + 0.3 * env)
    luz += (np.exp(-((xx - nx) ** 2 + (yy - ny) ** 2) / (2 * nr * nr)) * 1.1 * env)[..., None] * np.array((1.0, 0.9, 0.74) if not azul else (0.86, 0.93, 1.0), np.float32)
    ang = rnd.uniform(-0.9, -0.5)  # faixa diagonal (raio de luz de lente)
    pos = (xx * math.cos(ang) + yy * math.sin(ang)) / h - (rnd.uniform(-0.4, 0.2) + 1.2 * k)
    luz += (np.exp(-(pos / 0.07) ** 2) * 0.55)[..., None] * np.array(paleta[1], np.float32)
    # no pico a luz cobre quase tudo, mas com cor e textura (nunca um branco chapado)
    luz = cv2.resize(np.clip(luz * env * 0.9, 0, 0.93), (w, h), interpolation=cv2.INTER_LINEAR)
    frame[:] = 255 - (255 - frame) * (1 - luz)  # mistura de luz ("tela"), nunca tinta chapada
    return env, base * 255


# ---------- vidro ----------

def vidro(frame):
    """Desfoque progressivo na parte de baixo do cartão (vidro fosco), como na referência."""
    h, w = frame.shape[:2]
    if ("rampa", h) not in _C:
        yy = np.linspace(0, 1, h, dtype=np.float32)
        r = np.clip((yy - 0.8) / 0.2, 0, 1) ** 1.2 * 0.9
        _C[("rampa", h)] = np.repeat(np.repeat(r[:, None], w, 1)[..., None], 3, 2).astype(np.float32)
        _C[("lin0", h)] = int(h * 0.79)
    y0 = _C[("lin0", h)]
    parte = frame[y0:]
    p = cv2.resize(parte, (w // 6, max(1, parte.shape[0] // 6)), interpolation=cv2.INTER_AREA)
    p = cv2.resize(cv2.GaussianBlur(p, (0, 0), 2.4), (w, parte.shape[0]), interpolation=cv2.INTER_LINEAR)
    r = _C[("rampa", h)][y0:]
    frame[y0:] = parte * (1 - r) + p * r


# ---------- quadro final ----------

def quadro_cartao(base, plano, t, cache):
    c = plano["cartao"]
    trab = base.trab
    fr, kb, seg = conteudo(base, plano, t, cache)
    quadro = int(round(t * 30))
    kr, ka, kt, kl = estado_rotulos(plano, t), estado_aneis(plano, t), estado_titulos(plano, t), chave_luzes(plano, t)
    # aproximação lenta enquanto os desenhos estão na tela: foto e desenhos se movem juntos
    ap = seg.get("aproxima")
    kz = round(ap[0] + (ap[1] - ap[0]) * suave((t - seg["ini"]) / max(seg["fim"] - seg["ini"], 1e-6)), 4) if ap else 1.0
    digitando = any(0 <= ft < 1 for _, _, _, ft, _ in kr)
    chave = (kb, kr, ka, kt, kl, kz, quadro if digitando else -1)
    if cache.get("cq_k") == chave:  # nada mudou: repete o quadro
        return cache["cq_v"]
    if "grad" not in _C:  # escurece a base para o título ler bem (como na referência)
        yy = np.linspace(0, 1, c["h"], dtype=np.float32)
        g = (1 - 0.38 * np.clip((yy - 0.55) / 0.45, 0, 1) ** 1.4)
        _C["grad"] = np.ascontiguousarray(np.repeat(np.repeat(g[:, None], c["w"], 1)[..., None], 3, 2))
    cv2.multiply(fr, _C["grad"], dst=fr)
    desfoque_clarao(fr, plano, kl)
    aplicar_aneis(fr, plano, ka)
    aplicar_rotulos(fr, plano, kr, quadro, cache)
    if abs(kz - 1) > 1e-4:
        h, w = fr.shape[:2]
        M = np.float32([[kz, 0, (1 - kz) * w / 2], [0, kz, (1 - kz) * h * 0.45]])
        fr = cv2.warpAffine(fr, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    vidro(fr)
    aplicar_titulos(fr, plano, kt, trab)
    forca, cor = aplicar_luzes(fr, plano, kl)
    x0, y0, w, h = c["x0"], c["y0"], c["w"], c["h"]
    if "comp" not in _C:  # fundo do cartão e aro já misturados; só o conteúdo muda
        bg = fundo(c, plano.get("lateral"))
        m = mascara(w, h, c["raio"])[..., None]
        prgb, a = aro(c)
        a = a[..., None]
        fixo = bg[y0:y0 + h, x0:x0 + w].astype(np.float32) * (1 - m) * (1 - a) + prgb * 255
        peso = np.ascontiguousarray(np.repeat(m * (1 - a), 3, 2)).astype(np.float32)
        _C["comp"] = (fixo.astype(np.float32), peso, ((1 - m) * (1 - a)).astype(np.float32), (prgb * 255).astype(np.float32))
    fixo, peso, fora, aro255 = _C["comp"]
    tela = fundo(c, plano.get("lateral")).copy()
    if forca > 0:  # o clarão vaza um pouco para fora do cartão (só em volta dele)
        mg = 200
        X0, Y0, X1, Y1 = max(0, x0 - mg), max(0, y0 - mg), min(W, x0 + w + mg), min(H, y0 + h + mg)
        if "glow" not in _C:
            g = np.zeros((H, W), np.float32)
            g[y0:y0 + h, x0:x0 + w] = mascara(w, h, c["raio"])
            _C["glow"] = cv2.GaussianBlur(g, (0, 0), 60)[Y0:Y1, X0:X1, None]
        zona = tela[Y0:Y1, X0:X1].astype(np.float32)
        zona += (cor - zona) * (_C["glow"] * 0.75 * forca)
        tela[Y0:Y1, X0:X1] = cv2.convertScaleAbs(zona)
        reg = tela[y0:y0 + h, x0:x0 + w].astype(np.float32) * fora + aro255
        reg = cv2.add(reg, cv2.multiply(np.ascontiguousarray(fr, np.float32), peso))
    else:
        reg = cv2.add(fixo, cv2.multiply(np.ascontiguousarray(fr, np.float32), peso))
    tela[y0:y0 + h, x0:x0 + w] = cv2.convertScaleAbs(reg)
    cache["cq_k"], cache["cq_v"] = chave, tela
    return tela


def momentos_previa(plano):
    out = []
    for an in plano["aneis"]:
        seg = next((s for s in plano["segmentos"] if s["ini"] <= an["fim"] - 0.15 < s["fim"]), None)
        rot = seg["angulo"] + " " + seg["estado"] if seg else ""
        out.append((an["fim"] - 0.15, f"{rot}  {an['ini']:.1f}s"))
    for s in plano["segmentos"]:
        if s["tipo"] in ("cartao_div", "cartao_fundo") or s.get("angulo") == "durante":
            out.append((s["ini"] + 1.6, f"{'procedimento' if s.get('angulo') == 'durante' else s['tipo']}  {s['ini']:.1f}s"))
    out.append((plano["eventos"]["fim"] - 0.1, "fim"))
    return sorted(out)
