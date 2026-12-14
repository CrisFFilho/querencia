"""Livro-caixa: caixas por invernada (ou de todas), pagamentos, lançamentos e transferências."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from cobrancas.models import Cobranca, Parcela
from mensalidades.services import gerar_mensalidades

from .forms import CaixaForm, PagamentoForm
from .models import Caixa, Lancamento
from .services import caixa_sugerido, extrato, sincronizar

pytestmark = pytest.mark.django_db


def _saldo(caixa):
    return Caixa.objects.com_saldo().get(pk=caixa.pk).saldo_calc


@pytest.fixture
def ctg(invernadas, criar_dancarino):
    """Beto paga a Juvenil; Ana paga a Adulta. Caixas: Juvenil, Adulta e um de todas."""
    juvenil, adulta = invernadas["juvenil"], invernadas["adulta"]
    beto = criar_dancarino("Beto", juvenil)
    ana = criar_dancarino("Ana", adulta)
    mensalidade = gerar_mensalidades()[0]
    return {
        "juvenil": juvenil,
        "adulta": adulta,
        "beto": beto,
        "ana": ana,
        "linha_beto": mensalidade.linhas.get(pessoa=beto),
        "linha_ana": mensalidade.linhas.get(pessoa=ana),
        "cx_juvenil": Caixa.objects.create(nome="Sicredi Juvenil", invernada=juvenil),
        "cx_adulta": Caixa.objects.create(nome="Pix Adulta", invernada=adulta, tipo="OUTRO"),
        "cx_ctg": Caixa.objects.create(
            nome="Caixinha", tipo="DINHEIRO", saldo_inicial=Decimal("100")
        ),
    }


# ---------------------------------------------------------------- Sugestão


def test_sugere_o_caixa_da_invernada_e_senao_o_de_todas(ctg):
    assert caixa_sugerido(ctg["juvenil"].pk) == ctg["cx_juvenil"]
    ctg["cx_juvenil"].is_ativo = False
    ctg["cx_juvenil"].save()
    assert caixa_sugerido(ctg["juvenil"].pk) == ctg["cx_ctg"]
    assert caixa_sugerido(None) == ctg["cx_ctg"]


def test_sem_caixa_de_todas_e_sem_da_invernada_nao_sugere(invernadas):
    Caixa.objects.create(nome="Adulta", invernada=invernadas["adulta"])
    assert caixa_sugerido(invernadas["juvenil"].pk) is None


# ---------------------------------------------------------------- Mensalidade


def test_pagar_mensalidade_ja_vem_com_o_caixa_da_invernada_que_cobra(client, ctg):
    resposta = client.get(reverse("mensalidades:pagar", args=[ctg["linha_ana"].pk]))
    assert resposta.context["form"]["caixa"].initial == ctg["cx_adulta"]


def test_pagar_mensalidade_lanca_entrada_no_caixa_escolhido(client, ctg):
    linha = ctg["linha_beto"]
    hoje = timezone.localdate()
    client.post(
        reverse("mensalidades:pagar", args=[linha.pk]),
        {"caixa": ctg["cx_ctg"].pk, "forma_pagamento": "PIX", "data_pagamento": hoje},
    )
    lancamento = Lancamento.objects.get()
    assert lancamento.caixa == ctg["cx_ctg"]
    assert lancamento.tipo == "ENTRADA"
    assert lancamento.valor == Decimal("30")
    assert lancamento.data == hoje
    assert lancamento.mensalidade_pessoa == linha
    assert "Beto" in lancamento.descricao
    assert _saldo(ctg["cx_ctg"]) == Decimal("130")


def test_com_caixas_o_caixa_e_obrigatorio_no_pagamento(client, ctg):
    linha = ctg["linha_beto"]
    client.post(
        reverse("mensalidades:pagar", args=[linha.pk]),
        {"caixa": "", "data_pagamento": timezone.localdate()},
    )
    linha.refresh_from_db()
    assert not linha.is_pago
    assert not Lancamento.objects.exists()


def test_sem_caixas_o_pagamento_continua_como_antes(client, invernadas, criar_dancarino):
    criar_dancarino("Beto", invernadas["juvenil"])
    linha = gerar_mensalidades()[0].linhas.get()
    assert "caixa" not in PagamentoForm().fields
    client.post(
        reverse("mensalidades:pagar", args=[linha.pk]),
        {"data_pagamento": timezone.localdate()},
    )
    linha.refresh_from_db()
    assert linha.is_pago
    assert not Lancamento.objects.exists()


def test_caixa_desativado_nao_aparece_no_pagamento(ctg):
    ctg["cx_adulta"].is_ativo = False
    ctg["cx_adulta"].save()
    assert ctg["cx_adulta"] not in PagamentoForm().fields["caixa"].queryset


def _pagar(linha, caixa):
    linha.is_pago, linha.data_pagamento = True, timezone.localdate()
    linha.save()
    return sincronizar(linha, caixa)


def test_desfazer_o_pagamento_tira_o_dinheiro_do_caixa(client, ctg):
    linha = ctg["linha_beto"]
    _pagar(linha, ctg["cx_juvenil"])
    client.post(reverse("mensalidades:desfazer", args=[linha.pk]))
    assert not Lancamento.objects.exists()
    assert _saldo(ctg["cx_juvenil"]) == 0


def test_editar_a_linha_paga_acompanha_valor_e_troca_de_caixa(client, ctg):
    linha = ctg["linha_beto"]
    _pagar(linha, ctg["cx_juvenil"])
    url = reverse("mensalidades:linha_editar", args=[linha.pk])
    assert client.get(url).context["form"]["caixa"].initial == ctg["cx_juvenil"]
    dados = {
        "valor": "35",
        "invernada": ctg["juvenil"].pk,
        "is_pago": "on",
        "data_pagamento": "2026-12-05",
        "forma_pagamento": "DINHEIRO",
        "caixa": ctg["cx_ctg"].pk,
    }
    client.post(url, dados)
    lancamento = Lancamento.objects.get()
    assert (lancamento.caixa, lancamento.valor) == (ctg["cx_ctg"], Decimal("35"))
    assert lancamento.data == date(2026, 12, 5)

    client.post(url, {**dados, "caixa": ""})  # "não entrou em caixa nenhum"
    assert not Lancamento.objects.exists()


def test_editar_a_linha_para_nao_paga_apaga_o_lancamento(client, ctg):
    linha = ctg["linha_beto"]
    _pagar(linha, ctg["cx_juvenil"])
    client.post(
        reverse("mensalidades:linha_editar", args=[linha.pk]),
        {"valor": "30", "invernada": ctg["juvenil"].pk, "caixa": ctg["cx_juvenil"].pk},
    )
    assert not Lancamento.objects.exists()


def test_pagamento_antigo_sem_caixa_continua_sem_caixa_ao_editar(client, ctg):
    linha = ctg["linha_beto"]
    _pagar(linha, None)
    resposta = client.get(reverse("mensalidades:linha_editar", args=[linha.pk]))
    assert resposta.context["form"]["caixa"].initial is None


def test_mudar_o_valor_por_fora_tambem_acompanha(ctg):
    linha = ctg["linha_beto"]
    _pagar(linha, ctg["cx_juvenil"])
    linha.valor = Decimal("40")
    linha.save()
    assert Lancamento.objects.get().valor == Decimal("40")


def test_excluir_a_linha_paga_tira_o_lancamento(ctg):
    _pagar(ctg["linha_beto"], ctg["cx_juvenil"])
    ctg["linha_beto"].delete()
    assert not Lancamento.objects.exists()


# ---------------------------------------------------------------- Cobranças


def _parcela(pessoa=None, nome=""):
    cobranca = Cobranca.objects.create(
        pessoa=pessoa, nome_devedor=nome, descricao="Agasalho", valor_total=Decimal("80")
    )
    return Parcela.objects.create(
        cobranca=cobranca, numero=1, valor=Decimal("80"), data_vencimento=date(2026, 12, 1)
    )


def test_parcela_sugere_o_caixa_da_invernada_da_pessoa(client, ctg):
    parcela = _parcela(ctg["ana"])
    resposta = client.get(reverse("cobrancas:parcela_pagar", args=[parcela.pk]))
    assert resposta.context["form"]["caixa"].initial == ctg["cx_adulta"]


def test_parcela_de_fora_sugere_pelo_seletor(client, ctg):
    parcela = _parcela(nome="Vizinho")
    url = reverse("cobrancas:parcela_pagar", args=[parcela.pk])
    assert client.get(url).context["form"]["caixa"].initial == ctg["cx_ctg"]
    client.post(reverse("core:invernada"), {"invernada": ctg["juvenil"].pk})
    assert client.get(url).context["form"]["caixa"].initial == ctg["cx_juvenil"]


def test_pagar_e_desfazer_parcela(client, ctg):
    parcela = _parcela(ctg["beto"])
    client.post(
        reverse("cobrancas:parcela_pagar", args=[parcela.pk]),
        {"caixa": ctg["cx_juvenil"].pk, "data_pagamento": timezone.localdate()},
    )
    lancamento = Lancamento.objects.get()
    assert (lancamento.parcela, lancamento.valor) == (parcela, Decimal("80"))
    assert "Agasalho" in lancamento.descricao and "parcela 1" in lancamento.descricao
    detalhe = client.get(reverse("cobrancas:detalhe", args=[parcela.cobranca_id]))
    assert "Sicredi Juvenil" in detalhe.content.decode()

    client.post(reverse("cobrancas:parcela_desfazer", args=[parcela.pk]))
    assert not Lancamento.objects.exists()


def test_excluir_a_cobranca_tira_o_lancamento(ctg):
    parcela = _parcela(ctg["beto"])
    parcela.is_pago = True
    parcela.save()
    sincronizar(parcela, ctg["cx_juvenil"])
    parcela.cobranca.delete()
    assert not Lancamento.objects.exists()


# ---------------------------------------------------------------- Lançamentos à mão


def test_lancamento_manual_criar_editar_excluir(client, ctg):
    caixa = ctg["cx_ctg"]
    client.post(
        reverse("caixas:lancamento_criar"),
        {
            "tipo": "SAIDA",
            "caixa": caixa.pk,
            "valor": "45.50",
            "data": "2026-12-10",
            "descricao": "Botas",
        },
    )
    lancamento = Lancamento.objects.get()
    assert _saldo(caixa) == Decimal("54.50")

    client.post(
        reverse("caixas:lancamento_editar", args=[lancamento.pk]),
        {
            "tipo": "ENTRADA",
            "caixa": caixa.pk,
            "valor": "10",
            "data": "2026-12-10",
            "descricao": "Rifa",
        },
    )
    assert _saldo(caixa) == Decimal("110")

    client.post(reverse("caixas:lancamento_excluir", args=[lancamento.pk]))
    assert not Lancamento.objects.exists()


def test_lancamento_de_pagamento_nao_se_edita_nem_exclui_por_aqui(client, ctg):
    lancamento = _pagar(ctg["linha_beto"], ctg["cx_juvenil"])
    for nome in ("caixas:lancamento_editar", "caixas:lancamento_excluir"):
        resposta = client.post(reverse(nome, args=[lancamento.pk]), {"valor": "1"})
        assert resposta.status_code == 302
    lancamento.refresh_from_db()
    assert lancamento.valor == Decimal("30")


def test_valor_precisa_ser_positivo(client, ctg):
    resposta = client.post(
        reverse("caixas:lancamento_criar"),
        {
            "tipo": "SAIDA",
            "caixa": ctg["cx_ctg"].pk,
            "valor": "0",
            "data": "2026-12-10",
            "descricao": "x",
        },
    )
    assert resposta.status_code == 200
    assert not Lancamento.objects.exists()


# ---------------------------------------------------------------- Transferências


def test_transferir_tira_de_um_e_poe_no_outro(client, ctg):
    client.post(
        reverse("caixas:transferir"),
        {
            "origem": ctg["cx_ctg"].pk,
            "destino": ctg["cx_juvenil"].pk,
            "valor": "40",
            "data": "2026-12-10",
            "descricao": "Repasse",
        },
    )
    assert _saldo(ctg["cx_ctg"]) == Decimal("60")
    assert _saldo(ctg["cx_juvenil"]) == Decimal("40")
    saida, entrada = Lancamento.objects.order_by("id")
    assert saida.transferencia == entrada.transferencia
    assert "para Sicredi Juvenil" in saida.descricao and "de Caixinha" in entrada.descricao

    # Editar não pode; excluir uma ponta desfaz as duas.
    client.post(reverse("caixas:lancamento_editar", args=[entrada.pk]), {"valor": "1"})
    assert Lancamento.objects.get(pk=entrada.pk).valor == Decimal("40")
    client.post(reverse("caixas:lancamento_excluir", args=[entrada.pk]))
    assert not Lancamento.objects.exists()


def test_nao_transfere_para_o_mesmo_caixa(client, ctg):
    resposta = client.post(
        reverse("caixas:transferir"),
        {
            "origem": ctg["cx_ctg"].pk,
            "destino": ctg["cx_ctg"].pk,
            "valor": "5",
            "data": "2026-12-10",
        },
    )
    assert resposta.context["form"].errors["destino"]
    assert not Lancamento.objects.exists()


# ---------------------------------------------------------------- Caixas


def test_mesmo_nome_so_em_invernadas_diferentes(ctg):
    de_novo = CaixaForm({"nome": "Caixinha", "tipo": "DINHEIRO", "saldo_inicial": "0"})
    assert not de_novo.is_valid()  # já existe "Caixinha" de todas
    na_juvenil = CaixaForm(
        {
            "nome": "Caixinha",
            "tipo": "DINHEIRO",
            "invernada": ctg["juvenil"].pk,
            "saldo_inicial": "0",
        }
    )
    assert na_juvenil.is_valid(), na_juvenil.errors


def test_novo_caixa_ja_vem_com_a_invernada_do_seletor(client, ctg):
    client.post(reverse("core:invernada"), {"invernada": ctg["adulta"].pk})
    resposta = client.get(reverse("caixas:criar"))
    assert resposta.context["form"].initial["invernada"] == ctg["adulta"]


def test_caixa_com_lancamentos_nao_se_exclui(client, ctg):
    _pagar(ctg["linha_beto"], ctg["cx_juvenil"])
    client.post(reverse("caixas:excluir", args=[ctg["cx_juvenil"].pk]))
    assert Caixa.objects.filter(pk=ctg["cx_juvenil"].pk).exists()
    client.post(reverse("caixas:excluir", args=[ctg["cx_adulta"].pk]))
    assert not Caixa.objects.filter(pk=ctg["cx_adulta"].pk).exists()


def test_seletor_mostra_os_caixas_da_invernada_e_os_de_todas(client, ctg):
    resposta = client.get(reverse("caixas:lista"))
    assert len(resposta.context["ativos"]) == 3
    assert resposta.context["total"] == Decimal("100")

    client.post(reverse("core:invernada"), {"invernada": ctg["juvenil"].pk})
    resposta = client.get(reverse("caixas:lista"))
    assert {c.nome for c in resposta.context["ativos"]} == {"Sicredi Juvenil", "Caixinha"}


def test_extrato_do_mes_com_saldo_depois_de_cada_lancamento(ctg):
    caixa = ctg["cx_ctg"]  # começa com 100
    for dia, tipo, valor in [(20, "ENTRADA", "50"), (3, "SAIDA", "30"), (8, "ENTRADA", "5")]:
        mes = 11 if dia == 20 else 12
        Lancamento.objects.create(
            caixa=caixa,
            tipo=tipo,
            valor=Decimal(valor),
            data=date(2026, mes, dia),
            descricao=f"{tipo} {dia}",
        )
    anterior, linhas = extrato(caixa, date(2026, 12, 1), date(2027, 1, 1))
    assert anterior == Decimal("150")
    assert [(lc.descricao, lc.saldo_depois) for lc in linhas] == [
        ("ENTRADA 8", Decimal("125")),
        ("SAIDA 3", Decimal("120")),
    ]


def test_tela_do_caixa(client, ctg):
    _pagar(ctg["linha_beto"], ctg["cx_juvenil"])
    resposta = client.get(reverse("caixas:detalhe", args=[ctg["cx_juvenil"].pk]))
    html = resposta.content.decode()
    assert "Mensalidade" in html and "Beto" in html
    assert "ver mensalidade" in html
