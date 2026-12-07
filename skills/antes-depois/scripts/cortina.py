"""Estilo "cortina" (~12 s): o antes e o depois lado a lado numa tira, e a tela corre por cima dela.
O antes ocupa a tela com o depois aparecendo numa beirada à direita e a primeira frase ("Meu dom é pegar
um rosto assim…") → um empurrão rápido mostra o depois, com o antes na beirada esquerda, e a segunda
frase ("E deixar ele assim através da harmonização facial ✨") → outro empurrão volta e abre a
comparação (antes 76% | depois 24%) → a tira desliza devagar até o depois dominar, com o @ no fim.

Medido quadro a quadro num oitavo vídeo de referência (03/12/2026, 12,3 s, só fotos, rosto de frente).
Chamado pelo plano.py com --estilo cortina.
"""
import numpy as np

from comum import FONTES, H, W, fonte
from doses import deslocar_musica, escolher_virada
from mapa import na_tela

GANCHO_PADRAO = "Meu dom é pegar um rosto assim…"
RESPOSTA_PADRAO = "E deixar ele assim através da harmonização facial ✨"
ESTRELA = "✨"
# onde a tela começa na tira (fração da largura): 0 = só o antes; 1 = só o depois (medido na referência)
BEIRADA, ABRE, FECHA = 0.083, 0.24, 0.72


def montar(estado, a, cfg):
    """Como nos estilos doses e foco: o depois (o primeiro empurrão) cai no momento alto da música; a
    faixa começa num início de compasso e quem se ajusta é o tempo do antes."""
    plano = montar_base(estado, a, cfg)
    m = estado.get("musica")
    if not m or not m.get("pontos_altos"):
        return plano
    pa = escolher_virada(m, getattr(a, "virada", None))
    if pa is None:
        return plano
    natural = plano["eventos"]["corte"]
    cps = [b for b in m.get("compassos", []) if b >= 0]
    opcoes = [b for b in cps if natural - 1.6 <= pa - b <= natural + 2.2]
    if natural - 1.6 <= pa <= natural + 2.2:
        opcoes.append(0.0)
    if not opcoes:
        plano["avisos"].append(f"o momento alto ({pa:.1f} s da faixa) vem cedo demais para este vídeo: o depois não cai nele")
        return plano
    inicio = min(opcoes, key=lambda b: abs((pa - b) - natural))
    novo = montar_base(dict(estado, musica=deslocar_musica(m, inicio)), a, cfg, corte_alvo=pa - inicio)
    novo["musica_inicio"] = round(inicio, 3)
    novo["virada"] = round(pa, 3)
    novo["viradas_opcoes"] = [[c[0], c[1]] for c in m["pontos_altos"][:3]]
    if m["duracao"] - inicio < novo["eventos"]["fim"]:
        novo["avisos"].append("a música termina antes do vídeo e vai repetir: use uma faixa mais longa")
    return novo


def montar_base(estado, a, cfg, corte_alvo=None):
    from plano import encaixe
    angs = estado["ordem_angulos"]
    A = "frente" if "frente" in angs else angs[0]  # a referência é de frente
    snap, apos, volta = encaixe(estado)
    forte = getattr(apos, "forte", apos)
    r2 = lambda x: round(float(x), 2)
    avisos = []

    def limites(est):
        info = estado["angulos"][A][est]
        w, h = info.get("tamanho") or [W, H]
        M = np.array(info.get("recorte") or [[1, 0, 0], [0, 1, 0]], float)
        (ex, ey), (dx, dy), (bx, by), (cx, cy) = (np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]], float) @ M.T)
        return max(ex, bx) + 2, max(ey, dy) + 2, min(dx, cx) - 2, min(by, cy) - 2

    # a mesma câmera nas duas fotos (o depois já vem alinhado ao antes): o mínimo que cobre as duas
    s = 1.0
    for est in ("antes", "depois"):
        x0, y0, x1, y1 = limites(est)
        s = max(s, W / max(x1 - x0, 1), H / max(y1 - y0, 1))
    cxs, cys = [], []
    for est in ("antes", "depois"):
        x0, y0, x1, y1 = limites(est)
        cxs.append((x0 + W / (2 * s), x1 - W / (2 * s)))
        cys.append((y0 + H / (2 * s), y1 - H / (2 * s)))
    cx = float(np.clip(W / 2, max(c[0] for c in cxs), min(c[1] for c in cxs)))
    cy = float(np.clip(H / 2, max(c[0] for c in cys), min(c[1] for c in cys)))
    cam = [round(cx, 1), round(cy, 1), round(s, 4)]
    camera = {"de": cam, "para": cam, "curva": "linear"}

    seg = []

    def tira(ini, fim, x0, x1, curva=""):
        seg.append({"tipo": "tira", "angulo": A, "ini": r2(ini), "fim": r2(fim), "x": [round(x0 * W, 1), round(x1 * W, 1)],
                    "curva": curva, "camera": camera})

    natural = 6.2
    if corte_alvo is not None and 4.2 <= corte_alvo <= 9.0:
        corte = corte_alvo  # o depois aparece no momento alto da música
    else:
        if corte_alvo is not None:
            avisos.append("o momento alto da música ficou longe demais do tempo do antes: o depois não cai nele")
        corte = forte(5.8, 6.6, natural)
    EMPURRA1, EMPURRA2 = 0.22, 0.35  # empurrões rápidos, com aceleração e freada (referência: 0,2 e 0,34 s)
    tira(0.0, corte, BEIRADA, BEIRADA, "linear")
    tira(corte, corte + EMPURRA1, BEIRADA, 1 - BEIRADA)
    volta_ = forte(corte + EMPURRA1 + 2.2, corte + EMPURRA1 + 2.8, corte + EMPURRA1 + 2.4)
    tira(corte + EMPURRA1, volta_, 1 - BEIRADA, 1 - BEIRADA, "linear")
    tira(volta_, volta_ + EMPURRA2, 1 - BEIRADA, ABRE)
    desliza = forte(volta_ + EMPURRA2 + 0.8, volta_ + EMPURRA2 + 1.4, volta_ + EMPURRA2 + 1.05)
    tira(volta_ + EMPURRA2, desliza, ABRE, ABRE, "linear")
    fim = desliza + 2.4  # desliza devagar e reto até o fim, como na referência (~0,2 da largura por segundo)
    tira(desliza, fim, ABRE, FECHA, "linear")

    # ---------- frases ----------
    def quebra(frase, papel, larg):
        f = fonte(papel)
        tam = FONTES[papel][1]
        medir = lambda l: sum(f.getlength(p) for p in l.split(ESTRELA)) + 0.95 * tam * l.count(ESTRELA)

        def guloso(lim):
            linhas, cur = [], ""
            for p in frase.split():
                teste = (cur + " " + p).strip()
                if medir(teste) <= lim or not cur:
                    cur = teste
                else:
                    linhas.append(cur)
                    cur = p
            return linhas + ([cur] if cur else [])
        base = guloso(larg)
        lo, hi = larg * 0.4, larg
        for _ in range(18):  # linhas equilibradas (nada de palavra sozinha)
            mid = (lo + hi) / 2
            if len(guloso(mid)) <= len(base):
                hi = mid
            else:
                lo = mid
        return guloso(hi)

    gancho = (getattr(a, "gancho", None) or GANCHO_PADRAO).strip()
    resposta = (getattr(a, "resposta", None) or RESPOSTA_PADRAO).strip()
    passo = FONTES["frase_cortina"][1] * 1.08
    P = estado["angulos"][A]["pontos_antes"]
    queixo = na_tela(np.array(P)[152, :2], cam)[1] if P is not None else H * 0.6
    letreiros = []
    for texto, ini, fim_l, entra, sai in ((gancho, 0.3, corte, 0.35, 0.0), (resposta, corte, volta_ + 0.05, 0.0, 0.12)):
        linhas = quebra(texto, "frase_cortina", W * 0.62)
        topo = H * 0.71 - passo * len(linhas) / 2  # no peito, como na referência
        topo = max(topo, queixo + 0.035 * H)       # nunca em cima do queixo
        topo = min(topo, H * 0.81 - passo * len(linhas))  # acima da legenda do Reels
        letreiros.append({"linhas": linhas, "papel": "frase_cortina", "brilho": True, "ini": r2(ini), "fim": r2(fim_l),
                          "entra": entra, "sai": sai, "centro_topo": [W / 2, round(topo, 1)]})
        if len(linhas) > 3:
            avisos.append("frase longa: passou de 3 linhas; encurte o --gancho ou a --resposta")

    return {"estilo": "cortina", "angulos": [A], "letreiros": letreiros, "segmentos": seg, "avisos": avisos,
            "eventos": {"fim": r2(fim), "saida": r2(fim), "corte": r2(corte), "volta": r2(volta_), "desliza": r2(desliza)},
            "final": a.final, "final_topo": round(H * 0.755, 1),
            "musica_embutida": bool(estado.get("musica")) and estado["musica"].get("origem") != "app"}
