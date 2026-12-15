from django.contrib import messages
from django.db.models import Count, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from cadastro.models import Pessoa
from core.invernada import invernada_atual
from core.views_genericas import CriarView, EditarView, ExcluirView

from .ficha import inscritos
from .forms import EventoForm, InvernadaInteiraForm, ParticipanteForm
from .models import Evento, PessoaEvento


def _da_invernada(participantes, invernada):
    """Quem foi pela invernada ou, sem invernada marcada, quem está nela."""
    if invernada is None:
        return participantes
    return participantes.filter(
        Q(invernada=invernada)
        | Q(invernada__isnull=True, pessoa__in=Pessoa.objects.da_invernada(invernada))
    )


def lista(request):
    # Eventos são do CTG inteiro: aparecem todos. Com o seletor, a contagem é só da invernada.
    hoje = timezone.localdate()
    invernada = invernada_atual(request)
    participacoes = _da_invernada(PessoaEvento.objects.filter(evento=OuterRef("pk")), invernada)
    total = participacoes.values("evento").annotate(n=Count("pk")).values("n")
    eventos = Evento.objects.annotate(total=Coalesce(Subquery(total), 0))
    return render(
        request,
        "eventos/lista.html",
        {
            "proximos": eventos.filter(data_inicio__gte=hoje).order_by("data_inicio"),
            "passados": eventos.filter(data_inicio__lt=hoje)[:30],
            "hoje": hoje,
        },
    )


def detalhe(request, pk):
    evento = get_object_or_404(Evento, pk=pk)
    invernada = invernada_atual(request)
    todos = evento.pessoas_evento.select_related("pessoa", "invernada")
    participantes = _da_invernada(todos, invernada)
    return render(
        request,
        "eventos/detalhe.html",
        {
            "evento": evento,
            "participantes": participantes,
            "pendentes_inscricao": [i for i in inscritos(evento, participantes) if i.faltando],
            "total_geral": todos.count(),
            "form": ParticipanteForm(evento=evento, invernada=invernada),
            "form_invernada": InvernadaInteiraForm(initial={"invernada": invernada}),
            "dias_faltando": (evento.data_inicio - timezone.localdate()).days,
        },
    )


@require_POST
def participante_adicionar(request, pk):
    evento = get_object_or_404(Evento, pk=pk)
    form = ParticipanteForm(request.POST, evento=evento)
    if form.is_valid():
        form.save()
        messages.success(request, f"{form.instance.pessoa} vai junto! 🎉")
    else:
        messages.error(request, "Escolha a pessoa.")
    return redirect("eventos:detalhe", pk=pk)


@require_POST
def participante_invernada(request, pk):
    """Adiciona de uma vez todos os dançarinos ativos de uma invernada."""
    evento = get_object_or_404(Evento, pk=pk)
    form = InvernadaInteiraForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Escolha a invernada.")
        return redirect("eventos:detalhe", pk=pk)
    invernada = form.cleaned_data["invernada"]
    ja_estao = set(evento.pessoas_evento.values_list("pessoa_id", flat=True))
    novos = Pessoa.objects.ativos().filter(invernadas=invernada).exclude(pk__in=ja_estao)
    total = 0
    for pessoa in novos:
        PessoaEvento.objects.create(evento=evento, pessoa=pessoa, invernada=invernada)
        total += 1
    plural = "s" if total != 1 else ""
    messages.success(request, f"{total} pessoa{plural} da {invernada} adicionada{plural} 💃")
    return redirect("eventos:detalhe", pk=pk)


@require_POST
def participante_remover(request, pk, participante_pk):
    get_object_or_404(PessoaEvento, pk=participante_pk, evento_id=pk).delete()
    messages.success(request, "Participante removido.")
    return redirect("eventos:detalhe", pk=pk)


class EventoCriar(CriarView):
    model = Evento
    form_class = EventoForm
    emoji = "🎉"
    titulo = "Novo evento"
    subtitulo = "Rodeio, ENART, FECARS, baile… bora!"
    mensagem_sucesso = "Evento criado! 🎉"

    def get_success_url(self):
        return reverse("eventos:detalhe", args=[self.object.pk])

    def get_voltar_url(self):
        return reverse("eventos:lista")


class EventoEditar(EditarView):
    model = Evento
    form_class = EventoForm
    emoji = "🎉"
    mensagem_sucesso = "Evento atualizado!"

    def get_titulo(self):
        return f"Editar {self.object.nome}"

    def get_success_url(self):
        return reverse("eventos:detalhe", args=[self.object.pk])


class EventoExcluir(ExcluirView):
    model = Evento
    emoji = "🎉"
    success_url = reverse_lazy("eventos:lista")
