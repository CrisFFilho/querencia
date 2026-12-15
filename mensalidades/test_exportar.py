"""Lista do mês para colher assinatura: CSV e Excel."""

from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse

from core.invernada import CHAVE_SESSAO

from .services import criar_mensalidade

pytestmark = pytest.mark.django_db


@pytest.fixture
def dezembro(invernadas, criar_dancarino):
    criar_dancarino("Beto Souza", invernadas["juvenil"])
    criar_dancarino("Ana Lima", invernadas["adulta"])
    m = criar_mensalidade(date(2026, 12, 1))
    m.linhas.filter(pessoa__nome="Ana Lima").update(
        is_pago=True, data_pagamento=date(2026, 12, 8), forma_pagamento="PIX"
    )
    return m


def _csv(client):
    resposta = client.get(reverse("mensalidades:csv", args=[2026, 12]))
    assert resposta.status_code == 200
    assert resposta["Content-Disposition"] == 'attachment; filename="mensalidades-2026-12.csv"'
    texto = resposta.content.decode("utf-8")
    assert texto.startswith("\ufeff")  # o Excel só acerta os acentos com o BOM
    return [linha.split(";") for linha in texto.lstrip("\ufeff").splitlines()]


def test_csv_em_ordem_de_nome_com_coluna_de_assinatura(client, dezembro):
    linhas = _csv(client)
    assert linhas[0] == ["", "Mensalidade de Dezembro de 2026"]  # na coluna do nome
    assert linhas[1] == ["", "Data limite: 10/12/2026"]
    assert linhas[3] == [
        "Nº", "Nome", "Invernada", "Valor", "Pago", "Data do pagamento", "Assinatura",
    ]  # fmt: skip
    assert linhas[4] == ["1", "Ana Lima", "Adulta", "R$ 50,00", "Sim", "08/12/2026", ""]
    assert linhas[5] == ["2", "Beto Souza", "Juvenil", "R$ 30,00", "Não", "", ""]
    assert ["", "Total", "", "R$ 80,00"] in linhas
    assert ["", "Falta receber", "", "R$ 30,00"] in linhas
    assert ["", "Pagos", "", "1 de 2"] in linhas


def test_csv_so_da_invernada_escolhida(client, dezembro, invernadas):
    sessao = client.session
    sessao[CHAVE_SESSAO] = invernadas["juvenil"].pk
    sessao.save()
    resposta = client.get(reverse("mensalidades:csv", args=[2026, 12]))
    texto = resposta.content.decode()
    assert "Beto Souza" in texto and "Ana Lima" not in texto
    assert "mensalidades-2026-12-juvenil.csv" in resposta["Content-Disposition"]


def test_mes_nao_gerado_ou_invalido(client, dezembro):
    assert client.get(reverse("mensalidades:csv", args=[2026, 11])).status_code == 404
    assert client.get(reverse("mensalidades:excel", args=[2026, 13])).status_code == 404


def test_excel_pronto_para_imprimir(client, dezembro):
    from openpyxl import load_workbook

    resposta = client.get(reverse("mensalidades:excel", args=[2026, 12]))
    assert resposta.status_code == 200
    ws = load_workbook(BytesIO(resposta.content)).active
    assert ws["B1"].value == "Mensalidade de Dezembro de 2026" and ws["A1"].value is None
    assert ws["B4"].value == "Nome" and ws["G4"].value == "Assinatura"
    assert ws["H4"].value is None  # sem a forma de pagamento
    assert ws["B5"].value == "Ana Lima" and ws["E5"].value == "Sim"
    assert ws["D6"].value == Decimal("30") or ws["D6"].value == 30
    assert ws["D6"].number_format == '"R$" #,##0.00'
    assert ws["B5"].font.size == 13
    assert ws.column_dimensions["B"].width >= 35
    assert ws.column_dimensions["G"].width >= 40
    assert ws.page_setup.orientation == "landscape"
    # 2 pessoas: linhas altas; "ajustar a uma página" sempre ligado como garantia
    assert ws.row_dimensions[5].height == ws.row_dimensions[6].height == 30
    assert ws.sheet_properties.pageSetUpPr.fitToPage
    assert (ws.page_setup.fitToWidth, ws.page_setup.fitToHeight) == (1, 1)
    assert ws["B8"].value == "Total" and ws["D11"].value == "1 de 2"


@pytest.mark.parametrize("pessoas", [1, 16, 20, 25, 60])
def test_a_lista_inteira_cabe_numa_folha(pessoas):
    from .exportar import (
        ALTURA_MINIMA,
        ALTURA_UTIL,
        ALTURAS_FIXAS,
        FOLGA,
        TOTAIS,
        altura_das_linhas,
    )

    altura, encolher = altura_das_linhas(pessoas)
    f = ALTURAS_FIXAS
    fixo = f["titulo"] + f["data_limite"] + 2 * f["espaco"] + f["cabecalho"] + TOTAIS * f["total"]
    assert altura >= ALTURA_MINIMA
    if not encolher:
        assert fixo + pessoas * altura + FOLGA <= ALTURA_UTIL
    else:
        assert pessoas * ALTURA_MINIMA + fixo + FOLGA > ALTURA_UTIL  # só encolhe se precisa


def test_botao_exportar_so_com_o_mes_gerado(client, dezembro):
    html = client.get(reverse("mensalidades:mes", args=[2026, 12])).content.decode()
    assert reverse("mensalidades:csv", args=[2026, 12]) in html
    html = client.get(reverse("mensalidades:mes", args=[2026, 11])).content.decode()
    assert "data-exportar" not in html
