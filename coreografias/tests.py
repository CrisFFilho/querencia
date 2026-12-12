import re
from decimal import Decimal

import pytest
from django.db import IntegrityError
from django.urls import reverse

from .models import Momento, Musica, Posicao

pytestmark = pytest.mark.django_db


@pytest.fixture
def musica():
    musica = Musica.objects.create(descricao="Pezinho")
    musica.novo_momento()
    return musica


@pytest.fixture
def momento(musica):
    return musica.momentos.get()


@pytest.fixture
def joao(invernadas, criar_dancarino):
    return criar_dancarino("João da Silva", invernadas["adulta"])


def test_telas_abrem(client, musica, momento, joao):
    Posicao.objects.create(momento=momento, pessoa=joao, x=Decimal("12.5"), y=Decimal("40"))
    for url in [
        reverse("coreografias:lista"),
        reverse("coreografias:criar"),
        reverse("coreografias:escalacao", args=[musica.pk]),
        reverse("coreografias:escalacao", args=[musica.pk]) + f"?momento={momento.pk}",
        reverse("coreografias:editar", args=[musica.pk]),
        reverse("coreografias:excluir", args=[musica.pk]),
        reverse("coreografias:momento_editar", args=[momento.pk]),
        reverse("coreografias:momento_excluir", args=[momento.pk]),
    ]:
        assert client.get(url).status_code == 200, url
    # Posições com ponto decimal (e não vírgula), senão o CSS quebra.
    pagina = client.get(reverse("coreografias:escalacao", args=[musica.pk])).content.decode()
    assert "left: 12.50%" in pagina
    assert 'style="left: 4.0%"' in pagina  # lateral
    assert "," not in "".join(re.findall(r"(?:left|right|top): ([^;\"]*)", pagina))
    assert "," not in re.search(r'data-colunas="([^"]*)"', pagina).group(1)


def test_criar_musica_ja_cria_o_primeiro_momento(client):
    client.post(reverse("coreografias:criar"), {"descricao": "Balaio"})
    assert list(Musica.objects.get().momentos.values_list("descricao", flat=True)) == ["Momento 1"]


def test_novo_momento_copia_as_posicoes(client, musica, momento, joao):
    Posicao.objects.create(momento=momento, pessoa=joao, x=10, y=20)
    client.post(reverse("coreografias:momento_criar", args=[musica.pk]), {"copiar": momento.pk})
    novo = musica.momentos.last()
    assert (novo.descricao, novo.ordem) == ("Momento 2", 2)
    copia = novo.posicoes.get()
    assert (copia.pessoa, copia.x, copia.y) == (joao, 10, 20)
    assert copia.history.count() == 1
    # Mexer no novo não mexe no primeiro.
    client.post(
        reverse("coreografias:posicionar", args=[novo.pk]), {"pessoa": joao.pk, "x": 80, "y": 80}
    )
    assert momento.posicoes.get().x == 10


def test_nao_exclui_o_ultimo_momento(client, musica, momento):
    client.post(reverse("coreografias:momento_excluir", args=[momento.pk]))
    assert Momento.objects.filter(pk=momento.pk).exists()
    segundo = musica.novo_momento()
    client.post(reverse("coreografias:momento_excluir", args=[segundo.pk]))
    assert not Momento.objects.filter(pk=segundo.pk).exists()


def test_posicionar_cria_e_depois_move(client, momento, joao):
    url = reverse("coreografias:posicionar", args=[momento.pk])
    assert client.post(url, {"pessoa": joao.pk, "x": "10", "y": "20"}).status_code == 204
    assert client.post(url, {"pessoa": joao.pk, "x": "55.555", "y": "130"}).status_code == 204
    posicao = Posicao.objects.get(momento=momento, pessoa=joao)
    assert (posicao.x, posicao.y) == (Decimal("55.56"), Decimal("100.00"))
    assert posicao.history.count() == 2


def test_posicao_invalida(client, momento, joao):
    url = reverse("coreografias:posicionar", args=[momento.pk])
    assert client.post(url, {"pessoa": joao.pk, "x": "abc", "y": "1"}).status_code == 400
    assert client.post(url, {"pessoa": joao.pk, "x": "nan", "y": "1"}).status_code == 400
    assert not Posicao.objects.exists()


def test_remover_e_limpar(client, momento, joao):
    Posicao.objects.create(momento=momento, pessoa=joao, x=1, y=1)
    client.post(reverse("coreografias:remover", args=[momento.pk]), {"pessoa": joao.pk})
    assert not Posicao.objects.exists()
    Posicao.objects.create(momento=momento, pessoa=joao, x=1, y=1)
    client.post(reverse("coreografias:limpar", args=[momento.pk]))
    assert not Posicao.objects.exists()


def test_banco_mostra_quem_esta_fora_do_momento(client, musica, momento, joao):
    url = reverse("coreografias:escalacao", args=[musica.pk])
    assert [p.pk for p in client.get(url).context["banco"]] == [joao.pk]
    Posicao.objects.create(momento=momento, pessoa=joao, x=1, y=1)
    assert client.get(url).context["banco"] == []
    segundo = musica.novo_momento()
    resposta = client.get(f"{url}?momento={segundo.pk}")
    assert [p.pk for p in resposta.context["banco"]] == [joao.pk]


def test_banco_de_dados_recusa_posicao_fora_do_tablado(momento, joao):
    with pytest.raises(IntegrityError):
        Posicao.objects.create(momento=momento, pessoa=joao, x=101, y=1)
