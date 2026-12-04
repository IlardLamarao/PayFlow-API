# =============================================================================
# PayFlow API — imagem de produção (Marco 2)
# Multi-stage: o estágio "builder" instala as dependências num prefixo isolado
# (/install); o estágio final copia só esse prefixo e o código, sem cache do pip
# nem arquivos de build. Base Alpine = imagem pequena e menor superfície de ataque.
# =============================================================================

# -----------------------------------------------------------------------------
# ESTÁGIO 1: instalação das dependências (builder)
# -----------------------------------------------------------------------------
FROM python:3.12-alpine AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Só o descritor de dependências: esta camada fica em cache enquanto o
# requirements.txt não mudar, e o build no Render fica bem mais rápido.
# Todas as dependências têm wheel musllinux pronta: nenhum compilador é necessário.
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --no-compile --prefix=/install -r /tmp/requirements.txt

# -----------------------------------------------------------------------------
# ESTÁGIO 2: imagem final de execução (runtime enxuta)
# -----------------------------------------------------------------------------
FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5000 \
    DATABASE_URL="sqlite:////app/data/payflow.db"

# Usuário sem privilégios: se o processo for comprometido, não é root no container.
RUN addgroup -S payflow && adduser -S -G payflow -H -h /app payflow \
    && mkdir -p /app/data && chown -R payflow:payflow /app

WORKDIR /app

# Copia exclusivamente as bibliotecas instaladas no primeiro estágio.
COPY --from=builder /install /usr/local
COPY --chown=payflow:payflow app ./app

USER payflow

# Documentação da porta padrão. No Render, a variável PORT é injetada pela
# plataforma e o comando abaixo a respeita.
EXPOSE 5000

# O Docker marca o container como "unhealthy" se o healthcheck público falhar.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD wget -qO- "http://127.0.0.1:${PORT}/api/v1/health" > /dev/null || exit 1

# Servidor ASGI de produção (uvicorn, sem --reload).
# --proxy-headers: confia no X-Forwarded-Proto do proxy reverso do Render (HTTPS).
# exec: o uvicorn vira o PID 1 e recebe o SIGTERM no redeploy (desligamento limpo).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*' --no-server-header"]
