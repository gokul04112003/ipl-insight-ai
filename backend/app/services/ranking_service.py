import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy.orm import Session

from app.auction.category_classifier import build_category_catalog, classify_player_full
from app.data_ingestion.fetch_player_metadata import METADATA_CSV_PATH
from app.models.db_models import (
    AiPlayerRankingModel,
    PlayerModel,
    PlayerRoleModel,
    PlayerSeasonModel,
    PlayerStatusModel,
    PlayerStatisticsModel,
)
from ml_engine.ranking.ai_ranker import compute_player_rankings


def _load_image_url_map() -> Dict[str, str]:
    if not METADATA_CSV_PATH.exists():
        return {}
    try:
        df = pd.read_csv(METADATA_CSV_PATH, usecols=["player_id", "image_url"])
        out: Dict[str, str] = {}
        for _, row in df.iterrows():
            pid = str(row.get("player_id") or "").strip()
            img = row.get("image_url")
            if pid and pd.notna(img) and str(img).strip():
                out[pid] = str(img).strip()
        return out
    except Exception:
        return {}


def recompute_and_persist_rankings(
    db: Session,
    source_attribution: str = "Cricsheet IPL Dataset + Verified Registry",
) -> Dict[str, Any]:
    """
    Recomputes normalized player statistics, verified roles, capped/uncapped status,
    and explainable AI rankings across all database players and persists them atomically.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    players = db.query(PlayerModel).all()
    if not players:
        return {"ranked_players": 0, "freshness": now_iso}

    image_map = _load_image_url_map()
    for p in players:
        if not p.image_url and p.player_id in image_map:
            p.image_url = image_map[p.player_id]

    seasons_by_player: Dict[str, List[PlayerSeasonModel]] = defaultdict(list)
    for s in db.query(PlayerSeasonModel).all():
        seasons_by_player[s.player_id].append(s)

    ranked = compute_player_rankings(players, seasons_by_player, data_freshness=now_iso)
    player_by_id = {p.player_id: p for p in players}

    existing_stats = {r.player_id: r for r in db.query(PlayerStatisticsModel).all()}
    existing_roles = {r.player_id: r for r in db.query(PlayerRoleModel).all()}
    existing_status = {r.player_id: r for r in db.query(PlayerStatusModel).all()}
    existing_ranks = {r.player_id: r for r in db.query(AiPlayerRankingModel).all()}

    for entry in ranked:
        pid = entry["player_id"]
        p_obj = player_by_id[pid]
        rm = entry["recent_meta"]
        bd = entry["breakdown"]
        cls_info = entry["classification"]

        stats_fields = {
            "matches": int(p_obj.matches or 0),
            "runs": int(p_obj.runs or 0),
            "wickets": int(p_obj.wickets or 0),
            "batting_average": float(p_obj.batting_average or 0.0),
            "strike_rate": float(p_obj.strike_rate or 0.0),
            "bowling_average": float(p_obj.bowling_average or 0.0),
            "economy": float(p_obj.economy or 0.0),
            "recent_matches": int(rm["recent_matches"]),
            "recent_runs": int(rm["recent_runs"]),
            "recent_wickets": int(rm["recent_wickets"]),
            "recent_strike_rate": float(rm["recent_strike_rate"]),
            "recent_economy": float(rm["recent_economy"]),
            "last3_seasons_score": float(rm["last3_seasons_score"]),
            "recent_performance_score": float(bd["recent_performance"]),
            "consistency_score": float(bd["consistency"]),
            "impact_score": float(bd["player_impact"]),
            "fitness_score": float(bd["fitness_availability"]),
            "source_attribution": p_obj.source_attribution or source_attribution,
            "data_freshness": now_iso,
            "updated_at": now_iso,
        }
        if pid in existing_stats:
            for k, v in stats_fields.items():
                setattr(existing_stats[pid], k, v)
        else:
            db.add(PlayerStatisticsModel(player_id=pid, **stats_fields))

        role_fields = {
            "primary_role": cls_info["primary_category"],
            "subcategory": cls_info["subcategory"],
            "secondary_roles_json": json.dumps(cls_info["category_tags"]),
            "role_source": "Verified IPL Dataset + Role Classifier",
            "updated_at": now_iso,
        }
        if pid in existing_roles:
            for k, v in role_fields.items():
                setattr(existing_roles[pid], k, v)
        else:
            db.add(PlayerRoleModel(player_id=pid, **role_fields))

        status_fields = {
            "nationality": cls_info["nationality"],
            "nationality_group": cls_info["nationality_group"],
            "is_overseas": 1 if cls_info["is_overseas"] else 0,
            "capped_status": cls_info["capped_status"],
            "international_verified": 1 if cls_info["international_verified"] else 0,
            "is_available": int(p_obj.auction_available if p_obj.auction_available is not None else 1),
            "status_source": cls_info["status_source"],
            "updated_at": now_iso,
        }
        if pid in existing_status:
            for k, v in status_fields.items():
                setattr(existing_status[pid], k, v)
        else:
            db.add(PlayerStatusModel(player_id=pid, **status_fields))

        rank_fields = {
            "primary_role": cls_info["primary_category"],
            "overall_score": float(entry["overall_score"]),
            "role_score": float(entry["role_score"]),
            "ranking_position": int(entry["ranking_position"]),
            "role_rank": int(entry["role_rank"]),
            "breakdown_json": json.dumps(bd),
            "ranking_explanation": entry["ranking_explanation"],
            "data_freshness": now_iso,
            "model_version": entry["model_version"],
            "computed_at": now_iso,
        }
        if pid in existing_ranks:
            for k, v in rank_fields.items():
                setattr(existing_ranks[pid], k, v)
        else:
            db.add(AiPlayerRankingModel(player_id=pid, **rank_fields))

    db.commit()
    return {
        "ranked_players": len(ranked),
        "freshness": now_iso,
        "model_version": ranked[0]["model_version"] if ranked else "aurora-ai-ranker-v2.0",
    }


class PlayerRankingService:
    def __init__(self, db: Session):
        self.db = db

    def ensure_populated(self) -> None:
        if self.db.query(AiPlayerRankingModel).count() == 0:
            recompute_and_persist_rankings(self.db)

    def get_rankings(
        self,
        role: Optional[str] = None,
        nationality_group: Optional[str] = None,
        capped_status: Optional[str] = None,
        min_matches: int = 5,
        limit: int = 100,
    ) -> Dict[str, Any]:
        self.ensure_populated()
        q = (
            self.db.query(
                AiPlayerRankingModel,
                PlayerModel,
                PlayerRoleModel,
                PlayerStatusModel,
                PlayerStatisticsModel,
            )
            .join(PlayerModel, PlayerModel.player_id == AiPlayerRankingModel.player_id)
            .outerjoin(PlayerRoleModel, PlayerRoleModel.player_id == PlayerModel.player_id)
            .outerjoin(PlayerStatusModel, PlayerStatusModel.player_id == PlayerModel.player_id)
            .outerjoin(PlayerStatisticsModel, PlayerStatisticsModel.player_id == PlayerModel.player_id)
            .filter(PlayerModel.matches >= min_matches)
        )
        if role and role.upper() != "ALL":
            norm_role = "Batsman" if role.strip().lower() == "batter" else role.strip()
            q = q.filter(AiPlayerRankingModel.primary_role == norm_role)
        if nationality_group and nationality_group.upper() != "ALL":
            q = q.filter(PlayerStatusModel.nationality_group == nationality_group.strip().title())
        if capped_status and capped_status.upper() != "ALL":
            q = q.filter(PlayerStatusModel.capped_status == capped_status.strip().title())

        rows = q.order_by(AiPlayerRankingModel.ranking_position.asc()).limit(limit).all()
        items = []
        for rank_row, p, role_row, status_row, stats_row in rows:
            cls_info = classify_player_full(p)
            items.append(
                {
                    "player_id": p.player_id,
                    "name": p.full_name or p.name,
                    "image_url": p.image_url,
                    "primary_role": role_row.primary_role if role_row else cls_info["primary_category"],
                    "display_role": cls_info["display_role"],
                    "subcategory": role_row.subcategory if role_row else cls_info["subcategory"],
                    "nationality": status_row.nationality if status_row else cls_info["nationality"],
                    "nationality_group": status_row.nationality_group if status_row else cls_info["nationality_group"],
                    "is_overseas": bool(status_row.is_overseas) if status_row else cls_info["is_overseas"],
                    "capped_status": status_row.capped_status if status_row else cls_info["capped_status"],
                    "overall_score": rank_row.overall_score,
                    "role_score": rank_row.role_score,
                    "ranking_position": rank_row.ranking_position,
                    "role_rank": rank_row.role_rank,
                    "breakdown": json.loads(rank_row.breakdown_json or "{}"),
                    "ranking_explanation": rank_row.ranking_explanation,
                    "data_freshness": rank_row.data_freshness,
                    "model_version": rank_row.model_version,
                    "base_price_cr": float(p.base_price_cr or 1.0),
                    "matches": int(p.matches or 0),
                    "runs": int(p.runs or 0),
                    "wickets": int(p.wickets or 0),
                    "strike_rate": float(p.strike_rate or 0.0),
                    "economy": float(p.economy or 0.0),
                    "recent_matches": int(stats_row.recent_matches) if stats_row else 0,
                    "recent_runs": int(stats_row.recent_runs) if stats_row else 0,
                    "recent_wickets": int(stats_row.recent_wickets) if stats_row else 0,
                }
            )

        return {
            "total": len(items),
            "model_version": items[0]["model_version"] if items else "aurora-ai-ranker-v2.0",
            "data_freshness": items[0]["data_freshness"] if items else None,
            "rankings": items,
        }

    def get_category_summary(self) -> Dict[str, Any]:
        self.ensure_populated()
        players = self.db.query(PlayerModel).filter(PlayerModel.matches >= 5).all()
        catalog = build_category_catalog(players)
        status_rows = self.db.query(PlayerStatusModel).all()
        capped_count = sum(1 for s in status_rows if s.capped_status == "Capped")
        uncapped_count = sum(1 for s in status_rows if s.capped_status == "Uncapped")
        indian_count = sum(1 for s in status_rows if s.nationality_group == "Indian")
        overseas_count = sum(1 for s in status_rows if s.nationality_group == "Overseas")
        return {
            **catalog,
            "status_breakdown": {
                "capped": capped_count,
                "uncapped": uncapped_count,
                "indian": indian_count,
                "overseas": overseas_count,
            },
        }
