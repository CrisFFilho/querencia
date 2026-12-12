# Querência 🐎

Sistema do CTG: controle de pessoas, ensaios (chamada), mensalidades, cobranças, eventos, acervo de pilchas e coreografias (escalação no tablado).

- **Stack:** Django 5.2 + PostgreSQL 17, telas com HTMX + Tailwind CSS, histórico de alterações com `django-simple-history`.
- **Modelo de dados e regras:** [docs/modelo-de-dados.md](docs/modelo-de-dados.md).
- **Login:** ainda não tem. Qualquer pessoa que abrir o endereço usa o sistema. Isso fica para a próxima etapa.

## Rodar no PC

Só precisa do Docker Desktop.

```bash
docker compose up -d --build
```

Abra http://localhost:8000.

O Compose sobe quatro serviços:

| Serviço | O que faz |
|---|---|
| `db` | PostgreSQL. Os dados ficam no volume `pgdata` e sobrevivem a reinícios. Acessível do PC na porta **5433**. |
| `migrate` | Aplica as migrações e termina. |
| `web` | O sistema, em http://localhost:8000. Recarrega sozinho quando o código muda. |
| `agendador` | Roda `gerar_mensalidades` ao subir e depois de hora em hora. |

### Primeiros passos no sistema

1. **Configurações:** preencha o valor da mensalidade de cada invernada e confira o dia limite e a regra.
2. **Pessoas:** cadastre os dançarinos, com a função Dançarino e as invernadas.
3. **Mensalidades:** se o mês atual já tiver sido gerado antes de você cadastrar as pessoas, use **"Incluir dançarinos que faltam"**.

## Comandos úteis

```bash
docker compose run --rm web pytest                      # testes
docker compose run --rm web ruff check .                # lint
docker compose run --rm web ruff format .               # formatação
docker compose run --rm web python manage.py gerar_mensalidades
docker compose run --rm web python manage.py createsuperuser   # usuário da área técnica (/admin/)
docker compose logs -f agendador                        # o que a rotina fez
docker compose down                                     # para tudo (os dados continuam)
```

Depois de mudar o `pyproject.toml`, rode `docker compose build`.

## Organização

```
config/        configurações do Django
core/          layout, painel, configurações, peças reaproveitadas (formulários, avisos, animações)
cadastro/      pessoas, funções, invernadas, responsáveis
ensaios/       ensaios e faltas (tela de chamada)
mensalidades/  valores, regras, rotina mensal (services.py) e telas
cobrancas/     cobranças e parcelas
eventos/       eventos e participantes
acervo/        pilchas e empréstimos
coreografias/  músicas, momentos e posições no tablado (tela de escalação; arrasto em static/coreografias/tablado.js)
docs/          modelo de dados
```

- **Regra da mensalidade:** está em `mensalidades/services.py` e tem testes em `mensalidades/tests.py`.
- **Cores e emojis das invernadas:** estão em `core/visual.py`. São só apresentação e não vão para o banco.

## Antes de publicar fora do PC

- Login e permissões.
- Trocar `DJANGO_SECRET_KEY`, desligar `DJANGO_DEBUG` e ajustar `DJANGO_ALLOWED_HOSTS`.
- Servir com gunicorn em vez do `runserver`.
- Compilar o Tailwind e guardar o htmx no projeto. Hoje eles vêm de CDN, o que exige internet.
- Decidir onde ficam as fotos dos cartões. Hoje ficam na pasta `media/`.
