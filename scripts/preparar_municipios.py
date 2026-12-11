"""
Baixa do IBGE os dados fixos dos municípios do estado (rodar só uma vez, ou
quando o IBGE publicar dados novos):

  data/municipios_<uf>.csv     código IBGE, nome e população (Censo 2022)
  docs/geo/municipios_<uf>.json contorno dos municípios (GeoJSON simplificado)

Uso: python scripts/preparar_municipios.py --uf-ibge 22 --uf PI
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
import requests

API = "https://servicodados.ibge.gov.br/api"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uf-ibge", default="22", help="código IBGE do estado (Piauí = 22)")
    ap.add_argument("--uf", default="PI")
    args = ap.parse_args()

    s = requests.Session()
    mun = s.get(f"{API}/v1/localidades/estados/{args.uf_ibge}/municipios", timeout=60).json()
    pop = s.get(f"{API}/v3/agregados/4709/periodos/2022/variaveis/93",
                params={"localidades": f"N6[N3[{args.uf_ibge}]]"}, timeout=120).json()
    populacao = {x["localidade"]["id"]: int(x["serie"]["2022"]) for x in pop[0]["resultados"][0]["series"]}
    df = pd.DataFrame([{"cod_ibge": int(m["id"]), "nome": m["nome"], "populacao_2022": populacao.get(str(m["id"]))} for m in mun])
    df.sort_values("nome").to_csv(f"data/municipios_{args.uf.lower()}.csv", index=False, encoding="utf-8")

    malha = s.get(f"{API}/v3/malhas/estados/{args.uf_ibge}",
                  params={"intrarregiao": "municipio", "formato": "application/vnd.geo+json", "qualidade": "minima"},
                  timeout=120).json()
    nomes = dict(zip(df.cod_ibge.astype(str), df.nome))
    for f in malha["features"]:
        f["properties"] = {"ibge": int(f["properties"]["codarea"]), "nome": nomes.get(f["properties"]["codarea"])}
    Path("docs/geo").mkdir(parents=True, exist_ok=True)
    Path(f"docs/geo/municipios_{args.uf.lower()}.json").write_text(json.dumps(malha, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(df)} municípios, população total {df.populacao_2022.sum():,}; {len(malha['features'])} contornos")


if __name__ == "__main__":
    main()
