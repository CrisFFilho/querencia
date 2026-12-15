"""Alerta de faltas e parabéns no painel."""

from datetime import date, timedelta
from urllib.parse import unquote

import pytest
from django.urls import reverse

from cadastro.models import Pessoa, PessoaResponsavel

from .alertas import alertas_de_falta
from .models import Ensaio, Falta

pytestmark = pytest.mark.django_db
HOJE = date(2026, 12, 15)


@pytest.fixture
def turma(invernadas, criar_dancarino):
    juvenil = invernadas["juvenil"]
    ana = criar_dancarino("Ana Lima", juvenil)
    beto = criar_dancarino("Beto Souza", juvenil)
    ana.telefone = "(51) 99999-1234"
    ana.save()
    # Ensaios toda terça: 24/11, 01/12, 08/12, 15/12 (hoje)
    ensaios = [
        Ensaio.objects.create(data=HOJE - timedelta(weeks=n), invernada=juvenil)
        for n in (3, 2, 1, 0)
    ]
    return {"ana": ana, "beto": beto, "ensaios": ensaios, "juvenil": juvenil}


def _faltou(pessoa, *ensaios, avisou=False):
    for e in ensaios:
        Falta.objects.create(pessoa=pessoa, ensaio=e, is_avisou=avisou)


def test_tres_seguidas(turma):
    _faltou(turma["ana"], *turma["ensaios"][1:])
    [a] = alertas_de_falta(HOJE)
    assert a.pessoa == turma["ana"] and a.seguidas == 3 and a.sem_aviso == 3
    assert a.resumo == "faltou os últimos 3 ensaios seguidos"


def test_tres_no_mes_sem_ser_seguidas(turma):
    e = turma["ensaios"]
    _faltou(turma["beto"], e[0], e[1])
    _faltou(turma["beto"], e[3], avisou=True)
    [a] = alertas_de_falta(HOJE)
    assert a.pessoa == turma["beto"]
    assert (a.seguidas, a.no_periodo, a.sem_aviso) == (1, 3, 2)
    assert a.resumo == "3 faltas nos últimos 30 dias"


def test_duas_faltas_nao_alerta_e_ensaio_cancelado_nao_conta(turma):
    e = turma["ensaios"]
    _faltou(turma["ana"], e[2], e[3])
    Ensaio.objects.filter(pk=e[1].pk).update(is_realizado=False)
    assert alertas_de_falta(HOJE) == []


def test_mensagem_vai_para_o_responsavel_quando_nao_tem_telefone(turma):
    mae = Pessoa.objects.create(
        nome="Clara Souza", sexo="F", data_nascimento=date(1980, 1, 1), telefone="51988887777"
    )
    PessoaResponsavel.objects.create(pessoa=turma["beto"], responsavel=mae)
    _faltou(turma["beto"], *turma["ensaios"][1:])
    [a] = alertas_de_falta(HOJE)
    assert a.mensagem.startswith("Oi, Clara! Tudo bem?\nSentimos a falta de Beto nos ensaios")
    assert "01/12, 08/12, 15/12" in a.mensagem
    assert a.link_whatsapp.startswith("https://wa.me/5551988887777?text=")
    assert all(ord(c) <= 0xFFFF for c in a.mensagem)  # sem emoji


def test_painel_e_pagina_da_pessoa_mostram_o_alerta(client, turma, congelar):
    congelar(HOJE)
    _faltou(turma["ana"], *turma["ensaios"][1:])
    html = client.get(reverse("core:painel")).content.decode()
    assert "data-alertas-falta" in html and "Ana Lima" in html
    assert "https://wa.me/5551999991234?text=" in html
    html = client.get(reverse("cadastro:detalhe", args=[turma["ana"].pk])).content.decode()
    assert "data-alerta-falta" in html and "Faltou os últimos 3 ensaios seguidos" in html


def test_parabens_no_dia_e_depois_nao_antes(client, turma, congelar):
    congelar(HOJE)
    Pessoa.objects.filter(pk=turma["ana"].pk).update(data_nascimento=date(2008, 12, 15))
    Pessoa.objects.filter(pk=turma["beto"].pk).update(data_nascimento=date(2008, 12, 20))
    html = client.get(reverse("core:painel")).content.decode()
    assert html.count("data-parabens") == 1
    assert "Feliz aniversário, Ana!" in unquote(html)
