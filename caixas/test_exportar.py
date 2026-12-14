"""Extrato do caixa em Excel e na página de impressão (PDF pelo navegador)."""

from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from .models import Caixa, Lancamento

pytestmark = pytest.mark.django_db


@pytest.fixture
def caixa(db):
    caixa = Caixa.objects.create(
        nome="Caixinha do Galpão", tipo="DINHEIRO", saldo_inicial=Decimal("100")
    )
    for data, tipo, valor, descricao in [
        (date(2026, 10, 30), "ENTRADA", "50", "Rifa de outubro"),
        (date(2026, 11, 3), "SAIDA", "30", "Erva e carvão"),
        (date(2026, 11, 8), "ENTRADA", "15.50", "Doação"),
        (date(2026, 12, 1), "ENTRADA", "10", "Dezembro"),
    ]:
        Lancamento.objects.create(
            caixa=caixa, tipo=tipo, valor=Decimal(valor), data=data, descricao=descricao
        )
    return caixa


def _planilha(resposta):
    return load_workbook(BytesIO(resposta.content)).active


def test_excel_do_mes(client, caixa):
    resposta = client.get(reverse("caixas:excel", args=[caixa.pk]), {"mes": "2026-11"})
    assert resposta.status_code == 200
    assert resposta["Content-Type"].startswith("application/vnd.openxmlformats")
    assert 'filename="extrato-caixinha-do-galpao-2026-11.xlsx"' in resposta["Content-Disposition"]

    ws = _planilha(resposta)
    linhas = [r for r in ws.iter_rows(values_only=True)]
    assert linhas[0][0] == "Extrato · Caixinha do Galpão"
    assert "Período: Novembro de 2026" in [r[0] for r in linhas]
    inicio = [r[0] for r in linhas].index("Data")
    corpo = [r for r in linhas[inicio + 1 :]]
    assert corpo[0][1:] == ("Saldo anterior", None, None, None, 150)
    assert corpo[1][1:] == ("Erva e carvão", "Lançamento à mão", None, 30, 120)
    assert corpo[2][1:] == ("Doação", "Lançamento à mão", 15.5, None, 135.5)
    assert corpo[3][1:] == ("Totais do período", None, 15.5, 30, 135.5)
    assert corpo[1][0].date() == date(2026, 11, 3)
    assert len(corpo) == 4


def test_excel_do_ano_inteiro(client, caixa):
    resposta = client.get(reverse("caixas:excel", args=[caixa.pk]), {"ano": "2026"})
    assert "extrato-caixinha-do-galpao-2026.xlsx" in resposta["Content-Disposition"]
    linhas = list(_planilha(resposta).iter_rows(values_only=True))
    inicio = [r[0] for r in linhas].index("Data")
    corpo = linhas[inicio + 1 :]
    assert [r[1] for r in corpo] == [
        "Saldo anterior",
        "Rifa de outubro",
        "Erva e carvão",
        "Doação",
        "Dezembro",
        "Totais do período",
    ]
    assert corpo[0][5] == 100
    assert corpo[-1][3:] == (75.5, 30, 145.5)


def test_periodo_invalido_cai_no_mes_atual(client, caixa):
    resposta = client.get(reverse("caixas:excel", args=[caixa.pk]), {"mes": "abc", "ano": "1"})
    assert resposta.status_code == 200


def test_pagina_de_impressao(client, caixa):
    resposta = client.get(reverse("caixas:imprimir", args=[caixa.pk]), {"mes": "2026-11"})
    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert "Extrato · Caixinha do Galpão" in html
    assert "Novembro de 2026" in html
    assert "Erva e carvão" in html and "Doação" in html
    assert "Rifa de outubro" not in html and "Dezembro<br>" not in html
    assert "R$ 150,00" in html and "R$ 135,50" in html
    assert "window.print()" in html


def test_detalhe_mostra_os_botoes_de_exportar(client, caixa):
    html = client.get(
        reverse("caixas:detalhe", args=[caixa.pk]), {"mes": "2026-11"}
    ).content.decode()
    assert f"/caixas/{caixa.pk}/excel/?mes=2026-11" in html
    assert f"/caixas/{caixa.pk}/imprimir/?ano=2026" in html
