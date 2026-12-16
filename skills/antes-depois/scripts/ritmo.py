"""Estilo "ritmo" (~13 s): tudo na batida. A objeção entre aspas fica no alto do antes, as doses (só o número)
entram secas, uma a cada duas batidas, somem juntas no respiro da música, e o depois entra em corte seco na volta
dela, com um zoom que vai e volta no tempo.

Desenho medido quadro a quadro num vídeo de referência (16/12/2026, 8,2 s): a foto do antes desliza de leve e muda
de direção nas batidas; a frase e as doses ficam paradas na tela; nada entra com fade; o depois fica parado, aproxima
8,5% e recua. O andamento é a metade do da referência: no dela o dono achou "muito rápido" (dava ~0,4 s por dose).
Chamado pelo plano.py com --estilo ritmo. O lugar de cada dose segue o ângulo do rosto, com as medidas que o dono
corrigiu na skill caso-narrado em 14/12 (ver lugar()).
"""
import math
import re

import numpy as np

import alvo
import botox
from comum import FONTES, FPS, H, W, entrelinha, fonte
from doses import APELIDOS, NOMES, ORDEM, PARES, deslocar_musica, escolher_virada, ponto
from mapa import dose_padrao, lado_frente, limites_da_foto, na_tela
from plano import FEICOES, OVAL

FRASE = ["“Você já é bonita,", "não precisa de procedimentos”"]
FRASE_TOPO = 0.186  # altura da frase na tela (fração)
# o caminho da foto do antes, em px de tela a 1080: um ponto a cada duas batidas, terminando parada. É 3/4 do tamanho do
# da referência: os números ficam parados na tela, e assim nunca saem de cima da área (no máximo ~0,2 u)
CAMINHO = [(33, 17), (33, 46), (33, 34), (16, 34), (19, 18), (0, 22), (0, 34), (0, 0)]
ROSTO, ZOOM_IDA, ZOOM_VOLTA = 0.52, 1.085, 0.984  # rosto na altura da tela; zoom do depois
PULSO = 0.52    # a batida, sem música
LER = 1.8       # a frase sozinha, antes da 1ª dose
PASSO = 1.04    # entre uma dose e outra (duas batidas de uma música comum)
SEGURA = 1.25   # todas as doses na tela
RESPIRO = 0.8   # o rosto limpo, antes do depois
FASE = 2.08     # cada parte do depois: parado, aproxima, recua


def no_quadro(t):
    """O quadro do vídeo mais perto do tempo t (arredondado para baixo, para o quadro não escapar por 1 ms)."""
    return math.floor(round(t * FPS) / FPS * 1000) / 1000


def numero(txt):
    """Só o número, com uma casa ("1 ml por lado" -> "1,0"), como no modelo. Outra unidade fica como a pessoa disse."""
    t = dose_padrao(txt)
    t = re.sub(r"\s*(por|cada)\s+lado$", "", t)
    m = re.fullmatch(r"(\d+)(?:,(\d+))?\s*ml", t)
    return t if not m else f"{m.group(1)},{m.group(2) or '0'}"


def eixos(P):
    """Os eixos do rosto na foto: a linha dos olhos e a perpendicular a ela (a cabeça pode estar inclinada)."""
    ex = P[263, :2] - P[33, :2]
    ex = ex / (np.linalg.norm(ex) + 1e-9)
    return ex, np.array([-ex[1], ex[0]])


def lugar(area, P, ld, u, frontal):
    """O meio de cada área, no espaço do quadro, seguindo o ângulo e a inclinação do rosto. São as formas que o dono
    corrigiu na caso-narrado (canto.py e lousa.py, 14/12), e o número fica no meio delas: malar no osso, abaixo do
    canto de fora do olho; bigode chinês em cima da dobra; marionete descendo do canto da boca; mandíbula no ângulo."""
    p = lambda i: P[i, :2].astype(float)
    dir_ = ld == "R"
    ex, ey = eixos(P)
    fora = -ex if dir_ else ex
    olho, boca, borda = p(33 if dir_ else 263), p(61 if dir_ else 291), p(234 if dir_ else 454)
    lat = max(float((borda - olho) @ fora), 0.6 * u)  # do canto do olho à borda do rosto: encurta de frente
    if area == "terco_medio":
        return olho + fora * 0.42 * min(lat, 2.0 * u) + ey * 1.45 * u
    if area == "bigode_chines":
        a = alvo.queixa(area, P, ld, 0.0, u, frontal)
        b = boca + fora * 0.3 * u + ey * 0.05 * u
        c = 0.5 * (a + b) + fora * 0.35 * u
        t = 0.33
        return (1 - t) ** 2 * a + 2 * (1 - t) * t * c + t ** 2 * b
    if area == "marionete":
        return boca + fora * (0.27 if frontal else 0.55) * u + ey * (1.1 if frontal else 0.95) * u
    if area == "mandibula":  # no ângulo, um pouco para dentro: o número inteiro em cima do osso
        g, m = alvo.reta_mandibula(P, ld, u)
        return g + (m - g) / (np.linalg.norm(m - g) + 1e-9) * 0.6 * u - ey * (0.25 if frontal else 0.45) * u
    if area == "queixo":
        return 0.5 * p(199) + 0.5 * p(175) + (0 if frontal else fora * 0.28 * u)
    if area == "olheira":  # logo abaixo da pálpebra, do meio para fora
        return np.mean([p(i) for i in ((145, 144, 163) if dir_ else (374, 373, 390))], 0) + ey * 0.62 * u
    if area == "temporas":
        return olho + fora * 0.85 * lat - ey * 0.85 * u if frontal else olho + fora * 0.42 * lat - ey * 1.3 * u
    if area == "labios":  # em cima do lábio, como na referência
        return p(17) * 0.35 + p(14) * 0.65
    if area == "nariz":  # no dorso
        return p(197)
    if area == "pes_de_galinha":
        return olho + fora * 0.95 * u + ey * 0.1 * u
    return np.array(ponto(area, P, ld, u), float)


class Musica:
    """A música vista pelo estilo: batidas e pancadas, com o tempo fino das pancadas (toques)."""

    def __init__(self, m):
        self.ok = bool(m and m.get("batidas"))
        m = m or {}
        self.toques = [tuple(x) for x in (m.get("toques") or m.get("ataques") or [])]
        self.dur = m.get("duracao") or 1e9
        self.pulso = float(m.get("pulso") or PULSO)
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


def emendar(m, antes, depois, virada):
    """Faixa curta para o vídeo: alonga repetindo compassos inteiros dela, sem a pessoa ouvir a emenda. Abre com o
    trecho que vem depois da volta (o mais cheio, quase sempre sem letra), toca a subida inteira, e o depois entra na
    volta. Devolve (trechos da faixa em s, a música já no tempo do vídeo, o instante do depois), ou None."""
    mus = Musica(m)
    B, dur = mus.batidas, mus.dur
    en = m.get("energia") or []
    media = lambda a, b: float(np.mean(en[max(int(a * 10), 0):max(int(b * 10), 1)] or [0.0]))
    compasso = lambda b: any(abs(b - c) < 0.05 for c in mus.compassos)
    cand = [i for i, b in enumerate(B) if compasso(b) and b - B[0] >= 1.0 and i + 4 < len(B)]
    if not cand:
        return None
    pa = escolher_virada(m, virada)
    if pa is not None and any(abs(B[i] - pa) < 0.1 for i in cand):
        v = min(cand, key=lambda i: abs(B[i] - pa))
    else:  # a volta: cheio depois de vazio
        v = max(cand, key=lambda i: media(B[i], B[i] + 0.5) - media(B[i] - 1.0, B[i]) + 0.5 * mus.forca(B[i]))
    partes, total = [(0, v)], B[v] - B[0]
    while total < antes - 0.15 and len(partes) < 8:
        i0 = partes[0][0]
        falta = math.ceil((antes - 0.15 - total) / mus.pulso)
        fins = [e for e in range(v + 1, len(B)) if (e - i0) % 4 == 0]  # entra na mesma batida do compasso
        if not fins:
            return None
        e = next((e for e in fins if e - falta >= v), fins[-1])
        partes.insert(0, (max(v, e - falta), e))
        total += B[e] - B[partes[0][0]]
    trechos = [[B[a], B[b]] for a, b in partes]
    resta = depois - (dur - B[v])
    while resta > 0.1 and len(trechos) < 16:
        e = min(v + 4 * math.ceil(resta / (4 * mus.pulso)), v + 4 * ((len(B) - 1 - v) // 4))
        trechos.append([B[v], B[e]])
        resta -= B[e] - B[v]
    trechos.append([B[v], dur])
    juntos = [trechos[0]]
    for a, b in trechos[1:]:  # trechos seguidos na própria faixa viram um só
        if abs(juntos[-1][1] - a) < 0.001:
            juntos[-1][1] = b
        else:
            juntos.append([a, b])
    n = {"pulso": mus.pulso, "toques": [], "batidas": [], "compassos": []}
    t0 = 0.0
    for a, b in juntos:
        dentro = lambda t: a - 0.004 <= t < b - 0.004
        n["toques"] += [[round(max(t - a, 0) + t0, 3), f] for t, f in mus.toques if dentro(t)]
        for c in ("batidas", "compassos"):
            n[c] += [round(max(t - a, 0) + t0, 3) for t in getattr(mus, c) if dentro(t)]
        t0 += b - a
    n["duracao"] = t0
    return [[round(a, 3), round(b, 3)] for a, b in juntos], n, total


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
    m, inicio, trechos = estado.get("musica"), 0.0, None
    tem = bool(m and m.get("batidas"))
    pulso = float((m or {}).get("pulso") or PULSO) if tem else PULSO
    em_batidas = lambda t: max(1, round(t / pulso))
    k, pedido = 1.0, None
    if getattr(a, "duracao", None):  # o tamanho que a pessoa pediu muda o andamento, e tudo continua na batida
        from duracao import segundos
        pedido = segundos(a.duracao)
        k = pedido / (LER + PASSO * (n - 1) + SEGURA + RESPIRO + 3 * FASE + 0.2)
        if k < 0.5:
            k, pedido = 0.5, None
            avisos.append("não dá para encurtar tanto sem atropelar as doses")
    passo, fase = em_batidas(PASSO * k), max(2, em_batidas(FASE * k))
    primeira = math.ceil(LER * k / pulso)
    antes = pulso * (primeira + passo * (n - 1)) + (SEGURA + RESPIRO) * k
    depois = pulso * 3 * fase + 0.2 if pedido is None else pedido - antes + pulso
    if tem:
        inicio, corte = hora_do_depois(m, antes, getattr(a, "virada", None))
        dela = deslocar(m, inicio) if inicio else m
        if m.get("origem") != "app" and dela["duracao"] < corte + depois - 0.3:
            feito = emendar(m, antes, depois, getattr(a, "virada", None))
            if feito:
                (trechos, dela, corte), inicio = feito, 0.0
    else:
        grade = [round(x * pulso, 3) for x in range(400)]
        dela = {"batidas": grade, "toques": [[t, 1.0] for t in grade], "pulso": pulso, "duracao": 1e9}
        corte = min(grade, key=lambda t: abs(t - antes))
    mus = Musica(dela)
    if (m or {}).get("origem") == "app":
        mus.dur = 1e9
    somem = mus.pancada(corte - 1.15, corte - 0.5, corte - RESPIRO)
    bat = [b for b in mus.batidas if 0.3 < b <= somem - 0.9 * min(k, 1.0)]
    while passo > 1 and (n - 1) * passo + 1 > len([b for b in bat if b >= 0.9]):
        passo -= 1
    if (n - 1) * passo + 1 <= len(bat):  # uma dose a cada `passo` batidas, com a frase lida antes
        i = min(min(range(len(bat)), key=lambda j: abs(bat[j] - primeira * pulso)), len(bat) - 1 - (n - 1) * passo)
        # há batida sem som nenhum na faixa: a dose vai para a pancada que se ouve ali perto
        entram = [mus.fino(bat[i + j * passo], min(0.17, 0.3 * mus.pulso)) for j in range(n)]
    else:
        entram = [0.5 + (somem - 1.0) * j / max(n - 1, 1) for j in range(n)]
    anda = max(1, em_batidas(PASSO * max(k, 1.0)))
    nos = [0.0] + [b for j, b in enumerate([b for b in mus.batidas if 0.3 < b <= corte - 0.35][::-1]) if j % anda == 0][::-1]
    if len(nos) > 2 and nos[1] < 0.6 * anda * pulso:
        nos.pop(1)
    if pedido:  # o que sobra do tamanho pedido é do depois
        fase = max(2, int((pedido - corte - 0.1) / (3 * pulso)))
    para = mus.perto(corte + fase * pulso)
    ida = mus.perto(para + fase * pulso)
    volta = mus.perto(ida + fase * pulso)
    fim = min(max(volta + 0.2, pedido or 0), mus.dur)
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
    # um ponto do caminho a cada duas batidas, do fim para o começo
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
        """No meio do caminho que a foto faz enquanto a dose está na tela: o número, parado, fica em cima da área."""
        ts = np.linspace(ini, somem, 48)
        cs = [np.interp(ts, nos, pts[:, j]) for j in (0, 1)]
        return cam([(c.min() + c.max()) / 2 for c in cs])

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
        onde = [np.array(na_tela(lugar(ar, P, ld, u, frontal), cam_t), float) for ld in lados]
        feic = [(*na_tela(P[i, :2].min(0) - 0.04 * u, cam_t), *na_tela(P[i, :2].max(0) + 0.04 * u, cam_t)) for i in FEICOES[:4]]
        nariz_x = na_tela(P[1, :2], cam_t)[0]
        w = f.getlength(txt)
        caixa = lambda q, g=0: (q[0] - w / 2 - g, q[1] - alt / 2 - g / 2, q[0] + w / 2 + g, q[1] + alt / 2 + g / 2)
        # encostou em olho, nariz ou boca: anda um nada para fora (nunca a ponto de sair da área)
        for _ in range(4):
            if ar in ("labios", "nariz") or not any(toca(caixa(q), feic) for q in onde):
                break
            onde = [q + [6 if q[0] >= nariz_x else -6, 3] for q in onde]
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
             "final": a.final, "final_topo": round(H * 0.74, 1), "musica_inicio": round(inicio, 3), "musica_saida": 0.12, **({"musica_trechos": trechos} if trechos else {}),
             "musica_embutida": bool(m) and m.get("origem") != "app", "avisos": avisos, "areas": areas}
    if m and not trechos:
        plano["virada"] = round(inicio + corte, 3)
    return plano
