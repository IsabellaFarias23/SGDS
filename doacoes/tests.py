from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from . import regras
from .models import BolsaSangue, Doacao, Doador, Hemocentro, Profissional, Triagem

BASE = "/api/v1"


class BaseApiTestCase(APITestCase):
    def setUp(self):
        self.hemocentro = Hemocentro.objects.create(
            nome="Hemocentro Teste", cidade="Brasília", uf="DF"
        )
        self.admin = User.objects.create_superuser("admin_teste", password="senha12345")

        self.user_prof = User.objects.create_user("prof_teste", password="senha12345")
        self.profissional = Profissional.objects.create(
            usuario=self.user_prof,
            hemocentro=self.hemocentro,
            nome="Profissional Teste",
            funcao="enfermeiro",
            registro_profissional="0001",
        )

        self.user_doador = User.objects.create_user("doador_teste", password="senha12345")
        self.doador = Doador.objects.create(
            usuario=self.user_doador,
            nome="Doador Teste",
            cpf="11111111111",
            data_nascimento="1995-05-10",
            sexo="M",
            tipo_sanguineo="O+",
        )
        self.outro_doador = Doador.objects.create(
            nome="Outro Doador",
            cpf="22222222222",
            data_nascimento="1990-01-01",
            sexo="F",
            tipo_sanguineo="A+",
        )

    def dados_triagem(self, doador, **extra):
        dados = {
            "doador": doador.pk,
            "peso_kg": "70.0",
            "altura_cm": 175,
            "pressao_sistolica": 120,
            "pressao_diastolica": 80,
            "hemoglobina": "14.5",
            "temperatura": "36.5",
            "resultado": "apto",
        }
        dados.update(extra)
        return dados

    def criar_triagem_orm(self, doador, resultado="apto"):
        return Triagem.objects.create(
            doador=doador,
            profissional=self.profissional,
            peso_kg=70,
            altura_cm=170,
            pressao_sistolica=120,
            pressao_diastolica=80,
            hemoglobina=14,
            temperatura=36.5,
            resultado=resultado,
            motivo_inaptidao="" if resultado == "apto" else "Motivo de teste",
        )

    def doar_via_api(self, doador):
        """Cria triagem apta e doação pela API, logado como profissional."""
        self.client.force_authenticate(self.user_prof)
        triagem = self.client.post(f"{BASE}/triagens/", self.dados_triagem(doador))
        self.assertEqual(triagem.status_code, status.HTTP_201_CREATED, triagem.data)
        return self.client.post(
            f"{BASE}/doacoes/",
            {
                "triagem": triagem.data["id"],
                "hemocentro": self.hemocentro.pk,
                "volume_ml": 450,
                "status": "concluida",
            },
        )


class AutenticacaoTests(BaseApiTestCase):
    def test_sem_autenticacao_retorna_401(self):
        resposta = self.client.get(f"{BASE}/hemocentros/")
        self.assertEqual(resposta.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_retorna_token(self):
        resposta = self.client.post(
            f"{BASE}/auth/login/",
            {"username": "prof_teste", "password": "senha12345"},
        )
        self.assertEqual(resposta.status_code, status.HTTP_200_OK)
        self.assertIn("token", resposta.data)

    def test_token_permite_acesso(self):
        token = self.client.post(
            f"{BASE}/auth/login/",
            {"username": "prof_teste", "password": "senha12345"},
        ).data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        resposta = self.client.get(f"{BASE}/hemocentros/")
        self.assertEqual(resposta.status_code, status.HTTP_200_OK)


class PermissoesTests(BaseApiTestCase):
    def test_admin_cria_hemocentro(self):
        self.client.force_authenticate(self.admin)
        resposta = self.client.post(
            f"{BASE}/hemocentros/",
            {"nome": "Novo Hemocentro", "cidade": "Goiânia", "uf": "GO"},
        )
        self.assertEqual(resposta.status_code, status.HTTP_201_CREATED)

    def test_doador_nao_cria_hemocentro(self):
        self.client.force_authenticate(self.user_doador)
        resposta = self.client.post(
            f"{BASE}/hemocentros/",
            {"nome": "Novo Hemocentro", "cidade": "Goiânia", "uf": "GO"},
        )
        self.assertEqual(resposta.status_code, status.HTTP_403_FORBIDDEN)

    def test_profissional_nao_exclui_hemocentro(self):
        self.client.force_authenticate(self.user_prof)
        resposta = self.client.delete(f"{BASE}/hemocentros/{self.hemocentro.pk}/")
        self.assertEqual(resposta.status_code, status.HTTP_403_FORBIDDEN)

    def test_doador_ve_apenas_os_proprios_dados(self):
        self.criar_triagem_orm(self.doador)
        self.criar_triagem_orm(self.outro_doador)
        self.client.force_authenticate(self.user_doador)
        triagens = self.client.get(f"{BASE}/triagens/")
        self.assertEqual(triagens.data["count"], 1)
        doadores = self.client.get(f"{BASE}/doadores/")
        self.assertEqual(doadores.data["count"], 1)

    def test_doador_nao_agenda_para_outro_doador(self):
        self.client.force_authenticate(self.user_doador)
        resposta = self.client.post(
            f"{BASE}/agendamentos/",
            {
                "doador": self.outro_doador.pk,
                "hemocentro": self.hemocentro.pk,
                "data_hora": (timezone.now() + timedelta(days=2)).isoformat(),
            },
        )
        self.assertEqual(resposta.status_code, status.HTTP_403_FORBIDDEN)


class RegrasDeNegocioTests(BaseApiTestCase):
    def test_doacao_gera_bolsa_automaticamente(self):
        resposta = self.doar_via_api(self.doador)
        self.assertEqual(resposta.status_code, status.HTTP_201_CREATED, resposta.data)
        bolsa = BolsaSangue.objects.get(doacao_id=resposta.data["id"])
        self.assertEqual(bolsa.tipo_sanguineo, "O+")
        self.assertEqual(bolsa.status, "disponivel")

    def test_triagem_habilita_apenas_uma_doacao(self):
        self.client.force_authenticate(self.user_prof)
        triagem = self.client.post(f"{BASE}/triagens/", self.dados_triagem(self.doador))
        dados = {
            "triagem": triagem.data["id"],
            "hemocentro": self.hemocentro.pk,
            "volume_ml": 450,
        }
        self.assertEqual(
            self.client.post(f"{BASE}/doacoes/", dados).status_code, status.HTTP_201_CREATED
        )
        self.assertEqual(
            self.client.post(f"{BASE}/doacoes/", dados).status_code, status.HTTP_400_BAD_REQUEST
        )

    def test_respeita_intervalo_minimo_entre_doacoes(self):
        self.assertEqual(
            self.doar_via_api(self.doador).status_code, status.HTTP_201_CREATED
        )
        segunda = self.doar_via_api(self.doador)
        self.assertEqual(segunda.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("elegibilidade", segunda.data)

    def test_triagem_inapta_exige_motivo(self):
        self.client.force_authenticate(self.user_prof)
        resposta = self.client.post(
            f"{BASE}/triagens/",
            self.dados_triagem(self.doador, resultado="inapto"),
        )
        self.assertEqual(resposta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("motivo_inaptidao", resposta.data)

    def test_peso_abaixo_do_minimo_nao_pode_ser_apto(self):
        self.client.force_authenticate(self.user_prof)
        resposta = self.client.post(
            f"{BASE}/triagens/", self.dados_triagem(self.doador, peso_kg="45.0")
        )
        self.assertEqual(resposta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_doacao_exige_triagem_apta(self):
        triagem = self.criar_triagem_orm(self.doador, resultado="inapto")
        self.client.force_authenticate(self.user_prof)
        resposta = self.client.post(
            f"{BASE}/doacoes/",
            {"triagem": triagem.pk, "hemocentro": self.hemocentro.pk, "volume_ml": 450},
        )
        self.assertEqual(resposta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_agendamento_no_passado_e_rejeitado(self):
        self.client.force_authenticate(self.user_prof)
        resposta = self.client.post(
            f"{BASE}/agendamentos/",
            {
                "doador": self.doador.pk,
                "hemocentro": self.hemocentro.pk,
                "data_hora": (timezone.now() - timedelta(days=1)).isoformat(),
            },
        )
        self.assertEqual(resposta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_endpoint_de_elegibilidade(self):
        self.client.force_authenticate(self.user_prof)
        url = f"{BASE}/doadores/{self.doador.pk}/elegibilidade/"
        self.assertTrue(self.client.get(url).data["apto"])
        self.doar_via_api(self.doador)
        self.assertFalse(self.client.get(url).data["apto"])


class FiltrosTests(BaseApiTestCase):
    def setUp(self):
        super().setUp()
        for doador in (self.doador, self.outro_doador):
            triagem = self.criar_triagem_orm(doador)
            doacao = Doacao.objects.create(
                triagem=triagem, hemocentro=self.hemocentro, volume_ml=450
            )
            regras.gerar_bolsa(doacao)
        self.client.force_authenticate(self.user_prof)

    def test_filtro_de_bolsas_por_tipo_sanguineo(self):
        resposta = self.client.get(f"{BASE}/bolsas/", {"tipo_sanguineo": "O+"})
        self.assertEqual(resposta.data["count"], 1)
        self.assertEqual(resposta.data["results"][0]["tipo_sanguineo"], "O+")

    def test_filtro_de_doacoes_por_tipo_e_periodo(self):
        hoje = timezone.localdate().isoformat()
        resposta = self.client.get(
            f"{BASE}/doacoes/",
            {"tipo_sanguineo": "A+", "data_inicio": hoje, "data_fim": hoje},
        )
        self.assertEqual(resposta.data["count"], 1)

    def test_filtro_de_doacoes_por_status(self):
        resposta = self.client.get(f"{BASE}/doacoes/", {"status": "interrompida"})
        self.assertEqual(resposta.data["count"], 0)

    def test_estoque_por_tipo_sanguineo(self):
        resposta = self.client.get(f"{BASE}/bolsas/estoque/")
        self.assertEqual(resposta.status_code, status.HTTP_200_OK)
        o_pos = next(i for i in resposta.data if i["tipo_sanguineo"] == "O+")
        self.assertEqual(o_pos["bolsas_disponiveis"], 1)
        self.assertEqual(o_pos["situacao"], "critico")