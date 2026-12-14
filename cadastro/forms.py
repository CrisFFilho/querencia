import re

from django import forms

from core.forms import EstiloModelForm
from core.visual import estilo_invernada

from .models import (
    DANCARINO,
    Funcao,
    Invernada,
    Pessoa,
    PessoaFuncao,
    PessoaInvernada,
    PessoaResponsavel,
)


class _InvernadaComEmoji(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj):
        return f"{estilo_invernada(obj.descricao)[0]} {obj.descricao}"


class _InvernadaPrincipal(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{estilo_invernada(obj.descricao)[0]} {obj.descricao}"


class PessoaForm(EstiloModelForm):
    funcoes_sel = forms.ModelMultipleChoiceField(
        label="Funções",
        queryset=Funcao.objects.all(),
        widget=forms.SelectMultiple(
            attrs={"data-placeholder": "Escolha as funções (digite para buscar)…"}
        ),
        required=False,
    )
    invernadas_sel = _InvernadaComEmoji(
        label="Invernadas onde dança",
        queryset=Invernada.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )
    invernada_principal = _InvernadaPrincipal(
        label="Invernada principal (a de origem, usada na mensalidade)",
        queryset=Invernada.objects.all(),
        widget=forms.RadioSelect,
        required=False,
        empty_label=None,
    )
    cpf = forms.CharField(label="CPF", max_length=14, required=False)

    secoes = [
        ("🧍 Quem é", ["nome", "sexo", "data_nascimento", "cpf", "is_ativo"]),
        (
            "🎭 No CTG",
            [
                "funcoes_sel",
                "invernadas_sel",
                "invernada_principal",
                "data_ingresso",
                "tamanho_roupa",
                "numero_cartao_tradicionalista",
                "foto_cartao_tradicionalista",
            ],
        ),
        ("📞 Contato", ["telefone", "email", "endereco"]),
        (
            "🩹 Saúde e emergência",
            ["contato_emergencia_nome", "contato_emergencia_telefone", "plano_saude", "alergias"],
        ),
        ("📝 Observações", ["observacao"]),
    ]

    class Meta:
        model = Pessoa
        fields = [
            "nome",
            "sexo",
            "data_nascimento",
            "cpf",
            "is_ativo",
            "data_ingresso",
            "tamanho_roupa",
            "numero_cartao_tradicionalista",
            "foto_cartao_tradicionalista",
            "telefone",
            "email",
            "endereco",
            "contato_emergencia_nome",
            "contato_emergencia_telefone",
            "plano_saude",
            "alergias",
            "observacao",
        ]
        widgets = {"sexo": forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sexo"].choices = [c for c in self.fields["sexo"].choices if c[0]]
        if self.instance.pk:
            self.initial["funcoes_sel"] = list(self.instance.funcoes.all())
            vinculos = list(self.instance.pessoas_invernada.select_related("invernada"))
            self.initial["invernadas_sel"] = [v.invernada for v in vinculos]
            principal = next((v.invernada for v in vinculos if v.is_principal), None)
            self.initial["invernada_principal"] = principal
            if self.instance.cpf:
                self.initial["cpf"] = self.instance.cpf_formatado

    def clean_cpf(self):
        return re.sub(r"\D", "", self.cleaned_data.get("cpf") or "") or None

    def clean(self):
        dados = super().clean()
        invernadas = list(dados.get("invernadas_sel") or [])
        principal = dados.get("invernada_principal")
        funcoes = dados.get("funcoes_sel") or []

        if invernadas:
            if principal is None and len(invernadas) == 1:
                dados["invernada_principal"] = invernadas[0]
            elif principal is None:
                self.add_error("invernada_principal", "Escolha qual é a invernada principal.")
            elif principal not in invernadas:
                self.add_error(
                    "invernada_principal", "A principal precisa ser uma das invernadas marcadas."
                )
        elif principal is not None:
            self.add_error("invernadas_sel", "Marque também a invernada principal na lista.")

        if any(f.descricao == DANCARINO for f in funcoes) and not invernadas:
            self.add_error(
                "invernadas_sel",
                "Quem tem a função Dançarino precisa estar em pelo menos uma invernada.",
            )
        return dados

    def save(self, commit=True):
        pessoa = super().save(commit=commit)
        if commit:
            self._sincronizar_vinculos(pessoa)
        return pessoa

    def _sincronizar_vinculos(self, pessoa):
        # Cria e apaga linha a linha para o histórico registrar cada mudança.
        funcoes = set(self.cleaned_data["funcoes_sel"])
        atuais = {pf.funcao: pf for pf in pessoa.pessoas_funcao.select_related("funcao")}
        for funcao, vinculo in atuais.items():
            if funcao not in funcoes:
                vinculo.delete()
        for funcao in funcoes - atuais.keys():
            PessoaFuncao.objects.create(pessoa=pessoa, funcao=funcao)

        invernadas = set(self.cleaned_data["invernadas_sel"])
        principal = self.cleaned_data.get("invernada_principal")
        atuais = {pi.invernada: pi for pi in pessoa.pessoas_invernada.select_related("invernada")}
        for invernada, vinculo in atuais.items():
            if invernada not in invernadas:
                vinculo.delete()
            elif vinculo.is_principal != (invernada == principal):
                vinculo.is_principal = invernada == principal
                vinculo.save()
        for invernada in invernadas - atuais.keys():
            PessoaInvernada.objects.create(
                pessoa=pessoa, invernada=invernada, is_principal=invernada == principal
            )


class ResponsavelForm(EstiloModelForm):
    class Meta:
        model = PessoaResponsavel
        fields = ["responsavel", "parentesco", "is_responsavel_financeiro"]

    def __init__(self, *args, pessoa=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.pessoa = pessoa
        self.fields["responsavel"].queryset = Pessoa.objects.exclude(pk=pessoa.pk)
        self.fields["parentesco"].widget.attrs["placeholder"] = "Pai, mãe, avó…"

    def clean(self):
        dados = super().clean()
        responsavel = dados.get("responsavel")
        if (
            responsavel
            and PessoaResponsavel.objects.filter(
                pessoa=self.instance.pessoa, responsavel=responsavel
            ).exists()
        ):
            raise forms.ValidationError("Esse responsável já está cadastrado para essa pessoa.")
        return dados
