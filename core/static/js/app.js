// Comportamentos da interface: avisos, confete, contadores e menu do celular.

htmx.config.globalViewTransitions = true;

const semMovimento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function sumirDepois(toast, ms = 4000) {
  setTimeout(() => {
    toast.classList.add("saindo");
    toast.addEventListener("animationend", () => toast.remove(), { once: true });
  }, ms);
}

function mostrarAviso(texto, tipo = "sucesso") {
  const area = document.getElementById("avisos");
  if (!area) return;
  const toast = document.createElement("div");
  toast.className = `toast ${tipo === "erro" ? "toast-erro" : "toast-sucesso"}`;
  toast.textContent = texto;
  area.appendChild(toast);
  sumirDepois(toast);
}

function soltarConfete() {
  if (semMovimento || typeof confetti !== "function") return;
  const cores = ["#10b981", "#facc15", "#f43f5e", "#38bdf8", "#a78bfa"];
  confetti({ particleCount: 90, spread: 75, origin: { y: 0.7 }, colors: cores });
  setTimeout(() => confetti({ particleCount: 50, angle: 60, spread: 60, origin: { x: 0 }, colors: cores }), 180);
  setTimeout(() => confetti({ particleCount: 50, angle: 120, spread: 60, origin: { x: 1 }, colors: cores }), 300);
}

// Números que "contam" até o valor final: <span data-contar="42">42</span>
function animarContadores(raiz) {
  raiz.querySelectorAll("[data-contar]").forEach((el) => {
    const alvo = Number(el.dataset.contar);
    if (!Number.isFinite(alvo) || semMovimento) return;
    const prefixo = el.dataset.prefixo || "";
    const moeda = el.dataset.moeda === "1";
    const formatar = (n) =>
      moeda
        ? n.toLocaleString("pt-BR", { style: "currency", currency: "BRL" })
        : prefixo + Math.round(n).toLocaleString("pt-BR");
    const duracao = 900;
    const inicio = performance.now();
    const passo = (agora) => {
      const t = Math.min(1, (agora - inicio) / duracao);
      const suave = 1 - Math.pow(1 - t, 3);
      el.textContent = formatar(alvo * suave);
      if (t < 1) requestAnimationFrame(passo);
    };
    requestAnimationFrame(passo);
  });
}

// Mostra um bloco só quando um campo tem certo valor: data-mostrar-quando="tipo=INTERNA"
function atualizarCondicionais() {
  document.querySelectorAll("[data-mostrar-quando]").forEach((el) => {
    const [nome, valor] = el.dataset.mostrarQuando.split("=");
    const marcado = document.querySelector(`[name="${nome}"]:checked`);
    el.classList.toggle("hidden", !marcado || marcado.value !== valor);
  });
}
document.addEventListener("change", (e) => {
  if (e.target.matches?.("input[type=radio]")) atualizarCondicionais();
});

htmx.onLoad((raiz) => {
  atualizarCondicionais();
  animarContadores(raiz);
  raiz.querySelectorAll?.("#avisos .toast").forEach((t) => sumirDepois(t));
  if (raiz.querySelector?.("[data-confete]")) soltarConfete();
  // Faixa de meses (Mensalidades): no celular ela rola de lado; centraliza o mês aberto.
  const mes = raiz.querySelector?.("[data-mes-escolhido]");
  const faixa = mes?.closest("[data-meses]");
  if (faixa) faixa.scrollLeft = mes.offsetLeft - (faixa.clientWidth - mes.clientWidth) / 2;
});

document.body.addEventListener("toast", (e) => mostrarAviso(e.detail.texto, e.detail.tipo));
document.body.addEventListener("confete", soltarConfete);

// Menu do celular
document.addEventListener("click", (e) => {
  const gaveta = document.querySelector("[data-menu-gaveta]");
  if (!gaveta) return;
  if (e.target.closest("[data-abrir-menu]")) gaveta.classList.remove("hidden");
  else if (e.target.closest("[data-fechar-menu]")) gaveta.classList.add("hidden");
});

// Copiar um texto pronto: <button data-copiar="#id-do-campo">. No celular, pelo IP da rede, o
// navegador não libera a área de transferência moderna; aí vai pelo jeito antigo (selecionar e copiar).
document.addEventListener("click", async (e) => {
  const botao = e.target.closest?.("[data-copiar]");
  if (!botao) return;
  const campo = document.querySelector(botao.dataset.copiar);
  if (!campo) return;
  try {
    await navigator.clipboard.writeText(campo.value);
  } catch {
    campo.select();
    document.execCommand("copy");
  }
  mostrarAviso("Copiado! É só colar no grupo 📋");
});

// App no celular: o service worker só mostra a página de "sem conexão" quando a rede cai.
// O navegador só aceita service worker em endereço seguro (https ou localhost); pelo IP da rede
// ele não registra, e tudo continua funcionando normalmente.
if ("serviceWorker" in navigator && window.isSecureContext) {
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
}

// Tema: automático (segue o sistema) → escuro → claro. O <head> já aplica antes de desenhar;
// aqui fica o botão, a cor da barra do celular e a troca quando o sistema muda.
const TEMAS = {
  "": { nome: "automático", icone: "🌗", proximo: "escuro" },
  escuro: { nome: "escuro", icone: "🌙", proximo: "claro" },
  claro: { nome: "claro", icone: "☀️", proximo: "" },
};
const sistemaEscuro = window.matchMedia("(prefers-color-scheme: dark)");

function aplicarTema() {
  const escolhido = localStorage.getItem("ctg.tema") || "";
  const tema = TEMAS[escolhido] ? escolhido : "";
  const escuro = tema === "escuro" || (tema === "" && sistemaEscuro.matches);
  document.documentElement.classList.toggle("dark", escuro);
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", escuro ? "#1f1b18" : "#10b981");
  document.querySelectorAll("[data-tema]").forEach((botao) => {
    botao.querySelector("[data-tema-nome]").textContent = TEMAS[tema].nome;
    botao.querySelector("[data-tema-icone]").textContent = TEMAS[tema].icone;
  });
}

document.addEventListener("click", (e) => {
  if (!e.target.closest?.("[data-tema]")) return;
  const atual = localStorage.getItem("ctg.tema") || "";
  const proximo = (TEMAS[atual] || TEMAS[""]).proximo;
  if (proximo) localStorage.setItem("ctg.tema", proximo);
  else localStorage.removeItem("ctg.tema");
  aplicarTema();
  mostrarAviso(`Tema ${TEMAS[proximo].nome} ${TEMAS[proximo].icone}`);
});
sistemaEscuro.addEventListener("change", aplicarTema);
htmx.onLoad(aplicarTema);
