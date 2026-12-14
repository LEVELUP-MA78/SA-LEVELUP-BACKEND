"""Limite de tentativas de login (T04-S3-A, passo 2). Relógio falso: nada de sleep."""

import pytest

from app.config import (
    LOGIN_JANELA_SEGUNDOS_PADRAO,
    LOGIN_MAX_FALHAS_PADRAO,
    get_login_janela_segundos,
    get_login_max_falhas,
)
from app.limite_login import LimitadorLogin, chave_login, obter_limitador
from app.main import app
from app.routers.auth import MUITAS_TENTATIVAS
from tests.apoio import audit_log, eventos  # noqa: F401 (audit_log é fixture)
from tests.conftest import SENHA_TESTE, login


class RelogioFalso:
    def __init__(self):
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora


@pytest.fixture
def relogio():
    return RelogioFalso()


@pytest.fixture
def limitador(client, relogio):
    """3 falhas em 60 s, com o relógio falso, no lugar do limitador do conftest."""
    lim = LimitadorLogin(max_falhas=3, janela_segundos=60, relogio=relogio)
    app.dependency_overrides[obter_limitador] = lambda: lim
    return lim


# ---------------------------------------------------------------------------
# Unidade
# ---------------------------------------------------------------------------
def test_bloqueia_ao_chegar_no_limite_e_libera_depois_da_janela(relogio):
    lim = LimitadorLogin(3, 60, relogio)
    chave = chave_login("G001", "10.0.0.1")
    for _ in range(2):
        lim.registrar_falha(chave)
        relogio.agora += 10
    assert lim.segundos_para_liberar(chave) is None  # 2 falhas: ainda pode
    lim.registrar_falha(chave)  # 3ª falha em t=1020
    assert lim.segundos_para_liberar(chave) == 40  # a 1ª (t=1000) sai da janela em t=1060
    relogio.agora = 1059.5
    assert lim.segundos_para_liberar(chave) == 1
    relogio.agora = 1060
    assert lim.segundos_para_liberar(chave) is None


def test_chave_por_login_e_ip_sem_diferenciar_maiusculas(relogio):
    lim = LimitadorLogin(1, 60, relogio)
    lim.registrar_falha(chave_login("Gerente@Teste.local ", "1.1.1.1"))
    assert lim.segundos_para_liberar(chave_login("gerente@teste.local", "1.1.1.1")) == 60
    assert lim.segundos_para_liberar(chave_login("gerente@teste.local", "2.2.2.2")) is None
    assert lim.segundos_para_liberar(chave_login("outro@teste.local", "1.1.1.1")) is None


def test_limpar_zera_o_contador(relogio):
    lim = LimitadorLogin(2, 60, relogio)
    chave = chave_login("G001", "ip")
    lim.registrar_falha(chave)
    lim.limpar(chave)
    lim.registrar_falha(chave)
    assert lim.segundos_para_liberar(chave) is None


def test_memoria_descarta_chaves_vencidas(relogio, monkeypatch):
    monkeypatch.setattr(LimitadorLogin, "MAX_CHAVES", 3)
    lim = LimitadorLogin(5, 60, relogio)
    for i in range(3):
        lim.registrar_falha(chave_login(f"u{i}", "ip"))
    relogio.agora += 61
    lim.registrar_falha(chave_login("novo", "ip"))
    assert list(lim._falhas) == [chave_login("novo", "ip")]


# ---------------------------------------------------------------------------
# Rota /auth/login
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_login_429_com_retry_after_e_libera_com_o_tempo(client, limitador, relogio):
    for _ in range(3):
        assert login(client, "G001", "senha-errada-999").status_code == 401
        relogio.agora += 5
    r = login(client, "G001")  # senha CERTA, mas bloqueado
    assert r.status_code == 429
    assert r.json() == {"detail": MUITAS_TENTATIVAS}
    # Falhas em t=1000, 1005 e 1010; agora t=1015: a de 1000 sai da janela em 1060.
    assert r.headers["retry-after"] == "45"
    assert "access_token" not in r.text
    relogio.agora += 45
    assert login(client, "G001").status_code == 200


def test_sucesso_zera_o_contador(client, limitador):
    for _ in range(2):
        login(client, "G001", "senha-errada-999")
    assert login(client, "G001").status_code == 200
    for _ in range(2):
        assert login(client, "G001", "senha-errada-999").status_code == 401
    assert login(client, "G001").status_code == 200


def test_bloqueio_nao_revela_se_o_login_existe(client, limitador):
    for identificador in ("G001", "ninguem@teste.local"):
        for _ in range(3):
            assert login(client, identificador, "senha-errada-999").status_code == 401
        assert login(client, identificador, "senha-errada-999").status_code == 429


def test_bloqueio_e_por_conta(client, limitador):
    for _ in range(3):
        login(client, "G001", "senha-errada-999")
    assert login(client, "G001").status_code == 429
    assert login(client, "C001").status_code == 200  # outra conta, mesmo IP
    # T04-S3-B (lacuna a1): o e-mail é a MESMA conta, então também está bloqueado.
    assert login(client, "gerente@teste.local").status_code == 429


# ---------------------------------------------------------------------------
# T04-S3-B, lacuna a1: e-mail e matrícula da mesma conta contam juntos
# ---------------------------------------------------------------------------
def test_chave_da_conta_independe_do_identificador():
    assert chave_login("G001", "ip", 7) == chave_login("Gerente@Teste.local", "ip", 7) == ("conta:7", "ip")
    assert chave_login("G001", "ip", 7) != chave_login("G001", "outro-ip", 7)
    # Um login digitado nunca colide com a chave de uma conta.
    assert chave_login("conta:7", "ip") != chave_login("x", "ip", 7)


@pytest.mark.parametrize(
    "sequencia",
    [
        ["gerente@teste.local", "G001", "GERENTE@teste.local"],
        ["G001", "G001", "gerente@teste.local"],
        ["gerente@teste.local", "gerente@teste.local", "G001"],
    ],
)
@pytest.mark.essenciais
def test_email_e_matricula_da_mesma_conta_contam_juntos(client, limitador, sequencia):
    for identificador in sequencia:
        assert login(client, identificador, "senha-errada-999").status_code == 401
    # 3 falhas da mesma conta, misturando identificadores: bloqueada pelos dois.
    for identificador in ("G001", "gerente@teste.local"):
        r = login(client, identificador)
        assert r.status_code == 429
        assert r.json() == {"detail": MUITAS_TENTATIVAS}
    assert login(client, "coordenador@teste.local").status_code == 200  # outra conta segue livre


def test_sucesso_por_um_identificador_zera_a_conta(client, limitador):
    login(client, "G001", "senha-errada-999")
    login(client, "gerente@teste.local", "senha-errada-999")
    assert login(client, "gerente@teste.local").status_code == 200
    for _ in range(2):
        assert login(client, "G001", "senha-errada-999").status_code == 401
    assert login(client, "G001").status_code == 200  # sem o reset seriam 4 falhas: 429


@pytest.mark.essenciais
def test_inexistente_bloqueia_com_o_mesmo_numero_de_falhas(client, limitador):
    """O 429 não revela se a conta existe: login inexistente bloqueia na mesma contagem, com
    a mesma resposta e o mesmo cabeçalho que uma conta real."""
    respostas = {}
    for identificador in ("G001", "nao-existe@teste.local", "X999"):
        codigos = [login(client, identificador, "senha-errada-999").status_code for _ in range(4)]
        r = login(client, identificador, "senha-errada-999")
        respostas[identificador] = (codigos, r.status_code, r.json(), sorted(r.headers))
    assert len({repr(v) for v in respostas.values()}) == 1, respostas
    assert respostas["G001"][0] == [401, 401, 401, 429]


def test_bloqueio_registra_a_conta_no_log_interno(client, limitador, audit_log):  # noqa: F811
    for _ in range(3):
        login(client, "G001", "senha-errada-999")
    audit_log.clear()
    assert login(client, "gerente@teste.local").status_code == 429
    [evento] = eventos(audit_log)
    assert evento["resultado"] == "bloqueado"
    assert evento["autor_id"] is not None  # a conta fica no log interno; a resposta é genérica


@pytest.mark.essenciais
def test_bloqueado_nao_consulta_senha(client, limitador, monkeypatch):
    for _ in range(3):
        login(client, "G001", "senha-errada-999")
    chamadas = []
    monkeypatch.setattr("app.routers.auth.verify_password", lambda *a: chamadas.append(a) or True)
    assert login(client, "G001").status_code == 429
    assert chamadas == []


# ---------------------------------------------------------------------------
# Configuração por variável de ambiente
# ---------------------------------------------------------------------------
def test_padroes_seguros(monkeypatch):
    monkeypatch.delenv("LOGIN_MAX_FALHAS", raising=False)
    monkeypatch.delenv("LOGIN_JANELA_SEGUNDOS", raising=False)
    assert (get_login_max_falhas(), get_login_janela_segundos()) == (5, 300)
    assert (LOGIN_MAX_FALHAS_PADRAO, LOGIN_JANELA_SEGUNDOS_PADRAO) == (5, 300)


def test_valores_do_ambiente(monkeypatch):
    monkeypatch.setenv("LOGIN_MAX_FALHAS", "10")
    monkeypatch.setenv("LOGIN_JANELA_SEGUNDOS", "900")
    obter_limitador.cache_clear()
    try:
        lim = obter_limitador()
        assert (lim.max_falhas, lim.janela_segundos) == (10, 900)
    finally:
        obter_limitador.cache_clear()


@pytest.mark.parametrize("valor", ["0", "-1", "abc", "1.5"])
@pytest.mark.parametrize("variavel", ["LOGIN_MAX_FALHAS", "LOGIN_JANELA_SEGUNDOS"])
def test_valor_invalido_falha_com_mensagem(monkeypatch, variavel, valor):
    monkeypatch.setenv(variavel, valor)
    with pytest.raises(RuntimeError, match=variavel):
        get_login_max_falhas() if variavel == "LOGIN_MAX_FALHAS" else get_login_janela_segundos()


def test_env_example_documenta_as_variaveis():
    with open(".env.example", encoding="utf-8") as f:
        texto = f.read()
    assert "LOGIN_MAX_FALHAS=" in texto and "LOGIN_JANELA_SEGUNDOS=" in texto
