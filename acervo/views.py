from django.contrib import messages
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.invernada import invernada_atual, por_pessoa
from core.views_genericas import CriarView, EditarView, ExcluirView

from .forms import EmprestimoEditarForm, EmprestimoForm, PilchaForm
from .models import EmprestimoPilcha, Pilcha


def lista(request):
    hoje = timezone.localdate()
    situacao = request.GET.get("situacao", "todas")
    q = request.GET.get("q", "").strip()

    # As pilchas são do CTG: aparecem todas. Com o seletor, "emprestadas" e "atrasadas" mostram
    # só as que estão com pessoas da invernada ("disponíveis" continua sendo de todo mundo).
    invernada = invernada_atual(request)
    abertos = EmprestimoPilcha.objects.filter(data_devolucao__isnull=True)
    aberto = abertos.filter(pilcha=OuterRef("pk"))
    aberto_inv = por_pessoa(aberto, invernada)
    pilchas = Pilcha.objects.annotate(
        emprestada=Exists(aberto),
        atrasada=Exists(aberto.filter(data_devolucao_prevista__lt=hoje)),
        emprestada_inv=Exists(aberto_inv),
        atrasada_inv=Exists(aberto_inv.filter(data_devolucao_prevista__lt=hoje)),
    )
    if q:
        pilchas = pilchas.filter(
            Q(descricao__icontains=q) | Q(tipo__icontains=q) | Q(tamanho__iexact=q)
        )
    if situacao == "disponiveis":
        pilchas = pilchas.filter(emprestada=False)
    elif situacao == "emprestadas":
        pilchas = pilchas.filter(emprestada_inv=True)
    elif situacao == "atrasadas":
        pilchas = pilchas.filter(atrasada_inv=True)

    com_quem = {e.pilcha_id: e for e in abertos.select_related("pessoa")}
    pilchas = list(pilchas)
    for p in pilchas:
        p.aberto = com_quem.get(p.pk)
    return render(
        request,
        "acervo/lista.html",
        {
            "pilchas": pilchas,
            "situacao": situacao,
            "q": q,
            "total": Pilcha.objects.count(),
            "total_emprestadas": por_pessoa(abertos, invernada).count(),
        },
    )


def detalhe(request, pk):
    pilcha = get_object_or_404(Pilcha, pk=pk)
    emprestimos = pilcha.emprestimos.select_related("pessoa")
    aberto = next((e for e in emprestimos if e.data_devolucao is None), None)
    return render(
        request,
        "acervo/detalhe.html",
        {
            "pilcha": pilcha,
            "emprestimos": emprestimos,
            "aberto": aberto,
            "form": None
            if aberto
            else EmprestimoForm(pilcha=pilcha, invernada=invernada_atual(request)),
        },
    )


@require_POST
def emprestar(request, pk):
    pilcha = get_object_or_404(Pilcha, pk=pk)
    form = EmprestimoForm(request.POST, pilcha=pilcha)
    if form.is_valid():
        form.save()
        messages.success(request, f"Pilcha emprestada para {form.instance.pessoa} 👗")
    else:
        erros = "; ".join(e for lista in form.errors.values() for e in lista)
        messages.error(request, f"Não deu: {erros}")
    return redirect("acervo:detalhe", pk=pk)


@require_POST
def devolver(request, pk):
    emprestimo = get_object_or_404(EmprestimoPilcha, pk=pk, data_devolucao__isnull=True)
    emprestimo.data_devolucao = timezone.localdate()
    emprestimo.save()
    messages.success(request, "Pilcha de volta ao acervo! 🎉")
    return redirect("acervo:detalhe", pk=emprestimo.pilcha_id)


class PilchaCriar(CriarView):
    model = Pilcha
    form_class = PilchaForm
    emoji = "👗"
    titulo = "Nova pilcha"
    mensagem_sucesso = "Pilcha no acervo! 👗"

    def get_success_url(self):
        return reverse("acervo:detalhe", args=[self.object.pk])

    def get_voltar_url(self):
        return reverse("acervo:lista")


class PilchaEditar(EditarView):
    model = Pilcha
    form_class = PilchaForm
    emoji = "👗"
    mensagem_sucesso = "Pilcha atualizada!"

    def get_titulo(self):
        return f"Editar {self.object.descricao}"

    def get_success_url(self):
        return reverse("acervo:detalhe", args=[self.object.pk])


class PilchaExcluir(ExcluirView):
    model = Pilcha
    emoji = "👗"
    success_url = reverse_lazy("acervo:lista")


class EmprestimoEditar(EditarView):
    model = EmprestimoPilcha
    form_class = EmprestimoEditarForm
    emoji = "🔁"
    mensagem_sucesso = "Empréstimo atualizado!"

    def get_titulo(self):
        return f"Empréstimo · {self.object.pilcha} → {self.object.pessoa}"

    def get_success_url(self):
        return reverse("acervo:detalhe", args=[self.object.pilcha_id])
