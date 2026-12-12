from django.contrib import messages
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_POST

from cadastro.models import Invernada, Pessoa
from core.views_genericas import EditarView, ExcluirView, avisar

from .forms import AbrirEnsaioForm, EnsaioForm
from .models import Ensaio, Falta


def lista(request):
    invernada_id = request.GET.get("invernada", "")
    ensaios = Ensaio.objects.select_related("invernada").annotate(
        total_faltas=Count("faltas"),
        faltas_avisadas=Count("faltas", filter=Q(faltas__is_avisou=True)),
    )
    if invernada_id.isdigit():
        ensaios = ensaios.filter(invernada_id=invernada_id)
    return render(
        request,
        "ensaios/lista.html",
        {
            "ensaios": ensaios[:60],
            "invernadas": Invernada.objects.all(),
            "invernada_id": invernada_id,
            "form": AbrirEnsaioForm(),
        },
    )


@require_POST
def abrir(request):
    form = AbrirEnsaioForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Escolha a data e a invernada do ensaio.")
        return redirect("ensaios:lista")
    ensaio, criado = Ensaio.objects.get_or_create(
        data=form.cleaned_data["data"], invernada=form.cleaned_data["invernada"]
    )
    if criado:
        messages.success(request, "Ensaio aberto! Bora fazer a chamada 💃")
    return redirect("ensaios:chamada", pk=ensaio.pk)


def _participantes(ensaio):
    """Quem está na invernada hoje, mais quem já tem falta nesse ensaio."""
    faltas = {f.pessoa_id: f for f in ensaio.faltas.all()}
    pessoas = (
        Pessoa.objects.filter(
            Q(pessoas_invernada__invernada=ensaio.invernada, is_ativo=True)
            | Q(pk__in=faltas.keys())
        )
        .distinct()
        .order_by("nome")
    )
    return [{"pessoa": p, "falta": faltas.get(p.pk)} for p in pessoas]


def _placar(ensaio):
    participantes = _participantes(ensaio)
    faltas = [p for p in participantes if p["falta"]]
    return {
        "total": len(participantes),
        "presentes": len(participantes) - len(faltas),
        "faltas": len(faltas),
        "avisaram": sum(1 for p in faltas if p["falta"].is_avisou),
    }


def chamada(request, pk):
    ensaio = get_object_or_404(Ensaio.objects.select_related("invernada"), pk=pk)
    return render(
        request,
        "ensaios/chamada.html",
        {"ensaio": ensaio, "participantes": _participantes(ensaio), "placar": _placar(ensaio)},
    )


@require_POST
def marcar(request, pk, pessoa_pk):
    """Marca presente, falta ou falta avisada para uma pessoa (HTMX)."""
    ensaio = get_object_or_404(Ensaio, pk=pk)
    pessoa = get_object_or_404(Pessoa, pk=pessoa_pk)
    estado = request.POST.get("estado")
    if not ensaio.is_realizado:
        return avisar(
            HttpResponse(status=204), "Esse ensaio está marcado como não realizado.", "erro"
        )

    falta = Falta.objects.filter(ensaio=ensaio, pessoa=pessoa).first()
    if estado == "presente":
        if falta:
            falta.delete()
            falta = None
    elif estado in ("faltou", "avisou"):
        avisou = estado == "avisou"
        if falta is None:
            falta = Falta.objects.create(ensaio=ensaio, pessoa=pessoa, is_avisou=avisou)
        elif falta.is_avisou != avisou:
            falta.is_avisou = avisou
            falta.save()

    return render(
        request,
        "ensaios/_linha_chamada.html",
        {
            "ensaio": ensaio,
            "item": {"pessoa": pessoa, "falta": falta},
            "placar": _placar(ensaio),
            "oob": True,
            "brilhar": True,
        },
    )


@require_POST
def motivo(request, pk, pessoa_pk):
    falta = get_object_or_404(Falta, ensaio_id=pk, pessoa_id=pessoa_pk)
    falta.motivo = request.POST.get("motivo", "").strip()
    falta.save()
    return avisar(HttpResponse(status=204), "Motivo salvo ✍️")


@require_POST
def alternar_realizado(request, pk):
    ensaio = get_object_or_404(Ensaio, pk=pk)
    if ensaio.is_realizado and ensaio.faltas.exists():
        messages.error(
            request,
            "Tem faltas registradas. Marque todos como presentes antes de cancelar o ensaio.",
        )
    else:
        ensaio.is_realizado = not ensaio.is_realizado
        ensaio.save()
        messages.success(
            request,
            "Ensaio marcado como realizado 💃"
            if ensaio.is_realizado
            else "Ensaio marcado como não realizado 🌧️",
        )
    return redirect("ensaios:chamada", pk=pk)


class EnsaioEditar(EditarView):
    model = Ensaio
    form_class = EnsaioForm
    emoji = "💃"
    mensagem_sucesso = "Ensaio atualizado!"

    def get_titulo(self):
        return f"Editar ensaio · {self.object}"

    def get_success_url(self):
        return reverse("ensaios:chamada", args=[self.object.pk])


class EnsaioExcluir(ExcluirView):
    model = Ensaio
    emoji = "💃"
    success_url = reverse_lazy("ensaios:lista")
