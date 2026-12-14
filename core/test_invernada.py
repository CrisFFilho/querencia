"""Seletor global de invernada: cada tela mostra só o que é da invernada escolhida."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from acervo.models import EmprestimoPilcha, Pilcha
from cadastro.models import Invernada, PessoaInvernada
from cobrancas.models import Cobranca
from coreografias.models import Musica
from ensaios.models import Ensaio
from eventos.models import Evento, PessoaEvento
from mensalidades.models import ConfiguracaoMensalidade, RegraMultiplasInvernadas
from mensalidades.services import calcular, gerar_mensalidades, incluir_faltantes

pytestmark = pytest.mark.django_db


def _escolher(client, invernada):
    return client.post(reverse("core:invernada"), {"invernada": invernada.pk if invernada else ""})


def _regra(regra):
    config = ConfiguracaoMensalidade.carregar()
    config.regra_multiplas_invernadas = regra
    config.save()


@pytest.fixture
def galpao(invernadas, criar_dancarino):
    """Ana só na Adulta; Beto só na Juvenil; Caio na Adulta e na Juvenil (principal Juvenil)."""
    adulta, juvenil = invernadas["adulta"], invernadas["juvenil"]
    ana = criar_dancarino("Ana", adulta)
    beto = criar_dancarino("Beto", juvenil)
    caio = criar_dancarino("Caio", adulta, juvenil, principal=juvenil)
    return {"adulta": adulta, "juvenil": juvenil, "ana": ana, "beto": beto, "caio": caio}


def _nomes(resposta, chave):
    return sorted(str(item) for item in resposta.context[chave])


# ------------------------------------------------------------ o seletor


def test_escolher_guarda_na_sessao_e_volta_para_onde_estava(client, galpao):
    resposta = client.post(
        reverse("core:invernada"),
        {"invernada": galpao["juvenil"].pk, "voltar": reverse("cadastro:lista")},
    )
    assert resposta.status_code == 302
    assert resposta["Location"] == reverse("cadastro:lista")
    assert client.session["invernada"] == galpao["juvenil"].pk

    _escolher(client, None)
    assert "invernada" not in client.session


def test_escolher_pelo_htmx_recarrega_a_tela(client, galpao):
    resposta = client.post(
        reverse("core:invernada"), {"invernada": galpao["adulta"].pk}, HTTP_HX_REQUEST="true"
    )
    assert resposta.status_code == 204
    assert resposta["HX-Refresh"] == "true"


def test_nao_volta_para_outro_site(client, galpao):
    resposta = client.post(
        reverse("core:invernada"), {"invernada": "", "voltar": "https://exemplo.com/"}
    )
    assert resposta["Location"] == reverse("core:painel")


def test_invernada_excluida_volta_para_todas(client, galpao):
    mirim = Invernada.objects.get(descricao="Mirim")
    _escolher(client, mirim)
    mirim.delete()
    resposta = client.get(reverse("cadastro:lista"))
    assert resposta.context["invernada_atual"] is None
    assert len(resposta.context["pessoas"]) == 3


def test_faixa_avisa_que_o_filtro_esta_ligado(client, galpao):
    _escolher(client, galpao["juvenil"])
    assert "Vendo só a invernada Juvenil" in client.get(reverse("cadastro:lista")).text
    assert "Vendo só a invernada" not in client.get(reverse("core:configuracoes")).text


# ------------------------------------------------------------ pessoas e ensaios


def test_pessoas_mostra_quem_esta_na_invernada_mesmo_sem_ser_a_principal(client, galpao):
    _escolher(client, galpao["adulta"])
    resposta = client.get(reverse("cadastro:lista"))
    assert _nomes(resposta, "pessoas") == ["Ana", "Caio"]
    assert resposta.context["total_ativos"] == 2


def test_pessoa_nova_ja_vem_na_invernada_escolhida(client, galpao):
    _escolher(client, galpao["juvenil"])
    form = client.get(reverse("cadastro:criar")).context["form"]
    assert form.initial["invernadas_sel"] == [galpao["juvenil"]]
    assert form.initial["invernada_principal"] == galpao["juvenil"]


def test_ensaios_so_da_invernada(client, galpao):
    hoje = date.today()
    Ensaio.objects.create(data=hoje, invernada=galpao["adulta"])
    Ensaio.objects.create(data=hoje, invernada=galpao["juvenil"])
    _escolher(client, galpao["juvenil"])
    resposta = client.get(reverse("ensaios:lista"))
    assert [e.invernada for e in resposta.context["proximos"]] == [galpao["juvenil"]]
    assert resposta.context["form"]["invernada"].initial == galpao["juvenil"]


# ------------------------------------------------------------ mensalidade: quem cobra


@pytest.mark.parametrize(
    "regra, quem_cobra",
    [
        (RegraMultiplasInvernadas.PRINCIPAL, "juvenil"),  # principal
        (RegraMultiplasInvernadas.MAIOR, "adulta"),  # paga o valor da Adulta (50)
        (RegraMultiplasInvernadas.MENOR, "juvenil"),  # paga o valor da Juvenil (30)
        (RegraMultiplasInvernadas.SOMA, "juvenil"),  # soma: fica com a principal
    ],
)
def test_mensalidade_fica_com_a_invernada_do_valor_que_a_pessoa_paga(galpao, regra, quem_cobra):
    _regra(regra)
    assert calcular(galpao["caio"])[1] == galpao[quem_cobra].pk


def test_geracao_guarda_a_invernada_de_cada_linha(galpao):
    mensalidade = gerar_mensalidades()[0]
    cobra = {linha.pessoa.nome: linha.invernada for linha in mensalidade.linhas.all()}
    assert cobra == {"Ana": galpao["adulta"], "Beto": galpao["juvenil"], "Caio": galpao["juvenil"]}


def test_linha_antiga_nao_muda_quando_a_pessoa_troca_de_invernada(galpao):
    mensalidade = gerar_mensalidades()[0]
    PessoaInvernada.objects.filter(pessoa=galpao["beto"]).update(invernada=galpao["adulta"])
    assert mensalidade.linhas.get(pessoa=galpao["beto"]).invernada == galpao["juvenil"]


def test_tela_da_mensalidade_mostra_so_as_linhas_e_os_totais_da_invernada(client, galpao):
    gerar_mensalidades()
    _escolher(client, galpao["juvenil"])
    resposta = client.get(reverse("mensalidades:lista"))
    # Caio dança nas duas, mas paga a Juvenil (principal): aparece só para a Juvenil.
    assert sorted(linha.pessoa.nome for linha in resposta.context["linhas"]) == ["Beto", "Caio"]
    assert resposta.context["resumo"]["qtd"] == 2
    assert resposta.context["resumo"]["total"] == Decimal("70")  # 30 + (30 + 10 de extra)

    _escolher(client, galpao["adulta"])
    resposta = client.get(reverse("mensalidades:lista"))
    assert [linha.pessoa.nome for linha in resposta.context["linhas"]] == ["Ana"]


def test_pagar_com_seletor_atualiza_o_resumo_da_invernada(client, galpao):
    mensalidade = gerar_mensalidades()[0]
    linha = mensalidade.linhas.get(pessoa=galpao["beto"])
    _escolher(client, galpao["juvenil"])
    resposta = client.post(
        reverse("mensalidades:pagar", args=[linha.pk]),
        {"data_pagamento": date.today().isoformat(), "forma_pagamento": "PIX"},
    )
    assert resposta.context["resumo"]["qtd"] == 2
    assert resposta.context["resumo"]["pagas"] == 1


def test_incluir_que_faltam_so_da_invernada(galpao, criar_dancarino):
    mensalidade = gerar_mensalidades()[0]
    criar_dancarino("Dani", galpao["adulta"])
    criar_dancarino("Edu", galpao["juvenil"])
    criar_dancarino("Fábio", galpao["juvenil"], galpao["adulta"], principal=galpao["adulta"])

    novas = incluir_faltantes(mensalidade, galpao["juvenil"])
    # Fábio também dança na Juvenil, mas paga a Adulta: fica para o coordenador da Adulta.
    assert [linha.pessoa.nome for linha in novas] == ["Edu"]

    restantes = incluir_faltantes(mensalidade)
    assert sorted(linha.pessoa.nome for linha in restantes) == ["Dani", "Fábio"]


def test_aviso_de_quem_falta_conta_so_quem_a_invernada_cobra(client, galpao, criar_dancarino):
    gerar_mensalidades()
    criar_dancarino("Fábio", galpao["juvenil"], galpao["adulta"], principal=galpao["adulta"])
    _escolher(client, galpao["juvenil"])
    assert client.get(reverse("mensalidades:lista")).context["faltando"] == 0
    _escolher(client, galpao["adulta"])
    assert client.get(reverse("mensalidades:lista")).context["faltando"] == 1


def test_editar_linha_pode_trocar_quem_cobra(client, galpao):
    mensalidade = gerar_mensalidades()[0]
    linha = mensalidade.linhas.get(pessoa=galpao["caio"])
    client.post(
        reverse("mensalidades:linha_editar", args=[linha.pk]),
        {"valor": "40", "invernada": galpao["adulta"].pk, "forma_pagamento": ""},
    )
    linha.refresh_from_db()
    assert linha.invernada == galpao["adulta"]


def test_painel_resume_so_a_invernada(client, galpao):
    gerar_mensalidades()
    _escolher(client, galpao["adulta"])
    contexto = client.get(reverse("core:painel")).context
    assert contexto["total_ativos"] == 2  # Ana e Caio
    assert contexto["resumo_mes"]["qtd"] == 1  # só a Ana é cobrada pela Adulta


# ------------------------------------------------------------ cobranças, eventos, pilchas


def test_cobrancas_so_de_pessoas_da_invernada(client, galpao):
    Cobranca.objects.create(pessoa=galpao["ana"], descricao="Camisa", valor_total=Decimal("50"))
    Cobranca.objects.create(pessoa=galpao["beto"], descricao="Agasalho", valor_total=Decimal("80"))
    Cobranca.objects.create(nome_devedor="Vizinho", descricao="Rifa", valor_total=Decimal("10"))
    _escolher(client, galpao["juvenil"])
    resposta = client.get(reverse("cobrancas:lista"))
    assert [c.descricao for c in resposta.context["cobrancas"]] == ["Agasalho"]


def test_evento_mostra_so_os_participantes_da_invernada(client, galpao):
    evento = Evento.objects.create(nome="Rodeio", tipo="RODEIO", data_inicio=date.today())
    PessoaEvento.objects.create(evento=evento, pessoa=galpao["ana"])
    PessoaEvento.objects.create(evento=evento, pessoa=galpao["beto"])
    # Caio é das duas, mas foi pela Adulta.
    PessoaEvento.objects.create(evento=evento, pessoa=galpao["caio"], invernada=galpao["adulta"])
    _escolher(client, galpao["juvenil"])

    resposta = client.get(reverse("eventos:detalhe", args=[evento.pk]))
    assert [p.pessoa.nome for p in resposta.context["participantes"]] == ["Beto"]
    assert resposta.context["total_geral"] == 3
    assert client.get(reverse("eventos:lista")).context["proximos"][0].total == 1


def test_pilchas_aparecem_todas_e_emprestadas_seguem_o_seletor(client, galpao):
    com_ana = Pilcha.objects.create(descricao="Vestido azul")
    com_beto = Pilcha.objects.create(descricao="Bombacha preta")
    Pilcha.objects.create(descricao="Lenço vermelho")
    EmprestimoPilcha.objects.create(pilcha=com_ana, pessoa=galpao["ana"])
    EmprestimoPilcha.objects.create(pilcha=com_beto, pessoa=galpao["beto"])
    _escolher(client, galpao["juvenil"])

    url = reverse("acervo:lista")
    assert len(client.get(url).context["pilchas"]) == 3
    emprestadas = client.get(url + "?situacao=emprestadas").context["pilchas"]
    assert [p.descricao for p in emprestadas] == ["Bombacha preta"]
    disponiveis = client.get(url + "?situacao=disponiveis").context["pilchas"]
    assert [p.descricao for p in disponiveis] == ["Lenço vermelho"]


# ------------------------------------------------------------ coreografias


def test_musicas_da_invernada_e_as_de_mais_de_uma(client, galpao):
    Musica.objects.create(descricao="Pezinho", invernada=galpao["juvenil"])
    Musica.objects.create(descricao="Balaio", invernada=galpao["adulta"])
    Musica.objects.create(descricao="Chimarrita")
    _escolher(client, galpao["juvenil"])
    assert _nomes(client.get(reverse("coreografias:lista")), "musicas") == [
        "Chimarrita",
        "Pezinho",
    ]


def test_tablado_abre_com_o_banco_filtrado_pela_invernada_da_musica(client, galpao):
    musica = Musica.objects.create(descricao="Pezinho", invernada=galpao["adulta"])
    resposta = client.get(reverse("coreografias:escalacao", args=[musica.pk]))
    assert resposta.context["filtro_banco"] == galpao["adulta"].pk
