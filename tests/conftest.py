"""Configuração comum da suíte: chaves de teste injetadas no ambiente.

As chaves reais ficam só nas variáveis de ambiente do Render. Aqui usamos
valores fictícios, definidos antes de qualquer requisição.
"""

import os

CHAVE_PRINCIPAL = "chave-teste-payflow-gestao-0001"
CHAVE_OUTRO_EMISSOR = "chave-teste-ver-o-peso-0002"

os.environ["API_KEY_SECRETA"] = CHAVE_PRINCIPAL
os.environ["API_KEYS"] = f"loja-ver-o-peso:{CHAVE_OUTRO_EMISSOR}"
