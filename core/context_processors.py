from django.urls import reverse

from cadastro.models import Invernada

from .invernada import invernada_atual
from .visual import CORES, NAVEGACAO


def navegacao(request):
    match = getattr(request, "resolver_match", None)
    atual = match.namespace if match else ""
    if atual == "core" and match.url_name != "painel":
        atual = "configuracoes"
    itens = [
        {
            **item,
            "href": reverse(item["url"]),
            "ativo": item["secao"] == atual,
            "classes_cor": CORES[item["cor"]],
        }
        for item in NAVEGACAO
    ]
    return {"navegacao": itens}


def invernada(request):
    """Seletor global de invernada: a escolhida e as opções do menu."""
    return {
        "invernada_atual": invernada_atual(request),
        "invernadas_menu": Invernada.objects.all(),
    }
