"""Record real model responses for the labelled scenarios, so the demo and CI can replay them.

Reads GEMINI_API_KEY (or OPENAI_API_KEY) from the environment or backend/.env. From backend/:

    uv run python scripts/record.py --model gemini-3.5-flash-lite
    uv run python scripts/record.py --model gemini-3.8-flash --case hv-chrome-kev

Resumable: steps that are already in the cassette are replayed, only missing steps call the model.
Use --fresh to throw away a model's cassette and record everything again (e.g. after a prompt change).
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic_ai.exceptions import ModelAPIError  # noqa: E402

from app import demo_data, llm  # noqa: E402
from app.agent import plan_patches  # noqa: E402

ATTEMPTS = 4
WAIT_SECONDS = 65  # free tiers count requests per minute


async def record_case(model_id: str, case: demo_data.Case) -> None:
    cassette = llm.load_cassette(model_id)
    live = llm.RecordingModel(llm.live_model(model_id), cassette, case_label=case.id)
    model = llm.ReplayModel(cassette, fallback=live)
    result = None
    for attempt in range(ATTEMPTS):
        try:
            result = await plan_patches(demo_data.snapshot_for_case(case), model)
            break
        except ModelAPIError as exc:  # rate limit, overload, timeout: wait and resume
            if attempt == ATTEMPTS - 1:
                print(f"{case.id}: stopped ({str(exc)[:200]}). Run again later to continue.")
                return
            print(f"{case.id}: {str(exc)[:120]} - waiting {WAIT_SECONDS} s")
            await asyncio.sleep(WAIT_SECONDS)
    assert result is not None
    got = {a.advisory_id: a.decision for a in result.plan.actions}
    marks = " ".join(f"{k}:{'ok' if got.get(k) == v else got.get(k)}" for k, v in case.labels.items())
    print(f"{case.id:28} {model.live_calls} live calls, {result.requests} requests  {marks}")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, help=f"one of: {', '.join(llm.MODELS)}")
    parser.add_argument("--case", help="record one scenario only")
    parser.add_argument("--fresh", action="store_true", help="delete the model's cassette first")
    parser.add_argument("--delay", type=float, default=5, help="seconds to wait between scenarios")
    args = parser.parse_args()

    if args.fresh:
        llm.cassette_path(args.model).unlink(missing_ok=True)
        llm.load_cassette.cache_clear()
    selected = [demo_data.case(args.case)] if args.case else demo_data.cases()
    for case in selected:
        await record_case(args.model, case)
        await asyncio.sleep(args.delay)


if __name__ == "__main__":
    asyncio.run(main())
