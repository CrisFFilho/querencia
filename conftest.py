from datetime import date
from decimal import Decimal

import pytest

from cadastro.models import DANCARINO, Funcao, Invernada, Pessoa, PessoaFuncao, PessoaInvernada
from mensalidades.models import ValorMensalidade


@pytest.fixture
def invernadas(db):
    """Juvenil R$ 30 (+10 como extra) e Adulta R$ 50 (+10 como extra), como no exemplo do doc."""
    juvenil = Invernada.objects.get(descricao="Juvenil")
    adulta = Invernada.objects.get(descricao="Adulta")
    ValorMensalidade.objects.create(
        invernada=juvenil, valor=Decimal("30"), acrescimo_como_extra=Decimal("10")
    )
    ValorMensalidade.objects.create(
        invernada=adulta, valor=Decimal("50"), acrescimo_como_extra=Decimal("10")
    )
    return {"juvenil": juvenil, "adulta": adulta}


@pytest.fixture
def criar_dancarino(db):
    def _criar(nome, *invernadas, principal=None, ativo=True):
        pessoa = Pessoa.objects.create(
            nome=nome, sexo="M", data_nascimento=date(2008, 5, 20), is_ativo=ativo
        )
        PessoaFuncao.objects.create(pessoa=pessoa, funcao=Funcao.objects.get(descricao=DANCARINO))
        principal = principal or invernadas[0]
        for inv in invernadas:
            PessoaInvernada.objects.create(
                pessoa=pessoa, invernada=inv, is_principal=inv == principal
            )
        return pessoa

    return _criar


@pytest.fixture
def congelar(monkeypatch):
    """Para o relógio num dia (e hora): congelar(date(2026, 12, 15)). Vale para now,
    localtime e localdate, que o painel e as telas usam."""
    from datetime import datetime, time

    from django.utils import timezone

    def _congelar(dia, hora=time(10, 0)):
        agora = timezone.make_aware(datetime.combine(dia, hora))
        monkeypatch.setattr(timezone, "now", lambda: agora)

    return _congelar
