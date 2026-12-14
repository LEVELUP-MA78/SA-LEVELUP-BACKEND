# Handoff do backend para o frontend · API 1.0.0-rc1

**Para:** Juliana e Luiza (frontend). **Cópia:** Matheus (telemetria), nas partes de contrato.
**Contrato:** `docs/openapi.json` (versão congelada `1.0.0-rc1`; regras de mudança em `docs/CONGELAMENTO-API.md`).
**Onde está o código:** na branch `feature/T04-S3-B-congelar-api`. A `main` ainda não tem a API (lacuna c9).
**Lacunas:** `docs/LACUNAS-T04.md`. **Perguntas para vocês:** `docs/PERGUNTAS-PARA-O-GRUPO.md` (itens marcados "Juliana").

> **Dados SIMULADOS.** Todos os exemplos abaixo foram gerados pela própria API rodando com SQLite em memória e usuários, setores e reservatórios fictícios (`*@exemplo.local`, senha `senha-ficticia-123`). Não são dados reais, e nada foi executado contra o banco do Aiven. A API não envia comandos físicos.

## 1. Rodar a API localmente

Pré-requisitos: Python 3.11 ou mais novo (exigência do FastAPI e do SQLAlchemy fixados; testado com 3.14) e Git. Nada de segredo entra no repositório.

```bash
git clone https://github.com/LEVELUP-MA78/SA-LEVELUP-BACKEND.git
cd SA-LEVELUP-BACKEND
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # Linux/macOS: .venv/bin/python
cp .env.example .env                                         # e preencha o .env SÓ na sua máquina
```

No `.env` (nunca versionado; o `.gitignore` já o ignora):

- `DATABASE_URL` e `DB_SSL_CA`: peça a quem cuida do banco (Tauani). Não cole a senha em chat, issue ou PR.
- `JWT_SECRET_KEY`: gere uma sua: `python -c "import secrets; print(secrets.token_urlsafe(64))"`. Chave curta ou de exemplo impede a API de subir.
- `CORS_ORIGENS`: a origem do frontend, ex.: `http://localhost:5173`. **Sem isso o navegador bloqueia as chamadas** vindas de outra origem.
- Os demais podem ficar com o valor do `.env.example`.

Subir (o `.env` precisa estar carregado no ambiente; o projeto não usa python-dotenv):

```bash
# Git Bash
set -a; source .env; set +a
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```

Documentação interativa: `http://localhost:8000/docs` (enquanto `API_DOCS_HABILITADA=true`).

**Só quer o contrato, sem banco?** Os testes não precisam de `.env` nem de banco: `.venv/Scripts/python -m pytest -q -m essenciais` (ver `docs/TESTES.md`). O contrato completo está em `docs/openapi.json`: dá para gerar tipos ou um cliente a partir dele.

## 2. Fluxo de login

1. `POST /auth/login` com `{"login": "<e-mail ou matrícula>", "password": "<senha>"}`. Se o `login` tem `@`, é tratado como e-mail (sem diferenciar maiúsculas); senão, como matrícula.
2. Resposta 200: `access_token`, `token_type` (`"bearer"`), `expires_in` (segundos) e `user` (id, nome, e-mail, matrícula, id e nome do perfil).
3. Em toda chamada seguinte: cabeçalho `Authorization: Bearer <access_token>`.
4. **401 em qualquer rota = sessão acabou** (token expirado, inválido, ou usuário inativado agora): volte para a tela de login. Não há refresh token nem logout no servidor (lacuna b7): "sair" é apagar o token no cliente.
5. **429 no login** = muitas falhas para essa conta: mostre "tente novamente em N segundos" usando o cabeçalho `Retry-After`. E-mail e matrícula da mesma conta contam juntos.

### Formato do token

JWT assinado com HS256. Payload (exemplo real, dados simulados):

```json
{"sub": "1", "perfil": "Gerente", "iat": 1797278530, "exp": 1797279430}
```

- `sub` = id do usuário (string); `exp` = expiração (Unix, UTC). Padrão: 15 min; o servidor recusa configurar mais de 60 min.
- `perfil` é **só informativo**: o servidor lê o perfil do banco a cada requisição. Para montar a tela, use `user.profile_name` da resposta do login. Esconder botão no frontend é conveniência: quem garante o acesso é o servidor (403).
- Não é preciso (nem possível) validar a assinatura no frontend. Para agendar a volta ao login, use `expires_in`.
- Onde guardar: de preferência em memória ou `sessionStorage`. Evite `localStorage` (qualquer XSS lê o token). A decisão é do frontend.

## 3. Perfil × o que pode

G = Gerente, C = Coordenador, S = Supervisor, T = Técnico. ✔ = pode; — = 403.

| Ação | G | C | S | T |
|---|---|---|---|---|
| Ver setores, reservatórios, situação atual, perfis, preventivas e calendário | ✔ | ✔ | ✔ | ✔ |
| Criar/editar setores e reservatórios | ✔ | ✔ | — | — |
| Gerenciar usuários (criar, listar, buscar, editar, inativar, redefinir senha) | ✔ | — | — | — |
| Listar técnicos ativos (para atribuir) | ✔ | ✔ | ✔ | — |
| Abrir e editar solicitação de serviço (SS), atribuir técnico | ✔ | ✔ | ✔ | — |
| Ver SS e OS | todas | todas | todas | só as suas (as outras dão 404) |
| Iniciar SS e registrar a OS | só o técnico responsável pela SS (G/C/S: 403; outro técnico: 404, porque não enxerga a SS) | | | |
| Validar OS (aprovar/reprovar) | — | ✔ | ✔ | — (e quem executou nunca valida) |
| Criar/editar preventiva | ✔ | ✔ | — | — |
| Concluir preventiva | ✔ | ✔ | — | só se for o responsável |
| `GET /exemplo/restrito` (rota de exemplo) | ✔ | ✔ | — | — |

A matriz completa, rota a rota, está em `docs/CONGELAMENTO-API.md`, seção 3, e é testada por `tests/test_seguranca_negativos.py::test_matriz_rbac`.

## 4. Erros

Todo erro vem em JSON. Exemplos reais (dados simulados):

| Código | Quando | Corpo | O que o frontend faz |
|---|---|---|---|
| 401 | sem token, token inválido/expirado, usuário inativo; login errado | `{"detail": "Não autenticado."}` ou, no login, `{"detail": "Login ou senha inválidos."}`; cabeçalho `WWW-Authenticate: Bearer` | Voltar ao login. No login: mensagem genérica (não diga se o e-mail existe). |
| 403 | perfil sem permissão, ou regra por objeto | `{"detail": "Perfil sem permissão para esta operação."}` | "Você não tem permissão". Não tente de novo. |
| 404 | id inexistente, ou fora do que o perfil vê | `{"detail": "Recurso não encontrado."}` | "Não encontrado". |
| 409 | valor único repetido, ou transição de status inválida | `{"detail": "Já existe um setor com este nome."}` | Mostrar o `detail` (mensagens em português, pensadas para o usuário). |
| 413 | corpo acima de 1 MiB | texto `Content Too Large` | Improvável com formulários normais. |
| 422 | validação de corpo, parâmetro ou id | lista em `detail` (abaixo) | Marcar o campo pelo `loc`; traduzir pelo `type`. |
| 429 | login bloqueado | `{"detail": "Muitas tentativas de login. Tente novamente mais tarde."}` + `Retry-After: 300` | Contagem regressiva com o `Retry-After`. |
| 500 | erro inesperado | `{"detail": "Erro interno do servidor."}` | Mensagem genérica; não há detalhe técnico na resposta, de propósito. |

Formato do 422 (exemplo real):

```json
{
  "detail": [
    {"type": "string_too_short", "loc": ["body", "nome_setor"], "msg": "String should have at least 1 character", "ctx": {"min_length": 1}}
  ]
}
```

- `loc` = onde (`body`/`query`/`path` + nome do campo); `type` = o motivo (`string_too_short`, `missing`, `extra_forbidden`, `enum`...); `ctx` = limites.
- **O `msg` vem em inglês** (Pydantic). Traduza pelo `type` no frontend; não exiba o `msg` direto (lacuna c5).
- O 422 **nunca devolve o valor enviado** (de propósito: senha errada não volta na resposta).
- Campo que não existe no contrato dá 422 `extra_forbidden`. Não mande `id`, `status`, `ativo`, `senha_hash` e afins onde o contrato não pede.

## 5. Exemplos (curl, dados simulados)

```bash
API=http://localhost:8000

# Login (e-mail ou matrícula)
curl -s -X POST "$API/auth/login" -H "Content-Type: application/json" \
  -d '{"login": "gerente@exemplo.local", "password": "senha-ficticia-123"}'
```

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.<payload>.<assinatura>",
  "token_type": "bearer",
  "expires_in": 900,
  "user": {"id": 1, "name": "Gerente Simulado", "email": "gerente@exemplo.local", "registration": "G001", "profile_id": 1, "profile_name": "Gerente"}
}
```

```bash
TOKEN="<cole o access_token aqui>"

# Busca de usuários (só Gerente): nome, e-mail ou matrícula, paginado
curl -s "$API/usuarios?q=simulad&page_size=2" -H "Authorization: Bearer $TOKEN"
```

```json
{
  "page": 1, "page_size": 2, "total": 4,
  "items": [
    {"id": 1, "perfil_id": 1, "perfil_nome": "Gerente", "matricula": "G001", "nome_usuario": "Gerente Simulado", "cargo": "Cargo simulado",
     "turno": "Administrativo", "email_usuario": "gerente@exemplo.local", "ativo": true, "criado_em": "2026-12-14T20:02:10"},
    {"id": 2, "perfil_id": 2, "perfil_nome": "Coordenador", "matricula": "C001", "nome_usuario": "Coordenadora Simulada", "cargo": "Cargo simulado",
     "turno": "Administrativo", "email_usuario": "coordenadora@exemplo.local", "ativo": true, "criado_em": "2026-12-14T20:02:10"}
  ]
}
```

```bash
# Reservatórios (qualquer perfil)
curl -s "$API/reservatorios" -H "Authorization: Bearer $TOKEN"
```

```json
{
  "page": 1, "page_size": 20, "total": 1,
  "items": [
    {"id": 1, "setor_id": 1, "tag_ativo": "TQ-SIM-01", "nome_reservatorio": "Reservatório Simulado 1", "capacidade_maxima_litros": 10000.0,
     "nivel_alerta_minimo_pct": 30, "nivel_alerta_maximo_pct": 90, "status_operacional": "Operando", "ultima_atualizacao": "2026-12-14T20:02:10"}
  ]
}
```

```bash
# Abrir solicitação de serviço (G, C ou S)
curl -s -X POST "$API/solicitacoes-servico" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"reservatorio_id": 1, "descricao_problema": "Vazamento simulado na válvula"}'
```

```json
{
  "id": 1, "reservatorio_id": 1, "solicitante_id": 1, "tecnico_responsavel_id": null, "aprovador_id": null,
  "descricao_problema": "Vazamento simulado na válvula", "prioridade": "Média", "tipo_manutencao": "Corretiva",
  "status": "Aberta", "criado_em": "2026-12-14T20:02:11", "atualizado_em": "2026-12-14T20:02:11"
}
```

```bash
# Resto do fluxo da OS
curl -s -X POST "$API/solicitacoes-servico/1/atribuir" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"tecnico_responsavel_id": 4}'                       # G/C/S: Aberta -> Em Análise
curl -s -X POST "$API/solicitacoes-servico/1/iniciar" -H "Authorization: Bearer $TOKEN_DO_TECNICO"   # Em Análise -> Em Execução
curl -s -X POST "$API/solicitacoes-servico/1/ordens-servico" -H "Authorization: Bearer $TOKEN_DO_TECNICO" -H "Content-Type: application/json" \
  -d '{"tipo_manutencao": "Corretiva", "descricao_execucao": "Troca simulada do selo", "pecas_utilizadas": "1 selo (simulado)",
       "data_execucao": "2026-12-14", "hora_inicio": "08:00", "hora_fim": "10:30"}'   # Em Execução -> Aguardando Validação
curl -s -X POST "$API/solicitacoes-servico/1/validar" -H "Authorization: Bearer $TOKEN_DO_SUPERVISOR" -H "Content-Type: application/json" \
  -d '{"aprovado": true}'                                   # Concluída (false: volta para Em Execução)

# Calendário de preventivas (inicio e fim obrigatórios, até 366 dias)
curl -s "$API/preventivas/calendario?inicio=2026-12-01&fim=2026-12-31" -H "Authorization: Bearer $TOKEN"
```

Erros reais do mesmo ambiente:

```text
GET  /setores            (sem token)          -> 401 {"detail": "Não autenticado."}            WWW-Authenticate: Bearer
GET  /usuarios           (token de Técnico)   -> 403 {"detail": "Perfil sem permissão para esta operação."}
GET  /setores/999                             -> 404 {"detail": "Recurso não encontrado."}
POST /setores {"nome_setor": "Setor Simulado A"} (já existe) -> 409 {"detail": "Já existe um setor com este nome."}
POST /setores {"nome_setor": "X", "id_setor": 5}             -> 422 type=extra_forbidden loc=["body","id_setor"]
POST /auth/login (6ª tentativa após 5 falhas pela matrícula C001, agora pelo e-mail da mesma conta)
                                              -> 429 {"detail": "Muitas tentativas de login. Tente novamente mais tarde."}  Retry-After: 300
```

No PowerShell, use `curl.exe` (não o alias `curl`) e troque as aspas simples do `-d` por `"{\"login\": ...}"`, ou use o `/docs`.

## 6. Paginação, filtros e datas

- Listas: `?page=1&page_size=20` (máximo 100) → `{page, page_size, total, items}`. `total` é o total filtrado; a página além do fim vem com `items: []`.
- Filtros por rota (todos opcionais, combináveis):
  - `/usuarios`: `ativo`, `perfil_id`, `q` (1 a 100 caracteres; nome, e-mail ou matrícula; sem diferenciar maiúsculas; `%` e `_` contam como texto). **Sem `ativo`, lista todos** (inclusive inativos).
  - `/reservatorios`: `setor_id`, `status_operacional`, `tag_ativo`.
  - `/solicitacoes-servico`: `status`, `prioridade`, `reservatorio_id`, `tecnico_responsavel_id`.
  - `/ordens-servico`: `reservatorio_id`, `tecnico_executor_id`, `data_inicial`, `data_final`.
  - `/preventivas`: `status`, `reservatorio_id`, `frequencia`, `tecnico_responsavel_id`.
- Datas `AAAA-MM-DD`; horas `HH:MM`; datas-hora ISO 8601 (o servidor grava em UTC).
- Enums (texto exato, com acento): perfis `Gerente`, `Coordenador`, `Supervisor`, `Técnico`; status do reservatório `Operando`, `Em Manutenção`, `Crítico`, `Parado`; prioridade `Baixa`, `Média`, `Alta`, `Crítica`; tipo da SS `Corretiva`, `Preventiva`, `Preditiva`; status da SS `Aberta`, `Em Análise`, `Aguardando Peças`, `Em Execução`, `Aguardando Validação`, `Concluída`; frequência `Semanal`, `Quinzenal`, `Mensal`, `Semestral`, `Anual`; status da preventiva `Agendada`, `Em Execução`, `Concluída`, `Atrasada` (esta só calculada). O valor exato de cada enum está no `docs/openapi.json`.

## 7. Estados da solicitação de serviço

```text
Aberta --atribuir (G/C/S)--> Em Análise --iniciar (técnico responsável)--> Em Execução
   ^ editar (PATCH) só em Aberta/Em Análise      |
                                                 registrar OS (técnico responsável)
                                                 v
               Concluída <--validar aprovado (S/C)-- Aguardando Validação
                                                 |
                       Em Execução <--validar reprovado (S/C)--+
```

Transição fora de ordem: 409 com a explicação no `detail`. "Aguardando Peças" não tem rota (lacuna b18).

## 8. Cabeçalhos e CORS

- Toda resposta traz `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` e `Referrer-Policy: no-referrer`. A API não pode ser aberta dentro de iframe.
- O login e toda resposta a requisição com `Authorization` trazem `Cache-Control: no-store`.
- CORS: só as origens listadas em `CORS_ORIGENS`, sem cookies (o token vai no cabeçalho). Métodos `GET`, `POST`, `PATCH`; cabeçalhos `Authorization` e `Content-Type`; o `Retry-After` é exposto ao JavaScript. **Mandem para o grupo as origens de desenvolvimento e de produção** (pergunta 2).

## 9. Contrato inicial × contrato vigente

Existem **duas versões** do `docs/openapi-inicial.yaml`, por causa da forma como os PRs foram empilhados (lacuna c1):

- **Nesta branch** (e nas S1-B a S3-A): a primeira proposta da S1-A (rotas em inglês: `/users`, `/assets`, `/work-orders`, `/maintenance-plans`). A comparação campo a campo dela com o vigente está em `docs/T04-S3-A-revisao-seguranca.md`, seção 6.
- **Na `main`** (o PR #2 foi mergeado em 2026-12-14): a proposta **0.2.0**, reconciliada com o schema MySQL (rotas em português). Se o frontend foi feito sobre o YAML que vocês têm hoje da S1-A, provavelmente é esta. A comparação com o vigente está abaixo.

### 9.1 Rotas (0.2.0 → vigente)

| Proposta 0.2.0 | Vigente 1.0.0-rc1 | Situação |
|---|---|---|
| health, auth/login, perfis | iguais | igual (o login ganhou 429) |
| usuarios, usuarios/{id} | iguais | igual; parâmetro do caminho chama `id_usuario` (a URL não muda) |
| setores, setores/{id} | iguais | igual (`id_setor`) |
| reservatorios, reservatorios/{id} | iguais | igual (`id_reservatorio`) |
| solicitacoes-servico, solicitacoes-servico/{id} | iguais | igual (`id_ss`) |
| GET ordens-servico, GET ordens-servico/{id} | iguais | igual (`id_os`) |
| POST ordens-servico | POST solicitacoes-servico/{id_ss}/ordens-servico | **movido**: a OS nasce da SS, pelo técnico responsável |
| PATCH ordens-servico/{id} | POST solicitacoes-servico/{id_ss}/validar | **movido**: o aceite técnico é na SS |
| — | POST solicitacoes-servico/{id_ss}/atribuir e .../iniciar | **novo** (fluxo da SS) |
| planos-preventivos, planos-preventivos/{id} | preventivas, preventivas/{id_pmp} | **renomeado** |
| — | GET preventivas/calendario, POST preventivas/{id_pmp}/concluir | **novo** |
| — | GET reservatorios/{id}/situacao-atual, GET tecnicos | **novo** |
| — | GET exemplo/restrito | **novo** (exemplo; lacuna c4) |
| telemetria, telemetria/lote, alarmes, alarmes/{id}, alarmes/{id}/reconhecer | — | **não implementado aqui** (telemetria, Matheus) |
| pecas, pecas/{id} | — | **não implementado aqui** (T05) |

### 9.2 Campos e regras (0.2.0 → vigente)

| Onde | Proposta 0.2.0 | Vigente |
|---|---|---|
| `GET /usuarios` | filtro `turno`; sem `ativo`, lista **só ativos** | sem filtro `turno`; sem `ativo`, lista **todos** (lacuna c3) |
| `GET /usuarios?q=` | nome, e-mail ou matrícula | igual |
| `PATCH /usuarios/{id}` | aceita `matricula` | **não** aceita `matricula` (422) |
| Senha no cadastro (`senha`) | mínimo 6 | mínimo 8, máximo 72 bytes |
| Senha no login (`password`) | mínimo 6 | mínimo 6, máximo 72 |
| Criar SS | aceita `tecnico_responsavel_id` | **não** aceita: atribuir é pelo `POST .../atribuir` |
| Registrar OS | corpo com `solicitacao_id` e `tecnico_executor_id` | sem esses campos: vêm do caminho e do token |
| Criar preventiva | aceita `status` | **não** aceita: nasce `Agendada` |
| Erros | `Error {detail}`, `ValidationErrorBody` | iguais; o 422 não traz o campo `input` |
| Login | — | 429 com `Retry-After` (novo) |
| Respostas de usuário, setor, reservatório, SS, OS e preventiva | — | mesmos nomes de campo da 0.2.0 |

## 10. Contato e mudanças

Qualquer mudança de contrato segue `docs/CONGELAMENTO-API.md`, seção 2: PR, `docs/openapi.json` regenerado e aviso a Juliana, Luiza e Matheus antes do merge. Se o frontend precisar de algo que não está aqui (filtro, campo, rota), abram pedido ao backend. Não contornem pelo banco.
