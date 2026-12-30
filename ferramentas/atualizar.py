"""Recolhe notícias de cinema e audiovisual português, dos feeds (ou páginas de secção) dos próprios sites, para noticias.json.
Escreve também filmes.json: o cinema português que está grátis na RTP Play, as sessões de cada dia nas salas que as publicam e, com a chave do TMDB, as próximas estreias
e onde ver em casa cada filme."""
import glob, json, hashlib, html, os, paginas, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request, datetime as dt, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

FICHEIRO = "noticias.json"
EXCLUIDAS = "ferramentas/excluidas.txt"  # endereços de notícias retiradas, um por linha: não voltam a entrar
DIAS = 60        # notícias mais antigas do que isto saem do site
MAXIMO = 40      # por secção
PAGINAS = 4      # páginas de cada feed: quem não as tem repete a primeira ou dá erro, e fica por aí
MODELO = "claude-opus-5-6"
CONTEXTOS = 15   # máximo de textos novos por execução, para limitar o custo
RESUMO = 420     # máximo de letras copiadas de cada artigo: é um excerto, o artigo lê-se na fonte
TMDB = "https://api.themoviedb.org/3/"
CARTAZ = "https://image.tmdb.org/t/p/w500"
FUNDO = "https://image.tmdb.org/t/p/w1280"  # a fotografia deitada de cada filme
INICIO = dt.date(2026, 12, 1)  # primeiro mês do calendário do site
# o robots.txt da RTP não deixa programas usarem a pesquisa: lê-se só a coleção de cinema português e a página de cada título
RTP_PLAY = "https://www.rtp.pt/play/"
RTP_COLECAO = "colecao/cinema-portugues"
RTP_EXTRA = ["p7366/o-pai-tirano", "p6864/o-leao-da-estrela", "p2198/os-maias"]  # filmes da Caderneta fora dessa coleção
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

def portugues(f):
    """Filme de cá, pelo país de origem ou, se o TMDB não o disser, pelos países que o produziram."""
    return "PT" in (f.get("origin_country") or [p["iso_3166_1"] for p in f.get("production_countries", [])])

assert portugues({"origin_country": ["PT", "FR"]}) and not portugues({"origin_country": ["BR"], "production_countries": [{"iso_3166_1": "PT"}]})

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
                      "sinopse": sinopse, "poster": cartaz(f), "portugues": portugues(f),  # estes dois são para o bloco "Esta semana"
                      "fundo": FUNDO + f["backdrop_path"] if f.get("backdrop_path") else ""})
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

def procurar(resultados, titulo, ano):
    """O filme certo numa pesquisa do TMDB: o mesmo título e, para não apanhar versões novas, um ano próximo."""
    for f in resultados:
        nomes = {paginas.slug(f.get("title", "")), paginas.slug(f.get("original_title", ""))}
        if paginas.slug(titulo) in nomes and abs(int((f.get("release_date") or "0")[:4]) - ano) <= 1:
            return f["id"]

assert procurar([{"id": 1, "title": "O Crime do Padre Amaro", "release_date": "2002-08-16"},
                 {"id": 2, "title": "O Crime do Padre Amaro", "release_date": "2005-10-27"}], "O Crime do Padre Amaro", 2005) == 2

def ondever_caderneta(chave):
    """Onde se pode ver em casa cada um dos 50 filmes da Caderneta: {chave do filme: plataformas}."""
    lista = {}
    for f in paginas.ler_filmes()[0]:
        try:
            i = procurar(tmdb(chave, "search/movie", query=f[0])["results"], f[0], f[1])
            pt = tmdb(chave, f"movie/{i}/watch/providers")["results"].get("PT", {}) if i else {}
        except urllib.error.URLError:
            continue
        ver, alugar = servicos(pt, "flatrate", "free", "ads"), servicos(pt, "rent", "buy")
        if ver or alugar:
            lista[paginas.chave_filme(f[0])] = {"plataformas": ver, "alugar": alugar, "url": pt.get("link", "")}
    return lista

def titulo_rtp(pagina, url):
    """Os dados de um título da RTP Play, ou None se já não se puder ver. Só factos: as sinopses são da RTP."""
    if "Ver Agora" not in pagina:
        return None
    ficha = dict(re.findall(r"<b>([^<:]+):</b>\s*([^<]*)", pagina))
    numero = lambda nome: int((re.match(r"\d+", ficha.get(nome, "")) or ["0"])[0])
    programa = url.split("/play/")[1].split("/")[0]
    prazo = re.search(rf'href="/play/{programa}/e\d+[^>]*>(?:(?!</a>).)*?icon-disponibilidade"></i>\s*(\d+ \w+)', pagina, re.S)
    t = {"titulo": " ".join(meta(pagina, "og:title").split()), "url": url, "ano": numero("Ano"),
         "realizacao": " ".join(html.unescape(ficha.get("Realização", "")).split()), "minutos": numero("Duração"),
         "img": re.sub(r"(?<=[?&])q=\d+", "q=75", re.sub(r"(?<=[?&])w=\d+", "w=600", meta(pagina, "og:image")))}
    episodios = len(set(re.findall(rf'href="/play/{programa}/(e\d+)', pagina)))
    if episodios > 2:  # com dois, o segundo costuma ser o trailer
        t["episodios"] = episodios
    if prazo:
        t["prazo"] = prazo[1]
    return t

assert titulo_rtp('<meta property="og:title" content="Tabu" /><meta property="og:image" content="https://x/a.jpg?q=100&w=400" />'
                  '<b>Realização:</b> Miguel Gomes</p> <b>Ano:</b> 2012</p> <b>Duração:</b> 110</p> <a href="/play/p1/e2/tabu" title="x">Ver Agora</a>',
                  RTP_PLAY + "p1/tabu") == {"titulo": "Tabu", "url": RTP_PLAY + "p1/tabu", "ano": 2012, "realizacao": "Miguel Gomes",
                                            "minutos": 110, "img": "https://x/a.jpg?q=75&w=600"}

def gratis_rtp(hoje):
    """O cinema português que a RTP Play tem hoje, grátis."""
    colecao = re.findall(r'<a href="/play/(p\d+/[^"/]+)" title="Aceder a', abrir(RTP_PLAY + RTP_COLECAO).decode("utf-8", "replace"))
    if not colecao:
        raise ValueError("a página da coleção mudou de desenho")
    lista, falhas = [], 0
    for caminho in dict.fromkeys(colecao + RTP_EXTRA):
        try:
            t = titulo_rtp(abrir(RTP_PLAY + caminho).decode("utf-8", "replace"), RTP_PLAY + caminho)
        except Exception as e:  # um título com problemas não pára os outros, mas se o site estiver em baixo não se insiste
            falhas += 1
            print(f"RTP Play, {caminho}: {e}", file=sys.stderr)
            if falhas == 5:
                raise
            continue
        if t and t["titulo"] and t["img"].startswith("https://"):
            lista.append(t)
    if not lista:
        raise ValueError("nenhum título lido: as páginas dos filmes mudaram de desenho")
    return {"dia": hoje.isoformat(), "filmes": lista}

# As sessões de cada dia, das salas que as publicam no próprio site: [nome, cidade, zona, página]. Só factos (dia, hora, título, realização, ano)
MEDEIA, BATALHA, CINEMATECA, CITY = "https://medeiafilmes.com/cinemas/", "https://www.batalhacentrodecinema.pt/", "https://www.cinemateca.pt/Programacao.aspx", "https://www.cinemacity.pt/"
SALAS = {"nimas": ["Cinema Medeia Nimas", "Lisboa", "Grande Lisboa", MEDEIA + "cinema-medeia-nimas"],
         "cinemateca": ["Cinemateca Portuguesa", "Lisboa", "Grande Lisboa", CINEMATECA],
         "city96": ["Cinema City Alvalade", "Lisboa", "Grande Lisboa", CITY],
         "city2669": ["Cinema City Campo Pequeno", "Lisboa", "Grande Lisboa", CITY],
         "city3183": ["Cinema City Alegro Alfragide", "Amadora", "Grande Lisboa", CITY],
         "batalha": ["Batalha Centro de Cinema", "Porto", "Grande Porto", BATALHA + "calendario/"],
         "campoalegre": ["Teatro Campo Alegre", "Porto", "Grande Porto", MEDEIA + "teatro-campo-alegre"],
         "circo": ["Theatro Circo", "Braga", "Resto do país", MEDEIA + "theatro-circo"],
         "tagv": ["Teatro Académico de Gil Vicente", "Coimbra", "Resto do país", MEDEIA + "teatro-academico-gil-vicente"],
         "cae": ["Centro de Artes e Espectáculos", "Figueira da Foz", "Resto do país", MEDEIA + "centro-de-artes-e-espectaculos"],
         "city14361": ["Cinema City Leiria", "Leiria", "Resto do país", CITY],
         "charlot": ["Cinema Charlot", "Setúbal", "Resto do país", MEDEIA + "cinema-charlot-auditorio-municipal"],
         "city6300511": ["Cinema City Alegro Setúbal", "Setúbal", "Resto do país", CITY]}
MESES3 = "jan fev mar abr mai jun jul ago set out nov dez".split()

def textos(pagina):
    """Os bocados de texto de um pedaço de página, por ordem."""
    limpa = re.sub(r"(?s)<(script|style|svg)\b.*?</\1>", "", pagina)
    return [t for t in (" ".join(html.unescape(x).split()) for x in re.split(r"<[^>]+>", limpa)) if t]

def ler_medeia(pagina):
    """(dia, hora, título, realização, ano, nota, ligação) de cada sessão da página de uma sala da Medeia."""
    for bloco in re.split(r"<h1[^>]*>(?=\s*\d\d\.\d\d\.\d{4})", pagina)[1:]:
        d, m, a = re.match(r"\s*(\d\d)\.(\d\d)\.(\d{4})", bloco).groups()
        for parte in re.split(r"<h3[^>]*>(?=\s*\d\d:\d\d\s*</h3>)", bloco)[1:]:
            hora = re.match(r"\s*(\d\d:\d\d)", parte)[1]
            for url, resto in re.findall(r'(?s)<h3[^>]*>\s*<a[^>]*href="(https://medeiafilmes\.com/filmes/[^"]+)"[^>]*>(.*?)(?=<h3|$)', parte):
                t = textos("<a>" + resto)
                real = t[1][3:] if len(t) > 1 and t[1].startswith("de ") else ""
                fim = next((i for i, x in enumerate(t) if x == "comprar bilhetes" or re.match(r"estreia \d", x)), 2)
                ano = re.search(r"-((?:18|19|20)\d\d)$", url)
                yield f"{a}-{m}-{d}", hora, t[0], real, int(ano[1]) if ano else 0, " · ".join(t[2 if real else 1:fim]), url

def ler_cinemateca(pagina):
    for id_, dia, resto in re.findall(r'(?s)<a href="\?id=(\d+)&(?:amp;)?date=(\d{4}-\d\d-\d\d)">(.*?)</a>', pagina):
        hora = re.search(r"\d\d/\d\d/\d{4}, (\d\d)h(\d\d)", resto)
        titulos = [" ".join(textos(x)) for x in re.findall(r'(?s)<div class="infoTitle[^"]*">(.*?)</div>', resto)]
        info = " ".join(textos(resto))
        dados = re.search(r"(\d{4})\s*-\s*\d+ min", info)  # sem duração não é um filme: oficinas, conversas
        if not (hora and titulos and dados):
            continue
        real = re.search(r'(?s)class="colorPink">de </span>(.*?)</div>', resto)
        ciclo = re.search(r'(?s)class="colorPink">Ciclo </span>(.*?)</div>', resto)
        nota = " ".join(textos(ciclo[1])) if ciclo else ""
        yield (dia, f"{hora[1]}:{hora[2]}", (titulos[1] if len(titulos) > 1 and titulos[1] else titulos[0]).strip("“”"), " ".join(textos(real[1])) if real else "",
               int(dados[1]), nota + (" · Portugal" if "Portugal" in info else ""), f"{CINEMATECA}?id={id_}&date={dia}")

def ler_batalha(pagina, hoje):
    for url, resto in re.findall(r'(?s)<a [^>]*href="(program/[^"]+)"[^>]*>(.*?)</a>', pagina):
        t = textos(resto)
        i = next((i for i in range(1, len(t) - 1) if re.fullmatch(r"\d{1,2}", t[i]) and t[i + 1].lower() in MESES3), 0)
        hora = next((x for x in t if re.fullmatch(r"\d{1,2}:\d\d", x)), "")
        if not i or not hora or "Filme" not in t:
            continue
        mes = MESES3.index(t[i + 1].lower()) + 1  # o site não diz o ano: um mês já passado é do ano que vem
        dia = dt.date(hoje.year + (mes < hoje.month), mes, int(t[i]))
        yield dia.isoformat(), hora.zfill(5), t[0], ", ".join(dict.fromkeys(", ".join(t[1:i]).split(", "))), 0, "", BATALHA + url

ACERTOS = {"dune parte tres": "Duna: Parte Três", "o gato do chapeu": "O Gato do Chapéu", "hexe o reino da magia": "HEXE: O Reino da Magia", "vingadores doomsday": "Vingadores: Doomsday",
           "angry birds 3 o filme": "Angry Birds 3: O Filme", "asterix o reino da nubia": "Astérix: O Reino da Núbia", "viana a lenda dos coracoes de ouro": "Viana: A Lenda dos Corações de Ouro",
           "polo norte a descoberta do natal": "Pólo Norte: A Descoberta do Natal", "jumanji mundo aberto": "Jumanji: Mundo Aberto", "you can see everything": "You Can See Everything"}
def titulo_city(t):
    """«GATO DO CHAPEU, O VP» → («O Gato do Chapéu», «Versão portuguesa»)."""
    versao = re.search(r"\s+(VP|VO)$", t)
    t = t[:versao.start()] if versao else t
    t = re.sub(r"^(.+), (OS?|AS?)$", r"\2 \1", t)
    t = " ".join(p.lower() if i and p.lower() in {"a", "o", "as", "os", "de", "da", "do", "das", "dos", "e", "em", "na", "no", "ao", "à", "para", "pelo", "pela", "com"} else p.capitalize() for i, p in enumerate(t.split()))
    return ACERTOS.get(re.sub(r"[^a-z0-9 ]", "", simples(t)), t), {"VP": "Versão portuguesa", "VO": "Versão original"}[versao[1]] if versao else ""

def ler_city(pagina, dia):
    for hora, t in re.findall(r'(?s)<span class="hour">\s*(\d\d:\d\d)\s*</span>\s*([^<]+?)\s*</a>', pagina):
        titulo, nota = titulo_city(" ".join(html.unescape(t).split()))
        yield dia, hora, titulo, "", 0, nota, CITY

assert titulo_city("GATO DO CHAPEU, O VP") == ("O Gato do Chapéu", "Versão portuguesa") and titulo_city("NOVOS SOGROS DO PIOR, OS")[0] == "Os Novos Sogros do Pior"
assert list(ler_medeia('<h1 class="x">27.12.2026</h1><h3 class="t">11:00</h3><h3 class="t"><a class="h" href="https://medeiafilmes.com/filmes/memorias-2026">Memórias</a></h3>'
                       '<b>de Sérgio Graciano</b><p>sessão especial</p><a>comprar bilhetes</a>')) == [("2026-12-27", "11:00", "Memórias", "Sérgio Graciano", 2026, "sessão especial", "https://medeiafilmes.com/filmes/memorias-2026")]
assert [x[:4] for x in ler_batalha('<a href="program/a/"><p>Bird</p><p>Andrea Arnold</p><p>15</p><p>Jan</p><p>–</p><p>15</p><p>Jan</p><p>21:15</p><p>Filme</p></a>', dt.date(2026, 12, 26))] == [("2027-01-15", "21:15", "Bird", "Andrea Arnold")]
assert [x[:5] for x in ler_cinemateca('<a href="?id=1&date=2026-12-28"><div class="infoDate">28/12/2026, 15h30 | Sala</div><div class="infoTitle x">Ship</div><div class="infoTitle x">Capitão</div>'
                                      '<div><span class="colorPink">de </span>Norman Taurog</div><div>Estados Unidos, 1959  - 89 min</div></a>')] == [("2026-12-28", "15:30", "Capitão", "Norman Taurog", 1959)]

def sessoes_medeia(hoje):
    return {s: list(ler_medeia(abrir(v[3]).decode("utf-8", "replace"))) for s, v in SALAS.items() if v[3].startswith(MEDEIA)}

def sessoes_batalha(hoje):
    return {"batalha": list(ler_batalha(abrir(SALAS["batalha"][3]).decode("utf-8", "replace"), hoje))}

def sessoes_cinemateca(hoje):
    lista, vazios = [], 0
    for n in range(42):
        dia = list(ler_cinemateca(abrir(f"{CINEMATECA}?date={hoje + dt.timedelta(n)}").decode("utf-8", "replace")))
        vazios = 0 if dia else vazios + 1
        lista += dia
        if vazios == 9:  # o mês seguinte ainda não está publicado
            break
        time.sleep(.4)
    return {"cinemateca": lista}

def sessoes_city(hoje):
    dias = sorted(set(re.findall(r'value="(\d{4}-\d\d-\d\d)"', abrir(CITY).decode("utf-8", "replace"))))
    salas = {}
    for s in SALAS:
        for dia in dias if s.startswith("city") else []:
            pedido = urllib.parse.urlencode({"trigger_pre_event_0": "quick_movie_session_menu", "field_id": "movie", "cinema": s[4:], "date": dia, "has_vip": ""})
            salas.setdefault(s, []).extend(ler_city(json.loads(abrir(f"{CITY}ajaxHandler.ud121?{pedido}")).get("htmlresponse", ""), dia))
            time.sleep(.3)
    return salas

def sessoes(hoje, antes):
    """O que passa em cada dia. Se um site falhar, ficam as sessões que ele já tinha anunciado de hoje em diante."""
    dias = {}
    for buscar in (sessoes_medeia, sessoes_batalha, sessoes_cinemateca, sessoes_city):
        try:
            salas = buscar(hoje)
            if not any(salas.values()):
                raise ValueError("nenhuma sessão lida")
        except Exception as e:
            print(f"::warning::Sessões, {buscar.__name__}: {type(e).__name__}: {e}")
            chaves = [s for s in SALAS if s.startswith("city") == (buscar is sessoes_city) and (s == "batalha") == (buscar is sessoes_batalha) and (s == "cinemateca") == (buscar is sessoes_cinemateca)]
            for dia, d in antes.items():
                for s in chaves:
                    if dia >= hoje.isoformat() and s in d:
                        dias.setdefault(dia, {})[s] = d[s]
            continue
        for s, lista in salas.items():
            for dia, hora, titulo, real, ano, nota, url in sorted(lista, key=lambda x: x[:2]):
                if dia < hoje.isoformat():
                    continue
                filmes = dias.setdefault(dia, {}).setdefault(s, [])
                igual = next((f for f in filmes if (f["t"], f.get("n", "")) == (titulo, nota)), None)
                if igual:  # o mesmo filme a várias horas é uma linha só
                    igual["h"] += [hora] if hora not in igual["h"] else []
                else:
                    filmes.append({k: v for k, v in {"t": titulo, "r": real, "a": ano, "h": [hora], "n": nota, "u": url if url != CITY else ""}.items() if v})
    return {"salas": SALAS, "dias": dict(sorted(dias.items()))} if dias else None

def atualizar_filmes(chave):
    """Escreve filmes.json. Se uma parte falhar, fica a anterior, e as outras guardam-se na mesma."""
    try:
        with open("filmes.json", encoding="utf-8") as f:
            filmes = json.load(f)
    except FileNotFoundError:
        filmes = {}
    hoje = dt.date.today()
    partes = {"rtp": lambda: gratis_rtp(hoje), "sessoes": lambda: sessoes(hoje, filmes.get("sessoes", {}).get("dias", {}))}
    if chave:
        partes |= {"estreias": lambda: estreias(chave, hoje), "ondever": lambda: ondever(chave), "caderneta": lambda: ondever_caderneta(chave)}
    for nome, buscar in partes.items():
        try:
            novo = buscar()
            if not novo:
                raise ValueError("a resposta veio vazia")
        except Exception as e:  # as notícias já estão guardadas
            print(f"::warning::filmes.json, {nome}: {type(e).__name__}: {e}")
            continue
        filmes[nome] = novo
        print(f"filmes.json, {nome}: {len(novo['filmes'] if nome == 'rtp' else novo['dias'] if nome == 'sessoes' else novo)} {'dias' if nome == 'sessoes' else 'títulos'}.")
    # fotografias que o dono do site carregou na raiz (foto-<id>.jpg): substituem as de outros sites
    filmes["fotos"] = sorted(f[5:-4] for f in glob.glob("foto-*.jpg"))
    with open("filmes.json", "w", encoding="utf-8") as f:
        json.dump(filmes, f, ensure_ascii=False, separators=(",", ":"))  # todos os visitantes o descarregam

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
                    if not n["img"].startswith("https://") or "/default_" in n["img"]:  # a RTP manda um cartão com o seu símbolo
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
    if not os.environ.get("TMDB_API_KEY"):
        print("::notice::Sem TMDB_API_KEY: as estreias continuam só as escritas à mão.")
    atualizar_filmes(os.environ.get("TMDB_API_KEY", "").strip())
