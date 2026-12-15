# T04-S3-A · Revisão de endpoints e segurança

| Campo | Valor |
|---|---|
| Tarefa | T04-S3-A (backend) |
| Aceite | Testes negativos, auditoria, mascaramento, documentação OpenAPI atualizada |
| Branch | `feature/T04-S3-A-seguranca-revisao` (a partir de `feature/T04-S2-B-os-preventiva`, `cfe7f9c`) |
| Testes | 224 antes → **934** depois (710 novos), todos passando |
| Próxima etapa | T04-S3-B parte da [lista de lacunas](#4-lacunas-entrada-da-s3-b) |

## 1. Escopo e dados simulados

- **Dados SIMULADOS.** Todos os testes rodam em **SQLite em memória**, criado e descartado a cada teste (`tests/conftest.py`). Nada foi executado contra o banco do Aiven: nenhuma conexão, nenhum `alembic upgrade`, nenhum DDL.
- **Schema intocado.** Nenhuma tabela, coluna ou trigger foi criada ou alterada. O que depende de schema está na seção 4 (b), com proposta em texto quando cabe.
- **Sem dependência nova.** Só os pacotes que o `requirements.txt` já declara (instalados num `.venv` local, fora do git).
- **Revisado:** as 34 rotas da API (inventário lido de `app.routes`), autenticação JWT, RBAC, validação de entrada, auditoria (RN-003), mascaramento, configuração e o contrato OpenAPI.
- **Fora do escopo:** telemetria, estoque, compras e BI (T05 / telemetria do Matheus), deploy (HTTPS, proxy, workers) e o `../sa-thaf`.

## 2. Endpoints, perfis e testes

Perfis: **G** Gerente, **C** Coordenador, **S** Supervisor, **T** Técnico. "Todos" = qualquer usuário autenticado e ativo. O perfil é lido do banco a cada requisição (não do token).

**Testes transversais, que valem para TODAS as linhas** (gerados a partir de `app.routes`; rota nova entra sozinha neles):

| Teste | Arquivo | O que prova |
|---|---|---|
| `test_toda_rota_protegida_exige_token_401` | `tests/test_seguranca_negativos.py` | sem token: 401 em toda rota fora de `/health`, `/auth/login` e da documentação |
| `test_matriz_rbac` (rota × 4 perfis = 128 casos) | `tests/test_seguranca_negativos.py` | perfil não autorizado: 403; autorizado: nunca 403 |
| `test_matriz_cobre_exatamente_as_rotas_protegidas` | `tests/test_seguranca_negativos.py` | rota nova sem perfil decidido quebra o teste |
| `test_operacao_documentada` | `tests/test_openapi.py` | tags, resumo, descrição, Bearer e respostas de erro |
| `test_toda_leitura_sem_segredos` (GET) | `tests/test_mascaramento.py` | resposta sem campo de senha, hash ou segredo |
| `test_escrita_com_sucesso_gera_registro_da_rota`, `..._sem_token_...`, `..._proibida_...` (escritas) | `tests/test_auditoria_cobertura.py` | toda escrita deixa registro de auditoria completo |
| `test_id_fora_do_intervalo_422`, `test_id_inexistente_404` (rotas com id) | `tests/test_entrada_invalida.py` | id inválido: 422; inexistente: 404 |

| Método | Rota | Perfis | Testes específicos (além dos transversais) |
|---|---|---|---|
| GET | `/health` | público | `test_health.py`, `test_rotas_publicas_respondem_sem_token` |
| POST | `/auth/login` | público | `test_auth.py`, `test_limite_login.py`, `test_login_401_generico_e_com_hash`, `test_injecao_no_login_401_generico`, `test_login_gera_registro` |
| GET | `/exemplo/restrito` | G, C | `test_rbac.py` |
| POST | `/usuarios` | G | `test_usuarios.py`, mass assignment (`ativo`, `senha_hash`, `id`) |
| GET | `/usuarios` | G | `test_usuarios.py`, injeção em filtros |
| GET | `/usuarios/{id_usuario}` | G | `test_usuarios.py`, injeção em path |
| PATCH | `/usuarios/{id_usuario}` | G | `test_usuarios.py`, `test_gerente_nao_inativa_a_si_mesmo`, `test_inativacao_vale_na_hora_para_token_ja_emitido` |
| GET | `/tecnicos` | G, C, S | `test_usuarios.py` |
| POST | `/setores` | G, C | `test_ativos.py`, `test_injecao_em_texto_e_gravada_literalmente`, `test_corpo_acima_do_limite_413` |
| GET | `/setores` | Todos | `test_ativos.py` |
| GET | `/setores/{id_setor}` | Todos | `test_ativos.py` |
| PATCH | `/setores/{id_setor}` | G, C | `test_ativos.py` |
| POST | `/reservatorios` | G, C | `test_ativos.py`, mass assignment |
| GET | `/reservatorios` | Todos | `test_ativos.py`, `test_injecao_em_filtros` |
| GET | `/reservatorios/{id_reservatorio}` | Todos | `test_ativos.py` |
| PATCH | `/reservatorios/{id_reservatorio}` | G, C | `test_ativos.py` |
| GET | `/reservatorios/{id_reservatorio}/situacao-atual` | Todos | `test_ativos.py` |
| GET | `/perfis` | Todos | `test_solicitacoes_os.py`, tokens inválidos (`test_token_invalido_401`) |
| POST | `/solicitacoes-servico` | G, C, S | `test_solicitacoes_os.py`, mass assignment (`status`, `solicitante_id`, `aprovador_id`) |
| GET | `/solicitacoes-servico` | Todos (T só as suas) | `test_solicitacoes_os.py` |
| GET | `/solicitacoes-servico/{id_ss}` | Todos (T só as suas) | `test_solicitacoes_os.py` |
| PATCH | `/solicitacoes-servico/{id_ss}` | G, C, S | `test_maquina_de_estados_da_solicitacao` (ação editar) |
| POST | `/solicitacoes-servico/{id_ss}/atribuir` | G, C, S | `test_maquina_de_estados_da_solicitacao`, `test_atribuir_tecnico_invalido_404_e_422` |
| POST | `/solicitacoes-servico/{id_ss}/iniciar` | Todos, **só o técnico responsável** | `test_so_o_responsavel_inicia_e_registra_os`, máquina de estados |
| POST | `/solicitacoes-servico/{id_ss}/ordens-servico` | Todos, **só o técnico responsável** | `test_so_o_responsavel_inicia_e_registra_os`, mass assignment (`tecnico_executor_id`) |
| POST | `/solicitacoes-servico/{id_ss}/validar` | S, C (**nunca quem executou**) | `test_executor_nao_valida_a_propria_os`, máquina de estados |
| GET | `/ordens-servico` | Todos (T só as que executou) | `test_solicitacoes_os.py` |
| GET | `/ordens-servico/{id_os}` | Todos (T só as que executou) | `test_solicitacoes_os.py` |
| POST | `/preventivas` | G, C | `test_preventivas.py`, mass assignment (`status`) |
| GET | `/preventivas` | Todos | `test_preventivas.py` |
| GET | `/preventivas/calendario` | Todos | `test_preventivas.py` |
| GET | `/preventivas/{id_pmp}` | Todos | `test_preventivas.py` |
| PATCH | `/preventivas/{id_pmp}` | G, C | `test_preventivas.py`, `status=Atrasada` recusado |
| POST | `/preventivas/{id_pmp}/concluir` | G, C ou **o técnico responsável** | `test_so_responsavel_ou_gestor_conclui_preventiva`, `test_concluir_preventiva_por_estado` |

## 3. Achados

Gravidade: **crítico** (comprometimento direto), **alto**, **médio**, **baixo**. Linhas referem-se ao estado final da branch.

| # | Gravidade | Achado | Status | Onde |
|---|---|---|---|---|
| A1 | Alto | Login sem limite de tentativas (força bruta livre). | **Corrigido**: 429 com `Retry-After` após 5 falhas em 300 s por login + IP (configurável). | `app/limite_login.py:28`, `app/routers/auth.py:50` |
| A2 | Alto | Chave JWT só era checada na primeira emissão de token e aceitava qualquer valor não vazio (chave fraca permite forjar token de Gerente). | **Corrigido**: a API não sobe com chave ausente, com menos de 32 bytes, repetitiva ou de exemplo. | `app/config.py:42`, `app/main.py:42` |
| A3 | Alto | Escritas recusadas antes da rota (401, 403 do RBAC, 413, 422), erros 500 e todo login não deixavam registro de auditoria; os registros não tinham o perfil do autor. | **Corrigido**: `MiddlewareAuditoria` + auditoria do login + `autor_perfil` em todo evento. | `app/auditoria.py:72`, `app/auditoria.py:113`, `app/routers/auth.py:43` |
| A4 | Alto | Auditoria em log da aplicação, que não é imutável (RN-003). | **Aberto**: depende de tabela `logs_auditoria` (seção 4 b, DDL proposto). | `app/auditoria.py:1` |
| M1 | Médio | Resposta 422 ecoava o valor recusado (campo `input` do FastAPI): senha curta ou longa voltava na resposta. | **Corrigido**: handler de validação remove `input`. | `app/main.py:48` |
| M2 | Médio | Ids e `page` acima do INT do MySQL (ex.: `99999999999999999999999`) davam **500** (estouro no driver). | **Corrigido**: teto `ID_MAXIMO` em path, query e corpo: 422. | `app/models.py:43`, `app/crud.py:22`, rotas |
| M3 | Médio | Sem limite de tamanho do corpo; `descricao_setor` e `descricao_atividade` sem teto (aceitava 200 KB); senha do login sem teto. | **Corrigido**: corpo até 1 MiB (413), textos livres até 5000, senha do login até 72. | `app/main.py:36`, `app/schemas.py:85`, `app/schemas.py:49` |
| M4 | Médio | Exceções do SQLAlchemy incluem os valores dos parâmetros (podiam levar `senha_hash` e e-mail para o log). | **Corrigido**: `hide_parameters=True` no engine. | `app/database.py:25` |
| M5 | Médio | Limite de login é por processo, reinicia com o servidor, e atrás de proxy vê o IP do proxy. | **Aberto** (seção 4). | `app/limite_login.py:1` |
| M6 | Médio | Sem revogação de token (logout) além da inativação do usuário. | **Aberto** (seção 4 b). | `app/security.py` |
| B1 | Baixo | Usuário com hash legado (SHA-256) respondia o login mais rápido que os demais (o bcrypt recusava o formato sem calcular), revelando a conta pelo tempo. | **Corrigido**: o caminho paga um bcrypt fictício. A conta continua sem conseguir entrar (lacuna 4 b). | `app/security.py:15` |
| B2 | Baixo | 500 respondia texto puro e não deixava detalhe em log próprio. | **Corrigido**: JSON genérico + log interno `thaf.erros`, sem stack, SQL ou caminho na resposta. | `app/main.py:55` |
| B3 | Baixo | `/docs`, `/redoc` e `/openapi.json` sempre expostos. | **Corrigido**: `API_DOCS_HABILITADA=false` remove os três. | `app/main.py:98` |
| B4 | Baixo | Sem CORS configurado (o frontend em outra origem não consegue chamar a API). | **Corrigido**: `CORS_ORIGENS` com origens explícitas; `*` recusado; sem credenciais. | `app/config.py:80`, `app/main.py:124` |
| B5 | Baixo | Limite de login trata e-mail e matrícula do mesmo usuário como chaves diferentes (dobra as tentativas). | **Corrigido na T04-S3-B** (lacuna a1). | `app/limite_login.py`, `app/routers/auth.py` |

**Verificados e OK (sem mudança):**

| Item | Status | Evidência |
|---|---|---|
| Expiração do JWT (`exp` obrigatório, padrão 15 min) | OK; agora valida inteiro positivo na subida; teto de 60 min na T04-S3-B (lacuna a2) | `app/security.py`, `test_token_tem_expiracao_e_algoritmo_fixo`, `test_expiracao_acima_do_teto_impede_a_subida` |
| Algoritmo fixo HS256 (`none` e HS512 recusados) | OK | `test_token_invalido_401[alg_none]`, `[alg_hs512_mesma_chave]` |
| Usuário reavaliado no banco a cada requisição (inativação vale na hora; perfil do token ignorado) | OK | `app/deps.py:31`, `test_inativacao_vale_na_hora_...`, `test_perfil_do_token_e_ignorado_...` |
| Política de senha: mínimo 8 no cadastro, máximo 72 bytes (limite do bcrypt) | OK | `app/schemas.py` (`_senha_valida`) |
| Paginação com `page_size` máximo 100 | OK; `page` ganhou teto (M2) | `app/crud.py:22` |
| SQL só via ORM/parâmetros | OK | `test_sem_sql_montado_como_texto_no_app` |
| Mass assignment (`extra="forbid"` em todos os corpos) | OK | `test_mass_assignment_rejeitado_422` (24 casos) |
| Login com 401 genérico e hash fictício para usuário inexistente | OK | `test_login_401_generico_e_com_hash` |
| Autoproteção: Gerente não se inativa; executor não valida a própria OS | OK | `test_gerente_nao_inativa_a_si_mesmo`, `test_executor_nao_valida_a_propria_os` |
| Respostas sem `senha`, `senha_hash`, `password` | OK | `test_mascaramento.py` |

### Auditoria: formato do evento

Uma linha JSON por evento no logger `thaf.auditoria`:

```json
{"evento": "auditoria", "timestamp": "2026-12-14T18:30:57.806695+00:00", "autor_id": 1, "autor_perfil": "Gerente",
 "acao": "usuario.atualizar", "alvo": "usuario", "alvo_id": 7, "ip": "10.0.0.5", "resultado": "sucesso", "campos": ["senha"]}
```

- `campos` traz só NOMES de campo; `login` (só em `auth.login`) vem mascarado (`g***@teste.local`, `G***1`).
- No login, `autor_id` é a conta que tentou entrar; `resultado` detalha `senha_invalida`, `usuario_inexistente`, `usuario_inativo` ou `bloqueado` **só no log interno**: a resposta continua o mesmo 401 genérico.
- Escrita recusada antes da rota: `acao = "requisicao.rejeitada"`, `alvo` = entidade (`usuario`), `alvo_id` = id do caminho (`5`) e `rota = "POST /usuarios/5"` (só o caminho, sem query nem corpo; entidade desde a T04-S3-B, lacuna a3), `status_http` e `resultado` (`nao_autenticado`, `proibido`, `invalido`, `corpo_grande`, `erro`). Se uma rota nova esquecer a auditoria, o evento sai como `requisicao.sem_registro` e o teste de cobertura falha.
- Nunca vão para o log: senha, hash, token, corpo da requisição, e-mail ou matrícula em claro.

## 4. Lacunas (entrada da S3-B)

### (a) Corrigíveis só no código

> **Atualizado na T04-S3-B** (`feature/T04-S3-B-congelar-api`). Lista consolidada e viva: `docs/LACUNAS-T04.md`.

| # | Lacuna | Sugestão | Status (T04-S3-B) |
|---|---|---|---|
| a1 | Limite de login: e-mail e matrícula do mesmo usuário contam separado (B5). | Normalizar a chave para o id do usuário quando ele existir, sem mudar a resposta para login inexistente. | **Corrigido**: chave `conta:<id>` + IP; login inexistente bloqueia na mesma contagem. `tests/test_limite_login.py` |
| a2 | `JWT_EXPIRE_MINUTES` sem teto. | Definir um máximo (ex.: 60) junto com a decisão de refresh token (b7). | **Corrigido**: teto 60; acima disso a API não sobe. `tests/test_config_seguranca.py` |
| a3 | Registro de reserva da auditoria usa o caminho HTTP como `alvo`. | Mapear rota → entidade se a tabela `logs_auditoria` exigir entidade normalizada. | **Corrigido**: `alvo` = entidade, `alvo_id` = id do caminho, caminho em `rota`. `tests/test_auditoria_cobertura.py` |
| a4 | Rotas aceitam `observacao` na validação, mas não gravam (sem coluna). | Depois de b4, gravar e auditar. | **Aberto**: depende da coluna (b4), decisão da Tauani. |
| a5 | Não há busca textual (`q`) como no contrato inicial em `/users`. | Se for pedida, implementar com `ilike` parametrizado e teste de injeção. | **Corrigido**: `GET /usuarios?q=` (nome, e-mail ou matrícula, curingas literais). `tests/test_usuarios.py` |
| a6 | Cabeçalhos de segurança HTTP (`X-Content-Type-Options`, `Cache-Control: no-store` em respostas com token). | Middleware simples, sem dependência. | **Corrigido**: `app/cabecalhos_seguranca.py` em toda resposta (inclusive 413/500). `tests/test_cabecalhos_seguranca.py` |

### (b) Dependem de decisão do grupo (Juliana, Tauani, Matheus e demais)

| # | Lacuna | Quem decide | Observação |
|---|---|---|---|
| b1 | **Nomes dos perfis no Aiven vs RN-002.** O código usa Gerente/Coordenador/Supervisor/Técnico (`app/models.py:27`); a RN-002 cita Administrador, Gestor, Supervisor e Serviço Automatizado. | Grupo | A `MATRIZ` em `tests/apoio.py` é a matriz perfil × rota atual: revisar junto. |
| b2 | **Ausência de `logs_auditoria` imutável (RN-003).** Auditoria hoje vai para o log da aplicação (A4). | Tauani | DDL proposto abaixo, **NÃO executado**. |
| b3 | **`reservatorios` sem coluna `ativo`.** Inativação provisória = `status_operacional='Parado'`. | Tauani | |
| b4 | **`observacao` da validação não gravada** (sem coluna). | Tauani | |
| b5 | **Regra "ao menos um Gerente ativo".** Hoje o Gerente só não inativa a si mesmo; ainda pode inativar o último outro Gerente ou trocar o próprio perfil. | Grupo | |
| b6 | **Frequência `Anual` vs RN-016** (preventiva no máximo semestral para água potável): não bloqueada, o schema não diz se o reservatório é de água potável. | Grupo / Tauani | |
| b7 | **Revogação de token / refresh token** (M6). Hoje o token vale até expirar (15 min), salvo inativação. | Grupo | |
| b8 | **Tipo de manutenção "Emergencial" ausente** nos enums (`TIPOS_MANUTENCAO_SS/OS`). Hoje "Emergencial" responde 422. | Grupo / Tauani | |
| b9 | **OS atravessando meia-noite**: `hora_fim < hora_inicio` é recusado (`app/schemas.py:387`). | Grupo / Tauani | Exige data de fim ou datetime no schema. |
| b10 | **RN-007/RN-008 dependem da telemetria** (ingestão e leituras). | Matheus | A API só lê `leituras_telemetria`. |
| b11 | **Limites do trigger fixos e alarmes duplicados** (`trg_alerta_nivel_reservatorio` não usa os limites do reservatório). | Tauani / Matheus | Não reproduzível no SQLite dos testes. |
| b12 | **Ingestão de telemetria não idempotente** (reenvio duplica leituras e alarmes). | Matheus | |
| b13 | **`ON DELETE CASCADE` em `solicitacoes_servico.solicitante_id`** (`app/models.py:169`): apagar usuário apaga as solicitações dele. A API não tem DELETE de usuário, mas o banco permite. | Tauani | Sugestão: `RESTRICT`. |
| b14 | **Senhas SHA-256 legadas retornam 401** (não são bcrypt). | Grupo | Opções: reset de senha pelo Gerente (já existe no PATCH) ou rehash no próximo login (exige guardar o algoritmo). |
| b15 | **Limite de login por processo** (M5): com vários workers/instâncias cada um conta separado; reinicia com o servidor. | Grupo (deploy) | Compartilhar exige Redis ou tabela: dependência ou schema novo. |
| b16 | **IP atrás de proxy**: auditoria e limite de login usam o IP da conexão. | Grupo (deploy) | Só confiar em `X-Forwarded-For` com o proxy conhecido configurado. |
| b17 | **IP é dado pessoal (LGPD)**: definir retenção dos logs. | Grupo | |
| b18 | **Status "Aguardando Peças" sem rota** (vindo da S2-B). | Grupo | |
| b19 | **Exposição de `/docs` em produção** e **origens do CORS** do frontend. | Grupo (deploy) / Juliana | Padrão atual: docs ligada, CORS desligado. |

#### Proposta de DDL para `logs_auditoria` (texto para a Tauani decidir; NÃO executado)

```sql
-- PROPOSTA (MySQL 8 / InnoDB). Não executar sem decisão do grupo.
CREATE TABLE logs_auditoria (
    id_log          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    registrado_em   TIMESTAMP(6)    NOT NULL DEFAULT CURRENT_TIMESTAMP(6),  -- UTC
    autor_id        INT             NULL,  -- sem FK: o registro sobrevive à remoção do usuário
    autor_perfil    VARCHAR(50)     NULL,
    acao            VARCHAR(60)     NOT NULL,  -- ex.: usuario.criar, auth.login
    alvo            VARCHAR(120)    NOT NULL,  -- entidade (ou método + caminho no registro de reserva)
    alvo_id         INT             NULL,
    resultado       VARCHAR(30)     NOT NULL,  -- sucesso, proibido, conflito...
    status_http     SMALLINT        NULL,
    ip              VARCHAR(45)     NULL,      -- IPv6 cabe em 45
    login_mascarado VARCHAR(120)    NULL,
    campos          JSON            NULL,      -- só nomes de campo
    INDEX idx_logs_registrado_em (registrado_em),
    INDEX idx_logs_alvo (alvo, alvo_id),
    INDEX idx_logs_autor (autor_id)
) ENGINE = InnoDB;

-- Somente inserção: UPDATE e DELETE recusados.
DELIMITER //
CREATE TRIGGER trg_logs_auditoria_sem_update BEFORE UPDATE ON logs_auditoria FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'logs_auditoria aceita apenas INSERT';
//
CREATE TRIGGER trg_logs_auditoria_sem_delete BEFORE DELETE ON logs_auditoria FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'logs_auditoria aceita apenas INSERT';
//
DELIMITER ;

-- E o usuário de banco da API só com INSERT e SELECT nessa tabela (triggers não impedem
-- TRUNCATE/DROP de um usuário administrador):
-- GRANT INSERT, SELECT ON <banco>.logs_auditoria TO '<usuario_da_api>'@'%';
```

Com a tabela decidida, `app/auditoria.py` passa a gravar nela além do log; o formato do evento já tem os mesmos campos.

## 5. Variáveis de ambiente novas

Todas documentadas em `.env.example` (sem valores secretos). Valor inválido impede a API de subir.

| Variável | Padrão | Efeito |
|---|---|---|
| `JWT_SECRET_KEY` | (obrigatória) | Mínimo 32 bytes, não repetitiva, não de exemplo. |
| `JWT_EXPIRE_MINUTES` | 15 | Inteiro positivo, no máximo 60 (teto desde a T04-S3-B). |
| `LOGIN_MAX_FALHAS` | 5 | Falhas até o 429. |
| `LOGIN_JANELA_SEGUNDOS` | 300 | Janela das falhas. |
| `CORS_ORIGENS` | vazio (sem CORS) | Origens separadas por vírgula; `*` recusado. |
| `API_DOCS_HABILITADA` | true | `false` remove `/docs`, `/redoc` e `/openapi.json`. |

## 6. OpenAPI: contrato inicial × implementado

- **Vigente:** `docs/openapi.json`, gerado por `python scripts/exportar_openapi.py`. O teste `tests/test_openapi.py::test_arquivo_sem_deriva` falha se o arquivo divergir do código; `--verificar` faz a mesma checagem fora do pytest.
- **Histórico:** `docs/openapi-inicial.yaml` (T04-S1-A) foi mantido, com aviso no topo.
- Para o Matheus e a Juliana alinharem os clientes:

### 6.1 Rotas

| Contrato inicial | Implementado | Situação |
|---|---|---|
| `GET /health` | `GET /health` | igual |
| `POST /auth/login` | `POST /auth/login` | igual (corpo mudou, ver 6.2); + 429 |
| `GET/POST /users`, `GET/PATCH /users/{id}` | `GET/POST /usuarios`, `GET/PATCH /usuarios/{id_usuario}` | renomeado |
| `GET/POST /assets`, `GET/PATCH /assets/{id}` | `GET/POST /reservatorios`, `GET/PATCH /reservatorios/{id_reservatorio}` | renomeado (ativo = reservatório) |
| — | `GET /reservatorios/{id}/situacao-atual` | adicionado (RF03, dados simulados) |
| — | `GET/POST /setores`, `GET/PATCH /setores/{id_setor}` | adicionado |
| — | `GET /perfis`, `GET /tecnicos` | adicionado |
| `POST /work-orders` | `POST /solicitacoes-servico/{id_ss}/ordens-servico` | movido: a OS nasce da solicitação |
| `GET /work-orders`, `GET /work-orders/{id}` | `GET /ordens-servico`, `GET /ordens-servico/{id_os}` | renomeado |
| `PATCH /work-orders/{id}` (validação) | `POST /solicitacoes-servico/{id_ss}/validar` | movido: aceite técnico na solicitação |
| — | `GET/POST /solicitacoes-servico`, `GET/PATCH /solicitacoes-servico/{id_ss}`, `POST .../atribuir`, `POST .../iniciar` | adicionado (fluxo da SS) |
| `GET/POST /maintenance-plans`, `GET/PATCH /maintenance-plans/{id}` | `GET/POST /preventivas`, `GET/PATCH /preventivas/{id_pmp}` | renomeado |
| — | `GET /preventivas/calendario`, `POST /preventivas/{id_pmp}/concluir` | adicionado |
| `/inventory`, `/telemetry/batch`, `/telemetry`, `/events`, `/reports/summary` | — | não implementado aqui (T05 / telemetria) |
| — | `GET /exemplo/restrito` | adicionado (exemplo de RBAC; remover quando não for útil) |

### 6.2 Campos

| Modelo inicial | Implementado | Diferenças |
|---|---|---|
| `LoginRequest {email, password}` | `LoginRequest {login, password}` | `email` → `login` (e-mail **ou** matrícula); `password` ganhou máximo 72 |
| `User` (no login) | `UserOut` | removidos `class_id`, `created_at`; adicionado `registration` (matrícula) |
| `User` (CRUD) | `UsuarioOut` | nomes em português do schema: `nome_usuario`, `email_usuario`, `matricula`, `cargo`, `turno`, `perfil_id`, `perfil_nome`, `ativo`, `criado_em`; sem `class_id` |
| `UserCreate {name, email, password, profile_id, class_id}` | `UsuarioCreate {perfil_id, matricula, nome_usuario, cargo, turno, email_usuario, senha}` | `password` min 6 → `senha` min 8, máx. 72 bytes; `class_id` removido |
| `ProfileName` (coordenador, gestor, professor, aluno) | `perfil_nome` (Gerente, Coordenador, Supervisor, Técnico) | deixou de ser enum: é dado da tabela `perfis` (lacuna b1) |
| `Asset {id, sector_id, tag, name, status, last_maintenance_at}` | `ReservatorioOut` | `sector_id`→`setor_id`, `tag`→`tag_ativo`, `name`→`nome_reservatorio`, `status`→`status_operacional`; removido `last_maintenance_at`; adicionados `capacidade_maxima_litros`, `nivel_alerta_minimo_pct`, `nivel_alerta_maximo_pct`, `ultima_atualizacao` |
| `AssetStatus` (Operando, Manutenção, Parado, Crítico) | (Operando, Em Manutenção, Crítico, Parado) | `Manutenção` → `Em Manutenção` |
| `WorkOrder` | `OrdemServicoOut` | `service_request_id`→`solicitacao_id`, `asset_id`→`reservatorio_id` (herdado da SS), `maintenance_type`→`tipo_manutencao`, `execution_description`→`descricao_execucao`, `parts_used`→`pecas_utilizadas`, `execution_date`→`data_execucao`, `start_time`/`end_time`→`hora_inicio`/`hora_fim`; removidos `class_id`, `criticality` (a prioridade fica na SS), `people_count`; adicionado `tecnico_executor_id` (sempre o usuário autenticado) |
| `MaintenancePlan` | `PreventivaOut` | `asset_id`→`reservatorio_id`, `responsible_id`→`tecnico_responsavel_id`, `title`→`titulo_atividade`, `description`→`descricao_atividade`, `frequency`→`frequencia`, `next_execution_date`→`data_proxima_execucao`; removidos `class_id`, `created_at`; adicionado `codigo_pmp` |
| `Frequency` (Diária ... Anual) | (Semanal, Quinzenal, Mensal, Semestral, Anual) | `Diária` removida |
| `MaintenancePlanStatus` (+ Cancelada) | (Agendada, Em Execução, Concluída, Atrasada) | `Cancelada` removida; `Atrasada` só calculada (não gravável) |
| `PageMeta {page, page_size, total}` + `items` | igual | `page` agora com máximo 2147483647 |
| `Error {detail}`, `ValidationErrorBody` | igual | 422 sem o campo `input` |
| `bearerAuth` | `bearerAuth` (JWT) | igual |
| `GET /users?q=` | `GET /usuarios?q=` | implementada na T04-S3-B (lacuna a5) |

## 7. Como reproduzir

```bash
# Na raiz do repositório (executado nesta etapa com Python 3.14, Windows):
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Linux/macOS: .venv/bin/python
.venv/Scripts/python -m pytest -q                         # 934 testes, SQLite em memória
.venv/Scripts/python -m pytest -q tests/test_seguranca_negativos.py   # só os negativos
.venv/Scripts/python scripts/exportar_openapi.py --verificar          # OpenAPI em dia?
```

- Não precisa de `.env` nem de banco: o `tests/conftest.py` remove `DATABASE_URL`/`DB_SSL_CA` do ambiente e gera uma chave JWT aleatória por execução.
- Arquivos de teste novos: `tests/apoio.py` (inventário de rotas, matriz de perfis, cenário), `test_seguranca_negativos.py` (305), `test_entrada_invalida.py` (219), `test_limite_login.py` (20), `test_auditoria_cobertura.py` (52), `test_mascaramento.py` (48), `test_config_seguranca.py` (27), `test_openapi.py` (39).
- Teste de sanidade feito nesta etapa: três regras quebradas de propósito (RBAC removido de uma rota, auditoria removida de uma escrita, `senha_hash` numa resposta) fizeram os testes novos falharem; as quebras foram desfeitas antes do commit.
