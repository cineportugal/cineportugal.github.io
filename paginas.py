"""Páginas simples para os motores de pesquisa: noticias/<id>.html, filmes/<chave>.html, sitemap.xml e robots.txt.
Correr depois de noticias.json ter os textos de contexto: python3 paginas.py
Sem fotografias: as das notícias e dos filmes pertencem aos sites de origem."""
import hashlib, html, json, pathlib, re, unicodedata

RAIZ = pathlib.Path(__file__).parent
PASTA = RAIZ / "noticias"
FILMES = RAIZ / "filmes"
SITE = "https://cineportugal.pt"  # ligado na Cloudflare (wrangler.jsonc); não criar ficheiro CNAME
ID = re.compile(r"auto-[0-9a-f]{10}")
e = html.escape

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
<meta property="og:image" content="{site}/partilha.jpg">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="../favicon.ico" sizes="48x48">
<link rel="apple-touch-icon" href="../apple-touch-icon.png">
<link rel="stylesheet" href="pagina.css">
</head>
<body>
<header><a href="../">CinePortugal</a></header>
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
</body>
</html>
"""


def pagina(n):
    resumo = " ".join(n.get("resumo") or [])
    return MODELO.format(
        id=n["id"], site=SITE, endereco=f"{SITE}/noticias/{n['id']}", url=e(n["url"]), titulo=e(n["title"]),
        fonte=e(n["source"]), descricao=e((resumo or n["contexto"])[:160]), resumo=e(resumo), contexto=e(n["contexto"]),
        data=e(n["sortDate"]), dia=e("/".join(reversed(n["sortDate"].split("-")))))


# ---------- os 50 filmes da Caderneta: os dados estão no index.html ----------
def slug(texto):  # igual ao slug() do index.html
    t = unicodedata.normalize("NFD", texto.lower())
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"[\u0300-\u036f]", "", t)).strip("-")

def chave_filme(titulo):
    return slug(titulo.replace("&", "e"))

def ler_filmes():
    """(filmes, fichas) tal como estão no index.html, em FILMES_PT e FICHAS."""
    texto = (RAIZ / "index.html").read_text(encoding="utf-8")
    return tuple(json.JSONDecoder().raw_decode(texto, texto.index(marca) + len(marca))[0]
                 for marca in ("const FILMES_PT = ", "const FICHAS = "))

MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()

def dados_filme(titulo, ano, realizacao, elenco, historia, ficha, endereco):
    """O filme em JSON-LD, o formato que os motores de pesquisa leem (schema.org/Movie)."""
    nomes = lambda t: [{"@type": "Person", "name": n} for n in re.split(r", | e (?=[A-ZÀ-Ý])", t) if n[:1].isupper()]
    d = {"@context": "https://schema.org", "@type": "Movie", "name": titulo, "url": endereco, "description": historia,
         "director": nomes(realizacao), "actor": nomes(elenco)}
    dia = re.fullmatch(r"(\d+) de (\w+) de (\d{4})", ficha.get("estreia", ""))
    d["datePublished"] = f"{dia[3]}-{MESES.index(dia[2]) + 1:02d}-{int(dia[1]):02d}" if dia else str(ano)
    if ficha.get("min"):
        d["duration"] = f"PT{ficha['min']}M"
    return json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")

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
<meta property="og:image" content="{site}/partilha.jpg">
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
            + f"""<script type="application/ld+json">{dados_filme(titulo, ano, realizacao, elenco, historia, ficha, endereco)}</script>
</head>
<body>
<header><a href="../">CinePortugal</a></header>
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
            + "".join(f'<p><a href="{chave_filme(f[0])}.html">{e(f[0])} ({f[1]})</a></p>\n' for f in vizinhos)
            + """<p><a href="./">Os 50 filmes da Caderneta</a></p>
</main>
</body>
</html>
""")

def gerar_filmes(filmes, fichas):
    FILMES.mkdir(exist_ok=True)
    for n, f in enumerate(filmes):
        (FILMES / f"{chave_filme(f[0])}.html").write_text(pagina_filme(n, filmes, fichas), encoding="utf-8")
    (FILMES / "index.html").write_text(
        CABECA.format(titulo="50 filmes portugueses, de 1933 a 2024 — CinePortugal", endereco=f"{SITE}/filmes/", site=SITE,
                      descricao="Cinquenta filmes portugueses para descobrir, com a história, o elenco e a realização de cada um.")
        + """</head>
<body>
<header><a href="../">CinePortugal</a></header>
<main>
<h1>50 filmes portugueses</h1>
<p>São os filmes da Caderneta do CinePortugal: <a href="../#caderneta">abre-a e marca os que já viste</a>.</p>
"""
        + "".join(f'<p><a href="{chave_filme(f[0])}.html">{e(f[0])}</a> ({f[1]}), de {e(f[2])}</p>\n' for f in filmes)
        + "</main>\n</body>\n</html>\n", encoding="utf-8")
    return len(filmes)


def gerar(noticias, excluidas):
    """As páginas de notícias que já saíram da lista ficam; as das retiradas (excluidas.txt) são apagadas."""
    PASTA.mkdir(exist_ok=True)
    for url in excluidas:
        (PASTA / f"auto-{hashlib.md5(url.encode()).hexdigest()[:10]}.html").unlink(missing_ok=True)
    for n in noticias:
        if ID.fullmatch(n.get("id", "")) and n.get("contexto") and n.get("url", "").startswith("https://") and n["url"] not in excluidas:
            (PASTA / f"{n['id']}.html").write_text(pagina(n), encoding="utf-8")
    # endereços sem .html: a Cloudflare serve-os assim, e os com .html reencaminham
    filmes = [f"{SITE}/filmes/{'' if f.stem == 'index' else f.stem}" for f in sorted(FILMES.glob("*.html"))]
    enderecos = [f"{SITE}/"] + filmes + [f"{SITE}/noticias/{f.stem}" for f in sorted(PASTA.glob("auto-*.html"))]
    (RAIZ / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + "".join(f"<url><loc>{u}</loc></url>\n" for u in enderecos) + "</urlset>\n", encoding="utf-8")
    (RAIZ / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8")
    return len(enderecos) - 1 - len(filmes)


if __name__ == "__main__":
    teste = pagina({"id": "auto-0000000000", "url": "https://x.pt/?a=1&b=2", "title": "<b>", "source": "X", "sortDate": "2026-01-02", "contexto": "c"})
    assert "<b>" not in teste and "&lt;b&gt;" in teste and "a=1&amp;b=2" in teste and "02/01/2026" in teste
    assert chave_filme("Balas & Bolinhos") == "balas-e-bolinhos" and chave_filme("Aniki Bóbó") == "aniki-bobo"
    try:
        print(gerar_filmes(*ler_filmes()), "páginas de filmes")
    except ValueError as erro:  # o index.html mudou de forma: ficam as páginas que já existem, e as notícias saem na mesma
        print("Páginas de filmes por atualizar:", erro)
    excluidas = RAIZ / "excluidas.txt"
    print(gerar(json.loads((RAIZ / "noticias.json").read_text(encoding="utf-8")),
                set(excluidas.read_text(encoding="utf-8").split()) if excluidas.exists() else set()), "páginas de notícias")
