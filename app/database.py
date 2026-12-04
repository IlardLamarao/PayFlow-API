"""Camada de persistência: SQLite via SQLAlchemy 2.0.

O modelo ORM `Fatura` vive só aqui e em `services.py`. As rotas nunca o
recebem nem o devolvem: a conversão para DTO acontece em `schemas.py`.
"""

import os
from datetime import date, datetime, timezone
from typing import Iterator, Optional

from sqlalchemy import Date, DateTime, Float, Integer, String, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./payflow.db")

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def _agora_utc() -> datetime:
    return datetime.now(timezone.utc)


class Fatura(Base):
    """Fatura de cobrança. Cancelar não apaga: muda o status para CANCELADA."""

    __tablename__ = "faturas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_fatura: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    # Dono da fatura: o emissor autenticado pela X-API-Key que a criou (anti-BOLA).
    emissor_id: Mapped[str] = mapped_column(String(60), index=True, default="payflow-gestao")
    cliente_cnpj_cpf: Mapped[str] = mapped_column(String(14), index=True)  # só caracteres, sem máscara
    cliente_nome: Mapped[str] = mapped_column(String(120))
    valor_reais: Mapped[float] = mapped_column(Float)
    data_vencimento: Mapped[date] = mapped_column(Date)
    descricao: Mapped[str] = mapped_column(String(255))
    linha_digitavel_pix: Mapped[str] = mapped_column(String(512))
    status: Mapped[str] = mapped_column(String(10), default="PENDENTE")
    data_emissao: Mapped[datetime] = mapped_column(DateTime, default=_agora_utc)
    data_pagamento: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    forma_pagamento: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    codigo_comprovante: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)


def init_db() -> None:
    """Cria as tabelas se ainda não existirem.

    Bancos criados no Marco 1 não têm a coluna `emissor_id`: ela é adicionada
    aqui, e as faturas antigas ficam com o emissor principal.
    """
    Base.metadata.create_all(bind=engine)
    colunas = {c["name"] for c in inspect(engine).get_columns("faturas")}
    if "emissor_id" not in colunas:
        with engine.begin() as conexao:
            conexao.execute(text(
                "ALTER TABLE faturas ADD COLUMN emissor_id VARCHAR(60) NOT NULL DEFAULT 'payflow-gestao'"
            ))


def banco_disponivel() -> bool:
    """Usado pelo healthcheck: confirma que o banco responde a um SELECT 1."""
    try:
        with engine.connect() as conexao:
            conexao.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 - qualquer falha vira "indisponível"
        return False


def get_db() -> Iterator[Session]:
    """Dependência do FastAPI: uma sessão por requisição (sem estado compartilhado)."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
