"""Testes negativos de segurança (T04-S3-A, passo 1). Dados SIMULADOS em SQLite em memória.

a) toda rota fora de /health, /auth/login e da documentação exige token (401);
b) tokens inválidos; c) matriz de perfis (RBAC) gerada por parametrização;
e) mass assignment; f) injeção; g) login genérico; h) autoproteção."""

import base64
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import bcrypt
import jwt
import pytest
from sqlalchemy import func, select

from app.config import JWT_ALGORITHM, get_jwt_secret_key
from app.models import (
    ID_MAXIMO,
    OrdemServico,
    Perfil,
    PerfilNome,
    PlanoManutencaoPreventiva,
    Reservatorio,
    SetorPlanta,
    SolicitacaoServico,
    Usuario,
)
from tests.apoio import (
    MATRIZ,
    METODOS_ESCRITA,
    OS_VALIDA,
    PERFIS,
    REGRA_POR_OBJETO,
    ROTAS_DOCS,
    ROTAS_PUBLICAS,
    cenario,  # noqa: F401 (fixture)
    chamar,
    caminhos_nao_api,
    preencher,
    rotas_api,
    rotas_protegidas,
)
from tests.conftest import SENHA_TESTE, bearer, login

SEM_PERMISSAO = {"detail": "Perfil sem permissão para esta operação."}
NAO_AUTENTICADO = {"detail": "Não autenticado."}


# ---------------------------------------------------------------------------
# a) Guarda automática de autenticação: percorre app.routes
# ---------------------------------------------------------------------------
def test_inventario_tem_as_rotas_publicas_e_so_documentacao_fora_da_api():
    rotas = set(rotas_api())
    assert ROTAS_PUBLICAS <= rotas
    # Qualquer rota que não seja da API (ex.: um Mount ou Route solto) só pode ser a documentação.
    assert caminhos_nao_api() <= ROTAS_DOCS


@pytest.mark.parametrize(("metodo", "caminho"), rotas_protegidas())
@pytest.mark.essenciais
def test_toda_rota_protegida_exige_token_401(client, metodo, caminho):
    r = chamar(client, metodo, preencher(caminho, 1), corpo={} if metodo in METODOS_ESCRITA else None)
    assert r.status_code == 401, f"{metodo} {caminho} respondeu {r.status_code} sem token"
    assert r.json() == NAO_AUTENTICADO
    assert r.headers.get("www-authenticate") == "Bearer"


def test_rotas_publicas_respondem_sem_token(client):
    assert client.get("/health").status_code == 200
    assert client.post("/auth/login", json={}).status_code == 422  # alcançável, só valida o corpo


# ---------------------------------------------------------------------------
# b) Token inválido
# ---------------------------------------------------------------------------
def _jwt(payload: dict, chave: str | None = None, algoritmo: str = JWT_ALGORITHM) -> str:
    return jwt.encode(payload, chave or get_jwt_secret_key(), algorithm=algoritmo)


def _payload(sub="1", **extra) -> dict:
    agora = datetime.now(timezone.utc)
    return {"sub": sub, "perfil": "Gerente", "iat": agora, "exp": agora + timedelta(minutes=5)} | extra


def _b64(dados: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(dados).encode()).rstrip(b"=").decode()


def _token_alg_none() -> str:
    agora = int(datetime.now(timezone.utc).timestamp())
    return f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64({'sub': '1', 'perfil': 'Gerente', 'exp': agora + 300})}."


CABECALHOS_INVALIDOS = {
    "ausente": lambda: {},
    "esquema_basic": lambda: {"Authorization": "Basic dXN1YXJpbzpzZW5oYQ=="},
    "bearer_vazio": lambda: {"Authorization": "Bearer "},
    "malformado": lambda: bearer("isto.nao.e-um-jwt"),
    "lixo": lambda: bearer("' OR 1=1 --"),
    "assinatura_errada": lambda: bearer(_jwt(_payload(), chave="outra-chave-qualquer-com-32-bytes!!")),
    "assinatura_adulterada": lambda: bearer(_jwt(_payload())[:-4] + "AAAA"),
    "expirado": lambda: bearer(
        _jwt(_payload(iat=datetime.now(timezone.utc) - timedelta(hours=1), exp=datetime.now(timezone.utc) - timedelta(seconds=1)))
    ),
    "alg_none": lambda: bearer(_token_alg_none()),
    "alg_hs512_mesma_chave": lambda: bearer(_jwt(_payload(), algoritmo="HS512")),
    "sem_exp": lambda: bearer(_jwt({"sub": "1", "perfil": "Gerente"})),
    "sem_sub": lambda: bearer(_jwt({k: v for k, v in _payload().items() if k != "sub"})),
    "sub_nao_numerico": lambda: bearer(_jwt(_payload(sub="admin"))),
    "sub_inexistente": lambda: bearer(_jwt(_payload(sub=str(ID_MAXIMO)))),
}


@pytest.mark.filterwarnings("ignore:The HMAC key is")  # caso HS512 de propósito
@pytest.mark.parametrize("caso", sorted(CABECALHOS_INVALIDOS))
@pytest.mark.parametrize("rota", ["/perfis", "/usuarios"])
@pytest.mark.essenciais
def test_token_invalido_401(client, caso, rota):
    r = client.get(rota, headers=CABECALHOS_INVALIDOS[caso]())
    assert r.status_code == 401, caso
    assert r.json() == NAO_AUTENTICADO


@pytest.mark.parametrize("matricula", ["I001", "N001"])  # ativo=false e ativo=NULL
def test_usuario_inativo_com_token_ainda_valido_401(client, auth, matricula):
    assert client.get("/perfis", headers=auth(matricula)).status_code == 401


@pytest.mark.essenciais
def test_inativacao_vale_na_hora_para_token_ja_emitido(client, auth, session_factory):
    cabecalho = auth("C001")
    assert client.get("/perfis", headers=cabecalho).status_code == 200
    with session_factory() as s:
        s.scalar(select(Usuario).where(Usuario.matricula == "C001")).ativo = False
        s.commit()
    assert client.get("/perfis", headers=cabecalho).status_code == 401


def test_usuario_apagado_com_token_ainda_valido_401(client, auth, session_factory):
    cabecalho = auth("S001")
    with session_factory() as s:
        s.delete(s.scalar(select(Usuario).where(Usuario.matricula == "S001")))
        s.commit()
    assert client.get("/perfis", headers=cabecalho).status_code == 401


@pytest.mark.essenciais
def test_perfil_do_token_e_ignorado_vale_o_do_banco(client, session_factory):
    """Token legítimo do Técnico com claim perfil=Gerente (ex.: perfil rebaixado depois da
    emissão): o RBAC lê perfis.nome_perfil no banco, não o token."""
    with session_factory() as s:
        tecnico_id = s.scalar(select(Usuario.id_usuario).where(Usuario.matricula == "T001"))
    token = _jwt(_payload(sub=str(tecnico_id), perfil="Gerente"))
    assert client.get("/usuarios", headers=bearer(token)).status_code == 403


# ---------------------------------------------------------------------------
# c) Matriz de perfil (RBAC): rota x perfil, por parametrização
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_matriz_cobre_exatamente_as_rotas_protegidas():
    """Rota nova (ou removida) sem entrada na MATRIZ quebra aqui: decida o perfil antes."""
    assert set(MATRIZ) == set(rotas_protegidas())


@pytest.mark.parametrize(
    ("metodo", "caminho", "perfil"),
    [(m, c, p) for (m, c) in sorted(MATRIZ) for p in PERFIS],
)
@pytest.mark.essenciais
def test_matriz_rbac(client, auth, metodo, caminho, perfil):
    # Id válido mas inexistente e corpo vazio: o 403 do RBAC vem antes da validação e do
    # banco; quem tem permissão recebe 404/422/200, mas nunca 403.
    r = chamar(
        client,
        metodo,
        preencher(caminho, ID_MAXIMO),
        headers=auth(PERFIS[perfil]),
        corpo={} if metodo in METODOS_ESCRITA and caminho.split("/")[-1] not in ("iniciar", "concluir") else None,
    )
    if perfil in MATRIZ[(metodo, caminho)]:
        assert r.status_code != 403, f"{perfil} deveria passar em {metodo} {caminho}"
    else:
        assert r.status_code == 403, f"{perfil} não deveria passar em {metodo} {caminho} ({r.status_code})"
        assert r.json() == SEM_PERMISSAO


# Regras por objeto (todos os perfis passam no RBAC, mas só o técnico responsável age).
def _ss(session_factory, ids, status, responsavel="T001") -> int:
    with session_factory() as s:
        ss = SolicitacaoServico(
            reservatorio_id=ids["tq1"],
            solicitante_id=ids["S001"],
            tecnico_responsavel_id=ids[responsavel],
            descricao_problema="Vazamento",
            status=status,
        )
        s.add(ss)
        s.commit()
        return ss.id_ss


def test_regras_por_objeto_estao_cobertas():
    assert REGRA_POR_OBJETO <= set(MATRIZ)


@pytest.mark.parametrize("quem", ["G001", "C001", "S001", "T002"])
def test_so_o_responsavel_inicia_e_registra_os(client, auth, session_factory, cenario, quem):  # noqa: F811
    em_analise = _ss(session_factory, cenario, "Em Análise")
    em_execucao = _ss(session_factory, cenario, "Em Execução")
    assert client.post(f"/solicitacoes-servico/{em_analise}/iniciar", headers=auth(quem)).status_code in (403, 404)
    r = client.post(f"/solicitacoes-servico/{em_execucao}/ordens-servico", json=OS_VALIDA, headers=auth(quem))
    assert r.status_code in (403, 404)  # Técnico que não é o responsável nem enxerga a SS (404)
    assert client.post(f"/solicitacoes-servico/{em_analise}/iniciar", headers=auth("T001")).status_code == 200
    r = client.post(f"/solicitacoes-servico/{em_execucao}/ordens-servico", json=OS_VALIDA, headers=auth("T001"))
    assert r.status_code == 201


def test_so_responsavel_ou_gestor_conclui_preventiva(client, auth, session_factory, cenario):  # noqa: F811
    with session_factory() as s:
        plano = PlanoManutencaoPreventiva(
            reservatorio_id=cenario["tq1"],
            tecnico_responsavel_id=cenario["T001"],
            codigo_pmp="PMP-1",
            titulo_atividade="Limpeza",
            frequencia="Mensal",
            data_proxima_execucao=datetime(2026, 12, 20).date(),
        )
        s.add(plano)
        s.commit()
        pmp = plano.id_pmp
    for quem in ("S001", "T002"):
        assert client.post(f"/preventivas/{pmp}/concluir", headers=auth(quem)).status_code == 403
    for quem in ("T001", "C001", "G001"):
        assert client.post(f"/preventivas/{pmp}/concluir", headers=auth(quem)).status_code == 200


# ---------------------------------------------------------------------------
# e) Mass assignment: campos de controle nunca entram pelo corpo
# ---------------------------------------------------------------------------
def _contagens(session_factory) -> dict:
    with session_factory() as s:
        return {
            m.__tablename__: s.scalar(select(func.count()).select_from(m))
            for m in (Usuario, SetorPlanta, Reservatorio, SolicitacaoServico, OrdemServico, PlanoManutencaoPreventiva)
        }


MASS_ASSIGNMENT = [
    # (método, caminho com {chaves do cenário}, perfil, campo proibido e valor)
    ("POST", "/usuarios", "G001", {"ativo": False}),
    ("POST", "/usuarios", "G001", {"senha_hash": "$2b$12$abcdefghijklmnopqrstuv"}),
    ("POST", "/usuarios", "G001", {"id": 999}),
    ("POST", "/usuarios", "G001", {"id_usuario": 999}),
    ("PATCH", "/usuarios/{G001}", "G001", {"senha_hash": "x"}),
    ("PATCH", "/usuarios/{T001}", "G001", {"id_usuario": 1}),
    ("PATCH", "/usuarios/{T001}", "G001", {"matricula": "G001"}),
    ("PATCH", "/usuarios/{T001}", "G001", {"criado_em": "2020-01-01T00:00:00"}),
    ("POST", "/setores", "G001", {"id": 1}),
    ("POST", "/reservatorios", "G001", {"id": 1}),
    ("POST", "/reservatorios", "G001", {"ultima_atualizacao": "2020-01-01T00:00:00"}),
    ("POST", "/solicitacoes-servico", "S001", {"status": "Concluída"}),
    ("POST", "/solicitacoes-servico", "S001", {"solicitante_id": 1}),
    ("POST", "/solicitacoes-servico", "S001", {"aprovador_id": 1}),
    ("POST", "/solicitacoes-servico", "S001", {"tecnico_responsavel_id": 2}),
    ("PATCH", "/solicitacoes-servico/{ss}", "G001", {"status": "Concluída"}),
    ("PATCH", "/solicitacoes-servico/{ss}", "G001", {"aprovador_id": 1}),
    ("PATCH", "/solicitacoes-servico/{ss}", "G001", {"perfil_id": 1}),
    ("POST", "/solicitacoes-servico/{ss_exec}/ordens-servico", "T001", {"tecnico_executor_id": 1}),
    ("POST", "/solicitacoes-servico/{ss_exec}/ordens-servico", "T001", {"reservatorio_id": 1}),
    ("POST", "/solicitacoes-servico/{ss_exec}/ordens-servico", "T001", {"solicitacao_id": 1}),
    ("POST", "/preventivas", "G001", {"status": "Concluída"}),
    ("POST", "/preventivas", "G001", {"id": 1}),
    ("PATCH", "/preventivas/{pmp}", "G001", {"status": "Atrasada"}),  # calculado, nunca gravado
]


@pytest.mark.parametrize(("metodo", "molde", "quem", "extra"), MASS_ASSIGNMENT)
def test_mass_assignment_rejeitado_422(client, auth, session_factory, cenario, metodo, molde, quem, extra):  # noqa: F811
    from tests.apoio import corpo_valido

    ids = dict(cenario)
    ids["ss"] = _ss(session_factory, cenario, "Aberta")
    ids["ss_exec"] = _ss(session_factory, cenario, "Em Execução")
    with session_factory() as s:
        plano = PlanoManutencaoPreventiva(
            reservatorio_id=cenario["tq1"], codigo_pmp="PMP-1", titulo_atividade="Limpeza",
            frequencia="Mensal", data_proxima_execucao=datetime(2026, 12, 20).date(),
        )
        s.add(plano)
        s.commit()
        ids["pmp"] = plano.id_pmp
    caminho = molde.format(**ids)
    rota = (metodo, next(c for (m, c) in MATRIZ if m == metodo and preencher(c, "X") == preencher(molde, "X")))
    corpo = (corpo_valido(rota, ids) or {}) | extra
    antes = _contagens(session_factory)
    r = client.request(metodo, caminho, json=corpo, headers=auth(quem))
    assert r.status_code == 422, r.text
    assert _contagens(session_factory) == antes


def test_login_ignora_campos_extras(client):
    r = client.post("/auth/login", json={"login": "T001", "password": SENHA_TESTE, "perfil": "Gerente", "id": 1})
    assert r.status_code == 200
    assert r.json()["user"]["profile_name"] == "Técnico"


def test_mass_assignment_nao_altera_quem_aprova_nem_quem_executa(client, auth, session_factory, cenario):  # noqa: F811
    """Mesmo pelo fluxo correto, solicitante/executor/aprovador vêm do usuário autenticado."""
    r = client.post("/solicitacoes-servico", json={"reservatorio_id": cenario["tq1"], "descricao_problema": "x"}, headers=auth("C001"))
    assert r.json()["solicitante_id"] == cenario["C001"]
    ss = _ss(session_factory, cenario, "Em Execução")
    os_ = client.post(f"/solicitacoes-servico/{ss}/ordens-servico", json=OS_VALIDA, headers=auth("T001")).json()
    assert os_["tecnico_executor_id"] == cenario["T001"]


# ---------------------------------------------------------------------------
# f) Injeção: nunca 500 e nunca vazamento (o client dos testes relança qualquer 500)
# ---------------------------------------------------------------------------
INJECOES = [
    "' OR 1=1 --",
    "' OR '1'='1",
    "admin'--",
    '" OR ""="',
    '"; DROP TABLE usuarios; --',
    "1; DROP TABLE usuarios",
    "%' OR 1=1 #",
    "\\'; SELECT senha_hash FROM usuarios; --",
]


@pytest.mark.parametrize("valor", INJECOES)
def test_injecao_no_login_401_generico(client, session_factory, valor):
    antes = _contagens(session_factory)
    esperado = login(client, "gerente@teste.local", "senha-errada-999").json()
    for corpo in ({"login": valor, "password": "qualquer-coisa"}, {"login": "G001", "password": valor + "xxxxxx"}):
        r = client.post("/auth/login", json=corpo)
        assert r.status_code == 401
        assert r.json() == esperado
        assert "access_token" not in r.text
    assert _contagens(session_factory) == antes


@pytest.mark.parametrize("valor", INJECOES)
def test_injecao_em_filtros(client, auth, cenario, valor):  # noqa: F811
    cabecalho = auth("G001")
    # Filtro de texto livre: comparação parametrizada, não acha nada e não vaza nada.
    r = client.get("/reservatorios", params={"tag_ativo": valor[:20]}, headers=cabecalho)
    assert r.status_code == 200 and r.json()["total"] == 0
    # Busca q (T04-S3-B): LIKE parametrizado com curingas escapados.
    r = client.get("/usuarios", params={"q": valor}, headers=cabecalho)
    assert r.status_code == 200 and r.json()["total"] == 0, r.text
    # Filtros tipados (enum, bool, int, data): 422.
    for rota, params in (
        ("/usuarios", {"ativo": valor}),
        ("/usuarios", {"perfil_id": valor}),
        ("/solicitacoes-servico", {"status": valor}),
        ("/solicitacoes-servico", {"prioridade": valor}),
        ("/preventivas", {"frequencia": valor}),
        ("/reservatorios", {"status_operacional": valor}),
        ("/ordens-servico", {"data_inicial": valor}),
        ("/preventivas/calendario", {"inicio": valor, "fim": valor}),
        ("/setores", {"page": valor}),
    ):
        assert client.get(rota, params=params, headers=cabecalho).status_code == 422, (rota, params)


@pytest.mark.parametrize("valor", INJECOES)
@pytest.mark.parametrize("caminho", ["/usuarios/{}", "/setores/{}", "/reservatorios/{}", "/solicitacoes-servico/{}", "/preventivas/{}", "/ordens-servico/{}"])
def test_injecao_em_path_param_422(client, auth, caminho, valor):
    r = client.get(caminho.format(quote(valor, safe="")), headers=auth("G001"))
    assert r.status_code in (404, 422)


@pytest.mark.parametrize("valor", INJECOES[:5])
def test_injecao_em_texto_e_gravada_literalmente(client, auth, session_factory, valor):
    antes = _contagens(session_factory)
    r = client.post("/setores", json={"nome_setor": valor, "descricao_setor": valor}, headers=auth("G001"))
    assert r.status_code == 201
    assert r.json()["nome_setor"] == valor.strip()
    depois = _contagens(session_factory)
    assert depois["setores_planta"] == antes["setores_planta"] + 1
    assert depois["usuarios"] == antes["usuarios"]


# ---------------------------------------------------------------------------
# g) Login: 401 genérico e custo de bcrypt também para usuário inexistente
# ---------------------------------------------------------------------------
@pytest.fixture
def contador_bcrypt(monkeypatch):
    chamadas = []
    original = bcrypt.checkpw

    def _espiao(senha, hash_):
        chamadas.append(1)
        return original(senha, hash_)

    monkeypatch.setattr("app.security.bcrypt.checkpw", _espiao)
    return chamadas


@pytest.mark.parametrize(
    ("caso", "identificador", "senha"),
    [
        ("inexistente_email", "ninguem@teste.local", SENHA_TESTE),
        ("inexistente_matricula", "X999", SENHA_TESTE),
        ("senha_errada", "gerente@teste.local", "senha-errada-999"),
        ("inativo", "inativo@teste.local", SENHA_TESTE),
        ("ativo_nulo", "N001", SENHA_TESTE),
    ],
)
def test_login_401_generico_e_com_hash(client, contador_bcrypt, caso, identificador, senha):
    r = login(client, identificador, senha)
    assert r.status_code == 401
    assert r.json() == {"detail": "Login ou senha inválidos."}
    assert r.headers.get("www-authenticate") == "Bearer"
    # Usuário inexistente também paga UMA verificação de bcrypt (hash fictício): o tempo
    # não revela se o login existe.
    assert len(contador_bcrypt) >= 1, caso


def test_login_hash_legado_nao_bcrypt_401_com_custo_de_hash(client, session_factory, contador_bcrypt):
    """Senha SHA-256 legada (lacuna conhecida): 401 genérico, e o caminho continua pagando um
    bcrypt (antes o ValueError retornava na hora e o tempo revelava o usuário)."""
    with session_factory() as s:
        s.scalar(select(Usuario).where(Usuario.matricula == "C001")).senha_hash = "a" * 64
        s.commit()
    r = login(client, "C001")
    assert r.status_code == 401 and r.json() == {"detail": "Login ou senha inválidos."}
    assert len(contador_bcrypt) == 2  # a tentativa (falha de formato) + o hash fictício


# ---------------------------------------------------------------------------
# h) Autoproteção
# ---------------------------------------------------------------------------
def test_gerente_nao_inativa_a_si_mesmo(client, auth, session_factory):
    with session_factory() as s:
        gerente = s.scalar(select(Usuario).where(Usuario.matricula == "G001"))
    r = client.patch(f"/usuarios/{gerente.id_usuario}", json={"ativo": False}, headers=auth("G001"))
    assert r.status_code == 409
    assert client.get("/perfis", headers=auth("G001")).status_code == 200  # continua ativo


def test_executor_nao_valida_a_propria_os(client, auth, session_factory, cenario):  # noqa: F811
    ss = _ss(session_factory, cenario, "Em Execução")
    assert client.post(f"/solicitacoes-servico/{ss}/ordens-servico", json=OS_VALIDA, headers=auth("T001")).status_code == 201
    with session_factory() as s:  # o executor vira Supervisor e tenta aprovar o próprio serviço
        supervisor = s.scalar(select(Perfil).where(Perfil.nome_perfil == PerfilNome.SUPERVISOR.value))
        s.get(Usuario, cenario["T001"]).perfil_id = supervisor.id_perfil
        s.commit()
    r = client.post(f"/solicitacoes-servico/{ss}/validar", json={"aprovado": True}, headers=auth("T001"))
    assert r.status_code == 403
    assert client.get(f"/solicitacoes-servico/{ss}", headers=auth("G001")).json()["status"] == "Aguardando Validação"
