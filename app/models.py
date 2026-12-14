"""Modelos ORM: espelham o script SQL MySQL do grupo (fonte de verdade, docs/schema-mysql.sql)."""

import enum
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    Date,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class PerfilNome(str, enum.Enum):
    """Nomes de perfil usados no RBAC: ÚNICO lugar onde eles são definidos (PROPOSTA).
    São DADOS da tabela perfis (não há CHECK no schema). Os nomes exatos cadastrados no
    Aiven são ponto em aberto, e a RN-002 do PDF cita outros (Administrador, Gestor,
    Supervisor, Serviço Automatizado): divergência a decidir com o grupo."""

    GERENTE = "Gerente"
    COORDENADOR = "Coordenador"
    SUPERVISOR = "Supervisor"
    TECNICO = "Técnico"


TURNOS = ("1º Turno", "2º Turno", "3º Turno", "Administrativo")

# Maior valor de INT (com sinal) do MySQL: as chaves do schema são INT. Ids e page acima
# disso são recusados com 422 (antes, estouravam o driver do banco e viravam 500).
ID_MAXIMO = 2_147_483_647


class Perfil(Base):
    __tablename__ = "perfis"

    id_perfil: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome_perfil: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    descricao_perfil: Mapped[str | None] = mapped_column(Text, nullable=True)


class Usuario(Base):
    __tablename__ = "usuarios"

    id_usuario: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    perfil_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("perfis.id_perfil", ondelete="RESTRICT", onupdate="CASCADE"),
        nullable=False,
    )
    matricula: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    nome_usuario: Mapped[str] = mapped_column(String(100), nullable=False)
    cargo: Mapped[str] = mapped_column(String(60), nullable=False)
    turno: Mapped[str | None] = mapped_column(
        Enum(*TURNOS, name="turno"), nullable=True, server_default="Administrativo"
    )
    email_usuario: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    senha_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # No schema do grupo, ativo e criado_em não são NOT NULL. ativo NULL é tratado como inativo.
    ativo: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True, default=True, server_default=true()
    )
    criado_em: Mapped[datetime | None] = mapped_column(
        TIMESTAMP, nullable=True, server_default=func.current_timestamp()
    )

    perfil: Mapped[Perfil] = relationship(lazy="joined")


STATUS_OPERACIONAL = ("Operando", "Em Manutenção", "Crítico", "Parado")
# Não existe coluna "ativo" em reservatorios: 'Parado' é a inativação PROVISÓRIA (ponto em aberto).
STATUS_INATIVO = "Parado"


class SetorPlanta(Base):
    __tablename__ = "setores_planta"

    id_setor: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome_setor: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    descricao_setor: Mapped[str | None] = mapped_column(Text, nullable=True)


class Reservatorio(Base):
    __tablename__ = "reservatorios"

    id_reservatorio: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    setor_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("setores_planta.id_setor", ondelete="RESTRICT", onupdate="CASCADE"),
        nullable=False,
    )
    tag_ativo: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    nome_reservatorio: Mapped[str] = mapped_column(String(100), nullable=False)
    capacidade_maxima_litros: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, server_default="8500.00"
    )
    nivel_alerta_minimo_pct: Mapped[int] = mapped_column(Integer, nullable=False, server_default="30")
    nivel_alerta_maximo_pct: Mapped[int] = mapped_column(Integer, nullable=False, server_default="90")
    status_operacional: Mapped[str | None] = mapped_column(
        Enum(*STATUS_OPERACIONAL, name="status_operacional"), nullable=True, server_default="Operando"
    )
    # No MySQL: DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP. O onupdate do ORM
    # reproduz o ON UPDATE também no SQLite dos testes (no MySQL o efeito é o mesmo).
    ultima_atualizacao: Mapped[datetime | None] = mapped_column(
        TIMESTAMP,
        nullable=True,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )


class LeituraTelemetria(Base):
    """Somente LEITURA nesta API (RF03). Quem grava é a ingestão do Egon (T05); o trigger
    trg_alerta_nivel_reservatorio do MySQL cria os alarmes (não existe no SQLite dos testes)."""

    __tablename__ = "leituras_telemetria"

    # BIGINT no MySQL; no SQLite só INTEGER PRIMARY KEY tem autoincremento.
    id_leitura: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    reservatorio_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reservatorios.id_reservatorio", ondelete="CASCADE"), nullable=False
    )
    nivel_percentual: Mapped[int] = mapped_column(Integer, nullable=False)
    corrente: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    vibracao: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    rotacao: Mapped[int] = mapped_column(Integer, nullable=False)
    temperatura: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    estado: Mapped[int] = mapped_column(Integer, nullable=False)
    pressao: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    vazao: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    registrado_em: Mapped[datetime | None] = mapped_column(
        TIMESTAMP, nullable=True, server_default=func.current_timestamp()
    )


# ---------------------------------------------------------------------------
# Manutenção (T04-S2-B): solicitações (SS), ordens de serviço (OS) e plano preventivo (PMP)
# ---------------------------------------------------------------------------
PRIORIDADES = ("Baixa", "Média", "Alta", "Crítica")  # RN-019
TIPOS_MANUTENCAO_SS = ("Corretiva", "Preventiva", "Preditiva")
TIPOS_MANUTENCAO_OS = ("Corretiva", "Preventiva", "Preditiva", "Melhoria")
STATUS_SS = ("Aberta", "Em Análise", "Aguardando Peças", "Em Execução", "Aguardando Validação", "Concluída")
FREQUENCIAS = ("Semanal", "Quinzenal", "Mensal", "Semestral", "Anual")
STATUS_PMP = ("Agendada", "Em Execução", "Concluída", "Atrasada")


class SolicitacaoServico(Base):
    __tablename__ = "solicitacoes_servico"

    id_ss: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reservatorio_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reservatorios.id_reservatorio", ondelete="CASCADE"), nullable=False
    )
    solicitante_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("usuarios.id_usuario", ondelete="CASCADE"), nullable=False
    )
    tecnico_responsavel_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("usuarios.id_usuario", ondelete="SET NULL"), nullable=True
    )
    aprovador_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("usuarios.id_usuario", ondelete="SET NULL"), nullable=True
    )
    descricao_problema: Mapped[str] = mapped_column(Text, nullable=False)
    prioridade: Mapped[str | None] = mapped_column(
        Enum(*PRIORIDADES, name="prioridade_ss"), nullable=True, server_default="Média"
    )
    tipo_manutencao: Mapped[str | None] = mapped_column(
        Enum(*TIPOS_MANUTENCAO_SS, name="tipo_manutencao_ss"), nullable=True, server_default="Corretiva"
    )
    status: Mapped[str | None] = mapped_column(
        Enum(*STATUS_SS, name="status_ss"), nullable=True, server_default="Aberta"
    )
    criado_em: Mapped[datetime | None] = mapped_column(
        TIMESTAMP, nullable=True, server_default=func.current_timestamp()
    )
    # ON UPDATE CURRENT_TIMESTAMP no MySQL; o onupdate do ORM reproduz no SQLite dos testes.
    atualizado_em: Mapped[datetime | None] = mapped_column(
        TIMESTAMP,
        nullable=True,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )


class OrdemServico(Base):
    __tablename__ = "ordens_servico"

    id_os: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    solicitacao_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("solicitacoes_servico.id_ss", ondelete="CASCADE"), nullable=False
    )
    reservatorio_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reservatorios.id_reservatorio", ondelete="CASCADE"), nullable=False
    )
    tecnico_executor_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("usuarios.id_usuario", ondelete="RESTRICT"), nullable=False
    )
    tipo_manutencao: Mapped[str] = mapped_column(
        Enum(*TIPOS_MANUTENCAO_OS, name="tipo_manutencao_os"), nullable=False
    )
    descricao_execucao: Mapped[str] = mapped_column(Text, nullable=False)
    # Só texto: a baixa de estoque (almoxarifado_pecas) é da T05-S2-B (Egon).
    pecas_utilizadas: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_execucao: Mapped[date] = mapped_column(Date, nullable=False)
    hora_inicio: Mapped[time] = mapped_column(Time, nullable=False)
    hora_fim: Mapped[time] = mapped_column(Time, nullable=False)
    criado_em: Mapped[datetime | None] = mapped_column(
        TIMESTAMP, nullable=True, server_default=func.current_timestamp()
    )


class PlanoManutencaoPreventiva(Base):
    """RF05. O status 'Atrasada' é CALCULADO na leitura (não é gravado pela API)."""

    __tablename__ = "plano_manutencao_preventiva"

    id_pmp: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reservatorio_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reservatorios.id_reservatorio", ondelete="CASCADE"), nullable=False
    )
    tecnico_responsavel_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("usuarios.id_usuario", ondelete="SET NULL"), nullable=True
    )
    codigo_pmp: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    titulo_atividade: Mapped[str] = mapped_column(String(100), nullable=False)
    descricao_atividade: Mapped[str | None] = mapped_column(Text, nullable=True)
    frequencia: Mapped[str] = mapped_column(Enum(*FREQUENCIAS, name="frequencia_pmp"), nullable=False)
    data_proxima_execucao: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str | None] = mapped_column(
        Enum(*STATUS_PMP, name="status_pmp"), nullable=True, server_default="Agendada"
    )
