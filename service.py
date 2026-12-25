from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from auth import create_access_token, hash_password, verify_access_token, verify_password
from database import get_db
from models import Admin


def register_admin(
    username: str,
    nama_lengkap: str,
    password: str,
    role: str,
    db: Session,
) -> Admin:
    existing_admin = db.query(Admin).filter(Admin.username == username).first()
    if existing_admin:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username sudah digunakan.",
        )

    admin = Admin(
        username=username,
        nama_lengkap=nama_lengkap,
        role=role,
        hashed_password=hash_password(password),
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


def login_admin(username: str, password: str, db: Session) -> tuple[Admin, str]:
    admin = db.query(Admin).filter(Admin.username == username).first()
    if not admin or not admin.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username atau password salah.",
        )

    if not verify_password(password, admin.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username atau password salah.",
        )

    token = create_access_token({
        "sub": str(admin.id),
        "username": admin.username,
        "role": admin.role,
    })
    return admin, token


def get_optional_admin(
    request: Request,
    db: Session = Depends(get_db),
) -> Admin | None:
    token = request.cookies.get("access_token")
    if not token:
        return None

    admin_id = verify_access_token(token)
    if not admin_id or not str(admin_id).isdigit():
        return None

    admin_id = int(admin_id)

    return db.query(Admin).filter(
        Admin.id == int(admin_id),
        Admin.is_active == True,
    ).first()


def get_current_admin(
    request: Request,
    db: Session = Depends(get_db),
) -> Admin:
    admin = get_optional_admin(request, db)
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Silakan login terlebih dahulu.",
        )
    return admin


def require_admin(
    request: Request,
    db: Session = Depends(get_db),
) -> Admin:
    admin = get_current_admin(request, db)
    if admin.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Hanya admin yang dapat mengubah data.",
        )
    return admin


def require_roles(*allowed_roles: str):
    def role_dependency(
        admin: Admin = Depends(get_current_admin),
    ) -> Admin:
        if admin.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Peran Anda tidak memiliki akses untuk tindakan ini.",
            )
        return admin

    return role_dependency
