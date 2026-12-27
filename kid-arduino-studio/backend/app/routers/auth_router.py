"""
Authentication endpoints for adults (username/email + password) and students (class code + avatar/name + PIN).
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.deps import get_current_session_and_user
from app.auth.security import clear_auth_cookies, set_auth_cookies
from app.db.models import User, UserSession
from app.db.session import get_db
from app.services.auth_service import (
    authenticate_adult,
    authenticate_individual_student,
    authenticate_student_pin,
    build_user_profile_dict,
    get_class_roster_by_join_code,
    register_individual_parent,
    register_individual_student,
    revoke_session,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class AdultLoginRequest(BaseModel):
    identifier: str = Field(..., description="Kullanıcı adı veya e-posta adresi")
    password: str = Field(..., description="Parola")


class StudentLoginRequest(BaseModel):
    join_code: str = Field(..., description="Sınıf giriş kodu")
    student_id: Optional[str] = Field(default=None, description="Seçilen öğrenci ID")
    display_name: Optional[str] = Field(default=None, description="Öğrenci adı (opsiyonel alternatif)")
    pin: str = Field(..., description="4-6 haneli öğrenci PIN kodu")


class IndividualStudentLoginRequest(BaseModel):
    username: str = Field(..., description="Bireysel öğrenci kullanıcı adı")
    pin: str = Field(..., description="4-6 haneli öğrenci PIN kodu")


class RegisterIndividualParentRequest(BaseModel):
    display_name: str = Field(..., description="Veli ad soyad")
    email: str = Field(..., description="E-posta adresi")
    password: str = Field(..., description="En az 8 karakter parola")
    username: Optional[str] = Field(default=None, description="Opsiyonel kullanıcı adı")
    avatar: str = Field(default="👪", description="Veli avatarı")


class RegisterIndividualStudentRequest(BaseModel):
    display_name: str = Field(..., description="Öğrenci görünen adı")
    username: str = Field(..., description="Benzersiz mucit kullanıcı adı")
    pin: str = Field(..., description="4-6 haneli sayısal PIN")
    avatar: str = Field(default="🧑‍🚀", description="Öğrenci avatarı")


def _client_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


@router.post("/login")
def adult_login_endpoint(
    req: AdultLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    user, jwt_token, csrf_token = authenticate_adult(
        db=db,
        identifier=req.identifier,
        password=req.password,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    set_auth_cookies(response, jwt_token, csrf_token)
    return {
        "authenticated": True,
        "csrf_token": csrf_token,
        "user": build_user_profile_dict(db, user),
    }


@router.get("/class-roster")
def class_roster_endpoint(
    request: Request,
    join_code: str = Query(..., description="Öğretmenin paylaştığı sınıf kodu"),
    db: Session = Depends(get_db),
):
    return get_class_roster_by_join_code(
        db=db,
        join_code=join_code,
        ip_address=_client_ip(request),
    )


@router.post("/student-login")
def student_login_endpoint(
    req: StudentLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    student, jwt_token, csrf_token = authenticate_student_pin(
        db=db,
        join_code=req.join_code,
        pin=req.pin,
        student_id=req.student_id,
        display_name=req.display_name,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    set_auth_cookies(response, jwt_token, csrf_token)
    return {
        "authenticated": True,
        "csrf_token": csrf_token,
        "user": build_user_profile_dict(db, student),
    }


@router.post("/student-individual-login")
def student_individual_login_endpoint(
    req: IndividualStudentLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    student, jwt_token, csrf_token = authenticate_individual_student(
        db=db,
        username=req.username,
        pin=req.pin,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    set_auth_cookies(response, jwt_token, csrf_token)
    return {
        "authenticated": True,
        "csrf_token": csrf_token,
        "user": build_user_profile_dict(db, student),
    }


@router.post("/register-parent")
def register_individual_parent_endpoint(
    req: RegisterIndividualParentRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    parent, jwt_token, csrf_token = register_individual_parent(
        db=db,
        display_name=req.display_name,
        email=req.email,
        password=req.password,
        username=req.username,
        avatar=req.avatar,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    set_auth_cookies(response, jwt_token, csrf_token)
    return {
        "authenticated": True,
        "csrf_token": csrf_token,
        "user": build_user_profile_dict(db, parent),
    }


@router.post("/register-student")
def register_individual_student_endpoint(
    req: RegisterIndividualStudentRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    student, jwt_token, csrf_token = register_individual_student(
        db=db,
        display_name=req.display_name,
        username=req.username,
        pin=req.pin,
        avatar=req.avatar,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    set_auth_cookies(response, jwt_token, csrf_token)
    return {
        "authenticated": True,
        "csrf_token": csrf_token,
        "user": build_user_profile_dict(db, student),
    }


@router.post("/logout")
def logout_endpoint(
    request: Request,
    response: Response,
    pair: tuple[User, UserSession] = Depends(get_current_session_and_user),
    db: Session = Depends(get_db),
):
    user, sess = pair
    revoke_session(db, sess.id, actor=user, ip_address=_client_ip(request))
    clear_auth_cookies(response)
    return {"logged_out": True}


@router.get("/me")
def current_user_endpoint(
    pair: tuple[User, UserSession] = Depends(get_current_session_and_user),
    db: Session = Depends(get_db),
):
    user, sess = pair
    profile = build_user_profile_dict(db, user)
    # Kota ve rıza özetleri varsa ekle
    try:
        from app.services.quota_service import get_quota_status_for_user
        profile["quota"] = get_quota_status_for_user(db, user)
    except Exception:
        pass
    return {
        "authenticated": True,
        "csrf_token": sess.csrf_token,
        "user": profile,
    }
