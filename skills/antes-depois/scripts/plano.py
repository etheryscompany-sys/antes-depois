"""Etapa 2: monta _CLAUDE/plano.json — anotações (posições a partir dos pontos
do rosto) e linha do tempo (casada com as batidas, se houver música).

Uso:
  python plano.py <caso> --areas olheira,mandibula [--abertura "..."]
                  [--tempo "21 dias depois"] [--final "@clinica"] [--curta]
                  [--procedimento]   (texto com o nome do procedimento em vez do efeito)

Depois de gerar, o plano pode ser editado à mão (textos, pontos, tempos) e o
render usa exatamente o que estiver nele. Rode de novo só para recomeçar.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

from comum import (ABERTURA_PADRAO, FONTES, H, MARGEM_LATERAL, W, ZONAS, fonte, gravar_json,
                   ler_config, ler_json, pasta_trabalho, utf8)

# Textos padrão: (problema, efeito, procedimento)
TEXTOS = {
    "olheira": ("Olheiras profundas..", "vamos suavizar.", "vamos preencher."),
    "terco_medio": ("Rosto com queda..", "vamos levantar.", "vamos sustentar."),
    "mandibula": ("Rosto sem contorno..", "vamos definir.", "vamos definir."),
    "queixo": ("Queixo sem projeção..", "vamos projetar.", "vamos projetar."),
    "labios": ("Lábios desidratados..", "vamos hidratar.", "vamos hidratar."),
    "bigode_chines": ("Bigode chinês marcado..", "vamos suavizar.", "vamos preencher."),
    "temporas": ("Têmporas fundas..", "vamos repor volume.", "vamos preencher."),
    "nariz": ("Nariz sem harmonia..", "vamos harmonizar.", "vamos harmonizar."),
    "labios_queixo": ("Lábios e queixo..", "vamos harmonizar.", "vamos harmonizar."),
}
APELIDOS = {"terço médio": "terco_medio", "terco medio": "terco_medio", "queda": "terco_medio",
            "malar": "terco_medio", "maçã": "terco_medio", "maca": "terco_medio",
            "contorno": "mandibula", "mandíbula": "mandibula", "lábios": "labios", "labio": "labios",
            "olheiras": "olheira", "sulco": "bigode_chines", "nasogeniano": "bigode_chines",
            "têmporas": "temporas", "tempora": "temporas", "rinomodelação": "nariz"}

LADO = {  # índices do MediaPipe por lado do rosto da paciente
    "R": dict(brow=105, temple=127, malar=116, malar2=123, cheek=205, lower=[143, 111, 117, 118, 119, 120, 121, 128],
              jaw=[132, 58, 172, 136, 150, 149, 176], mouth=61, ala=129, nasolab=[203, 206, 216],
              tempora=[21, 54], oval=[234, 93, 132, 116, 123, 147, 205]),
    "L": dict(brow=334, temple=356, malar=345, malar2=352, cheek=425, lower=[372, 340, 346, 347, 348, 349, 350, 357],
              jaw=[361, 288, 397, 365, 379, 378, 400], mouth=291, ala=358, nasolab=[423, 426, 436],
              tempora=[251, 284], oval=[454, 323, 361, 345, 352, 376, 425]),
}
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152,
        148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
ZOOM_ABERTURA = 1.03


def lerp(a, b, t):
    return a + (b - a) * t


def geometria(area, P, lado, frente, u, frontal=False):
    """Ponto, traços, tracejado e o centro desejado do texto (o posicionador ajusta)."""
    L = LADO[lado]
    p = lambda i: P[i, :2].copy()
    fx = np.array([frente, 0.0])
    baixo = np.array([0.0, 1.0])
    g = {"ponto": None, "tracos": [], "tracejado": None}
    if area == "olheira":
        pts = [p(i) + baixo * 0.1 * u for i in L["lower"][3:8]]
        if frontal:  # de frente: do nariz para fora (a seta não aponta para o meio dos olhos)
            pts = [p(i) + baixo * 0.1 * u for i in L["lower"][1:6]]
        if (pts[-1][0] - pts[0][0]) * frente < 0:
            pts = pts[::-1]
        fim = pts[-1] + fx * 0.5 * u - baixo * 0.6 * u
        if frontal:  # sobe por fora do olho; texto acima da sobrancelha do mesmo lado
            fim = pts[-1] + fx * 0.35 * u - baixo * 0.9 * u
        g["ponto"] = pts[0]
        g["tracos"] = [pts + [fim]]
        g["alvo"] = (np.array([np.mean([q[0] for q in pts]), p(L["brow"])[1] - 0.9 * u]) if frontal
                     else fim + fx * 1.6 * u - baixo * 0.9 * u)
    elif area == "terco_medio":
        o = lerp(p(L["temple"]), p(L["malar"]), 0.55)
        e1 = lerp(p(L["malar2"]), p(L["cheek"]), 0.85)
        e2 = p(L["cheek"]) + baixo * 0.6 * u - fx * 0.1 * u
        g["tracos"] = [curva(o, e1, 0.12), curva(o, e2, 0.28)]
        g["tracejado"] = [o + baixo * 0.25 * u, o + baixo * 0.85 * u, o + baixo * 0.85 * u + fx * 0.3 * u,
                          o + baixo * 1.15 * u + fx * 0.3 * u]
        g["alvo"] = g["tracejado"][-1] + baixo * 0.75 * u
    elif area == "mandibula":
        pts = [p(i) + baixo * 0.08 * u for i in L["jaw"][1:6]]  # sempre do ângulo da mandíbula para o queixo
        g["ponto"] = pts[0]
        g["tracos"] = [pts]
        s = pts[0]
        g["tracejado"] = [s + baixo * 0.25 * u, s + baixo * 0.9 * u, s + baixo * 0.9 * u + fx * 0.3 * u,
                          s + baixo * 1.2 * u + fx * 0.3 * u]
        g["alvo"] = np.array([np.mean([q[0] for q in pts]), max(q[1] for q in pts) + 1.0 * u])
    elif area == "queixo":
        d = p(152) + fx * 0.1 * u
        g["ponto"] = d
        g["tracejado"] = [d + (fx + baixo) * 0.15 * u, d + fx * 0.45 * u + baixo * 0.7 * u]
        g["alvo"] = d + baixo * 1.5 * u
    elif area == "labios":
        d = p(L["mouth"]) + fx * 0.1 * u if frontal else p(0) + fx * 0.05 * u
        g["ponto"] = d
        g["tracejado"] = [d + (fx - baixo) * 0.15 * u, d + fx * 0.6 * u - baixo * 0.55 * u]
        g["alvo"] = d + fx * 1.8 * u - baixo * 1.1 * u
        g["alvos_extra"] = [p(152) + baixo * 1.6 * u]
    elif area == "bigode_chines":
        pts = [p(L["ala"])] + [p(i) for i in L["nasolab"]] + [lerp(p(L["nasolab"][-1]), p(L["mouth"]), 0.6)]
        g["ponto"] = pts[0]
        g["tracos"] = [pts]
        e = pts[-1]
        g["tracejado"] = [e + baixo * 0.2 * u, e + baixo * 0.8 * u - fx * 0.4 * u]
        g["alvo"] = g["tracejado"][-1] + baixo * 0.7 * u - fx * 0.6 * u
    elif area == "temporas":
        t = lerp(p(L["tempora"][0]), p(L["temple"]), 0.5)
        g["ponto"] = t
        g["tracejado"] = [t - (fx + baixo) * 0.15 * u, t - fx * 0.5 * u - baixo * 0.6 * u]
        g["alvo"] = g["tracejado"][-1] - fx * 0.8 * u - baixo * 0.9 * u
    elif area == "nariz":
        n = p(1) + fx * 0.1 * u
        g["ponto"] = n
        g["tracejado"] = [n + fx * 0.2 * u - baixo * 0.1 * u, n + fx * 0.7 * u - baixo * 0.4 * u]
        g["alvo"] = g["tracejado"][-1] + fx * 1.0 * u - baixo * 0.9 * u
    else:
        raise SystemExit(f"área desconhecida: {area}. Conhecidas: {', '.join(TEXTOS)}")
    return g


def curva(a, b, bojo):
    """Curva quadrática de a até b, com bojo para cima (fração do comprimento)."""
    d = b - a
    n = np.array([d[1], -d[0]]) / (np.linalg.norm(d) + 1e-9)
    if n[1] > 0:
        n = -n
    c = (a + b) / 2 + n * np.linalg.norm(d) * bojo
    t = np.linspace(0, 1, 12)[:, None]
    return list((1 - t) ** 2 * a + 2 * (1 - t) * t * c + t ** 2 * b)


def caixa_texto(linhas, papel="anotacao"):
    f = fonte(papel)
    larg = max(f.getbbox(l)[2] for l in linhas)
    alt = int(FONTES[papel][1] * 1.15 * len(linhas))
    return larg, alt


FEICOES = [  # olhos, nariz e boca: o texto nunca cobre o que está sendo mostrado
    [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246],
    [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466],
    [168, 6, 197, 195, 5, 4, 1, 2, 98, 327, 129, 358, 49, 279],
    [61, 291, 0, 17, 13, 14, 37, 267, 84, 314, 40, 270, 91, 321],
    [152, 148, 377, 175, 199, 200, 18, 176, 400],  # queixo
]


def caixas_feicoes(P, u):
    out = []
    for idx in FEICOES:
        q = ajustar_zoom(P[idx, :2])
        x0, y0 = q.min(0) - 0.15 * u
        x1, y1 = q.max(0) + 0.15 * u
        out.append((x0, y0, x1, y1))
    return out


def sobrepoe(a, b, folga=0):
    return max(0.0, min(a[2], b[2]) + folga - max(a[0], b[0]) + folga) * max(0.0, min(a[3], b[3]) + folga - max(a[1], b[1]) + folga)


def proibido(b, outras):
    x0, y0, x1, y1 = b
    if x0 < W * MARGEM_LATERAL or x1 > W * (1 - MARGEM_LATERAL):
        return True
    if any(sobrepoe(b, (zx0 * W, zy0 * H, zx1 * W, zy1 * H)) > 0 for zx0, zy0, zx1, zy1 in ZONAS):
        return True
    return any(sobrepoe(b, o, 12) > 0 for o in outras)


def posicionar(alvo, larg, alt, outras, feicoes, linhas_pts, raio=480):
    """Busca o centro do texto mais perto do alvo, fora das zonas, sem cobrir olhos,
    nariz, boca nem as linhas das anotações. Devolve [centro_x, topo], caixa, distância."""
    melhor = None
    area = larg * alt
    for dy in range(-raio, raio + 1, 16):
        for dx in range(-raio, raio + 1, 16):
            cx, cy = alvo[0] + dx, alvo[1] + dy
            b = (cx - larg / 2, cy - alt / 2, cx + larg / 2, cy + alt / 2)
            if proibido(b, outras):
                continue
            custo = np.hypot(dx, dy)
            custo += 20000 * sum(sobrepoe(b, f) for f in feicoes) / area
            dentro = ((linhas_pts[:, 0] > b[0] - 10) & (linhas_pts[:, 0] < b[2] + 10) &
                      (linhas_pts[:, 1] > b[1] - 10) & (linhas_pts[:, 1] < b[3] + 10)).sum() if len(linhas_pts) else 0
            custo += 60 * dentro
            if melhor is None or custo < melhor[0]:
                melhor = (custo, cx, cy, b, np.hypot(dx, dy))
    if melhor is None:
        b = (alvo[0] - larg / 2, alvo[1] - alt / 2, alvo[0] + larg / 2, alvo[1] + alt / 2)
        return [round(float(alvo[0]), 1), round(float(alvo[1] - alt / 2), 1)], b, 999.0
    _, cx, cy, b, dist = melhor
    return [round(float(cx), 1), round(float(cy - alt / 2), 1)], b, float(dist)


def abertura_ao_vivo(estado, a0):
    return estado["angulos"][a0]["antes"].get("tipo") == "video"


def ajustar_zoom(xy, s=None):
    """Leva pontos do quadro para o quadro congelado (com a aproximação da abertura, se houver)."""
    s = ZOOM_ABERTURA if s is None else s
    c = np.array([W / 2, H / 2])
    return c + (np.asarray(xy) - c) * s


# ---------- linha do tempo ----------

def encaixe(estado):
    """snap(t): batida mais perto (±janela); depois(a, b): primeira batida entre a e b; depois.forte(a, b):
    primeiro início de compasso entre a e b (para os cortes). Usa a grade regular de batidas quando o
    batidas.py a gravou (há trechos sem ataque forte, e aí o evento caía fora do tempo); sem grade,
    os ataques soltos, como antes."""
    m = estado.get("musica")
    if not m or not m.get("ataques"):
        f = lambda a, b, padrao: padrao
        f.forte = f
        f.acento = f
        return (lambda t, j=0.25: t), f, None
    at = np.array([a[0] for a in m["ataques"]])
    fortes = np.array([a[0] for a in m["ataques"] if a[1] >= 0.5])
    bt = np.array(m.get("batidas") or [])
    cp = np.array(m.get("compassos") or [])
    todos = np.sort(np.r_[at, bt]) if len(bt) else at

    def snap(t, janela=0.25):
        i = int(np.argmin(np.abs(todos - t)))
        return float(todos[i]) if abs(todos[i] - t) <= janela else t

    def depois(a, b, padrao):
        if len(bt):
            c = bt[(bt >= a) & (bt <= b)]
            if len(c):
                for x in c:  # a batida que coincide com um ataque forte, se houver
                    if len(fortes) and np.min(np.abs(fortes - x)) < 0.06:
                        return float(x)
                return float(c[0])
        c = at[(at >= a) & (at <= b)]
        return float(c[0]) if len(c) else padrao

    acentos = [(t, f) for t, f in m["ataques"] if f >= 0.5]

    def forte(a, b, padrao):
        """Corte de cena: na pancada mais forte da janela (o ouvido sente o corte no acento, não na
        contagem; o modelo corta a 13–127 ms de um ataque forte). Sem pancada, o início de compasso;
        sem compasso, a batida."""
        c = [(t, f) for t, f in acentos if a <= t <= b]
        if c:  # força da pancada, com desconto por se afastar do tempo previsto
            meia = max((b - a) / 2, 0.1)
            return float(max(c, key=lambda x: x[1] - 0.35 * abs(x[0] - padrao) / meia)[0])
        c = cp[(cp >= a) & (cp <= b)] if len(cp) else []
        return float(c[0]) if len(c) else depois(a, b, padrao)
    ataques_ = [(t, f) for t, f in m["ataques"] if f >= 0.3]

    def acento(a, b, padrao):
        """Entrada de um elemento (dose, rótulo): no ataque mais forte da janela, com desconto pela
        distância do tempo previsto; sem ataque, a batida. Como no corte, o ouvido sente o elemento
        "pular" junto com a pancada."""
        c = [(t, f) for t, f in ataques_ if a <= t <= b]
        if c:
            meia = max((b - a) / 2, 0.1)
            return float(max(c, key=lambda x: x[1] - 0.35 * abs(x[0] - padrao) / meia)[0])
        return depois(a, b, padrao)
    depois.forte = forte
    depois.acento = acento
    return snap, depois, m.get("volta_forte")


def linha_do_tempo(n_anot, angulos, estado, curta=False, teste=False):
    snap, apos, volta = encaixe(estado)
    r = lambda x: round(float(x), 2)
    if teste:
        angulos, n_anot = angulos[:1], min(1, n_anot)
    c = dict(congela=2.0 if curta else 3.0, texto_apos=1.0 if curta else 1.25, folga=0.1 if curta else 0.3,
             segura=1.5 if curta else 2.5, respiro=0.6 if curta else 1.1, fusoes=[0.8, 0.5] if curta else [1.07, 0.63, 0.5],
             depois=2.2 if curta else 3.5, antes=1.8 if curta else 3.5)
    if teste:
        c.update(congela=1.0, segura=1.0, respiro=0.5, depois=1.5)
    if curta:
        angulos = angulos[:2]
    seg, anot = [], []
    a0 = angulos[0]
    congela = snap(c["congela"])
    ao_vivo = abertura_ao_vivo(estado, a0)
    z_ab = 1.0 if ao_vivo else ZOOM_ABERTURA
    if ao_vivo:  # vídeo toca e termina exatamente no quadro que congela
        info = estado["angulos"][a0]["antes"]
        fim_src = info["quadro_usado"] / info["fps"]
        seg.append({"tipo": "video", "angulo": a0, "estado": "antes", "ini": 0.0, "fim": r(congela),
                    "zoom": [1.0, 1.0], "src_ini": round(fim_src - congela, 3), "src_fim": round(fim_src, 3)})
    else:
        seg.append({"tipo": "foto", "angulo": a0, "estado": "antes", "ini": 0.0, "fim": r(congela), "zoom": [1.0, z_ab]})
    t = congela
    for i in range(n_anot):
        ini = t
        txt = apos(ini + 0.9, ini + 1.8, ini + c["texto_apos"])
        anot.append({"ini": r(ini), "texto_em": r(txt)})
        t = txt + c["folga"]
    ult = anot[-1]["texto_em"] if anot else congela
    saida = ult + c["segura"]
    fus_ini = saida + c["respiro"]
    if volta and not teste:
        cand = volta - c["fusoes"][0] * 0.4
        if cand - c["respiro"] >= ult + 2.0 and cand - fus_ini < 3.0:
            fus_ini, saida = cand, cand - c["respiro"]
    seg.append({"tipo": "foto", "angulo": a0, "estado": "antes", "ini": r(congela), "fim": r(fus_ini), "zoom": [z_ab] * 2})
    t = fus_ini
    eventos = {"abertura": [0.0, r(congela)], "saida": r(saida)}
    for k, ang in enumerate(angulos):
        z = [z_ab] * 2 if k == 0 else [1.0, 1.0]
        if k > 0:
            corte = t
            fus_ini = snap(corte + c["antes"])
            seg.append({"tipo": "foto", "angulo": ang, "estado": "antes", "ini": r(corte), "fim": r(fus_ini), "zoom": z})
        d = c["fusoes"][min(k, len(c["fusoes"]) - 1)]
        seg.append({"tipo": "fusao", "angulo": ang, "ini": r(fus_ini), "fim": r(fus_ini + d), "zoom": z})
        if k == 0:
            eventos["primeira_fusao"] = r(fus_ini)
        fim_dep = snap(fus_ini + d + c["depois"]) if k < len(angulos) - 1 else fus_ini + d + c["depois"]
        seg.append({"tipo": "foto", "angulo": ang, "estado": "depois", "ini": r(fus_ini + d), "fim": r(fim_dep), "zoom": z})
        if k == 0:
            eventos["primeiro_corte"] = r(fim_dep)
        t = fim_dep
    eventos["fim"] = r(t)
    return {"segmentos": seg, "anotacoes": anot, "eventos": eventos}


def main():
    utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("caso")
    ap.add_argument("--areas", default="", help="obrigatório em todos os estilos, menos no cortina")
    ap.add_argument("--abertura", default=None)
    ap.add_argument("--tempo", default=None)
    ap.add_argument("--final", default=None, help='"nenhum" desliga o @ da configuração')
    ap.add_argument("--curta", action="store_true")
    ap.add_argument("--procedimento", action="store_true")
    ap.add_argument("--efeito", action="store_true")
    # estilo "mapa" (mapa de tratamento)
    ap.add_argument("--estilo", choices=["anotacoes", "mapa", "rapido", "contorno", "cartao", "doses", "foco", "cortina"], default=None)
    ap.add_argument("--rotulos", default=None, help='cartao: "olheira=Olhar cansado|Olhar descansado; ..."; '
                                                   'foco: "terco_medio=Preenchemos|o malar; ..."')
    ap.add_argument("--chamada", default=None, help='cartao: chamada final (padrão "Agende sua avaliação")')
    ap.add_argument("--virada", default=None, help="doses: em que momento alto da música o depois aparece (A, B, C ou segundos da faixa)")
    ap.add_argument("--doses", default="", help='"olheira=0,5 ml por lado; queixo=0,5 ml"')
    ap.add_argument("--gancho", default=None, help="mapa: objeção da paciente; contorno: frase da caixa sobre o antes")
    ap.add_argument("--resposta", default=None, help='mapa: padrão "Deixa comigo!"; contorno: frase da caixa sobre o depois')
    ap.add_argument("--procedimento-nome", dest="procedimento_nome", default=None, help="usado no gancho padrão")
    ap.add_argument("--revelacao", choices=["corte", "iris"], default="corte")
    a = ap.parse_args()
    # padrões da configuração do primeiro uso (~/.antes-depois/config.json)
    cfg = ler_config()
    a.abertura = a.abertura or cfg.get("abertura") or ABERTURA_PADRAO
    if a.final is None:
        a.final = cfg.get("final")
    elif a.final.strip().lower() in ("nenhum", "não", "nao", ""):
        a.final = None
    if not a.procedimento and not a.efeito:
        a.procedimento = cfg.get("textos") == "procedimento"
    caso = Path(a.caso).resolve()
    trab = pasta_trabalho(caso)
    estado = ler_json(trab / "estado.json")
    if "angulos" not in estado:
        sys.exit("Rode o preparar.py antes.")
    a.estilo = a.estilo or cfg.get("estilo") or "anotacoes"
    if a.estilo != "cortina" and not a.areas.strip():
        sys.exit("Informe as áreas tratadas com --areas (ex.: --areas olheira,queixo).")
    if a.estilo == "cortina":
        from cortina import montar as montar_cortina
        plano = montar_cortina(estado, a, cfg)
        gravar_json(trab / "plano.json", plano)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        e = plano["eventos"]
        print(f"plano (cortina): {plano['angulos'][0]}, depois em {e['corte']:.2f} s, comparação em {e['volta']:.2f} s, "
              f"desliza em {e['desliza']:.2f} s, {e['fim']:.1f} s")
        if plano.get("virada") is not None:
            ini = plano["musica_inicio"]
            print(f"  o depois aparece na virada da música ({plano['virada']:.1f} s da faixa): a música começa em "
                  f"{int(ini // 60)}:{ini % 60:04.1f}")
        if estado.get("musica"):
            from batidas import desenhar_musica
            desenhar_musica(estado["musica"], plano.get("musica_inicio", 0.0), e["fim"], e["corte"], trab / "folha_musica.png")
            print("  folha da música:", trab / "folha_musica.png")
        for l in plano["letreiros"]:
            print(f"  {l['ini']:5.2f}s → {l['fim']:5.2f}s: {' / '.join(l['linhas'])}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "doses":
        from doses import montar as montar_doses
        plano = montar_doses(estado, a, cfg)
        gravar_json(trab / "plano.json", plano)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        print(f"plano (doses): {len(plano['areas'])} áreas em {plano['angulos'][0]}, doses de {plano['eventos']['doses']:.2f} s "
              f"a {plano['eventos']['corte']:.2f} s, {plano['eventos']['fim']:.1f} s")
        if plano.get("virada") is not None:
            ini = plano["musica_inicio"]
            print(f"  o depois aparece na virada da música ({plano['virada']:.1f} s da faixa): a música começa em "
                  f"{int(ini // 60)}:{ini % 60:04.1f}")
        if estado.get("musica"):
            from batidas import desenhar_musica
            desenhar_musica(estado["musica"], plano.get("musica_inicio", 0.0), plano["eventos"]["fim"],
                            plano["eventos"]["corte"], trab / "folha_musica.png")
            print("  folha da música:", trab / "folha_musica.png")
        for l in plano["letreiros"]:
            print(f"  {l['ini']:5.2f}s  {l['area']}: {l['linhas'][0]}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "foco":
        from foco import montar as montar_foco
        plano = montar_foco(estado, a, cfg)
        gravar_json(trab / "plano.json", plano)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        e = plano["eventos"]
        print(f"plano (foco): {len(plano['areas'])} áreas em {plano['angulos'][0]}, foco em {e['foco']:.2f} s, "
              f"depois em {e['corte']:.2f} s, {e['fim']:.1f} s")
        if plano.get("virada") is not None:
            ini = plano["musica_inicio"]
            print(f"  o depois aparece na virada da música ({plano['virada']:.1f} s da faixa): a música começa em "
                  f"{int(ini // 60)}:{ini % 60:04.1f}")
        if estado.get("musica"):
            from batidas import desenhar_musica
            desenhar_musica(estado["musica"], plano.get("musica_inicio", 0.0), e["fim"], e["corte"], trab / "folha_musica.png")
            print("  folha da música:", trab / "folha_musica.png")
        for l in plano["letreiros"]:
            print(f"  {l['ini']:5.2f}s  {l.get('area', 'frase')}: {' / '.join(l['linhas'])}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "cartao":
        from cartao import montar as montar_cartao
        plano = montar_cartao(estado, a, cfg)
        gravar_json(trab / "plano.json", plano)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        print(f"plano (cartao): {len(plano['areas'])} áreas em {', '.join(plano['angulos'])}, {plano['eventos']['fim']:.1f} s"
              + (", com a foto do procedimento" if plano["com_procedimento"] else ""))
        for r in plano["rotulos"]:
            print(f"  {r['ini']:5.2f}s  {r['area']}: {' '.join(r['linhas'])}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "contorno":
        from contorno import montar as montar_contorno
        plano = montar_contorno(estado, a, cfg)
        gravar_json(trab / "plano.json", plano)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        print(f"plano (contorno): {len(plano['areas'])} áreas em {plano['angulos'][0]}, corte em {plano['eventos']['corte']:.2f} s, "
              f"{len(plano['angulos'])} ângulos, {plano['eventos']['fim']:.1f} s")
        for m in plano["marcas"]:
            print(f"  {m['ini']:5.2f}s  {m['area']}")
        for l in plano["letreiros"]:
            print(f"  caixa {l['ini']:5.2f}s → {l['fim']:5.2f}s: {' / '.join(l['linhas'])}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "rapido":
        from rapido import montar as montar_rapido
        plano = montar_rapido(estado, a, cfg)
        gravar_json(trab / "plano.json", plano)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        print(f"plano (rapido): {len(plano['areas'])} áreas em {plano['angulos'][0]}, {plano['eventos']['fim']:.1f} s"
              + (" com a foto do procedimento" if plano["com_procedimento"] else " sem foto do procedimento"))
        for m in plano["marcas"]:
            print(f"  {m['ini']:5.2f}s → {m['fim']:5.2f}s  {m.get('area', 'setas' if m.get('crescer') == 0.4 else 'contorno do depois')}")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    if a.estilo == "mapa":
        from mapa import montar
        plano = montar(estado, a, cfg)
        gravar_json(trab / "plano.json", plano)
        estado.setdefault("etapas", {})["plano"] = "feito"
        gravar_json(trab / "estado.json", estado)
        print(f"plano (mapa): {len(plano['regioes'])} regiões em {plano['angulos'][0]}, {plano['eventos']['fim']:.1f} s, revelação em {plano['eventos']['revelacao']:.2f} s")
        for r in plano["regioes"]:
            d = r["dose"]["texto"] if r["dose"] else "sem dose"
            print(f"  {r['chegada']:5.2f}s → {r['fim']:5.2f}s  {r['area']}: {d}  (zoom {r['camera'][2]:.2f})")
        for x in plano["avisos"]:
            print("AVISO:", x)
        return
    angulos = estado["ordem_angulos"]
    a0 = angulos[0]
    P = estado["angulos"][a0]["pontos_antes"]
    if P is None:
        sys.exit(f"Sem pontos do rosto em {a0}: preencha as anotações à mão no plano.json.")
    P = np.array(P)
    global ZOOM_ABERTURA
    if abertura_ao_vivo(estado, a0):
        ZOOM_ABERTURA = 1.0  # abertura ao vivo não tem aproximação: o quadro congelado é o original
    # lado visível = bochecha mais perto da câmera (z menor); frente = para onde o nariz aponta
    zR, zL = P[LADO["R"]["oval"], 2].mean(), P[LADO["L"]["oval"], 2].mean()
    lado = "R" if zR < zL else "L"
    centro_x = P[OVAL, 0].mean()
    desvio = P[1, 0] - centro_x
    altura_rosto = np.linalg.norm(P[10, :2] - P[152, :2])
    u = altura_rosto * 0.1
    frente = 1.0 if desvio >= 0 else -1.0
    frontal = abs(desvio) < 0.25 * u
    if frontal:
        # de frente: anota o lado que aparece à esquerda da tela (a direita, da metade para baixo,
        # é a zona dos botões do Reels) e as setas apontam para fora do rosto
        lado = "R" if P[234, 0] < P[454, 0] else "L"
        borda = 234 if lado == "R" else 454
        frente = 1.0 if P[borda, 0] > P[1, 0] else -1.0

    areas = [APELIDOS.get(x.strip().lower(), x.strip().lower().replace(" ", "_")) for x in a.areas.split(",") if x.strip()]
    if frontal and len(areas) > 3:
        print("AVISO: de frente cabem até 3 anotações sem lotar um lado do rosto; "
              "se houver foto de perfil ¾, use-a como primeiro ângulo (é onde as anotações ficam melhores)")
    if len(areas) > 6:
        print("AVISO: mais de 6 áreas; agrupe algumas para não lotar o rosto.")
    if a.curta and len(areas) > 3:
        print("AVISO: a versão curta usa até 3 anotações; ficaram as 3 primeiras da ordem.")
    itens = []
    for ar in areas:
        g = geometria(ar, P, lado, frente, u, frontal)
        prob, efeito, proc = TEXTOS[ar]
        itens.append((ar, g, [prob, proc if a.procedimento else efeito]))
    # ordem: de cima para baixo pela âncora (dá o zigue-zague natural do rosto)
    itens.sort(key=lambda it: (it[1]["ponto"] if it[1]["ponto"] is not None else it[1]["tracos"][0][0])[1])
    if a.curta:
        itens = itens[:3]
    anotacoes, caixas, avisos = [], [], []
    feicoes = caixas_feicoes(P, u)
    zz = lambda v: None if v is None else [list(np.round(ajustar_zoom(q), 1)) for q in v]
    geo = [(ar, g, texto, zz(g["tracejado"]), [zz(tr) for tr in g["tracos"]]) for ar, g, texto in itens]
    todos_pts = np.array([q for _, g, _, tc, trs in geo for tr in trs + ([tc] if tc else []) for q in tr]
                         + [ajustar_zoom(g["ponto"]) for _, g, _, _, _ in geo if g["ponto"] is not None]).reshape(-1, 2)
    nomes = {ar for ar, *_ in geo}
    labios_pendente = None  # lábios sem lugar livre: vira anotação única com o queixo

    def seta_para(d, caixa):
        alvo_b = np.array([np.clip(d[0], caixa[0], caixa[2]), np.clip(d[1], caixa[1], caixa[3])])
        v = alvo_b - d
        n = np.linalg.norm(v)
        if n <= 1:
            return None
        v = v / n
        return [list(np.round(d + v * 0.2 * u, 1)), list(np.round(alvo_b - v * 14, 1))]

    for ar, g, texto, tracejado, tracos in geo:
        ponto = None if g["ponto"] is None else list(np.round(ajustar_zoom(g["ponto"]), 1))
        extras = []
        if ar == "queixo" and labios_pendente is not None:
            ar, texto = "labios_queixo", [TEXTOS["labios_queixo"][0], TEXTOS["labios_queixo"][2 if a.procedimento else 1]]
        larg, alt = caixa_texto(texto)
        alvo = ajustar_zoom(g["alvo"])
        ref = np.array(ponto) if ponto is not None else np.array(tracos[0][0])
        perto = int(3.2 * u)
        candidatos = [alvo, np.array([2 * ref[0] - alvo[0], alvo[1]])] + [ajustar_zoom(x) for x in g.get("alvos_extra", [])]
        tentativas = [posicionar(c, larg, alt, caixas, feicoes, todos_pts, perto) for c in candidatos]
        validas = [(i, t) for i, t in enumerate(tentativas) if t[2] < 999]
        if validas:
            idx, (pos, caixa, dist) = min(validas, key=lambda it: it[1][2])
        else:
            idx, (pos, caixa, dist) = -1, posicionar(alvo, larg, alt, caixas, feicoes, todos_pts)
        cobre = any(sobrepoe(caixa, f) > 0 for f in feicoes)
        if ar == "labios" and "queixo" in nomes and (idx != 0 or cobre or dist > 2.5 * u):
            labios_pendente = ponto
            continue
        caixas.append(caixa)
        if ponto is not None and not tracos and tracejado:
            tracejado = seta_para(np.array(ponto), caixa) or tracejado
        if ar == "labios_queixo":
            # lábios -> ponto do queixo -> texto: a setinha dos lábios fica entre os dois pontos e não cruza textos
            d, q = np.array(labios_pendente), np.array(ponto)
            v = (q - d) / (np.linalg.norm(q - d) + 1e-9)
            extras.append({"ponto": labios_pendente,
                           "tracejado": [list(np.round(d + v * 0.2 * u, 1)), list(np.round(q - v * 0.3 * u, 1))]})
        if cobre:
            avisos.append(f"{ar}: não há lugar livre perto; o texto cobre parte de olho, nariz, boca ou queixo. "
                          "Ajuste no plano.json ou tire uma área")
        if dist > 4 * u:
            avisos.append(f"{ar}: o texto ficou longe da anotação ({dist:.0f} px); confira na prévia")
        anotacoes.append({"area": ar, "texto": texto, "ponto": ponto, "tracos": tracos, "tracejado": tracejado,
                          "extras": extras, "texto_centro_topo": pos})
    if labios_pendente is not None and not any(x["area"] == "labios_queixo" for x in anotacoes):
        avisos.append("labios: ficou sem lugar e não foi juntado ao queixo; confira na prévia")
    tl = linha_do_tempo(len(anotacoes), angulos, estado, curta=a.curta)
    for an, tm in zip(anotacoes, tl["anotacoes"]):
        an.update(tm)
    plano = {"abertura": a.abertura, "tempo_texto": a.tempo, "final": a.final, "curta": a.curta,
             "angulos": angulos, "lado_visivel": lado, "anotacoes": anotacoes,
             "segmentos": tl["segmentos"], "eventos": tl["eventos"],
             "musica_embutida": bool(estado.get("musica")) and estado["musica"].get("origem") != "app",
             "avisos": avisos}
    gravar_json(trab / "plano.json", plano)
    estado.setdefault("etapas", {})["plano"] = "feito"
    gravar_json(trab / "estado.json", estado)
    e = tl["eventos"]
    print(f"plano: {len(anotacoes)} anotações em {a0}, {len(angulos)} ângulo(s), {e['fim']:.1f} s")
    for an in anotacoes:
        print(f"  {an['ini']:5.2f}s → texto {an['texto_em']:5.2f}s  {an['area']}: {' / '.join(an['texto'])}")
    print(f"  saída {e['saida']:.2f}s · 1ª fusão {e['primeira_fusao']:.2f}s · fim {e['fim']:.2f}s")
    for x in avisos:
        print("AVISO:", x)


if __name__ == "__main__":
    main()
