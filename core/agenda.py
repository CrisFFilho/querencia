"""Agenda do CTG em formato de calendário (.ics): ensaios, eventos e aniversários.

Opcional. Dá para baixar o arquivo e importar no Google Agenda ou no calendário do celular
(fica uma cópia do momento), ou assinar o link (o calendário busca de novo sozinho, mas só
quando o sistema estiver acessível pela internet). ?invernada=<id> filtra ensaios e
aniversários de uma invernada.
"""

from datetime import UTC, date, datetime, timedelta

from django.http import HttpResponse
from django.utils import timezone

from cadastro.models import Invernada, Pessoa
from ensaios.models import Ensaio
from eventos.models import Evento

DURACAO_ENSAIO = timedelta(hours=2)  # o ensaio não tem hora de fim cadastrada
DIAS_PASSADOS = 60  # ensaios de até dois meses atrás continuam na agenda
DOMINIO = "querencia.ctg"


def _texto(valor: str) -> str:
    """Escapa um valor de texto (RFC 5545, seção 3.3.11)."""
    return valor.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _dobrar(linha: str) -> str:
    """Linhas de no máximo 75 bytes; a continuação começa com um espaço."""
    partes, atual = [], b""
    for caractere in linha:
        b = caractere.encode()
        if len(atual) + len(b) > (75 if not partes else 74):
            partes.append(atual.decode())
            atual = b""
        atual += b
    partes.append(atual.decode())
    return "\r\n ".join(partes)


def _utc(d: datetime) -> str:
    return d.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _dia(d: date) -> str:
    return d.strftime("%Y%m%d")


def _evento_ics(uid: str, resumo: str, inicio, fim, agora, extras=()) -> list[str]:
    linhas = ["BEGIN:VEVENT", f"UID:{uid}@{DOMINIO}", f"DTSTAMP:{_utc(agora)}"]
    if isinstance(inicio, datetime):
        linhas += [f"DTSTART:{_utc(inicio)}", f"DTEND:{_utc(fim)}"]
    else:
        linhas += [f"DTSTART;VALUE=DATE:{_dia(inicio)}", f"DTEND;VALUE=DATE:{_dia(fim)}"]
    linhas.append(f"SUMMARY:{_texto(resumo)}")
    linhas += list(extras)
    linhas.append("END:VEVENT")
    return linhas


def calendario(hoje: date, invernada: Invernada | None = None) -> str:
    agora = timezone.now()
    linhas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Querencia//Agenda do CTG//PT",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:" + _texto(f"CTG{f' · {invernada}' if invernada else ''}"),
        "X-WR-TIMEZONE:America/Sao_Paulo",
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
    ]

    ensaios = Ensaio.objects.filter(data__gte=hoje - timedelta(days=DIAS_PASSADOS)).select_related(
        "invernada"
    )
    if invernada:
        ensaios = ensaios.filter(invernada=invernada)
    for e in ensaios.order_by("data", "invernada_id"):
        resumo = f"Ensaio da {e.invernada}"
        extras = []
        if not e.is_realizado:
            resumo += " (cancelado)"
            extras.append("STATUS:CANCELLED")
        if e.local:
            extras.append(f"LOCATION:{_texto(e.local)}")
        if e.observacao:
            extras.append(f"DESCRIPTION:{_texto(e.observacao)}")
        if e.horario:
            inicio = timezone.make_aware(datetime.combine(e.data, e.horario))
            linhas += _evento_ics(
                f"ensaio-{e.pk}", resumo, inicio, inicio + DURACAO_ENSAIO, agora, extras
            )
        else:
            fim = e.data + timedelta(days=1)
            linhas += _evento_ics(f"ensaio-{e.pk}", resumo, e.data, fim, agora, extras)

    for ev in Evento.objects.order_by("data_inicio"):
        fim = (ev.data_fim or ev.data_inicio) + timedelta(days=1)
        extras = []
        if ev.local:
            extras.append(f"LOCATION:{_texto(ev.local)}")
        if ev.observacao:
            extras.append(f"DESCRIPTION:{_texto(ev.observacao)}")
        resumo = f"{ev.emoji} {ev.nome}"
        linhas += _evento_ics(f"evento-{ev.pk}", resumo, ev.data_inicio, fim, agora, extras)

    for p in Pessoa.objects.ativos().da_invernada(invernada).order_by("nome"):
        nasc = p.data_nascimento
        # Repete todo ano a partir do aniversário deste ano (29/02 cai em 28/02 nos outros anos).
        dia = min(nasc.day, 28) if nasc.month == 2 else nasc.day
        inicio = date(hoje.year, nasc.month, dia)
        linhas += _evento_ics(
            f"aniversario-{p.pk}",
            f"🎂 Aniversário de {p.nome}",
            inicio,
            inicio + timedelta(days=1),
            agora,
            ["RRULE:FREQ=YEARLY", "TRANSP:TRANSPARENT"],
        )

    linhas.append("END:VCALENDAR")
    return "\r\n".join(_dobrar(linha) for linha in linhas) + "\r\n"


def agenda_ics(request):
    pk = request.GET.get("invernada", "")
    invernada = Invernada.objects.filter(pk=pk).first() if pk.isdigit() else None
    resposta = HttpResponse(
        calendario(timezone.localdate(), invernada), content_type="text/calendar; charset=utf-8"
    )
    nome = "agenda-ctg.ics"
    if request.GET.get("baixar"):
        resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
    else:
        resposta["Content-Disposition"] = f'inline; filename="{nome}"'
    return resposta
