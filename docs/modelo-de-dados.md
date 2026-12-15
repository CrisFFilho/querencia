# Sistema do CTG: modelo de dados

Desenho do banco de dados do sistema do CTG, fechado antes de começar a construção.

O foco do sistema é o controle de pessoas, ensaios, mensalidades e cobranças. O financeiro geral do CTG (gastos e dívidas do CTG) fica de fora por enquanto.

## Decisões gerais

- **Backend em Django, com histórico pelo `django-simple-history` em todas as tabelas.** O histórico registra quando cada registro foi criado, alterado ou excluído, e por quem. Por isso as tabelas não têm `created_at`, `updated_at`, `data_inicio` nem `data_fim` para controlar vínculos. Exemplo: quando alguém deixa de ser Patrão, a linha em `pessoas_funcao` é excluída e o histórico guarda quando isso aconteceu.
- **O histórico só registra o que passa pelo Django.** Alterações por trigger de banco, SQL direto ou `bulk_create` comum não ficam registradas. Toda regra automática roda no Django. Para criação em lote, usar `bulk_create_with_history`.
- **Nomes:** tabelas no plural em `snake_case`. As chaves estrangeiras se chamam `id_<tabela no singular>`, e os booleanos começam com `is_`.
- **Usuários e permissões:** usar o que o Django já traz (`auth_user` e grupos, como Tesouraria, Coordenação e Patronagem). Não há tabela própria de usuários.
- **Idade:** não é gravada. É calculada a partir de `data_nascimento`.
- **Sem tabela de caixa:** os recebimentos ficam em `mensalidades_pessoa` e `parcelas`, que já guardam valor, data e forma de pagamento. "Quanto entrou no mês" é um relatório que soma os dois.

## Diagrama

A seta indica que a tabela guarda o id da outra (chave estrangeira).

```
                                           ┌──────────────┐
  funcoes ◀── pessoas_funcao ─────────────▶│              │◀── pessoas_responsavel (2x: menor e responsável)
  invernadas ◀── pessoas_invernada ───────▶│              │──▶ auth_user (login do sistema, opcional)
  invernadas ◀── ensaios ◀── faltas ──────▶│   PESSOAS    │◀── pessoas_evento ──▶ eventos
  mensalidades ◀── mensalidades_pessoa ───▶│              │◀── emprestimos_pilcha ──▶ pilchas
  parcelas ──▶ cobrancas ─(se interna)────▶│              │◀── posicoes ──▶ momentos ──▶ musicas
                                           └──────────────┘

  valores_mensalidade ──▶ invernadas
  pessoas_evento ──▶ invernadas             (opcional)
  configuracoes_mensalidade                 (uma linha só, sem ligação com outras tabelas)
  caixas ──▶ invernadas                     (vazio = caixa de todas as invernadas)
  lancamentos ──▶ caixas
  lancamentos ──▶ mensalidades_pessoa       (opcional: entrada de uma mensalidade paga)
  lancamentos ──▶ parcelas                  (opcional: entrada de uma parcela paga)
```

## Tabelas

As colunas obrigatórias estão marcadas na coluna "Obrig.". As demais são opcionais.

### Cadastro

#### pessoas

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | chave primária |
| nome | texto | sim | |
| sexo | texto (M/F) | sim | |
| data_nascimento | data | sim | a idade é calculada a partir dela |
| cpf | texto | | único quando preenchido |
| telefone | texto | | |
| email | texto | | |
| endereco | texto | | um campo livre só |
| data_ingresso | data | | quando entrou no CTG |
| is_ativo | booleano | sim | padrão: verdadeiro |
| contato_emergencia_nome | texto | | |
| contato_emergencia_telefone | texto | | |
| alergias | texto | | |
| plano_saude | texto | | |
| numero_cartao_tradicionalista | texto | | |
| foto_cartao_tradicionalista | imagem | | |
| id_usuario | → auth_user | | login no sistema, se a pessoa tiver |
| observacao | texto | | |

#### funcoes

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| descricao | texto | sim | única |

Funções iniciais:

- **Gerais:** Dançarino, Patrão, Vice Patrão, Tesoureiro, Coordenador Geral.
- **Coordenação:** Coordenador da Dente de Leite, da Pré Mirim, da Mirim, da Juvenil, da Adulta, da Veterana e da Xiru.
- **Instrução:** Instrutor da Dente de Leite, da Pré Mirim, da Mirim, da Juvenil, da Adulta, da Veterana e da Xiru.
- **Patronagem:** Capataz, Sota-Capataz, Secretário, Conselheiro.
- **Departamentos:** Diretor Cultural, Diretor Campeiro, Diretor Artístico.
- **Outras:** Prenda, Peão, Gaiteiro/Músico, Declamador, Sócio.

Cada cargo é uma função. Coordenador e instrutor têm uma função por invernada, e a mesma pessoa pode ter várias.

#### pessoas_funcao

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_pessoa | → pessoas | sim | |
| id_funcao | → funcoes | sim | |

O par (`id_pessoa`, `id_funcao`) não se repete.

#### invernadas

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| descricao | texto | sim | única |
| idade_minima | inteiro | | em anos completos; vazio = sem limite |
| idade_maxima | inteiro | | em anos completos; vazio = sem limite; não pode ser menor que a mínima |

Invernadas iniciais: Dente de Leite, Pré Mirim, Mirim, Juvenil, Adulta, Veterana, Xiru.

#### pessoas_invernada

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_pessoa | → pessoas | sim | |
| id_invernada | → invernadas | sim | |
| is_principal | booleano | sim | a invernada "de origem" da pessoa |

- O par (`id_pessoa`, `id_invernada`) não se repete.
- Cada pessoa tem exatamente uma invernada principal.

#### pessoas_responsavel

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_pessoa | → pessoas | sim | o menor |
| id_responsavel | → pessoas | sim | o responsável |
| parentesco | texto | | pai, mãe, avó… |
| is_responsavel_financeiro | booleano | sim | com quem tratar a mensalidade |

O responsável também é cadastrado em `pessoas`, mesmo que não seja do CTG. Nesse caso ele fica sem nenhuma função.

### Ensaios

#### ensaios

Uma linha por dia de ensaio de cada invernada, passado ou futuro (agenda).

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| data | data | sim | |
| id_invernada | → invernadas | sim | |
| horario | hora | | |
| local | texto | | |
| is_realizado | booleano | sim | se aconteceu; num ensaio futuro, falso quer dizer cancelado |
| observacao | texto | | |
| id_horario_ensaio | → horarios_ensaio | | preenchido quando o ensaio foi criado pelo horário fixo |

O par (`data`, `id_invernada`) não se repete.

#### horarios_ensaio

Horário fixo semanal de uma invernada. Gera a agenda sozinho (veja as Regras).

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_invernada | → invernadas | sim | |
| dia_semana | inteiro | sim | 0 = segunda … 6 = domingo |
| horario | hora | sim | |
| local | texto | | |
| gerado_ate | data | | até que dia a agenda já foi criada |

O par (`id_invernada`, `dia_semana`) não se repete.

#### faltas

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_pessoa | → pessoas | sim | |
| id_ensaio | → ensaios | sim | |
| is_avisou | booleano | sim | se avisou antes do ensaio (em ensaio futuro, sempre verdadeiro) |
| motivo | texto | | |

- O par (`id_pessoa`, `id_ensaio`) não se repete.
- Só são gravadas as ausências. Presença é não ter falta registrada.

### Mensalidades

Só pagam mensalidade as pessoas ativas que têm a função **Dançarino**.

#### valores_mensalidade

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_invernada | → invernadas | sim | única |
| valor | decimal | sim | valor da mensalidade dessa invernada |
| acrescimo_como_extra | decimal | sim | valor a mais para quem dança nessa invernada sem ser a principal dela. Padrão: 0 |

#### configuracoes_mensalidade

Tabela com uma linha só.

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| dia_limite | inteiro (1–28) | sim | dia do mês usado para montar a `data_limite` |
| regra_multiplas_invernadas | texto | sim | `PRINCIPAL`, `MAIOR`, `MENOR` ou `SOMA` (veja abaixo) |

#### mensalidades

Uma linha por mês.

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| competencia | data | sim | sempre o dia 01 do mês; única |
| data_limite | data | sim | data máxima para pagar, usada para avisos; pagar depois é permitido |
| observacao | texto | | |

#### mensalidades_pessoa

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_pessoa | → pessoas | sim | |
| id_mensalidade | → mensalidades | sim | |
| id_invernada | → invernadas | | invernada que cobra: a do valor que a pessoa paga (veja as Regras); gravada na geração e pode ser trocada à mão |
| valor | decimal | sim | calculado na geração do mês; pode ser editado à mão |
| is_pago | booleano | sim | padrão: falso |
| data_pagamento | data | | |
| forma_pagamento | texto | | pix, dinheiro, cartão… |

O par (`id_pessoa`, `id_mensalidade`) não se repete: quem dança em duas invernadas recebe uma mensalidade só.

### Cobranças

O que pessoas do CTG ou de fora devem ao CTG: agasalhos, camisas, acordos etc.

#### cobrancas

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_pessoa | → pessoas | | preenchido = cobrança **interna** |
| nome_devedor | texto | | preenchido = cobrança **externa** |
| telefone_devedor | texto | | só para externa |
| descricao | texto | sim | o que é a cobrança |
| valor_total | decimal | sim | |
| data | data | sim | |
| observacao | texto | | combinados, condições… |

Exatamente um dos dois campos, `id_pessoa` ou `nome_devedor`, fica preenchido. Isso é garantido por uma regra no banco.

#### parcelas

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_cobranca | → cobrancas | sim | |
| numero | inteiro | sim | 1, 2, 3… |
| valor | decimal | sim | |
| data_vencimento | data | sim | |
| is_pago | booleano | sim | padrão: falso |
| data_pagamento | data | | |
| forma_pagamento | texto | | |

- Pagamento à vista é uma cobrança com uma parcela só.
- O par (`id_cobranca`, `numero`) não se repete.

### Caixas

Onde o dinheiro do CTG fica (contas no banco, dinheiro vivo, carteiras digitais) e o que entrou e saiu de cada um.

#### caixas

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| nome | texto | sim | "Sicredi", "Caixinha do galpão"… |
| tipo | texto | sim | BANCO, DINHEIRO ou OUTRO |
| id_invernada | → invernadas | | vazio = caixa de **todas** as invernadas |
| detalhes | texto | | banco, agência, conta, chave Pix |
| saldo_inicial | decimal | sim | quanto tinha ao começar a usar o sistema; padrão 0 |
| is_ativo | booleano | sim | desativado some das escolhas, mas o extrato fica |

- Uma invernada pode ter quantos caixas quiser. O par (`id_invernada`, `nome`) não se repete, contando "todas" como um grupo.
- O saldo não é guardado: é `saldo_inicial` + entradas − saídas.
- Um caixa com lançamentos não pode ser excluído (só desativado).

#### lancamentos

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_caixa | → caixas | sim | |
| tipo | texto | sim | ENTRADA ou SAIDA |
| valor | decimal | sim | sempre positivo |
| data | data | sim | |
| descricao | texto | sim | |
| id_mensalidade_pessoa | → mensalidades_pessoa | | único; a mensalidade paga que gerou a entrada |
| id_parcela | → parcelas | | único; a parcela paga que gerou a entrada |
| transferencia | uuid | | as duas pontas de uma transferência têm a mesma chave |

Lançamento sem nenhum desses três campos é um lançamento feito à mão.

### Eventos

#### eventos

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| nome | texto | sim | |
| tipo | texto | sim | rodeio, ENART, FECARS, apresentação, baile, outro |
| data_inicio | data | sim | |
| data_fim | data | | |
| local | texto | | |
| observacao | texto | | |

#### pessoas_evento

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_evento | → eventos | sim | |
| id_pessoa | → pessoas | sim | |
| id_invernada | → invernadas | | por qual invernada participou |
| observacao | texto | | |

### Acervo de pilchas

#### pilchas

Uma linha por peça.

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| descricao | texto | sim | |
| tipo | texto | | vestido, bombacha, camisa… |
| tamanho | texto | | |
| estado_conservacao | texto | | bom, regular, ruim |
| observacao | texto | | |

#### emprestimos_pilcha

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_pilcha | → pilchas | sim | |
| id_pessoa | → pessoas | sim | |
| data_emprestimo | data | sim | |
| data_devolucao_prevista | data | | |
| data_devolucao | data | | vazia = a peça ainda está com a pessoa |
| observacao | texto | | |

- Aqui as datas ficam na tabela porque são dados do próprio empréstimo (o prazo combinado e o dia da devolução), não registro de alteração.
- Uma peça só pode ter um empréstimo em aberto (sem `data_devolucao`) por vez.

### Coreografias

Base da tela de escalação: para cada música, uma sequência de momentos (formações), e em cada momento onde cada dançarino fica no tablado.

#### musicas

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| descricao | texto | sim | nome da música ou dança |
| id_invernada | → invernadas | | de qual invernada é; vazio quando é de mais de uma |

#### momentos

Cada formação dentro da música: entrada, roda, final…

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_musica | → musicas | sim | excluir a música apaga os momentos dela |
| descricao | texto | sim | começa como "Momento N"; dá para renomear |
| ordem | inteiro | sim | a sequência dos momentos na música |

#### posicoes

| Coluna | Tipo | Obrig. | Observação |
|---|---|---|---|
| id | inteiro | sim | |
| id_momento | → momentos | sim | excluir o momento apaga as posições dele |
| id_pessoa | → pessoas | sim | |
| x | decimal (0 a 100) | sim | % da largura do tablado, da esquerda para a direita |
| y | decimal (0 a 100) | sim | % da profundidade, do fundo do palco (0) até a frente (100) |

- Toda música tem pelo menos um momento. Ao criar a música, o "Momento 1" já é criado, e a tela não deixa excluir o último.
- Um momento novo começa com as posições do momento que estava aberto.
- Uma pessoa aparece uma vez só por momento.
- A posição é guardada em porcentagem para o desenho valer em qualquer tamanho de tela.
- A tela desenha o tablado com as laterais, o meio e 12 colunas de referência, uma por par. Essas marcações são só desenho e não ficam no banco. Com o encaixe ligado, a ficha vai para o centro da coluna mais próxima e a profundidade anda de 5 em 5%.

## Regras

### Valor da mensalidade de cada dançarino

1. Pegar as invernadas da pessoa em `pessoas_invernada`.
2. Escolher a **invernada base**, conforme a `regra_multiplas_invernadas`:

   | Regra | Invernada base | Invernadas extras |
   |---|---|---|
   | `PRINCIPAL` | a marcada como principal | as demais |
   | `MAIOR` | a de maior `valor` | as demais |
   | `MENOR` | a de menor `valor` | as demais |
   | `SOMA` | todas | nenhuma (soma o `valor` de todas e não aplica acréscimo) |

3. **Valor final** = `valor` da invernada base + soma do `acrescimo_como_extra` de cada invernada extra.

**Exemplo:** Juvenil vale R$ 30 com acréscimo de R$ 10, e Adulta vale R$ 50 com acréscimo de R$ 10. O João é da Juvenil (principal) e também dança na Adulta.

| Regra | Cálculo | Valor |
|---|---|---|
| `PRINCIPAL` | Juvenil 30 + acréscimo da Adulta 10 | R$ 40 |
| `MAIOR` | Adulta 50 + acréscimo da Juvenil 10 | R$ 60 |
| `MENOR` | Juvenil 30 + acréscimo da Adulta 10 | R$ 40 |
| `SOMA` | 30 + 50 | R$ 80 |

**Como é hoje:** regra `PRINCIPAL` e acréscimo 0 em todas as invernadas. O dançarino paga só o valor da invernada principal.

Mudar o valor de uma invernada ou a regra não altera os meses já gerados, porque o valor fica gravado em `mensalidades_pessoa`.

### Invernada que cobra cada mensalidade

Cada coordenador cuida das mensalidades da sua invernada. A linha fica com a invernada **do valor que a pessoa paga**:

| Regra | Invernada que cobra |
|---|---|
| `PRINCIPAL` | a principal |
| `MAIOR` | a de maior valor (a invernada base) |
| `MENOR` | a de menor valor (a invernada base) |
| `SOMA` | a principal |

Ela é gravada em `mensalidades_pessoa.id_invernada` na geração, junto com o valor. Se a pessoa trocar de invernada depois, os meses já gerados continuam com quem cobrava na época.

### Seletor global de invernada

No menu dá para escolher uma invernada (fica na sessão de quem está usando; "Todas" é o padrão). Com uma escolhida:

| Tela | O que aparece |
|---|---|
| Painel | números, mensalidade do mês, cobranças, pilchas e ensaios só da invernada |
| Pessoas | quem está nela (principal ou não) |
| Ensaios | os ensaios dela |
| Mensalidades | as linhas que ela cobra, com totais próprios; "incluir os que faltam" inclui só esses |
| Cobranças | as de pessoas dela (as de gente de fora não aparecem) |
| Eventos | todos os eventos; participantes e contagem só da invernada |
| Pilchas | todas as pilchas; "emprestadas" e "atrasadas" só com pessoas dela |
| Coreografias | as músicas dela e as de mais de uma invernada |
| Caixas | os caixas dela e os de todas; últimos lançamentos só desses caixas |
| Configurações | tudo (não filtra) |

É só um filtro de conveniência: qualquer pessoa pode trocar a invernada a qualquer momento.

### Rotina de geração das mensalidades

Roda no Django quando o backend liga e depois de hora em hora (serviço `agendador` do Docker Compose, comando `gerar_mensalidades`). Não é trigger de banco. Como ela só gera o que falta, rodar várias vezes não muda nada.

```
para cada mês desde a última competência gerada (até o mês atual) até o mês atual:
   └─ ainda não existe mensalidade com essa competencia?
        ├─ existe ──▶ não faz nada
        └─ não existe ──▶ numa transação só:
             1. cria a mensalidade
                (data_limite = dia_limite de configuracoes_mensalidade, naquele mês)
             2. para cada pessoa com is_ativo = verdadeiro e a função Dançarino:
                  calcula o valor (regra acima)
                  cria a linha em mensalidades_pessoa (bulk_create_with_history)
```

- **Mês gerado duas vezes não acontece.** `competencia` é única, e cada pessoa só tem uma linha por mês. Se a rotina rodar duas vezes ao mesmo tempo, o banco recusa a duplicata.
- **Não fica pela metade.** Ou cria a mensalidade com todas as linhas, ou não cria nada.
- **Servidor desligado por mais de um mês:** gera todos os meses que faltaram, com os dançarinos e os valores do momento da geração. A `data_limite` desses meses já vem vencida.
- **Primeira execução:** sem nenhuma mensalidade gerada, a rotina começa pelo mês atual.
- **Meses futuros não contam como "última competência".** Um mês gerado adiantado não faz a rotina pular os meses do meio.

**Ações manuais pela tela, para casos excepcionais:**

- gerar a mensalidade do mês agora;
- gerar um mês específico pela faixa de meses da tela: um passado que faltou (gera só ele) ou um futuro, para quem paga adiantado (gera também os meses entre o atual e ele, para não ficar buraco);
- incluir uma pessoa numa mensalidade já gerada, por exemplo um dançarino que entrou no dia 15;
- incluir de uma vez todos os dançarinos ativos que ainda não estão no mês (útil na primeira vez que o sistema sobe, quando o mês é gerado antes de existir alguém cadastrado);
- editar o valor de uma linha de `mensalidades_pessoa`.

### Agenda de ensaios

- Cada horário fixo (`horarios_ensaio`) cria os ensaios das próximas **4 semanas**, com o horário e o local dele. Roda ao salvar o horário em Configurações e no serviço `agendador`, de hora em hora (comando `gerar_ensaios`).
- A geração só cria datas depois de `gerado_ate`. Por isso, um ensaio excluído à mão não volta sozinho. Se a invernada já tem ensaio criado à mão naquele dia, ele fica como está.
- **Editar um horário fixo:** no mesmo dia da semana, os ensaios futuros dele recebem o horário e o local novos (observação e cancelamento ficam). Se mudar o dia, os futuros sem aviso de falta saem e a agenda é recriada no dia novo.
- **Excluir um horário fixo:** os ensaios futuros dele sem aviso de falta saem da agenda. Os passados e os que já têm aviso ficam.
- **Feriado:** abrir o ensaio e marcar "Cancelar" (`is_realizado` falso).
- **Ensaio futuro:** a chamada só aceita "vai" ou "avisou que não vai". "Faltou sem avisar" fica liberado a partir do dia do ensaio. Avisos futuros não contam nas "faltas dos últimos 90 dias" da pessoa.
- **Aviso do WhatsApp:** a chamada de cada ensaio tem um texto pronto (invernada, dia, hora, local, observação e quem já avisou que não vai), com botões para copiar ou abrir no WhatsApp.

### Caixas e pagamentos

- **Ao dar baixa** numa mensalidade ou parcela, escolhe-se o caixa onde o dinheiro entrou (obrigatório quando existe algum caixa ativo). Vem sugerido:
  - mensalidade: o primeiro caixa da invernada que cobra;
  - parcela: o da invernada que cobra a pessoa; se a cobrança é de alguém de fora, o da invernada do seletor;
  - sem caixa da invernada: o primeiro caixa de todas.
- O pagamento cria um lançamento de **entrada** com o valor e a data do pagamento. **Desfazer** o pagamento apaga o lançamento; mudar valor ou data do pagamento muda o lançamento junto; excluir a linha, a parcela ou a cobrança também o apaga.
- Na edição de uma linha ou parcela dá para trocar o caixa ou deixar "não entrou em caixa nenhum". Pagamentos de antes dos caixas continuam sem caixa até alguém escolher um.
- Lançamento que veio de pagamento não se edita nem se exclui pelo caixa: muda-se pelo pagamento.
- **Transferência:** uma saída num caixa e uma entrada no outro, com a mesma chave. Não se edita; excluir uma ponta desfaz as duas.
- Sem nenhum caixa cadastrado, o pagamento funciona como antes, sem pedir caixa.

### Conferência de cadastros

Tela **Pessoas → Conferir cadastros** (`cadastro/conferencia.py`), só de pessoas ativas:

- **Faltando dados:** telefone (vale o da pessoa ou o de um responsável), CPF, número do cartão tradicionalista (só para quem dança) e contato de emergência (nome e telefone).
- **Idade x invernada:** pela faixa de cada invernada (`idade_minima`/`idade_maxima`, em Configurações) e a idade de hoje. Mostra quem já está fora da faixa e quem passa da idade máxima até 31/12 do ano que vem (o dia em que faz a idade máxima + 1).

### Alerta de faltas

Em `ensaios/alertas.py`. Entra no alerta quem dança, está ativo e faltou os últimos 3 ensaios seguidos da invernada dele, ou tem 3 faltas ou mais nos últimos 30 dias. Conta todo ensaio que aconteceu até hoje, avisado ou não; ensaio cancelado não conta. Aparece no painel e na página da pessoa, com mensagem pronta para o WhatsApp (para a pessoa ou, sem telefone, para um responsável).

### Mensagens de WhatsApp

Cobrança, aviso de ensaio, alerta de faltas e parabéns não usam emoji: o WhatsApp do Windows estraga os que chegam pelo link. O telefone usado é o da pessoa; sem ele, o de um responsável (na cobrança, o responsável financeiro vem primeiro).

### Validações de cadastro

- Uma pessoa com a função Dançarino precisa estar em pelo menos uma invernada, com exatamente uma marcada como principal.
- Só se registra falta em ensaio com `is_realizado` verdadeiro.
- Em ensaio futuro, só se registra falta avisada (`is_avisou` verdadeiro).
- Em `cobrancas`, exatamente um dos dois campos, `id_pessoa` ou `nome_devedor`, fica preenchido.
