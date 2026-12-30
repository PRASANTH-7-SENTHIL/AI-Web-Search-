"""Health check response schema."""

from typing import Dict, Union
from pydantic import BaseModel


class HealthCheckResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    timestamp: str
    integrations: Dict[str, Union[bool, str]]
