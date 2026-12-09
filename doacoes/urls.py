from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("hemocentros", views.HemocentroViewSet)
router.register("profissionais", views.ProfissionalViewSet)
router.register("doadores", views.DoadorViewSet)
router.register("agendamentos", views.AgendamentoViewSet)
router.register("triagens", views.TriagemViewSet)
router.register("doacoes", views.DoacaoViewSet)
router.register("bolsas", views.BolsaSangueViewSet)

urlpatterns = [
    path("", include(router.urls)),
]