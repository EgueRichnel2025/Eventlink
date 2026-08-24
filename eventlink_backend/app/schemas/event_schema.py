from pydantic import BaseModel
from typing import Optional, List


class EventCreate(BaseModel):
    lien: str
    description: str
    image_url: Optional[str] = None


class EventStatutUpdate(BaseModel):
    nouveau_statut: str


class CommentaireCreate(BaseModel):
    texte: str


class CommentaireOut(BaseModel):
    user_id: str
    texte: str
    date: str


class EventOut(BaseModel):
    id: str
    groupe_id: str
    lien: str
    description: str
    image_url: Optional[str] = None
    ajoute_par: str
    date_ajout: str
    statut_membres: dict
    commentaires: List[CommentaireOut] = []