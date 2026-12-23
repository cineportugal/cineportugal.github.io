"""Recolhe notícias de cinema e audiovisual português (Google Notícias) para noticias.json."""
import json, hashlib, os, re, sys, unicodedata, urllib.request, urllib.parse, datetime as dt, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

FICHEIRO = "noticias.json"
DIAS = 60        # notícias mais antigas do que isto saem do site
MAXIMO = 20      # por secção
MODELO = "claude-opus-5-6"
CONTEXTOS = 15   # máximo de textos novos por execução, para limitar o custo
PESQUISAS = {    # a ordem conta: uma notícia repetida fica na primeira secção que a encontrar
    "Festivais": '"festival de cinema" (Portugal OR Lisboa OR Porto)',
    "Séries": '"série portuguesa" OR "séries portuguesas"',
    "Televisão": '"televisão portuguesa" OR "audiovisual português" OR "ficção nacional" OR "documentário da RTP"',
    "Cinema": '"cinema português" OR "filme português"',
}

# fontes sobretudo de mexericos sobre celebridades
EXCLUIR = {"TVI", "Notícias de hoje - IOL", "Notícias de hoje", "Dioguinho", "rumores.pt",
           "pravdapt.com", "GZH", "TV Pampa", "Folha de Pernambuco", "A Gazeta"}
# o Google Notícias procura no texto todo; o título tem de falar de cinema ou audiovisual
TEMA = re.compile(r"filme|cinema|series?\b|televis|documentari|curtas?\b|metrage|realizador|\batri[zc]|\bator(es)?\b|"
                  r"novela|oscar|goya|berlinale|cannes|fantasporto|indielisboa|doclisboa|motelx|tribeca|"
                  r"\brtp\d?\b|\bsic\b|\btvi\b|animacao|festival de (veneza|roterdao|berlim)")

def relevante(noticia):
    titulo = unicodedata.normalize("NFD", noticia["title"].lower()).encode("ascii", "ignore").decode()
    return (noticia.get("source") not in EXCLUIR and bool(TEMA.search(titulo))
            and not titulo.startswith("onde ver"))  # guias de desporto na televisão

assert relevante({"title": "Série portuguesa na Berlinale"})
assert not relevante({"title": "Banco do Japão sobe taxa de juro"})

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
        if n["sortDate"] >= limite and relevante(n):
            unicas.setdefault(chave(n["title"]), n)
    contagem, lista = {}, []
    for n in sorted(unicas.values(), key=lambda n: n["sortDate"], reverse=True):
        s = n.setdefault("section", "Cinema")
        contagem[s] = contagem.get(s, 0) + 1
        if contagem[s] <= MAXIMO:
            lista.append(n)
    return lista

def separar(texto):
    """Separa a resposta em (pontos, contexto); ([], "") se não vier no formato pedido."""
    antes, marca, depois = texto.partition("CONTEXTO:")
    pontos = [l.strip()[2:].strip() for l in antes.splitlines() if l.strip().startswith("- ")]
    return (pontos, depois.strip()) if marca and pontos else ([], "")

assert separar("- a\n- b\nCONTEXTO: c") == (["a", "b"], "c")

def pedir(cliente, noticia):
    """Devolve (pontos, contexto); vazios se não houver factos confirmados."""
    mensagens = [{"role": "user", "content":
        f"Notícia: {noticia['title']}\nFonte: {noticia['source']}\nData: {noticia['sortDate']}\n\n"
        "Pesquisa esta notícia na web e escreve em português europeu, só com factos que encontrares "
        "nas fontes. Primeiro, 2 ou 3 linhas começadas por '- ' com o essencial da notícia, uma frase "
        "cada. Depois uma linha começada por 'CONTEXTO:' com 2 a 3 frases que expliquem o que a notícia "
        "não diz. Sem mais texto, ligações nem markdown. Se não confirmares do que trata a notícia, "
        "responde apenas SEM CONTEXTO."}]
    for _ in range(3):  # pause_turn: a pesquisa continua no pedido seguinte
        r = cliente.beta.messages.create(
            model=MODELO, max_tokens=8000, messages=mensagens,
            output_config={"effort": "low"},
            tools=[{"type": "web_search_20260318", "name": "web_search", "max_uses": 3}],
            betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        if r.stop_reason != "pause_turn":
            break
        mensagens.append({"role": "assistant", "content": r.content})
    if r.stop_reason != "end_turn":
        return [], ""
    return separar("".join(b.text for b in r.content if b.type == "text"))

def contextualizar(lista, cliente):
    for n in [n for n in lista if "contexto" not in n][:CONTEXTOS]:
        try:
            n["pontos"], n["contexto"] = pedir(cliente, n)
        except Exception as e:  # as notícias são guardadas mesmo que o contexto falhe
            print(f"::warning::Contexto falhou: {type(e).__name__}: {e}")  # aparece no resumo do Actions
            break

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
    if os.environ.get("ANTHROPIC_API_KEY"):  # sem chave, o site funciona sem os textos de contexto
        import anthropic
        contextualizar(lista, anthropic.Anthropic())
    else:
        print("::notice::Sem ANTHROPIC_API_KEY: as notícias ficam sem texto de contexto.")
    with open(FICHEIRO, "w", encoding="utf-8") as f:
        json.dump(lista, f, ensure_ascii=False, indent=1)
    print(f"{len(lista)} notícias guardadas ({falhas} pesquisas falharam).")
