from django.core.exceptions import ValidationError
from django.db import models
from simple_history.models import HistoricalRecords

from cadastro.models import Invernada, Pessoa


class Ensaio(models.Model):
    data = models.DateField()
    invernada = models.ForeignKey(
        Invernada, on_delete=models.PROTECT, db_column="id_invernada", related_name="ensaios"
    )
    is_realizado = models.BooleanField("aconteceu", default=True)
    observacao = models.TextField("observação", blank=True)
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
