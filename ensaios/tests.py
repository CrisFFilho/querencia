from datetime import date

import pytest
from django.core.exceptions import ValidationError

from cadastro.models import Invernada, Pessoa
from ensaios.forms import EnsaioForm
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


def _ensaio_com_falta():
    ensaio = Ensaio.objects.create(
        data=date(2026, 12, 1), invernada=Invernada.objects.get(descricao="Adulta")
    )
    pessoa = Pessoa.objects.create(nome="A", sexo="M", data_nascimento=date(2000, 1, 1))
    Falta.objects.create(ensaio=ensaio, pessoa=pessoa)
    return ensaio


def _dados_form(ensaio, **extra):
    return {"data": ensaio.data.isoformat(), "invernada": ensaio.invernada_id, **extra}


def test_editar_nao_cancela_ensaio_com_faltas():
    ensaio = _ensaio_com_falta()
    form = EnsaioForm(data=_dados_form(ensaio), instance=ensaio)  # "aconteceu" desmarcado
    assert not form.is_valid()
    assert "is_realizado" in form.errors
    ensaio.refresh_from_db()
    assert ensaio.is_realizado


def test_editar_ensaio_com_faltas_mantendo_realizado():
    ensaio = _ensaio_com_falta()
    form = EnsaioForm(
        data=_dados_form(ensaio, is_realizado="on", observacao="Chuva forte"), instance=ensaio
    )
    assert form.is_valid(), form.errors


def test_editar_cancela_ensaio_sem_faltas():
    ensaio = _ensaio_com_falta()
    ensaio.faltas.all().delete()
    form = EnsaioForm(data=_dados_form(ensaio), instance=ensaio)
    assert form.is_valid(), form.errors
    form.save()
    ensaio.refresh_from_db()
    assert not ensaio.is_realizado
