"""Mandíbula e queixo como VÃO FICAR, e não como estão no antes (pedido do dono, 08/12): a mandíbula reta
do ângulo até o queixo, sem acompanhar a flacidez, e o queixo projetado quando o rosto está virado.
Todos os estilos que desenham essas duas áreas usam estas linhas. Tudo no espaço do quadro 1080x1920.
"""
import numpy as np

JAW = {"R": [132, 58, 172, 136, 150, 149, 176, 148], "L": [361, 288, 397, 365, 379, 378, 400, 377]}
BORDA = {i for j in JAW.values() for i in j} | {152}
BAIXO = np.array([0.0, 1.0])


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
    """Da orelha ao queixo: desce, faz o ângulo e segue reta. De frente, as duas se encontram no meio do queixo.
    orelha: de onde sai (0 = da orelha; 1 = já do ângulo)."""
    p = lambda i: P[i, :2].astype(float)
    g, m = reta_mandibula(P, lado, u)
    pts = canto(p(JAW[lado][0]) + (g - p(JAW[lado][0])) * orelha, g, m, 0.42 * u)
    pts += [g + (m - g) * k for k in (0.3, 0.5, 0.7, 0.88)]
    if frontal:
        base = np.array([p(152)[0], max(p(152)[1] + 0.16 * u, m[1])])
        return pts + [m, base]
    return pts + [m]


def frente_do_queixo(P, lado, fx, u, depois=False):
    """Com o rosto virado: de baixo do lábio até a base do queixo, já projetado até a linha do lábio de baixo.
    No depois, o queixo já está no lugar: a linha só acompanha a pele."""
    p = lambda i: P[i, :2].astype(float)
    F = np.array([fx, 0.0])
    frente = lambda i: float(np.dot(p(i), F))
    ate_o_labio = frente(17) - max(frente(199), frente(175))
    k = 0.4 + 0.6 * giro(P)
    avanca = 0.16 * u if depois else float(np.clip(ate_o_labio + 0.15 * u, 0.66 * u, 0.82 * u)) * k
    pts = [p(i) + F * avanca * w + BAIXO * 0.1 * u * d for i, w, d in
           ((18, 0.3, 0.0), (200, 0.72, 0.1), (199, 1.0, 0.3), (175, 0.95, 0.8), (152, 0.62, 1.0))]
    return pts + [reta_mandibula(P, lado, u)[1]]


def area_do_queixo(P, indices, lado, fx, u, frontal, depois=False):
    """Pontos da área do queixo (para pintar ou contornar) com a forma que ele vai ter."""
    if not frontal:
        return [P[i, :2].astype(float) for i in indices] + frente_do_queixo(P, lado, fx, u, depois)
    # de frente: a parte de baixo é a mesma linha reta da mandíbula, dos dois lados
    base = [q for ld in JAW for q in mandibula(P, ld, u, True)[-5:]]
    return [P[i, :2].astype(float) for i in indices if i not in BORDA] + base
