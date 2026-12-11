"""
Guarda uma "foto" do estado de cada obra a cada atualização da base do
Obrasgov.br, para acompanhar a evolução ao longo do tempo.

O Obrasgov só informa o valor atual (situação, % executado, valores pagos);
ele não guarda histórico. Por isso o histórico deste projeto começa na data
da primeira coleta e cresce a cada execução semanal da automação.

  data/historico/estado_<AAAA-MM-DD>.csv   foto do estado inteiro (desde 11/12/2026)
  data/historico/obras_<AAAA-MM-DD>.csv    fotos antigas, só de Teresina (versão municipal)

Entrada: data/obras_<uf>.csv e data/metadados.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

COLUNAS = ["id_projeto", "municipio_ibge", "situacao", "pct_exec_fisica", "valor_empenhado", "valor_pago", "prazo_vencido"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uf", default="PI")
    ap.add_argument("--dados", default="data")
    args = ap.parse_args()

    dados = Path(args.dados)
    meta = json.loads((dados / "metadados.json").read_text(encoding="utf-8"))
    data_base = (meta.get("data_atualizacao_base") or meta["coletado_em"])[:10]

    df = pd.read_csv(dados / f"obras_{args.uf.lower()}.csv", usecols=COLUNAS)
    df["municipio_ibge"] = df.municipio_ibge.astype("Int64")
    pasta = dados / "historico"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"estado_{data_base}.csv"
    df.sort_values("id_projeto").to_csv(destino, index=False, encoding="utf-8")
    print(f"Foto de {len(df)} obras em {destino} ({len(list(pasta.glob('estado_*.csv')))} fotos estaduais)")


if __name__ == "__main__":
    main()
