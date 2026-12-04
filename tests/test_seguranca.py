"""Testes do Marco 2: autenticação (401), anti-BOLA, CORS/preflight e healthcheck."""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from app.security import carregar_chaves  # noqa: E402
from tests.conftest import CHAVE_OUTRO_EMISSOR, CHAVE_PRINCIPAL  # noqa: E402
from tests.test_endpoints import CPF, _assert_erro, _criar, _payload, client  # noqa: E402,F401

SEM_CHAVE = {"X-API-Key": ""}
CHAVE_ERRADA = {"X-API-Key": "chave-que-nao-existe-123456"}
OUTRO_EMISSOR = {"X-API-Key": CHAVE_OUTRO_EMISSOR}
PAGAMENTO = {"forma_pagamento": "PIX", "codigo_comprovante": "TRX-1"}

ROTAS_PROTEGIDAS = [
    ("POST", "/api/v1/faturas"),
    ("GET", f"/api/v1/clientes/{CPF}/extrato"),
    ("GET", "/api/v1/faturas/FAT-2026-001"),
    ("PUT", "/api/v1/faturas/FAT-2026-001/pagar"),
    ("DELETE", "/api/v1/faturas/FAT-2026-001"),
]


def _requisitar(client, metodo, rota, headers):
    corpo = _payload() if metodo == "POST" else PAGAMENTO if metodo == "PUT" else None
    return client.request(metodo, rota, json=corpo, headers=headers)


# ----------------------------------------------------------------------------
# Requisito 1 — autenticação: 401 com JSON padronizado
# ----------------------------------------------------------------------------
@pytest.mark.parametrize("metodo,rota", ROTAS_PROTEGIDAS)
def test_rota_protegida_sem_chave_retorna_401(client, metodo, rota):
    r = _requisitar(client, metodo, rota, SEM_CHAVE)
    _assert_erro(r, 401, "CREDENCIAL_AUSENTE")
    assert "X-API-Key" in r.headers["WWW-Authenticate"]


@pytest.mark.parametrize("metodo,rota", ROTAS_PROTEGIDAS)
def test_rota_protegida_com_chave_invalida_retorna_401(client, metodo, rota):
    _assert_erro(_requisitar(client, metodo, rota, CHAVE_ERRADA), 401, "CREDENCIAL_INVALIDA")


def test_401_acontece_antes_da_validacao_do_corpo(client):
    # Sem credencial, a API nem olha o corpo: não vaza regras de validação a anônimos.
    r = client.post("/api/v1/faturas", json={"lixo": True}, headers=SEM_CHAVE)
    _assert_erro(r, 401, "CREDENCIAL_AUSENTE")


def test_post_com_chave_valida_retorna_201(client):
    r = client.post("/api/v1/faturas", json=_payload(), headers={"X-API-Key": CHAVE_PRINCIPAL})
    assert r.status_code == 201, r.text


def test_chave_curta_ou_malformada_e_ignorada(monkeypatch):
    monkeypatch.setenv("API_KEY_SECRETA", "curta")
    monkeypatch.setenv("API_KEYS", "sem-separador,EMISSOR INVALIDO:chave-bem-comprida-123,ok:chave-bem-comprida-456")
    assert carregar_chaves() == {"chave-bem-comprida-456": "ok"}


def test_sem_chaves_configuradas_falha_fechado(client, monkeypatch):
    monkeypatch.delenv("API_KEY_SECRETA")
    monkeypatch.delenv("API_KEYS")
    _assert_erro(client.post("/api/v1/faturas", json=_payload()), 401, "CREDENCIAL_INVALIDA")


# ----------------------------------------------------------------------------
# Requisito 3 — BOLA: um emissor não acessa faturas de outro
# ----------------------------------------------------------------------------
def test_emissor_nao_consulta_fatura_de_outro(client):
    fatura = _criar(client)
    assert client.get(f"/api/v1/faturas/{fatura['id_fatura']}").status_code == 200
    r = client.get(f"/api/v1/faturas/{fatura['id_fatura']}", headers=OUTRO_EMISSOR)
    _assert_erro(r, 404, "FATURA_NAO_ENCONTRADA")


def test_emissor_nao_paga_nem_cancela_fatura_de_outro(client):
    fatura = _criar(client)
    rota = f"/api/v1/faturas/{fatura['id_fatura']}"
    _assert_erro(client.put(f"{rota}/pagar", json=PAGAMENTO, headers=OUTRO_EMISSOR), 404, "FATURA_NAO_ENCONTRADA")
    _assert_erro(client.delete(rota, headers=OUTRO_EMISSOR), 404, "FATURA_NAO_ENCONTRADA")
    # A fatura continua intacta para o dono.
    assert client.get(rota).json()["status"] == "PENDENTE"


def test_resposta_de_bola_e_igual_a_de_id_inexistente(client):
    fatura = _criar(client)
    de_outro = client.get(f"/api/v1/faturas/{fatura['id_fatura']}", headers=OUTRO_EMISSOR).json()
    inexistente = client.get("/api/v1/faturas/FAT-2026-999", headers=OUTRO_EMISSOR).json()
    assert de_outro["codigo_erro"] == inexistente["codigo_erro"]


def test_extrato_so_mostra_faturas_do_emissor(client):
    _criar(client, valor_reais=100)
    r = client.post("/api/v1/faturas", json=_payload(valor_reais=999), headers=OUTRO_EMISSOR)
    assert r.status_code == 201

    proprio = client.get(f"/api/v1/clientes/{CPF}/extrato").json()
    assert [f["valor_reais"] for f in proprio["faturas"]] == [100.0]
    do_outro = client.get(f"/api/v1/clientes/{CPF}/extrato", headers=OUTRO_EMISSOR).json()
    assert [f["valor_reais"] for f in do_outro["faturas"]] == [999.0]


# ----------------------------------------------------------------------------
# Requisito 2 — CORS e preflight
# ----------------------------------------------------------------------------
def test_preflight_options_responde_sem_exigir_chave(client):
    r = client.options(
        "/api/v1/faturas",
        headers={
            "X-API-Key": "",
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type, X-API-Key",
        },
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "*"
    assert "POST" in r.headers["access-control-allow-methods"]
    assert "x-api-key" in r.headers["access-control-allow-headers"].lower()
    assert r.headers["access-control-max-age"] == "3600"


def test_resposta_401_tambem_tem_cabecalho_cors(client):
    # Sem isso o navegador esconderia o 401 do front-end como "erro de CORS".
    r = client.post("/api/v1/faturas", json=_payload(),
                    headers={"X-API-Key": "", "Origin": "http://localhost:3000"})
    assert r.status_code == 401
    assert r.headers["access-control-allow-origin"] == "*"


# ----------------------------------------------------------------------------
# Rotas públicas e cabeçalhos de segurança
# ----------------------------------------------------------------------------
def test_healthcheck_e_publico(client):
    r = client.get("/api/v1/health", headers=SEM_CHAVE)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["status"] == "ONLINE"
    assert corpo["banco"] == "OK"


def test_swagger_publico_e_com_esquema_api_key(client):
    esquema = client.get("/openapi.json", headers=SEM_CHAVE).json()
    assert esquema["components"]["securitySchemes"]["ApiKeyAuth"]["name"] == "X-API-Key"
    assert "401" in esquema["paths"]["/api/v1/faturas"]["post"]["responses"]
    assert "security" not in esquema["paths"]["/api/v1/health"]["get"]


def test_cabecalhos_de_seguranca(client):
    r = client.get("/api/v1/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"
