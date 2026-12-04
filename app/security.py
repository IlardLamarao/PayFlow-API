"""Camada de autenticação stateless da PayFlow API (Marco 2).

Cada **emissor** (empresa que emite cobranças pela PayFlow) recebe uma API Key
própria e a envia em toda requisição protegida no cabeçalho ``X-API-Key``.

As chaves NUNCA ficam no código: são lidas das variáveis de ambiente que o
PaaS (Render) injeta no container em tempo de execução.

- ``API_KEY_SECRETA``: chave do emissor principal (``payflow-gestao``).
- ``API_KEYS``: emissores adicionais no formato ``emissor:chave,emissor2:chave2``.

A chave identifica o emissor, e o emissor é o dono das faturas que cria. É
essa identidade que os services usam para barrar o acesso a objetos de
terceiros (BOLA — OWASP API1:2023).
"""

import hmac
import logging
import os
import re

from fastapi import Security
from fastapi.security import APIKeyHeader

from app.exceptions import NaoAutorizadoError

logger = logging.getLogger("payflow.security")

EMISSOR_PRINCIPAL = "payflow-gestao"
TAMANHO_MINIMO_CHAVE = 16
_NOME_EMISSOR = re.compile(r"^[a-z0-9][a-z0-9_-]{1,59}$")

esquema_api_key = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,  # a ausência é tratada abaixo, com o JSON de erro padronizado
    scheme_name="ApiKeyAuth",
    description="Chave de acesso do emissor. Configurada por variável de ambiente no servidor.",
)


def carregar_chaves() -> dict[str, str]:
    """Lê as chaves do ambiente e devolve ``{chave: emissor}``.

    É chamada a cada requisição (custo desprezível), então trocar a chave no
    painel do Render e reiniciar o serviço basta para revogar a antiga.
    Entradas malformadas ou chaves curtas demais são ignoradas com aviso no log.
    """
    pares: list[tuple[str, str]] = []

    principal = os.getenv("API_KEY_SECRETA", "").strip()
    if principal:
        pares.append((EMISSOR_PRINCIPAL, principal))

    for item in os.getenv("API_KEYS", "").split(","):
        item = item.strip()
        if not item:
            continue
        emissor, sep, chave = item.partition(":")
        emissor, chave = emissor.strip().lower(), chave.strip()
        if not sep or not _NOME_EMISSOR.match(emissor):
            logger.warning("Entrada ignorada em API_KEYS: use o formato emissor:chave.")
            continue
        pares.append((emissor, chave))

    chaves: dict[str, str] = {}
    for emissor, chave in pares:
        if len(chave) < TAMANHO_MINIMO_CHAVE:
            logger.warning("Chave do emissor %s ignorada: mínimo de %d caracteres.",
                           emissor, TAMANHO_MINIMO_CHAVE)
            continue
        chaves[chave] = emissor
    return chaves


def identificar_emissor(chave_recebida: str | None) -> str:
    """Valida a chave e devolve o emissor dono dela, ou lança 401.

    A comparação usa ``hmac.compare_digest`` (tempo constante) contra todas as
    chaves, para não vazar por tempo de resposta quantos caracteres acertaram.
    Sem nenhuma chave configurada o serviço falha fechado: tudo é 401.
    """
    if not chave_recebida:
        raise NaoAutorizadoError(
            "Acesso negado: cabeçalho 'X-API-Key' ausente.", codigo_erro="CREDENCIAL_AUSENTE"
        )

    recebida = chave_recebida.strip().encode()
    emissor_encontrado = None
    for chave, emissor in carregar_chaves().items():
        if hmac.compare_digest(recebida, chave.encode()):
            emissor_encontrado = emissor

    if emissor_encontrado is None:
        raise NaoAutorizadoError(
            "Acesso negado: cabeçalho 'X-API-Key' inválido.", codigo_erro="CREDENCIAL_INVALIDA"
        )
    return emissor_encontrado


def exigir_emissor(chave: str | None = Security(esquema_api_key)) -> str:
    """Dependência do FastAPI para as rotas protegidas: devolve o emissor autenticado."""
    return identificar_emissor(chave)
