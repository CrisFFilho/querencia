from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.contrib import messages
from django.db.models import Count, Prefetch, Q
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_POST

from cadastro.models import Invernada, Pessoa, PessoaInvernada
from core.invernada import invernada_atual
from core.views_genericas import CriarView, EditarView, ExcluirView

from .forms import MomentoForm, MusicaForm
from .models import Momento, Musica, Posicao

# Desenho do tablado: laterais a 4% de cada borda e 12 colunas (uma por par) entre elas.
LATERAL = Decimal("4")
PARES = 12


def _colunas():
    largura = (100 - 2 * LATERAL) / PARES
    return [
        {
            "numero": n,
            "centro": float(LATERAL + (n - Decimal("0.5")) * largura),
            "divisa": float(LATERAL + n * largura),
        }
        for n in range(1, PARES + 1)
    ]


def _porcentagem(valor):
    """Lê x ou y vindo da tela: número entre 0 e 100, com duas casas."""
    numero = Decimal(str(valor).replace(",", "."))
    if not numero.is_finite():
        raise InvalidOperation
    numero = min(max(numero, Decimal(0)), Decimal(100))
    return numero.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _com_invernadas(pessoas):
    return pessoas.prefetch_related(
        Prefetch("pessoas_invernada", queryset=PessoaInvernada.objects.only("invernada_id"))
    )


def _marcar_invernadas(pessoas):
    for p in pessoas:
        p.ids_invernadas = " ".join(str(v.invernada_id) for v in p.pessoas_invernada.all())
    return pessoas


def _url_momento(momento):
    return f"{reverse('coreografias:escalacao', args=[momento.musica_id])}?momento={momento.pk}"


def lista(request):
    primeiro = Momento.objects.order_by("ordem", "id").prefetch_related(
        Prefetch("posicoes", queryset=Posicao.objects.select_related("pessoa"))
    )
    musicas = (
        Musica.objects.select_related("invernada")
        .annotate(total_momentos=Count("momentos"))
        .prefetch_related(Prefetch("momentos", queryset=primeiro))
    )
    invernada = invernada_atual(request)
    if invernada:
        # As da invernada e as que são de mais de uma (sem invernada marcada).
        musicas = musicas.filter(Q(invernada=invernada) | Q(invernada__isnull=True))
    for m in musicas:
        m.primeiro = next(iter(m.momentos.all()), None)
    return render(request, "coreografias/lista.html", {"musicas": musicas})


def escalacao(request, pk):
    musica = get_object_or_404(Musica, pk=pk)
    momentos = list(musica.momentos.prefetch_related("posicoes"))
    if not momentos:
        momentos = [musica.novo_momento()]
    atual = next((m for m in momentos if str(m.pk) == request.GET.get("momento")), momentos[0])

    # Todo mundo que pode aparecer: dançarinos ativos e quem já está em algum momento.
    posicionados = {p.pessoa_id for m in momentos for p in m.posicoes.all()}
    pessoas = _marcar_invernadas(
        _com_invernadas(
            Pessoa.objects.filter(
                Q(pk__in=posicionados) | Q(pk__in=Pessoa.objects.ativos().dancarinos())
            ).order_by("nome")
        )
    )
    no_tablado = {p.pessoa_id: p for p in atual.posicoes.all()}
    tablado = [(p, no_tablado[p.pk]) for p in pessoas if p.pk in no_tablado]
    banco = [p for p in pessoas if p.pk not in no_tablado]
    ids_com_gente = {int(i) for p in pessoas for i in p.ids_invernadas.split()}
    # O banco já abre filtrado: pela invernada da música ou, se ela não tiver, pela do seletor.
    sugerida = musica.invernada_id or getattr(invernada_atual(request), "pk", None)

    dados = {
        "atual": atual.pk,
        "momentos": [
            {
                "id": m.pk,
                "descricao": m.descricao,
                "posicoes": {p.pessoa_id: [float(p.x), float(p.y)] for p in m.posicoes.all()},
            }
            for m in momentos
        ],
    }
    colunas = _colunas()
    return render(
        request,
        "coreografias/escalacao.html",
        {
            "musica": musica,
            "momentos": momentos,
            "atual": atual,
            "tablado": tablado,
            "banco": banco,
            "invernadas": Invernada.objects.filter(pk__in=ids_com_gente),
            "filtro_banco": sugerida if sugerida in ids_com_gente else None,
            "colunas": colunas,
            "centros": " ".join(str(c["centro"]) for c in colunas),
            "lateral": float(LATERAL),
            "dados": dados,
        },
    )


@require_POST
def posicionar(request, pk):
    momento = get_object_or_404(Momento, pk=pk)
    pessoa = get_object_or_404(Pessoa, pk=request.POST.get("pessoa") or 0)
    try:
        x, y = _porcentagem(request.POST["x"]), _porcentagem(request.POST["y"])
    except (KeyError, InvalidOperation, ValueError):
        return HttpResponseBadRequest("Posição inválida.")
    Posicao.objects.update_or_create(momento=momento, pessoa=pessoa, defaults={"x": x, "y": y})
    return HttpResponse(status=204)


@require_POST
def remover(request, pk):
    posicao = Posicao.objects.filter(momento_id=pk, pessoa_id=request.POST.get("pessoa") or 0)
    for p in posicao:  # um a um, para o histórico registrar
        p.delete()
    return HttpResponse(status=204)


@require_POST
def limpar(request, pk):
    momento = get_object_or_404(Momento, pk=pk)
    for p in momento.posicoes.all():
        p.delete()
    messages.success(request, f"{momento.descricao}: todo mundo de volta ao banco 🪑")
    return redirect(_url_momento(momento))


@require_POST
def momento_criar(request, pk):
    musica = get_object_or_404(Musica, pk=pk)
    copiar_de = musica.momentos.filter(pk=request.POST.get("copiar") or 0).first()
    momento = musica.novo_momento(copiar_de=copiar_de)
    texto = "com as posições do anterior" if copiar_de else "com o tablado vazio"
    messages.success(request, f"{momento.descricao} criado, {texto} ✨")
    return redirect(_url_momento(momento))


class MomentoEditar(EditarView):
    model = Momento
    form_class = MomentoForm
    emoji = "🎬"
    mensagem_sucesso = "Momento renomeado!"

    def get_titulo(self):
        return f"{self.object.musica} · {self.object.descricao}"

    def get_success_url(self):
        return _url_momento(self.object)


class MomentoExcluir(ExcluirView):
    model = Momento
    emoji = "🎬"
    mensagem_sucesso = "Momento excluído."

    def get_success_url(self):
        return reverse("coreografias:escalacao", args=[self.object.musica_id])

    def form_valid(self, form):
        if self.object.musica.momentos.count() == 1:
            messages.error(self.request, "A música precisa de pelo menos um momento.")
            return redirect(_url_momento(self.object))
        return super().form_valid(form)


class MusicaCriar(CriarView):
    model = Musica
    form_class = MusicaForm
    emoji = "🎶"
    titulo = "Nova música"
    subtitulo = "Depois é só arrastar os dançarinos para o tablado."
    mensagem_sucesso = "Música criada! Hora de montar o tablado 🎶"
    success_url = reverse_lazy("coreografias:lista")

    def get_initial(self):
        return {**super().get_initial(), "invernada": invernada_atual(self.request)}

    def get_success_url(self):
        return reverse("coreografias:escalacao", args=[self.object.pk])

    def form_valid(self, form):
        resposta = super().form_valid(form)
        self.object.novo_momento()
        return resposta


class MusicaEditar(EditarView):
    model = Musica
    form_class = MusicaForm
    emoji = "🎶"
    mensagem_sucesso = "Música atualizada!"

    def get_titulo(self):
        return f"Editar {self.object.descricao}"

    def get_success_url(self):
        return reverse("coreografias:escalacao", args=[self.object.pk])


class MusicaExcluir(ExcluirView):
    model = Musica
    emoji = "🎶"
    mensagem_sucesso = "Música excluída."
    success_url = reverse_lazy("coreografias:lista")
