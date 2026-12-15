"""Quem está devendo: mensalidades e parcelas vencidas, por invernada, com mensagens prontas."""

import json
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import unquote

import pytest
from django.urls import reverse

from cadastro.models import Pessoa, PessoaResponsavel
from core.invernada import CHAVE_SESSAO
from mensalidades.services import gerar_mensalidades

from .devedores import devedores, numero_whatsapp
from .models import Cobranca, Parcela

pytestmark = pytest.mark.django_db


@pytest.fixture
def cenario(invernadas, criar_dancarino):
    """Beto (Juvenil) e Ana (Adulta) com a mensalidade de dezembro vencida; Ana paga a dela."""
    juvenil, adulta = invernadas["juvenil"], invernadas["adulta"]
    beto = criar_dancarino("Beto Souza", juvenil)
    ana = criar_dancarino("Ana Lima", adulta)
    beto.telefone = "(51) 99999-1234"
    beto.save()
    mensalidade = gerar_mensalidades(date(2026, 12, 5))[-1]
    depois = mensalidade.data_limite + timedelta(days=1)
    return {
        "juvenil": juvenil,
        "adulta": adulta,
        "beto": beto,
        "ana": ana,
        "mensalidade": mensalidade,
        "depois": depois,
    }


def _parcela(cobranca, numero, valor, vencimento, pago=False):
    return Parcela.objects.create(
        cobranca=cobranca,
        numero=numero,
        valor=Decimal(valor),
        data_vencimento=vencimento,
        is_pago=pago,
    )


def test_so_entra_o_que_venceu_e_nao_foi_pago(cenario):
    m = cenario["mensalidade"]
    assert devedores(m.data_limite) == []  # no dia limite ainda não venceu
    m.linhas.filter(pessoa=cenario["ana"]).update(is_pago=True)

    grupos = devedores(cenario["depois"])
    assert [g.titulo for g in grupos] == ["Juvenil"]
    [beto] = grupos[0].devedores
    assert beto.nome == "Beto Souza"
    assert beto.total == Decimal("30")
    assert beto.dividas[0].descricao == "Mensalidade de dezembro/2026"


def test_parcelas_vao_para_a_invernada_principal_e_de_fora_tem_grupo_proprio(cenario):
    depois = cenario["depois"]
    interna = Cobranca.objects.create(
        pessoa=cenario["ana"], descricao="Pilcha", valor_total=Decimal("90")
    )
    _parcela(interna, 1, "45", depois - timedelta(days=5))
    _parcela(interna, 2, "45", depois + timedelta(days=25))  # ainda não venceu
    externa = Cobranca.objects.create(
        nome_devedor="Seu Zé",
        telefone_devedor="51988887777",
        descricao="Janta",
        valor_total=Decimal("20"),
    )
    _parcela(externa, 1, "20", depois - timedelta(days=1))

    grupos = {g.titulo: g for g in devedores(depois)}
    assert list(grupos) == ["Adulta", "Juvenil", "De fora do CTG"]
    [ana] = grupos["Adulta"].devedores
    assert [d.descricao for d in ana.dividas] == [
        "Pilcha (parcela 1)",
        "Mensalidade de dezembro/2026",
    ]
    assert ana.total == Decimal("95")
    [ze] = grupos["De fora do CTG"].devedores
    assert ze.link_whatsapp == "https://wa.me/5551988887777"


def test_com_invernada_no_seletor_so_ela_e_some_quem_e_de_fora(cenario):
    externa = Cobranca.objects.create(
        nome_devedor="Seu Zé", descricao="Janta", valor_total=Decimal("20")
    )
    _parcela(externa, 1, "20", cenario["depois"] - timedelta(days=1))
    grupos = devedores(cenario["depois"], cenario["juvenil"])
    assert [g.titulo for g in grupos] == ["Juvenil"]
    assert [d.nome for d in grupos[0].devedores] == ["Beto Souza"]


def test_mensagem_vai_para_o_responsavel_financeiro(cenario):
    mae = Pessoa.objects.create(
        nome="Clara Souza", sexo="F", data_nascimento=date(1980, 1, 1), telefone="51 98765-4321"
    )
    PessoaResponsavel.objects.create(
        pessoa=cenario["beto"], responsavel=mae, parentesco="mãe", is_responsavel_financeiro=True
    )
    [juvenil] = [g for g in devedores(cenario["depois"]) if g.titulo == "Juvenil"]
    [beto] = juvenil.devedores
    assert beto.contato == "Clara Souza"
    assert beto.link_whatsapp == "https://wa.me/5551987654321"
    assert beto.mensagem.startswith(
        "Oi, Clara! Tudo bem?\nPassando para lembrar das pendências de Beto"
    )
    assert "• Mensalidade de dezembro/2026: R$ 30,00" in beto.mensagem
    assert "*Pendências da Juvenil*" in juvenil.mensagem
    assert "• Beto Souza: R$ 30,00 (1 mensalidade)" in juvenil.mensagem


def test_sem_responsavel_a_mensagem_e_para_a_propria_pessoa(cenario):
    [beto] = [g for g in devedores(cenario["depois"]) if g.titulo == "Juvenil"][0].devedores
    assert beto.contato == ""
    assert beto.link_whatsapp == "https://wa.me/5551999991234"
    assert "suas pendências" in beto.mensagem


@pytest.mark.parametrize(
    ("telefone", "esperado"),
    [
        ("(51) 99999-1234", "5551999991234"),
        ("51 3333-4444", "555133334444"),
        ("+55 51 99999-1234", "5551999991234"),
        ("051 99999-1234", "5551999991234"),
        ("9999-1234", ""),
        ("", ""),
    ],
)
def test_numero_do_whatsapp(telefone, esperado):
    assert numero_whatsapp(telefone) == esperado


def test_pagina_abre_e_traz_os_botoes(client, cenario, monkeypatch):
    from django.utils import timezone

    monkeypatch.setattr(timezone, "localdate", lambda: cenario["depois"])
    resposta = client.get(reverse("cobrancas:devedores"))
    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert "Beto Souza" in html and "Ana Lima" in html
    assert "https://wa.me/5551999991234?text=" in html
    assert "Oi, Beto!" in unquote(html)

    sessao = client.session
    sessao[CHAVE_SESSAO] = cenario["adulta"].pk
    sessao.save()
    html = client.get(reverse("cobrancas:devedores")).content.decode()
    assert "Ana Lima" in html and "Beto Souza" not in html


def test_pagina_vazia(client, db):
    resposta = client.get(reverse("cobrancas:devedores"))
    assert "Ninguém está devendo" in resposta.content.decode()


def test_mensagens_sem_emoji_porque_o_whatsapp_do_windows_estraga(cenario):
    """Emoji fora do plano básico (como 🐎) chega como '�' quando o texto vai pelo link."""
    for grupo in devedores(cenario["depois"]):
        textos = [grupo.mensagem] + [d.mensagem for d in grupo.devedores]
        for texto in textos:
            assert all(ord(c) <= 0xFFFF for c in texto), texto


def test_botao_cobrar_na_lista_de_mensalidades(client, cenario):
    m = cenario["mensalidade"]
    m.linhas.filter(pessoa=cenario["ana"]).update(is_pago=True)
    url = reverse("mensalidades:mes", args=[m.competencia.year, m.competencia.month])
    html = client.get(url).content.decode()
    assert html.count("🟢 Cobrar") == 1  # só a do Beto, que está em aberto
    assert "https://wa.me/5551999991234?text=Oi%2C%20Beto%21" in html
    assert "Mensalidade de dezembro/2026" in unquote(html)


# ---------------------------------------------------------------- "Pagou!" direto na lista


def _url_pagar(tipo, pk):
    return reverse("cobrancas:devedores_pagar", args=[tipo, pk])


def test_pagou_abre_o_formulario_com_o_caixa_sugerido(client, cenario):
    from caixas.models import Caixa

    cx = Caixa.objects.create(nome="Sicredi Juvenil", invernada=cenario["juvenil"])
    linha = cenario["mensalidade"].linhas.get(pessoa=cenario["beto"])
    html = client.get(_url_pagar("mensalidade", linha.pk)).content.decode()
    assert 'name="data_pagamento"' in html and 'name="forma_pagamento"' in html
    assert f'value="{cx.pk}" selected' in html
    assert f'hx-target="#pagar-mensalidade-{linha.pk}"' in html


def test_pagou_mensalidade_lanca_no_caixa_e_atualiza_a_lista(client, cenario, monkeypatch):
    from django.utils import timezone

    from caixas.models import Caixa

    monkeypatch.setattr(timezone, "localdate", lambda: cenario["depois"])
    cx = Caixa.objects.create(nome="Sicredi Juvenil", invernada=cenario["juvenil"])
    linha = cenario["mensalidade"].linhas.get(pessoa=cenario["beto"])
    resposta = client.post(
        _url_pagar("mensalidade", linha.pk),
        {"caixa": cx.pk, "forma_pagamento": "PIX", "data_pagamento": "2026-12-11"},
    )
    linha.refresh_from_db()
    assert linha.is_pago and linha.forma_pagamento == "PIX"
    assert linha.data_pagamento == date(2026, 12, 11)
    assert linha.lancamento.caixa == cx and linha.lancamento.valor == Decimal("30")
    assert resposta["HX-Retarget"] == "#devedores-conteudo"
    assert resposta["HX-Reselect"] == "#devedores-conteudo"
    assert "Beto Souza pagou!" in resposta["HX-Trigger"]
    html = resposta.content.decode()
    assert 'id="devedores-conteudo"' in html
    assert "Beto Souza" not in html and "Ana Lima" in html


def test_pagou_parcela(client, cenario):
    cobranca = Cobranca.objects.create(
        pessoa=cenario["ana"], descricao="Pilcha", valor_total=Decimal("45")
    )
    parcela = _parcela(cobranca, 1, "45", cenario["depois"] - timedelta(days=3))
    resposta = client.post(_url_pagar("parcela", parcela.pk), {"data_pagamento": "2026-12-12"})
    parcela.refresh_from_db()
    assert parcela.is_pago
    assert "Ana Lima pagou a parcela 1!" in resposta["HX-Trigger"]


def test_pagou_sem_data_mostra_o_erro_no_formulario(client, cenario):
    linha = cenario["mensalidade"].linhas.get(pessoa=cenario["beto"])
    resposta = client.post(_url_pagar("mensalidade", linha.pk), {"data_pagamento": ""})
    linha.refresh_from_db()
    assert not linha.is_pago
    assert "HX-Retarget" not in resposta
    assert "⚠️ Data" in resposta.content.decode()


def test_pagou_o_que_ja_estava_pago_so_atualiza_a_lista(client, cenario):
    linha = cenario["mensalidade"].linhas.get(pessoa=cenario["beto"])
    linha.is_pago = True
    linha.save()
    resposta = client.get(_url_pagar("mensalidade", linha.pk))
    assert resposta["HX-Retarget"] == "#devedores-conteudo"
    assert "já estava paga" in json.loads(resposta["HX-Trigger"])["toast"]["texto"]


def test_pagou_tipo_invalido(client, cenario):
    assert client.get(_url_pagar("outra-coisa", 1)).status_code == 404


def test_lista_traz_o_botao_pagou_de_cada_divida(client, cenario, monkeypatch):
    from django.utils import timezone

    monkeypatch.setattr(timezone, "localdate", lambda: cenario["depois"])
    linha = cenario["mensalidade"].linhas.get(pessoa=cenario["beto"])
    html = client.get(reverse("cobrancas:devedores")).content.decode()
    assert f'hx-get="/cobrancas/devedores/mensalidade/{linha.pk}/pagar/"' in html
    assert html.count("💸 Pagou!") == 2
