"""Estilo "roleta" (~6 s): o antes e o depois se alternam em corte seco, muito rápido no começo e cada vez mais devagar,
até parar no depois, como uma roleta. Os olhos ficam no mesmo lugar nas duas fotos, e uma frase curta fica embaixo do
queixo o vídeo inteiro. Nada se mexe, nada entra com fade.

Medido quadro a quadro num vídeo de referência (17/12/2026, 6,2 s, 34 cenas). A música dele é o som de uma roleta
desacelerando, mas as trocas não caíam nos estalos: aqui cada estalo é uma troca (ver batidas.freio). Com uma música
comum, as trocas seguem frações da batida e a última cai no momento alto.
Chamado pelo plano.py com --estilo roleta. Não usa áreas.
"""
import math

import numpy as np

from comum import FONTES, FPS, H, W
from mapa import limites_da_foto
from ritmo import ZOOM, ZOOM_MAX, Musica, deslocar, hora_do_depois

FRASE = ["Rejuvenescer sem", "mudar quem você é"]
FRASE_TOPO, FRASE_FIM = 0.735, 0.818  # entre o queixo e a legenda do Reels (fração da altura)
ROSTO = 0.50      # da testa ao queixo, na altura da tela
OLHOS = 0.365     # a altura dos olhos na tela, a mesma nas duas fotos
RAPIDA = 2        # quadros de cada foto no giro mais rápido
PARADA = 0.5      # o mínimo de tempo parado no depois, quando a faixa acaba logo
RESULTADO = 2.4   # o depois, quando a faixa continua
# quantos quadros cada foto fica na referência: vale quando não há música
MODELO = [2] * 15 + [4] * 8 + [6] * 3 + [8] * 2 + [12] * 2 + [14, 12, 18]


def olhos(P):
    """O centro dos dois olhos (a íris, se o detector deu) na foto."""
    P = np.asarray(P, float)
    if len(P) >= 478:
        return P[468, :2], P[473, :2]
    return (P[33, :2] + P[133, :2]) / 2, (P[263, :2] + P[362, :2]) / 2


def cameras(ang):
    """(câmera do antes, câmera do depois): os olhos caem no mesmo ponto da tela, do mesmo tamanho, e as duas fotos
    cobrem a tela inteira. É o que faz a troca parecer o mesmo rosto mudando, e não duas fotos pulando."""
    PA = np.array(ang["pontos_antes"], float)
    PD = np.array(ang["pontos_depois"] if ang["pontos_depois"] is not None else ang["pontos_antes"], float)
    (a1, a2), (d1, d2) = olhos(PA), olhos(PD)
    ma, md = (a1 + a2) / 2, (d1 + d2) / 2
    igual = float(np.clip(np.linalg.norm(a2 - a1) / (np.linalg.norm(d2 - d1) + 1e-9), 0.94, 1.06))
    la, ld = limites_da_foto(ang["antes"]), limites_da_foto(ang["depois"])
    s = ROSTO * H / float(np.linalg.norm(PA[10, :2] - PA[152, :2]))
    nariz = float(PA[1, 0])
    for _ in range(40):
        faixa = [[], []]
        for (x0, y0, x1, y1), m, z in ((la, ma, s), (ld, md, s * igual)):
            faixa[0].append((W - (x1 - m[0]) * z, (m[0] - x0) * z))
            faixa[1].append((H - (y1 - m[1]) * z, (m[1] - y0) * z))
        lim = [(max(f[0] for f in e), min(f[1] for f in e)) for e in faixa]
        if all(a <= b for a, b in lim):
            break
        s *= 1.02  # a foto ainda não cobre a tela: aproxima um pouco
    quer = (W / 2 + (float(ma[0]) - nariz) * s * 0.5, OLHOS * H)  # entre os olhos e o nariz, no meio da tela
    tx, ty = (float(np.clip(q, a, b)) if a <= b else (a + b) / 2 for q, (a, b) in zip(quer, lim))
    cam = lambda m, z: [round(float(m[0] - (tx - W / 2) / z), 2), round(float(m[1] - (ty - H / 2) / z), 2), round(z, 4)]
    return cam(ma, s), cam(md, s * igual)


def da_roleta(estalos, dur):
    """(quadros das trocas, fim): um estalo, uma troca. Onde eles são mais rápidos que o giro, o giro continua sozinho."""
    q = lambda t: int(round(t * FPS))
    fim = int(math.floor(round(dur * FPS, 3)))
    uteis = [q(t) for t in estalos if fim - q(t) >= PARADA * FPS]
    trocas = [uteis[-1]]
    for x in uteis[-2::-1]:
        if trocas[0] - x < RAPIDA:
            break
        trocas.insert(0, x)
    return girar(trocas), min(fim, trocas[-1] + q(RESULTADO))


def girar(trocas):
    """Completa para trás, até o começo do vídeo, com o giro mais rápido."""
    while trocas[0] > RAPIDA:
        trocas.insert(0, trocas[0] - RAPIDA)
    return trocas


def na_batida(corte, pulso):
    """Música comum: as trocas contam para trás a partir do depois, em batidas e depois em metades, quartos e oitavos."""
    while pulso > 0.8:
        pulso /= 2
    while pulso < 0.4:
        pulso *= 2
    t, trocas = corte, [int(round(corte * FPS))]
    for parte in [1.0] * 4 + [0.5] * 4 + [0.25] * 8:
        t -= parte * pulso
        x = int(round(t * FPS))
        if x < RAPIDA:
            break
        trocas.insert(0, x)
    return girar(trocas)


def montar(estado, a, cfg):
    angs = estado["ordem_angulos"]
    A = "frente" if "frente" in angs else angs[0]  # a referência é de frente
    ang = estado["angulos"][A]
    if ang["pontos_antes"] is None:
        raise SystemExit(f"Sem pontos do rosto em {A}: o estilo roleta precisa deles para pôr os olhos no mesmo lugar.")
    avisos = []
    if A != "frente":
        avisos.append("sem foto de frente: funciona, mas este estilo rende mais com o rosto de frente")

    # ---------- tempos, em quadros ----------
    m = estado.get("musica")
    inicio, som = 0.0, "sem música"
    estalos = (m or {}).get("freio") or []
    if estalos:
        som = "roleta"
        if estalos[0] > 1.0:  # a gravação começa antes da roleta
            inicio = round(estalos[0], 3)
        trocas, fim = da_roleta([t - inicio for t in estalos], m["duracao"] - inicio)
    elif m and m.get("batidas"):
        som = "batida"
        inicio, corte = hora_do_depois(m, 5.4, getattr(a, "virada", None))
        dela = deslocar(m, inicio) if inicio else m
        if dela["duracao"] - corte < 1.2:  # faixa curta: ela toca uma vez, e o vídeo cabe nela
            inicio, dela = 0.0, m
            c = [b for b in Musica(m).batidas if b >= 2.0 and m["duracao"] - b >= 1.2]
            if not c:
                raise SystemExit(f"a faixa tem só {m['duracao']:.0f} s: peça um trecho de 8 s ou mais.")
            corte = max(c)
        mus = Musica(dela)
        pulso, fase, _ = mus.grade(corte, corte + 2.0)
        trocas = na_batida(corte + fase, pulso)
        fim = min(int(dela["duracao"] * FPS), trocas[-1] + int(round(max(RESULTADO, 4 * pulso) * FPS)))
    else:
        trocas = [int(x) for x in np.cumsum(MODELO)]
        fim = trocas[-1] + int(RESULTADO * FPS)
        avisos.append("sem música: o tempo é o da referência. Este estilo rende muito mais com um som de roleta parando")
    if getattr(a, "duracao", None):  # o tamanho pedido muda só o tempo parado no resultado
        from duracao import segundos
        quer = int(round(segundos(a.duracao) * FPS))
        limite = int((m["duracao"] - inicio) * FPS) if m and m.get("origem") != "app" else 10 ** 9
        fim = min(max(quer, trocas[-1] + int(PARADA * FPS)), limite)
        if abs(fim - quer) > 3:
            avisos.append(f"o vídeo fica com {fim / FPS:.1f} s: a roleta e a música mandam no tempo")
    if len(trocas) % 2 == 0:  # começa sempre no antes e para sempre no depois
        trocas.pop(0)
    if trocas[0] < RAPIDA:  # a primeira foto (a capa) nunca passa num quadro só
        trocas = trocas[2:]

    # ---------- as fotos ----------
    cam = dict(zip(("antes", "depois"), cameras(ang)))
    tempo = lambda q: math.floor(q / FPS * 1000) / 1000
    marcos = [0] + trocas + [fim]
    seg = []
    for j, (x, y) in enumerate(zip(marcos, marcos[1:])):
        est = "depois" if j % 2 else "antes"
        de = cam[est]
        para = de
        if j == len(marcos) - 2 and y - x >= 1.5 * FPS:  # o resultado parado bastante tempo: aproxima bem devagar
            para = [de[0], de[1], round(de[2] * min(1 + ZOOM * (y - x) / FPS, ZOOM_MAX), 4)]
        seg.append({"tipo": "foto", "angulo": A, "estado": est, "ini": tempo(x), "fim": tempo(y),
                    "camera": {"de": de, "para": para, "curva": "linear"}})

    # ---------- a frase ----------
    from render import largura_contornada, quebrar
    papel = "frase_roleta"
    if a.gancho:
        linhas = [x.strip() for x in a.gancho.split("|") if x.strip()]
        if len(linhas) == 1:
            linhas = quebrar(linhas[0], papel, W * 0.80)
    else:
        linhas = list(FRASE)
    passo = FONTES[papel][1] * 0.92
    alt = passo * len(linhas)
    P = np.array(ang["pontos_antes"], float)
    queixo = (float(P[152, 1]) - cam["antes"][1]) * cam["antes"][2] + H / 2
    topo = max(H * FRASE_TOPO, queixo + 0.018 * H)
    topo = min(topo, H * FRASE_FIM - alt)
    if len(linhas) > 2 or max(largura_contornada(x, papel) for x in linhas) > W * 0.86:
        avisos.append("frase longa: use duas linhas curtas no --gancho (| quebra a linha)")
    if topo < queixo:
        avisos.append("a frase encosta no queixo: encurte o --gancho")
    letreiros = [{"linhas": linhas, "papel": papel, "contornado": True, "ini": 0.0, "fim": tempo(fim) + 1, "fade": 0,
                  "centro_topo": [W / 2, round(topo, 1)]}]

    corte, fim = tempo(trocas[-1]), round(fim / FPS, 3)
    return {"estilo": "roleta", "angulos": [A], "segmentos": seg, "letreiros": letreiros, "anotacoes": [],
            "eventos": {"fim": fim, "saida": fim, "corte": corte}, "som": som, "trocas": [tempo(x) for x in trocas],
            "final": a.final, "final_topo": round(H * 0.105, 1), "musica_inicio": round(inicio, 3), "musica_saida": 0.08,
            "musica_embutida": bool(m) and m.get("origem") != "app", "avisos": avisos, "areas": []}
