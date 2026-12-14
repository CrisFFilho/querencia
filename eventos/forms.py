from django import forms

from cadastro.models import Invernada, Pessoa
from core.forms import EstiloModelForm

from .models import Evento, PessoaEvento


class EventoForm(EstiloModelForm):
    class Meta:
        model = Evento
        fields = ["nome", "tipo", "data_inicio", "data_fim", "local", "observacao"]
        widgets = {
            "tipo": forms.RadioSelect,
            "data_inicio": forms.DateInput,
            "data_fim": forms.DateInput,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].choices = [c for c in self.fields["tipo"].choices if c[0]]

    def clean(self):
        dados = super().clean()
        inicio, fim = dados.get("data_inicio"), dados.get("data_fim")
        if inicio and fim and fim < inicio:
            self.add_error("data_fim", "O fim não pode ser antes do início.")
        return dados


class ParticipanteForm(EstiloModelForm):
    class Meta:
        model = PessoaEvento
        fields = ["pessoa", "invernada", "observacao"]
        widgets = {"observacao": forms.TextInput}

    def __init__(self, *args, evento=None, invernada=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.evento = evento
        self.fields["pessoa"].queryset = Pessoa.objects.ativos()
        if invernada and not self.is_bound:
            # Com o seletor ligado, a lista mostra só quem é da invernada, já marcada.
            self.fields["pessoa"].queryset = Pessoa.objects.ativos().da_invernada(invernada)
            self.initial.setdefault("invernada", invernada)
        self.fields["pessoa"].empty_label = "Escolha a pessoa"
        self.fields["invernada"].queryset = Invernada.objects.all()
        self.fields["invernada"].empty_label = "Invernada (opcional)"
        self.fields["observacao"].widget.attrs["placeholder"] = "Observação (opcional)"


class InvernadaInteiraForm(forms.Form):
    invernada = forms.ModelChoiceField(Invernada.objects.all(), empty_label="Escolha a invernada")
