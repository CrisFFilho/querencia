from decimal import Decimal

from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone
from simple_history.models import HistoricalRecords

from cadastro.models import Pessoa
from core.choices import FormaPagamento


class Cobranca(models.Model):
    pessoa = models.ForeignKey(
        Pessoa,
        verbose_name="pessoa do CTG",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_pessoa",
        related_name="cobrancas",
    )
    nome_devedor = models.CharField("nome de quem deve", max_length=150, blank=True)
    telefone_devedor = models.CharField("telefone de quem deve", max_length=20, blank=True)
    descricao = models.CharField("descrição", max_length=200)
    valor_total = models.DecimalField("valor total", max_digits=10, decimal_places=2)
    data = models.DateField(default=timezone.localdate)
    observacao = models.TextField("observação", blank=True)
    history = HistoricalRecords(table_name="cobrancas_historico")

    class Meta:
        db_table = "cobrancas"
        verbose_name = "cobrança"
        ordering = ["-data", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(pessoa__isnull=False, nome_devedor="")
                    | (Q(pessoa__isnull=True) & ~Q(nome_devedor=""))
                ),
                name="cobranca_interna_ou_externa",
                violation_error_message=(
                    "Escolha uma pessoa do CTG ou escreva o nome de quem deve (só um dos dois)."
                ),
            )
        ]

    def __str__(self):
        return f"{self.descricao} · {self.devedor}"

    @property
    def is_interna(self):
        return self.pessoa_id is not None

    @property
    def devedor(self):
        return self.pessoa.nome if self.pessoa_id else self.nome_devedor

    @property
    def valor_pago(self):
        return self.parcelas.filter(is_pago=True).aggregate(t=Sum("valor"))["t"] or Decimal("0")

    @property
    def saldo(self):
        return self.valor_total - self.valor_pago


class Parcela(models.Model):
    cobranca = models.ForeignKey(
        Cobranca, on_delete=models.CASCADE, db_column="id_cobranca", related_name="parcelas"
    )
    numero = models.PositiveSmallIntegerField("número")
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    data_vencimento = models.DateField("vencimento")
    is_pago = models.BooleanField("pago", default=False)
    data_pagamento = models.DateField("data do pagamento", null=True, blank=True)
    forma_pagamento = models.CharField(
        "forma de pagamento", max_length=15, choices=FormaPagamento.choices, blank=True
    )
    history = HistoricalRecords(table_name="parcelas_historico")

    class Meta:
        db_table = "parcelas"
        ordering = ["cobranca_id", "numero"]
        constraints = [
            models.UniqueConstraint(
                fields=["cobranca", "numero"],
                name="parcela_numero_unico",
                violation_error_message="Já existe parcela com esse número nessa cobrança.",
            )
        ]

    def __str__(self):
        return f"Parcela {self.numero} · {self.cobranca.descricao}"

    @property
    def is_vencida(self):
        return not self.is_pago and self.data_vencimento < timezone.localdate()
