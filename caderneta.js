/* Da Caderneta para a página do filme e de volta: os quadrados do ecrã viram-se e juntam-se na fotografia (GSAP).
   Sem este ficheiro fica a passagem simples do index.html (entrarFilme). */
(() => {
  if (!window.gsap || !window.SplitText || !window.CustomEase) return;
  gsap.registerPlugin(CustomEase, SplitText);
  CustomEase.create("mola", "M0,0 C0.11,0 0.2,0.5 0.31,0.9 0.38,1.09 0.49,1.07 0.6,1.012 0.7,0.985 0.82,1 1,1");
  CustomEase.create("chega", "M0,0 C0.12,0.55 0.27,1.012 0.52,1.012 0.72,1.012 0.82,1 1,1"); // pouco ressalto, para os voos longos
  const $ = (s, de = document) => de.querySelector(s), $$ = (s, de = document) => [...de.querySelectorAll(s)];
  const original = { abrir: window.abrirFilme, vista: window.openView, entrar: window.entrarFilme };
  let tl = null, lugar = 0, conduz = false; // lugar: altura da página em que se tocou no quadrado; conduz: a entrada é a deste ficheiro
  const acabar = () => { tl?.progress(1); tl = null; };
  const cria = (classe, pai) => pai.appendChild(Object.assign(document.createElement("div"), { className: classe }));
  const moldura = () => $("#view-filme .ff-foto .media-frame") || $("#view-filme .ff-nome");
  // o site faz deslizar cada página ao abrir: medida a meio desse deslize, a fotografia ficava 10 px ao lado
  const assentar = s => [$("main"), $(s)].forEach(x => x.getAnimations().forEach(a => a.finish()));

  // a fotografia começa a chegar assim que o dedo, o rato ou o teclado chegam ao quadrado
  const pedidas = new Map();
  const pedir = e => {
    const u = FICHAS[e.target.closest("[data-cromo]")?.dataset.cromo]?.capa?.[0];
    if (!u || pedidas.has(u)) return;
    const i = new Image();
    i.referrerPolicy = "no-referrer";
    i.onerror = () => pedidas.delete(u);
    i.src = u;
    pedidas.set(u, i);
  };
  ["pointerover", "focusin"].forEach(t => $("#jgGrelha").addEventListener(t, pedir));

  /* ---------- a camada da animação, por cima da página ---------- */
  function novaCamada(pagina) {
    const c = cria("gt-camada", $(".masthead").parentElement), fundo = cria("gt-fundo", c);
    if (pagina) c.append(pagina);
    // o que está por cima da parede (título, barra) também continua à vista
    const topo = $$("#view-caderneta > :not(.jg-grelha)").filter(x => {
      const r = x.getBoundingClientRect();
      return r.width && r.bottom > 0 && r.top < innerHeight;
    }).map(x => {
      const r = x.getBoundingClientRect(), t = cria("gt-topo", c);
      gsap.set(t, { x: r.x, y: r.y, width: r.width });
      t.append(x.cloneNode(true));
      return t;
    });
    return { camada: c, fundo, topo };
  }
  // se a página rolar a meio, a camada acompanha-a
  function iniciar(camada, fim) {
    const y0 = scrollY, seguir = () => { camada.style.top = `${y0 - scrollY}px`; };
    addEventListener("scroll", seguir, { passive: true });
    tl = gsap.timeline({
      onComplete() {
        removeEventListener("scroll", seguir);
        camada.remove();
        fim?.();
        if (loupeEnabled) rebuildLoupeClone(); // a Lupa copiou a página a meio da animação
      }
    });
    return tl;
  }

  /* ---------- as peças: cada quadrado do ecrã tem à frente o cromo e atrás um bocado da fotografia ---------- */
  // v: k = 0 na parede e 1 na fotografia; folga = intervalo entre peças; giro em graus; dx, dy = empurrões
  function pecas(camada, escolhido, partida) {
    return $$("#jgGrelha .jg-cromo").map(b => ({ b, r: b.parentElement.getBoundingClientRect() }))
      .filter(p => p.r.bottom > 0 && p.r.top < innerHeight)
      .map(p => {
        p.eu = p.b.dataset.cromo === escolhido;
        p.el = cria("gt-peca", camada);
        p.frente = cria("gt-frente jg-grelha", p.el);
        Object.assign(p.frente.style, { width: `${p.r.width}px`, height: `${p.r.height}px`, left: `${-p.r.width / 2}px`, top: `${-p.r.height / 2}px` });
        const c = p.frente.appendChild(p.b.cloneNode(true));
        c.classList.remove("colar");
        $$("img", c).forEach(i => { i.loading = "eager"; i.decoding = "sync"; });
        p.v = { k: 0, folga: 0, giro: 0, dx: 0, dy: 0, ...partida };
        p.casa = p.r;
        return p;
      });
  }
  // dá a cada peça o seu bocado; só entram filas completas, as outras apagam-se
  function repartir(ps, foto) {
    const f = foto.getBoundingClientRect(), b = foto.clientLeft;
    const a = { x: f.x + b, y: f.y + b, width: f.width - 2 * b, height: f.height - 2 * b }; // por dentro da moldura
    const unicos = n => [...new Set(ps.map(p => Math.round(p.r[n])))].sort((m, n) => m - n);
    const xs = unicos("x"), ys = unicos("y").filter(y => ps.filter(p => Math.round(p.r.y) === y).length === xs.length);
    const L = a.width / xs.length, A = a.height / ys.length, img = $("img", foto);
    ps.forEach(p => {
      const col = xs.indexOf(Math.round(p.r.x)), lin = ys.indexOf(Math.round(p.r.y));
      p.cabe = lin >= 0;
      if (!p.cabe) return;
      const w = L + .5, h = A + .5; // meio píxel por baixo do vizinho, para não se ver a junta
      p.casa = { x: a.x + col * L, y: a.y + lin * A, width: w, height: h };
      p.fora = [(col - (xs.length - 1) / 2) * 5, (lin - (ys.length - 1) / 2) * 5];
      // quem está na ponta para onde se voa parte primeiro
      p.vez = (p.casa.y < p.r.y ? lin : ys.length - 1 - lin) / ys.length;
      p.verso = cria("gt-verso", p.el);
      Object.assign(p.verso.style, { width: `${w}px`, height: `${h}px`, left: `${-w / 2}px`, top: `${-h / 2}px` });
      if (!img) return;
      p.caixa = cria("gt-caixa", p.verso);
      const i = p.caixa.appendChild(img.cloneNode());
      i.className = "gt-bocado";
      i.decoding = "sync";
      Object.assign(i.style, { left: `${-col * L}px`, top: `${-lin * A}px`, width: `${a.width}px`, height: `${a.height}px` });
    });
    const eu = ps.find(p => p.eu).r;
    ps.forEach(p => {
      const dx = p.r.x - eu.x, dy = p.r.y - eu.y;
      p.d = Math.hypot(dx, dy);
      p.rumo = [dx / (p.d || 1), dy / (p.d || 1)];
    });
    const maior = Math.max(1, ...ps.map(p => p.d));
    ps.forEach(p => { p.onda = p.d / maior; }); // a onda sai do quadrado em que se tocou
    return img;
  }
  // só transformações, para o telemóvel não refazer a página a cada imagem
  function desenhar(ps) {
    ps.forEach(({ el, frente, verso, caixa, r, casa: c, fora = [0, 0], v }) => {
      const meio = (a, b) => a + (b - a) * v.k, l = meio(r.width, c.width), h = meio(r.height, c.height);
      const x = meio(r.x, c.x) + l / 2 + fora[0] * v.folga + v.dx, y = meio(r.y, c.y) + h / 2 + fora[1] * v.folga + v.dy;
      el.style.transform = `translate(${x}px, ${y}px) rotateY(${v.giro}deg)`;
      if (v.giro > -91) frente.style.transform = `scale(${l / r.width}, ${h / r.height})`;
      if (!verso || v.giro > -89) return;
      const sx = l / c.width, sy = h / c.height, z = Math.max(sx, sy); // a fotografia enche a peça sem se esticar
      verso.style.transform = `rotateY(180deg) scale(${sx}, ${sy})`;
      if (caixa) caixa.style.transform = `scale(${z / sx}, ${z / sy})`;
    });
  }

  /* ---------- abrir: a parede vira-se e forma a fotografia ---------- */
  function abrir(chave) {
    const { camada, fundo, topo } = novaCamada(), ps = pecas(camada, chave), eu = ps.find(p => p.eu);
    // com o rato em cima, o quadrado está levantado: parte de onde está
    eu.v.dy = new DOMMatrix(getComputedStyle(eu.b).transform).f;
    original.abrir(chave);
    assentar("#view-filme");
    const foto = moldura(), img = repartir(ps, foto), vs = ps.map(p => p.v), FIM = 1.1;
    foto.style.visibility = "hidden";
    const t = iniciar(camada);
    t.eventCallback("onUpdate", () => desenhar(ps));
    desenhar(ps);

    // a fotografia chega já revelada; se ainda vier a caminho, as peças viram-se vermelhas e ela aparece nelas quando chegar
    const revelada = () => {
      img.dataset.luz = "1";
      img.classList.remove("veu");
      img.classList.add("luz-feita");
      $$(":scope > .tinta", foto).forEach(x => x.remove());
    };
    const bocados = $$(".gt-bocado", camada);
    if (!img) camada.classList.add("gt-vermelha");
    else if (img.complete && img.naturalWidth) revelada();
    else {
      camada.classList.add("gt-vermelha");
      gsap.set(bocados, { opacity: 0 });
      img.addEventListener("load", () => {
        if (tl !== t || t.time() > FIM - .2) return; // chegou tarde: revela-se na página, como as outras do site
        revelada();
        gsap.to(bocados, { opacity: 1, duration: .2 });
      }, { once: true });
    }

    t.to(topo, { y: "-=60", autoAlpha: 0, duration: .3, ease: "power2.in" }, .1)
      .to(eu.v, { dy: 0, duration: .2 }, 0);
    ps.forEach(p => {
      const em = p.onda * .32;
      if (!p.cabe) return t.to(p.el, { autoAlpha: 0, duration: .25 }, em);
      p.el.style.zIndex = Math.round(100 - em * 100);
      t.to(p.v, { giro: -180, duration: .42, ease: "power2.inOut" }, em)
        .to(p.v, { k: 1, duration: .6, ease: "power3.inOut" }, .32 + p.vez * .16);
    });
    // os intervalos abrem com o voo e fecham-se enquanto as últimas peças ainda assentam: nada para antes de se juntar
    t.to(vs, { folga: 1, duration: .3, ease: "sine.inOut" }, .32)
      .to(vs, { folga: 0, duration: .42, ease: "sine.inOut" }, FIM - .42)
      .to(fundo, { autoAlpha: 0, duration: .34 }, .7);
    // a fotografia verdadeira já está por baixo, no mesmo píxel; as peças apagam-se e a moldura cresce à volta
    t.set(foto, { visibility: "visible" }, FIM)
      .fromTo(foto, { clipPath: `inset(${foto.clientLeft}px)` }, { clipPath: "inset(0px)", duration: .34, ease: "power2.out", clearProps: "clipPath,visibility" }, FIM)
      .to(camada, { opacity: 0, duration: .12, ease: "sine.inOut" }, FIM + .03)
      .from($$(".ff-cred", foto), { opacity: 0, duration: .4, clearProps: "opacity" }, FIM + .1);
    entrarPagina(t, FIM + .12); // só depois de as peças saírem de cima da placa
  }

  // o resto da página: a placa vermelha, as letras a cair no lugar e o bilhete a sair da impressora
  function entrarPagina(t, em) {
    const nome = $("#view-filme .ff-nome"), h1 = $("h1", nome), largura = h1.style.width;
    document.fonts.ready.then(() => { h1.style.width = largura; });
    const letras = SplitText.create(h1, { type: "lines,words,chars" });
    gsap.set(letras.lines, { whiteSpace: "nowrap" });
    if (!nome.parentElement.classList.contains("cartaz")) t.from(nome, { scaleX: 0, transformOrigin: "0 50%", duration: .5, ease: "mola", clearProps: "transform" }, em);
    t.from($$(":scope > span", nome), { autoAlpha: 0, duration: .25 }, em + .22)
      .from(letras.chars, { y: () => -h1.offsetHeight * .7 - 30, rotation: i => (i % 2 ? 1 : -1) * (6 + i * 5 % 11), autoAlpha: 0, duration: .55, ease: "mola", stagger: { amount: Math.min(.32, letras.chars.length * .035) } }, em + .14)
      .add(() => letras.revert())
      .from("#view-filme .ff-bil > .jg-vermelho", { y: -46, rotation: -4, autoAlpha: 0, transformOrigin: "0 0", duration: .5, ease: "mola", clearProps: "transform" }, em + .1)
      .fromTo("#view-filme .ff-bil > .jg-canhoto", { clipPath: "inset(0% -20% 100% -20%)", y: -18 }, { clipPath: "inset(0% -20% 0% -20%)", y: 0, duration: .45, ease: "steps(9)", clearProps: "clipPath,transform" }, em + .34)
      .from("#view-filme .ff-voltar", { x: -24, autoAlpha: 0, duration: .35, ease: "power3.out", clearProps: "transform" }, em + .2);
  }

  /* ---------- voltar: a fotografia parte-se e cada quadrado regressa ao seu lugar ---------- */
  function voltar(chave, foto, medida, novo, pagina) {
    const { camada, topo } = novaCamada(pagina), ps = pecas(camada, chave, { k: 1, giro: -180 }), eu = ps.find(p => p.eu);
    if (!eu) return camada.remove();
    const img = repartir(ps, medida), vs = ps.map(p => p.v), selo = novo && $(".jg-selo", eu.el);
    if (selo) gsap.set(selo, { autoAlpha: 0 });
    if (!(img?.complete && img.naturalWidth)) {
      camada.classList.add("gt-vermelha");
      $$(".gt-bocado", camada).forEach(i => i.remove());
    }
    // o cabeçalho e a barra das notícias não mudam: a animação fica por baixo deles
    camada.style.clipPath = `inset(${Math.max(0, $("main").getBoundingClientRect().top)}px 0 0 0)`;
    const t = iniciar(camada);
    t.eventCallback("onUpdate", () => desenhar(ps));
    // só arranca com o primeiro quadro no ecrã: a contar desde a construção das peças, começava a meio e parecia encravar
    t.paused(true); requestAnimationFrame(() => requestAnimationFrame(() => t.paused(false)));
    t.to(pagina, { autoAlpha: 0, duration: .22 }, 0)
      .from(topo, { y: "-=60", autoAlpha: 0, duration: .4, ease: "power3.out" }, .5)
      .to(vs, { folga: 1, duration: .2, ease: "sine.out" }, 0)
      .to(vs, { folga: 0, duration: .4, ease: "sine.inOut" }, .3);
    ps.forEach(p => {
      if (!p.cabe) { p.v.giro = 0; return t.from(p.el, { autoAlpha: 0, duration: .3 }, .45); }
      const voa = .1 + (1 - p.vez) * .2;
      t.to(p.v, { k: 0, duration: .66, ease: "chega" }, voa)
        .to(p.v, { giro: 0, duration: .42, ease: "power2.inOut" }, voa + .12 + p.onda * .26);
    });
    desenhar(ps);
    if (!selo) return;
    // o carimbo "visto" cai e os quadrados à volta estremecem
    t.fromTo(selo, { autoAlpha: 0, scale: 3.4, rotation: 24 }, { autoAlpha: 1, scale: 1, rotation: 7, duration: .2, ease: "power4.in" }, .98);
    ps.filter(p => !p.eu && p.d < p.r.width * 2.6).forEach(p => {
      const forca = 9 * (1 - p.d / (p.r.width * 3));
      t.to(p.v, { dx: p.rumo[0] * forca, dy: p.rumo[1] * forca, duration: .06, ease: "power2.out" }, 1.17 + p.d * .0001)
        .to(p.v, { dx: 0, dy: 0, duration: .4, ease: "mola" }, ">");
    });
  }

  /* ---------- ligação ao site ---------- */
  // se alguma coisa falhar, a página fica como se não houvesse animação
  const tentar = f => {
    try { return f(); } catch (e) {
      console.error(e);
      acabar();
      $$(".gt-camada").forEach(x => x.remove());
      if (moldura()) moldura().style.visibility = "";
    }
  };
  window.abrirFilme = (chave, de) => {
    acabar();
    if (vista !== "caderneta" || !filmePT(chave) || !de?.width || de.bottom <= 0 || de.top >= innerHeight) return original.abrir(chave, de);
    lugar = scrollY;
    conduz = true;
    tentar(() => abrir(chave));
    conduz = false;
    if (vista !== "filme") original.abrir(chave, de);
  };
  window.entrarFilme = de => {
    original.entrar(conduz ? undefined : de);
    if (!conduz) return;
    $("#view-filme").classList.remove("a-entrar");
    $("#view-filme .ff-foto .media-frame")?.getAnimations().forEach(x => x.cancel());
  };
  const vistosAgora = () => new Set($$("#jgGrelha .jg-cromo.visto").map(b => b.dataset.cromo));
  let antes = vistosAgora(); // os que já estavam vistos antes de abrir o filme
  window.openView = nome => {
    acabar();
    const veio = vista === "filme" && nome === "caderneta" ? filmeAberto : "";
    if (!veio) {
      original.vista(nome);
      if (nome === "caderneta") antes = vistosAgora();
      return;
    }
    const foto = moldura(), rf = $("#view-filme").getBoundingClientRect(), novo = vistosAgora().has(veio) && !antes.has(veio);
    // as medidas da fotografia, enquanto a página do filme ainda está aberta
    const caixa = foto.getBoundingClientRect(), borda = foto.clientLeft, img = $("img", foto);
    const medida = { getBoundingClientRect: () => caixa, clientLeft: borda, querySelector: () => img };
    // cópia da página, que se apaga por cima das peças: da fotografia ficam só a moldura e o crédito
    const pagina = Object.assign(document.createElement("div"), { className: "gt-topo gt-pagina" });
    foto.classList.add("gt-vazia");
    pagina.append(...[...$("#view-filme").children].map(x => x.cloneNode(true)));
    foto.classList.remove("gt-vazia");
    gsap.set(pagina, { x: rf.x, y: rf.y, width: rf.width });
    // o site desliza até ao quadrado; aqui volta-se logo ao sítio onde se estava
    const raiz = document.documentElement;
    raiz.style.scrollBehavior = "auto";
    original.vista(nome);
    const y = scrollY, r = (scrollTo(0, lugar), $(`#jgGrelha [data-cromo="${veio}"]`).getBoundingClientRect());
    if (r.top < 60 || r.bottom > innerHeight) scrollTo(0, y);
    raiz.style.scrollBehavior = "";
    assentar("#view-caderneta");
    $$("#jgGrelha .colar").forEach(b => b.classList.remove("colar"));
    antes = vistosAgora();
    tentar(() => voltar(veio, foto, medida, novo, pagina));
  };
})();
