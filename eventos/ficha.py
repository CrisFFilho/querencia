"""Ficha de inscrição de um evento: o que rodeios e o ENART pedem de cada participante.

Nome, CPF, data de nascimento, idade no dia do evento, número do cartão tradicionalista e
invernada. Sai em Excel pronto para imprimir ou mandar; o que falta fica marcado em vermelho.
"""

import re
import unicodedata
from dataclasses import dataclass
from io import BytesIO

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

from cadastro.models import Invernada, PessoaInvernada
from core.invernada import invernada_atual

from .models import Evento, PessoaEvento

CABECALHO = [
    "Nº",
    "Nome",
    "CPF",
    "Data de nascimento",
    "Idade no evento",
    "Cartão tradicionalista",
    "Invernada",
]
LARGURAS = (5, 38, 17, 15, 10, 22, 15)
TAMANHO = 12


@dataclass
class Inscrito:
    participante: PessoaEvento
    invernada: Invernada | None
    idade: int

    @property
    def pessoa(self):
        return self.participante.pessoa

    @property
    def faltando(self) -> list[str]:
        faltando = []
        if not self.pessoa.cpf:
            faltando.append("CPF")
        if not self.pessoa.numero_cartao_tradicionalista:
            faltando.append("cartão tradicionalista")
        return faltando


def inscritos(evento: Evento, participantes) -> list[Inscrito]:
    """Cada participante com a invernada (a do evento ou, sem ela, a principal) e a idade."""
    participantes = list(participantes.select_related("pessoa", "invernada"))
    principais = {
        v.pessoa_id: v.invernada
        for v in PessoaInvernada.objects.filter(
            pessoa__in=[p.pessoa_id for p in participantes], is_principal=True
        ).select_related("invernada")
    }
    return [
        Inscrito(
            participante=p,
            invernada=p.invernada or principais.get(p.pessoa_id),
            idade=p.pessoa.idade_em(evento.data_inicio),
        )
        for p in sorted(participantes, key=lambda p: p.pessoa.nome.lower())
    ]


def _slug(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-") or "evento"


def excel(request, pk):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    from .views import _da_invernada

    evento = get_object_or_404(Evento, pk=pk)
    invernada = invernada_atual(request)
    lista = inscritos(evento, _da_invernada(evento.pessoas_evento.all(), invernada))

    wb = Workbook()
    ws = wb.active
    ws.title = "Inscrição"
    fino = Side(style="thin", color="78716C")
    borda = Border(left=fino, right=fino, top=fino, bottom=fino)
    centro = Alignment(horizontal="center", vertical="center", wrap_text=True)
    falta = PatternFill("solid", fgColor="FFE4E6")

    quando = f"{evento.data_inicio:%d/%m/%Y}"
    if evento.data_fim and evento.data_fim != evento.data_inicio:
        quando += f" a {evento.data_fim:%d/%m/%Y}"
    titulo = f"Ficha de inscrição · {evento.nome}"
    if invernada:
        titulo += f" · {invernada}"
    ws.append(["", titulo])
    ws.append(["", " · ".join(filter(None, [quando, evento.local]))])
    ws.append([])
    ws.append(CABECALHO)
    linha_cab = ws.max_row
    for celula in ws[linha_cab]:
        celula.font = Font(bold=True, size=TAMANHO)
        celula.fill = PatternFill("solid", fgColor="EDE9FE")
        celula.border = borda
        celula.alignment = centro
    ws.row_dimensions[linha_cab].height = 32

    for numero, i in enumerate(lista, start=1):
        p = i.pessoa
        ws.append(
            [
                numero,
                p.nome,
                p.cpf_formatado or "",
                p.data_nascimento,
                i.idade,
                p.numero_cartao_tradicionalista or "",
                str(i.invernada or ""),
            ]
        )
        r = ws.max_row
        ws.row_dimensions[r].height = 20
        for celula in ws[r]:
            celula.border = borda
            celula.font = Font(size=TAMANHO)
            celula.alignment = Alignment(vertical="center")
        for coluna in (1, 3, 4, 5, 6):
            ws.cell(r, coluna).alignment = centro
        ws.cell(r, 4).number_format = "DD/MM/YYYY"
        if not p.cpf:
            ws.cell(r, 3).fill = falta
        if not p.numero_cartao_tradicionalista:
            ws.cell(r, 6).fill = falta

    pendentes = sum(1 for i in lista if i.faltando)
    proxima = ws.max_row + 2
    ws.cell(proxima, 2, f"{len(lista)} participante{'s' if len(lista) != 1 else ''}").font = Font(
        bold=True, size=TAMANHO
    )
    if pendentes:
        aviso = ws.cell(proxima + 1, 2, f"{pendentes} com dado faltando (em vermelho)")
        aviso.font = Font(bold=True, size=TAMANHO, color="BE123C")

    ws["B1"].font = Font(bold=True, size=TAMANHO + 4)
    ws["B2"].font = Font(size=TAMANHO)
    for coluna, largura in zip("ABCDEFG", LARGURAS, strict=True):
        ws.column_dimensions[coluna].width = largura
    ws.freeze_panes = ws.cell(linha_cab + 1, 1)
    ws.print_title_rows = f"{linha_cab}:{linha_cab}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    ws.oddFooter.center.text = f"Gerado em {timezone.localtime():%d/%m/%Y} · página &P de &N"

    arquivo = BytesIO()
    wb.save(arquivo)
    nome = f"inscricao-{_slug(evento.nome)}-{evento.data_inicio:%Y-%m-%d}"
    if invernada:
        nome += f"-{_slug(str(invernada))}"
    resposta = HttpResponse(
        arquivo.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resposta["Content-Disposition"] = f'attachment; filename="{nome}.xlsx"'
    return resposta
