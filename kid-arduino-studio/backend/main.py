import inspect
import os
import json
import subprocess
import threading
from typing import List, Optional
from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv

os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"

from schemas import (
    ProjeTasarimi,
    CircuitNetlist,
    WiringDesignResponse,
    LogicDesignResponse,
    SavedProjectEntry,
    AILogEntry,
)
from prompt_filter import validate_project_prompt
from ai_service import (
    generate_wiring_only,
    generate_logic_and_code_for_wiring,
    generate_full_project_one_shot,
    generate_full_project_stream,
    generate_revised_project_stream,
    fix_arduino_code,
    get_all_available_models,
)
from app.repositories.ai_logs_repo import (
    get_ai_logs,
    clear_ai_logs,
)
from arduino_service import (
    get_connected_ports,
    compile_and_upload,
    stream_serial_port_events,
    websocket_serial_bridge,
    find_arduino_cli_binary,
    ensure_starter_kit_libraries,
)
from app.config import (
    CSRF_HEADER_NAME,
    OLLAMA_API_BASE,
    get_cors_allowed_origins,
)
from app.db.models import User
from app.db.session import get_db, get_session_local, init_db
from app.auth.deps import authenticate_websocket, get_current_user, require_role
from app.repositories.scoped_repo import ScopedRepository, get_scoped_repo
from app.services.auth_service import bootstrap_super_admin_from_env
from app.routers.auth_router import router as auth_router
from app.routers.school_router import router as school_router
from app.routers.teacher_router import router as teacher_router
from app.routers.super_admin_router import router as super_admin_router
from app.routers.consent_media_router import router as consent_media_router
from app.routers.individual_router import router as individual_router

load_dotenv()

_fastapi_kwargs = {
    "title": "Kid Arduino Studio Backend",
    "description": "Çocuklar İçin AI Destekli Görsel Arduino Stüdyosu API",
    "version": "2.0.0",
}
if "telemetry" in inspect.signature(FastAPI.__init__).parameters:
    _fastapi_kwargs["telemetry"] = {
        "tracing": False,
        "metrics": False,
        "logs": False,
        "auto_configure": False,
    }

app = FastAPI(**_fastapi_kwargs)

# CORS yapılandırması (.env'den gelen izinli origin listesine daraltıldı; '*' kaldırıldı)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", CSRF_HEADER_NAME],
)

app.include_router(auth_router)
app.include_router(school_router)
app.include_router(teacher_router)
app.include_router(super_admin_router)
app.include_router(consent_media_router)
app.include_router(individual_router)


@app.on_event("startup")
def on_app_startup():
    """Sunucu başlarken veritabanını hazırlar, varsa ilk super_admin'i oluşturur ve temel kit kütüphanelerini doğrular."""
    init_db()
    session_factory = get_session_local()
    with session_factory() as db:
        bootstrap_super_admin_from_env(db)
    cli = find_arduino_cli_binary()
    if cli:
        t = threading.Thread(target=ensure_starter_kit_libraries, args=(cli,), daemon=True)
        t.start()


DEFAULT_OLLAMA_URL = OLLAMA_API_BASE
MAKER_ROLES = ("student", "teacher", "school_admin", "school_staff")


# ---------------------------------------------------------
# İstek Modelleri (API anahtarları artık istemciden kabul edilmez!)
# ---------------------------------------------------------

class GenerateRequest(BaseModel):
    prompt: str
    inventory: List[str]
    model: Optional[str] = None


class GenerateLogicRequest(BaseModel):
    prompt: str
    proje_adi: Optional[str] = "Akıllı Arduino Projem"
    netlist: CircuitNetlist
    model: Optional[str] = None


class SaveProjectRequest(BaseModel):
    id: Optional[str] = None
    prompt: Optional[str] = ""
    badge: Optional[str] = "AI Tasarımım ✨"
    status: Optional[str] = None
    project: ProjeTasarimi


class UploadRequest(BaseModel):
    code: str
    port: Optional[str] = None


class FixCodeRequest(BaseModel):
    code: str
    error: str
    project_context: Optional[str] = ""
    model: Optional[str] = None


class ReviseProjectRequest(BaseModel):
    current_project: ProjeTasarimi
    revision_prompt: str
    inventory: List[str]
    model: Optional[str] = None


# ---------------------------------------------------------
# 1. PUBLIC ENDPOINT
# ---------------------------------------------------------

@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "Kid Arduino Studio API",
        "version": "2.0.0",
    }


# ---------------------------------------------------------
# 2. KİMLİK DOĞRULAMALI & ROL KORUMALI ENDPOINT'LER
# ---------------------------------------------------------

@app.get("/api/models")
def list_available_models(_actor: User = Depends(get_current_user)):
    """Sunucu tarafında izin verilen aktif AI model bilgisini döner (API anahtarı sızdırmaz)."""
    try:
        from app.services.settings_service import get_public_models_response
        return get_public_models_response()
    except Exception:
        info = get_all_available_models(ollama_url=DEFAULT_OLLAMA_URL)
        info.pop("configured_keys", None)
        return info


@app.get("/api/ports")
def list_ports(_actor: User = Depends(require_role(*MAKER_ROLES))):
    """Bağlı seri portları ve Arduino kartlarını listeler."""
    ports = get_connected_ports()
    return {"ports": ports}


@app.get("/api/ai-logs", response_model=List[AILogEntry])
def list_ai_logs_endpoint(_actor: User = Depends(require_role("super_admin"))):
    """Yalnız super_admin erişebilir; kişisel/proje içerikleri KVKK gereği maskelenir."""
    return get_ai_logs(redact_prompts=True)


@app.delete("/api/ai-logs")
def clear_ai_logs_endpoint(_actor: User = Depends(require_role("super_admin"))):
    """Yalnız super_admin yapay zeka log geçmişini temizleyebilir."""
    clear_ai_logs()
    return {"cleared": True}


@app.get("/api/mock-projects")
def list_mock_projects(_actor: User = Depends(require_role(*MAKER_ROLES))):
    return []


@app.get("/api/projects", response_model=List[SavedProjectEntry])
def list_saved_projects_endpoint(
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("student", "teacher", "school_admin", "school_staff", "parent")),
):
    """Kurum ve rol kapsamına göre erişilebilir projeleri listeler (super_admin erişemez -> 403)."""
    return repo.list_projects()


@app.get("/api/projects/{project_id}", response_model=SavedProjectEntry)
def get_project_detail_endpoint(
    project_id: str,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("student", "teacher", "school_admin", "school_staff", "parent")),
):
    """Tekil projeyi döner. Başka kurum/sınıf/öğrenci kaynağına erişimde 404 döner."""
    return repo.get_project_or_404(project_id)


@app.post("/api/projects", response_model=SavedProjectEntry)
def save_project_endpoint(
    req: SaveProjectRequest,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("student")),
):
    """Öğrencinin kendi projesini kaydeder veya günceller."""
    return repo.save_own_project(
        project=req.project,
        prompt=req.prompt or "",
        project_id=req.id,
        badge=req.badge or "AI Tasarımım ✨",
        status=req.status,
    )


@app.delete("/api/projects/{project_id}")
def delete_project_endpoint(
    project_id: str,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("student", "school_admin", "school_staff")),
):
    """Proje sahibi öğrenci veya kendi kurum müdürü projeyi silebilir; yetkisiz kaynak 404 döner."""
    ip = request.client.host if request.client else None
    deleted = repo.delete_project_or_404(project_id, ip_address=ip)
    return {"deleted": deleted, "id": project_id}


def _normalize_inventory(raw_inv: List[str]) -> List[str]:
    inventory = list(raw_inv) if raw_inv else ["ARDUINO_UNO", "BREADBOARD", "LED_RED", "RESISTOR_220"]
    if "ARDUINO_UNO" not in inventory:
        inventory.append("ARDUINO_UNO")
    if "BREADBOARD" not in inventory:
        inventory.append("BREADBOARD")
    return inventory


@app.post("/api/generate-wiring", response_model=WiringDesignResponse)
def generate_wiring_endpoint(
    req: GenerateRequest,
    actor: User = Depends(require_role(*MAKER_ROLES)),
    db=Depends(get_db),
):
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Lütfen bir proje fikri yazın!")

    prompt_val = validate_project_prompt(req.prompt)
    if not prompt_val.is_valid:
        raise HTTPException(status_code=400, detail=prompt_val.user_message)

    inventory = _normalize_inventory(req.inventory)
    resolved_model = "default"
    try:
        from app.services.settings_service import resolve_server_model_and_key
        from app.services.quota_service import enforce_and_record_ai_quota
        resolved_model, api_key, ollama_url = resolve_server_model_and_key(db)
        enforce_and_record_ai_quota(db, actor, is_project_generation=True, is_cache_hit=False)
    except HTTPException:
        raise
    except ImportError:
        api_key = None
        ollama_url = DEFAULT_OLLAMA_URL

    try:
        return generate_wiring_only(
            prompt=req.prompt,
            inventory=inventory,
            model=resolved_model,
            ollama_url=ollama_url,
            api_key=api_key,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/api/generate-logic", response_model=LogicDesignResponse)
def generate_logic_endpoint(
    req: GenerateLogicRequest,
    actor: User = Depends(require_role(*MAKER_ROLES)),
    db=Depends(get_db),
):
    prompt_val = validate_project_prompt(req.prompt)
    if not prompt_val.is_valid:
        raise HTTPException(status_code=400, detail=prompt_val.user_message)

    resolved_model = "default"
    try:
        from app.services.settings_service import resolve_server_model_and_key
        from app.services.quota_service import enforce_and_record_ai_quota
        resolved_model, api_key, ollama_url = resolve_server_model_and_key(db)
        enforce_and_record_ai_quota(db, actor, is_project_generation=False, is_cache_hit=False)
    except HTTPException:
        raise
    except ImportError:
        api_key = None
        ollama_url = DEFAULT_OLLAMA_URL

    try:
        return generate_logic_and_code_for_wiring(
            prompt=req.prompt,
            proje_adi=req.proje_adi or "Akıllı Arduino Projem",
            netlist=req.netlist,
            model=resolved_model,
            ollama_url=ollama_url,
            api_key=api_key,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/api/generate-project", response_model=ProjeTasarimi)
def generate_project(
    req: GenerateRequest,
    actor: User = Depends(require_role(*MAKER_ROLES)),
    db=Depends(get_db),
):
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Lütfen bir proje fikri yazın!")

    prompt_val = validate_project_prompt(req.prompt)
    if not prompt_val.is_valid:
        raise HTTPException(status_code=400, detail=prompt_val.user_message)

    inventory = _normalize_inventory(req.inventory)
    resolved_model = "default"
    try:
        from app.llm.cache import get_cached_project
        from app.services.settings_service import resolve_server_model_and_key
        from app.services.quota_service import enforce_and_record_ai_quota
        resolved_model, api_key, ollama_url = resolve_server_model_and_key(db)
        cached = get_cached_project(req.prompt, inventory, resolved_model)
        enforce_and_record_ai_quota(db, actor, is_project_generation=True, is_cache_hit=bool(cached))
        if cached:
            return ProjeTasarimi(**cached)
    except HTTPException:
        raise
    except ImportError:
        api_key = None
        ollama_url = DEFAULT_OLLAMA_URL

    try:
        result = generate_full_project_one_shot(
            prompt=req.prompt,
            inventory=inventory,
            model=resolved_model,
            ollama_url=ollama_url,
            api_key=api_key,
        )
        from app.llm.cache import set_cached_project
        set_cached_project(req.prompt, inventory, resolved_model, result.model_dump(by_alias=True))
        return result
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/api/generate", response_model=ProjeTasarimi)
def generate_project_alias(
    req: GenerateRequest,
    actor: User = Depends(require_role(*MAKER_ROLES)),
    db=Depends(get_db),
):
    return generate_project(req, actor=actor, db=db)


@app.post("/api/generate-stream")
def generate_project_stream_endpoint(
    req: GenerateRequest,
    actor: User = Depends(require_role(*MAKER_ROLES)),
    db=Depends(get_db),
):
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Lütfen bir proje fikri yazın!")

    prompt_val = validate_project_prompt(req.prompt)
    if not prompt_val.is_valid:
        raise HTTPException(status_code=400, detail=prompt_val.user_message)

    inventory = _normalize_inventory(req.inventory)
    resolved_model = "default"
    try:
        from app.llm.cache import get_cached_project
        from app.services.settings_service import resolve_server_model_and_key
        from app.services.quota_service import enforce_and_record_ai_quota
        resolved_model, api_key, ollama_url = resolve_server_model_and_key(db)
        is_hit = get_cached_project(req.prompt, inventory, resolved_model) is not None
        enforce_and_record_ai_quota(db, actor, is_project_generation=True, is_cache_hit=is_hit)
    except HTTPException:
        raise
    except ImportError:
        api_key = None
        ollama_url = DEFAULT_OLLAMA_URL

    generator = generate_full_project_stream(
        prompt=req.prompt,
        inventory=inventory,
        model=resolved_model,
        ollama_url=ollama_url,
        api_key=api_key,
    )

    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/revise-stream")
def revise_project_stream_endpoint(
    req: ReviseProjectRequest,
    actor: User = Depends(require_role(*MAKER_ROLES)),
    db=Depends(get_db),
):
    if not req.revision_prompt.strip():
        raise HTTPException(status_code=400, detail="Lütfen yapılmasını istediğin değişikliği yazın!")

    prompt_val = validate_project_prompt(req.revision_prompt)
    if not prompt_val.is_valid:
        raise HTTPException(status_code=400, detail=prompt_val.user_message)

    inventory = _normalize_inventory(req.inventory)
    resolved_model = "default"
    try:
        from app.services.settings_service import resolve_server_model_and_key
        from app.services.quota_service import enforce_and_record_ai_quota
        resolved_model, api_key, ollama_url = resolve_server_model_and_key(db)
        enforce_and_record_ai_quota(db, actor, is_project_generation=False, is_cache_hit=False)
    except HTTPException:
        raise
    except ImportError:
        api_key = None
        ollama_url = DEFAULT_OLLAMA_URL

    generator = generate_revised_project_stream(
        current_project=req.current_project.model_dump(by_alias=True),
        revision_prompt=req.revision_prompt,
        inventory=inventory,
        model=resolved_model,
        ollama_url=ollama_url,
        api_key=api_key,
    )

    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/upload")
def upload_code(
    req: UploadRequest,
    _actor: User = Depends(require_role(*MAKER_ROLES)),
):
    """Arduino kodunu derler ve karta yükler (kimlik doğrulamalı)."""
    if not req.code.strip():
        raise HTTPException(status_code=400, detail="Yüklenecek Arduino kodu boş olamaz!")

    result = compile_and_upload(req.code, req.port)
    return result


@app.post("/api/fix-code")
def fix_code(
    req: FixCodeRequest,
    actor: User = Depends(require_role(*MAKER_ROLES)),
    db=Depends(get_db),
):
    """Kendi kendini iyileştirme endpoint'i (guardrail ve kota korumalı)."""
    if req.project_context and req.project_context.strip():
        ctx_val = validate_project_prompt(req.project_context)
        if not ctx_val.is_valid:
            raise HTTPException(status_code=400, detail=ctx_val.user_message)
    from prompt_filter import validate_code_fix_request
    fix_val = validate_code_fix_request(req.code, req.error, req.project_context or "")
    if not fix_val.is_valid:
        raise HTTPException(status_code=400, detail=fix_val.user_message)

    resolved_model = None
    resolved_api_key = None
    resolved_ollama_url = DEFAULT_OLLAMA_URL
    try:
        from app.services.settings_service import resolve_server_model_and_key
        from app.services.quota_service import enforce_and_record_ai_quota
        resolved_model, resolved_api_key, resolved_ollama_url = resolve_server_model_and_key(db)
        enforce_and_record_ai_quota(db, actor, is_project_generation=False, is_cache_hit=False)
    except HTTPException:
        raise
    except ImportError:
        pass

    fixed_code = fix_arduino_code(
        code=req.code,
        error=req.error,
        project_context=req.project_context or "",
        model=resolved_model,
        api_key=resolved_api_key,
        ollama_url=resolved_ollama_url,
    )
    return {"fixed_code": fixed_code}


@app.get("/api/serial-events")
def stream_serial_events(
    port: Optional[str] = "auto",
    baudrate: int = 9600,
    _actor: User = Depends(require_role(*MAKER_ROLES)),
):
    """Canlı Serial Monitor ve görselleştirici için SSE veri akışı sağlar."""
    return StreamingResponse(
        stream_serial_port_events(port=port, baudrate=baudrate),
        media_type="text/event-stream",
    )


@app.websocket("/ws/serial")
async def websocket_serial_route(
    websocket: WebSocket,
    port: Optional[str] = None,
    baudrate: int = 9600,
):
    """Kimlik ve rol doğrulamalı canlı WebSocket seri port köprüsü."""
    session_factory = get_session_local()
    with session_factory() as db:
        ws_user = authenticate_websocket(websocket, db)
        if not ws_user or ws_user.role not in MAKER_ROLES:
            await websocket.close(code=1008)
            return

    await websocket_serial_bridge(websocket, port=port, baudrate=baudrate)


@app.get("/api/arduino/libraries")
def get_libraries_endpoint(_actor: User = Depends(require_role(*MAKER_ROLES))):
    """Kurulu Arduino kütüphanelerini listeler."""
    cli = find_arduino_cli_binary()
    if not cli:
        return {"installed": [], "cli_available": False}
    try:
        res = subprocess.run([cli, "lib", "list", "--format", "json"], capture_output=True, text=True, timeout=10)
        if res.returncode == 0 and res.stdout:
            data = json.loads(res.stdout)
            return {"installed": data, "cli_available": True}
    except Exception as e:
        return {"installed": [], "error": str(e), "cli_available": True}
    return {"installed": [], "cli_available": True}


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8001"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
