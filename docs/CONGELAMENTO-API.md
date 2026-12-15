# Congelamento da API · versão 1.0.0-rc1

| Campo | Valor |
|---|---|
| Tarefa | T04-S3-B · Congelar API e aprovar PRs (backend) |
| Versão congelada | **`1.0.0-rc1`** (`API_VERSION` em `app/__init__.py`; aparece em `info.version` da OpenAPI e no `GET /health`) |
| Contrato vigente | `docs/openapi.json`, gerado do código por `python scripts/exportar_openapi.py` |
| Tag local | `api-1.0.0-rc1` (anotada, no commit final da branch; **não publicada**) |
| Branch | `feature/T04-S3-B-congelar-api`, a partir de `feature/T04-S3-A-seguranca-revisao` (`4e44aeb`) |
| Data | 2026-12-14 |
| Lacunas | `docs/LACUNAS-T04.md` |
| Para o frontend | `docs/HANDOFF-FRONTEND.md` |

> **Dados SIMULADOS.** O CLP é simulado no CODESYS e toda leitura de telemetria é simulada. A API não envia comandos físicos. Os testes rodam só em SQLite em memória; nada foi executado contra o Aiven (nenhuma conexão, `alembic upgrade` ou DDL).

## 1. Por que "rc1"

`rc` = *release candidate*. O contrato está congelado, mas a versão só vira `1.0.0` quando:

1. a responsável da frente (**Juliana**) validar a revisão de segurança da S3-A (dependência da S3-B, ainda pendente: lacuna c6);
2. o código chegar à `main`. O #2 já está na `main`; os #4 a #10 foram mergeados nas branches-base, e não na `main` (lacuna c9; situação e caminho em `docs/CHECKLIST-REVISAO-PRS.md`, seção 0).

Se a validação ou a revisão pedirem mudança de contrato, a próxima versão é `1.0.0-rc2`, seguindo as regras da seção 2.

## 2. O que "congelada" significa aqui

**Congelado:** rotas e métodos, nomes e tipos de campos (entrada e saída), obrigatoriedade, enums, parâmetros de consulta, códigos de status, formato de erro, cabeçalhos documentados (`Retry-After`, `WWW-Authenticate`) e quem pode o quê (matriz perfil × rota).

**Qualquer mudança no contrato** só entra por PR que:

1. altere o código **e** regenere `docs/openapi.json` (`python scripts/exportar_openapi.py`), com o diff do JSON revisado no PR;
2. passe em `pytest -q` (inclui `test_arquivo_sem_deriva`, que falha se o JSON e o código divergirem) e em `python scripts/exportar_openapi.py --verificar`;
3. suba `API_VERSION` em `app/__init__.py`: `1.0.0-rcN+1` antes do 1.0.0 final; depois dele, *patch* para correção sem mudança de contrato, *minor* para acréscimo compatível (rota nova, campo opcional novo) e *major* para quebra (remover ou renomear rota ou campo, mudar tipo, tornar obrigatório);
4. atualize este documento (a lista de rotas da seção 3 é conferida por `tests/test_congelamento.py`) e, se for o caso, `docs/LACUNAS-T04.md`;
5. **avise Juliana, Luiza e Matheus** no próprio PR (menção) **antes do merge**, dizendo o que muda para o frontend e para a telemetria.

Mudança que **não** altera o contrato (correção interna, log, teste, documentação) também entra só por PR, mas não exige subir versão nem avisar.

**Como conferir que nada mudou sem querer:**

```bash
.venv/Scripts/python scripts/exportar_openapi.py --verificar   # sai com 1 se docs/openapi.json não bate com o código
.venv/Scripts/python -m pytest -q tests/test_openapi.py tests/test_congelamento.py
```

## 3. Rotas congeladas, por domínio (34 operações)

Perfis: **G** Gerente, **C** Coordenador, **S** Supervisor, **T** Técnico. "Todos" = qualquer usuário autenticado e ativo. O perfil é lido do banco a cada requisição. Detalhes de corpo e resposta: `docs/openapi.json`.

### Público

| Operação | Perfis | Observação |
|---|---|---|
| `GET /health` | público | Não consulta o banco; devolve `status` e `version`. |
| `POST /auth/login` | público | Login por e-mail ou matrícula; JWT HS256; 401 genérico; 429 com `Retry-After`. |

### Usuários, técnicos e perfis

| Operação | Perfis | Observação |
|---|---|---|
| `POST /usuarios` | G | Senha só de entrada (bcrypt). Matrícula e e-mail únicos (409). |
| `GET /usuarios` | G | Paginado; filtros `ativo`, `perfil_id` e busca `q` (nome, e-mail ou matrícula). |
| `GET /usuarios/{id_usuario}` | G | |
| `PATCH /usuarios/{id_usuario}` | G | Inativação = `ativo=false` (não há DELETE). O Gerente não inativa a si mesmo (409). |
| `GET /tecnicos` | G, C, S | Técnicos ativos, para atribuição. |
| `GET /perfis` | Todos | Somente leitura. |

### Ativos: setores e reservatórios

| Operação | Perfis | Observação |
|---|---|---|
| `POST /setores` | G, C | Nome único (409). |
| `GET /setores` | Todos | Paginado. |
| `GET /setores/{id_setor}` | Todos | |
| `PATCH /setores/{id_setor}` | G, C | |
| `POST /reservatorios` | G, C | `tag_ativo` única (409). |
| `GET /reservatorios` | Todos | Paginado; filtros `setor_id`, `status_operacional`, `tag_ativo`. |
| `GET /reservatorios/{id_reservatorio}` | Todos | |
| `PATCH /reservatorios/{id_reservatorio}` | G, C | Inativação provisória = `status_operacional=Parado` (lacuna b3). |
| `GET /reservatorios/{id_reservatorio}/situacao-atual` | Todos | Última leitura de telemetria (dados SIMULADOS); não grava nada. |

### Solicitações de serviço e ordens de serviço

| Operação | Perfis | Observação |
|---|---|---|
| `POST /solicitacoes-servico` | G, C, S | Nasce `Aberta`; o solicitante é o usuário autenticado. |
| `GET /solicitacoes-servico` | Todos | Técnico vê só as suas. |
| `GET /solicitacoes-servico/{id_ss}` | Todos | Técnico vê só as suas (404 nas demais). |
| `PATCH /solicitacoes-servico/{id_ss}` | G, C, S | Só com status `Aberta` ou `Em Análise` (409). |
| `POST /solicitacoes-servico/{id_ss}/atribuir` | G, C, S | `Aberta` → `Em Análise`; reatribui em `Em Análise`. |
| `POST /solicitacoes-servico/{id_ss}/iniciar` | só o técnico responsável | `Em Análise` → `Em Execução`. |
| `POST /solicitacoes-servico/{id_ss}/ordens-servico` | só o técnico responsável | Registra a OS: `Em Execução` → `Aguardando Validação`. |
| `POST /solicitacoes-servico/{id_ss}/validar` | S, C, nunca quem executou | Aprovado: `Concluída`; reprovado: volta para `Em Execução`. |
| `GET /ordens-servico` | Todos | Técnico vê só as que executou. |
| `GET /ordens-servico/{id_os}` | Todos | Técnico vê só as que executou. |

### Manutenção preventiva

| Operação | Perfis | Observação |
|---|---|---|
| `POST /preventivas` | G, C | Nasce `Agendada`; `codigo_pmp` único (409). |
| `GET /preventivas` | Todos | Paginado; `Atrasada` é calculada, nunca gravada. |
| `GET /preventivas/calendario` | Todos | `inicio` e `fim` obrigatórios; janela de até 366 dias. |
| `GET /preventivas/{id_pmp}` | Todos | |
| `PATCH /preventivas/{id_pmp}` | G, C | `status=Atrasada` recusado (422). |
| `POST /preventivas/{id_pmp}/concluir` | G, C ou o técnico responsável | Avança `data_proxima_execucao` pela frequência. |

### Exemplo

| Operação | Perfis | Observação |
|---|---|---|
| `GET /exemplo/restrito` | G, C | Rota de exemplo do RBAC; candidata a remoção (lacuna c4). Remover é mudança de contrato. |

### Fora do contrato, mas expostas

`/docs`, `/redoc` e `/openapi.json` (documentação interativa) existem enquanto `API_DOCS_HABILITADA=true` (padrão). Não fazem parte do contrato e devem ser desligadas fora do desenvolvimento (lacuna b19).

## 4. Comportamentos transversais congelados

- **Autenticação:** `Authorization: Bearer <JWT>` em toda rota fora de `/health` e `/auth/login`. Sem token, com token inválido ou expirado, ou de usuário inativo/removido: **401** com `WWW-Authenticate: Bearer`.
- **Autorização:** perfil sem permissão: **403**. Regras por objeto: o Técnico só enxerga as solicitações e OS dele, e as dos outros respondem **404**, como se não existissem; Gerente, Coordenador ou Supervisor tentando uma ação exclusiva do técnico responsável, ou quem executou tentando validar a própria OS, recebem **403**.
- **Erros:** `{"detail": "mensagem"}`; validação **422** no formato padrão do FastAPI (`detail` = lista com `type`, `loc`, `msg`, `ctx`), **sem** ecoar o valor enviado; **500** sempre `{"detail": "Erro interno do servidor."}`.
- **Corpo:** no máximo 1 MiB (**413**). Campo desconhecido no corpo: **422** (`extra_forbidden`).
- **Ids e paginação:** ids e `page` de 1 a 2147483647 (fora disso, 422); `page_size` de 1 a 100 (padrão 20). Resposta paginada: `{page, page_size, total, items}`.
- **Limite de login:** 5 falhas em 300 s por conta + IP (e-mail e matrícula da mesma conta contam juntos): **429** com `Retry-After` (segundos).
- **Cabeçalhos em toda resposta:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`; `Cache-Control: no-store` no login e nas respostas a requisições autenticadas.
- **Auditoria (RN-003, provisória):** toda escrita e todo login geram um evento JSON no log `thaf.auditoria`, sem senha, token, corpo nem dado pessoal em claro. Não é imutável enquanto não existir `logs_auditoria` (lacuna b2).

## 5. Configuração (variáveis de ambiente)

Documentadas em `.env.example`, sem valores reais. Valor inválido impede a API de subir.

| Variável | Padrão | Regra |
|---|---|---|
| `DATABASE_URL` | (obrigatória fora dos testes) | MySQL (`mysql+pymysql://...`). |
| `DB_SSL_CA` | (obrigatória fora dos testes) | CA do Aiven, fora do repositório; sem ela a conexão é recusada. |
| `JWT_SECRET_KEY` | (obrigatória) | Pelo menos 32 bytes, aleatória, não de exemplo. |
| `JWT_EXPIRE_MINUTES` | 15 | Inteiro de 1 a **60** (teto novo na S3-B). |
| `LOGIN_MAX_FALHAS` / `LOGIN_JANELA_SEGUNDOS` | 5 / 300 | Inteiros positivos. |
| `CORS_ORIGENS` | vazio (sem CORS) | Origens do frontend separadas por vírgula; `*` recusado. |
| `API_DOCS_HABILITADA` | true | `false` remove `/docs`, `/redoc` e `/openapi.json`. |

## 6. O que NÃO está coberto por esta versão

- **Telemetria:** ingestão (`/telemetria/lote`), consulta de leituras e alarmes (`/alarmes`) estão no contrato inicial, mas são da frente de telemetria (Matheus) e da T05. Esta API só **lê** a última leitura em `situacao-atual`.
- **Estoque e peças** (`/pecas`), **compras**, **relatórios e BI**: T05.
- **Logout, revogação e refresh token** (b7). Sem DELETE em nenhum recurso (inativação por PATCH).
- **Status "Aguardando Peças"** sem rota (b18); **tipo "Emergencial"** (b8); **OS atravessando a meia-noite** (b9).
- **Auditoria imutável** em tabela (b2) e gravação de `observacao` (a4/b4).
- **Deploy:** HTTPS, HSTS, CSP, proxy reverso, vários workers e limite de login compartilhado (b15, b16, c2). Nenhum deploy foi feito.
- **Validação contra o banco real:** os nomes de perfil (b1), o trigger de alarmes (b11) e os `ON DELETE` (b13) não foram conferidos no Aiven.

## 7. Verificação desta versão

| Verificação | Resultado |
|---|---|
| `pytest -q` (completo) | 1042 passando (antes da S3-B: 934) |
| `pytest -q -m essenciais` | 364 passando, cerca de 30 s |
| `scripts/exportar_openapi.py --verificar` | em dia |
| Teste de sanidade | 3 regras novas quebradas de propósito: sem cabeçalhos de segurança (38 essenciais falharam), sem teto do JWT (4 falharam), limite de login de volta por identificador (3 falharam). As quebras foram desfeitas antes do commit. |
| Simulação de merge da pilha | sem conflito e com todos os testes passando em cada passo (`docs/CHECKLIST-REVISAO-PRS.md`, seção 1) |
| Varredura de segredos | nenhum segredo real nos arquivos novos nem no diff; `.env` fora do git |
