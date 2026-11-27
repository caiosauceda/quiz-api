"""Schemas e exceções de erro padrão da API."""

from pydantic import BaseModel


class ErroResponse(BaseModel):
    code: str
    message: str


class AppException(Exception):
    """Exceção de negócio para retornar erros padronizados da API."""

    def __init__(self, status_code: int, code: str, message: str, data: dict | None = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.data = data
        super().__init__(message)
