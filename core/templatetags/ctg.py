from decimal import Decimal

from django import template

from core.visual import AVATARES, CORES, estilo_invernada

register = template.Library()


@register.filter
def brl(valor):
    """Formata como moeda brasileira: 1234.5 -> R$ 1.234,50."""
    if valor in (None, ""):
        return "—"
    valor = Decimal(valor).quantize(Decimal("0.01"))
    inteiro, centavos = f"{abs(valor):.2f}".split(".")
    inteiro = f"{int(inteiro):,}".replace(",", ".")
    sinal = "-" if valor < 0 else ""
    return f"{sinal}R$ {inteiro},{centavos}"


def _descricao(invernada):
    return getattr(invernada, "descricao", invernada) or ""


@register.filter
def inv_emoji(invernada):
    return estilo_invernada(_descricao(invernada))[0]


@register.filter
def inv_cor(invernada):
    return estilo_invernada(_descricao(invernada))[1]


@register.filter
def cor(nome):
    return CORES.get(nome, CORES["emerald"])


@register.filter
def iniciais(nome):
    partes = [p for p in (nome or "").split() if p[:1].isalpha()]
    if not partes:
        return "?"
    if len(partes) == 1:
        return partes[0][:2].upper()
    return (partes[0][0] + partes[-1][0]).upper()


@register.filter
def avatar_cor(pk):
    return CORES[AVATARES[(pk or 0) % len(AVATARES)]]


@register.filter
def porcentagem(parte, total):
    try:
        return round(100 * float(parte) / float(total)) if total else 0
    except (TypeError, ValueError):
        return 0


@register.filter
def nome_curto(nome):
    """Primeiro nome e inicial do último: "Vinícius de Oliveira Arsego" -> "Vinícius A."."""
    partes = (nome or "").split()
    if len(partes) <= 1:
        return nome or ""
    return f"{partes[0]} {partes[-1][0].upper()}."
