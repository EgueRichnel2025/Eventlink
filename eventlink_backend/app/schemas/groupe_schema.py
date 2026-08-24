from pydantic import BaseModel
from typing import List


class GroupeCreate(BaseModel):
    nom: str


class GroupeJoin(BaseModel):
    code_invitation: str
    user_id: str


class GroupeOut(BaseModel):
    id: str
    nom: str
    code_invitation: str
    membres: List[str]