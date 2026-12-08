"""Estilo "rapido" (vídeo relâmpago, ~10 s, sem texto): capa com o depois marcado (3 quadros) →
antes de frente com uma marcação tracejada por batida → setas que crescem → mergulho no preto →
foto do dia do procedimento (opcional) → fusão para o depois com o contorno marcado → clarão →
tela dividida em cima (depois) e embaixo (antes) com zoom lento. Só o @ da clínica no fim, se configurado.

Chamado pelo plano.py com --estilo rapido. As marcações usam a mesma anatomia do estilo mapa,
como contorno tracejado (não mais triângulos e retângulos genéricos: correção da referência).
"""
import numpy as np

import botox
from comum import H, W
from mapa import APELIDOS_MAPA, geometria_regiao, lado_frente
from plano import OVAL, encaixe

VERMELHO = (235, 60, 50)
CENTRAIS = {"queixo", "labios", "nariz"}  # uma vez só, mesmo de frente


def itens_area(area, P, lado, fx, u, frontal):
    """Contornos tracejados (vermelho) e vetores (branco) da área, nos dois lados se o rosto está de frente."""
    if area == botox.AREA:
        return botox.itens(P, u, VERMELHO), []
    lados = [(lado, fx)]
    if frontal and area not in CENTRAIS and area != "olheira":
        lados.append(("L" if lado == "R" else "R", -fx))
    contornos, vetores = [], []
    for ld, f_ in lados:
        g = geometria_regiao(area, P, ld, f_, u, frontal)
        if area == "queixo":  # só abaixo do lábio de baixo: o contorno não pode cobrir a boca
            topo = P[17, 1] + 0.3 * u
            g["preenchimentos"] = [[(q[0], max(q[1], topo)) for q in pl] for pl in g["preenchimentos"]]
        if g["preenchimentos"]:
            contornos += [{"pontos": [list(map(float, q)) for q in pl], "fechado": True, "suave": False,
                           "cor": VERMELHO, "larg": 4.5} for pl in g["preenchimentos"]]
        else:
            contornos += [{"pontos": [list(map(float, q)) for q in c["pontos"]], "fechado": c.get("fechado", False),
                           "cor": VERMELHO, "larg": 4.5} for c in g["contornos"]]
        vetores += [{"pontos": [list(map(float, v[0])), list(map(float, v[1]))], "suave": False, "seta": True,
                     "cor": (255, 255, 255), "larg": 4.0} for v in g["vetores"]]
    return contornos, vetores


def contorno_branco(areas, P, u):
    """Contorno do depois (capa e cena do resultado): a mandíbula, se tratada; senão a primeira área."""
    lado, fx, frontal, _ = lado_frente(P)
    com_linha = [x for x in areas if x != botox.AREA]
    if not com_linha:
        return botox.itens(P, u)
    area = "mandibula" if "mandibula" in areas else com_linha[0]
    g = geometria_regiao(area, P, lado, fx, u, frontal)
    linhas = g["contornos"] or [{"pontos": pl, "fechado": True} for pl in g["preenchimentos"]]
    out = []
    for c in linhas:
        pts = [list(map(float, q)) for q in c["pontos"]]
        dest = [pts[0], pts[len(pts) // 2], pts[-1]]
        out.append({"pontos": pts, "fechado": c.get("fechado", False), "cor": (255, 255, 255), "larg": 4.0,
                    "destaques": dest})
    return out


def montar(estado, a, cfg):
    angs = estado["ordem_angulos"]
    A = "frente" if "frente" in angs else angs[0]           # onde as marcações aparecem
    B = "perfil" if "perfil" in angs else A                 # depois de ¾ (capa e resultado)
    C = B                                                   # tela dividida
    PA = estado["angulos"][A]["pontos_antes"]
    PB = estado["angulos"][B]["pontos_depois"] or estado["angulos"][B]["pontos_antes"]
    if PA is None:
        raise SystemExit(f"Sem pontos do rosto em {A}: o estilo rapido precisa deles.")
    PA, PB = np.array(PA), np.array(PB)
    lado, fx, frontal, u = lado_frente(PA)
    uB = np.linalg.norm(PB[10, :2] - PB[152, :2]) * 0.1
    snap, apos, volta = encaixe(estado)
    r2 = lambda x: round(float(x), 2)
    ident = [W / 2, H / 2, 1.0]
    areas = [APELIDOS_MAPA.get(x.strip().lower(), x.strip().lower().replace(" ", "_")) for x in a.areas.split(",") if x.strip()]
    if not areas:
        raise SystemExit("Informe ao menos uma área.")
    areas, avisos = botox.juntar(areas), []  # sem limite: todas as regiões tratadas são marcadas

    seg, marcas = [], []

    def foto(ang, est, ini, fim, de=ident, para=ident, **extra):
        seg.append(dict({"tipo": "foto", "angulo": ang, "estado": est, "ini": r2(ini), "fim": r2(fim),
                         "camera": {"de": de, "para": para, "curva": "linear"}}, **extra))

    # 1) capa: 3 quadros do depois já marcado (o Instagram usa o 1º quadro como miniatura)
    capa = contorno_branco(areas, PB, uB)
    foto(B, "depois", 0, 0.1)
    marcas.append({"ini": 0.0, "fim": 0.1, "itens": capa})

    # 2) antes: uma marcação por batida; cada uma sai quando a próxima entra
    t = apos(1.0, 1.7, 1.35)
    tempos = []
    for _ in areas:
        tempos.append(t)
        t = apos(t + 0.55, t + 1.0, t + 0.66)
    vets = []
    for i, ar in enumerate(areas):
        contornos, vetores = itens_area(ar, PA, lado, fx, u, frontal)
        vets += vetores
        fim_i = tempos[i + 1] if i + 1 < len(tempos) else t
        marcas.append({"ini": r2(tempos[i]), "fim": r2(fim_i), "itens": contornos, "area": ar})
    if vets:  # 3) setas (vetores) que crescem
        fim_v = apos(t + 0.55, t + 1.0, t + 0.66)
        marcas.append({"ini": r2(t), "fim": r2(fim_v), "itens": vets, "crescer": 0.4})
        t = fim_v
    mergulho = t
    foto(A, "antes", 0.1, mergulho - 0.1)
    foto(A, "antes", mergulho - 0.1, mergulho, escurecer=[1.0, 0.0])
    reabre = max(mergulho + 0.08, apos(mergulho + 0.05, mergulho + 0.3, mergulho + 0.1))
    seg.append({"tipo": "preto", "ini": r2(mergulho), "fim": r2(reabre)})

    # 4) dia do procedimento (opcional), com zoom lento, e fusão para o depois
    t = reabre
    if estado.get("durante"):
        z = lambda k: [W / 2, H / 2, round(1.0 + 0.05 * k, 4)]
        foto("durante", "durante", t, t + 0.25, z(0), z(0.25), escurecer=[0.0, 1.0])
        foto("durante", "durante", t + 0.25, t + 0.85, z(0.25), z(0.85))
        seg.append({"tipo": "mistura", "de": {"angulo": "durante", "estado": "durante"}, "para": {"angulo": B, "estado": "depois"},
                    "ini": r2(t + 0.85), "fim": r2(t + 1.15), "camera": {"de": z(0.85), "para": ident}})
        t += 1.15
    else:
        foto(B, "depois", t, t + 0.25, escurecer=[0.0, 1.0])
        t += 0.25
    dep_ini = t
    # 5) depois com o contorno se desenhando (e piscando uma vez)
    leak = apos(dep_ini + 1.5, dep_ini + 2.3, dep_ini + 1.8)
    foto(B, "depois", dep_ini, leak)
    marcas.append({"ini": r2(dep_ini + 0.15), "fim": r2(leak + 0.1), "itens": contorno_branco(areas, PB, uB),
                   "crescer": 0.5, "piscar": [r2(dep_ini + 1.0), r2(dep_ini + 1.13)]})

    # 6) clarão para a tela dividida (depois em cima, antes embaixo), com zoom lento
    PC = np.array(estado["angulos"][C]["pontos_antes"])
    rosto = PC[OVAL, :2].mean(0)
    altura = float(PC[OVAL, 1].max() - PC[OVAL, 1].min()) * 1.3  # rosto + um pouco de testa e queixo
    z0 = round(min(1.0, (H / 2) * 0.92 / max(altura, 1)), 3)  # o rosto inteiro cabe em cada metade
    div = {"tipo": "dividida", "orientacao": "horizontal", "angulo": C,
           "rosto": [W / 2, round(float(rosto[1]), 1), z0], "zoom": [1.0, 1.06]}
    seg.append({"tipo": "clarao", "angulo": B, "estado": "depois", "ini": r2(leak), "fim": r2(leak + 0.35),
                "camera": {"de": ident, "para": ident}, "para": div})
    seg.append(dict(div, ini=r2(leak + 0.35), fim=r2(leak + 0.35 + 2.6)))
    fim = leak + 0.35 + 2.6

    return {"estilo": "rapido", "angulos": [A], "marcas": marcas, "segmentos": seg,
            "eventos": {"fim": r2(fim), "saida": r2(fim)}, "final": a.final, "final_topo": round(H * 0.505, 1),
            "musica_embutida": bool(estado.get("musica")) and estado["musica"].get("origem") != "app",
            "avisos": avisos, "areas": areas, "com_procedimento": bool(estado.get("durante"))}
