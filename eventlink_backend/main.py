"""
main.py
Point d'entrée de l'API EventLink.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes import auth_routes, groupe_routes, event_routes

app = FastAPI(title="EventLink API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_routes.router, prefix="/auth", tags=["auth"])
app.include_router(groupe_routes.router, prefix="/groupes", tags=["groupes"])
app.include_router(event_routes.router, prefix="/events", tags=["events"])


@app.get("/")
def health_check():
    return {"status": "EventLink API en ligne"}