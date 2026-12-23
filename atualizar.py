"""Recolhe notícias de cinema e audiovisual português, dos feeds dos próprios sites, para noticias.json."""
import json, hashlib, html, os, re, sys, unicodedata, urllib.request, datetime as dt, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

FICHEIRO = "noticias.json"
DIAS = 60        # notícias mais antigas do que isto saem do site
MAXIMO = 20      # por secção
MODELO = "claude-opus-5-6"
CONTEXTOS = 15   # máximo de textos novos por execução, para limitar o custo
RESUMO = 420     # máximo de letras copiadas de cada artigo: é um excerto, o artigo lê-se na fonte
FEEDS = {
    "filmSPOT": "https://filmspot.pt/feed/",
    "C7nema": "https://c7nema.net/feed/",
    "Cinema Sétima Arte": "https://www.cinema7arte.com/feed/",
    "RTP": "https://www.rtp.pt/noticias/rss/cultura",
    "Observador": "https://observador.pt/seccao/cultura/cinema/feed/",
    "Séries da TV": "https://www.seriesdatv.pt/feed/",
    "Magazine.HD": "https://www.magazine-hd.com/apps/wp/feed/",
}
# os feeds trazem de tudo: a notícia tem de ser de cinema ou audiovisual E ter ligação a Portugal
TEMA = re.compile(r"filme|cinema|series?\b|televis|documentari|curtas?\b|metrage|realizador|\batri[zc]|\bator(es)?\b|"
                  r"novela|oscar|goya|berlinale|cannes|fantasporto|indielisboa|doclisboa|motelx|audiencias|animacao|festival de (veneza|roterdao|berlim)")
SEM_PAGINA = {"Séries da TV"}  # o site recusa pedidos automáticos às páginas: usa só o feed
PORTUGAL = re.compile(r"portugu|portugal|lisboa|\bporto\b|coimbra|braga|madeira\b|acores|cinemateca|"
                      r"\brtp\d?\b|\bsic\b|\btvi\b|\bopto\b|fantasporto|indielisboa|doclisboa|motelx")
SECCOES = [("Festivais", r"festival|berlinale|cannes|premio|oscar|goya|\bmostra\b|nomea"),
           ("Séries", r"series?\b|minisserie|temporada"),
           ("Televisão", r"televis|\brtp\d?\b|\bsic\b|\btvi\b|novela")]

def simples(texto):
    return unicodedata.normalize("NFD", texto.lower()).encode("ascii", "ignore").decode()

def relevante(titulo, resumo):
    t = simples(titulo + " " + resumo)
    return bool(TEMA.search(t) and PORTUGAL.search(t))

def seccao(titulo, fonte):
    for nome, padrao in SECCOES:
        if re.search(padrao, simples(titulo)):
            return nome
    return "Séries" if fonte == "Séries da TV" else "Cinema"

def frases(texto):
    """Tira o HTML e o rodapé do feed e devolve as primeiras frases completas."""
    t = html.unescape(re.sub(r"<!--.*?-->|<[^>]+>|<!--|-->", " ", html.unescape(texto or ""), flags=re.S))
    t = re.split(r"O (?:conteúdo|post) .{0,300}?aparece primeiro|The post .{0,300}?appeared first|Ver artigo completo", t)[0]
    t = " ".join(t.split())
    partes = [p for p in re.split(r'(?<=[.!?…”])\s+(?=[A-ZÀ-Ú“"])', t) if p]
    if len(partes) > 1 and re.search(r"(\.\.\.|…|\[…\])$", partes[-1]):
        partes.pop()  # frase cortada a meio
    escolhidas, total = [], 0
    for p in partes[:3]:
        if escolhidas and total + len(p) > RESUMO:
            break
        escolhidas.append(p if len(p) <= RESUMO else p[:RESUMO].rsplit(" ", 1)[0] + "…")
        total += len(p)
    return escolhidas

assert relevante("Série portuguesa na Berlinale", "")
assert not relevante("Morreu Clint Eastwood", "O ator norte-americano morreu aos 96 anos.")
assert frases("<p>Um. Dois.</p> O post X aparece primeiro no Y.") == ["Um.", "Dois."]

def abrir(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=30).read()

def meta(pagina, nome):
    """Valor de uma etiqueta og: da página do artigo (a que serve para pré-visualizar ligações)."""
    for tag in re.findall(r"<meta\b[^>]*>", pagina):
        if re.search(rf"""(?:property|name)=["']{nome}["']""", tag):
            m = re.search(r"""content=(["'])(.*?)\1""", tag)
            if m:
                return html.unescape(m.group(2))
    return ""

def ler(xml, fonte):
    for i in ET.fromstring(xml).iter("item"):
        titulo = " ".join(html.unescape(i.findtext("title", "")).split())
        url = i.findtext("link", "").strip()
        descricao = i.findtext("description", "")
        corpo = i.findtext("{http://purl.org/rss/1.0/modules/content/}encoded", "")
        imagem = next((e.get("url") for e in i if e.tag.split("}")[-1] in ("enclosure", "thumbnail", "content")
                       and e.get("url") and "image" in e.get("type", "image")), "")
        if not imagem:
            m = re.search(r"""<img[^>]+src=["'](https://[^"']+)""", descricao + corpo)
            imagem = html.unescape(m.group(1)) if m else ""
        yield {"id": "auto-" + hashlib.md5(url.encode()).hexdigest()[:10], "title": titulo, "source": fonte,
               "url": url, "section": seccao(titulo, fonte), "resumo": frases(descricao), "img": imagem,
               "sortDate": parsedate_to_datetime(i.findtext("pubDate")).date().isoformat()}

def completar(noticia):
    """Vai à página do artigo buscar a fotografia e o resumo que o feed não trouxe."""
    try:
        pagina = abrir(noticia["url"]).decode("utf-8", "replace")
    except Exception as e:
        print(f"{noticia['url']}: sem página ({e})", file=sys.stderr)
        return
    noticia["img"] = meta(pagina, "og:image") or noticia["img"]
    resumo = frases(meta(pagina, "og:description"))
    if len(" ".join(resumo)) > len(" ".join(noticia["resumo"])):
        noticia["resumo"] = resumo

def chave(titulo):
    return " ".join(titulo.casefold().split())

def juntar(antigas, novas, hoje):
    """Acrescenta as novas às antigas, sem repetidas, e deixa cair as que passaram do prazo."""
    limite = (hoje - dt.timedelta(days=DIAS)).isoformat()
    unicas = {}
    for n in antigas + novas:  # as antigas primeiro: não mudam de secção nem de data
        if n["sortDate"] >= limite and "resumo" in n:  # sem resumo: recolha antiga do Google
            unicas.setdefault(chave(n["title"]), n)
    contagem, lista = {}, []
    for n in sorted(unicas.values(), key=lambda n: n["sortDate"], reverse=True):
        s = n.setdefault("section", "Cinema")
        contagem[s] = contagem.get(s, 0) + 1
        if contagem[s] <= MAXIMO:
            lista.append(n)
    return lista

def pedir(cliente, noticia):
    """Devolve um parágrafo de contexto, ou "" se não houver factos confirmados."""
    mensagens = [{"role": "user", "content":
        f"Notícia: {noticia['title']}\nFonte: {noticia['source']} ({noticia['url']})\nData: {noticia['sortDate']}\n"
        f"Resumo da fonte: {' '.join(noticia['resumo'])}\n\n"
        "Pesquisa na web e escreve, em português europeu, 2 a 4 frases de contexto que expliquem o que o "
        "resumo não diz. Usa só factos que encontrares nas fontes. Sem títulos, listas, ligações nem "
        "markdown. Responde apenas com o parágrafo; se não confirmares do que trata a notícia, "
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
        return ""
    texto = "".join(b.text for b in r.content if b.type == "text").strip()
    return "" if "SEM CONTEXTO" in texto else texto

def contextualizar(lista, cliente):
    for n in [n for n in lista if "contexto" not in n][:CONTEXTOS]:
        try:
            n["contexto"] = pedir(cliente, n)
        except Exception as e:  # as notícias são guardadas mesmo que o contexto falhe
            print(f"::warning::Contexto falhou: {type(e).__name__}: {e}")  # aparece no resumo do Actions
            break

if __name__ == "__main__":
    try:
        with open(FICHEIRO, encoding="utf-8") as f:
            antigas = json.load(f)
    except FileNotFoundError:
        antigas = []
    conhecidas = {n.get("url") for n in antigas}
    novas, falhas = [], 0
    for fonte, url in FEEDS.items():
        try:
            for n in ler(abrir(url), fonte):
                if n["url"] in conhecidas or not n["url"].startswith("https://"):
                    continue
                if relevante(n["title"], " ".join(n["resumo"])):
                    if fonte not in SEM_PAGINA:
                        completar(n)
                    if not n["img"].startswith("https://"):
                        n["img"] = ""
                    novas.append(n)
        except Exception as e:
            falhas += 1
            print(f"::warning::{fonte}: falhou ({e})")
    if falhas == len(FEEDS):  # nada recolhido: mantém o que existe e assinala o erro
        sys.exit("Nenhum site respondeu.")
    lista = juntar(antigas, novas, dt.date.today())
    if os.environ.get("ANTHROPIC_API_KEY"):  # sem chave, o site funciona sem os textos de contexto
        import anthropic
        contextualizar(lista, anthropic.Anthropic())
    else:
        print("::notice::Sem ANTHROPIC_API_KEY: as notícias ficam sem texto de contexto.")
    with open(FICHEIRO, "w", encoding="utf-8") as f:
        json.dump(lista, f, ensure_ascii=False, indent=1)
    print(f"{len(lista)} notícias guardadas ({falhas} pesquisas falharam).")
