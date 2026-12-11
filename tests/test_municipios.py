from pathlib import Path

import pytest

from municipios import Municipios

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def mun():
    return Municipios.do_arquivo(RAIZ / "data" / "municipios_pi.csv")


def nomes(mun, texto):
    return [mun.nome[c] for c in mun.citados(texto)]


def test_nome_com_do_piaui_vale_em_qualquer_lugar(mun):
    assert nomes(mun, "PAC 2 - Cobertura de Quadra Escolar 001/2013 - Prata do Piauí - PI") == ["Prata do Piauí"]
    assert nomes(mun, "Espaço Educativo Urbano II - Socorro do Piauí/PI") == ["Socorro do Piauí"]
    assert nomes(mun, "ESCOLA MUNICIPAL EM SAO JOAO DO PIAUI") == ["São João do Piauí"]


def test_nome_comum_precisa_de_contexto(mun):
    assert nomes(mun, "UNIDADE ESCOLAR BERNARDO SABINO - Luzilândia - PI") == ["Luzilândia"]
    assert nomes(mun, "Construção de UBS em Picos") == ["Picos"]
    assert nomes(mun, "Pavimentação no município de União - PI") == ["União"]
    assert nomes(mun, "Esgotamento sanitário em Floriano (3ª etapa)/PI") == ["Floriano"]


def test_palavra_comum_sem_contexto_nao_conta(mun):
    assert nomes(mun, "Construção de espaço da união dos moradores") == []
    assert nomes(mun, "Reforma da Escola Miguel Alves de Sousa no bairro Centro") == []
    assert nomes(mun, "Obras em altos padrões de qualidade na rodovia") == []


def test_varios_municipios_na_ordem(mun):
    assert nomes(mun, "Pavimentação em paralelepípedo nos municípios de Batalha, Esperantina - PI") == ["Batalha", "Esperantina"]


def test_nome_menor_dentro_de_nome_maior_nao_duplica(mun):
    assert nomes(mun, "Abastecimento de água em Santa Cruz dos Milagres - PI") == ["Santa Cruz dos Milagres"]


def test_codigo_aceita_nome_sem_acento(mun):
    assert mun.codigo("SAO RAIMUNDO NONATO") == mun.codigo("São Raimundo Nonato")
    assert mun.codigo("PAU D'ARCO DO PIAUI") is not None
    assert mun.codigo("TERESINA") == 2211001


def test_forma_curta_e_apelidos(mun):
    assert nomes(mun, "657695 - Dom Edilberto - Ampliação/Reforma - Santa Rosa/PI") == ["Santa Rosa do Piauí"]
    assert nomes(mun, "Sistema Adutor de Abastecimento de Água de Caldeirão Grande/PI") == ["Caldeirão Grande do Piauí"]
    assert nomes(mun, "700216 - Espaço Educativo Urbano II - Capitão Gervásio/PI") == ["Capitão Gervásio Oliveira"]
    assert nomes(mun, "806047 - Espaço Educativo Urbano II - Aroeira do Itaim/PI") == ["Aroeiras do Itaim"]


def test_forma_curta_sem_contexto_nao_conta(mun):
    assert nomes(mun, "Reforma da igreja de Santa Rosa no centro") == []


from processar import atribuir_municipio  # noqa: E402

TERESINA, PICOS = 2211001, 2208007


def test_nome_da_cidade_vence_localizacao_generica(mun):
    # cadastro com o ponto genérico de Teresina, mas o nome cita Picos
    assert atribuir_municipio("Construção de UBS em Picos", "PI", {TERESINA}, mun) == ("municipal", PICOS, "nome")


def test_sem_nome_usa_localizacao(mun):
    assert atribuir_municipio("Reforma da unidade escolar", "PI", {PICOS}, mun) == ("municipal", PICOS, "localização")


def test_obra_estadual_e_programa_nacional(mun):
    assert atribuir_municipio("Implantação de sistemas de água no Estado do Piauí", "PI", {TERESINA}, mun)[0] == "estadual"
    assert atribuir_municipio("Expansão dos Hospitais Universitários Federais", "DF", {TERESINA}, mun) == ("estadual", None, "programa nacional")


def test_varios_municipios(mun):
    assert atribuir_municipio("Estradas em Batalha - PI e em Esperantina - PI", "PI", set(), mun)[0] == "varios"
    assert atribuir_municipio("Adutora", "PI", {TERESINA, PICOS}, mun)[0] == "varios"
