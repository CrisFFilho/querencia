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
