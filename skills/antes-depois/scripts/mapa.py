"""Estilo "mapa" (mapa de tratamento): gancho com a objeção → resposta → câmera visita cada região
(área pintada pulsando, contorno, vetores, dose digitada) → revelação do depois → passeio pelo
resultado na batida → antes | depois lado a lado, com o rosto completo.

Chamado pelo plano.py com --estilo mapa. Toda a geometria de cada região já sai no espaço da tela
(com a câmera daquela região aplicada), porque as marcações só aparecem com a câmera parada.
"""
import math
import re

import numpy as np

import alvo
import botox
from comum import FONTES, H, W, ZONAS, fonte
from plano import FEICOES, LADO, OVAL, caixa_texto, curva, encaixe, lerp, posicionar, sobrepoe

PALPEBRA = {"R": [33, 7, 163, 144, 145, 153, 154, 155, 133], "L": [263, 249, 390, 373, 374, 380, 381, 382, 362]}
INFRA = {"R": [143, 111, 117, 118, 119, 120, 121, 128], "L": [372, 340, 346, 347, 348, 349, 350, 357]}
MALAR = {"R": [116, 117, 118, 119, 120, 100, 36, 205, 187, 147, 123],
         "L": [345, 346, 347, 348, 349, 329, 266, 425, 411, 376, 352]}
TEMPORA = {"R": [54, 68, 104, 21, 71, 139, 162, 127], "L": [284, 298, 333, 251, 301, 368, 389, 356]}
LABIOS = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]
DORSO = [168, 6, 197, 195, 5, 4, 1]
AREAS_MAPA = ["botox", "olheira", "terco_medio", "bigode_chines", "marionete", "mandibula", "queixo", "labios", "temporas", "nariz"]
APELIDOS_MAPA = {"marionete": "marionete", "linha de marionete": "marionete", "malar": "terco_medio", "maçã": "terco_medio",
                 "maca": "terco_medio", "terço médio": "terco_medio", "terco medio": "terco_medio", "olheiras": "olheira",
                 "lábios": "labios", "labio": "labios", "contorno": "mandibula", "mandíbula": "mandibula",
                 "sulco": "bigode_chines", "nasogeniano": "bigode_chines", "bigode chinês": "bigode_chines",
                 "têmporas": "temporas", "tempora": "temporas"}


def hull(pts):
    """Fecho convexo (Andrew) de pontos 2D."""
    p = sorted(map(tuple, np.round(pts, 2)))
    if len(p) < 3:
        return [list(x) for x in p]

    def cruz(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    baixo, cima = [], []
    for q in p:
        while len(baixo) >= 2 and cruz(baixo[-2], baixo[-1], q) <= 0:
            baixo.pop()
        baixo.append(q)
    for q in reversed(p):
        while len(cima) >= 2 and cruz(cima[-2], cima[-1], q) <= 0:
            cima.pop()
        cima.append(q)
    return [list(x) for x in baixo[:-1] + cima[:-1]]


def expandir(poly, fator):
    c = np.mean(poly, axis=0)
    return [list(c + (np.array(q) - c) * fator) for q in poly]


def dose_padrao(txt):
    """'0.5 p/lado' -> '0,5 ml por lado'; número sozinho ganha 'ml'."""
    t = txt.strip()
    t = re.sub(r"(\d)\.(\d)", r"\1,\2", t)
    t = re.sub(r"\bp\s*/\s*lado\b", "por lado", t, flags=re.I)
    t = re.sub(r"(\d)\s*ml\b", r"\1 ml", t, flags=re.I)
    unidade = r"\s*(ml\b|ui\b|u\b|unid|seringa|frasco|ampola)"
    m = re.match(r"^([\d,]+)", t)
    if m and not re.match(r"^[\d,]+" + unidade, t, flags=re.I):
        t = m.group(1) + " ml" + t[m.end():]
    return t


def lado_frente(P):
    zR = P[[234, 93, 132, 116, 123, 147, 205], 2].mean()
    zL = P[[454, 323, 361, 345, 352, 376, 425], 2].mean()
    lado = "R" if zR < zL else "L"
    centro_x = P[OVAL, 0].mean()
    desvio = P[1, 0] - centro_x
    u = np.linalg.norm(P[10, :2] - P[152, :2]) * 0.1
    frente = 1.0 if desvio >= 0 else -1.0
    frontal = abs(desvio) < 0.5 * u
    if frontal:
        lado = "R" if P[234, 0] < P[454, 0] else "L"
        borda = 234 if lado == "R" else 454
        frente = 1.0 if P[borda, 0] > P[1, 0] else -1.0
    return lado, frente, frontal, u


def geometria_regiao(area, P, lado, fx, u, frontal=False, depois=False):
    """Elementos da região no espaço do quadro 1080x1920: preenchimentos, contornos, vetores e dose."""
    L = LADO[lado]
    p = lambda i: P[i, :2].copy()
    F = np.array([fx, 0.0])
    B = np.array([0.0, 1.0])
    g = {"preenchimentos": [], "contornos": [], "vetores": [], "dose_ponto": None, "dose_dir": B}
    centro = alvo.queixa(area, P, lado, fx, u, frontal)  # a bolinha da dose fica no centro da queixa
    if area == "olheira":
        for ld in (("R", "L") if frontal else (lado,)):  # de perfil, a olheira de trás invadiria o nariz
            cima = [p(i) for i in PALPEBRA[ld]]
            baixo = [p(i) + B * 0.35 * u for i in INFRA[ld]]
            g["preenchimentos"].append(hull(np.array(cima + baixo)))
        curva_olho = [p(i) + B * 0.18 * u for i in INFRA[lado]]
        g["contornos"].append({"pontos": curva_olho})
        g["dose_ponto"] = centro
    elif area == "terco_medio":
        g["preenchimentos"].append(expandir(hull(np.array([p(i) for i in MALAR[lado]])), 0.9))
        g["contornos"].append({"pontos": curva(p(MALAR[lado][0]), p(L["ala"]), -0.18)})
        meio = np.mean([p(i) for i in MALAR[lado]], axis=0)
        g["vetores"] = [[meio + F * k * 0.25 * u + B * 0.4 * u, meio + F * k * 0.25 * u - B * 0.5 * u] for k in (-1, 1)]
        g["dose_ponto"] = centro
    elif area == "bigode_chines":
        # da asa do nariz até o lado do canto da boca, abaulado para fora (segue o sulco)
        a_ = centro
        b_ = p(L["mouth"]) - F * 0.3 * u + B * 0.05 * u
        c_ = (a_ + b_) / 2 - F * 0.35 * u
        tt = np.linspace(0, 1, 12)[:, None]
        pts = list((1 - tt) ** 2 * a_ + 2 * (1 - tt) * tt * c_ + tt ** 2 * b_)
        g["contornos"].append({"pontos": pts, "ponto_inicio": True, "seta": True})
        g["dose_ponto"], g["dose_dir"] = pts[0], -B
    elif area == "marionete":
        boca = p(L["mouth"])
        fim = lerp(boca, p(L["jaw"][5]), 0.75)
        g["contornos"].append({"pontos": [boca, lerp(boca, fim, 0.5) - F * 0.1 * u, fim]})
        g["vetores"] = [[boca - F * k * 0.3 * u + B * 0.7 * u, boca - F * k * 0.3 * u - B * 0.1 * u] for k in (0.6, 1.4)]
        g["dose_ponto"] = centro
    elif area == "mandibula":
        jaw = alvo.mandibula(P, lado, u, frontal)  # reta, como vai ficar
        g["contornos"].append({"pontos": jaw, "ponto_inicio": True, "seta": True})
        ang, base = alvo.reta_mandibula(P, lado, u)
        meio = lerp(ang, base, 0.45)
        g["vetores"] = [[meio + F * k * 0.25 * u - B * 0.2 * u, meio + F * k * 0.25 * u - B * 1.1 * u] for k in (-1, 1)]
        g["dose_ponto"] = jaw[0]  # a bolinha de onde o desenho começa
    elif area == "queixo":
        g["preenchimentos"].append(hull(np.array(alvo.area_do_queixo(P, lado, fx, u, frontal, depois))))
        linha = alvo.queixo(P, lado, fx, u, frontal, depois)
        g["contornos"].append({"pontos": linha})
        ponta = linha[len(linha) // 2] if frontal else linha[4]
        proj = B if frontal else F  # de frente, a projeção do queixo aparece para baixo
        g["vetores"] = [[ponta + proj * 0.25 * u, ponta + proj * 1.1 * u]]
        g["dose_ponto"] = centro + (F * 0.5 * u if frontal else 0)  # de frente, ao lado da seta
    elif area == "labios":
        boca = np.array([p(i) for i in LABIOS])
        g["contornos"].append({"pontos": expandir(list(boca), 1.06), "fechado": True})
        g["vetores"] = ([[p(i) - B * 0.15 * u, p(i) - B * 0.75 * u] for i in (37, 0, 267)]
                        + [[p(i) + B * 0.15 * u, p(i) + B * 0.75 * u] for i in (84, 17, 314)])
        g["dose_ponto"], g["dose_dir"] = p(L["mouth"]), (F if frontal else -F)  # sempre para fora da boca
    elif area == "temporas":
        g["preenchimentos"].append(hull(np.array([p(i) for i in TEMPORA[lado]])))
        g["dose_ponto"] = np.mean([p(i) for i in TEMPORA[lado]], axis=0)
    elif area == "nariz":
        g["contornos"].append({"pontos": [p(i) for i in DORSO], "ponto_inicio": True})
        g["dose_ponto"], g["dose_dir"] = p(1), F
    elif area == botox.AREA:
        g["pontos"], g["texto_centro"] = [np.array(q) for q in botox.pontos(P, u)], botox.centro_texto(P)
    else:
        raise SystemExit(f"área desconhecida no estilo mapa: {area}. Conhecidas: {', '.join(AREAS_MAPA)}")
    return g


def camera_da(g, u, texto_larg):
    pts = [q for pl in g["preenchimentos"] for q in pl] + [q for c in g["contornos"] for q in c["pontos"]]
    pts += [q for v in g["vetores"] for q in v] + ([g["dose_ponto"] + g["dose_dir"] * 2.2 * u] if g["dose_ponto"] is not None else [])
    pts += list(g.get("pontos", []))
    pts = np.array(pts)
    x0, y0 = pts.min(0)
    x1, y1 = pts.max(0)
    bw, bh = max(x1 - x0, 1) * 1.35 + texto_larg * 0.4, max(y1 - y0, 1) * 1.35
    s = float(np.clip(min(0.7 * W / bw, 0.55 * H / bh), 1.15, 1.5 if g.get("pontos") else 2.2))  # na testa, sem perder os olhos de vista
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    cx = float(np.clip(cx, W / (2 * s), W - W / (2 * s)))
    cy = float(np.clip(cy, H / (2 * s), H - H / (2 * s)))
    return [round(cx, 1), round(cy, 1), round(s, 3)]


def na_tela(q, cam):
    cx, cy, s = cam
    return [round((q[0] - cx) * s + W / 2, 1), round((q[1] - cy) * s + H / 2, 1)]


def limites_da_foto(info):
    """O retângulo que a foto cobre com certeza, no espaço do quadro (vale também para o depois girado)."""
    w, h = info.get("tamanho") or [W, H]
    M = np.array(info.get("recorte") or [[1, 0, 0], [0, 1, 0]], float)
    (ex, ey), (dx, dy), (bx, by), (cx, cy) = (np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]], float) @ M.T)
    return max(ex, bx) + 2, max(ey, dy) + 2, min(dx, cx) - 2, min(by, cy) - 2


def lado_a_lado(estado, ang):
    """Antes | depois, meia tela cada um, sem cortar o rosto: a foto afasta só o que precisa para o rosto caber.
    Se ela não chegar até em cima e embaixo, sobra uma borda preta, a menor possível e igual nos dois lados."""
    info = estado["angulos"][ang]
    rostos, fotos = {}, {}
    for est in ("antes", "depois"):
        P = info["pontos_" + est] if info.get("pontos_" + est) is not None else info["pontos_antes"]
        if P is None:
            rostos[est] = (W / 4, 3 * W / 4)
        else:
            P = np.array(P)
            folga = 0.25 * np.linalg.norm(P[10, :2] - P[152, :2]) * 0.1
            rostos[est] = (float(P[:, 0].min() - folga), float(P[:, 0].max() + folga))
        fotos[est] = limites_da_foto(info[est])
    z = min([1.0] + [W / 2 / (b - a) for a, b in rostos.values()])
    meia, alto = W / 4 / z, H / 2 / z  # metade do que cada lado mostra
    y0, y1 = max(f[1] for f in fotos.values()), min(f[3] for f in fotos.values())
    cy = float(np.clip(H / 2, y0 + alto, y1 - alto)) if y1 - y0 >= 2 * alto else (y0 + y1) / 2
    out = {"zoom": round(z, 4), "y": [round(y0, 1), round(y1, 1)], "cy": round(cy, 1)}
    for est, (a, b) in rostos.items():
        e, d = fotos[est][0] + meia, fotos[est][2] - meia
        c = (a + b) / 2
        out[est] = round(float(np.clip(c, e, d)) if e <= d else c, 1)
    return out


def montar(estado, a, cfg):
    angulos = estado["ordem_angulos"]
    a0 = angulos[0]
    info = estado["angulos"][a0]
    P = info["pontos_antes"]
    if P is None:
        raise SystemExit(f"Sem pontos do rosto em {a0}: o estilo mapa precisa deles.")
    P = np.array(P)
    lado, fx, frontal, u = lado_frente(P)
    snap, apos, volta = encaixe(estado)
    r2 = lambda x: round(float(x), 2)
    ident = [W / 2, H / 2, 1.0]
    rosto_c = P[OVAL, :2].mean(0)
    punch = [round(float(rosto_c[0]), 1), round(float(rosto_c[1]), 1), 1.12]

    doses = {}
    for item in (a.doses or "").split(";"):
        if "=" in item:
            k, v = item.split("=", 1)
            k = k.strip().lower()
            if botox.e_botox(k):
                doses[botox.AREA] = v.strip()
            else:
                doses[APELIDOS_MAPA.get(k, k.replace(" ", "_"))] = dose_padrao(v)
    areas = [APELIDOS_MAPA.get(x.strip().lower(), x.strip().lower().replace(" ", "_")) for x in a.areas.split(",") if x.strip()]
    areas = botox.juntar(areas)
    if botox.AREA in areas:
        doses[botox.AREA] = botox.texto(doses.get(botox.AREA))
    avisos = [f"{ar}: sem dose informada (a região entra sem texto)" for ar in areas if ar not in doses]

    seg, regioes, letreiros = [], [], []
    feicoes_base = [(np.array([P[idx, :2].min(0) - 0.15 * u, P[idx, :2].max(0) + 0.15 * u])) for idx in FEICOES]

    # 1) abertura: gancho sobre o vídeo ao vivo (ou foto), com um zoom rápido para o rosto
    fim_gancho = apos(2.6, 3.4, 3.0)
    ao_vivo = info["antes"].get("tipo") == "video"
    src_fim = info["antes"]["quadro_usado"] / info["antes"]["fps"] if ao_vivo else None
    base_src = max(0.0, src_fim - fim_gancho) if ao_vivo else 0.0
    zoom_ini = apos(0.45, 0.9, 0.6)

    def trecho(ini, fim, de, para, tipo="foto", est="antes", **extra):
        s_ = {"tipo": tipo, "angulo": a0, "estado": est, "ini": r2(ini), "fim": r2(fim),
              "camera": {"de": de, "para": para, "curva": "suave"}}
        if tipo == "video":
            s_.update({"src_ini": round(extra.pop("src0") + ini, 3), "src_fim": extra.pop("src_fim", None)})
        s_.update(extra)
        seg.append(s_)

    tipo_ab = "video" if ao_vivo else "foto"
    vid = {"src0": base_src, "src_fim": src_fim} if ao_vivo else {}
    trecho(0, zoom_ini, ident, ident, tipo_ab, **dict(vid))
    trecho(zoom_ini, zoom_ini + 0.8, ident, punch, tipo_ab, **dict(vid))
    trecho(zoom_ini + 0.8, fim_gancho, punch, punch, tipo_ab, **dict(vid))

    def letreiro(texto, ini, fim, cam):
        linhas = quebrar_txt(texto, "gancho", W * 0.84)
        larg, alt = caixa_texto(linhas, "gancho")
        fe = [(*na_tela(b[0], cam), *na_tela(b[1], cam)) for b in feicoes_base]
        pos, caixa, *_ = posicionar(np.array([W / 2, H * 0.17 + alt / 2]), larg, alt, [], fe, np.zeros((0, 2)), 320)
        letreiros.append({"linhas": linhas, "papel": "gancho", "ini": r2(ini), "fim": r2(fim), "centro_topo": pos})

    gancho = a.gancho or (f"Drª, eu fiz {a.procedimento_nome} e não vi diferença..." if a.procedimento_nome
                          else "Drª, eu já fiz harmonização e não vi diferença...")
    letreiro(gancho, 0.15, fim_gancho, punch)
    fim_resp = fim_gancho + 1.8
    letreiro(a.resposta or "Deixa comigo!", fim_gancho, fim_resp, punch)
    trecho(fim_gancho, fim_resp, punch, punch)

    # 2) uma região por vez: câmera vai até ela, marcações entram, dose é digitada, tudo some
    cam_ant, t = punch, apos(fim_resp - 0.1, fim_resp + 0.4, fim_resp)
    if t > fim_resp:
        trecho(fim_resp, t, punch, punch)
    for ar in areas:
        g = geometria_regiao(ar, P, lado, fx, u, frontal)
        texto = doses.get(ar)
        larg_txt = fonte("dose").getbbox(texto)[2] if texto else 0
        cam = camera_da(g, u, larg_txt)
        chegada = t + 0.8
        trecho(t, chegada, cam_ant, cam)
        reg = {"area": ar, "camera": cam, "chegada": r2(chegada),
               "preenchimentos": [[na_tela(q, cam) for q in pl] for pl in g["preenchimentos"]],
               "contornos": [dict(c, pontos=[na_tela(q, cam) for q in c["pontos"]]) for c in g["contornos"]],
               "vetores": [[na_tela(v[0], cam), na_tela(v[1], cam)] for v in g["vetores"]], "dose": None,
               "pontos": [na_tela(q, cam) for q in g.get("pontos", [])], "raio": round(botox.raio(u) * cam[2], 1)}
        fim_reg = chegada + 3.0
        if texto and g.get("texto_centro") is not None:  # Botox: a palavra na própria testa, sem seta
            cx, cy = na_tela(g["texto_centro"], cam)
            digitar = chegada + 1.0
            reg["dose"] = {"ponto": None, "tracejado": None, "texto": texto, "digitar_em": r2(digitar),
                           "texto_centro_topo": [cx, round(cy - FONTES["dose"][1] * 0.6, 1)]}
        elif texto and g["dose_ponto"] is not None:
            dp = np.array(na_tela(g["dose_ponto"], cam))
            d = np.array(g["dose_dir"], float)
            conn_fim = dp + d * 1.0 * u * cam[2]
            larg, alt = caixa_texto([texto], "dose")
            alvo = conn_fim + d * (alt / 2 + 16 if abs(d[1]) > 0.5 else larg / 2 + 16)
            fe = [(*na_tela(b[0], cam), *na_tela(b[1], cam)) for b in feicoes_base]
            linhas_pts = np.array([q for c in reg["contornos"] for x, y in zip(c["pontos"], c["pontos"][1:])
                                   for q in np.linspace(x, y, 6)] + [q for v in reg["vetores"] for q in v]).reshape(-1, 2)
            pos, caixa, *_ = posicionar(alvo, larg, alt, [], fe, linhas_pts, 360)
            bx = np.array([np.clip(dp[0], caixa[0], caixa[2]), np.clip(dp[1], caixa[1], caixa[3])])
            v = bx - dp
            n = np.linalg.norm(v)
            tracejado = [list(np.round(dp + v / n * 14, 1)), list(np.round(bx - v / n * 12, 1))] if n > 30 else None
            if any(sobrepoe(caixa, f) > 0 for f in fe):
                avisos.append(f"{ar}: o texto da dose encosta em olho, nariz, boca ou queixo; confira na prévia")
            digitar = chegada + 1.3
            reg["dose"] = {"ponto": [float(dp[0]), float(dp[1])], "tracejado": tracejado, "texto": texto,
                           "texto_centro_topo": pos, "digitar_em": r2(digitar)}
            fim_reg = max(fim_reg, digitar + len(texto) / 18.0 + 1.2)
        reg["fim"] = r2(fim_reg)
        trecho(chegada, fim_reg, cam, cam)
        regioes.append(reg)
        cam_ant = cam
        t2 = apos(fim_reg - 0.05, fim_reg + 0.35, fim_reg)
        if t2 > fim_reg:
            trecho(fim_reg, t2, cam, cam)
        t = t2

    # 3) volta ao rosto inteiro e revela o depois na batida
    trecho(t, t + 0.8, cam_ant, ident)
    t += 0.8
    rev = apos(t + 0.3, t + 1.0, t + 0.5)
    if volta and t + 0.3 <= volta <= t + 2.5:
        rev = volta
    trecho(t, rev, ident, ident)
    depois_vivo = info["depois"].get("tipo") == "video"
    if a.revelacao == "iris":
        seg.append({"tipo": "iris", "angulo": a0, "estado": "antes", "ini": r2(rev - 0.35), "fim": r2(rev + 0.35),
                    "camera": {"de": ident, "para": ident}, "centro": [float(rosto_c[0]), float(rosto_c[1])]})
        seg[-2]["fim"] = r2(rev - 0.35)
        t = rev + 0.35
    else:
        t = rev
    periodo = (estado.get("musica") or {}).get("periodo") or 1.2
    while periodo < 0.9:
        periodo *= 2
    while periodo > 1.6:
        periodo /= 2
    tipo_dep = "video" if depois_vivo else "foto"
    vdep = {"src0": -t} if depois_vivo else {}
    trecho(t, t + periodo, ident, ident, tipo_dep, "depois", **dict(vdep))
    t += periodo
    cam_ant = ident
    for reg in regioes:  # passeio pelo resultado: uma região por batida
        cx, cy, s = reg["camera"]
        alvo_cam = [cx, cy, round(max(1.1, s * 0.85), 3)]
        trecho(t, t + 0.5, cam_ant, alvo_cam, tipo_dep, "depois", **dict(vdep))
        trecho(t + 0.5, t + periodo, alvo_cam, alvo_cam, tipo_dep, "depois", **dict(vdep))
        cam_ant, t = alvo_cam, t + periodo
    trecho(t, t + 0.6, cam_ant, ident, tipo_dep, "depois", **dict(vdep))
    trecho(t + 0.6, t + 1.2, ident, ident, tipo_dep, "depois", **dict(vdep))
    t += 1.2

    # 4) antes | depois lado a lado, com o rosto completo dos dois
    seg.append({"tipo": "dividida", "angulo": a0, "ini": r2(t), "fim": r2(t + 2.6), "lados": lado_a_lado(estado, a0)})
    fim = t + 2.6

    return {"estilo": "mapa", "angulos": [a0], "lado_visivel": lado, "regioes": regioes, "letreiros": letreiros,
            "segmentos": seg, "eventos": {"fim": r2(fim), "saida": r2(fim), "revelacao": r2(rev)},
            "final": a.final, "pulso": round(periodo, 3), "revelacao": a.revelacao,
            "musica_embutida": bool(estado.get("musica")) and estado["musica"].get("origem") != "app",
            "avisos": avisos}


def quebrar_txt(frase, papel, larg_max):
    from render import quebrar
    return quebrar(frase, papel, larg_max)


def plano_teste(plano):
    """~8 s: gancho curto, a primeira região, a revelação e a tela dividida."""
    r0 = plano["regioes"][0]
    corte = r0["fim"]
    segs = [dict(s) for s in plano["segmentos"] if s["ini"] < corte and s["tipo"] not in ("dividida",)]
    segs[-1]["fim"] = corte
    dep = next((s for s in plano["segmentos"] if s.get("estado") == "depois" and s["tipo"] in ("foto", "video")), None)
    d = dict(dep, ini=corte, fim=round(corte + 1.5, 2), camera={"de": [W / 2, H / 2, 1.0], "para": [W / 2, H / 2, 1.0]})
    if d["tipo"] == "video":
        d["src_ini"] = 0.0
    div = dict(next(s for s in plano["segmentos"] if s["tipo"] == "dividida"), ini=round(corte + 1.5, 2), fim=round(corte + 3.0, 2))
    fim = round(corte + 3.0, 2)
    return dict(plano, regioes=[r0], segmentos=segs + [d, div], eventos={"fim": fim, "saida": fim},
                final=None, musica_embutida=False)
