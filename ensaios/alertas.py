"""Alerta de faltas: quem está faltando muito, com a mensagem pronta para o WhatsApp.

Entra no alerta quem dança e está ativo e:
- faltou os últimos FALTAS_SEGUIDAS ensaios da invernada (ou invernadas) dele, ou
- tem FALTAS_NO_PERIODO faltas ou mais nos últimos DIAS_DO_PERIODO dias.

Conta todo ensaio que aconteceu até hoje, avisado ou não (quem avisou também não estava lá).
Veja docs/modelo-de-dados.md, seção "Alerta de faltas".
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

from django.db.models import Prefetch

from cadastro.contato import Contato, contato_de, primeiro_nome
from cadastro.models import DANCARINO, Invernada, Pessoa, PessoaInvernada, PessoaResponsavel

from .models import Ensaio, Falta

FALTAS_SEGUIDAS = 3
FALTAS_NO_PERIODO = 3
DIAS_DO_PERIODO = 30
OLHAR_ATRAS = 120  # dias de ensaios considerados para achar a sequência


@dataclass
class AlertaFalta:
    pessoa: Pessoa
    seguidas: int  # faltas seguidas até o último ensaio
    no_periodo: int  # faltas nos últimos DIAS_DO_PERIODO dias
    datas: list[date] = field(default_factory=list)  # das faltas no período, mais nova primeiro
    sem_aviso: int = 0  # das faltas no período, quantas foram sem avisar
    contato: Contato | None = None

    @property
    def resumo(self) -> str:
        if self.seguidas >= FALTAS_SEGUIDAS:
            return f"faltou os últimos {self.seguidas} ensaios seguidos"
        return f"{self.no_periodo} faltas nos últimos {DIAS_DO_PERIODO} dias"

    @property
    def mensagem(self) -> str:
        datas = ", ".join(f"{d:%d/%m}" for d in sorted(self.datas))
        qtd = f"{self.no_periodo} falta{'s' if self.no_periodo != 1 else ''}"
        nome = primeiro_nome(self.pessoa.nome)
        if self.contato and self.contato.responsavel:
            oi = f"Oi, {primeiro_nome(self.contato.responsavel.nome)}! Tudo bem?"
            sobre = f"Sentimos a falta de {nome} nos ensaios"
        else:
            oi = f"Oi, {nome}! Tudo bem?"
            sobre = "Sentimos sua falta nos ensaios"
        if self.no_periodo:
            quanto = f"foram {qtd} nos últimos {DIAS_DO_PERIODO} dias ({datas})"
        else:
            quanto = f"foram os últimos {self.seguidas} ensaios seguidos"
        return (
            f"{oi}\n{sobre}: {quanto}.\n"
            "Está tudo certo? Se precisar de alguma coisa, é só falar com a gente."
        )

    @property
    def link_whatsapp(self) -> str:
        return (self.contato or contato_de(self.pessoa)).link(self.mensagem)


def alertas_de_falta(
    hoje: date, invernada: Invernada | None = None, pessoa: Pessoa | None = None
) -> list[AlertaFalta]:
    inicio = hoje - timedelta(days=OLHAR_ATRAS)
    corte = hoje - timedelta(days=DIAS_DO_PERIODO)
    ensaios = list(
        Ensaio.objects.filter(data__gte=inicio, data__lte=hoje, is_realizado=True).order_by("-data")
    )
    if not ensaios:
        return []
    por_invernada: dict[int, list[Ensaio]] = {}
    for e in ensaios:
        por_invernada.setdefault(e.invernada_id, []).append(e)

    vinculos = PessoaInvernada.objects.filter(
        pessoa__is_ativo=True, pessoa__funcoes__descricao=DANCARINO
    )
    if invernada:
        vinculos = vinculos.filter(invernada=invernada)
    if pessoa:
        vinculos = vinculos.filter(pessoa=pessoa)
    invernadas_da_pessoa: dict[int, set[int]] = {}
    for pessoa_id, invernada_id in vinculos.values_list("pessoa_id", "invernada_id").distinct():
        invernadas_da_pessoa.setdefault(pessoa_id, set()).add(invernada_id)

    faltas = {
        (f.pessoa_id, f.ensaio_id): f
        for f in Falta.objects.filter(
            ensaio__in=ensaios, pessoa_id__in=invernadas_da_pessoa.keys()
        ).select_related("ensaio")
    }

    achados: dict[int, AlertaFalta] = {}
    for pessoa_id, invs in invernadas_da_pessoa.items():
        dela = sorted(
            (e for inv in invs for e in por_invernada.get(inv, [])),
            key=lambda e: e.data,
            reverse=True,
        )
        seguidas = 0
        for e in dela:
            if (pessoa_id, e.pk) not in faltas:
                break
            seguidas += 1
        no_periodo = [
            faltas[(pessoa_id, e.pk)]
            for e in dela
            if e.data >= corte and (pessoa_id, e.pk) in faltas
        ]
        if seguidas >= FALTAS_SEGUIDAS or len(no_periodo) >= FALTAS_NO_PERIODO:
            achados[pessoa_id] = AlertaFalta(
                pessoa=None,
                seguidas=seguidas,
                no_periodo=len(no_periodo),
                datas=[f.ensaio.data for f in no_periodo],
                sem_aviso=sum(1 for f in no_periodo if not f.is_avisou),
            )
    if not achados:
        return []

    pessoas = Pessoa.objects.filter(pk__in=achados).prefetch_related(
        Prefetch("responsaveis", queryset=PessoaResponsavel.objects.select_related("responsavel"))
    )
    for p in pessoas:
        alerta = achados[p.pk]
        alerta.pessoa = p
        alerta.contato = contato_de(p)
    return sorted(achados.values(), key=lambda a: (-a.seguidas, -a.no_periodo, a.pessoa.nome))
