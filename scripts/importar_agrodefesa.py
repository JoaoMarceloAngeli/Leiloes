"""Importa os locais de leilão de Goiás da planilha enviada pela Agrodefesa (pedido LAI 2026.1123.133352-18,
resposta ao recurso em 01/12/2026: cadastro de eventos pecuários, com classificação, município,
coordenadas e frequência).

Só entram os cadastros classificados como LEILÃO em municípios de Goiás. Não grava razão social nem CNPJ:
o nome mostrado é o nome fantasia (quando ele parece nome de pessoa, usa a razão social se ela for de empresa;
se nenhum dos dois servir, o cadastro fica de fora).

Uso:  python scripts/importar_agrodefesa.py caminho/da/planilha.xlsx
Saída: data/agrodefesa_locais.csv (mesmas colunas de data/recintos.csv)
"""
import csv
import math
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "data"
SAIDA = DADOS / "agrodefesa_locais.csv"
COLUNAS = ["nome", "cidade", "uf", "lat", "lng", "dias", "telefone", "site", "maps", "obs", "fonte"]
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

FREQUENCIA = {"semanal": "Leilão semanal (dia não informado)",
              "quinzenal": "Leilão quinzenal",
              "mensal": "Leilão mensal",
              "esporadico": "Leilões esporádicos"}

# A planilha veio com algumas letras acentuadas trocadas por "?"
CONSERTOS = {"LEIL?ES": "LEILÕES", "LEIL?O": "LEILÃO", "LA?O": "LAÇO", "S?O": "SÃO", "EXPOSI??O": "EXPOSIÇÃO",
             "CONCEI??O": "CONCEIÇÃO", "JO?O": "JOÃO", "PE?O": "PEÃO", "SERT?O": "SERTÃO", "ESTA??O": "ESTAÇÃO",
             "UNI?O": "UNIÃO", "NEG?CIOS": "NEGÓCIOS", "PECU?RIA": "PECUÁRIA", "AGROPECU?RIA": "AGROPECUÁRIA",
             "GOI?S": "GOIÁS", "PARAN?": "PARANÁ", "TR?S": "TRÊS", "RA?A": "RAÇA"}
# Palavras que vieram sem acento
ACENTOS = {"LACO": "LAÇO", "ASSOCIACAO": "ASSOCIAÇÃO", "EXPOSICOES": "EXPOSIÇÕES", "EXPOSICAO": "EXPOSIÇÃO",
           "AGROPECUARIO": "AGROPECUÁRIO", "AGROPECUARIA": "AGROPECUÁRIA", "PECUARIA": "PECUÁRIA", "SAO": "SÃO",
           "ESTANCIA": "ESTÂNCIA", "RACA": "RAÇA", "GOIAS": "GOIÁS", "SERVICOS": "SERVIÇOS", "CENTRAL": "CENTRAL",
           "IMPERIO": "IMPÉRIO", "POTENCIA": "POTÊNCIA", "SEGURANCA": "SEGURANÇA", "FEIRAO": "FEIRÃO",
           "BERRANTAO": "BERRANTÃO", "NEGOCIOS": "NEGÓCIOS", "AGRONEGOCIOS": "AGRONEGÓCIOS", "THATERSAL": "TATERSAL",
           "RUTAL": "RURAL", "ARAGUAIA": "ARAGUAIA"}
PALAVRAS_NEGOCIO = re.compile(r"leil|agro|boi|gado|parque|sindicato|rural|evento|pecua|fazenda|rancho|assoc|"
                              r"clube|expo|tatersal|neg[oó]cio|bovino|nelore|recinto|cooperativa|zebu", re.I)
MINUSCULAS = {"de", "do", "da", "dos", "das", "e", "em", "no", "na"}


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().replace("-", " ").split())


def ler_xlsx(caminho: str) -> list:
    """Lê a primeira aba de um .xlsx só com a biblioteca padrão. Devolve lista de dicionários."""
    z = zipfile.ZipFile(caminho)
    textos = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(NS + "si"):
            textos.append("".join(t.text or "" for t in si.iter(NS + "t")))
    linhas = []
    for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(NS + "row"):
        linha = {}
        for c in row.iter(NS + "c"):
            col = re.match(r"[A-Z]+", c.get("r")).group()
            v = c.find(NS + "v")
            valor = v.text if v is not None else "".join(t.text or "" for t in c.iter(NS + "t"))
            linha[col] = textos[int(valor)] if c.get("t") == "s" else (valor or "")
        linhas.append(linha)
    cab = {k: v.strip() for k, v in linhas[0].items()}
    return [{cab[k]: (v or "").strip() for k, v in l.items() if k in cab} for l in linhas[1:]]


def consertar(nome: str) -> str:
    nome = " ".join(nome.replace("*-", " ").replace("\ufffd", "?").split())
    nome = re.sub(r"\bLEIL ES\b", "LEILÕES", nome, flags=re.I)        # a letra acentuada virou espaço
    nome = re.sub(r"\bLEIL O\b", "LEILÃO", nome, flags=re.I)
    nome = re.sub(r"\bTR S\b", "TRÊS", nome, flags=re.I)
    nome = re.sub(r"\bRA A\b", "RAÇA", nome, flags=re.I)
    for errado, certo in CONSERTOS.items():
        nome = re.sub(re.escape(errado), certo, nome, flags=re.I)
    for errado, certo in ACENTOS.items():
        nome = re.sub(rf"\b{errado}\b", certo, nome, flags=re.I)
    return nome.replace("?", "")


def capitalizar(nome: str) -> str:
    """'WM LEILOES' -> 'WM Leilões'; siglas sem vogal e com até 2 letras ficam em maiúsculas."""
    saida = []
    for i, p in enumerate(nome.split()):
        baixo = p.lower()
        if i and baixo in MINUSCULAS:
            saida.append(baixo)
        elif (len(p) <= 2 or not re.search(r"[aeiouáéíóúâêôãõ]", baixo)) and p.isupper():
            saida.append(p)
        else:
            saida.append(p[:1].upper() + p[1:].lower())
    return " ".join(saida).replace("Leiloes", "Leilões").replace("Leilao", "Leilão")


def grau(valor: str):
    """Coordenada no formato GGMMSSd (ex.: 1702588 = 17°02'58,8") -> graus decimais (positivo)."""
    v = re.sub(r"\D", "", valor)
    if len(v) < 6:
        return None
    v = v.ljust(7, "0")[:7]
    return int(v[:2]) + int(v[2:4]) / 60 + int(v[4:]) / 36000


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    with open(DADOS / "estados.csv", encoding="utf-8-sig") as f:
        uf_por_codigo = {r["codigo_uf"]: r["uf"] for r in csv.DictReader(f)}
    municipios = {}
    with open(DADOS / "municipios.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if uf_por_codigo[r["codigo_uf"]] == "GO":
                municipios[normalizar(r["nome"])] = (float(r["latitude"]), float(r["longitude"]), r["nome"])

    saida, vistos, fora, aproximados = [], set(), [], 0
    for r in ler_xlsx(sys.argv[1]):
        if not normalizar(r.get("Classificação", "")).startswith("leil"):
            continue
        mun = municipios.get(normalizar(r.get("Município", "")))
        if not mun:
            continue   # fora de Goiás
        fantasia, razao = consertar(r.get("Nome Fantasia", "")), consertar(r.get("Razão Social", ""))
        if PALAVRAS_NEGOCIO.search(fantasia):
            nome = fantasia
        elif PALAVRAS_NEGOCIO.search(razao) and not re.match(r"[\d.]+ ", razao):
            nome = razao
        else:
            fora.append(f"{mun[2]}: nome não identifica um negócio")
            continue
        nome = capitalizar(re.sub(r"\s+(LTDA|ME|EPP|EIRELI)\b.*$", "", nome, flags=re.I) or nome)
        if normalizar(nome) == "sindicato rural":
            nome = f"Sindicato Rural de {mun[2]}"

        chave = (normalizar(nome), mun[2])
        if chave in vistos:
            continue
        vistos.add(chave)

        lat, lng = grau(r.get("Latitude", "")), grau(r.get("Longitude", ""))
        obs = ""
        if lat and lng and lat > lng:
            lat, lng = lng, lat            # alguns cadastros vieram com latitude e longitude trocadas
        if lat and lng:
            lat, lng = -lat, -lng
            km = math.hypot((lat - mun[0]) * 111, (lng - mun[1]) * 111 * math.cos(math.radians(lat)))
            if km > 60:                    # longe demais da cidade: provável erro de digitação
                lat = lng = None
        if not (lat and lng):
            lat, lng = mun[0], mun[1]
            obs = "Local aproximado (centro da cidade)."
            aproximados += 1

        saida.append({
            "nome": nome, "cidade": mun[2], "uf": "GO", "lat": f"{lat:.6f}", "lng": f"{lng:.6f}",
            "dias": FREQUENCIA.get(normalizar(r.get("Período Evento", "")), ""),
            "telefone": "", "site": "",
            "maps": f"https://www.google.com/maps/search/?api=1&query={lat:.6f},{lng:.6f}",
            "obs": (obs + " Cadastro de eventos pecuários da Agrodefesa.").strip(), "fonte": "agrodefesa (LAI)",
        })

    saida.sort(key=lambda x: (x["cidade"], x["nome"]))
    with open(SAIDA, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        w.writerows(saida)
    print(f"{len(saida)} locais de leilão gravados em {SAIDA.relative_to(RAIZ)} "
          f"({aproximados} no centro da cidade, {len(fora)} deixados de fora)")
    for f_ in fora:
        print("  -", f_)
    return 0


if __name__ == "__main__":
    sys.exit(main())
