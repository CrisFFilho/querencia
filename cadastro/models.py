import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from simple_history.models import HistoricalRecords

DANCARINO = "Dançarino"


def validar_cpf(valor: str) -> None:
    digitos = re.sub(r"\D", "", valor or "")
    if len(digitos) != 11 or digitos == digitos[0] * 11:
        raise ValidationError("CPF inválido.")
    for tamanho in (9, 10):
        soma = sum(int(d) * (tamanho + 1 - i) for i, d in enumerate(digitos[:tamanho]))
        digito = (soma * 10) % 11 % 10
        if digito != int(digitos[tamanho]):
            raise ValidationError("CPF inválido.")


class Sexo(models.TextChoices):
    MASCULINO = "M", "Masculino"
    FEMININO = "F", "Feminino"


class Funcao(models.Model):
    descricao = models.CharField("descrição", max_length=80, unique=True)
    history = HistoricalRecords(table_name="funcoes_historico")

    class Meta:
        db_table = "funcoes"
        verbose_name = "função"
        verbose_name_plural = "funções"
        ordering = ["descricao"]

    def __str__(self):
        return self.descricao


class Invernada(models.Model):
    descricao = models.CharField("descrição", max_length=80, unique=True)
    # Faixa de idade de quem dança nela, em anos completos. Vazio: sem limite daquele lado.
    idade_minima = models.PositiveSmallIntegerField("idade mínima", null=True, blank=True)
    idade_maxima = models.PositiveSmallIntegerField("idade máxima", null=True, blank=True)
    history = HistoricalRecords(table_name="invernadas_historico")

    class Meta:
        db_table = "invernadas"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(idade_minima__isnull=True)
                | models.Q(idade_maxima__isnull=True)
                | models.Q(idade_minima__lte=models.F("idade_maxima")),
                name="invernada_idade_minima_ate_a_maxima",
                violation_error_message="A idade mínima não pode ser maior que a máxima.",
            )
        ]

    def __str__(self):
        return self.descricao

    @property
    def faixa_etaria(self) -> str:
        """ "8 a 12 anos", "a partir de 30 anos", "até 7 anos" ou "" sem faixa."""
        mi, ma = self.idade_minima, self.idade_maxima
        if mi is not None and ma is not None:
            return f"{mi} a {ma} anos"
        if mi is not None:
            return f"a partir de {mi} anos"
        if ma is not None:
            return f"até {ma} anos"
        return ""

    def aceita_idade(self, idade: int) -> bool:
        if self.idade_minima is not None and idade < self.idade_minima:
            return False
        return self.idade_maxima is None or idade <= self.idade_maxima


class PessoaQuerySet(models.QuerySet):
    def ativos(self):
        return self.filter(is_ativo=True)

    def dancarinos(self):
        return self.filter(funcoes__descricao=DANCARINO).distinct()

    def da_invernada(self, invernada):
        """Quem está na invernada (principal ou não). Com None, não filtra nada."""
        if invernada is None:
            return self
        return self.filter(
            pk__in=PessoaInvernada.objects.filter(invernada=invernada).values("pessoa")
        )


class Pessoa(models.Model):
    nome = models.CharField(max_length=150)
    sexo = models.CharField(max_length=1, choices=Sexo.choices)
    data_nascimento = models.DateField("data de nascimento")
    cpf = models.CharField(
        "CPF", max_length=11, unique=True, null=True, blank=True, validators=[validar_cpf]
    )
    telefone = models.CharField(max_length=20, blank=True)
    email = models.EmailField("e-mail", blank=True)
    endereco = models.CharField("endereço", max_length=255, blank=True)
    data_ingresso = models.DateField("data de ingresso no CTG", null=True, blank=True)
    is_ativo = models.BooleanField("ativo", default=True)
    contato_emergencia_nome = models.CharField("contato de emergência", max_length=150, blank=True)
    contato_emergencia_telefone = models.CharField(
        "telefone de emergência", max_length=20, blank=True
    )
    alergias = models.TextField(blank=True)
    plano_saude = models.CharField("plano de saúde", max_length=100, blank=True)
    numero_cartao_tradicionalista = models.CharField(
        "nº do cartão tradicionalista", max_length=30, blank=True
    )
    foto_cartao_tradicionalista = models.ImageField(
        "foto do cartão tradicionalista", upload_to="cartoes_tradicionalistas/", blank=True
    )
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        verbose_name="usuário",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_column="id_usuario",
        related_name="pessoa",
    )
    observacao = models.TextField("observação", blank=True)

    funcoes = models.ManyToManyField(Funcao, through="PessoaFuncao", related_name="pessoas")
    invernadas = models.ManyToManyField(
        Invernada, through="PessoaInvernada", related_name="pessoas"
    )

    history = HistoricalRecords(table_name="pessoas_historico")
    objects = PessoaQuerySet.as_manager()

    class Meta:
        db_table = "pessoas"
        ordering = ["nome"]

    def __str__(self):
        return self.nome

    def save(self, *args, **kwargs):
        # CPF vazio vira NULL para não esbarrar na regra de "único".
        self.cpf = re.sub(r"\D", "", self.cpf or "") or None
        super().save(*args, **kwargs)

    @property
    def idade(self):
        return self.idade_em(timezone.localdate())

    def idade_em(self, data):
        """Anos completos numa data (ex.: no dia de um rodeio)."""
        nasc = self.data_nascimento
        return data.year - nasc.year - ((data.month, data.day) < (nasc.month, nasc.day))

    @property
    def cpf_formatado(self):
        c = self.cpf or ""
        return f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}" if len(c) == 11 else c


class PessoaFuncao(models.Model):
    pessoa = models.ForeignKey(
        Pessoa, on_delete=models.CASCADE, db_column="id_pessoa", related_name="pessoas_funcao"
    )
    funcao = models.ForeignKey(
        Funcao, on_delete=models.PROTECT, db_column="id_funcao", related_name="pessoas_funcao"
    )
    history = HistoricalRecords(table_name="pessoas_funcao_historico")

    class Meta:
        db_table = "pessoas_funcao"
        verbose_name = "função da pessoa"
        verbose_name_plural = "funções das pessoas"
        constraints = [
            models.UniqueConstraint(
                fields=["pessoa", "funcao"],
                name="pessoa_funcao_unica",
                violation_error_message="Essa pessoa já tem essa função.",
            )
        ]

    def __str__(self):
        return f"{self.pessoa} · {self.funcao}"


class PessoaInvernada(models.Model):
    pessoa = models.ForeignKey(
        Pessoa, on_delete=models.CASCADE, db_column="id_pessoa", related_name="pessoas_invernada"
    )
    invernada = models.ForeignKey(
        Invernada,
        on_delete=models.PROTECT,
        db_column="id_invernada",
        related_name="pessoas_invernada",
    )
    is_principal = models.BooleanField("principal", default=False)
    history = HistoricalRecords(table_name="pessoas_invernada_historico")

    class Meta:
        db_table = "pessoas_invernada"
        verbose_name = "invernada da pessoa"
        verbose_name_plural = "invernadas das pessoas"
        constraints = [
            models.UniqueConstraint(
                fields=["pessoa", "invernada"],
                name="pessoa_invernada_unica",
                violation_error_message="Essa pessoa já está nessa invernada.",
            )
        ]

    def __str__(self):
        return f"{self.pessoa} · {self.invernada}"


class PessoaResponsavel(models.Model):
    pessoa = models.ForeignKey(
        Pessoa, on_delete=models.CASCADE, db_column="id_pessoa", related_name="responsaveis"
    )
    responsavel = models.ForeignKey(
        Pessoa,
        verbose_name="responsável",
        on_delete=models.CASCADE,
        db_column="id_responsavel",
        related_name="dependentes",
    )
    parentesco = models.CharField(max_length=50, blank=True)
    is_responsavel_financeiro = models.BooleanField("responsável financeiro", default=False)
    history = HistoricalRecords(table_name="pessoas_responsavel_historico")

    class Meta:
        db_table = "pessoas_responsavel"
        verbose_name = "responsável"
        verbose_name_plural = "responsáveis"
        constraints = [
            models.UniqueConstraint(
                fields=["pessoa", "responsavel"],
                name="pessoa_responsavel_unico",
                violation_error_message="Esse responsável já está cadastrado para essa pessoa.",
            ),
            models.CheckConstraint(
                condition=~Q(pessoa=F("responsavel")),
                name="pessoa_nao_e_responsavel_de_si",
                violation_error_message="Uma pessoa não pode ser responsável por ela mesma.",
            ),
        ]

    def __str__(self):
        return f"{self.responsavel} → {self.pessoa}"
