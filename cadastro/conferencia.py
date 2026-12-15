"""Conferência de cadastros: o que falta preencher e quem está fora da idade da invernada.

Veja docs/modelo-de-dados.md, seção "Conferência de cadastros".
"""

from dataclasses import dataclass
from datetime import date

from django.db.models import Prefetch

from .contato import contato_de
from .models import DANCARINO, Invernada, Pessoa, PessoaInvernada, PessoaResponsavel


@dataclass
class Incompleto:
    pessoa: Pessoa
    faltando: list[str]


def _pessoas(invernada: Invernada | None):
    pessoas = (
        Pessoa.objects.ativos()
        .da_invernada(invernada)
        .prefetch_related(
            "funcoes",
            Prefetch(
                "responsaveis",
                queryset=PessoaResponsavel.objects.select_related("responsavel"),
            ),
        )
        .order_by("nome")
    )
    return pessoas


def cadastros_incompletos(invernada: Invernada | None = None) -> list[Incompleto]:
    """Pessoas ativas com dado importante vazio.

    Telefone: vale o da pessoa ou o de um responsável (criança costuma não ter).
    Cartão tradicionalista: só para quem dança (é o que os rodeios pedem).
    """
    resultado = []
    for p in _pessoas(invernada):
        faltando = []
        if not contato_de(p).tem_telefone:
            faltando.append("telefone")
        if not p.cpf:
            faltando.append("CPF")
        dancarino = any(f.descricao == DANCARINO for f in p.funcoes.all())
        if dancarino and not p.numero_cartao_tradicionalista:
            faltando.append("cartão tradicionalista")
        if not (p.contato_emergencia_nome and p.contato_emergencia_telefone):
            faltando.append("contato de emergência")
        if faltando:
            resultado.append(Incompleto(p, faltando))
    return resultado


@dataclass
class ForaDaFaixa:
    pessoa: Pessoa
    invernada: Invernada
    idade: int
    passa_em: date | None  # quando passa da idade máxima (só para quem ainda está dentro)

    @property
    def ja_esta_fora(self) -> bool:
        return self.passa_em is None


def _aniversario(nasc: date, ano: int) -> date:
    try:
        return nasc.replace(year=ano)
    except ValueError:  # 29/02 em ano que não é bissexto
        return date(ano, 3, 1)


def fora_da_faixa(hoje: date, invernada: Invernada | None = None) -> list[ForaDaFaixa]:
    """Quem dança numa invernada fora da idade dela, e quem passa da idade até o fim do ano
    que vem (para planejar a troca de invernada com antecedência)."""
    limite = date(hoje.year + 1, 12, 31)
    vinculos = (
        PessoaInvernada.objects.filter(
            pessoa__is_ativo=True,
            pessoa__funcoes__descricao=DANCARINO,
            invernada__in=Invernada.objects.exclude(idade_minima=None, idade_maxima=None),
        )
        .select_related("pessoa", "invernada")
        .distinct()
        .order_by("invernada_id", "pessoa__nome")
    )
    if invernada:
        vinculos = vinculos.filter(invernada=invernada)
    resultado = []
    for v in vinculos:
        p, inv = v.pessoa, v.invernada
        idade = p.idade_em(hoje)
        if not inv.aceita_idade(idade):
            resultado.append(ForaDaFaixa(p, inv, idade, None))
            continue
        if inv.idade_maxima is not None:
            passa_em = _aniversario(
                p.data_nascimento, p.data_nascimento.year + inv.idade_maxima + 1
            )
            if passa_em <= limite:
                resultado.append(ForaDaFaixa(p, inv, idade, passa_em))
    resultado.sort(key=lambda f: (not f.ja_esta_fora, f.passa_em or hoje, f.pessoa.nome))
    return resultado
