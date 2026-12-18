"""Acha os ataques fortes, o período da batida e a maior queda-e-volta da música.

Uso: python batidas.py <pasta do caso> [arquivo] [--app]
Sem arquivo, usa a primeira música da pasta (ou a da configuração). Grava em estado.json → musica.
--app: a música vai ser escolhida no Instagram. O arquivo é uma gravação de tela do app tocando
a faixa (serve só para marcar as batidas); o vídeo sai sem música embutida.
"""
import subprocess
import sys
from pathlib import Path

import numpy as np

from comum import EXT_AUDIO, EXT_VIDEO, ffmpeg, gravar_json, ler_config, ler_json, pasta_trabalho, utf8

SR, HOP = 22050, 0.02


def ler_audio(caminho):
    cmd = [ffmpeg(), "-v", "error", "-i", str(caminho), "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


def analisar(x):
    hop, win = int(SR * HOP), 1024
    n = len(x) // hop
    spec = np.empty((n, win // 2 + 1), np.float32)
    jan = np.hanning(win).astype(np.float32)
    for i in range(n):
        seg = x[i * hop:i * hop + win]
        if len(seg) < win:
            seg = np.pad(seg, (0, win - len(seg)))
        spec[i] = np.abs(np.fft.rfft(seg * jan))
    fluxo = np.r_[0, np.maximum(spec[1:] - spec[:-1], 0).sum(1)]
    rms = np.array([np.sqrt(np.mean(x[i * hop:(i + 1) * hop] ** 2)) for i in range(n)])
    db = 20 * np.log10(rms + 1e-9)
    # ataques: picos locais acima do percentil 95, separados por >= 0,12 s
    lim = np.percentile(fluxo, 95)
    ataques, ult = [], -1
    for i in range(1, n - 1):
        if fluxo[i] > lim and fluxo[i] >= fluxo[i - 1] and fluxo[i] >= fluxo[i + 1]:
            if ult < 0 or (i - ult) * HOP >= 0.12:
                ataques.append(i)
                ult = i
            elif fluxo[i] > fluxo[ult]:
                ataques[-1] = ult = i
    forca = {i: float(fluxo[i] / fluxo.max()) for i in ataques}
    # período pela autocorrelação do fluxo (0,3–1,5 s)
    f = (fluxo - fluxo.mean()) / (fluxo.std() + 1e-9)
    ac = np.correlate(f, f, "full")[len(f) - 1:]
    lags = np.arange(len(ac)) * HOP
    m = (lags > 0.3) & (lags < 1.5)
    periodo = float(lags[m][np.argmax(ac[m])]) if m.any() else 0.64
    # queda-e-volta: janela de 1 s muito abaixo da média seguida de ataque forte
    s = np.convolve(db, np.ones(50) / 50, mode="same")
    media = float(np.median(db))
    queda = None
    melhor = 0
    for i in ataques:
        antes = s[max(0, i - 60):max(1, i - 5)]
        if len(antes) and media - antes.min() > 5:
            nota = (media - antes.min()) * forca[i]
            if nota > melhor:
                melhor, queda = nota, round(i * HOP, 2)
    grade, compassos, pulso = grade_de_batidas(x)
    altos, energia = pontos_altos(x, fluxo, compassos, pulso, grade, [(i * HOP, forca[i]) for i in ataques])
    return {
        "duracao": round(len(x) / SR, 2),
        "ataques": [[round(i * HOP, 2), round(forca[i], 2)] for i in ataques],
        "periodo": round(periodo, 3),
        "volta_forte": queda,
        "pulso": round(pulso, 3),
        "batidas": [round(b, 3) for b in grade],
        "compassos": [round(b, 3) for b in compassos],
        "pontos_altos": altos,      # [[s, nota], ...] do melhor para o pior: onde a música vira
        "toques": toques(x),        # [[s, força], ...] toda pancada que se ouve, com tempo fino (estilo ritmo)
        "energia": energia,         # energia sentida a cada 0,1 s (para desenhar a onda)
        "freio": freio(x),          # [s, ...] os estalos de uma roleta parando, se for esse o som (estilo roleta)
    }


def freio(x):
    """Os estalos de um som que desacelera, como uma roleta parando: a cadeia de pancadas agudas em que cada intervalo
    é igual ou um pouco maior que o anterior. Devolve [] quando o som não é isso (música comum, fala)."""
    x = x[:SR * 60]
    hop, win = 55, 256  # passo de 2,5 ms
    if len(x) < win * 20:
        return []
    jan = np.hanning(win).astype(np.float32)
    agudos = np.fft.rfftfreq(win, 1 / SR) >= 4000
    L = np.log(1e-3 + np.array([np.abs(np.fft.rfft(x[i:i + win] * jan))[agudos] for i in range(0, len(x) - win, hop)]))
    f = np.r_[0, 0, np.maximum(L[4:] - L[:-4], 0).mean(1), 0, 0]
    lim = 0.1 * np.percentile(f, 99)
    picos = [i for i in range(8, len(f) - 8) if f[i] >= lim and f[i] == f[i - 8:i + 9].max()]
    T, F = [(i * hop + win / 2) / SR for i in picos], [float(f[i]) for i in picos]
    nota, volta = {}, {}  # o melhor caminho que termina em cada par de pancadas
    for j in range(len(T)):
        for i in range(j - 1, -1, -1):
            d = T[j] - T[i]
            if d > 0.9:
                break
            if d < 0.035:
                continue
            nota[i, j], volta[i, j] = F[i] + F[j], None
            for h in range(i - 1, -1, -1):
                e = T[i] - T[h]
                if e > d * 1.1 + 0.006:
                    break
                if e >= d / 1.3 - 0.006 and (h, i) in nota and nota[h, i] + F[j] > nota[i, j]:
                    nota[i, j], volta[i, j] = nota[h, i] + F[j], h
    if not nota:
        return []
    i, j = max(nota, key=nota.get)
    cadeia = [j, i]
    while volta[i, j] is not None:
        i, j = volta[i, j], i
        cadeia.append(i)
    t = np.array([T[k] for k in cadeia[::-1]])
    if len(t) < 12:
        return []
    d = np.diff(t)
    cresce, sobe = d[-3:].mean() / d[:3].mean(), (d[1:] / d[:-1] >= 0.95).mean()
    return [round(float(v), 3) for v in t] if cresce >= 3 and sobe >= 0.9 else []


def toques(x):
    """Toda pancada que se ouve, inclusive as agudas (palma, prato), com precisão de 5 ms: subida do som em escala
    log. Serve para elementos que entram secos no tempo da música."""
    hop, win = int(SR * 0.005), 512
    if len(x) < win * 4:
        return []
    jan = np.hanning(win).astype(np.float32)
    L = np.log1p(50 * np.array([np.abs(np.fft.rfft(x[i:i + win] * jan)) for i in range(0, len(x) - win, hop)]))
    f = np.maximum(L[2:] - L[:-2], 0).sum(1)
    f = f / (np.percentile(f, 99.5) + 1e-9)
    out = []
    for i in range(3, len(f) - 3):
        if f[i] >= 0.6 and f[i] == f[i - 3:i + 4].max():
            t = round((i * hop + win / 2) / SR, 3)
            if out and t - out[-1][0] < 0.08:
                if f[i] > out[-1][1]:
                    out[-1] = [t, round(min(float(f[i]), 1.5), 2)]
            else:
                out.append([t, round(min(float(f[i]), 1.5), 2)])
    return out


def pontos_altos(x, fluxo, compassos, pulso, batidas=(), ataques=()):
    """Onde a música "vira" (o ponto alto, onde o resultado deve aparecer): no início de um compasso,
    a energia sentida (volume, grave e densidade de ataques) dos 2 compassos seguintes comparada aos 2
    anteriores, mais um bônus pelo respiro logo antes e pela subida que prepara a virada."""
    hop, win = int(SR * HOP), 2048
    n = len(x) // hop
    jan = np.hanning(win).astype(np.float32)
    graves = np.fft.rfftfreq(win, 1 / SR) < 160
    db, low = np.zeros(n), np.zeros(n)
    for i in range(n):
        seg = x[i * hop:i * hop + win]
        if len(seg) < win:
            seg = np.pad(seg, (0, win - len(seg)))
        db[i] = 20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-6)
        low[i] = np.log10(np.abs(np.fft.rfft(seg * jan))[graves].sum() + 1e-6)
    z = lambda v: (v - v.mean()) / (v.std() + 1e-9)
    fl = np.convolve(fluxo[:n], np.ones(10) / 10, "same")
    mix = 0.45 * z(db) + 0.35 * z(low) + 0.2 * z(fl)
    fr = lambda t: int(round(t / HOP))
    comp = 4 * pulso
    dur = n * HOP
    cands = []
    for b in compassos:
        if b < 2 * comp or b > dur - 2 * comp:
            continue  # precisa de 2 compassos antes e depois para comparar
        depois = mix[fr(b):fr(b + 2 * comp)].mean()
        antes = mix[fr(b - 2 * comp):fr(b)].mean()
        logo_antes = mix[fr(b - 0.5 * comp):fr(b)].mean()
        subida = mix[max(0, fr(b - 4 * comp)):fr(b - comp)]
        rampa = np.polyfit(np.arange(len(subida)), subida, 1)[0] * len(subida) if len(subida) > 10 else 0.0
        nota = (depois - antes) + 0.6 * max(0.0, depois - logo_antes) + 0.25 * max(0.0, rampa)
        # o instante exato da volta: o maior salto de energia perto do compasso, encaixado na batida
        meio = int(round(0.4 / HOP))
        a0, a1 = max(meio, fr(b - comp)), min(len(mix) - meio, fr(b + comp))
        if a1 > a0:
            salto = [mix[k:k + meio].mean() - mix[k - meio:k].mean() for k in range(a0, a1)]
            tv = (a0 + int(np.argmax(salto))) * HOP
            fortes = [(t, f) for t, f in ataques if tv - 0.15 <= t <= tv + 0.45 and f >= 0.6]
            if fortes:  # a pancada que marca a volta, se houver
                tv = max(fortes, key=lambda a: a[1])[0]
            elif len(batidas):
                bt = np.array(batidas)
                j = int(np.argmin(np.abs(bt - tv)))
                tv = float(bt[j]) if abs(bt[j] - tv) <= 0.15 else tv
        else:
            tv = b
        cands.append([round(float(tv), 3), round(float(nota), 3)])
    cands.sort(key=lambda c: -c[1])
    unicos = []
    for c in cands:  # dois compassos podem achar a mesma volta: fica a de maior nota
        if all(abs(c[0] - u[0]) > 0.8 for u in unicos):
            unicos.append(c)
    cands = unicos
    energia = [round(float(v), 2) for v in mix[::5]]
    return cands[:6], energia


def desenhar_musica(m, inicio, dur, revelacao, dest):
    """Folha da música: a energia (a "onda"), os compassos, os pontos altos e o trecho que o vídeo usa,
    com o momento em que o resultado aparece. Ajuda a pessoa a ver por que o corte caiu ali."""
    from PIL import Image, ImageDraw
    from comum import fonte
    e = np.array(m.get("energia") or [0.0])
    tot = m["duracao"]
    Wd, Hd, mg = 1600, 420, 60
    im = Image.new("RGB", (Wd, Hd), (16, 16, 20))
    d = ImageDraw.Draw(im)
    X = lambda t: mg + (Wd - 2 * mg) * t / max(tot, 1e-6)
    lo, hi = float(e.min()), float(e.max()) + 1e-6
    Y = lambda v: Hd - 80 - (Hd - 150) * (v - lo) / (hi - lo)
    d.rectangle([X(inicio), 40, X(min(tot, inicio + dur)), Hd - 70], fill=(34, 40, 56))
    for c in m.get("compassos", []):
        d.line([X(c), Hd - 76, X(c), Hd - 66], fill=(110, 110, 120), width=2)
    pts = [(X(i * 0.1), Y(v)) for i, v in enumerate(e)]
    d.line(pts, fill=(120, 190, 255), width=3)
    f = fonte("tempo", 0.7)
    for i, (t, nota) in enumerate(m.get("pontos_altos", [])[:3]):
        d.ellipse([X(t) - 7, Y(e[min(len(e) - 1, int(t * 10))]) - 7, X(t) + 7, Y(e[min(len(e) - 1, int(t * 10))]) + 7],
                  outline=(255, 210, 80), width=3)
        d.text((X(t) + 10, 44 + 22 * i), f"{'ABC'[i]}: momento alto {t:.1f}s", font=f, fill=(255, 210, 80))
    if revelacao is not None:
        tr = inicio + revelacao
        d.line([X(tr), 36, X(tr), Hd - 64], fill=(255, 90, 90), width=4)
        d.text((X(tr) + 8, Hd - 62), f"o depois aparece aqui ({revelacao:.1f}s do vídeo)", font=f, fill=(255, 120, 120))
    d.text((mg, Hd - 36), f"trecho do vídeo: {inicio:.1f}s a {min(tot, inicio + dur):.1f}s da música  ·  {60 / max(m.get('pulso') or 0.6, 1e-6):.0f} bpm",
           font=f, fill=(200, 200, 210))
    im.save(dest)


def envelope_de_ataques(x):
    """Força de ataque a cada 20 ms, do jeito que o ouvido sente o pulso: subida de energia nos graves
    (bumbo, peso 1,6) e nos médios (caixa, voz), sem a média local. Testado em 4 músicas: a grade cai
    com fase 0 ms nos bumbos (o envelope em escala log, usado antes, ficava até 240 ms fora)."""
    hop, win = int(SR * HOP), 1024
    n = len(x) // hop
    jan = np.hanning(win).astype(np.float32)
    fq = np.fft.rfftfreq(win, 1 / SR)
    lo, mid = fq < 180, (fq >= 180) & (fq < 4000)
    prev = None
    L, M = np.zeros(n), np.zeros(n)
    for i in range(n):
        seg = x[i * hop:i * hop + win]
        if len(seg) < win:
            seg = np.pad(seg, (0, win - len(seg)))
        sp = np.abs(np.fft.rfft(seg * jan))
        if prev is not None:
            dif = np.maximum(sp - prev, 0)
            L[i], M[i] = dif[lo].sum(), dif[mid].sum()
        prev = sp
    norm = lambda v: (lambda w: w / (w.std() + 1e-9))(np.maximum(v - np.convolve(v, np.ones(25) / 25, "same"), 0))
    Ln, Mn = norm(L), norm(M)
    return 1.6 * Ln + Mn, Ln


def grade_de_batidas(x):
    """Batidas que seguem a música de verdade (programação dinâmica, como no rastreador de Ellis):
    cada batida cai num ataque e a distância entre batidas fica perto do pulso, aceitando pequenas
    variações de andamento. Pulso: autocorrelação dos ataques com preferência por 80–130 bpm. Compasso:
    o deslocamento de 4 batidas com mais bumbo. Devolve (batidas, compassos, pulso)."""
    env, env_g = envelope_de_ataques(x)
    n = len(env)
    ac = np.correlate(env, env, "full")[n - 1:]
    lags = np.arange(len(ac)) * HOP
    m = (lags >= 0.3) & (lags <= 1.2)
    if not m.any() or n < 50:
        return [], [], 0.6
    peso = np.exp(-0.5 * (np.log2(lags[m] / 0.58) / 0.6) ** 2)
    tau = int(round(lags[m][np.argmax(ac[m] * peso)] / HOP))
    # programação dinâmica: melhor caminho de batidas
    alfa = 100.0
    score = env.copy()
    volta = -np.ones(n, int)
    for t in range(n):
        a0, a1 = t - 2 * tau, t - tau // 2
        if a1 <= 0:
            continue
        ks = np.arange(max(0, a0), a1)
        custo = score[ks] - alfa * np.log((t - ks) / tau) ** 2
        j = int(np.argmax(custo))
        score[t] = env[t] + custo[j]
        volta[t] = ks[j]
    fim_ = int(np.argmax(score[max(0, n - tau):])) + max(0, n - tau)
    bats = [fim_]
    while volta[bats[-1]] >= 0:
        bats.append(volta[bats[-1]])
    bats = bats[::-1]
    batidas = [b * HOP for b in bats]
    if len(bats) < 8:
        return batidas, batidas, tau * HOP
    desloc = max(range(4), key=lambda k: float(np.mean([env_g[i] for i in bats[k::4]])))
    return batidas, batidas[desloc::4], tau * HOP


def main():
    utf8()
    args = [x for x in sys.argv[1:] if x != "--app"]
    app = "--app" in sys.argv or ler_config().get("musica") == "app"
    caso = Path(args[0]).resolve()
    trab = pasta_trabalho(caso)
    if len(args) > 1:
        arq = Path(args[1])
        if not arq.exists() and (caso / args[1]).exists():  # só o nome de um arquivo que está na pasta do caso
            arq = caso / args[1]
        arq = arq.resolve()  # guardado por inteiro: o vídeo é montado a partir de outra pasta
    else:
        musicas = sorted(p for p in caso.iterdir() if p.suffix.lower() in EXT_AUDIO)
        if not musicas:  # gravação de tela da música do app, ex.: "musica-instagram.mp4"
            musicas = sorted(p for p in caso.iterdir() if p.suffix.lower() in EXT_VIDEO and "musica" in p.stem.lower())
        padrao = ler_config().get("musica")
        if musicas:
            arq = musicas[0]
        elif padrao and padrao not in ("app", "nenhuma") and Path(padrao).exists():
            arq = Path(padrao)
        elif app:
            sys.exit("Música do Instagram: grave a tela do app tocando a faixa a partir do trecho que vai usar "
                     "e rode de novo com o arquivo da gravação (ele serve só para marcar as batidas).")
        else:
            sys.exit("Nenhuma música na pasta nem na configuração: o vídeo segue um pulso fixo de 0,64 s.")
    r = analisar(ler_audio(arq))
    r["arquivo"] = arq.name if arq.parent == caso else str(arq)
    r["origem"] = "app" if app else "arquivo"
    estado = ler_json(trab / "estado.json")
    estado["musica"] = r
    gravar_json(trab / "estado.json", estado)
    print(f"{arq.name}: {r['duracao']} s, pulso {r['pulso']} s ({60 / max(r['pulso'], 1e-6):.0f} bpm), "
          f"{len(r['batidas'])} batidas, {len(r['ataques'])} ataques, volta forte em {r['volta_forte']} s")
    if app:
        print("Música do app: o vídeo vai sair sem música; no Instagram, comece a faixa no mesmo ponto em que começa a gravação.")


if __name__ == "__main__":
    main()
