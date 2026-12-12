from datetime import timedelta

from django.db.models import Count
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from . import regras
from .filters import (
    AgendamentoFilter,
    BolsaSangueFilter,
    DoacaoFilter,
    DoadorFilter,
)
from .models import (
    Agendamento,
    BolsaSangue,
    Doacao,
    Doador,
    Hemocentro,
    Profissional,
    Triagem,
    TipoSanguineo,
)
from .permissions import (
    SEGUROS,
    TODOS,
    PermissaoPorPerfil,
    eh_admin,
    perfil_doador,
    perfil_profissional,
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


class EscopoPorPerfilMixin:
    """Limita o que cada perfil enxerga (RN12 e RN13).

    - administrador: tudo
    - profissional: só registros do seu hemocentro (ou tudo, se profissional_ve_tudo)
    - doador: só os próprios registros
    """

    campo_hemocentro = None  # caminho ORM até o hemocentro
    campo_doador = None  # caminho ORM até o doador
    profissional_ve_tudo = False

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if eh_admin(user):
            return queryset
        profissional = perfil_profissional(user)
        if profissional:
            if self.profissional_ve_tudo:
                return queryset
            if self.campo_hemocentro:
                return queryset.filter(
                    **{self.campo_hemocentro: profissional.hemocentro_id}
                )
            return queryset.none()
        doador = perfil_doador(user)
        if doador and self.campo_doador:
            return queryset.filter(**{self.campo_doador: doador.pk})
        return queryset.none()

    def exigir_mesmo_hemocentro(self, serializer):
        """Profissional só grava registros do próprio hemocentro."""
        profissional = perfil_profissional(self.request.user)
        if eh_admin(self.request.user) or not profissional:
            return
        dados = serializer.validated_data
        hemocentro = dados.get("hemocentro")
        if hemocentro is None and dados.get("doacao") is not None:
            hemocentro = dados["doacao"].hemocentro
        if hemocentro is not None and hemocentro != profissional.hemocentro:
            raise PermissionDenied("Você só pode registrar dados do seu hemocentro.")

    def perform_create(self, serializer):
        self.exigir_mesmo_hemocentro(serializer)
        super().perform_create(serializer)


class HemocentroViewSet(viewsets.ModelViewSet):
    queryset = Hemocentro.objects.all()
    serializer_class = HemocentroSerializer
    permission_classes = [PermissaoPorPerfil]
    metodos_profissional = SEGUROS
    metodos_doador = SEGUROS


class ProfissionalViewSet(EscopoPorPerfilMixin, viewsets.ModelViewSet):
    queryset = Profissional.objects.select_related("hemocentro", "usuario")
    serializer_class = ProfissionalSerializer
    permission_classes = [PermissaoPorPerfil]
    profissional_ve_tudo = True
    metodos_profissional = SEGUROS
    metodos_doador = ()


class DoadorViewSet(EscopoPorPerfilMixin, viewsets.ModelViewSet):
    queryset = Doador.objects.all()
    serializer_class = DoadorSerializer
    permission_classes = [PermissaoPorPerfil]
    filterset_class = DoadorFilter
    campo_doador = "pk"
    profissional_ve_tudo = True
    metodos_profissional = SEGUROS + ("POST", "PUT", "PATCH")
    metodos_doador = SEGUROS + ("PUT", "PATCH")

    @action(detail=True, methods=["get"])
    def elegibilidade(self, request, pk=None):
        """RF12: informa se o doador pode doar agora."""
        doador = self.get_object()
        motivos = regras.verificar_elegibilidade(doador)
        return Response({"doador": doador.pk, "apto": not motivos, "motivos": motivos})

    @action(detail=True, methods=["get"])
    def historico(self, request, pk=None):
        """RF14: agendamentos, triagens e doações do doador."""
        doador = self.get_object()
        return Response(
            {
                "doador": doador.pk,
                "agendamentos": AgendamentoSerializer(
                    doador.agendamentos.all(), many=True
                ).data,
                "triagens": TriagemSerializer(doador.triagens.all(), many=True).data,
                "doacoes": DoacaoSerializer(
                    Doacao.objects.filter(triagem__doador=doador), many=True
                ).data,
            }
        )


class AgendamentoViewSet(EscopoPorPerfilMixin, viewsets.ModelViewSet):
    queryset = Agendamento.objects.select_related("doador", "hemocentro")
    serializer_class = AgendamentoSerializer
    permission_classes = [PermissaoPorPerfil]
    filterset_class = AgendamentoFilter
    campo_hemocentro = "hemocentro"
    campo_doador = "doador"
    metodos_profissional = TODOS
    metodos_doador = TODOS

    def perform_create(self, serializer):
        doador_logado = perfil_doador(self.request.user)
        if doador_logado and not eh_admin(self.request.user):
            if serializer.validated_data["doador"] != doador_logado:
                raise PermissionDenied("Você só pode agendar para si mesmo.")
        super().perform_create(serializer)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        agendamento = self.get_object()
        agendamento.status = Agendamento.Status.CANCELADO
        agendamento.save(update_fields=["status", "atualizado_em"])
        return Response(self.get_serializer(agendamento).data)


class TriagemViewSet(EscopoPorPerfilMixin, viewsets.ModelViewSet):
    queryset = Triagem.objects.select_related("doador", "profissional")
    serializer_class = TriagemSerializer
    permission_classes = [PermissaoPorPerfil]
    campo_hemocentro = "profissional__hemocentro"
    campo_doador = "doador"
    metodos_profissional = TODOS
    metodos_doador = SEGUROS

    def perform_create(self, serializer):
        # RN16: toda triagem registra o profissional responsável (usuário logado)
        profissional = perfil_profissional(self.request.user)
        if profissional is None:
            raise ValidationError(
                {"profissional": "O usuário logado não possui perfil de profissional."}
            )
        serializer.save(profissional=profissional)


class DoacaoViewSet(EscopoPorPerfilMixin, viewsets.ModelViewSet):
    queryset = Doacao.objects.select_related("triagem__doador", "hemocentro")
    serializer_class = DoacaoSerializer
    permission_classes = [PermissaoPorPerfil]
    filterset_class = DoacaoFilter
    campo_hemocentro = "hemocentro"
    campo_doador = "triagem__doador"
    metodos_profissional = TODOS
    metodos_doador = SEGUROS


class BolsaSangueViewSet(EscopoPorPerfilMixin, viewsets.ModelViewSet):
    queryset = BolsaSangue.objects.select_related("doacao__triagem__doador")
    serializer_class = BolsaSangueSerializer
    permission_classes = [PermissaoPorPerfil]
    filterset_class = BolsaSangueFilter
    campo_hemocentro = "doacao__hemocentro"
    campo_doador = "doacao__triagem__doador"
    metodos_profissional = TODOS
    metodos_doador = SEGUROS

    def _exigir_equipe(self, request):
        if not (eh_admin(request.user) or perfil_profissional(request.user)):
            raise PermissionDenied("Disponível apenas para a equipe do hemocentro.")

    @action(detail=False, methods=["get"])
    def estoque(self, request):
        """RF10/RF11: bolsas disponíveis por tipo sanguíneo e situação do estoque.

        Use ?apenas_criticos=true para listar somente os tipos em nível crítico.
        """
        self._exigir_equipe(request)
        disponiveis = self.get_queryset().filter(
            status=BolsaSangue.Status.DISPONIVEL,
            data_validade__gte=timezone.localdate(),
        )
        contagem = dict(
            disponiveis.order_by()
            .values_list("tipo_sanguineo")
            .annotate(total=Count("id"))
        )
        resultado = []
        for tipo, _ in TipoSanguineo.choices:
            quantidade = contagem.get(tipo, 0)
            if quantidade <= regras.ESTOQUE_CRITICO:
                situacao = "critico"
            elif quantidade < regras.ESTOQUE_MINIMO:
                situacao = "baixo"
            else:
                situacao = "adequado"
            resultado.append(
                {
                    "tipo_sanguineo": tipo,
                    "bolsas_disponiveis": quantidade,
                    "situacao": situacao,
                }
            )
        if request.query_params.get("apenas_criticos") == "true":
            resultado = [r for r in resultado if r["situacao"] == "critico"]
        return Response(resultado)

    @action(detail=False, methods=["get"])
    def vencendo(self, request):
        """RF11: bolsas disponíveis que vencem nos próximos N dias (?dias=7)."""
        self._exigir_equipe(request)
        try:
            dias = int(request.query_params.get("dias", 7))
        except ValueError:
            raise ValidationError({"dias": "Informe um número inteiro."})
        hoje = timezone.localdate()
        bolsas = self.get_queryset().filter(
            status=BolsaSangue.Status.DISPONIVEL,
            data_validade__gte=hoje,
            data_validade__lte=hoje + timedelta(days=dias),
        )
        return Response(self.get_serializer(bolsas, many=True).data)