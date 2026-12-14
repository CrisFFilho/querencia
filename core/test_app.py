"""O sistema como app no celular: manifest, ícones, service worker e página de "sem conexão"."""

import json

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_manifest(client):
    resposta = client.get("/manifest.webmanifest")
    assert resposta.status_code == 200
    assert resposta["Content-Type"].startswith("application/manifest+json")
    dados = json.loads(resposta.content)
    assert dados["short_name"] == "Querência"
    assert dados["display"] == "standalone"
    assert dados["start_url"] == "/" and dados["scope"] == "/"
    tamanhos = {(i["sizes"], i.get("purpose", "any")) for i in dados["icons"]}
    assert {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")} <= tamanhos


def test_icones_existem():
    for nome in ("icone-192", "icone-512", "icone-maskable-512", "apple-touch-icon"):
        assert finders.find(f"app/{nome}.png"), nome


def test_service_worker_na_raiz_sem_cache(client):
    resposta = client.get("/sw.js")
    assert resposta.status_code == 200
    assert resposta["Content-Type"].startswith("text/javascript")
    assert resposta["Service-Worker-Allowed"] == "/"
    assert "no-cache" in resposta["Cache-Control"]
    assert '"/offline/"' in resposta.content.decode()


def test_pagina_sem_conexao_nao_depende_de_nada_de_fora(client):
    html = client.get("/offline/").content.decode()
    assert "Sem conexão com o galpão" in html
    assert "https://" not in html  # sem rede, não dá para buscar CSS nem fonte de fora


def test_paginas_apontam_para_o_manifest_e_o_icone_do_iphone(client):
    html = client.get(reverse("core:painel")).content.decode()
    assert 'rel="manifest" href="/manifest.webmanifest"' in html
    assert "app/apple-touch-icon.png" in html
    assert 'name="apple-mobile-web-app-capable" content="yes"' in html


def test_abre_por_qualquer_endereco_quando_o_env_libera(client, settings):
    """Pelo celular o endereço é o IP do PC na rede; o .env deste PC libera com '*'."""
    settings.ALLOWED_HOSTS = ["*"]
    assert client.get("/", HTTP_HOST="192.168.0.50:8000").status_code == 200
