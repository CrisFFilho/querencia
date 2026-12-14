from django import forms
from django.utils import timezone

from cadastro.models import Pessoa
from caixas.forms import CaixaDoPagamentoMixin
from core.forms import EstiloForm, EstiloModelForm

from .models import ConfiguracaoMensalidade, Mensalidade, MensalidadePessoa, ValorMensalidade


class MensalidadePessoaForm(CaixaDoPagamentoMixin, EstiloModelForm):
    class Meta:
        model = MensalidadePessoa
        fields = ["valor", "invernada", "is_pago", "data_pagamento", "forma_pagamento"]
        widgets = {"data_pagamento": forms.DateInput}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["valor"].required = True
        self.fields["invernada"].required = True
        self.fields["invernada"].empty_label = "Escolha a invernada"
        self.montar_caixa()

    def clean(self):
        dados = super().clean()
        if dados.get("is_pago") and not dados.get("data_pagamento"):
            dados["data_pagamento"] = timezone.localdate()
        if not dados.get("is_pago"):
            dados["data_pagamento"] = None
            dados["forma_pagamento"] = ""
        return dados


class MensalidadeForm(EstiloModelForm):
    class Meta:
        model = Mensalidade
        fields = ["data_limite", "observacao"]
        widgets = {"data_limite": forms.DateInput}


class IncluirPessoaForm(EstiloForm):
    pessoa = forms.ModelChoiceField(Pessoa.objects.none(), empty_label="Escolha a pessoa")

    def __init__(self, *args, mensalidade=None, invernada=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pessoa"].queryset = (
            Pessoa.objects.ativos()
            .da_invernada(invernada)
            .exclude(mensalidades__mensalidade=mensalidade)
        )


class ValorMensalidadeForm(EstiloModelForm):
    class Meta:
        model = ValorMensalidade
        fields = ["valor", "acrescimo_como_extra"]


class ConfiguracaoMensalidadeForm(EstiloModelForm):
    class Meta:
        model = ConfiguracaoMensalidade
        fields = ["dia_limite", "regra_multiplas_invernadas"]
        widgets = {"regra_multiplas_invernadas": forms.RadioSelect}
