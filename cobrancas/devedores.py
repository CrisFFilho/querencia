"""Quem está devendo: mensalidades e parcelas vencidas e não pagas, agrupadas por invernada.

- Mensalidade entra na invernada que cobra (a guardada na linha do mês).
- Parcela de cobrança entra na invernada principal da pessoa; com uma invernada no seletor,
  nela. Quem é de fora do CTG fica num grupo próprio (e some quando há invernada no seletor).
- A mensagem de cobrança vai para o responsável financeiro, se a pessoa tiver; senão, para ela.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from urllib.parse import quote

from django.db.models import Prefetch
from django.urls import reverse
from django.utils.formats import date_format

from cadastro.models import Invernada, Pessoa, PessoaInvernada, PessoaResponsavel
from core.invernada import por_pessoa
from core.templatetags.ctg import brl
from core.visual import estilo_invernada
from mensalidades.models import MensalidadePessoa

from .models import Parcela


@dataclass
class Divida:
    descricao: str
    valor: Decimal
    vencimento: date
    url: str
    tipo: str  # "mensalidade" ou "parcela"
    pk: int  # da linha da mensalidade ou da parcela (para dar baixa direto na lista)


@dataclass
class Devedor:
    nome: str
    pessoa: Pessoa | None = None
    telefone: str = ""
    contato: str = ""  # nome de quem recebe a mensagem, quando não é a própria pessoa
    dividas: list[Divida] = field(default_factory=list)

    @property
    def total(self):
        return sum((d.valor for d in self.dividas), Decimal("0"))

    @property
    def link_whatsapp(self):
        numero = numero_whatsapp(self.telefone)
        return f"https://wa.me/{numero}" if numero else "https://wa.me/"

    @property
    def mensagem(self):
        return mensagem_devedor(self)

    @property
    def link_cobrar(self):
        return f"{self.link_whatsapp}?text={quote(self.mensagem, safe='')}"


@dataclass
class Grupo:
    invernada: Invernada | None
    titulo: str
    devedores: list[Devedor] = field(default_factory=list)

    @property
    def total(self):
        return sum((d.total for d in self.devedores), Decimal("0"))

    @property
    def emoji(self):
        return estilo_invernada(self.invernada.descricao)[0] if self.invernada else "🧭"

    @property
    def mensagem(self):
        return mensagem_grupo(self)


def numero_whatsapp(telefone: str) -> str:
    """Só os dígitos, com o 55 do Brasil na frente. Vazio se não parecer um telefone."""
    digitos = re.sub(r"\D", "", telefone or "").lstrip("0")
    if len(digitos) in (10, 11):
        return "55" + digitos
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        return digitos
    return ""


def _primeiro_nome(nome: str) -> str:
    return nome.split()[0] if nome.strip() else nome


def _mes(competencia: date) -> str:
    return date_format(competencia, "F/Y").lower()


def _divida_mensalidade(linha: MensalidadePessoa) -> Divida:
    competencia = linha.mensalidade.competencia
    return Divida(
        descricao=f"Mensalidade de {_mes(competencia)}",
        valor=linha.valor,
        vencimento=linha.mensalidade.data_limite,
        url=reverse("mensalidades:mes", args=[competencia.year, competencia.month]),
        tipo="mensalidade",
        pk=linha.pk,
    )


def _divida_parcela(parcela: Parcela) -> Divida:
    cobranca = parcela.cobranca
    return Divida(
        descricao=f"{cobranca.descricao} (parcela {parcela.numero})",
        valor=parcela.valor,
        vencimento=parcela.data_vencimento,
        url=reverse("cobrancas:detalhe", args=[cobranca.pk]),
        tipo="parcela",
        pk=parcela.pk,
    )


def devedor_da_pessoa(pessoa: Pessoa, hoje: date) -> Devedor | None:
    """Tudo o que a pessoa tem vencido (mensalidades e parcelas), ou None se está em dia."""
    linhas = (
        pessoa.mensalidades.filter(is_pago=False, mensalidade__data_limite__lt=hoje)
        .select_related("mensalidade")
        .order_by("mensalidade__competencia")
    )
    parcelas = Parcela.objects.filter(
        cobranca__pessoa=pessoa, is_pago=False, data_vencimento__lt=hoje
    ).select_related("cobranca")
    dividas = [_divida_mensalidade(linha) for linha in linhas]
    dividas += [_divida_parcela(parcela) for parcela in parcelas]
    if not dividas:
        return None
    dividas.sort(key=lambda d: d.vencimento)
    dev = Devedor(nome=pessoa.nome, pessoa=pessoa, dividas=dividas)
    _preencher_contatos([dev])
    return dev


@dataclass
class ResumoAtraso:
    total: Decimal
    pessoas: int
    mensalidades: int
    parcelas: int


def resumo_atraso(hoje: date, invernada: Invernada | None = None) -> ResumoAtraso:
    """Quanto está vencido somando todos os meses (para o painel)."""
    grupos = devedores(hoje, invernada)
    dividas = [d for g in grupos for dev in g.devedores for d in dev.dividas]
    pessoas = {(dev.pessoa.pk if dev.pessoa else dev.nome) for g in grupos for dev in g.devedores}
    return ResumoAtraso(
        total=sum((d.valor for d in dividas), Decimal("0")),
        pessoas=len(pessoas),
        mensalidades=sum(1 for d in dividas if d.tipo == "mensalidade"),
        parcelas=sum(1 for d in dividas if d.tipo == "parcela"),
    )


def devedor_da_mensalidade(linha: MensalidadePessoa) -> Devedor:
    """Cobrança de uma mensalidade só (o botão "Cobrar" na lista de mensalidades)."""
    dev = Devedor(nome=linha.pessoa.nome, pessoa=linha.pessoa, dividas=[_divida_mensalidade(linha)])
    _preencher_contatos([dev])
    return dev


def devedores(hoje: date, invernada: Invernada | None = None) -> list[Grupo]:
    mensalidades = (
        MensalidadePessoa.objects.filter(is_pago=False, mensalidade__data_limite__lt=hoje)
        .select_related("pessoa", "mensalidade", "invernada")
        .order_by("mensalidade__competencia")
    )
    parcelas = (
        Parcela.objects.filter(is_pago=False, data_vencimento__lt=hoje)
        .select_related("cobranca__pessoa")
        .order_by("data_vencimento", "numero")
    )
    if invernada:
        mensalidades = mensalidades.filter(invernada=invernada)
        parcelas = por_pessoa(parcelas, invernada, "cobranca__pessoa")

    devs: dict[tuple, Devedor] = {}
    chave_grupo: dict[tuple, int | None] = {}  # devedor -> id da invernada (None = sem)

    def _devedor(chave, grupo_id, **dados):
        if chave not in devs:
            devs[chave] = Devedor(**dados)
            chave_grupo[chave] = grupo_id
        return devs[chave]

    for linha in mensalidades:
        p = linha.pessoa
        dev = _devedor(("p", p.pk, linha.invernada_id), linha.invernada_id, nome=p.nome, pessoa=p)
        dev.dividas.append(_divida_mensalidade(linha))

    principais = _invernadas_principais(
        {pa.cobranca.pessoa_id for pa in parcelas if pa.cobranca.pessoa_id}
    )
    for parcela in parcelas:
        cobranca = parcela.cobranca
        if cobranca.pessoa_id:
            grupo_id = invernada.pk if invernada else principais.get(cobranca.pessoa_id)
            chave = ("p", cobranca.pessoa_id, grupo_id)
            dev = _devedor(chave, grupo_id, nome=cobranca.pessoa.nome, pessoa=cobranca.pessoa)
        else:
            chave = ("x", cobranca.nome_devedor.strip().lower(), cobranca.telefone_devedor)
            dev = _devedor(
                chave, "fora", nome=cobranca.nome_devedor, telefone=cobranca.telefone_devedor
            )
        dev.dividas.append(_divida_parcela(parcela))

    _preencher_contatos([d for d in devs.values() if d.pessoa])

    grupos: dict = {}
    for chave, dev in devs.items():
        dev.dividas.sort(key=lambda d: d.vencimento)
        grupos.setdefault(chave_grupo[chave], []).append(dev)

    nomes = Invernada.objects.in_bulk([g for g in grupos if isinstance(g, int)])
    resultado = []
    for inv in sorted(nomes.values(), key=lambda i: i.descricao):
        resultado.append(Grupo(inv, inv.descricao, grupos[inv.pk]))
    if None in grupos:
        resultado.append(Grupo(None, "Sem invernada", grupos[None]))
    if "fora" in grupos:
        resultado.append(Grupo(None, "De fora do CTG", grupos["fora"]))
    for grupo in resultado:
        grupo.devedores.sort(key=lambda d: d.nome.lower())
    return resultado


def _invernadas_principais(pessoa_ids) -> dict[int, int]:
    """Pessoa -> invernada principal (ou a primeira, se nenhuma estiver marcada)."""
    principais: dict[int, int] = {}
    vinculos = PessoaInvernada.objects.filter(pessoa_id__in=pessoa_ids).order_by(
        "-is_principal", "id"
    )
    for v in vinculos:
        principais.setdefault(v.pessoa_id, v.invernada_id)
    return principais


def _preencher_contatos(lista: list[Devedor]) -> None:
    """Telefone de quem recebe a cobrança: o responsável financeiro, se houver; senão, a pessoa."""
    ids = {d.pessoa.pk for d in lista}
    financeiros = Pessoa.objects.filter(pk__in=ids).prefetch_related(
        Prefetch(
            "responsaveis",
            queryset=PessoaResponsavel.objects.filter(is_responsavel_financeiro=True)
            .select_related("responsavel")
            .order_by("id"),
            to_attr="financeiros",
        )
    )
    por_id = {p.pk: p.financeiros for p in financeiros}
    for dev in lista:
        resp = next(iter(por_id.get(dev.pessoa.pk, [])), None)
        if resp:
            dev.contato = resp.responsavel.nome
            dev.telefone = resp.responsavel.telefone
        else:
            dev.telefone = dev.pessoa.telefone


def mensagem_devedor(dev: Devedor) -> str:
    """Mensagem para mandar direto para quem deve (ou para o responsável financeiro).

    Sem emoji: o WhatsApp do Windows estraga emojis que chegam pelo link (viram '�').
    """
    if dev.contato:
        oi = f"Oi, {_primeiro_nome(dev.contato)}! Tudo bem?"
        sobre = f"Passando para lembrar das pendências de {_primeiro_nome(dev.nome)} no CTG:"
    else:
        oi = f"Oi, {_primeiro_nome(dev.nome)}! Tudo bem?"
        sobre = "Passando para lembrar das suas pendências no CTG:"
    linhas = [oi, sobre]
    linhas += [f"• {d.descricao}: {brl(d.valor)}" for d in dev.dividas]
    if len(dev.dividas) > 1:
        linhas.append(f"*Total: {brl(dev.total)}*")
    linhas += ["", "Se já pagou, desconsidere e me avise, por favor. Obrigado!"]
    return "\n".join(linhas)


def mensagem_grupo(grupo: Grupo) -> str:
    """Resumo para o coordenador da invernada saber quem cobrar."""
    titulo = (
        f"*Pendências da {grupo.titulo}*" if grupo.invernada else f"*Pendências: {grupo.titulo}*"
    )
    linhas = [titulo]
    for dev in grupo.devedores:
        partes = []
        qtd_m = sum(1 for d in dev.dividas if d.tipo == "mensalidade")
        qtd_p = len(dev.dividas) - qtd_m
        if qtd_m:
            partes.append(f"{qtd_m} mensalidade{'s' if qtd_m > 1 else ''}")
        if qtd_p:
            partes.append(f"{qtd_p} parcela{'s' if qtd_p > 1 else ''}")
        linhas.append(f"• {dev.nome}: {brl(dev.total)} ({' e '.join(partes)})")
    linhas.append(f"*Total: {brl(grupo.total)}*")
    return "\n".join(linhas)
