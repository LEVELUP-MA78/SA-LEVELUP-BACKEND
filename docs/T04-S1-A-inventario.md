# T04-S1-A — Inventário de endpoints e contratos existentes

| Campo | Valor |
|---|---|
| Tarefa | T04-S1-A (backend, Tomelin) |
| Aceite | OpenAPI inicial, módulos por RF e divisão com o Egon (T05) definidos |
| Fonte analisada | `../sa-thaf` (repositório `SA-THAF/sa-thaf`, último commit `2b5a113`, 2026-11-30) |
| Contrato proposto | [`openapi-inicial.yaml`](openapi-inicial.yaml) |
| Dados | **Todos os dados do projeto são SIMULADOS.** Nada aqui é medição real de equipamento. |

## Legenda

- **FATO**: visto no código ou no PDF, com o arquivo indicado.
- **PROPOSTA**: sugestão deste documento. Ainda não foi validada pela equipe.
- **PONTO EM ABERTO**: precisa de decisão ou confirmação antes de implementar.

## 0. Resumo

- **FATO:** o `sa-thaf` é uma aplicação de **terminal** (menus com `input()`/`print()`). **Não existe nenhum endpoint HTTP, API, autenticação ou login.** Por isso, "endpoints existentes" aqui são as **operações dos menus e repositories**. Elas servem de base para o contrato HTTP proposto.
- **FATO:** o banco é **PostgreSQL**, acessado com `psycopg` 3.3.4 via variáveis `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` e `DB_SSLMODE` (`thaf/.env.example`, `thaf/database/conexao.py`). O `sslmode` padrão é `require`, com comentário "Aiven exige conexão criptografada". O `.env` real **não foi lido**.
- **FATO:** o schema tem **13 tabelas**, **10 enums**, **10 views** `vw_todos_*` e **15 triggers** (`thaf/database/script_bd.sql`).
- **FATO:** **não existe** nada de telemetria, eventos, OPC UA, status de técnicos ou movimentação de estoque (entradas/saídas) no código.
- **FATO:** o PDF `Requisitos Funcionais.pdf` lista **RF01 a RF13**. Os dois PDFs "Exemplo de diagrama de sequência web" só têm imagem, sem texto extraível, e não foram analisados.

---

## 1. Tabelas e entidades (`thaf/database/script_bd.sql`)

### 1.1 Padrões de soft delete (FATO)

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

### 1.2 Enums (FATO)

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

### 1.3 Tabelas (FATO)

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

---

## 2. Operações existentes por entidade (menus, repositories e soft_delete)

### 2.1 Padrões transversais (FATO)

- Cada entidade tem: `models/<x>.py` (classe simples + tuplas de valores válidos), `repositories/<x>_repository.py` (SQL), `soft_delete/<x>_soft_delete.py` (listar/buscar/restaurar excluídos), `utils/<x>_validacoes.py` e `menus/<x>_menu.py`.
- Cada repository abre a **sua própria conexão** (`Conexao()` no `__init__`).
- Os repositories **capturam `Exception` e fazem `print()`** da mensagem (com `rollback()` nas escritas). Eles não propagam erros: nas leituras com falha devolvem `None` ou `[]`. Para uma API isso precisa virar exceções e códigos HTTP (PROPOSTA).
- **Nenhum `listar()` tem paginação** (sem `LIMIT`/`OFFSET`).
- As datas são digitadas no formato `DD/MM/AAAA` e as horas em `HH:MM` (validações de OS e calendário).
- `utils/validacoes_gerais.py`: `validar_campo_obrigatorio`, `validar_tamanho_maximo`, `validar_inteiro_positivo`, `validar_opcao_valida`.

### 2.2 Tabela de operações (FATO)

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

### 2.3 Regras de validação por entidade (FATO, `utils/*_validacoes.py` e menus)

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

### 2.4 Defeitos encontrados na leitura

Análise estática. Nada foi executado.

- **Restaurar log de auditoria** (`soft_delete/log_auditoria_soft_delete.py`, `restaurar`): faz `INSERT INTO logs_auditoria (id, ...) VALUES (...)` **sem `OVERRIDING SYSTEM VALUE`**, e a coluna `id` é `GENERATED ALWAYS`. No PostgreSQL esse INSERT deve falhar. Os outros módulos usam `OVERRIDING SYSTEM VALUE`. Fica registrado só como informação; **não foi alterado** (o sa-thaf está fora do escopo).
- **Senha com SHA-256 sem salt** (ver 2.3). Isso impacta diretamente o `POST /auth/login` (ver P4).

---

## 3. Mapa RF → módulo da API

**FATO (PDF):** os RFs, títulos e atores abaixo vêm do `Requisitos Funcionais.pdf`. As colunas "Módulo", "Endpoints" e "Dono" são **PROPOSTA**.

| RF (PDF) | Título | Atores (PDF) | Tabelas existentes | Módulo / endpoints propostos | Dono sugerido | Lacuna vista (FATO) |
|---|---|---|---|---|---|---|
| RF01 | Gestão de Ativos | Gerente, Coordenador | `maquinas`, `setores` | `assets` → `/assets` (setores: `/sectors`, fora do OpenAPI inicial) | Tomelin | "histórico de manutenção e características técnicas": a máquina só tem tag, nome, setor e status |
| RF02 | Controle de OS | Supervisor, Técnico | `solicitacoes_servico`, `ordens_servico` | `work_orders` → `/work-orders` (SS: `/service-requests`, fora do inicial) | Tomelin | a OS não tem status nem encerramento; o fluxo de status está só na SS |
| RF03 | Status de Técnicos e Mão de Obra | Coordenador, Supervisor | **nenhuma** | `technicians` → `/technicians` (fora do inicial) | Tomelin | não há tabela nem conceito de "técnico" (ver P3) |
| RF04 | Controle de Peças e Estoque | Gerente, Técnico | `itens_almoxarifado`, `alertas_estoque` | `inventory` → `/inventory` | **Egon** | não há registro de entradas e saídas; o alerta de mínimo é manual |
| RF05 | Cronograma de Preventiva | Coordenador, Gerente | `calendario_preventivo` | `maintenance_plans` → `/maintenance-plans` | Tomelin | "automático... baseado em tempo ou uso": hoje é só manual; "uso" depende da telemetria (`cycles`) |
| RF06 | Cadastrar usuário | Gerente | `usuarios`, `perfis` | `users` → `POST /users` | Tomelin | — |
| RF07 | Deletar usuário | Gerente | `usuarios` (+ `_deletados`) | `users` → inativação (ver P6) | Tomelin | — |
| RF08 | Listar usuários | Gerente | `usuarios` | `users` → `GET /users` | Tomelin | "filtragem por status": `usuarios` não tem coluna de status (só ativo/excluído) |
| RF09 | Atualizar usuário | Gerente | `usuarios` | `users` → `PATCH /users/{id}` | Tomelin | — |
| RF10 | Solicitação de Compras | Técnico, Supervisor, Coordenador | `solicitacoes_compras` | `purchases` → `/purchase-requests` (fora do inicial) | **Egon** (materiais) | "aprovação": o enum de status não tem "Aprovada" ou "Reprovada" |
| RF11 | Registro de Avaria/Quebra | Técnico, Supervisor | `registros_quebra` | `inventory` → `/inventory/{id}/breakages` (fora do inicial) | **Egon** (materiais) | o PDF exige foto; no código `foto_url` é opcional |
| RF12 | Gestão de Turmas | Coordenador, Gerente | `turmas` | `classes` → `/classes` (fora do inicial) | a definir (sugestão: Tomelin, junto de usuários) | — |
| RF13 | Validação Técnica e Encerramento de OS | Supervisor, Coordenador | `solicitacoes_servico.professor_validador_id`, status "Validação"/"Concluída" | `work_orders` → `PATCH /work-orders/{id}` (fluxo de validação) | Tomelin | a validação fica na SS, não na OS |
| — | Autenticação / RBAC | — | `usuarios`, `perfis`, `logs_auditoria` | `auth` → `POST /auth/login` | Tomelin | não há login no sa-thaf; não há RF dedicado no PDF |
| — | Telemetria / eventos | — | **nenhuma** | `telemetry` → `POST /telemetry/batch`, `GET /telemetry`, `GET /events` | **Egon** | **nenhum RF do PDF cobre telemetria** (ver P7) |
| — | BI / relatórios | — | views `vw_todos_*` (auditoria) | `reports` → `GET /reports/summary` + views somente leitura para o Power BI | **Egon** | não existem views de BI; as `vw_todos_*` são de auditoria |
| — | Saúde | — | — | `GET /health` | Tomelin | — |

**PONTO EM ABERTO (numeração):** o PDF tem **RF01–RF13**, mas o Notion (MDS) também cita uma lista **RF01–RF09**. Não verifiquei o Notion nesta tarefa. No PDF, RF06–RF09 são o CRUD de usuário. Se a lista RF01–RF09 do Notion tiver outro conteúdo, este mapa precisa de uma coluna de correspondência. **Nada foi apagado ou renumerado.** Até a equipe decidir, este documento usa a numeração do PDF.

**PONTO EM ABERTO (RNs):** o PDF referencia RN-001 a RN-018, mas nenhuma RN aparece nos arquivos lidos. Elas precisam ser localizadas (Notion?) antes de fechar as validações da API.

---

## 4. Divisão sugerida com o Egon (PROPOSTA, para confirmar com ele)

| Área | Tomelin (T04) | Egon (T05) |
|---|---|---|
| Endpoints | `GET /health`, `POST /auth/login`, `/users`, `/assets`, `/work-orders`, `/maintenance-plans`; depois `/sectors`, `/service-requests`, `/classes`, `/technicians` | `POST /telemetry/batch`, `GET /telemetry`, `GET /events`, `/inventory`, `GET /reports/summary`; depois `/purchase-requests`, `/inventory/{id}/breakages`, alertas de estoque |
| Persistência | models/migrations de usuários, perfis, turmas, setores, máquinas, SS, OS, preventiva, auditoria | tabelas de telemetria e eventos, persistência da ingestão (idempotência por `event_id`), estoque, compras, quebras, views somente leitura para o Power BI |
| Infra comum | autenticação (JWT), RBAC, formato de erro, paginação, `/health` | coletor Python (OPC UA → API), contrato de telemetria, exportação WEGnology → Jupyter |
| Contratos compartilhados | `tag` da máquina (`maquinas.tag_maquina`) é a chave que liga telemetria a ativo; autenticação do coletor | idem |

Interfaces que os dois precisam combinar:

1. **`tag` ↔ ativo:** a telemetria chega por `tag` (ex.: `MOTOR-001`). Hoje `tag_maquina` é VARCHAR(20), UNIQUE e salva em MAIÚSCULAS. O que fazer com uma tag desconhecida? Rejeitar o item (422) ou aceitar e marcar? (PROPOSTA no YAML: rejeitar o item e informar em `rejected`.)
2. **`state` da telemetria ↔ `status_vivo` da máquina:** RUNNING/STOPPED/FAULT/MAINTENANCE/UNKNOWN versus Operando/Parado/Crítico/Manutenção. A ingestão deve atualizar `status_vivo`? Se sim, o trigger `trg_touch_maquinas` vai sobrescrever `ultima_manutencao` a cada leitura (ver 1.1).
3. **Autenticação do coletor:** conta de serviço com JWT ou token próprio (`X-Ingest-Token`). Os dois aparecem como opção no YAML.
4. **Formato comum:** paginação (`page`, `page_size`, envelope `items/total`), erro (`detail`), datas ISO 8601 em UTC.

---

## 5. Pontos em aberto

| # | Ponto | O que se sabe (FATO) | Proposta / próximo passo |
|---|---|---|---|
| P1 | **Banco: PostgreSQL vs MySQL vs NoSQL** | O código atual usa PostgreSQL (psycopg; comentário cita Aiven). O script foi **convertido de MySQL** (comentários). O Notion cita MySQL e um requisito não funcional cita NoSQL; esses dois **não foram verificados** nesta tarefa. | PROPOSTA: manter PostgreSQL para o relacional (o schema, os enums e o soft delete já existem). Telemetria: começar em tabela PostgreSQL. Só adotar NoSQL se o RNF for obrigatório. Decidir com a equipe/professor e atualizar o Notion. |
| P2 | **Herança + ORM** | O soft delete por herança exige `FROM ONLY`. Uma consulta comum (como a que o SQLAlchemy gera por padrão) **traria também os excluídos**. | Decidir entre: (a) manter a herança e forçar `ONLY` nas consultas do ORM; (b) migrar as 10 tabelas para `deleted_at` in-place (padrão já usado em perfis, turmas e setores). Triggers, `INHERITS` e enums **não** são gerados pelo autogenerate do Alembic; precisam de migração manual. |
| P3 | **Perfis de usuário** | Banco: coordenador, gestor, professor, aluno (CHECK). PDF (atores): Gerente, Coordenador, Supervisor, Técnico. Não há "técnico" nem "supervisor" no banco. | Definir a lista final e a correspondência (ex.: Gerente = gestor? Técnico = aluno? Supervisor = professor?). Montar a matriz perfil × endpoint para o RBAC. **Sem isso, os 403 do OpenAPI ficam genéricos.** |
| P4 | **Hash de senha** | SHA-256 sem salt (`usuario_menu._hash_senha`); bcrypt instalado mas sem uso. | PROPOSTA: bcrypt na API. Os hashes SHA-256 existentes, se houver usuários no banco Aiven, precisam de migração (rehash no próximo login ou reset). |
| P5 | **O que reaproveitar do sa-thaf** | Ver seções 1 e 2. | PROPOSTA: **reaproveitar** o schema e os enums (base da migração inicial), as regras de validação (viram validadores dos schemas da API) e a lógica de restauração. **Não reaproveitar** os menus de terminal, o `print` para erros, uma conexão por repository e o SHA-256. Corrigir o restaurar de logs (2.4) na nova base. |
| P6 | **DELETE vs inativação** | RF01 fala em "inativação" e RF07 em "remoção"; o banco faz soft delete via DELETE. | O OpenAPI inicial **não expõe DELETE** (só GET/POST/PATCH, como pedido). Decidir entre `DELETE` (soft) ou `PATCH {active:false}`, e se haverá endpoints de restauração. |
| P7 | **Telemetria sem RF** | Nenhum RF do PDF cita telemetria, OPC UA, eventos ou BI. | Confirmar no Notion qual RF/RNF cobre o fluxo CODESYS → OPC UA → coletor. FastAPI e OPC UA continuam **sugestões não verificadas**. |
| P8 | **Numeração RF01–RF13 vs RF01–RF09** e **RNs** | Ver seção 3. | Confirmar a lista oficial e localizar RN-001 a RN-018. |
| P9 | **OS sem status / validação na SS** | `ordens_servico` não tem status; a validação (RF13) está em `solicitacoes_servico`. | Decidir se `/work-orders` representa a OS, a SS ou as duas (ex.: `/service-requests` + `/work-orders`). O YAML trata `/work-orders` = `ordens_servico` e marca isso. |
| P10 | **Lacunas de RF sem tabela** | RF03 (técnicos), movimentação de estoque (RF04), aprovação de compra (RF10), foto obrigatória (RF11), status de usuário (RF08). | Planejar como tarefas de modelagem futuras. Fora do escopo desta tarefa. |
| P11 | **Dados simulados** | O contrato de telemetria tem `source: "SIMULATED"`. Não se sabe se os dados já existentes no banco Aiven são de teste. | PROPOSTA: na fase atual a API só aceita `source = SIMULATED`, e as views do Power BI e os relatórios expõem a origem. Nenhum valor pode ser apresentado como medição real. |
| P12 | **Limites do contrato de telemetria** | Os valores do exemplo (42,5 °C, 2,1 mm/s, 1450 rpm) **não são limites industriais**. | Os limites de validação (faixas, `maxItems` do lote, valores de `quality`) ficam a definir com o Egon. O YAML usa só limites técnicos mínimos (ex.: `rpm ≥ 0`). |

---

## 6. Evidências (como este inventário foi feito)

- Arquivos lidos em `../sa-thaf`: `README.md`, `thaf/requirements.txt`, `thaf/.env.example` (somente nomes de variáveis), `thaf/database/script_bd.sql`, `thaf/database/conexao.py`, `thaf/main.py`, `thaf/menu_principal.py`, `thaf/models/*`, `thaf/repositories/*`, `thaf/soft_delete/*`, `thaf/utils/*`, `thaf/menus/*` (lista de opções de todos os menus e trechos do de usuário; menus lidos por busca, não linha a linha), `Requisitos Funcionais.pdf` (via `pdftotext`).
- **Não lidos:** `.env` (proibido) e as páginas do Notion. Os PDFs de diagrama de sequência não têm texto extraível.
- Nada foi alterado em `../sa-thaf`. Nenhum pacote foi instalado. Nenhum código foi executado contra o banco.
