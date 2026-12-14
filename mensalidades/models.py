from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from simple_history.models import HistoricalRecords

from cadastro.models import Invernada, Pessoa
from core.choices import FormaPagamento


class RegraMultiplasInvernadas(models.TextChoices):
    PRINCIPAL = "PRINCIPAL", "Valor da invernada principal"
    MAIOR = "MAIOR", "Valor da invernada mais cara"
    MENOR = "MENOR", "Valor da invernada mais barata"
    SOMA = "SOMA", "Soma de todas as invernadas"


class ValorMensalidade(models.Model):
    invernada = models.OneToOneField(
        Invernada,
        on_delete=models.CASCADE,
        db_column="id_invernada",
        related_name="valor_mensalidade",
    )
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    acrescimo_como_extra = models.DecimalField(
        "acréscimo como extra",
        max_digits=10,
        decimal_places=2,
        default=Decimal("0"),
        help_text="Valor a mais para quem dança nesta invernada sem ser a principal.",
    )
    history = HistoricalRecords(table_name="valores_mensalidade_historico")

    class Meta:
        db_table = "valores_mensalidade"
        verbose_name = "valor de mensalidade"
        verbose_name_plural = "valores de mensalidade"
        ordering = ["invernada_id"]

    def __str__(self):
        return f"{self.invernada}: {self.valor}"


class ConfiguracaoMensalidade(models.Model):
    """Tabela de uma linha só (id = 1). Use ConfiguracaoMensalidade.carregar()."""

    dia_limite = models.PositiveSmallIntegerField(
        "dia limite para pagar",
        default=10,
        validators=[MinValueValidator(1), MaxValueValidator(28)],
        help_text="De 1 a 28, para funcionar também em fevereiro.",
    )
    regra_multiplas_invernadas = models.CharField(
        "regra para quem dança em mais de uma invernada",
        max_length=10,
        choices=RegraMultiplasInvernadas.choices,
        default=RegraMultiplasInvernadas.PRINCIPAL,
    )
    history = HistoricalRecords(table_name="configuracoes_mensalidade_historico")

    class Meta:
        db_table = "configuracoes_mensalidade"
        verbose_name = "configuração de mensalidade"
        verbose_name_plural = "configuração de mensalidade"

    def __str__(self):
        return "Configuração de mensalidade"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def carregar(cls):
        config, _ = cls.objects.get_or_create(pk=1)
        return config


class Mensalidade(models.Model):
    competencia = models.DateField("competência", unique=True, help_text="Sempre o dia 01.")
    data_limite = models.DateField("data limite")
    observacao = models.TextField("observação", blank=True)
    history = HistoricalRecords(table_name="mensalidades_historico")

    class Meta:
        db_table = "mensalidades"
        ordering = ["-competencia"]

    def __str__(self):
        return f"{self.competencia:%m/%Y}"

    def save(self, *args, **kwargs):
        self.competencia = self.competencia.replace(day=1)
        super().save(*args, **kwargs)


class MensalidadePessoa(models.Model):
    pessoa = models.ForeignKey(
        Pessoa, on_delete=models.PROTECT, db_column="id_pessoa", related_name="mensalidades"
    )
    mensalidade = models.ForeignKey(
        Mensalidade, on_delete=models.CASCADE, db_column="id_mensalidade", related_name="linhas"
    )
    # Guardada na geração (não segue o cadastro): se a pessoa trocar de invernada depois,
    # os meses antigos continuam com quem cobrava na época.
    invernada = models.ForeignKey(
        Invernada,
        verbose_name="invernada que cobra",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="id_invernada",
        related_name="mensalidades_pessoa",
        help_text="A do valor que a pessoa paga. O coordenador dela cuida dessa cobrança.",
    )
    # blank=True: se vier vazio, o valor é calculado pelas regras ao salvar.
    valor = models.DecimalField(max_digits=10, decimal_places=2, blank=True)
    is_pago = models.BooleanField("pago", default=False)
    data_pagamento = models.DateField("data do pagamento", null=True, blank=True)
    forma_pagamento = models.CharField(
        "forma de pagamento", max_length=15, choices=FormaPagamento.choices, blank=True
    )
    history = HistoricalRecords(table_name="mensalidades_pessoa_historico")

    class Meta:
        db_table = "mensalidades_pessoa"
        verbose_name = "mensalidade da pessoa"
        verbose_name_plural = "mensalidades das pessoas"
        ordering = ["pessoa__nome"]
        constraints = [
            models.UniqueConstraint(
                fields=["pessoa", "mensalidade"],
                name="uma_mensalidade_por_pessoa_por_mes",
                violation_error_message="Essa pessoa já tem mensalidade nesse mês.",
            )
        ]

    def __str__(self):
        return f"{self.pessoa} · {self.mensalidade}"

    def save(self, *args, **kwargs):
        from .services import calcular, invernada_que_cobra

        if self.valor is None:
            self.valor, invernada_id = calcular(self.pessoa)
            self.invernada_id = self.invernada_id or invernada_id
        elif self.invernada_id is None:
            self.invernada_id = invernada_que_cobra(self.pessoa)
        super().save(*args, **kwargs)

    @property
    def is_vencida(self):
        from django.utils import timezone

        return not self.is_pago and self.mensalidade.data_limite < timezone.localdate()
