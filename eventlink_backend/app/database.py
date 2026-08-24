"""
database.py
Connexion à MongoDB via Motor (driver async).
"""

from motor.motor_asyncio import AsyncIOMotorClient
from app.config import MONGO_URI

client = AsyncIOMotorClient(MONGO_URI)
database = client["eventlink"]


def get_collection(nom_collection: str):
    """Retourne une collection MongoDB par son nom."""
    return database[nom_collection]