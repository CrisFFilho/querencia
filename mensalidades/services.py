"""Regras de mensalidade: cálculo do valor de cada dançarino e geração dos meses.

Veja docs/modelo-de-dados.md, seção "Regras".
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from simple_history.utils import bulk_create_with_history

from cadastro.models import Invernada, Pessoa, PessoaInvernada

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
    id: int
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
                v.invernada_id,
                v.invernada.descricao,
                valor.valor,
                valor.acrescimo_como_extra,
                v.is_principal,
            )
        )
    return resultado


def calcular_valor(
    pessoa: Pessoa,
    config: ConfiguracaoMensalidade | None = None,
    valores: dict[int, ValorMensalidade] | None = None,
) -> Decimal:
    return calcular(pessoa, config, valores)[0]


def calcular(
    pessoa: Pessoa,
    config: ConfiguracaoMensalidade | None = None,
    valores: dict[int, ValorMensalidade] | None = None,
) -> tuple[Decimal, int]:
    """Valor da mensalidade e a invernada que cobra (a do valor que a pessoa paga).

    Principal: a principal. Maior/menor: a que deu o valor base. Soma: a principal.
    """
    config = config or ConfiguracaoMensalidade.carregar()
    if valores is None:
        valores = {v.invernada_id: v for v in ValorMensalidade.objects.all()}

    invernadas = _invernadas_da_pessoa(pessoa, valores)
    if not invernadas:
        raise ErroMensalidade(f"{pessoa} não está em nenhuma invernada.")

    regra = config.regra_multiplas_invernadas
    if regra == RegraMultiplasInvernadas.SOMA:
        quem_cobra = next((i for i in invernadas if i.is_principal), invernadas[0])
        return sum((i.valor for i in invernadas), Decimal("0")), quem_cobra.id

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
    return base.valor + sum((i.acrescimo for i in extras), Decimal("0")), base.id


def invernada_que_cobra(pessoa: Pessoa) -> int | None:
    """Pela regra, se der para calcular; senão, a principal (ou a primeira) do cadastro."""
    try:
        return calcular(pessoa)[1]
    except ErroMensalidade:
        vinculo = PessoaInvernada.objects.filter(pessoa=pessoa).order_by("-is_principal", "id")
        return vinculo.values_list("invernada_id", flat=True).first()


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
        linhas = [_nova_linha(mensalidade, p, config, valores) for p in dancarinos_ativos()]
        bulk_create_with_history(linhas, MensalidadePessoa)
    return mensalidade


def _nova_linha(mensalidade, pessoa, config=None, valores=None) -> MensalidadePessoa:
    valor, invernada_id = calcular(pessoa, config, valores)
    return MensalidadePessoa(
        pessoa=pessoa, mensalidade=mensalidade, valor=valor, invernada_id=invernada_id
    )


def meses_pendentes(hoje: date | None = None) -> list[date]:
    """Meses entre a última competência gerada e o mês atual que ainda não existem.

    Meses futuros gerados adiantado (para quem paga antes) não contam: senão, gerar fevereiro
    em dezembro faria a rotina pular janeiro.
    """
    atual = (hoje or timezone.localdate()).replace(day=1)
    ultima = (
        Mensalidade.objects.filter(competencia__lte=atual)
        .order_by("-competencia")
        .values_list("competencia", flat=True)
        .first()
    )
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


def meses_ate(competencia: date, hoje: date | None = None) -> list[date]:
    """O que gerar ao pedir um mês: ele e, se for futuro, os que faltam entre o atual e ele.

    Assim não fica buraco: com fevereiro gerado adiantado, janeiro já existe e a rotina segue
    do último mês até o atual sem pular nada.
    """
    competencia = competencia.replace(day=1)
    atual = (hoje or timezone.localdate()).replace(day=1)
    if competencia <= atual:
        return [competencia]
    existentes = set(
        Mensalidade.objects.filter(competencia__range=(atual, competencia)).values_list(
            "competencia", flat=True
        )
    )
    meses, mes = [], atual
    while mes <= competencia:
        if mes not in existentes:
            meses.append(mes)
        mes = _proximo_mes(mes)
    return meses


def gerar_mes(competencia: date, hoje: date | None = None) -> list[Mensalidade]:
    """Gera o mês pedido (e os que faltam antes dele, se for futuro). Pula o que já existe."""
    criadas = []
    for mes in meses_ate(competencia, hoje):
        try:
            criadas.append(criar_mensalidade(mes))
        except IntegrityError:
            continue
    return criadas


def incluir_pessoa(mensalidade: Mensalidade, pessoa: Pessoa) -> MensalidadePessoa:
    """Inclui uma pessoa numa mensalidade já gerada (ex.: dançarino que entrou no meio do mês)."""
    if MensalidadePessoa.objects.filter(mensalidade=mensalidade, pessoa=pessoa).exists():
        raise ErroMensalidade(f"{pessoa} já está na mensalidade de {mensalidade}.")
    linha = _nova_linha(mensalidade, pessoa)
    linha.save()
    return linha


def faltantes(mensalidade: Mensalidade, invernada: Invernada | None = None) -> list:
    """Linhas (ainda não salvas) dos dançarinos ativos que faltam no mês.

    Com invernada, só os que essa invernada cobra. Pode levantar ErroMensalidade.
    """
    config = ConfiguracaoMensalidade.carregar()
    valores = {v.invernada_id: v for v in ValorMensalidade.objects.all()}
    ja_estao = mensalidade.linhas.values_list("pessoa_id", flat=True)
    pessoas = dancarinos_ativos().exclude(pk__in=ja_estao).da_invernada(invernada)
    linhas = [_nova_linha(mensalidade, p, config, valores) for p in pessoas]
    if invernada is not None:
        linhas = [linha for linha in linhas if linha.invernada_id == invernada.pk]
    return linhas


def contar_faltantes(mensalidade: Mensalidade, invernada: Invernada | None = None) -> int:
    """Para o aviso da tela. Se o cadastro ainda trava o cálculo, conta quem está na invernada."""
    try:
        return len(faltantes(mensalidade, invernada))
    except ErroMensalidade:
        ja_estao = mensalidade.linhas.values_list("pessoa_id", flat=True)
        return dancarinos_ativos().exclude(pk__in=ja_estao).da_invernada(invernada).count()


def incluir_faltantes(
    mensalidade: Mensalidade, invernada: Invernada | None = None
) -> list[MensalidadePessoa]:
    """Inclui no mês os dançarinos ativos que ainda não estão nele, tudo ou nada."""
    with transaction.atomic():
        novas = faltantes(mensalidade, invernada)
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
