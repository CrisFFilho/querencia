from django.db import models
from simple_history.models import HistoricalRecords

from cadastro.models import Invernada, Pessoa


class TipoEvento(models.TextChoices):
    RODEIO = "RODEIO", "Rodeio"
    ENART = "ENART", "ENART"
    FECARS = "FECARS", "FECARS"
    APRESENTACAO = "APRESENTACAO", "Apresentação"
    BAILE = "BAILE", "Baile"
    OUTRO = "OUTRO", "Outro"


EMOJI_TIPO = {
    TipoEvento.RODEIO: "🤠",
    TipoEvento.ENART: "🏆",
    TipoEvento.FECARS: "🎻",
    TipoEvento.APRESENTACAO: "💃",
    TipoEvento.BAILE: "🪗",
    TipoEvento.OUTRO: "🎉",
}


class Evento(models.Model):
    nome = models.CharField(max_length=150)
    tipo = models.CharField(max_length=15, choices=TipoEvento.choices)
    data_inicio = models.DateField("início")
    data_fim = models.DateField("fim", null=True, blank=True)
    local = models.CharField(max_length=200, blank=True)
    observacao = models.TextField("observação", blank=True)
    participantes = models.ManyToManyField(Pessoa, through="PessoaEvento", related_name="eventos")
    history = HistoricalRecords(table_name="eventos_historico")

    class Meta:
        db_table = "eventos"
        ordering = ["-data_inicio"]

    def __str__(self):
        return self.nome

    @property
    def emoji(self):
        return EMOJI_TIPO.get(self.tipo, "🎉")


class PessoaEvento(models.Model):
    evento = models.ForeignKey(
        Evento, on_delete=models.CASCADE, db_column="id_evento", related_name="pessoas_evento"
    )
    pessoa = models.ForeignKey(
        Pessoa, on_delete=models.CASCADE, db_column="id_pessoa", related_name="pessoas_evento"
    )
    invernada = models.ForeignKey(
        Invernada,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_invernada",
        related_name="pessoas_evento",
        help_text="Por qual invernada participou (opcional).",
    )
    observacao = models.TextField("observação", blank=True)
    history = HistoricalRecords(table_name="pessoas_evento_historico")

    class Meta:
        db_table = "pessoas_evento"
        verbose_name = "participante"
        verbose_name_plural = "participantes"
        ordering = ["pessoa__nome"]

    def __str__(self):
        return f"{self.pessoa} · {self.evento}"
