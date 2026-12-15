from datetime import date, timedelta

from django.contrib import messages
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from cobrancas.devedores import devedor_da_pessoa
from core.invernada import invernada_atual
from core.views_genericas import CriarView, EditarView, ExcluirView
from ensaios.alertas import alertas_de_falta

from .conferencia import cadastros_incompletos, fora_da_faixa
from .forms import PessoaForm, ResponsavelForm
from .models import Funcao, Invernada, Pessoa, PessoaInvernada, PessoaResponsavel


def lista(request):
    q = request.GET.get("q", "").strip()
    invernada = invernada_atual(request)
    funcao_id = request.GET.get("funcao", "")
    status = request.GET.get("status", "ativos")

    pessoas = Pessoa.objects.da_invernada(invernada).prefetch_related(
        "funcoes",
        Prefetch(
            "pessoas_invernada",
            queryset=PessoaInvernada.objects.select_related("invernada").order_by(
                "-is_principal", "invernada_id"
            ),
        ),
    )
    if q:
        digitos = "".join(c for c in q if c.isdigit())
        filtro = Q(nome__icontains=q)
        if digitos:
            filtro |= Q(cpf__contains=digitos)
        pessoas = pessoas.filter(filtro)
    if status == "ativos":
        pessoas = pessoas.filter(is_ativo=True)
    elif status == "inativos":
        pessoas = pessoas.filter(is_ativo=False)
    if funcao_id.isdigit():
        pessoas = pessoas.filter(funcoes__id=funcao_id)

    contexto = {
        "pessoas": pessoas.distinct(),
        "funcoes": Funcao.objects.all(),
        "q": q,
        "funcao_id": funcao_id,
        "status": status,
        "total_ativos": Pessoa.objects.ativos().da_invernada(invernada).count(),
    }
    return render(request, "cadastro/lista.html", contexto)


def _historico(pessoa, limite=8):
    """Últimas alterações do cadastro, legíveis (vêm do simple history)."""
    tipos = {"+": ("✨", "Cadastro criado"), "~": ("✏️", "Alterado"), "-": ("🗑️", "Excluído")}
    nomes = {f.name: f.verbose_name for f in Pessoa._meta.fields}
    itens = []
    registros = list(pessoa.history.all()[:limite])
    for registro in registros:
        emoji, texto = tipos.get(registro.history_type, ("•", "Alteração"))
        campos = []
        anterior = registro.prev_record
        if registro.history_type == "~" and anterior is not None:
            campos = [nomes.get(c, c) for c in registro.diff_against(anterior).changed_fields]
        itens.append(
            {"data": registro.history_date, "emoji": emoji, "texto": texto, "campos": campos}
        )
    return itens


def _meses_da_pessoa(pessoa, hoje):
    """Os 12 meses do ano da pessoa: pago, atrasado, em aberto ou fora do mês."""
    linhas = {
        linha.mensalidade.competencia.month: linha
        for linha in pessoa.mensalidades.filter(
            mensalidade__competencia__year=hoje.year
        ).select_related("mensalidade")
    }
    meses = []
    for n in range(1, 13):
        linha = linhas.get(n)
        if linha is None:
            situacao = None
        elif linha.is_pago:
            situacao = "pago"
        elif linha.mensalidade.data_limite < hoje:
            situacao = "atrasado"
        else:
            situacao = "aberto"
        meses.append({"competencia": date(hoje.year, n, 1), "linha": linha, "situacao": situacao})
    return meses


def conferir(request):
    """Cadastros com dado importante vazio e quem está fora da idade da invernada."""
    invernada = invernada_atual(request)
    hoje = timezone.localdate()
    faixas = fora_da_faixa(hoje, invernada)
    contexto = {
        "incompletos": cadastros_incompletos(invernada),
        "ja_fora": [f for f in faixas if f.ja_esta_fora],
        "vao_sair": [f for f in faixas if not f.ja_esta_fora],
        "ano_que_vem": hoje.year + 1,
        "sem_faixa": not Invernada.objects.exclude(idade_minima=None, idade_maxima=None).exists(),
    }
    return render(request, "cadastro/conferir.html", contexto)


def detalhe(request, pk):
    pessoa = get_object_or_404(Pessoa, pk=pk)
    hoje = timezone.localdate()
    faltas = pessoa.faltas.select_related("ensaio__invernada").order_by("-ensaio__data")
    contexto = {
        "pessoa": pessoa,
        "funcoes": pessoa.funcoes.all(),
        "vinculos": pessoa.pessoas_invernada.select_related("invernada").order_by("-is_principal"),
        "responsaveis": pessoa.responsaveis.select_related("responsavel"),
        "dependentes": pessoa.dependentes.select_related("pessoa"),
        "ano": hoje.year,
        "meses_da_pessoa": _meses_da_pessoa(pessoa, hoje),
        "divida": devedor_da_pessoa(pessoa, hoje),
        "faltas": faltas[:6],
        "alerta_falta": next(iter(alertas_de_falta(hoje, pessoa=pessoa)), None),
        "faltas_90_dias": faltas.filter(
            ensaio__data__gte=hoje - timedelta(days=90), ensaio__data__lte=hoje
        ).count(),
        "cobrancas": [c for c in pessoa.cobrancas.prefetch_related("parcelas") if c.saldo > 0],
        "emprestimos": pessoa.emprestimos_pilcha.filter(data_devolucao__isnull=True).select_related(
            "pilcha"
        ),
        "eventos": pessoa.eventos.order_by("-data_inicio")[:5],
        "historico": _historico(pessoa),
        "form_responsavel": ResponsavelForm(pessoa=pessoa),
    }
    return render(request, "cadastro/detalhe.html", contexto)


class _PessoaFormMixin:
    model = Pessoa
    form_class = PessoaForm
    emoji = "🤠"

    def get_success_url(self):
        return reverse("cadastro:detalhe", args=[self.object.pk])


class PessoaCriar(_PessoaFormMixin, CriarView):
    titulo = "Nova pessoa"
    subtitulo = "Bem-vindo ao galpão! Preencha o que souber, o resto pode ficar para depois."
    mensagem_sucesso = "Pessoa cadastrada! 🎉"

    def get_initial(self):
        # Com uma invernada no seletor, a pessoa nova já vem nela.
        inicial = super().get_initial()
        invernada = invernada_atual(self.request)
        if invernada:
            inicial.update(invernadas_sel=[invernada], invernada_principal=invernada)
        return inicial

    def get_voltar_url(self):
        return reverse("cadastro:lista")


class PessoaEditar(_PessoaFormMixin, EditarView):
    mensagem_sucesso = "Cadastro atualizado! ✨"

    def get_titulo(self):
        return f"Editar {self.object.nome}"


class PessoaExcluir(ExcluirView):
    model = Pessoa
    emoji = "🤠"
    success_url = reverse_lazy("cadastro:lista")


@require_POST
def responsavel_adicionar(request, pk):
    pessoa = get_object_or_404(Pessoa, pk=pk)
    form = ResponsavelForm(request.POST, pessoa=pessoa)
    if form.is_valid():
        form.save()
        messages.success(request, "Responsável adicionado! 👨‍👩‍👧")
    else:
        erros = "; ".join(e for lista in form.errors.values() for e in lista)
        messages.error(request, f"Não deu: {erros}")
    return redirect("cadastro:detalhe", pk=pk)


@require_POST
def responsavel_remover(request, pk, vinculo_pk):
    vinculo = get_object_or_404(PessoaResponsavel, pk=vinculo_pk, pessoa_id=pk)
    vinculo.delete()
    messages.success(request, "Responsável removido.")
    return redirect("cadastro:detalhe", pk=pk)
