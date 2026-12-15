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

# Folha A4 deitada, em pontos (1 polegada = 72 pontos). A lista inteira cabe numa folha:
# a altura das linhas das pessoas é calculada para isso, sem o Excel encolher a página
# (encolher deixa algumas bordas mais grossas que outras na impressão). O "ajustar a uma
# página" fica sempre ligado como garantia: ele só encolhe quando passa, nunca aumenta.
MARGEM = {"left": 0.4, "right": 0.4, "top": 0.4, "bottom": 0.55, "header": 0.2, "footer": 0.25}
ALTURA_UTIL = 595.3 - (MARGEM["top"] + MARGEM["bottom"]) * 72
ALTURAS_FIXAS = {"titulo": 24, "data_limite": 18, "espaco": 6, "cabecalho": 34, "total": 18}
TOTAIS = 4  # Total, Recebido, Falta receber, Pagos
FOLGA = 12
ALTURA_MAXIMA = 30  # bom espaço para assinar
ALTURA_MINIMA = 18  # menos que isso a fonte 13 não cabe
LARGURAS = (5, 37, 13, 14, 7, 17, 40)  # Nº, Nome, Invernada, Valor, Pago, Data, Assinatura


def altura_das_linhas(pessoas: int) -> tuple[float, bool]:
    """Altura de cada linha de pessoa e se o Excel precisa encolher a folha para caber.

    Até umas 19 pessoas, cabe tudo em tamanho real. Mais que isso, as linhas ficam na altura
    mínima e o Excel encolhe a folha inteira para continuar numa página só.
    """
    f = ALTURAS_FIXAS
    fixo = f["titulo"] + f["data_limite"] + 2 * f["espaco"] + f["cabecalho"] + TOTAIS * f["total"]
    livre = ALTURA_UTIL - fixo - FOLGA
    altura = min(ALTURA_MAXIMA, int(livre / max(pessoas, 1)))
    if altura >= ALTURA_MINIMA:
        return altura, False
    return ALTURA_MINIMA, True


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

    altura, _ = altura_das_linhas(len(lista.linhas))
    alturas = ALTURAS_FIXAS
    ws.append(["", lista.titulo])
    ws.row_dimensions[1].height = alturas["titulo"]
    ws.append(["", f"Data limite: {lista.data_limite:%d/%m/%Y}"])
    ws.row_dimensions[2].height = alturas["data_limite"]
    ws.append([])
    ws.row_dimensions[3].height = alturas["espaco"]
    ws.append(CABECALHO)
    linha_cab = ws.max_row
    ws.row_dimensions[linha_cab].height = alturas["cabecalho"]
    for celula in ws[linha_cab]:
        celula.font = Font(bold=True, size=TAMANHO)
        celula.fill = PatternFill("solid", fgColor="FEF3C7")
        celula.border = borda
        celula.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for numero, linha in enumerate(lista.linhas, start=1):
        ws.append(_celulas(numero, linha))
        r = ws.max_row
        ws.row_dimensions[r].height = altura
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

    # append([]) não cria linha no openpyxl: a linha em branco é pulada à mão.
    ws.row_dimensions[ws.max_row + 1].height = alturas["espaco"]
    proxima = ws.max_row + 2
    for rotulo, valor in (
        ("Total", lista.total),
        ("Recebido", lista.recebido),
        ("Falta receber", lista.falta),
        ("Pagos", f"{lista.pagos} de {len(lista.linhas)}"),
    ):
        ws.cell(proxima, 2, rotulo).font = Font(bold=True, size=TAMANHO)
        total = ws.cell(proxima, 4, valor)
        total.number_format = FORMATO_MOEDA
        total.font = Font(bold=True, size=TAMANHO)
        total.alignment = Alignment(horizontal="right")
        ws.row_dimensions[proxima].height = alturas["total"]
        proxima += 1
    ws["B1"].font = Font(bold=True, size=TAMANHO + 4)
    ws["B2"].font = Font(size=TAMANHO)

    # Nome e assinatura bem largos. A soma cabe na largura da folha em tamanho real
    # (cada unidade de largura dá uns 5,6 pontos no papel; cabem uns 140).
    for coluna, largura in zip("ABCDEFG", LARGURAS, strict=True):
        ws.column_dimensions[coluna].width = largura
    ws.freeze_panes = ws.cell(linha_cab + 1, 1)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    for lado, polegadas in MARGEM.items():
        setattr(ws.page_margins, lado, polegadas)
    ws.print_options.horizontalCentered = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.oddFooter.center.text = f"Gerado em {timezone.localtime():%d/%m/%Y}"

    arquivo = BytesIO()
    wb.save(arquivo)
    resposta = HttpResponse(
        arquivo.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resposta["Content-Disposition"] = f'attachment; filename="{lista.nome_arquivo}.xlsx"'
    return resposta
