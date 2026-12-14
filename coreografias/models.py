from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from simple_history.models import HistoricalRecords
from simple_history.utils import bulk_create_with_history

from cadastro.models import Invernada, Pessoa

DENTRO_DO_TABLADO = [MinValueValidator(0), MaxValueValidator(100)]


class Musica(models.Model):
    descricao = models.CharField("descrição", max_length=150)
    invernada = models.ForeignKey(
        Invernada,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="id_invernada",
        related_name="musicas",
        help_text="Deixe em branco se a música é de mais de uma invernada.",
    )
    history = HistoricalRecords(table_name="musicas_historico")

    class Meta:
        db_table = "musicas"
        verbose_name = "música"
        verbose_name_plural = "músicas"
        ordering = ["descricao"]

    def __str__(self):
        return self.descricao

    def novo_momento(self, copiar_de=None):
        """Cria o próximo momento. Com copiar_de, ele já começa com as posições daquele."""
        ordem = (self.momentos.aggregate(maior=models.Max("ordem"))["maior"] or 0) + 1
        momento = Momento.objects.create(musica=self, descricao=f"Momento {ordem}", ordem=ordem)
        if copiar_de is not None:
            bulk_create_with_history(
                [
                    Posicao(momento=momento, pessoa_id=p.pessoa_id, x=p.x, y=p.y)
                    for p in copiar_de.posicoes.all()
                ],
                Posicao,
            )
        return momento


class Momento(models.Model):
    """Uma formação dentro da música (entrada, meio, final…). Cada momento tem suas posições."""

    musica = models.ForeignKey(
        Musica, on_delete=models.CASCADE, db_column="id_musica", related_name="momentos"
    )
    descricao = models.CharField("descrição", max_length=80)
    ordem = models.PositiveSmallIntegerField(default=1)
    history = HistoricalRecords(table_name="momentos_historico")

    class Meta:
        db_table = "momentos"
        ordering = ["musica", "ordem", "id"]

    def __str__(self):
        return f"{self.musica} · {self.descricao}"


class Posicao(models.Model):
    """Onde cada dançarino fica no tablado num momento da música.

    x e y são porcentagens do tablado, para a posição valer em qualquer tamanho de tela:
    x vai da esquerda (0) para a direita (100); y vai do fundo do palco (0) até a frente (100).
    """

    momento = models.ForeignKey(
        Momento, on_delete=models.CASCADE, db_column="id_momento", related_name="posicoes"
    )
    pessoa = models.ForeignKey(
        Pessoa, on_delete=models.CASCADE, db_column="id_pessoa", related_name="posicoes"
    )
    x = models.DecimalField(max_digits=5, decimal_places=2, validators=DENTRO_DO_TABLADO)
    y = models.DecimalField(max_digits=5, decimal_places=2, validators=DENTRO_DO_TABLADO)
    history = HistoricalRecords(table_name="posicoes_historico")

    class Meta:
        db_table = "posicoes"
        verbose_name = "posição"
        verbose_name_plural = "posições"
        constraints = [
            models.UniqueConstraint(
                fields=["momento", "pessoa"],
                name="uma_posicao_por_pessoa_no_momento",
                violation_error_message="Essa pessoa já está no tablado nesse momento.",
            ),
            models.CheckConstraint(
                condition=Q(x__gte=0, x__lte=100, y__gte=0, y__lte=100),
                name="posicao_dentro_do_tablado",
                violation_error_message="A posição precisa ficar dentro do tablado.",
            ),
        ]

    def __str__(self):
        return f"{self.pessoa} em {self.momento}"
