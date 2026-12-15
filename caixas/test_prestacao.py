"""Prestação de contas do mês."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from mensalidades.services import criar_mensalidade

from .models import Caixa

pytestmark = pytest.mark.django_db


def test_prestacao_de_contas(client, invernadas, criar_dancarino, congelar):
    congelar(date(2026, 12, 20))
    criar_dancarino("Ana Lima", invernadas["adulta"])
    criar_dancarino("Beto Souza", invernadas["juvenil"])
    m = criar_mensalidade(date(2026, 12, 1))
    m.linhas.filter(pessoa__nome="Ana Lima").update(is_pago=True, data_pagamento=date(2026, 12, 5))
    Caixa.objects.create(nome="Sicredi", saldo_inicial=Decimal("200"))

    resposta = client.get(reverse("caixas:prestacao"), {"mes": "2026-12"})
    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert "Prestação de contas · Dezembro de 2026" in html
    assert "R$ 80,00" in html and "R$ 50,00" in html  # previsto e recebido
    assert "1 de 2" in html
    assert "Sicredi" in html and "R$ 200,00" in html
    assert "Beto Souza" in html and "Mensalidade de dezembro/2026" in html  # venceu dia 10

    novembro = client.get(reverse("caixas:prestacao"), {"mes": "2026-11"}).content.decode()
    assert "A mensalidade deste mês não foi gerada." in novembro
    assert reverse("caixas:prestacao") in client.get(reverse("caixas:lista")).content.decode()
