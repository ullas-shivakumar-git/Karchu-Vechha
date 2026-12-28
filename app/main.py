from contextlib import asynccontextmanager

from fastapi import FastAPI
from app.routes import listen, nutrition, speak, summary
from app.services.sarvam_gateway import close_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await close_client()


app = FastAPI(lifespan=lifespan)
app.include_router(listen.router)
app.include_router(nutrition.router)
app.include_router(summary.router)
app.include_router(speak.router)
