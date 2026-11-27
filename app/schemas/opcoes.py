"""Schemas das listas fixas de categorias e níveis."""

from pydantic import BaseModel


class OpcaoResponse(BaseModel):
    id: int
    nome: str
