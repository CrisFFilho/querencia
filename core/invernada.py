"""Seletor global de invernada: quem escolhe "Juvenil" passa a ver só a Juvenil em todas as telas.

A escolha fica na sessão de quem está usando (cada navegador tem a sua). Sem escolha, vale tudo.
"""

from cadastro.models import Invernada, PessoaInvernada

CHAVE_SESSAO = "invernada"


def invernada_atual(request) -> Invernada | None:
    """A invernada escolhida no seletor, ou None para "Todas". Lê o banco uma vez por requisição."""
    if not hasattr(request, "_invernada_atual"):
        sessao = getattr(request, "session", None)
        pk = sessao.get(CHAVE_SESSAO) if sessao is not None else None
        invernada = Invernada.objects.filter(pk=pk).first() if pk else None
        if pk and invernada is None:
            sessao.pop(CHAVE_SESSAO, None)  # a invernada foi excluída: volta para "Todas"
        request._invernada_atual = invernada
    return request._invernada_atual


def escolher(request, invernada: Invernada | None) -> None:
    if invernada is None:
        request.session.pop(CHAVE_SESSAO, None)
    else:
        request.session[CHAVE_SESSAO] = invernada.pk
    request._invernada_atual = invernada


def por_pessoa(queryset, invernada: Invernada | None, campo: str = "pessoa"):
    """Filtra registros de pessoas (cobranças, empréstimos…) pelas que estão na invernada."""
    if invernada is None:
        return queryset
    na_invernada = PessoaInvernada.objects.filter(invernada=invernada).values("pessoa")
    return queryset.filter(**{f"{campo}__in": na_invernada})
