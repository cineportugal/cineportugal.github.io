# CinePortugal

O site está em https://cineportugal.pt, publicado pela Cloudflare (`wrangler.jsonc`), e também no GitHub Pages. Cada alteração no ramo `main` é publicada.

## Onde está cada coisa

| O quê | Onde |
| --- | --- |
| A página principal (textos, aspeto e funcionamento) | `index.html` |
| Jogo e Caderneta | `jogar.html`, `caderneta.html`, `caderneta.js` |
| Notícias e filmes recolhidos todos os dias | `noticias.json`, `filmes.json` |
| Páginas para os motores de pesquisa (criadas automaticamente, não editar à mão) | `noticias/`, `filmes/`, `festivais/`, `agenda/`, `factos/`, `sitemap.xml`, `robots.txt` |
| Fotografias, letras e animações | `fotos/`, `fontes/`, `gsap/` |
| Ícones e imagens de partilha | `favicon.ico`, `apple-touch-icon.png`, `icone.svg`, `partilha*.jpg` |
| Fotografias de quem faz o site | `foto-<nome>.jpg`, na raiz |
| Ferramentas, que não são publicadas | `ferramentas/` |

As notícias retiradas ficam em `ferramentas/excluidas.txt`, um endereço por linha.

## Ferramentas

A partir da raiz do repositório:

    python3 ferramentas/atualizar.py   # recolhe notícias e filmes
    python3 ferramentas/paginas.py     # cria as páginas para os motores de pesquisa
