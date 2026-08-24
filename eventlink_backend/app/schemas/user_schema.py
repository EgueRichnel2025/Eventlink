from pydantic import BaseModel, EmailStr
from typing import Optional


class UserCreate(BaseModel):
    nom: str
    email: EmailStr
    mot_de_passe: str


class UserLogin(BaseModel):
    email: EmailStr
    mot_de_passe: str


class UserOut(BaseModel):
    id: str
    nom: str
    email: str
    groupe_id: Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    nouveau_mot_de_passe: str