"""Conferência de cadastros, idade das invernadas e remoção do tamanho de roupa."""

from datetime import date

import pytest
from django.urls import reverse

from .conferencia import cadastros_incompletos, fora_da_faixa
from .forms import PessoaForm
from .models import Invernada, Pessoa, PessoaResponsavel

pytestmark = pytest.mark.django_db
HOJE = date(2026, 12, 15)


def _completar(pessoa, **extra):
    dados = {
        "telefone": "(51) 99999-0000",
        "cpf": "52998224725",
        "numero_cartao_tradicionalista": "123",
        "contato_emergencia_nome": "Mãe",
        "contato_emergencia_telefone": "(51) 98888-0000",
        **extra,
    }
    for campo, valor in dados.items():
        setattr(pessoa, campo, valor)
    pessoa.save()
    return pessoa


def test_faltando_dados(invernadas, criar_dancarino):
    completo = _completar(criar_dancarino("Ana Completa", invernadas["adulta"]))
    vazio = criar_dancarino("Beto Vazio", invernadas["juvenil"])
    assert completo not in [i.pessoa for i in cadastros_incompletos()]
    [item] = cadastros_incompletos()
    assert item.pessoa == vazio
    assert item.faltando == ["telefone", "CPF", "cartão tradicionalista", "contato de emergência"]


def test_telefone_do_responsavel_vale_e_cartao_so_para_quem_danca(invernadas, criar_dancarino):
    crianca = _completar(criar_dancarino("Caio Kid", invernadas["juvenil"]), telefone="")
    mae = _completar(
        Pessoa.objects.create(nome="Mãe do Caio", sexo="F", data_nascimento=date(1985, 1, 1)),
        cpf="11144477735",
        numero_cartao_tradicionalista="",
    )
    PessoaResponsavel.objects.create(pessoa=crianca, responsavel=mae)
    # Caio usa o telefone da mãe; a mãe não dança, então não precisa de cartão
    assert cadastros_incompletos() == []


def test_seletor_de_invernada(invernadas, criar_dancarino):
    criar_dancarino("Ana", invernadas["adulta"])
    criar_dancarino("Beto", invernadas["juvenil"])
    nomes = [i.pessoa.nome for i in cadastros_incompletos(invernadas["juvenil"])]
    assert nomes == ["Beto"]


@pytest.fixture
def faixas(invernadas):
    Invernada.objects.filter(pk=invernadas["juvenil"].pk).update(idade_minima=13, idade_maxima=18)
    return {k: Invernada.objects.get(pk=v.pk) for k, v in invernadas.items()}


def test_fora_da_faixa_e_quem_vai_sair(faixas, criar_dancarino):
    velho = criar_dancarino("Velho", faixas["juvenil"])  # nasceu em 20/05/2008: 18 anos
    velho.data_nascimento = date(2007, 3, 1)  # 19 anos: já está fora
    velho.save()
    criar_dancarino("Sai Logo", faixas["juvenil"])  # faz 19 em 20/05/2027
    novo = criar_dancarino("Novinho", faixas["juvenil"])
    novo.data_nascimento = date(2012, 1, 1)  # 14 anos: só sai em 2031
    novo.save()
    criar_dancarino("Sem Faixa", faixas["adulta"])  # Adulta não tem faixa

    resultado = fora_da_faixa(HOJE)
    assert [(f.pessoa.nome, f.ja_esta_fora, f.idade) for f in resultado] == [
        ("Velho", True, 19),
        ("Sai Logo", False, 18),
    ]
    assert resultado[1].passa_em == date(2027, 5, 20)


def test_idade_minima(faixas, criar_dancarino):
    p = criar_dancarino("Pequeno", faixas["juvenil"])
    p.data_nascimento = date(2015, 6, 1)  # 11 anos
    p.save()
    [f] = fora_da_faixa(HOJE)
    assert f.ja_esta_fora and f.idade == 11


def test_faixa_etaria_em_texto(invernadas):
    inv = invernadas["juvenil"]
    assert inv.faixa_etaria == ""
    inv.idade_minima, inv.idade_maxima = 13, 18
    assert inv.faixa_etaria == "13 a 18 anos"
    inv.idade_maxima = None
    assert inv.faixa_etaria == "a partir de 13 anos"
    inv.idade_minima, inv.idade_maxima = None, 7
    assert inv.faixa_etaria == "até 7 anos"


def test_editar_invernada_com_idade(client, invernadas):
    url = reverse("core:invernada_editar", args=[invernadas["juvenil"].pk])
    resposta = client.post(url, {"descricao": "Juvenil", "idade_minima": 15, "idade_maxima": 13})
    assert "A idade mínima não pode ser maior que a máxima." in resposta.content.decode()
    client.post(url, {"descricao": "Juvenil", "idade_minima": 13, "idade_maxima": 18})
    inv = Invernada.objects.get(pk=invernadas["juvenil"].pk)
    assert (inv.idade_minima, inv.idade_maxima) == (13, 18)
    html = client.get(reverse("core:configuracoes")).content.decode()
    assert "13 a 18 anos" in html


def test_pagina_conferir(client, faixas, criar_dancarino, congelar):
    congelar(HOJE)
    criar_dancarino("Sai Logo", faixas["juvenil"])
    html = client.get(reverse("cadastro:conferir")).content.decode()
    assert "Sai Logo" in html and "passa em 20/05/2027" in html
    assert "contato de emergência" in html
    assert reverse("cadastro:conferir") in client.get(reverse("core:painel")).content.decode()


def test_pagina_conferir_sem_faixa_explica_onde_definir(client, invernadas):
    html = client.get(reverse("cadastro:conferir")).content.decode()
    assert "Nenhuma invernada tem faixa de idade" in html


def test_tamanho_de_roupa_saiu():
    assert not any(f.name == "tamanho_roupa" for f in Pessoa._meta.get_fields())
    assert "tamanho_roupa" not in PessoaForm.base_fields
