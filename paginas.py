"""Páginas simples para os motores de pesquisa: noticias/<id>.html, sitemap.xml e robots.txt.
Correr depois de noticias.json ter os textos de contexto: python3 paginas.py
Sem fotografias: as das notícias pertencem aos sites de origem."""
import hashlib, html, json, pathlib, re

RAIZ = pathlib.Path(__file__).parent
PASTA = RAIZ / "noticias"
CNAME = RAIZ / "CNAME"  # existe quando o site tiver domínio próprio
SITE = "https://" + (CNAME.read_text().strip() if CNAME.exists() else "cineportugal.github.io")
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
<meta property="og:image" content="{site}/partilha.png">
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
<p class="meta">Texto escrito com inteligência artificial. Pode conter erros: confirme sempre nas fontes.</p>
<p><a href="../#artigo/{id}">Abrir no CinePortugal</a></p>
</main>
</body>
</html>
"""


def pagina(n):
    resumo = " ".join(n.get("resumo") or [])
    return MODELO.format(
        id=n["id"], site=SITE, endereco=f"{SITE}/noticias/{n['id']}.html", url=e(n["url"]), titulo=e(n["title"]),
        fonte=e(n["source"]), descricao=e((resumo or n["contexto"])[:160]), resumo=e(resumo), contexto=e(n["contexto"]),
        data=e(n["sortDate"]), dia=e("/".join(reversed(n["sortDate"].split("-")))))


def gerar(noticias, excluidas):
    """As páginas de notícias que já saíram da lista ficam; as das retiradas (excluidas.txt) são apagadas."""
    PASTA.mkdir(exist_ok=True)
    for url in excluidas:
        (PASTA / f"auto-{hashlib.md5(url.encode()).hexdigest()[:10]}.html").unlink(missing_ok=True)
    for n in noticias:
        if ID.fullmatch(n.get("id", "")) and n.get("contexto") and n.get("url", "").startswith("https://") and n["url"] not in excluidas:
            (PASTA / f"{n['id']}.html").write_text(pagina(n), encoding="utf-8")
    enderecos = [f"{SITE}/"] + [f"{SITE}/noticias/{f.name}" for f in sorted(PASTA.glob("auto-*.html"))]
    (RAIZ / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + "".join(f"<url><loc>{u}</loc></url>\n" for u in enderecos) + "</urlset>\n", encoding="utf-8")
    (RAIZ / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8")
    return len(enderecos) - 1


if __name__ == "__main__":
    teste = pagina({"id": "auto-0000000000", "url": "https://x.pt/?a=1&b=2", "title": "<b>", "source": "X", "sortDate": "2026-01-02", "contexto": "c"})
    assert "<b>" not in teste and "&lt;b&gt;" in teste and "a=1&amp;b=2" in teste and "02/01/2026" in teste
    excluidas = RAIZ / "excluidas.txt"
    print(gerar(json.loads((RAIZ / "noticias.json").read_text(encoding="utf-8")),
                set(excluidas.read_text(encoding="utf-8").split()) if excluidas.exists() else set()), "páginas de notícias")
