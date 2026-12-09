from rest_framework import viewsets
from rest_framework.exceptions import ValidationError

from .models import (
    Agendamento,
    BolsaSangue,
    Doacao,
    Doador,
    Hemocentro,
    Profissional,
    Triagem,
)
from .serializers import (
    AgendamentoSerializer,
    BolsaSangueSerializer,
    DoacaoSerializer,
    DoadorSerializer,
    HemocentroSerializer,
    ProfissionalSerializer,
    TriagemSerializer,
)


class HemocentroViewSet(viewsets.ModelViewSet):
    queryset = Hemocentro.objects.all()
    serializer_class = HemocentroSerializer


class ProfissionalViewSet(viewsets.ModelViewSet):
    queryset = Profissional.objects.select_related("hemocentro", "usuario")
    serializer_class = ProfissionalSerializer


class DoadorViewSet(viewsets.ModelViewSet):
    queryset = Doador.objects.all()
    serializer_class = DoadorSerializer


class AgendamentoViewSet(viewsets.ModelViewSet):
    queryset = Agendamento.objects.select_related("doador", "hemocentro")
    serializer_class = AgendamentoSerializer


class TriagemViewSet(viewsets.ModelViewSet):
    queryset = Triagem.objects.select_related("doador", "profissional")
    serializer_class = TriagemSerializer

    def perform_create(self, serializer):
        # RN16: toda triagem registra o profissional responsável (usuário logado)
        profissional = getattr(self.request.user, "profissional", None)
        if profissional is None:
            raise ValidationError(
                {"profissional": "O usuário logado não possui perfil de profissional."}
            )
        serializer.save(profissional=profissional)


class DoacaoViewSet(viewsets.ModelViewSet):
    queryset = Doacao.objects.select_related("triagem__doador", "hemocentro")
    serializer_class = DoacaoSerializer


class BolsaSangueViewSet(viewsets.ModelViewSet):
    queryset = BolsaSangue.objects.select_related("doacao__triagem__doador")
    serializer_class = BolsaSangueSerializer