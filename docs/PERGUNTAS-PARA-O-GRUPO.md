# Perguntas para o grupo (decisões pendentes do backend, T04)

**Para:** Juliana, Luiza, Matheus, Tauani e o grupo. Cada pergunta diz quem responde e a lacuna correspondente em `docs/LACUNAS-T04.md`. Respostas curtas bastam: "sim", "não" ou a opção escolhida.

> **Dados SIMULADOS.** Nada aqui foi conferido no banco do Aiven. As respostas que mexem no schema (tabela, coluna, trigger) são para quem cuida do banco aplicar. O backend **não** executa DDL.

Enquanto não houver resposta, o backend segue como está hoje (coluna "Se ninguém responder").

## Juliana (frente) e Luiza (frontend)

| # | Pergunta | Lacuna | Se ninguém responder |
|---|---|---|---|
| 1 | Juliana: você valida a revisão de segurança da S3-A (`docs/T04-S3-A-revisao-seguranca.md`)? Algum ponto a mudar antes do congelamento? | c6 | A versão fica `1.0.0-rc1` e não vira `1.0.0`. |
| 2 | Quais origens o frontend usa em desenvolvimento e em produção (para `CORS_ORIGENS`)? Ex.: `http://localhost:5173`. | b19 | Sem CORS: o navegador bloqueia as chamadas vindas de outra origem. |
| 3 | O frontend precisa de algum item da proposta 0.2.0 que não foi implementado: filtro `turno` em `/usuarios`, `/usuarios` listar só ativos por padrão, editar matrícula, escolher técnico já na criação da SS, `status` na criação da preventiva? | c3 | Fica como o contrato vigente (handoff, seção 9.2). |
| 4 | As mensagens de validação (422) vêm em inglês. O frontend traduz pelo `type` ou vocês querem o `msg` em português no backend? | c5 | O frontend traduz pelo `type`. |
| 5 | Podemos remover a rota de exemplo `GET /exemplo/restrito` do contrato? | c4 | Fica (sem uso, sem risco). |

## Tauani (banco)

| # | Pergunta | Lacuna | Se ninguém responder |
|---|---|---|---|
| 6 | Criamos a tabela `logs_auditoria` somente-inserção (DDL proposto na S3-A, seção 4, mais a coluna `rota`)? | b2 | Auditoria só no log da aplicação (RN-003 não cumprida). |
| 7 | Adicionamos a coluna `ativo` em `reservatorios`? | b3 | Inativação continua como `status_operacional = Parado`. |
| 8 | Onde gravar a `observacao` da validação (coluna nova em `solicitacoes_servico` ou em `ordens_servico`)? | b4 / a4 | A observação é aceita, mas não é gravada. |
| 9 | Trocamos `ON DELETE CASCADE` de `solicitacoes_servico.solicitante_id` por `RESTRICT`? | b13 | Apagar um usuário direto no banco apaga as solicitações dele. |
| 10 | O trigger `trg_alerta_nivel_reservatorio` deve usar os limites de cada reservatório e evitar alarme duplicado? (com o Matheus) | b11 | Limites fixos e possíveis duplicatas. |

## Matheus (telemetria)

| # | Pergunta | Lacuna | Se ninguém responder |
|---|---|---|---|
| 11 | Quando a ingestão de telemetria grava em `leituras_telemetria`, e com que chave evitamos leitura duplicada no reenvio? | b10 / b12 | `situacao-atual` mostra só o que houver na tabela (simulado); reenvio duplica. |
| 12 | A telemetria precisa de alguma rota desta API (ex.: consultar reservatórios por `tag_ativo`)? | b10 | Nenhuma rota nova. |

## Grupo

| # | Pergunta | Lacuna | Se ninguém responder |
|---|---|---|---|
| 13 | Quais são os nomes reais dos perfis na tabela `perfis` do Aiven: Gerente/Coordenador/Supervisor/Técnico (código atual) ou os da RN-002 (Administrador, Gestor, Supervisor, Serviço Automatizado)? | b1 | O código fica com os quatro atuais. Se o Aiven tiver outros nomes, o RBAC nega tudo. |
| 14 | Exigimos "ao menos um Gerente ativo" (bloquear inativar ou rebaixar o último)? | b5 | Só "o Gerente não inativa a si mesmo". |
| 15 | Preventiva `Anual` é permitida? Como saber se o reservatório é de água potável (RN-016: no máximo semestral)? | b6 | `Anual` aceita para todos. |
| 16 | Precisamos de logout no servidor ou refresh token? A expiração padrão de 15 min e o teto de 60 min estão bons? | b7 / a2 | Sem logout no servidor; token de 15 min; novo login ao expirar. |
| 17 | Incluímos o tipo de manutenção "Emergencial"? | b8 | Emergência = Corretiva + prioridade Crítica. |
| 18 | OS que atravessa a meia-noite: guardamos data de fim (ou data e hora) no schema? | b9 | `hora_fim` antes de `hora_inicio` é recusado (422). |
| 19 | Senhas SHA-256 legadas: o Gerente redefine (já possível) ou migramos no próximo login (exige guardar o algoritmo)? | b14 | O Gerente redefine pelo `PATCH /usuarios/{id}`. |
| 20 | Status "Aguardando Peças": qual rota entra e sai dele, e quem pode usá-la? | b18 | Sem rota; a SS nesse status fica parada. |
| 21 | Por quanto tempo guardamos os logs que têm IP (LGPD)? | b17 | Sem prazo definido. |
| 22 | Deploy: quantos workers ou instâncias? Há proxy reverso (qual IP confiar)? HTTPS com HSTS? `/docs` desligada em produção? Limite de login compartilhado (Redis ou tabela)? | b15, b16, b19, c2 | Limite por processo, IP da conexão, `/docs` ligada (desligar com `API_DOCS_HABILITADA=false`). |
| 23 | No merge da pilha de PRs, usamos "Create a merge commit" (recomendado), e não squash? | c1 | Ver `docs/CHECKLIST-REVISAO-PRS.md`, seção 2. |
| 24 | Podemos adicionar a dependência de teste `httpx2`, pedida por um aviso de depreciação do Starlette? (Não é urgente; dependência nova precisa de aprovação.) | c8 | Fica o aviso, sem efeito nos testes. |
| 25 | **Juliana / grupo:** os PRs #4, #6, #8 e #10 foram mergeados nas branches-base, não na `main`, que hoje só tem a S1-A. Como levamos a API para a `main`: (a) PR da S3-B direto para a `main` (contém S1-B a S3-B; merge validado sem conflito e com 1042 testes), (b) PR da `feature/T04-S2-B-os-preventiva` para a `main` e depois o da S3-B, ou (c) outro caminho? | c9 | A `main` continua sem a API. |
