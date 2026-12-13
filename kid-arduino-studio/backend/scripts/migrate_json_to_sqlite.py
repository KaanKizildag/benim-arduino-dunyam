"""
Tek seferlik JSON -> SQLite migrasyon scripti.

Mevcut saved_projects.json ve ai_logs.json dosyalarındaki sahipsiz kayıtları
"Demo Kurum" ve "Demo Öğrenci" altına taşır. Tekrar çalıştırıldığında mükerrer
kayıt oluşturmaz (idempotent).
"""

import argparse
import json
import os
import sys
import time
import uuid
from typing import Dict, Any, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AILog, Classroom, ClassStudent, Institution, Project, User
from app.db.session import get_session_local, init_db, reset_db_engine
from schemas import AILogEntry, SavedProjectEntry

DEFAULT_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO_INSTITUTION_SLUG = "demo-kurum"
DEMO_STUDENT_USERNAME = "demo_ogrenci"
DEMO_CLASS_CODE = "DEMO01"


def ensure_demo_entities(db: Session) -> tuple[Institution, Classroom, User]:
    inst = db.execute(select(Institution).where(Institution.slug == DEMO_INSTITUTION_SLUG)).scalar_one_or_none()
    if not inst:
        inst = Institution(
            id="inst_demo_kurum",
            name="Demo Kurum",
            slug=DEMO_INSTITUTION_SLUG,
            status="active",
        )
        db.add(inst)
        db.flush()

    cls = db.execute(
        select(Classroom).where(
            Classroom.institution_id == inst.id,
            Classroom.join_code == DEMO_CLASS_CODE,
        )
    ).scalar_one_or_none()
    if not cls:
        cls = Classroom(
            id="class_demo_01",
            institution_id=inst.id,
            name="Demo Sınıf",
            grade_level="5",
            join_code=DEMO_CLASS_CODE,
            is_active=True,
        )
        db.add(cls)
        db.flush()

    student = db.execute(
        select(User).where(
            User.institution_id == inst.id,
            User.username == DEMO_STUDENT_USERNAME,
        )
    ).scalar_one_or_none()
    if not student:
        student = User(
            id="user_demo_student",
            institution_id=inst.id,
            role="student",
            username=DEMO_STUDENT_USERNAME,
            email=None,
            display_name="Demo Öğrenci",
            avatar="🧑‍🚀",
            is_active=True,
        )
        db.add(student)
        db.flush()

    enrollment = db.execute(
        select(ClassStudent).where(
            ClassStudent.class_id == cls.id,
            ClassStudent.student_id == student.id,
        )
    ).scalar_one_or_none()
    if not enrollment:
        db.add(
            ClassStudent(
                institution_id=inst.id,
                class_id=cls.id,
                student_id=student.id,
            )
        )
        db.flush()

    return inst, cls, student


def migrate_json_files(
    projects_file: Optional[str] = None,
    ai_logs_file: Optional[str] = None,
    database_url: Optional[str] = None,
) -> Dict[str, int]:
    if database_url:
        reset_db_engine(database_url)
    init_db()

    p_path = projects_file or os.path.join(DEFAULT_BACKEND_DIR, "saved_projects.json")
    l_path = ai_logs_file or os.path.join(DEFAULT_BACKEND_DIR, "ai_logs.json")

    migrated_projects = 0
    skipped_projects = 0
    migrated_logs = 0
    skipped_logs = 0

    session_factory = get_session_local()
    with session_factory() as db:
        inst, cls, student = ensure_demo_entities(db)

        if os.path.isfile(p_path):
            try:
                with open(p_path, "r", encoding="utf-8") as f:
                    raw_projects = json.load(f)
                if isinstance(raw_projects, list):
                    for item in raw_projects:
                        try:
                            entry = SavedProjectEntry(**item)
                            if entry.is_preset:
                                skipped_projects += 1
                                continue
                            existing = db.get(Project, entry.id)
                            if existing:
                                skipped_projects += 1
                                continue
                            db.add(
                                Project(
                                    id=entry.id,
                                    institution_id=inst.id,
                                    owner_student_id=student.id,
                                    class_id=cls.id,
                                    title=entry.project.proje_adi or "Demo Proje",
                                    prompt=entry.prompt or entry.project.proje_adi,
                                    badge=entry.badge or "AI Tasarımım ✨",
                                    difficulty=entry.difficulty or "Özel Kurgu",
                                    status="draft",
                                    project_json=json.dumps(
                                        entry.project.model_dump(by_alias=True), ensure_ascii=False
                                    ),
                                    created_at_label=entry.created_at or time.strftime("%d.%m.%Y %H:%M"),
                                )
                            )
                            migrated_projects += 1
                        except Exception:
                            skipped_projects += 1
            except Exception as exc:
                print(f"[Migrasyon] saved_projects.json okunamadı: {exc}")

        if os.path.isfile(l_path):
            try:
                with open(l_path, "r", encoding="utf-8") as f:
                    raw_logs = json.load(f)
                if isinstance(raw_logs, list):
                    for item in raw_logs:
                        try:
                            entry = AILogEntry(**item)
                            lid = entry.id or f"log_{uuid.uuid4().hex[:12]}"
                            existing_log = db.get(AILog, lid)
                            if existing_log:
                                skipped_logs += 1
                                continue
                            db.add(
                                AILog(
                                    id=lid,
                                    institution_id=inst.id,
                                    user_id=student.id,
                                    timestamp=entry.timestamp,
                                    stage=entry.stage,
                                    model=entry.model,
                                    provider=entry.provider,
                                    duration_ms=entry.duration_ms,
                                    status=entry.status,
                                    user_goal=entry.user_goal,
                                    system_prompt=entry.system_prompt,
                                    user_prompt=entry.user_prompt,
                                    raw_response=entry.raw_response,
                                    processed_output_json=(
                                        json.dumps(entry.processed_output, ensure_ascii=False)
                                        if entry.processed_output is not None
                                        else None
                                    ),
                                    notes_json=json.dumps(entry.notes or [], ensure_ascii=False),
                                    prompt_tokens=entry.prompt_tokens,
                                    completion_tokens=entry.completion_tokens,
                                    total_tokens=entry.total_tokens,
                                )
                            )
                            migrated_logs += 1
                        except Exception:
                            skipped_logs += 1
            except Exception as exc:
                print(f"[Migrasyon] ai_logs.json okunamadı: {exc}")

        db.commit()

    return {
        "migrated_projects": migrated_projects,
        "skipped_projects": skipped_projects,
        "migrated_logs": migrated_logs,
        "skipped_logs": skipped_logs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate saved_projects.json and ai_logs.json into SQLite.")
    parser.add_argument("--projects-file", default=None, help="Path to saved_projects.json")
    parser.add_argument("--ai-logs-file", default=None, help="Path to ai_logs.json")
    parser.add_argument("--database-url", default=None, help="Override DATABASE_URL")
    args = parser.parse_args()

    summary = migrate_json_files(
        projects_file=args.projects_file,
        ai_logs_file=args.ai_logs_file,
        database_url=args.database_url,
    )
    print(f"[Migrasyon Tamamlandı] {json.dumps(summary, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
