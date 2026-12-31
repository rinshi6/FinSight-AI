"""Build the index for meaning search: uv run python scripts/embed.py

Turns every sentence and table row into an embedding with OpenAI and stores it in the database.
The first build costs about $0.05. The command prints the expected price first and stops if that
is above $0.25. Texts that already have an embedding are skipped, so running it again is free,
also after loading the dataset again.
"""

import argparse
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.core.database import create_owner_engine
from app.core.logging import configure_logging
from app.core.settings import SettingsError, load_owner_settings, load_settings
from app.evaluation.experiment import ApprovalNeeded, check_price
from app.ingestion.finqa import DatasetError
from app.llm.gateway import Budget, Gateway
from app.llm.prices import UnknownModel
from app.retrieval.index import build, missing_texts
from sqlalchemy.exc import SQLAlchemyError


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the index for meaning search.")
    parser.add_argument("--approve-usd", type=Decimal, help="the price that the owner agreed to")
    parser.add_argument("--estimate-only", action="store_true", help="show the price and stop")
    options = parser.parse_args()
    try:
        return embed(options)
    except (SettingsError, DatasetError, ApprovalNeeded, UnknownModel) as error:
        print(error, file=sys.stderr)
    except SQLAlchemyError as error:
        print(f"The database failed: {getattr(error, 'orig', None) or error}", file=sys.stderr)
        print("Is it running, and did you run scripts/database.py upgrade?", file=sys.stderr)
    return 1


def embed(options: argparse.Namespace) -> int:
    configure_logging("WARNING")
    settings = load_settings()
    if settings.openai_api_key is None:
        raise SettingsError("Meaning search needs OPENAI_API_KEY in .env.")
    gateway = Gateway(settings)
    engine = create_owner_engine(load_owner_settings())
    with engine.connect() as connection:
        texts = [text for _, text in missing_texts(connection, gateway.embedding_model)]
    price = gateway.embedding_price(texts)
    print(f"{len(texts)} texts without an embedding. Expected price: ${price:.4f}")
    limit = check_price(price, options.approve_usd)
    if options.estimate_only or not texts:
        return 0

    done = 0

    def progress(count: int) -> None:
        nonlocal done
        done += count
        print(f"  {done} of {len(texts)}", flush=True)

    built = build(engine, gateway, Budget(limit), progress)
    print(f"Paid ${built.cost_usd:.4f}.")
    if built.failed:
        print(f"{built.failed} texts failed. Run the command again to repeat only those.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
