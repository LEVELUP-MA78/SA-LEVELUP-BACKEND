# T04-S1-A — Inventário de endpoints e contratos existentes

| Campo | Valor |
|---|---|
| Tarefa | T04-S1-A (backend, Tomelin) |
| Aceite | OpenAPI inicial, módulos por RF e divisão com o Egon (T05) definidos |
| Revisão | Reconciliação com o schema MySQL do grupo (2026-12-07). A versão anterior foi feita sobre o `sa-thaf` (PostgreSQL) e ficou desatualizada. |
| Fonte de verdade do banco | [`schema-mysql.sql`](schema-mysql.sql): cópia de referência do script do grupo (MySQL no Aiven, database `industria_reservatorios`) |
| Referência legada | `../sa-thaf` (repositório `SA-THAF/sa-thaf`, último commit `2b5a113`, 2026-11-30), PostgreSQL. **Não é a base do projeto.** Ver [Anexo A](#anexo-a--sa-thaf-referência-legada-postgresql). |
| Implementação lida (só leitura) | branch `feature/T04-S1-B-auth-base` (commit `921d51a`): login JWT e RBAC básico |
| Contrato proposto | [`openapi-inicial.yaml`](openapi-inicial.yaml) |
| Dados | **Todos os dados do projeto são SIMULADOS.** Nada aqui é medição real de equipamento. **A API não envia comandos físicos.** |

## Legenda

- **FATO**: visto no código ou no PDF, com o arquivo indicado.
- **PROPOSTA**: sugestão deste documento. Ainda não foi validada pela equipe.
- **PONTO EM ABERTO**: precisa de decisão ou confirmação antes de implementar.

## 0. Resumo

- **FATO (decisão do grupo):** o banco do projeto é **MySQL no Aiven**. O schema de referência é [`schema-mysql.sql`](schema-mysql.sql): **10 tabelas**, **14 chaves estrangeiras**, **1 trigger** (`trg_alerta_nivel_reservatorio`), ENUMs inline. **Não há** views, soft delete, `CHECK` nem carga inicial (`INSERT`).
- **FATO:** o domínio mudou. O ativo deixou de ser "máquina da oficina" e passou a ser o **reservatório** (`reservatorios.tag_ativo`). A telemetria é ligada ao reservatório por `reservatorio_id`.
- **FATO:** o **banco** cria os alarmes de nível. O trigger grava em `alarmes_sistema` quando `nivel_percentual <= 30` ou `>= 90`. **A API não deve criar nem duplicar esses alarmes ao ingerir telemetria** (seção 2.2).
- **FATO:** a telemetria real tem 8 variáveis: `nivel_percentual`, `corrente`, `vibracao`, `rotacao`, `temperatura`, `estado`, `pressao`, `vazao`. Ela substitui o contrato anterior (`tag` `MOTOR-001`, `temperature_c`, `event_id`, `source` etc.), que foi retirado.
- **FATO:** a S1-B já implementou `GET /health` e `POST /auth/login` (por e-mail ou matrícula, bcrypt, JWT) sobre `perfis` e `usuarios`. O OpenAPI foi alinhado a ela.
- **FATO:** o `sa-thaf` (aplicação de terminal, sem API, PostgreSQL) virou **referência legada**. Ele serve para regras de validação e lições aprendidas, não como schema. A análise original foi mantida no Anexo A.
- **FATO:** o schema MySQL **não tem** tabelas de turmas, compras, registros de quebra, alertas de estoque nem logs de auditoria. Por isso RF10, RF11 e RF12 ficaram sem tabela (P10).

---

## 1. Banco do grupo: MySQL (`docs/schema-mysql.sql`)

### 1.1 Visão geral (FATO)

| Item | Valor |
|---|---|
| Database | `industria_reservatorios` (`CREATE DATABASE IF NOT EXISTS`) |
| Chaves primárias | `INT AUTO_INCREMENT` (`BIGINT` em `leituras_telemetria` e `alarmes_sistema`) |
| Booleanos | `BOOLEAN` (no MySQL é `TINYINT(1)`) |
| Enums | `ENUM(...)` inline na coluna (seção 1.4) |
| Engine, charset, collation | **Não definidos no script.** Dependem do padrão do servidor (P16). |
| Restrições de faixa | **Nenhum `CHECK`.** Faixas como "0 a 100%" estão só em comentários. |
| Exclusão | Não há soft delete. Só `usuarios.ativo` permite inativar. |
| Trigger | `trg_alerta_nivel_reservatorio` (`AFTER INSERT ON leituras_telemetria`) |
| Sintaxe | O script usa `DELIMITER //`, que é comando do cliente `mysql`, não SQL. Uma migração via driver precisa enviar o `CREATE TRIGGER` como um único comando (P16). |

Nulabilidade: no MySQL, coluna sem `NOT NULL` aceita `NULL` mesmo tendo `DEFAULT`. Nas tabelas abaixo, "Nulo = sim" indica exatamente isso.

### 1.2 Tabelas (FATO)

#### `perfis`: módulo de acesso (RBAC)

| Coluna | Tipo | Nulo | Default | Chave / observação |
|---|---|---|---|---|
| `id_perfil` | INT AUTO_INCREMENT | não | — | PK |
| `nome_perfil` | VARCHAR(50) | não | — | UNIQUE |
| `descricao_perfil` | TEXT | sim | — | |

Não há `CHECK` nem `INSERT` com os nomes dos perfis. Os nomes são **dados** (P3).

#### `usuarios`: módulo de acesso (colaboradores)

| Coluna | Tipo | Nulo | Default | Chave / observação |
|---|---|---|---|---|
| `id_usuario` | INT AUTO_INCREMENT | não | — | PK |
| `perfil_id` | INT | não | — | FK → `perfis.id_perfil`, ON DELETE **RESTRICT**, ON UPDATE CASCADE |
| `matricula` | VARCHAR(20) | não | — | UNIQUE |
| `nome_usuario` | VARCHAR(100) | não | — | |
| `cargo` | VARCHAR(60) | não | — | |
| `turno` | ENUM('1º Turno', '2º Turno', '3º Turno', 'Administrativo') | **sim** | 'Administrativo' | |
| `email_usuario` | VARCHAR(100) | não | — | UNIQUE |
| `senha_hash` | VARCHAR(255) | não | — | |
| `ativo` | BOOLEAN | **sim** | TRUE | (P15) |
| `criado_em` | TIMESTAMP | **sim** | CURRENT_TIMESTAMP | (P15) |

Não existe `turma_id` nem `atualizado_em`.

#### `setores_planta`: ativos hidráulicos

| Coluna | Tipo | Nulo | Default | Chave / observação |
|---|---|---|---|---|
| `id_setor` | INT AUTO_INCREMENT | não | — | PK |
| `nome_setor` | VARCHAR(100) | não | — | UNIQUE |
| `descricao_setor` | TEXT | sim | — | |

#### `reservatorios`: ativos hidráulicos

| Coluna | Tipo | Nulo | Default | Chave / observação |
|---|---|---|---|---|
| `id_reservatorio` | INT AUTO_INCREMENT | não | — | PK |
| `setor_id` | INT | não | — | FK → `setores_planta.id_setor`, ON DELETE **RESTRICT**, ON UPDATE CASCADE |
| `tag_ativo` | VARCHAR(20) | não | — | UNIQUE |
| `nome_reservatorio` | VARCHAR(100) | não | — | |
| `capacidade_maxima_litros` | DECIMAL(10,2) | não | 8500.00 | |
| `nivel_alerta_minimo_pct` | INT | não | 30 | comentário: "Alerta de nível baixo em 30%". **O trigger não lê esta coluna** (P18). |
| `nivel_alerta_maximo_pct` | INT | não | 90 | comentário: "Alerta de nível alto em 90%". **O trigger não lê esta coluna** (P18). |
| `status_operacional` | ENUM('Operando', 'Em Manutenção', 'Crítico', 'Parado') | sim | 'Operando' | |
| `ultima_atualizacao` | TIMESTAMP | sim | CURRENT_TIMESTAMP **ON UPDATE CURRENT_TIMESTAMP** | atualizada em qualquer UPDATE da linha |

#### `leituras_telemetria`: telemetria e variáveis de processo

| Coluna | Tipo | Nulo | Default | Chave / observação (comentário do script) |
|---|---|---|---|---|
| `id_leitura` | BIGINT AUTO_INCREMENT | não | — | PK |
| `reservatorio_id` | INT | não | — | FK → `reservatorios.id_reservatorio`, ON DELETE **CASCADE** |
| `nivel_percentual` | INT | não | — | "Nível do reservatório (0 a 100%)" |
| `corrente` | DECIMAL(6,2) | não | — | "A - Operação nominal em 220V (Ex: 3.75)" |
| `vibracao` | DECIMAL(6,2) | não | — | "mm/s (Ex: 1.45)" |
| `rotacao` | INT | não | — | "RPM (Ex: 3480)" |
| `temperatura` | DECIMAL(5,2) | não | — | "°C (Ex: 52.5)" |
| `estado` | INT | não | — | "1: Crítico, 3: Encher, 5: 50%, 7: 70%, 9: Crítico" |
| `pressao` | DECIMAL(6,2) | não | — | "bar" |
| `vazao` | DECIMAL(10,2) | não | — | "L" (P12) |
| `registrado_em` | TIMESTAMP | sim | CURRENT_TIMESTAMP | hora do INSERT, não da medição (P17) |

Não há chave de evento (idempotência) nem coluna de origem (simulado/real).

#### `alarmes_sistema`: alarmes e eventos

| Coluna | Tipo | Nulo | Default | Chave / observação |
|---|---|---|---|---|
| `id_alarme` | BIGINT AUTO_INCREMENT | não | — | PK |
| `reservatorio_id` | INT | não | — | FK → `reservatorios.id_reservatorio`, ON DELETE **CASCADE** |
| `leitura_id` | BIGINT | sim | NULL | FK → `leituras_telemetria.id_leitura`, ON DELETE **SET NULL** |
| `classe_alarme` | ENUM('AVISO', 'ERRO', 'Info', 'AlarmesBomba') | não | — | maiúsculas/minúsculas misturadas no próprio ENUM |
| `mensagem_alarme` | VARCHAR(255) | não | — | |
| `nivel_registrado` | INT | sim | — | |
| `estado_operacao` | INT | sim | — | |
| `reconhecido` | BOOLEAN | sim | FALSE | não guarda quem nem quando reconheceu (P18) |
| `criado_em` | TIMESTAMP | sim | CURRENT_TIMESTAMP | |

#### `solicitacoes_servico`: manutenção (SS)

| Coluna | Tipo | Nulo | Default | Chave / observação |
|---|---|---|---|---|
| `id_ss` | INT AUTO_INCREMENT | não | — | PK |
| `reservatorio_id` | INT | não | — | FK → `reservatorios.id_reservatorio`, ON DELETE **CASCADE** |
| `solicitante_id` | INT | não | — | FK → `usuarios.id_usuario`, ON DELETE **CASCADE** (P14) |
| `tecnico_responsavel_id` | INT | sim | NULL | FK → `usuarios.id_usuario`, ON DELETE SET NULL |
| `aprovador_id` | INT | sim | NULL | FK → `usuarios.id_usuario`, ON DELETE SET NULL |
| `descricao_problema` | TEXT | não | — | |
| `prioridade` | ENUM('Baixa', 'Média', 'Alta', 'Crítica') | sim | 'Média' | |
| `tipo_manutencao` | ENUM('Corretiva', 'Preventiva', 'Preditiva') | sim | 'Corretiva' | |
| `status` | ENUM('Aberta', 'Em Análise', 'Aguardando Peças', 'Em Execução', 'Aguardando Validação', 'Concluída') | sim | 'Aberta' | |
| `criado_em` | TIMESTAMP | sim | CURRENT_TIMESTAMP | |
| `atualizado_em` | TIMESTAMP | sim | CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP | |

#### `ordens_servico`: manutenção (OS)

| Coluna | Tipo | Nulo | Default | Chave / observação |
|---|---|---|---|---|
| `id_os` | INT AUTO_INCREMENT | não | — | PK |
| `solicitacao_id` | INT | não | — | FK → `solicitacoes_servico.id_ss`, ON DELETE **CASCADE** |
| `reservatorio_id` | INT | não | — | FK → `reservatorios.id_reservatorio`, ON DELETE **CASCADE** (repete o da SS, P20) |
| `tecnico_executor_id` | INT | não | — | FK → `usuarios.id_usuario`, ON DELETE **RESTRICT** |
| `tipo_manutencao` | ENUM('Corretiva', 'Preventiva', 'Preditiva', 'Melhoria') | não | — | |
| `descricao_execucao` | TEXT | não | — | |
| `pecas_utilizadas` | TEXT | sim | — | texto livre, sem ligação com `almoxarifado_pecas` |
| `data_execucao` | DATE | não | — | |
| `hora_inicio` | TIME | não | — | |
| `hora_fim` | TIME | não | — | o banco não confere `hora_fim > hora_inicio` |
| `criado_em` | TIMESTAMP | sim | CURRENT_TIMESTAMP | |

**A OS não tem coluna de status.** O fluxo de status e a validação ficam na SS (P9).

#### `almoxarifado_pecas`: almoxarifado técnico

| Coluna | Tipo | Nulo | Default | Chave / observação |
|---|---|---|---|---|
| `id_peca` | INT AUTO_INCREMENT | não | — | PK |
| `codigo_sku` | VARCHAR(30) | não | — | UNIQUE |
| `nome_peca` | VARCHAR(100) | não | — | |
| `especificacao_tecnica` | VARCHAR(150) | sim | — | |
| `quantidade_atual` | INT | não | 0 | o banco aceita valor negativo (sem `CHECK`) |
| `estoque_minimo` | INT | não | 2 | |
| `localizacao_estoque` | VARCHAR(50) | sim | — | |

Sem FKs e sem tabela de movimentação (entradas/saídas).

#### `plano_manutencao_preventiva`: plano preventivo (PMP)

| Coluna | Tipo | Nulo | Default | Chave / observação |
|---|---|---|---|---|
| `id_pmp` | INT AUTO_INCREMENT | não | — | PK |
| `reservatorio_id` | INT | não | — | FK → `reservatorios.id_reservatorio`, ON DELETE **CASCADE** |
| `tecnico_responsavel_id` | INT | sim | NULL | FK → `usuarios.id_usuario`, ON DELETE SET NULL |
| `codigo_pmp` | VARCHAR(50) | não | — | UNIQUE |
| `titulo_atividade` | VARCHAR(100) | não | — | |
| `descricao_atividade` | TEXT | sim | — | |
| `frequencia` | ENUM('Semanal', 'Quinzenal', 'Mensal', 'Semestral', 'Anual') | não | — | |
| `data_proxima_execucao` | DATE | não | — | |
| `status` | ENUM('Agendada', 'Em Execução', 'Concluída', 'Atrasada') | sim | 'Agendada' | |

Sem `criado_em`.

### 1.3 Chaves estrangeiras e efeito do DELETE (FATO)

| # | FK | ON DELETE | ON UPDATE |
|---|---|---|---|
| 1 | `usuarios.perfil_id` → `perfis` | RESTRICT | CASCADE |
| 2 | `reservatorios.setor_id` → `setores_planta` | RESTRICT | CASCADE |
| 3 | `leituras_telemetria.reservatorio_id` → `reservatorios` | CASCADE | padrão |
| 4 | `alarmes_sistema.reservatorio_id` → `reservatorios` | CASCADE | padrão |
| 5 | `alarmes_sistema.leitura_id` → `leituras_telemetria` | SET NULL | padrão |
| 6 | `solicitacoes_servico.reservatorio_id` → `reservatorios` | CASCADE | padrão |
| 7 | `solicitacoes_servico.solicitante_id` → `usuarios` | **CASCADE** | padrão |
| 8 | `solicitacoes_servico.tecnico_responsavel_id` → `usuarios` | SET NULL | padrão |
| 9 | `solicitacoes_servico.aprovador_id` → `usuarios` | SET NULL | padrão |
| 10 | `ordens_servico.solicitacao_id` → `solicitacoes_servico` | CASCADE | padrão |
| 11 | `ordens_servico.reservatorio_id` → `reservatorios` | CASCADE | padrão |
| 12 | `ordens_servico.tecnico_executor_id` → `usuarios` | RESTRICT | padrão |
| 13 | `plano_manutencao_preventiva.reservatorio_id` → `reservatorios` | CASCADE | padrão |
| 14 | `plano_manutencao_preventiva.tecnico_responsavel_id` → `usuarios` | SET NULL | padrão |

"padrão" = não declarado no script (no InnoDB equivale a `NO ACTION`/`RESTRICT`).

Efeitos derivados da leitura do script (nada foi executado):

- **DELETE de um reservatório** apaga as leituras, os alarmes, as SS, as OS (diretamente e via SS) e os PMPs dele. Todo o histórico vai junto.
- **DELETE de um usuário:** é bloqueado se ele for `tecnico_executor_id` de alguma OS. Se não for, **apaga as SS em que ele é solicitante e, em cascata, as OS dessas SS**, mesmo que executadas por outro técnico. Nas SS e PMPs em que ele é técnico ou aprovador, o campo vira NULL (P14).
- **DELETE de um perfil ou de um setor** é bloqueado enquanto houver usuários ou reservatórios ligados.
- **DELETE de uma leitura** mantém o alarme (`leitura_id` vira NULL).

### 1.4 Enums (FATO)

| Tabela.coluna | Valores | Default | Aceita NULL |
|---|---|---|---|
| `usuarios.turno` | 1º Turno, 2º Turno, 3º Turno, Administrativo | Administrativo | sim |
| `reservatorios.status_operacional` | Operando, Em Manutenção, Crítico, Parado | Operando | sim |
| `alarmes_sistema.classe_alarme` | AVISO, ERRO, Info, AlarmesBomba | — | não |
| `solicitacoes_servico.prioridade` | Baixa, Média, Alta, Crítica | Média | sim |
| `solicitacoes_servico.tipo_manutencao` | Corretiva, Preventiva, Preditiva | Corretiva | sim |
| `solicitacoes_servico.status` | Aberta, Em Análise, Aguardando Peças, Em Execução, Aguardando Validação, Concluída | Aberta | sim |
| `ordens_servico.tipo_manutencao` | Corretiva, Preventiva, Preditiva, Melhoria | — | não |
| `plano_manutencao_preventiva.frequencia` | Semanal, Quinzenal, Mensal, Semestral, Anual | — | não |
| `plano_manutencao_preventiva.status` | Agendada, Em Execução, Concluída, Atrasada | Agendada | sim |

`leituras_telemetria.estado` é INT (não ENUM). Os valores dele estão na seção 2.1.

---

## 2. Telemetria e trigger de alarmes

### 2.1 Contrato real de telemetria (FATO, colunas e comentários do script)

| Campo | Tipo no banco | Unidade (comentário) | Exemplo (comentário) |
|---|---|---|---|
| `nivel_percentual` | INT | % (0 a 100) | — |
| `corrente` | DECIMAL(6,2) | A (operação nominal em 220V) | 3.75 |
| `vibracao` | DECIMAL(6,2) | mm/s | 1.45 |
| `rotacao` | INT | RPM | 3480 |
| `temperatura` | DECIMAL(5,2) | °C | 52.5 |
| `estado` | INT | código (tabela abaixo) | — |
| `pressao` | DECIMAL(6,2) | bar | — |
| `vazao` | DECIMAL(10,2) | L | — |

Os exemplos do comentário **não são limites industriais**.

| `estado` | Significado (comentário) | Uso no trigger |
|---|---|---|
| 1 | Crítico | com nível ≤ 30%, o alarme de **nível baixo** vira `ERRO` |
| 3 | Encher | — |
| 5 | 50% | — |
| 7 | 70% | — |
| 9 | Crítico | com nível ≥ 90%, o alarme de **nível alto** vira `ERRO` |

**Atenção (FATO):** os estados 1 e 9 têm o **mesmo rótulo, "Crítico"**. Só o trigger mostra a diferença: 1 = crítico por **nível baixo**, 9 = crítico por **nível alto**. A API e o frontend não devem exibir os dois só como "Crítico".

**Retirado do contrato (FATO: não existe coluna no schema):** `tag` (`MOTOR-001`), `event_id`, `schema_version`, `timestamp` enviado pelo coletor, `state` (RUNNING/STOPPED/...), `temperature_c`, `vibration_mm_s`, `rpm`, `cycles`, `alarm_code`, `quality` e `source`.

**PROPOSTA:** o coletor identifica o reservatório por `reservatorio_id`. Usar `tag_ativo` é a alternativa (P17).

### 2.2 Trigger `trg_alerta_nivel_reservatorio` (FATO)

`AFTER INSERT ON leituras_telemetria FOR EACH ROW`. Para cada leitura inserida:

| Condição | `classe_alarme` | `mensagem_alarme` |
|---|---|---|
| `NEW.nivel_percentual <= 30` | `ERRO` se `NEW.estado = 1`, senão `AVISO` | `ALERTA DE NÍVEL BAIXO: Reservatório atingiu <n>% (Limite mínimo: 30%).` |
| `NEW.nivel_percentual >= 90` | `ERRO` se `NEW.estado = 9`, senão `AVISO` | `ALERTA DE NÍVEL ALTO: Reservatório atingiu <n>% (Limite máximo: 90%).` |

Nos dois casos ele grava `reservatorio_id = NEW.reservatorio_id`, `leitura_id = NEW.id_leitura`, `nivel_registrado = NEW.nivel_percentual` e `estado_operacao = NEW.estado`. `reconhecido` e `criado_em` ficam com o default.

Consequências, por leitura do código (o trigger **não foi executado**):

- Os limites **30 e 90 são fixos** no trigger. As colunas `reservatorios.nivel_alerta_minimo_pct` e `nivel_alerta_maximo_pct` **não são usadas** (P18).
- **Um alarme por leitura** dentro da faixa, sem deduplicação. Um reservatório parado em 25% gera um alarme a cada leitura.
- Sem chave de idempotência, **reenviar a mesma leitura grava outra linha e outro alarme** (P17).
- O trigger roda na mesma transação do INSERT: se a ingestão fizer rollback, o alarme também é desfeito.
- O trigger **não altera** `reservatorios.status_operacional`.
- O trigger só gera `AVISO` e `ERRO`. Nada gera `Info` nem `AlarmesBomba` (P18).

**Regra para a API (FATO, decisão do grupo):** a ingestão de telemetria **só insere em `leituras_telemetria`**. Ela **não cria alarmes de nível** em `alarmes_sistema`, porque o banco já cria. O módulo de alarmes da API só **consulta** e **reconhece** alarmes.

**PROPOSTA (teste):** um teste de integração da ingestão deve confirmar que uma leitura com nível ≤ 30 gera **exatamente um** alarme. Ele precisa de MySQL real, porque o trigger é MySQL.

---

## 3. Mapa tabela → módulo da API (PROPOSTA)

| Tabela | Módulo proposto | Recursos no OpenAPI | Operações | Dono proposto |
|---|---|---|---|---|
| — | `health` | `GET /health` | leitura | Tomelin (**implementado na S1-B**) |
| `usuarios`, `perfis` | `auth` | `POST /auth/login` | login | Tomelin (**implementado na S1-B**) |
| `perfis` | `usuarios` | `GET /perfis` | listar | Tomelin |
| `usuarios` | `usuarios` | `/usuarios`, `/usuarios/{id}` | listar, criar, buscar, atualizar (inativar via `ativo`) | Tomelin |
| `setores_planta` | `ativos` | `/setores`, `/setores/{id}` | listar, criar, buscar, atualizar | Tomelin |
| `reservatorios` | `ativos` | `/reservatorios`, `/reservatorios/{id}` | listar, criar, buscar, atualizar | Tomelin |
| `leituras_telemetria` | `telemetria` | `POST /telemetria/lote`, `GET /telemetria` | ingestão em lote, consulta | **Egon** |
| `alarmes_sistema` | `alarmes` | `GET /alarmes`, `GET /alarmes/{id}`, `POST /alarmes/{id}/reconhecer` | consulta, reconhecimento (**criação só pelo trigger**) | **Egon** |
| `solicitacoes_servico` | `manutencao` | `/solicitacoes-servico`, `/solicitacoes-servico/{id}` | listar, criar, buscar, atualizar (status/validação) | Tomelin |
| `ordens_servico` | `manutencao` | `/ordens-servico`, `/ordens-servico/{id}` | listar, criar, buscar, atualizar | Tomelin |
| `almoxarifado_pecas` | `almoxarifado` | `/pecas`, `/pecas/{id}` | listar, criar, buscar, atualizar | Tomelin |
| `plano_manutencao_preventiva` | `preventiva` | `/planos-preventivos`, `/planos-preventivos/{id}` | listar, criar, buscar, atualizar | Tomelin |

Nenhuma operação faz DELETE (P6, P14). Nenhuma operação envia comando a equipamento.

---

## 4. Mapa RF → módulo da API

**FATO (PDF):** os RFs, títulos e atores abaixo vêm do `Requisitos Funcionais.pdf`. As colunas "Tabelas no MySQL" e "Lacuna" são FATO do schema. "Módulo / endpoints" e "Dono" são **PROPOSTA**.

| RF (PDF) | Título | Atores (PDF) | Tabelas no MySQL | Módulo / endpoints propostos | Dono sugerido | Lacuna vista (FATO) |
|---|---|---|---|---|---|---|
| RF01 | Gestão de Ativos | Gerente, Coordenador | `reservatorios`, `setores_planta` | `ativos` → `/reservatorios`, `/setores` | Tomelin | o "histórico de manutenção" sai das SS/OS por `reservatorio_id`; não há coluna de inativação (só `status_operacional`) |
| RF02 | Controle de OS | Supervisor, Técnico | `solicitacoes_servico`, `ordens_servico` | `manutencao` → `/solicitacoes-servico`, `/ordens-servico` | Tomelin | a OS não tem status; o fluxo está na SS (P9) |
| RF03 | Status de Técnicos e Mão de Obra | Coordenador, Supervisor | `usuarios` (perfil Técnico, `turno`) | consulta em `/usuarios` (filtros `perfil_id`, `turno`) | Tomelin | não há status de disponibilidade do técnico |
| RF04 | Controle de Peças e Estoque | Gerente, Técnico | `almoxarifado_pecas` | `almoxarifado` → `/pecas` | Tomelin (**antes: Egon**) | sem movimentação; `ordens_servico.pecas_utilizadas` é texto livre e não dá baixa no estoque |
| RF05 | Cronograma de Preventiva | Coordenador, Gerente | `plano_manutencao_preventiva` | `preventiva` → `/planos-preventivos` | Tomelin | não há geração automática; a telemetria não tem contador de uso |
| RF06 | Cadastrar usuário | Gerente | `usuarios`, `perfis` | `usuarios` → `POST /usuarios` | Tomelin | — |
| RF07 | Deletar usuário | Gerente | `usuarios` | `usuarios` → `PATCH /usuarios/{id}` com `ativo: false` | Tomelin | um DELETE físico apaga SS e OS em cascata (P14) |
| RF08 | Listar usuários | Gerente | `usuarios` | `usuarios` → `GET /usuarios` | Tomelin | o filtro por status agora usa a coluna `ativo` |
| RF09 | Atualizar usuário | Gerente | `usuarios` | `usuarios` → `PATCH /usuarios/{id}` | Tomelin | — |
| RF10 | Solicitação de Compras | Técnico, Supervisor, Coordenador | **nenhuma** | fora do contrato | a definir | não há tabela no schema do grupo (P10) |
| RF11 | Registro de Avaria/Quebra | Técnico, Supervisor | **nenhuma** | fora do contrato | a definir | não há tabela no schema do grupo (P10) |
| RF12 | Gestão de Turmas | Coordenador, Gerente | **nenhuma** | fora do contrato | a definir | `usuarios` não tem turma; `turno` é outro conceito (P10) |
| RF13 | Validação Técnica e Encerramento de OS | Supervisor, Coordenador | `solicitacoes_servico.aprovador_id`, status "Aguardando Validação"/"Concluída" | `manutencao` → `PATCH /solicitacoes-servico/{id}` | Tomelin | a validação fica na SS, não na OS (P9) |
| — | Autenticação / RBAC | — | `usuarios`, `perfis` | `auth` → `POST /auth/login` (**implementado na S1-B**) | Tomelin | não há RF dedicado no PDF |
| — | Telemetria | — | `leituras_telemetria` | `telemetria` → `POST /telemetria/lote`, `GET /telemetria` | **Egon** | nenhum RF do PDF cobre telemetria (P7) |
| — | Alarmes | — | `alarmes_sistema` + trigger | `alarmes` → `GET /alarmes`, `POST /alarmes/{id}/reconhecer` | **Egon** | nenhum RF do PDF cobre alarmes (P7) |
| — | BI / relatórios | — | nenhuma view no schema | fora deste contrato (consultas futuras) | Tomelin (a confirmar) | — |
| — | Saúde | — | — | `GET /health` (**implementado na S1-B**) | Tomelin | — |

**PONTO EM ABERTO (numeração):** o PDF tem **RF01–RF13**, mas o Notion (MDS) também cita uma lista **RF01–RF09**. Não verifiquei o Notion nesta tarefa. No PDF, RF06–RF09 são o CRUD de usuário. Se a lista RF01–RF09 do Notion tiver outro conteúdo, este mapa precisa de uma coluna de correspondência. **Nada foi apagado ou renumerado.** Até a equipe decidir, este documento usa a numeração do PDF.

**PONTO EM ABERTO (RNs):** o PDF referencia RN-001 a RN-018, mas nenhuma RN aparece nos arquivos lidos. Elas precisam ser localizadas (Notion?) antes de fechar as validações da API.

---

## 5. Divisão Tomelin / Egon (PROPOSTA revisada, a confirmar com o Egon)

| Área | Tomelin (T04) | Egon (T05) |
|---|---|---|
| Endpoints | `GET /health` e `POST /auth/login` (feitos na S1-B), `/perfis`, `/usuarios`, `/setores`, `/reservatorios`, `/solicitacoes-servico`, `/ordens-servico`, `/pecas`, `/planos-preventivos`; consultas/relatórios futuros | `POST /telemetria/lote`, `GET /telemetria`, `GET /alarmes`, `GET /alarmes/{id}`, `POST /alarmes/{id}/reconhecer` |
| Persistência | models e migrations de `perfis` e `usuarios` (migration `0001` feita na S1-B), `setores_planta`, `reservatorios`, `solicitacoes_servico`, `ordens_servico`, `almoxarifado_pecas`, `plano_manutencao_preventiva` | models e migrations de `leituras_telemetria` e `alarmes_sistema`, **incluindo o trigger** `trg_alerta_nivel_reservatorio` |
| Infra comum | autenticação (JWT), RBAC, formato de erro, paginação, `/health` | coletor Python (simulação → API), autenticação do coletor, contrato de telemetria |

O que mudou em relação à versão anterior: **almoxarifado passou do Egon para o Tomelin**; `events` foi substituído por `alarmes` (tabela `alarmes_sistema`); `reports/summary`, compras e quebras saíram do contrato (não há tabela).

Interfaces que os dois precisam combinar:

1. **Reservatório ↔ telemetria:** a leitura chega com `reservatorio_id` (PROPOSTA). Um reservatório inexistente faz o item ser rejeitado e aparecer em `rejeitados`. A alternativa é enviar `tag_ativo` (P17).
2. **Alarmes:** os alarmes de nível são criados **só pelo trigger**. Se a API um dia criar `AlarmesBomba` (por corrente ou vibração), isso é uma regra nova e não pode repetir o que o trigger já faz (P18).
3. **Autenticação do coletor:** conta de serviço com JWT ou token próprio (`X-Ingest-Token`). As duas opções aparecem no YAML.
4. **Formato comum:** paginação (`page`, `page_size`, envelope `items/total`), erro (`detail`), datas ISO 8601 e nomes de campo iguais às colunas (P19).
5. **Migrações:** uma única cadeia Alembic. A `0001` (perfis e usuários) já existe na S1-B.

---

## 6. Pontos em aberto

Os números P1–P12 foram mantidos da versão anterior, com o status atualizado. P13 em diante são novos.

| # | Status | Ponto | O que se sabe (FATO) | Proposta / próximo passo |
|---|---|---|---|---|
| P1 | **RESOLVIDO** | Banco | Decisão do grupo: MySQL no Aiven, schema em `docs/schema-mysql.sql`. | O RNF que cita NoSQL não foi verificado; não há uso de NoSQL no plano atual. |
| P2 | **OBSOLETO** | Herança + ORM | Era problema do PostgreSQL do sa-thaf. O schema MySQL não tem herança nem soft delete. | — |
| P3 | ATUALIZADO | **Nomes dos perfis** | Não há `CHECK` nem carga em `perfis`. A S1-B compara o nome exato com `Gerente`, `Coordenador`, `Supervisor` e `Técnico` (maiúsculas e acento contam). | Confirmar os registros reais de `perfis` no Aiven. Incluir a carga dos 4 perfis numa migration ou num seed. |
| P4 | ATUALIZADO | **Senhas legadas que não são bcrypt** | A S1-B só aceita hash bcrypt. Um hash em outro formato (ex. SHA-256 do sa-thaf) gera `ValueError`, tratado como senha errada (401). Senhas acima de 72 bytes também falham. Não se sabe se há usuários no Aiven nem em que formato estão as senhas. | Conferir o formato de `senha_hash` no Aiven. Se houver hashes legados: redefinir as senhas com bcrypt, ou migrar no login se o formato for conhecido. |
| P5 | ATUALIZADO | O que reaproveitar do sa-thaf | O schema e os enums do sa-thaf **não** valem mais (Anexo A). | Reaproveitar só as regras de validação que ainda se aplicam (ex. e-mail, `hora_fim > hora_inicio`, nome ≥ 3) e as lições (erros viram exceções/HTTP, paginação). |
| P6 | ATUALIZADO | DELETE vs inativação | `usuarios.ativo` existe. As outras tabelas não têm coluna de inativação. | PROPOSTA: usuário é inativado com `PATCH /usuarios/{id}` e `ativo: false`, nunca apagado (P14). O contrato continua sem DELETE. |
| P7 | MANTIDO | Telemetria e alarmes sem RF | Nenhum RF do PDF cita telemetria, alarmes, OPC UA ou BI. | Confirmar no Notion qual RF/RNF cobre o fluxo CLP simulado → coletor → API. |
| P8 | MANTIDO | Numeração RF01–RF13 vs RF01–RF09, e RNs | Ver seção 4. | Confirmar a lista oficial e localizar RN-001 a RN-018. |
| P9 | MANTIDO | OS sem status / validação na SS | No MySQL também: `ordens_servico` não tem status; a SS tem `status` (com "Aguardando Validação") e `aprovador_id`. | Definir as transições permitidas de `status` da SS e qual perfil pode fazer cada uma. |
| P10 | ATUALIZADO | Lacunas de RF sem tabela | RF10 (compras), RF11 (quebras) e RF12 (turmas) não têm tabela. RF03 não tem status de técnico. RF04 não tem movimentação. | Levar ao grupo: incluir tabelas no script ou tirar esses RFs do escopo. |
| P11 | ATUALIZADO | Dados simulados | Não há coluna de origem no schema. Todos os dados do projeto são simulados. | O contrato não tem mais `source`. O aviso "dados SIMULADOS" vale para a API inteira e precisa aparecer no frontend e no BI. |
| P12 | ATUALIZADO | Limites da telemetria | O YAML usa só a capacidade das colunas (DECIMAL), a faixa do comentário (`nivel_percentual` 0–100) e os códigos de `estado` (1, 3, 5, 7, 9). **Não são limites industriais.** A unidade de `vazao` no script é "L" (litros? L/min?). | Definir com o Egon as faixas válidas e a unidade de `vazao`. |
| P13 | NOVO | **Matriz perfil × endpoint** | Ainda não existe. A S1-B só tem a rota de exemplo `/exemplo/restrito` (Gerente, Coordenador). A coluna "Atores" da seção 4 é o ponto de partida. | Montar a matriz antes de implementar as rotas. Até lá, os 403 do YAML ficam genéricos. |
| P14 | NOVO | **`ON DELETE CASCADE` em `solicitacoes_servico.solicitante_id`** | Apagar um usuário apaga as SS que ele abriu e, em cascata, as OS dessas SS (seção 1.3). O DELETE de um reservatório também apaga todo o histórico dele. | A API nunca apaga usuário nem reservatório (P6). Propor ao grupo trocar para `RESTRICT`. `SET NULL` exigiria tornar a coluna NULL. |
| P15 | NOVO | **`ativo` e `criado_em` aceitam NULL** | Em `usuarios`, os dois têm DEFAULT mas não `NOT NULL`. O mesmo vale para `turno`, `status_operacional`, `prioridade`, `tipo_manutencao`, os `status`, `reconhecido` e os TIMESTAMP. A S1-B trata `ativo` NULL como inativo. | A API sempre grava valores explícitos e expõe NULL como o default documentado (ex. `reconhecido` NULL → `false`). Propor `NOT NULL` ao grupo. |
| P16 | NOVO | **Versão do MySQL, charset e collation** | O script não define `ENGINE`, `CHARSET` nem `COLLATE`. Os ENUMs têm acentos e "º" (`Média`, `Crítico`, `1º Turno`). Uma collation `*_ci` faz o UNIQUE de e-mail não diferenciar maiúsculas. O `DELIMITER` não funciona via driver. | No Aiven, conferir `SELECT VERSION(), @@character_set_database, @@collation_database, @@time_zone` (esperado: 8.x e `utf8mb4`). Conferir também a permissão para criar trigger com binlog ativo. Na migration, enviar `CREATE TRIGGER` sem `DELIMITER`. |
| P17 | NOVO | Idempotência e hora da telemetria | Não há chave de evento. Reenviar uma leitura duplica a leitura e o alarme. `registrado_em` é a hora do INSERT, não a da medição. Não há índice em `(reservatorio_id, registrado_em)`. | Decidir com o Egon: o coletor não reenvia em caso de dúvida, ou o grupo inclui uma coluna de chave/hora de medição. Avaliar o índice para consultas por período. |
| P18 | NOVO | Comportamento do trigger | Limites 30/90 fixos (ignora as colunas do reservatório); um alarme por leitura sem deduplicação; nada gera `Info`/`AlarmesBomba`; o reconhecimento não guarda autor nem data. | Levar ao grupo. Na API, nada muda: ela não cria alarmes de nível. |
| P19 | NOVO | Convenção de nomes no JSON | O login da S1-B usa inglês (`login`, `password`, `name`, `registration`, `profile_id`). O resto do contrato usa os nomes das colunas em português. | Decidir antes de implementar `/usuarios`. PROPOSTA: manter o login como está (já implementado) e usar as colunas no resto. |
| P20 | NOVO | `reservatorio_id` repetido na OS | `ordens_servico.reservatorio_id` e `solicitacoes_servico.reservatorio_id` podem divergir; o banco não garante que sejam iguais. | PROPOSTA: a API copia o `reservatorio_id` da SS ao criar a OS; o campo não vem no corpo. |

---

## 7. Evidências (como este inventário foi feito)

- **Nesta revisão:** lido `docs/schema-mysql.sql` inteiro, incluindo o trigger. Lidos na branch `feature/T04-S1-B-auth-base`, só com `git show` (sem checkout nem alteração): `app/routers/auth.py`, `app/schemas.py`, `app/models.py`, `app/security.py`, `app/deps.py`, `app/config.py` e `app/routers/exemplo.py`.
- **Versão anterior:** lidos em `../sa-thaf`: `README.md`, `thaf/requirements.txt`, `thaf/.env.example` (só os nomes das variáveis), `thaf/database/script_bd.sql`, `thaf/database/conexao.py`, `thaf/main.py`, `thaf/menu_principal.py`, `thaf/models/*`, `thaf/repositories/*`, `thaf/soft_delete/*`, `thaf/utils/*`, `thaf/menus/*` e `Requisitos Funcionais.pdf` (via `pdftotext`). O sa-thaf não foi relido nesta revisão.
- **Não lidos:** `.env` (proibido) e as páginas do Notion. Os PDFs de diagrama de sequência não têm texto extraível.
- Nada foi alterado em `../sa-thaf` nem na branch da S1-B. Nenhum pacote foi instalado. Nenhum código foi executado contra o banco; o trigger foi analisado só pela leitura.

---

## Anexo A — sa-thaf (referência legada, PostgreSQL)

> **Este anexo descreve o `sa-thaf`, não o banco do projeto.** O conteúdo é o da versão anterior deste documento, mantido como referência. Onde ele cita P1–P12, veja o status atualizado na seção 6.

Resumo do sa-thaf (FATO):

- O `sa-thaf` é uma aplicação de **terminal** (menus com `input()`/`print()`). **Não existe nenhum endpoint HTTP, API, autenticação ou login.** Por isso, "endpoints existentes" aqui são as **operações dos menus e repositories**.
- O banco é **PostgreSQL**, acessado com `psycopg` 3.3.4 via variáveis `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` e `DB_SSLMODE` (`thaf/.env.example`, `thaf/database/conexao.py`). O `sslmode` padrão é `require`, com comentário "Aiven exige conexão criptografada". O `.env` real **não foi lido**.
- O schema tem **13 tabelas**, **10 enums**, **10 views** `vw_todos_*` e **15 triggers** (`thaf/database/script_bd.sql`).
- **Não existe** nada de telemetria, eventos, OPC UA, status de técnicos ou movimentação de estoque (entradas/saídas) no código.
- O PDF `Requisitos Funcionais.pdf` lista **RF01 a RF13**. Os dois PDFs "Exemplo de diagrama de sequência web" só têm imagem, sem texto extraível, e não foram analisados.

### A.1 Tabelas e entidades (`thaf/database/script_bd.sql`)

#### A.1.1 Padrões de soft delete (FATO)

| Padrão | Tabelas | Como funciona |
|---|---|---|
| **In-place** | `perfis`, `turmas`, `setores` | Coluna `deleted_at` (NULL = ativo). Trigger `BEFORE DELETE` → `fn_soft_delete_inline('<pk>')` faz `UPDATE ... SET deleted_at = now()` e cancela o DELETE (`RETURN NULL`). Índice único **parcial** `WHERE deleted_at IS NULL` no nome/código. |
| **Herança** | `usuarios`, `logs_auditoria`, `maquinas`, `itens_almoxarifado`, `alertas_estoque`, `registros_quebra`, `solicitacoes_servico`, `ordens_servico`, `solicitacoes_compras`, `calendario_preventivo` | `<tabela>_deletados INHERITS (<tabela>)` + `deleted_at NOT NULL DEFAULT NOW()`. Trigger `BEFORE DELETE` → `fn_mover_para_historico()` copia `(OLD).*, now()` para `_deletados` e deixa o DELETE terminar. Índices BRIN em `deleted_at`. |

Consequências importantes (FATO, documentadas no próprio script):

- `SELECT * FROM tabela` **também retorna as linhas excluídas** (herdadas da filha). Para ver só os ativos é obrigatório usar `FROM ONLY tabela`. Todos os repositories de tabelas com herança usam `FROM ONLY` / `UPDATE ONLY` / `DELETE FROM ONLY`.
- PK, UNIQUE e FK **não** são herdadas pela `_deletados`.
- O DELETE em cascata nas FKs (`ON DELETE CASCADE`) dispara o trigger de cada filho, e cada linha filha vai para o seu próprio histórico.
- Views `vw_todos_<tabela>` (10, uma por tabela com herança) = `SELECT *, NULL AS deleted_at FROM ONLY tabela UNION ALL SELECT * FROM tabela_deletados`, usadas para auditoria.
- A restauração (módulos `soft_delete/`) faz `INSERT ... OVERRIDING SYSTEM VALUE SELECT ... FROM <tabela>_deletados` + `DELETE` do histórico na mesma transação, preservando o id original. Nas tabelas in-place, é `UPDATE ... SET deleted_at = NULL`.

Outros triggers (FATO):

- `trg_touch_maquinas` (`BEFORE UPDATE ON maquinas`) → `ultima_manutencao := now()` em **qualquer** UPDATE da máquina, inclusive uma simples troca de nome ou status. **PONTO EM ABERTO:** a semântica de "última manutenção" fica incorreta.
- `trg_touch_solicitacoes_servico` → `atualizado_em := now()` em todo UPDATE.

#### A.1.2 Enums (FATO)

| Enum | Valores |
|---|---|
| `status_maquina_enum` | Operando, Manutenção, Parado, Crítico |
| `status_alerta_enum` | Pendente, Resolvido |
| `prioridade_ss_enum` | Baixa, Média, Alta |
| `tipo_manutencao_ss_enum` | Corretiva, Preventiva, Preditiva |
| `status_ss_enum` | Aberta, Em Análise, Aguardando Peças, Execução, Validação, Concluída |
| `tipo_manutencao_os_enum` | Corretiva, Preventiva, Preditiva, Melhoria |
| `criticidade_os_enum` | Baixa, Média, Alta, Crítica |
| `status_compra_enum` | Não Visualizado, Em Análise, Pedido em Andamento, Entregue |
| `frequencia_cal_enum` | Diária, Semanal, Quinzenal, Mensal, Semestral, Anual |
| `status_cal_enum` | Agendada, Em Execução, Concluída, Atrasada, Cancelada |

#### A.1.3 Tabelas (FATO)

PK de todas: `INTEGER GENERATED ALWAYS AS IDENTITY`.

| Tabela (módulo no script) | Colunas principais | Chaves, restrições e índices |
|---|---|---|
| `perfis` (Autenticação/RBAC) | `id_perfil`, `nome_perfil` VARCHAR(50), `descricao_perfil`, `deleted_at` | `CHECK LOWER(nome_perfil) IN ('coordenador','gestor','professor','aluno')`; único parcial em `nome_perfil` |
| `turmas` (Autenticação/RBAC) | `id_turma`, `codigo_turma` VARCHAR(20), `periodo_turma` VARCHAR(20), `deleted_at` | único parcial em `codigo_turma` |
| `usuarios` (Autenticação/RBAC) | `id_usuario`, `perfil_id`, `turma_id`, `nome_usuario` VARCHAR(100), `email_usuario` VARCHAR(100), `senha_hash` VARCHAR(255), `criado_em` | FK `perfil_id → perfis` (RESTRICT); FK `turma_id → turmas` (SET NULL); `email_usuario UNIQUE` |
| `logs_auditoria` (Autenticação/RBAC) | `id`, `usuario_id`, `acao` TEXT, `endereco_ip` VARCHAR(45), `criado_em` | FK `usuario_id → usuarios` (CASCADE) |
| `setores` (Mapa da oficina) | `id_setor`, `nome_setor` VARCHAR(50), `descricao_setor`, `deleted_at` | único parcial em `nome_setor` |
| `maquinas` (Mapa da oficina) | `id_maquina`, `setor_id`, `tag_maquina` VARCHAR(20), `nome_maquina` VARCHAR(100), `status_vivo` (enum, padrão Operando), `ultima_manutencao` | FK `setor_id → setores` (RESTRICT); `tag_maquina UNIQUE` |
| `itens_almoxarifado` (Almoxarifado) | `id_ferramenta`, `nome_ferramenta` VARCHAR(100), `dimensao_ferramenta` VARCHAR(50), `quantidade_atual` (padrão 0), `estoque_minimo` (padrão 1), `unidade_medida` VARCHAR(10) (padrão 'UN'), `localizacao_gaveta` VARCHAR(50) | índice em `nome_ferramenta` |
| `alertas_estoque` (Almoxarifado) | `id_alerta`, `item_id`, `mensagem_alerta` VARCHAR(255), `status` (enum, padrão Pendente), `criado_em` | FK `item_id → itens_almoxarifado` (CASCADE) |
| `registros_quebra` (Almoxarifado) | `id_quebra`, `item_id`, `usuario_id`, `descricao_quebra` TEXT, `foto_url` VARCHAR(255), `criado_em` | FKs para itens e usuários (CASCADE) |
| `solicitacoes_servico` (OS) | `id_ss`, `maquina_id`, `solicitante_id`, `responsavel_id`, `professor_validador_id`, `descricao_problema`, `prioridade_ss`, `tipo_manutencao`, `status` (padrão Aberta), `criado_em`, `atualizado_em` | FK máquina e solicitante (CASCADE); responsável e validador (SET NULL) |
| `ordens_servico` (OS) | `id_os`, `solicitacao_id`, `maquina_id`, `turma_id`, `tipo_manutencao`, `criticidade_os`, `descricao_execucao`, `pecas_usadas` TEXT, `data_execucao` DATE, `hora_inicio` TIME, `hora_fim` TIME, `quantidade_pessoas` (padrão 1), `criado_em` | FK solicitação e máquina (CASCADE); turma (SET NULL). **Não tem coluna de status.** |
| `solicitacoes_compras` (Compras) | `id_solicitacao`, `solicitante_id`, `professor_responsavel_id`, `turma_id`, `maquina_id`, `status` (padrão Não Visualizado), `especificacao_tecnica`, `quantidade_solicitacao`, `sap_solicitacao`, `justificativa_solicitacao`, `patrimonio`, `equipamento`, `conjunto_mecanico`, `arquivos` VARCHAR(255), `criado_em` | solicitante (CASCADE); professor (RESTRICT); turma e máquina (SET NULL) |
| `calendario_preventivo` (Preventiva) | `id_calendario`, `maquina_id`, `turma_id`, `responsavel_id`, `titulo_calendario` VARCHAR(100), `descricao_calendario`, `frequencia_calendario`, `data_proxima_execucao` DATE, `status` (padrão Agendada), `criado_em` | máquina (CASCADE); turma e responsável (SET NULL) |

**Observação (FATO):** o cabeçalho do script diz "REFATORAÇÃO PARA POSTGRESQL" e os comentários citam "ENUM inline do MySQL" e "ON UPDATE CURRENT_TIMESTAMP do MySQL original". Ou seja, existiu uma versão MySQL anterior (ver ponto em aberto P1).

### A.2 Operações existentes por entidade (menus, repositories e soft_delete)

#### A.2.1 Padrões transversais (FATO)

- Cada entidade tem: `models/<x>.py` (classe simples + tuplas de valores válidos), `repositories/<x>_repository.py` (SQL), `soft_delete/<x>_soft_delete.py` (listar/buscar/restaurar excluídos), `utils/<x>_validacoes.py` e `menus/<x>_menu.py`.
- Cada repository abre a **sua própria conexão** (`Conexao()` no `__init__`).
- Os repositories **capturam `Exception` e fazem `print()`** da mensagem (com `rollback()` nas escritas). Eles não propagam erros: nas leituras com falha devolvem `None` ou `[]`. Para uma API isso precisa virar exceções e códigos HTTP (PROPOSTA).
- **Nenhum `listar()` tem paginação** (sem `LIMIT`/`OFFSET`).
- As datas são digitadas no formato `DD/MM/AAAA` e as horas em `HH:MM` (validações de OS e calendário).
- `utils/validacoes_gerais.py`: `validar_campo_obrigatorio`, `validar_tamanho_maximo`, `validar_inteiro_positivo`, `validar_opcao_valida`.

#### A.2.2 Tabela de operações (FATO)

Legenda: C = criar, R = buscar por id, L = listar, U = atualizar, D = excluir (soft), LX = listar excluídos, RX = restaurar, PX = remover do histórico (definitivo).

| Entidade | Operações no menu | Métodos extras no repository | Colunas alteráveis no UPDATE | Ordenação do `listar()` |
|---|---|---|---|---|
| Perfil | C R L U D LX RX | — | nome, descrição | `nome_perfil` |
| Turma | C R L U D LX RX | — | código, período | `codigo_turma` |
| Usuário | C R L U D LX RX | `buscar_por_email` (**não é usado por nenhum menu**) | perfil, turma, nome, email, senha_hash | `nome_usuario` |
| Log de auditoria | C, R, L, listar por usuário, D, histórico (`vw_todos_logs_auditoria`), LX, RX, PX ("expurgar") | — | **sem UPDATE** | `criado_em DESC` |
| Setor | C R L U D LX RX | — | nome, descrição | `nome_setor` |
| Máquina | C R L U D LX RX | — | setor, tag, nome, status_vivo | `tag_maquina` |
| Item de almoxarifado | C R L U D LX RX | `listar_abaixo_do_minimo` (**não é usado por menu**); o model tem `esta_abaixo_do_minimo()` | nome, dimensão, quantidade_atual, estoque_minimo, unidade, gaveta | `nome_ferramenta` |
| Alerta de estoque | C R L U D LX RX | `listar_por_item` (**não é usado por menu**) | mensagem, status | `criado_em DESC` |
| Registro de quebra | C R L U D LX RX | — | descrição, foto_url | `criado_em DESC` |
| Solicitação de serviço | C R L, listar por status, U D LX RX | `listar_por_status` | máquina, solicitante, responsável, validador, descrição, prioridade, tipo, status | `criado_em DESC` |
| Ordem de serviço | C R L, listar por máquina, U D LX RX | `listar_por_maquina` | turma, tipo, criticidade, descrição, peças, data, horas, nº pessoas (**não altera** `solicitacao_id` nem `maquina_id`) | `data_execucao DESC, id_os DESC` |
| Solicitação de compra | C R L U D LX RX PX | `listar_por_status` (não é usado por menu) | turma, máquina, status, especificação, quantidade, SAP, justificativa, patrimônio, equipamento, conjunto, arquivos (**não altera** solicitante nem professor) | `criado_em DESC` |
| Calendário preventivo | C R L U D LX RX | — | máquina, turma, responsável, título, descrição, frequência, próxima data, status | `data_proxima_execucao` |

#### A.2.3 Regras de validação por entidade (FATO, `utils/*_validacoes.py` e menus)

| Entidade | Regras |
|---|---|
| Perfil | nome obrigatório, normalizado para minúsculas e ∈ {coordenador, gestor, professor, aluno} |
| Turma | código obrigatório, ≤ 20 caracteres; período ∈ {primeiro turno, segundo turno}, salvo em Title Case |
| Usuário | nome obrigatório, ≥ 3 caracteres; email obrigatório, minúsculo, regex `^[^@\s]+@[^@\s]+\.[^@\s]+$`; senha ≥ 6 caracteres; o menu confere se o perfil existe (`perfil_repository.buscar_por_id`) |
| Senha | **FATO:** `menus/usuario_menu.py` (`_hash_senha`) usa **SHA-256 sem salt**. O próprio comentário diz "Em produção, prefira bcrypt/argon2". `bcrypt==4.2.0` está no `requirements.txt` mas **não é importado em nenhum lugar**. |
| Log de auditoria | ação obrigatória, ≤ 255; `usuario_id` inteiro > 0; IP opcional, ≤ 45, validado com `ipaddress.ip_address`. **Os logs só são criados manualmente pelo menu.** Nenhum outro módulo grava auditoria. |
| Setor | nome obrigatório, ≤ 50 |
| Máquina | tag obrigatória, normalizada em MAIÚSCULAS, ≤ 20; status ∈ enum (via `capitalize()`); `setor_id` inteiro > 0 |
| Item de almoxarifado | nome obrigatório, ≤ 100; dimensão opcional, ≤ 50; quantidade e estoque mínimo inteiros ≥ 0; unidade ∈ {UN, PC, KG, L, M, CX}; gaveta opcional, ≤ 50 |
| Alerta de estoque | `item_id` > 0; mensagem obrigatória, ≤ 255; status ∈ {Pendente, Resolvido}. **Os alertas são criados manualmente.** Não há geração automática quando a quantidade fica abaixo do mínimo (nenhum trigger ou código faz isso). |
| Registro de quebra | `item_id` e `usuario_id` > 0; descrição obrigatória; `foto_url` **opcional** |
| Solicitação de serviço | descrição obrigatória; prioridade, tipo e status validados sem diferenciar maiúsculas, com valor padrão se vazio; ids de referência inteiros |
| Ordem de serviço | tipo ∈ {corretiva, preventiva, preditiva, melhoria} e criticidade ∈ {baixa, média, alta, crítica}, salvos com `capitalize()`; data `DD/MM/AAAA`; horas `HH:MM`; `hora_fim > hora_inicio`; nº de pessoas ≥ 1 |
| Solicitação de compra | status ∈ enum; especificação e justificativa obrigatórias; quantidade inteira > 0; SAP ≤ 50, patrimônio ≤ 50, equipamento ≤ 100, conjunto ≤ 100, arquivos ≤ 255 |
| Calendário preventivo | título obrigatório; frequência e status ∈ enums; data `DD/MM/AAAA`; ids de referência inteiros |

#### A.2.4 Defeitos encontrados na leitura

Análise estática. Nada foi executado.

- **Restaurar log de auditoria** (`soft_delete/log_auditoria_soft_delete.py`, `restaurar`): faz `INSERT INTO logs_auditoria (id, ...) VALUES (...)` **sem `OVERRIDING SYSTEM VALUE`**, e a coluna `id` é `GENERATED ALWAYS`. No PostgreSQL esse INSERT deve falhar. Os outros módulos usam `OVERRIDING SYSTEM VALUE`. Fica registrado só como informação; **não foi alterado** (o sa-thaf está fora do escopo).
- **Senha com SHA-256 sem salt** (ver A.2.3). Isso impacta diretamente o `POST /auth/login` (ver P4).
