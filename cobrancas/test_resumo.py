"""Visão geral do que está atrasado: painel, resumo do ano e página da pessoa."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from mensalidades.services import criar_mensalidade

from .devedores import devedor_da_pessoa, resumo_atraso

pytestmark = pytest.mark.django_db


@pytest.fixture
def tres_meses(invernadas, criar_dancarino, monkeypatch):
    """Vini (Juvenil, R$ 30) deve outubro, novembro e dezembro; Ana (Adulta) pagou tudo."""
    vini = criar_dancarino("Vini Rocha", invernadas["juvenil"])
    vini.telefone = "(51) 98888-7777"
    vini.save()
    ana = criar_dancarino("Ana Lima", invernadas["adulta"])
    meses = [criar_mensalidade(date(2026, n, 1)) for n in (10, 11, 12)]
    for m in meses:
        m.linhas.filter(pessoa=ana).update(is_pago=True, data_pagamento=m.data_limite)
    hoje = meses[-1].data_limite + timedelta(days=1)
    monkeypatch.setattr(timezone, "localdate", lambda: hoje)
    return {"vini": vini, "ana": ana, "meses": meses, "hoje": hoje, **invernadas}


def test_resumo_atraso_soma_todos_os_meses(tres_meses):
    resumo = resumo_atraso(tres_meses["hoje"])
    assert resumo.total == Decimal("90")
    assert (resumo.pessoas, resumo.mensalidades, resumo.parcelas) == (1, 3, 0)
    assert resumo_atraso(tres_meses["hoje"], tres_meses["adulta"]).total == 0


def test_devedor_da_pessoa(tres_meses):
    dev = devedor_da_pessoa(tres_meses["vini"], tres_meses["hoje"])
    assert dev.total == Decimal("90")
    assert [d.descricao for d in dev.dividas] == [
        "Mensalidade de outubro/2026",
        "Mensalidade de novembro/2026",
        "Mensalidade de dezembro/2026",
    ]
    assert devedor_da_pessoa(tres_meses["ana"], tres_meses["hoje"]) is None


def test_painel_mostra_o_atraso_de_todos_os_meses(client, tres_meses):
    html = client.get(reverse("core:painel")).content.decode()
    assert "data-atraso" in html
    assert "R$ 90,00" in html
    assert "de meses anteriores (2)" in html


def test_painel_sem_atraso_nao_mostra_o_aviso(client, db):
    assert "data-atraso" not in client.get(reverse("core:painel")).content.decode()


def test_resumo_do_ano(client, tres_meses):
    url = reverse("mensalidades:ano", args=[2026])
    html = client.get(url).content.decode()
    assert "Vini Rocha" in html and "Ana Lima" in html
    assert html.count("⏰") >= 3
    assert "R$ 90,00" in html

    so = client.get(url, {"so": "devendo"}).content.decode()
    assert "Vini Rocha" in so and "Ana Lima" not in so


def test_resumo_do_ano_fora_do_intervalo(client, db):
    assert client.get(reverse("mensalidades:ano", args=[1999])).status_code == 404


def test_pagina_da_pessoa_mostra_os_meses_e_quanto_deve(client, tres_meses):
    html = client.get(reverse("cadastro:detalhe", args=[tres_meses["vini"].pk])).content.decode()
    assert "data-mensalidades-pessoa" in html
    assert "Deve R$ 90,00" in html and "3 pendências" in html
    assert "https://wa.me/5551988887777?text=" in html
    assert "Mensalidade de outubro/2026" in html

    html = client.get(reverse("cadastro:detalhe", args=[tres_meses["ana"].pk])).content.decode()
    assert "data-em-dia" in html and "data-divida" not in html
