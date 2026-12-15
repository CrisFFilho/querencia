from decimal import Decimal

from django import forms
from django.contrib import messages
from django.db.models import Count, Prefetch, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from acervo.models import EmprestimoPilcha
from cadastro.conferencia import cadastros_incompletos, fora_da_faixa
from cadastro.contato import contato_de, mensagem_parabens
from cadastro.models import DANCARINO, Funcao, Invernada, Pessoa, PessoaResponsavel
from cobrancas.devedores import resumo_atraso
from cobrancas.models import Cobranca, Parcela
from ensaios import alertas
from ensaios.models import Ensaio, HorarioEnsaio
from eventos.models import Evento
from mensalidades.forms import ConfiguracaoMensalidadeForm, ValorMensalidadeForm
from mensalidades.models import (
    ConfiguracaoMensalidade,
    Mensalidade,
    MensalidadePessoa,
    ValorMensalidade,
)
from mensalidades.services import meses_pendentes, pendencias_de_cadastro

from . import invernada as seletor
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
    invernada = seletor.invernada_atual(request)

    ativos = Pessoa.objects.ativos().da_invernada(invernada)
    mensalidade = Mensalidade.objects.filter(competencia=hoje.replace(day=1)).first()
    resumo_mes = None
    if mensalidade:
        linhas = mensalidade.linhas.all()
        if invernada:
            linhas = linhas.filter(invernada=invernada)
        dados = linhas.aggregate(
            qtd=Count("id"),
            pagas=Count("id", filter=Q(is_pago=True)),
            recebido=Sum("valor", filter=Q(is_pago=True)),
            total=Sum("valor"),
        )
        resumo_mes = {**dados, "recebido": dados["recebido"] or Decimal("0")}

    # O card mostra o mês atual; o que ficou para trás de outros meses aparece junto.
    anteriores = MensalidadePessoa.objects.filter(
        is_pago=False, mensalidade__competencia__lt=hoje.replace(day=1)
    )
    if invernada:
        anteriores = anteriores.filter(invernada=invernada)
    meses_anteriores = anteriores.aggregate(total=Sum("valor"), qtd=Count("id"))

    parcelas_abertas = seletor.por_pessoa(
        Parcela.objects.filter(is_pago=False), invernada, "cobranca__pessoa"
    )
    cobrancas_abertas = seletor.por_pessoa(
        Cobranca.objects.filter(parcelas__is_pago=False), invernada
    )
    aniversariantes = sorted(
        ativos.filter(data_nascimento__month=hoje.month).prefetch_related(
            Prefetch(
                "responsaveis", queryset=PessoaResponsavel.objects.select_related("responsavel")
            )
        ),
        key=lambda p: p.data_nascimento.day,
    )
    for p in aniversariantes:
        # Parabéns pronto no dia e depois dele; antes, só mostra a data.
        if p.data_nascimento.day <= hoje.day:
            contato = contato_de(p)
            p.link_parabens = contato.link(
                mensagem_parabens(contato, p.data_nascimento.day == hoje.day)
            )
    emprestadas = seletor.por_pessoa(
        EmprestimoPilcha.objects.filter(data_devolucao__isnull=True), invernada
    )
    ensaios = Ensaio.objects.select_related("invernada").annotate(
        total_faltas=Count("faltas"),
        faltas_avisadas=Count("faltas", filter=Q(faltas__is_avisou=True)),
    )
    if invernada:
        ensaios = ensaios.filter(invernada=invernada)
    proximo_ensaio = (
        ensaios.filter(data__gte=hoje, is_realizado=True)
        .exclude(data=hoje, horario__lt=agora.time())  # o de hoje que já passou não é "próximo"
        .order_by("data", "horario", "invernada_id")
        .first()
    )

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
        "cobrancas_abertas": cobrancas_abertas.distinct().count(),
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
        "ultimos_ensaios": ensaios.filter(data__lte=hoje)[:4],
        "proximo_ensaio": proximo_ensaio,
        "meses_anteriores": meses_anteriores,
        "atraso": resumo_atraso(hoje, invernada),
        "alertas_falta": alertas.alertas_de_falta(hoje, invernada),
        "regra_faltas": alertas,
        "a_conferir": len(cadastros_incompletos(invernada)) + len(fora_da_faixa(hoje, invernada)),
    }
    return render(request, "core/painel.html", contexto)


# ---------------------------------------------------------------- Seletor de invernada


@require_POST
def escolher_invernada(request):
    """Troca a invernada do seletor global ("" = todas) e recarrega a tela onde a pessoa estava."""
    pk = request.POST.get("invernada", "")
    escolhida = Invernada.objects.filter(pk=pk).first() if pk.isdigit() else None
    seletor.escolher(request, escolhida)
    if request.htmx:
        resposta = HttpResponse(status=204)
        resposta["HX-Refresh"] = "true"
        return resposta
    voltar = request.POST.get("voltar") or request.headers.get("referer", "")
    seguro = url_has_allowed_host_and_scheme(
        voltar, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    )
    return redirect(voltar if seguro else "core:painel")


# ---------------------------------------------------------------- Configurações


def configuracoes(request):
    valores = {v.invernada_id: v for v in ValorMensalidade.objects.all()}
    linhas_valor = [
        {"invernada": inv, "valor": valores.get(inv.pk)} for inv in Invernada.objects.all()
    ]
    horarios = list(HorarioEnsaio.objects.all())
    horarios_por_invernada = [
        {"invernada": inv, "horarios": [h for h in horarios if h.invernada_id == inv.pk]}
        for inv in Invernada.objects.all()
    ]
    contexto = {
        "horarios_por_invernada": horarios_por_invernada,
        "form_config": ConfiguracaoMensalidadeForm(instance=ConfiguracaoMensalidade.carregar()),
        "linhas_valor": linhas_valor,
        "funcoes": Funcao.objects.annotate(total=Count("pessoas", distinct=True)),
        "invernadas": Invernada.objects.annotate(total=Count("pessoas", distinct=True)),
        "url_agenda": request.build_absolute_uri(reverse("core:agenda")),
        "invernadas_agenda": Invernada.objects.all(),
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


class InvernadaForm(EstiloModelForm):
    class Meta:
        model = Invernada
        fields = ["descricao", "idade_minima", "idade_maxima"]
        help_texts = {
            "idade_minima": "Em anos completos. Deixe vazio se não tem limite.",
            "idade_maxima": "Em anos completos. Deixe vazio se não tem limite.",
        }


class InvernadaCriar(CriarView):
    model = Invernada
    form_class = InvernadaForm
    emoji = "💃"
    titulo = "Nova invernada"
    success_url = reverse_lazy("core:configuracoes")


class InvernadaEditar(EditarView):
    model = Invernada
    form_class = InvernadaForm
    emoji = "💃"
    titulo = "Editar invernada"
    success_url = reverse_lazy("core:configuracoes")


class InvernadaExcluir(ExcluirView):
    model = Invernada
    emoji = "💃"
    success_url = reverse_lazy("core:configuracoes")
