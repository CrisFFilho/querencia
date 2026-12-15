"""Prestação de contas do mês para a patronagem: uma página para imprimir ou salvar em PDF.

Junta mensalidades do mês, parcelas de cobranças que venciam no mês, o movimento de cada
caixa e quem está devendo hoje. Com uma invernada no seletor, só o que é dela.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.shortcuts import render
from django.utils import timezone
from django.utils.formats import date_format

from cobrancas.devedores import devedores
from cobrancas.models import Parcela
from core import invernada as seletor
from core.invernada import invernada_atual
from mensalidades.models import MensalidadePessoa

from .exportar import Periodo, dados_extrato
from .models import Caixa

ZERO = Decimal("0")


@dataclass
class Linha:
    """Previsto, recebido e em aberto de um grupo (uma invernada, as parcelas…)."""

    titulo: str
    qtd: int = 0
    pagas: int = 0
    previsto: Decimal = ZERO
    recebido: Decimal = ZERO

    @property
    def aberto(self) -> Decimal:
        return self.previsto - self.recebido


def _somar(titulo: str, linhas) -> Linha:
    d = linhas.aggregate(
        qtd=Count("id"),
        pagas=Count("id", filter=Q(is_pago=True)),
        previsto=Sum("valor"),
        recebido=Sum("valor", filter=Q(is_pago=True)),
    )
    return Linha(titulo, d["qtd"], d["pagas"], d["previsto"] or ZERO, d["recebido"] or ZERO)


def periodo_do_mes(texto: str, hoje: date) -> Periodo:
    try:
        ano, mes = (int(p) for p in texto.split("-"))
        inicio = date(ano, mes, 1)
    except (ValueError, AttributeError):
        inicio = hoje.replace(day=1)
    fim = date(inicio.year + inicio.month // 12, inicio.month % 12 + 1, 1)
    rotulo = date_format(inicio, "F \\d\\e Y").capitalize()
    return Periodo(inicio, fim, rotulo, f"{inicio:%Y-%m}")


def dados_prestacao(per: Periodo, hoje: date, invernada=None) -> dict:
    # Mensalidades da competência, por invernada que cobra
    linhas_mes = MensalidadePessoa.objects.filter(mensalidade__competencia=per.inicio)
    if invernada:
        linhas_mes = linhas_mes.filter(invernada=invernada)
    por_invernada = []
    for inv_id, nome in (
        linhas_mes.values_list("invernada_id", "invernada__descricao")
        .distinct()
        .order_by("invernada_id")
    ):
        por_invernada.append(
            _somar(nome or "Sem invernada", linhas_mes.filter(invernada_id=inv_id))
        )
    mensalidades = _somar("Total", linhas_mes)

    # Parcelas de cobranças que venciam no mês
    parcelas = seletor.por_pessoa(
        Parcela.objects.filter(data_vencimento__gte=per.inicio, data_vencimento__lt=per.fim),
        invernada,
        "cobranca__pessoa",
    )
    cobrancas = _somar("Parcelas que venciam no mês", parcelas)

    # Caixas: o movimento do mês de cada um (os ativos e os que tiveram movimento)
    caixas = []
    for caixa in Caixa.objects.da_invernada(invernada).select_related("invernada"):
        d = dados_extrato(caixa, per)
        if caixa.is_ativo or d["lancamentos"]:
            caixas.append(d)
    totais_caixas = {
        chave: sum((c[chave] for c in caixas), ZERO)
        for chave in ("saldo_anterior", "entradas", "saidas", "saldo_final")
    }

    # Quem está devendo hoje, somando todos os meses
    lista_devedores = sorted(
        (dev for g in devedores(hoje, invernada) for dev in g.devedores),
        key=lambda d: d.nome.lower(),
    )
    return {
        "periodo": per,
        "invernada": invernada,
        "mensalidades": mensalidades,
        "mensalidades_por_invernada": por_invernada,
        "cobrancas": cobrancas,
        "caixas": caixas,
        "totais_caixas": totais_caixas,
        "devedores": lista_devedores,
        "total_devido": sum((d.total for d in lista_devedores), ZERO),
        "hoje": hoje,
    }


def prestacao(request):
    hoje = timezone.localdate()
    per = periodo_do_mes(request.GET.get("mes", ""), hoje)
    contexto = dados_prestacao(per, hoje, invernada_atual(request))
    contexto["gerado_em"] = timezone.localtime()
    return render(request, "caixas/prestacao.html", contexto)
