import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List
import jwt
import bcrypt
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload
from config.env.env import env
from common.utils.email_service import EmailService
from domains.users.user_model import UserModel
from domains.employee.employee_model import EmployeeModel, EmployeeDetailModel
from domains.student.student_model import StudentModel
from domains.parent.parent_model import UserParentModel, ParentModel
from domains.internshipSupervisor.internship_supervisor_model import InternshipSupervisorModel
from domains.auth.refresh_token_model import RefreshTokenModel
from domains.auth.password_reset_model import PasswordResetTokenModel
from domains.auth.dto.auth_dto import (
    AuthResponseData,
    AuthUserDTO,
    RoleDTO,
    ProfileDetailDTO,
    ProfileResponseDTO,
    ProfileUpdateRequest,
)

def verify_password(plain_password: str, hashed_or_plain: str) -> bool:
    if not hashed_or_plain:
        return False
    if hashed_or_plain.startswith("$2"):
        try:
            return bcrypt.checkpw(
                plain_password.encode("utf-8"),
                hashed_or_plain.encode("utf-8"),
            )
        except Exception:
            return False
    # Fallback to direct plaintext comparison
    return plain_password == hashed_or_plain


def hash_password(password: str) -> str:
    return bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt(),
    ).decode("utf-8")


def create_access_token(
    user: UserModel,
    user_type: str,
    identifier: str,
    active_role: Optional[str] = None
) -> tuple[str, int]:
    expire_delta = timedelta(minutes=env.accessTokenExpireMinutes)
    now = datetime.now(timezone.utc)
    expire = now + expire_delta
    payload = {
        "sub": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "user_type": user_type,
        "identifier": identifier,
        "roles": [r.name for r in user.roles],
        "active_role": active_role,
        "type": "access",
        "iat": now,
        "exp": expire,
    }
    token = jwt.encode(payload, env.jwtSecret, algorithm=env.jwtAlgorithm)
    expires_in = int(expire_delta.total_seconds())
    return token, expires_in


def create_pkl_access_token(
    supervisor: InternshipSupervisorModel,
) -> tuple[str, int]:
    expire_delta = timedelta(minutes=env.accessTokenExpireMinutes)
    now = datetime.now(timezone.utc)
    expire = now + expire_delta
    display_name = (
        supervisor.pembimbing_iduka
        or supervisor.nama_pembimbing_1
        or supervisor.nama_iduka
    )
    payload = {
        "sub": supervisor.id,
        "supervisor_id": supervisor.id,
        "username": supervisor.username,
        "full_name": display_name,
        "user_type": "pkl",
        "identifier": supervisor.nama_iduka,
        "roles": ["pembimbing_iduka"],
        "active_role": "pembimbing_iduka",
        "type": "access",
        "iat": now,
        "exp": expire,
    }
    token = jwt.encode(payload, env.jwtSecret, algorithm=env.jwtAlgorithm)
    expires_in = int(expire_delta.total_seconds())
    return token, expires_in


def create_parent_access_token(
    parent_user: UserParentModel,
    parent: ParentModel,
) -> tuple[str, int]:
    expire_delta = timedelta(minutes=env.accessTokenExpireMinutes)
    now = datetime.now(timezone.utc)
    expire = now + expire_delta
    payload = {
        "sub": parent_user.id,
        "parent_id": parent.id,
        "username": parent_user.username,
        "full_name": parent.name,
        "user_type": "parent",
        "identifier": parent_user.username,
        "roles": ["orang_tua"],
        "active_role": "orang_tua",
        "type": "access",
        "iat": now,
        "exp": expire,
    }
    token = jwt.encode(payload, env.jwtSecret, algorithm=env.jwtAlgorithm)
    expires_in = int(expire_delta.total_seconds())
    return token, expires_in


def create_pkl_access_token(
    supervisor: InternshipSupervisorModel,
) -> tuple[str, int]:
    expire_delta = timedelta(minutes=env.accessTokenExpireMinutes)
    now = datetime.now(timezone.utc)
    expire = now + expire_delta
    display_name = (
        supervisor.pembimbing_iduka
        or supervisor.nama_pembimbing_1
        or supervisor.nama_iduka
    )
    payload = {
        "sub": supervisor.id,
        "supervisor_id": supervisor.id,
        "username": supervisor.username,
        "full_name": display_name,
        "user_type": "pkl",
        "identifier": supervisor.nama_iduka,
        "roles": ["pembimbing_iduka"],
        "active_role": "pembimbing_iduka",
        "type": "access",
        "iat": now,
        "exp": expire,
    }
    token = jwt.encode(payload, env.jwtSecret, algorithm=env.jwtAlgorithm)
    expires_in = int(expire_delta.total_seconds())
    return token, expires_in


def create_refresh_token(user_id: str) -> tuple[str, datetime]:
    expire_delta = timedelta(days=env.refreshTokenExpireDays)
    now = datetime.now(timezone.utc)
    expire = now + expire_delta
    payload = {
        "sub": user_id,
        "type": "refresh",
        "iat": now,
        "exp": expire,
    }
    token = jwt.encode(payload, env.jwtSecret, algorithm=env.jwtAlgorithm)
    return token, expire.replace(tzinfo=None)


class AuthService:
    def revoke_expired_tokens(self, db: Session):
        now = datetime.utcnow()
        db.query(RefreshTokenModel).filter(
            RefreshTokenModel.expires_at < now,
            RefreshTokenModel.is_revoked == False
        ).update({"is_revoked": True})
        db.commit()

    def login_employee(self, db: Session, niy: str, password: str) -> AuthResponseData:
        self.revoke_expired_tokens(db)
        emp = (
            db.query(EmployeeModel)
            .options(joinedload(EmployeeModel.user).joinedload(UserModel.roles))
            .filter(
                EmployeeModel.niy == niy.strip(),
                EmployeeModel.deleted_at.is_(None),
                EmployeeModel.status == True,
            )
            .first()
        )

        if not emp or not emp.user:
            raise ValueError("NIY atau password salah")

        if not emp.user.status:
            raise ValueError("Akun pegawai dinonaktifkan")

        if not verify_password(password, emp.user.password):
            raise ValueError("NIY atau password salah")

        access_token, expires_in = create_access_token(
            user=emp.user,
            user_type="employee",
            identifier=emp.niy,
        )
        refresh_token_str, refresh_expires_at = create_refresh_token(emp.user.id)

        # Save refresh token in database
        rf_record = RefreshTokenModel(
            user_id=emp.user.id,
            token=refresh_token_str,
            expires_at=refresh_expires_at,
            is_revoked=False,
        )
        db.add(rf_record)
        db.commit()

        return AuthResponseData(
            access_token=access_token,
            refresh_token=refresh_token_str,
            token_type="Bearer",
            expires_in=expires_in,
            user=AuthUserDTO(
                id=emp.user.id,
                full_name=emp.user.full_name or f"{emp.first_name} {emp.last_name or ''}".strip(),
                username=emp.user.username,
                user_type="employee",
                identifier=emp.niy,
                roles=[RoleDTO(id=r.id, name=r.name) for r in emp.user.roles],
                profile_url=emp.profile_url,
            ),
        )

    def login_student(self, db: Session, nis: str, password: str) -> AuthResponseData:
        self.revoke_expired_tokens(db)
        student = (
            db.query(StudentModel)
            .options(joinedload(StudentModel.user).joinedload(UserModel.roles))
            .filter(
                StudentModel.nis == nis.strip(),
                StudentModel.deleted_at.is_(None),
                StudentModel.status == True,
            )
            .first()
        )

        if not student or not student.user:
            raise ValueError("NIS atau password salah")

        if not student.user.status:
            raise ValueError("Akun siswa dinonaktifkan")

        if not verify_password(password, student.user.password):
            raise ValueError("NIS atau password salah")

        access_token, expires_in = create_access_token(
            user=student.user,
            user_type="student",
            identifier=student.nis,
        )
        refresh_token_str, refresh_expires_at = create_refresh_token(student.user.id)

        # Save refresh token in database
        rf_record = RefreshTokenModel(
            user_id=student.user.id,
            token=refresh_token_str,
            expires_at=refresh_expires_at,
            is_revoked=False,
        )
        db.add(rf_record)
        db.commit()

        return AuthResponseData(
            access_token=access_token,
            refresh_token=refresh_token_str,
            token_type="Bearer",
            expires_in=expires_in,
            user=AuthUserDTO(
                id=student.user.id,
                full_name=student.user.full_name or f"{student.first_name} {student.last_name or ''}".strip(),
                username=student.user.username,
                user_type="student",
                identifier=student.nis,
                roles=[RoleDTO(id=r.id, name=r.name) for r in student.user.roles],
                profile_url=student.profile_url,
            ),
        )

    def login_parent(self, db: Session, username: str, password: str) -> AuthResponseData:
        self.revoke_expired_tokens(db)
        parent_user = (
            db.query(UserParentModel)
            .options(joinedload(UserParentModel.profile))
            .filter(UserParentModel.username == username.strip())
            .first()
        )
        if not parent_user or not parent_user.profile:
            raise ValueError("Username atau password salah")

        if not verify_password(password, parent_user.password):
            raise ValueError("Username atau password salah")

        parent = parent_user.profile
        access_token, expires_in = create_parent_access_token(parent_user, parent)
        refresh_token_str, _ = create_refresh_token(parent_user.id)

        return AuthResponseData(
            access_token=access_token,
            refresh_token=refresh_token_str,
            token_type="Bearer",
            expires_in=expires_in,
            user=AuthUserDTO(
                id=parent_user.id,
                full_name=parent.name,
                username=parent_user.username,
                user_type="parent",
                identifier=parent_user.username,
                roles=[RoleDTO(id="orang_tua", name="orang_tua")],
                profile_url=None,
                active_role="orang_tua",
            ),
        )

    def login_pkl(self, db: Session, username: str, password: str) -> AuthResponseData:
        self.revoke_expired_tokens(db)
        u_clean = username.strip()
        supervisor = (
            db.query(InternshipSupervisorModel)
            .filter(
                InternshipSupervisorModel.deleted_at.is_(None),
                or_(
                    InternshipSupervisorModel.username == u_clean,
                    InternshipSupervisorModel.email == u_clean,
                ),
            )
            .first()
        )
        if not supervisor:
            raise ValueError("Username/email atau kata sandi salah")

        if not supervisor.status:
            raise ValueError("Akun pembimbing PKL / IDUKA sedang nonaktif")

        if not verify_password(password, supervisor.password):
            raise ValueError("Username/email atau kata sandi salah")

        display_name = (
            supervisor.pembimbing_iduka
            or supervisor.nama_pembimbing_1
            or supervisor.nama_iduka
        )
        access_token, expires_in = create_pkl_access_token(supervisor)
        refresh_token_str, _ = create_refresh_token(supervisor.id)

        return AuthResponseData(
            access_token=access_token,
            refresh_token=refresh_token_str,
            token_type="Bearer",
            expires_in=expires_in,
            user=AuthUserDTO(
                id=supervisor.id,
                full_name=display_name,
                username=supervisor.username,
                user_type="pkl",
                identifier=supervisor.nama_iduka,
                roles=[RoleDTO(id="pembimbing_iduka", name="pembimbing_iduka")],
                profile_url=None,
                active_role="pembimbing_iduka",
            ),
        )

    def refresh_access_token(self, db: Session, token: str) -> AuthResponseData:
        if not token:
            raise ValueError("Refresh token tidak disediakan")

        record = (
            db.query(RefreshTokenModel)
            .filter(RefreshTokenModel.token == token)
            .first()
        )

        if not record:
            raise ValueError("Refresh token tidak valid atau tidak ditemukan")

        if record.is_revoked:
            raise ValueError("Refresh token telah dicabut (revoked)")

        if record.expires_at < datetime.utcnow():
            record.is_revoked = True
            db.commit()
            raise ValueError("Refresh token telah kedaluwarsa dan otomatis dicabut")

        try:
            payload = jwt.decode(token, env.jwtSecret, algorithms=[env.jwtAlgorithm])
            if payload.get("type") != "refresh":
                raise ValueError("Format token bukan refresh token")
        except jwt.ExpiredSignatureError:
            record.is_revoked = True
            db.commit()
            raise ValueError("Refresh token telah kedaluwarsa")
        except Exception:
            raise ValueError("Tanda tangan refresh token tidak valid")

        user = (
            db.query(UserModel)
            .options(
                joinedload(UserModel.roles),
                joinedload(UserModel.employee_profile),
                joinedload(UserModel.student_profile),
            )
            .filter(UserModel.id == record.user_id, UserModel.status == True)
            .first()
        )

        if not user:
            parent_user = (
                db.query(UserParentModel)
                .options(joinedload(UserParentModel.profile))
                .filter(UserParentModel.id == record.user_id)
                .first()
            )
            if parent_user and parent_user.profile:
                parent = parent_user.profile
                new_access_token, expires_in = create_parent_access_token(parent_user, parent)
                return AuthResponseData(
                    access_token=new_access_token,
                    refresh_token=token,
                    token_type="Bearer",
                    expires_in=expires_in,
                    user=AuthUserDTO(
                        id=parent_user.id,
                        full_name=parent.name,
                        username=parent_user.username,
                        user_type="parent",
                        identifier=parent_user.username,
                        roles=[RoleDTO(id="orang_tua", name="orang_tua")],
                        profile_url=None,
                        active_role="orang_tua",
                    ),
                )
            raise ValueError("Pengguna tidak ditemukan atau berstatus tidak aktif")

        user_type = "employee" if user.employee_profile else ("student" if user.student_profile else "user")
        identifier = (
            user.employee_profile.niy
            if user.employee_profile
            else (user.student_profile.nis if user.student_profile else user.username)
        )
        profile_url = (
            user.employee_profile.profile_url
            if user.employee_profile
            else (user.student_profile.profile_url if user.student_profile else None)
        )

        new_access_token, expires_in = create_access_token(
            user=user,
            user_type=user_type,
            identifier=identifier,
        )

        return AuthResponseData(
            access_token=new_access_token,
            refresh_token=token,
            token_type="Bearer",
            expires_in=expires_in,
            user=AuthUserDTO(
                id=user.id,
                full_name=user.full_name,
                username=user.username,
                user_type=user_type,
                identifier=identifier,
                roles=[RoleDTO(id=r.id, name=r.name) for r in user.roles],
                profile_url=profile_url,
            ),
        )

    def revoke_token(self, db: Session, token: str) -> bool:
        if not token:
            return False
        record = (
            db.query(RefreshTokenModel)
            .filter(RefreshTokenModel.token == token)
            .first()
        )
        if record:
            record.is_revoked = True
            db.commit()
            return True
        return False

    def get_me(self, db: Session, user_id: str, active_role: Optional[str] = None) -> AuthUserDTO:
        user = (
            db.query(UserModel)
            .options(
                joinedload(UserModel.roles),
                joinedload(UserModel.employee_profile),
                joinedload(UserModel.student_profile),
            )
            .filter(UserModel.id == user_id, UserModel.status == True)
            .first()
        )

        if not user:
            supervisor = (
                db.query(InternshipSupervisorModel)
                .filter(
                    InternshipSupervisorModel.id == user_id,
                    InternshipSupervisorModel.deleted_at.is_(None),
                )
                .first()
            )
            if supervisor:
                display_name = (
                    supervisor.pembimbing_iduka
                    or supervisor.nama_pembimbing_1
                    or supervisor.nama_iduka
                )
                return AuthUserDTO(
                    id=supervisor.id,
                    full_name=display_name,
                    username=supervisor.username,
                    user_type="pkl",
                    identifier=supervisor.nama_iduka,
                    roles=[RoleDTO(id="pembimbing_iduka", name="pembimbing_iduka")],
                    profile_url=None,
                    active_role="pembimbing_iduka",
                )
            parent_user = (
                db.query(UserParentModel)
                .options(joinedload(UserParentModel.profile))
                .filter(UserParentModel.id == user_id)
                .first()
            )
            if parent_user and parent_user.profile:
                parent = parent_user.profile
                return AuthUserDTO(
                    id=parent_user.id,
                    full_name=parent.name,
                    username=parent_user.username,
                    user_type="parent",
                    identifier=parent_user.username,
                    roles=[RoleDTO(id="orang_tua", name="orang_tua")],
                    profile_url=None,
                    active_role="orang_tua",
                )
            raise ValueError("Pengguna tidak ditemukan")

        user_type = "employee" if user.employee_profile else ("student" if user.student_profile else "user")
        identifier = (
            user.employee_profile.niy
            if user.employee_profile
            else (user.student_profile.nis if user.student_profile else user.username)
        )
        profile_url = (
            user.employee_profile.profile_url
            if user.employee_profile
            else (user.student_profile.profile_url if user.student_profile else None)
        )

        return AuthUserDTO(
            id=user.id,
            full_name=user.full_name,
            username=user.username,
            user_type=user_type,
            identifier=identifier,
            roles=[RoleDTO(id=r.id, name=r.name) for r in user.roles],
            profile_url=profile_url,
            active_role=active_role,
        )

    def get_profile(self, db: Session, user_id: str) -> ProfileResponseDTO:
        user = (
            db.query(UserModel)
            .options(
                joinedload(UserModel.roles),
                joinedload(UserModel.employee_profile).joinedload(EmployeeModel.detail),
                joinedload(UserModel.student_profile),
            )
            .filter(UserModel.id == user_id, UserModel.status == True)
            .first()
        )

        if not user:
            supervisor = (
                db.query(InternshipSupervisorModel)
                .filter(
                    InternshipSupervisorModel.id == user_id,
                    InternshipSupervisorModel.deleted_at.is_(None),
                )
                .first()
            )
            if supervisor:
                display_name = (
                    supervisor.pembimbing_iduka
                    or supervisor.nama_pembimbing_1
                    or supervisor.nama_iduka
                )
                return AuthUserDTO(
                    id=supervisor.id,
                    full_name=display_name,
                    username=supervisor.username,
                    user_type="pkl",
                    identifier=supervisor.nama_iduka,
                    roles=[RoleDTO(id="pembimbing_iduka", name="pembimbing_iduka")],
                    profile_url=None,
                    active_role="pembimbing_iduka",
                )
            parent_user = (
                db.query(UserParentModel)
                .options(joinedload(UserParentModel.profile))
                .filter(UserParentModel.id == user_id)
                .first()
            )
            if parent_user and parent_user.profile:
                parent = parent_user.profile
                return AuthUserDTO(
                    id=parent_user.id,
                    full_name=parent.name,
                    username=parent_user.username,
                    user_type="parent",
                    identifier=parent_user.username,
                    roles=[RoleDTO(id="orang_tua", name="orang_tua")],
                    profile_url=None,
                    active_role="orang_tua",
                )
            raise ValueError("Pengguna tidak ditemukan")

        user_type = "employee" if user.employee_profile else ("student" if user.student_profile else "user")
        roles = [RoleDTO(id=r.id, name=r.name) for r in user.roles]

        if user.employee_profile:
            emp = user.employee_profile
            detail_dto = None
            if emp.detail:
                detail_dto = ProfileDetailDTO(
                    gender=emp.detail.gender,
                    birth_place=emp.detail.birth_place,
                    birth_date=str(emp.detail.birth_date) if emp.detail.birth_date else None,
                    address=emp.detail.address,
                    RT=emp.detail.RT,
                    RW=emp.detail.RW,
                    zip_code=emp.detail.zip_code,
                    phone_number=emp.detail.phone_number,
                    description=emp.detail.description,
                )
            return ProfileResponseDTO(
                user_id=user.id,
                username=user.username,
                full_name=user.full_name,
                first_name=emp.first_name,
                last_name=emp.last_name,
                user_type="employee",
                identifier=emp.niy,
                email=emp.email,
                profile_url=emp.profile_url,
                status=emp.status,
                roles=roles,
                detail=detail_dto,
            )
        elif user.student_profile:
            std = user.student_profile
            detail_dto = ProfileDetailDTO(
                gender=std.gender,
                birth_place=std.birth_place,
                birth_date=str(std.birth_date) if std.birth_date else None,
                address=std.address,
                RT=std.rt,
                RW=std.rw,
                zip_code=std.zip_code,
                phone_number=std.phone_number,
                description=None,
            )
            return ProfileResponseDTO(
                user_id=user.id,
                username=user.username,
                full_name=user.full_name,
                first_name=std.first_name,
                last_name=std.last_name,
                user_type="student",
                identifier=std.nis,
                nisn=std.nisn,
                nik=std.nik,
                email=std.email,
                profile_url=std.profile_url,
                status=std.status,
                roles=roles,
                detail=detail_dto,
            )
        else:
            return ProfileResponseDTO(
                user_id=user.id,
                username=user.username,
                full_name=user.full_name,
                first_name=user.full_name,
                last_name=None,
                user_type="user",
                identifier=user.username,
                email=None,
                profile_url=None,
                status=user.status,
                roles=roles,
                detail=None,
            )

    def update_profile(self, db: Session, user_id: str, data: ProfileUpdateRequest) -> ProfileResponseDTO:
        user = (
            db.query(UserModel)
            .options(
                joinedload(UserModel.roles),
                joinedload(UserModel.employee_profile).joinedload(EmployeeModel.detail),
                joinedload(UserModel.student_profile),
            )
            .filter(UserModel.id == user_id, UserModel.status == True)
            .first()
        )

        if not user:
            supervisor = (
                db.query(InternshipSupervisorModel)
                .filter(
                    InternshipSupervisorModel.id == user_id,
                    InternshipSupervisorModel.deleted_at.is_(None),
                )
                .first()
            )
            if supervisor:
                display_name = (
                    supervisor.pembimbing_iduka
                    or supervisor.nama_pembimbing_1
                    or supervisor.nama_iduka
                )
                return AuthUserDTO(
                    id=supervisor.id,
                    full_name=display_name,
                    username=supervisor.username,
                    user_type="pkl",
                    identifier=supervisor.nama_iduka,
                    roles=[RoleDTO(id="pembimbing_iduka", name="pembimbing_iduka")],
                    profile_url=None,
                    active_role="pembimbing_iduka",
                )
            parent_user = (
                db.query(UserParentModel)
                .options(joinedload(UserParentModel.profile))
                .filter(UserParentModel.id == user_id)
                .first()
            )
            if parent_user and parent_user.profile:
                parent = parent_user.profile
                return AuthUserDTO(
                    id=parent_user.id,
                    full_name=parent.name,
                    username=parent_user.username,
                    user_type="parent",
                    identifier=parent_user.username,
                    roles=[RoleDTO(id="orang_tua", name="orang_tua")],
                    profile_url=None,
                    active_role="orang_tua",
                )
            raise ValueError("Pengguna tidak ditemukan")

        # 1. Update Password jika diisi
        if data.password and data.password.strip():
            pwd = data.password.strip()
            if len(pwd) < 6:
                raise ValueError("Password baru minimal 6 karakter")
            user.password = hash_password(pwd)

        # Helper parse tanggal lahir
        parsed_birth_date = None
        if data.birth_date and data.birth_date.strip():
            from datetime import date
            try:
                parsed_birth_date = date.fromisoformat(data.birth_date.strip())
            except ValueError:
                pass

        # 2. Update Employee Profile
        if user.employee_profile:
            emp = user.employee_profile
            if data.email is not None and data.email.strip():
                new_email = data.email.strip()
                existing_email = db.query(EmployeeModel).filter(
                    EmployeeModel.email == new_email,
                    EmployeeModel.id != emp.id,
                    EmployeeModel.deleted_at == None,
                ).first()
                if existing_email:
                    raise ValueError(f"Email '{new_email}' sudah digunakan oleh pengguna lain")
                emp.email = new_email

            if data.profile_url is not None:
                emp.profile_url = data.profile_url if data.profile_url.strip() else None

            if not emp.detail:
                emp.detail = EmployeeDetailModel(employee_id=emp.id)
                db.add(emp.detail)

            if data.gender is not None:
                emp.detail.gender = data.gender if data.gender in ["L", "P"] else None
            if data.birth_place is not None:
                emp.detail.birth_place = data.birth_place.strip() if data.birth_place.strip() else None
            if data.birth_date is not None:
                emp.detail.birth_date = parsed_birth_date
            if data.address is not None:
                emp.detail.address = data.address.strip() if data.address.strip() else None
            if data.RT is not None:
                emp.detail.RT = data.RT.strip() if data.RT.strip() else None
            if data.RW is not None:
                emp.detail.RW = data.RW.strip() if data.RW.strip() else None
            if data.zip_code is not None:
                emp.detail.zip_code = data.zip_code.strip() if data.zip_code.strip() else None
            if data.phone_number is not None:
                emp.detail.phone_number = data.phone_number.strip() if data.phone_number.strip() else None
            if data.description is not None:
                emp.detail.description = data.description.strip() if data.description.strip() else None

        # 3. Update Student Profile
        elif user.student_profile:
            std = user.student_profile
            if data.nik is not None:
                std.nik = data.nik.strip() if data.nik.strip() else None

            if data.first_name is not None and data.first_name.strip():
                std.first_name = data.first_name.strip()
            if data.last_name is not None:
                std.last_name = data.last_name.strip()

            if data.first_name or data.last_name:
                user.full_name = f"{std.first_name} {std.last_name or ''}".strip()

            if data.email is not None and data.email.strip():
                new_email = data.email.strip()
                existing_email = db.query(StudentModel).filter(
                    StudentModel.email == new_email,
                    StudentModel.id != std.id,
                    StudentModel.deleted_at == None,
                ).first()
                if existing_email:
                    raise ValueError(f"Email '{new_email}' sudah digunakan oleh siswa lain")
                std.email = new_email

            if data.profile_url is not None:
                std.profile_url = data.profile_url if data.profile_url.strip() else None

            if data.gender is not None:
                std.gender = data.gender if data.gender in ["L", "P"] else std.gender
            if data.birth_place is not None:
                std.birth_place = data.birth_place.strip() if data.birth_place.strip() else None
            if data.birth_date is not None:
                std.birth_date = parsed_birth_date
            if data.address is not None:
                std.address = data.address.strip() if data.address.strip() else None
            if data.RT is not None:
                std.rt = data.RT.strip() if data.RT.strip() else None
            if data.RW is not None:
                std.rw = data.RW.strip() if data.RW.strip() else None
            if data.zip_code is not None:
                std.zip_code = data.zip_code.strip() if data.zip_code.strip() else None
            if data.phone_number is not None:
                std.phone_number = data.phone_number.strip() if data.phone_number.strip() else None

        db.commit()
        return self.get_profile(db, user_id)

    @staticmethod
    def _mask_email(email: str) -> str:
        if "@" not in email:
            return email
        local, domain = email.split("@", 1)
        if len(local) <= 2:
            masked_local = local[0] + "*" * max(1, len(local) - 1)
        else:
            masked_local = local[:2] + "*" * max(2, len(local) - 2)
        return f"{masked_local}@{domain}"

    def _find_account_for_reset(
        self,
        db: Session,
        portal: Optional[str],
        identifier_or_email: str,
    ) -> Dict[str, Any]:
        q = (identifier_or_email or "").strip()
        if not q:
            raise ValueError("Email atau NIY/NIS/Username wajib diisi.")
        q_lower = q.lower()
        p = (portal or "").strip().lower().replace("-", "_")

        search_order = (
            [p]
            if p in ("pegawai", "employee", "siswa", "student", "orang_tua", "parent", "pkl")
            else ["pegawai", "siswa", "orang_tua", "pkl"]
        )

        for kind in search_order:
            if kind in ("pegawai", "employee"):
                emp = (
                    db.query(EmployeeModel)
                    .options(joinedload(EmployeeModel.user))
                    .filter(
                        EmployeeModel.deleted_at.is_(None),
                        or_(
                            func.lower(EmployeeModel.email) == q_lower,
                            EmployeeModel.niy == q,
                        ),
                    )
                    .first()
                )
                if emp and emp.user:
                    if not emp.email:
                        raise ValueError("Email belum terdaftar pada akun pegawai ini. Hubungi Admin/TU.")
                    return {
                        "account_type": "employee",
                        "target_id": emp.user.id,
                        "email": emp.email.strip(),
                        "display_name": emp.user.full_name or f"{emp.first_name} {emp.last_name or ''}".strip(),
                        "portal_label": "Portal Pegawai & Guru",
                    }

            elif kind in ("siswa", "student"):
                std = (
                    db.query(StudentModel)
                    .options(joinedload(StudentModel.user))
                    .filter(
                        StudentModel.deleted_at.is_(None),
                        or_(
                            func.lower(StudentModel.email) == q_lower,
                            StudentModel.nis == q,
                        ),
                    )
                    .first()
                )
                if std and std.user:
                    if not std.email:
                        raise ValueError("Email belum terdaftar pada akun siswa ini. Hubungi Admin/TU.")
                    return {
                        "account_type": "student",
                        "target_id": std.user.id,
                        "email": std.email.strip(),
                        "display_name": std.user.full_name or f"{std.first_name} {std.last_name or ''}".strip(),
                        "portal_label": "Portal Siswa",
                    }

            elif kind in ("orang_tua", "parent"):
                parent = (
                    db.query(ParentModel)
                    .join(UserParentModel, ParentModel.user_id == UserParentModel.id)
                    .filter(
                        ParentModel.deleted_at.is_(None),
                        or_(
                            func.lower(ParentModel.email) == q_lower,
                            UserParentModel.username == q,
                        ),
                    )
                    .first()
                )
                if parent and parent.user_id:
                    if not parent.email:
                        raise ValueError("Email belum terdaftar pada akun orang tua ini. Hubungi Admin/TU.")
                    return {
                        "account_type": "parent",
                        "target_id": parent.user_id,
                        "email": parent.email.strip(),
                        "display_name": parent.name,
                        "portal_label": "Portal Orang Tua",
                    }

            elif kind == "pkl":
                sup = (
                    db.query(InternshipSupervisorModel)
                    .filter(
                        InternshipSupervisorModel.deleted_at.is_(None),
                        or_(
                            func.lower(InternshipSupervisorModel.email) == q_lower,
                            InternshipSupervisorModel.username == q,
                        ),
                    )
                    .first()
                )
                if sup:
                    if not sup.email:
                        raise ValueError("Email belum terdaftar pada akun pembimbing PKL ini. Hubungi Admin/Kaprodi.")
                    return {
                        "account_type": "pkl",
                        "target_id": sup.id,
                        "email": sup.email.strip(),
                        "display_name": sup.pembimbing_iduka or sup.nama_pembimbing_1 or sup.nama_iduka,
                        "portal_label": "Portal Pembimbing PKL",
                    }

        raise ValueError("Akun dengan email atau identitas tersebut tidak ditemukan.")

    def request_password_reset(
        self,
        db: Session,
        portal: Optional[str],
        identifier_or_email: str,
    ) -> Dict[str, Any]:
        PasswordResetTokenModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        account = self._find_account_for_reset(db, portal, identifier_or_email)

        db.query(PasswordResetTokenModel).filter(
            PasswordResetTokenModel.account_type == account["account_type"],
            PasswordResetTokenModel.target_id == account["target_id"],
            PasswordResetTokenModel.is_used == False,
        ).update({"is_used": True})

        otp_code = f"{secrets.randbelow(900000) + 100000}"
        token = secrets.token_urlsafe(32)
        expires_at = datetime.utcnow() + timedelta(minutes=15)

        rec = PasswordResetTokenModel(
            account_type=account["account_type"],
            target_id=account["target_id"],
            email=account["email"],
            otp_code=otp_code,
            token=token,
            expires_at=expires_at,
            is_used=False,
        )
        db.add(rec)
        db.commit()

        frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
        reset_link = f"{frontend_url}/reset-password?token={token}"

        html_content = f"""
        <div style="font-family: Arial, sans-serif; max-width: 560px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 12px;">
          <h2 style="color: #0d2b4e; margin-top: 0;">Reset Kata Sandi - SMK Xaverius Palembang</h2>
          <p>Halo <strong>{account['display_name']}</strong>,</p>
          <p>Kami menerima permintaan reset kata sandi untuk akun <strong>{account['portal_label']}</strong> Anda.</p>
          <p>Gunakan kode OTP berikut (berlaku <strong>15 menit</strong>):</p>
          <div style="background: #f1f5f9; border-radius: 8px; padding: 16px; text-align: center; margin: 16px 0;">
            <span style="font-size: 28px; font-weight: bold; letter-spacing: 6px; color: #0d2b4e;">{otp_code}</span>
          </div>
          <p>Atau klik tombol di bawah ini untuk langsung mengatur ulang kata sandi:</p>
          <p style="text-align: center; margin: 20px 0;">
            <a href="{reset_link}" style="background: #0d2b4e; color: #ffffff; padding: 12px 24px; text-decoration: none; border-radius: 8px; font-weight: bold; display: inline-block;">Reset Kata Sandi</a>
          </p>
          <p style="font-size: 12px; color: #64748b;">Jika Anda tidak meminta reset kata sandi, abaikan email ini.</p>
        </div>
        """
        text_content = (
            f"Reset Kata Sandi - SMK Xaverius Palembang\n\n"
            f"Halo {account['display_name']},\n"
            f"Kode OTP reset kata sandi Anda (berlaku 15 menit): {otp_code}\n"
            f"Atau buka link berikut: {reset_link}\n"
        )

        EmailService.send_email(
            to_emails=[account["email"]],
            subject="Kode OTP Reset Kata Sandi - SMK Xaverius Palembang",
            html_content=html_content,
            text_content=text_content,
        )

        return {
            "masked_email": self._mask_email(account["email"]),
            "email": account["email"],
            "account_type": account["account_type"],
            "expires_in_minutes": 15,
        }

    def reset_password(
        self,
        db: Session,
        email: Optional[str],
        otp_code: Optional[str],
        token: Optional[str],
        new_password: str,
    ) -> Dict[str, Any]:
        PasswordResetTokenModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        if not new_password or len(new_password.strip()) < 6:
            raise ValueError("Kata sandi baru minimal 6 karakter.")

        now = datetime.utcnow()
        rec = None
        if token and token.strip():
            rec = (
                db.query(PasswordResetTokenModel)
                .filter(
                    PasswordResetTokenModel.token == token.strip(),
                    PasswordResetTokenModel.is_used == False,
                )
                .first()
            )
        elif otp_code and otp_code.strip():
            query = db.query(PasswordResetTokenModel).filter(
                PasswordResetTokenModel.otp_code == otp_code.strip(),
                PasswordResetTokenModel.is_used == False,
            )
            if email and email.strip():
                query = query.filter(
                    func.lower(PasswordResetTokenModel.email) == email.strip().lower()
                )
            rec = query.order_by(PasswordResetTokenModel.created_at.desc()).first()
        else:
            raise ValueError("Kode OTP atau token reset wajib diisi.")

        if not rec:
            raise ValueError("Kode OTP atau token reset tidak valid atau sudah digunakan.")
        if rec.expires_at < now:
            raise ValueError("Kode OTP atau token reset sudah kedaluwarsa. Silakan minta ulang.")

        hashed = hash_password(new_password.strip())

        if rec.account_type in ("employee", "student"):
            user = db.query(UserModel).filter(UserModel.id == rec.target_id).first()
            if not user:
                raise ValueError("Akun pengguna tidak ditemukan.")
            user.password = hashed
        elif rec.account_type == "parent":
            parent_user = db.query(UserParentModel).filter(UserParentModel.id == rec.target_id).first()
            if not parent_user:
                raise ValueError("Akun orang tua tidak ditemukan.")
            parent_user.password = hashed
        elif rec.account_type == "pkl":
            sup = (
                db.query(InternshipSupervisorModel)
                .filter(InternshipSupervisorModel.id == rec.target_id)
                .first()
            )
            if not sup:
                raise ValueError("Akun pembimbing PKL tidak ditemukan.")
            sup.password = hashed
        else:
            raise ValueError("Tipe akun tidak dikenali.")

        rec.is_used = True
        db.commit()
        return {"account_type": rec.account_type, "reset": True}

