"""Comando único da skill: deixa o ambiente pronto sozinho e roda a etapa pedida.

  python3 ad.py preparar <caso> [--antes A.jpg B.jpg --depois C.jpg D.jpg] [--musica M.m4a] [--durante F.jpg] [--logo L.png]
  python3 ad.py musica   <caso> [arquivo] [--app]
  python3 ad.py plano    <caso> --estilo foco --areas olheira,queixo [...]
  python3 ad.py previa   <caso>
  python3 ad.py video    <caso>
  python3 ad.py configurar --mostrar
  python3 ad.py diagnostico

Usa só a biblioteca padrão do Python, porque roda antes de qualquer instalação. Na primeira vez num
servidor (celular, claude.ai) instala as bibliotecas numa pasta própria; depois abre direto.
No Windows usa o ambiente criado pelo instalar.ps1, se existir.
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SKILL = AQUI.parent
CASA = Path.home() / ".antes-depois"
PYV = "%d%d" % sys.version_info[:2]
LIBS = CASA / ("libs-py" + PYV)
SELO = CASA / ("ambiente-py%s.json" % PYV)

# Versões fixas: são as testadas. Sem as dependências extras do mediapipe (gráficos, áudio, jax), que a
# skill não usa e levariam a instalação de 30 s para minutos.
if sys.version_info < (3, 13):
    PACOTES = ["mediapipe==0.10.21", "numpy==1.26.4", "protobuf==4.25.9", "opencv-python-headless==4.11.0.86"]
else:
    PACOTES = ["mediapipe==0.10.35", "numpy==2.5.5", "opencv-python-headless==4.14.0.94"]
PACOTES += ["absl-py", "attrs", "flatbuffers", "pillow==13.0.0", "pillow-heif==1.9.0"]
PACOTE_FFMPEG = "imageio-ffmpeg"

TESTE = ("import sys, types\n"
         "for n in ('matplotlib', 'matplotlib.pyplot'): sys.modules.setdefault(n, types.ModuleType(n))\n"
         "import numpy, cv2, PIL.Image, PIL.ImageFont\n"
         "from mediapipe.tasks.python import vision\n"
         "vision.FaceLandmarker\n")

ETAPAS = {
    "preparar": ("preparar.py", []), "musica": ("batidas.py", []), "plano": ("plano.py", []),
    "previa": ("render.py", ["--previa"]), "teste": ("render.py", ["--teste"]), "video": ("render.py", []),
    "configurar": ("configurar.py", []),
}


def ambiente_de(libs):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               GLOG_minloglevel="2", TF_CPP_MIN_LOG_LEVEL="3")
    if libs:
        env["PYTHONPATH"] = os.pathsep.join([str(libs)] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    return env


def funciona(python, libs):
    try:
        r = subprocess.run([str(python), "-c", TESTE], env=ambiente_de(libs), stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=120)
        return r.returncode == 0
    except Exception:
        return False


def ffmpeg_do_sistema():
    """O FFmpeg instalado, se ele souber gravar H.264 (alguns vêm sem)."""
    exe = shutil.which("ffmpeg")
    if not exe:
        return None
    try:
        saida = subprocess.run([exe, "-hide_banner", "-encoders"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               timeout=30).stdout.decode("utf-8", "ignore")
        return exe if "libx264" in saida else None
    except Exception:
        return None


def ffmpeg_das_libs(python, libs):
    try:
        r = subprocess.run([str(python), "-c", "import imageio_ffmpeg as f; print(f.get_ffmpeg_exe())"],
                           env=ambiente_de(libs), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60)
        exe = r.stdout.decode("utf-8", "ignore").strip().splitlines()[-1]
        return exe if os.path.exists(exe) else None
    except Exception:
        return None


def instalado(pacote):
    """O pacote (nome ou nome==versão) já está inteiro na pasta? (o pip grava esta marca por último)"""
    nome, _, versao = pacote.partition("==")
    return any(LIBS.glob("%s-%s.dist-info/RECORD" % (nome.replace("-", "_"), versao or "*")))


def instalar(pacotes):
    """Instala em três levas, pulando o que já está pronto: se o servidor interromper no meio, a próxima
    chamada continua de onde parou."""
    LIBS.mkdir(parents=True, exist_ok=True)
    faltam = [p for p in pacotes if not instalado(p)]
    grandes = [p for p in faltam if p.startswith(("mediapipe", "opencv"))]
    for leva in [[p] for p in grandes] + [[p for p in faltam if p not in grandes]]:
        if not leva:
            continue
        for tentativa in range(2):
            r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                                "--no-warn-script-location", "--no-deps", "--upgrade", "--target", str(LIBS)] + leva,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if r.returncode == 0:
                break
            time.sleep(2)
        else:
            return False, r.stdout.decode("utf-8", "ignore").strip()[-600:]
    return True, ""


def preparar_ambiente(avisar=True):
    """(python, pasta de bibliotecas ou None, ffmpeg). Guarda o resultado para as próximas chamadas."""
    assinatura = hashlib.sha1(json.dumps([PACOTES, sys.executable, str(SKILL)]).encode()).hexdigest()[:12]
    try:
        s = json.loads(SELO.read_text(encoding="utf-8"))
        if (s["assinatura"] == assinatura and os.path.exists(s["python"]) and os.path.exists(s["ffmpeg"])
                and (not s["libs"] or os.path.isdir(s["libs"]))):
            return s["python"], s["libs"], s["ffmpeg"]
    except Exception:
        pass

    python, libs, motivo = None, None, ""
    for p in (CASA / "venv" / "Scripts" / "python.exe", SKILL / ".venv" / "Scripts" / "python.exe", SKILL / ".venv" / "bin" / "python"):
        if p.exists() and funciona(p, None):
            python = str(p)
            break
    if not python and LIBS.is_dir() and funciona(sys.executable, LIBS):
        python, libs = sys.executable, str(LIBS)
    if not python:
        if avisar:
            print("Preparando o ambiente (só na primeira vez, até 2 minutos)...", flush=True)
        ok, motivo = instalar(PACOTES)
        if ok and funciona(sys.executable, LIBS):
            python, libs = sys.executable, str(LIBS)
    if not python and funciona(sys.executable, None):  # sem internet, mas o servidor já tem o necessário
        python = sys.executable
    if not python:
        if os.name == "nt":
            sys.exit("Falta instalar a skill neste computador: rode scripts/instalar.ps1.\n" + motivo)
        sys.exit("Não consegui instalar as bibliotecas do vídeo.\n" + motivo +
                 "\nNo Claude, confira em Configurações > Recursos se 'Execução de código' e o acesso à rede para "
                 "pacotes estão ligados (contas de equipe podem ter isso bloqueado pelo administrador).")

    exe = ffmpeg_do_sistema() or ffmpeg_das_libs(python, libs)
    if not exe:
        ok, motivo = instalar([PACOTE_FFMPEG])
        libs = libs or str(LIBS)
        exe = ffmpeg_das_libs(python, libs)
    if not exe:
        sys.exit("Não consegui instalar o FFmpeg (o programa que grava o vídeo).\n" + motivo)
    try:
        CASA.mkdir(parents=True, exist_ok=True)
        SELO.write_text(json.dumps({"assinatura": assinatura, "python": python, "libs": libs, "ffmpeg": exe}), encoding="utf-8")
    except OSError:
        pass
    return python, libs, exe


def diagnostico():
    t0 = time.time()
    print("sistema:", platform.platform(), "| python", platform.python_version(), "| processadores:", os.cpu_count())
    print("skill:", SKILL, "| casa:", CASA)
    try:
        d = shutil.disk_usage(str(Path.home()))
        print("disco livre: %.1f GB" % (d.free / 1e9))
    except OSError:
        pass
    for p in ("/mnt/user-data/uploads", "/mnt/user-data/outputs", "/mnt/skills"):
        print(" ", p, "existe" if os.path.isdir(p) else "não existe")
    python, libs, exe = preparar_ambiente()
    print("python usado:", python, "| bibliotecas:", libs or "do próprio python")
    print("ffmpeg:", exe)
    prova = ("import sys; sys.path.insert(0, %r)\n" % str(AQUI) + TESTE +
             "import numpy as np, mediapipe, subprocess, tempfile, os\n"
             "from comum import ffmpeg, fonte, FONTES, MODELO_ROSTO\n"
             "from preparar import rosto\n"
             "print('bibliotecas: numpy', numpy.__version__, '| opencv', cv2.__version__, '| mediapipe', mediapipe.__version__)\n"
             "[fonte(p) for p in FONTES]; print('fontes: ok')\n"
             "rosto(np.zeros((320, 240, 3), np.uint8)); print('detector de rosto: ok')\n"
             "f = os.path.join(tempfile.mkdtemp(), 't.mp4')\n"
             "q = np.zeros((10, 320, 180, 3), np.uint8).tobytes()\n"
             "subprocess.run([ffmpeg(), '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '180x320', '-r', '30', '-i', '-',\n"
             "                '-c:v', 'libx264', '-pix_fmt', 'yuv420p', f], input=q, check=True)\n"
             "print('gravar vídeo: ok' if os.path.getsize(f) > 300 else 'gravar vídeo: FALHOU')\n")
    r = subprocess.run([python, "-c", prova], env=dict(ambiente_de(libs), AD_FFMPEG=exe))
    print("resultado:", "tudo certo" if r.returncode == 0 else "FALHOU", "em %.0f s" % (time.time() - t0))
    return r.returncode


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    etapa, resto = sys.argv[1], sys.argv[2:]
    if etapa == "diagnostico":
        return diagnostico()
    if etapa not in ETAPAS:
        sys.exit("Etapa desconhecida: %s. Use: %s, diagnostico" % (etapa, ", ".join(ETAPAS)))
    python, libs, exe = preparar_ambiente()
    script, extra = ETAPAS[etapa]
    return subprocess.run([python, str(AQUI / script)] + resto + extra, env=dict(ambiente_de(libs), AD_FFMPEG=exe)).returncode


if __name__ == "__main__":
    sys.exit(main())
