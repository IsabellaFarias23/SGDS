import copy
from datetime import timedelta

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from . import regras
from .models import (
    Agendamento,
    BolsaSangue,
    Doacao,
    Doador,
    Hemocentro,
    Profissional,
    Triagem,
)


class ModelCleanMixin:
    """O DRF não chama o clean() do model; este mixin faz isso no validate()."""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance is not None:
            instancia = copy.copy(self.instance)
        else:
            instancia = self.Meta.model()
        for campo, valor in attrs.items():
            setattr(instancia, campo, valor)
        try:
            instancia.clean()
        except DjangoValidationError as erro:
            detalhe = erro.message_dict if hasattr(erro, "error_dict") else erro.messages
            raise serializers.ValidationError(detalhe)
        return attrs


class HemocentroSerializer(serializers.ModelSerializer):
    class Meta:
        model = Hemocentro
        fields = "__all__"


class ProfissionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Profissional
        fields = "__all__"


class DoadorSerializer(serializers.ModelSerializer):
    idade = serializers.IntegerField(read_only=True)

    class Meta:
        model = Doador
        fields = "__all__"

    def validate_cpf(self, valor):
        if not valor.isdigit() or len(valor) != 11:
            raise serializers.ValidationError("Informe o CPF com 11 dígitos, apenas números.")
        return valor

    def validate_data_nascimento(self, valor):
        if valor > timezone.localdate():
            raise serializers.ValidationError("A data de nascimento não pode ser futura.")
        return valor


class AgendamentoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Agendamento
        fields = "__all__"

    def validate(self, attrs):
        instancia = self.instance
        data_hora = attrs.get("data_hora", getattr(instancia, "data_hora", None))
        doador = attrs.get("doador", getattr(instancia, "doador", None))
        status = attrs.get(
            "status", getattr(instancia, "status", Agendamento.Status.AGENDADO)
        )

        # RN14: data futura (ao criar ou ao remarcar)
        remarcando = instancia is None or data_hora != instancia.data_hora
        if remarcando and data_hora <= timezone.now():
            raise serializers.ValidationError(
                {"data_hora": "O agendamento deve ser para uma data e hora futuras."}
            )

        # RN14: um agendamento ativo por doador por dia
        if status == Agendamento.Status.AGENDADO:
            mesmo_dia = Agendamento.objects.filter(
                doador=doador,
                status=Agendamento.Status.AGENDADO,
                data_hora__date=timezone.localtime(data_hora).date(),
            )
            if instancia is not None:
                mesmo_dia = mesmo_dia.exclude(pk=instancia.pk)
            if mesmo_dia.exists():
                raise serializers.ValidationError(
                    {"data_hora": "O doador já possui um agendamento ativo neste dia."}
                )
        return attrs


class TriagemSerializer(ModelCleanMixin, serializers.ModelSerializer):
    # O profissional é o usuário logado (definido na view)
    profissional = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = Triagem
        fields = "__all__"

    def validate(self, attrs):
        peso = attrs.get("peso_kg", getattr(self.instance, "peso_kg", None))
        resultado = attrs.get("resultado", getattr(self.instance, "resultado", None))
        # RN04: peso mínimo
        if (
            peso is not None
            and peso < regras.PESO_MINIMO_KG
            and resultado == Triagem.Resultado.APTO
        ):
            raise serializers.ValidationError(
                {"resultado": f"Peso abaixo de {regras.PESO_MINIMO_KG} kg: a triagem deve ser inapta."}
            )
        return super().validate(attrs)  # RN06 (clean do model)


class DoacaoSerializer(ModelCleanMixin, serializers.ModelSerializer):
    doador = serializers.PrimaryKeyRelatedField(source="triagem.doador", read_only=True)

    class Meta:
        model = Doacao
        fields = "__all__"

    def validate(self, attrs):
        attrs = super().validate(attrs)  # RN05 (triagem apta) via clean do model
        status = attrs.get("status", Doacao.Status.CONCLUIDA)
        if self.instance is None and status == Doacao.Status.CONCLUIDA:
            doador = attrs["triagem"].doador
            quando = attrs.get("data_hora", timezone.now())
            motivos = regras.verificar_elegibilidade(doador, quando)  # RN01, RN02, RN03
            if motivos:
                raise serializers.ValidationError({"elegibilidade": motivos})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        doacao = super().create(validated_data)
        if doacao.status == Doacao.Status.CONCLUIDA:
            regras.gerar_bolsa(doacao)  # RF08
        return doacao


class BolsaSangueSerializer(ModelCleanMixin, serializers.ModelSerializer):
    data_validade = serializers.DateField(required=False)

    class Meta:
        model = BolsaSangue
        fields = "__all__"

    def validate(self, attrs):
        if self.instance is None and "data_validade" not in attrs:
            attrs["data_validade"] = attrs["data_coleta"] + timedelta(
                days=regras.VALIDADE_BOLSA_DIAS
            )  # RN09

        status = attrs.get("status", getattr(self.instance, "status", None))
        validade = attrs.get("data_validade", getattr(self.instance, "data_validade", None))
        if (
            status == BolsaSangue.Status.UTILIZADA
            and validade
            and validade < timezone.localdate()
        ):
            raise serializers.ValidationError(
                {"status": "Uma bolsa vencida não pode ser marcada como utilizada."}
            )
        return super().validate(attrs)  # RN08, RN10 (clean do model)