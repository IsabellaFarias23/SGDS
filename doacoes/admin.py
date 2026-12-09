from django.contrib import admin
from .models import Hemocentro, Profissional, Doador, Agendamento, Triagem, Doacao, BolsaSangue

admin.site.register([Hemocentro, Profissional, Doador, Agendamento, Triagem, Doacao, BolsaSangue])