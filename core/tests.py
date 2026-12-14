"""Abre todas as telas com dados de exemplo: pega erro de template e de rota."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse

from acervo.models import EmprestimoPilcha, Pilcha
from caixas.models import Caixa, Lancamento
from caixas.services import sincronizar, transferir
from cobrancas.models import Cobranca, Parcela
from ensaios.models import Ensaio, Falta
from eventos.models import Evento, PessoaEvento
from mensalidades.services import gerar_mensalidades

pytestmark = pytest.mark.django_db


@pytest.fixture
def dados(invernadas, criar_dancarino):
    hoje = date.today()
    joao = criar_dancarino("João da Silva", invernadas["juvenil"], invernadas["adulta"])
    mensalidade = gerar_mensalidades()[0]
    linha = mensalidade.linhas.get()
    ensaio = Ensaio.objects.create(data=hoje, invernada=invernadas["juvenil"])
    Falta.objects.create(ensaio=ensaio, pessoa=joao, is_avisou=True, motivo="Prova")
    cobranca = Cobranca.objects.create(pessoa=joao, descricao="Agasalho", valor_total=Decimal("80"))
    parcela = Parcela.objects.create(
        cobranca=cobranca, numero=1, valor=Decimal("80"), data_vencimento=hoje
    )
    evento = Evento.objects.create(
        nome="Rodeio", tipo="RODEIO", data_inicio=hoje + timedelta(days=5)
    )
    PessoaEvento.objects.create(evento=evento, pessoa=joao, invernada=invernadas["juvenil"])
    pilcha = Pilcha.objects.create(descricao="Vestido azul")
    EmprestimoPilcha.objects.create(pilcha=pilcha, pessoa=joao)
    caixa = Caixa.objects.create(nome="Sicredi", invernada=invernadas["juvenil"])
    geral = Caixa.objects.create(nome="Caixinha", tipo="DINHEIRO")
    Lancamento.objects.create(caixa=caixa, tipo="SAIDA", valor=Decimal("12"), descricao="Erva")
    transferir(caixa, geral, Decimal("5"), hoje)
    linha.is_pago, linha.data_pagamento = True, hoje
    linha.save()
    lancamento = sincronizar(linha, caixa)
    return locals()


@pytest.mark.parametrize("com_seletor", [False, True], ids=["todas", "so-juvenil"])
def test_todas_as_telas_abrem(client, dados, com_seletor):
    d = dados
    if com_seletor:
        client.post(reverse("core:invernada"), {"invernada": d["invernadas"]["juvenil"].pk})
    competencia = d["mensalidade"].competencia
    urls = [
        reverse("core:painel"),
        reverse("core:configuracoes"),
        reverse("core:funcao_criar"),
        reverse("cadastro:lista"),
        reverse("cadastro:lista") + "?q=jo&status=todos",
        reverse("cadastro:criar"),
        reverse("cadastro:detalhe", args=[d["joao"].pk]),
        reverse("cadastro:editar", args=[d["joao"].pk]),
        reverse("cadastro:excluir", args=[d["joao"].pk]),
        reverse("ensaios:lista"),
        reverse("ensaios:chamada", args=[d["ensaio"].pk]),
        reverse("ensaios:editar", args=[d["ensaio"].pk]),
        reverse("mensalidades:lista"),
        reverse("mensalidades:mes", args=[competencia.year, competencia.month]) + "?status=abertas",
        reverse("mensalidades:pagar", args=[d["linha"].pk]),
        reverse("mensalidades:linha_editar", args=[d["linha"].pk]),
        reverse("mensalidades:editar", args=[d["mensalidade"].pk]),
        reverse("cobrancas:lista") + "?situacao=todas",
        reverse("cobrancas:criar"),
        reverse("cobrancas:detalhe", args=[d["cobranca"].pk]),
        reverse("cobrancas:editar", args=[d["cobranca"].pk]),
        reverse("cobrancas:parcela_pagar", args=[d["parcela"].pk]),
        reverse("cobrancas:parcela_criar", args=[d["cobranca"].pk]),
        reverse("eventos:lista"),
        reverse("eventos:criar"),
        reverse("eventos:detalhe", args=[d["evento"].pk]),
        reverse("acervo:lista") + "?situacao=emprestadas",
        reverse("acervo:criar"),
        reverse("acervo:detalhe", args=[d["pilcha"].pk]),
        reverse("coreografias:lista"),
        reverse("coreografias:criar"),
        reverse("caixas:lista"),
        reverse("caixas:criar"),
        reverse("caixas:transferir"),
        reverse("caixas:detalhe", args=[d["caixa"].pk]),
        reverse("caixas:detalhe", args=[d["caixa"].pk]) + "?mes=2020-01",
        reverse("caixas:detalhe", args=[d["caixa"].pk]) + "?mes=lixo",
        reverse("caixas:editar", args=[d["caixa"].pk]),
        reverse("caixas:excluir", args=[d["geral"].pk]),
        reverse("caixas:lancamento_criar") + f"?caixa={d['caixa'].pk}&tipo=ENTRADA",
        reverse("mensalidades:linha_editar", args=[d["linha"].pk]) + "?de-novo",
    ]
    for url in urls:
        resposta = client.get(url)
        assert resposta.status_code == 200, url


def test_pagar_mensalidade_pela_tela(client, dados):
    linha = dados["linha"]
    resposta = client.post(
        reverse("mensalidades:pagar", args=[linha.pk]),
        {
            "caixa": dados["geral"].pk,
            "forma_pagamento": "PIX",
            "data_pagamento": date.today().isoformat(),
        },
    )
    assert resposta.status_code == 200
    assert "confete" in resposta["HX-Trigger"]
    assert Lancamento.objects.get(mensalidade_pessoa=linha).caixa == dados["geral"]
    linha.refresh_from_db()
    assert linha.is_pago and linha.forma_pagamento == "PIX"


def test_chamada_marca_e_desmarca_falta(client, dados):
    ensaio, joao = dados["ensaio"], dados["joao"]
    url = reverse("ensaios:marcar", args=[ensaio.pk, joao.pk])
    client.post(url, {"estado": "presente"})
    assert not Falta.objects.filter(ensaio=ensaio, pessoa=joao).exists()
    client.post(url, {"estado": "faltou"})
    assert Falta.objects.get(ensaio=ensaio, pessoa=joao).is_avisou is False


def test_criar_pessoa_pela_tela(client, invernadas):
    resposta = client.post(
        reverse("cadastro:criar"),
        {
            "nome": "Nova Prenda",
            "sexo": "F",
            "data_nascimento": "2012-02-02",
            "is_ativo": "on",
            "invernadas_sel": [invernadas["juvenil"].pk],
        },
    )
    assert resposta.status_code == 302
