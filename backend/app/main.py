from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text

from app.core.config import settings
from app.core.database import Base, engine, SessionLocal
from app.models.entities import User, Server, MetricLog, Alert
from app.core.security import get_password_hash
from app.api import auth, monitoring
from app.core.middleware import SecurityHeadersMiddleware
from app.core.logging import RequestLoggingMiddleware
import random
from datetime import datetime, timedelta

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Plataforma de Observabilidade e Monitoramento de Infraestrutura",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Agent-Token"],
)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestLoggingMiddleware)

Instrumentator().instrument(app).expose(app, endpoint="/metrics")
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(monitoring.router, prefix=settings.API_V1_STR)


@app.on_event("startup")
def startup_event():
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        admin_email = settings.DEFAULT_ADMIN_EMAIL
        admin_password = settings.DEFAULT_ADMIN_PASSWORD
        admin = db.query(User).filter(User.email == admin_email).first()

        if not admin:
            if settings.ENVIRONMENT == "production" and not admin_password:
                raise RuntimeError("DEFAULT_ADMIN_PASSWORD is required in production")
            admin_password = admin_password or "change-me-now"
            db.add(User(
                email=admin_email,
                full_name="InfraWatch Admin",
                hashed_password=get_password_hash(admin_password),
                role="admin",
            ))
            db.commit()

        if db.query(Server).count() == 0:
            servers = [
                Server(name="prod-k8s-master-01", hostname="k8s-m1.prod.local", ip_address="192.168.10.10", environment="production", status="ONLINE"),
                Server(name="prod-k8s-worker-01", hostname="k8s-w1.prod.local", ip_address="192.168.10.11", environment="production", status="ONLINE"),
                Server(name="prod-db-postgres-01", hostname="pg-primary.prod.local", ip_address="192.168.10.20", environment="production", status="WARNING"),
                Server(name="staging-api-gateway", hostname="gw-stg.internal", ip_address="192.168.20.15", environment="staging", status="ONLINE"),
                Server(name="redis-cache-cluster", hostname="redis-01.prod.local", ip_address="192.168.10.30", environment="production", status="ONLINE"),
            ]
            db.add_all(servers)
            db.commit()

            now = datetime.utcnow()
            for server in servers:
                base_cpu = 30.0 if server.status == "ONLINE" else 82.0
                base_mem = 45.0 if server.status == "ONLINE" else 88.0
                for i in range(20):
                    db.add(MetricLog(
                        server_id=server.id,
                        cpu_percent=round(max(5.0, min(99.0, base_cpu + random.uniform(-10, 15))), 1),
                        memory_percent=round(max(10.0, min(98.0, base_mem + random.uniform(-5, 8))), 1),
                        disk_percent=62.5,
                        network_latency_ms=round(random.uniform(1.2, 12.5), 2),
                        timestamp=now - timedelta(minutes=(20 - i) * 2),
                    ))

            db.add(Alert(
                server_id=servers[2].id,
                severity="WARNING",
                message="Alto consumo de memória detectado em prod-db-postgres-01 (> 85%)",
                resolved=False,
            ))
            db.commit()
    finally:
        db.close()


@app.get("/", include_in_schema=False)
def root():
    return {
        "status": "online",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "docs": "/docs",
        "metrics": "/metrics",
        "health": "/health/live",
    }


@app.get("/health/live", tags=["Operação"])
def liveness():
    return {"status": "alive"}


@app.get("/health/ready", tags=["Operação"])
def readiness():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="Banco de dados indisponível")
    finally:
        db.close()
    return {"status": "ready"}
