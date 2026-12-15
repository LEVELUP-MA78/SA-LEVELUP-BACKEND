# Checklist de revisão e merge dos PRs da T04 (backend)

**Para:** quem for revisar e mergear os PRs do backend da T04.
Este documento não aprova nada: os campos de revisor, data e aceite estão em branco de propósito.

## 0. Situação real dos PRs (atualizada em 2026-12-14, depois das 17:16)

Enquanto a S3-B era feita, os PRs foram mergeados no GitHub (dados lidos do `git fetch`):

| PR | Mergeado por | Quando (-03:00) | Merge em qual branch | Commit do merge |
|---|---|---|---|---|
| #2 S1-A | Juliana Branco | 16:51 | **`main`** | `4154682` |
| #4 S1-B | Juliana Branco | 17:14 | `feature/T04-S1-A-inventario-endpoints` (base do PR, **não** a `main`) | `955a7cf` |
| #6 S2-A | Juliana Branco | 17:15 | `feature/T04-S1-B-auth-base` (base do PR) | `92ba66b` |
| #8 S2-B | Juliana Branco | 17:15 | `feature/T04-S2-A-ativos-usuarios` (base do PR) | `e2bb79e` |
| #10 S3-A | Juliana Branco | 17:16 | `feature/T04-S2-B-os-preventiva` (base do PR) | `1179eae` |

**Consequência:** a `main` tem hoje só a S1-A (documentação). O código da API (S1-B a S3-A) está nas branches de feature, **não na `main`**: os PRs #4 a #10 foram mergeados cada um na branch-base, porque o destino não foi trocado para `main` depois do merge do anterior (lacuna c9). A branch `feature/T04-S2-B-os-preventiva` agora tem o mesmo conteúdo da S3-A.

**Validado localmente (sem push, branch descartável apagada):** `main` atual (`4154682`) + `git merge --no-ff` da S3-B (`feature/T04-S3-B-congelar-api`): **sem conflito, 1042 testes passando**, OpenAPI em dia. A S3-B contém todos os commits de S1-B a S3-A, então um PR dela para a `main` levaria a API inteira. **Qual caminho usar até a `main` é decisão do grupo** (`docs/PERGUNTAS-PARA-O-GRUPO.md`, pergunta 25). As seções 1 a 3 abaixo descrevem a revisão como planejada antes desses merges e continuam valendo como roteiro do que revisar.

> **Dados SIMULADOS.** Todas as validações abaixo rodaram com SQLite em memória e dados fictícios. Nenhum passo conecta ao Aiven, roda `alembic upgrade` ou executa DDL, e nenhum deve fazer isso.

## 1. Simulação do merge da pilha (feita na S3-B, só local, antes dos merges da seção 0)

Branch descartável `scratch/validar-pilha`, criada a partir da `origin/main` da época (`b832a57`), com `git merge --no-ff` de cada PR, na ordem. Em cada passo: `pytest -q` e, quando existe, `python scripts/exportar_openapi.py --verificar`. A branch foi apagada no fim e nunca foi publicada.

| Passo | PR | Ponta mergeada | Conflito? | `pytest -q` | OpenAPI `--verificar` |
|---|---|---|---|---|---|
| 1 | #2 S1-A | `a240657` | não | sem `tests/` (só documentação) | não existe ainda |
| 2 | #4 S1-B | `921d51a` | não | 14 passaram | não existe ainda |
| 3 | #6 S2-A | `bbac343` | não | 111 passaram | não existe ainda |
| 4 | #8 S2-B | `cfe7f9c` | não | 224 passaram | não existe ainda |
| 5 | #10 S3-A | `4e44aeb` | não | 934 passaram | em dia |
| 6 | novo S3-B | branch `feature/T04-S3-B-congelar-api` (tag `api-1.0.0-rc1`) | não | 1042 passaram | em dia |

**Ponto de atenção (lacuna c1):** a pilha **não é linear**. A S1-B partiu de `fb2941f`, o primeiro commit da S1-A, e não da ponta `a240657`. O merge funciona sem conflito, mas a árvore final difere da branch S3-B em três arquivos de documentação que só o `a240657` traz: `docs/openapi-inicial.yaml` (proposta 0.2.0), `docs/T04-S1-A-inventario.md` (reconciliado com o schema MySQL) e `docs/schema-mysql.sql`. Ou seja, depois do merge do #2, a `main` terá a versão reconciliada desses documentos, que os PRs #4 a S3-B nunca "viram". Nada de código é afetado, e o aviso no topo do `openapi-inicial.yaml` continua lá (o merge preserva a edição da S3-A). Só a comparação da seção 6 da S3-A passa a se referir a uma versão anterior. O `docs/HANDOFF-FRONTEND.md`, seção 9, compara o vigente com as duas versões. **Não reescrever histórico para "consertar" isso.**

## 2. Regras para todos os PRs

- **Ordem de merge:** #2 → #4 → #6 → #8 → #10 → S3-B. Não pular, não inverter.
- **Depois de cada merge, mudar o destino (base) do próximo PR para `main`.** No GitHub: abrir o próximo PR → "Edit" ao lado do título → trocar a base para `main`. Conferir que o diff mostrado passa a ter só os commits daquele PR.
- **Tipo de merge: "Create a merge commit".** Não usar "Squash and merge" nem "Rebase and merge" nesta pilha: os PRs seguintes contêm os commits dos anteriores, e um squash faria esses commits reaparecerem no diff dos próximos PRs, ou até conflitarem.
- Tirar de Draft ("Ready for review") só o PR que vai ser revisado agora.
- **Nunca** rodar `alembic upgrade` no Aiven (a migration 0001 é documentação; ver #4). Nunca commitar `.env`, certificado (`*.pem`) ou senha.
- Validação comum, na branch do PR, com o `.venv` (sem `.env`, sem banco):

  ```bash
  git fetch origin && git switch <branch-do-PR> && git pull --ff-only
  .venv/Scripts/python -m pytest -q
  .venv/Scripts/python scripts/exportar_openapi.py --verificar    # a partir do #10
  git ls-files | grep -iE '(^|/)\.env$|\.pem$' || echo "ok: sem .env nem certificado versionado"
  ```

## 3. PR por PR

### PR #2 · T04-S1-A · Inventário de endpoints e contratos

| Campo | Valor |
|---|---|
| Branch | `feature/T04-S1-A-inventario-endpoints` (ponta `a240657`) |
| Destino | `main` |
| Conteúdo | Só documentação: `docs/T04-S1-A-inventario.md`, `docs/openapi-inicial.yaml` (proposta 0.2.0), `docs/schema-mysql.sql` |

**O que revisar**
- [ ] O inventário e o contrato inicial batem com o schema MySQL do grupo (`docs/schema-mysql.sql` é cópia de referência, não é executado).
- [ ] A divisão de módulos com a T05 (telemetria, estoque, BI) está correta.
- [ ] O `openapi-inicial.yaml` é **proposta**: o contrato vigente é o `docs/openapi.json`, que chega no #10.

**Comando para validar:** sem testes neste PR. `git diff --stat origin/main...origin/feature/T04-S1-A-inventario-endpoints` (só `docs/`).

**Riscos conhecidos:** lacuna c1 (estes três arquivos não aparecem nos PRs seguintes; ver seção 1). `schema-mysql.sql` é cópia do script do grupo: se o grupo mudar o script, esta cópia fica desatualizada.

| Revisor | Data | Aceite (aprovado / pedir mudanças) | Observações |
|---|---|---|---|
| | | | |

### PR #4 · T04-S1-B · Esqueleto FastAPI, login JWT e RBAC básico

| Campo | Valor |
|---|---|
| Branch | `feature/T04-S1-B-auth-base` (ponta `921d51a`) |
| Destino | hoje, a branch da S1-A (confirmar no GitHub); **depois do merge do #2, mudar para `main`** |
| Conteúdo | `app/` (config, database, models, security, deps, rotas `health`, `auth`, `exemplo`), `alembic/` (migration 0001), `tests/` (14), `requirements.txt`, `pytest.ini` |

**O que revisar**
- [ ] Nenhum segredo com valor padrão em `app/config.py`; `.env.example` sem valores reais.
- [ ] Login com bcrypt e 401 genérico; JWT HS256 com `exp`.
- [ ] `require_perfis` lê o perfil do banco, não do token.
- [ ] A migration `alembic/versions/0001_criar_perfis_usuarios.py` diz no topo que é só documentação e **não deve ser executada no Aiven**.
- [ ] Dependências fixadas em `requirements.txt` (versões exatas).

**Comando para validar:** `.venv/Scripts/python -m pytest -q` → 14 passando (na simulação).

**Riscos conhecidos:** alguém rodar `alembic upgrade` no Aiven (falharia com "table already exists", ou criaria tabelas num banco vazio); nomes de perfil fixos no código (lacuna b1). Endurecimentos posteriores (limite de login, chave forte) só chegam no #10.

| Revisor | Data | Aceite (aprovado / pedir mudanças) | Observações |
|---|---|---|---|
| | | | |

### PR #6 · T04-S2-A · CRUD de usuários, setores e reservatórios

| Campo | Valor |
|---|---|
| Branch | `feature/T04-S2-A-ativos-usuarios` (ponta `bbac343`) |
| Destino | hoje, a branch da S1-B (confirmar); **depois do merge do #4, mudar para `main`** |
| Conteúdo | rotas `usuarios`, `tecnicos`, `setores`, `reservatorios` (+ `situacao-atual`), `perfis`; paginação; auditoria provisória em log; testes |

**O que revisar**
- [ ] Usuários só para Gerente; não há DELETE (inativação por PATCH, por causa do `ON DELETE CASCADE`, lacuna b13).
- [ ] Senha nunca sai da API; e-mail e matrícula únicos (409).
- [ ] `situacao-atual` só lê `leituras_telemetria` (dados simulados), não grava.
- [ ] Inativação de reservatório provisória como `Parado` (lacuna b3).

**Comando para validar:** `.venv/Scripts/python -m pytest -q` → 111 passando (na simulação, acumulado com #2 e #4).

**Riscos conhecidos:** b1, b3, b5 (último Gerente), b13. Auditoria ainda só em log (b2).

| Revisor | Data | Aceite (aprovado / pedir mudanças) | Observações |
|---|---|---|---|
| | | | |

### PR #8 · T04-S2-B · Fluxo de OS e preventiva

| Campo | Valor |
|---|---|
| Branch | `feature/T04-S2-B-os-preventiva` (ponta `cfe7f9c`) |
| Destino | hoje, a branch da S2-A (confirmar); **depois do merge do #6, mudar para `main`** |
| Conteúdo | solicitações de serviço (máquina de estados), registro de OS, validação (aceite técnico), preventivas, calendário e conclusão |

**O que revisar**
- [ ] Transições da SS: Aberta → Em Análise → Em Execução → Aguardando Validação → Concluída (ou volta para Em Execução), 409 fora de ordem.
- [ ] Só o técnico responsável inicia e registra a OS; quem executou não valida.
- [ ] `Atrasada` é calculada, nunca gravada; calendário com janela de até 366 dias.
- [ ] Técnico só enxerga as SS e OS dele (404 nas outras).

**Comando para validar:** `.venv/Scripts/python -m pytest -q` → 224 passando (na simulação).

**Riscos conhecidos:** b6 (Anual × RN-016), b8 (Emergencial), b9 (meia-noite), b18 (Aguardando Peças sem rota), a4/b4 (`observacao` não gravada).

| Revisor | Data | Aceite (aprovado / pedir mudanças) | Observações |
|---|---|---|---|
| | | | |

### PR #10 · T04-S3-A · Revisão de segurança, auditoria, mascaramento e OpenAPI

| Campo | Valor |
|---|---|
| Branch | `feature/T04-S3-A-seguranca-revisao` (ponta `4e44aeb`) |
| Destino | hoje, a branch da S2-B (confirmar); **depois do merge do #8, mudar para `main`** |
| Conteúdo | testes negativos (matriz RBAC, injeção, mass assignment), limite de login (429), auditoria de toda escrita e do login, mascaramento, configuração segura na subida, CORS por variável, `docs/openapi.json` gerado com teste de deriva, `docs/T04-S3-A-revisao-seguranca.md` |

**O que revisar**
- [ ] `docs/T04-S3-A-revisao-seguranca.md`: achados, correções e lacunas. **Precisa da validação da Juliana** (dependência da S3-B, lacuna c6).
- [ ] A API não sobe com chave JWT fraca, CORS `*` ou valores inválidos.
- [ ] Nenhuma resposta ou log contém senha, hash, token ou dado pessoal em claro.
- [ ] `docs/openapi.json` em dia (`--verificar`).

**Comando para validar:** `.venv/Scripts/python -m pytest -q` → 934 passando (na simulação); `.venv/Scripts/python scripts/exportar_openapi.py --verificar`.

**Riscos conhecidos:** b2, b7, b15, b16, b17, b19 (decisões de deploy e de schema). A suíte leva cerca de 3 min nesta branch (a S3-B reduz para cerca de 1 min).

| Revisor | Data | Aceite (aprovado / pedir mudanças) | Observações |
|---|---|---|---|
| | | | |

### PR novo · T04-S3-B · Congelar API 1.0.0-rc1 (ainda não aberto)

| Campo | Valor |
|---|---|
| Branch | `feature/T04-S3-B-congelar-api` (tag local `api-1.0.0-rc1` no commit final) |
| Destino | planejado: a branch da S3-A e depois a `main`. **Com a situação da seção 0, o destino é decisão do grupo** (pergunta 25); o merge direto na `main` atual foi validado localmente sem conflito. |
| Conteúdo | lacunas de código a1, a2, a3, a5 e a6 fechadas com testes; marker `essenciais`; `API_VERSION = 1.0.0-rc1`; documentos `CONGELAMENTO-API`, `LACUNAS-T04`, `HANDOFF-FRONTEND`, `TESTES`, `PERGUNTAS-PARA-O-GRUPO` e este checklist |

**O que revisar**
- [ ] Mudanças de contrato desta etapa (todas compatíveis): `GET /usuarios?q=` novo; versão `1.0.0-rc1`; textos do 429 e da descrição. Conferir no diff do `docs/openapi.json`.
- [ ] Cabeçalhos de segurança em toda resposta (`app/cabecalhos_seguranca.py` e `_AppComCabecalhos` em `app/main.py`).
- [ ] Limite de login por conta (e-mail e matrícula juntos), sem revelar se a conta existe (`app/limite_login.py`, `app/routers/auth.py`).
- [ ] `JWT_EXPIRE_MINUTES` com teto 60 (`app/config.py`).
- [ ] Registro de reserva da auditoria com entidade (`app/auditoria.py`).
- [ ] `docs/LACUNAS-T04.md` completo e sem nenhuma decisão do grupo implementada.
- [ ] `docs/HANDOFF-FRONTEND.md` revisado pela Juliana e pela Luiza.

**Comando para validar:**

```bash
.venv/Scripts/python -m pytest -q                  # completo
.venv/Scripts/python -m pytest -q -m essenciais    # conjunto essencial
.venv/Scripts/python scripts/exportar_openapi.py --verificar
```

**Riscos conhecidos:** c1 a c8 em `docs/LACUNAS-T04.md`; versão é `rc1` até a validação da Juliana (c6). O teto de 60 min no JWT pode ser apertado demais sem refresh token (pergunta ao grupo).

| Revisor | Data | Aceite (aprovado / pedir mudanças) | Observações |
|---|---|---|---|
| | | | |

## 4. Depois do último merge

- [ ] `main` com `pytest -q` passando e `scripts/exportar_openapi.py --verificar` em dia.
- [ ] Validação da Juliana registrada; então decidir entre manter `1.0.0-rc1` ou publicar `1.0.0` (PR que sobe `API_VERSION` e regenera a OpenAPI) e, só então, publicar a tag.
- [ ] PR pequeno para atualizar a referência da seção 6 da S3-A ao `openapi-inicial.yaml` 0.2.0 (lacuna c1), se o grupo quiser.
