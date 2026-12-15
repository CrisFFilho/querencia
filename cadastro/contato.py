"""Para quem mandar uma mensagem de WhatsApp sobre uma pessoa: ela mesma ou um responsável.

Mensagens montadas aqui não levam emoji: o WhatsApp do Windows estraga os que chegam pelo
link (viram um losango com "?").
"""

from dataclasses import dataclass
from urllib.parse import quote

from cobrancas.devedores import numero_whatsapp

from .models import Pessoa


@dataclass
class Contato:
    pessoa: Pessoa
    telefone: str
    responsavel: Pessoa | None = None  # preenchido quando a mensagem vai para o responsável

    @property
    def nome(self) -> str:
        return (self.responsavel or self.pessoa).nome

    @property
    def tem_telefone(self) -> bool:
        return bool(numero_whatsapp(self.telefone))

    def link(self, texto: str) -> str:
        numero = numero_whatsapp(self.telefone)
        return f"https://wa.me/{numero}?text={quote(texto, safe='')}"


def primeiro_nome(nome: str) -> str:
    return nome.split()[0] if nome.strip() else nome


def contato_de(pessoa: Pessoa) -> Contato:
    """O telefone da própria pessoa; sem ele, o de um responsável (o financeiro primeiro).

    Usa pessoa.responsaveis já carregado com prefetch_related, se houver.
    """
    if numero_whatsapp(pessoa.telefone):
        return Contato(pessoa, pessoa.telefone)
    vinculos = sorted(
        pessoa.responsaveis.all(), key=lambda v: (not v.is_responsavel_financeiro, v.pk)
    )
    for v in vinculos:
        if numero_whatsapp(v.responsavel.telefone):
            return Contato(pessoa, v.responsavel.telefone, v.responsavel)
    return Contato(pessoa, "")


def mensagem_parabens(contato: Contato, e_hoje: bool = True) -> str:
    nome = primeiro_nome(contato.pessoa.nome)
    if contato.responsavel:
        quando = "Hoje é" if e_hoje else "Passou o"
        return (
            f"Oi, {primeiro_nome(contato.responsavel.nome)}! {quando} aniversário de {nome}.\n"
            "Manda um abraço nosso: que seja um ano muito especial!\n"
            "Um abraço de todo o pessoal do CTG."
        )
    parabens = "Feliz aniversário" if e_hoje else "Parabéns atrasado pelo aniversário"
    return (
        f"{parabens}, {nome}! Que seja um ano muito especial, cheio de alegria e de dança.\n"
        "Um abraço de todo o pessoal do CTG."
    )
