"""Lista de um mês para imprimir e colher assinatura, como as listas de papel do CTG.

CSV (abre no Excel em português: separado por ponto e vírgula, com BOM para os acentos) ou
planilha do Excel já formatada para imprimir (colunas largas, linhas altas, bordas).
Com uma invernada escolhida no seletor, só as linhas que ela cobra.
"""

import csv
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from io import BytesIO, StringIO

from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.formats import date_format

from core.invernada import invernada_atual
from core.templatetags.ctg import brl

from .models import Mensalidade

CABECALHO = [
    "Nº",
    "Nome",
    "Invernada",
    "Valor",
    "Pago",
    "Data do pagamento",
    "Assinatura",
]
FORMATO_MOEDA = '"R$" #,##0.00'
TAMANHO = 13  # fonte da planilha do Excel, maior que o padrão para ler e assinar no papel


@dataclass
class ListaMes:
    titulo: str  # "Mensalidade de dezembro de 2026 · Adulta"
    data_limite: date
    linhas: list  # MensalidadePessoa, em ordem de nome
    nome_arquivo: str  # sem extensão
    total: Decimal
    recebido: Decimal
    pagos: int

    @property
    def falta(self) -> Decimal:
        return self.total - self.recebido


def _slug(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")


def lista_mes(request, ano: int, mes: int) -> ListaMes:
    try:
        competencia = date(ano, mes, 1)
    except ValueError:
        raise Http404 from None
    mensalidade = get_object_or_404(Mensalidade, competencia=competencia)
    invernada = invernada_atual(request)
    linhas = mensalidade.linhas.select_related("pessoa", "invernada").order_by("pessoa__nome")
    if invernada:
        linhas = linhas.filter(invernada=invernada)
    linhas = list(linhas)

    titulo = f"Mensalidade de {date_format(competencia, 'F \\d\\e Y')}"
    nome_arquivo = f"mensalidades-{competencia:%Y-%m}"
    if invernada:
        titulo += f" · {invernada}"
        nome_arquivo += f"-{_slug(str(invernada))}"
    return ListaMes(
        titulo=titulo,
        data_limite=mensalidade.data_limite,
        linhas=linhas,
        nome_arquivo=nome_arquivo,
        total=sum((linha.valor for linha in linhas), Decimal("0")),
        recebido=sum((linha.valor for linha in linhas if linha.is_pago), Decimal("0")),
        pagos=sum(1 for linha in linhas if linha.is_pago),
    )


def _texto(valor: str) -> str:
    """Evita que o Excel leia um nome começando com = + - @ como fórmula."""
    return f"'{valor}" if valor[:1] in ("=", "+", "-", "@") else valor


def _celulas(numero: int, linha) -> list:
    return [
        numero,
        _texto(linha.pessoa.nome),
        str(linha.invernada or ""),
        linha.valor,
        "Sim" if linha.is_pago else "Não",
        linha.data_pagamento,
        "",
    ]


def csv_mes(request, ano, mes):
    lista = lista_mes(request, ano, mes)
    saida = StringIO()
    escritor = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    # Título na coluna do nome, que é a larga quando a planilha é aberta.
    escritor.writerow(["", lista.titulo])
    escritor.writerow(["", f"Data limite: {lista.data_limite:%d/%m/%Y}"])
    escritor.writerow([])
    escritor.writerow(CABECALHO)
    for numero, linha in enumerate(lista.linhas, start=1):
        celulas = _celulas(numero, linha)
        celulas[3] = brl(celulas[3])
        celulas[5] = f"{celulas[5]:%d/%m/%Y}" if celulas[5] else ""
        escritor.writerow(celulas)
    escritor.writerow([])
    escritor.writerow(["", "Total", "", brl(lista.total)])
    escritor.writerow(["", "Recebido", "", brl(lista.recebido)])
    escritor.writerow(["", "Falta receber", "", brl(lista.falta)])
    escritor.writerow(["", "Pagos", "", f"{lista.pagos} de {len(lista.linhas)}"])

    resposta = HttpResponse("﻿" + saida.getvalue(), content_type="text/csv; charset=utf-8")
    resposta["Content-Disposition"] = f'attachment; filename="{lista.nome_arquivo}.csv"'
    return resposta


def excel_mes(request, ano, mes):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    lista = lista_mes(request, ano, mes)
    wb = Workbook()
    ws = wb.active
    ws.title = "Mensalidades"
    fino = Side(style="thin", color="78716C")
    borda = Border(left=fino, right=fino, top=fino, bottom=fino)
    meio = Alignment(vertical="center")
    centro = Alignment(horizontal="center", vertical="center")

    ws.append(["", lista.titulo])
    ws.append(["", f"Data limite: {lista.data_limite:%d/%m/%Y}"])
    ws.append([])
    ws.append(CABECALHO)
    linha_cab = ws.max_row
    for celula in ws[linha_cab]:
        celula.font = Font(bold=True, size=TAMANHO)
        celula.fill = PatternFill("solid", fgColor="FEF3C7")
        celula.border = borda
        celula.alignment = centro

    for numero, linha in enumerate(lista.linhas, start=1):
        ws.append(_celulas(numero, linha))
        r = ws.max_row
        ws.row_dimensions[r].height = 30  # espaço para assinar à mão
        for celula in ws[r]:
            celula.border = borda
            celula.alignment = meio
            celula.font = Font(size=TAMANHO)
        for coluna in (1, 5, 6):
            ws.cell(r, coluna).alignment = centro
        ws.cell(r, 4).number_format = FORMATO_MOEDA
        ws.cell(r, 6).number_format = "DD/MM/YYYY"
        if not linha.is_pago:
            ws.cell(r, 5).font = Font(bold=True, size=TAMANHO, color="BE123C")

    ws.append([])
    for rotulo, valor in (
        ("Total", lista.total),
        ("Recebido", lista.recebido),
        ("Falta receber", lista.falta),
        ("Pagos", f"{lista.pagos} de {len(lista.linhas)}"),
    ):
        ws.append(["", rotulo, "", valor])
        ws.cell(ws.max_row, 2).font = Font(bold=True, size=TAMANHO)
        ws.cell(ws.max_row, 4).number_format = FORMATO_MOEDA
        ws.cell(ws.max_row, 4).font = Font(bold=True, size=TAMANHO)
        ws.cell(ws.max_row, 4).alignment = Alignment(horizontal="right")
    ws["B1"].font = Font(bold=True, size=TAMANHO + 4)
    ws["B2"].font = Font(size=TAMANHO)

    # Larguras pensadas para a fonte maior: nome e assinatura bem largos.
    for coluna, largura in zip("ABCDEFG", (5, 42, 14, 15, 8, 20, 48), strict=True):
        ws.column_dimensions[coluna].width = largura
    ws.freeze_panes = ws.cell(linha_cab + 1, 1)
    ws.print_title_rows = f"{linha_cab}:{linha_cab}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.oddFooter.center.text = f"Gerado em {timezone.localtime():%d/%m/%Y} · página &P de &N"

    arquivo = BytesIO()
    wb.save(arquivo)
    resposta = HttpResponse(
        arquivo.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resposta["Content-Disposition"] = f'attachment; filename="{lista.nome_arquivo}.xlsx"'
    return resposta
