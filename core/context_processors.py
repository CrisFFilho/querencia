from django.urls import reverse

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
