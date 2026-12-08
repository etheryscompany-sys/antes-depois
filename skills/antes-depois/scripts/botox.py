"""Botox (toxina botulínica), igual em todos os estilos: alguns pontinhos na testa e, nos estilos que
escrevem, a palavra "Botox" ali mesmo (pedido do dono, 08/12). Testa, glabela e pés de galinha são a mesma
região, "botox": contam uma vez só, e os pontinhos vão onde a pessoa disse. No estilo doses, quem tem dose
própria na glabela ou nos pés de galinha continua separado.
"""
import re
import unicodedata

import numpy as np

AREA, TEXTO = "botox", "Botox"
LUGARES = {"botox": "testa", "toxina": "testa", "toxina botulinica": "testa", "testa": "testa", "glabela": "glabela",
           "entre as sobrancelhas": "glabela", "pes de galinha": "pes_de_galinha", "pe de galinha": "pes_de_galinha"}
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152,
        148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
_lugares = ["testa"]  # onde vão os pontinhos deste vídeo (um plano por vez)


def limpar(nome):
    s = unicodedata.normalize("NFD", nome.strip().lower().replace("_", " "))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def juntar(areas):
    """Troca botox, testa, glabela e pés de galinha por uma região só, no lugar da primeira."""
    global _lugares
    out, lugares = [], []
    for a in areas:
        lugar = LUGARES.get(limpar(a))
        if lugar:
            lugares.append(lugar)
        a = AREA if lugar else a
        if a not in out:
            out.append(a)
    _lugares = list(dict.fromkeys(lugares)) or ["testa"]
    return out


def e_botox(nome):
    return limpar(nome) in LUGARES


def texto(dose=None):
    """'Botox', ou 'Botox 20 UI' quando a pessoa disse a dose (toxina se mede em unidades)."""
    d = (dose or "").strip()
    if not d:
        return TEXTO
    if not d[0].isdigit():
        return d if e_botox(d.split()[0]) else f"{TEXTO} {d}"
    d = re.sub(r"(\d)\.(\d)", r"\1,\2", d)
    d = re.sub(r"^([\d,]+)\s*(?:u\.?i\.?|u|unid\w*)?(?=\s|$)", r"\1 UI", d, flags=re.I)
    return f"{TEXTO} {d}"


def pontos(P, u):
    """Os pontinhos no espaço do quadro, da esquerda para a direita. De lado, só os que caem no rosto visível."""
    import cv2
    p = lambda i: P[i, :2].astype(float)
    sobe = p(10) - p(9)  # da raiz das sobrancelhas até a raiz do cabelo
    out = []
    for lugar in _lugares:
        if lugar == "testa":
            fila = [p(i) for i in (104, 69, 151, 299, 333)]
            out += [q + 0.06 * sobe for q in fila]
            out += [(a + b) / 2 + 0.3 * sobe for a, b in zip(fila[:-1], fila[1:])]
        elif lugar == "glabela":
            out += [p(8), p(55) + 0.16 * sobe, p(285) + 0.16 * sobe, p(65) + 0.24 * sobe, p(295) + 0.24 * sobe]
        else:
            for canto, borda in ((33, 127), (263, 356)):
                fora = np.sign(p(borda)[0] - p(1)[0])
                out += [p(canto) + [fora * x * u, y * u] for x, y in ((0.5, -0.45), (0.62, 0.0), (0.5, 0.45))]
    oval = np.array([p(i) for i in OVAL], np.float32)
    dentro = [q for q in out if cv2.pointPolygonTest(oval, (float(q[0]), float(q[1])), True) > 0.16 * u]
    return [[round(float(x), 1), round(float(y), 1)] for x, y in sorted(dentro or out, key=lambda q: q[0])]


def raio(u):
    return round(float(np.clip(0.1 * u, 6.0, 10.0)), 1)


def itens(P, u, cor=(255, 255, 255)):
    """Os pontinhos no formato das marcas dos estilos rapido, contorno e foco."""
    return [{"pontos": pontos(P, u), "bolinhas": True, "raio": raio(u), "cor": cor}]


def centro_texto(P):
    """Centro da palavra na testa, no espaço do quadro: entre as sobrancelhas e os pontinhos."""
    a, b = P[9, :2].astype(float), P[10, :2].astype(float)
    return a + 0.27 * (b - a)
