"""Agenda em .ics: ensaios, eventos e aniversários."""

from datetime import date, time

import pytest
from django.urls import reverse

from cadastro.models import Pessoa
from ensaios.models import Ensaio
from eventos.models import Evento

from .agenda import _dobrar, calendario

pytestmark = pytest.mark.django_db
HOJE = date(2026, 12, 15)


@pytest.fixture
def agenda(invernadas, criar_dancarino):
    juvenil, adulta = invernadas["juvenil"], invernadas["adulta"]
    Ensaio.objects.create(
        data=date(2026, 12, 18), invernada=adulta, horario=time(23, 0), local="Galpão; fundos"
    )
    Ensaio.objects.create(data=date(2026, 12, 19), invernada=juvenil, is_realizado=False)
    Evento.objects.create(
        nome="Rodeio", tipo="RODEIO", data_inicio=date(2027, 1, 8), data_fim=date(2027, 1, 10)
    )
    criar_dancarino("Ana Lima", adulta)  # 20/05
    criar_dancarino("Beto Souza", juvenil)
    return invernadas


def _eventos(texto):
    return [b for b in texto.split("BEGIN:VEVENT")[1:]]


def test_calendario(agenda):
    ics = calendario(HOJE)
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    ensaio, cancelado, rodeio, *aniversarios = _eventos(ics)
    assert "DTSTART:20261219T020000Z" in ensaio  # 23h em Brasília = 02h UTC
    assert r"LOCATION:Galpão\; fundos" in ensaio
    assert "DTSTART;VALUE=DATE:20261219" in cancelado and "STATUS:CANCELLED" in cancelado
    assert "DTSTART;VALUE=DATE:20270108" in rodeio
    assert "DTEND;VALUE=DATE:20270111" in rodeio  # o fim é exclusivo
    assert len(aniversarios) == 2
    assert "RRULE:FREQ=YEARLY" in aniversarios[0]
    assert "DTSTART;VALUE=DATE:20260520" in aniversarios[0]


def test_filtro_por_invernada(agenda):
    ics = calendario(HOJE, agenda["juvenil"])
    assert "Ensaio da Adulta" not in ics and "Ensaio da Juvenil" in ics
    assert "Beto Souza" in ics and "Ana Lima" not in ics
    assert "Rodeio" in ics  # eventos são de todos


def test_linhas_longas_sao_dobradas():
    linha = "SUMMARY:" + "á" * 80
    dobrada = _dobrar(linha)
    assert all(len(p.encode()) <= 75 for p in dobrada.split("\r\n"))
    assert dobrada.replace("\r\n ", "") == linha


def test_29_de_fevereiro(invernadas):
    Pessoa.objects.create(nome="Bissexto", sexo="M", data_nascimento=date(2008, 2, 29))
    assert "DTSTART;VALUE=DATE:20260228" in calendario(HOJE)


def test_view_baixar_e_assinar(client, agenda):
    resposta = client.get(reverse("core:agenda"), {"baixar": 1})
    assert resposta["Content-Type"] == "text/calendar; charset=utf-8"
    assert resposta["Content-Disposition"].startswith("attachment")
    assert client.get(reverse("core:agenda"))["Content-Disposition"].startswith("inline")
    html = client.get(reverse("core:configuracoes")).content.decode()
    assert "data-agenda" in html and "http://testserver/agenda.ics" in html
