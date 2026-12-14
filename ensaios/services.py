"""Agenda de ensaios: horários fixos de cada invernada viram ensaios nas próximas semanas.

Veja docs/modelo-de-dados.md, seção "Agenda de ensaios".
"""

from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.formats import date_format

from .models import Ensaio, HorarioEnsaio, hora_curta

SEMANAS_A_FRENTE = 4


def _datas_do_dia(dia_semana: int, inicio: date, fim: date):
    primeira = inicio + timedelta(days=(dia_semana - inicio.weekday()) % 7)
    atual = primeira
    while atual <= fim:
        yield atual
        atual += timedelta(days=7)


def gerar_agenda(horario: HorarioEnsaio, hoje: date | None = None) -> list[Ensaio]:
    """Cria os ensaios do horário até SEMANAS_A_FRENTE semanas. Pode rodar quantas vezes quiser.

    Só cria datas depois de `gerado_ate`, então um ensaio excluído à mão não volta. Se a
    invernada já tem ensaio nesse dia (criado à mão), deixa como está.
    """
    hoje = hoje or timezone.localdate()
    fim = hoje + timedelta(weeks=SEMANAS_A_FRENTE)
    inicio = max(hoje, horario.gerado_ate + timedelta(days=1)) if horario.gerado_ate else hoje
    criados = []
    with transaction.atomic():
        ocupados = set(
            Ensaio.objects.filter(
                invernada=horario.invernada, data__range=(inicio, fim)
            ).values_list("data", flat=True)
        )
        for data in _datas_do_dia(horario.dia_semana, inicio, fim):
            if data in ocupados:
                continue
            criados.append(
                Ensaio.objects.create(
                    data=data,
                    invernada=horario.invernada,
                    horario=horario.horario,
                    local=horario.local,
                    horario_fixo=horario,
                )
            )
        if horario.gerado_ate is None or horario.gerado_ate < fim:
            horario.gerado_ate = fim
            horario.save(update_fields=["gerado_ate"])
    return criados


def gerar_agendas(hoje: date | None = None) -> list[Ensaio]:
    """Todos os horários fixos. Roda no agendador, junto com as mensalidades."""
    criados = []
    for horario in HorarioEnsaio.objects.select_related("invernada"):
        criados += gerar_agenda(horario, hoje)
    return criados


def _futuros_sem_registro(horario: HorarioEnsaio, hoje: date):
    """Ensaios que o horário criou, que ainda não chegaram e ninguém mexeu na chamada."""
    return horario.ensaios.filter(data__gt=hoje, faltas__isnull=True)


def reprogramar(horario: HorarioEnsaio, dia_anterior: int, hoje: date | None = None):
    """Depois de editar um horário fixo: atualiza os ensaios futuros que ele criou.

    Mesmo dia da semana: troca horário e local, mantendo observação e cancelamentos.
    Outro dia: apaga os futuros sem avisos de falta e cria a agenda de novo no dia certo.
    """
    hoje = hoje or timezone.localdate()
    with transaction.atomic():
        if horario.dia_semana == dia_anterior:
            for ensaio in horario.ensaios.filter(data__gt=hoje):  # um a um, para o histórico
                ensaio.horario, ensaio.local = horario.horario, horario.local
                ensaio.save()
            return gerar_agenda(horario, hoje)
        for ensaio in _futuros_sem_registro(horario, hoje):
            ensaio.delete()
        horario.gerado_ate = hoje
        horario.save(update_fields=["gerado_ate"])
        return gerar_agenda(horario, hoje)


def remover_horario(horario: HorarioEnsaio, hoje: date | None = None) -> int:
    """Exclui o horário fixo e os ensaios futuros dele que ainda não têm avisos de falta."""
    hoje = hoje or timezone.localdate()
    with transaction.atomic():
        futuros = list(_futuros_sem_registro(horario, hoje))
        for ensaio in futuros:
            ensaio.delete()
        horario.delete()
    return len(futuros)


def horario_padrao(invernada, data: date) -> HorarioEnsaio | None:
    """O horário fixo da invernada naquele dia da semana, para preencher um ensaio criado à mão."""
    return HorarioEnsaio.objects.filter(invernada=invernada, dia_semana=data.weekday()).first()


def aviso_whatsapp(ensaio: Ensaio) -> str:
    """Texto pronto para colar no grupo da invernada."""
    from core.visual import estilo_invernada

    emoji = estilo_invernada(ensaio.invernada.descricao)[0]
    quando = date_format(ensaio.data, "l, d/m").capitalize()
    if ensaio.horario:
        quando += f" às {hora_curta(ensaio.horario)}"

    if not ensaio.is_realizado:
        linhas = [f"{emoji} *Ensaio da {ensaio.invernada} cancelado* 🌧️", f"📅 {quando}"]
        if ensaio.observacao:
            linhas.append(f"📝 {ensaio.observacao}")
        return "\n".join(linhas)

    linhas = [f"{emoji} *Ensaio da {ensaio.invernada}*", f"📅 {quando}"]
    if ensaio.local:
        linhas.append(f"📍 {ensaio.local}")
    if ensaio.observacao:
        linhas.append(f"📝 {ensaio.observacao}")
    avisos = ensaio.faltas.filter(is_avisou=True).select_related("pessoa").order_by("pessoa__nome")
    if avisos:
        linhas += ["", "Já avisaram que não vão:"]
        linhas += [f"• {f.pessoa.nome}" + (f" ({f.motivo})" if f.motivo else "") for f in avisos]
    return "\n".join(linhas)
