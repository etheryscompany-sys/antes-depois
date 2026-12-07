"""Etapa 1: lê as fotos/vídeos do caso, acha o rosto, alinha o depois ao antes
e grava os quadros 1080x1920 prontos em _CLAUDE/quadros/.

Uso: preparar.py <pasta do caso> [--antes A.jpg B.jpg --depois C.jpg D.jpg]
                 [--musica M.m4a] [--durante F.jpg] [--logo L.png]

Quem é antes e quem é depois vem de --antes/--depois ou do nome do arquivo. O ângulo (frente, perfil ¾
ou lado) vem do nome; se ele não disser (IMG_1234.jpg, como chega do celular), o giro do rosto diz, e os
antes são emparelhados com os depois do mesmo ângulo. Arquivos fora da pasta do caso são copiados para
ela; os que já estão lá nunca são alterados. Para corrigir um ângulo à mão, _CLAUDE/mapa.json:
  {"IMG_0412.jpg": "perfil/antes", "IMG_0413.jpg": "perfil/depois"}
"""
import argparse
import contextlib
import itertools
import os
import shutil
import sys
import types
import unicodedata
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from comum import (EXT_FOTO, EXT_VIDEO, H, MODELO_ROSTO, W, gravar_json,
                   ler_json, pasta_trabalho, utf8)

ANGULOS = ["perfil", "frente", "lado"]
# Pontos estáveis do MediaPipe para alinhar (olhos, nariz, queixo, boca, testa).
PONTOS_ALINHAR = [33, 133, 263, 362, 1, 4, 152, 61, 291, 10, 168, 234, 454]


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def classificar(nome):
    n = sem_acento(Path(nome).stem).replace(" ", "_")
    estado = None
    if any(k in n for k in ("depois", "after", "pos_", "_pos", "pos-", "-pos")) or n.startswith("pos"):
        estado = "depois"
    elif any(k in n for k in ("antes", "before", "pre_", "_pre", "pre-", "-pre")) or n.startswith("pre"):
        estado = "antes"
    angulo = None
    if any(k in n for k in ("frente", "frontal", "front")):
        angulo = "frente"
    elif any(k in n for k in ("lado", "lateral", "perfil90", "perfil_90")):
        angulo = "lado"
    elif any(k in n for k in ("perfil", "3-4", "3_4", "tres_quartos", "obliq", "diagonal")):
        angulo = "perfil"
    return angulo, estado


def ler_imagem(caminho: Path):
    if caminho.suffix.lower() in (".heic", ".heif"):
        from pillow_heif import register_heif_opener
        register_heif_opener()
    im = ImageOps.exif_transpose(Image.open(caminho)).convert("RGB")
    return np.array(im)


def quadro_mais_parado(caminho: Path, antes_minimo=3.0):
    """Quadro mais parado do vídeo; se o vídeo for longo o bastante, com >= antes_minimo s antes dele
    (é o trecho que toca ao vivo na abertura até congelar)."""
    cap = cv2.VideoCapture(str(caminho))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    pequenos, cheios = [], []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        cheios.append(f)
        pequenos.append(cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (90, 160)).astype(np.int16))
    if not cheios:
        raise RuntimeError(f"vídeo ilegível: {caminho.name}")
    n = len(cheios)
    mov = np.array([0] + [np.abs(pequenos[i] - pequenos[i - 1]).mean() for i in range(1, n)])
    janela = max(3, min(15, n // 4))
    suave = np.convolve(mov, np.ones(janela) / janela, mode="same")
    ini, fim = int(n * 0.1), max(int(n * 0.9), int(n * 0.1) + 1)
    if n / fps >= antes_minimo + 0.4:
        ini = max(ini, int(antes_minimo * fps))
        fim = max(fim, ini + 1)
    i = ini + int(np.argmin(suave[ini:fim]))
    return cv2.cvtColor(cheios[i], cv2.COLOR_BGR2RGB), i, float(fps), n


_det = None


@contextlib.contextmanager
def calado():
    """O mediapipe escreve avisos internos direto no terminal, que só confundem quem lê a saída."""
    sys.stderr.flush()
    copia, nulo = os.dup(2), os.open(os.devnull, os.O_WRONLY)
    os.dup2(nulo, 2)
    try:
        yield
    finally:
        os.dup2(copia, 2)
        os.close(copia)
        os.close(nulo)


def rosto(rgb):
    """(478 pontos (x, y em px; z relativo), giro do rosto em graus: 0 = de frente, + = para a direita da
    tela) ou (None, None) se não achar o rosto (perfil de 90°, por exemplo)."""
    global _det
    # o mediapipe importa o matplotlib só para desenhar, o que não usamos: sem ele instala e abre mais rápido
    for n in ("matplotlib", "matplotlib.pyplot"):
        sys.modules.setdefault(n, types.ModuleType(n))
    with calado():
        import mediapipe as mp
        from mediapipe.tasks import python as mpt
        from mediapipe.tasks.python import vision
        if _det is None:
            # o modelo entra como bytes: no Windows, caminhos com acento não abrem pelo mediapipe
            op = vision.FaceLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_buffer=MODELO_ROSTO.read_bytes()),
                                              num_faces=1, min_face_detection_confidence=0.3,
                                              min_face_presence_confidence=0.3, output_facial_transformation_matrixes=True)
            _det = vision.FaceLandmarker.create_from_options(op)
        h, w = rgb.shape[:2]
        res = _det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    if not res.face_landmarks:
        return None, None
    R = np.array(res.facial_transformation_matrixes[0])[:3, :3]
    return (np.array([[p.x * w, p.y * h, p.z * w] for p in res.face_landmarks[0]], dtype=np.float32),
            float(np.degrees(np.arctan2(R[0, 2], R[2, 2]))))


def pontos_rosto(rgb):
    return rosto(rgb)[0]


_lidos = {}


def ler(p: Path):
    """Foto ou vídeo já lido: imagem, ficha do arquivo, pontos e giro do rosto."""
    if p not in _lidos:
        if p.suffix.lower() in EXT_VIDEO:
            rgb, idx, fps, n = quadro_mais_parado(p)
            ficha = {"arquivo": p.name, "tipo": "video", "quadro_usado": idx, "fps": round(fps, 3), "quadros": n}
        else:
            rgb = ler_imagem(p)
            ficha = {"arquivo": p.name, "tipo": "foto"}
        _lidos[p] = (rgb, ficha) + rosto(rgb)
    return _lidos[p]


def giro_de(p):
    g = ler(p)[3]
    return 60.0 if g is None else g  # sem rosto achado: perfil fechado


def descobrir_angulos(antes, depois, livres):
    """Emparelha os antes com os depois pelo giro do rosto e dá a cada par um dos ângulos ainda livres.
    Devolve [(ângulo, antes, depois)] e o que sobrou."""
    menor, maior = (antes, depois) if len(antes) <= len(depois) else (depois, antes)
    if not menor:
        return [], antes + depois
    custo = lambda a, b: min(abs(giro_de(a) - giro_de(b)), abs(abs(giro_de(a)) - abs(giro_de(b))) + 12)
    ordem = min(itertools.permutations(maior, len(menor)), key=lambda o: sum(custo(a, b) for a, b in zip(menor, o)))
    pares = [(a, b) if menor is antes else (b, a) for a, b in zip(menor, ordem)]
    sobra = [p for p in antes + depois if not any(p in par for par in pares)]
    out = []
    for a, d in sorted(pares, key=lambda par: abs(giro_de(par[0])) + abs(giro_de(par[1]))):
        g = (abs(giro_de(a)) + abs(giro_de(d))) / 2
        quero = "frente" if g < 15 else "perfil" if g < 48 else "lado"
        # ângulo já ocupado: o vizinho mais parecido (dois pares de ¾: o mais virado vira o lado)
        vizinhos = {"frente": ["frente"], "perfil": ["perfil", "lado"], "lado": ["lado", "perfil"]}[quero]
        ang = next((v for v in vizinhos if v in livres), None)
        if ang is None:
            sobra += [a, d]
            continue
        livres.remove(ang)
        out.append((ang, a, d))
    return out, sobra


def trazer(arq, caso, nome):
    """O arquivo dentro da pasta do caso: o que está fora dela (fotos que chegam do celular) é copiado."""
    p = caso / arq if (caso / arq).is_file() else Path(arq)
    if not p.is_file():
        sys.exit(f"Arquivo não encontrado: {arq}")
    p = p.resolve()
    if p.parent == caso:
        return p
    dest = caso / (nome + p.suffix.lower())
    shutil.copyfile(p, dest)
    return dest


def recorte_916(rgb, pts):
    """Retângulo 9:16 que cobre o máximo da imagem, centrado no rosto."""
    h, w = rgb.shape[:2]
    cx, cy = (pts[:, 0].mean(), pts[:, 1].mean()) if pts is not None else (w / 2, h / 2)
    if w / h > 9 / 16:
        cw, ch = h * 9 / 16, h
    else:
        cw, ch = w, w * 16 / 9
    x0 = float(np.clip(cx - cw / 2, 0, w - cw))
    y0 = float(np.clip(cy - ch * 0.45, 0, h - ch))  # rosto um pouco acima do meio
    return x0, y0, cw, ch


# Enquadramento: quanto o rosto (da testa ao queixo) ocupa da altura da tela e onde fica o queixo.
# Medido nos vídeos-modelo e nos exemplos aprovados: foto tirada de longe é aproximada até aqui, para não
# sobrar parede em cima da cabeça. Foto já mais de perto que isso fica como está.
ROSTO_NA_TELA = {"frente": 0.41, "perfil": 0.43, "lado": 0.40}
QUEIXO_NA_TELA = 0.65
LARGURA_MINIMA = 560  # px da foto: abaixo disso a aproximação deixaria a imagem mole


def enquadrar(rgb, pts, giro=0.0, depois=None):
    """Retângulo 9:16 do antes (x0, y0, largura, altura). 'giro': quanto o rosto está virado, em graus.
    'depois': os 4 cantos da foto do depois já alinhada ao antes; o recorte procura ficar dentro dela,
    para a beirada não aparecer esticada."""
    if pts is None:
        return recorte_916(rgb, pts)
    h, w = rgb.shape[:2]
    maior = min(h, w * 16 / 9)
    giro = abs(giro if giro is not None else 60.0)
    ang = "frente" if giro < 15 else "perfil" if giro < 48 else "lado"
    F = float(np.linalg.norm(pts[10, :2] - pts[152, :2]))
    F *= 1 + 0.2 * np.clip((giro - 40) / 30, 0, 1)  # muito de lado, o detector põe a testa baixa demais
    alvo = min(maior, max(F / ROSTO_NA_TELA[ang], LARGURA_MINIMA * 16 / 9))
    # meio da cabeça: entre as orelhas de frente; entre o nariz e a orelha que aparece, de lado
    orelha = max((234, 454), key=lambda i: abs(pts[i, 0] - pts[1, 0]))
    cx = float((pts[234, 0] + pts[454, 0]) / 2 if ang == "frente" else (pts[1, 0] + pts[orelha, 0]) / 2)
    queixo = float(pts[152, 1])

    def caixa(esc, dx, dy):
        ch = alvo * esc
        cw = ch * 9 / 16
        return (float(np.clip(cx - cw / 2 + dx * cw, 0, w - cw)),
                float(np.clip(queixo - (QUEIXO_NA_TELA + dy) * ch, 0, h - ch)), cw, ch)

    def fora(r):
        x0, y0, cw, ch = r
        tela = np.array([[x0, y0], [x0 + cw, y0], [x0 + cw, y0 + ch], [x0, y0 + ch]], np.float32)
        return 1 - cv2.intersectConvexConvex(tela, depois.astype(np.float32))[0] / (cw * ch)

    melhor = caixa(1, 0, 0)
    if depois is None or fora(melhor) < 0.001:
        return melhor
    passos = (0, 0.02, -0.02, 0.04, -0.04, 0.06, -0.06)
    opcoes = [(30 * fora(r) + 1.5 * (1 - e) + abs(dx) + abs(dy), r) for e in (1, 0.96, 0.92, 0.88)
              for dx in passos for dy in passos for r in [caixa(e, dx, dy)]]
    return min(opcoes, key=lambda o: o[0])[1]


def aplicar_recorte(rgb, rec):
    x0, y0, cw, ch = rec
    M = np.array([[W / cw, 0, -x0 * W / cw], [0, H / ch, -y0 * H / ch]], dtype=np.float32)
    return cv2.warpAffine(rgb, M, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE), M


def transformar(pts, M):
    if pts is None:
        return None
    xy = np.c_[pts[:, :2], np.ones(len(pts))] @ M.T
    s = float(np.sqrt(abs(np.linalg.det(M[:, :2]))))
    return np.c_[xy, pts[:, 2] * s]


def nitidez(rgb, pts):
    if pts is None:
        return None
    x0, y0 = pts[:, :2].min(0).astype(int)
    x1, y1 = pts[:, :2].max(0).astype(int)
    g = cv2.cvtColor(rgb[max(0, y0):y1, max(0, x0):x1], cv2.COLOR_RGB2GRAY)
    return float(cv2.Laplacian(g, cv2.CV_64F).var()) if g.size else None


def main():
    utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("caso")
    ap.add_argument("--antes", nargs="+", default=[], help="fotos ou vídeos do antes, em qualquer ordem")
    ap.add_argument("--depois", nargs="+", default=[])
    ap.add_argument("--durante", help="foto do dia do procedimento (estilos rapido e cartao)")
    ap.add_argument("--logo", help="logo da clínica em PNG (estilo cartao)")
    ap.add_argument("--musica", help="música, ou gravação de tela com ela")
    args = ap.parse_args()
    caso = Path(args.caso).expanduser().resolve()
    if bool(args.antes) != bool(args.depois):
        sys.exit("Passe os dois: --antes com as fotos do antes e --depois com as do depois.")
    if not args.antes and not caso.is_dir():
        sys.exit(f"Pasta não encontrada: {caso}")
    caso.mkdir(parents=True, exist_ok=True)
    trab = pasta_trabalho(caso)
    (trab / "quadros").mkdir(exist_ok=True)
    ditos = {}
    for est, lista in (("antes", args.antes), ("depois", args.depois)):
        for i, arq in enumerate(lista, 1):
            ang = classificar(arq)[0]  # se o nome original já diz o ângulo, ele continua valendo
            ditos[trazer(arq, caso, f"{est}-{ang or i}")] = est
    extras = {nome: trazer(arq, caso, nome) for nome, arq in (("durante", args.durante), ("logo", args.logo),
                                                             ("musica", args.musica)) if arq}
    mapa_manual = ler_json(trab / "mapa.json")
    estado = ler_json(trab / "estado.json")
    avisos, nao_mapeados, achados = [], [], {}

    # gravação de tela da música (ex.: "musica-instagram.mp4") e o logo da clínica não são da paciente
    arquivos = sorted(p for p in caso.iterdir() if p.is_file() and p.suffix.lower() in EXT_FOTO | EXT_VIDEO
                      and not any(k in sem_acento(p.stem) for k in ("musica", "audio", "gravacao", "logo")))
    logo = next((p for p in sorted(caso.iterdir()) if p.is_file() and p.suffix.lower() in EXT_FOTO
                 and "logo" in sem_acento(p.stem)), None)
    logo = extras.get("logo", logo)
    if logo is not None:
        estado["logo"] = logo.name  # usado no cartão final do estilo cartao
    else:
        estado.pop("logo", None)
    if not arquivos:
        sys.exit(f"Nenhuma foto ou vídeo em {caso}")
    durante = extras.get("durante")
    if ditos:  # a pessoa disse quais são: só elas entram (e a foto do dia do procedimento, pelo nome)
        arquivos = sorted(ditos) + [p for p in arquivos if p not in ditos and any(
            k in sem_acento(p.stem) for k in ("durante", "procedimento", "maca", "aplicacao"))]
    sem_angulo = {"antes": [], "depois": []}
    for p in arquivos:
        n_ = sem_acento(p.stem)
        if p in extras.values():
            continue
        if mapa_manual.get(p.name) == "durante" or (p.name not in mapa_manual and any(
                k in n_ for k in ("durante", "procedimento", "maca", "aplicacao"))):
            durante = p  # foto/vídeo do dia do procedimento (estilo rapido)
            continue
        if p.name in mapa_manual:
            angulo, est = mapa_manual[p.name].split("/")
        else:
            angulo, est = classificar(p.name)
            est = ditos.get(p, est)
        if not est:
            nao_mapeados.append(p.name)
            continue
        if not angulo:
            sem_angulo[est].append(p)
            continue
        if (angulo, est) in achados:
            avisos.append(f"{p.name}: já existe {angulo}/{est} ({achados[(angulo, est)].name}); ignorado")
            continue
        achados[(angulo, est)] = p

    # ângulos que o nome não disse: o giro do rosto diz (livres = os que ainda não têm antes nem depois)
    livres = [a for a in ANGULOS if (a, "antes") not in achados and (a, "depois") not in achados]
    pares, sobra = descobrir_angulos(sem_angulo["antes"], sem_angulo["depois"], livres)
    for ang, a, d in pares:
        achados[(ang, "antes")], achados[(ang, "depois")] = a, d
        ga, gd = ler(a)[3], ler(d)[3]
        if ga is not None and gd is not None and ga * gd < 0 and min(abs(ga), abs(gd)) > 12:
            avisos.append(f"{ang}: o antes olha para um lado e o depois para o outro ({a.name}, {d.name})")
        elif ga is not None and gd is not None and abs(ga - gd) > 16:
            avisos.append(f"{ang}: o rosto está em ângulos diferentes no antes e no depois ({abs(ga - gd):.0f}°)")
    for p in sobra:
        avisos.append(f"{p.name}: ficou de fora (sem par do mesmo ângulo)")

    angulos = {}
    for ang in ANGULOS:
        if (ang, "antes") not in achados or (ang, "depois") not in achados:
            if (ang, "antes") in achados or (ang, "depois") in achados:
                avisos.append(f"{ang}: falta o {'depois' if (ang, 'antes') in achados else 'antes'}; ângulo fora do vídeo")
            continue
        info = {}
        imgs = {}
        for est in ("antes", "depois"):
            p = achados[(ang, est)]
            rgb, ficha, pts_, _ = ler(p)
            info[est] = dict(ficha, tamanho=[int(rgb.shape[1]), int(rgb.shape[0])])
            imgs[est] = (rgb, pts_)
            if imgs[est][1] is None:
                avisos.append(f"{ang}/{est}: rosto não encontrado ({p.name}); alinhamento e anotações precisam de pontos manuais")

        (ra, pa), (rd, pd) = imgs["antes"], imgs["depois"]
        # transformação do depois original -> espaço da foto do antes (o render reaplica no original)
        Ma = np.array([[ra.shape[1] / rd.shape[1], 0, 0], [0, ra.shape[0] / rd.shape[0], 0]], np.float64)
        # 1) alinhar o depois no espaço da foto do antes
        alin = {"feito": False}
        if pa is not None and pd is not None:
            M, _ = cv2.estimateAffinePartial2D(pd[PONTOS_ALINHAR, :2], pa[PONTOS_ALINHAR, :2], method=cv2.LMEDS)
            if M is not None:
                Ma = M.astype(np.float64)
                rd = cv2.warpAffine(rd, M, (ra.shape[1], ra.shape[0]), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
                pd = transformar(pd, M)
                esc = float(np.sqrt(abs(np.linalg.det(M[:, :2]))))
                rot = float(np.degrees(np.arctan2(M[1, 0], M[0, 0])))
                erro = float(np.linalg.norm(pd[PONTOS_ALINHAR, :2] - pa[PONTOS_ALINHAR, :2], axis=1).mean())
                alin = {"feito": True, "escala": round(esc, 3), "rotacao_graus": round(rot, 1), "erro_px": round(erro, 1)}
                if abs(esc - 1) > 0.12:
                    avisos.append(f"{ang}: o depois foi tirado {'mais de perto' if esc < 1 else 'mais de longe'} ({abs(esc-1)*100:.0f}%); compensado, mas confira o cabelo e a roupa na fusão")
                if abs(rot) > 6:
                    avisos.append(f"{ang}: o depois está girado {rot:.0f}°; compensado")
        else:
            rd = cv2.resize(rd, (ra.shape[1], ra.shape[0]))
        # 2) recortar os dois em 9:16 com o mesmo retângulo, no enquadramento dos modelos
        hd, wd = imgs["depois"][0].shape[:2]
        cantos = np.array([[0, 0, 1], [wd, 0, 1], [wd, hd, 1], [0, hd, 1]], float) @ Ma.T
        rec = enquadrar(ra, pa, ler(achados[(ang, "antes")])[3], cantos)
        if rec[2] < W * 0.7:
            avisos.append(f"{ang}: resolução baixa ({rec[2]:.0f} px de largura útil para 1080). Tem o arquivo original?")
        qa, Mc = aplicar_recorte(ra, rec)
        qd, _ = aplicar_recorte(rd, rec)
        pa_o, pd_o = transformar(pa, Mc), transformar(pd, Mc)
        if pa is not None and pd is not None:
            na, nd = nitidez(qa, pa_o), nitidez(qd, pd_o)
            if na and nd and (nd / na < 0.45 or nd / na > 2.2):
                avisos.append(f"{ang}: a textura da pele muda muito entre antes e depois (filtro ou modo beleza?)")
        for est, q in (("antes", qa), ("depois", qd)):
            Image.fromarray(q).save(trab / "quadros" / f"{ang}_{est}.png")
            info[est]["quadro"] = f"quadros/{ang}_{est}.png"
        # do arquivo original para o quadro 1080x1920 (o render trabalha sempre a partir do original)
        info["antes"]["recorte"] = np.round(Mc, 6).tolist()
        Mc3, Ma3 = np.vstack([Mc, [0, 0, 1]]), np.vstack([Ma, [0, 0, 1]])
        info["depois"]["recorte"] = np.round((Mc3 @ Ma3)[:2], 6).tolist()
        info["alinhamento"] = alin
        info["pontos_antes"] = pa_o.round(1).tolist() if pa_o is not None else None
        info["pontos_depois"] = pd_o.round(1).tolist() if pd_o is not None else None
        angulos[ang] = info

    if not angulos:
        sys.exit("Nenhum par de antes e depois. Diga quais são: preparar <caso> --antes … --depois …\n"
                 "Arquivos sem antes/depois no nome: " + (", ".join(nao_mapeados) or "nenhum"))

    # folha de conferência: antes | depois | 50% (mostra fantasma de desalinhamento)
    linhas = []
    for ang, info in angulos.items():
        a = cv2.imread(str(trab / info["antes"]["quadro"]))
        d = cv2.imread(str(trab / info["depois"]["quadro"]))
        m = cv2.addWeighted(a, 0.5, d, 0.5, 0)
        linhas.append(np.hstack([cv2.resize(x, (270, 480)) for x in (a, d, m)]))
    cv2.imwrite(str(trab / "folha_preparo.png"), np.vstack(linhas))

    if durante is not None:
        if durante.suffix.lower() in EXT_VIDEO:
            rgb, idx, fps, n = quadro_mais_parado(durante, 0)
            info_d = {"arquivo": durante.name, "tipo": "video", "quadro_usado": idx, "fps": round(fps, 3), "quadros": n}
        else:
            rgb = ler_imagem(durante)
            info_d = {"arquivo": durante.name, "tipo": "foto"}
        pd_ = pontos_rosto(rgb)
        _, Md = aplicar_recorte(rgb, recorte_916(rgb, pd_))
        info_d["recorte"] = np.round(Md, 6).tolist()
        estado["durante"] = info_d
    else:
        estado.pop("durante", None)
    estado.update({"angulos": angulos, "ordem_angulos": [a for a in ANGULOS if a in angulos],
                   "nao_mapeados": nao_mapeados, "avisos_preparo": avisos})
    estado.setdefault("etapas", {})["preparar"] = "feito"
    gravar_json(trab / "estado.json", estado)
    print("ângulos prontos:", ", ".join(angulos) + (f" + foto do procedimento ({durante.name})" if durante else ""))
    for ang, info in angulos.items():
        print(f"  {ang}: {info['antes']['arquivo']} → {info['depois']['arquivo']} | alinhamento {info['alinhamento']}")
    if nao_mapeados:
        print("sem antes/depois no nome (fora do vídeo):", ", ".join(nao_mapeados))
    for a in avisos:
        print("AVISO:", a)
    print("folha:", trab / "folha_preparo.png")


if __name__ == "__main__":
    main()
