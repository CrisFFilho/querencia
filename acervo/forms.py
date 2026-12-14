from django import forms

from cadastro.models import Pessoa
from core.forms import EstiloModelForm

from .models import EmprestimoPilcha, Pilcha


class PilchaForm(EstiloModelForm):
    class Meta:
        model = Pilcha
        fields = ["descricao", "tipo", "tamanho", "estado_conservacao", "observacao"]
        widgets = {"estado_conservacao": forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["descricao"].widget.attrs["placeholder"] = (
            "Vestido de prenda azul, bombacha preta…"
        )
        self.fields["estado_conservacao"].choices = [
            c for c in self.fields["estado_conservacao"].choices if c[0]
        ]


class EmprestimoForm(EstiloModelForm):
    class Meta:
        model = EmprestimoPilcha
        fields = ["pessoa", "data_emprestimo", "data_devolucao_prevista", "observacao"]
        widgets = {
            "data_emprestimo": forms.DateInput,
            "data_devolucao_prevista": forms.DateInput,
            "observacao": forms.TextInput,
        }

    def __init__(self, *args, pilcha=None, invernada=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.pilcha = pilcha
        self.fields["pessoa"].queryset = Pessoa.objects.ativos()
        if invernada and not self.is_bound:
            # Com o seletor ligado, a lista mostra só quem é da invernada.
            self.fields["pessoa"].queryset = Pessoa.objects.ativos().da_invernada(invernada)
        self.fields["pessoa"].empty_label = "Com quem vai ficar?"
        self.fields["observacao"].widget.attrs["placeholder"] = "Observação (opcional)"

    def clean(self):
        dados = super().clean()
        pilcha = self.instance.pilcha
        if pilcha and pilcha.emprestimos.filter(data_devolucao__isnull=True).exists():
            raise forms.ValidationError("Essa pilcha já está emprestada.")
        inicio, fim = dados.get("data_emprestimo"), dados.get("data_devolucao_prevista")
        if inicio and fim and fim < inicio:
            self.add_error(
                "data_devolucao_prevista", "A devolução não pode ser antes do empréstimo."
            )
        return dados


class EmprestimoEditarForm(EstiloModelForm):
    class Meta:
        model = EmprestimoPilcha
        fields = ["data_emprestimo", "data_devolucao_prevista", "data_devolucao", "observacao"]
        widgets = {
            "data_emprestimo": forms.DateInput,
            "data_devolucao_prevista": forms.DateInput,
            "data_devolucao": forms.DateInput,
        }

    def clean(self):
        dados = super().clean()
        reabrindo = not dados.get("data_devolucao")
        outro_aberto = (
            EmprestimoPilcha.objects.filter(
                pilcha=self.instance.pilcha, data_devolucao__isnull=True
            )
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if reabrindo and outro_aberto:
            self.add_error("data_devolucao", "Essa pilcha já está emprestada para outra pessoa.")
        return dados
