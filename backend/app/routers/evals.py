"""The latest eval report (committed in the repo) and the models the demo can use."""

import json

from fastapi import APIRouter, HTTPException

from app import llm
from app.config import settings
from app.schemas import ModelOut

router = APIRouter(prefix="/api", tags=["evals"])


@router.get("/evals/report")
async def eval_report() -> dict:
    path = settings.evals_dir / "reports" / "latest.json"
    if not path.exists():
        raise HTTPException(404, "No eval report yet. Run: python -m app.evals")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/models", response_model=list[ModelOut])
async def models() -> list[ModelOut]:
    recorded = set(llm.recorded_models())
    result = [
        ModelOut(id=llm.BASELINE, label=llm.MODELS[llm.BASELINE].label, provider="rules", recorded=True, live=True)
    ]
    for model_id, info in llm.MODELS.items():
        if model_id == llm.BASELINE:
            continue
        live = settings.live_models and (
            bool(settings.gemini_api_key) if info.provider == "google" else bool(settings.openai_api_key)
        )
        if model_id in recorded or live:
            result.append(
                ModelOut(
                    id=model_id, label=info.label, provider=info.provider, recorded=model_id in recorded, live=live
                )
            )
    return result
