from django.db import models
from django.db.models import Q
from django.utils import timezone
from simple_history.models import HistoricalRecords

from cadastro.models import Pessoa


class EstadoConservacao(models.TextChoices):
    BOM = "BOM", "Bom"
    REGULAR = "REGULAR", "Regular"
    RUIM = "RUIM", "Ruim"


class Pilcha(models.Model):
    descricao = models.CharField("descrição", max_length=150)
    tipo = models.CharField(max_length=60, blank=True, help_text="Vestido, bombacha, camisa…")
    tamanho = models.CharField(max_length=10, blank=True)
    estado_conservacao = models.CharField(
        "estado de conservação", max_length=10, choices=EstadoConservacao.choices, blank=True
    )
    observacao = models.TextField("observação", blank=True)
    history = HistoricalRecords(table_name="pilchas_historico")

    class Meta:
        db_table = "pilchas"
        ordering = ["descricao"]

    def __str__(self):
        return self.descricao

    @property
    def emprestimo_aberto(self):
        return self.emprestimos.filter(data_devolucao__isnull=True).select_related("pessoa").first()


class EmprestimoPilcha(models.Model):
    pilcha = models.ForeignKey(
        Pilcha, on_delete=models.PROTECT, db_column="id_pilcha", related_name="emprestimos"
    )
    pessoa = models.ForeignKey(
        Pessoa, on_delete=models.PROTECT, db_column="id_pessoa", related_name="emprestimos_pilcha"
    )
    data_emprestimo = models.DateField("emprestada em", default=timezone.localdate)
    data_devolucao_prevista = models.DateField("devolver até", null=True, blank=True)
    data_devolucao = models.DateField("devolvida em", null=True, blank=True)
    observacao = models.TextField("observação", blank=True)
    history = HistoricalRecords(table_name="emprestimos_pilcha_historico")

    class Meta:
        db_table = "emprestimos_pilcha"
        verbose_name = "empréstimo de pilcha"
        verbose_name_plural = "empréstimos de pilcha"
        ordering = ["-data_emprestimo", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["pilcha"],
                condition=Q(data_devolucao__isnull=True),
                name="um_emprestimo_aberto_por_pilcha",
                violation_error_message="Essa pilcha já está emprestada.",
            )
        ]

    def __str__(self):
        return f"{self.pilcha} → {self.pessoa}"

    @property
    def is_atrasado(self):
        return (
            self.data_devolucao is None
            and self.data_devolucao_prevista is not None
            and self.data_devolucao_prevista < timezone.localdate()
        )
