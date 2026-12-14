"""Regras do livro-caixa: em qual caixa sugerir, ligar pagamentos e transferir."""

import uuid
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from cobrancas.models import Parcela
from mensalidades.models import MensalidadePessoa
from mensalidades.services import invernada_que_cobra

from .models import Caixa, Lancamento, TipoLancamento

MANTER = object()  # "não mexe no caixa": só acompanha valor/data se já houver lançamento


class LancamentoAutomatico(Exception):
    """Lançamento criado por um pagamento ou transferência: muda-se pela origem."""


def caixa_sugerido(invernada_id) -> Caixa | None:
    """O primeiro caixa ativo da invernada; se ela não tiver, o primeiro de todas."""
    ativos = Caixa.objects.ativos()
    if invernada_id:
        da_invernada = ativos.filter(invernada_id=invernada_id).first()
        if da_invernada:
            return da_invernada
    return ativos.filter(invernada__isnull=True).first()


def sugestao_para(origem, invernada=None) -> Caixa | None:
    """Caixa sugerido para um pagamento.

    Mensalidade: o da invernada que cobra. Parcela: o da invernada que cobra a pessoa;
    se a cobrança é de alguém de fora, o da invernada do seletor.
    """
    if isinstance(origem, MensalidadePessoa):
        return caixa_sugerido(origem.invernada_id)
    pessoa = origem.cobranca.pessoa
    invernada_id = invernada_que_cobra(pessoa) if pessoa else None
    return caixa_sugerido(invernada_id or (invernada.pk if invernada else None))


def _campo(origem) -> str:
    return "mensalidade_pessoa" if isinstance(origem, MensalidadePessoa) else "parcela"


def lancamento_de(origem) -> Lancamento | None:
    if not origem.pk:
        return None
    return Lancamento.objects.filter(**{_campo(origem): origem}).select_related("caixa").first()


def _descricao(origem) -> str:
    if isinstance(origem, MensalidadePessoa):
        return f"Mensalidade {origem.mensalidade.competencia:%m/%Y} · {origem.pessoa.nome}"
    cobranca = origem.cobranca
    return f"{cobranca.descricao} · parcela {origem.numero} · {cobranca.devedor}"


def sincronizar(origem: MensalidadePessoa | Parcela, caixa=MANTER) -> Lancamento | None:
    """Deixa o lançamento de um pagamento igual ao pagamento.

    - não pago (ou caixa=None): apaga o lançamento, se houver;
    - pago com caixa escolhido: cria ou move o lançamento para esse caixa;
    - pago com MANTER: só acompanha valor e data de um lançamento que já existe.
    """
    atual = lancamento_de(origem)
    if not origem.is_pago or not origem.valor or caixa is None:
        if atual:
            atual.delete()
        return None
    if caixa is MANTER:
        if atual is None:
            return None
        caixa = atual.caixa
    lancamento = atual or Lancamento(**{_campo(origem): origem}, tipo=TipoLancamento.ENTRADA)
    lancamento.caixa = caixa
    lancamento.valor = origem.valor
    lancamento.data = origem.data_pagamento or timezone.localdate()
    lancamento.descricao = _descricao(origem)[:200]
    lancamento.save()
    return lancamento


@transaction.atomic
def transferir(origem: Caixa, destino: Caixa, valor: Decimal, data: date, descricao=""):
    """Tira de um caixa e põe no outro: dois lançamentos com a mesma chave."""
    chave = uuid.uuid4()
    texto = descricao.strip() or "Transferência"
    saida = Lancamento.objects.create(
        caixa=origem,
        tipo=TipoLancamento.SAIDA,
        valor=valor,
        data=data,
        descricao=f"{texto} · para {destino.nome}"[:200],
        transferencia=chave,
    )
    entrada = Lancamento.objects.create(
        caixa=destino,
        tipo=TipoLancamento.ENTRADA,
        valor=valor,
        data=data,
        descricao=f"{texto} · de {origem.nome}"[:200],
        transferencia=chave,
    )
    return saida, entrada


@transaction.atomic
def excluir_lancamento(lancamento: Lancamento):
    """Apaga um lançamento manual, ou as duas pontas de uma transferência."""
    if lancamento.transferencia:
        Lancamento.objects.filter(transferencia=lancamento.transferencia).delete()
        return
    if not lancamento.is_manual:
        raise LancamentoAutomatico
    lancamento.delete()


def saldo_ate(caixa: Caixa, antes_de: date) -> Decimal:
    """Saldo do caixa no fim do dia anterior a `antes_de`."""
    dados = caixa.lancamentos.filter(data__lt=antes_de).aggregate(
        entradas=Sum("valor", filter=Q(tipo=TipoLancamento.ENTRADA)),
        saidas=Sum("valor", filter=Q(tipo=TipoLancamento.SAIDA)),
    )
    return caixa.saldo_inicial + (dados["entradas"] or 0) - (dados["saidas"] or 0)


def extrato(caixa: Caixa, inicio: date, fim: date) -> tuple[Decimal, list[Lancamento]]:
    """Lançamentos de [inicio, fim) com o saldo depois de cada um, do mais novo ao mais velho."""
    saldo = saldo_ate(caixa, inicio)
    saldo_anterior = saldo
    linhas = list(
        caixa.lancamentos.filter(data__gte=inicio, data__lt=fim)
        .select_related("mensalidade_pessoa__mensalidade", "parcela")
        .order_by("data", "id")
    )
    for lancamento in linhas:
        saldo += lancamento.valor if lancamento.is_entrada else -lancamento.valor
        lancamento.saldo_depois = saldo
    linhas.reverse()
    return saldo_anterior, linhas
