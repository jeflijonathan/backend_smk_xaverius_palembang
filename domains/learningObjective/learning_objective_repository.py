from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_
from domains.learningObjective.learning_objective_model import (
    LearningObjectiveModel,
    SubLearningObjectiveModel,
    StudentAcademicScoreModel,
)


class LearningObjectiveRepository:
    def get_all(
        self,
        db: Session,
        id_guru: str,
        where: Optional[Dict[str, Any]] = None,
        paginator: Optional[Dict[str, Any]] = None,
    ) -> List[LearningObjectiveModel]:
        query = (
            db.query(LearningObjectiveModel)
            .options(
                joinedload(LearningObjectiveModel.mapel),
                joinedload(LearningObjectiveModel.kelas),
                joinedload(LearningObjectiveModel.guru),
                joinedload(LearningObjectiveModel.school_information),
                joinedload(LearningObjectiveModel.sub_objectives),
            )
            .filter(
                LearningObjectiveModel.id_guru == id_guru,
                LearningObjectiveModel.deleted_at.is_(None),
            )
        )

        if where:
            if where.get("id_school_information"):
                query = query.filter(
                    LearningObjectiveModel.id_school_information == where["id_school_information"]
                )
            if where.get("id_mapel"):
                query = query.filter(LearningObjectiveModel.id_mapel == where["id_mapel"])
            if where.get("id_class"):
                query = query.filter(LearningObjectiveModel.id_class == where["id_class"])
            if where.get("category"):
                query = query.filter(LearningObjectiveModel.category == where["category"])
            if "status" in where and where["status"] is not None:
                query = query.filter(LearningObjectiveModel.status == where["status"])

        search = (paginator or {}).get("value")
        if search:
            like = f"%{search}%"
            query = query.filter(
                or_(
                    LearningObjectiveModel.name.ilike(like),
                    LearningObjectiveModel.lingkup_materi.ilike(like),
                )
            )

        sort_col = (paginator or {}).get("sort") or "sort_order"
        order_by = (paginator or {}).get("order_by") or "asc"
        col_attr = getattr(LearningObjectiveModel, sort_col, LearningObjectiveModel.sort_order)
        if sort_col == "sort_order":
            query = query.order_by(
                LearningObjectiveModel.sort_order.asc(),
                LearningObjectiveModel.created_at.asc(),
            )
        else:
            query = query.order_by(col_attr.asc() if order_by == "asc" else col_attr.desc())

        page = int((paginator or {}).get("page") or 1)
        limit = int((paginator or {}).get("limit") or 10)
        return query.offset((page - 1) * limit).limit(limit).all()

    def count_all(
        self,
        db: Session,
        id_guru: str,
        where: Optional[Dict[str, Any]] = None,
        search: Optional[str] = None,
    ) -> int:
        query = db.query(LearningObjectiveModel).filter(
            LearningObjectiveModel.id_guru == id_guru,
            LearningObjectiveModel.deleted_at.is_(None),
        )
        if where:
            if where.get("id_school_information"):
                query = query.filter(
                    LearningObjectiveModel.id_school_information == where["id_school_information"]
                )
            if where.get("id_mapel"):
                query = query.filter(LearningObjectiveModel.id_mapel == where["id_mapel"])
            if where.get("id_class"):
                query = query.filter(LearningObjectiveModel.id_class == where["id_class"])
            if where.get("category"):
                query = query.filter(LearningObjectiveModel.category == where["category"])
            if "status" in where and where["status"] is not None:
                query = query.filter(LearningObjectiveModel.status == where["status"])

        if search:
            like = f"%{search}%"
            query = query.filter(
                or_(
                    LearningObjectiveModel.name.ilike(like),
                    LearningObjectiveModel.lingkup_materi.ilike(like),
                )
            )
        return query.count()

    def get_by_id(self, db: Session, tp_id: str) -> Optional[LearningObjectiveModel]:
        return (
            db.query(LearningObjectiveModel)
            .options(
                joinedload(LearningObjectiveModel.mapel),
                joinedload(LearningObjectiveModel.kelas),
                joinedload(LearningObjectiveModel.guru),
                joinedload(LearningObjectiveModel.school_information),
                joinedload(LearningObjectiveModel.sub_objectives),
            )
            .filter(
                LearningObjectiveModel.id == tp_id,
                LearningObjectiveModel.deleted_at.is_(None),
            )
            .first()
        )
