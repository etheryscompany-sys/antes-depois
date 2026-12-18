"""Etapa 2: monta _CLAUDE/plano.json — anotações (posições a partir dos pontos
do rosto) e linha do tempo (casada com as batidas, se houver música).

Uso:
  python plano.py <caso> --areas olheira,mandibula [--abertura "..."]
                  [--tempo "21 dias depois"] [--final "@clinica"] [--curta]
                  [--procedimento]   (texto com o nome do procedimento em vez do efeito)

Depois de gerar, o plano pode ser editado à mão (textos, pontos, tempos) e o
render usa exatamente o que estiver nele. Rode de novo só para recomeçar.
"""
import argparse
import itertools
import sys
from pathlib import Path

import numpy as np

import alvo
import botox
from comum import (ABERTURA_PADRAO, FONTES, H, LIMITES, W, ZONAS, entrelinha, fonte, gravar_json,
                   ler_config, ler_json, pasta_trabalho, utf8)

# Textos padrão: (problema, efeito, procedimento)
TEXTOS = {
    "olheira": ("Olheiras profundas..", "vamos suavizar.", "vamos preencher."),
    "terco_medio": ("Rosto com queda..", "vamos levantar.", "vamos sustentar."),
    "mandibula": ("Rosto sem contorno..", "vamos definir.", "vamos definir."),
    "queixo": ("Queixo sem projeção..", "vamos projetar.", "vamos projetar."),
    "labios": ("Lábios desidratados..", "vamos hidratar.", "vamos hidratar."),
    "bigode_chines": ("Bigode chinês marcado..", "vamos suavizar.", "vamos preencher."),
    "marionete": ("Linhas de marionete..", "vamos suavizar.", "vamos preencher."),
    "temporas": ("Têmporas fundas..", "vamos repor volume.", "vamos preencher."),
    "nariz": ("Nariz sem harmonia..", "vamos harmonizar.", "vamos harmonizar."),
    "labios_queixo": ("Lábios e queixo..", "vamos harmonizar.", "vamos harmonizar."),
}
APELIDOS = {"terço médio": "terco_medio", "terco medio": "terco_medio", "queda": "terco_medio",
            "malar": "terco_medio", "maçã": "terco_medio", "maca": "terco_medio",
            "contorno": "mandibula", "mandíbula": "mandibula", "lábios": "labios", "labio": "labios",
            "olheiras": "olheira", "sulco": "bigode_chines", "nasogeniano": "bigode_chines",
            "têmporas": "temporas", "tempora": "temporas", "rinomodelação": "nariz"}

LADO = {  # índices do MediaPipe por lado do rosto da paciente
    "R": dict(brow=105, temple=127, malar=116, malar2=123, cheek=205, lower=[143, 111, 117, 118, 119, 120, 121, 128],
              jaw=[132, 58, 172, 136, 150, 149, 176], mouth=61, ala=129, nasolab=[203, 206, 216],
              tempora=[21, 54], oval=[234, 93, 132, 116, 123, 147, 205]),
    "L": dict(brow=334, temple=356, malar=345, malar2=352, cheek=425, lower=[372, 340, 346, 347, 348, 349, 350, 357],
              jaw=[361, 288, 397, 365, 379, 378, 400], mouth=291, ala=358, nasolab=[423, 426, 436],
              tempora=[251, 284], oval=[454, 323, 361, 345, 352, 376, 425]),
}
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152,
        148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
ZOOM_ABERTURA = 1.03


def lerp(a, b, t):
    return a + (b - a) * t


def geometria(area, P, lado, frente, u, frontal=False):
    """Ponto, traços, de onde sai a setinha e o centro desejado do texto (o posicionador ajusta)."""
    L = LADO[lado]
    p = lambda i: P[i, :2].copy()
    fx = np.array([frente, 0.0])
    baixo = np.array([0.0, 1.0])
    g = {"ponto": None, "tracos": [], "liga": None}
    if area == "olheira":
        pts = [p(i) + baixo * 0.1 * u for i in L["lower"][3:8]]
        if frontal:  # de frente: do nariz para fora (a seta não aponta para o meio dos olhos)
            pts = [p(i) + baixo * 0.1 * u for i in L["lower"][1:6]]
        if (pts[-1][0] - pts[0][0]) * frente < 0:
            pts = pts[::-1]
        fim = pts[-1] + fx * 0.5 * u - baixo * 0.6 * u
        if frontal:  # sobe por fora do olho; texto acima da sobrancelha do mesmo lado
            fim = pts[-1] + fx * 0.4 * u - baixo * 1.4 * u
        g["ponto"] = pts[0]
        g["tracos"] = [pts + [fim]]
        g["alvo"] = fim + (fx * 1.3 * u if frontal else fx * 1.6 * u) - baixo * 0.9 * u
    elif area == "terco_medio":
        o = lerp(p(L["temple"]), p(L["malar"]), 0.55)
        e1 = lerp(p(L["malar2"]), p(L["cheek"]), 0.85)
        e2 = p(L["cheek"]) + baixo * 0.6 * u - fx * 0.1 * u
        g["tracos"] = [curva(o, e1, 0.12), curva(o, e2, 0.28)]
        g["liga"] = o
        g["alvo"] = o + fx * 0.3 * u + baixo * 1.9 * u
        if frontal:  # de frente, por fora do rosto: na altura da orelha, ou acima dela
            g["alvo"] = o + fx * 1.4 * u + baixo * 1.6 * u
            g["alvos_extra"] = [o + fx * 1.2 * u - baixo * 1.9 * u]
    elif area == "mandibula":
        pts = alvo.mandibula(P, lado, u, False, 0.45)  # reta, como vai ficar; sempre do ângulo da mandíbula para o queixo
        g["ponto"] = pts[0]
        g["tracos"] = [pts]
        g["liga"] = pts[0]
        g["alvo"] = np.array([np.mean([q[0] for q in pts]), max(q[1] for q in pts) + 1.0 * u])
        if frontal:  # de frente, mais para fora e mais alto: separado dos textos do queixo e dos lábios
            g["alvo"] += fx * 1.8 * u - baixo * 0.5 * u
    elif area == "queixo":
        d = p(152) + (0 if frontal else fx * 0.1 * u)
        g["ponto"] = g["liga"] = d
        if not frontal:  # o contorno do queixo já projetado
            linha = alvo.queixo(P, lado, frente, u, False)
            g["ponto"], g["tracos"], d = linha[4], [linha], linha[-2]
            g["liga"] = d
        g["alvo"] = d + (baixo * 2.1 * u + fx * 0.2 * u if frontal else baixo * 1.5 * u)
    elif area == "labios":
        d = p(L["mouth"]) + fx * 0.1 * u if frontal else p(0) + fx * 0.05 * u
        g["ponto"] = g["liga"] = d
        g["alvo"] = d + fx * 1.8 * u - baixo * 1.1 * u
        g["alvos_extra"] = [p(152) + baixo * 1.6 * u]
        if frontal:  # de frente, por fora da bochecha ou abaixo da mandíbula
            g["alvo"] = d + fx * 3.2 * u + baixo * 0.3 * u
            g["alvos_extra"] = [d + fx * 2.4 * u + baixo * 2.6 * u]
    elif area == "bigode_chines":
        pts = [p(L["ala"])] + [p(i) for i in L["nasolab"]] + [lerp(p(L["nasolab"][-1]), p(L["mouth"]), 0.6)]
        g["ponto"] = pts[0]
        g["tracos"] = [pts]
        e = pts[-1]
        g["liga"] = e
        g["alvo"] = e + baixo * 1.5 * u - fx * 1.0 * u
        if frontal:
            g["alvo"] = e + fx * 3.0 * u + baixo * 0.6 * u
            g["alvos_extra"] = [e + fx * 2.2 * u + baixo * 2.6 * u]
    elif area == "marionete":
        boca = p(L["mouth"])
        fim = lerp(boca, p(L["jaw"][5]), 0.75)
        g["ponto"], g["liga"] = boca, fim
        g["tracos"] = [[boca, lerp(boca, fim, 0.5) - fx * 0.1 * u, fim]]
        g["alvo"] = fim + baixo * 1.7 * u - fx * 0.8 * u
        if frontal:
            g["alvo"] = fim + fx * 2.6 * u + baixo * 1.4 * u
            g["alvos_extra"] = [fim + fx * 3.0 * u - baixo * 0.4 * u]
    elif area == "temporas":
        t = lerp(p(L["tempora"][0]), p(L["temple"]), 0.5)
        g["ponto"] = g["liga"] = t
        g["alvo"] = t - fx * 1.3 * u - baixo * 1.5 * u
        if frontal:
            g["alvo"] = t + fx * 0.9 * u - baixo * 1.5 * u
    elif area == "nariz":
        n = p(1) + fx * 0.1 * u
        g["ponto"] = g["liga"] = n
        g["alvo"] = n + fx * 1.7 * u - baixo * 1.3 * u
        if frontal:
            g["alvo"] = n + fx * 4.2 * u - baixo * 0.4 * u
    else:
        raise SystemExit(f"área desconhecida: {area}. Conhecidas: {', '.join(TEXTOS)}")
    centro = alvo.queixa(area, P, lado, frente, u, frontal)
    if centro is not None:  # só sinaliza o ponto, sem desenhar o que foi tratado (pedido do dono, 08/12)
        g["ponto"] = g["liga"] = centro
        perto = {"olheira": centro - fx * 4.2 * u - baixo * 1.8 * u, "terco_medio": centro - fx * 3.4 * u - baixo * 0.4 * u, "mandibula": centro + baixo * 1.9 * u,
                 "bigode_chines": centro + baixo * 4.2 * u - fx * 1.2 * u}
        if not frontal and area in perto:
            g["alvos_extra"] = [g["alvo"]] + g.get("alvos_extra", [])
            g["alvo"] = perto[area]
    g["tracos"] = []
    return g


def curva(a, b, bojo):
    """Curva quadrática de a até b, com bojo para cima (fração do comprimento)."""
    d = b - a
    n = np.array([d[1], -d[0]]) / (np.linalg.norm(d) + 1e-9)
    if n[1] > 0:
        n = -n
    c = (a + b) / 2 + n * np.linalg.norm(d) * bojo
    t = np.linspace(0, 1, 12)[:, None]
    return list((1 - t) ** 2 * a + 2 * (1 - t) * t * c + t ** 2 * b)


def caixa_texto(linhas, papel="anotacao"):
    f = fonte(papel)
    larg = max(f.getbbox(l)[2] for l in linhas)
    alt = int(entrelinha(papel) * len(linhas) + FONTES[papel][1] * 0.16)
    return larg, alt


FEICOES = [  # olhos, nariz e boca: o texto nunca cobre o que está sendo mostrado
    [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246],
    [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466],
    [168, 6, 197, 195, 5, 4, 1, 2, 98, 327, 129, 358, 49, 279],
    [61, 291, 0, 17, 13, 14, 37, 267, 84, 314, 40, 270, 91, 321],
    [152, 148, 377, 175, 199, 200, 18, 176, 400],  # queixo
]


def caixas_feicoes(P, u):
    out = []
    for idx in FEICOES:
        q = ajustar_zoom(P[idx, :2])
        x0, y0 = q.min(0) - 0.15 * u
        x1, y1 = q.max(0) + 0.15 * u
        out.append((x0, y0, x1, y1))
    return out


def sobrepoe(a, b, folga=0):
    return max(0.0, min(a[2], b[2]) + folga - max(a[0], b[0]) + folga) * max(0.0, min(a[3], b[3]) + folga - max(a[1], b[1]) + folga)


MARGEM_TEXTO = 0.04  # as anotações podem ir até perto da beirada: é o espaço que sobra ao lado do rosto


class Fundo:
    """A foto atrás dos textos: diz, para qualquer retângulo, se o fundo é claro, se é misturado (metade
    cabelo, metade parede) e quanto dele é rosto. Some de somas acumuladas: consulta na hora."""

    def __init__(self, quadro, oval):
        import cv2
        c = cv2.cvtColor(quadro, cv2.COLOR_RGB2GRAY).astype(np.float64) / 255
        m = np.zeros((H, W), np.uint8)
        cv2.fillConvexPoly(m, np.round(oval).astype(np.int32), 1)
        soma = lambda x: np.pad(x.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        self.claro, self.claro2, self.rosto = soma(c), soma(c * c), soma(m.astype(np.float64))

    def media(self, s, x0, y0, x1, y1):
        x0, x1 = np.clip(np.round([x0, x1]).astype(int), 0, W)
        y0, y1 = np.clip(np.round([y0, y1]).astype(int), 0, H)
        return (s[y1, x1] - s[y0, x1] - s[y1, x0] + s[y0, x0]) / np.maximum((x1 - x0) * (y1 - y0), 1)

    def custo(self, x0, y0, x1, y1):
        m = self.media(self.claro, x0, y0, x1, y1)
        desvio = np.sqrt(np.maximum(self.media(self.claro2, x0, y0, x1, y1) - m * m, 0))
        return 110 * np.clip(m - 0.4, 0, 1) + 160 * desvio + 330 * self.media(self.rosto, x0, y0, x1, y1)


def posicionar(alvo, larg, alt, outras, feicoes, linhas_pts, raio=480, fundo=None):
    """O melhor lugar para o texto perto do alvo: dentro da tela, fora dos botões do Reels e dos outros
    textos, sem cobrir olhos, nariz, boca nem linhas, de preferência fora do rosto e num fundo em que se lê
    bem. Devolve [centro_x, topo], caixa, distância até o alvo e custo (menor é melhor)."""
    k = np.arange(-raio, raio + 1, 16)
    dx, dy = (g.ravel() for g in np.meshgrid(k, k))
    x0, y0 = alvo[0] + dx - larg / 2, alvo[1] + dy - alt / 2
    x1, y1 = x0 + larg, y0 + alt
    cruza = lambda q, f=0: (np.maximum(0, np.minimum(x1, q[2] + f) - np.maximum(x0, q[0] - f)) *
                            np.maximum(0, np.minimum(y1, q[3] + f) - np.maximum(y0, q[1] - f)))
    ok = (x0 >= W * MARGEM_TEXTO) & (x1 <= W * (1 - MARGEM_TEXTO))
    for zx0, zy0, zx1, zy1 in ZONAS:
        ok &= cruza((zx0 * W, zy0 * H, zx1 * W, zy1 * H)) <= 0
    for o in outras:
        ok &= cruza(o, 26) <= 0
    if not ok.any():
        b = (alvo[0] - larg / 2, alvo[1] - alt / 2, alvo[0] + larg / 2, alvo[1] + alt / 2)
        return [round(float(alvo[0]), 1), round(float(alvo[1] - alt / 2), 1)], b, 999.0, 1e6
    dist = np.hypot(dx, dy)
    custo = dist + 20000 * sum(cruza(f) for f in feicoes) / (larg * alt)
    for q in linhas_pts:
        custo = custo + 60 * ((q[0] > x0 - 10) & (q[0] < x1 + 10) & (q[1] > y0 - 10) & (q[1] < y1 + 10))
    if fundo is not None:
        custo = custo + fundo.custo(x0, y0, x1, y1)
    i = int(np.argmin(np.where(ok, custo, 1e9)))
    b = (float(x0[i]), float(y0[i]), float(x1[i]), float(y1[i]))
    return [round((b[0] + b[2]) / 2, 1), round(b[1], 1)], b, float(dist[i]), float(custo[i])


def ligar(o, caixa, u, outras=(), evita=()):
    """Setinha pontilhada da anotação até o texto: em degrau quando o texto está acima ou abaixo (como no
    modelo), reta quando está ao lado, desviando dos outros textos e, em evita, de olhos, nariz e boca. Texto
    encostado não precisa de seta."""
    x0, y0, x1, y1 = caixa
    o = np.array(o, float)
    folga = 0 if y0 <= o[1] <= y1 else 30  # texto ao lado: a seta para na beirada dele
    alvo = np.array([np.clip(o[0], x0 + folga, x1 - folga), np.clip(o[1], y0, y1)])
    evita = [b for b in evita if not (b[0] < o[0] < b[2] and b[1] < o[1] < b[3])]
    v = alvo - o
    n = np.linalg.norm(v)
    if n < 0.45 * u:
        return None, 0
    v = v / n
    caminhos = [[o + v * 0.2 * u, alvo - v * 14]]
    if abs(v[1]) > abs(v[0]) and (o[1] < y0 or o[1] > y1):
        s = np.sign(v[1])
        ini, fim_y = o + np.array([0, s * 0.22 * u]), alvo[1] - s * 14
        lado = np.sign((x0 + x1) / 2 - o[0]) or 1.0
        for dx in (0.3, -0.3, 0.5, -0.5):
            x = o[0] + lado * dx * u
            if x0 + 30 <= x <= x1 - 30 and abs(fim_y - ini[1]) > 0.5 * u:
                for k in (0.6, 0.2):
                    meio = ini[1] + (fim_y - ini[1]) * k
                    caminhos.append([ini, np.array([ini[0], meio]), np.array([x, meio]), np.array([x, fim_y])])
        caminhos = caminhos[1:] + caminhos[:1]
    if o[1] < y0 or o[1] > y1:
        fim_y = alvo[1] - (np.sign(v[1]) or 1.0) * 14
        vaos = [x for b in outras for x in (b[0] - 24, b[2] + 24) if x0 + 30 <= x <= x1 - 30]  # os vãos entre os textos
        for x in [*vaos, *np.linspace(x0 + 30, x1 - 30, 7)]:  # sem lugar para o degrau: sai de lado e desce (ou sobe) reto
            if abs(x - o[0]) > 0.4 * u:
                caminhos.append([o + [np.sign(x - o[0]) * 0.2 * u, 0], np.array([x, o[1]]), np.array([x, fim_y])])

    def aperto(c):
        pts = np.vstack([np.linspace(a, b, max(2, int(np.linalg.norm(b - a) / 4))) for a, b in zip(c[:-1], c[1:])])
        return sum(((pts[:, 0] > b[0] - 20) & (pts[:, 0] < b[2] + 20) & (pts[:, 1] > b[1] - 8) & (pts[:, 1] < b[3] + 8)).sum()
                   for b in outras) + sum(((pts[:, 0] > b[0]) & (pts[:, 0] < b[2]) & (pts[:, 1] > b[1]) & (pts[:, 1] < b[3])).sum()
                                          for b in evita)
    melhor = min(range(len(caminhos)), key=lambda i: (aperto(caminhos[i]), i))
    return [list(np.round(q, 1)) for q in caminhos[melhor]], int(aperto(caminhos[melhor]))


def abertura_ao_vivo(estado, a0):
    return estado["angulos"][a0]["antes"].get("tipo") == "video"


def ajustar_zoom(xy, s=None):
    """Leva pontos do quadro para o quadro congelado (com a aproximação da abertura, se houver)."""
    s = ZOOM_ABERTURA if s is None else s
    c = np.array([W / 2, H / 2])
    return c + (np.asarray(xy) - c) * s


# ---------- linha do tempo ----------

def encaixe(estado):
    """snap(t): batida mais perto (±janela); depois(a, b): primeira batida entre a e b; depois.forte(a, b):
    primeiro início de compasso entre a e b (para os cortes). Usa a grade regular de batidas quando o
    batidas.py a gravou (há trechos sem ataque forte, e aí o evento caía fora do tempo); sem grade,
    os ataques soltos, como antes."""
    m = estado.get("musica")
    if not m or not m.get("ataques"):
        f = lambda a, b, padrao: padrao
        f.forte = f
        f.acento = f
        return (lambda t, j=0.25: t), f, None
    at = np.array([a[0] for a in m["ataques"]])
    fortes = np.array([a[0] for a in m["ataques"] if a[1] >= 0.5])
    bt = np.array(m.get("batidas") or [])
    cp = np.array(m.get("compassos") or [])
    todos = np.sort(np.r_[at, bt]) if len(bt) else at

    def snap(t, janela=0.25):
        i = int(np.argmin(np.abs(todos - t)))
        return float(todos[i]) if abs(todos[i] - t) <= janela else t

    def depois(a, b, padrao):
        if len(bt):
            c = bt[(bt >= a) & (bt <= b)]
            if len(c):
                for x in c:  # a batida que coincide com um ataque forte, se houver
                    if len(fortes) and np.min(np.abs(fortes - x)) < 0.06:
                        return float(x)
                return float(c[0])
        c = at[(at >= a) & (at <= b)]
        return float(c[0]) if len(c) else padrao

    acentos = [(t, f) for t, f in m["ataques"] if f >= 0.5]

    def forte(a, b, padrao):
        """Corte de cena: na pancada mais forte da janela (o ouvido sente o corte no acento, não na
        contagem; o modelo corta a 13–127 ms de um ataque forte). Sem pancada, o início de compasso;
        sem compasso, a batida."""
        c = [(t, f) for t, f in acentos if a <= t <= b]
        if c:  # força da pancada, com desconto por se afastar do tempo previsto
            meia = max((b - a) / 2, 0.1)
            return float(max(c, key=lambda x: x[1] - 0.35 * abs(x[0] - padrao) / meia)[0])
        c = cp[(cp >= a) & (cp <= b)] if len(cp) else []
        return float(c[0]) if len(c) else depois(a, b, padrao)
    ataques_ = [(t, f) for t, f in m["ataques"] if f >= 0.3]

    def acento(a, b, padrao):
        """Entrada de um elemento (dose, rótulo): no ataque mais forte da janela, com desconto pela
        distância do tempo previsto; sem ataque, a batida. Como no corte, o ouvido sente o elemento
        "pular" junto com a pancada."""
        c = [(t, f) for t, f in ataques_ if a <= t <= b]
        if c:
            meia = max((b - a) / 2, 0.1)
            return float(max(c, key=lambda x: x[1] - 0.35 * abs(x[0] - padrao) / meia)[0])
        return depois(a, b, padrao)
    depois.forte = forte
    depois.acento = acento
    return snap, depois, m.get("volta_forte")


def linha_do_tempo(n_anot, angulos, estado, curta=False, teste=False):
    snap, apos, volta = encaixe(estado)
    r = lambda x: round(float(x), 2)
    if teste:
        angulos, n_anot = angulos[:1], min(1, n_anot)
    c = dict(congela=2.0 if curta else 3.0, texto_apos=1.0 if curta else 1.25, folga=0.1 if curta else 0.3,
             segura=1.5 if curta else 2.5, respiro=0.6 if curta else 1.1, fusoes=[0.8, 0.5] if curta else [1.07, 0.63, 0.5],
             depois=2.2 if curta else 3.5, antes=1.8 if curta else 3.5)
    if teste:
        c.update(congela=1.0, segura=1.0, respiro=0.5, depois=1.5)
    if curta:
        angulos = angulos[:2]
    seg, anot = [], []
    a0 = angulos[0]
    congela = snap(c["congela"])
    ao_vivo = abertura_ao_vivo(estado, a0)
    z_ab = 1.0 if ao_vivo else ZOOM_ABERTURA
    if ao_vivo:  # vídeo toca e termina exatamente no quadro que congela
        info = estado["angulos"][a0]["antes"]
        fim_src = info["quadro_usado"] / info["fps"]
        seg.append({"tipo": "video", "angulo": a0, "estado": "antes", "ini": 0.0, "fim": r(congela),
                    "zoom": [1.0, 1.0], "src_ini": round(fim_src - congela, 3), "src_fim": round(fim_src, 3)})
    else:
        seg.append({"tipo": "foto", "angulo": a0, "estado": "antes", "ini": 0.0, "fim": r(congela), "zoom": [1.0, z_ab]})
    t = congela
    for i in range(n_anot):
        ini = t
        txt = apos(ini + 0.9, ini + 1.8, ini + c["texto_apos"])
        anot.append({"ini": r(ini), "texto_em": r(txt)})
        t = txt + c["folga"]
    ult = anot[-1]["texto_em"] if anot else congela
    saida = ult + c["segura"]
    fus_ini = saida + c["respiro"]
    if volta and not teste:
        cand = volta - c["fusoes"][0] * 0.4
        if cand - c["respiro"] >= ult + 2.0 and cand - fus_ini < 3.0:
            fus_ini, saida = cand, cand - c["respiro"]
    seg.append({"tipo": "foto", "angulo": a0, "estado": "antes", "ini": r(congela), "fim": r(fus_ini), "zoom": [z_ab] * 2})
    t = fus_ini
    eventos = {"abertura": [0.0, r(congela)], "saida": r(saida)}
    for k, ang in enumerate(angulos):
        z = [z_ab] * 2 if k == 0 else [1.0, 1.0]
        if k > 0:
            corte = t
            fus_ini = snap(corte + c["antes"])
            seg.append({"tipo": "foto", "angulo": ang, "estado": "antes", "ini": r(corte), "fim": r(fus_ini), "zoom": z})
        d = c["fusoes"][min(k, len(c["fusoes"]) - 1)]
        seg.append({"tipo": "fusao", "angulo": ang, "ini": r(fus_ini), "fim": r(fus_ini + d), "zoom": z})
        if k == 0:
            eventos["primeira_fusao"] = r(fus_ini)
        fim_dep = snap(fus_ini + d + c["depois"]) if k < len(angulos) - 1 else fus_ini + d + c["depois"]
        seg.append({"tipo": "foto", "angulo": ang, "estado": "depois", "ini": r(fus_ini + d), "fim": r(fim_dep), "zoom": z})
        if k == 0:
            eventos["primeiro_corte"] = r(fim_dep)
        t = fim_dep
    eventos["fim"] = r(t)
    return {"segmentos": seg, "anotacoes": anot, "eventos": eventos}


def salvar(plano, a, estado, trab):
    if a.duracao and plano.get("estilo") not in ("ritmo", "roleta"):  # o tamanho que a pessoa pediu (esses dois já montam nele)
        import duracao
        duracao.ajustar(plano, duracao.segundos(a.duracao), estado)
    gravar_json(trab / "plano.json", plano)


def main():
    utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("caso")
    ap.add_argument("--areas", default="", help="obrigatório em todos os estilos, menos no cortina e no roleta")
    ap.add_argument("--abertura", default=None)
    ap.add_argument("--tempo", default=None)
    ap.add_argument("--final", default=None, help='"nenhum" desliga o @ da configuração')
    ap.add_argument("--curta", action="store_true")
    ap.add_argument("--duracao", default=None, help="tamanho pedido do vídeo, em segundos (sem ele, o que o caso precisar)")
    ap.add_argument("--procedimento", action="store_true")
    ap.add_argument("--efeito", action="store_true")
    # estilo "mapa" (mapa de tratamento)
    ap.add_argument("--estilo", choices=["anotacoes", "mapa", "rapido", "contorno", "cartao", "doses", "foco", "cortina", "ritmo", "roleta"], default=None)
    ap.add_argument("--rotulos", default=None, help='cartao: "olheira=Olhar cansado|Olhar descansado; ..."; '
                                                   'foco: "terco_medio=Preenchemos|o malar; ..."')
    ap.add_argument("--chamada", default=None, help='cartao: chamada final (padrão "Agende sua avaliação")')
    ap.add_argument("--virada", default=None, help="doses: em que momento alto da música o depois aparece (A, B, C ou segundos da faixa)")
    ap.add_argument("--doses", default="", help='"olheira=0,5 ml por lado; queixo=0,5 ml"')
    ap.add_argument("--gancho", default=None, help="mapa: objeção da paciente; contorno: frase da caixa sobre o antes")
    ap.add_argument("--resposta", default=None, help='mapa: padrão "Deixa comigo!"; contorno: frase da caixa sobre o depois')
    ap.add_argument("--procedimento-nome", dest="procedimento_nome", default=None, help="usado no gancho padrão")
    ap.add_argument("--revelacao", choices=["corte", "iris"], default="corte")
    a = ap.parse_args()
    # padrões da configuração do primeiro uso (~/.antes-depois/config.json)
    cfg = ler_config()
    a.abertura = a.abertura or cfg.get("abertura") or ABERTURA_PADRAO
    if a.final is None:
        a.final = cfg.get("final")
    elif a.final.strip().lower() in ("nenhum", "não", "nao", ""):
        a.final = None
    if not a.procedimento and not a.efeito:
        a.procedimento = cfg.get("textos") == "procedimento"
    caso = Path(a.caso).resolve()
    trab = pasta_trabalho(caso)
    estado = ler_json(trab / "estado.json")
    if "angulos" not in estado:
        sys.exit("Rode o preparar.py antes.")
    a.estilo = a.estilo or cfg.get("estilo") or "anotacoes"
    if a.estilo not in ("cortina", "roleta") and not a.areas.strip():
        sys.exit("Informe as áreas tratadas com --areas (ex.: --areas olheira,queixo).")
    if a.estilo in LIMITES:
        pedidas = [x.strip().lower().replace(" ", "_") for x in a.areas.split(",") if x.strip()]
        n = len(set(pedidas) if a.estilo in ("doses", "ritmo") else botox.juntar(pedidas))
        maximo = 3 if a.estilo == "cartao" and len(estado["ordem_angulos"]) == 1 else LIMITES[a.estilo]
        if n > maximo:
            sys.exit(f"LIMITE: o estilo {a.estilo} mostra no máximo {maximo} regiões" + (" com um ângulo só" if maximo == 3 else "")
                     + f", e vieram {n}. Pergunte quais ficam, ou use rapido, contorno, foco ou mapa, que não têm limite.")
    if a.estilo == "cortina":
        from cortina import montar as montar_cortina
        plano = montar_cortina(estado, a, cfg)
        salvar(plano, a, estado, trab)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        e = plano["eventos"]
        print(f"plano (cortina): {plano['angulos'][0]}, depois em {e['corte']:.2f} s, comparação em {e['volta']:.2f} s, "
              f"{e['fim']:.1f} s")
        if plano.get("virada") is not None:
            ini = plano["musica_inicio"]
            print(f"  o depois aparece na virada da música ({plano['virada']:.1f} s da faixa): a música começa em "
                  f"{int(ini // 60)}:{ini % 60:04.1f}")
        if estado.get("musica"):
            from batidas import desenhar_musica
            desenhar_musica(estado["musica"], plano.get("musica_inicio", 0.0), e["fim"], e["corte"], trab / "folha_musica.png")
            print("  folha da música:", trab / "folha_musica.png")
        for l in plano["letreiros"]:
            print(f"  {l['ini']:5.2f}s → {l['fim']:5.2f}s: {' / '.join(l['linhas'])}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "doses":
        from doses import montar as montar_doses
        plano = montar_doses(estado, a, cfg)
        salvar(plano, a, estado, trab)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        print(f"plano (doses): {len(plano['areas'])} áreas em {plano['angulos'][0]}, doses de {plano['eventos']['doses']:.2f} s "
              f"a {plano['eventos']['corte']:.2f} s, {plano['eventos']['fim']:.1f} s")
        if plano.get("virada") is not None:
            ini = plano["musica_inicio"]
            print(f"  o depois aparece na virada da música ({plano['virada']:.1f} s da faixa): a música começa em "
                  f"{int(ini // 60)}:{ini % 60:04.1f}")
        if estado.get("musica"):
            from batidas import desenhar_musica
            desenhar_musica(estado["musica"], plano.get("musica_inicio", 0.0), plano["eventos"]["fim"],
                            plano["eventos"]["corte"], trab / "folha_musica.png")
            print("  folha da música:", trab / "folha_musica.png")
        for l in plano["letreiros"]:
            print(f"  {l['ini']:5.2f}s  {l['area']}: {l['linhas'][0]}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "ritmo":
        from ritmo import montar as montar_ritmo
        plano = montar_ritmo(estado, a, cfg)
        salvar(plano, a, estado, trab)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        e = plano["eventos"]
        print(f"plano (ritmo): {len(plano['areas'])} áreas em {plano['angulos'][0]}, as doses somem em {e['somem']:.2f} s, "
              f"depois em {e['corte']:.2f} s, {e['fim']:.1f} s")
        if plano["musica_inicio"]:
            ini = plano["musica_inicio"]
            print(f"  a música começa em {int(ini // 60)}:{ini % 60:04.1f}")
        for l in plano["letreiros"]:
            print(f"  {l['ini']:5.2f}s  {l.get('area', 'frase')}: {' / '.join(l['linhas'])}")
        for sg in plano["segmentos"]:
            if sg["estado"] == "depois":
                print(f"  {sg['ini']:5.2f}s  depois de {sg['angulo']}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "roleta":
        from roleta import montar as montar_roleta
        plano = montar_roleta(estado, a, cfg)
        salvar(plano, a, estado, trab)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        e = plano["eventos"]
        print(f"plano (roleta, {plano['som']}): {plano['angulos'][0]}, {len(plano['trocas'])} trocas, para no depois em "
              f"{e['corte']:.2f} s e fica {e['fim'] - e['corte']:.1f} s, {e['fim']:.1f} s no total")
        if plano["musica_inicio"]:
            ini = plano["musica_inicio"]
            print(f"  a música começa em {int(ini // 60)}:{ini % 60:04.1f}")
        print("  últimas trocas:", "  ".join(f"{t:.2f}" for t in plano["trocas"][-8:]))
        print("  frase:", " / ".join(plano["letreiros"][0]["linhas"]))
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "foco":
        from foco import montar as montar_foco
        plano = montar_foco(estado, a, cfg)
        salvar(plano, a, estado, trab)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        e = plano["eventos"]
        print(f"plano (foco): {len(plano['areas'])} áreas em {plano['angulos'][0]}, foco em {e['foco']:.2f} s, "
              f"depois em {e['corte']:.2f} s, {e['fim']:.1f} s")
        if plano.get("virada") is not None:
            ini = plano["musica_inicio"]
            print(f"  o depois aparece na virada da música ({plano['virada']:.1f} s da faixa): a música começa em "
                  f"{int(ini // 60)}:{ini % 60:04.1f}")
        if estado.get("musica"):
            from batidas import desenhar_musica
            desenhar_musica(estado["musica"], plano.get("musica_inicio", 0.0), e["fim"], e["corte"], trab / "folha_musica.png")
            print("  folha da música:", trab / "folha_musica.png")
        for l in plano["letreiros"]:
            print(f"  {l['ini']:5.2f}s  {l.get('area', 'frase')}: {' / '.join(l['linhas'])}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "cartao":
        from cartao import montar as montar_cartao
        plano = montar_cartao(estado, a, cfg)
        salvar(plano, a, estado, trab)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        print(f"plano (cartao): {len(plano['areas'])} áreas em {', '.join(plano['angulos'])}, {plano['eventos']['fim']:.1f} s"
              + (", com a foto do procedimento" if plano["com_procedimento"] else ""))
        for r in plano["rotulos"]:
            print(f"  {r['ini']:5.2f}s  {r['area']}: {' '.join(r['linhas'])}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "contorno":
        from contorno import montar as montar_contorno
        plano = montar_contorno(estado, a, cfg)
        salvar(plano, a, estado, trab)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        print(f"plano (contorno): {len(plano['areas'])} áreas em {plano['angulos'][0]}, corte em {plano['eventos']['corte']:.2f} s, "
              f"{len(plano['angulos'])} ângulos, {plano['eventos']['fim']:.1f} s")
        for m in plano["marcas"]:
            print(f"  {m['ini']:5.2f}s  {m['area']}")
        for l in plano["letreiros"]:
            print(f"  caixa {l['ini']:5.2f}s → {l['fim']:5.2f}s: {' / '.join(l['linhas'])}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "rapido":
        from rapido import montar as montar_rapido
        plano = montar_rapido(estado, a, cfg)
        salvar(plano, a, estado, trab)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        print(f"plano (rapido): {len(plano['areas'])} áreas em {plano['angulos'][0]}, {plano['eventos']['fim']:.1f} s"
              + (" com a foto do procedimento" if plano["com_procedimento"] else " sem foto do procedimento"))
        for m in plano["marcas"]:
            print(f"  {m['ini']:5.2f}s → {m['fim']:5.2f}s  {m.get('area', 'setas' if m.get('crescer') == 0.4 else 'contorno do depois')}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "mapa":
        from mapa import montar
        plano = montar(estado, a, cfg)
        salvar(plano, a, estado, trab)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        print(f"plano (mapa): {len(plano['regioes'])} regiões em {plano['angulos'][0]}, {plano['eventos']['fim']:.1f} s, revelação em {plano['eventos']['revelacao']:.2f} s")
        for r in plano["regioes"]:
            d = r["dose"]["texto"] if r["dose"] else "sem dose"
            print(f"  {r['chegada']:5.2f}s → {r['fim']:5.2f}s  {r['area']}: {d}  (zoom {r['camera'][2]:.2f})")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    angulos = estado["ordem_angulos"]
    a0 = angulos[0]
    P = estado["angulos"][a0]["pontos_antes"]
    if P is None:
        sys.exit(f"Sem pontos do rosto em {a0}: preencha as anotações à mão no plano.json.")
    P = np.array(P)
    global ZOOM_ABERTURA
    if abertura_ao_vivo(estado, a0):
        ZOOM_ABERTURA = 1.0  # abertura ao vivo não tem aproximação: o quadro congelado é o original
    # lado visível = bochecha mais perto da câmera (z menor); frente = para onde o nariz aponta
    zR, zL = P[LADO["R"]["oval"], 2].mean(), P[LADO["L"]["oval"], 2].mean()
    lado = "R" if zR < zL else "L"
    centro_x = P[OVAL, 0].mean()
    desvio = P[1, 0] - centro_x
    altura_rosto = np.linalg.norm(P[10, :2] - P[152, :2])
    u = altura_rosto * 0.1
    frente = 1.0 if desvio >= 0 else -1.0
    frontal = abs(desvio) < 0.25 * u

    areas = [APELIDOS.get(x.strip().lower(), x.strip().lower().replace(" ", "_")) for x in a.areas.split(",") if x.strip()]
    areas = botox.juntar(areas)
    fixo = None
    if botox.AREA in areas:  # Botox: pontinhos e a palavra na própria testa, sem seta; os outros textos desviam
        areas.remove(botox.AREA)
        larg, alt = caixa_texto([botox.TEXTO])
        cx, cy = ajustar_zoom(botox.centro_texto(P))
        fixo = {"caixa": (cx - larg / 2, cy - alt / 2, cx + larg / 2, cy + alt / 2),
                "pontos": [list(np.round(ajustar_zoom(q), 1)) for q in botox.pontos(P, u)]}
    if a.curta and len(areas) > 3:
        print("AVISO: a versão curta usa até 3 anotações; ficaram as 3 primeiras da ordem.")
    # De frente há dois lados: cada área pode ser anotada à esquerda ou à direita da tela, e as setas
    # apontam para fora do rosto. De lado, só o lado visível.
    esq = "R" if P[234, 0] < P[454, 0] else "L"
    lados = [(esq, -1.0), ("L" if esq == "R" else "R", 1.0)] if frontal else [(lado, frente)]
    zz = lambda v: [list(np.round(ajustar_zoom(q), 1)) for q in v]

    def item(ar, ld, fr):
        if ar not in TEXTOS or ar == "labios_queixo":
            raise SystemExit(f"área desconhecida: {ar}. Conhecidas: {', '.join(x for x in TEXTOS if x != 'labios_queixo')}")
        g = geometria(ar, P, ld, fr, u, frontal)
        prob, efeito, proc = TEXTOS[ar]
        ref = g["ponto"] if g["ponto"] is not None else g["tracos"][0][0]
        return {"area": ar, "texto": [prob, proc if a.procedimento else efeito], "ordem": float(ref[1]), "lado": fr,
                "ponto": None if g["ponto"] is None else list(np.round(ajustar_zoom(g["ponto"]), 1)),
                "tracos": [zz(tr) for tr in g["tracos"]], "liga": None if g["liga"] is None else ajustar_zoom(g["liga"]),
                "alvos": [ajustar_zoom(x) for x in [g["alvo"]] + g.get("alvos_extra", [])]}

    feicoes = caixas_feicoes(P, u)
    import cv2
    quadro = cv2.cvtColor(cv2.imdecode(np.fromfile(str(trab / estado["angulos"][a0]["antes"]["quadro"]), np.uint8),
                                       cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    z = ZOOM_ABERTURA
    quadro = cv2.warpAffine(quadro, np.array([[z, 0, (1 - z) * W / 2], [0, z, (1 - z) * H / 2]]), (W, H), borderMode=cv2.BORDER_REPLICATE)
    oval = ajustar_zoom(P[OVAL, :2])
    fundo = Fundo(quadro, oval.mean(0) + (oval - oval.mean(0)) * 0.92)
    perto = int(3.2 * u)
    bolinhas = [(x - 30, y - 30, x + 30, y + 30) for x, y in fixo["pontos"]] if fixo else []  # nenhum texto em cima delas

    rosto = feicoes[:4]  # olhos, nariz e boca: a setinha não passa por cima

    def arrumar(itens, primeiro=None):
        """Posiciona os textos de uma combinação de lados (primeiro: qual escolhe o lugar antes dos outros).
        Devolve (custo total, anotações, avisos)."""
        itens = sorted(itens, key=lambda it: it["ordem"])  # de cima para baixo: dá o zigue-zague do modelo
        if a.curta:
            itens = itens[:3]
        itens = sorted(itens, key=lambda it: it["area"] != primeiro)
        linhas = [np.array(q) for it in itens for tr in it["tracos"] for q in tr] + [np.array(it["ponto"]) for it in itens if it["ponto"]]
        linhas += [np.array(q) for q in fixo["pontos"]] if fixo else []
        nomes = {it["area"] for it in itens}
        caixas, saida, avs, total, pendente = [], [], [], 0.0, None  # pendente: lábios sem lugar, vai junto com o queixo
        if fixo:
            q = fixo["caixa"]
            caixas.append(q)
            saida.append({"area": botox.AREA, "texto": [botox.TEXTO], "ponto": None, "tracos": [], "tracejado": None, "extras": [], "ordem": -1.0,
                          "pontos": fixo["pontos"], "raio": botox.raio(u), "liga": None,
                          "texto_centro_topo": [round(float((q[0] + q[2]) / 2), 1), round(float(q[1]), 1)]})
        for it in itens:
            ar, texto, extras = it["area"], it["texto"], []
            if ar == "queixo" and pendente is not None:
                ar, texto = "labios_queixo", [TEXTOS["labios_queixo"][0], TEXTOS["labios_queixo"][2 if a.procedimento else 1]]
            larg, alt = caixa_texto(texto)
            ref = np.array(it["ponto"] if it["ponto"] is not None else it["tracos"][0][0])
            alvos = list(it["alvos"])
            if not frontal:
                alvos.insert(1, np.array([2 * ref[0] - alvos[0][0], alvos[0][1]]))
            protege = feicoes
            if frontal and ar == "mandibula":  # pode chegar na beirada do queixo: ganha altura e se separa dos outros
                q = feicoes[-1]
                protege = feicoes[:-1] + [(q[0] + 0.42 * (q[2] - q[0]), q[1], q[2] - 0.42 * (q[2] - q[0]), q[3])]
            tent = [posicionar(c, larg, alt, caixas, protege + bolinhas, linhas, perto, fundo) for c in alvos]
            passa = [ligar(it["liga"], q[1], u, caixas, rosto)[1] for q in tent]
            idx = min(range(len(tent)), key=lambda i: tent[i][3] + 25 * i + 3 * passa[i])
            pos, caixa, dist, custo = tent[idx]
            if dist >= 999:
                pos, caixa, dist, custo = posicionar(alvos[0], larg, alt, caixas, feicoes + bolinhas, linhas, 480, fundo)
                custo += 400
            cobre = sum(sobrepoe(caixa, f) for f in protege) > 0.04 * larg * alt
            if ar == "labios" and "queixo" in nomes and (cobre or dist > 2.5 * u or (not frontal and idx != 0)):
                pendente, total = it["ponto"], total + 120
                continue
            caixas.append(caixa)
            if ar == "labios_queixo":
                # lábios -> ponto do queixo -> texto: a setinha dos lábios fica entre os dois pontos e não cruza textos
                d, q = np.array(pendente), np.array(it["ponto"])
                v = (q - d) / (np.linalg.norm(q - d) + 1e-9)
                extras.append({"ponto": pendente, "tracejado": [list(np.round(d + v * 0.2 * u, 1)), list(np.round(q - v * 0.3 * u, 1))]})
            if cobre:
                avs.append(f"{ar}: não há lugar livre perto; o texto cobre parte de olho, nariz, boca ou queixo. "
                           "Ajuste no plano.json ou tire uma área")
            if dist > 4 * u:
                avs.append(f"{ar}: o texto ficou longe da anotação ({dist:.0f} px); confira na prévia")
            total += custo
            saida.append({"area": ar, "texto": texto, "ponto": it["ponto"], "tracos": it["tracos"], "tracejado": None,
                          "extras": extras, "texto_centro_topo": pos, "liga": it["liga"], "ordem": it["ordem"]})
        # textos quase na mesma altura ficam na mesma linha
        for m, x in enumerate(saida):
            for n in range(m):
                d = caixas[m][1] - caixas[n][1]
                if 0 < abs(d) <= 48:
                    nova = (caixas[m][0], caixas[n][1], caixas[m][2], caixas[n][1] + caixas[m][3] - caixas[m][1])
                    if not any(sobrepoe(nova, o, 12) for k, o in enumerate(caixas) if k != m):
                        caixas[m], x["texto_centro_topo"] = nova, [x["texto_centro_topo"][0], saida[n]["texto_centro_topo"][1]]
                    break
        # setinha que passaria por cima de outro texto: os dois textos trocam de lugar, se assim ela passa livre
        def apertos():
            return sum(ligar(x["liga"], caixas[m], u, [o for k, o in enumerate(caixas) if k != m])[1]
                       for m, x in enumerate(saida) if x["liga"] is not None)
        cobertos = lambda b: sum(b[0] - 10 < q[0] < b[2] + 10 and b[1] - 10 < q[1] < b[3] + 10 for q in linhas)
        antes = apertos()
        for m, n in itertools.combinations([k for k, x in enumerate(saida) if x["area"] != botox.AREA], 2):
            if not antes:
                break
            guarda = caixas[m], caixas[n]
            p, q = guarda
            if min(p[2], q[2]) - max(p[0], q[0]) < 60 or max(p[1], q[1]) - min(p[3], q[3]) > 80:
                continue  # só entre textos empilhados, um logo em cima do outro
            troca = []
            for eu, la in ((guarda[0], guarda[1]), (guarda[1], guarda[0])):
                lg = eu[2] - eu[0]
                x0 = float(np.clip((la[0] + la[2] - lg) / 2, W * MARGEM_TEXTO, W * (1 - MARGEM_TEXTO) - lg))
                troca.append((x0, la[1], x0 + lg, la[3]))
            caixas[m], caixas[n] = troca
            livre = not any(sobrepoe(caixas[i], o, 12) for i in (m, n) for k, o in enumerate(caixas) if k != i)
            livre = livre and cobertos(troca[0]) + cobertos(troca[1]) <= cobertos(p) + cobertos(q)
            agora = apertos() if livre else antes
            if antes and not agora:  # só vale se resolver de vez
                antes = agora
                for i in (m, n):
                    saida[i]["texto_centro_topo"] = [round((caixas[i][0] + caixas[i][2]) / 2, 1), round(caixas[i][1], 1)]
            else:
                caixas[m], caixas[n] = guarda
        for m, x in enumerate(saida):
            liga = x.pop("liga")
            if liga is not None:
                outras, c0 = [o for k, o in enumerate(caixas) if k != m], caixas[m]
                x["tracejado"], ruim = ligar(liga, c0, u, outras, rosto)
                for dx in (-30, 30, -60, 60, -90, 90, -120, 120):  # setinha espremida entre textos: o texto anda um pouco
                    if not ruim:
                        break
                    c = (c0[0] + dx, c0[1], c0[2] + dx, c0[3])
                    if (c[0] < W * MARGEM_TEXTO or c[2] > W * (1 - MARGEM_TEXTO) or any(sobrepoe(c, o, 12) for o in outras)
                            or any(sobrepoe(c, z) for z in ((zx0 * W, zy0 * H, zx1 * W, zy1 * H) for zx0, zy0, zx1, zy1 in ZONAS))):
                        continue
                    novo, r = ligar(liga, c, u, outras, rosto)
                    if novo is not None and r < ruim:
                        x["tracejado"], ruim, caixas[m] = novo, r, c
                        x["texto_centro_topo"] = [round((c0[0] + c0[2]) / 2 + dx, 1), x["texto_centro_topo"][1]]
                total += 12 * ruim  # setinha por cima de outro texto: outra combinação de lados deve ganhar
        if pendente is not None and not any(x["area"] == "labios_queixo" for x in saida):
            avs.append("labios: ficou sem lugar e não foi juntado ao queixo; confira na prévia")
        saida.sort(key=lambda x: x.pop("ordem"))
        return total, saida, avs

    melhor = None
    for escolha in itertools.product(range(len(lados)), repeat=min(len(areas), 6)):
        sobra = len(areas) - len(escolha)
        direita = sum(escolha)
        if len(lados) == 2 and abs(2 * direita - len(escolha)) > 1:
            continue  # os dois lados dividem as anotações por igual
        itens = [item(ar, *lados[k]) for ar, k in zip(areas, list(escolha) + [0] * sobra)]
        if len(lados) == 2:  # seguidas no mesmo lado: perde o zigue-zague
            seq = [it["lado"] for it in sorted(itens, key=lambda it: it["ordem"])]
            extra = 70 * sum(x == y for x, y in zip(seq, seq[1:]))
        else:
            extra = 0
        for primeiro in [None] + ([ar for ar in areas if ar != "queixo" or "labios" not in areas] if len(lados) == 1
                                    else ["queixo"] if "queixo" in areas and "labios" not in areas else []):
            res = arrumar(itens, primeiro)
            if melhor is None or res[0] + extra < melhor[0]:
                melhor = (res[0] + extra,) + res[1:]
    _, anotacoes, avisos = melhor
    tl = linha_do_tempo(len(anotacoes), angulos, estado, curta=a.curta)
    for an, tm in zip(anotacoes, tl["anotacoes"]):
        an.update(tm)
    plano = {"abertura": a.abertura, "tempo_texto": a.tempo, "final": a.final, "curta": a.curta,
             "angulos": angulos, "lado_visivel": lado, "anotacoes": anotacoes,
             "segmentos": tl["segmentos"], "eventos": tl["eventos"],
             "musica_embutida": bool(estado.get("musica")) and estado["musica"].get("origem") != "app",
             "avisos": avisos}
    salvar(plano, a, estado, trab)
    estado.setdefault("etapas", {})["plano"] = "feito"
    gravar_json(trab / "estado.json", estado)
    e = tl["eventos"]
    print(f"plano: {len(anotacoes)} anotações em {a0}, {len(angulos)} ângulo(s), {e['fim']:.1f} s")
    for an in anotacoes:
        print(f"  {an['ini']:5.2f}s → texto {an['texto_em']:5.2f}s  {an['area']}: {' / '.join(an['texto'])}")
    print(f"  saída {e['saida']:.2f}s · 1ª fusão {e['primeira_fusao']:.2f}s · fim {e['fim']:.2f}s")
    for x in avisos:
        print("AVISO:", x)


if __name__ == "__main__":
    main()
