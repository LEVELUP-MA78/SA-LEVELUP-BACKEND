# SA-LEVELUP-BACKEND

## 1. O que é

API do backend do sistema de manutenção de reservatórios (LEVELUP-MA78 / THAF 2.0), feita com **FastAPI + SQLAlchemy**.

- Autenticação por JWT (`POST /auth/login`); autorização pelos perfis **Gerente, Coordenador, Supervisor e Técnico**.
- Versão congelada: **`1.0.0-rc1`** (regras de mudança em `docs/CONGELAMENTO-API.md`).
- **Dados SIMULADOS.** Os exemplos da documentação e os testes usam dados fictícios (SQLite em memória). A API não envia comandos físicos.

## 2. Estado do repositório (estado atual)

- O código da API está na branch **`feature/T04-S3-B-congelar-api`** (PR #13, em Draft).
- A `main` ainda **não** tem a API: lacuna c9 em `docs/LACUNAS-T04.md`.
- Banco: este código usa MySQL (Aiven, via PyMySQL). O grupo informou que o banco oficial é PostgreSQL e que o backend final combinará este código com o LevelUp da Juliana; a divisão ainda está sendo fechada.

## 3. Requisitos

- **Python 3.11 ou mais novo** (mínimo exigido pelo FastAPI, SQLAlchemy e uvicorn fixados no `requirements.txt`; testado com 3.14).
- **Git**.

## 4. Instalação

Os comandos usam o Python do `.venv` diretamente, sem ativar o ambiente.

**Windows (PowerShell ou Git Bash):**

```bash
git clone https://github.com/LEVELUP-MA78/SA-LEVELUP-BACKEND.git
cd SA-LEVELUP-BACKEND
git checkout feature/T04-S3-B-congelar-api
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
```

**Linux/macOS:**

```bash
git clone https://github.com/LEVELUP-MA78/SA-LEVELUP-BACKEND.git
cd SA-LEVELUP-BACKEND
git checkout feature/T04-S3-B-congelar-api
python -m venv .venv          # se o sistema só tiver "python3", use python3
.venv/bin/python -m pip install -r requirements.txt
```

## 5. Testes

**Não precisam de banco nem de `.env`**: tudo roda em SQLite em memória, e o `tests/conftest.py` gera uma chave JWT aleatória por execução. Detalhes em `docs/TESTES.md`.

No Linux/macOS, troque `.venv/Scripts/python` por `.venv/bin/python`.

| O quê | Comando | Resultado esperado |
|---|---|---|
| Suíte completa | `.venv/Scripts/python -m pytest -q` | 1042 testes passando |
| Só os essenciais | `.venv/Scripts/python -m pytest -q -m essenciais` | 364 testes passando |
| OpenAPI em dia | `.venv/Scripts/python scripts/exportar_openapi.py --verificar` | mensagem "... está em dia." (sai com 1 se estiver desatualizado) |

Antes de abrir ou aprovar um PR: suíte completa e `--verificar`.

## 6. Rodar a API

No Windows, use o **Git Bash** para subir a API (o PowerShell fica só para instalação e testes).

1. Copie o modelo e preencha o `.env` **só na sua máquina** (ele nunca é versionado):

   ```bash
   cp .env.example .env
   ```

   Variáveis (os valores e as explicações estão no próprio `.env.example`):

   | Variável | Observação |
   |---|---|
   | `DATABASE_URL` | Conexão com o banco. Peça a quem cuida do banco. |
   | `DB_SSL_CA` | Caminho do certificado CA, guardado **fora** do repositório. |
   | `JWT_SECRET_KEY` | Gere a sua; chave curta ou de exemplo impede a API de subir. |
   | `JWT_EXPIRE_MINUTES` | Padrão 15, máximo 60. |
   | `LOGIN_MAX_FALHAS` | Padrão 5. |
   | `LOGIN_JANELA_SEGUNDOS` | Padrão 300. |
   | `CORS_ORIGENS` | Origem do frontend; sem ela o navegador bloqueia as chamadas. |
   | `API_DOCS_HABILITADA` | `true` expõe `/docs`; recomendado `false` fora do desenvolvimento. |

2. Carregue o `.env` no ambiente (o projeto **não** usa python-dotenv) e suba com o uvicorn:

   ```bash
   set -a; source .env; set +a
   .venv/Scripts/python -m uvicorn app.main:app --reload --port 8000    # Linux/macOS: .venv/bin/python
   ```

3. Documentação interativa: `http://localhost:8000/docs` (com `API_DOCS_HABILITADA=true`).

## 7. Documentação

| Arquivo | O que traz |
|---|---|
| `docs/openapi.json` | Contrato vigente da API (1.0.0-rc1), gerado do código por `scripts/exportar_openapi.py`. |
| `docs/CONGELAMENTO-API.md` | Versão congelada, lista de rotas, matriz de perfis e regras para mudar o contrato. |
| `docs/HANDOFF-FRONTEND.md` | Guia para o frontend: rodar a API, login, perfis, erros e exemplos. |
| `docs/LACUNAS-T04.md` | Lacunas abertas do backend, com impacto e responsável. |
| `docs/PERGUNTAS-PARA-O-GRUPO.md` | Decisões pendentes, com quem responde cada uma. |
| `docs/TESTES.md` | Como rodar os testes, conjunto "essenciais" e o que cada arquivo cobre. |
| `docs/CHECKLIST-REVISAO-PRS.md` | Situação dos PRs da T04 e checklist de revisão e merge. |
| `docs/T04-S3-A-revisao-seguranca.md` | Revisão de endpoints e segurança (testes negativos, auditoria, mascaramento). |
| `docs/T04-S1-A-inventario.md` | **Histórico.** Inventário inicial de endpoints e contratos (T04-S1-A). |
| `docs/openapi-inicial.yaml` | **Histórico.** Contrato inicial da T04-S1-A; diverge do implementado. O vigente é o `openapi.json`. |

## 8. Segurança

- **Nunca versione o `.env`** nem certificados (`*.pem`); o `.gitignore` já ignora os dois. Só o `.env.example`, sem valores reais, é versionado.
- **Senha de banco não vai em chat, issue ou PR.**
- A API se recusa a subir com configuração insegura (chave JWT fraca, expiração acima de 60 min, `CORS_ORIGENS=*`).

## 9. Referências

- FastAPI: https://fastapi.tiangolo.com/
- SQLAlchemy: https://docs.sqlalchemy.org/
- pytest: https://docs.pytest.org/
- Repositório: https://github.com/LEVELUP-MA78/SA-LEVELUP-BACKEND
- Notion do projeto (Backlog mestre): https://app.notion.com/p/428f69f1ed068101a9cac4a3cdc381d7
