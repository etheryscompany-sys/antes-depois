"""Estilo "ritmo" (~8 s): tudo na batida. A objeção entre aspas fica no alto do antes, as doses (só o número)
entram secas, uma por pancada, somem juntas no respiro da música, e o depois entra em corte seco na volta
dela, com um zoom que vai e volta no tempo.

Medido quadro a quadro num vídeo de referência (16/12/2026, 8,2 s): a foto do antes desliza de leve e muda de
direção exatamente em cada batida; a frase e as doses ficam paradas na tela; nada entra com fade; o depois
fica parado por 3 batidas, aproxima 8,5% em 2 e recua em 3.
Chamado pelo plano.py com --estilo ritmo. O lugar de cada dose é o mesmo já usado nos outros estilos: o centro
da queixa (alvo.queixa) no rosto virado, e os pontos do estilo doses no rosto de frente.
"""
import math
import re

import numpy as np

import alvo
import botox
from comum import FONTES, FPS, H, W, entrelinha, fonte
from doses import APELIDOS, LADOS, NOMES, ORDEM, PARES, deslocar_musica, escolher_virada, ponto
from mapa import dose_padrao, geometria_regiao, lado_frente, limites_da_foto, na_tela
from plano import FEICOES, OVAL

FRASE = ["“Você já é bonita,", "não precisa de procedimentos”"]
FRASE_TOPO = 0.186  # altura da frase na tela (fração)
# o caminho da foto do antes, em px de tela a 1080: um ponto por batida, terminando parada
CAMINHO = [(44, 23), (44, 62), (44, 45), (21, 46), (25, 24), (0, 30), (0, 45), (0, 0)]
ROSTO, ZOOM_IDA, ZOOM_VOLTA = 0.52, 1.085, 0.984  # rosto na altura da tela; zoom do depois
PASSO = 0.42  # tempo entre as doses, sem música


def no_quadro(t):
    """O quadro do vídeo mais perto do tempo t (arredondado para baixo, para o quadro não escapar por 1 ms)."""
    return math.floor(round(t * FPS) / FPS * 1000) / 1000


def numero(txt):
    """Só o número, com uma casa ("1 ml por lado" -> "1,0"), como no modelo. Outra unidade fica como a pessoa disse."""
    t = dose_padrao(txt)
    t = re.sub(r"\s*(por|cada)\s+lado$", "", t)
    m = re.fullmatch(r"(\d+)(?:,(\d+))?\s*ml", t)
    return t if not m else f"{m.group(1)},{m.group(2) or '0'}"


def espalhar(cands, n, ini, fim):
    """n pancadas entre ini e fim: as mais fortes, o mais espaçadas por igual que der. Sem pancadas que bastem,
    tempos iguais. cands: [(tempo, força), ...]"""
    iguais = [ini + (fim - ini) * (k / max(n - 1, 1)) for k in range(n)]
    c = sorted((t, f) for t, f in cands if ini <= t <= fim)
    if len(c) < n:
        return iguais
    if n == 1:
        return [max(c, key=lambda x: x[1])[0]]
    ideal = (fim - ini) / (n - 1)
    nota = [[(f if k == 0 else -1e9) - (2.0 * abs(t - ini) if k == 0 else 0) for t, f in c] for k in range(n)]
    de = [[-1] * len(c) for _ in range(n)]
    for k in range(1, n):
        for j, (t, f) in enumerate(c):
            for i in range(j):
                vao = t - c[i][0]
                if vao < 0.22:
                    continue
                v = nota[k - 1][i] + f - 1.6 * ((vao - ideal) / ideal) ** 2
                if v > nota[k][j]:
                    nota[k][j], de[k][j] = v, i
    j = max(range(len(c)), key=lambda x: nota[-1][x])
    if nota[-1][j] < -1e6:
        return iguais
    out = []
    for k in range(n - 1, -1, -1):
        out.append(c[j][0])
        j = de[k][j]
    return out[::-1]


def lugar(area, P, ld, fx, u, frontal):
    """Onde fica o número, no espaço do quadro. De frente: os pontos do estilo doses. Rosto virado: o centro da
    queixa, que é de onde sai a setinha nos outros estilos. Na maçã e no bigode chinês essa setinha sai da beira
    da área; aqui o número vai no meio do desenho que o estilo mapa faz nela."""
    if frontal:
        if area == "labios":  # em cima do lábio, como no modelo (do lado da boca ele encosta no número da mandíbula)
            return P[17, :2] * 0.35 + P[14, :2] * 0.65
        return np.array(ponto(area, P, ld, u), float)
    if area in ("terco_medio", "bigode_chines"):
        g = geometria_regiao(area, P, ld, fx, u, frontal)
        if area == "terco_medio" and g["preenchimentos"]:
            f = np.array(g["preenchimentos"][0], float).reshape(-1, 2)
            return (f.min(0) + f.max(0)) / 2
        if area == "bigode_chines" and g["contornos"]:
            f = np.array(g["contornos"][0]["pontos"], float)
            return f[len(f) // 2]
    q = alvo.queixa(area, P, ld, fx, u, frontal)
    return np.array(ponto(area, P, ld, u) if q is None else q, float)


def para_dentro(q, mw, mh, oval):
    """Puxa o número para o meio do rosto até as duas pontas dele ficarem dentro do contorno."""
    import cv2
    meio = (oval.min(0) + oval.max(0)) / 2
    for _ in range(20):
        fora = [k for k in (-1, 1) if any(cv2.pointPolygonTest(oval, (float(q[0] + k * mw), float(q[1] + j * mh)), False) < 0 for j in (-1, 1))]
        if len(fora) != 1:
            break
        q = q + np.array([-fora[0] * 6.0, 0.0 if abs(q[1] - meio[1]) < mh else -1.0 * np.sign(q[1] - meio[1])])
    return q


class Musica:
    """A música vista pelo estilo: batidas e pancadas, com o tempo fino das pancadas (toques)."""

    def __init__(self, m):
        self.ok = bool(m and m.get("batidas"))
        m = m or {}
        self.toques = [tuple(x) for x in (m.get("toques") or m.get("ataques") or [])]
        self.dur = m.get("duracao") or 1e9
        self.pulso = float(m.get("pulso") or 0.52)
        self.batidas = sorted({self.fino(b) for b in m.get("batidas") or []})
        self.compassos = sorted({self.fino(b) for b in m.get("compassos") or []})

    def fino(self, t, j=0.06):
        """A batida no instante da pancada que se ouve (a grade tem passo de 20 ms)."""
        c = [(f - abs(x - t) * 4, x) for x, f in self.toques if abs(x - t) <= j]
        return max(c)[1] if c else t

    def forca(self, t):
        return max([f for x, f in self.toques if abs(x - t) <= 0.05] + [0.0])

    def perto(self, t, j=0.4):
        """A batida mais perto de t."""
        c = [b for b in self.batidas if abs(b - t) <= j]
        return min(c, key=lambda b: abs(b - t)) if c else t

    def pancada(self, a, b, alvo_):
        """A pancada mais forte entre a e b, com desconto por se afastar do tempo previsto."""
        c = [(f - 0.5 * abs(t - alvo_) / max((b - a) / 2, 0.1), t) for t, f in self.toques if a <= t <= b]
        return max(c)[1] if c else self.perto(alvo_, (b - a) / 2)


def deslocar(m, off):
    n = deslocar_musica(m, off)
    n["toques"] = [[round(t - off, 3), f] for t, f in m.get("toques") or [] if t - off >= 0]
    n["duracao"] = m["duracao"] - off
    return n


def hora_do_depois(m, natural, virada):
    """(início da música, instante do depois). Com um momento alto marcado na faixa, a música começa num compasso
    que põe o depois nele. Numa faixa curta, o depois cai no compasso mais forte perto do tempo natural."""
    pa = escolher_virada(m, virada)
    mus = Musica(m)
    if pa is not None:
        pa = mus.fino(pa)
        opcoes = [0.0] * (natural - 0.6 <= pa <= natural + 1.6)
        for grade in (mus.compassos, mus.batidas):
            opcoes += [b for b in grade if natural - 0.6 <= pa - b <= natural + 1.6] if not opcoes else []
        if opcoes:
            ini = min(opcoes, key=lambda b: abs(pa - b - natural))
            return ini, pa - ini
    c = [t for t in set(mus.batidas) | set(mus.compassos) if natural - 0.6 <= t <= natural + 1.3]
    if not c:
        return 0.0, natural
    return 0.0, max(c, key=lambda t: mus.forca(t) + 0.5 * (t in mus.compassos) - 0.5 * abs(t - natural))


def enquadrar(P, info, s, folga):
    """Centro da câmera com o rosto no lugar, sem a foto acabar dentro da tela nem com o deslize (folga em px de tela)."""
    x0, y0, x1, y1 = limites_da_foto(info)
    ov = P[OVAL, :2]
    meio = (ov.min(0) + ov.max(0)) / 2
    prende = lambda v, a, b: float(np.clip(v, a, b)) if a <= b else (a + b) / 2
    fx_, fy_ = folga  # o deslize leva a foto para a direita e para baixo: a sobra é na esquerda e em cima
    return (prende(meio[0], x0 + (W / 2 + fx_) / s, x1 - W / 2 / s),
            prende(meio[1] + 0.04 * H / s, y0 + (H / 2 + fy_) / s, y1 - H / 2 / s))


def montar(estado, a, cfg):
    angs = estado["ordem_angulos"]
    A = next((x for x in ("perfil", "lado", "frente") if x in angs), angs[0])  # meio de lado, como no modelo
    ang = estado["angulos"][A]
    if ang["pontos_antes"] is None:
        raise SystemExit(f"Sem pontos do rosto em {A}: o estilo ritmo precisa deles.")
    P = np.array(ang["pontos_antes"])
    PD = np.array(ang["pontos_depois"] if ang["pontos_depois"] is not None else ang["pontos_antes"])
    lado, fx, frontal, u = lado_frente(P)
    avisos = []

    areas = [APELIDOS.get(x.strip().lower(), x.strip().lower().replace(" ", "_")) for x in a.areas.split(",") if x.strip()]
    ruins = [x for x in areas if x not in ORDEM]
    if ruins:
        raise SystemExit(f"área desconhecida no estilo ritmo: {', '.join(ruins)}. Conhecidas: {', '.join(ORDEM)}")
    areas = sorted(dict.fromkeys(areas), key=ORDEM.index)
    doses = {}
    for parte in (a.doses or "").split(";"):
        if "=" in parte:
            k, v = parte.split("=", 1)
            doses[APELIDOS.get(k.strip().lower(), k.strip().lower().replace(" ", "_"))] = v.strip()

    # ---------- tempos ----------
    n = len(areas)
    natural = max(3.3, 1.9 + PASSO * (n - 1))  # no modelo, 6 doses: o depois em ~3,9 s
    m, inicio = estado.get("musica"), 0.0
    if m and m.get("batidas"):
        inicio, corte = hora_do_depois(m, natural, getattr(a, "virada", None))
        mus = Musica(deslocar(m, inicio) if inicio else m)
    else:
        mus, corte = Musica(None), natural
    if mus.ok:
        somem = mus.pancada(corte - 1.15, corte - 0.5, corte - 0.85)
        entram = espalhar(mus.toques, n, 0.35, somem - 0.5)
        batidas = [b for b in mus.batidas if 0.3 < b <= corte - 0.35]
        para = mus.perto(corte + 1.5)
        ida = mus.perto(para + 1.04)
        volta = mus.perto(ida + 1.56)
        fim = min(volta + 0.25, mus.dur)
    else:
        somem = corte - 0.85
        entram = espalhar([], n, 0.4, somem - 0.55)
        batidas = list(np.arange(mus.pulso, corte - 0.35, mus.pulso))
        para, ida, volta = corte + 1.5, corte + 2.54, corte + 4.1
        fim = volta + 0.25
    corte, somem, para, ida, volta, fim = (no_quadro(t) for t in (corte, somem, para, ida, volta, fim))
    entram = [no_quadro(t) for t in entram]

    # ---------- câmera ----------
    alt_rosto = float(np.linalg.norm(P[10, :2] - P[152, :2])) * 1.12
    passos = np.array(CAMINHO, float)
    folga = (float(passos[:, 0].max()), float(passos[:, 1].max()))
    s = ROSTO * H / alt_rosto
    for info, f in ((ang["antes"], folga), (ang["depois"], (0, 0))):  # a foto cobre a tela inteira
        x0, y0, x1, y1 = limites_da_foto(info)
        k = 1.0 if info is ang["antes"] else 1 / ZOOM_VOLTA
        s = max(s, k * (W + f[0]) / (x1 - x0), k * (H + f[1]) / (y1 - y0))
    cx, cy = enquadrar(P, ang["antes"], s, folga)
    dx, dy = enquadrar(PD, ang["depois"], s * ZOOM_VOLTA, (0, 0))
    # um ponto do caminho por batida, do fim para o começo (o primeiro trecho tem um vaivém a mais, na meia batida)
    nos = [0.0, batidas[0] - mus.pulso / 2] + batidas if batidas and batidas[0] > mus.pulso * 0.9 else [0.0] + batidas
    pts = passos[-len(nos):] if len(nos) <= len(passos) else \
        np.array([passos[1 + (k % 5)] for k in range(len(nos) - len(passos))] + list(passos))
    cam = lambda p: [round(cx - p[0] / s, 2), round(cy - p[1] / s, 2), round(s, 4)]
    seg = []
    cena = lambda est, ini, f, de, ate: seg.append({"tipo": "foto", "angulo": A, "estado": est, "ini": ini, "fim": f,
                                                   "camera": {"de": de, "para": ate, "curva": "linear"}})
    nos = [no_quadro(t) for t in nos]
    for k in range(len(nos) - 1):
        cena("antes", nos[k], nos[k + 1], cam(pts[k]), cam(pts[k + 1]))
    cena("antes", nos[-1], corte, cam(pts[-1]), cam(pts[-1]))
    d = lambda z: [round(dx, 2), round(dy, 2), round(s * z, 4)]
    cena("depois", corte, para, d(1), d(1))
    cena("depois", para, ida, d(1), d(ZOOM_IDA))
    cena("depois", ida, volta, d(ZOOM_IDA), d(ZOOM_VOLTA))
    if fim > volta:
        cena("depois", volta, fim, d(ZOOM_VOLTA), d(ZOOM_VOLTA))

    # ---------- textos ----------
    if a.gancho:
        linhas = [x.strip() for x in a.gancho.split("|") if x.strip()]
        if len(linhas) == 1:
            from render import quebrar
            linhas = quebrar(linhas[0], "frase_ritmo", W * 0.74)
        if not linhas[0].startswith(("“", '"')):
            linhas[0] = "“" + linhas[0]
            linhas[-1] += "”"
    else:
        linhas = list(FRASE)
    topo = round(H * FRASE_TOPO, 1)
    fr = fonte("frase_ritmo")
    larg = max(fr.getlength(x) for x in linhas)
    letreiros = [{"linhas": linhas, "papel": "frase_ritmo", "ini": 0.0, "fim": corte, "fade": 0, "centro_topo": [W / 2, topo]}]
    caixas = [(W / 2 - larg / 2 - 20, topo - 10, W / 2 + larg / 2 + 20, topo + entrelinha("frase_ritmo") * len(linhas) + 10)]

    def camera_media(ini):
        """Onde a foto está, em média, enquanto a dose está na tela: o número fica parado em cima da área."""
        ts = np.linspace(ini, somem, 24)
        return cam([np.interp(ts, nos, pts[:, k]).mean() for k in (0, 1)])

    papel = "dose_ritmo"
    f = fonte(papel)
    alt = FONTES[papel][1] * 1.15
    toca = lambda b, lista: any(min(b[2], c[2]) > max(b[0], c[0]) and min(b[3], c[3]) > max(b[1], c[1]) for c in lista)
    for ar, t in zip(areas, entram):
        cam_t = camera_media(t)
        bruto = doses.get(ar)
        if ar == botox.AREA:
            txt = botox.texto(bruto)
        elif bruto:
            txt = numero(bruto) if bruto[:1].isdigit() else bruto
        else:
            txt = NOMES[ar]
            avisos.append(f"{ar}: sem dose, aparece o nome da área (informe em --doses)")
        dois = frontal and ar in PARES and (not txt[:1].isdigit() or "lado" in (bruto or ""))
        lados = ["R", "L"] if dois else [lado]
        onde = [np.array(na_tela(lugar(ar, P, ld, fx, u, frontal), cam_t), float) for ld in lados]
        feic = [(*na_tela(P[i, :2].min(0) - 0.04 * u, cam_t), *na_tela(P[i, :2].max(0) + 0.04 * u, cam_t)) for i in FEICOES[:4]]
        nariz_x = na_tela(P[1, :2], cam_t)[0]
        w = f.getlength(txt)
        caixa = lambda q, g=0: (q[0] - w / 2 - g, q[1] - alt / 2 - g / 2, q[0] + w / 2 + g, q[1] + alt / 2 + g / 2)
        # encostou em olho, nariz ou boca: anda para fora do rosto (o lado da bochecha) e um pouco para baixo
        for _ in range(14):
            if ar == "labios" or not any(toca(caixa(q), feic) for q in onde):
                break
            onde = [q + [6 if q[0] >= nariz_x else -6, 4] for q in onde]
        if ar not in ("nariz", "labios"):  # o número inteiro em cima do rosto, sem encostar na borda dele
            onde = [para_dentro(q, w / 2 + 16, alt / 2, np.array([na_tela(P[i, :2], cam_t) for i in OVAL], np.float32)) for q in onde]
        for _ in range(14):
            if not any(toca(caixa(q, 10), caixas) for q in onde):
                break
            onde = [q + [(8 if q[0] >= nariz_x else -8), 6] for q in onde]
        for q in onde:
            q[0] = float(np.clip(q[0], W * 0.06 + w / 2, W * 0.94 - w / 2))
            caixas.append(caixa(q, 10))
            letreiros.append({"linhas": [txt], "papel": papel, "ini": t, "fim": somem, "fade": 0, "area": ar, "realce": 0.62,
                              "centro_topo": [round(float(q[0]), 1), round(float(q[1] - alt / 2), 1)]})
    if not m:
        avisos.append("sem música: o ritmo é fixo. Este estilo rende muito mais com uma faixa (peça a música)")
    plano = {"estilo": "ritmo", "angulos": [A], "segmentos": seg, "letreiros": letreiros, "anotacoes": [],
             "eventos": {"fim": fim, "saida": fim, "corte": corte, "doses": entram[0], "somem": somem, "ida": para, "volta": ida},
             "final": a.final, "final_topo": round(H * 0.74, 1), "musica_inicio": round(inicio, 3), "musica_saida": 0.12,
             "musica_embutida": bool(m) and m.get("origem") != "app", "avisos": avisos, "areas": areas}
    if m:
        plano["virada"] = round(inicio + corte, 3)
    return plano
