// Escalação: arrastar dançarinos entre o banco e o tablado, em cada momento da música.
// Cada mudança é salva na hora. Trocar de momento não recarrega a página: as fichas deslizam.
(() => {
  const LIMIAR = 5; // px que o ponteiro precisa andar para virar arrasto (e não clique)
  const PASSO_Y = 5; // com encaixe, a profundidade anda de 5 em 5% (linhas retas)
  const TEMPO_TOCAR = 1600; // ms em cada momento no "▶ Tocar"

  let arrasto = null;
  let fila = Promise.resolve();
  let dados = null; // { atual, momentos: [{ id, descricao, posicoes: { idPessoa: [x, y] } }] }
  let tocando = null;
  let fimAnimacao = null;

  const tela = () => document.querySelector("[data-escalacao]");
  const tablado = () => document.querySelector("[data-tablado]");
  const banco = () => document.querySelector("[data-banco-lista]");
  const momentoAtual = () => dados?.momentos.find((m) => m.id === dados.atual);
  const urlDoMomento = (modelo) => modelo.replace("/0/", `/${dados.atual}/`);

  const encaixar = () =>
    document.querySelector("[data-encaixar]")?.getAttribute("aria-pressed") === "true";

  function dentro(el, x, y) {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
  }

  // ── Salvar ──
  function status(texto) {
    const el = document.querySelector("[data-status]");
    if (el) el.textContent = texto;
  }

  function salvar(modelo, campos) {
    const url = urlDoMomento(modelo);
    const token = document.querySelector("[name=csrfmiddlewaretoken]")?.value || "";
    status("💾 Salvando…");
    fila = fila
      .then(() =>
        fetch(url, {
          method: "POST",
          headers: { "X-CSRFToken": token },
          body: new URLSearchParams(campos),
        })
      )
      .then((r) => {
        if (!r.ok) throw new Error(r.status);
        status("✅ Tudo salvo");
      })
      .catch(() => {
        status("⚠️ Não salvou");
        mostrarAviso("Não consegui salvar a posição. Recarregue a página e tente de novo.", "erro");
      });
  }

  // ── Placar, filtro e banco ──
  function atualizar() {
    const t = tablado();
    const b = banco();
    if (!t || !b) return;
    const peoes = t.querySelectorAll('[data-ficha][data-sexo="M"]').length;
    const prendas = t.querySelectorAll('[data-ficha][data-sexo="F"]').length;
    const valores = { M: peoes, F: prendas, pares: Math.min(peoes, prendas), banco: b.children.length };
    document.querySelectorAll("[data-placar]").forEach((el) => {
      el.textContent = valores[el.dataset.placar];
    });

    const filtro = document.querySelector("[data-filtro-banco]:checked")?.value || "";
    b.querySelectorAll("[data-ficha]").forEach((f) => {
      const mostra = !filtro || f.dataset.invernadas.split(" ").includes(filtro);
      f.classList.toggle("hidden", !mostra);
    });
    document.querySelector("[data-banco-vazio]")?.classList.toggle("hidden", b.children.length > 0);
  }

  function voltarAoBanco(ficha) {
    const b = banco();
    ficha.style.left = "";
    ficha.style.top = "";
    const nome = ficha.dataset.nome;
    const depois = [...b.children].find((f) => f.dataset.nome.localeCompare(nome, "pt-BR") > 0);
    b.insertBefore(ficha, depois || null);
  }

  function pular(ficha) {
    ficha.classList.remove("pop");
    void ficha.offsetWidth; // reinicia a animação
    ficha.classList.add("pop");
  }

  // ── Momentos ──
  function irPara(id, animar = true) {
    const momento = dados.momentos.find((m) => m.id === id);
    const t = tablado();
    if (!momento || !t) return;
    dados.atual = id;

    if (animar) {
      t.classList.add("animando");
      clearTimeout(fimAnimacao);
      fimAnimacao = setTimeout(() => t.classList.remove("animando"), 750);
    }
    document.querySelectorAll("[data-escalacao] [data-ficha]").forEach((f) => {
      const pos = momento.posicoes[f.dataset.pessoa];
      const noTablado = f.parentElement === t;
      if (pos) {
        f.style.left = `${pos[0]}%`;
        f.style.top = `${pos[1]}%`;
        if (!noTablado) {
          t.appendChild(f);
          pular(f);
        }
      } else if (noTablado) {
        voltarAoBanco(f);
      }
    });

    document.querySelectorAll("[data-ir-momento]").forEach((aba) => {
      aba.setAttribute("aria-selected", String(Number(aba.dataset.irMomento) === id));
    });
    document.querySelectorAll("[data-modelo-href]").forEach((el) => {
      el.href = urlDoMomento(el.dataset.modeloHref);
    });
    document.querySelectorAll("[data-modelo-action]").forEach((el) => {
      el.action = urlDoMomento(el.dataset.modeloAction);
    });
    document.querySelectorAll("[data-modelo-valor]").forEach((el) => {
      el.value = id;
    });
    const url = new URL(location.href);
    url.searchParams.set("momento", id);
    history.replaceState(history.state, "", url);
    atualizar();
  }

  function passo(direcao) {
    const lista = dados.momentos;
    const i = lista.findIndex((m) => m.id === dados.atual);
    const proximo = lista[i + direcao];
    if (proximo) irPara(proximo.id);
    return Boolean(proximo);
  }

  function pararDeTocar() {
    clearInterval(tocando);
    tocando = null;
    const botao = document.querySelector("[data-tocar]");
    if (botao) botao.textContent = "▶ Tocar";
  }

  function tocar() {
    if (tocando) return pararDeTocar();
    irPara(dados.momentos[0].id);
    document.querySelector("[data-tocar]").textContent = "⏸ Parar";
    tocando = setInterval(() => {
      if (!tela() || !passo(1)) pararDeTocar();
    }, TEMPO_TOCAR);
  }

  // ── Onde a ficha vai cair ──
  function ponto(e, metade) {
    const t = tablado();
    if (!dentro(t, e.clientX, e.clientY)) return null;
    const r = t.getBoundingClientRect();
    const borda = parseFloat(getComputedStyle(t).borderLeftWidth) || 0;
    const largura = r.width - 2 * borda;
    const altura = r.height - 2 * borda;
    let x = ((e.clientX - r.left - borda) / largura) * 100;
    let y = ((e.clientY - r.top - borda) / altura) * 100;

    if (encaixar() && !e.altKey) {
      const colunas = t.dataset.colunas.split(" ").map(Number);
      x = colunas.reduce((a, c) => (Math.abs(c - x) < Math.abs(a - x) ? c : a));
      y = Math.round(y / PASSO_Y) * PASSO_Y;
    }
    // Mantém a bolinha inteira dentro do tablado.
    const mx = ((metade + 2) / largura) * 100;
    const my = ((metade + 2) / altura) * 100;
    x = Math.min(100 - mx, Math.max(mx, x));
    y = Math.min(100 - my, Math.max(my, y));
    return { x: x.toFixed(2), y: y.toFixed(2) };
  }

  // ── Arrasto ──
  function comecar() {
    const { ficha } = arrasto;
    const t = tablado();
    const fantasma = ficha.cloneNode(true);
    fantasma.removeAttribute("data-ficha");
    fantasma.classList.remove("pop", "hidden");
    fantasma.classList.add("ficha-voando");
    fantasma.style.left = "";
    fantasma.style.top = "";
    // O fantasma tem o tamanho das fichas do tablado, para já mostrar como vai ficar.
    const tamanho =
      t.querySelector("[data-ficha]")?.offsetWidth ||
      Math.max(28, Math.min(62, t.clientWidth * 0.043));
    fantasma.style.setProperty("--ficha", `${tamanho}px`);
    document.body.appendChild(fantasma);
    Object.assign(arrasto, { fantasma, metade: tamanho / 2, ativo: true });
    ficha.classList.add("arrastando");
    document.body.style.cursor = "grabbing";
  }

  function mover(e) {
    const { fantasma, metade } = arrasto;
    fantasma.style.transform = `translate(${e.clientX - metade}px, ${e.clientY - metade}px)`;
    const t = tablado();
    const alvo = ponto(e, metade);
    t.classList.toggle("alvo", Boolean(alvo));
    document.querySelector("[data-banco]")?.classList.toggle("alvo", !alvo && arrasto.doTablado);
    const mira = t.querySelector("[data-mira]");
    mira.classList.toggle("hidden", !alvo);
    if (alvo) {
      mira.style.left = `${alvo.x}%`;
      mira.style.top = `${alvo.y}%`;
    }
  }

  function limparArrasto() {
    arrasto.fantasma?.remove();
    arrasto.ficha.classList.remove("arrastando");
    tablado()?.classList.remove("alvo");
    tablado()?.querySelector("[data-mira]")?.classList.add("hidden");
    document.querySelector("[data-banco]")?.classList.remove("alvo");
    document.body.style.cursor = "";
  }

  function soltar(e) {
    const { ficha, doTablado, metade } = arrasto;
    const t = tablado();
    const alvo = ponto(e, metade);
    const { posicionarUrl, removerUrl } = tela().dataset;
    const pessoa = ficha.dataset.pessoa;
    limparArrasto();

    if (alvo) {
      ficha.style.left = `${alvo.x}%`;
      ficha.style.top = `${alvo.y}%`;
      t.appendChild(ficha); // a última movida fica por cima
      pular(ficha);
      momentoAtual().posicoes[pessoa] = [Number(alvo.x), Number(alvo.y)];
      salvar(posicionarUrl, { pessoa, ...alvo });
    } else if (doTablado) {
      voltarAoBanco(ficha);
      pular(ficha);
      delete momentoAtual().posicoes[pessoa];
      salvar(removerUrl, { pessoa });
    }
    atualizar();
  }

  document.addEventListener("pointerdown", (e) => {
    const ficha = e.target.closest?.("[data-ficha]");
    if (!ficha || !ficha.closest("[data-escalacao]") || e.button > 0) return;
    e.preventDefault();
    pararDeTocar();
    tablado()?.classList.remove("animando");
    arrasto = {
      ficha,
      x0: e.clientX,
      y0: e.clientY,
      ativo: false,
      doTablado: Boolean(ficha.closest("[data-tablado]")),
    };
  });

  document.addEventListener("pointermove", (e) => {
    if (!arrasto) return;
    if (!arrasto.ativo) {
      if (Math.hypot(e.clientX - arrasto.x0, e.clientY - arrasto.y0) < LIMIAR) return;
      comecar();
    }
    mover(e);
  });

  document.addEventListener("pointerup", (e) => {
    if (!arrasto) return;
    if (arrasto.ativo) soltar(e);
    arrasto = null;
  });

  function cancelar() {
    if (!arrasto) return;
    if (arrasto.ativo) limparArrasto();
    arrasto = null;
  }
  document.addEventListener("pointercancel", cancelar);
  window.addEventListener("blur", cancelar);

  // Dois cliques numa ficha do tablado: volta para o banco.
  document.addEventListener("dblclick", (e) => {
    const ficha = e.target.closest?.("[data-tablado] [data-ficha]");
    if (!ficha) return;
    voltarAoBanco(ficha);
    pular(ficha);
    delete momentoAtual().posicoes[ficha.dataset.pessoa];
    salvar(tela().dataset.removerUrl, { pessoa: ficha.dataset.pessoa });
    atualizar();
  });

  document.addEventListener("change", (e) => {
    if (e.target.matches?.("[data-filtro-banco]")) atualizar();
  });

  document.addEventListener("click", (e) => {
    const alvo = (seletor) => e.target.closest?.(seletor);
    if (alvo("[data-ir-momento]")) {
      pararDeTocar();
      irPara(Number(alvo("[data-ir-momento]").dataset.irMomento));
    } else if (alvo("[data-tocar]")) {
      tocar();
    } else if (alvo("[data-encaixar]")) {
      const botao = alvo("[data-encaixar]");
      const liga = botao.getAttribute("aria-pressed") !== "true";
      botao.setAttribute("aria-pressed", String(liga));
      localStorage.setItem("ctg.encaixar", liga ? "1" : "0");
    } else if (alvo("[data-guias]")) {
      const botao = alvo("[data-guias]");
      const escondeu = tablado()?.classList.toggle("sem-guias");
      botao.setAttribute("aria-pressed", String(!escondeu));
    } else if (alvo("[data-tela-cheia]")) {
      if (document.fullscreenElement) document.exitFullscreen();
      else tela()?.requestFullscreen?.();
    }
  });

  // ← e → trocam de momento (fora de campos de texto).
  document.addEventListener("keydown", (e) => {
    if (!dados || !tela() || e.target.closest?.("input, textarea, select")) return;
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      pararDeTocar();
      if (passo(e.key === "ArrowRight" ? 1 : -1)) e.preventDefault();
    }
  });

  htmx.onLoad((raiz) => {
    const script = raiz.querySelector?.("#dados-escalacao");
    if (!script) return;
    pararDeTocar();
    dados = JSON.parse(script.textContent);
    const botao = document.querySelector("[data-encaixar]");
    if (botao) botao.setAttribute("aria-pressed", String(localStorage.getItem("ctg.encaixar") !== "0"));
    irPara(dados.atual, false);
  });
})();
