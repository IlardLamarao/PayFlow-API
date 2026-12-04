#!/usr/bin/env bash
# =============================================================================
# Bateria de testes do Marco 2 (Passos 4 e 6 do roteiro) — PayFlow API
#
# Uso:
#   ./scripts/bateria_testes.sh <URL_BASE> <API_KEY> [API_KEY_DE_OUTRO_EMISSOR]
#
# Exemplos:
#   ./scripts/bateria_testes.sh http://localhost:5000 teste_local_123_chave_longa
#   ./scripts/bateria_testes.sh https://payflow-api.onrender.com "$API_KEY" "$OUTRA_KEY"
#
# Tire um print de cada bloco para o relatório. No Windows, rode no Git Bash.
# =============================================================================
set -u
BASE="${1:?Informe a URL base, ex.: https://payflow-api.onrender.com}"
BASE="${BASE%/}"
CHAVE="${2:?Informe a API Key configurada no servidor}"
OUTRA="${3:-}"
VENCIMENTO="2027-06-30"

titulo() { printf '\n\033[1;36m==================== %s ====================\033[0m\n' "$1"; }

titulo "(a) Healthcheck público — esperado 200 OK"
curl -sS -i "$BASE/api/v1/health"

titulo "(b) POST sem X-API-Key — esperado 401 Unauthorized"
curl -sS -i -X POST "$BASE/api/v1/faturas" \
  -H "Content-Type: application/json" \
  -d "{\"cliente_cnpj_cpf\": \"529.982.247-25\", \"cliente_nome\": \"Maria das Dores Souza\", \"valor_reais\": 450.00, \"data_vencimento\": \"$VENCIMENTO\", \"descricao\": \"Tentativa sem autenticacao\"}"

titulo "(b2) POST com X-API-Key inválida — esperado 401 Unauthorized"
curl -sS -i -X POST "$BASE/api/v1/faturas" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: chave-falsa-de-um-atacante" \
  -d "{\"cliente_cnpj_cpf\": \"529.982.247-25\", \"cliente_nome\": \"Maria das Dores Souza\", \"valor_reais\": 450.00, \"data_vencimento\": \"$VENCIMENTO\", \"descricao\": \"Chave invalida\"}"

titulo "(c) POST com X-API-Key válida — esperado 201 Created"
RESPOSTA=$(curl -sS -i -X POST "$BASE/api/v1/faturas" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $CHAVE" \
  -d "{\"cliente_cnpj_cpf\": \"529.982.247-25\", \"cliente_nome\": \"Maria das Dores Souza\", \"valor_reais\": 450.00, \"data_vencimento\": \"$VENCIMENTO\", \"descricao\": \"Envio com credencial autorizada\"}")
echo "$RESPOSTA"
ID=$(echo "$RESPOSTA" | grep -o '"id_fatura":"[^"]*"' | head -1 | cut -d'"' -f4)

titulo "(d) Preflight CORS (OPTIONS) — esperado 200 com Access-Control-Allow-Origin"
curl -sS -i -X OPTIONS "$BASE/api/v1/faturas" \
  -H "Origin: http://localhost:3000" \
  -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: Content-Type, X-API-Key"

if [ -n "$ID" ]; then
  titulo "(e) GET da fatura $ID pelo dono — esperado 200 OK"
  curl -sS -i "$BASE/api/v1/faturas/$ID" -H "X-API-Key: $CHAVE"

  if [ -n "$OUTRA" ]; then
    titulo "(f) BOLA: outro emissor tenta ler/cancelar $ID — esperado 404"
    curl -sS -i "$BASE/api/v1/faturas/$ID" -H "X-API-Key: $OUTRA"
    echo
    curl -sS -i -X DELETE "$BASE/api/v1/faturas/$ID" -H "X-API-Key: $OUTRA"
  fi
fi
echo
