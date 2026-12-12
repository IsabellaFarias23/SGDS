# HemoConecta – Sistema de Gestão de Doações de Sangue (SGDS)

API REST desenvolvida com **Python, Django e Django REST Framework** para apoiar a rotina de um hemocentro: agendamento, triagem, doação, geração de bolsas de sangue e controle de estoque por tipo sanguíneo.

Projeto Final da disciplina de Programação para Web II (Curso Técnico em Desenvolvimento de Sistemas, IFB). **Todos os dados do projeto são fictícios.**

- **Aplicação publicada:** https://INSERIR-URL.onrender.com/api/v1/
- **Vídeo de apresentação:** INSERIR-LINK-DO-VIDEO
- **Autora:** Isabella Farias Alencar

> No plano gratuito do Render, o primeiro acesso após um período sem uso pode levar cerca de 1 minuto.

## Funcionalidades

- CRUD de hemocentros, profissionais, doadores, agendamentos, triagens, doações e bolsas de sangue.
- Fluxo da doação: agendamento → triagem → doação → geração automática da bolsa.
- Verificação de elegibilidade do doador (idade, intervalo mínimo entre doações e limite anual).
- Controle de estoque por tipo sanguíneo, com alerta de nível crítico e de bolsas próximas do vencimento.
- Autenticação por token e permissões por perfil (administrador, profissional e doador).
- Filtros por tipo sanguíneo, hemocentro, período, status e validade.

## Tecnologias

Python, Django, Django REST Framework, django-filter, python-decouple, PostgreSQL (produção), SQLite (desenvolvimento), Gunicorn, WhiteNoise e Render.

## Modelo de dados

Sete entidades: **Hemocentro, Profissional, Doador, Agendamento, Triagem, Doacao e BolsaSangue**.

- Hemocentro 1:N Profissional, Agendamento e Doação
- Doador 1:N Agendamento e Triagem
- Profissional 1:N Triagem
- Triagem 1:1 Doação (uma triagem habilita no máximo uma doação)
- Doação 1:1 Bolsa de sangue
- `Profissional` e `Doador` se ligam ao `User` do Django por `OneToOneField`.

![DER](docs/der.png)

## Instalação e execução local

```bash
git clone https://github.com/IsabellaFarias23/SGDS.git
cd SGDS
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # edite o .env e informe uma SECRET_KEY própria
python manage.py migrate
python manage.py popular_demo   # opcional: cria dados fictícios de demonstração
python manage.py createsuperuser
python manage.py runserver
```

Para gerar uma `SECRET_KEY`:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Variáveis de ambiente: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` e `DATABASE_URL` (opcional em desenvolvimento).

## Autenticação

A API usa **Token Authentication**. Obtenha o token e envie-o no cabeçalho `Authorization`:

```bash
curl -X POST https://INSERIR-URL.onrender.com/api/v1/auth/login/ \
  -d "username=prof_ana&password=SENHA"

curl https://INSERIR-URL.onrender.com/api/v1/doadores/ \
  -H "Authorization: Token SEU_TOKEN"
```

Sem token, a API responde `401 Unauthorized`. Na Browsable API, o login é feito pelo botão no canto superior direito.

### Usuários de demonstração

| Perfil | Usuário | Senha |
|---|---|---|
| Profissional (Hemocentro de Brasília) | `prof_ana` | INSERIR-SENHA |
| Profissional (Hemocentro de Goiânia) | `prof_carlos` | INSERIR-SENHA |
| Doador | `doador_joao` | INSERIR-SENHA |

## Permissões por perfil

| Recurso | Administrador | Profissional | Doador |
|---|---|---|---|
| Hemocentros | CRUD | Leitura | Leitura |
| Profissionais | CRUD | Leitura | Sem acesso |
| Doadores | CRUD | Leitura, cadastro e edição | Somente o próprio (leitura e edição) |
| Agendamentos | CRUD | CRUD (do seu hemocentro) | CRUD dos próprios |
| Triagens, doações e bolsas | CRUD | CRUD (do seu hemocentro) | Leitura dos próprios |
| Estoque e bolsas a vencer | Leitura | Leitura (do seu hemocentro) | Sem acesso |

## Endpoints principais (`/api/v1/`)

| Recurso | Endpoints | Descrição |
|---|---|---|
| Login | `POST /auth/login/` | Retorna o token |
| Hemocentros | `/hemocentros/`, `/hemocentros/{id}/` | CRUD |
| Profissionais | `/profissionais/`, `/profissionais/{id}/` | CRUD |
| Doadores | `/doadores/`, `/doadores/{id}/` | CRUD |
| | `GET /doadores/{id}/elegibilidade/` | Informa se o doador pode doar agora |
| | `GET /doadores/{id}/historico/` | Agendamentos, triagens e doações |
| Agendamentos | `/agendamentos/`, `/agendamentos/{id}/` | CRUD |
| | `POST /agendamentos/{id}/cancelar/` | Cancela o agendamento |
| Triagens | `/triagens/`, `/triagens/{id}/` | CRUD (o profissional é o usuário logado) |
| Doações | `/doacoes/`, `/doacoes/{id}/` | CRUD (a bolsa é gerada automaticamente) |
| Bolsas | `/bolsas/`, `/bolsas/{id}/` | CRUD |
| | `GET /bolsas/estoque/` | Estoque por tipo sanguíneo (`?apenas_criticos=true`) |
| | `GET /bolsas/vencendo/?dias=7` | Bolsas que vencem nos próximos N dias |

## Filtros

| Recurso | Parâmetros | Exemplo |
|---|---|---|
| Doadores | `tipo_sanguineo`, `sexo`, `ativo` | `/doadores/?tipo_sanguineo=O%2B` |
| Agendamentos | `status`, `hemocentro`, `data` | `/agendamentos/?status=agendado&data=2026-12-15` |
| Doações | `tipo_sanguineo`, `hemocentro`, `status`, `data_inicio`, `data_fim` | `/doacoes/?tipo_sanguineo=O%2B&data_inicio=2026-12-01` |
| Bolsas | `tipo_sanguineo`, `status`, `validade_ate` | `/bolsas/?status=disponivel&validade_ate=2026-12-31` |

O sinal `+` do tipo sanguíneo deve ser enviado como `%2B` na URL.

## Principais regras de negócio

- Intervalo mínimo entre doações: 60 dias (homens) e 90 dias (mulheres); limite de 4 e 3 doações em 12 meses.
- Idade entre 16 e 69 anos; peso mínimo de 50 kg na triagem.
- A doação exige uma triagem apta, e cada triagem habilita uma única doação.
- Triagem inapta exige o motivo da inaptidão.
- Somente doações concluídas geram bolsa; o tipo sanguíneo da bolsa é o do doador.
- Bolsa vencida não pode ser marcada como utilizada.
- Não é possível excluir registros que tenham dados relacionados (`PROTECT`).

Os valores de elegibilidade ficam em `doacoes/regras.py`, baseados nas normas do Ministério da Saúde, e são parâmetros de demonstração.

## Testes

```bash
python manage.py test
```

A suíte cobre autenticação, permissões por perfil, regras de negócio, filtros e estoque.

## Estrutura do projeto

```
SGDS/
├── manage.py
├── requirements.txt
├── .env.example
├── sgds/                      # configurações do projeto
└── doacoes/                   # app da API
    ├── models.py
    ├── serializers.py
    ├── views.py               # ViewSets e ações extras
    ├── urls.py                # Router
    ├── permissions.py         # permissões por perfil
    ├── filters.py             # filtros
    ├── regras.py              # regras de negócio reutilizáveis
    ├── tests.py
    └── management/commands/popular_demo.py
```

## Implantação

Aplicação publicada no **Render** (Web Service com PostgreSQL). Build: `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate && python manage.py popular_demo`. Início: `gunicorn sgds.wsgi`.