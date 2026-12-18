"""Configuração feita uma vez só (primeiro uso). Fica em ~/.antes-depois/config.json.

Uso:
  python configurar.py --mostrar
  python configurar.py --final "@clinica" --textos efeito|procedimento --musica <arquivo>|app|nenhuma
                       [--abertura "frase padrão"] [--estilo anotacoes|mapa|rapido|contorno|cartao|doses]
Qualquer campo pode ser mudado depois rodando de novo só com ele.
"""
import argparse
import sys
from pathlib import Path

from comum import ABERTURA_PADRAO, CONFIG, gravar_json, ler_config, utf8


def main():
    utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--mostrar", action="store_true")
    ap.add_argument("--final", help='@ ou nome da clínica no fim; "nenhum" para não usar')
    ap.add_argument("--textos", choices=["efeito", "procedimento"])
    ap.add_argument("--musica", help='arquivo de música padrão, "app" (música escolhida no Instagram) ou "nenhuma"')
    ap.add_argument("--abertura")
    ap.add_argument("--estilo", choices=["anotacoes", "mapa", "rapido", "contorno", "cartao", "doses", "foco", "cortina", "ritmo", "roleta"], help="estilo padrão dos vídeos")
    a = ap.parse_args()
    cfg = ler_config()
    if a.final is not None:
        cfg["final"] = None if a.final.strip().lower() in ("", "nenhum", "nao", "não") else a.final.strip()
    if a.textos:
        cfg["textos"] = a.textos
    if a.musica is not None:
        m = a.musica.strip()
        if m.lower() in ("app", "nenhuma"):
            cfg["musica"] = m.lower()
        else:
            p = Path(m).expanduser().resolve()
            if not p.exists():
                sys.exit(f"Música não encontrada: {p}")
            cfg["musica"] = str(p)
    if a.abertura:
        cfg["abertura"] = a.abertura.strip()
    if a.estilo:
        cfg["estilo"] = a.estilo
    if not a.mostrar:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        gravar_json(CONFIG, cfg)
    if not cfg:
        print("Sem configuração ainda.")
        return
    print("configuração:", CONFIG)
    print("  @ no final:", cfg.get("final") or "não usar")
    print("  textos:", cfg.get("textos", "efeito"))
    print("  música:", cfg.get("musica", "nenhuma"))
    print("  abertura:", cfg.get("abertura", ABERTURA_PADRAO))
    print("  estilo padrão:", cfg.get("estilo", "anotacoes"))


if __name__ == "__main__":
    main()
