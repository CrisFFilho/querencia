from decimal import ROUND_DOWN, Decimal

from django import forms
from django.utils import timezone

from cadastro.models import Pessoa
from caixas.forms import CaixaDoPagamentoMixin
from core.forms import EstiloModelForm

from .models import Cobranca, Parcela

INTERNA, EXTERNA = "INTERNA", "EXTERNA"


def _somar_meses(d, meses):
    mes = d.month - 1 + meses
    ano = d.year + mes // 12
    mes = mes % 12 + 1
    return d.replace(year=ano, month=mes, day=min(d.day, 28))


class CobrancaForm(EstiloModelForm):
    tipo = forms.ChoiceField(
        label="Quem deve?",
        choices=[(INTERNA, "🤠 Alguém do CTG"), (EXTERNA, "🌎 Alguém de fora")],
        widget=forms.RadioSelect,
        initial=INTERNA,
    )
    num_parcelas = forms.IntegerField(
        label="Em quantas vezes?", min_value=1, max_value=48, initial=1
    )
    primeiro_vencimento = forms.DateField(
        label="Vencimento da 1ª parcela",
        initial=timezone.localdate,
        widget=forms.DateInput,
        help_text="As outras vencem no mesmo dia dos meses seguintes.",
    )

    class Meta:
        model = Cobranca
        fields = [
            "pessoa",
            "nome_devedor",
            "telefone_devedor",
            "descricao",
            "valor_total",
            "data",
            "observacao",
        ]
        widgets = {"data": forms.DateInput}

    def __init__(self, *args, invernada=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pessoa"].queryset = Pessoa.objects.all()
        if invernada and not self.is_bound and not self.initial.get("pessoa"):
            # Com o seletor ligado, a lista mostra só quem é da invernada.
            self.fields["pessoa"].queryset = Pessoa.objects.da_invernada(invernada)
        self.fields["pessoa"].empty_label = "Escolha a pessoa"
        self.fields["descricao"].widget.attrs["placeholder"] = "Agasalho, camisa, rifa…"
        self.fields["observacao"].widget.attrs["placeholder"] = "Combinados, condições…"
        if self.instance.pk:
            self.initial["tipo"] = INTERNA if self.instance.pessoa_id else EXTERNA
            # Parcelas de uma cobrança existente são mexidas na tela da cobrança.
            del self.fields["num_parcelas"]
            del self.fields["primeiro_vencimento"]

    def clean(self):
        dados = super().clean()
        if dados.get("tipo") == INTERNA:
            dados["nome_devedor"] = ""
            dados["telefone_devedor"] = ""
            if not dados.get("pessoa"):
                self.add_error("pessoa", "Escolha a pessoa do CTG.")
        else:
            dados["pessoa"] = None
            if not dados.get("nome_devedor"):
                self.add_error("nome_devedor", "Escreva o nome de quem deve.")
        return dados

    def save(self, commit=True):
        cobranca = super().save(commit=commit)
        if commit and "num_parcelas" in self.cleaned_data:
            self._criar_parcelas(cobranca)
        return cobranca

    def _criar_parcelas(self, cobranca):
        n = self.cleaned_data["num_parcelas"]
        total = cobranca.valor_total
        base = (total / n).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
        primeiro = self.cleaned_data["primeiro_vencimento"]
        for i in range(n):
            # A última parcela leva os centavos que sobraram.
            valor = base if i < n - 1 else total - base * (n - 1)
            Parcela.objects.create(
                cobranca=cobranca,
                numero=i + 1,
                valor=valor,
                data_vencimento=_somar_meses(primeiro, i) if i else primeiro,
            )


class ParcelaForm(CaixaDoPagamentoMixin, EstiloModelForm):
    class Meta:
        model = Parcela
        fields = [
            "numero",
            "valor",
            "data_vencimento",
            "is_pago",
            "data_pagamento",
            "forma_pagamento",
        ]
        widgets = {"data_vencimento": forms.DateInput, "data_pagamento": forms.DateInput}

    def __init__(self, *args, cobranca=None, invernada=None, **kwargs):
        super().__init__(*args, **kwargs)
        if cobranca is not None:
            self.instance.cobranca = cobranca
            if not self.instance.pk:
                ultimo = cobranca.parcelas.order_by("-numero").first()
                self.initial.setdefault("numero", (ultimo.numero + 1) if ultimo else 1)
        self.montar_caixa(invernada)

    def clean(self):
        dados = super().clean()
        if dados.get("is_pago") and not dados.get("data_pagamento"):
            dados["data_pagamento"] = timezone.localdate()
        if not dados.get("is_pago"):
            dados["data_pagamento"] = None
            dados["forma_pagamento"] = ""
        numero = dados.get("numero")
        repetida = (
            Parcela.objects.filter(cobranca=self.instance.cobranca, numero=numero)
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if numero and repetida:
            self.add_error("numero", "Já existe parcela com esse número nessa cobrança.")
        return dados
