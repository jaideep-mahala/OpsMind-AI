# app/api/v1/router.py
from fastapi import APIRouter

from app.api.v1.endpoints import chat, documents, investigations, knowledge, retrieval

api_router = APIRouter()
api_router.include_router(documents.router)
api_router.include_router(knowledge.router)
api_router.include_router(chat.router)
api_router.include_router(retrieval.router)
api_router.include_router(investigations.router)
