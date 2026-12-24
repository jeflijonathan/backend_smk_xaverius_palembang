from typing import Optional
from fastapi import Depends, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from config.database.db import get_db
from domains.employee.employee_service import EmployeeService
from domains.employee.dto.employee_schema import EmployeeCreate, EmployeeUpdate, EmployeeResponse, AcademicTitleResponse
from common.base.baseController import BaseController, PaginationParams
from domains.auth.auth_middleware import require_roles, get_current_user_payload
from domains.employee.employee_model import EmployeeModel
from sqlalchemy.orm import joinedload


def _parse_integrity_error(error: IntegrityError) -> str:
    msg = str(error.orig) if hasattr(error, 'orig') else str(error)
    if "phone_number" in msg:
        return "Nomor telepon sudah digunakan oleh pegawai lain"
    elif "ktp_hash" in msg:
        return "Nomor KTP sudah digunakan oleh pegawai lain"
    elif "niy" in msg:
        return "NIY sudah digunakan oleh pegawai lain"
    elif "email" in msg:
        return "Email sudah digunakan oleh pegawai lain"
    elif "username" in msg:
        return "Username sudah digunakan oleh akun lain"
    return "Data duplikat: salah satu data yang dimasukkan sudah terdaftar di sistem"

class EmployeeController(BaseController, prefix="/employees", tags=["Employees"]):
    _service = EmployeeService()

    @classmethod
    def register_routes(cls):
        cls.router.dependencies.append(Depends(require_roles(["tu", "kurikulum", "admin", "superadmin", "kaprodi", "guru", "walikelas", "kepala_sekolah", "guru_piket"])))
        @cls.router.get("/", status_code=status.HTTP_200_OK)
        def get_employees(pagination: PaginationParams = Depends(),db: Session = Depends(get_db)):
            try:
                paginator_dict = pagination.to_dict()
                employees = cls._service.get_all(db, paginator=paginator_dict)
                total_data = cls._service.count_all(
                    db,
                    search=pagination.value,
                )

                data = []
                for emp in employees:
                    emp_dict = EmployeeResponse.model_validate(emp).model_dump()
                    if emp_dict.get("detail"):
                        # Jangan kirim nomor KTP asli pada response list massal; cukup versi masked
                        emp_dict["detail"]["ktp"] = None
                    data.append(emp_dict)

                return cls.handle_paginated_success(
                    data=data,
                    total_data=total_data,
                    page=pagination.page,
                    limit=pagination.limit,
                    message="Employees retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/me", status_code=status.HTTP_200_OK)
        def get_my_employee_profile(payload: dict = Depends(get_current_user_payload), db: Session = Depends(get_db)):
            try:
                user_id = payload.get("sub")
                employee = db.query(EmployeeModel).options(joinedload(EmployeeModel.user), joinedload(EmployeeModel.detail)).filter(EmployeeModel.user_id == user_id, EmployeeModel.deleted_at == None).first()
                if not employee:
                    cls.handle_error(detail="Employee profile not found", status_code=status.HTTP_404_NOT_FOUND)
                res_data = EmployeeResponse.model_validate(employee).model_dump()
                return cls.handle_success(data=res_data, message="Employee profile retrieved successfully")
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.patch("/me", status_code=status.HTTP_200_OK)
        def update_my_employee_profile(data: EmployeeUpdate, payload: dict = Depends(get_current_user_payload), db: Session = Depends(get_db)):
            try:
                user_id = payload.get("sub")
                employee = db.query(EmployeeModel).filter(EmployeeModel.user_id == user_id, EmployeeModel.deleted_at == None).first()
                if not employee:
                    cls.handle_error(detail="Employee profile not found", status_code=status.HTTP_404_NOT_FOUND)
                updated = cls._service.update_employee(db, employee.id, data)
                res_data = EmployeeResponse.model_validate(updated).model_dump()
                return cls.handle_success(data=res_data, message="Employee profile updated successfully")
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except IntegrityError as error:
                cls.handle_error(detail=_parse_integrity_error(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/academic-titles", status_code=status.HTTP_200_OK)
        def get_academic_titles(type: Optional[str] = None, db: Session = Depends(get_db)):
            try:
                titles = cls._service.get_academic_titles(db, title_type=type)
                data = [AcademicTitleResponse.model_validate(t).model_dump() for t in titles]
                return cls.handle_success(data=data, message="Academic titles retrieved successfully")
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/{id}", status_code=status.HTTP_200_OK)
        def get_employee_by_id(id: str, db: Session = Depends(get_db)):
            try:
                employee = cls._service.get_by_id(db, id)
                if not employee:
                    cls.handle_error(
                        detail=f"Employee with id {id} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                res_data = EmployeeResponse.model_validate(employee).model_dump()
                return cls.handle_success(
                    data=res_data, message="Employee retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/", status_code=status.HTTP_201_CREATED)
        def create_employee(data: EmployeeCreate, db: Session = Depends(get_db)):
            try:
                employee = cls._service.create_employee(db, data)
                res_data = EmployeeResponse.model_validate(employee).model_dump()
                return cls.handle_success(
                    data=res_data,
                    message="Employee created successfully",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except IntegrityError as error:
                cls.handle_error(detail=_parse_integrity_error(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                print("ERROR DATABASE:", str(error))
                cls.handle_error(detail=str(error))

        @cls.router.patch("/{id}", status_code=status.HTTP_200_OK)
        def update_employee(id: str, data: EmployeeUpdate, db: Session = Depends(get_db)):
            try:
                employee = cls._service.update_employee(db, id, data)
                if not employee:
                    cls.handle_error(
                        detail=f"Employee with id {id} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )

                res_data = EmployeeResponse.model_validate(employee).model_dump()
                return cls.handle_success(
                    data=res_data, message="Employee updated successfully"
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except IntegrityError as error:
                cls.handle_error(detail=_parse_integrity_error(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete("/{id}", status_code=status.HTTP_200_OK)
        def delete_employee(id: str, db: Session = Depends(get_db)):
            try:
                employee = cls._service.delete_employee(db, id)
                if not employee:
                    cls.handle_error(
                        detail=f"Employee with id {id} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                res_data = EmployeeResponse.model_validate(employee).model_dump()
                return cls.handle_success(
                    data=res_data, message="Employee deleted successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))


EmployeeController.register_routes()
router = EmployeeController.get_router()
