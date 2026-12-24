"""Recolhe notícias de cinema e audiovisual português, dos feeds (ou páginas de secção) dos próprios sites, para noticias.json.
Com a chave do TMDB, escreve também filmes.json: próximas estreias e o que se pode ver em casa."""
import json, hashlib, html, os, re, sys, unicodedata, urllib.error, urllib.parse, urllib.request, datetime as dt, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

FICHEIRO = "noticias.json"
EXCLUIDAS = "excluidas.txt"  # endereços de notícias retiradas, um por linha: não voltam a entrar
DIAS = 60        # notícias mais antigas do que isto saem do site
MAXIMO = 40      # por secção
PAGINAS = 4      # páginas de cada feed: quem não as tem repete a primeira ou dá erro, e fica por aí
MODELO = "claude-opus-5-6"
CONTEXTOS = 15   # máximo de textos novos por execução, para limitar o custo
RESUMO = 420     # máximo de letras copiadas de cada artigo: é um excerto, o artigo lê-se na fonte
TMDB = "https://api.themoviedb.org/3/"
CARTAZ = "https://image.tmdb.org/t/p/w500"
INICIO = dt.date(2026, 12, 1)  # primeiro mês do calendário do site
# a filmSPOT saiu: as condições do site não permitem reutilizar textos nem imagens sem autorização escrita
FEEDS = {
    "C7nema": "https://c7nema.net/feed/",
    "Cinema Sétima Arte": "https://www.cinema7arte.com/feed/",
    "RTP": "https://www.rtp.pt/noticias/rss/cultura",
    "Observador": "https://observador.pt/seccao/cultura/cinema-cultura/",  # não é um feed: ver SECCAO
    "Séries da TV": "https://www.seriesdatv.pt/feed/",
    "Magazine.HD": "https://www.magazine-hd.com/apps/wp/feed/",
}
# os feeds trazem de tudo: a notícia tem de ser de cinema ou audiovisual E ter ligação a Portugal
TEMA = re.compile(r"filme|cinema|series?\b|televis|documentari|curtas?\b|metrage|realizador|\batri[zc]|\bator(es)?\b|"
                  r"novela|oscar|goya|berlinale|cannes|fantasporto|indielisboa|doclisboa|motelx|audiencias|animacao|festival de (veneza|roterdao|berlim)")
SEM_PAGINA = {"Séries da TV"}  # o site recusa pedidos automáticos às páginas: usa só o feed
# o Observador não tem feed só de cinema (todos dão as notícias gerais das últimas horas):
# lê-se a lista da secção de cinema, e cada artigo na sua própria página
SECCAO = {"Observador"}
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

def abrir(url, cabecalhos=None):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", **(cabecalhos or {})})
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

def mais_leve(imagem, pagina):
    """A mesma fotografia com cerca de 1024 px de largura, se a página a oferecer: pesa bem menos que a original."""
    base, ext = os.path.splitext(imagem)
    igual = re.escape(base.removesuffix("-scaled")) + r"-\d+x\d+" + re.escape(ext)
    menores = [(int(w), u) for u, w in re.findall(r"""(https://[^\s"',]+)\s+(\d+)w""", pagina)
               if 1000 <= int(w) <= 1400 and re.fullmatch(igual, u)]
    return min(menores)[1] if menores else imagem

assert mais_leve("https://a/f.jpg", "https://a/f-300x169.jpg 300w, https://a/f-1024x576.jpg 1024w") == "https://a/f-1024x576.jpg"
assert mais_leve("https://a/f.jpg", "https://a/outra-1024x576.jpg 1024w") == "https://a/f.jpg"

def ligacoes(pagina):
    """Os artigos da lista de uma secção do Observador, sem os do menu e das barras laterais."""
    return list(dict.fromkeys(re.findall(r'class="mod mod-posttype-(?:post|longform)\b.{0,300}?'
                                         r'href="(https://observador\.pt/(?:\d{4}/\d\d/\d\d|especiais)/[^"#?]+)"', pagina, re.S)))

assert ligacoes('<div class="mod mod-posttype-post post-1"> <div class="image"> <a href="https://observador.pt/2026/12/24/a/">'
                '<div class="aviso"><a href="https://observador.pt/2022/12/30/b/">') == ["https://observador.pt/2026/12/24/a/"]

def ler_seccao(pagina, fonte, conhecidas):
    """Como ler(), para quem só tem página de secção: título, data, resumo e fotografia vêm de cada artigo."""
    urls = ligacoes(pagina)
    if not urls:
        raise ValueError("a página da secção mudou de desenho")
    for url in urls:
        if url in conhecidas:
            continue
        try:
            artigo = abrir(url).decode("utf-8", "replace")
            data = re.search(r'"datePublished"\s*:\s*"(\d{4}-\d\d-\d\d)', artigo)[1]
        except Exception as e:  # um artigo com problemas não pára os outros
            print(f"{url}: sem página ({e})", file=sys.stderr)
            continue
        titulo = " ".join(meta(artigo, "og:title").split())
        if titulo:
            yield {"id": "auto-" + hashlib.md5(url.encode()).hexdigest()[:10], "title": titulo, "source": fonte,
                   "url": url, "section": seccao(titulo, fonte), "resumo": frases(meta(artigo, "og:description")),
                   "img": meta(artigo, "og:image"), "sortDate": data}

def completar(noticia):
    """Vai à página do artigo buscar a fotografia e o resumo que o feed não trouxe."""
    try:
        pagina = abrir(noticia["url"]).decode("utf-8", "replace")
    except Exception as e:
        print(f"{noticia['url']}: sem página ({e})", file=sys.stderr)
        return
    noticia["img"] = mais_leve(meta(pagina, "og:image") or noticia["img"], pagina)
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
        if n["sortDate"] >= limite and "resumo" in n and n.get("source") in FEEDS:  # sem resumo: recolha antiga do Google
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

def tmdb(chave, caminho, **pedido):
    cabecalhos = {"Accept": "application/json"}
    if len(chave) > 40:  # "API Read Access Token" (comprido); a "API Key" (curta) vai no endereço
        cabecalhos["Authorization"] = "Bearer " + chave
    else:
        pedido["api_key"] = chave
    return json.loads(abrir(TMDB + caminho + "?" + urllib.parse.urlencode({"language": "pt-PT", **pedido}), cabecalhos))

def data_pt(filme, de, ate):
    """Primeiro dia, dentro do intervalo, em que o filme chega às salas portuguesas (tipos 2 e 3)."""
    dias = (d["release_date"][:10] for r in filme.get("release_dates", {}).get("results", []) if r["iso_3166_1"] == "PT"
            for d in r["release_dates"] if d["type"] in (2, 3))
    return min((d for d in dias if de <= d <= ate), default="")

assert data_pt({"release_dates": {"results": [{"iso_3166_1": "PT", "release_dates": [
    {"type": 1, "release_date": "2027-01-01T00:00:00.000Z"}, {"type": 3, "release_date": "2027-01-07T00:00:00.000Z"}]}]}},
    "2027-01-01", "2027-02-01") == "2027-01-07"

def cartaz(item):
    return CARTAZ + item["poster_path"] if item.get("poster_path") else ""

def estreias(chave, hoje):
    de, ate = max(hoje - dt.timedelta(days=60), INICIO).isoformat(), (hoje + dt.timedelta(days=120)).isoformat()
    ids, pagina, paginas = [], 1, 1
    while pagina <= min(paginas, 25):
        r = tmdb(chave, "discover/movie", region="PT", with_release_type="2|3", page=pagina,
                 **{"release_date.gte": de, "release_date.lte": ate})
        ids += [f["id"] for f in r["results"]]
        paginas, pagina = r["total_pages"], pagina + 1
    lista = []
    for i in dict.fromkeys(ids):
        try:
            f = tmdb(chave, f"movie/{i}", append_to_response="release_dates,credits,translations")
        except urllib.error.URLError:  # um filme com problemas não pára os outros
            continue
        data = data_pt(f, de, ate)
        if not data:
            continue
        sinopse = f.get("overview") or next((t["data"]["overview"] for t in f.get("translations", {}).get("translations", [])
                                             if t["iso_639_1"] == "pt" and t["data"].get("overview")), "")  # serve a do Brasil
        lista.append({"id": i, "data": data, "titulo": f["title"], "original": f.get("original_title", ""),
                      "ano": (f.get("release_date") or data)[:4], "duracao": f.get("runtime") or 0,
                      "realizador": ", ".join(p["name"] for p in f.get("credits", {}).get("crew", []) if p["job"] == "Director"),
                      "sinopse": sinopse, "poster": cartaz(f)})
    return sorted(lista, key=lambda e: e["data"])

def servicos(portugal, *formas):
    return list(dict.fromkeys(p["provider_name"] for forma in formas for p in portugal.get(forma, [])))

def ondever(chave):
    """Filmes e séries portugueses mais procurados que se podem ver em casa, em Portugal."""
    lista = []
    for caminho, tipo, extra in (("movie", "Filme", {}), ("tv", "Série", {"without_genres": "10763|10764|10767"})):
        # sem noticiários, reality shows nem talk shows
        r = tmdb(chave, "discover/" + caminho, with_origin_country="PT", watch_region="PT", sort_by="popularity.desc",
                 with_watch_monetization_types="flatrate|free|ads|rent|buy", **extra)
        for item in r["results"]:
            try:
                f = tmdb(chave, f"{caminho}/{item['id']}", append_to_response="watch/providers")
            except urllib.error.URLError:
                continue
            pt = f.get("watch/providers", {}).get("results", {}).get("PT", {})
            ver, alugar = servicos(pt, "flatrate", "free", "ads"), servicos(pt, "rent", "buy")
            if ver or alugar:
                lista.append({"titulo": f.get("title") or f.get("name"), "tipo": tipo,
                              "ano": (f.get("release_date") or f.get("first_air_date") or "")[:4],
                              "poster": cartaz(f), "plataformas": ver, "alugar": alugar, "url": pt.get("link", "")})
    return lista

def atualizar_filmes(chave):
    try:
        filmes = {"estreias": estreias(chave, dt.date.today()), "ondever": ondever(chave)}
        if not filmes["estreias"]:
            raise ValueError("a resposta não trouxe estreias")
    except Exception as e:  # as notícias já estão guardadas; o ficheiro anterior fica como está
        print(f"::warning::TMDB falhou: {type(e).__name__}: {e}")
        return
    with open("filmes.json", "w", encoding="utf-8") as f:
        json.dump(filmes, f, ensure_ascii=False, indent=1)
    print(f"{len(filmes['estreias'])} estreias e {len(filmes['ondever'])} títulos para ver em casa.")

if __name__ == "__main__":
    try:
        with open(FICHEIRO, encoding="utf-8") as f:
            antigas = json.load(f)
    except FileNotFoundError:
        antigas = []
    try:
        with open(EXCLUIDAS, encoding="utf-8") as f:
            excluidas = set(f.read().split())
    except FileNotFoundError:
        excluidas = set()
    antigas = [n for n in antigas if n.get("url") not in excluidas]
    conhecidas = {n.get("url") for n in antigas} | excluidas
    novas, falhas = [], 0
    for fonte, url in FEEDS.items():
        for pagina in range(1, 2 if fonte in SECCAO else PAGINAS + 1):  # a lista de uma secção lê-se uma vez
            try:
                corpo = abrir(url if pagina == 1 else f"{url}?paged={pagina}")
                itens = list(ler_seccao(corpo.decode("utf-8", "replace"), fonte, conhecidas) if fonte in SECCAO else ler(corpo, fonte))
            except Exception as e:
                if pagina == 1:  # as seguintes podem não existir
                    falhas += 1
                    print(f"::warning::{fonte}: falhou ({e})")
                break
            for n in itens:
                if n["url"] in conhecidas or not n["url"].startswith("https://"):
                    continue
                conhecidas.add(n["url"])  # o mesmo artigo pode vir em duas páginas
                if relevante(n["title"], " ".join(n["resumo"])):
                    if fonte not in SEM_PAGINA | SECCAO:  # as de secção já vêm completas
                        completar(n)
                    if not n["img"].startswith("https://"):
                        n["img"] = ""
                    novas.append(n)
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
    if os.environ.get("TMDB_API_KEY"):
        atualizar_filmes(os.environ["TMDB_API_KEY"].strip())
    else:
        print("::notice::Sem TMDB_API_KEY: as estreias continuam só as escritas à mão.")
