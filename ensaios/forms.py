from django import forms
from django.utils import timezone

from cadastro.models import Invernada
from core.forms import EstiloForm, EstiloModelForm

from .models import Ensaio, HorarioEnsaio


class AbrirEnsaioForm(EstiloForm):
    data = forms.DateField(initial=timezone.localdate, widget=forms.DateInput)
    invernada = forms.ModelChoiceField(Invernada.objects.all(), empty_label="Escolha a invernada")


class EnsaioForm(EstiloModelForm):
    class Meta:
        model = Ensaio
        fields = ["data", "invernada", "horario", "local", "is_realizado", "observacao"]
        widgets = {"data": forms.DateInput, "horario": forms.TimeInput}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["local"].widget.attrs["placeholder"] = "Galpão, salão, praça…"

    def clean(self):
        dados = super().clean()
        # Mesma trava do botão "Não aconteceu": ensaio com faltas não pode ser cancelado.
        cancelando = self.instance.pk and not dados.get("is_realizado")
        if cancelando and self.instance.faltas.exists():
            self.add_error(
                "is_realizado",
                "Tem faltas registradas. Marque todos como presentes antes de cancelar o ensaio.",
            )
        # Ensaio futuro só aceita quem avisou: não dá para mudar para o futuro com faltas sem aviso.
        data = dados.get("data")
        indo_para_o_futuro = data and data > timezone.localdate()
        if self.instance.pk and indo_para_o_futuro:
            if self.instance.faltas.filter(is_avisou=False).exists():
                self.add_error(
                    "data",
                    "Tem faltas sem aviso registradas: um ensaio futuro só pode ter quem avisou.",
                )
        return dados


class HorarioEnsaioForm(EstiloModelForm):
    class Meta:
        model = HorarioEnsaio
        fields = ["invernada", "dia_semana", "horario", "local"]
        widgets = {"horario": forms.TimeInput, "dia_semana": forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["invernada"].empty_label = "Escolha a invernada"
        self.fields["dia_semana"].choices = [
            c for c in self.fields["dia_semana"].choices if c[0] != ""
        ]
        self.fields["local"].widget.attrs["placeholder"] = "Galpão, salão, praça… (opcional)"
