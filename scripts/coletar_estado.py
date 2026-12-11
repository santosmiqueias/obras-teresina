"""
Coleta as obras com recursos federais de um estado inteiro na API de Dados
Abertos do Obrasgov.br (https://api-publica.obrasgov.gestao.gov.br/obras/docs).

Em vez de consultar obra por obra (4 chamadas × milhares de obras), baixa em
lote e filtra:
  1. /geometria?sg_uf=PI              -> obras com localização no estado
  2. /projeto-investimento?uf_principal=PI (+ as que faltarem, por ID)
  3. /execucao-fisica, /empenho e /historico-situacao-cancelada-paralisada:
     tabelas nacionais inteiras, filtradas pelos IDs do estado

Uso:   python scripts/coletar_estado.py [--uf PI] [--workers 6]
Saída: data/raw_estado/*.json (fora do git) e data/metadados.json
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

BASE = "https://api-publica.obrasgov.gestao.gov.br/obras"
PAGE = 200  # máximo aceito pela API

sessao = requests.Session()
sessao.headers["Accept"] = "application/json"


def get(endpoint: str, params: dict, tentativas: int = 6) -> dict:
    for i in range(tentativas):
        try:
            r = sessao.get(f"{BASE}/{endpoint}", params=params, timeout=120)
            if r.status_code == 200:
                return r.json()
            if r.status_code not in (429, 500, 502, 503, 504):
                r.raise_for_status()
        except requests.RequestException:
            if i == tentativas - 1:
                raise
        time.sleep(min(60, 2 ** i))
    raise RuntimeError(f"Falha após {tentativas} tentativas: {endpoint} {params}")


def todas_paginas(endpoint: str, params: dict, workers: int, rotulo: str) -> list[dict]:
    """Baixa todas as páginas; a primeira diz quantas são, as demais vão em paralelo."""
    primeira = get(endpoint, {**params, "pagina": 1, "tamanho_da_pagina": PAGE})
    total = primeira.get("total_pages") or 0
    itens = list(primeira.get("data", []))
    if total > 1:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for n, d in enumerate(ex.map(lambda p: get(endpoint, {**params, "pagina": p, "tamanho_da_pagina": PAGE}),
                                         range(2, total + 1)), 2):
                itens.extend(d.get("data", []))
                if n % 50 == 0 or n == total:
                    print(f"  {rotulo}: página {n}/{total}")
    print(f"{rotulo}: {len(itens)} registros")
    return itens


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uf", default="PI")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--saida", default="data")
    args = ap.parse_args()

    raw = Path(args.saida) / "raw_estado"
    raw.mkdir(parents=True, exist_ok=True)
    atualizacao = get("data-atualizacao", {}).get("data_ultima_atualizacao")
    print(f"Base do Obrasgov atualizada em {atualizacao}")

    geos = todas_paginas("geometria", {"sg_uf": args.uf}, args.workers, "geometrias")
    ids = {g["id_projeto_investimento"] for g in geos}

    projetos = {p["id_projeto_investimento"]: p
                for p in todas_paginas("projeto-investimento", {"uf_principal": args.uf}, args.workers, "projetos (UF principal)")}
    faltam = sorted(ids - set(projetos))
    print(f"{len(faltam)} obras com localização no estado e UF principal de fora: buscando por ID")
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for d in ex.map(lambda i: get("projeto-investimento", {"id_projeto_investimento": i}), faltam):
            for p in d.get("data", []):
                projetos[p["id_projeto_investimento"]] = p
    ids |= set(projetos)

    tabelas = {}
    for ep in ("execucao-fisica", "empenho", "historico-situacao-cancelada-paralisada"):
        tabelas[ep] = [x for x in todas_paginas(ep, {}, args.workers, ep) if x.get("id_projeto_investimento") in ids]
        print(f"  {len(tabelas[ep])} do estado")

    for nome, dados in [("geometrias", geos), ("projetos", list(projetos.values())), *tabelas.items()]:
        (raw / f"{nome}.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")

    (Path(args.saida) / "metadados.json").write_text(json.dumps({
        "fonte": BASE,
        "uf": args.uf,
        "data_atualizacao_base": atualizacao,
        "coletado_em": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "projetos": len(projetos),
        "geometrias": len(geos),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Concluído: {len(projetos)} obras. Agora rode: python scripts/processar_estado.py")


if __name__ == "__main__":
    main()
