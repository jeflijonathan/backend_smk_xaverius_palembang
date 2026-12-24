import uuid
from fastapi import Depends, status
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController
from domains.auth.role_model import RoleModel


def _sync_pkl_roles(db: Session) -> None:
    """Pastikan role pembimbing_pkl diganti menjadi guru_pembimbing dan pembimbing_iduka tersedia."""
    changed = False
    old_role = db.query(RoleModel).filter(RoleModel.name == "pembimbing_pkl").first()
    guru_role = db.query(RoleModel).filter(RoleModel.name == "guru_pembimbing").first()

    if old_role and not guru_role:
        old_role.name = "guru_pembimbing"
        changed = True
    elif not guru_role:
        db.add(RoleModel(id=str(uuid.uuid4()), name="guru_pembimbing"))
        changed = True

    iduka_role = db.query(RoleModel).filter(RoleModel.name == "pembimbing_iduka").first()
    if not iduka_role:
        db.add(RoleModel(id=str(uuid.uuid4()), name="pembimbing_iduka"))
        changed = True

    bk_role = db.query(RoleModel).filter(RoleModel.name == "pembimbing_konseling").first()
    if not bk_role:
        db.add(RoleModel(id=str(uuid.uuid4()), name="pembimbing_konseling"))
        changed = True

    kaprodi_role = db.query(RoleModel).filter(RoleModel.name == "kaprodi").first()
    if not kaprodi_role:
        db.add(RoleModel(id=str(uuid.uuid4()), name="kaprodi"))
        changed = True

    if changed:
        db.commit()


class RoleController(BaseController, prefix="/roles", tags=["Roles"]):

    @classmethod
    def register_routes(cls):
        @cls.router.get("/", status_code=status.HTTP_200_OK)
        def get_roles(db: Session = Depends(get_db)):
            try:
                _sync_pkl_roles(db)
                roles = db.query(RoleModel).filter(RoleModel.deleted_at == None).all()
                data = [{"id": r.id, "name": r.name} for r in roles]
                return cls.handle_success(data=data, message="Roles retrieved successfully")
            except Exception as error:
                cls.handle_error(detail=str(error))


RoleController.register_routes()
router = RoleController.get_router()
