"""Estilo "contorno" (~13–18 s): frase em caixa escura no alto ("Você não precisa de muito...") sobre o
antes, as áreas tratadas se desenhando uma a uma em branco tracejado e ficando na tela → corte seco na
batida para o depois com a resposta ("Você só precisa de ✨mim✨") → os outros ângulos, antes e depois,
em cortes secos sem texto. Só o @ da clínica no fim, se configurado.

Medido num quarto vídeo de referência (02/12/2026). Chamado pelo plano.py com --estilo contorno.
As linhas usam a mesma anatomia dos estilos mapa e rapido.
"""
import numpy as np

from comum import FONTES, H, W, fonte
from mapa import APELIDOS_MAPA, geometria_regiao, lado_frente

GANCHO_PADRAO = "Você não precisa de muito..."
RESPOSTA_PADRAO = "Você só precisa de ✨mim✨"
ESTRELA = "✨"
# de cima para baixo, como na referência (olheira, malar, nariz, lábios, queixo, mandíbula)
ORDEM = ["temporas", "olheira", "terco_medio", "nariz", "bigode_chines", "labios", "marionete", "queixo", "mandibula"]
CENTRAIS = {"queixo", "labios", "nariz"}  # uma vez só, mesmo de frente
CONTORNO_FECHADO = {"terco_medio", "queixo", "temporas"}  # o desenho é o contorno da área inteira
BRANCO = (255, 255, 255)


def linhas_area(area, P, lado, fx, u, frontal):
    """Linhas tracejadas brancas da área (sem setas), nos dois lados se o rosto está de frente."""
    lados = [(lado, fx)]
    if frontal and area not in CENTRAIS:
        lados.append(("L" if lado == "R" else "R", -fx))
    out = []
    p = lambda i: [float(P[i, 0]), float(P[i, 1])]
    for ld, f_ in lados:
        if area == "terco_medio":
            # triângulo da maçã, ao lado da olheira e não embaixo dela (como na referência):
            # osso abaixo do canto do olho, arco do zigoma rumo à orelha e o meio da bochecha
            if frontal:  # de frente o arco do zigoma some na borda do rosto: o triângulo fica na maçã
                topo_, tras, meio = (116, (123, 147), (50, 50)) if ld == "R" else (345, (352, 376), (280, 280))
            else:
                topo_, tras, meio = (116, (137, 177), (123, 147)) if ld == "R" else (345, (366, 401), (352, 376))
            tri = [p(topo_), list(np.add(np.multiply(p(tras[0]), 0.6), np.multiply(p(tras[1]), 0.4))),
                   list(np.divide(np.add(p(meio[0]), p(meio[1])), 2))]
            c = np.mean(tri, axis=0)
            tri = [c + (np.array(q) - c) * 1.3 for q in tri]  # um pouco maior que os pontos, como na referência
            desce = np.array(p(topo_)) + np.array([0.0, 0.12 * u]) - tri[0]  # o vértice de cima não encosta na olheira
            tri = [list(map(float, q + desce)) for q in tri]
            out.append({"pontos": tri, "fechado": True, "suave": False})
            continue
        if area == "queixo" and not frontal:
            # de perfil, a frente do queixo: de baixo do lábio até o fim do queixo, encontrando a mandíbula
            F = np.array([f_, 0.0])
            pts = [list(np.add(p(i), F * 0.12 * u)) for i in (18, 200, 199, 175)] + [p(152)]
            out.append({"pontos": pts, "fechado": False, "suave": True})
            continue
        g = geometria_regiao(area, P, ld, f_, u, False)  # sempre a linha do lado pedido
        if area == "queixo":  # de frente: só abaixo do lábio de baixo
            topo = P[17, 1] + 0.3 * u
            g["preenchimentos"] = [[(q[0], max(q[1], topo)) for q in pl] for pl in g["preenchimentos"]]
        if area in CONTORNO_FECHADO and g["preenchimentos"]:
            out += [{"pontos": [list(map(float, q)) for q in pl], "fechado": True, "suave": False} for pl in g["preenchimentos"]]
        else:
            out += [{"pontos": [list(map(float, q)) for q in c["pontos"]], "fechado": c.get("fechado", False),
                     "suave": True} for c in g["contornos"]]
    for it in out:
        it.update(cor=BRANCO, larg=6.0, traco=24.0, vao=13.0, redondo=True)
    return out


def medir(linha, f, tam):
    partes = linha.split(ESTRELA)
    return sum(f.getlength(p) for p in partes) + 0.95 * tam * (len(partes) - 1)


def quebrar_legenda(texto, larg_max):
    f, tam = fonte("legenda"), FONTES["legenda"][1]
    linhas, atual = [], ""
    for p in texto.upper().split():
        teste = (atual + " " + p).strip()
        if medir(teste, f, tam) <= larg_max or not atual:
            atual = teste
        else:
            linhas.append(atual)
            atual = p
    return linhas + ([atual] if atual else [])


def topo_legenda(P, u, n_linhas):
    """A caixa fica no alto (~15% da altura), acima das sobrancelhas; nunca dentro da faixa do topo do Reels."""
    alt = FONTES["legenda"][1] * (1.22 * n_linhas + 0.56)
    topo = H * 0.145
    if P is not None:
        sobrancelha = min(P[105, 1], P[334, 1])
        topo = min(topo, sobrancelha - 0.6 * u - alt)
    return round(float(max(H * 0.095, topo)), 1)


def montar(estado, a, cfg):
    from plano import encaixe
    angs = estado["ordem_angulos"]
    A = angs[0]  # perfil ¾ > frente > lado
    PA = estado["angulos"][A]["pontos_antes"]
    if PA is None:
        raise SystemExit(f"Sem pontos do rosto em {A}: o estilo contorno precisa deles.")
    PA = np.array(PA)
    PD = estado["angulos"][A]["pontos_depois"]
    PD = np.array(PD) if PD is not None else PA
    lado, fx, frontal, u = lado_frente(PA)
    snap, apos, volta = encaixe(estado)
    r2 = lambda x: round(float(x), 2)
    ident = [W / 2, H / 2, 1.0]
    areas = [APELIDOS_MAPA.get(x.strip().lower(), x.strip().lower().replace(" ", "_")) for x in a.areas.split(",") if x.strip()]
    if not areas:
        raise SystemExit("Informe ao menos uma área.")
    areas = sorted(dict.fromkeys(areas), key=lambda x: ORDEM.index(x) if x in ORDEM else len(ORDEM))
    avisos = []
    if len(areas) > 7:
        avisos.append("mais de 7 áreas deixam o rosto riscado demais; foram usadas as 7 primeiras de cima para baixo")
        areas = areas[:7]

    seg, marcas = [], []

    def trecho(ang, est, ini, fim):
        info = estado["angulos"][ang][est]
        if info.get("tipo") == "video":  # depois em vídeo toca ao vivo (como na referência)
            seg.append({"tipo": "video", "angulo": ang, "estado": est, "ini": r2(ini), "fim": r2(fim),
                        "camera": {"de": ident, "para": ident}, "src0": r2(-ini)})
        else:
            seg.append({"tipo": "foto", "angulo": ang, "estado": est, "ini": r2(ini), "fim": r2(fim),
                        "camera": {"de": ident, "para": ident, "curva": "linear"}})

    # 1) antes com as linhas entrando uma a uma (0,45 s cada) e ficando
    t = 0.3
    for ar in areas:
        marcas.append({"ini": r2(t), "itens": linhas_area(ar, PA, lado, fx, u, frontal), "area": ar, "crescer": 0.45})
        t = apos(t + 0.45, t + 0.95, t + 0.6)
    ultima = marcas[-1]["ini"] + 0.45
    corte = apos(ultima + 1.3, ultima + 2.0, ultima + 1.5)
    for m in marcas:
        m["fim"] = r2(corte)
    # o antes de vídeo fica parado no quadro do rosto (as linhas precisam do rosto quieto)
    seg.append({"tipo": "foto", "angulo": A, "estado": "antes", "ini": 0.0, "fim": r2(corte),
                "camera": {"de": ident, "para": ident, "curva": "linear"}})

    # 2) corte seco para o depois com a resposta
    fim_dep = apos(corte + 3.3, corte + 4.2, corte + 3.8)
    trecho(A, "depois", corte, fim_dep)
    t = fim_dep

    # 3) os outros ângulos: antes e depois em cortes secos na batida, sem texto
    for ang in angs[1:3]:
        f_ant = apos(t + 1.7, t + 2.3, t + 1.9)
        trecho(ang, "antes", t, f_ant)
        f_dep = apos(f_ant + 2.0, f_ant + 2.6, f_ant + 2.2)
        trecho(ang, "depois", f_ant, f_dep)
        t = f_dep
    fim = t

    gancho = (a.gancho or GANCHO_PADRAO).strip()
    resposta = (a.resposta or RESPOSTA_PADRAO).strip()
    letreiros = []
    for texto, ini, fim_l, P in ((gancho, 0.0, corte, PA), (resposta, corte, fim_dep, PD)):
        linhas = quebrar_legenda(texto, W * 0.80)
        letreiros.append({"linhas": linhas, "papel": "legenda", "caixa": True, "fade": 0.0, "ini": r2(ini),
                          "fim": r2(fim_l), "centro_topo": [W / 2, topo_legenda(P, u, len(linhas))]})
    if len(letreiros[0]["linhas"]) > 2 or len(letreiros[1]["linhas"]) > 2:
        avisos.append("frase longa: passou de 2 linhas na caixa; encurte o --gancho ou a --resposta")

    return {"estilo": "contorno", "angulos": angs[:3], "marcas": marcas, "letreiros": letreiros, "segmentos": seg,
            "eventos": {"fim": r2(fim), "saida": r2(fim), "corte": r2(corte)}, "final": a.final,
            "musica_embutida": bool(estado.get("musica")) and estado["musica"].get("origem") != "app",
            "avisos": avisos, "areas": areas}
