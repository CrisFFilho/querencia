from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import DecimalField, F, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from simple_history.models import HistoricalRecords

from cadastro.models import Invernada
from cobrancas.models import Parcela
from mensalidades.models import MensalidadePessoa

ZERO = Value(Decimal("0"), output_field=DecimalField(max_digits=12, decimal_places=2))


class TipoCaixa(models.TextChoices):
    BANCO = "BANCO", "🏦 Conta no banco"
    DINHEIRO = "DINHEIRO", "💵 Dinheiro vivo"
    OUTRO = "OUTRO", "👛 Outro"


class TipoLancamento(models.TextChoices):
    ENTRADA = "ENTRADA", "➕ Entrada"
    SAIDA = "SAIDA", "➖ Saída"


class CaixaQuerySet(models.QuerySet):
    def ativos(self):
        return self.filter(is_ativo=True)

    def da_invernada(self, invernada):
        """Os caixas da invernada e os de todas. Sem invernada (None), todos."""
        if invernada is None:
            return self
        return self.filter(Q(invernada=invernada) | Q(invernada__isnull=True))

    def com_saldo(self):
        entradas = Sum("lancamentos__valor", filter=Q(lancamentos__tipo=TipoLancamento.ENTRADA))
        saidas = Sum("lancamentos__valor", filter=Q(lancamentos__tipo=TipoLancamento.SAIDA))
        return self.annotate(
            total_entradas=Coalesce(entradas, ZERO),
            total_saidas=Coalesce(saidas, ZERO),
        ).annotate(saldo_calc=F("saldo_inicial") + F("total_entradas") - F("total_saidas"))


class Caixa(models.Model):
    """Onde o dinheiro fica: uma conta no banco, a caixinha de dinheiro, uma carteira digital."""

    nome = models.CharField(max_length=80, help_text="Ex.: Sicredi, Caixinha do galpão, Pix.")
    tipo = models.CharField(max_length=10, choices=TipoCaixa.choices, default=TipoCaixa.BANCO)
    invernada = models.ForeignKey(
        Invernada,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_invernada",
        related_name="caixas",
        help_text="De uma invernada só, ou em branco para um caixa de todas (do CTG).",
    )
    detalhes = models.CharField(
        max_length=200, blank=True, help_text="Banco, agência, conta, chave Pix… (opcional)"
    )
    saldo_inicial = models.DecimalField(
        "saldo inicial",
        max_digits=12,
        decimal_places=2,
        default=Decimal("0"),
        help_text="Quanto tinha nele quando começou a usar o sistema.",
    )
    is_ativo = models.BooleanField(
        "ativo",
        default=True,
        help_text="Desativado, some das escolhas de pagamento, mas o extrato continua.",
    )
    history = HistoricalRecords(table_name="caixas_historico")

    objects = CaixaQuerySet.as_manager()

    class Meta:
        db_table = "caixas"
        ordering = [F("invernada").asc(nulls_first=True), "nome"]
        constraints = [
            models.UniqueConstraint(
                fields=["invernada", "nome"],
                nulls_distinct=False,
                name="caixa_nome_unico_na_invernada",
                violation_error_message="Já existe um caixa com esse nome nessa invernada.",
            )
        ]

    def __str__(self):
        return f"{self.emoji} {self.nome} · {self.dono}"

    @property
    def emoji(self):
        return self.get_tipo_display().split()[0]

    @property
    def dono(self):
        return self.invernada.descricao if self.invernada_id else "Todas as invernadas"

    @property
    def saldo(self):
        if hasattr(self, "saldo_calc"):
            return self.saldo_calc
        return Caixa.objects.com_saldo().get(pk=self.pk).saldo_calc


class Lancamento(models.Model):
    """Uma entrada ou saída de dinheiro num caixa.

    Pagamentos de mensalidade e de parcela criam o seu lançamento sozinhos (e o apagam se o
    pagamento for desfeito). Uma transferência são dois lançamentos com a mesma chave.
    """

    caixa = models.ForeignKey(
        Caixa, on_delete=models.PROTECT, db_column="id_caixa", related_name="lancamentos"
    )
    tipo = models.CharField(max_length=10, choices=TipoLancamento.choices)
    valor = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    data = models.DateField(default=timezone.localdate)
    descricao = models.CharField("descrição", max_length=200)
    mensalidade_pessoa = models.OneToOneField(
        MensalidadePessoa,
        null=True,
        blank=True,
        editable=False,
        on_delete=models.CASCADE,
        db_column="id_mensalidade_pessoa",
        related_name="lancamento",
    )
    parcela = models.OneToOneField(
        Parcela,
        null=True,
        blank=True,
        editable=False,
        on_delete=models.CASCADE,
        db_column="id_parcela",
        related_name="lancamento",
    )
    transferencia = models.UUIDField(null=True, blank=True, editable=False, db_index=True)
    history = HistoricalRecords(table_name="lancamentos_historico")

    class Meta:
        db_table = "lancamentos"
        verbose_name = "lançamento"
        ordering = ["-data", "-id"]

    def __str__(self):
        return f"{self.get_tipo_display()} {self.valor} · {self.descricao}"

    @property
    def is_entrada(self):
        return self.tipo == TipoLancamento.ENTRADA

    @property
    def origem(self):
        if self.mensalidade_pessoa_id:
            return "mensalidade"
        if self.parcela_id:
            return "cobranca"
        if self.transferencia:
            return "transferencia"
        return "manual"

    @property
    def is_manual(self):
        return self.origem == "manual"

    @property
    def emoji(self):
        return {"mensalidade": "💰", "cobranca": "🧾", "transferencia": "🔁"}.get(
            self.origem, "➕" if self.is_entrada else "➖"
        )
