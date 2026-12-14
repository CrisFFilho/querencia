from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.db.models import Q, Sum
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.generic import FormView

from core.invernada import invernada_atual
from core.views_genericas import CriarView, EditarView, ExcluirView, FormularioMixin

from .forms import CaixaForm, LancamentoForm, TransferenciaForm
from .models import Caixa, Lancamento, TipoLancamento
from .services import LancamentoAutomatico, excluir_lancamento, extrato, transferir

URL_LISTA = reverse_lazy("caixas:lista")


def _url_caixa(caixa_id):
    return reverse("caixas:detalhe", args=[caixa_id])


def lista(request):
    invernada = invernada_atual(request)
    caixas = list(Caixa.objects.da_invernada(invernada).com_saldo().select_related("invernada"))
    ativos = [c for c in caixas if c.is_ativo]
    recentes = Lancamento.objects.filter(caixa__in=ativos).select_related(
        "caixa", "mensalidade_pessoa__mensalidade", "parcela"
    )[:15]
    return render(
        request,
        "caixas/lista.html",
        {
            "ativos": ativos,
            "inativos": [c for c in caixas if not c.is_ativo],
            "total": sum((c.saldo_calc for c in ativos), Decimal("0")),
            "recentes": recentes,
        },
    )


def _mes(texto, hoje):
    try:
        ano, mes = (int(p) for p in texto.split("-"))
        return date(ano, mes, 1)
    except (ValueError, AttributeError):
        return hoje.replace(day=1)


def _somar_mes(d, n):
    mes = d.month - 1 + n
    return date(d.year + mes // 12, mes % 12 + 1, 1)


def detalhe(request, pk):
    caixa = get_object_or_404(Caixa.objects.com_saldo().select_related("invernada"), pk=pk)
    hoje = timezone.localdate()
    inicio = _mes(request.GET.get("mes"), hoje)
    fim = _somar_mes(inicio, 1)
    saldo_anterior, lancamentos = extrato(caixa, inicio, fim)
    no_mes = caixa.lancamentos.filter(data__gte=inicio, data__lt=fim).aggregate(
        entradas=Sum("valor", filter=Q(tipo=TipoLancamento.ENTRADA)),
        saidas=Sum("valor", filter=Q(tipo=TipoLancamento.SAIDA)),
    )
    return render(
        request,
        "caixas/detalhe.html",
        {
            "caixa": caixa,
            "mes": inicio,
            "mes_anterior": _somar_mes(inicio, -1),
            "mes_seguinte": _somar_mes(inicio, 1),
            "is_mes_atual": inicio == hoje.replace(day=1),
            "saldo_anterior": saldo_anterior,
            "lancamentos": lancamentos,
            "entradas": no_mes["entradas"] or Decimal("0"),
            "saidas": no_mes["saidas"] or Decimal("0"),
        },
    )


# ---------------------------------------------------------------- Caixas


class CaixaCriar(CriarView):
    model = Caixa
    form_class = CaixaForm
    emoji = "🏦"
    titulo = "Novo caixa"
    subtitulo = "Uma conta no banco, a caixinha de dinheiro… de uma invernada ou de todas."
    mensagem_sucesso = "Caixa criado! 🏦"
    success_url = URL_LISTA

    def get_initial(self):
        return {**super().get_initial(), "invernada": invernada_atual(self.request)}

    def get_success_url(self):
        return _url_caixa(self.object.pk)


class CaixaEditar(EditarView):
    model = Caixa
    form_class = CaixaForm
    emoji = "🏦"
    mensagem_sucesso = "Caixa atualizado!"

    def get_titulo(self):
        return f"Editar {self.object.nome}"

    def get_success_url(self):
        return _url_caixa(self.object.pk)


class CaixaExcluir(ExcluirView):
    model = Caixa
    emoji = "🏦"
    success_url = URL_LISTA

    def form_valid(self, form):
        if self.object.lancamentos.exists():
            messages.error(
                self.request,
                "Esse caixa tem lançamentos, então não dá para excluir. "
                "Edite e desmarque “ativo”: ele some das escolhas e o extrato fica guardado.",
            )
            return HttpResponseRedirect(_url_caixa(self.object.pk))
        return super().form_valid(form)


# ---------------------------------------------------------------- Lançamentos


class LancamentoCriar(CriarView):
    model = Lancamento
    form_class = LancamentoForm
    emoji = "✍️"
    titulo = "Novo lançamento"
    subtitulo = "Dinheiro que entrou ou saiu de um caixa."
    mensagem_sucesso = "Lançado! ✍️"
    success_url = URL_LISTA

    def get_initial(self):
        inicial = super().get_initial()
        caixa = self.request.GET.get("caixa", "")
        if caixa.isdigit():
            inicial["caixa"] = caixa
        tipo = self.request.GET.get("tipo", "")
        inicial["tipo"] = tipo if tipo in TipoLancamento.values else TipoLancamento.SAIDA
        return inicial

    def get_success_url(self):
        return _url_caixa(self.object.caixa_id)

    def get_voltar_url(self):
        caixa = self.request.GET.get("caixa", "")
        return _url_caixa(caixa) if caixa.isdigit() else str(URL_LISTA)


class _SoManualMixin:
    """Lançamentos de pagamento ou transferência não se mexem por aqui."""

    def dispatch(self, request, *args, **kwargs):
        lancamento = get_object_or_404(Lancamento, pk=kwargs["pk"])
        if lancamento.origem in ("mensalidade", "cobranca"):
            messages.info(
                request,
                "Esse lançamento veio de um pagamento: para mudar, edite ou desfaça o pagamento "
                "lá na mensalidade ou na cobrança.",
            )
            return redirect(_url_caixa(lancamento.caixa_id))
        return super().dispatch(request, *args, **kwargs)


class LancamentoEditar(_SoManualMixin, EditarView):
    model = Lancamento
    form_class = LancamentoForm
    emoji = "✍️"
    mensagem_sucesso = "Lançamento atualizado!"

    def dispatch(self, request, *args, **kwargs):
        lancamento = get_object_or_404(Lancamento, pk=kwargs["pk"])
        if lancamento.transferencia:
            messages.info(
                request, "Transferência não se edita: exclua e faça de novo com os dados certos."
            )
            return redirect(_url_caixa(lancamento.caixa_id))
        return super().dispatch(request, *args, **kwargs)

    def get_titulo(self):
        return f"Editar lançamento · {self.object.descricao}"

    def get_success_url(self):
        return _url_caixa(self.object.caixa_id)


class LancamentoExcluir(_SoManualMixin, ExcluirView):
    model = Lancamento
    emoji = "✍️"

    def get_success_url(self):
        return _url_caixa(self.object.caixa_id)

    def form_valid(self, form):
        sucesso = self.get_success_url()
        try:
            excluir_lancamento(self.object)
        except LancamentoAutomatico:  # pragma: no cover - barrado no dispatch
            return HttpResponseRedirect(sucesso)
        texto = "Transferência desfeita nos dois caixas." if self.object.transferencia else None
        messages.success(self.request, texto or "Lançamento excluído.")
        return HttpResponseRedirect(sucesso)


class TransferenciaView(FormularioMixin, FormView):
    form_class = TransferenciaForm
    emoji = "🔁"
    titulo = "Transferir entre caixas"
    subtitulo = "Sai de um caixa e entra no outro; o total não muda."
    mensagem_sucesso = "Transferido! 🔁"
    success_url = URL_LISTA

    def get_initial(self):
        inicial = {**super().get_initial(), "data": timezone.localdate()}
        origem = self.request.GET.get("origem", "")
        if origem.isdigit():
            inicial["origem"] = origem
        return inicial

    def form_valid(self, form):
        dados = form.cleaned_data
        transferir(
            dados["origem"], dados["destino"], dados["valor"], dados["data"], dados["descricao"]
        )
        self.success_url = _url_caixa(dados["origem"].pk)
        return super().form_valid(form)
