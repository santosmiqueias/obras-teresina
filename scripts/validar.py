"""
Confere os dados do painel antes de publicar. Se algo estiver errado, termina
com erro e a automação não publica (o site continua com a última versão boa).

Uso: python scripts/validar.py
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path

DADOS = Path("docs/dados")
MIN_OBRAS = 4000         # o Piauí tem ~6.700 obras; muito menos indica falha na coleta
MIN_MUNICIPIOS_COM_OBRAS = 200
MIN_CONVENIOS = 3000
MAX_DIAS_BASE = 45       # a base do Obrasgov costuma ser atualizada a cada poucos dias
CAMPOS_OBRA = {"id_projeto", "nome", "situacao", "previsto", "pago", "pct_fisico", "alerta", "municipio_ibge", "lat", "lon"}
CAMPOS_CONV = {"numero", "objeto", "situacao", "valor_acordado", "valor_repassado", "repasses", "municipio_ibge"}


def validar() -> list[str]:
    erros: list[str] = []
    e = json.loads((DADOS / "estado.json").read_text(encoding="utf-8"))
    muns = e.get("municipios", [])
    if len(muns) != 224:
        erros.append(f"estado.json com {len(muns)} municípios (esperado: 224)")
    if sum(m["obras"] > 0 for m in muns) < MIN_MUNICIPIOS_COM_OBRAS:
        erros.append("poucos municípios com obras")
    t = e.get("totais", {})
    if t.get("obras", 0) < MIN_OBRAS:
        erros.append(f"só {t.get('obras')} obras (mínimo {MIN_OBRAS})")
    if t.get("convenios", 0) < MIN_CONVENIOS:
        erros.append(f"só {t.get('convenios')} convênios (mínimo {MIN_CONVENIOS})")
    base = e.get("data_atualizacao_base")
    if not base:
        erros.append("sem data de atualização da base")
    elif (date.today() - datetime.fromisoformat(base[:10]).date()).days > MAX_DIAS_BASE:
        erros.append(f"base do Obrasgov desatualizada ({base[:10]})")

    indice = json.loads((DADOS / "indice.json").read_text(encoding="utf-8"))
    if len(indice) != t.get("obras"):
        erros.append("índice de obras não bate com o total")
    arquivos = {p.stem for p in (DADOS / "m").glob("*.json")}
    faltando = ({str(m["ibge"]) for m in muns} | {"estadual"}) - arquivos
    if faltando:
        erros.append(f"arquivos de município ausentes: {sorted(faltando)[:5]}")

    capital = json.loads((DADOS / "m" / "2211001.json").read_text(encoding="utf-8"))
    obras, convs = capital.get("obras", []), capital.get("convenios", [])
    if obras and CAMPOS_OBRA - set(obras[0]):
        erros.append(f"campos ausentes nas obras: {sorted(CAMPOS_OBRA - set(obras[0]))}")
    if convs and CAMPOS_CONV - set(convs[0]):
        erros.append(f"campos ausentes nos convênios: {sorted(CAMPOS_CONV - set(convs[0]))}")
    for o in obras:
        if o.get("pct_fisico") is not None and not (0 <= o["pct_fisico"] <= 100.5):
            erros.append(f"execução física fora de 0–100% na obra {o['id_projeto']}")
            break
    if not capital.get("historico", {}).get("datas"):
        erros.append("histórico vazio")
    return erros


if __name__ == "__main__":
    erros = validar()
    if erros:
        print("Dados reprovados na validação:\n- " + "\n- ".join(erros))
        sys.exit(1)
    print("Dados aprovados na validação.")
