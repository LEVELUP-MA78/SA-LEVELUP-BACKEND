# Testes do backend (T04-S3-B)

> **Dados SIMULADOS.** Todo teste roda em **SQLite em memória**, criado e descartado a cada teste (`tests/conftest.py`). Nenhum teste conecta ao Aiven, roda `alembic upgrade` ou executa DDL. Não é preciso `.env`: o `conftest.py` remove `DATABASE_URL`/`DB_SSL_CA` do ambiente e gera uma chave JWT aleatória por execução.

## Como rodar

Na raiz do repositório, com o `.venv` já criado (`python -m venv .venv` e `.venv/Scripts/python -m pip install -r requirements.txt`; em Linux/macOS troque `.venv/Scripts/python` por `.venv/bin/python`):

| O quê | Comando | Quantidade / tempo (Windows, Python 3.14) |
|---|---|---|
| Suíte completa | `.venv/Scripts/python -m pytest -q` | 1042 testes, cerca de 1 min |
| Só os essenciais | `.venv/Scripts/python -m pytest -q -m essenciais` | 364 testes, cerca de 30 s |
| Tudo menos os essenciais | `.venv/Scripts/python -m pytest -q -m "not essenciais"` | 678 testes |
| Listar os essenciais sem rodar | `.venv/Scripts/python -m pytest -m essenciais --collect-only -q` | |
| Um arquivo | `.venv/Scripts/python -m pytest -q tests/test_limite_login.py` | |
| Um teste | `.venv/Scripts/python -m pytest -q "tests/test_auth.py::test_login_senha_errada_401"` | |
| OpenAPI em dia (fora do pytest) | `.venv/Scripts/python scripts/exportar_openapi.py --verificar` | sai com 1 se `docs/openapi.json` estiver desatualizado |

- O marker `essenciais` está registrado em `pytest.ini`, com `--strict-markers`: um marker digitado errado é erro de coleta, não passa em silêncio.
- **Antes de abrir ou aprovar um PR:** `pytest -q` completo e `scripts/exportar_openapi.py --verificar`. O `-m essenciais` serve para conferência rápida durante o desenvolvimento e a revisão; não substitui a suíte completa.
- Os números da tabela são desta branch; rota nova entra sozinha nos testes que percorrem `app.routes` e aumenta a contagem.

## Conjunto "essenciais" (marker `essenciais`)

Critério: o mínimo que, se quebrar, compromete o aceite da T04 ("versão estável, testes essenciais passando"). Os testes são marcados com `@pytest.mark.essenciais` no próprio arquivo (o `tests/test_congelamento.py` inteiro, via `pytestmark`).

| Grupo | O que cobre | Testes marcados |
|---|---|---|
| Disponibilidade | `/health` responde e devolve a versão | `test_health.py::test_health_200`, `test_congelamento.py::test_health_devolve_a_versao` |
| Login e JWT | login por e-mail ou matrícula; 401 genérico (senha errada, inexistente, inativo); token sem/ inválido/expirado; algoritmo fixo HS256 com `exp`; chave fraca e expiração acima do teto impedem a subida; inativação vale na hora; perfil do token ignorado | `test_auth.py` (4), `test_rbac.py::test_rota_sem_token_401`, `::test_rota_token_invalido_401`, `::test_rota_token_expirado_401`, `test_seguranca_negativos.py::test_token_invalido_401`, `::test_inativacao_vale_na_hora_para_token_ja_emitido`, `::test_perfil_do_token_e_ignorado_vale_o_do_banco`, `test_config_seguranca.py::test_token_tem_expiracao_e_algoritmo_fixo`, `::test_api_nao_sobe_com_chave_fraca`, `::test_expiracao_acima_do_teto_impede_a_subida` |
| RBAC por perfil | matriz rota × 4 perfis (403 para quem não pode, nunca 403 para quem pode); toda rota protegida exige token; rota nova sem perfil decidido quebra o teste | `test_rbac.py::test_rota_perfil_errado_403`, `::test_rota_perfil_certo_200`, `test_seguranca_negativos.py::test_matriz_rbac` (128), `::test_toda_rota_protegida_exige_token_401`, `::test_matriz_cobre_exatamente_as_rotas_protegidas` |
| CRUD de usuários | criar (sem devolver senha), duplicado 409, obter, listar paginado, busca `q`, atualizar dados e perfil, inativar bloqueia login e token | `test_usuarios.py`: `test_criar_usuario_201_sem_senha_e_com_login`, `test_criar_usuario_duplicado_409`, `test_obter_usuario_200`, `test_listar_usuarios_paginado`, `test_busca_q_por_nome_email_ou_matricula`, `test_atualizar_dados_e_perfil`, `test_inativar_usuario_bloqueia_login_e_token` |
| CRUD de setores e reservatórios | criar, listar, obter, atualizar, duplicado 409, situação atual com a última leitura (simulada) | `test_ativos.py`: `test_criar_setor_201`, `test_listar_obter_atualizar_setor`, `test_setor_duplicado_409`, `test_criar_reservatorio_completo`, `test_listar_e_obter_reservatorios`, `test_atualizar_reservatorio_200`, `test_situacao_atual_ultima_leitura` |
| Fluxo de OS | abrir → atribuir → iniciar → registrar OS → validar (aprovar e reprovar); só o técnico responsável inicia e registra; executor não valida a própria OS; transições inválidas 409; técnico só vê o que é dele | `test_solicitacoes_os.py`: `test_fluxo_completo_ate_concluida`, `test_so_o_tecnico_responsavel_inicia_e_registra`, `test_executor_nao_valida_a_propria_os`, `test_reprovacao_volta_para_em_execucao`, `test_transicoes_invalidas_409`, `test_tecnico_ve_so_o_que_e_dele` |
| Preventiva | criar, calendário expandido e ordenado, concluir avança a próxima data, "Atrasada" calculada e não gravada | `test_preventivas.py`: `test_criar_preventiva_201`, `test_calendario_expande_e_ordena`, `test_concluir_avanca_a_data`, `test_atrasada_calculada_e_nao_gravada` |
| Auditoria | toda escrita tem caso de auditoria; sucesso gera o registro da rota (quem, perfil, ação, entidade, id, UTC, IP); escrita sem token gera registro de rejeição com entidade; todo recurso tem entidade; login registra com login mascarado; nada de segredo ou dado pessoal no log | `test_auditoria_cobertura.py`: `test_toda_escrita_tem_caso_de_auditoria`, `test_escrita_com_sucesso_gera_registro_da_rota` (15), `test_escrita_sem_token_gera_registro_de_rejeicao` (15), `test_todo_recurso_da_api_tem_entidade_na_auditoria`, `test_login_gera_registro` (4), `test_auditoria_sem_segredos_nem_dados_pessoais` |
| Mascaramento | nenhuma leitura devolve senha/hash/segredo; 422 não ecoa o valor enviado; 500 genérico sem stack/SQL; máscara de e-mail e matrícula | `test_mascaramento.py`: `test_toda_leitura_sem_segredos`, `test_422_nao_ecoa_o_valor_enviado`, `test_500_generico_sem_stack_sql_nem_caminho`, `test_mascarar_login_escolhe_pelo_formato` |
| Limite de login | 429 com `Retry-After` e liberação com o tempo; e-mail e matrícula da mesma conta contam juntos; login inexistente bloqueia na mesma contagem (não revela a conta); bloqueado não testa senha | `test_limite_login.py`: `test_login_429_com_retry_after_e_libera_com_o_tempo`, `test_email_e_matricula_da_mesma_conta_contam_juntos` (3), `test_inexistente_bloqueia_com_o_mesmo_numero_de_falhas`, `test_bloqueado_nao_consulta_senha` |
| Cabeçalhos de segurança | valores esperados; toda rota responde com os cabeçalhos; login sem cache; 413 e 500 também | `test_cabecalhos_seguranca.py`: `test_valores_esperados`, `test_toda_rota_responde_com_cabecalhos_sem_token` (34), `test_login_sem_cache` (2), `test_corpo_grande_413_tem_cabecalhos`, `test_erro_500_tem_cabecalhos` |
| Deriva do OpenAPI e congelamento | `docs/openapi.json` igual ao código; toda rota está na especificação; versão igual no código, na OpenAPI e no `/health`; documento de congelamento lista exatamente as rotas; lacunas herdadas todas listadas; documentos avisam que os dados são simulados | `test_openapi.py::test_arquivo_sem_deriva`, `::test_toda_rota_da_api_esta_na_especificacao`, `test_congelamento.py` (todos) |

## Todos os arquivos de teste

| Arquivo | Cobre |
|---|---|
| `tests/conftest.py` | fixtures: SQLite em memória por teste, seeds de perfis e usuários (G001, T001, I001 inativo, N001 ativo NULL, C001, S001), `client`, `auth`, limitador de login novo por teste |
| `tests/apoio.py` | inventário real das rotas (`app.routes`), matriz perfil × rota escrita à mão, corpos válidos, cenário, captura do log de auditoria |
| `test_health.py` | `/health` |
| `test_auth.py` | login por e-mail/matrícula, 401 genérico |
| `test_rbac.py` | rota de exemplo do RBAC: sem token, token inválido/expirado, perfil certo/errado |
| `test_usuarios.py` | CRUD de usuários, técnicos, busca `q`, auditoria de usuários |
| `test_ativos.py` | setores e reservatórios, situação atual |
| `test_solicitacoes_os.py` | solicitação de serviço, OS, validação, perfis |
| `test_preventivas.py` | plano preventivo, calendário, conclusão |
| `test_seguranca_negativos.py` | matriz RBAC, tokens inválidos, injeção, mass assignment, regras por objeto, login com custo constante |
| `test_entrada_invalida.py` | ids fora do intervalo, 404, corpos e parâmetros inválidos, máquina de estados, 413 |
| `test_limite_login.py` | limitador (unidade e rota), conta unificada, configuração |
| `test_auditoria_cobertura.py` | auditoria de toda escrita e do login, registro de reserva com entidade |
| `test_mascaramento.py` | respostas, erros, OpenAPI e configuração sem segredos |
| `test_config_seguranca.py` | chave JWT, expiração e teto, CORS, documentação, SQL só via ORM |
| `test_cabecalhos_seguranca.py` | cabeçalhos de segurança e `Cache-Control` |
| `test_openapi.py` | deriva do `docs/openapi.json` e documentação de cada operação |
| `test_congelamento.py` | versão congelada e coerência dos documentos da S3-B |
| `test_models_*.py`, `test_migration.py` | models espelham o schema do grupo; migration 0001 espelha os models (sem executar nada) |

## Teste de sanidade (os testes pegam regressão?)

Feito na T04-S3-B, antes do commit final, com três regras novas quebradas de propósito, uma de cada vez:

| Quebra | `pytest -m essenciais` | Arquivo do teste |
|---|---|---|
| Sem cabeçalhos de segurança (`build_middleware_stack` sem o `MiddlewareCabecalhosSeguranca`) | 38 falharam | `test_cabecalhos_seguranca.py`: 47 falharam |
| Sem teto do JWT (`maximo=` removido) | 4 falharam | `test_config_seguranca.py`: 4 falharam |
| Limite de login de volta por identificador (`chave_login` ignorando a conta) | 3 falharam | `test_limite_login.py`: 7 falharam |

As quebras foram desfeitas em seguida: o `git diff` ficou vazio.

Para repetir: em `app/main.py`, troque `return MiddlewareCabecalhosSeguranca(super().build_middleware_stack())` por `return super().build_middleware_stack()` (ou tire o `maximo=` de `get_jwt_expire_minutes` em `app/config.py`) e rode `pytest -q -m essenciais`: deve falhar. Desfaça com `git checkout -- app/`.
