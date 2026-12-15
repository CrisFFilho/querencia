// "Voltar" que volta para a tela de onde a pessoa veio, com os filtros e a rolagem de antes.
//
// - Links com data-voltar (← Pessoas, ← Voltar, Cancelar…): se a tela anterior desta aba é do
//   sistema, fazem o mesmo que o botão voltar do navegador; senão (tela aberta direto, aba nova,
//   atalho do app), seguem o href, que é a lista.
// - Ao voltar (pelo link ou pelo navegador), a tela é buscada de novo no servidor, para não mostrar
//   dados velhos (ex.: pagou alguém e voltou para a lista). Os filtros estão no endereço, então
//   voltam junto; a rolagem é guardada aqui e reposta.
(() => {
  // Sem cópia em cache: voltar sempre busca a página atualizada.
  htmx.config.historyCacheSize = 0;
  // A rolagem é reposta aqui, depois que a página chega; a do navegador pularia antes da hora.
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";

  const CHAVE_PILHA = "ctg.pilha";
  const CHAVE_ROLAGEM = "ctg.rolagem";
  const aqui = () => location.pathname + location.search;

  const ler = (chave, padrao) => {
    try {
      return JSON.parse(sessionStorage.getItem(chave)) ?? padrao;
    } catch {
      return padrao;
    }
  };
  const gravar = (chave, valor) => {
    try {
      sessionStorage.setItem(chave, JSON.stringify(valor));
    } catch {
      /* navegação privada sem espaço: o voltar cai no href */
    }
  };

  // A pilha imita as entradas do histórico desta aba (só as telas do sistema).
  let pilha = ler(CHAVE_PILHA, []);
  const salvarPilha = () => gravar(CHAVE_PILHA, pilha.slice(-50));

  function aoAbrirPagina() {
    const nav = performance.getEntriesByType?.("navigation")[0];
    const tipo = nav?.type ?? "navigate";
    let veioDoSistema = false;
    try {
      veioDoSistema = !!document.referrer && new URL(document.referrer).origin === location.origin;
    } catch {
      /* referrer inválido */
    }
    if (tipo === "reload") {
      if (pilha.at(-1) !== aqui()) pilha.push(aqui());
      reporRolagem(aqui()); // F5 continua onde estava (a rolagem do navegador está desligada)
    } else if (tipo === "back_forward") {
      aoRestaurar(aqui());
      reporRolagem(aqui());
      return;
    } else if (veioDoSistema && history.length > 1) {
      pilha.push(aqui());
    } else {
      pilha = [aqui()];
    }
    salvarPilha();
  }

  // Voltou ou avançou pelo histórico: se o endereço está mais para trás na pilha, foi "voltar".
  function aoRestaurar(url) {
    const indice = pilha.lastIndexOf(url, pilha.length - 2);
    if (indice >= 0) pilha = pilha.slice(0, indice + 1);
    else pilha.push(url);
    salvarPilha();
  }

  // Quantos passos para trás até uma tela diferente da atual (0 = não dá para voltar pelo histórico).
  function passosParaVoltar() {
    if (history.length < 2 || pilha.at(-1) !== aqui()) return 0;
    let passos = 1;
    while (passos < pilha.length && pilha.at(-1 - passos) === aqui()) passos++;
    return passos < pilha.length ? passos : 0;
  }

  function guardarRolagem(url = aqui()) {
    const rolagem = ler(CHAVE_ROLAGEM, {});
    rolagem[url] = Math.round(window.scrollY);
    const urls = Object.keys(rolagem);
    if (urls.length > 50) delete rolagem[urls[0]];
    gravar(CHAVE_ROLAGEM, rolagem);
  }

  function reporRolagem(url) {
    const y = ler(CHAVE_ROLAGEM, {})[url];
    if (y == null) return;
    // Depois da troca e das animações de entrada, para a página já ter a altura certa.
    requestAnimationFrame(() => setTimeout(() => window.scrollTo(0, y), 30));
  }

  document.addEventListener("DOMContentLoaded", aoAbrirPagina);

  // Antes de sair da tela por um link do sistema: guarda onde estava. Usa o caminho que o HTMX
  // informa: ao voltar, a barra de endereço já mostra a tela de destino quando este evento chega.
  document.addEventListener("htmx:beforeHistorySave", (e) => guardarRolagem(e.detail.path));
  window.addEventListener("pagehide", () => guardarRolagem());

  document.addEventListener("htmx:pushedIntoHistory", (e) => {
    pilha.push(e.detail.path);
    salvarPilha();
  });
  document.addEventListener("htmx:replacedInHistory", (e) => {
    pilha[pilha.length ? pilha.length - 1 : 0] = e.detail.path;
    salvarPilha();
  });
  document.addEventListener("htmx:historyRestore", (e) => {
    aoRestaurar(e.detail.path);
    reporRolagem(e.detail.path);
  });

  // Na fase de captura, antes do hx-boost do link, que senão abriria o href.
  document.addEventListener(
    "click",
    (e) => {
      const link = e.target.closest?.("a[data-voltar]");
      if (!link || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      const passos = passosParaVoltar();
      if (!passos) return; // segue o href normalmente
      e.preventDefault();
      e.stopPropagation();
      history.go(-passos);
    },
    true
  );
})();
