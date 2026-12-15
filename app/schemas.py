"""Schemas Pydantic de entrada e saída (nomes de campo no estilo do OpenAPI inicial)."""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, ClassVar, Generic, Literal, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.models import (
    ID_MAXIMO,
    FREQUENCIAS,
    PRIORIDADES,
    STATUS_OPERACIONAL,
    STATUS_SS,
    TIPOS_MANUTENCAO_OS,
    TIPOS_MANUTENCAO_SS,
    TURNOS,
    OrdemServico,
    Perfil,
    PlanoManutencaoPreventiva,
    Reservatorio,
    SolicitacaoServico,
    Usuario,
)


class Health(BaseModel):
    status: Literal["ok"]
    version: str


# Campos de senha: só entrada (writeOnly) e mascarados nos clientes OpenAPI.
_SENHA_DOC = {"format": "password", "writeOnly": True}


class LoginRequest(BaseModel):
    # E-mail (se contém "@") ou matrícula.
    login: str = Field(min_length=1, max_length=100)
    # Teto de 72 caracteres: nenhuma senha válida passa disso (o cadastro limita a 72 bytes,
    # limite do bcrypt). Evita processar corpos gigantes no login.
    password: str = Field(min_length=6, max_length=72, json_schema_extra=_SENHA_DOC)


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    registration: str
    profile_id: int
    profile_name: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserOut


# ---------------------------------------------------------------------------
# Comuns (T04-S2-A)
# ---------------------------------------------------------------------------
T = TypeVar("T")


class Pagina(BaseModel, Generic[T]):
    """PageMeta + items, como no OpenAPI inicial."""

    page: int
    page_size: int
    total: int
    items: list[T]


# Teto dos textos livres (colunas TEXT). Os que não tinham limite (descricao_setor,
# descricao_atividade) passam a usar o mesmo de descricao_problema.
TEXTO_LIVRE_MAX = 5000


def _texto(min_length: int, max_length: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)]


# Validação simples (sem dependência nova): algo@dominio.tld. Gravado em minúsculas,
# porque o login compara o e-mail em minúsculas.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=100, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
Turno = Literal[TURNOS]
StatusOperacional = Literal[STATUS_OPERACIONAL]
Percentual = Annotated[int, Field(ge=0, le=100)]
# DECIMAL(10,2) > 0. Exposto como número no JSON (o Pydantic serializaria Decimal como string).
Capacidade = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]
DecimalNumero = Annotated[Decimal, PlainSerializer(float, return_type=float)]


def _senha_valida(senha: str) -> str:
    # O bcrypt só aceita até 72 bytes; acima disso o hash recusaria a senha.
    if len(senha.encode("utf-8")) > 72:
        raise ValueError("A senha deve ter no máximo 72 bytes.")
    return senha


class _AtualizacaoParcial(BaseModel):
    """PATCH: pelo menos um campo, e nenhum campo enviado como null (exceto os de _NULAVEIS)."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _ao_menos_um_campo_sem_nulos(self):
        if not self.model_fields_set:
            raise ValueError("Informe ao menos um campo para atualizar.")
        nulos = sorted(
            f for f in self.model_fields_set if getattr(self, f) is None and f not in self._NULAVEIS
        )
        if nulos:
            raise ValueError(f"Campos que não aceitam null: {', '.join(nulos)}.")
        return self

    _NULAVEIS: ClassVar[frozenset[str]] = frozenset()


# ---------------------------------------------------------------------------
# Usuários (RF06-RF09). senha_hash nunca sai da API.
# ---------------------------------------------------------------------------
class UsuarioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    perfil_id: int = Field(ge=1, le=ID_MAXIMO)
    matricula: _texto(1, 20)
    nome_usuario: _texto(3, 100)
    cargo: _texto(1, 60)
    turno: Turno = "Administrativo"
    email_usuario: Email
    senha: str = Field(min_length=8, json_schema_extra=_SENHA_DOC)

    _validar_senha = field_validator("senha")(_senha_valida)


class UsuarioUpdate(_AtualizacaoParcial):
    perfil_id: int | None = Field(default=None, ge=1, le=ID_MAXIMO)
    nome_usuario: _texto(3, 100) | None = None
    cargo: _texto(1, 60) | None = None
    turno: Turno | None = None
    email_usuario: Email | None = None
    senha: str | None = Field(default=None, min_length=8, json_schema_extra=_SENHA_DOC)  # redefinição de senha
    ativo: bool | None = None  # false = inativação (RF07); não existe DELETE

    _validar_senha = field_validator("senha")(lambda v: v if v is None else _senha_valida(v))


class UsuarioOut(BaseModel):
    id: int
    perfil_id: int
    perfil_nome: str
    matricula: str
    nome_usuario: str
    cargo: str
    turno: str | None
    email_usuario: str
    ativo: bool  # NULL no banco é exposto como false
    criado_em: datetime | None

    @classmethod
    def de(cls, u: Usuario) -> "UsuarioOut":
        return cls(
            id=u.id_usuario,
            perfil_id=u.perfil_id,
            perfil_nome=u.perfil.nome_perfil,
            matricula=u.matricula,
            nome_usuario=u.nome_usuario,
            cargo=u.cargo,
            turno=u.turno,
            email_usuario=u.email_usuario,
            ativo=bool(u.ativo),
            criado_em=u.criado_em,
        )


# ---------------------------------------------------------------------------
# Setores (setores_planta)
# ---------------------------------------------------------------------------
class SetorCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome_setor: _texto(1, 100)
    descricao_setor: str | None = Field(default=None, max_length=TEXTO_LIVRE_MAX)


class SetorUpdate(_AtualizacaoParcial):
    _NULAVEIS: ClassVar[frozenset[str]] = frozenset({"descricao_setor"})

    nome_setor: _texto(1, 100) | None = None
    descricao_setor: str | None = Field(default=None, max_length=TEXTO_LIVRE_MAX)


class SetorOut(BaseModel):
    id: int
    nome_setor: str
    descricao_setor: str | None


# ---------------------------------------------------------------------------
# Reservatórios (RF01). Inativação provisória: status_operacional = 'Parado'.
# ---------------------------------------------------------------------------
class ReservatorioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    setor_id: int = Field(ge=1, le=ID_MAXIMO)
    tag_ativo: _texto(1, 20)
    nome_reservatorio: _texto(1, 100)
    capacidade_maxima_litros: Capacidade = Decimal("8500.00")
    nivel_alerta_minimo_pct: Percentual = 30
    nivel_alerta_maximo_pct: Percentual = 90
    status_operacional: StatusOperacional = "Operando"

    @model_validator(mode="after")
    def _minimo_menor_que_maximo(self):
        if self.nivel_alerta_minimo_pct >= self.nivel_alerta_maximo_pct:
            raise ValueError("nivel_alerta_minimo_pct deve ser menor que nivel_alerta_maximo_pct.")
        return self


class ReservatorioUpdate(_AtualizacaoParcial):
    # A regra mínimo < máximo é conferida na rota, combinando com os valores já gravados.
    setor_id: int | None = Field(default=None, ge=1, le=ID_MAXIMO)
    tag_ativo: _texto(1, 20) | None = None
    nome_reservatorio: _texto(1, 100) | None = None
    capacidade_maxima_litros: Capacidade | None = None
    nivel_alerta_minimo_pct: Percentual | None = None
    nivel_alerta_maximo_pct: Percentual | None = None
    status_operacional: StatusOperacional | None = None


class ReservatorioOut(BaseModel):
    id: int
    setor_id: int
    tag_ativo: str
    nome_reservatorio: str
    capacidade_maxima_litros: DecimalNumero
    nivel_alerta_minimo_pct: int
    nivel_alerta_maximo_pct: int
    status_operacional: str | None
    ultima_atualizacao: datetime | None

    @classmethod
    def de(cls, r: Reservatorio) -> "ReservatorioOut":
        return cls(
            id=r.id_reservatorio,
            setor_id=r.setor_id,
            tag_ativo=r.tag_ativo,
            nome_reservatorio=r.nome_reservatorio,
            capacidade_maxima_litros=r.capacidade_maxima_litros,
            nivel_alerta_minimo_pct=r.nivel_alerta_minimo_pct,
            nivel_alerta_maximo_pct=r.nivel_alerta_maximo_pct,
            status_operacional=r.status_operacional,
            ultima_atualizacao=r.ultima_atualizacao,
        )


# ---------------------------------------------------------------------------
# RF03: situação atual (somente leitura de leituras_telemetria, dados SIMULADOS)
# ---------------------------------------------------------------------------
class LeituraAtualOut(BaseModel):
    nivel_percentual: int
    vazao: DecimalNumero
    estado: int
    registrado_em: datetime | None


class SituacaoAtualOut(BaseModel):
    reservatorio_id: int
    tag_ativo: str
    nome_reservatorio: str
    status_operacional: str | None
    leitura: LeituraAtualOut | None  # null quando ainda não há leitura


# ---------------------------------------------------------------------------
# Perfis (lacuna da S2-A)
# ---------------------------------------------------------------------------
class PerfilOut(BaseModel):
    id_perfil: int
    nome_perfil: str
    descricao_perfil: str | None

    @classmethod
    def de(cls, p: Perfil) -> "PerfilOut":
        return cls(id_perfil=p.id_perfil, nome_perfil=p.nome_perfil, descricao_perfil=p.descricao_perfil)


# ---------------------------------------------------------------------------
# Solicitações de serviço e OS (RF02, RF13). solicitante_id, tecnico_executor_id e
# aprovador_id vêm SEMPRE do usuário autenticado: não existem nos corpos de entrada.
# ---------------------------------------------------------------------------
Prioridade = Literal[PRIORIDADES]
TipoManutencaoSS = Literal[TIPOS_MANUTENCAO_SS]
TipoManutencaoOS = Literal[TIPOS_MANUTENCAO_OS]
StatusSS = Literal[STATUS_SS]


class SolicitacaoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reservatorio_id: int = Field(ge=1, le=ID_MAXIMO)
    descricao_problema: _texto(1, 5000)
    prioridade: Prioridade = "Média"
    tipo_manutencao: TipoManutencaoSS = "Corretiva"  # DEFAULT do schema


class SolicitacaoUpdate(_AtualizacaoParcial):
    descricao_problema: _texto(1, 5000) | None = None
    prioridade: Prioridade | None = None
    tipo_manutencao: TipoManutencaoSS | None = None


class AtribuirTecnico(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tecnico_responsavel_id: int = Field(ge=1, le=ID_MAXIMO)


class ValidacaoSolicitacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aprovado: bool
    # PONTO EM ABERTO: o schema não tem coluna para a observação; ela é aceita e não é gravada.
    observacao: str | None = Field(default=None, max_length=500)


class SolicitacaoOut(BaseModel):
    id: int
    reservatorio_id: int
    solicitante_id: int
    tecnico_responsavel_id: int | None
    aprovador_id: int | None
    descricao_problema: str
    prioridade: str | None
    tipo_manutencao: str | None
    status: str | None
    criado_em: datetime | None
    atualizado_em: datetime | None

    @classmethod
    def de(cls, ss: SolicitacaoServico) -> "SolicitacaoOut":
        return cls(
            id=ss.id_ss,
            reservatorio_id=ss.reservatorio_id,
            solicitante_id=ss.solicitante_id,
            tecnico_responsavel_id=ss.tecnico_responsavel_id,
            aprovador_id=ss.aprovador_id,
            descricao_problema=ss.descricao_problema,
            prioridade=ss.prioridade,
            tipo_manutencao=ss.tipo_manutencao,
            status=ss.status,
            criado_em=ss.criado_em,
            atualizado_em=ss.atualizado_em,
        )


class OrdemServicoCreate(BaseModel):
    """reservatorio_id é herdado da solicitação; tecnico_executor_id é o usuário autenticado."""

    model_config = ConfigDict(extra="forbid")

    tipo_manutencao: TipoManutencaoOS
    descricao_execucao: _texto(1, 5000)
    pecas_utilizadas: str | None = Field(default=None, max_length=5000)  # só texto (sem baixa de estoque)
    data_execucao: date
    hora_inicio: time
    hora_fim: time

    @model_validator(mode="after")
    def _fim_depois_do_inicio(self):
        # Turno que vira a meia-noite não cabe em uma OS (PONTO EM ABERTO).
        if self.hora_fim < self.hora_inicio:
            raise ValueError("hora_fim deve ser maior ou igual a hora_inicio.")
        return self


class OrdemServicoOut(BaseModel):
    id: int
    solicitacao_id: int
    reservatorio_id: int
    tecnico_executor_id: int
    tipo_manutencao: str
    descricao_execucao: str
    pecas_utilizadas: str | None
    data_execucao: date
    hora_inicio: time
    hora_fim: time
    criado_em: datetime | None

    @classmethod
    def de(cls, os_: OrdemServico) -> "OrdemServicoOut":
        return cls(
            id=os_.id_os,
            solicitacao_id=os_.solicitacao_id,
            reservatorio_id=os_.reservatorio_id,
            tecnico_executor_id=os_.tecnico_executor_id,
            tipo_manutencao=os_.tipo_manutencao,
            descricao_execucao=os_.descricao_execucao,
            pecas_utilizadas=os_.pecas_utilizadas,
            data_execucao=os_.data_execucao,
            hora_inicio=os_.hora_inicio,
            hora_fim=os_.hora_fim,
            criado_em=os_.criado_em,
        )


# ---------------------------------------------------------------------------
# Plano de manutenção preventiva (RF05). 'Atrasada' é calculado: não pode ser gravado.
# ---------------------------------------------------------------------------
Frequencia = Literal[FREQUENCIAS]
StatusPMP = Literal["Agendada", "Em Execução", "Concluída", "Atrasada"]
# Concluída gravada = plano encerrado (sai do calendário). PROPOSTA.
StatusPMPGravavel = Literal["Agendada", "Em Execução", "Concluída"]


class PreventivaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reservatorio_id: int = Field(ge=1, le=ID_MAXIMO)
    codigo_pmp: _texto(1, 50)
    titulo_atividade: _texto(1, 100)
    descricao_atividade: str | None = Field(default=None, max_length=TEXTO_LIVRE_MAX)
    frequencia: Frequencia
    data_proxima_execucao: date
    tecnico_responsavel_id: int | None = Field(default=None, ge=1, le=ID_MAXIMO)


class PreventivaUpdate(_AtualizacaoParcial):
    _NULAVEIS: ClassVar[frozenset[str]] = frozenset({"descricao_atividade", "tecnico_responsavel_id"})

    reservatorio_id: int | None = Field(default=None, ge=1, le=ID_MAXIMO)
    codigo_pmp: _texto(1, 50) | None = None
    titulo_atividade: _texto(1, 100) | None = None
    descricao_atividade: str | None = Field(default=None, max_length=TEXTO_LIVRE_MAX)
    frequencia: Frequencia | None = None
    data_proxima_execucao: date | None = None
    tecnico_responsavel_id: int | None = Field(default=None, ge=1, le=ID_MAXIMO)
    status: StatusPMPGravavel | None = None


class PreventivaOut(BaseModel):
    id: int
    reservatorio_id: int
    tecnico_responsavel_id: int | None
    codigo_pmp: str
    titulo_atividade: str
    descricao_atividade: str | None
    frequencia: str
    data_proxima_execucao: date
    status: str  # status efetivo (Atrasada calculada na leitura)

    @classmethod
    def de(cls, p: PlanoManutencaoPreventiva, status: str) -> "PreventivaOut":
        return cls(
            id=p.id_pmp,
            reservatorio_id=p.reservatorio_id,
            tecnico_responsavel_id=p.tecnico_responsavel_id,
            codigo_pmp=p.codigo_pmp,
            titulo_atividade=p.titulo_atividade,
            descricao_atividade=p.descricao_atividade,
            frequencia=p.frequencia,
            data_proxima_execucao=p.data_proxima_execucao,
            status=status,
        )


class OcorrenciaCalendario(BaseModel):
    data: date
    preventiva_id: int
    codigo_pmp: str
    titulo_atividade: str
    reservatorio_id: int
    tecnico_responsavel_id: int | None
    frequencia: str
    status_plano: str  # status efetivo do plano
    atrasada: bool  # só a ocorrência pendente (a data_proxima_execucao) pode estar atrasada


class Calendario(BaseModel):
    inicio: date
    fim: date
    items: list[OcorrenciaCalendario]
