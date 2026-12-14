from django import forms
from django.utils import timezone

from .choices import FormaPagamento


class EstiloFormMixin:
    """Aplica o visual do sistema a todos os campos do formulário.

    Um formulário pode definir `secoes = [("Título", ["campo1", "campo2"]), ...]`
    para ser desenhado em blocos; sem isso, sai num bloco só.
    """

    secoes = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxSelectMultiple | forms.RadioSelect):
                # O input fica escondido; o "chip" ao lado mostra se está marcado.
                widget.attrs["class"] = "peer sr-only"
                continue
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "campo-check")
                continue
            if isinstance(widget, forms.DateInput):
                widget.input_type = "date"
                widget.format = "%Y-%m-%d"
            if isinstance(widget, forms.TimeInput):
                widget.input_type = "time"
                widget.format = "%H:%M"
            if isinstance(widget, forms.Textarea):
                widget.attrs["rows"] = 3
            if isinstance(widget, forms.FileInput):
                widget.attrs.setdefault(
                    "class",
                    "block w-full text-sm font-semibold text-stone-500 file:mr-3 "
                    "file:cursor-pointer file:rounded-xl file:border-0 file:bg-emerald-100 "
                    "file:px-4 file:py-2 "
                    "file:font-bold file:text-emerald-700 hover:file:bg-emerald-200",
                )
                continue
            widget.attrs.setdefault("class", "campo")

    def blocos(self):
        if not self.secoes:
            return [("", [self[nome] for nome in self.fields])]
        return [(titulo, [self[nome] for nome in nomes]) for titulo, nomes in self.secoes]


class EstiloForm(EstiloFormMixin, forms.Form):
    pass


class EstiloModelForm(EstiloFormMixin, forms.ModelForm):
    pass


class PagamentoForm(EstiloForm):
    """Dar baixa num pagamento (mensalidade ou parcela)."""

    forma_pagamento = forms.ChoiceField(
        label="Forma",
        choices=[("", "Forma de pagamento")] + FormaPagamento.choices,
        required=False,
    )
    data_pagamento = forms.DateField(
        label="Data", initial=timezone.localdate, widget=forms.DateInput
    )
