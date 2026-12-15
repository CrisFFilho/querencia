from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.db.models import Count, Prefetch, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.views.decorators.http import require_POST

from cadastro.models import PessoaInvernada
from caixas.forms import PagamentoForm
from caixas.services import sincronizar, sugestao_para
from core.invernada import invernada_atual
from core.views_genericas import EditarView, ExcluirView, avisar

from .forms import IncluirPessoaForm, MensalidadeForm, MensalidadePessoaForm
from .models import Mensalidade, MensalidadePessoa
from .services import (
    ErroMensalidade,
    contar_faltantes,
    dancarinos_ativos,
    gerar_mensalidades,
    incluir_faltantes,
    incluir_pessoa,
    meses_ate,
    pendencias_de_cadastro,
)
from .services import gerar_mes as gerar_mes_service


def _resumo(mensalidade, invernada=None):
    """Totais do mês. Com invernada, só das linhas que ela cobra."""
    hoje = timezone.localdate()
    linhas = mensalidade.linhas.all()
    if invernada:
        linhas = linhas.filter(invernada=invernada)
    dados = linhas.aggregate(
        total=Sum("valor"),
        recebido=Sum("valor", filter=Q(is_pago=True)),
        qtd=Count("id"),
        pagas=Count("id", filter=Q(is_pago=True)),
    )
    zero = Decimal("0")
    total, recebido = dados["total"] or zero, dados["recebido"] or zero
    vencidas = 0 if mensalidade.data_limite >= hoje else dados["qtd"] - dados["pagas"]
    return {
        "total": total,
        "recebido": recebido,
        "aberto": total - recebido,
        "qtd": dados["qtd"],
        "pagas": dados["pagas"],
        "abertas": dados["qtd"] - dados["pagas"],
        "vencidas": vencidas,
        "is_vencida": mensalidade.data_limite < hoje,
    }


def _somar_mes(d: date, n: int) -> date:
    mes = d.month - 1 + n
    return date(d.year + mes // 12, mes % 12 + 1, 1)


def _meses_do_ano(ano: int, invernada=None) -> list[dict]:
    """Os 12 meses do ano para a faixa de navegação: gerado ou não, e quanto já foi pago."""
    filtro = Q(linhas__invernada=invernada) if invernada else Q()
    gerados = {
        m.competencia.month: m
        for m in Mensalidade.objects.filter(competencia__year=ano).annotate(
            qtd=Count("linhas", filter=filtro),
            pagas=Count("linhas", filter=filtro & Q(linhas__is_pago=True)),
        )
    }
    return [{"competencia": date(ano, n, 1), "mensalidade": gerados.get(n)} for n in range(1, 13)]


def _navegacao(competencia: date, invernada=None) -> dict:
    hoje = timezone.localdate()
    return {
        "competencia": competencia,
        "hoje": hoje,
        "mes_atual": hoje.replace(day=1),
        "mes_anterior": _somar_mes(competencia, -1),
        "mes_seguinte": _somar_mes(competencia, 1),
        "meses_do_ano": _meses_do_ano(competencia.year, invernada),
    }


def lista(request, ano=None, mes=None):
    """Um mês: o da URL ou o atual. Mês que ainda não foi gerado mostra o botão de gerar."""
    invernada = invernada_atual(request)
    if ano:
        try:
            competencia = date(ano, mes, 1)
        except ValueError:
            raise Http404 from None
    else:
        competencia = timezone.localdate().replace(day=1)
    mensalidade = Mensalidade.objects.filter(competencia=competencia).first()

    if mensalidade is None:
        contexto = {
            **_navegacao(competencia, invernada),
            "pendencias": pendencias_de_cadastro(),
            "nenhuma_gerada": not Mensalidade.objects.exists(),
            "qtd_dancarinos": dancarinos_ativos().count(),
            "tambem_gera": meses_ate(competencia)[:-1],
        }
        return render(request, "mensalidades/lista.html", contexto)

    status = request.GET.get("status", "todas")
    q = request.GET.get("q", "").strip()
    linhas = mensalidade.linhas.select_related(
        "pessoa", "mensalidade", "invernada", "lancamento__caixa"
    ).prefetch_related(
        Prefetch(
            "pessoa__pessoas_invernada",
            queryset=PessoaInvernada.objects.select_related("invernada").order_by("-is_principal"),
        )
    )
    if invernada:
        linhas = linhas.filter(invernada=invernada)
    if status == "abertas":
        linhas = linhas.filter(is_pago=False)
    elif status == "pagas":
        linhas = linhas.filter(is_pago=True)
    if q:
        linhas = linhas.filter(pessoa__nome__icontains=q)

    contexto = {
        "mensalidade": mensalidade,
        "linhas": linhas,
        "resumo": _resumo(mensalidade, invernada),
        "status": status,
        "q": q,
        **_navegacao(competencia, invernada),
        "form_incluir": IncluirPessoaForm(mensalidade=mensalidade, invernada=invernada),
        "faltando": contar_faltantes(mensalidade, invernada),
        "pendencias": pendencias_de_cadastro(),
    }
    return render(request, "mensalidades/lista.html", contexto)


@require_POST
def gerar(request):
    try:
        criadas = gerar_mensalidades()
    except ErroMensalidade as erro:
        messages.error(request, f"Não deu para gerar: {erro}")
        return redirect("mensalidades:lista")
    if criadas:
        nomes = ", ".join(f"{m.competencia:%m/%Y}" for m in criadas)
        messages.success(request, f"Mensalidade gerada: {nomes} 🎉")
    else:
        messages.success(request, "Tudo em dia, nada para gerar 👍")
    return redirect("mensalidades:lista")


def resumo_ano(request, ano):
    """Grade do ano: cada pessoa numa linha, cada mês numa coluna, e quanto cada uma deve."""
    if not 2000 <= ano <= 2100:
        raise Http404
    hoje = timezone.localdate()
    invernada = invernada_atual(request)
    so_devendo = request.GET.get("so") == "devendo"
    linhas = MensalidadePessoa.objects.filter(mensalidade__competencia__year=ano).select_related(
        "pessoa", "mensalidade"
    )
    if invernada:
        linhas = linhas.filter(invernada=invernada)

    pessoas: dict[int, dict] = {}
    por_mes = [{"previsto": Decimal("0"), "recebido": Decimal("0")} for _ in range(12)]
    for linha in linhas:
        mes = linha.mensalidade.competencia.month - 1
        if linha.is_pago:
            situacao = "pago"
        elif linha.mensalidade.data_limite < hoje:
            situacao = "atrasado"
        else:
            situacao = "aberto"
        p = pessoas.setdefault(
            linha.pessoa_id,
            {"pessoa": linha.pessoa, "meses": [None] * 12, "deve": Decimal("0"), "atrasados": 0},
        )
        p["meses"][mes] = {"linha": linha, "situacao": situacao}
        if situacao == "atrasado":
            p["deve"] += linha.valor
            p["atrasados"] += 1
        por_mes[mes]["previsto"] += linha.valor
        if linha.is_pago:
            por_mes[mes]["recebido"] += linha.valor

    lista_pessoas = sorted(pessoas.values(), key=lambda p: p["pessoa"].nome.lower())
    devendo = [p for p in lista_pessoas if p["atrasados"]]
    contexto = {
        "ano": ano,
        "meses": [date(ano, n, 1) for n in range(1, 13)],
        "pessoas": devendo if so_devendo else lista_pessoas,
        "so_devendo": so_devendo,
        "qtd_devendo": len(devendo),
        "total_deve": sum((p["deve"] for p in devendo), Decimal("0")),
        "por_mes": por_mes,
        "total_recebido": sum((m["recebido"] for m in por_mes), Decimal("0")),
        "total_previsto": sum((m["previsto"] for m in por_mes), Decimal("0")),
    }
    return render(request, "mensalidades/ano.html", contexto)


@require_POST
def gerar_mes(request, ano, mes):
    """Gera um mês específico: um passado que faltou ou um futuro, para quem paga adiantado."""
    try:
        competencia = date(ano, mes, 1)
    except ValueError:
        raise Http404 from None
    url = reverse("mensalidades:mes", args=[ano, mes])
    try:
        criadas = gerar_mes_service(competencia)
    except ErroMensalidade as erro:
        messages.error(request, f"Não deu para gerar: {erro}")
        return redirect(url)
    if not criadas:
        nome = date_format(competencia, "F/Y").lower()
        messages.success(request, f"A mensalidade de {nome} já existia 👍")
    else:
        nomes = " e ".join(date_format(m.competencia, "F/Y").lower() for m in criadas)
        qtd = criadas[-1].linhas.count()
        plural = "s" if qtd != 1 else ""
        messages.success(request, f"Mensalidade de {nomes} gerada com {qtd} dançarino{plural} 🎉")
    return redirect(url)


@require_POST
def incluir(request, pk):
    mensalidade = get_object_or_404(Mensalidade, pk=pk)
    form = IncluirPessoaForm(
        request.POST, mensalidade=mensalidade, invernada=invernada_atual(request)
    )
    if form.is_valid():
        try:
            linha = incluir_pessoa(mensalidade, form.cleaned_data["pessoa"])
            messages.success(
                request,
                f"{linha.pessoa} incluído(a) com {linha.valor:.2f} (cobra: {linha.invernada}) 💰",
            )
        except ErroMensalidade as erro:
            messages.error(request, str(erro))
    else:
        messages.error(request, "Escolha uma pessoa.")
    return redirect(_url_mes(mensalidade))


@require_POST
def incluir_todos(request, pk):
    mensalidade = get_object_or_404(Mensalidade, pk=pk)
    try:
        novas = incluir_faltantes(mensalidade, invernada_atual(request))
    except ErroMensalidade as erro:
        messages.error(request, f"Não deu: {erro}")
        return redirect(_url_mes(mensalidade))
    if novas:
        messages.success(request, f"{len(novas)} dançarino(s) incluído(s) no mês 💃")
    else:
        messages.success(request, "Todos os dançarinos já estão neste mês 👍")
    return redirect(_url_mes(mensalidade))


def _url_mes(mensalidade):
    c = mensalidade.competencia
    return reverse("mensalidades:mes", args=[c.year, c.month])


def _render_linha(request, linha, **extra):
    resumo = _resumo(linha.mensalidade, invernada_atual(request))
    contexto = {"linha": linha, "resumo": resumo, "oob": True, **extra}
    return render(request, "mensalidades/_linha.html", contexto)


def linha(request, pk):
    linha = get_object_or_404(
        MensalidadePessoa.objects.select_related("pessoa", "mensalidade", "invernada"), pk=pk
    )
    return _render_linha(request, linha)


def pagar(request, pk):
    linha = get_object_or_404(
        MensalidadePessoa.objects.select_related("pessoa", "mensalidade", "invernada"), pk=pk
    )
    sugestao = sugestao_para(linha)
    if request.method == "POST":
        form = PagamentoForm(request.POST, sugestao=sugestao)
        if form.is_valid():
            linha.is_pago = True
            linha.data_pagamento = form.cleaned_data["data_pagamento"]
            linha.forma_pagamento = form.cleaned_data["forma_pagamento"]
            linha.save()
            sincronizar(linha, form.cleaned_data.get("caixa"))
            resposta = _render_linha(request, linha, brilhar=True)
            return avisar(resposta, f"{linha.pessoa.nome} pagou! 🎉", confete=True)
    else:
        form = PagamentoForm(sugestao=sugestao)
    return _render_linha(request, linha, pagando=True, form=form)


@require_POST
def desfazer(request, pk):
    linha = get_object_or_404(
        MensalidadePessoa.objects.select_related("pessoa", "mensalidade", "invernada"), pk=pk
    )
    linha.is_pago = False
    linha.data_pagamento = None
    linha.forma_pagamento = ""
    linha.save()
    return avisar(_render_linha(request, linha, brilhar=True), "Pagamento desfeito ↩️")


class LinhaEditar(EditarView):
    model = MensalidadePessoa
    form_class = MensalidadePessoaForm
    emoji = "💰"
    mensagem_sucesso = "Mensalidade atualizada!"

    def get_titulo(self):
        return f"{self.object.pessoa} · {self.object.mensalidade}"

    def get_success_url(self):
        return _url_mes(self.object.mensalidade)


class LinhaExcluir(ExcluirView):
    model = MensalidadePessoa
    emoji = "💰"

    def get_success_url(self):
        return _url_mes(self.object.mensalidade)


class MensalidadeEditar(EditarView):
    model = Mensalidade
    form_class = MensalidadeForm
    emoji = "📆"
    mensagem_sucesso = "Mês atualizado!"

    def get_titulo(self):
        return f"Mensalidade de {self.object.competencia:%m/%Y}"

    def get_success_url(self):
        return _url_mes(self.object)


class MensalidadeExcluir(ExcluirView):
    model = Mensalidade
    emoji = "📆"

    def get_success_url(self):
        return reverse("mensalidades:lista")
