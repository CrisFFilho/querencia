from datetime import date
from decimal import Decimal

import pytest

from cadastro.models import Pessoa
from mensalidades.models import (
    ConfiguracaoMensalidade,
    Mensalidade,
    MensalidadePessoa,
    RegraMultiplasInvernadas,
)
from mensalidades.services import (
    ErroMensalidade,
    calcular_valor,
    gerar_mensalidades,
    incluir_faltantes,
    incluir_pessoa,
    meses_pendentes,
)

pytestmark = pytest.mark.django_db


def _regra(regra):
    config = ConfiguracaoMensalidade.carregar()
    config.regra_multiplas_invernadas = regra
    config.save()
    return config


# ------------------------------------------------------------ cálculo do valor
# Exemplo do docs/modelo-de-dados.md: João é da Juvenil (principal) e dança na Adulta.


@pytest.mark.parametrize(
    "regra, esperado",
    [
        (RegraMultiplasInvernadas.PRINCIPAL, "40"),
        (RegraMultiplasInvernadas.MAIOR, "60"),
        (RegraMultiplasInvernadas.MENOR, "40"),
        (RegraMultiplasInvernadas.SOMA, "80"),
    ],
)
def test_regras_do_documento(invernadas, criar_dancarino, regra, esperado):
    joao = criar_dancarino("João", invernadas["juvenil"], invernadas["adulta"])
    assert calcular_valor(joao, _regra(regra)) == Decimal(esperado)


def test_uma_invernada_so_paga_o_valor_dela(invernadas, criar_dancarino):
    maria = criar_dancarino("Maria", invernadas["adulta"])
    assert calcular_valor(maria) == Decimal("50")


def test_acrescimo_depende_da_invernada_extra(invernadas, criar_dancarino):
    invernadas["adulta"].valor_mensalidade.acrescimo_como_extra = Decimal("7.50")
    invernadas["adulta"].valor_mensalidade.save()
    joao = criar_dancarino("João", invernadas["juvenil"], invernadas["adulta"])
    assert calcular_valor(joao) == Decimal("37.50")


def test_invernada_sem_valor_trava_com_mensagem(invernadas, criar_dancarino):
    from cadastro.models import Invernada

    mirim = Invernada.objects.get(descricao="Mirim")
    ana = criar_dancarino("Ana", mirim)
    with pytest.raises(ErroMensalidade, match="Mirim"):
        calcular_valor(ana)


# ------------------------------------------------------------ rotina mensal


def test_primeira_execucao_gera_so_o_mes_atual(invernadas, criar_dancarino):
    criar_dancarino("João", invernadas["juvenil"])
    criadas = gerar_mensalidades(hoje=date(2026, 12, 15))
    assert [m.competencia for m in criadas] == [date(2026, 12, 1)]
    assert criadas[0].data_limite == date(2026, 12, 10)


def test_rodar_de_novo_nao_duplica(invernadas, criar_dancarino):
    criar_dancarino("João", invernadas["juvenil"])
    gerar_mensalidades(hoje=date(2026, 12, 15))
    assert gerar_mensalidades(hoje=date(2026, 12, 16)) == []
    assert Mensalidade.objects.count() == 1
    assert MensalidadePessoa.objects.count() == 1


def test_servidor_desligado_gera_todos_os_meses_que_faltam(invernadas, criar_dancarino):
    criar_dancarino("João", invernadas["juvenil"])
    gerar_mensalidades(hoje=date(2026, 10, 3))
    criadas = gerar_mensalidades(hoje=date(2027, 1, 5))
    assert [m.competencia for m in criadas] == [
        date(2026, 11, 1),
        date(2026, 12, 1),
        date(2027, 1, 1),
    ]


def test_so_dancarinos_ativos_e_uma_linha_por_pessoa(invernadas, criar_dancarino):
    criar_dancarino("Dança em duas", invernadas["juvenil"], invernadas["adulta"])
    criar_dancarino("Inativo", invernadas["adulta"], ativo=False)
    Pessoa.objects.create(nome="Patrão sem dança", sexo="M", data_nascimento=date(1970, 1, 1))
    mensalidade = gerar_mensalidades(hoje=date(2026, 12, 1))[0]
    nomes = list(mensalidade.linhas.values_list("pessoa__nome", flat=True))
    assert nomes == ["Dança em duas"]
    assert mensalidade.linhas.get().valor == Decimal("40")


def test_geracao_registra_historico(invernadas, criar_dancarino):
    criar_dancarino("João", invernadas["juvenil"])
    gerar_mensalidades(hoje=date(2026, 12, 1))
    assert MensalidadePessoa.history.count() == 1
    assert Mensalidade.history.count() == 1


def test_erro_no_cadastro_nao_deixa_mes_pela_metade(invernadas, criar_dancarino):
    from cadastro.models import Invernada

    criar_dancarino("João", invernadas["juvenil"])
    criar_dancarino("Sem valor", Invernada.objects.get(descricao="Xiru"))
    with pytest.raises(ErroMensalidade):
        gerar_mensalidades(hoje=date(2026, 12, 1))
    assert Mensalidade.objects.count() == 0
    assert MensalidadePessoa.objects.count() == 0


def test_incluir_dancarinos_que_faltam(invernadas, criar_dancarino):
    # Mês gerado antes de ter dançarinos cadastrados (primeira vez que o sistema sobe).
    mensalidade = gerar_mensalidades(hoje=date(2026, 12, 1))[0]
    assert mensalidade.linhas.count() == 0
    criar_dancarino("João", invernadas["juvenil"])
    criar_dancarino("Maria", invernadas["adulta"])
    assert len(incluir_faltantes(mensalidade)) == 2
    assert incluir_faltantes(mensalidade) == []
    assert mensalidade.linhas.count() == 2


def test_incluir_pessoa_no_meio_do_mes(invernadas, criar_dancarino):
    criar_dancarino("João", invernadas["juvenil"])
    mensalidade = gerar_mensalidades(hoje=date(2026, 12, 1))[0]
    nova = criar_dancarino("Chegou dia 15", invernadas["adulta"])
    linha = incluir_pessoa(mensalidade, nova)
    assert linha.valor == Decimal("50")
    with pytest.raises(ErroMensalidade):
        incluir_pessoa(mensalidade, nova)


# ---------------------------------------------------------------- Navegar e gerar qualquer mês


def test_gerar_mes_futuro_gera_os_do_meio_e_a_rotina_nao_pula(invernadas, criar_dancarino):
    from .services import gerar_mes

    criar_dancarino("Beto", invernadas["juvenil"])
    gerar_mensalidades(date(2026, 12, 5))
    criadas = gerar_mes(date(2027, 2, 1), hoje=date(2026, 12, 20))  # adiantado, em dezembro
    assert [m.competencia for m in criadas] == [date(2027, 1, 1), date(2027, 2, 1)]
    assert meses_pendentes(date(2027, 2, 10)) == []
    gerar_mensalidades(date(2027, 3, 3))  # PC ficou desligado janeiro e fevereiro
    assert sorted(m.competencia for m in Mensalidade.objects.all()) == [
        date(2026, 12, 1),
        date(2027, 1, 1),
        date(2027, 2, 1),
        date(2027, 3, 1),
    ]


def test_gerar_mes_passado_gera_so_ele(invernadas, criar_dancarino):
    from .services import gerar_mes

    criar_dancarino("Beto", invernadas["juvenil"])
    gerar_mensalidades(date(2026, 12, 5))
    criadas = gerar_mes(date(2026, 9, 1), hoje=date(2026, 12, 20))
    assert [m.competencia for m in criadas] == [date(2026, 9, 1)]
    assert meses_pendentes(date(2026, 12, 20)) == []


def test_tela_abre_mes_nao_gerado_com_botao_de_gerar(client, invernadas, criar_dancarino):
    from django.urls import reverse

    criar_dancarino("Beto", invernadas["juvenil"])
    gerar_mensalidades()
    hoje = date.today().replace(day=1)
    futuro = date(hoje.year + 1, hoje.month, 1)
    resposta = client.get(reverse("mensalidades:mes", args=[futuro.year, futuro.month]))
    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert f"/mensalidades/{futuro.year}/{futuro.month}/gerar/" in html
    assert "pagar adiantado" in html
    assert "Entram os 1 dançarino ativo" in html
    assert len(resposta.context["meses_do_ano"]) == 12


def test_mes_invalido_da_404(client, db):
    from django.urls import reverse

    assert client.get(reverse("mensalidades:mes", args=[2026, 13])).status_code == 404


def test_gerar_um_mes_especifico(client, invernadas, criar_dancarino):
    from django.urls import reverse

    criar_dancarino("Beto", invernadas["juvenil"])
    url = reverse("mensalidades:gerar_mes", args=[2027, 1])
    resposta = client.post(url, follow=True)
    janeiro = Mensalidade.objects.get(competencia=date(2027, 1, 1))
    assert janeiro.linhas.count() == 1
    assert resposta.redirect_chain[-1][0] == reverse("mensalidades:mes", args=[2027, 1])
    assert "janeiro/2027 gerada com 1 dançarino" in resposta.content.decode()
    resposta = client.post(url, follow=True)
    assert "já existia" in resposta.content.decode()
    assert Mensalidade.objects.filter(competencia=date(2027, 1, 1)).count() == 1


def test_faixa_mostra_quanto_foi_pago_em_cada_mes(client, invernadas, criar_dancarino):
    from django.urls import reverse

    criar_dancarino("Beto", invernadas["juvenil"])
    criar_dancarino("Ana", invernadas["adulta"])
    [mensalidade] = gerar_mensalidades()
    mensalidade.linhas.filter(pessoa__nome="Ana").update(is_pago=True)
    c = mensalidade.competencia
    meses = client.get(reverse("mensalidades:mes", args=[c.year, c.month])).context["meses_do_ano"]
    [este] = [m for m in meses if m["competencia"] == c]
    assert (este["mensalidade"].qtd, este["mensalidade"].pagas) == (2, 1)
    assert sum(1 for m in meses if m["mensalidade"]) == 1
