// Campos de formulário mais bonitos:
// - datas ganham um calendário em português (flatpickr); no celular fica o calendário do próprio aparelho;
// - selects ganham lista bonita, busca (quando há muitas opções) e escolha múltipla em chips (Tom Select).
// Funciona também no que o HTMX traz depois (htmx.onLoad). Para manter um select nativo: data-nativo.
(() => {
  const BUSCA_A_PARTIR_DE = 8; // com menos opções que isso, o select não mostra campo de busca

  if (window.flatpickr?.l10ns?.pt) flatpickr.localize(flatpickr.l10ns.pt);

  function datas(raiz) {
    if (typeof flatpickr !== "function") return;
    raiz.querySelectorAll?.('input[type="date"]:not(.flatpickr-mobile):not([data-nativo])').forEach(
      (input) => {
        if (input._flatpickr) return;
        flatpickr(input, {
          dateFormat: "Y-m-d", // o que vai para o servidor
          altInput: true,
          altFormat: "d/m/Y", // o que a pessoa vê e digita
          altInputClass: `${input.className} campo-data`,
          allowInput: true,
          onReady: (_, __, fp) => {
            fp.altInput.placeholder = "dd/mm/aaaa";
            fp.altInput.autocomplete = "off";
          },
        });
      }
    );
  }

  function selects(raiz) {
    if (typeof TomSelect !== "function") return;
    raiz.querySelectorAll?.("select.campo:not([data-nativo])").forEach((select) => {
      if (select.tomselect) return;
      const multiplo = select.multiple;
      const opcoes = {
        allowEmptyOption: !multiplo,
        maxOptions: null,
        refreshThrottle: 0, // filtra na hora (o padrão espera 300 ms; Enter rápido pegava a opção errada)
        sortField: [{ field: "$order" }, { field: "$score" }], // resultados na ordem da lista (alfabética)
        dropdownParent: "body", // não é cortado por cartões com overflow escondido
        placeholder: select.dataset.placeholder,
        plugins: multiplo ? ["remove_button"] : [],
        render: {
          no_results: () => '<div class="no-results">Nada encontrado 🤷</div>',
        },
      };
      if (multiplo) {
        // Depois de escolher, limpa a busca para já poder digitar a próxima.
        opcoes.onItemAdd = function () {
          this.setTextboxValue("");
          this.refreshOptions();
        };
      }
      if (!multiplo && select.options.length < BUSCA_A_PARTIR_DE) opcoes.controlInput = null;
      new TomSelect(select, opcoes);
    });
  }

  function montar(raiz) {
    datas(raiz);
    selects(raiz);
  }

  htmx.onLoad(montar);

  // O HTMX guarda uma cópia da página para o botão voltar logo depois deste evento. A cópia precisa
  // ter os campos originais (senão, ao voltar, os componentes nasceriam de novo por cima deles mesmos).
  // Então: desmonta, deixa o HTMX copiar e monta de novo, porque às vezes a página continua aberta
  // (ex.: filtros com hx-push-url, que só trocam a lista de resultados).
  // O destroy() do Tom Select devolve as opções como estavam quando a página carregou, então o valor
  // escolhido é guardado antes e reposto depois. Ele também vira atributo (selected / value), porque a
  // cópia do HTMX é feita do HTML e só enxerga atributos: assim, ao voltar, cada campo mostra o que tinha.
  document.addEventListener("htmx:beforeHistorySave", () => {
    document.querySelectorAll("select.tomselected").forEach((select) => {
      const valores = [...select.selectedOptions].map((o) => o.value);
      select.tomselect?.destroy();
      for (const opcao of select.options) {
        opcao.selected = valores.includes(opcao.value);
        opcao.defaultSelected = opcao.selected;
      }
    });
    document.querySelectorAll(".flatpickr-input").forEach((input) => {
      input._flatpickr?.destroy();
      input.defaultValue = input.value;
    });
    queueMicrotask(() => montar(document.body));
  });
})();
