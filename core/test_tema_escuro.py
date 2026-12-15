"""Tema escuro: o CSS gerado está em dia com o gerador e toda página tem o botão do tema."""

import importlib.util
from pathlib import Path

import pytest

GERADOR = Path(__file__).resolve().parent / "tema_escuro" / "gerar.py"


def carregar_gerador():
    spec = importlib.util.spec_from_file_location("gerar_tema_escuro", GERADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_css_gerado_esta_em_dia_com_o_gerador():
    gerar = carregar_gerador()
    atual = gerar.DESTINO.read_text(encoding="utf-8")
    assert atual == gerar.gerar(), "Rode: docker compose exec web python core/tema_escuro/gerar.py"


def test_tons_escuros_invertem_a_escala():
    gerar = carregar_gerador()
    tons = gerar.tons_escuros(gerar.PALETA["emerald"])
    claros = gerar.PALETA["emerald"].split()
    assert tons[400] == f"#{claros[4]}" and tons[500] == f"#{claros[5]}"  # os do meio ficam
    assert tons[700] == f"#{claros[3]}"  # texto escuro vira claro
    assert tons[950] == f"#{claros[0]}"


@pytest.mark.django_db
def test_pagina_tem_o_botao_e_o_css_do_tema(client):
    html = client.get("/").content.decode()
    assert "tema-escuro.css" in html
    assert "@custom-variant dark" in html
    assert html.count("data-tema class=") == 2  # menu lateral e gaveta do celular
    assert "ctg.tema" in html  # aplica antes de desenhar, sem piscar branco
