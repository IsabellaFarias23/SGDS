"""Cria dados fictícios de demonstração. Pode ser executado várias vezes."""
import os
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from doacoes import regras
from doacoes.models import Doacao, Doador, Hemocentro, Profissional, Triagem

SENHA = os.environ.get("DEMO_PASSWORD", "demo12345")

# (tipo sanguíneo, quantidade de doadores com doação concluída)
HISTORICO = [("O+", 6), ("A+", 3), ("B+", 2), ("A-", 1), ("B-", 1), ("AB+", 1), ("O-", 1)]
DIAS_ATRAS = [5, 12, 20, 30, 33, 8, 15, 25]


class Command(BaseCommand):
    help = "Cria hemocentros, usuários, doadores e doações fictícios para demonstração."

    def _usuario(self, username):
        usuario, criado = User.objects.get_or_create(username=username)
        if criado:
            usuario.set_password(SENHA)
            usuario.save()
        return usuario

    def _admin(self):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME")
        senha = os.environ.get("DJANGO_SUPERUSER_PASSWORD")
        if username and senha and not User.objects.filter(username=username).exists():
            User.objects.create_superuser(username, password=senha)
            self.stdout.write(f"Superusuário '{username}' criado.")

    @transaction.atomic
    def handle(self, *args, **options):
        self._admin()

        hemo_df, _ = Hemocentro.objects.get_or_create(
            nome="Hemocentro de Brasília (demo)",
            defaults={"cidade": "Brasília", "uf": "DF", "telefone": "(61) 0000-0001"},
        )
        hemo_go, _ = Hemocentro.objects.get_or_create(
            nome="Hemocentro de Goiânia (demo)",
            defaults={"cidade": "Goiânia", "uf": "GO", "telefone": "(62) 0000-0002"},
        )

        prof_ana, _ = Profissional.objects.get_or_create(
            usuario=self._usuario("prof_ana"),
            defaults={
                "hemocentro": hemo_df,
                "nome": "Ana Souza (demo)",
                "funcao": "enfermeiro",
                "registro_profissional": "DEMO-0001",
            },
        )
        prof_carlos, _ = Profissional.objects.get_or_create(
            usuario=self._usuario("prof_carlos"),
            defaults={
                "hemocentro": hemo_go,
                "nome": "Carlos Lima (demo)",
                "funcao": "medico",
                "registro_profissional": "DEMO-0002",
            },
        )

        # Doadores com login e sem doações (para demonstrar agendamento e doação)
        Doador.objects.get_or_create(
            cpf="90000000001",
            defaults={
                "usuario": self._usuario("doador_joao"),
                "nome": "João Demo",
                "data_nascimento": "1996-03-15",
                "sexo": "M",
                "tipo_sanguineo": "O+",
            },
        )
        Doador.objects.get_or_create(
            cpf="90000000002",
            defaults={
                "nome": "Maria Demo",
                "data_nascimento": "1992-08-21",
                "sexo": "F",
                "tipo_sanguineo": "A+",
            },
        )

        # Doadores com doação concluída (geram bolsas e alimentam o estoque)
        numero = 10
        indice = 0
        agora = timezone.now()
        for tipo, quantidade in HISTORICO:
            for _ in range(quantidade):
                numero += 1
                doador, _ = Doador.objects.get_or_create(
                    cpf=f"900000{numero:05d}",
                    defaults={
                        "nome": f"Doador Demo {numero}",
                        "data_nascimento": "1990-01-01",
                        "sexo": "M" if numero % 2 else "F",
                        "tipo_sanguineo": tipo,
                    },
                )
                if doador.triagens.exists():
                    continue
                dias = DIAS_ATRAS[indice % len(DIAS_ATRAS)]
                indice += 1
                if numero % 7 == 0:
                    hemocentro, profissional = hemo_go, prof_carlos
                else:
                    hemocentro, profissional = hemo_df, prof_ana
                data = agora - timedelta(days=dias)
                triagem = Triagem.objects.create(
                    doador=doador,
                    profissional=profissional,
                    data_hora=data,
                    peso_kg=72,
                    altura_cm=170,
                    pressao_sistolica=120,
                    pressao_diastolica=80,
                    hemoglobina=14,
                    temperatura=36.5,
                    resultado=Triagem.Resultado.APTO,
                )
                doacao = Doacao.objects.create(
                    triagem=triagem,
                    hemocentro=hemocentro,
                    data_hora=data,
                    volume_ml=450,
                    status=Doacao.Status.CONCLUIDA,
                )
                regras.gerar_bolsa(doacao)

        self.stdout.write(self.style.SUCCESS("Dados de demonstração prontos."))
        self.stdout.write(f"Usuários: prof_ana, prof_carlos, doador_joao (senha: {SENHA})")