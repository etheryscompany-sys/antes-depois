"""Estilo "ritmo" (~12 s): tudo na batida. A objeção entre aspas fica no alto do antes, as doses (só o número)
entram secas, uma a cada duas batidas, somem juntas no respiro da música, e o depois entra em corte seco na volta
dela, aproximando bem devagar. Com mais de um ângulo, os outros depois entram em seguida, também na batida.

Desenho medido quadro a quadro num vídeo de referência (16/12/2026, 8,2 s). Três coisas são diferentes dele, porque o
dono pediu: o andamento é mais calmo ("muito rápido": dava ~0,4 s por dose); a foto do antes não desliza ("porque a
imagem tá mexendo?") e o resultado só aproxima, bem devagar, em vez de ir e voltar; e a música toca uma vez, inteira,
sem emenda ("você ficou cortando ela"): se a faixa for curta, é o vídeo que cabe nela.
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
ROSTO = 0.52     # altura do rosto na tela
PULSO = 0.52    # a batida, sem música
LER = 1.8       # a frase sozinha, antes da 1ª dose
PASSO = 1.04    # entre uma dose e outra (duas batidas de uma música comum)
SEGURA = 1.25   # todas as doses na tela
RESPIRO = 0.8   # o rosto limpo, antes do depois
DEPOIS = 4.16   # o resultado
FOTO = 4        # batidas de cada depois, quando há mais de um ângulo
ZOOM, ZOOM_MAX = 0.014, 1.08  # o resultado aproxima bem devagar, só para a frente: 1,4% por segundo (dono, 17/12)
LER_MIN, DEPOIS_MIN = 0.35, 2.0  # o mínimo, quando a faixa é curta e o vídeo precisa caber nela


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

    def grade(self, corte, ate):
        """(pulso, fase, par): a batida regular, a que se bate o pé, entre o começo do vídeo e 'ate', contada para
        trás a partir do depois. 'par' diz se as batidas fortes estão a um número par de batidas dele. Pancada solta
        (contratempo, sílaba) não entra na conta: dose em cima dela parece fora da música (17/12)."""
        T = np.array([[t, f] for t, f in self.toques if t <= ate])
        if len(T) < 4:
            return self.pulso, 0.0, True
        peso = lambda p, d, t=T: (t[:, 1] * np.exp(-(((t[:, 0] - d + p / 2) % p - p / 2) / 0.022) ** 2)).sum()
        # presa no instante do depois: ele é a pancada que se ouve, e as outras batidas contam dele
        c = [(peso(p, corte + e) - 4 * abs(e), p, e) for p in np.arange(0.97, 1.03, 0.001) * self.pulso
             for e in np.arange(-0.03, 0.031, 0.005)]
        _, p, e = max(c)
        return float(p), float(e), bool(peso(2 * p, corte + e) >= peso(2 * p, corte + e + p))


def deslocar(m, off):
    n = deslocar_musica(m, off)
    n["toques"] = [[round(t - off, 3), f] for t, f in m.get("toques") or [] if t - off >= 0]
    n["duracao"] = m["duracao"] - off
    return n


def caber(m, n, natural, virada, resultado=DEPOIS):
    """Faixa mais curta que o vídeo: ela toca uma vez, do começo ao fim, e o vídeo cabe nela. Devolve o instante do
    depois: a volta da música (cheio depois de vazio) que ainda deixa ver as doses e o resultado."""
    mus = Musica(m)
    minimo = LER_MIN + mus.pulso * (n + 1) - 0.05  # uma dose por batida, e duas batidas com todas na tela
    c = [t for t in sorted(set(mus.batidas) | set(mus.compassos)) if t >= minimo and mus.dur - t >= DEPOIS_MIN]
    if not c:
        raise SystemExit(f"a faixa tem só {mus.dur:.0f} s e não cabe um vídeo com {n} áreas: peça um trecho de "
                         f"{natural + resultado:.0f} s ou mais (ela nunca é cortada nem repetida).")
    pa = escolher_virada(m, virada)
    if virada and pa is not None:
        return min(c, key=lambda t: abs(t - pa))
    en = m.get("energia") or []
    media = lambda a, b: float(np.mean(en[max(int(a * 10), 0):max(int(b * 10), 1)] or [0.0]))
    return max(c, key=lambda t: media(t, t + 0.5) - media(t - 1.0, t) + 0.5 * mus.forca(t))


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


def enquadrar(P, info, s):
    """Centro da câmera com o rosto no lugar, sem a foto acabar dentro da tela."""
    x0, y0, x1, y1 = limites_da_foto(info)
    ov = P[OVAL, :2]
    meio = (ov.min(0) + ov.max(0)) / 2
    prende = lambda v, a, b: float(np.clip(v, a, b)) if a <= b else (a + b) / 2
    return (prende(meio[0], x0 + W / 2 / s, x1 - W / 2 / s),
            prende(meio[1] + 0.04 * H / s, y0 + H / 2 / s, y1 - H / 2 / s))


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
    m, inicio, curta = estado.get("musica"), 0.0, False
    tem = bool(m and m.get("batidas"))
    pulso = float((m or {}).get("pulso") or PULSO) if tem else PULSO
    em_batidas = lambda t: max(1, round(t / pulso))
    k, pedido = 1.0, None
    natural = LER + PASSO * (n - 1) + SEGURA + RESPIRO
    outros = [x for x in angs if x != A and estado["angulos"][x].get("depois")]  # os outros depois, no fim
    resultado = max(DEPOIS, FOTO * pulso * (1 + len(outros)))
    if getattr(a, "duracao", None):  # o tamanho que a pessoa pediu muda o andamento, e tudo continua na batida
        from duracao import segundos
        pedido = segundos(a.duracao)
        k = pedido / (natural + resultado)
        if k < 0.5:
            k, pedido = 0.5, None
            avisos.append("não dá para encurtar tanto sem atropelar as doses")
    passo = min((1, 2, 4), key=lambda x: abs(x * pulso - PASSO * k))  # 3 batidas atravessam o compasso
    primeira, segura, respiro = math.ceil(LER * k / pulso), max(2, em_batidas(SEGURA * k)), em_batidas(RESPIRO * k)
    while pedido and passo > 1 and pulso * (primeira + passo * (n - 1) + segura + respiro) > 0.75 * pedido:
        passo //= 2
    antes = pulso * (primeira + passo * (n - 1) + segura + respiro)
    depois = resultado * k if pedido is None else pedido - antes
    if tem:
        inicio, corte = hora_do_depois(m, antes, getattr(a, "virada", None))
        dela = deslocar(m, inicio) if inicio else m
        curta = m.get("origem") != "app" and dela["duracao"] < corte + depois - 0.3
        if curta and m["duracao"] >= corte + depois - 0.3 and getattr(a, "virada", None) is None:
            inicio, dela = 0.0, m  # a faixa inteira dá: começa do começo
            corte = hora_do_depois(dict(m, pontos_altos=[]), antes, None)[1]
            curta = m["duracao"] < corte + depois - 0.3
        if curta:
            inicio, dela = 0.0, m
            corte = caber(m, n, antes, getattr(a, "virada", None), resultado)
            k = min(1.0, corte / antes)
            avisos.append(f"a faixa tem {m['duracao']:.0f} s: ela toca inteira, sem corte, e o vídeo fica do tamanho dela. "
                          f"Com um trecho de {antes + depois:.0f} s ou mais, as doses entram com mais calma")
    else:
        grade = [round(x * pulso, 3) for x in range(400)]
        dela = {"batidas": grade, "toques": [[t, 1.0] for t in grade], "pulso": pulso, "duracao": 1e9}
        corte = min(grade, key=lambda t: abs(t - antes))
    mus = Musica(dela)
    if (m or {}).get("origem") == "app":
        mus.dur = 1e9
    # as doses contam para trás a partir do depois, sempre em batidas inteiras: é o que faz o vídeo soar junto com a
    # música. Faltou batida (faixa curta): sai o respiro, depois o passo encurta
    pulso, fase, par = mus.grade(corte, min(corte + depois, mus.dur))
    cabem = int((corte - LER_MIN) / pulso + 0.05)
    while passo > 1 and passo * (n - 1) + segura + respiro > cabem:
        passo //= 2
    while respiro > 0 and passo * (n - 1) + segura + respiro > cabem:
        respiro -= 1
    segura = max(1, min(segura, cabem - passo * (n - 1) - respiro))
    if passo > 1 and par != ((segura + respiro) % 2 == 0):  # uma dose a cada duas batidas: nas fortes
        segura += 1 if passo * (n - 1) + segura + respiro < cabem else -1
    if passo * (n - 1) + segura + respiro <= cabem:
        conta = lambda x: corte + fase - x * pulso
        entram = [mus.fino(conta(respiro + segura + passo * (n - 1 - j)), 0.03) for j in range(n)]
        somem = mus.fino(conta(respiro), 0.03) if respiro else corte
    else:
        avisos.append("doses demais para o tempo que há: elas entram mais depressa que a batida")
        somem = corte
        entram = [LER_MIN + (corte - 1.0 - LER_MIN) * j / max(n - 1, 1) for j in range(n)]
    fim = mus.dur if curta else pedido or mus.perto(corte + depois) + 0.2
    fim = min(fim, mus.dur)
    # os outros depois dividem o tempo por igual, em número par de batidas contadas do refrão (as fortes)
    batidas_foto = max(2, 2 * int(((fim - corte) / pulso + 0.3) / (1 + len(outros)) / 2))
    while outros and (batidas_foto * len(outros) + 1.8) * pulso > fim - corte:
        avisos.append(f"o depois de {outros.pop()} não coube no tempo da música")
    trocas = [corte] + [mus.fino(corte + fase + batidas_foto * pulso * (j + 1), 0.03) for j in range(len(outros))] + [fim]
    corte, somem, fim = (no_quadro(t) for t in (corte, somem, fim))
    entram, trocas = [no_quadro(t) for t in entram], [no_quadro(t) for t in trocas]

    # ---------- câmera: o antes parado, o resultado aproximando bem devagar ----------
    def escala(pts, infos):
        z = ROSTO * H / (float(np.linalg.norm(pts[10, :2] - pts[152, :2])) * 1.12)
        for info in infos:  # a foto cobre a tela inteira
            x0, y0, x1, y1 = limites_da_foto(info)
            z = max(z, W / (x1 - x0), H / (y1 - y0))
        return z

    def cena(angulo, est, pts, z, ini, f):
        cx, cy = enquadrar(pts, estado["angulos"][angulo][est], z)
        de = [round(cx, 2), round(cy, 2), round(z, 4)]
        perto = min(1 + ZOOM * (f - ini), ZOOM_MAX) if est == "depois" else 1.0
        seg.append({"tipo": "foto", "angulo": angulo, "estado": est, "ini": ini, "fim": f,
                    "camera": {"de": de, "para": [de[0], de[1], round(z * perto, 4)], "curva": "linear"}})
        return de

    seg, s = [], escala(P, (ang["antes"], ang["depois"]))
    cam = {"antes": cena(A, "antes", P, s, 0.0, corte)}
    cena(A, "depois", PD, s, corte, trocas[1])
    for j, x in enumerate(outros, 1):
        o = estado["angulos"][x]
        pts = o["pontos_depois"] if o["pontos_depois"] is not None else o["pontos_antes"]
        if pts is None:  # rosto não achado: a foto inteira
            x0, y0, x1, y1 = limites_da_foto(o["depois"])
            z = max(W / (x1 - x0), H / (y1 - y0))
            c = [round((x0 + x1) / 2, 2), round((y0 + y1) / 2, 2)]
            seg.append({"tipo": "foto", "angulo": x, "estado": "depois", "ini": trocas[j], "fim": trocas[j + 1],
                        "camera": {"de": c + [round(z, 4)], "para": c + [round(z * min(1 + ZOOM * (trocas[j + 1] - trocas[j]), ZOOM_MAX), 4)],
                                   "curva": "linear"}})
            continue
        pts = np.array(pts)
        cena(x, "depois", pts, escala(pts, (o["depois"],)), trocas[j], trocas[j + 1])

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

    papel = "dose_ritmo"
    f = fonte(papel)
    alt = FONTES[papel][1] * 1.15
    toca = lambda b, lista: any(min(b[2], c[2]) > max(b[0], c[0]) and min(b[3], c[3]) > max(b[1], c[1]) for c in lista)
    for ar, t in zip(areas, entram):
        cam_t = cam["antes"]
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
             "eventos": {"fim": fim, "saida": fim, "corte": corte, "doses": entram[0], "somem": somem},
             "final": a.final, "final_topo": round(H * 0.74, 1), "musica_inicio": round(inicio, 3), "musica_saida": 0.12,
             "musica_embutida": bool(m) and m.get("origem") != "app", "avisos": avisos, "areas": areas}
    if m:
        plano["virada"] = round(inicio + corte, 3)
    return plano
