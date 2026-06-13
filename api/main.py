import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import init_pool, close_pool
from .routes import repos as repos_routes
from .routes import files as files_routes
from .routes import history as history_routes
from .routes import explain as explain_routes
from .webhook import router as webhook_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_pool()
    yield
    await close_pool()


app = FastAPI(title="Onboarder", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(webhook_router)
app.include_router(repos_routes.router)
app.include_router(files_routes.router)
app.include_router(history_routes.router)
app.include_router(explain_routes.router)


@app.get("/")
async def root():
    return {"service": "onboarder", "ok": True}
