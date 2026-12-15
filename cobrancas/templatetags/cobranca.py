from django import template

from cobrancas.devedores import devedor_da_mensalidade

register = template.Library()


@register.filter
def devedor(linha):
    """A mensalidade em aberto como cobrança pronta: {% with dev=linha|devedor %}."""
    return devedor_da_mensalidade(linha)
