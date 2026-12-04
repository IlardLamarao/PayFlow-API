# PayFlow API

API RESTful de faturamento e cobranças Pix/Boleto da fintech **PayFlow Gestão**
(Domínio 7). Projeto extraclasse da disciplina *Computação em Nuvem e Arquitetura
Orientada a Serviços (SOA)*, IFPA Campus Ananindeua — **Marco 1** (API e DTOs) e
**Marco 2** (blindagem, CORS, Docker e deploy contínuo no Render).

**Stack:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 + SQLite, Uvicorn, Docker (Alpine), Render.

**Produção:** `https://payflow-api.onrender.com` · Swagger em `/docs` · healthcheck em `/api/v1/health`

- Persistência em **SQLite** (arquivo `payflow.db`, criado automaticamente).
- Pix copia-e-cola no padrão **BR Code EMV** do Banco Central, com **CRC16-CCITT**.
- CPF/CNPJ validados pelos **dígitos verificadores**, com ou sem máscara.
- Erros sempre no formato `{codigo_erro, mensagem, timestamp}`, com **400** no lugar do 422 e sem stack trace.

## Marco 2 — o que mudou

| Camada | Implementação | Onde |
|---|---|---|
| Transporte (HTTPS/TLS) | Certificado e proxy reverso do Render; o uvicorn roda com `--proxy-headers` | `Dockerfile` |
| CORS / preflight | `CORSMiddleware` com origens de `CORS_ALLOWED_ORIGINS`, métodos `GET/POST/PUT/DELETE/OPTIONS`, cabeçalhos `Content-Type, Authorization, X-API-Key`, cache de 1 h | `app/main.py` |
| Autenticação stateless | Cabeçalho `X-API-Key` validado em tempo constante (`hmac.compare_digest`); sem chave ou chave errada → **401** com JSON padronizado e `WWW-Authenticate` | `app/security.py` |
| Autorização por objeto (anti-BOLA) | Cada chave identifica um **emissor**; toda consulta filtra por `emissor_id`. Fatura de outro emissor → **404** idêntico ao de ID inexistente | `app/services.py` |
| Container | Dockerfile multi-stage em `python:3.12-alpine`, usuário não-root, `HEALTHCHECK`, sem pip/cache/testes na imagem | `Dockerfile`, `.dockerignore` |
| Deploy contínuo | Web Service Docker no Render ligado à branch `main` (auto-deploy) e Blueprint `render.yaml` | `render.yaml` |
| Segredos | Nenhuma chave no código: tudo vem de variáveis de ambiente | `.env.example` |

Rotas públicas: `GET /api/v1/health`, `/docs`, `/redoc`, `/openapi.json`. Todas as rotas de negócio exigem `X-API-Key`.

## Como executar

```bash
git clone https://github.com/IlardLamarao/PayFlow-API.git
cd PayFlow-API

python -m venv .venv
source .venv/bin/activate          # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

export API_KEY_SECRETA="uma-chave-local-com-16+-caracteres"   # PowerShell: $env:API_KEY_SECRETA="..."
uvicorn app.main:app --reload
```

| Recurso | Endereço |
|---|---|
| Swagger UI | http://127.0.0.1:8000/docs |
| ReDoc | http://127.0.0.1:8000/redoc |
| OpenAPI (JSON) | http://127.0.0.1:8000/openapi.json |

### Variáveis de ambiente

| Variável | Padrão | Uso |
|---|---|---|
| `API_KEY_SECRETA` | — (**obrigatória**) | Chave do emissor principal `payflow-gestao` (mínimo 16 caracteres). Sem nenhuma chave, a API responde 401 em tudo |
| `API_KEYS` | — | Emissores extras: `emissor:chave,emissor2:chave2` (usado para demonstrar o anti-BOLA) |
| `CORS_ALLOWED_ORIGINS` | `*` | Origens liberadas no CORS, separadas por vírgula |
| `DATABASE_URL` | `sqlite:///./payflow.db` | Banco de dados |
| `PIX_CHAVE` | chave aleatória fictícia | Chave Pix do recebedor no BR Code |
| `PIX_RECEBEDOR` | `PAYFLOW GESTAO` | Nome do recebedor no BR Code |
| `PIX_CIDADE` | `BELEM` | Cidade do recebedor no BR Code |

Para zerar os dados, pare a API e apague o arquivo `payflow.db`. Gere uma chave forte com
`python -c "import secrets; print(secrets.token_urlsafe(32))"`.

## Docker

```bash
docker build -t api-nuvem-marco2:v1 .
docker images | grep api-nuvem-marco2          # imagem Alpine enxuta

docker run -d -p 5000:5000 --name api-teste \
  -e API_KEY_SECRETA="teste_local_123_chave_longa" \
  -e API_KEYS="loja-ver-o-peso:chave-do-outro-emissor-999" \
  api-nuvem-marco2:v1

./scripts/bateria_testes.sh http://localhost:5000 teste_local_123_chave_longa chave-do-outro-emissor-999
docker stop api-teste && docker rm api-teste
```

A imagem escuta na porta `5000` por padrão e respeita a variável `PORT` (o Render injeta a dele).

## Deploy no Render

1. **New + → Web Service**, conecte o repositório `IlardLamarao/PayFlow-API`, branch `main`.
2. **Runtime: Docker**, **Instance Type: Free**, **Health Check Path:** `/api/v1/health`, **Auto-Deploy:** On Commit.
3. Em **Environment Variables**, cadastre `API_KEY_SECRETA` (e, opcionalmente, `API_KEYS`) com valores longos e aleatórios.
4. **Create Web Service** e aguarde o status **Live**.

Alternativa: **New + → Blueprint** lê o `render.yaml` e cria o serviço com a mesma configuração.

> O plano Free hiberna o serviço após ~15 min sem tráfego (a primeira requisição depois disso demora ~1 min)
> e o disco é efêmero: o SQLite é recriado a cada deploy/reinício. Para dados persistentes, aponte
> `DATABASE_URL` para um PostgreSQL gerenciado.

Com a URL pública, rode a bateria de evidências: `./scripts/bateria_testes.sh https://payflow-api.onrender.com "$API_KEY" "$OUTRA_KEY"`.

## Como testar

### Testes automatizados (pytest)

```bash
pytest -v
```

Cada teste de endpoint roda num SQLite em memória isolado, sem tocar no
`payflow.db`. A suíte cobre:

| Arquivo | O que testa |
|---|---|
| `tests/test_validators.py` | CPF/CNPJ: dígitos verificadores, máscara e CNPJ alfanumérico |
| `tests/test_pix.py` | Montagem do BR Code EMV e CRC16 |
| `tests/test_schemas.py` | Validações dos DTOs |
| `tests/test_database.py` | Modelo ORM e persistência |
| `tests/test_erros.py` | Formato padronizado de erro (400 no lugar de 422, sem stack trace) |
| `tests/test_endpoints.py` | Sucesso e erro dos 4 endpoints |
| `tests/test_bordas.py` | Bordas: CNPJ com máscara, extrato com canceladas, vencimento hoje, contrato do Swagger |
| `tests/test_seguranca.py` | Marco 2: 401 em todas as rotas protegidas, anti-BOLA, preflight CORS, healthcheck e cabeçalhos de segurança |

### Postman

1. Importe no Postman os dois arquivos da raiz do projeto:
   - `PayFlow-API-Collection.postman_collection.json` (coleção)
   - `PayFlow-API-Local.postman_environment.json` (ambiente com `base_url`)
2. Selecione o ambiente **PayFlow API - Local** e suba a API.
3. Rode a coleção inteira no **Collection Runner**, na ordem das pastas.

A coleção tem 21 requisições com casos **200/201/400/404** de cada endpoint e
testes automáticos em cada uma. As requisições de criação salvam os IDs gerados
em variáveis (`id_fatura`, `id_fatura_cnpj`, `id_fatura_cancelar`) usadas pelas
seguintes, e as datas de vencimento (hoje, futuro, passado) são calculadas num
script de pré-requisição, então a coleção funciona em qualquer dia.

## Endpoints

| Verbo | Rota | Sucesso | Erros |
|---|---|---|---|
| GET | `/api/v1/health` (público) | 200 `{status: ONLINE}` | 503 (banco indisponível) |
| POST | `/api/v1/faturas` | 201 + `FaturaDTO` com Pix | 400 (valor <= 0, vencimento no passado, CPF/CNPJ inválido, campo ausente) |
| GET | `/api/v1/faturas/{id_fatura}` | 200 + `FaturaDTO` | 404 (inexistente ou de outro emissor) |
| GET | `/api/v1/clientes/{cnpj_cpf}/extrato` | 200 + `ExtratoClienteDTO` | 400 (documento inválido), 404 (cliente sem faturas) |
| PUT | `/api/v1/faturas/{id_fatura}/pagar` | 200 + `FaturaDTO` (PAGA) | 400 (já PAGA/CANCELADA, forma de pagamento inválida), 404 |
| DELETE | `/api/v1/faturas/{id_fatura}` | 200 + `CancelamentoDTO` | 400 (já PAGA ou CANCELADA), 404 |

Todas as rotas, exceto `/health`, respondem **401** sem `X-API-Key` válida.

Ciclo de vida da fatura: `PENDENTE` → `PAGA` ou `PENDENTE` → `CANCELADA`.

## Exemplos com curl

> No Windows, rode os exemplos no Git Bash ou WSL. No PowerShell, troque `curl` por `curl.exe`
> e ajuste as aspas do JSON.

**Gerar fatura (201):**

```bash
curl -X POST http://127.0.0.1:8000/api/v1/faturas \
  -H "X-API-Key: $API_KEY_SECRETA" \
  -H "Content-Type: application/json" \
  -d '{
        "cliente_cnpj_cpf": "529.982.247-25",
        "cliente_nome": "Maria das Dores Souza",
        "valor_reais": 450.00,
        "data_vencimento": "2026-12-15",
        "descricao": "Mensalidade de novembro/2026"
      }'
```

```json
{
  "id_fatura": "FAT-2026-001",
  "cliente_nome": "Maria das Dores Souza",
  "valor_reais": 450.0,
  "data_vencimento": "2026-12-15",
  "linha_digitavel_pix": "00020101021226580014br.gov.bcb.pix0136...6304XXXX",
  "status": "PENDENTE",
  "data_emissao": "2026-11-19T17:30:00Z",
  "data_pagamento": null
}
```

**Consultar extrato (200):**

```bash
curl -H "X-API-Key: $API_KEY_SECRETA" http://127.0.0.1:8000/api/v1/clientes/52998224725/extrato
```

```json
{
  "cliente_cnpj_cpf": "52998224725",
  "cliente_nome": "Maria das Dores Souza",
  "total_pendente_reais": 450.0,
  "total_pago_reais": 0.0,
  "faturas": [ { "id_fatura": "FAT-2026-001", "status": "PENDENTE", "...": "..." } ]
}
```

**Registrar pagamento (200):**

```bash
curl -X PUT http://127.0.0.1:8000/api/v1/faturas/FAT-2026-001/pagar \
  -H "X-API-Key: $API_KEY_SECRETA" \
  -H "Content-Type: application/json" \
  -d '{"forma_pagamento": "PIX", "codigo_comprovante": "TRX998123"}'
```

**Cancelar fatura (200):**

```bash
curl -X DELETE -H "X-API-Key: $API_KEY_SECRETA" http://127.0.0.1:8000/api/v1/faturas/FAT-2026-002
```

```json
{"mensagem": "Fatura cancelada com sucesso.", "id_fatura": "FAT-2026-002", "status": "CANCELADA"}
```

**Erro: vencimento no passado (400):**

```bash
curl -X POST http://127.0.0.1:8000/api/v1/faturas \
  -H "X-API-Key: $API_KEY_SECRETA" \
  -H "Content-Type: application/json" \
  -d '{"cliente_cnpj_cpf": "52998224725", "cliente_nome": "Maria", "valor_reais": 10, "data_vencimento": "2026-01-10", "descricao": "Teste"}'
```

```json
{"codigo_erro": "VENCIMENTO_NO_PASSADO", "mensagem": "A data de vencimento 2026-01-10 está no passado.", "timestamp": "2026-11-19T14:30:00Z"}
```

**Erro: fatura inexistente (404):**

```bash
curl -X DELETE -H "X-API-Key: $API_KEY_SECRETA" http://127.0.0.1:8000/api/v1/faturas/FAT-2026-999
```

```json
{"codigo_erro": "FATURA_NAO_ENCONTRADA", "mensagem": "Fatura FAT-2026-999 não encontrada.", "timestamp": "2026-11-19T14:30:00Z"}
```

## Formato de erro

Toda resposta de erro segue o mesmo JSON, sem stack trace:

```json
{"codigo_erro": "RECURSO_NAO_ENCONTRADO", "mensagem": "Descrição clara do erro.", "timestamp": "2026-11-05T14:30:00Z"}
```

| `codigo_erro` | Status | Quando |
|---|---|---|
| `CREDENCIAL_AUSENTE` | 401 | Requisição sem o cabeçalho `X-API-Key` |
| `CREDENCIAL_INVALIDA` | 401 | `X-API-Key` que não corresponde a nenhum emissor |
| `REQUISICAO_INVALIDA` | 400 | Corpo inválido: campo ausente, tipo errado, valor <= 0, CPF/CNPJ inválido, forma de pagamento fora de PIX/BOLETO, JSON malformado |
| `VENCIMENTO_NO_PASSADO` | 400 | `data_vencimento` anterior a hoje |
| `DOCUMENTO_INVALIDO` | 400 | CPF/CNPJ inválido na URL do extrato |
| `FATURA_JA_PAGA` | 400 | Pagar ou cancelar uma fatura PAGA |
| `FATURA_CANCELADA` | 400 | Pagar uma fatura CANCELADA |
| `FATURA_JA_CANCELADA` | 400 | Cancelar uma fatura já CANCELADA |
| `CLIENTE_SEM_FATURAS` | 404 | Extrato de cliente sem faturas |
| `FATURA_NAO_ENCONTRADA` | 404 | ID de fatura inexistente |
| `RECURSO_NAO_ENCONTRADO` | 404 | Rota inexistente |
| `ERRO_INTERNO` | 500 | Erro inesperado (detalhe só no log do servidor) |

## Decisões de especificação

- Cancelar fatura já CANCELADA retorna 400 (a ficha só proíbe cancelar fatura PAGA).
- `forma_pagamento` aceita somente `PIX` e `BOLETO`; outro valor retorna 400.
- Erros de validação do FastAPI (422 por padrão) viram 400 com o JSON padrão; o 422 também foi removido da documentação do Swagger.
- ID da fatura no formato `FAT-{ano}-{sequencial}`; a busca por ID ignora maiúsculas/minúsculas.
- `FaturaDTO` tem o campo opcional `data_pagamento` (null enquanto a fatura não é paga).
- CPF/CNPJ aceito com ou sem máscara e gravado só com dígitos; a busca do extrato ignora a máscara.
  Na URL do extrato, o CNPJ deve ir só com dígitos, pois a barra da máscara (`/`) é separador de rota.
- Extrato: `total_pendente_reais` soma as PENDENTE e `total_pago_reais` as PAGA; as CANCELADA aparecem na lista, mas ficam fora dos totais.
- Vencimento no passado retorna 400; vencimento hoje é válido ("hoje" no fuso de Belém, UTC-3).
- Chave Pix fictícia, com recebedor `PAYFLOW GESTAO` e cidade `BELEM`.

## Estrutura do projeto

```
PayFlow-API/
├── app/
│   ├── main.py         # app FastAPI, endpoints, CORS, healthcheck, Swagger e erros globais
│   ├── security.py     # autenticação X-API-Key por emissor (Marco 2)
│   ├── schemas.py      # DTOs de entrada, saída e erro
│   ├── services.py     # regras de negócio (criar, extrato, pagar, cancelar)
│   ├── database.py     # engine SQLite, sessão e modelo ORM
│   ├── exceptions.py   # exceções de domínio (400/401/404/409)
│   ├── validators.py   # validação de CPF/CNPJ
│   └── pix.py          # gerador de BR Code (Pix copia-e-cola) com CRC16
├── tests/              # testes pytest (unidade, endpoints, bordas e segurança)
├── scripts/bateria_testes.sh   # bateria curl do Marco 2 (local ou Render)
├── Dockerfile          # multi-stage, python:3.12-alpine, usuário não-root
├── .dockerignore
├── render.yaml         # Blueprint do Render (deploy contínuo)
├── .env.example        # modelo das variáveis (sem segredos)
├── PayFlow-API-Collection.postman_collection.json
├── PayFlow-API-Local.postman_environment.json
├── PayFlow-API-Render.postman_environment.json
├── requirements.txt    # dependências de produção (versões fixadas)
├── requirements-dev.txt
├── pytest.ini
└── README.md
```

## Checklist do Marco 1

- [x] **Histórico Git:** 3 commits, um por integrante (fundação, endpoints, documentação)
- [x] **4 endpoints** da ficha com verbos, rotas e status codes corretos (201/200/400/404)
- [x] **DTOs** em todas as entradas e saídas, sem expor o modelo ORM
- [x] **Erros padronizados** `{codigo_erro, mensagem, timestamp}`, 400 no lugar de 422, sem stack trace
- [x] **Documentação:** Swagger em `/docs` com exemplos e coleção Postman exportada na raiz

## Checklist do Marco 2

- [x] **Req. 1 — Autenticação:** `X-API-Key` em todas as rotas de negócio; 401 com JSON explicativo
- [x] **Req. 2 — CORS:** cabeçalhos `Access-Control-Allow-*` e preflight `OPTIONS` respondido
- [x] **Req. 3 — BOLA:** faturas isoladas por emissor em consulta, pagamento, cancelamento e extrato
- [x] **Req. 4 — Dockerfile:** `python:3.12-alpine`, multi-stage, uvicorn de produção
- [x] **Req. 5 — `.dockerignore`:** sem venv, caches, `.env`, `.git` e testes na imagem
- [x] **Req. 6/8 — Render:** Web Service Docker, auto-deploy da `main`, URL HTTPS pública
- [x] **Req. 7 — Segredos:** chaves lidas do ambiente, nenhuma no repositório

## Divisão do trabalho

- [x] **Parte 1 (Integrante 1):** base do projeto, DTOs, banco, validadores, gerador Pix e erros globais
- [x] **Parte 2 (Integrante 2):** services e os 4 endpoints
- [x] **Parte 3 (Integrante 3):** coleção Postman, revisão do Swagger, testes de borda e README final
