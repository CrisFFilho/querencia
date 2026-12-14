from decimal import Decimal

from django import forms
from django.db.models import Q

from core.forms import EstiloForm, EstiloModelForm
from core.forms import PagamentoForm as PagamentoBaseForm

from .models import Caixa, Lancamento, TipoCaixa, TipoLancamento
from .services import lancamento_de, sincronizar, sugestao_para


class CaixaChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, caixa):
        return str(caixa)


def _campo_caixa(queryset, **kwargs):
    campo = CaixaChoiceField(queryset.select_related("invernada"), **kwargs)
    campo.widget.attrs["class"] = "campo"
    return campo


class CaixaForm(EstiloModelForm):
    class Meta:
        model = Caixa
        fields = ["nome", "tipo", "invernada", "detalhes", "saldo_inicial", "is_ativo"]
        widgets = {"tipo": forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].choices = TipoCaixa.choices
        self.fields["invernada"].empty_label = "🌈 Todas as invernadas"


class LancamentoForm(EstiloModelForm):
    class Meta:
        model = Lancamento
        fields = ["tipo", "caixa", "valor", "data", "descricao"]
        widgets = {"tipo": forms.RadioSelect, "data": forms.DateInput}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].choices = TipoLancamento.choices
        caixas = Caixa.objects.filter(Q(is_ativo=True) | Q(pk=self.instance.caixa_id))
        self.fields["caixa"] = _campo_caixa(caixas, empty_label="Escolha o caixa")
        self.fields["descricao"].widget.attrs["placeholder"] = "Compra de botas, rifa, aluguel…"


class TransferenciaForm(EstiloForm):
    origem = _campo_caixa(Caixa.objects.ativos(), label="Sai de", empty_label="Escolha o caixa")
    destino = _campo_caixa(Caixa.objects.ativos(), label="Entra em", empty_label="Escolha o caixa")
    valor = forms.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    data = forms.DateField(widget=forms.DateInput)
    descricao = forms.CharField(
        label="Descrição",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Repasse para o CTG, saque… (opcional)"}),
    )

    def clean(self):
        dados = super().clean()
        if dados.get("origem") and dados.get("origem") == dados.get("destino"):
            self.add_error("destino", "Escolha um caixa diferente do de saída.")
        return dados


# ------------------------------------------------------------------ Pagamentos


def _tem_caixas():
    return Caixa.objects.ativos().exists()


class PagamentoForm(PagamentoBaseForm):
    """Dar baixa num pagamento escolhendo o caixa (se o CTG já tem caixas)."""

    def __init__(self, *args, sugestao=None, **kwargs):
        super().__init__(*args, **kwargs)
        if _tem_caixas():
            self.fields["caixa"] = _campo_caixa(
                Caixa.objects.ativos(),
                label="Caixa",
                empty_label="Em qual caixa entrou?",
                initial=sugestao,
            )


class CaixaDoPagamentoMixin:
    """Para os formulários que editam um pagamento: em qual caixa o dinheiro entrou.

    Vazio = não entrou em caixa nenhum (como os pagamentos de antes dos caixas).
    """

    def montar_caixa(self, invernada=None):
        atual = lancamento_de(self.instance)
        caixas = Caixa.objects.filter(Q(is_ativo=True) | Q(pk=atual.caixa_id if atual else None))
        if not caixas.exists():
            return
        if atual:
            inicial = atual.caixa
        elif self.instance.pk and self.instance.is_pago:
            inicial = None
        else:
            inicial = sugestao_para(self.instance, invernada)
        self.fields["caixa"] = _campo_caixa(
            caixas,
            label="Caixa",
            required=False,
            empty_label="— não entrou em caixa nenhum —",
            initial=inicial,
            help_text="Onde o dinheiro entrou, se estiver pago.",
        )

    def save(self, commit=True):
        objeto = super().save(commit)
        if commit and "caixa" in self.fields:
            sincronizar(objeto, self.cleaned_data.get("caixa"))
        return objeto
