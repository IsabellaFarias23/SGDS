"""Regras de negócio do SGDS.

Os valores abaixo são parâmetros de demonstração baseados nas regras do
Ministério da Saúde. Confira as normas vigentes antes de tratá-los como
definitivos.
"""
from datetime import timedelta

from django.utils import timezone

from .models import BolsaSangue, Doacao

IDADE_MINIMA = 16  # RN03
IDADE_MAXIMA = 69  # RN03
IDADE_MAXIMA_PRIMEIRA_DOACAO = 60  # RN03
PESO_MINIMO_KG = 50  # RN04
INTERVALO_DIAS = {"M": 60, "F": 90}  # RN01
LIMITE_ANUAL = {"M": 4, "F": 3}  # RN02
VALIDADE_BOLSA_DIAS = 35  # RN09 (prazo configurável)
ESTOQUE_MINIMO = 5  # RN11: abaixo disso o estoque é "baixo" (valor de demonstração)
ESTOQUE_CRITICO = 2  # RN11: até este valor o estoque é "crítico" (valor de demonstração)


def calcular_idade(data_nascimento, referencia):
    return (
        referencia.year
        - data_nascimento.year
        - ((referencia.month, referencia.day) < (data_nascimento.month, data_nascimento.day))
    )


def verificar_elegibilidade(doador, quando=None):
    """Retorna a lista de motivos de inelegibilidade (lista vazia = apto)."""
    quando = quando or timezone.now()
    motivos = []

    idade = calcular_idade(doador.data_nascimento, quando.date())
    if idade < IDADE_MINIMA or idade > IDADE_MAXIMA:
        motivos.append(
            f"Idade fora da faixa permitida ({IDADE_MINIMA} a {IDADE_MAXIMA} anos)."
        )

    anteriores = Doacao.objects.filter(
        triagem__doador=doador,
        status=Doacao.Status.CONCLUIDA,
        data_hora__lte=quando,
    ).order_by("-data_hora")
    ultima = anteriores.first()

    if ultima is None and idade > IDADE_MAXIMA_PRIMEIRA_DOACAO:
        motivos.append(
            f"A primeira doação deve ocorrer até os {IDADE_MAXIMA_PRIMEIRA_DOACAO} anos."
        )

    if ultima is not None:
        intervalo = INTERVALO_DIAS[doador.sexo]
        dias = (quando - ultima.data_hora).days
        if dias < intervalo:
            motivos.append(
                f"Intervalo mínimo de {intervalo} dias não cumprido "
                f"(última doação há {dias} dias)."
            )

    limite = LIMITE_ANUAL[doador.sexo]
    no_ultimo_ano = anteriores.filter(data_hora__gt=quando - timedelta(days=365)).count()
    if no_ultimo_ano >= limite:
        motivos.append(f"Limite de {limite} doações em 12 meses já atingido.")

    return motivos


def gerar_bolsa(doacao):
    """RF08: gera a bolsa de uma doação concluída (RN08, RN09, RN10)."""
    coleta = timezone.localtime(doacao.data_hora).date()
    return BolsaSangue.objects.create(
        doacao=doacao,
        codigo_bolsa=f"HB-{coleta:%Y%m%d}-{doacao.pk:05d}",
        tipo_sanguineo=doacao.doador.tipo_sanguineo,
        data_coleta=coleta,
        data_validade=coleta + timedelta(days=VALIDADE_BOLSA_DIAS),
    )