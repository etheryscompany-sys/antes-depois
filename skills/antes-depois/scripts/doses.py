"""Estilo "doses" (~20–26 s): mapa de doses no rosto inteiro, limpo. Antes de frente (ao vivo, se for
vídeo; foto com um recuo lento) → o quadro para e as doses entram uma a uma, em pares simétricos, direto
sobre cada área (só texto branco, sem linhas nem setas) → somem e corte seco na batida para o depois de
frente → antes e depois do outro ângulo em cortes secos → close final no depois. O @ no fim, se houver.

Medido num sexto vídeo de referência (02/12/2026, 26 s, só música): o vídeo fica congelado enquanto as
doses estão na tela, cada dose entra com fade de ~0,4 s, e os cortes caem nas batidas.
Chamado pelo plano.py com --estilo doses. Nunca invente dose: sem dose, a área mostra o nome.
"""
import numpy as np

import botox
from comum import FONTES, H, W, fonte
from mapa import APELIDOS_MAPA, dose_padrao, lado_frente, na_tela
from plano import FEICOES, OVAL

# de cima para baixo (a ordem em que as doses entram)
ORDEM = ["botox", "testa", "glabela", "pes_de_galinha", "temporas", "olheira", "nariz", "terco_medio", "bigode_chines",
         "labios", "marionete", "mandibula", "queixo"]
PARES = {"pes_de_galinha", "temporas", "olheira", "terco_medio", "bigode_chines", "marionete", "mandibula"}
NOMES = {"botox": botox.TEXTO, "testa": "Testa", "glabela": "Glabela", "pes_de_galinha": "Pés de galinha", "temporas": "Têmporas",
         "olheira": "Olheiras", "nariz": "Nariz", "terco_medio": "Maçãs", "bigode_chines": "Bigode chinês",
         "labios": "Lábios", "marionete": "Marionete", "mandibula": "Mandíbula", "queixo": "Queixo"}
APELIDOS = dict(APELIDOS_MAPA, **{"glabela": "glabela", "entre as sobrancelhas": "glabela", "testa": "testa",
                                  "pes de galinha": "pes_de_galinha", "pés de galinha": "pes_de_galinha",
                                  "pes_de_galinha": "pes_de_galinha", "temporas": "temporas", "têmporas": "temporas",
                                  "toxina": "botox", "toxina botulínica": "botox", "toxina botulinica": "botox"})
LADOS = {"R": dict(olho=[33, 133, 145], borda=127, canto=33, maca=(123, 147), ala=129, boca=61, angulo=172, face=234),
         "L": dict(olho=[263, 362, 374], borda=356, canto=263, maca=(352, 376), ala=358, boca=291, angulo=397, face=454)}


def ponto(area, P, ld, u):
    """Onde a dose fica, no espaço do quadro: em cima da área, como na referência."""
    p = lambda i: P[i, :2].astype(float)
    L = LADOS[ld]
    fora = -1.0 if p(L["borda"])[0] < p(1)[0] else 1.0  # para que lado fica a borda do rosto
    olho_y = p(L["canto"])[1]
    if area in ("botox", "testa"):
        return p(151) + [0, -0.2 * u]
    if area == "glabela":
        return (p(107) + p(336)) / 2 + [0, -0.4 * u]
    if area == "pes_de_galinha":
        return p(L["canto"]) + [fora * 0.95 * u, 0.1 * u]
    if area == "temporas":
        return np.array([p(L["borda"])[0] - fora * 0.35 * u, olho_y])
    if area == "olheira":  # logo abaixo da pálpebra, como o "1,5 ml" da referência
        return np.array([p(L["olho"][2])[0] + fora * 0.15 * u, p(L["olho"][2])[1] + 0.6 * u])
    if area == "terco_medio":  # mais para fora e na altura da base do nariz, como o "3 ml" da referência
        x = p(L["maca"][0])[0] + (p(L["face"])[0] - p(L["maca"][0])[0]) * 0.25
        return np.array([x, p(2)[1] - 0.1 * u])
    if area == "bigode_chines":
        return (p(L["ala"]) + p(L["boca"])) / 2 + [fora * 0.55 * u, 0]
    if area == "marionete":
        return p(L["boca"]) + [fora * 0.35 * u, 0.8 * u]
    if area == "mandibula":
        return p(L["angulo"]) + [-fora * 0.45 * u, -0.15 * u]
    if area == "labios":
        return p(291 if ld == "L" else 61) + [fora * 1.25 * u, 0]
    if area == "queixo":
        return (p(152) + p(200)) / 2
    if area == "nariz":
        return p(5)
    raise SystemExit(f"área desconhecida no estilo doses: {area}. Conhecidas: {', '.join(ORDEM)}")


def deslocar_musica(m, off):
    """Cópia da análise da música como se ela começasse 'off' segundos depois (tempos do vídeo)."""
    mv = lambda ts: [round(t - off, 3) for t in ts if t - off >= 0]
    n = dict(m)
    n["batidas"], n["compassos"] = mv(m.get("batidas", [])), mv(m.get("compassos", []))
    n["ataques"] = [[round(t - off, 3), f] for t, f in m.get("ataques", []) if t - off >= 0]
    n["volta_forte"] = None if m.get("volta_forte") is None else round(m["volta_forte"] - off, 3)
    return n


def escolher_virada(m, alvo_txt):
    """Qual momento alto usar: o mais forte (padrão), ou o que a pessoa escolheu ouvindo as opções
    (--virada A/B/C, um número 1, 2, 3, ou os segundos da faixa, como 21.1)."""
    altos = m.get("pontos_altos") or []
    if not alvo_txt:
        return altos[0][0] if altos else None
    t = str(alvo_txt).strip().upper()
    if t in ("A", "B", "C", "D", "E"):
        i = "ABCDE".index(t)
        return altos[i][0] if i < len(altos) else None
    if t.isdigit() and 1 <= int(t) <= len(altos):
        return altos[int(t) - 1][0]
    try:
        return float(t.replace(",", "."))
    except ValueError:
        raise SystemExit(f"--virada: use A, B, C ou os segundos da faixa (recebi '{alvo_txt}')")


def montar(estado, a, cfg):
    """Monta o plano e posiciona a música para o momento alto cair no corte para o depois. A música
    começa sempre no início de um compasso (começar no meio dele soa fora do tempo); quem se ajusta é o
    tempo do antes e das doses, para o depois cair exatamente no momento alto."""
    plano = montar_base(estado, a, cfg)
    m = estado.get("musica")
    if not m or not m.get("pontos_altos"):
        return plano
    pa = escolher_virada(m, getattr(a, "virada", None))
    if pa is None:
        return plano
    natural, dur = plano["eventos"]["corte"], plano["eventos"]["fim"]
    # início da música: um compasso que ponha o depois perto do tempo natural (de 1,2 s antes a 2,4 s depois)
    cps = [b for b in m.get("compassos", []) if b >= 0]
    opcoes = [b for b in cps if natural - 1.2 <= pa - b <= natural + 2.4]
    if pa - 0 <= natural + 2.4 and pa >= natural - 1.2:
        opcoes.append(0.0)  # começar do zero também é início de frase
    if not opcoes:
        plano["avisos"].append(f"o momento alto ({pa:.1f} s da faixa) vem cedo demais para este vídeo: o depois não cai nele")
        return plano
    inicio = min(opcoes, key=lambda b: abs((pa - b) - natural))
    corte_alvo = pa - inicio
    novo = montar_base(dict(estado, musica=deslocar_musica(m, inicio)), a, cfg, corte_alvo=corte_alvo)
    novo["musica_inicio"] = round(inicio, 3)
    novo["virada"] = round(pa, 3)
    novo["viradas_opcoes"] = [[c[0], c[1]] for c in m["pontos_altos"][:3]]
    if m["duracao"] - inicio < novo["eventos"]["fim"]:
        novo["avisos"].append("a música termina antes do vídeo e vai repetir: use uma faixa mais longa")
    return novo


def montar_base(estado, a, cfg, corte_alvo=None):
    from plano import encaixe
    angs = estado["ordem_angulos"]
    A = "frente" if "frente" in angs else angs[0]  # o mapa vai no rosto de frente
    outros = [x for x in angs if x != A][:1]       # um ângulo a mais (¾), como na referência
    P = estado["angulos"][A]["pontos_antes"]
    if P is None:
        raise SystemExit(f"Sem pontos do rosto em {A}: o estilo doses precisa deles.")
    P = np.array(P)
    lado, fx, frontal, u = lado_frente(P)
    snap, apos, volta = encaixe(estado)
    r2 = lambda x: round(float(x), 2)
    ident = [W / 2, H / 2, 1.0]
    areas = [APELIDOS.get(x.strip().lower(), x.strip().lower().replace(" ", "_")) for x in a.areas.split(",") if x.strip()]
    areas = sorted(dict.fromkeys(areas), key=lambda x: ORDEM.index(x) if x in ORDEM else len(ORDEM))
    desconhecidas = [x for x in areas if x not in ORDEM]
    if desconhecidas:
        raise SystemExit(f"área desconhecida no estilo doses: {', '.join(desconhecidas)}. Conhecidas: {', '.join(ORDEM)}")
    doses = {}
    for parte in (a.doses or "").split(";"):
        if "=" in parte:
            k, v = parte.split("=", 1)
            doses[APELIDOS.get(k.strip().lower(), k.strip().lower().replace(" ", "_"))] = v.strip()
    avisos, seg, letreiros = [], [], []

    forte = getattr(apos, "forte", apos)  # cortes e a parada no início do compasso
    # cada janela de corte cobre pelo menos um compasso inteiro, para sempre haver um início de compasso nela
    comp = 4 * float((estado.get("musica") or {}).get("pulso") or 0.6) * 1.05

    def limites(ang, est):
        """Onde a foto (ou o vídeo) original fica no quadro: a câmera nunca mostra além dela.
        O depois vem girado de leve para casar com o antes, então vale o retângulo de DENTRO da foto
        girada (a caixa de fora deixava a câmera recuar demais e aparecia o escuro em volta, 02/12)."""
        info = estado["angulos"][ang][est] if ang != "durante" else estado["durante"]
        w, h = info.get("tamanho") or [W, H]
        M = np.array(info.get("recorte") or [[1, 0, 0], [0, 1, 0]], float)
        (ex, ey), (dx, dy), (bx, by), (cx, cy) = (np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]], float) @ M.T)
        f = 2.0  # folga de 2 px para a interpolação não puxar a borda
        return max(ex, bx) + f, max(ey, dy) + f, min(dx, cx) - f, min(by, cy) - f

    def escala(Pp, alvo):
        """Escala para o rosto (testa ao queixo) ocupar 'alvo' da altura da tela (referência: 30–45%)."""
        alt = float(np.linalg.norm(Pp[10, :2] - Pp[152, :2])) * 1.12
        return alvo * H / max(alt, 1)

    def cameras(Pp, ang, est, inicio, razoes, teto):
        """Câmeras de uma cena pensadas para o material que temos: começa com o rosto em 'inicio' da
        altura da tela (ou o mais perto disso que a foto permitir, sem mostrar a borda dela) e segue as
        'razoes' de zoom do modelo, mas sem o rosto passar de 'teto' da altura: com foto apertada o
        movimento fica mais curto (mínimo 4%, para nunca ficar parado); com foto folgada, igual ao modelo."""
        x0, y0, x1, y1 = limites(ang, est)
        s_min = max(W / max(x1 - x0, 1), H / max(y1 - y0, 1))
        s0 = max(escala(Pp, inicio), s_min)
        s_teto = max(escala(Pp, teto), s0 * 1.04)
        rr = [r / min(razoes) for r in razoes]
        topo = max(rr)
        if topo > 1 and s0 * topo > s_teto:
            k = (s_teto / s0 - 1) / (topo - 1)
            rr = [1 + (r - 1) * k for r in rr]
        ov = Pp[OVAL, :2]
        alt = float(np.linalg.norm(Pp[10, :2] - Pp[152, :2]))
        out = []
        for r_ in rr:
            s_ = s0 * r_
            cx = float(np.clip(ov[:, 0].mean(), x0 + W / (2 * s_), x1 - W / (2 * s_)))
            cy = float(np.clip(ov[:, 1].mean() + 0.08 * alt, y0 + H / (2 * s_), y1 - H / (2 * s_)))
            out.append([round(cx, 1), round(cy, 1), round(s_, 4)])
        return out

    def pontos(ang, est):
        q = estado["angulos"][ang]["pontos_depois" if est == "depois" else "pontos_antes"]
        return np.array(q if q is not None else estado["angulos"][ang]["pontos_antes"])

    def cena(ang, est, ini, fim, inicio, razoes, teto, curva=""):
        """Uma cena com um movimento só, suave (aproxima ou recua), do jeito que fica bonito com o material."""
        info = estado["angulos"][ang][est]
        de, para = cameras(pontos(ang, est), ang, est, inicio, razoes, teto)
        item = {"tipo": "video" if info.get("tipo") == "video" else "foto", "angulo": ang, "estado": est,
                "ini": r2(ini), "fim": r2(fim), "camera": {"de": de, "para": para, "curva": curva}, "escuro": True}
        seg.append(item)

    # 1) antes de frente: o rosto sozinho ~5 s, com zoom de entrada de 22% que assenta quando as doses começam
    t_doses = forte(4.4, 5.6, 5.0)  # compasso perto de 5 s; se não houver, a batida
    if corte_alvo is not None:  # o depois tem hora marcada (o momento alto): as doses cabem antes dela
        n_grupos = len(dict.fromkeys(areas))
        limite = corte_alvo - 2.3 - 0.45 * max(n_grupos - 1, 0)
        if t_doses > limite:
            t_doses = max(2.4, apos(limite - 0.5, limite, limite))
    # entrada: aproxima até o quadro das doses (modelo: +23%), sem o rosto passar de 55% da altura (as doses
    # das têmporas e do queixo precisam de espaço)
    cam_ini, cam_doses = cameras(P, A, "antes", 0.36, [1.0, 1.24], 0.55)
    info = estado["angulos"][A]["antes"]
    if info.get("tipo") == "video":  # ao vivo, terminando no quadro em que o rosto foi medido
        fim_src = info["quadro_usado"] / info["fps"]
        seg.append({"tipo": "video", "angulo": A, "estado": "antes", "ini": 0.0, "fim": r2(t_doses),
                    "camera": {"de": cam_ini, "para": cam_doses}, "src_ini": round(fim_src - t_doses, 3),
                    "src_fim": round(fim_src, 3), "escuro": True})
    else:
        seg.append({"tipo": "foto", "angulo": A, "estado": "antes", "ini": 0.0, "fim": r2(t_doses),
                    "camera": {"de": cam_ini, "para": cam_doses}, "escuro": True})

    # 2) doses, uma a uma (pares juntos), de cima para baixo, no rosto já ampliado e parado
    papel = "dose_rosto"
    f = fonte(papel)
    alt = FONTES[papel][1] * 1.15
    caixas = []
    feic = [(*(P[idx, :2].min(0) - 0.08 * u), *(P[idx, :2].max(0) + 0.08 * u)) for idx in FEICOES[:4]]  # olhos, nariz, boca
    feic = [(*na_tela(fb[:2], cam_doses), *na_tela(fb[2:], cam_doses)) for fb in feic]
    t = t_doses  # a primeira dose entra junto com a parada, na batida
    for ar in areas:
        bruto = doses.get(ar)
        if ar == botox.AREA:
            txt = botox.texto(bruto)
        elif bruto:
            txt = dose_padrao(bruto) if bruto[:1].isdigit() else bruto
        else:
            txt = NOMES[ar]
            avisos.append(f"{ar}: sem dose, aparece o nome da área (informe em --doses)")
        por_lado = txt.endswith(" por lado")
        if por_lado:
            txt = txt[: -len(" por lado")]
        quantidade = txt[:1].isdigit()  # "Toxina" (nome, não quantidade) vai nos dois lados
        if ar in PARES and frontal:
            lados = ["R", "L"] if (por_lado or not quantidade) else [("L" if P[LADOS["L"]["borda"], 0] > P[1, 0] else "R")]
            if quantidade and not por_lado:
                avisos.append(f"{ar}: dose sem 'por lado' aparece de um lado só (se for por lado, escreva 'por lado')")
        else:
            lados = [lado]
        larg = f.getlength(txt)
        toca = lambda b, lista: any(min(b[2], c[2]) > max(b[0], c[0]) and min(b[3], c[3]) > max(b[1], c[1]) for c in lista)
        caixa = lambda q, m=0: (q[0] - larg / 2 - m, q[1] - alt / 2 - m / 2, q[0] + larg / 2 + m, q[1] + alt / 2 + m / 2)
        nariz_x = na_tela(P[1, :2], cam_doses)[0]
        qs = [np.array(na_tela(ponto(ar, P, ld, u), cam_doses), float) for ld in lados]
        # o par anda junto (fica simétrico): se encostar em olho, nariz ou boca, as áreas da lateral
        # (pés de galinha, têmporas) vão para fora; as outras descem...
        lateral = ar in ("pes_de_galinha", "temporas")
        for _ in range(12):
            if not any(toca(caixa(q), feic) for q in qs):
                break
            qs = [q + ([(8 if q[0] >= nariz_x else -8), 0] if lateral else [0, 8]) for q in qs]
        # ...e se afasta para fora do rosto até não encostar em outra dose
        for _ in range(14):
            if not any(toca(caixa(q, 12), caixas) for q in qs):
                break
            qs = [q + [(10 if q[0] >= nariz_x else -10), 6] for q in qs]
        for q in qs:
            q[0] = float(np.clip(q[0], W * 0.07 + larg / 2, W * 0.93 - larg / 2))
            caixas.append(caixa(q, 12))
            letreiros.append({"linhas": [txt], "papel": papel, "ini": r2(t), "centro_topo": [round(float(q[0]), 1),
                              round(float(q[1] - alt / 2), 1)], "entra": 0.38, "sai": 0.3, "area": ar, "realce": 0.62})
        acento = getattr(apos, "acento", apos)
        t = acento(t + 0.36, t + 0.7, t + 0.45)  # uma dose (ou par) a cada ~0,45 s, na pancada mais perto
    ultima = letreiros[-1]["ini"] if letreiros else t_doses
    corte = forte(ultima + 1.8, ultima + 3.4, ultima + 2.6)  # ~2,7 s depois da última, como na referência
    if corte_alvo is not None and corte_alvo >= ultima + 1.2:
        corte = corte_alvo  # o depois aparece no momento alto da música
    for l in letreiros:
        l["fim"] = r2(corte - 0.1)
    seg.append({"tipo": "foto", "angulo": A, "estado": "antes", "ini": r2(t_doses), "fim": r2(corte),
                "camera": {"de": cam_doses, "para": cam_doses, "curva": "linear"}, "escuro": True})
    # a imagem não escurece com as doses (o modelo não escurece: o vídeo dele é que é escuro); o
    # contraste vem de uma sombra pequena e macia atrás de cada letra
    sombra = None

    # 3) depois de frente: aproxima e recua devagar; 4) o outro ângulo: o antes aproxima, o depois recua
    #    e volta; 5) close final no depois. Durações da referência (5,4 s, 2,9 s, 5 s, 2,5 s).
    fim_dep = forte(corte + 4.6, corte + 6.2, corte + 5.4)
    cena(A, "depois", corte, fim_dep, 0.40, [1.0, 1.18], 0.6, "sai")  # aproxima devagar e assenta
    t = fim_dep
    for ang in outros:
        f_ant = forte(t + 2.1, t + 3.7, t + 2.9)
        cena(ang, "antes", t, f_ant, 0.39, [1.0, 1.2], 0.6)  # aproxima
        f_dep = forte(f_ant + 4.2, f_ant + 5.8, f_ant + 5.0)
        cena(ang, "depois", f_ant, f_dep, 0.39, [1.18, 1.0], 0.6)  # recua: o resultado vai se mostrando inteiro
        t = f_dep
    PD = pontos(A, "depois")
    c1, c2 = cameras(PD, A, "depois", 0.52, [1.0, 1.05], 0.72)  # close final: o rosto em ~54% da altura
    fim = forte(t + 1.8, t + 3.4, t + 2.6)
    info_d = estado["angulos"][A]["depois"]
    seg.append({"tipo": "video" if info_d.get("tipo") == "video" else "foto", "angulo": A, "estado": "depois",
                "ini": r2(t), "fim": r2(fim), "camera": {"de": c1, "para": c2, "curva": "linear"}, "escuro": True})

    if len(letreiros) > 16:
        avisos.append("muitas doses: o rosto fica carregado; considere juntar áreas")
    return {"estilo": "doses", "angulos": [A] + outros, "segmentos": seg, "letreiros": letreiros, "anotacoes": [],
            "eventos": {"fim": r2(fim), "saida": r2(fim), "corte": r2(corte), "doses": r2(t_doses)}, "sombra": sombra,
            "final": a.final, "final_topo": round(H * 0.74, 1),
            "musica_embutida": bool(estado.get("musica")) and estado["musica"].get("origem") != "app",
            "avisos": avisos, "areas": areas}
