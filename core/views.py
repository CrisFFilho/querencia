from decimal import Decimal

from django import forms
from django.contrib import messages
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from acervo.models import EmprestimoPilcha
from cadastro.models import DANCARINO, Funcao, Invernada, Pessoa
from cobrancas.models import Cobranca, Parcela
from ensaios.models import Ensaio
from eventos.models import Evento
from mensalidades.forms import ConfiguracaoMensalidadeForm, ValorMensalidadeForm
from mensalidades.models import ConfiguracaoMensalidade, Mensalidade, ValorMensalidade
from mensalidades.services import meses_pendentes, pendencias_de_cadastro

from .forms import EstiloModelForm
from .views_genericas import CriarView, EditarView, ExcluirView, avisar


def _saudacao(agora):
    if agora.hour < 12:
        return "Bom dia, tchê!", "☀️"
    if agora.hour < 18:
        return "Boa tarde, tchê!", "🌤️"
    return "Boa noite, tchê!", "🌙"


def painel(request):
    agora = timezone.localtime()
    hoje = agora.date()
    saudacao, emoji_saudacao = _saudacao(agora)

    ativos = Pessoa.objects.ativos()
    mensalidade = Mensalidade.objects.filter(competencia=hoje.replace(day=1)).first()
    resumo_mes = None
    if mensalidade:
        dados = mensalidade.linhas.aggregate(
            qtd=Count("id"),
            pagas=Count("id", filter=Q(is_pago=True)),
            recebido=Sum("valor", filter=Q(is_pago=True)),
            total=Sum("valor"),
        )
        resumo_mes = {**dados, "recebido": dados["recebido"] or Decimal("0")}

    parcelas_abertas = Parcela.objects.filter(is_pago=False)
    aniversariantes = sorted(
        ativos.filter(data_nascimento__month=hoje.month), key=lambda p: p.data_nascimento.day
    )
    emprestadas = EmprestimoPilcha.objects.filter(data_devolucao__isnull=True)

    contexto = {
        "saudacao": saudacao,
        "emoji_saudacao": emoji_saudacao,
        "hoje": hoje,
        "total_ativos": ativos.count(),
        "total_dancarinos": ativos.filter(funcoes__descricao=DANCARINO).distinct().count(),
        "mensalidade": mensalidade,
        "resumo_mes": resumo_mes,
        "mes_pendente": bool(meses_pendentes(hoje)),
        "pendencias": pendencias_de_cadastro(),
        "a_receber": parcelas_abertas.aggregate(t=Sum("valor"))["t"] or Decimal("0"),
        "cobrancas_abertas": Cobranca.objects.filter(parcelas__is_pago=False).distinct().count(),
        "pilchas_emprestadas": emprestadas.count(),
        "pilchas_atrasadas": emprestadas.filter(data_devolucao_prevista__lt=hoje).count(),
        "invernadas": Invernada.objects.annotate(
            total=Count("pessoas", filter=Q(pessoas__is_ativo=True), distinct=True)
        ),
        "aniversariantes": aniversariantes,
        "aniversario_hoje": any(p.data_nascimento.day == hoje.day for p in aniversariantes),
        "proximos_eventos": Evento.objects.filter(data_inicio__gte=hoje).order_by("data_inicio")[
            :3
        ],
        "ultimos_ensaios": Ensaio.objects.select_related("invernada").annotate(
            total_faltas=Count("faltas")
        )[:4],
    }
    return render(request, "core/painel.html", contexto)


# ---------------------------------------------------------------- Configurações


def configuracoes(request):
    valores = {v.invernada_id: v for v in ValorMensalidade.objects.all()}
    linhas_valor = [
        {"invernada": inv, "valor": valores.get(inv.pk)} for inv in Invernada.objects.all()
    ]
    contexto = {
        "form_config": ConfiguracaoMensalidadeForm(instance=ConfiguracaoMensalidade.carregar()),
        "linhas_valor": linhas_valor,
        "funcoes": Funcao.objects.annotate(total=Count("pessoas", distinct=True)),
        "invernadas": Invernada.objects.annotate(total=Count("pessoas", distinct=True)),
    }
    return render(request, "core/configuracoes.html", contexto)


@require_POST
def config_salvar(request):
    form = ConfiguracaoMensalidadeForm(request.POST, instance=ConfiguracaoMensalidade.carregar())
    if form.is_valid():
        form.save()
        messages.success(request, "Regras da mensalidade salvas! ⚙️")
    else:
        erros = "; ".join(e for lista in form.errors.values() for e in lista)
        messages.error(request, f"Não deu: {erros}")
    return redirect("core:configuracoes")


@require_POST
def valor_salvar(request, invernada_pk):
    """Salva o valor de uma invernada (HTMX, sem recarregar a página)."""
    invernada = get_object_or_404(Invernada, pk=invernada_pk)
    instancia = ValorMensalidade.objects.filter(invernada=invernada).first() or ValorMensalidade(
        invernada=invernada
    )
    form = ValorMensalidadeForm(request.POST, instance=instancia)
    if form.is_valid():
        form.save()
        return avisar(HttpResponse(status=204), f"Valor da {invernada} salvo! 💰")
    erros = "; ".join(e for lista in form.errors.values() for e in lista)
    return avisar(HttpResponse(status=204), f"Valor inválido: {erros}", "erro")


class _DescricaoForm(EstiloModelForm):
    class Meta:
        fields = ["descricao"]


def _form_descricao(modelo):
    return forms.modelform_factory(modelo, form=_DescricaoForm, fields=["descricao"])


class FuncaoCriar(CriarView):
    model = Funcao
    form_class = _form_descricao(Funcao)
    emoji = "🎭"
    titulo = "Nova função"
    success_url = reverse_lazy("core:configuracoes")


class FuncaoEditar(EditarView):
    model = Funcao
    form_class = _form_descricao(Funcao)
    emoji = "🎭"
    titulo = "Editar função"
    success_url = reverse_lazy("core:configuracoes")


class FuncaoExcluir(ExcluirView):
    model = Funcao
    emoji = "🎭"
    success_url = reverse_lazy("core:configuracoes")


class InvernadaCriar(CriarView):
    model = Invernada
    form_class = _form_descricao(Invernada)
    emoji = "💃"
    titulo = "Nova invernada"
    success_url = reverse_lazy("core:configuracoes")


class InvernadaEditar(EditarView):
    model = Invernada
    form_class = _form_descricao(Invernada)
    emoji = "💃"
    titulo = "Editar invernada"
    success_url = reverse_lazy("core:configuracoes")


class InvernadaExcluir(ExcluirView):
    model = Invernada
    emoji = "💃"
    success_url = reverse_lazy("core:configuracoes")
