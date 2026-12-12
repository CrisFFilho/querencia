"""Regras de mensalidade: cálculo do valor de cada dançarino e geração dos meses.

Veja docs/modelo-de-dados.md, seção "Regras".
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from simple_history.utils import bulk_create_with_history

from cadastro.models import Pessoa, PessoaInvernada

from .models import (
    ConfiguracaoMensalidade,
    Mensalidade,
    MensalidadePessoa,
    RegraMultiplasInvernadas,
    ValorMensalidade,
)


class ErroMensalidade(Exception):
    """Algo no cadastro impede calcular a mensalidade (mensagem pronta para a tela)."""


@dataclass(frozen=True)
class _Invernada:
    nome: str
    valor: Decimal
    acrescimo: Decimal
    is_principal: bool


def _invernadas_da_pessoa(pessoa: Pessoa, valores: dict[int, ValorMensalidade]) -> list[_Invernada]:
    vinculos = PessoaInvernada.objects.filter(pessoa=pessoa).select_related("invernada")
    resultado = []
    for v in vinculos:
        valor = valores.get(v.invernada_id)
        if valor is None:
            raise ErroMensalidade(
                f"A invernada {v.invernada} não tem valor de mensalidade definido "
                "(veja em Configurações)."
            )
        resultado.append(
            _Invernada(
                v.invernada.descricao, valor.valor, valor.acrescimo_como_extra, v.is_principal
            )
        )
    return resultado


def calcular_valor(
    pessoa: Pessoa,
    config: ConfiguracaoMensalidade | None = None,
    valores: dict[int, ValorMensalidade] | None = None,
) -> Decimal:
    config = config or ConfiguracaoMensalidade.carregar()
    if valores is None:
        valores = {v.invernada_id: v for v in ValorMensalidade.objects.all()}

    invernadas = _invernadas_da_pessoa(pessoa, valores)
    if not invernadas:
        raise ErroMensalidade(f"{pessoa} não está em nenhuma invernada.")

    regra = config.regra_multiplas_invernadas
    if regra == RegraMultiplasInvernadas.SOMA:
        return sum((i.valor for i in invernadas), Decimal("0"))

    if regra == RegraMultiplasInvernadas.PRINCIPAL:
        principais = [i for i in invernadas if i.is_principal]
        if len(principais) != 1:
            raise ErroMensalidade(f"{pessoa} precisa ter exatamente uma invernada principal.")
        base = principais[0]
    elif regra == RegraMultiplasInvernadas.MAIOR:
        # Em caso de empate, fica a principal.
        base = max(invernadas, key=lambda i: (i.valor, i.is_principal))
    else:  # MENOR
        base = min(invernadas, key=lambda i: (i.valor, not i.is_principal))

    extras = [i for i in invernadas if i is not base]
    return base.valor + sum((i.acrescimo for i in extras), Decimal("0"))


def _proximo_mes(d: date) -> date:
    return date(d.year + d.month // 12, d.month % 12 + 1, 1)


def dancarinos_ativos():
    return Pessoa.objects.ativos().dancarinos().order_by("nome")


def criar_mensalidade(
    competencia: date, data_limite: date | None = None, observacao: str = ""
) -> Mensalidade:
    """Cria a mensalidade do mês com uma linha para cada dançarino ativo, tudo ou nada."""
    competencia = competencia.replace(day=1)
    config = ConfiguracaoMensalidade.carregar()
    valores = {v.invernada_id: v for v in ValorMensalidade.objects.all()}
    with transaction.atomic():
        mensalidade = Mensalidade.objects.create(
            competencia=competencia,
            data_limite=data_limite or competencia.replace(day=config.dia_limite),
            observacao=observacao,
        )
        linhas = [
            MensalidadePessoa(
                pessoa=p, mensalidade=mensalidade, valor=calcular_valor(p, config, valores)
            )
            for p in dancarinos_ativos()
        ]
        bulk_create_with_history(linhas, MensalidadePessoa)
    return mensalidade


def meses_pendentes(hoje: date | None = None) -> list[date]:
    """Meses entre a última competência gerada e o mês atual que ainda não existem."""
    atual = (hoje or timezone.localdate()).replace(day=1)
    ultima = Mensalidade.objects.order_by("-competencia").values_list("competencia", flat=True)
    ultima = ultima.first()
    if ultima is None:
        return [atual]
    meses = []
    mes = _proximo_mes(ultima)
    while mes <= atual:
        meses.append(mes)
        mes = _proximo_mes(mes)
    return meses


def gerar_mensalidades(hoje: date | None = None) -> list[Mensalidade]:
    """Gera todos os meses que faltam até o atual. Pode rodar quantas vezes quiser."""
    criadas = []
    for competencia in meses_pendentes(hoje):
        try:
            criadas.append(criar_mensalidade(competencia))
        except IntegrityError:
            # Outro processo gerou esse mês ao mesmo tempo: segue o baile.
            continue
    return criadas


def incluir_pessoa(mensalidade: Mensalidade, pessoa: Pessoa) -> MensalidadePessoa:
    """Inclui uma pessoa numa mensalidade já gerada (ex.: dançarino que entrou no meio do mês)."""
    if MensalidadePessoa.objects.filter(mensalidade=mensalidade, pessoa=pessoa).exists():
        raise ErroMensalidade(f"{pessoa} já está na mensalidade de {mensalidade}.")
    return MensalidadePessoa.objects.create(
        mensalidade=mensalidade, pessoa=pessoa, valor=calcular_valor(pessoa)
    )


def incluir_faltantes(mensalidade: Mensalidade) -> list[MensalidadePessoa]:
    """Inclui no mês todos os dançarinos ativos que ainda não estão nele, tudo ou nada."""
    config = ConfiguracaoMensalidade.carregar()
    valores = {v.invernada_id: v for v in ValorMensalidade.objects.all()}
    ja_estao = mensalidade.linhas.values_list("pessoa_id", flat=True)
    with transaction.atomic():
        novas = [
            MensalidadePessoa(
                pessoa=p, mensalidade=mensalidade, valor=calcular_valor(p, config, valores)
            )
            for p in dancarinos_ativos().exclude(pk__in=ja_estao)
        ]
        bulk_create_with_history(novas, MensalidadePessoa)
    return novas


def pendencias_de_cadastro() -> list[str]:
    """Problemas que vão travar a geração das mensalidades, para avisar no painel."""
    avisos = []
    com_valor = set(ValorMensalidade.objects.values_list("invernada_id", flat=True))
    usadas = (
        PessoaInvernada.objects.filter(pessoa__in=dancarinos_ativos())
        .exclude(invernada_id__in=com_valor)
        .values_list("invernada__descricao", flat=True)
        .distinct()
    )
    for nome in usadas:
        avisos.append(f"A invernada {nome} tem dançarinos, mas está sem valor de mensalidade.")
    for pessoa in dancarinos_ativos().filter(invernadas__isnull=True):
        avisos.append(f"{pessoa} tem a função Dançarino, mas não está em nenhuma invernada.")
    return avisos
