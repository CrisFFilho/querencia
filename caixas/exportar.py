"""Extrato de um caixa para a prestação de contas: planilha do Excel ou página para imprimir (PDF).

O período vem da URL: ?mes=2026-11 (um mês) ou ?ano=2026 (o ano inteiro). Sem nada, o mês atual.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from io import BytesIO

from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.formats import date_format

from .models import Caixa, TipoLancamento
from .services import extrato

ORIGENS = {
    "mensalidade": "Mensalidade",
    "cobranca": "Cobrança",
    "transferencia": "Transferência",
    "manual": "Lançamento à mão",
}
FORMATO_MOEDA = '"R$" #,##0.00;[Red]-"R$" #,##0.00'


@dataclass
class Periodo:
    inicio: date
    fim: date  # exclusivo
    rotulo: str  # "Novembro de 2026" / "Ano de 2026"
    sufixo: str  # para o nome do arquivo: "2026-11" / "2026"


def periodo(request, hoje: date) -> Periodo:
    ano = request.GET.get("ano", "")
    if re.fullmatch(r"\d{4}", ano) and 2000 <= int(ano) <= 2100:
        a = int(ano)
        return Periodo(date(a, 1, 1), date(a + 1, 1, 1), f"Ano de {a}", str(a))
    try:
        a, m = (int(p) for p in request.GET.get("mes", "").split("-"))
        inicio = date(a, m, 1)
    except (ValueError, TypeError):
        inicio = hoje.replace(day=1)
    fim = date(inicio.year + inicio.month // 12, inicio.month % 12 + 1, 1)
    rotulo = date_format(inicio, "F \\d\\e Y").capitalize()
    return Periodo(inicio, fim, rotulo, f"{inicio:%Y-%m}")


def dados_extrato(caixa: Caixa, per: Periodo) -> dict:
    """Lançamentos do período em ordem de data (o mais velho primeiro), com saldos e totais."""
    saldo_anterior, lancamentos = extrato(caixa, per.inicio, per.fim)
    lancamentos.reverse()
    entradas = sum(
        (lc.valor for lc in lancamentos if lc.tipo == TipoLancamento.ENTRADA), Decimal("0")
    )
    saidas = sum((lc.valor for lc in lancamentos if lc.tipo == TipoLancamento.SAIDA), Decimal("0"))
    for lc in lancamentos:
        lc.origem_texto = ORIGENS[lc.origem]
    return {
        "caixa": caixa,
        "periodo": per,
        "saldo_anterior": saldo_anterior,
        "lancamentos": lancamentos,
        "entradas": entradas,
        "saidas": saidas,
        "saldo_final": saldo_anterior + entradas - saidas,
    }


def _slug(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-") or "caixa"


def _caixa(pk):
    return get_object_or_404(Caixa.objects.select_related("invernada"), pk=pk)


def imprimir(request, pk):
    """Página limpa, pronta para imprimir ou salvar como PDF pelo navegador."""
    caixa = _caixa(pk)
    hoje = timezone.localdate()
    contexto = dados_extrato(caixa, periodo(request, hoje))
    contexto["gerado_em"] = timezone.localtime()
    return render(request, "caixas/imprimir.html", contexto)


def excel(request, pk):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    caixa = _caixa(pk)
    hoje = timezone.localdate()
    d = dados_extrato(caixa, periodo(request, hoje))

    wb = Workbook()
    ws = wb.active
    ws.title = "Extrato"
    negrito = Font(bold=True)
    fundo_cabecalho = PatternFill("solid", fgColor="E0E7FF")
    fundo_total = PatternFill("solid", fgColor="F5F5F4")
    linha_fina = Border(bottom=Side(style="thin", color="A8A29E"))

    ws.append([f"Extrato · {caixa.nome}"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"{caixa.get_tipo_display().split(' ', 1)[-1]} · {caixa.dono}"])
    ws.append([f"Período: {d['periodo'].rotulo}"])
    ws.append([f"Gerado em {timezone.localtime():%d/%m/%Y %H:%M}"])
    ws.append([])

    cabecalho = ["Data", "Descrição", "Origem", "Entrada", "Saída", "Saldo"]
    ws.append(cabecalho)
    linha_cab = ws.max_row
    for celula in ws[linha_cab]:
        celula.font = negrito
        celula.fill = fundo_cabecalho
        celula.border = linha_fina

    ws.append([d["periodo"].inicio, "Saldo anterior", "", None, None, d["saldo_anterior"]])
    ws.cell(ws.max_row, 2).font = Font(italic=True)
    for lc in d["lancamentos"]:
        entrada = lc.valor if lc.is_entrada else None
        saida = None if lc.is_entrada else lc.valor
        ws.append([lc.data, lc.descricao, lc.origem_texto, entrada, saida, lc.saldo_depois])

    ws.append(["", "Totais do período", "", d["entradas"], d["saidas"], d["saldo_final"]])
    for celula in ws[ws.max_row]:
        celula.font = negrito
        celula.fill = fundo_total

    for linha in ws.iter_rows(min_row=linha_cab + 1, max_row=ws.max_row):
        linha[0].number_format = "DD/MM/YYYY"
        linha[0].alignment = Alignment(horizontal="left")
        for celula in linha[3:6]:
            celula.number_format = FORMATO_MOEDA

    for coluna, largura in zip("ABCDEF", (12, 48, 18, 15, 15, 16), strict=True):
        ws.column_dimensions[coluna].width = largura
    ws.freeze_panes = ws.cell(linha_cab + 1, 1)

    arquivo = BytesIO()
    wb.save(arquivo)
    nome = f"extrato-{_slug(caixa.nome)}-{d['periodo'].sufixo}.xlsx"
    resposta = HttpResponse(
        arquivo.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
    return resposta
