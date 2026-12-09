from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class TimeStampedModel(models.Model):
    """Base abstrata: registra criação e atualização (RNF11). Não gera tabela."""

    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TipoSanguineo(models.TextChoices):
    A_POS = "A+", "A+"
    A_NEG = "A-", "A-"
    B_POS = "B+", "B+"
    B_NEG = "B-", "B-"
    AB_POS = "AB+", "AB+"
    AB_NEG = "AB-", "AB-"
    O_POS = "O+", "O+"
    O_NEG = "O-", "O-"


class Hemocentro(TimeStampedModel):
    nome = models.CharField(max_length=150)
    cidade = models.CharField(max_length=100)
    uf = models.CharField(max_length=2)
    telefone = models.CharField(max_length=20, blank=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name_plural = "hemocentros"

    def __str__(self):
        return self.nome


class Profissional(TimeStampedModel):
    class Funcao(models.TextChoices):
        MEDICO = "medico", "Médico"
        ENFERMEIRO = "enfermeiro", "Enfermeiro"
        TECNICO = "tecnico", "Técnico de enfermagem"
        RECEPCIONISTA = "recepcionista", "Recepcionista"

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profissional",
    )
    hemocentro = models.ForeignKey(
        Hemocentro, on_delete=models.PROTECT, related_name="profissionais"
    )
    nome = models.CharField(max_length=150)
    funcao = models.CharField(max_length=20, choices=Funcao.choices)
    registro_profissional = models.CharField(max_length=30)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name_plural = "profissionais"

    def __str__(self):
        return f"{self.nome} ({self.get_funcao_display()})"


class Doador(TimeStampedModel):
    class Sexo(models.TextChoices):
        MASCULINO = "M", "Masculino"
        FEMININO = "F", "Feminino"

    # Opcional: um doador pode ser cadastrado pelo hemocentro sem ter login.
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="doador",
    )
    nome = models.CharField(max_length=150)
    cpf = models.CharField(max_length=11, unique=True)  # fictício, só dígitos
    data_nascimento = models.DateField()
    sexo = models.CharField(max_length=1, choices=Sexo.choices)
    tipo_sanguineo = models.CharField(max_length=3, choices=TipoSanguineo.choices)
    telefone = models.CharField(max_length=20, blank=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name_plural = "doadores"

    @property
    def idade(self):
        hoje = timezone.localdate()
        nasc = self.data_nascimento
        return hoje.year - nasc.year - ((hoje.month, hoje.day) < (nasc.month, nasc.day))

    def __str__(self):
        return f"{self.nome} ({self.tipo_sanguineo})"


class Agendamento(TimeStampedModel):
    class Status(models.TextChoices):
        AGENDADO = "agendado", "Agendado"
        REALIZADO = "realizado", "Realizado"
        CANCELADO = "cancelado", "Cancelado"
        FALTOU = "faltou", "Faltou"

    doador = models.ForeignKey(
        Doador, on_delete=models.PROTECT, related_name="agendamentos"
    )
    hemocentro = models.ForeignKey(
        Hemocentro, on_delete=models.PROTECT, related_name="agendamentos"
    )
    data_hora = models.DateTimeField()
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.AGENDADO
    )
    observacao = models.TextField(blank=True)

    class Meta:
        ordering = ["-data_hora"]
        indexes = [models.Index(fields=["status", "data_hora"])]

    def __str__(self):
        return f"{self.doador.nome} - {self.data_hora:%d/%m/%Y %H:%M}"


class Triagem(TimeStampedModel):
    class Resultado(models.TextChoices):
        APTO = "apto", "Apto"
        INAPTO = "inapto", "Inapto"

    doador = models.ForeignKey(
        Doador, on_delete=models.PROTECT, related_name="triagens"
    )
    profissional = models.ForeignKey(
        Profissional, on_delete=models.PROTECT, related_name="triagens"
    )
    data_hora = models.DateTimeField(default=timezone.now)
    peso_kg = models.DecimalField(max_digits=5, decimal_places=1)
    altura_cm = models.PositiveSmallIntegerField()
    pressao_sistolica = models.PositiveSmallIntegerField()
    pressao_diastolica = models.PositiveSmallIntegerField()
    hemoglobina = models.DecimalField(max_digits=4, decimal_places=1)
    temperatura = models.DecimalField(max_digits=3, decimal_places=1)
    resultado = models.CharField(max_length=6, choices=Resultado.choices)
    motivo_inaptidao = models.TextField(blank=True)

    class Meta:
        ordering = ["-data_hora"]
        verbose_name_plural = "triagens"

    def clean(self):
        # RN06: triagem inapta exige motivo
        if self.resultado == self.Resultado.INAPTO and not self.motivo_inaptidao.strip():
            raise ValidationError(
                {"motivo_inaptidao": "Informe o motivo da inaptidão."}
            )

    def __str__(self):
        return f"Triagem de {self.doador.nome} - {self.get_resultado_display()}"


class Doacao(TimeStampedModel):
    class Status(models.TextChoices):
        CONCLUIDA = "concluida", "Concluída"
        INTERROMPIDA = "interrompida", "Interrompida"

    # OneToOne: uma triagem habilita no máximo uma doação (RN07)
    triagem = models.OneToOneField(
        Triagem, on_delete=models.PROTECT, related_name="doacao"
    )
    hemocentro = models.ForeignKey(
        Hemocentro, on_delete=models.PROTECT, related_name="doacoes"
    )
    data_hora = models.DateTimeField(default=timezone.now)
    volume_ml = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.CONCLUIDA
    )
    observacao = models.TextField(blank=True)

    class Meta:
        ordering = ["-data_hora"]
        verbose_name = "doação"
        verbose_name_plural = "doações"
        indexes = [models.Index(fields=["status", "data_hora"])]

    @property
    def doador(self):
        return self.triagem.doador

    def clean(self):
        # RN05: só pode haver doação com triagem apta
        if self.triagem_id and self.triagem.resultado != Triagem.Resultado.APTO:
            raise ValidationError(
                {"triagem": "A doação exige uma triagem com resultado apto."}
            )

    def __str__(self):
        return f"Doação de {self.doador.nome} - {self.data_hora:%d/%m/%Y}"


class BolsaSangue(TimeStampedModel):
    class Status(models.TextChoices):
        DISPONIVEL = "disponivel", "Disponível"
        UTILIZADA = "utilizada", "Utilizada"
        VENCIDA = "vencida", "Vencida"
        DESCARTADA = "descartada", "Descartada"

    # OneToOne: cada doação gera no máximo uma bolsa
    doacao = models.OneToOneField(
        Doacao, on_delete=models.PROTECT, related_name="bolsa"
    )
    codigo_bolsa = models.CharField(max_length=30, unique=True)
    tipo_sanguineo = models.CharField(max_length=3, choices=TipoSanguineo.choices)
    data_coleta = models.DateField()
    data_validade = models.DateField()
    status = models.CharField(
        max_length=11, choices=Status.choices, default=Status.DISPONIVEL
    )

    class Meta:
        ordering = ["data_validade"]
        verbose_name = "bolsa de sangue"
        verbose_name_plural = "bolsas de sangue"
        indexes = [
            models.Index(fields=["tipo_sanguineo", "status"]),
            models.Index(fields=["data_validade"]),
        ]

    def clean(self):
        erros = {}
        if self.data_coleta and self.data_validade and self.data_validade < self.data_coleta:
            erros["data_validade"] = "A validade não pode ser anterior à coleta."
        if self.doacao_id:
            # RN08: só doação concluída gera bolsa
            if self.doacao.status != Doacao.Status.CONCLUIDA:
                erros["doacao"] = "Somente doações concluídas geram bolsa."
            # RN10: tipo da bolsa = tipo do doador
            elif self.tipo_sanguineo != self.doacao.doador.tipo_sanguineo:
                erros["tipo_sanguineo"] = "O tipo deve ser o mesmo do doador."
        if erros:
            raise ValidationError(erros)

    def __str__(self):
        return f"{self.codigo_bolsa} ({self.tipo_sanguineo})"