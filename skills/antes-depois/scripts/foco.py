"""Estilo "foco" (~20 s): a objeção entre aspas sobre o antes desfocado → o rosto entra em foco, com uma
aproximação rápida, e a resposta aparece embaixo ("Não quando é feito com ✨ESTRATÉGIA✨") → a câmera vai de
área em área; em cada uma, parada, uma linha pontilhada fina se desenha e o rótulo do que foi feito entra
("Levantamos / o malar") → recua para o rosto inteiro e funde no depois no momento alto da música →
mergulho no escuro para o outro ângulo (antes → fusão → depois) → mergulho de volta ao primeiro ângulo
(antes → fusão → depois), com o @ no fim.

Medido quadro a quadro num sétimo vídeo de referência (03/12/2026, 20,6 s, 125 bpm, só fotos). Chamado
pelo plano.py com --estilo foco. As linhas usam a mesma anatomia dos estilos contorno, mapa e rapido.
"""
import numpy as np

import botox
from comum import FONTES, H, MARGEM_LATERAL, W, ZONAS, entrelinha, fonte
from contorno import ORDEM, linhas_area
from doses import deslocar_musica, escolher_virada
from mapa import APELIDOS_MAPA, lado_frente, na_tela
from plano import FEICOES, OVAL, sobrepoe

GANCHO_PADRAO = "Não faz harmonização facial, vai acabar com a sua beleza"
RESPOSTA_PADRAO = "Não quando é feito com ✨ESTRATÉGIA✨"
ESTRELA = "✨"
# o que foi feito em cada área (texto de efeito, texto de procedimento), com os mesmos verbos dos textos
# padrão da skill (nada de marca nem de produto); a barra separa as duas linhas, como na referência
ROTULOS = {
    "botox": (botox.TEXTO, botox.TEXTO),
    "temporas": ("Repomos volume|nas têmporas", "Preenchemos|as têmporas"),
    "olheira": ("Suavizamos|as olheiras", "Preenchemos|as olheiras"),
    "terco_medio": ("Levantamos|o malar", "Sustentamos|o malar"),
    "nariz": ("Harmonizamos|o nariz", "Harmonizamos|o nariz"),
    "bigode_chines": ("Suavizamos|o bigode chinês", "Preenchemos|o bigode chinês"),
    "labios": ("Hidratamos|os lábios", "Hidratamos|os lábios"),
    "marionete": ("Suavizamos|a marionete", "Preenchemos|a marionete"),
    "queixo": ("Projetamos|o queixo", "Projetamos|o queixo"),
    "mandibula": ("Definimos|a mandíbula", "Definimos|a mandíbula"),
}
DESFOQUE = 34.0      # px a 1080: o rosto vira mancha e a objeção lê bem por cima (referência: ~1/30 da largura)
LINHA = dict(cor=(255, 255, 255), larg=3.2, traco=7.5, vao=5.5, redondo=True)  # tracinhos finos, como na referência


def linhas_foco(area, P, lado, fx, u, frontal):
    """As linhas do contorno, menos o malar: aqui ele é o arco do osso (como na referência), que nasce na
    lateral perto da costeleta, desce e avança por baixo do zigoma até o meio da bochecha."""
    if area != "terco_medio":
        return linhas_area(area, P, lado, fx, u, frontal)
    lados = [lado] + (["L" if lado == "R" else "R"] if frontal else [])
    out = []
    for ld in lados:
        a_, b_, c_, d_ = (227, 116, 123, 50) if ld == "R" else (447, 345, 352, 280)
        ini = 0.7 * P[a_, :2] + 0.3 * P[b_, :2]       # na lateral, um pouco para dentro da borda do rosto
        meio = 0.5 * (P[b_, :2] + P[c_, :2])          # sobre o osso
        fim_ = P[d_, :2] + np.array([0.0, -0.1 * u])  # meio da bochecha
        out.append({"pontos": [list(map(float, q)) for q in (ini, meio, fim_)], "fechado": False, "suave": True})
    return out

ROSTO = 0.40  # quanto o rosto ocupa da altura da tela no quadro inteiro (sem parede sobrando em cima)


def ler_rotulos(texto):
    """--rotulos "terco_medio=Preenchemos|o malar; queixo=Projetamos|o mento" (a barra quebra a linha)."""
    out = {}
    for parte in (texto or "").split(";"):
        if "=" in parte:
            k, v = parte.split("=", 1)
            out[APELIDOS_MAPA.get(k.strip().lower(), k.strip().lower().replace(" ", "_"))] = v.strip()
    return out


def montar(estado, a, cfg):
    """Como no estilo doses: monta o plano, acha o momento alto da música e começa a faixa num início de
    compasso que faça a fusão para o depois começar exatamente nele (o tempo das áreas é que se ajusta)."""
    plano = montar_base(estado, a, cfg)
    m = estado.get("musica")
    if not m or not m.get("pontos_altos"):
        return plano
    pa = escolher_virada(m, getattr(a, "virada", None))
    if pa is None:
        return plano
    natural = plano["eventos"]["corte"]
    cps = [b for b in m.get("compassos", []) if b >= 0]
    opcoes = [b for b in cps if natural - 1.5 <= pa - b <= natural + 2.5]
    if natural - 1.5 <= pa <= natural + 2.5:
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
    A = angs[0]  # perfil ¾ > frente > lado (a referência abre no ¾)
    B = next((x for x in ("lado", "frente", "perfil") if x in angs and x != A), None)  # o outro ângulo
    PA = estado["angulos"][A]["pontos_antes"]
    if PA is None:
        raise SystemExit(f"Sem pontos do rosto em {A}: o estilo foco precisa deles.")
    PA = np.array(PA)
    lado, fx, frontal, u = lado_frente(PA)
    snap, apos, volta = encaixe(estado)
    forte = getattr(apos, "forte", apos)
    acento = getattr(apos, "acento", apos)
    r2 = lambda x: round(float(x), 2)
    avisos = []

    areas = [APELIDOS_MAPA.get(x.strip().lower(), x.strip().lower().replace(" ", "_")) for x in a.areas.split(",") if x.strip()]
    areas = sorted(botox.juntar(areas), key=lambda x: ORDEM.index(x) if x in ORDEM else len(ORDEM))
    desconhecidas = [x for x in areas if x not in ROTULOS]
    if desconhecidas:
        raise SystemExit(f"área desconhecida no estilo foco: {', '.join(desconhecidas)}. Conhecidas: {', '.join(ROTULOS)}")
    if not areas:
        raise SystemExit("Informe ao menos uma área.")
    proc = bool(getattr(a, "procedimento", False))
    proprios = ler_rotulos(getattr(a, "rotulos", None))
    textos = {ar: proprios.get(ar) or ROTULOS[ar][1 if proc else 0] for ar in areas}

    # ---------- câmera: nunca mostra além da foto; o rosto nunca passa de ~60% da altura ----------
    def limites(ang, est):
        info = estado["angulos"][ang][est]
        w, h = info.get("tamanho") or [W, H]
        M = np.array(info.get("recorte") or [[1, 0, 0], [0, 1, 0]], float)
        (ex, ey), (dx, dy), (bx, by), (cx, cy) = (np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]], float) @ M.T)
        return max(ex, bx) + 2, max(ey, dy) + 2, min(dx, cx) - 2, min(by, cy) - 2

    def pontos(ang, est):
        q = estado["angulos"][ang]["pontos_depois" if est == "depois" else "pontos_antes"]
        q = q if q is not None else estado["angulos"][ang]["pontos_antes"]
        return None if q is None else np.array(q)

    def camera(ang, est, alvo, centro=None, mais=1.0):
        """Câmera com o rosto em 'alvo' da altura da tela (ou o mais perto que a foto deixar, sem mostrar a
        borda dela) e então 'mais' de aproximação sobre isso: com foto apertada o movimento continua
        existindo, relativo ao enquadramento que a foto permite; o rosto nunca passa de ~62% da altura."""
        Pp = pontos(ang, est)
        x0, y0, x1, y1 = limites(ang, est)
        s_min = max(W / max(x1 - x0, 1), H / max(y1 - y0, 1))
        if Pp is None:
            return [W / 2, H / 2, round(max(1.0, s_min) * mais, 4)]
        alt = float(np.linalg.norm(Pp[10, :2] - Pp[152, :2])) * 1.12
        s0 = max(s_min, alvo * H / max(alt, 1))
        s = min(s0 * mais, max(0.62 * H / max(alt, 1), s0 * 1.06))
        c = np.array(centro, float) if centro is not None else Pp[OVAL, :2].mean(0) + [0.0, 0.15 * alt]
        cx = float(np.clip(c[0], x0 + W / (2 * s), x1 - W / (2 * s)))
        cy = float(np.clip(c[1], y0 + H / (2 * s), y1 - H / (2 * s)))
        return [round(cx, 1), round(cy, 1), round(s, 4)]

    seg, marcas, letreiros = [], [], []

    def cena(ang, est, ini, fim, de, para, curva="", tipo="foto", **extra):
        item = {"tipo": tipo, "angulo": ang, "estado": est, "ini": r2(ini), "fim": r2(fim),
                "camera": {"de": de, "para": para, "curva": curva}, "escuro": True}
        item.update(extra)
        seg.append(item)

    # ---------- 1) a objeção sobre o antes desfocado ----------
    abre0 = camera(A, "antes", ROSTO)
    abre1 = camera(A, "antes", ROSTO, mais=1.025)  # aproximação lenta enquanto a objeção está na tela
    foco = forte(2.8, 3.6, 3.2)          # a imagem entra em foco numa pancada perto de 3,2 s
    cam_foco = camera(A, "antes", ROSTO, mais=1.09)  # o foco vem com uma aproximação rápida (referência)
    cena(A, "antes", 0.0, foco, abre0, abre1, "linear", desfoque=[DESFOQUE, DESFOQUE])
    cena(A, "antes", foco, foco + 0.3, abre1, cam_foco, "sai", desfoque=[DESFOQUE, 0.0])  # foco + aproximação em 0,3 s

    # ---------- 2) uma área por vez, com a câmera parada sobre ela ----------
    itens_base = {ar: linhas_foco(ar, PA, lado, fx, u, frontal) for ar in areas}
    centro_rosto = PA[OVAL, :2].mean(0)
    GRANDES = {"mandibula", "temporas", "terco_medio", "botox"}  # áreas compridas pedem menos aproximação

    def cam_area(ar):
        """A câmera chega perto da área (meio caminho entre o rosto e ela), como na referência."""
        pts = np.array([q for it in itens_base[ar] for q in it["pontos"]])
        c = 0.45 * centro_rosto + 0.55 * pts.mean(0)
        alt = float(np.linalg.norm(PA[10, :2] - PA[152, :2]))
        c[1] = min(c[1] + 0.10 * alt, centro_rosto[1] + 0.20 * alt)  # sem parede sobrando em cima nem cabelo cortado
        return camera(A, "antes", ROSTO, c, 1.13 if ar in GRANDES else 1.2)

    n = len(areas)
    MOVE, ZOOM_OUT = 0.45, 0.6
    inicio_areas = foco + 0.3 + 0.5   # assenta na primeira área em 0,5 s
    natural = 1.9
    if corte_alvo is not None:  # folga para os acentos que puxam cada parada para a pancada
        disponivel = corte_alvo - inicio_areas - ZOOM_OUT - 0.35 - 0.25 - MOVE * (n - 1)
        segura = disponivel / n
        if segura < 1.3:
            avisos.append("o momento alto da música vem cedo para tantas áreas: as áreas ficaram mais rápidas")
        segura = float(np.clip(segura, 1.1, 2.8))
    else:
        segura = natural
    cams = [cam_area(ar) for ar in areas]
    cena(A, "antes", foco + 0.3, inicio_areas, cam_foco, cams[0], "")
    t = inicio_areas
    for i, ar in enumerate(areas):
        ini = t  # a parada começa onde o movimento terminou (cenas sempre emendadas)
        fim_h = ini + (segura + (0.25 if i == n - 1 else 0.0))
        if i < n - 1:
            fim_h = acento(fim_h - 0.2, fim_h + 0.2, fim_h)
        cam = cams[i]
        cena(A, "antes", ini, fim_h, cam, cam, "linear")
        itens = []
        for it in itens_base[ar]:
            itens.append(dict(it, pontos=[na_tela(q, cam) for q in it["pontos"]], **LINHA))
            if it.get("bolinhas"):
                itens[-1]["raio"] = round(it["raio"] * cam[2], 1)
        marcas.append({"ini": r2(ini + 0.06), "fim": r2(fim_h), "itens": itens, "area": ar, "crescer": 0.55})
        letreiros.append({"area": ar, "linhas": [x.strip() for x in textos[ar].split("|") if x.strip()],
                          "papel": "rotulo_foco", "ini": r2(ini + 0.5), "fim": r2(fim_h), "entra": 0.3, "sai": 0.0,
                          "_tracos": [it["pontos"] for it in itens], "_cam": cam})
        if i < n - 1:
            prox = acento(fim_h + MOVE - 0.12, fim_h + MOVE + 0.12, fim_h + MOVE)  # a linha nova entra na pancada
            cena(A, "antes", fim_h, prox, cam, cams[i + 1], "")
            t = prox
        else:
            t = fim_h

    # ---------- 3) recua para o rosto inteiro e funde no depois (no momento alto) ----------
    cam_inteiro = camera(A, "antes", ROSTO, mais=1.02)
    cena(A, "antes", t, t + ZOOM_OUT, cams[-1], cam_inteiro, "")
    t += ZOOM_OUT
    if corte_alvo is not None and corte_alvo >= t + 0.05:
        corte = corte_alvo
    else:
        if corte_alvo is not None:
            avisos.append("as áreas não couberam antes do momento alto: a fusão para o depois ficou fora dele")
        corte = forte(t + 0.1, t + 0.6, t + 0.15)
    if corte > t:
        cena(A, "antes", t, corte, cam_inteiro, cam_inteiro, "linear")
    cam_dep0 = camera(A, "depois", ROSTO, mais=1.03)
    cam_dep1 = camera(A, "depois", ROSTO, mais=1.07)
    cena(A, "antes", corte, corte + 0.55, cam_inteiro, cam_dep0, "linear", tipo="fusao")
    t = corte + 0.55
    resposta_fim = corte + 0.08

    # ---------- 4) mergulhos no escuro: o outro ângulo e a volta ao primeiro ----------
    def mergulho(ang_de, est_de, cam_de, ang_para, est_para, cam_para, quando):
        cena(ang_de, est_de, quando - 0.25, quando, cam_de, cam_de, "linear", escurecer=[1.0, 0.06])
        cena(ang_para, est_para, quando, quando + 0.25, cam_para, cam_para, "linear", escurecer=[0.06, 1.0])

    d1 = forte(t + 1.6, t + 2.4, t + 1.9)
    cena(A, "depois", t, d1 - 0.25, cam_dep0, cam_dep1, "linear")
    blocos = [(B, 1.2, 1.9), (A, 1.0, None)] if B else [(A, 1.1, None)]
    atual = (A, "depois", cam_dep1)
    for ang, antes_dur, depois_dur in blocos:
        ca0 = camera(ang, "antes", ROSTO)
        ca1 = camera(ang, "antes", ROSTO, mais=1.025)
        cd0 = camera(ang, "depois", ROSTO, mais=1.025)
        cd1 = camera(ang, "depois", ROSTO, mais=1.065)
        mergulho(*atual, ang, "antes", ca0, d1)
        f = forte(d1 + 0.25 + antes_dur - 0.3, d1 + 0.25 + antes_dur + 0.3, d1 + 0.25 + antes_dur)
        cena(ang, "antes", d1 + 0.25, f, ca0, ca1, "linear")
        dur_f = 0.4 if depois_dur else 0.45
        cena(ang, "antes", f, f + dur_f, ca1, cd0, "linear", tipo="fusao")
        if depois_dur:
            d2 = forte(f + dur_f + depois_dur - 0.3, f + dur_f + depois_dur + 0.3, f + dur_f + depois_dur)
            cena(ang, "depois", f + dur_f, d2 - 0.25, cd0, cd1, "linear")
            atual, d1 = (ang, "depois", cd1), d2
        else:
            fim = forte(f + dur_f + 2.0, f + dur_f + 2.6, f + dur_f + 2.2)  # 2 s de depois para o @
            cena(ang, "depois", f + dur_f, fim, cd0, cd1, "linear")

    # ---------- textos ----------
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
        # linhas equilibradas: a menor largura que mantém o mesmo número de linhas (nada de palavra sozinha)
        lo, hi = larg * 0.4, larg
        for _ in range(18):
            mid = (lo + hi) / 2
            if len(guloso(mid)) <= len(base):
                hi = mid
            else:
                lo = mid
        return guloso(hi)

    gancho = (getattr(a, "gancho", None) or GANCHO_PADRAO).strip().strip("\"“”")
    resposta = (getattr(a, "resposta", None) or RESPOSTA_PADRAO).strip()
    tam = FONTES["frase_foco"][1]
    lg = quebra(f"“{gancho}”", "frase_foco", W * 0.58)  # 3 linhas estreitas, como na referência
    lr = quebra(resposta, "frase_foco", W * 0.78)
    passo = tam * 1.08
    letreiros.insert(0, {"linhas": lg, "papel": "frase_foco", "brilho": True, "ini": 0.25, "fim": r2(foco),
                         "entra": 0.4, "sai": 0.0, "centro_topo": [W / 2, round(H * 0.43 - passo * len(lg) / 2, 1)]})
    # a resposta fica embaixo, sobre o pescoço, sem cobrir o queixo e acima da legenda do Reels
    queixo_tela = max(na_tela(PA[152, :2], c)[1] for c in [cam_foco, cam_inteiro] + cams)
    topo_r = max(H * 0.715, queixo_tela + 0.03 * H)
    topo_r = min(topo_r, H * 0.81 - passo * len(lr))
    if topo_r < queixo_tela + 0.01 * H:
        avisos.append("a resposta ficou perto do queixo em alguma área: confira na prévia")
    letreiros.insert(1, {"linhas": lr, "papel": "frase_foco", "brilho": True, "ini": r2(foco + 0.18), "fim": r2(resposta_fim),
                         "entra": 0.15, "sai": 0.2, "centro_topo": [W / 2, round(topo_r, 1)]})
    if len(lg) > 4 or len(lr) > 2:
        avisos.append("frase longa: a objeção passou de 4 linhas ou a resposta de 2; encurte o --gancho ou a --resposta")

    # rótulos: perto da linha, sem cobrir olhos, nariz, boca, a própria linha nem a resposta
    caixa_resp = (W * 0.08, topo_r - 10, W * 0.92, topo_r + passo * len(lr) + 10)
    for l in letreiros:
        if l.get("papel") != "rotulo_foco":
            continue
        if l["area"] == botox.AREA:  # a palavra na própria testa
            cx, cy = na_tela(botox.centro_texto(PA), l["_cam"])
            l["centro_topo"] = [cx, round(cy - FONTES["rotulo_foco"][1] * 0.55, 1)]
            del l["_tracos"], l["_cam"]
            continue
        l["centro_topo"] = lugar_rotulo(l.pop("_tracos"), l["linhas"], PA, l.pop("_cam"), u, caixa_resp)

    fim = seg[-1]["fim"]
    return {"estilo": "foco", "angulos": [A] + ([B] if B else []), "marcas": marcas, "letreiros": letreiros,
            "segmentos": seg, "areas": areas, "avisos": avisos,
            "eventos": {"fim": r2(fim), "saida": r2(fim), "corte": r2(corte), "foco": r2(foco)},
            "final": a.final, "final_topo": round(H * 0.74, 1),
            "musica_embutida": bool(estado.get("musica")) and estado["musica"].get("origem") != "app"}


def lugar_rotulo(tracos, linhas, P, cam, u, caixa_resp):
    """Centro-topo do rótulo: abaixo de uma ponta da linha (como na referência), ou ao lado dela; o que
    menos encosta em olhos, nariz, boca, queixo, na própria linha, na resposta e nas zonas do Reels."""
    f = fonte("rotulo_foco")
    tam = FONTES["rotulo_foco"][1]
    lw = max(f.getlength(x) for x in linhas)
    lh = entrelinha("rotulo_foco") * len(linhas)
    tracos = [np.array(tr, float) for tr in tracos]
    pontas = np.vstack(tracos)
    q = np.vstack([np.linspace(a_, b_, 24) for tr in tracos for a_, b_ in zip(tr[:-1], tr[1:])])  # a linha inteira, não só os vértices
    x0, y0 = q.min(0)
    x1, y1 = q.max(0)
    s = cam[2]
    feic = []
    for idx in FEICOES:
        fp = np.array([na_tela(P[i, :2], cam) for i in idx])
        feic.append((*(fp.min(0) - 0.12 * u * s), *(fp.max(0) + 0.12 * u * s)))
    gap = 20
    cands = [(pontas[0][0], pontas[0][1] + gap), (pontas[-1][0], pontas[-1][1] + gap), ((x0 + x1) / 2, y1 + gap),
             (x0 - lw / 2 - gap, (y0 + y1) / 2 - lh / 2), (x1 + lw / 2 + gap, (y0 + y1) / 2 - lh / 2),
             ((x0 + x1) / 2, y0 - lh - gap)]
    cands += [(tr[:, 0].mean() + d, tr[:, 1].max() + gap) for tr in tracos for d in (0, -40, 40)]  # embaixo de cada linha
    melhor, nota_m = None, None
    for cx, topo in cands:
        b = (cx - lw / 2, topo, cx + lw / 2, topo + lh)
        nota = 0.0
        nota += 40 * sum(sobrepoe(b, fb, 4) for fb in feic) / (lw * lh)
        nota += 40 * sobrepoe(b, caixa_resp) / (lw * lh)
        dentro = ((q[:, 0] > b[0] - 6) & (q[:, 0] < b[2] + 6) & (q[:, 1] > b[1] - 6) & (q[:, 1] < b[3] + 6)).mean()
        nota += 60 * dentro
        if b[0] < W * MARGEM_LATERAL or b[2] > W * (1 - MARGEM_LATERAL) or b[1] < H * 0.09:
            nota += 25
        nota += 25 * sum(sobrepoe(b, (zx0 * W, zy0 * H, zx1 * W, zy1 * H)) for zx0, zy0, zx1, zy1 in ZONAS) / (lw * lh)
        nota += 0.002 * abs(topo - y1)  # empate: o mais perto da linha
        if nota_m is None or nota < nota_m:
            melhor, nota_m = (cx, topo), nota
    cx = float(np.clip(melhor[0], W * MARGEM_LATERAL + lw / 2, W * (1 - MARGEM_LATERAL) - lw / 2))
    return [round(cx, 1), round(float(melhor[1]), 1)]
