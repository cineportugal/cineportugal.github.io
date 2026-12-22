import json, hashlib, urllib.request, urllib.parse, datetime as dt, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

def ler(xml, agora):
    for i in ET.fromstring(xml).iter("item"):
        fonte = i.findtext("source", "Google Notícias")
        titulo = i.findtext("title", "").removesuffix(" - " + fonte)
        data = parsedate_to_datetime(i.findtext("pubDate"))
        url = i.findtext("link", "")
        if agora - data < dt.timedelta(days=14):
            yield {"id": "auto-" + hashlib.md5(titulo.encode()).hexdigest()[:10], "title": titulo,
                   "source": fonte, "url": url, "sortDate": data.date().isoformat()}

if __name__ == "__main__":
    agora = dt.datetime.now(dt.timezone.utc)
    q = urllib.parse.quote('"cinema português" OR "filme português" when:14d')
    req = urllib.request.Request(f"https://news.google.com/rss/search?q={q}&hl=pt-PT&gl=PT&ceid=PT:pt-150",
                                 headers={"User-Agent": "Mozilla/5.0"})
    novas = list(ler(urllib.request.urlopen(req, timeout=30).read(), agora))
    if novas:  # se a recolha vier vazia, mantém a anterior
        unicas = {n["title"]: n for n in novas}.values()
        lista = sorted(unicas, key=lambda n: n["sortDate"], reverse=True)[:20]
        json.dump(lista, open("noticias.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
