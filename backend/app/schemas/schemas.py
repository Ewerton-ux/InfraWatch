from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Optional, List
from datetime import datetime

# Token
class Token(BaseModel):
    access_token: str
    token_type: str
    user: dict

class TokenPayload(BaseModel):
    sub: Optional[str] = None

# User
class UserBase(BaseModel):
    email: EmailStr
    full_name: Optional[str] = None
    role: str = "operator"
    is_active: bool = True

class UserCreate(UserBase):
    password: str = Field(min_length=12, max_length=128)

class UserResponse(UserBase):
    id: int
    created_at: datetime
    class Config:
        from_attributes = True

# Server
class ServerBase(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    hostname: str = Field(min_length=2, max_length=255)
    ip_address: str = Field(min_length=7, max_length=45)
    environment: str = Field(default="production", pattern="^(production|staging|development)$")
    cpu_warning: float = Field(default=75.0, ge=0.0, le=100.0)
    cpu_critical: float = Field(default=90.0, ge=0.0, le=100.0)
    memory_warning: float = Field(default=80.0, ge=0.0, le=100.0)
    memory_critical: float = Field(default=90.0, ge=0.0, le=100.0)

    @field_validator("cpu_critical", "memory_critical")
    @classmethod
    def critical_must_exceed_warning(cls, value: float, info):
        return value

class ServerCreate(ServerBase):
    pass

class ServerResponse(ServerBase):
    id: int
    status: str
    agent_token: Optional[str] = None
    last_seen_at: Optional[datetime] = None
    created_at: datetime
    class Config:
        from_attributes = True

# Metrics
class MetricCreate(BaseModel):
    server_id: int = Field(gt=0)
    cpu_percent: float = Field(ge=0.0, le=100.0)
    memory_percent: float = Field(ge=0.0, le=100.0)
    disk_percent: float = Field(ge=0.0, le=100.0)
    network_latency_ms: float = Field(default=0.0, ge=0.0)

class MetricResponse(MetricCreate):
    id: int
    timestamp: datetime
    class Config:
        from_attributes = True

# Alerts
class AlertBase(BaseModel):
    server_id: Optional[int] = Field(default=None, gt=0)
    severity: str = Field(pattern="^(INFO|WARNING|CRITICAL)$")
    message: str = Field(min_length=3, max_length=1000)

class AlertCreate(AlertBase):
    pass

class AlertResponse(AlertBase):
    id: int
    resolved: bool
    created_at: datetime
    resolved_at: Optional[datetime] = None
    class Config:
        from_attributes = True

# Dashboard Overview
class DashboardOverview(BaseModel):
    total_servers: int
    healthy_servers: int
    warning_servers: int
    critical_servers: int
    total_active_alerts: int
    average_cpu: float
    average_memory: float
