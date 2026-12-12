from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from cadastro.models import Pessoa
from cobrancas.forms import CobrancaForm
from cobrancas.models import Cobranca

pytestmark = pytest.mark.django_db


def test_cobranca_externa_dividida_em_parcelas_sem_perder_centavos():
    form = CobrancaForm(
        data={
            "tipo": "EXTERNA",
            "nome_devedor": "Fulano de fora",
            "descricao": "Rifa",
            "valor_total": "100.00",
            "data": "2026-12-01",
            "num_parcelas": "3",
            "primeiro_vencimento": "2026-12-10",
        }
    )
    assert form.is_valid(), form.errors
    cobranca = form.save()
    parcelas = list(cobranca.parcelas.all())
    assert [p.valor for p in parcelas] == [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")]
    assert [p.data_vencimento for p in parcelas] == [
        date(2026, 12, 10),
        date(2027, 1, 10),
        date(2027, 2, 10),
    ]
    assert cobranca.pessoa is None


def test_interna_exige_pessoa():
    form = CobrancaForm(
        data={
            "tipo": "INTERNA",
            "descricao": "Agasalho",
            "valor_total": "80",
            "data": "2026-12-01",
            "num_parcelas": "1",
            "primeiro_vencimento": "2026-12-10",
        }
    )
    assert not form.is_valid()
    assert "pessoa" in form.errors


def test_banco_recusa_pessoa_e_nome_ao_mesmo_tempo():
    pessoa = Pessoa.objects.create(nome="A", sexo="M", data_nascimento=date(2000, 1, 1))
    cobranca = Cobranca(pessoa=pessoa, nome_devedor="Outro", descricao="X", valor_total=1)
    with pytest.raises(ValidationError):
        cobranca.full_clean()
