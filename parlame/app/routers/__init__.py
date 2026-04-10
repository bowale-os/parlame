from fastapi import APIRouter
from app.routers import auth, contact

main_router = APIRouter()

main_router.include_router(auth.router, prefix="/auth", tags=["auth"])
main_router.include_router(contact.router, prefix="/contact", tags=["contact"])
