"""Mandíbula e queixo como VÃO FICAR, e não como estão no antes (pedido do dono, 08/12): a mandíbula reta
do ângulo até o queixo, sem acompanhar a flacidez, e o queixo projetado quando o rosto está virado.
Todos os estilos que desenham essas duas áreas usam estas linhas. Tudo no espaço do quadro 1080x1920.
"""
import numpy as np

JAW = {"R": [132, 58, 172, 136, 150, 149, 176, 148], "L": [361, 288, 397, 365, 379, 378, 400, 377]}
BAIXO = np.array([0.0, 1.0])
CANTO_DE_FRENTE = 0.84  # de frente, em que altura da linha da mandíbula começa o queixo
ESPACO = 1.1            # o espacinho entre a mandíbula e o queixo (× u)
REDONDO = 2.2           # a curva do queixo de frente: quanto maior, mais chata embaixo


def giro(P):
    """Quanto o rosto está virado: 0 = de frente, 1 = de lado."""
    dx, dz = abs(P[454, 0] - P[234, 0]), abs(P[454, 2] - P[234, 2])
    return float(np.clip(dz / (np.hypot(dx, dz) + 1e-9), 0.0, 1.0))


def canto(a, v, b, r):
    """De a até b passando pelo canto v, arredondado num raio r."""
    ua, ub = a - v, b - v
    ra, rb = min(r, 0.6 * np.linalg.norm(ua)), min(r, 0.6 * np.linalg.norm(ub))
    p0, p1 = v + ua / (np.linalg.norm(ua) + 1e-9) * ra, v + ub / (np.linalg.norm(ub) + 1e-9) * rb
    t = np.linspace(0, 1, 9)[:, None]
    return [a] + list((1 - t) ** 2 * p0 + 2 * (1 - t) * t * v + t ** 2 * p1)


def arco(a, fundo, b):
    """De a até b passando por baixo em fundo: redondo, sem quina. O ponto do meio é o fundo."""
    s = np.linspace(-1, 1, 13)
    eixo = np.where(s[:, None] < 0, fundo + (a - fundo) * np.abs(s[:, None]), fundo + (b - fundo) * np.abs(s[:, None]))
    sobe = np.where(s < 0, (a - fundo)[1], (b - fundo)[1])
    y = fundo[1] + sobe * np.abs(s) ** REDONDO
    return [np.array([x, yy]) for x, yy in zip(eixo[:, 0], y)]


def reta_mandibula(P, lado, u):
    """As duas pontas da parte reta: o ângulo da mandíbula e a base do queixo."""
    p = lambda i: P[i, :2].astype(float)
    J = JAW[lado]
    tras = np.array([np.sign(p(J[0])[0] - p(152)[0]) or 1.0, 0.0])  # para o lado da orelha
    g = (p(J[1]) + p(J[2])) / 2
    virado = giro(P)
    m = (p(J[6]) + p(J[7])) / 2 * (1 - virado) + (p(J[7]) + p(152)) / 2 * virado  # de lado, mais perto da ponta do queixo
    d = (m - g) / (np.linalg.norm(m - g) + 1e-9)
    n = np.array([-d[1], d[0]])
    n = n if n[1] > 0 else -n
    sobra = max(float(np.dot(p(i) - g, n)) for i in J[3:6])  # quanto a linha de hoje cai abaixo da reta
    desce = n * float(np.clip(0.4 * sobra, 0.0, 0.16 * u))
    # de lado o ângulo vai mais para trás; de frente, mais que isso sairia do rosto
    return (g + desce + tras * (0.1 + 0.24 * virado) * u + BAIXO * 0.12 * u,
            m + desce * (1 - 0.5 * virado) + BAIXO * 0.14 * u)


def mandibula(P, lado, u, frontal, orelha=0.0):
    """Da orelha até perto do queixo: desce, faz o ângulo e segue reta. Para um pouco antes do desenho do queixo,
    que é outro (os dois nunca se emendam). orelha: de onde sai (0 = da orelha; 1 = já do ângulo)."""
    o = P[JAW[lado][0], :2].astype(float)
    g, m = reta_mandibula(P, lado, u)
    n = np.linalg.norm(m - g) + 1e-9
    fim = g + (m - g) * max(0.5, (CANTO_DE_FRENTE if frontal else 1.0) - ESPACO * u / n)
    return canto(o + (g - o) * orelha, g, fim, 0.42 * u) + [g + (fim - g) * k for k in (0.35, 0.6, 0.85, 1.0)]


def queixo(P, lado, fx, u, frontal, depois=False):
    """O contorno do queixo, sempre por fora do rosto. De frente, só a linha embaixo dele. Com o rosto virado,
    acompanha a borda do queixo (nunca chega no lábio) e já projetado, como vai ficar; no
    depois o queixo já está no lugar, e a linha só acompanha a pele."""
    p = lambda i: P[i, :2].astype(float)
    if frontal:
        (g1, m1), (g2, m2) = (reta_mandibula(P, ld, u) for ld in JAW)
        meio = np.array([p(152)[0], max(p(152)[1] + 0.16 * u, (m1[1] + m2[1]) / 2)])
        return arco(g1 + (m1 - g1) * CANTO_DE_FRENTE, meio, g2 + (m2 - g2) * CANTO_DE_FRENTE)
    # a borda que se vê: o que estiver mais à frente, o meio do queixo (de lado) ou a lateral de trás (a 45 graus)
    outro = "L" if lado == "R" else "R"
    lado_todo = float(np.clip((giro(P) - 0.42) / 0.28, 0.0, 1.0))  # 0 = 45 graus; 1 = de lado
    alto, baixo = 0.2 * P[18, 1] + 0.8 * P[200, 1], 0.5 * (P[200, 1] + P[199, 1])
    topo = baixo + (alto - baixo) * lado_todo
    t = np.linspace(0, 1, 7)
    ys = topo + (P[152, 1] - topo) * t

    def borda(indices):
        q = sorted((float(P[i, 1]), float(P[i, 0]) * fx) for i in indices)
        return np.interp(ys, [a for a, _ in q], [b for _, b in q])
    frente = np.maximum(borda([18, 200, 199, 175, 152]), borda(JAW[outro][2:] + [152]))
    pele = 0.4 * lado_todo * np.interp(t, [0, 0.5, 1], [0.75, 1.0, 0.6])  # de lado, a pele passa dos pontos do rosto
    avanca = (0.0 if depois else 0.16 + 0.16 * lado_todo) * np.interp(t, [0, 0.3, 0.6, 1], [0.1, 0.75, 1.0, 0.7])
    xs = (frente + (pele + avanca) * u) * fx
    pts = [np.array([x, y + 0.14 * u * k * k]) for x, y, k in zip(xs, ys, t)]
    return pts + [reta_mandibula(P, lado, u)[1]]


def area_do_queixo(P, lado, fx, u, frontal, depois=False):
    """A área do queixo, para pintar: do meio do queixo até o contorno dele, longe do lábio."""
    topo = 0.4 * P[18, 1] + 0.6 * P[200, 1]
    dentro = [P[i, :2].astype(float) for i in (83, 313, 18, 200, 199, 175, 148, 377)]
    return [np.array([x, max(y, topo)]) for x, y in dentro] + queixo(P, lado, fx, u, frontal, depois)


MALAR = {"R": dict(nariz=(36, 101), tempora=(34, 139, 227), baixo=(147, 213)),
         "L": dict(nariz=(266, 330), tempora=(264, 368, 447), baixo=(376, 433))}


def malar(P, lado, u):
    """O triângulo da maçã do rosto, acompanhando o formato dele: a ponta nasce onde a maçã começa, ao lado do
    nariz, sobe até quase a têmpora, desce reto até onde a maçã termina e volta para a ponta."""
    p = lambda i: P[i, :2].astype(float)
    M = MALAR[lado]
    v = float(np.clip((giro(P) - 0.15) / 0.25, 0.0, 1.0))  # 0 = de frente; 1 = virado, em que a maçã aparece inteira
    k = 0.9 - 0.25 * v
    a = k * p(M["nariz"][0]) + (1 - k) * p(M["nariz"][1]) + BAIXO * 0.15 * u
    t0, alto, baixo = (p(i) for i in M["tempora"])
    b = v * (0.75 * t0 + 0.25 * alto) + (1 - v) * (0.7 * t0 + 0.3 * baixo)
    dentro = np.array([np.sign(a[0] - b[0]) or 1.0, 0.0])
    b = b + dentro * 0.2 * u
    c = np.array([b[0] + dentro[0] * 0.15 * u, 0.5 * p(M["baixo"][0])[1] + 0.5 * p(M["baixo"][1])[1]])

    def lado_curvo(p0, p1, bojo):
        n = np.array([-(p1 - p0)[1], (p1 - p0)[0]])
        n = n if np.dot(n, BAIXO) > 0 else -n
        m = (p0 + p1) / 2 + n * bojo
        t = np.linspace(0, 1, 14)[:-1, None]
        return list((1 - t) ** 2 * p0 + 2 * (1 - t) * t * m + t ** 2 * p1)
    return lado_curvo(a, b, 0.08 + 0.1 * v) + lado_curvo(b, c, 0.0) + lado_curvo(c, a, 0.14)


OLHEIRA = {"R": (119, 120), "L": (348, 349)}
BIGODE = {"R": (129, 203), "L": (358, 423)}
BOCHECHA = {"R": (50, 205), "L": (280, 425)}
LABIO = {"R": (181, 178), "L": (405, 402)}


def queixa(area, P, lado, fx, u, frontal):
    """O centro da queixa: o lugar da bolinha de onde sai a setinha. Área que não está aqui fica como era (None)."""
    p = lambda i: P[i, :2].astype(float)
    media = lambda d: (p(d[lado][0]) + p(d[lado][1])) / 2
    if area == "olheira":  # no sulco, onde ela é mais funda
        return media(OLHEIRA) + BAIXO * 0.05 * u
    if area == "bigode_chines":  # no comecinho do sulco, ao lado da aba do nariz
        a, b = (p(i) for i in BIGODE[lado])
        return a + (b - a) * 0.6
    if area == "terco_medio":
        return media(BOCHECHA)
    if area == "mandibula":  # no ângulo, onde a definição começa
        return (p(JAW[lado][1]) + p(JAW[lado][2])) / 2
    if area == "queixo":
        return 0.5 * p(199) + 0.5 * p(175)
    if area == "labios":
        return media(LABIO)
    if area == "marionete":
        boca, base = p(61 if lado == "R" else 291), p(149 if lado == "R" else 378)
        return boca + (base - boca) * 0.3
    return None
