import django_filters as filters

from .models import Agendamento, BolsaSangue, Doacao, Doador, TipoSanguineo


class DoadorFilter(filters.FilterSet):
    tipo_sanguineo = filters.ChoiceFilter(choices=TipoSanguineo.choices)

    class Meta:
        model = Doador
        fields = ["tipo_sanguineo", "sexo", "ativo"]


class AgendamentoFilter(filters.FilterSet):
    data = filters.DateFilter(field_name="data_hora", lookup_expr="date")

    class Meta:
        model = Agendamento
        fields = ["status", "hemocentro", "data"]


class DoacaoFilter(filters.FilterSet):
    tipo_sanguineo = filters.ChoiceFilter(
        field_name="triagem__doador__tipo_sanguineo", choices=TipoSanguineo.choices
    )
    data_inicio = filters.DateFilter(field_name="data_hora", lookup_expr="date__gte")
    data_fim = filters.DateFilter(field_name="data_hora", lookup_expr="date__lte")

    class Meta:
        model = Doacao
        fields = ["hemocentro", "status", "tipo_sanguineo", "data_inicio", "data_fim"]


class BolsaSangueFilter(filters.FilterSet):
    tipo_sanguineo = filters.ChoiceFilter(choices=TipoSanguineo.choices)
    validade_ate = filters.DateFilter(field_name="data_validade", lookup_expr="lte")

    class Meta:
        model = BolsaSangue
        fields = ["tipo_sanguineo", "status", "validade_ate"]