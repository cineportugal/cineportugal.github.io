"""Recolhe notícias de cinema e audiovisual português (Google Notícias) para noticias.json."""
import json, hashlib, sys, urllib.request, urllib.parse, datetime as dt, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

FICHEIRO = "noticias.json"
DIAS = 60        # notícias mais antigas do que isto saem do site
MAXIMO = 20      # por secção
PESQUISAS = {    # a ordem conta: uma notícia repetida fica na primeira secção que a encontrar
    "Festivais": '"festival de cinema" (Portugal OR Lisboa OR Porto)',
    "Séries": '"série portuguesa" OR "séries portuguesas"',
    "Televisão": '"televisão portuguesa" OR "audiovisual português" OR "ficção nacional" OR "documentário da RTP"',
    "Cinema": '"cinema português" OR "filme português"',
}

# fontes sobretudo de mexericos sobre celebridades
EXCLUIR = {"TVI", "Notícias de hoje - IOL", "Notícias de hoje", "Dioguinho", "rumores.pt"}

def chave(titulo):
    return " ".join(titulo.casefold().split())

def ler(xml, seccao):
    for i in ET.fromstring(xml).iter("item"):
        fonte = i.findtext("source", "Google Notícias")
        titulo = i.findtext("title", "").removesuffix(" - " + fonte)
        data = parsedate_to_datetime(i.findtext("pubDate"))
        yield {"id": "auto-" + hashlib.md5(titulo.encode()).hexdigest()[:10], "title": titulo,
               "source": fonte, "url": i.findtext("link", ""), "section": seccao,
               "sortDate": data.date().isoformat()}

def recolher(consulta, seccao):
    q = urllib.parse.quote(f"{consulta} when:14d")
    req = urllib.request.Request(f"https://news.google.com/rss/search?q={q}&hl=pt-PT&gl=PT&ceid=PT:pt-150",
                                 headers={"User-Agent": "Mozilla/5.0"})
    return list(ler(urllib.request.urlopen(req, timeout=30).read(), seccao))

def juntar(antigas, novas, hoje):
    """Acrescenta as novas às antigas, sem repetidas, e deixa cair as que passaram do prazo."""
    limite = (hoje - dt.timedelta(days=DIAS)).isoformat()
    unicas = {}
    for n in antigas + novas:  # as antigas primeiro: não mudam de secção nem de data
        if n["sortDate"] >= limite and n.get("source") not in EXCLUIR:
            unicas.setdefault(chave(n["title"]), n)
    contagem, lista = {}, []
    for n in sorted(unicas.values(), key=lambda n: n["sortDate"], reverse=True):
        s = n.setdefault("section", "Cinema")
        contagem[s] = contagem.get(s, 0) + 1
        if contagem[s] <= MAXIMO:
            lista.append(n)
    return lista

if __name__ == "__main__":
    novas, falhas = [], 0
    for seccao, consulta in PESQUISAS.items():
        try:
            novas += recolher(consulta, seccao)
        except Exception as e:
            falhas += 1
            print(f"{seccao}: falhou ({e})", file=sys.stderr)
    if not novas:  # nada recolhido: mantém o que existe e assinala o erro
        sys.exit("Nenhuma notícia recolhida.")
    try:
        with open(FICHEIRO, encoding="utf-8") as f:
            antigas = json.load(f)
    except FileNotFoundError:
        antigas = []
    lista = juntar(antigas, novas, dt.date.today())
    with open(FICHEIRO, "w", encoding="utf-8") as f:
        json.dump(lista, f, ensure_ascii=False, indent=1)
    print(f"{len(lista)} notícias guardadas ({falhas} pesquisas falharam).")
