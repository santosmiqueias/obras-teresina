"""
Limpa os convênios do estado e liga cada um às obras do Obrasgov quando o
número do convênio aparece no cadastro da obra.

Entrada: data/convenios_raw_<uf>.csv, data/convenios_ob_raw_<uf>.csv e data/raw_estado/
Saída:   data/convenios_<uf>.csv e data/repasses_<uf>.csv (cada repasse)

Escopo e definições:
  - só convênios com fim de vigência a partir de 2015;
  - cada convênio vai para o município do recebedor; os do Governo do Estado e
    de outros órgãos estaduais vão para o grupo estadual (a sede fica na capital,
    mas eles valem para o estado todo);
  - valor_acordado = VALOR CONVÊNIO; valor_repassado = VALOR LIBERADO
    (o quanto a União já transferiu ao convenente);
  - sem_repasse: convênio em andamento que ainda não recebeu nenhum repasse;
  - vigencia_vencida: em andamento, com data final de vigência já passada.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd

from municipios import Municipios

GRUPOS_SITUACAO = {
    "Em andamento": {"EM EXECUÇÃO", "NORMAL", "ADIMPLENTE", "INADIMPLENTE", "INADIMPLÊNCIA SUSPENSA"},
    "Prestação de contas": {"AGUARDANDO PRESTAÇÃO DE CONTAS", "PRESTAÇÃO DE CONTAS EM ANÁLISE",
                            "PRESTAÇÃO DE CONTAS ENVIADA PARA ANÁLISE", "PRESTAÇÃO DE CONTAS EM COMPLEMENTAÇÃO",
                            "PRESTAÇÃO DE CONTAS INICIADA POR ANTECIPAÇÃO", "PRESTAÇÃO DE CONTAS APROVADA",
                            "PRESTAÇÃO DE CONTAS APROVADA COM RESSALVAS", "PRESTAÇÃO DE CONTAS REJEITADA"},
    "Concluído": {"CONCLUÍDO", "BAIXADO", "ARQUIVADO"},
    "Cancelado ou anulado": {"CONVÊNIO ANULADO", "EXCLUÍDO", "CANCELADO", "RESCINDIDO"},
}
RECEBEDORES = {
    "Administração Pública Municipal": "Prefeitura",
    "Administração Pública Estadual ou do Distrito Federal": "Governo do Estado",
    "Entidades Sem Fins Lucrativos": "Entidades sem fins lucrativos",
    "Administração Pública": "Outros órgãos públicos",
    "Entidades Empresariais Privadas": "Empresas",
}
RE_NUM = re.compile(r"(?<![\d.,])(\d{6})(?![\d.,])")


RE_ESTADUAL = re.compile(r"ESTADO D[OE]|ESTADUAL|SECRETARIA DE ESTADO|GOVERNO DO ESTADO", re.IGNORECASE)


def e_orgao_estadual(tipo: str, nome: str) -> bool:
    return tipo == "Administração Pública" and bool(RE_ESTADUAL.search(nome or ""))


def numero(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.str.replace(".", "", regex=False).str.replace(",", ".", regex=False), errors="coerce")


def data_iso(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, format="%d/%m/%Y", errors="coerce").dt.strftime("%Y-%m-%d")


def grupo(situacao: str) -> str:
    return next((g for g, ss in GRUPOS_SITUACAO.items() if situacao in ss), "Outros")


def obras_por_convenio(raw_dir: Path, numeros: set[str]) -> dict[str, list[str]]:
    """Procura números de convênio nos textos do cadastro de cada obra (coleta estadual)."""
    carregar = lambda n: json.loads((raw_dir / f"{n}.json").read_text(encoding="utf-8"))
    textos: dict[str, list[str]] = {}
    for p in carregar("projetos"):
        textos[p["id_projeto_investimento"]] = [p.get(k) or "" for k in
                                                ("desc_nome", "desc_projeto", "desc_meta_global", "obs_pertinentes_intervencao")]
    for e in carregar("empenho"):
        textos.setdefault(e["id_projeto_investimento"], []).append(e.get("descricao_empenho") or "")
    mapa: dict[str, list[str]] = {}
    for pid, ts in textos.items():
        for n in set(RE_NUM.findall(" ".join(ts))) & numeros:
            mapa.setdefault(n, []).append(pid)
    return mapa


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uf", default="PI")
    ap.add_argument("--dados", default="data")
    args = ap.parse_args()

    dados = Path(args.dados)
    uf = args.uf.lower()
    mun = Municipios.do_arquivo(dados / f"municipios_{uf}.csv")
    df = pd.read_csv(dados / f"convenios_raw_{uf}.csv", dtype=str)
    df = df[df["TIPO CONVENENTE"].isin(RECEBEDORES)]
    fim = pd.to_datetime(df["DATA FINAL VIGÊNCIA"], format="%d/%m/%Y", errors="coerce")
    df = df[fim >= "2015-01-01"].copy()

    hoje = date.today().isoformat()
    recebedor = df["TIPO CONVENENTE"].map(RECEBEDORES)
    # órgãos estaduais classificados só como "Administração Pública" (ex.: Fundo de
    # Saúde do Estado do Piauí) também são do Governo do Estado
    estadual = [e_orgao_estadual(t, n) for t, n in zip(df["TIPO CONVENENTE"], df["NOME CONVENENTE"])]
    recebedor = recebedor.where(~pd.Series(estadual, index=df.index), "Governo do Estado")
    out = pd.DataFrame({
        "numero": df["NÚMERO CONVÊNIO"],
        "numero_original": df["NÚMERO ORIGINAL"],
        "objeto": df["OBJETO DO CONVÊNIO"].str.replace(r"\s+", " ", regex=True).str.strip(),
        "situacao": df["SITUAÇÃO CONVÊNIO"],
        "grupo_situacao": df["SITUAÇÃO CONVÊNIO"].map(grupo),
        "instrumento": df["TIPO INSTRUMENTO"],
        "recebedor": recebedor,
        "convenente": df["NOME CONVENENTE"],
        # convênios do Governo do Estado valem para o estado todo, mesmo com sede na capital
        "municipio_ibge": [None if r == "Governo do Estado" else mun.codigo(m) for r, m in zip(recebedor, df["NOME MUNICÍPIO"])],
        "orgao_superior": df["NOME ÓRGÃO SUPERIOR"],
        "concedente": df["NOME ÓRGÃO CONCEDENTE"],
        "valor_acordado": numero(df["VALOR CONVÊNIO"]),
        "valor_repassado": numero(df["VALOR LIBERADO"]),
        "contrapartida": numero(df["VALOR CONTRAPARTIDA"]),
        "inicio_vigencia": data_iso(df["DATA INÍCIO VIGÊNCIA"]),
        "fim_vigencia": data_iso(df["DATA FINAL VIGÊNCIA"]),
        "ultimo_repasse": data_iso(df["DATA ÚLTIMA LIBERAÇÃO"]),
        "valor_ultimo_repasse": numero(df["VALOR ÚLTIMA LIBERAÇÃO"]),
    })
    out["municipio_ibge"] = out.municipio_ibge.astype("Int64")
    andamento = out.grupo_situacao == "Em andamento"
    out["pct_repassado"] = (out.valor_repassado / out.valor_acordado * 100).round(1).where(out.valor_acordado > 0)
    out["sem_repasse"] = andamento & (out.valor_repassado.fillna(0) == 0)
    out["vigencia_vencida"] = andamento & (out.fim_vigencia < hoje)

    mapa = obras_por_convenio(dados / "raw_estado", set(out.numero))
    out["obras_relacionadas"] = out.numero.map(lambda n: "; ".join(sorted(mapa.get(n, []))))

    out = out.sort_values("valor_acordado", ascending=False)
    destino = dados / f"convenios_{uf}.csv"
    out.to_csv(destino, index=False, encoding="utf-8-sig")

    # repasses individuais (ordens bancárias) dos convênios no escopo
    ob = pd.read_csv(dados / f"convenios_ob_raw_{uf}.csv", dtype=str)
    ob = ob[ob["NÚMERO CONVÊNIO"].isin(set(out.numero))]
    rep = pd.DataFrame({
        "numero": ob["NÚMERO CONVÊNIO"],
        "data": data_iso(ob["DATA EMISSÃO OB"]),
        "valor": numero(ob["VALOR LIBERADO"]),
        "ordem_bancaria": ob["NÚMERO DA ORDEM BANCÁRIA"],
    }).dropna(subset=["data"]).sort_values(["data", "numero"])
    rep.to_csv(dados / f"repasses_{uf}.csv", index=False, encoding="utf-8-sig")

    validos = out[out.grupo_situacao != "Cancelado ou anulado"]
    print(f"{len(out)} convênios (vigência desde 2015) -> {destino}; {len(rep)} repasses -> {dados}/repasses_{uf}.csv")
    print("  por recebedor:", validos.recebedor.value_counts().to_dict())
    print(f"  sem município identificado (fora o Governo do Estado): "
          f"{(out.municipio_ibge.isna() & (out.recebedor != 'Governo do Estado')).sum()}")
    print(f"  em andamento sem nenhum repasse: {int(out.sem_repasse.sum())} | ligados a obras: {(out.obras_relacionadas != '').sum()}")


if __name__ == "__main__":
    main()
