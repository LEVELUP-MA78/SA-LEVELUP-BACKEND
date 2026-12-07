"""Modelos ORM de perfis e usuarios: espelham o script SQL MySQL do grupo (fonte de verdade)."""

import enum
from datetime import datetime

from sqlalchemy import (
    TIMESTAMP,
    Boolean,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class PerfilNome(str, enum.Enum):
    """Nomes de perfil usados no RBAC. São DADOS da tabela perfis (não há CHECK no schema).
    Os nomes exatos cadastrados no Aiven são ponto em aberto."""

    GERENTE = "Gerente"
    COORDENADOR = "Coordenador"
    SUPERVISOR = "Supervisor"
    TECNICO = "Técnico"


TURNOS = ("1º Turno", "2º Turno", "3º Turno", "Administrativo")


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
