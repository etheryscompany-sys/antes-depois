"""--duracao: o vídeo no tamanho que a pessoa pediu, em qualquer estilo (pedido do dono, 08/12: o tempo do
modelo é só referência). As transições continuam rápidas; o que estica ou encolhe é o tempo das cenas.
Com música, os cortes voltam para a batida mais perto e o depois continua no momento alto.
"""
import numpy as np

TEMPOS = {"ini", "fim", "chegada", "digitar_em", "texto_em", "pico", "piscar"}
TRANSICAO = 0.9   # cena mais curta que isso é transição: não muda
MINIMO = 0.55     # quanto uma cena pode encolher sem atropelar os textos


def segundos(txt):
    """'40', '40s', '1:10' ou '1 min' em segundos."""
    t = str(txt).strip().lower().replace(",", ".").replace(" ", "")
    if ":" in t:
        m, s = t.split(":", 1)
        return float(m) * 60 + float(s)
    if t.endswith(("min", "m")):
        return float(t.rstrip("min")) * 60
    return float(t.rstrip("segundo"))


def ajustar(plano, alvo, estado):
    """Muda os tempos do plano, no lugar, para ele durar 'alvo' segundos."""
    fim = float(plano["eventos"]["fim"])
    nos = sorted({0.0, fim} | {float(s[k]) for s in plano["segmentos"] for k in ("ini", "fim") if 0 < s[k] < fim})
    tam = np.diff(nos)
    longa = tam > TRANSICAO
    fixo, livre = float(tam[~longa].sum()), float(tam[longa].sum())
    if livre <= 0:
        return
    k = (alvo - fixo) / livre
    if k < MINIMO:
        k = MINIMO
        plano["avisos"].append(f"não dá para encurtar tanto sem atropelar os textos: ficou com {fixo + k * livre:.0f} s")
    novos = np.r_[0.0, np.cumsum(np.where(longa, tam * k, tam))]
    m = estado.get("musica")
    if m:
        novos = na_batida(plano, m, np.array(nos), novos, tam)
    nos, novos = np.r_[nos, fim + 60], np.r_[novos, novos[-1] + 60]
    f = lambda t: round(float(np.interp(t, nos, novos)), 3)

    def anda(o):
        if isinstance(o, list):
            for x in o:
                anda(x)
        elif isinstance(o, dict):
            inicio = o.get("ini")
            for c, v in o.items():
                if c in TEMPOS and v is not None:
                    o[c] = [f(x) for x in v] if isinstance(v, list) else f(v)
                elif isinstance(v, (dict, list)):
                    anda(v)
            if o.get("src_ini") is not None and inicio is not None:  # trecho de vídeo: o que toca continua emendado
                s, e, a = o["src_ini"], o.get("src_fim"), inicio
                o["src_ini"] = round(f(a) - f(a - s) if e is None else e - (f(a + e - s) - f(a)), 3)  # com src_fim: acaba no quadro que congela

    for c in plano:
        if c != "eventos":
            anda(plano[c])
    ev = plano["eventos"]
    for c, v in ev.items():
        ev[c] = [f(x) for x in v] if isinstance(v, list) else f(v)


def na_batida(plano, m, nos, novos, tam):
    """Cada corte na batida (ou pancada) mais perto, até 0,25 s; o depois no momento alto, como no original."""
    ini = float(plano.get("musica_inicio") or 0.0)
    corte = plano["eventos"].get("corte")
    if plano.get("virada") is not None and corte is not None:
        ini = float(plano["virada"]) - float(np.interp(corte, nos, novos))
        if ini < 0:
            plano["avisos"].append("a música é curta para o depois cair no momento alto neste tamanho")
            ini = 0.0
        plano["musica_inicio"] = round(ini, 3)
    sons = np.array(sorted([a[0] for a in m.get("ataques", []) if a[1] >= 0.5] + list(m.get("batidas") or []))) - ini
    if not len(sons):
        return novos
    out = novos.copy()
    pino = int(np.argmin(np.abs(nos - corte))) if corte is not None and plano.get("virada") is not None else -1  # o depois não sai do momento alto
    for i in range(1, len(out) - 1):
        if i == pino:
            continue
        s = sons[int(np.argmin(np.abs(sons - out[i])))]
        if abs(s - out[i]) <= 0.25 and tam[i - 1] > TRANSICAO:
            d = s - out[i]
            if s > out[i - 1] + 0.1 and (s < out[i + 1] - 0.1 or (tam[i] <= TRANSICAO and i + 1 != pino)):
                out[i] = s
                j = i + 1
                while j < len(out) and j != pino and tam[j - 1] <= TRANSICAO:  # a transição anda junto com o corte
                    out[j] += d
                    j += 1
    return np.maximum.accumulate(out)
