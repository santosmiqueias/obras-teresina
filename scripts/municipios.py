"""
Reconhece nomes de municípios no texto das obras e dos convênios.

Regras:
  - nomes terminados em "do Piauí"/"de Piauí" são únicos: valem em qualquer
    posição do texto ("Quadra Escolar Prata do Piauí");
  - os demais podem ser palavras comuns ou nomes de pessoa ("União",
    "Batalha", "Altos", "Miguel Alves", "Monsenhor Gil"): só valem com
    contexto de cidade, como "- Batalha - PI", "em Altos/PI",
    "município de União" ou no fim do texto ("Construção de UBS em Picos").
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pandas as pd


def normaliza(s: str) -> str:
    """Sem acento, maiúsculo, apóstrofos unificados e espaços simples."""
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.upper().replace("’", "'").replace("`", "'").replace("´", "'")
    return re.sub(r"\s+", " ", s).strip()


ANTES = r"(?:^|[-–/(,:;]|\b(?:EM|DE|DO|NO|NA|MUNICIPIO DE|MUNICIPIOS DE|CIDADE DE|SEDE DE)\s)\s*"
DEPOIS = r"\s*(?=$|[-–/(),.;:]|\sPI\b)"


# grafias usadas nos cadastros que não são o nome oficial nem a forma curta
APELIDOS = {
    "CAPITAO GERVASIO": "CAPITAO GERVASIO OLIVEIRA",
    "AROEIRA DO ITAIM": "AROEIRAS DO ITAIM",
    "COLONIA GURGUEIA": "COLONIA DO GURGUEIA",
    "PAU D ARCO DO PIAUI": "PAU D'ARCO DO PIAUI",
    "PAUDARCO DO PIAUI": "PAU D'ARCO DO PIAUI",
}


class Municipios:
    def __init__(self, tabela: pd.DataFrame):
        self.nome = dict(zip(tabela.cod_ibge.astype(int), tabela.nome))
        self.populacao = dict(zip(tabela.cod_ibge.astype(int), tabela.populacao_2022))
        self.por_nome = {normaliza(n): int(c) for c, n in self.nome.items()}
        # formas alternativas, que só valem com contexto de cidade:
        #   "Santa Rosa/PI" para "Santa Rosa do Piauí" (se a forma curta não for
        #   o nome de outra cidade nem for comum a duas) e os APELIDOS
        curtas: dict[str, list[int]] = {}
        for n_norm, cod in self.por_nome.items():
            curta = re.sub(r" D[OE] PIAUI$", "", n_norm)
            if curta != n_norm and curta not in self.por_nome:
                curtas.setdefault(curta, []).append(cod)
        alternativas = {c: cods[0] for c, cods in curtas.items() if len(cods) == 1}
        alternativas.update({a: self.por_nome[n] for a, n in APELIDOS.items() if n in self.por_nome and a not in self.por_nome})

        # nomes mais longos primeiro: "SANTA CRUZ DOS MILAGRES" antes de "SANTA CRUZ..."
        nomes = [(n, c, True) for n, c in self.por_nome.items()] + [(n, c, False) for n, c in alternativas.items()]
        self._padroes = []
        for n_norm, cod, oficial in sorted(nomes, key=lambda x: -len(x[0])):
            nome_re = re.escape(n_norm).replace("'", "'?").replace(r"\ ", r"\s+")
            if oficial and re.search(r"\bD[OE] PIAUI$", n_norm):
                padrao = re.compile(rf"(?<![A-Z]){nome_re}(?![A-Z])")
            else:
                padrao = re.compile(rf"{ANTES}({nome_re}){DEPOIS}")
            self._padroes.append((cod, padrao))

    @classmethod
    def do_arquivo(cls, caminho: str | Path) -> "Municipios":
        return cls(pd.read_csv(caminho))

    def citados(self, texto: str) -> list[int]:
        """Códigos IBGE dos municípios citados no texto, na ordem em que aparecem."""
        t = normaliza(texto)
        achados, ocupado = [], []
        for cod, padrao in self._padroes:
            for m in padrao.finditer(t):
                ini, fim = m.span(m.lastindex or 0)
                if any(ini < f and fim > i for i, f in ocupado):
                    continue  # parte de um nome maior já encontrado
                ocupado.append((ini, fim))
                achados.append((ini, cod))
        vistos, ordem = set(), []
        for _, cod in sorted(achados):
            if cod not in vistos:
                vistos.add(cod)
                ordem.append(cod)
        return ordem

    def codigo(self, nome: str) -> int | None:
        """Código IBGE a partir do nome (aceita sem acento, como no Portal da Transparência)."""
        return self.por_nome.get(normaliza(nome))
