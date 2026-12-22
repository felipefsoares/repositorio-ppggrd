from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.exceptions import registrar_handlers
from app.modules.classificacoes.router import router as listas_router
from app.modules.classificacoes.router import router_admin as listas_admin_router
from app.modules.contas.router import router as contas_router
from app.modules.produtos.router import router as produtos_router
from app.modules.produtos.router import router_admin as arquivos_admin_router
from app.modules.trabalhos.router import router as trabalhos_router
from app.modules.trabalhos.router import router_admin as trabalhos_admin_router
from app.modules.trabalhos.router import router_inicio as inicio_router
from app.modules.trabalhos.router import router_painel as painel_admin_router

PREFIXO_API = "/api/v1"

app = FastAPI(
    title="Catálogo da Produção Acadêmica do PPGGRD/UFPA",
    version="1.0.0",
    description="API do catálogo público da produção do Programa e da área restrita de cadastro.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Location", "Content-Disposition"],
)

registrar_handlers(app)

app.include_router(contas_router, prefix=PREFIXO_API)
app.include_router(listas_router, prefix=PREFIXO_API)
app.include_router(listas_admin_router, prefix=PREFIXO_API)
app.include_router(trabalhos_router, prefix=PREFIXO_API)
app.include_router(trabalhos_admin_router, prefix=PREFIXO_API)
app.include_router(inicio_router, prefix=PREFIXO_API)
app.include_router(arquivos_admin_router, prefix=PREFIXO_API)
app.include_router(produtos_router, prefix=PREFIXO_API)
app.include_router(painel_admin_router, prefix=PREFIXO_API)
