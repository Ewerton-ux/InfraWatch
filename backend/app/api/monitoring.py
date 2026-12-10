import secrets
import random
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Header, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_operator
from app.core.database import get_db
from app.models.entities import Alert, MetricLog, Server, User
from app.schemas.schemas import (
    AlertCreate,
    AlertResponse,
    DashboardOverview,
    MetricCreate,
    MetricResponse,
    ServerCreate,
    ServerResponse,
)

router = APIRouter(prefix="/monitoring", tags=["Monitoramento e Infraestrutura"])


@router.get("/servers", response_model=List[ServerResponse])
def get_servers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.query(Server).order_by(Server.name.asc()).all()


@router.post("/servers", response_model=ServerResponse)
def create_server(
    server_in: ServerCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_operator),
):
    existing = db.query(Server).filter(
        (Server.name == server_in.name) | (Server.hostname == server_in.hostname)
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Nome ou hostname já cadastrado")

    if server_in.cpu_warning >= server_in.cpu_critical:
        raise HTTPException(status_code=422, detail="cpu_warning deve ser menor que cpu_critical")
    if server_in.memory_warning >= server_in.memory_critical:
        raise HTTPException(status_code=422, detail="memory_warning deve ser menor que memory_critical")

    server = Server(
        name=server_in.name,
        hostname=server_in.hostname,
        ip_address=server_in.ip_address,
        environment=server_in.environment,
        cpu_warning=server_in.cpu_warning,
        cpu_critical=server_in.cpu_critical,
        memory_warning=server_in.memory_warning,
        memory_critical=server_in.memory_critical,
        status="OFFLINE",
        agent_token=secrets.token_urlsafe(32),
    )
    db.add(server)
    db.commit()
    db.refresh(server)
    return server


@router.delete("/servers/{server_id}")
def delete_server(
    server_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_operator),
):
    server = db.query(Server).filter(Server.id == server_id).first()
    if not server:
        raise HTTPException(status_code=404, detail="Servidor não encontrado")
    db.delete(server)
    db.commit()
    return {"message": "Servidor removido com sucesso"}


@router.post("/metrics", response_model=MetricResponse)
def push_metric(
    metric_in: MetricCreate,
    x_agent_token: str = Header(..., min_length=20),
    db: Session = Depends(get_db),
):
    server = db.query(Server).filter(Server.id == metric_in.server_id).first()
    if not server:
        raise HTTPException(status_code=404, detail="Servidor não encontrado")
    if not server.agent_token or not secrets.compare_digest(server.agent_token, x_agent_token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token do agente inválido")

    now = datetime.utcnow()
    metric = MetricLog(
        server_id=server.id,
        cpu_percent=metric_in.cpu_percent,
        memory_percent=metric_in.memory_percent,
        disk_percent=metric_in.disk_percent,
        network_latency_ms=metric_in.network_latency_ms,
        timestamp=now,
    )
    db.add(metric)

    active_critical = db.query(Alert).filter(
        Alert.server_id == server.id,
        Alert.resolved == False,
        Alert.severity == "CRITICAL",
    ).first()

    if metric_in.cpu_percent >= server.cpu_critical or metric_in.memory_percent >= server.memory_critical:
        server.status = "CRITICAL"
        if not active_critical:
            db.add(Alert(
                server_id=server.id,
                severity="CRITICAL",
                message=(
                    f"Consumo crítico no servidor {server.name}: "
                    f"CPU {metric_in.cpu_percent:.1f}%, Memória {metric_in.memory_percent:.1f}%"
                ),
                resolved=False,
            ))
    elif metric_in.cpu_percent >= server.cpu_warning or metric_in.memory_percent >= server.memory_warning:
        server.status = "WARNING"
        active_warning = db.query(Alert).filter(
            Alert.server_id == server.id,
            Alert.resolved == False,
            Alert.severity == "WARNING",
        ).first()
        if not active_warning:
            db.add(Alert(
                server_id=server.id,
                severity="WARNING",
                message=f"Consumo elevado no servidor {server.name}",
                resolved=False,
            ))
    else:
        server.status = "ONLINE"
        for alert in db.query(Alert).filter(Alert.server_id == server.id, Alert.resolved == False).all():
            alert.resolved = True
            alert.resolved_at = now

    server.last_seen_at = now
    db.commit()
    db.refresh(metric)
    return metric


@router.get("/metrics/server/{server_id}", response_model=List[MetricResponse])
def get_server_metrics(
    server_id: int,
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    server = db.query(Server).filter(Server.id == server_id).first()
    if not server:
        raise HTTPException(status_code=404, detail="Servidor não encontrado")
    metrics = (
        db.query(MetricLog)
        .filter(MetricLog.server_id == server_id)
        .order_by(MetricLog.timestamp.desc())
        .limit(limit)
        .all()
    )
    return list(reversed(metrics))


@router.post("/simulate-tick")
def simulate_tick(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_operator),
):
    servers = db.query(Server).all()
    now = datetime.utcnow()
    for server in servers:
        if not server.agent_token:
            continue
        base_cpu = 30.0 if server.status != "CRITICAL" else 92.0
        base_mem = 40.0 if server.status != "CRITICAL" else 92.0
        cpu = round(max(5.0, min(99.0, base_cpu + random.uniform(-10, 15))), 1)
        mem = round(max(10.0, min(98.0, base_mem + random.uniform(-5, 8))), 1)
        db.add(MetricLog(
            server_id=server.id,
            cpu_percent=cpu,
            memory_percent=mem,
            disk_percent=60.0,
            network_latency_ms=round(random.uniform(1.2, 12.5), 2),
            timestamp=now,
        ))
        server.last_seen_at = now
        if cpu >= server.cpu_critical or mem >= server.memory_critical:
            server.status = "CRITICAL"
        elif cpu >= server.cpu_warning or mem >= server.memory_warning:
            server.status = "WARNING"
        else:
            server.status = "ONLINE"
    db.commit()
    return {"tick": True, "servers": len(servers)}


@router.post("/alerts", response_model=AlertResponse)
def create_alert(
    alert_in: AlertCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_operator),
):
    if alert_in.server_id is not None:
        server = db.query(Server).filter(Server.id == alert_in.server_id).first()
        if not server:
            raise HTTPException(status_code=404, detail="Servidor não encontrado")
    alert = Alert(**alert_in.model_dump(), resolved=False)
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


@router.get("/alerts", response_model=List[AlertResponse])
def get_alerts(
    resolved: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Alert)
    if resolved is not None:
        query = query.filter(Alert.resolved == resolved)
    return query.order_by(Alert.created_at.desc()).limit(100).all()


@router.put("/alerts/{alert_id}/resolve", response_model=AlertResponse)
def resolve_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_operator),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alerta não encontrado")
    alert.resolved = True
    alert.resolved_at = datetime.utcnow()
    db.commit()
    db.refresh(alert)
    return alert


@router.get("/overview", response_model=DashboardOverview)
def get_dashboard_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    servers = db.query(Server).all()
    now = datetime.utcnow()
    heartbeat_limit = now - timedelta(minutes=5)
    for server in servers:
        if server.last_seen_at and server.last_seen_at < heartbeat_limit and server.status != "OFFLINE":
            server.status = "OFFLINE"
    db.commit()

    total_servers = len(servers)
    healthy = sum(1 for server in servers if server.status == "ONLINE")
    warning = sum(1 for server in servers if server.status == "WARNING")
    critical = sum(1 for server in servers if server.status == "CRITICAL")
    active_alerts = db.query(Alert).filter(Alert.resolved == False).count()

    since = now - timedelta(minutes=15)
    recent_metrics = db.query(
        func.avg(MetricLog.cpu_percent).label("avg_cpu"),
        func.avg(MetricLog.memory_percent).label("avg_mem"),
    ).filter(MetricLog.timestamp >= since).first()

    return DashboardOverview(
        total_servers=total_servers,
        healthy_servers=healthy,
        warning_servers=warning,
        critical_servers=critical,
        total_active_alerts=active_alerts,
        average_cpu=round(float(recent_metrics.avg_cpu or 0.0), 2),
        average_memory=round(float(recent_metrics.avg_mem or 0.0), 2),
    )
