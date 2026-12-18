"""Constantes e utilidades comuns da skill antes-depois.

Tudo em 1080x1920 a 30 fps. A fonte do vídeo é a Quicksand (assets/), com pesos e tamanhos fixos em
FONTES; as poucas exceções, pedidas pela dona da skill, estão em FONTE_PAPEL.
"""
import json
import os
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
ASSETS = SKILL / "assets"
FONTE = ASSETS / "Quicksand.ttf"
# exceção à fonte única, pedida pelo dono (02/12): as doses do estilo doses usam uma sem serifa fina,
# como a do vídeo de referência (a Quicksand é arredondada demais para aquele visual)
# e (03/12) as frases do estilo foco (objeção e resposta) usam uma serifa, como no modelo
FONTE_PAPEL = {"dose_rosto": ASSETS / "OpenSans.ttf", "frase_foco": ASSETS / "EBGaramond.ttf",
               "dose_ritmo": ASSETS / "OpenSans.ttf", "frase_ritmo": ASSETS / "OpenSans.ttf",
               "frase_roleta": ASSETS / "EBGaramond.ttf", "frase_cortina": ASSETS / "EBGaramond.ttf"}  # (03/12) também nas frases do estilo cortina
MODELO_ROSTO = ASSETS / "face_landmarker.task"

W, H, FPS = 1080, 1920, 30

# Configuração da pessoa: fora da pasta da skill, para sobreviver às atualizações.
CONFIG = Path(os.environ.get("ANTES_DEPOIS_CONFIG", Path.home() / ".antes-depois" / "config.json"))
ABERTURA_PADRAO = "Vou te provar que é possível fazer harmonização e ficar natural."

# Fonte única do vídeo: (peso, tamanho em px a 1080x1920).
FONTES = {
    "abertura": (600, 50),
    "anotacao": (600, 40),
    "tempo": (500, 34),
    "final": (600, 48),
    "gancho": (600, 52),   # estilo mapa: objeção e resposta
    "dose": (600, 40),     # estilo mapa: dose digitada
    "legenda": (700, 44),  # estilo contorno: frase em caixa (sempre em maiúsculas)
    "cartao_titulo": (300, 170),  # estilo cartao: ANTES / DEPOIS (no quadro; o cartão encolhe para 65%)
    "cartao_nome": (300, 104),    # estilo cartao: nome do procedimento e chamada final
    "cartao_apoio": (400, 64),    # estilo cartao: "Aplicado!" e ANTES/DEPOIS da tela dividida
    "rotulo": (500, 40),          # estilo cartao: rótulos no rosto e "detalhes na bio"
    "dose_rosto": (400, 36),      # estilo doses: a dose em cima de cada área
    "frase_foco": (500, 60),      # estilo foco: objeção entre aspas e resposta (EB Garamond)
    "rotulo_foco": (600, 36),     # estilo foco: o que foi feito, ao lado da linha pontilhada
    "frase_ritmo": (600, 46),     # estilo ritmo: a objeção no alto (Open Sans, como as doses)
    "dose_ritmo": (600, 44),      # estilo ritmo: só o número da dose
    "frase_roleta": (650, 96),    # estilo roleta: a frase embaixo do queixo (EB Garamond estreitada, creme com contorno)
    "frase_cortina": (500, 50),   # estilo cortina: as duas frases no peito (EB Garamond)
}

# Distância entre as linhas de um texto (× o tamanho da letra).
ENTRELINHA = {"abertura": 1.12, "anotacao": 1.04, "rotulo_foco": 1.06}


def entrelinha(papel):
    return FONTES[papel][1] * ENTRELINHA.get(papel, 1.15)


# Máximo de regiões nos estilos que mostram todos os textos juntos na tela. Nos que mostram uma área por vez
# (mapa, foco, rapido) ou não escrevem nelas (contorno, cortina) não há limite.
LIMITES = {"anotacoes": 5, "cartao": 5, "doses": 6, "ritmo": 6}

# Zonas que a interface do Reels cobre (x0, y0, x1, y1 em fração da tela).
ZONAS = [
    (0.90, 0.48, 1.00, 0.86),  # botões à direita
    (0.00, 0.82, 1.00, 1.00),  # usuário e legenda
    (0.00, 0.00, 1.00, 0.09),  # topo
]
MARGEM_LATERAL = 0.06

EXT_FOTO = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}
EXT_VIDEO = {".mp4", ".mov", ".m4v"}
EXT_AUDIO = {".mp3", ".m4a", ".wav", ".aac", ".ogg"}


def utf8():
    """Console do Windows em cp1252 quebra acentos."""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass


def pasta_trabalho(caso: Path) -> Path:
    p = Path(caso) / "_CLAUDE"
    p.mkdir(parents=True, exist_ok=True)
    return p


def ler_json(caminho: Path, padrao=None):
    caminho = Path(caminho)
    if not caminho.exists():
        return {} if padrao is None else padrao
    return json.loads(caminho.read_text(encoding="utf-8"))


def gravar_json(caminho: Path, dados):
    caminho = Path(caminho)
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, caminho)


def ler_config():
    return ler_json(CONFIG)


def fonte(papel: str, escala: float = 1.0):
    from PIL import ImageFont
    peso, tam = FONTES[papel]
    arq = FONTE_PAPEL.get(papel, FONTE)
    f = ImageFont.truetype(str(arq), int(round(tam * escala)))
    try:  # fonte variável: peso no eixo Weight; largura normal no eixo Width (se houver)
        eixos = f.get_variation_axes()
        f.set_variation_by_axes([peso if b"Weight" in e["name"] else e.get("default", 100) for e in eixos])
    except Exception:
        pass
    return f


def proxima_versao(pasta: Path, prefixo: str, ext: str) -> Path:
    """Sempre a maior versão existente + 1 (nunca reaproveita um número apagado)."""
    import re
    nums = [int(m.group(1)) for p in Path(pasta).glob(f"{prefixo}_v*{ext}")
            if (m := re.fullmatch(rf"{re.escape(prefixo)}_v(\d+){re.escape(ext)}", p.name))]
    return pasta / f"{prefixo}_v{max(nums, default=0) + 1:02d}{ext}"


def ffmpeg():
    """O FFmpeg que o ad.py escolheu; rodando um script direto, o do sistema ou o do pacote do Python."""
    import shutil
    exe = os.environ.get("AD_FFMPEG") or shutil.which("ffmpeg")
    if not exe:
        try:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            sys.exit("FFmpeg não encontrado. Rode as etapas pelo ad.py, que instala o que falta.")
    return exe


# No Claude do celular e do site, só o que está nesta pasta chega à pessoa.
SAIDAS = Path("/mnt/user-data/outputs")
NUVEM = os.name != "nt" and (SAIDAS.parent.is_dir() or Path("/mnt/skills").is_dir())
LIMITE_ENTREGA = 28e6  # o app aceita arquivos de até 30 MB


def entregar(caminho: Path, nome: str = "") -> Path:
    """Na nuvem, copia o resultado para a pasta de entrega e devolve o caminho de lá; no computador, nada muda."""
    caminho = Path(caminho)
    if not SAIDAS.is_dir():
        return caminho
    import shutil
    import subprocess
    dest = SAIDAS / (nome or caminho.name)
    if caminho.suffix == ".mp4" and caminho.stat().st_size > LIMITE_ENTREGA:
        subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(caminho), "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                        "-maxrate", "5M", "-bufsize", "10M", "-c:a", "copy", "-movflags", "+faststart", str(dest)], check=True)
    else:
        shutil.copyfile(caminho, dest)
    return dest
