"""
Gera os dados do site em docs/dados/:

  estado.json        resumo do estado e de cada município (mapa e ranking)
  m/<ibge>.json      obras, convênios e histórico de um município
  m/estadual.json    obras estaduais, nacionais ou de vários municípios e
                     convênios do Governo do Estado
  indice.json        em qual arquivo está cada obra (para a página da obra)

Entradas: data/obras_<uf>.csv, convenios_<uf>.csv, repasses_<uf>.csv,
municipios_<uf>.csv e as fotos semanais em data/historico/.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
from pathlib import Path

import pandas as pd

UF_NOME = {"PI": "Piauí"}
CAPITAL = {"PI": 2211001}  # as fotos antigas (obras_*.csv) cobrem só a capital
CAMPOS_TEXTO = ["id_projeto", "nome", "situacao", "natureza", "tipo", "repassador", "orgao_responsavel", "executor",
                "dt_inicial_prevista", "dt_final_prevista", "data_paralisacao_cancelamento", "justificativa",
                "escopo", "confianca_municipio"]
SITUACOES_ALERTA = {"Paralisada", "Inacabada"}


def limpo(v):
    if v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NA:
        return None
    if isinstance(v, str):  # remove caracteres de controle e espaços repetidos
        v = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f-\x9f�]", " ", v)).strip()
    return v


def num(v):
    v = limpo(v)
    return None if v is None else float(v)


def serie_historica(fotos: list[tuple[str, pd.DataFrame]]) -> dict[str, list]:
    """Para cada obra, os pontos [data, situação, % executado, pago] em que algo mudou."""
    series: dict[str, list] = {}
    for data, df in fotos:
        for r in df.to_dict("records"):
            ponto = [data, r["situacao"], num(r["pct_exec_fisica"]), num(r["valor_pago"])]
            s = series.setdefault(r["id_projeto"], [])
            if not s or s[-1][1:] != ponto[1:]:
                s.append(ponto)
    return series


def mudancas(anterior: pd.DataFrame, atual: pd.DataFrame) -> list[dict]:
    """Lista o que mudou em cada obra entre duas fotos."""
    ant = anterior.set_index("id_projeto")
    out = []
    for r in atual.to_dict("records"):
        oid = r["id_projeto"]
        if oid not in ant.index:
            out.append({"id": oid, "tipo": "nova", "para": r["situacao"]})
            continue
        a = ant.loc[oid]
        if a["situacao"] != r["situacao"]:
            out.append({"id": oid, "tipo": "situacao", "de": a["situacao"], "para": r["situacao"]})
        pa, pr = num(a["pct_exec_fisica"]), num(r["pct_exec_fisica"])
        if pr is not None and (pa is None or abs(pr - pa) >= 1):
            out.append({"id": oid, "tipo": "execucao", "de": pa, "para": pr})
        va, vr = num(a["valor_pago"]) or 0, num(r["valor_pago"]) or 0
        if vr - va >= 1:
            out.append({"id": oid, "tipo": "pagamento", "de": va, "para": vr})
        if bool(a["prazo_vencido"]) != bool(r["prazo_vencido"]) and r["situacao"] == "Em execução":
            out.append({"id": oid, "tipo": "prazo_vencido" if r["prazo_vencido"] else "prazo_regularizado"})
    return out


def carregar_fotos(pasta: Path, municipio_de: dict[str, int | None], capital: int) -> list[tuple[str, pd.DataFrame, set | None]]:
    """Fotos em ordem de data: (data, tabela, municípios cobertos; None = todos)."""
    fotos = []
    for a in sorted(pasta.glob("*.csv"), key=lambda p: p.stem.split("_")[-1]):
        df = pd.read_csv(a)
        if a.stem.startswith("obras_"):  # foto antiga da versão municipal: só vale para a capital
            df["municipio_ibge"] = df.id_projeto.map(municipio_de)
            df = df[df.municipio_ibge == capital]
            cobertura = {capital}
        else:
            cobertura = None
        df["municipio_ibge"] = pd.to_numeric(df.municipio_ibge, errors="coerce")
        fotos.append((a.stem.split("_")[-1], df, cobertura))
    return fotos


def historico_do_grupo(fotos, chave, ids: set[str]) -> dict:
    """Série das obras do grupo e mudanças entre a última foto e a anterior que cobre o grupo."""
    if not fotos:
        return {"datas": [], "series": {}, "mudancas": [], "comparado_com": None}
    cobre = [f for f in fotos if f[2] is None or chave in f[2]]
    filtra = lambda df: df[df.id_projeto.isin(ids)]
    series = {k: v for k, v in serie_historica([(d, filtra(df)) for d, df, _ in cobre]).items() if len(v) > 1}
    h = {"datas": [d for d, _, _ in cobre], "series": series, "mudancas": [], "comparado_com": None}
    if len(cobre) >= 2:
        h["comparado_com"] = cobre[-2][0]
        h["mudancas"] = mudancas(filtra(cobre[-2][1]), filtra(cobre[-1][1]))
    return h


def obra_site(r: dict, conv_por_obra: dict) -> dict:
    tem_fin = bool(r["tem_dados_financeiros"])
    previsto = None if r["valor_simbolico"] else limpo(r["valor_previsto"])
    # programas nacionais (ex.: "Expansão dos Hospitais Universitários Federais") têm valor
    # do país inteiro: ficam fora das somas do estado, mas o valor aparece na página da obra
    nacional = r.get("confianca_municipio") == "programa nacional"
    previsto_nacional, previsto = (previsto, None) if nacional else (None, previsto)
    o = {k: limpo(r.get(k)) for k in CAMPOS_TEXTO}
    preciso = bool(r["localizacao_precisa"])
    o.update({
        "municipio_ibge": int(r["municipio_ibge"]) if limpo(r["municipio_ibge"]) is not None else None,
        "previsto": previsto,
        "empenhado": r["valor_empenhado"] if tem_fin else None,
        "pago": r["valor_pago"] if tem_fin else None,
        "pct_pago": round(r["valor_pago"] / previsto * 100, 1) if tem_fin and previsto else None,
        "pct_fisico": limpo(r["pct_exec_fisica"]),
        "prazo_vencido": bool(r["prazo_vencido"]),
        "alerta": bool(r["situacao"] in SITUACOES_ALERTA or r["prazo_vencido"]),
        "lat": round(r["latitude"], 5) if preciso else None,
        "lon": round(r["longitude"], 5) if preciso else None,
        "convenios": conv_por_obra.get(r["id_projeto"], []),
    })
    if previsto_nacional:
        o["previsto_nacional"] = previsto_nacional
        o["pct_pago"] = None
    return o


def resumo(obras: list[dict], convs: list[dict]) -> dict:
    soma = lambda it, k: round(sum(x.get(k) or 0 for x in it), 2)
    validos = [c for c in convs if c["grupo_situacao"] != "Cancelado ou anulado"]
    andamento = [c for c in validos if c["grupo_situacao"] == "Em andamento"]
    sem = [c for c in andamento if c["sem_repasse"]]
    fin = [o for o in obras if o["pago"] is not None]
    return {
        "obras": len(obras),
        "em_execucao": sum(o["situacao"] == "Em execução" for o in obras),
        "concluidas": sum(o["situacao"] == "Concluída" for o in obras),
        "paradas": sum(o["situacao"] in SITUACOES_ALERTA for o in obras),
        "prazo_vencido": sum(o["prazo_vencido"] for o in obras),
        "alertas": sum(o["alerta"] for o in obras),
        "previsto": soma(obras, "previsto"),
        "previsto_alerta": soma([o for o in obras if o["alerta"]], "previsto"),
        "pago": soma(fin, "pago"),
        "com_pagamento": len(fin),
        "no_mapa": sum(o["lat"] is not None for o in obras),
        "convenios": len(validos),
        "acordado": soma(validos, "valor_acordado"),
        "repassado": soma(validos, "valor_repassado"),
        "andamento": len(andamento),
        "andamento_acordado": soma(andamento, "valor_acordado"),
        "andamento_repassado": soma(andamento, "valor_repassado"),
        "sem_repasse": len(sem),
        "sem_repasse_valor": soma(sem, "valor_acordado"),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uf", default="PI")
    ap.add_argument("--dados", default="data")
    ap.add_argument("--saida", default="docs/dados")
    args = ap.parse_args()

    uf, dados, saida = args.uf.lower(), Path(args.dados), Path(args.saida)
    if (saida / "m").exists():
        shutil.rmtree(saida / "m")
    (saida / "m").mkdir(parents=True)
    meta = json.loads((dados / "metadados.json").read_text(encoding="utf-8"))
    meta_conv = json.loads((dados / "metadados_convenios.json").read_text(encoding="utf-8"))
    municipios = pd.read_csv(dados / f"municipios_{uf}.csv")

    # convênios e repasses
    cv = pd.read_csv(dados / f"convenios_{uf}.csv", dtype={"numero": str, "numero_original": str})
    repasses: dict[str, list] = {}
    for r in pd.read_csv(dados / f"repasses_{uf}.csv", dtype={"numero": str}).itertuples():
        repasses.setdefault(r.numero, []).append([r.data, round(float(r.valor), 2)])
    convs_por_grupo: dict = {}
    conv_por_obra: dict[str, list] = {}
    for r in cv.to_dict("records"):
        c = {k: limpo(v) for k, v in r.items()}
        c["municipio_ibge"] = int(c["municipio_ibge"]) if c["municipio_ibge"] is not None else None
        c["obras_relacionadas"] = [o for o in (c["obras_relacionadas"] or "").split("; ") if o]
        c["vencido_incompleto"] = bool(c["vigencia_vencida"] and (c["pct_repassado"] or 0) < 99)
        c["repasses"] = repasses.get(c["numero"], [])
        for oid in c["obras_relacionadas"]:
            conv_por_obra.setdefault(oid, []).append(
                {"numero": c["numero"], "acordado": c["valor_acordado"], "repassado": c["valor_repassado"]})
        convs_por_grupo.setdefault(c["municipio_ibge"] or "estadual", []).append(c)

    # obras
    df = pd.read_csv(dados / f"obras_{uf}.csv")
    obras_por_grupo: dict = {}
    indice = {}
    for r in df.to_dict("records"):
        o = obra_site(r, conv_por_obra)
        chave = o["municipio_ibge"] if o["escopo"] == "municipal" and o["municipio_ibge"] else "estadual"
        obras_por_grupo.setdefault(chave, []).append(o)
        indice[o["id_projeto"]] = chave

    # histórico
    fotos = carregar_fotos(dados / "historico", dict(zip(df.id_projeto, df.municipio_ibge)), CAPITAL.get(args.uf))

    comum = {"uf": args.uf, "uf_nome": UF_NOME.get(args.uf, args.uf), "data_atualizacao_base": meta.get("data_atualizacao_base"),
             "arquivo_portal": meta_conv.get("arquivo")}
    estado = {**comum, "municipios": [], "estadual": None}
    grupos = [(int(m.cod_ibge), m.nome, int(m.populacao_2022)) for m in municipios.itertuples()] + [("estadual", None, None)]
    for chave, nome, pop in grupos:
        obras, convs = obras_por_grupo.get(chave, []), convs_por_grupo.get(chave, [])
        nome = nome or f"Obras estaduais e de vários municípios ({comum['uf_nome']})"
        hist = historico_do_grupo(fotos, chave, {o["id_projeto"] for o in obras})
        (saida / "m" / f"{chave}.json").write_text(json.dumps({
            **comum, "ibge": chave, "nome": nome, "populacao": pop, "obras": obras, "convenios": convs, "historico": hist,
        }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        r = {"ibge": chave, "nome": nome, "populacao": pop, **resumo(obras, convs)}
        if chave == "estadual":
            estado["estadual"] = r
        else:
            estado["municipios"].append(r)
    estado["totais"] = resumo([o for g in obras_por_grupo.values() for o in g], [c for g in convs_por_grupo.values() for c in g])
    estado["populacao"] = int(municipios.populacao_2022.sum())
    (saida / "estado.json").write_text(json.dumps(estado, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (saida / "indice.json").write_text(json.dumps(indice, separators=(",", ":")), encoding="utf-8")

    tam = sum(p.stat().st_size for p in (saida / "m").glob("*.json")) / 1e6
    maior = max((saida / "m").glob("*.json"), key=lambda p: p.stat().st_size)
    print(f"{len(grupos)} arquivos em {saida}/m ({tam:.1f} MB; maior: {maior.name}, {maior.stat().st_size / 1e6:.1f} MB)")
    print(f"estado.json: {(saida / 'estado.json').stat().st_size // 1024} KB | indice.json: {len(indice)} obras")
    print(f"fotos no histórico: {[(d, 'todos' if c is None else sorted(c)) for d, _, c in fotos]}")


if __name__ == "__main__":
    main()
