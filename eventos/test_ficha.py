"""Ficha de inscrição do evento."""

from datetime import date
from io import BytesIO

import pytest
from django.urls import reverse

from .models import Evento, PessoaEvento

pytestmark = pytest.mark.django_db


@pytest.fixture
def rodeio(invernadas, criar_dancarino):
    evento = Evento.objects.create(
        nome="Rodeio de Vacaria", tipo="RODEIO", data_inicio=date(2027, 5, 21), local="Vacaria"
    )
    ana = criar_dancarino("Ana Lima", invernadas["adulta"])
    ana.cpf, ana.numero_cartao_tradicionalista = "52998224725", "RS-123"
    ana.save()
    beto = criar_dancarino("Beto Souza", invernadas["juvenil"])  # sem CPF nem cartão
    PessoaEvento.objects.create(evento=evento, pessoa=ana)
    PessoaEvento.objects.create(evento=evento, pessoa=beto, invernada=invernadas["juvenil"])
    return evento


def test_excel_da_inscricao(client, rodeio):
    from openpyxl import load_workbook

    resposta = client.get(reverse("eventos:inscricao", args=[rodeio.pk]))
    assert resposta.status_code == 200
    assert "inscricao-rodeio-de-vacaria-2027-05-21.xlsx" in resposta["Content-Disposition"]
    ws = load_workbook(BytesIO(resposta.content)).active
    assert ws["B1"].value == "Ficha de inscrição · Rodeio de Vacaria"
    assert [c.value for c in ws[4]] == [
        "Nº", "Nome", "CPF", "Data de nascimento", "Idade no evento",
        "Cartão tradicionalista", "Invernada",
    ]  # fmt: skip
    ana = [c.value for c in ws[5]]
    assert ana[1:3] == ["Ana Lima", "529.982.247-25"]
    assert ana[4] == 19  # nasceu em 20/05/2008: no dia 21/05/2027 já fez 19
    assert ana[5:] == ["RS-123", "Adulta"]  # sem invernada no evento: a principal
    beto = [c.value for c in ws[6]]
    assert beto[2] is None and beto[5] is None and beto[6] == "Juvenil"
    assert ws["C6"].fill.fgColor.rgb.endswith("FFE4E6")  # o que falta fica em vermelho


def test_detalhe_mostra_quem_esta_sem_dado(client, rodeio):
    html = client.get(reverse("eventos:detalhe", args=[rodeio.pk])).content.decode()
    assert reverse("eventos:inscricao", args=[rodeio.pk]) in html
    assert "data-pendentes-inscricao" in html
    assert "sem CPF e cartão tradicionalista" in html
