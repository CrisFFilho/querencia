from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords

from cadastro.models import Invernada, Pessoa


class DiaSemana(models.IntegerChoices):
    # Mesma numeração do Python (date.weekday()): segunda = 0.
    SEGUNDA = 0, "Segunda"
    TERCA = 1, "Terça"
    QUARTA = 2, "Quarta"
    QUINTA = 3, "Quinta"
    SEXTA = 4, "Sexta"
    SABADO = 5, "Sábado"
    DOMINGO = 6, "Domingo"


class HorarioEnsaio(models.Model):
    """Horário fixo de uma invernada (ex.: Juvenil, terça, 19h30). Gera a agenda sozinho."""

    invernada = models.ForeignKey(
        Invernada,
        on_delete=models.CASCADE,
        db_column="id_invernada",
        related_name="horarios_ensaio",
    )
    dia_semana = models.PositiveSmallIntegerField("dia da semana", choices=DiaSemana.choices)
    horario = models.TimeField("horário")
    local = models.CharField(max_length=100, blank=True)
    # Até que dia a agenda já foi criada. A geração só cria datas depois dele, então um
    # ensaio excluído à mão não volta sozinho.
    gerado_ate = models.DateField("agenda criada até", null=True, blank=True, editable=False)
    history = HistoricalRecords(table_name="horarios_ensaio_historico")

    class Meta:
        db_table = "horarios_ensaio"
        verbose_name = "horário de ensaio"
        verbose_name_plural = "horários de ensaio"
        ordering = ["invernada_id", "dia_semana", "horario"]
        constraints = [
            models.UniqueConstraint(
                fields=["invernada", "dia_semana"],
                name="horario_unico_por_invernada_e_dia",
                violation_error_message="Essa invernada já tem ensaio fixo nesse dia da semana.",
            )
        ]

    def __str__(self):
        return f"{self.invernada} · {self.get_dia_semana_display()} {self.hora_curta}"

    @property
    def hora_curta(self):
        return hora_curta(self.horario)


def hora_curta(horario) -> str:
    """19:30 -> "19h30"; 19:00 -> "19h"."""
    if horario is None:
        return ""
    return f"{horario.hour}h{horario.minute:02d}" if horario.minute else f"{horario.hour}h"


class Ensaio(models.Model):
    data = models.DateField()
    invernada = models.ForeignKey(
        Invernada, on_delete=models.PROTECT, db_column="id_invernada", related_name="ensaios"
    )
    horario = models.TimeField("horário", null=True, blank=True)
    local = models.CharField(max_length=100, blank=True)
    is_realizado = models.BooleanField(
        "aconteceu",
        default=True,
        help_text="Desmarque se o ensaio não aconteceu (ou não vai acontecer, se for futuro).",
    )
    observacao = models.TextField("observação", blank=True)
    horario_fixo = models.ForeignKey(
        HorarioEnsaio,
        verbose_name="criado pelo horário fixo",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        db_column="id_horario_ensaio",
        related_name="ensaios",
    )
    history = HistoricalRecords(table_name="ensaios_historico")

    class Meta:
        db_table = "ensaios"
        ordering = ["-data", "invernada_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["data", "invernada"],
                name="ensaio_unico_por_dia_e_invernada",
                violation_error_message="Já existe ensaio dessa invernada nesse dia.",
            )
        ]

    def __str__(self):
        return f"{self.invernada} · {self.data:%d/%m/%Y}"

    @property
    def is_futuro(self):
        """Ainda não chegou o dia: só dá para registrar quem avisou que vai faltar."""
        return self.data > timezone.localdate()

    @property
    def is_hoje(self):
        return self.data == timezone.localdate()

    @property
    def quando(self):
        """Para ensaio futuro: "amanhã", "em 5 dias"…"""
        dias = (self.data - timezone.localdate()).days
        return "amanhã" if dias == 1 else f"em {dias} dias"

    @property
    def hora_curta(self):
        return hora_curta(self.horario)


class Falta(models.Model):
    pessoa = models.ForeignKey(
        Pessoa, on_delete=models.PROTECT, db_column="id_pessoa", related_name="faltas"
    )
    ensaio = models.ForeignKey(
        Ensaio, on_delete=models.CASCADE, db_column="id_ensaio", related_name="faltas"
    )
    is_avisou = models.BooleanField("avisou antes", default=False)
    motivo = models.TextField(blank=True)
    history = HistoricalRecords(table_name="faltas_historico")

    class Meta:
        db_table = "faltas"
        constraints = [
            models.UniqueConstraint(
                fields=["pessoa", "ensaio"],
                name="falta_unica_por_pessoa_e_ensaio",
                violation_error_message="Essa falta já foi registrada.",
            )
        ]

    def __str__(self):
        return f"{self.pessoa} · {self.ensaio}"

    def clean(self):
        if self.ensaio_id and not self.ensaio.is_realizado:
            raise ValidationError("Só dá para registrar falta em ensaio que aconteceu.")
        if self.ensaio_id and self.ensaio.is_futuro and not self.is_avisou:
            raise ValidationError(
                "Antes do ensaio, só dá para registrar quem avisou que vai faltar."
            )
