from fastapi import FastAPI
from contextlib import asynccontextmanager


from app.db import init_db
from app.routers import main_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield

app = FastAPI(title="parlame-api", lifespan=lifespan)
app.include_router(main_router)
