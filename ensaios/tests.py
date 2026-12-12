from datetime import date

import pytest
from django.core.exceptions import ValidationError

from cadastro.models import Invernada, Pessoa
from ensaios.models import Ensaio, Falta

pytestmark = pytest.mark.django_db


def test_nao_registra_falta_em_ensaio_que_nao_aconteceu():
    ensaio = Ensaio.objects.create(
        data=date(2026, 12, 1),
        invernada=Invernada.objects.get(descricao="Adulta"),
        is_realizado=False,
    )
    pessoa = Pessoa.objects.create(nome="A", sexo="M", data_nascimento=date(2000, 1, 1))
    with pytest.raises(ValidationError):
        Falta(ensaio=ensaio, pessoa=pessoa).full_clean()
