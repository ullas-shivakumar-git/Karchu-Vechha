from fastapi import FastAPI
from app.routes import listen

app = FastAPI()
app.include_router(listen.router)

