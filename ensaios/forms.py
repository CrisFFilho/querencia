from django import forms
from django.utils import timezone

from cadastro.models import Invernada
from core.forms import EstiloForm, EstiloModelForm

from .models import Ensaio


class AbrirEnsaioForm(EstiloForm):
    data = forms.DateField(initial=timezone.localdate, widget=forms.DateInput)
    invernada = forms.ModelChoiceField(Invernada.objects.all(), empty_label="Escolha a invernada")


class EnsaioForm(EstiloModelForm):
    class Meta:
        model = Ensaio
        fields = ["data", "invernada", "is_realizado", "observacao"]
        widgets = {"data": forms.DateInput}
