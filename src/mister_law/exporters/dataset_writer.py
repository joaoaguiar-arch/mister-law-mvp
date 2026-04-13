from __future__ import annotations

import csv
import json
from pathlib import Path

from mister_law.models import QuestionRecord


class DatasetWriter:
    def __init__(self, output_dir: str | Path) -> None:
        self.output_dir = Path(output_dir).expanduser().resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def to_jsonl(self, records: list[QuestionRecord], filename: str = "questoes.jsonl") -> Path:
        target = self.output_dir / filename
        with target.open("w", encoding="utf-8") as fh:
            for record in records:
                fh.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")
        return target

    def to_csv(self, records: list[QuestionRecord], filename: str = "questoes.csv") -> Path:
        target = self.output_dir / filename
        if not records:
            target.write_text("", encoding="utf-8")
            return target

        columns = list(records[0].to_dict().keys())
        with target.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=columns)
            writer.writeheader()
            for record in records:
                writer.writerow(record.to_dict())
        return target

    def to_jsonl_dicts(self, rows: list[dict], filename: str) -> Path:
        target = self.output_dir / filename
        with target.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        return target

    def to_csv_dicts(self, rows: list[dict], filename: str) -> Path:
        target = self.output_dir / filename
        if not rows:
            target.write_text("", encoding="utf-8")
            return target
        columns = list(rows[0].keys())
        with target.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=columns)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
        return target

    def to_parquet_dicts(self, rows: list[dict], filename: str) -> Path:
        target = self.output_dir / filename
        if not rows:
            target.write_bytes(b"")
            return target
        try:
            import pandas as pd
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                "Pandas nao disponivel para exportacao parquet. Instale pandas + pyarrow."
            ) from exc
        frame = pd.DataFrame(rows)
        try:
            frame.to_parquet(target, index=False)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                "Falha ao exportar parquet. Instale 'pyarrow' ou 'fastparquet'."
            ) from exc
        return target
