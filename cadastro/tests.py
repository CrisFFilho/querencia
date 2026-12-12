from datetime import date

import pytest
from django.core.exceptions import ValidationError

from cadastro.forms import PessoaForm
from cadastro.models import DANCARINO, Funcao, Invernada, Pessoa, PessoaInvernada, validar_cpf

pytestmark = pytest.mark.django_db


def _dados(**extra):
    return {"nome": "Ana", "sexo": "F", "data_nascimento": "2010-03-04", "is_ativo": "on", **extra}


def test_dancarino_sem_invernada_nao_salva():
    dancarino = Funcao.objects.get(descricao=DANCARINO)
    form = PessoaForm(data=_dados(funcoes_sel=[dancarino.pk]))
    assert not form.is_valid()
    assert "invernadas_sel" in form.errors


def test_uma_invernada_vira_principal_sozinha():
    juvenil = Invernada.objects.get(descricao="Juvenil")
    form = PessoaForm(data=_dados(invernadas_sel=[juvenil.pk]))
    assert form.is_valid(), form.errors
    pessoa = form.save()
    assert PessoaInvernada.objects.get(pessoa=pessoa).is_principal


def test_duas_invernadas_exigem_principal():
    ids = list(
        Invernada.objects.filter(descricao__in=["Juvenil", "Adulta"]).values_list("pk", flat=True)
    )
    form = PessoaForm(data=_dados(invernadas_sel=ids))
    assert not form.is_valid()
    assert "invernada_principal" in form.errors


def test_trocar_a_principal_atualiza_os_vinculos():
    juvenil = Invernada.objects.get(descricao="Juvenil")
    adulta = Invernada.objects.get(descricao="Adulta")
    dados = _dados(invernadas_sel=[juvenil.pk, adulta.pk], invernada_principal=juvenil.pk)
    pessoa = PessoaForm(data=dados).save()
    dados["invernada_principal"] = adulta.pk
    form = PessoaForm(data=dados, instance=pessoa)
    assert form.is_valid(), form.errors
    form.save()
    principal = PessoaInvernada.objects.get(pessoa=pessoa, is_principal=True)
    assert principal.invernada == adulta


def test_cpf_com_pontuacao_e_salvo_so_com_digitos():
    form = PessoaForm(data=_dados(cpf="529.982.247-25"))
    assert form.is_valid(), form.errors
    assert form.save().cpf == "52998224725"


def test_cpf_invalido_e_recusado():
    with pytest.raises(ValidationError):
        validar_cpf("111.111.111-11")
    form = PessoaForm(data=_dados(cpf="123.456.789-00"))
    assert not form.is_valid()


def test_cpf_vazio_nao_conflita_entre_pessoas():
    Pessoa.objects.create(nome="A", sexo="M", data_nascimento=date(2000, 1, 1), cpf="")
    Pessoa.objects.create(nome="B", sexo="M", data_nascimento=date(2000, 1, 1), cpf="")
    assert Pessoa.objects.filter(cpf__isnull=True).count() == 2
