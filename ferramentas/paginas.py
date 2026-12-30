"""Páginas simples para os motores de pesquisa: noticias/<id>.html, filmes/<chave>.html, festivais/<nome>.html,
agenda/, factos/, sitemap.xml e robots.txt.
Correr depois de noticias.json ter os textos de contexto: python3 ferramentas/paginas.py
Sem fotografias: as das notícias e dos filmes pertencem aos sites de origem."""
import datetime, hashlib, html, json, pathlib, re, textwrap, unicodedata

RAIZ = pathlib.Path(__file__).resolve().parent.parent  # a raiz do site, um nível acima
PASTA = RAIZ / "noticias"
FILMES = RAIZ / "filmes"
SITE = "https://cineportugal.pt"  # ligado na Cloudflare (wrangler.jsonc); não criar ficheiro CNAME
ID = re.compile(r"auto-[0-9a-f]{10}")
e = html.escape

# o topo e o fundo de todas as páginas, com ligações entre elas
TOPO = """<header><div><a class="marca" href="../">CinePortugal</a>
<nav><a href="../">Início</a> <a href="../noticias/">Notícias</a> <a href="../filmes/">Filmes</a> <a href="../festivais/">Festivais</a> <a href="../agenda/">Agenda</a> <a href="../factos/">Factos</a></nav></div></header>"""
FUNDO = """<footer><div><p><a class="botao" href="../">Entrar no CinePortugal</a></p>
<p><a href="../#privacidade">Privacidade e termos</a></p>
<p>Todas as sextas, um filme português no teu WhatsApp: <a href="https://whatsapp.com/channel/0029Vb9zMjLADTO7hOhSRy2Q" target="_blank" rel="noopener">segue o canal ↗</a></p>
<div class="redes"><a href="https://www.instagram.com/cineportugal/" target="_blank" rel="noopener me"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4.2"/><path d="M17.3 6.7h.01" stroke-width="2.8"/></svg><span>Instagram</span></a><a href="https://www.tiktok.com/@cine.portugal" target="_blank" rel="noopener me"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M13.5 3.5v11.8a4 4 0 1 1-4-4M13.5 3.5c.4 2.9 2.5 4.9 5.5 5.2"/></svg><span>TikTok</span></a><a href="https://whatsapp.com/channel/0029Vb9zMjLADTO7hOhSRy2Q" target="_blank" rel="noopener me"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 20.5l1.3-4.2a8.5 8.5 0 1 1 3 3z"/><path fill="currentColor" stroke="none" d="M9.2 7.6c.3 0 .5 0 .7.5l.8 1.9c.1.2 0 .4-.1.6l-.5.6c.8 1.5 1.9 2.5 3.4 3.200l.6-.7c.2-.2.4-.2.6-.1l1.8.900c.2.100.3.3.2.6-.2 1.100-1.300 1.800-2.200 1.800-3 0-7-4-7-6.800 0-1 .7-2.3 1.7-2.500z"/></svg><span>WhatsApp</span></a></div>
<p>Filmes portugueses para descobrir, estreias, festivais, um jogo por dia e notícias do cinema português, num só lugar.</p></div></footer>"""

MODELO = """<!DOCTYPE html>
<html lang="pt-PT">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titulo} — CinePortugal</title>
<meta name="description" content="{descricao}">
<meta name="robots" content="max-image-preview:large">
<link rel="canonical" href="{endereco}">
<meta property="og:type" content="article">
<meta property="og:title" content="{titulo}">
<meta property="og:description" content="{descricao}">
<meta property="og:url" content="{endereco}">
<meta property="og:image" content="{site}/partilha.jpg?v=2">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="../favicon.ico" sizes="48x48">
<link rel="apple-touch-icon" href="../apple-touch-icon.png">
<link rel="stylesheet" href="pagina.css">
{dados}</head>
<body>
{topo}
<main>
<h1>{titulo}</h1>
<p class="meta"><time datetime="{data}">{dia}</time> · {fonte}</p>
<blockquote cite="{url}">{resumo}</blockquote>
<p><a href="{url}" rel="noopener">Ler o artigo completo em {fonte} ↗</a></p>
<h2>Contexto</h2>
<p>{contexto}</p>
<p class="meta">Texto escrito com inteligência artificial. Pode conter erros: confirma sempre nas fontes.</p>
<p><a href="../#artigo/{id}">Abrir no CinePortugal</a></p>
</main>
{fundo}
</body>
</html>
"""


def aspas(t):
    """As aspas direitas (") passam a abrir “ e a fechar ” (igual ao aspas() do index.html)."""
    t = re.sub(r'(^|[\s(\[—–])["“”]', r"\1“", t).replace('"', "”")
    return t + "”" if t.rfind("“") > t.rfind("”") else t


def pagina(n):
    n = {**n, "title": aspas(n["title"]), "contexto": aspas(n["contexto"])}
    resumo = " ".join(map(aspas, n.get("resumo") or []))
    return MODELO.format(
        topo=TOPO, fundo=FUNDO,         id=n["id"], site=SITE, endereco=f"{SITE}/noticias/{n['id']}", url=e(n["url"]), titulo=e(n["title"]),
        fonte=e(n["source"]), descricao=e((resumo or n["contexto"])[:160]), resumo=e(resumo), contexto=e(n["contexto"]),
        data=e(n["sortDate"]), dados=ld({"@type": "NewsArticle", "headline": n["title"], "datePublished": n["sortDate"], "url": f"{SITE}/noticias/{n['id']}", "image": f"{SITE}/partilha.jpg?v=2",
            "inLanguage": "pt-PT", "isBasedOn": n["url"], "author": {"@type": "Organization", "name": "CinePortugal", "url": SITE}, "publisher": {"@type": "Organization", "name": "CinePortugal", "url": SITE}}),
        dia=e("/".join(reversed(n["sortDate"].split("-")))))


# ---------- os 50 filmes da Caderneta: os dados estão no index.html ----------
def slug(texto):  # igual ao slug() do index.html
    t = unicodedata.normalize("NFD", texto.lower())
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"[\u0300-\u036f]", "", t)).strip("-")

def chave_filme(titulo):
    return slug(titulo.replace("&", "e"))

def ler(*nomes):
    """As listas do index.html que estão escritas em JSON: ler("FILMES_PT", "FICHAS")."""
    texto = (RAIZ / "index.html").read_text(encoding="utf-8")
    marcas = [f"const {nome} = " for nome in nomes]
    return tuple(json.JSONDecoder().raw_decode(texto, texto.index(m) + len(m))[0] for m in marcas)

def ld(dados):
    return '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", **dados}, ensure_ascii=False).replace("<", "\\u003c") + "</script>\n"

MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()

FIM = f"</main>\n{FUNDO}\n</body>\n</html>\n"

def dados_filme(titulo, ano, realizacao, elenco, historia, ficha, endereco):
    """O filme em JSON-LD, o formato que os motores de pesquisa leem (schema.org/Movie)."""
    nomes = lambda t: [{"@type": "Person", "name": n} for n in re.split(r", | e (?=[A-ZÀ-Ý])", t) if n[:1].isupper()]
    d = {"@type": "Movie", "name": titulo, "url": endereco, "description": historia,
         "director": nomes(realizacao), "actor": nomes(elenco)}
    dia = re.fullmatch(r"(\d+) de (\w+) de (\d{4})", ficha.get("estreia", ""))
    d["datePublished"] = f"{dia[3]}-{MESES.index(dia[2]) + 1:02d}-{int(dia[1]):02d}" if dia else str(ano)
    if ficha.get("min"):
        d["duration"] = f"PT{ficha['min']}M"
    return ld(d)

CABECA = """<!DOCTYPE html>
<html lang="pt-PT">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titulo}</title>
<meta name="description" content="{descricao}">
<link rel="canonical" href="{endereco}">
<meta property="og:title" content="{titulo}">
<meta property="og:description" content="{descricao}">
<meta property="og:url" content="{endereco}">
<meta property="og:image" content="{site}/partilha.jpg?v=2">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="../favicon.ico" sizes="48x48">
<link rel="apple-touch-icon" href="../apple-touch-icon.png">
<link rel="stylesheet" href="../noticias/pagina.css">
"""

def pagina_filme(n, filmes, fichas):
    titulo, ano, realizacao, elenco, historia, _ = filmes[n]
    chave = chave_filme(titulo)
    ficha, endereco = fichas.get(chave, {}), f"{SITE}/filmes/{chave}"
    destaque = ficha.get("carimbo", [""])  # "Prémio da | Casa da Imprensa", mas "Melhor Realização | Cannes 2024"
    destaque = (", " if destaque[-1][:1].isupper() and not re.search(r" d[ao]$", destaque[0]) else " ").join(destaque)
    factos = [("Realização", realizacao), ("Elenco", elenco), ("Estreia em Portugal", ficha.get("estreia")),
              ("Duração", ficha.get("min") and f"{ficha['min']} minutos"), ("Em destaque", destaque)]
    vizinhos = [filmes[i] for i in (n - 1, n + 1) if 0 <= i < len(filmes)]
    return (CABECA.format(titulo=e(f"{titulo} ({ano}), de {realizacao} — CinePortugal"), descricao=e(historia[:160]), endereco=endereco, site=SITE)
            + f"""{dados_filme(titulo, ano, realizacao, elenco, historia, ficha, endereco)}</head>
<body>
{TOPO}
<main>
<h1>{e(titulo)}</h1>
<p class="meta">{e(realizacao)}, {ano} · N.º {n + 1} da Caderneta</p>
<p>{e(historia)}</p>
<p>{e(ficha.get("texto", ""))}</p>
<h2>Ficha</h2>
"""
            + "".join(f"<p><strong>{nome}:</strong> {e(str(valor))}</p>\n" for nome, valor in factos if valor)
            + f"""<p><a href="../#filme/{chave}">Abrir no CinePortugal, com imagens e onde ver</a></p>
<h2>Outros filmes portugueses</h2>
"""
            + "".join(f'<p><a href="{chave_filme(f[0])}">{e(f[0])} ({f[1]})</a></p>\n' for f in vizinhos)
            + """<p><a href="./">Os 50 filmes da Caderneta</a></p>
""" + FIM)

def gerar_filmes(filmes, fichas):
    FILMES.mkdir(exist_ok=True)
    for n, f in enumerate(filmes):
        (FILMES / f"{chave_filme(f[0])}.html").write_text(pagina_filme(n, filmes, fichas), encoding="utf-8")
    (FILMES / "index.html").write_text(
        CABECA.format(titulo="50 filmes portugueses, de 1933 a 2024 — CinePortugal", endereco=f"{SITE}/filmes/", site=SITE,
                      descricao="Cinquenta filmes portugueses para descobrir, com a história, o elenco e a realização de cada um.")
        + f"""</head>
<body>
{TOPO}
<main>
<h1>50 filmes portugueses</h1>
<p>São os filmes da Caderneta do CinePortugal: <a href="../#caderneta">abre-a e marca os que já viste</a>.</p>
"""
        + "".join(f'<p><a href="{chave_filme(f[0])}">{e(f[0])}</a> ({f[1]}), de {e(f[2])}</p>\n' for f in filmes)
        + FIM, encoding="utf-8")
    return len(filmes)


# ---------- festivais, agenda e factos: também vêm do index.html ----------
def lista(itens):
    return "<ul>\n" + "".join(f"<li>{i}</li>\n" for i in itens) + "</ul>\n"

def fora(nome, url):
    return f'<a href="{e(url)}" rel="noopener">{e(nome)} ↗</a>'

def simples(titulo, descricao, caminho, corpo, dados=""):
    return CABECA.format(titulo=e(f"{titulo} — CinePortugal"), descricao=e(textwrap.shorten(descricao, 160, placeholder="…")), endereco=f"{SITE}/{caminho}", site=SITE) + dados + f"</head>\n<body>\n{TOPO}\n<main>\n{corpo}" + FIM

def dias(inicio, fim):
    """2027-01-28 e 2027-02-07: "28 de janeiro a 7 de fevereiro de 2027"."""
    (a, m, d), (a2, m2, d2) = (map(int, x.split("-")) for x in (inicio, fim))
    fim_ = f"{d2} de {MESES[m2 - 1]} de {a2}"
    if inicio == fim:
        return fim_
    return f"{d}" + (f" de {MESES[m - 1]}" if (a, m) != (a2, m2) else "") + (f" de {a}" if a != a2 else "") + f" a {fim_}"

def quando(f):
    """A data marcada, ou o mês em que o festival costuma ser."""
    return dias(f["inicio"], f["fim"]) if f["fim"] else ", ".join(MESES[m - 1] for m in f["meses"])

def pagina_festival(f, todos):
    chave, ano = slug(f["name"]), (f["fim"] or "")[:4]
    genero = "Cinema de autor" if f["genero"] == "Autor" else f["genero"]
    descricao = f"{f['name']}: {quando(f)}, {f['local']}. {f['desc']}"
    dados = ld({"@type": "Festival", "name": f"{f['name']} {ano}", "startDate": f["inicio"], "endDate": f["fim"], "description": f["desc"],
                "url": f"{SITE}/festivais/{chave}", "image": f"{SITE}/partilha.jpg?v=2", "sameAs": f["url"],
                "eventStatus": "https://schema.org/EventScheduled", "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
                "location": {"@type": "Place", "name": f["local"], "address": {"@type": "PostalAddress", "addressLocality": f["city"], "addressCountry": "PT"}}}) if ano else ""
    ficha = [("Quando", quando(f) if ano else f["when"]), ("Onde", f["local"]), ("O que mostra", genero), ("Edição", f.get("ed") and f"{f['ed'] + 1}.ª em 2027"), ("Desde", f["desde"])]
    corpo = f"""<div class="bilhete" style="--cor:{e(f['cor'])}">
<p>{e(f['city'])}</p>
<h1>{e(f['name'])}</h1>
<p><strong>{e(quando(f))}</strong></p>
</div>
<p>{e(f['desc'])}</p>
<p>{e(f['mais'])}</p>
""" + "".join(f"<p><strong>{nome}:</strong> {e(str(v))}</p>\n" for nome, v in ficha if v)
    corpo += f"<p>{fora('Programa e bilhetes no site do festival', f['url'])}</p>\n"
    if f.get("v"):
        corpo += "<h2>Quem ganhou em 2026</h2>\n" + lista(f"{e(p)}: <strong>{e(filme)}</strong>, de {e(quem)}" for p, filme, quem in f["v"])
    if f.get("n"):
        corpo += f"<p>{e(f['n'])}</p>\n"
    if f.get("fonte"):
        corpo += f"<p class=\"meta\">Fonte: {fora(*f['fonte'])}</p>\n"
    corpo += f'<p><a href="../#festival/{chave}">Abrir no CinePortugal, com as notícias do festival</a></p>\n'
    i = todos.index(f)
    corpo += "<h2>Outros festivais</h2>\n" + lista(ligacao_festival(x) for x in (todos[i + 1:] + todos[:i])[:3]) + '<p><a href="./">Todos os festivais de cinema em Portugal</a></p>\n'
    return simples(f"{f['name']} {ano}: datas, onde é e quem ganhou" if ano and f.get("v") else f"{f['name']} {ano}".strip() + ": quando é, onde é e o que mostra", descricao, f"festivais/{chave}", corpo, dados)

def ligacao_festival(f):
    return f'<a href="{slug(f["name"])}">{e(f["name"])}</a>, {e(f["city"])}: {e(quando(f))}'

def gerar_festivais(festivais, eventos, stats, sabias, premios, hoje):
    for nome in ("festivais", "agenda", "factos"):
        (RAIZ / nome).mkdir(exist_ok=True)
    pasta = RAIZ / "festivais"
    festivais = [f if f["fim"] >= hoje else {**f, "inicio": "", "fim": ""} for f in festivais]  # data passada: volta a dizer só o mês
    festivais.sort(key=lambda f: (f["inicio"][5:7] or f"{(f['meses'] or [13])[0]:02d}", f["name"]))
    anos = sorted(f["fim"][:4] for f in festivais if f["fim"])
    novas = {f"{slug(f['name'])}.html": pagina_festival(f, festivais) for f in festivais}
    novas["index.html"] = simples("Festivais de cinema em Portugal: datas" + (f" de {anos[-1]}" if anos else " e cidades"), f"Os {len(festivais)} festivais de cinema em Portugal, com datas, cidades, vencedores e o que cada um mostra.", "festivais/",
        f"<h1>Festivais de cinema em Portugal</h1>\n<p>São {len(festivais)}, do Porto ao Pico: quando é cada um, onde é, o que mostra e quem ganhou em 2026.</p>\n"
        + lista(f"{ligacao_festival(f)}.<br>{e(f['desc'])}" for f in festivais) + '<p><a href="../#festivais">Ver o calendário dos festivais no CinePortugal</a></p>\n')
    for velha in pasta.glob("*.html"):
        if velha.name not in novas:
            velha.unlink()
    for nome, texto in novas.items():
        (pasta / nome).write_text(texto, encoding="utf-8")

    agenda = [x for x in eventos if x["fim"] >= hoje] + [{**f, "nome": f["name"], "fest": True} for f in festivais if f["fim"]]
    corpo = "<h1>Agenda do cinema</h1>\n<p>Festivais, ciclos, retrospetivas e prémios em Portugal, e os grandes festivais lá fora. Confirma sempre com o organizador antes de ires.</p>\n"
    for mes in sorted({x["inicio"][:7] for x in agenda}):
        corpo += f"<h2>{MESES[int(mes[5:]) - 1]} de {mes[:4]}</h2>\n" + lista(
            (f'<a href="../festivais/{slug(x["nome"])}">{e(x["nome"])}</a>' if x.get("fest") else fora(x["nome"], x["url"]))
            + f", {'durante o mês' if x.get('soMes') and x['inicio'][:7] == x['fim'][:7] else e(dias(x['inicio'], x['fim']))}.<br>{e(x['local'])}. {e(x['desc'])}"
            for x in sorted(agenda, key=lambda x: x["inicio"]) if x["inicio"].startswith(mes))
    (RAIZ / "agenda" / "index.html").write_text(simples("Agenda de cinema em Portugal: festivais, ciclos e prémios", "O que há para ver em Portugal, mês a mês: festivais de cinema, ciclos na Cinemateca e no Batalha, retrospetivas e prémios.", "agenda/",
        corpo + '<p><a href="../#eventos">Abrir a agenda com calendário no CinePortugal</a></p>\n'), encoding="utf-8")

    (RAIZ / "factos" / "index.html").write_text(simples("Factos e números do cinema português", "O filme português mais visto, o primeiro filme feito em Portugal, os prémios lá fora, quantos bilhetes se vendem e quantas salas há.", "factos/",
        "<h1>Factos e números do cinema português</h1>\n<h2>Sabias que…</h2>\n"
        + "".join(f"<h3>{e(f['t'])}</h3>\n<p>{e(f['x'])} <span class=\"meta\">Fonte: {fora(*f['f'])}</span></p>\n" for f in sabias)
        + "<h2>O cinema em números</h2>\n" + lista(f"<strong>{e(x['num'])}</strong> {e(x['label'])} <span class=\"meta\">{e(x['src'])}</span>" for x in stats)
        + "<h2>Premiados lá fora</h2>\n" + lista(f"{ano}: <strong>{e(filme)}</strong>, {e(premio)}, {e(onde)} ({e(quem)})" for ano, premio, onde, filme, quem, _ in premios)
        + '<p><a href="../#publico">Ver os gráficos no CinePortugal</a></p>\n'), encoding="utf-8")
    return len(festivais)


def gerar(noticias, excluidas):
    """As páginas de notícias que já saíram da lista ficam; as das retiradas (excluidas.txt) são apagadas."""
    PASTA.mkdir(exist_ok=True)
    for url in excluidas:
        (PASTA / f"auto-{hashlib.md5(url.encode()).hexdigest()[:10]}.html").unlink(missing_ok=True)
    for n in noticias:
        if ID.fullmatch(n.get("id", "")) and n.get("contexto") and n.get("url", "").startswith("https://") and n["url"] not in excluidas:
            (PASTA / f"{n['id']}.html").write_text(pagina(n), encoding="utf-8")
    # a lista de todas, mês a mês, para que se chegue a cada uma sem ser pelo sitemap
    todas = sorted(((re.search(r'<time datetime="([\d-]+)"', t)[1], re.search(r"<h1>(.*?)</h1>", t)[1], f.stem) for f in PASTA.glob("auto-*.html") for t in [f.read_text(encoding="utf-8")]), reverse=True)
    corpo = "<h1>Notícias do cinema português</h1>\n"
    for mes in dict.fromkeys(d[:7] for d, _, _ in todas):
        corpo += f"<h2>{MESES[int(mes[5:]) - 1].capitalize()} de {mes[:4]}</h2>\n" + lista(f'<a href="{i}">{t}</a> <span class="meta">{d[8:]}/{d[5:7]}</span>' for d, t, i in todas if d[:7] == mes)
    (PASTA / "index.html").write_text(simples("Notícias do cinema português", "As notícias do cinema, das séries e da televisão portuguesa, mês a mês, com ligação para a fonte de cada uma.", "noticias/", corpo + '<p><a href="../#cinema">Ver com fotografias no CinePortugal</a></p>\n'), encoding="utf-8")
    # endereços sem .html: a Cloudflare serve-os assim, e os com .html reencaminham
    fixas = [f"{SITE}/{p.name}/{'' if f.stem == 'index' else f.stem}" for p in (FILMES, RAIZ / "festivais", RAIZ / "agenda", RAIZ / "factos") for f in sorted(p.glob("*.html"))] + [f"{SITE}/noticias/"]
    artigos = [(f"{SITE}/noticias/{f.stem}", re.search(r'<time datetime="([\d-]+)"', f.read_text(encoding="utf-8"))) for f in sorted(PASTA.glob("auto-*.html"))]
    (RAIZ / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + f"<url><loc>{SITE}/</loc><lastmod>{datetime.date.today()}</lastmod></url>\n"  # o início muda todos os dias, com as notícias
                                      + "".join(f"<url><loc>{u}</loc></url>\n" for u in fixas)
                                      + "".join(f"<url><loc>{u}</loc>{f'<lastmod>{dia[1]}</lastmod>' if dia else ''}</url>\n" for u, dia in artigos) + "</urlset>\n", encoding="utf-8")
    (RAIZ / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8")
    # a Cloudflare e o GitHub mostram-na em qualquer endereço que não exista, por isso as ligações partem da raiz
    (RAIZ / "404.html").write_text(re.sub(r'<link rel="canonical"[^>]*>', '<meta name="robots" content="noindex">', simples("Página não encontrada", "Este endereço não existe no CinePortugal.", "",
        "<h1>Esta página não existe</h1>\n<p>O endereço pode ter uma gralha, ou a página já não está no site.</p>\n"
        '<p>Procura o que querias nas <a href="../noticias/">notícias</a>, nos <a href="../filmes/">filmes</a> ou nos <a href="../festivais/">festivais</a>, ou volta ao <a href="../">início</a>.</p>\n')).replace('"../', '"/'), encoding="utf-8")
    return len(artigos)


if __name__ == "__main__":
    teste = pagina({"id": "auto-0000000000", "url": "https://x.pt/?a=1&b=2", "title": "<b>", "source": "X", "sortDate": "2026-01-02", "contexto": "c"})
    assert "<b>" not in teste and "&lt;b&gt;" in teste and "a=1&amp;b=2" in teste and "02/01/2026" in teste
    assert aspas('"Um" e (“dois") e "três') == "“Um” e (“dois”) e “três”"
    assert chave_filme("Balas & Bolinhos") == "balas-e-bolinhos" and chave_filme("Aniki Bóbó") == "aniki-bobo"
    assert dias("2026-12-26", "2027-01-06") == "26 de dezembro de 2026 a 6 de janeiro de 2027" and dias("2027-01-05", "2027-01-29") == "5 a 29 de janeiro de 2027"
    try:
        print(gerar_filmes(*ler("FILMES_PT", "FICHAS")), "páginas de filmes")
        print(gerar_festivais(*ler("FESTIVALS", "EVENTOS", "STATS", "SABIAS", "PREMIOS"), datetime.date.today().isoformat()), "páginas de festivais")
    except (ValueError, KeyError) as erro:  # o index.html mudou de forma: ficam as páginas que já existem, e as notícias saem na mesma
        print("Páginas de filmes e festivais por atualizar:", erro)
    excluidas = RAIZ / "ferramentas" / "excluidas.txt"
    print(gerar(json.loads((RAIZ / "noticias.json").read_text(encoding="utf-8")),
                set(excluidas.read_text(encoding="utf-8").split()) if excluidas.exists() else set()), "páginas de notícias")
