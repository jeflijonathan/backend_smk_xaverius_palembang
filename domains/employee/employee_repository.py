from sqlalchemy.orm import joinedload
from sqlalchemy import or_
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from common.base.baseMysql import BaseMySQLService
from common.security.sensitive_data import encrypt_sensitive, hash_sensitive
from domains.employee.employee_model import EmployeeModel, EmployeeDetailModel, AcademicTitleModel, EmployeeTitleModel
from domains.users.user_model import UserModel
from domains.auth.role_model import RoleModel

class EmployeeRepository(BaseMySQLService[EmployeeModel]):
    def __init__(self):
        super().__init__(EmployeeModel)

    def find_all(
        self, 
        db: Session, 
        where: Optional[Dict[str, Any]] = None, 
        paginator: Optional[Dict[str, int]] = None,
        search: Optional[str] = None,
        sort: Optional[str] = None,
        order_by: Optional[str] = None,
    ) -> List[EmployeeModel]:
        from sqlalchemy import select, asc, desc

        options = [
            joinedload(EmployeeModel.user).joinedload(UserModel.roles),
            joinedload(EmployeeModel.detail),
            joinedload(EmployeeModel.titles),
        ]

        stmt = select(EmployeeModel)
        for opt in options:
            stmt = stmt.options(opt)

        # Filter berdasarkan where dict
        if where:
            for k, v in where.items():
                if hasattr(EmployeeModel, k) and v is not None:
                    stmt = stmt.where(getattr(EmployeeModel, k) == v)

        # Pencarian teks (LIKE)
        if search and search.strip():
            kw = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    EmployeeModel.first_name.ilike(kw),
                    EmployeeModel.last_name.ilike(kw),
                    EmployeeModel.niy.ilike(kw),
                    EmployeeModel.email.ilike(kw),
                )
            )

        # Sorting
        valid_sort_cols = {"first_name", "last_name", "niy", "email", "created_at", "status"}
        sort_col = sort if sort in valid_sort_cols else "created_at"
        column = getattr(EmployeeModel, sort_col)
        if order_by and str(order_by).lower() == "asc":
            stmt = stmt.order_by(asc(column))
        else:
            stmt = stmt.order_by(desc(column))

        # Pagination
        if paginator:
            page = int(paginator.get("page", 1))
            limit = paginator.get("limit")
            if limit is not None and int(limit) > 0:
                limit = int(limit)
                offset = (page - 1) * limit
                stmt = stmt.offset(offset).limit(limit)

        return list(db.scalars(stmt).unique().all())

    def count_all(self, db: Session, search: Optional[str] = None) -> int:
        from sqlalchemy import select, func
        stmt = select(func.count()).select_from(EmployeeModel)
        if search and search.strip():
            kw = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    EmployeeModel.first_name.ilike(kw),
                    EmployeeModel.last_name.ilike(kw),
                    EmployeeModel.niy.ilike(kw),
                    EmployeeModel.email.ilike(kw),
                )
            )
        return db.scalar(stmt) or 0

    def find_by_id(self, db: Session, id: str) -> Optional[EmployeeModel]:
        options = [
            joinedload(EmployeeModel.user).joinedload(UserModel.roles),
            joinedload(EmployeeModel.detail),
            joinedload(EmployeeModel.titles),
        ]
        return self.find_one(db, {"id": id}, options)

    def _apply_ktp_to_detail(
        self,
        db: Session,
        detail_data: Dict[str, Any],
        exclude_employee_id: Optional[str] = None,
    ) -> None:
        detail_data.pop("ktp_masked", None)
        if "ktp" not in detail_data:
            return
        ktp_val = detail_data.pop("ktp")
        if ktp_val and str(ktp_val).strip():
            ktp_clean = str(ktp_val).strip()
            ktp_h = hash_sensitive(ktp_clean)
            q = db.query(EmployeeDetailModel).filter(EmployeeDetailModel.ktp_hash == ktp_h)
            if exclude_employee_id:
                q = q.filter(EmployeeDetailModel.employee_id != exclude_employee_id)
            if q.first():
                raise ValueError("Nomor KTP sudah digunakan oleh pegawai lain")
            detail_data["ktp_encrypted"] = encrypt_sensitive(ktp_clean)
            detail_data["ktp_hash"] = ktp_h
        else:
            detail_data["ktp_encrypted"] = None
            detail_data["ktp_hash"] = None

    def get_academic_titles(self, db: Session, title_type: Optional[str] = None) -> List[AcademicTitleModel]:
        query = db.query(AcademicTitleModel)
        if title_type:
            query = query.filter(AcademicTitleModel.type == title_type)
        return query.order_by(AcademicTitleModel.type.asc(), AcademicTitleModel.order_index.asc(), AcademicTitleModel.name.asc()).all()

    def create_employee(
        self, 
        db: Session, 
        user_data: Dict[str, Any], 
        profile_data: Dict[str, Any], 
        detail_data: Optional[Dict[str, Any]] = None, 
        role_ids: List[str] = None,
        titles_depan: Optional[List[str]] = None,
        titles_belakang: Optional[List[str]] = None
    ) -> EmployeeModel:
        try:
            # Validasi duplikat sebelum insert
            existing_user = db.query(UserModel).filter(
                UserModel.username == user_data.get("username"),
                UserModel.deleted_at == None
            ).first()
            if existing_user:
                raise ValueError(f"Username '{user_data['username']}' sudah digunakan")
            
            existing_niy = db.query(EmployeeModel).filter(
                EmployeeModel.niy == profile_data.get("niy"),
                EmployeeModel.deleted_at == None
            ).first()
            if existing_niy:
                raise ValueError(f"NIY '{profile_data['niy']}' sudah digunakan")
            
            existing_email = db.query(EmployeeModel).filter(
                EmployeeModel.email == profile_data.get("email"),
                EmployeeModel.deleted_at == None
            ).first()
            if existing_email:
                raise ValueError(f"Email '{profile_data['email']}' sudah digunakan")

            if detail_data:
                for k, v in list(detail_data.items()):
                    if isinstance(v, str) and not v.strip():
                        detail_data[k] = None

                self._apply_ktp_to_detail(db, detail_data, exclude_employee_id=employee_id)

                phone_val = detail_data.get("phone_number")
                if phone_val and str(phone_val).strip():
                    phone_clean = str(phone_val).strip()
                    existing_phone = db.query(EmployeeDetailModel).filter(
                        EmployeeDetailModel.phone_number == phone_clean
                    ).first()
                    if existing_phone:
                        raise ValueError(f"Nomor telepon '{phone_clean}' sudah digunakan oleh pegawai lain")
            
            # Buat UserModel terlebih dahulu
            new_user = UserModel(**user_data)
            db.add(new_user)
            db.flush()
            
            # Assign roles ke user
            if role_ids:
                roles = db.query(RoleModel).filter(RoleModel.id.in_(role_ids)).all()
                if len(roles) != len(role_ids):
                    found_ids = {r.id for r in roles}
                    missing = [rid for rid in role_ids if rid not in found_ids]
                    raise ValueError(f"Role IDs tidak ditemukan: {missing}")
                new_user.roles = roles
                db.flush()
            
            # Buat EmployeeModel yang terhubung ke UserModel
            profile_data["user_id"] = new_user.id
            new_employee = EmployeeModel(**profile_data)
            db.add(new_employee)
            db.flush()
            
            # Simpan Gelar Depan & Gelar Belakang
            if titles_depan:
                for idx, t_name in enumerate(titles_depan):
                    t_clean = t_name.strip()
                    if not t_clean:
                        continue
                    master_t = db.query(AcademicTitleModel).filter(
                        AcademicTitleModel.name == t_clean, 
                        AcademicTitleModel.type == "depan"
                    ).first()
                    t_record = EmployeeTitleModel(
                        employee_id=new_employee.id,
                        title_id=master_t.id if master_t else None,
                        title_name=t_clean,
                        title_type="depan",
                        order_index=idx
                    )
                    db.add(t_record)

            if titles_belakang:
                for idx, t_name in enumerate(titles_belakang):
                    t_clean = t_name.strip()
                    if not t_clean:
                        continue
                    master_t = db.query(AcademicTitleModel).filter(
                        AcademicTitleModel.name == t_clean, 
                        AcademicTitleModel.type == "belakang"
                    ).first()
                    t_record = EmployeeTitleModel(
                        employee_id=new_employee.id,
                        title_id=master_t.id if master_t else None,
                        title_name=t_clean,
                        title_type="belakang",
                        order_index=idx
                    )
                    db.add(t_record)

            if detail_data:
                self._apply_ktp_to_detail(db, detail_data)
                detail_data["employee_id"] = new_employee.id
                new_detail = EmployeeDetailModel(**detail_data)
                db.add(new_detail)
            
            db.flush()
            db.refresh(new_employee)
            # Sinkronisasi UserModel.full_name dengan format gelar lengkap
            new_user.full_name = new_employee.formatted_name
            db.add(new_user)

            db.commit()
            db.refresh(new_employee)
            return new_employee
        except ValueError:
            db.rollback()
            raise
        except Exception as e:
            db.rollback()
            raise e

    def update_employee(
        self, 
        db: Session, 
        employee_id: str, 
        user_data: Dict[str, Any] = None, 
        profile_data: Dict[str, Any] = None, 
        detail_data: Optional[Dict[str, Any]] = None, 
        role_ids: Optional[List[str]] = None,
        titles_depan: Optional[List[str]] = None,
        titles_belakang: Optional[List[str]] = None
    ) -> Optional[EmployeeModel]:
        try:
            employee = self.find_by_id(db, employee_id)
            if not employee:
                return None
            
            user = employee.user
            if not user and employee.user_id:
                user = db.query(UserModel).filter(UserModel.id == employee.user_id).first()

            if user_data:
                if "username" in user_data and user_data["username"]:
                    username_val = str(user_data["username"]).strip()
                    existing_user = db.query(UserModel).filter(
                        UserModel.username == username_val,
                        UserModel.id != employee.user_id,
                        UserModel.deleted_at == None
                    ).first()
                    if existing_user:
                        raise ValueError(f"Username '{username_val}' sudah digunakan")
                    user_data["username"] = username_val
                
                if user:
                    for k, v in user_data.items():
                        setattr(user, k, v)
                    db.add(user)
            
            if profile_data:
                if "niy" in profile_data and profile_data["niy"]:
                    existing_niy = db.query(EmployeeModel).filter(
                        EmployeeModel.niy == profile_data["niy"],
                        EmployeeModel.id != employee_id,
                        EmployeeModel.deleted_at == None
                    ).first()
                    if existing_niy:
                        raise ValueError(f"NIY '{profile_data['niy']}' sudah digunakan")

                if "email" in profile_data and profile_data["email"]:
                    existing_email = db.query(EmployeeModel).filter(
                        EmployeeModel.email == profile_data["email"],
                        EmployeeModel.id != employee_id,
                        EmployeeModel.deleted_at == None
                    ).first()
                    if existing_email:
                        raise ValueError(f"Email '{profile_data['email']}' sudah digunakan")
                
                for k, v in profile_data.items():
                    setattr(employee, k, v)
                db.add(employee)

            # Update Gelar Depan jika diberikan
            if titles_depan is not None:
                db.query(EmployeeTitleModel).filter(
                    EmployeeTitleModel.employee_id == employee_id,
                    EmployeeTitleModel.title_type == "depan"
                ).delete()
                for idx, t_name in enumerate(titles_depan):
                    t_clean = t_name.strip()
                    if not t_clean:
                        continue
                    master_t = db.query(AcademicTitleModel).filter(
                        AcademicTitleModel.name == t_clean, 
                        AcademicTitleModel.type == "depan"
                    ).first()
                    t_record = EmployeeTitleModel(
                        employee_id=employee_id,
                        title_id=master_t.id if master_t else None,
                        title_name=t_clean,
                        title_type="depan",
                        order_index=idx
                    )
                    db.add(t_record)

            # Update Gelar Belakang jika diberikan
            if titles_belakang is not None:
                db.query(EmployeeTitleModel).filter(
                    EmployeeTitleModel.employee_id == employee_id,
                    EmployeeTitleModel.title_type == "belakang"
                ).delete()
                for idx, t_name in enumerate(titles_belakang):
                    t_clean = t_name.strip()
                    if not t_clean:
                        continue
                    master_t = db.query(AcademicTitleModel).filter(
                        AcademicTitleModel.name == t_clean, 
                        AcademicTitleModel.type == "belakang"
                    ).first()
                    t_record = EmployeeTitleModel(
                        employee_id=employee_id,
                        title_id=master_t.id if master_t else None,
                        title_name=t_clean,
                        title_type="belakang",
                        order_index=idx
                    )
                    db.add(t_record)

            # Update roles jika diberikan
            if role_ids is not None and user:
                roles = db.query(RoleModel).filter(RoleModel.id.in_(role_ids)).all()
                user.roles = roles
                db.add(user)
            
            if detail_data:
                for k, v in list(detail_data.items()):
                    if isinstance(v, str) and not v.strip():
                        detail_data[k] = None

                self._apply_ktp_to_detail(db, detail_data, exclude_employee_id=employee_id)

                phone_val = detail_data.get("phone_number")
                if phone_val and str(phone_val).strip():
                    phone_clean = str(phone_val).strip()
                    existing_phone = db.query(EmployeeDetailModel).filter(
                        EmployeeDetailModel.phone_number == phone_clean,
                        EmployeeDetailModel.employee_id != employee_id
                    ).first()
                    if existing_phone:
                        raise ValueError(f"Nomor telepon '{phone_clean}' sudah digunakan oleh pegawai lain")

                detail = employee.detail or db.query(EmployeeDetailModel).filter(EmployeeDetailModel.employee_id == employee_id).first()
                if detail:
                    for k, v in detail_data.items():
                        setattr(detail, k, v)
                    db.add(detail)
                else:
                    detail_data["employee_id"] = employee_id
                    new_detail = EmployeeDetailModel(**detail_data)
                    db.add(new_detail)
                    employee.detail = new_detail

            db.flush()
            db.refresh(employee)

            # Sinkronisasi full_name pada UserModel dengan formatted_name lengkap
            if user:
                user.full_name = employee.formatted_name
                db.add(user)

            db.commit()
            db.expire_all()
            return self.find_by_id(db, employee_id)
        except ValueError:
            db.rollback()
            raise
        except Exception as e:
            db.rollback()
            raise e

    def delete_employee(self, db: Session, employee_id: str):
        try:
            employee = self.find_by_id(db, employee_id)
            if not employee:
                return None
            
            # Cascade delete: menghapus UserModel akan otomatis menghapus EmployeeModel
            db.query(UserModel).filter(UserModel.id == employee.user_id).delete()
            db.commit()
            return employee
        except Exception as e:
            db.rollback()
            raise e
