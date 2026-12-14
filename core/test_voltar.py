"""O "voltar" que volta para a tela anterior (core/static/js/voltar.js) depende destas marcações."""

from datetime import date

import pytest
from django.urls import reverse

from cadastro.models import Pessoa

pytestmark = pytest.mark.django_db


def test_paginas_carregam_o_script(client):
    assert "js/voltar.js" in client.get(reverse("core:painel")).content.decode()


def test_link_de_voltar_da_pessoa_cai_na_lista_quando_nao_ha_tela_anterior(client):
    pessoa = Pessoa.objects.create(nome="Ana", sexo="F", data_nascimento=date(2000, 1, 1))
    html = client.get(reverse("cadastro:detalhe", args=[pessoa.pk])).content.decode()
    assert f'<a href="{reverse("cadastro:lista")}" data-voltar' in html


def test_cancelar_do_formulario_volta(client):
    html = client.get(reverse("cadastro:criar")).content.decode()
    assert "data-voltar" in html


@pytest.mark.parametrize(
    "url", ["cadastro:lista", "cobrancas:lista", "acervo:lista", "mensalidades:lista"]
)
def test_filtros_trocam_o_endereco_sem_empilhar(client, url, invernadas, criar_dancarino):
    from mensalidades.services import gerar_mensalidades

    criar_dancarino("Beto", invernadas["juvenil"])
    gerar_mensalidades()
    html = client.get(reverse(url)).content.decode()
    assert 'hx-replace-url="true"' in html
    assert "hx-push-url" not in html
