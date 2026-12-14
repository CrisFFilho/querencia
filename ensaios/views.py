from django.contrib import messages
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from cadastro.models import Pessoa
from core.invernada import invernada_atual
from core.views_genericas import CriarView, EditarView, ExcluirView, avisar

from .forms import AbrirEnsaioForm, EnsaioForm, HorarioEnsaioForm
from .models import Ensaio, Falta, HorarioEnsaio
from .services import (
    SEMANAS_A_FRENTE,
    aviso_whatsapp,
    gerar_agenda,
    horario_padrao,
    remover_horario,
    reprogramar,
)


def lista(request):
    invernada = invernada_atual(request)
    ensaios = Ensaio.objects.select_related("invernada").annotate(
        total_faltas=Count("faltas"),
        faltas_avisadas=Count("faltas", filter=Q(faltas__is_avisou=True)),
    )
    if invernada:
        ensaios = ensaios.filter(invernada=invernada)
    hoje = timezone.localdate()
    return render(
        request,
        "ensaios/lista.html",
        {
            # Próximos: de hoje em diante, do mais perto para o mais longe.
            "proximos": ensaios.filter(data__gte=hoje).order_by("data", "horario", "invernada_id")[
                :30
            ],
            "passados": ensaios.filter(data__lt=hoje)[:60],
            "form": AbrirEnsaioForm(initial={"invernada": invernada}),
        },
    )


@require_POST
def abrir(request):
    form = AbrirEnsaioForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Escolha a data e a invernada do ensaio.")
        return redirect("ensaios:lista")
    data, invernada = form.cleaned_data["data"], form.cleaned_data["invernada"]
    padrao = horario_padrao(invernada, data)  # já vem com o horário fixo do dia, se tiver
    ensaio, criado = Ensaio.objects.get_or_create(
        data=data,
        invernada=invernada,
        defaults={
            "horario": padrao.horario if padrao else None,
            "local": padrao.local if padrao else "",
        },
    )
    if criado and ensaio.is_futuro:
        messages.success(request, f"Ensaio marcado para {data:%d/%m} 📅")
    elif criado:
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
        {
            "ensaio": ensaio,
            "participantes": _participantes(ensaio),
            "placar": _placar(ensaio),
            "aviso": aviso_whatsapp(ensaio),
        },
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
    if ensaio.is_futuro and estado == "faltou":
        return avisar(
            HttpResponse(status=204),
            "O ensaio ainda não aconteceu: por enquanto, só dá para marcar quem avisou.",
            "erro",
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
            "aviso": aviso_whatsapp(ensaio),
            "oob": True,
            "brilhar": True,
        },
    )


@require_POST
def motivo(request, pk, pessoa_pk):
    falta = get_object_or_404(Falta, ensaio_id=pk, pessoa_id=pessoa_pk)
    falta.motivo = request.POST.get("motivo", "").strip()
    falta.save()
    # Devolve só o aviso do WhatsApp atualizado (o campo usa hx-swap="none"; o oob é aplicado).
    resposta = render(
        request,
        "ensaios/_aviso_conteudo.html",
        {"aviso": aviso_whatsapp(falta.ensaio), "oob": True},
    )
    return avisar(resposta, "Motivo salvo ✍️")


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
        if ensaio.is_futuro:
            texto = "Ensaio de volta na agenda 📅" if ensaio.is_realizado else "Ensaio cancelado 🌧️"
        elif ensaio.is_realizado:
            texto = "Ensaio marcado como realizado 💃"
        else:
            texto = "Ensaio marcado como não realizado 🌧️"
        messages.success(request, texto)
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


# ---------------------------------------------------------------- Horários fixos (Configurações)

URL_HORARIOS = reverse_lazy("core:configuracoes")


def _texto_agenda(criados):
    if not criados:
        return ""
    plural = "s" if len(criados) != 1 else ""
    return (
        f" {len(criados)} ensaio{plural} agendado{plural} nas próximas {SEMANAS_A_FRENTE} semanas."
    )


class HorarioCriar(CriarView):
    model = HorarioEnsaio
    form_class = HorarioEnsaioForm
    emoji = "🗓️"
    titulo = "Novo horário fixo de ensaio"
    subtitulo = (
        f"O sistema cria sozinho os ensaios das próximas {SEMANAS_A_FRENTE} semanas "
        "e vai completando a agenda conforme o tempo passa."
    )
    success_url = URL_HORARIOS

    def get_initial(self):
        inicial = super().get_initial()
        pk = self.request.GET.get("invernada", "")
        inicial["invernada"] = pk if pk.isdigit() else invernada_atual(self.request)
        return inicial

    def form_valid(self, form):
        self.object = form.save()
        criados = gerar_agenda(self.object)
        messages.success(self.request, f"Horário salvo! 🗓️{_texto_agenda(criados)}")
        return redirect(f"{self.success_url}#horarios")


class HorarioEditar(EditarView):
    model = HorarioEnsaio
    form_class = HorarioEnsaioForm
    emoji = "🗓️"
    subtitulo = (
        "Os ensaios futuros deste horário mudam junto. Se trocar o dia, os que ainda não têm "
        "aviso de falta vão para o dia novo."
    )
    success_url = URL_HORARIOS

    def get_titulo(self):
        return f"Editar horário · {self.object}"

    def get_object(self, queryset=None):
        objeto = super().get_object(queryset)
        self._dia_anterior = objeto.dia_semana
        return objeto

    def form_valid(self, form):
        self.object = form.save()
        criados = reprogramar(self.object, self._dia_anterior)
        messages.success(self.request, f"Horário atualizado! ✨{_texto_agenda(criados)}")
        return redirect(f"{self.success_url}#horarios")


class HorarioExcluir(ExcluirView):
    model = HorarioEnsaio
    emoji = "🗓️"
    success_url = URL_HORARIOS

    def form_valid(self, form):
        removidos = remover_horario(self.object)
        extra = f" {removidos} ensaio(s) futuro(s) saíram da agenda." if removidos else ""
        messages.success(self.request, f"Horário excluído.{extra}")
        return redirect(f"{self.success_url}#horarios")
