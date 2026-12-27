from fastapi import FastAPI
from app.routes import listen, nutrition, speak, summary


app = FastAPI()
app.include_router(listen.router)
app.include_router(nutrition.router)
app.include_router(summary.router)
app.include_router(speak.router)
