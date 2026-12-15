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
| `agendador` | Roda `gerar_mensalidades` e `gerar_ensaios` (agenda dos horários fixos) ao subir e depois de hora em hora. |

### No celular

O sistema pode ser instalado na tela inicial ("Adicionar à tela inicial" no Safari ou no Chrome) e abre como um app, com ícone próprio.

Por padrão o Docker só atende o próprio PC. Para o celular alcançar o PC **numa rede de confiança (a de casa)**, crie o arquivo `docker-compose.celular.yml` (ele fica fora do git):

```yaml
services:
  web:
    ports:
      - "0.0.0.0:8080:8000"
    environment:
      DJANGO_ALLOWED_HOSTS: "*"
```

- Ligar: `docker compose -f docker-compose.yml -f docker-compose.celular.yml up -d`. No celular, abra `http://<IP do PC>:8080`.
- Desligar: `docker compose up -d`.

Ainda não há login: qualquer aparelho na mesma rede que souber o endereço consegue abrir. Nunca ligue na rede do trabalho nem num Wi-Fi público.

### Tema escuro

O botão **🌗 Tema**, no fim do menu, alterna entre automático (segue o aparelho), escuro e claro. A escolha fica guardada em cada aparelho.

As cores do escuro saem de `core/tema_escuro/gerar.py`, que monta `core/static/css/tema-escuro.css` com a paleta do Tailwind e os ajustes de `core/tema_escuro/ajustes.css`. Não edite o CSS gerado: mude o gerador ou os ajustes e rode `docker compose exec web python core/tema_escuro/gerar.py`. Um teste avisa se o arquivo gerado ficar desatualizado.

### Primeiros passos no sistema

1. **Configurações:** preencha o valor da mensalidade de cada invernada e confira o dia limite e a regra.
2. **Pessoas:** cadastre os dançarinos, com a função Dançarino e as invernadas.
3. **Mensalidades:** se o mês atual já tiver sido gerado antes de você cadastrar as pessoas, use **"Incluir dançarinos que faltam"**.
4. **Configurações → Horários fixos de ensaio:** cadastre o dia e a hora de cada invernada. A agenda das próximas 4 semanas aparece sozinha em Ensaios.
5. **Caixas:** cadastre as contas e caixinhas (de uma invernada ou de todas) com o saldo de hoje. A partir daí, cada pagamento pergunta em qual caixa o dinheiro entrou.

## Comandos úteis

```bash
docker compose run --rm web pytest                      # testes
docker compose run --rm web ruff check .                # lint
docker compose run --rm web ruff format .               # formatação
docker compose run --rm web python manage.py gerar_mensalidades
docker compose run --rm web python manage.py gerar_ensaios       # agenda dos horários fixos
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
cobrancas/     cobranças, parcelas e a lista de quem está devendo
caixas/        caixas (contas, dinheiro vivo), lançamentos e transferências
eventos/       eventos e participantes
acervo/        pilchas e empréstimos
coreografias/  músicas, momentos e posições no tablado (tela de escalação; arrasto em static/coreografias/tablado.js)
docs/          modelo de dados
```

- **Regra da mensalidade:** está em `mensalidades/services.py` e tem testes em `mensalidades/tests.py`.
- **Caixas:** as regras (sugestão de caixa, ligação com os pagamentos, transferências, extrato) estão em `caixas/services.py`, e `caixas/sinais.py` mantém o lançamento em dia quando um pagamento muda. Testes em `caixas/tests.py`.
- **Agenda de ensaios e aviso do WhatsApp:** estão em `ensaios/services.py` e têm testes em `ensaios/test_agenda.py`.
- **Quem está devendo** (`/cobrancas/devedores/`): mensalidades e parcelas vencidas por invernada, com a mensagem de cobrança pronta (vai para o responsável financeiro, se houver). Regras em `cobrancas/devedores.py`, testes em `cobrancas/test_devedores.py`.
- **Visão geral do atraso**: o painel soma o que está vencido em todos os meses; o **Resumo do ano** (`/mensalidades/ano/<ano>/`) mostra cada pessoa com os 12 meses e quanto deve; a página da pessoa mostra os meses dela, o total devido e o botão Cobrar. Testes em `cobrancas/test_resumo.py`.
- **Exportar o mês** (Mensalidades → ⬇️ Exportar): lista para colher assinatura, como as de papel, com nº, nome, invernada, valor, pago (sim/não), data e assinatura. Em Excel já pronto para imprimir (colunas na largura certa, fonte maior) ou em CSV (só os dados, separado por `;`). Respeita a invernada escolhida. Código em `mensalidades/exportar.py`.
- **Voltar para a tela anterior:** links com `data-voltar` (← Pessoas, Cancelar…) voltam para de onde a pessoa veio, com filtros e rolagem; ao voltar, a página é buscada de novo (sem cópia em cache). Filtros de lista usam `hx-replace-url`. Tudo em `core/static/js/voltar.js`.
- **Extrato do caixa em Excel e PDF:** `caixas/exportar.py` (mês ou ano; o PDF é a página de impressão do navegador). Testes em `caixas/test_exportar.py`.
- **Conferir cadastros** (Pessoas → 🔎): dados faltando e idade fora da faixa da invernada. Regras em `cadastro/conferencia.py`, testes em `cadastro/test_conferencia.py`.
- **Alerta de faltas e parabéns:** `ensaios/alertas.py` e `cadastro/contato.py` (para quem vai a mensagem). Testes em `ensaios/test_alertas.py`.
- **Ficha de inscrição do evento:** Excel com CPF, nascimento, idade no dia, cartão tradicionalista e invernada. Código em `eventos/ficha.py`.
- **Agenda (.ics), opcional:** `/agenda.ics` com ensaios, eventos e aniversários; em Configurações dá para baixar ou copiar o link. Código em `core/agenda.py`.
- **Prestação de contas do mês** (Caixas → 🧾): página para imprimir ou salvar em PDF. Código em `caixas/prestacao.py`.
- **Cores e emojis das invernadas:** estão em `core/visual.py`. São só apresentação e não vão para o banco.
- **Seletor global de invernada:** fica em `core/invernada.py` (`invernada_atual(request)` e `por_pessoa(...)`); cada tela aplica o filtro na própria view. O que cada tela mostra está em [docs/modelo-de-dados.md](docs/modelo-de-dados.md#seletor-global-de-invernada).
- **Campos de formulário:** datas ganham calendário em português (flatpickr) e selects ganham busca e escolha múltipla em chips (Tom Select). A montagem fica em `core/static/js/campos.js` e o visual em `core/static/css/campos.css`. Para manter um campo nativo, use `data-nativo`.

## Antes de publicar fora do PC

- Login e permissões.
- Trocar `DJANGO_SECRET_KEY`, desligar `DJANGO_DEBUG` e ajustar `DJANGO_ALLOWED_HOSTS`.
- Servir com gunicorn em vez do `runserver`.
- Compilar o Tailwind e guardar no projeto o htmx, o flatpickr e o Tom Select. Hoje eles vêm de CDN, o que exige internet.
- Decidir onde ficam as fotos dos cartões. Hoje ficam na pasta `media/`.
