#!/usr/bin/env python3
"""
Baixa o ZIP de dados H-2B do DOL, extrai o JSON, aplica pré-filtro
e gera um arquivo leve para consumo pela rotina de candidaturas.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_URL = "https://api.seasonaljobs.dol.gov/datahub-search/sjCaseData/zip/h2b/{data}"
TZ_BR = ZoneInfo("America/Sao_Paulo")

# Palavras-chave alinhadas ao perfil (inclui terminação de cabos elétricos e de rede)
TERMOS_INCLUSAO = [
    "electric", "low voltage", "cabling", "cable", "network", "fiber",
    "telecom", "wire", "wiring", "termination", "maintenance", "facilities",
    "laborer", "helper", "demolition", "installer", "technician",
    "landscap", "lawn", "mowing", "groundskeep", "golf",
    "dishwash", "cook"
]

# Exclusões explícitas
TERMOS_EXCLUSAO = [
    "agricultur", "farm", "crop", "harvest", "livestock", "ranch",
    "food truck", "mobile concession", "carnival", "amusement",
    "housekeep", "chef", "server", "waiter", "waitress"
]


def baixar_zip(url: str, destino: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, open(destino, "wb") as f:
            while True:
                bloco = resp.read(1024 * 1024)
                if not bloco:
                    break
                f.write(bloco)
    except urllib.error.HTTPError as e:
        sys.exit(f"Erro HTTP {e.code} ao baixar {url} (a data pode não ter arquivo disponível).")
    except urllib.error.URLError as e:
        sys.exit(f"Erro de conexão: {e.reason}")


def extrair_json(zip_path: Path, pasta_saida: Path) -> list[Path]:
    if not zipfile.is_zipfile(zip_path):
        sys.exit("O arquivo baixado não é um ZIP válido.")
    with zipfile.ZipFile(zip_path) as z:
        jsons = [n for n in z.namelist() if n.lower().endswith(".json")]
        if not jsons:
            sys.exit(f"Nenhum .json encontrado no ZIP. Conteúdo: {z.namelist()}")
        for nome in jsons:
            z.extract(nome, pasta_saida)
    return [pasta_saida / n for n in jsons]


def extrair_registros(dados) -> list[dict]:
    if isinstance(dados, list):
        return [item for item in dados if isinstance(item, dict)]
    if isinstance(dados, dict):
        for chave in ("data", "cases", "jobs", "items", "records"):
            if isinstance(dados.get(chave), list):
                return [item for item in dados[chave] if isinstance(item, dict)]
        # Fallback: pega a maior lista dentro do dict
        listas = [v for v in dados.values() if isinstance(v, list)]
        if listas:
            maior = max(listas, key=len)
            return [item for item in maior if isinstance(item, dict)]
    return []


def vaga_compativel(vaga: dict) -> bool:
    # Junta os campos textuais principais (ou o registro todo) para busca rápida
    texto = json.dumps(vaga, ensure_ascii=False).lower()
    if any(termo in texto for termo in TERMOS_EXCLUSAO):
        return False
    return any(termo in texto for termo in TERMOS_INCLUSAO)


def main():
    hoje_br = datetime.now(TZ_BR).date().isoformat()
    ap = argparse.ArgumentParser(description="Baixa, extrai e pré-filtra o JSON H-2B do DOL.")
    ap.add_argument("data", nargs="?", default=hoje_br,
                    help="Data no formato YYYY-MM-DD (padrão: hoje em America/Sao_Paulo)")
    ap.add_argument("-o", "--saida", default="tmp_h2b", help="Pasta temporária do ZIP/JSON bruto")
    ap.add_argument("--arquivo-final", default="dados/vagas_hoje.json",
                    help="Caminho do JSON pré-filtrado de saída")
    args = ap.parse_args()

    pasta = Path(args.saida)
    pasta.mkdir(parents=True, exist_ok=True)
    zip_path = pasta / f"h2b_{args.data}.zip"

    url = BASE_URL.format(data=args.data)
    print(f"Baixando {url} ...")
    baixar_zip(url, zip_path)
    print(f"ZIP salvo em {zip_path} ({zip_path.stat().st_size / 1e6:.1f} MB)")

    arquivos = extrair_json(zip_path, pasta)
    todas_vagas = []
    for arq in arquivos:
        with open(arq, encoding="utf-8") as f:
            dados = json.load(f)
        todas_vagas.extend(extrair_registros(dados))

    filtradas = [v for v in todas_vagas if vaga_compativel(v)]
    print(f"Total bruto: {len(todas_vagas)} | Após pré-filtro: {len(filtradas)}")

    saida_final = Path(args.arquivo_final)
    saida_final.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "data_referencia": args.data,
        "atualizado_em_brt": datetime.now(TZ_BR).isoformat(),
        "url_origem": url,
        "total_bruto": len(todas_vagas),
        "total_filtradas": len(filtradas),
        "vagas": filtradas
    }
    with open(saida_final, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"Arquivo final salvo em {saida_final}")


if __name__ == "__main__":
    main()
