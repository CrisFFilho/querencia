from decimal import Decimal

from django.db.models import Count, DecimalField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from caixas.forms import PagamentoForm
from caixas.services import sincronizar, sugestao_para
from core.invernada import invernada_atual, por_pessoa
from core.views_genericas import CriarView, EditarView, ExcluirView, avisar

from .devedores import devedores as listar_devedores
from .forms import CobrancaForm, ParcelaForm
from .models import Cobranca, Parcela

ZERO = Value(Decimal("0"), output_field=DecimalField(max_digits=10, decimal_places=2))


def _com_totais(qs):
    pago = (
        Parcela.objects.filter(cobranca=OuterRef("pk"), is_pago=True)
        .values("cobranca")
        .annotate(t=Sum("valor"))
        .values("t")
    )
    return qs.annotate(
        total_pago=Coalesce(Subquery(pago), ZERO),
        qtd_parcelas=Count("parcelas"),
        parcelas_pagas=Count("parcelas", filter=Q(parcelas__is_pago=True)),
    )


def lista(request):
    tipo = request.GET.get("tipo", "")
    situacao = request.GET.get("situacao", "abertas")
    q = request.GET.get("q", "").strip()

    # Com uma invernada no seletor, só as cobranças de pessoas dela (as de fora não aparecem).
    cobrancas = _com_totais(
        por_pessoa(Cobranca.objects.select_related("pessoa"), invernada_atual(request))
    )
    if tipo == "internas":
        cobrancas = cobrancas.filter(pessoa__isnull=False)
    elif tipo == "externas":
        cobrancas = cobrancas.filter(pessoa__isnull=True)
    if q:
        cobrancas = cobrancas.filter(
            Q(descricao__icontains=q) | Q(nome_devedor__icontains=q) | Q(pessoa__nome__icontains=q)
        )
    cobrancas = list(cobrancas)
    for c in cobrancas:
        c.saldo_calc = c.valor_total - c.total_pago
    if situacao == "abertas":
        cobrancas = [c for c in cobrancas if c.saldo_calc > 0]
    elif situacao == "quitadas":
        cobrancas = [c for c in cobrancas if c.saldo_calc <= 0]

    em_aberto = sum((c.saldo_calc for c in cobrancas if c.saldo_calc > 0), Decimal("0"))
    return render(
        request,
        "cobrancas/lista.html",
        {
            "cobrancas": cobrancas,
            "tipo": tipo,
            "situacao": situacao,
            "q": q,
            "em_aberto": em_aberto,
        },
    )


def detalhe(request, pk):
    cobranca = get_object_or_404(_com_totais(Cobranca.objects.select_related("pessoa")), pk=pk)
    return render(
        request,
        "cobrancas/detalhe.html",
        {"cobranca": cobranca, "parcelas": cobranca.parcelas.select_related("lancamento__caixa")},
    )


class CobrancaCriar(CriarView):
    model = Cobranca
    form_class = CobrancaForm
    template_name = "cobrancas/form.html"
    emoji = "🧾"
    titulo = "Nova cobrança"
    subtitulo = "Agasalhos, camisas, rifas… tudo o que devem ao CTG."
    mensagem_sucesso = "Cobrança criada! 🧾"

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "invernada": invernada_atual(self.request)}

    def get_initial(self):
        inicial = super().get_initial()
        if self.request.GET.get("pessoa"):
            inicial["pessoa"] = self.request.GET["pessoa"]
        return inicial

    def get_success_url(self):
        return reverse("cobrancas:detalhe", args=[self.object.pk])

    def get_voltar_url(self):
        return reverse("cobrancas:lista")


class CobrancaEditar(EditarView):
    model = Cobranca
    form_class = CobrancaForm
    template_name = "cobrancas/form.html"
    emoji = "🧾"
    mensagem_sucesso = "Cobrança atualizada!"

    def get_titulo(self):
        return f"Editar {self.object.descricao}"

    def get_success_url(self):
        return reverse("cobrancas:detalhe", args=[self.object.pk])


class CobrancaExcluir(ExcluirView):
    model = Cobranca
    emoji = "🧾"
    success_url = reverse_lazy("cobrancas:lista")


def _render_parcela(request, parcela, **extra):
    cobranca = _com_totais(Cobranca.objects.all()).get(pk=parcela.cobranca_id)
    contexto = {"parcela": parcela, "cobranca": cobranca, "oob": True, **extra}
    return render(request, "cobrancas/_parcela.html", contexto)


def parcela(request, pk):
    return _render_parcela(request, get_object_or_404(Parcela, pk=pk))


def parcela_pagar(request, pk):
    parcela = get_object_or_404(Parcela.objects.select_related("cobranca__pessoa"), pk=pk)
    sugestao = sugestao_para(parcela, invernada_atual(request))
    if request.method == "POST":
        form = PagamentoForm(request.POST, sugestao=sugestao)
        if form.is_valid():
            parcela.is_pago = True
            parcela.data_pagamento = form.cleaned_data["data_pagamento"]
            parcela.forma_pagamento = form.cleaned_data["forma_pagamento"]
            parcela.save()
            sincronizar(parcela, form.cleaned_data.get("caixa"))
            quitou = parcela.cobranca.saldo <= 0
            texto = "Cobrança quitada! 🏆" if quitou else f"Parcela {parcela.numero} paga! 🎉"
            resposta = _render_parcela(request, parcela, brilhar=True)
            return avisar(resposta, texto, confete=True)
    else:
        form = PagamentoForm(sugestao=sugestao)
    return _render_parcela(request, parcela, pagando=True, form=form)


@require_POST
def parcela_desfazer(request, pk):
    parcela = get_object_or_404(Parcela, pk=pk)
    parcela.is_pago = False
    parcela.data_pagamento = None
    parcela.forma_pagamento = ""
    parcela.save()
    return avisar(_render_parcela(request, parcela, brilhar=True), "Pagamento desfeito ↩️")


class ParcelaCriar(CriarView):
    model = Parcela
    form_class = ParcelaForm
    emoji = "🧩"
    titulo = "Nova parcela"
    mensagem_sucesso = "Parcela adicionada!"

    def dispatch(self, request, *args, **kwargs):
        self.cobranca = get_object_or_404(Cobranca, pk=kwargs["cobranca_pk"])
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        return {
            **super().get_form_kwargs(),
            "cobranca": self.cobranca,
            "invernada": invernada_atual(self.request),
        }

    def get_success_url(self):
        return reverse("cobrancas:detalhe", args=[self.cobranca.pk])


class ParcelaEditar(EditarView):
    model = Parcela
    form_class = ParcelaForm
    emoji = "🧩"
    mensagem_sucesso = "Parcela atualizada!"

    def get_titulo(self):
        return f"Parcela {self.object.numero} · {self.object.cobranca.descricao}"

    def get_form_kwargs(self):
        return {
            **super().get_form_kwargs(),
            "cobranca": self.object.cobranca,
            "invernada": invernada_atual(self.request),
        }

    def get_success_url(self):
        return reverse("cobrancas:detalhe", args=[self.object.cobranca_id])


class ParcelaExcluir(ExcluirView):
    model = Parcela
    emoji = "🧩"

    def get_success_url(self):
        return reverse("cobrancas:detalhe", args=[self.object.cobranca_id])


def devedores(request):
    """Quem está com mensalidade ou parcela vencida, por invernada, com mensagens prontas."""
    hoje = timezone.localdate()
    grupos = listar_devedores(hoje, invernada_atual(request))
    return render(
        request,
        "cobrancas/devedores.html",
        {
            "hoje": hoje,
            "grupos": grupos,
            "total": sum((g.total for g in grupos), Decimal("0")),
            "qtd_devedores": sum(len(g.devedores) for g in grupos),
        },
    )
