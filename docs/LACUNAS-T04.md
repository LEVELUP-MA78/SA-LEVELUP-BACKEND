# T04 · Lista explícita de lacunas (backend)

| Campo | Valor |
|---|---|
| Etapa | T04-S3-B (congelar API e aprovar PRs) |
| Versão da API | `1.0.0-rc1` (ver `docs/CONGELAMENTO-API.md`) |
| Origem | `docs/T04-S3-A-revisao-seguranca.md`, seção 4 (6 lacunas de código + 19 que dependem do grupo), atualizada nesta etapa, mais as lacunas novas encontradas na S3-B (`c1` a `c9`) |
| Data | 2026-12-14 |

> **Dados SIMULADOS.** Tudo o que foi verificado aqui rodou em SQLite em memória, com dados simulados. Nenhuma lacuna foi testada contra o banco do Aiven, e nenhuma DDL foi executada. Os itens que dependem do schema ficam abertos até o grupo decidir.

Esta é a "lista explícita de lacunas" do critério de aceite da T04. **Nenhum item com tipo "decisão do grupo" foi implementado**: eles só estão listados, com quem decide e o impacto. As perguntas correspondentes estão em `docs/PERGUNTAS-PARA-O-GRUPO.md`.

**Legenda.** Gravidade: **alta** (quebra regra de negócio ou segurança relevante), **média** (risco real, mas com contorno), **baixa** (incômodo, ou risco pequeno). Tipo: **código** (resolve-se só no backend), **decisão do grupo** (depende de schema, regra de negócio ou deploy), **processo** (revisão, merge, documentação). Status: **corrigido** (com teste), **aberto** (com motivo).

## Resumo

| | Total | Corrigidas | Abertas |
|---|---|---|---|
| (a) Só de código, herdadas da S3-A | 6 | 5 | 1 (depende de b4) |
| (b) Decisão do grupo, herdadas da S3-A | 19 | 0 | 19 |
| (c) Novas na S3-B | 9 | 0 | 9 |

## (a) Lacunas só de código (herdadas da S3-A)

| id | Descrição | Gravidade | Tipo | Quem decide | Impacto se não resolver | Status |
|---|---|---|---|---|---|---|
| a1 | Limite de login: e-mail e matrícula da mesma conta contavam separado (dobrava as tentativas). | baixa | código | — | O atacante tinha 2× as tentativas por conta. | **Corrigido**: chave `conta:<id>` + IP; login inexistente bloqueia na mesma contagem, então o 429 não revela a conta. `tests/test_limite_login.py` (`test_email_e_matricula_da_mesma_conta_contam_juntos`, `test_inexistente_bloqueia_com_o_mesmo_numero_de_falhas`). Risco residual em c7. |
| a2 | `JWT_EXPIRE_MINUTES` sem teto. | média | código | — | Token vazado valeria horas ou dias (não há revogação, ver b7). | **Corrigido**: teto de 60 min; acima disso a API não sobe, com a mensagem `JWT_EXPIRE_MINUTES deve ser no máximo 60.` `tests/test_config_seguranca.py` (`test_expiracao_acima_do_teto_impede_a_subida`). Subir o teto é pergunta ao grupo (b7). |
| a3 | Registro de reserva da auditoria usava o caminho HTTP como `alvo`. | baixa | código | — | A futura `logs_auditoria` misturaria entidade e caminho na mesma coluna. | **Corrigido**: `alvo` = entidade (a mesma das rotas: `usuario`, `setor`...), `alvo_id` = id do caminho, caminho completo em `rota`. `tests/test_auditoria_cobertura.py` (`test_escrita_sem_token_gera_registro_de_rejeicao`, `test_todo_recurso_da_api_tem_entidade_na_auditoria`). A proposta de DDL ganha a coluna opcional `rota`. |
| a4 | `observacao` da validação é aceita, mas não é gravada (não há coluna). | baixa | código (depende de b4) | Tauani (b4) | O motivo da reprovação de uma OS se perde. | **Aberto**: depende da coluna no schema (b4). Não foi feito nada no código. |
| a5 | Não havia busca textual `q` como no contrato inicial. | baixa | código | — | O frontend teria que baixar todas as páginas para achar um usuário. | **Corrigido**: `GET /usuarios?q=` (nome, e-mail ou matrícula; sem diferenciar maiúsculas; `%` e `_` literais; 1 a 100 caracteres). `tests/test_usuarios.py` (`test_busca_q_*`), injeção em `test_seguranca_negativos.py::test_injecao_em_filtros`. |
| a6 | Sem cabeçalhos de segurança HTTP. | baixa | código | — | Resposta JSON interpretável como HTML por navegador antigo, `/docs` embutível em iframe, token em cache. | **Corrigido**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` em toda resposta (inclusive 413 e 500), `Cache-Control: no-store` no `/auth/*` e em toda requisição com `Authorization`. `tests/test_cabecalhos_seguranca.py`. HSTS e CSP ficam em c2. |

## (b) Lacunas que dependem de decisão do grupo (herdadas da S3-A)

| id | Descrição | Gravidade | Tipo | Quem decide | Impacto se não resolver | Status |
|---|---|---|---|---|---|---|
| b1 | Nomes dos perfis: o código usa Gerente/Coordenador/Supervisor/Técnico; a RN-002 cita Administrador, Gestor, Supervisor e Serviço Automatizado. | alta | decisão do grupo | grupo | Se a tabela `perfis` do Aiven tiver outros nomes, o login funciona, mas o RBAC nega (403) ou libera errado: a matriz inteira depende desses nomes. | Aberto |
| b2 | Não há tabela `logs_auditoria` imutável (RN-003); a auditoria vai para o log da aplicação. | alta | decisão do grupo | Tauani | RN-003 não é cumprida: o log pode ser apagado ou alterado. | Aberto. DDL proposto (não executado) em `docs/T04-S3-A-revisao-seguranca.md`, seção 4, com a coluna `rota` nova (a3). |
| b3 | `reservatorios` sem coluna `ativo`; inativação provisória = `status_operacional='Parado'`. | média | decisão do grupo | Tauani | "Parado" mistura parada operacional com desativação do cadastro. | Aberto |
| b4 | Coluna para `observacao` da validação. | baixa | decisão do grupo | Tauani | Ver a4. | Aberto |
| b5 | Regra "ao menos um Gerente ativo": hoje o Gerente só não inativa a si mesmo. | média | decisão do grupo | grupo | Um Gerente pode inativar o último outro Gerente ou trocar o próprio perfil e deixar o sistema sem administrador (correção só pelo banco). | Aberto |
| b6 | Frequência `Anual` vs RN-016 (água potável: no máximo semestral); o schema não diz se o reservatório é de água potável. | média | decisão do grupo | grupo / Tauani | Plano anual pode ser cadastrado para água potável, contra a RN-016. | Aberto |
| b7 | Sem revogação de token (logout) nem refresh token. | média | decisão do grupo | grupo | O token vale até expirar (15 min, no máximo 60). O logout do frontend só apaga o token do lado do cliente. Com teto de 60 min, o usuário refaz o login ao menos a cada hora. | Aberto |
| b8 | Tipo de manutenção "Emergencial" ausente dos enums. | média | decisão do grupo | grupo / Tauani | "Emergencial" responde 422; emergências entram como Corretiva + prioridade Crítica. | Aberto |
| b9 | OS atravessando a meia-noite: `hora_fim < hora_inicio` é recusado. | baixa | decisão do grupo | grupo / Tauani | Turno da noite precisa registrar duas OS ou ajustar o horário. | Aberto |
| b10 | RN-007/RN-008 dependem da telemetria (ingestão e leituras). | média | decisão do grupo | Matheus | A situação atual do reservatório só mostra o que estiver em `leituras_telemetria` (hoje, simulado). | Aberto |
| b11 | O trigger `trg_alerta_nivel_reservatorio` usa limites fixos, não os do reservatório, e pode duplicar alarmes. | média | decisão do grupo | Tauani / Matheus | Alarme fora do limite configurado; alarmes repetidos. Não reproduzível no SQLite dos testes. | Aberto |
| b12 | Ingestão de telemetria não idempotente. | média | decisão do grupo | Matheus | Reenvio duplica leituras e alarmes. | Aberto |
| b13 | `ON DELETE CASCADE` em `solicitacoes_servico.solicitante_id`. | média | decisão do grupo | Tauani | Apagar um usuário direto no banco apaga as solicitações dele (a API não tem DELETE). Sugestão: `RESTRICT`. | Aberto |
| b14 | Senhas SHA-256 legadas retornam 401 (não são bcrypt). | média | decisão do grupo | grupo | Usuários legados não entram até o Gerente redefinir a senha (já possível pelo `PATCH /usuarios/{id}`). | Aberto |
| b15 | Limite de login por processo: com vários workers, cada um conta separado; reinicia com o servidor. | média | decisão do grupo | grupo (deploy) | Com N workers, o atacante tem até N× as tentativas. Compartilhar exige Redis ou tabela (dependência ou schema novo). | Aberto |
| b16 | IP atrás de proxy: auditoria e limite de login usam o IP da conexão. | média | decisão do grupo | grupo (deploy) | Atrás de proxy, todos aparecem com o IP do proxy: a auditoria perde a origem, e 5 senhas erradas de qualquer pessoa bloqueiam a conta para todos por 5 minutos (bloqueio da conta de terceiros). | Aberto |
| b17 | IP é dado pessoal (LGPD): falta definir a retenção dos logs. | média | decisão do grupo | grupo | Logs guardados sem prazo definido. | Aberto |
| b18 | Status "Aguardando Peças" sem rota. | baixa | decisão do grupo | grupo | Uma SS nesse status (gravada direto no banco) fica parada: nenhuma rota a move (409). | Aberto |
| b19 | Exposição de `/docs` em produção e origens do CORS. | média | decisão do grupo | grupo (deploy) / Juliana | Sem `CORS_ORIGENS`, o frontend em outra origem não consegue chamar a API. `/docs` ligada expõe o mapa da API. | Aberto |

## (c) Lacunas novas encontradas na S3-B

| id | Descrição | Gravidade | Tipo | Quem decide | Impacto se não resolver | Status |
|---|---|---|---|---|---|---|
| c1 | **Pilha de PRs não linear.** O commit `a240657` da S1-A (PR #2, "reconciliar inventário e OpenAPI com schema MySQL") não está na linha S1-B → S3-B, que partiu do commit anterior (`fb2941f`). A simulação dos merges não teve conflito e todos os testes passaram, mas depois do merge do #2 a `main` terá `docs/openapi-inicial.yaml` na versão 0.2.0 (rotas em português), `docs/T04-S1-A-inventario.md` reconciliado e `docs/schema-mysql.sql`, que as branches S1-B a S3-B não têm. O aviso no topo do `openapi-inicial.yaml` e a seção 6 da S3-A comparam com a versão anterior (`/users`, `/assets`...). | baixa | processo | grupo (revisores) | Quem ler a `main` depois do merge encontra uma comparação desatualizada. O `docs/HANDOFF-FRONTEND.md` já compara o vigente com as duas versões. | Aberto: documentado; sem reescrever histórico. Depois do merge da pilha, um PR pequeno pode atualizar a referência da seção 6. |
| c2 | `Strict-Transport-Security` (HSTS) e `Content-Security-Policy` não aplicados. | baixa | decisão do grupo | grupo (deploy) | Sem HSTS, o primeiro acesso pode ir por HTTP. A CSP quebraria a `/docs` (Swagger UI vem de CDN). HSTS só faz sentido com HTTPS no proxy. | Aberto |
| c3 | Diferenças em relação ao contrato inicial 0.2.0 que não foram implementadas: filtro `turno` em `/usuarios`; padrão de `ativo` (proposta: só ativos; vigente: todos); matrícula editável no PATCH de usuário (vigente: não); `tecnico_responsavel_id` na criação da SS (vigente: só por `/atribuir`); `status` na criação da preventiva (vigente: sempre Agendada). | baixa | decisão do grupo | Juliana | O frontend feito sobre a proposta 0.2.0 precisa se ajustar (lista completa no handoff, seção 9). | Aberto: o vigente está congelado como está. |
| c4 | A rota de exemplo `GET /exemplo/restrito` está no contrato congelado. | baixa | decisão do grupo | Juliana / grupo | Nenhum, além de ruído no contrato. Removê-la é mudança de contrato (PR + regenerar OpenAPI + aviso). | Aberto |
| c5 | Mensagens de validação (422) vêm em inglês, do Pydantic (ex.: `String should have at least 1 character`). | baixa | decisão do grupo | Juliana | O frontend não deve exibir o `msg` direto ao usuário: deve traduzir pelo `type` e pelo `loc`. | Aberto |
| c6 | Validação da revisão da S3-A pela responsável da frente (Juliana) ainda pendente; é dependência da S3-B. | média | processo | Juliana | A versão fica como `rc1` (candidata) até a validação e o merge dos PRs; só então vira `1.0.0`. | Aberto |
| c7 | Risco residual de a1: quem já conhece o e-mail de uma conta e aceita se bloquear pode descobrir se uma matrícula é da mesma conta (o contador é compartilhado). | baixa | código | grupo | Revela a associação e-mail ↔ matrícula, não a existência da conta. Custa ao atacante bloquear a própria tentativa por 5 minutos. | Aberto: risco aceito e documentado (unificar a chave exige isso). |
| c8 | Os testes emitem `StarletteDeprecationWarning` (o `TestClient` pede o pacote `httpx2`). | baixa | decisão do grupo | grupo | Nenhum hoje. Uma versão futura do Starlette pode exigir o pacote novo para rodar os testes. Não foi instalado: dependência nova precisa de aprovação. | Aberto |
| c9 | **Código da API fora da `main`.** Durante a S3-B, o PR #2 foi mergeado na `main` (`4154682`), mas os PRs #4, #6, #8 e #10 foram mergeados cada um na branch-base dele (S1-A, S1-B, S2-A, S2-B), e não na `main`. Hoje a `main` só tem a documentação da S1-A. | alta | processo | Juliana / grupo | Quem usar a `main` (frontend, deploy) não encontra a API. | Aberto. Validado localmente: a S3-B entra na `main` atual sem conflito, com 1042 testes passando. O caminho (PR da S3-B direto para a `main`, ou outro) é decisão do grupo: pergunta 25. |
