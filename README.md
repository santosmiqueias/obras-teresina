# Obras Federais no Piauí

Coleta e organiza dados públicos sobre as obras com recursos federais nos **224
municípios do Piauí**: situação (concluída, em execução, paralisada...), execução
física, quanto do valor já foi empenhado e pago e quanto a União já repassou em
convênios. Atualização automática toda semana.

**Painel:** https://santosmiqueias.github.io/obras-teresina/

![Painel de um município (Teresina)](.github/print-painel.jpg)

O projeto começou como um painel de Teresina e hoje cobre o estado inteiro.

## O que o site tem

- **Página do Piauí** (`index.html`): manchete gerada a partir dos dados, busca
  "encontre sua cidade", **mapa do estado colorido por município** (obras com alerta
  por habitante, % repassado nos convênios, obras por habitante, R$ por habitante)
  e ranking dos 224 municípios com exportação em CSV.
- **Página de cada município** (`municipio.html?ibge=<código IBGE>`): destaques das
  obras com alerta, "o que mudou" na semana, gráficos por situação, comparação
  "o dinheiro acompanha a obra?", mapa com o contorno da cidade (ruas ou satélite,
  alfinetes e agrupamento), convênios (acordado × repassado, por ano e por ministério)
  e tabelas com filtros, busca e CSV.
- **Obras estaduais e Governo do Estado** (`municipio.html?ibge=estadual`): obras de
  vários municípios, estaduais ou programas nacionais, e os convênios com o Governo do Estado.
- **Página de cada obra** (`obra.html?id=...&m=...`): linha do tempo, convênio e
  histórico de repasses, mapa da localização e link compartilhável.

## Atualização automática

Tudo roda no próprio GitHub, sem depender de nenhum computador. O workflow
[`atualizar-e-publicar.yml`](.github/workflows/atualizar-e-publicar.yml) (GitHub Actions):

1. **toda segunda-feira** roda os testes e coleta os dados do estado inteiro na API do
   Obrasgov.br e no arquivo de convênios do Portal da Transparência;
2. atribui cada obra e cada convênio a um município e grava a foto semanal em `data/historico/`;
3. gera os dados do site e **valida** antes de publicar (`scripts/validar.py`): se algo
   vier errado, nada é publicado e o site continua com a última versão boa;
4. salva no repositório e publica no GitHub Pages;
5. se qualquer etapa falhar, **abre uma issue** avisando.

O workflow [`testes.yml`](.github/workflows/testes.yml) roda os testes a cada mudança nos scripts.

## Estrutura

```
├── scripts/
│   ├── preparar_municipios.py  # IBGE: municípios, população e contornos (rodar uma vez)
│   ├── coletar_estado.py       # baixa as obras do estado (Obrasgov.br), em lote
│   ├── municipios.py           # reconhece nomes de municípios no texto
│   ├── processar.py            # gera data/obras_pi.csv e atribui o município
│   ├── registrar_historico.py  # grava a foto semanal em data/historico/
│   ├── coletar_convenios.py    # baixa convênios e ordens bancárias (Portal da Transparência)
│   ├── processar_convenios.py  # gera data/convenios_pi.csv e data/repasses_pi.csv
│   ├── gerar_site.py           # gera docs/dados/ (estado, um arquivo por município, índice)
│   └── validar.py              # confere os dados antes de publicar
├── tests/                      # testes automatizados (pytest)
├── data/
│   ├── municipios_pi.csv       # 224 municípios com população (Censo 2022)
│   ├── obras_pi.csv            # obras, uma linha por obra, com o município atribuído
│   ├── convenios_pi.csv        # convênios, uma linha por convênio
│   ├── repasses_pi.csv         # cada repasse (ordem bancária) com data e valor
│   ├── historico/              # fotos semanais (estado_*.csv; obras_*.csv = fase Teresina)
│   └── metadados*.json         # datas das bases e das coletas
├── docs/                       # site (HTML/CSS/JS puro, sem build)
│   ├── index.html              # página do Piauí
│   ├── municipio.html          # página de cada município
│   ├── obra.html               # página de cada obra
│   ├── assets/                 # estilo.css, comum.js, estado.js, painel.js, obra.js
│   ├── dados/                  # estado.json, m/<ibge>.json, m/estadual.json, indice.json
│   ├── geo/                    # contorno dos municípios (IBGE)
│   └── vendor/                 # Leaflet e Leaflet.markercluster (servidos pelo site)
└── .github/workflows/          # automação e testes
```

## Rodar manualmente (opcional)

```bash
pip install -r requirements.txt
python scripts/coletar_estado.py        # ~3 a 5 min
python scripts/processar.py
python scripts/registrar_historico.py
python scripts/coletar_convenios.py     # ~70 MB, alguns segundos
python scripts/processar_convenios.py
python scripts/gerar_site.py
python scripts/validar.py
python -m http.server -d docs 8000      # abra http://localhost:8000
```

Testes: `pip install -r requirements-dev.txt` e depois `python -m pytest`.

## Fontes de dados

| Fonte | O que vem dela |
|---|---|
| [API de Dados Abertos do Obrasgov.br](https://api-publica.obrasgov.gestao.gov.br/obras/docs) (licença ODbL) | obras com recursos federais: localização, situação, valores, execução física, empenhos e paralisações |
| [Portal da Transparência: convênios](https://portaldatransparencia.gov.br/download-de-dados/convenios) | convênios da União, valor acordado e liberado, e cada repasse (ordens bancárias) |
| [IBGE](https://servicodados.ibge.gov.br/api/docs) | lista dos municípios, população (Censo 2022) e contornos |

A coleta do Obrasgov não consulta obra por obra: baixa as obras do estado
(`/geometria?sg_uf=PI` e `/projeto-investimento?uf_principal=PI`) e as tabelas
nacionais de execução física, empenhos e paralisações inteiras, filtrando pelas obras
do estado. São cerca de 900 requisições em vez de quase 30 mil.

## Em qual município fica cada obra

O cadastro do Obrasgov muitas vezes usa uma coordenada genérica (por exemplo, o centro
de Teresina) para obras de outras cidades. Por isso a atribuição segue esta ordem
(`scripts/processar.py` e `scripts/municipios.py`):

1. **o nome da obra cita um município** do estado ("Quadra Escolar - Prata do Piauí - PI")
   → esse município. Nomes que podem ser palavras comuns ou nomes de pessoa ("União",
   "Altos", "Miguel Alves") só contam com contexto de cidade ("em Altos/PI"); formas curtas
   como "Santa Rosa/PI" (Santa Rosa do Piauí) também são reconhecidas;
2. o nome cita vários municípios → grupo "vários municípios";
3. o nome não cita nenhum → obra estadual ("Estado do Piauí") ou programa nacional
   (UF principal de fora) vai para o grupo estadual; senão vale o município da
   localização cadastrada.

A coluna `confianca_municipio` diz qual regra foi usada. Programas nacionais
(ex.: "Expansão dos Hospitais Universitários Federais") ficam fora das somas, porque
o valor previsto é do país inteiro.

## Convênios

Convênios com vigência a partir de 2015, atribuídos ao **município de quem recebe**
(prefeitura, entidades, órgãos). Os do **Governo do Estado** e de outros órgãos estaduais
ficam no grupo estadual: a sede fica na capital, mas eles valem para o estado todo.
Obra e convênio são ligados quando o número do convênio aparece no cadastro da obra.

## Histórico

O Obrasgov só informa o estado **atual** de cada obra. Por isso, a cada atualização o
projeto grava uma foto com situação, % executado e valores pagos, e o site mostra o que
mudou de uma semana para outra. O histórico estadual começou em 11/12/2026; o de
Teresina vem desde 25/11/2026, da fase em que o projeto cobria só a capital.

## Metodologia e limitações (leia antes de tirar conclusões)

1. **A atribuição de município é automática** e pode errar em alguns casos (nomes
   ambíguos, cadastros incompletos).
2. **Localização:** muitas obras repetem a mesma coordenada (`ponto_generico`) e ficam
   fora dos mapas; só aparecem as de `localizacao_precisa`.
3. **Valores simbólicos:** centenas de obras têm valor previsto de R$ 0,01 e ficam fora
   das somas.
4. **Pagamentos parciais:** só parte das obras tem empenhos na API. "Sem dado" não
   significa que nada foi pago.
5. **Empenhado ≠ pago ≠ executado.** Empenho é a reserva do recurso; pagamento é a saída
   do dinheiro; execução física é o avanço da obra.
6. **Comparar com cuidado:** cidades maiores têm mais obras (por isso há valores por
   habitante), e um alerta (paralisada, inacabada ou prazo vencido) pode ter causas
   legítimas. Alerta não indica irregularidade.

## Licença

Código sob a licença [MIT](LICENSE).
