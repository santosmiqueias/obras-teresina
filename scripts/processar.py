"""
Transforma as respostas brutas da coleta estadual (data/raw_estado/) em uma
tabela única: data/obras_<uf>.csv — uma linha por obra, já atribuída a um
município (ou ao grupo "estadual / vários municípios").

Atribuição do município (coluna municipio_ibge e confianca_municipio):
  1. o nome da obra cita exatamente um município do estado -> esse município
     (confiança "nome");
  2. cita vários: fica no município da localização se ele está entre os
     citados; senão vai para "vários municípios";
  3. não cita nenhum: obra de abrangência estadual ("Estado do Piauí",
     "municípios") ou programa nacional (UF principal de fora) vai para o
     grupo estadual; senão usa o município da localização cadastrada
     (confiança "localização"), se for um só.

Definições (veja também a seção "Metodologia" do README):
  valor_previsto     soma de investimentos_previstos (todas as fontes)
  valor_empenhado    soma de valor_empenho
  valor_pago         soma de pago + rppago (restos a pagar pagos)
  pct_pago           valor_pago / valor_previsto
  pct_exec_fisica    percentual do registro de execução física mais recente
  prazo_vencido      situação "Em execução" e dt_final_prevista já passou
  abrangencia_ampla  projeto estadual/nacional que apenas tem um ponto em
                     Teresina (nome cita "Estado" ou UF principal != PI)
  ponto_generico     coordenada repetida em 3 ou mais obras do mesmo município
                     (ponto padrão, como o centro da cidade: não é o endereço da obra)
  valor_simbolico    valor_previsto <= R$ 1 (preenchimento de cadastro)
  outro_municipio    nome cita outro município do PI ("- Floriano - PI",
                     "em Uruçuí/PI"): provavelmente não fica em Teresina
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd

from municipios import Municipios, normaliza

SITUACOES_PROBLEMA = {"Paralisada", "Inacabada"}
RE_CIDADE = re.compile(
    r"(?:-\s*|\bem\s+|\bde\s+)([A-ZÀ-Úa-zà-ú][A-Za-zÀ-ú' ]{2,40}?)\s*(?:\([^)]*\))?\s*(?:-|/)\s*PI\b")


def cidade_citada(nome: str) -> str | None:
    if "municípios" in (nome or "").lower() or "municipios" in (nome or "").lower():
        return "vários municípios"
    for m in RE_CIDADE.finditer(nome or ""):
        trecho = m.group(1).strip()
        if "teresina" in trecho.lower():  # "vias de Teresina", "Município de Teresina"
            continue
        # "sistema de esgotamento em Floriano" -> "Floriano" (sem quebrar "Prata do Piauí")
        cidade = re.split(r"\s+em\s+", trecho)[-1]
        if cidade.lower() not in {"teresina", "estado do piauí", "piauí", "piaui"}:
            return cidade
    return None


def soma(itens: list[dict], *campos: str) -> float:
    return float(sum((i.get(c) or 0) for i in itens for c in campos))


def juntar(itens: list[dict], campo: str) -> str:
    return "; ".join(sorted({i[campo] for i in itens if i.get(campo)}))


def linha(d: dict, hoje: str) -> dict | None:
    if not d["projeto-investimento"]:
        return None
    p = d["projeto-investimento"][0]
    emp = d["empenho"]
    hist = sorted(d["historico-situacao-cancelada-paralisada"],
                  key=lambda h: h.get("data_historico_situacao_investimento") or "")
    exe = sorted(d["execucao-fisica"],
                 key=lambda e: (e.get("dt_atualizacao_execucao") or "",
                                e.get("dt_cadastro_execucao") or ""))
    ult_exe = exe[-1] if exe else {}
    pin = (p.get("pins") or [{}])[0]

    previsto = soma(p.get("investimentos_previstos") or [], "vl_investimento_previsto")
    pago = soma(emp, "pago", "rppago")
    nome = p.get("desc_nome") or ""

    return {
        "id_projeto": p["id_projeto_investimento"],
        "nome": nome,
        "situacao": p.get("situacao"),
        "natureza": p.get("natureza_intervencao"),
        "especie": p.get("especie_intervencao"),
        "eixo": juntar(p.get("eixos_tipos") or [], "eixo"),
        "tipo": juntar(p.get("eixos_tipos") or [], "tipo"),
        "orgao_responsavel": p.get("organizacao_resp"),
        "repassador": juntar(p.get("repassadores") or [], "organizacao_repassador"),
        "tomador": juntar(p.get("tomadores") or [], "organizacao_tomador"),
        "executor": juntar(p.get("executores") or [], "organizacao_executor"),
        "fontes_recurso": juntar(p.get("investimentos_previstos") or [], "desc_nome_fonte_recurso"),
        "valor_previsto": previsto,
        "valor_empenhado": soma(emp, "valor_empenho"),
        "valor_pago": pago,
        "pct_pago": round(pago / previsto * 100, 1) if previsto and emp else None,
        "pct_exec_fisica": ult_exe.get("percentual_execucao_fisica"),
        "exec_fisica_atualizada_em": ult_exe.get("dt_atualizacao_execucao"),
        "dt_inicial_prevista": p.get("dt_inicial_prevista"),
        "dt_final_prevista": p.get("dt_final_prevista"),
        "dt_inicial_efetiva": p.get("dt_inicial_efetiva"),
        "dt_final_efetiva": p.get("dt_final_efetiva"),
        "prazo_vencido": bool(p.get("situacao") == "Em execução"
                              and p.get("dt_final_prevista")
                              and p["dt_final_prevista"] < hoje),
        "data_paralisacao_cancelamento": hist[-1]["data_historico_situacao_investimento"] if hist else None,
        "justificativa": hist[-1]["justificativa_cancelada_paralisada"] if hist else None,
        "possui_tratativas": hist[-1]["possui_tratativas_situacao_investimento"] if hist else None,
        "tem_dados_financeiros": bool(emp),
        "abrangencia_ampla": "estado" in nome.lower() or p.get("uf_principal") != "PI",
        "valor_simbolico": previsto <= 1,
        "outro_municipio": cidade_citada(nome),
        "uf_principal": p.get("uf_principal"),
        "latitude": pin.get("latitude"),
        "longitude": pin.get("longitude"),
    }


RE_AMPLA = re.compile(r"ESTADO DO PIAUI|NO ESTADO|ESTADUAL|MUNICIPIOS|DIVERSOS MUNICIPIOS")
BBOX_PI = {"lat": (-10.95, -2.70), "lon": (-45.99, -40.35)}


def atribuir_municipio(nome: str, uf_principal: str | None, geo: set[int], mun: "Municipios",
                       uf: str = "PI") -> tuple[str, int | None, str]:
    """(escopo, código IBGE, confiança) de uma obra. Escopo: municipal, varios ou estadual."""
    citados = mun.citados(nome)
    if len(citados) == 1:
        return "municipal", citados[0], "nome"
    if len(citados) > 1:
        if len(geo) == 1 and next(iter(geo)) in citados:
            return "municipal", next(iter(geo)), "nome e localização"
        return "varios", None, "nome"
    if RE_AMPLA.search(normaliza(nome)):
        return "estadual", None, "nome"
    if uf_principal and uf_principal != uf:
        return "estadual", None, "programa nacional"  # ex.: "Expansão dos Hospitais Universitários Federais"
    if len(geo) == 1:
        return "municipal", next(iter(geo)), "localização"
    if len(geo) > 1:
        return "varios", None, "localização"
    return "estadual", None, "sem localização"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uf", default="PI")
    ap.add_argument("--dados", default="data")
    args = ap.parse_args()

    dados = Path(args.dados)
    raw = dados / "raw_estado"
    carregar = lambda n: json.loads((raw / f"{n}.json").read_text(encoding="utf-8"))
    mun = Municipios.do_arquivo(dados / f"municipios_{args.uf.lower()}.csv")

    por_id: dict[str, dict] = {}
    for p in carregar("projetos"):
        por_id[p["id_projeto_investimento"]] = {"projeto-investimento": [p], "execucao-fisica": [], "empenho": [],
                                                "historico-situacao-cancelada-paralisada": []}
    for ep in ("execucao-fisica", "empenho", "historico-situacao-cancelada-paralisada"):
        for x in carregar(ep):
            if x["id_projeto_investimento"] in por_id:
                por_id[x["id_projeto_investimento"]][ep].append(x)
    geo: dict[str, set[int]] = {}
    for g in carregar("geometrias"):
        if g.get("cod_ibge"):
            geo.setdefault(g["id_projeto_investimento"], set()).add(int(g["cod_ibge"]))

    hoje = date.today().isoformat()
    linhas = []
    for pid, d in por_id.items():
        l = linha(d, hoje)
        if not l:
            continue
        escopo, cod, conf = atribuir_municipio(l["nome"], l["uf_principal"], geo.get(pid, set()), mun, args.uf)
        l.update({"escopo": escopo, "municipio_ibge": cod, "municipio": mun.nome.get(cod) if cod else None,
                  "confianca_municipio": conf, "municipios_localizacao": "; ".join(map(str, sorted(geo.get(pid, set()))))})
        linhas.append(l)
    df = pd.DataFrame(linhas)
    for c in ("latitude", "longitude"):
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # ponto genérico: mesma coordenada em 3+ obras do mesmo município
    coord = df.latitude.round(4).astype(str) + "," + df.longitude.round(4).astype(str)
    chave = df.municipio_ibge.astype(str) + "|" + coord
    repet = chave.map(chave.value_counts())
    df["ponto_generico"] = df.latitude.notna() & (repet >= 3)
    df["localizacao_precisa"] = (df.latitude.between(*BBOX_PI["lat"]) & df.longitude.between(*BBOX_PI["lon"])
                                 & ~df.ponto_generico & (df.escopo == "municipal"))
    df = df.drop(columns=["outro_municipio", "abrangencia_ampla", "provavelmente_em_teresina"], errors="ignore")

    destino = dados / f"obras_{args.uf.lower()}.csv"
    df.sort_values(["municipio", "situacao", "valor_previsto"], ascending=[True, True, False]).to_csv(
        destino, index=False, encoding="utf-8-sig")
    m = df[df.escopo == "municipal"]
    print(f"{len(df)} obras -> {destino}")
    print(f"  municipais: {len(m)} em {m.municipio_ibge.nunique()} municípios | vários municípios: {(df.escopo == 'varios').sum()}"
          f" | estaduais: {(df.escopo == 'estadual').sum()}")
    print("  confiança:", m.confianca_municipio.value_counts().to_dict())
    print(f"  localização precisa: {df.localizacao_precisa.sum()} | com alerta: "
          f"{(df.situacao.isin(SITUACOES_PROBLEMA) | df.prazo_vencido).sum()}")


if __name__ == "__main__":
    main()
