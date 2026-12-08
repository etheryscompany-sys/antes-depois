"""Estilo "cartao" (~30–35 s): o vídeo inteiro dentro de um cartão de vidro arredondado sobre fundo
preto com grade. ANTES (título grande que entra desfocado) → faixa de luz varrendo o cartão → anel
tracejado em volta do rosto → rótulos pequenos com linha pontilhada ("Olheiras profundas") → outro
ângulo → clarão → cartão do procedimento (foto do dia, opcional) → clarão → DEPOIS com os rótulos do
resultado → clarão azul → antes em cima e depois embaixo num cartão menor → clarão → chamada final
("Agende sua avaliação", "detalhes na bio") e o @ ou o logo da clínica.

Medido num quinto vídeo de referência (02/12/2026, 39,7 s, só música). Chamado pelo plano.py com
--estilo cartao. Tudo é desenhado no espaço do quadro 1080x1920 e o render encolhe para o cartão.
"""
import math

import numpy as np

import botox
from comum import FONTES, H, W, fonte
from mapa import APELIDOS_MAPA, INFRA, LABIOS, MALAR, PALPEBRA, TEMPORA, geometria_regiao, lado_frente
from plano import LADO
from plano import FEICOES, OVAL

# rótulo do antes (o problema) e do depois (o que se vê), por área; troque com --rotulos
ROTULOS = {
    "botox": (botox.TEXTO, botox.TEXTO),
    "olheira": ("Olheiras profundas", "Olhar descansado"),
    "terco_medio": ("Rosto com queda", "Rosto sustentado"),
    "mandibula": ("Rosto sem contorno", "Contorno definido"),
    "queixo": ("Queixo sem projeção", "Queixo projetado"),
    "labios": ("Lábios desidratados", "Lábios hidratados"),
    "bigode_chines": ("Bigode chinês marcado", "Bigode chinês suavizado"),
    "marionete": ("Linhas de marionete", "Linhas suavizadas"),
    "temporas": ("Têmporas fundas", "Têmporas preenchidas"),
    "nariz": ("Nariz sem harmonia", "Nariz harmonizado"),
}
CONTORNADAS = {"olheira", "labios", "queixo"}  # nessas a área ganha uma cápsula pontilhada em volta (como na referência)
CHAMADA_PADRAO = "Agende sua avaliação"
APOIO_CHAMADA = "detalhes na bio"
QUENTE, AZUL = (255, 238, 218), (205, 226, 255)
TITULO_Y = 0.75  # centro do ANTES/DEPOIS, em fração da altura do quadro


def cartao():
    """Retângulo do cartão na tela (mesma proporção do quadro, ~65% da largura)."""
    w = int(round(W * 0.655))
    h = int(round(w * H / W))
    return {"x0": (W - w) // 2, "y0": (H - h) // 2 - 10, "w": w, "h": h, "raio": int(round(w * 0.19))}


def ler_rotulos(texto):
    """--rotulos "olheira=Olhar cansado|Olhar descansado; queixo=...|..." """
    out = {}
    for parte in (texto or "").split(";"):
        if "=" not in parte:
            continue
        k, v = parte.split("=", 1)
        k = APELIDOS_MAPA.get(k.strip().lower(), k.strip().lower().replace(" ", "_"))
        antes, _, depois = v.partition("|")
        out[k] = (antes.strip(), depois.strip())
    return out


def capsula(x0, y0, x1, y1, n=90):
    """Contorno pontilhado de cápsula (retângulo de pontas redondas) em volta da área."""
    r = min(x1 - x0, y1 - y0) / 2
    pts = []
    for k in np.linspace(0, 1, n, endpoint=False):
        per = 2 * (x1 - x0 - 2 * r) + 2 * math.pi * r
        s = k * per
        a1 = x1 - x0 - 2 * r
        if s < a1:
            pts.append((x0 + r + s, y0))
        elif s < a1 + math.pi * r:
            q = (s - a1) / r - math.pi / 2
            pts.append((x1 - r + r * math.cos(q), y0 + r + r * math.sin(q)))
        elif s < 2 * a1 + math.pi * r:
            pts.append((x1 - r - (s - a1 - math.pi * r), y1))
        else:
            q = (s - 2 * a1 - math.pi * r) / r + math.pi / 2
            pts.append((x0 + r + r * math.cos(q), y0 + r + r * math.sin(q)))
    return [[round(float(x), 1), round(float(y), 1)] for x, y in pts]


def regiao_contorno(ar, P, lado, u):
    """Caixa da área para a cápsula: sob o olho, a boca ou o queixo."""
    if ar == "olheira":
        pts = np.array([P[i, :2] for i in PALPEBRA[lado]] + [P[i, :2] + [0, 0.35 * u] for i in INFRA[lado]])
        (x0, y0), (x1, y1) = pts.min(0) - [0.15 * u, 0.0], pts.max(0) + [0.15 * u, 0.12 * u]
    elif ar == "labios":
        pts = np.array([P[i, :2] for i in LABIOS])
        (x0, y0), (x1, y1) = pts.min(0) - 0.18 * u, pts.max(0) + 0.18 * u
    else:  # queixo: só abaixo do lábio de baixo
        pts = np.array([P[i, :2] for i in (18, 200, 199, 175, 152, 148, 377, 176, 400)])
        (x0, y0), (x1, y1) = pts.min(0) - 0.15 * u, pts.max(0) + 0.12 * u
        y0 = max(y0, P[17, 1] + 0.2 * u)
    return capsula(float(x0), float(y0), float(x1), float(y1))


SOBRANCELHAS = [[70, 63, 105, 66, 107, 46, 53, 52, 65, 55], [300, 293, 334, 296, 336, 276, 283, 282, 295, 285]]


def ponto_da_area(ar, P, lado, u, g, c):
    """Para onde a seta aponta: o meio de cada região (cada rótulo na sua área, sem dois no mesmo lugar)."""
    L = LADO[lado]
    p = lambda i: P[i, :2].astype(float)
    if ar == "terco_medio":
        return np.mean([p(i) for i in MALAR[lado]], axis=0) + [0, 0.25 * u]  # meio da maçã
    if ar == "mandibula":
        return p(L["jaw"][3])  # meio do osso, entre o ângulo e o queixo
    if ar == "bigode_chines":
        return (p(L["ala"]) + p(L["mouth"])) / 2
    if ar == "marionete":
        return p(L["mouth"]) + [0, 0.6 * u]
    if ar == "temporas":
        return np.mean([p(i) for i in TEMPORA[lado]], axis=0)
    if ar == "nariz":
        return p(5)
    return np.array(g["dose_ponto"] if g["dose_ponto"] is not None else c, float)


def sobrepoe(a, b):
    """Área da interseção de duas caixas (x0, y0, x1, y1)."""
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def escolher_lugar(destino, larg, alt, lado_pref, proibidas, ocupadas, meio_x):
    """Lugar do texto do rótulo. Testa a ponta da linha em todas as direções em volta da área (a
    200–400 px) e encosta a caixa do texto nela: do lado, se a linha chega mais na horizontal, ou em
    cima/embaixo. Pune: cobrir olhos, sobrancelhas, nariz, boca, queixo, cápsulas e outros rótulos;
    ficar colado em outro rótulo; a linha passar por cima de uma feição ou cruzar o meio do rosto.
    Prefere linha longa, quase horizontal e para fora do rosto. Devolve (centro_topo, caixa)."""
    melhor = None
    d0 = np.array([float(destino[0]), float(destino[1])])
    for D in (200, 260, 320, 400):
        for ang in range(0, 360, 15):
            a = math.radians(ang)
            v = np.array([math.cos(a), -math.sin(a)])
            E = d0 + v * D  # onde a linha encosta no texto
            if abs(v[0]) >= 0.5:  # texto ao lado
                cx = E[0] + math.copysign(larg / 2 + 10, v[0])
                cy = E[1]
            else:  # texto em cima ou embaixo
                cx = E[0]
                cy = E[1] + math.copysign(alt / 2 + 6, v[1])
            b = (cx - larg / 2 - 10, cy - alt / 2 - 6, cx + larg / 2 + 10, cy + alt / 2 + 6)
            if b[0] < W * 0.08 or b[2] > W * 0.92 or b[1] < H * 0.08 or b[3] > H * 0.67:
                continue  # dentro do cartão e longe do ANTES/DEPOIS
            area = (b[2] - b[0]) * (b[3] - b[1])
            custo = 6000 * sum(sobrepoe(b, f) for f in proibidas) / area
            custo += 6000 * sum(sobrepoe(b, o) for o in ocupadas) / area
            folga = (b[0] - 50, b[1] - 40, b[2] + 50, b[3] + 40)  # respiro entre rótulos
            custo += 4000 * sum(sobrepoe(folga, o) for o in ocupadas[1:]) / area
            if meio_x is not None and (E[0] - meio_x) * (d0[0] - meio_x) < 0:
                custo += 5000  # de frente, a linha nunca atravessa o rosto
            for k in np.linspace(0.12, 0.88, 9):  # a linha não passa por cima de olho, nariz, boca
                q = E + (d0 - E) * k
                custo += 300 * sum(1 for f in proibidas if f[0] <= q[0] <= f[2] and f[1] <= q[1] <= f[3])
            vert = abs(math.sin(a))
            custo += abs(D - 300) * 1.2 + vert * 220 + (0 if v[0] * lado_pref > 0 else 500) + (120 if v[1] > 0.3 else 0)
            if melhor is None or custo < melhor[0]:
                melhor = (custo, cx, cy, b)
    if melhor is None:
        cx, cy = float(np.clip(d0[0], W * 0.1 + larg / 2, W * 0.9 - larg / 2)), d0[1] - 200
        return [round(cx, 1), round(cy - alt / 2, 1)], (cx - larg / 2, cy - alt / 2, cx + larg / 2, cy + alt / 2)
    _, cx, cy, b = melhor
    return [round(float(cx), 1), round(float(cy - alt / 2), 1)], b


def curva_s(a, b, n=28):
    """Linha pontilhada em S do ponto do rosto até o texto (como na referência)."""
    a, b = np.array(a, float), np.array(b, float)
    d = b - a
    c1 = a + np.array([d[0] * 0.15, d[1] * 0.85])
    c2 = b - np.array([d[0] * 0.75, -d[1] * 0.1])
    t = np.linspace(0, 1, n)[:, None]
    pts = (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * c1 + 3 * (1 - t) * t ** 2 * c2 + t ** 3 * b
    return [[round(float(x), 1), round(float(y), 1)] for x, y in pts]


def montar(estado, a, cfg):
    from plano import encaixe
    angs = estado["ordem_angulos"][:2]  # dois ângulos (perfil ¾ e frente), como na referência
    for ang in angs:
        if estado["angulos"][ang]["pontos_antes"] is None:
            raise SystemExit(f"Sem pontos do rosto em {ang}: o estilo cartao precisa deles.")
    snap, apos, volta = encaixe(estado)
    r2 = lambda x: round(float(x), 2)
    ident = [W / 2, H / 2, 1.0]
    areas = [APELIDOS_MAPA.get(x.strip().lower(), x.strip().lower().replace(" ", "_")) for x in a.areas.split(",") if x.strip()]
    areas = sorted(botox.juntar(areas), key=lambda x: x != botox.AREA)  # o Botox reserva a testa primeiro
    if not areas:
        raise SystemExit("Informe ao menos uma área.")
    desconhecidas = [x for x in areas if x not in ROTULOS]
    if desconhecidas:
        raise SystemExit(f"área desconhecida no estilo cartao: {', '.join(desconhecidas)}. Conhecidas: {', '.join(ROTULOS)}")
    textos = dict(ROTULOS, **ler_rotulos(getattr(a, "rotulos", None)))
    avisos = []
    # até 3 rótulos por ângulo: metade das áreas em cada um, na ordem informada
    if len(angs) == 1:
        por_ang = [areas[:4]]
        if len(areas) > 4:
            avisos.append("com um ângulo só cabem 4 rótulos; mande a foto de frente para mostrar o resto")
    else:
        meio = -(-len(areas) // 2)
        por_ang = [areas[:meio][:3], areas[meio:][:3]]
        if len(areas) > 6:
            avisos.append("mais de 6 áreas: foram usadas as 6 primeiras (3 por ângulo)")
        if not por_ang[1]:
            por_ang[1] = []

    seg, brilhos, varreduras, aneis, rotulos, titulos = [], [], [], [], [], []
    caixa_titulo = (W * 0.12, H * TITULO_Y - FONTES["cartao_titulo"][1] * 0.75, W * 0.88, H * TITULO_Y + FONTES["cartao_titulo"][1] * 0.75)
    f_rot = fonte("rotulo")
    alt_rot = FONTES["rotulo"][1] * 1.2

    def bloco(ang, est, ini, ars, indice):
        """Um ângulo parado: varredura de luz, anel tracejado e os rótulos um a um."""
        P = np.array(estado["angulos"][ang]["pontos_depois" if est == "depois" else "pontos_antes"]
                     or estado["angulos"][ang]["pontos_antes"])
        lado, fx, frontal, u = lado_frente(P)
        info = estado["angulos"][ang][est]
        vivo = info.get("tipo") == "video"
        # com vídeo, a paciente se mexe um pouco mais antes da luz passar (como na referência)
        sw = apos(ini + 1.1, ini + 1.6, ini + 1.2) if vivo else apos(ini + 0.5, ini + 0.95, ini + 0.6)
        varreduras.append({"ini": r2(sw), "fim": r2(sw + 0.4), "brilho_borda": 0.22})
        ov = P[OVAL, :2]
        c = ov.mean(0)
        # o anel abraça a cabeça e cabe inteiro no cartão (na referência ocupa ~85% da largura)
        rx = float(min(W * 0.41, (ov[:, 0].max() - ov[:, 0].min()) / 2 * (1.35 if frontal else 1.5)))
        ry = float(min(H * 0.27, rx * 1.3, (ov[:, 1].max() - ov[:, 1].min()) / 2 * 1.3))
        c = np.array([np.clip(c[0], W * 0.5 - (W * 0.46 - rx), W * 0.5 + (W * 0.46 - rx)), c[1]])
        anel = {"ini": r2(sw + 0.45), "centro": [round(float(c[0]), 1), round(float(c[1] - 0.04 * ry), 1)],
                "raios": [round(rx, 1), round(ry, 1)], "a0": 200.0 if indice % 2 == 0 else -20.0}
        feic = [(*(P[idx, :2].min(0) - 0.15 * u), *(P[idx, :2].max(0) + 0.15 * u)) for idx in FEICOES]
        ocupadas, pontos_linhas = [caixa_titulo], []
        proibidas = feic + [(*(P[idx, :2].min(0) - 0.12 * u), *(P[idx, :2].max(0) + 0.12 * u)) for idx in SOBRANCELHAS]
        # as cápsulas de todas as áreas deste ângulo, para nenhum texto cair dentro delas
        capsulas = []
        for ar_ in ars:
            if ar_ in CONTORNADAS:
                cp_ = np.array(regiao_contorno(ar_, P, lado, u))
                capsulas.append((*cp_.min(0), *cp_.max(0)))
        t = sw + 0.95
        for ar in ars:
            if ar == botox.AREA:  # a palavra na própria testa, sem linha
                linhas = [textos[ar][1 if est == "depois" else 0]]
                cx, cy = (float(v) for v in botox.centro_texto(P) + 0.2 * (P[10, :2] - P[9, :2]))
                larg = f_rot.getlength(linhas[0])
                ocupadas.append((cx - larg / 2 - 10, cy - alt_rot / 2 - 6, cx + larg / 2 + 10, cy + alt_rot / 2 + 6))
                rotulos.append({"ini": r2(t), "texto_em": r2(t + 0.3), "area": ar, "linhas": linhas, "ancora": [round(cx, 1), round(cy, 1)],
                                "contorno": None, "caminho": [], "texto_centro_topo": [round(cx, 1), round(cy - alt_rot / 2, 1)],
                                "alinhar": "centro"})
                t = apos(t + 0.75, t + 1.15, t + 0.85)
                continue
            g = geometria_regiao(ar, P, lado, fx, u, frontal)
            ancora = ponto_da_area(ar, P, lado, u, g, c)
            texto = textos[ar][1 if est == "depois" else 0]
            linhas = quebrar_titulo(texto, "rotulo", W * 0.27, espaco=0.0)  # até 2 linhas curtas, como na referência
            larg = max(f_rot.getlength(l) for l in linhas)
            alt = alt_rot * len(linhas)
            contorno = regiao_contorno(ar, P, lado, u) if ar in CONTORNADAS else None
            # o texto vai para trás da cabeça (perfil) ou para fora do rosto (frente)
            lado_pref = (-fx if not frontal else (1.0 if ancora[0] >= P[1, 0] else -1.0))
            alvo_seta = np.array(contorno).mean(0) if contorno else ancora
            centro_topo, b = escolher_lugar(alvo_seta, larg, alt, lado_pref, proibidas + capsulas, ocupadas,
                                            float(P[1, 0]) if frontal else None)
            dist = float(np.hypot(*(np.array([(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]) - ancora)))
            ocupadas.append(b)
            meio_txt = np.array([(b[0] + b[2]) / 2, (b[1] + b[3]) / 2])
            if contorno:  # a seta chega na borda da cápsula mais perto do texto
                cp = np.array(contorno)
                destino = cp[int(np.argmin(np.linalg.norm(cp - meio_txt, axis=1)))]
                capsulas.append((*cp.min(0), *cp.max(0)))
            else:
                destino = ancora
            # a linha sai do lado da caixa do texto que olha para a área
            if destino[0] < b[0] or destino[0] > b[2]:
                saida = [b[0] - 10 if destino[0] < b[0] else b[2] + 10, (b[1] + b[3]) / 2]
            else:
                saida = [float(np.clip(destino[0], b[0] + 12, b[2] - 12)), b[3] + 6 if destino[1] > b[3] else b[1] - 6]
            vet = np.array(destino) - np.array(saida)
            chega = np.array(destino) - vet / max(np.linalg.norm(vet), 1) * 12  # a ponta da seta encosta na borda
            caminho = curva_s(saida, chega)
            pontos_linhas += caminho + (contorno or [])
            rotulos.append({"ini": r2(t), "texto_em": r2(t + 0.75), "area": ar, "linhas": linhas,
                            "ancora": [round(float(ancora[0]), 1), round(float(ancora[1]), 1)], "contorno": contorno,
                            "caminho": caminho, "texto_centro_topo": centro_topo, "alinhar": "centro"})
            if dist > 620:
                avisos.append(f"{ar} ({ang}): o rótulo ficou longe do ponto; confira na prévia")
            t = apos(t + 0.75, t + 1.15, t + 0.85)
        fim = apos(t + 1.5, t + 2.1, t + 1.7) if ars else sw + 2.6
        anel["fim"] = r2(fim - 0.05)
        aneis.append(anel)
        for rr in rotulos:
            if rr.get("fim") is None:
                rr["fim"] = r2(fim - 0.05)
        congela = anel["ini"]
        if vivo:
            # o vídeo toca e termina exatamente no quadro em que o rosto foi medido; fica parado
            # só enquanto o anel e os rótulos estão na tela (os desenhos precisam do rosto quieto)
            fim_src = info["quadro_usado"] / info["fps"]
            seg.append({"tipo": "video", "angulo": ang, "estado": est, "ini": r2(ini), "fim": r2(congela),
                        "camera": {"de": ident, "para": ident}, "src_ini": round(fim_src - (congela - ini), 3),
                        "src_fim": round(fim_src, 3)})
            seg.append({"tipo": "foto", "angulo": ang, "estado": est, "ini": r2(congela), "fim": r2(fim),
                        "camera": {"de": ident, "para": ident, "curva": "linear"}, "aproxima": [1.0, 1.035]})
        else:
            seg.append({"tipo": "foto", "angulo": ang, "estado": est, "ini": r2(ini), "fim": r2(fim),
                        "camera": {"de": ident, "para": ident, "curva": "linear"}, "aproxima": [1.0, 1.045]})
        return fim

    def secao(est, ini):
        t = ini
        for i, ang in enumerate(angs):
            # troca de ângulo: corte seco na batida (a fusão de duas fotos diferentes deixava um
            # rosto fantasma); com vídeo, o próprio movimento da paciente faz a passagem
            t = bloco(ang, est, t, por_ang[i], len(aneis))
        return t

    def clarao(t, cor, dur=0.9):
        """Sobe em ~0,25 s até o pico (o corte fica escondido ali) e some devagar, como luz de filme."""
        brilhos.append({"ini": r2(t - dur * 0.3), "pico": r2(t), "fim": r2(t + dur * 0.95), "cor": list(cor),
                        "semente": len(brilhos)})

    # 1) antes
    titulos.append({"linhas": ["ANTES"], "papel": "cartao_titulo", "ini": 0.0, "centro_y": round(H * TITULO_Y, 1), "entra": 0.5})
    t = secao("antes", 0.0)
    titulos[-1]["fim"] = r2(t + 0.45)
    corte = t + 0.45  # o corte fica escondido no pico do clarão
    clarao(corte, QUENTE)

    # 2) cartão do procedimento (foto do dia, se houver; senão só o nome, sobre o depois desfocado)
    nome = (a.procedimento_nome or "").strip()
    if estado.get("durante") or nome:
        fim_p = apos(corte + 2.8, corte + 3.4, corte + 3.0)
        z = lambda k: [W / 2, H / 2, round(1.0 + 0.06 * k, 4)]
        if estado.get("durante"):
            seg.append({"tipo": "foto", "angulo": "durante", "estado": "durante", "ini": r2(corte), "fim": r2(fim_p),
                        "camera": {"de": z(0), "para": z(1), "curva": "linear"}})
        else:
            seg.append({"tipo": "cartao_fundo", "angulo": angs[0], "estado": "depois", "ini": r2(corte), "fim": r2(fim_p),
                        "tinta": list(QUENTE)})
        if nome:
            linhas = quebrar_titulo(nome.upper(), "cartao_nome", W * 0.84)
            fem = nome.split()[0].lower().endswith("a")
            apoio = (a.resposta or ("Aplicada!" if fem else "Aplicado!")).upper()
            titulos.append({"linhas": linhas, "papel": "cartao_nome", "ini": r2(corte + 0.2), "fim": r2(fim_p + 0.4),
                            "centro_y": round(H * 0.16 + FONTES["cartao_nome"][1] * 0.6 * len(linhas), 1), "entra": 0.5,
                            "cor": [236, 200, 182]})
            titulos.append({"linhas": [apoio], "papel": "cartao_apoio", "ini": r2(corte + 0.7), "fim": r2(fim_p + 0.4),
                            "centro_y": round(H * 0.76, 1), "entra": 0.5})
        corte = fim_p + 0.4
        clarao(corte, QUENTE)

    # 3) depois
    titulos.append({"linhas": ["DEPOIS"], "papel": "cartao_titulo", "ini": r2(corte), "centro_y": round(H * TITULO_Y, 1), "entra": 0.5})
    t = secao("depois", corte)
    titulos[-1]["fim"] = r2(t + 0.5)
    corte = t + 0.5
    clarao(corte, AZUL, 1.0)

    # 4) antes em cima e depois embaixo, num cartão menor
    ang_div = "frente" if "frente" in angs else angs[0]
    P = np.array(estado["angulos"][ang_div]["pontos_antes"])
    ov = P[OVAL, :2]
    alt_rosto = float(ov[:, 1].max() - ov[:, 1].min()) * 1.35
    zd = round(min(1.0, (H / 2) * 0.95 / max(alt_rosto, 1)), 3)  # o rosto enche cada metade
    fim_d = apos(corte + 2.8, corte + 3.4, corte + 3.0)
    seg.append({"tipo": "cartao_div", "angulo": ang_div, "rosto": [W / 2, round(float(ov[:, 1].mean()), 1), zd],
                "ini": r2(corte), "fim": r2(fim_d), "zoom": [1.0, 1.04], "entra": 0.8})
    corte = fim_d + 0.45
    clarao(corte, AZUL)

    # 5) chamada final e o @ (ou o logo)
    chamada = (getattr(a, "chamada", None) or CHAMADA_PADRAO).strip()
    fim = corte + 4.6
    seg[-1]["fim"] = r2(corte)
    seg.append({"tipo": "cartao_fundo", "angulo": angs[0], "estado": "depois", "ini": r2(corte), "fim": r2(fim), "tinta": list(AZUL)})
    titulos.append({"linhas": quebrar_titulo(chamada.upper(), "cartao_nome", W * 0.8), "papel": "cartao_nome", "ini": r2(corte + 0.25),
                    "fim": r2(corte + 2.6), "centro_y": round(H * 0.44, 1), "entra": 0.6})
    titulos.append({"linhas": [APOIO_CHAMADA], "papel": "rotulo", "ini": r2(corte + 0.9), "fim": r2(corte + 2.6),
                    "centro_y": round(H * 0.56, 1), "entra": 0.45, "entrada": "sobe"})
    logo = estado.get("logo")
    if a.final or logo:
        titulos.append({"linhas": [a.final] if a.final else [], "logo": logo, "papel": "final" if logo else "cartao_apoio",
                        "ini": r2(corte + 2.75), "fim": r2(fim + 1), "centro_y": round(H * 0.5, 1), "entra": 0.65,
                        "entrada": "zoom"})

    # o pico de cada clarão troca o trecho: o trecho anterior termina e o seguinte começa ali
    seg.sort(key=lambda s: s["ini"])
    for s0, s1 in zip(seg, seg[1:]):
        s0["fim"] = s1["ini"]
    seg[-1]["fim"] = r2(fim)
    return {"estilo": "cartao", "cartao": cartao(), "angulos": angs, "segmentos": seg, "brilhos": brilhos,
            "varreduras": varreduras, "aneis": aneis, "rotulos": rotulos, "titulos": titulos,
            "lateral": a.final, "eventos": {"fim": r2(fim), "saida": r2(fim)}, "final": None,
            "musica_embutida": bool(estado.get("musica")) and estado["musica"].get("origem") != "app",
            "avisos": avisos, "areas": areas, "com_procedimento": bool(estado.get("durante"))}


def quebrar_titulo(texto, papel, larg_max, espaco=0.06):
    f = fonte(papel)
    esp = FONTES[papel][1] * espaco  # o render desenha os títulos com espaçamento entre letras
    medir = lambda s: f.getlength(s) + esp * max(len(s) - 1, 0)
    linhas, atual = [], ""
    for p in texto.split():
        teste = (atual + " " + p).strip()
        if medir(teste) <= larg_max or not atual:
            atual = teste
        else:
            linhas.append(atual)
            atual = p
    return linhas + ([atual] if atual else [])
