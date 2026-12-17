"""Mine issue-survival labels for the configured subject projects and sample the dataset.

This only reads project history as data: bare clones and ``ast`` parsing, no project code
is executed.
"""

from __future__ import annotations

import yaml

from guideline_repair.data.survival_dataset import FINDING_RECORDS_PATH, build_dataset
from guideline_repair.paths import CONFIG_DIR


def main() -> None:
    settings = yaml.safe_load((CONFIG_DIR / "experiment_settings.yaml").read_text(encoding="utf-8"))
    records = build_dataset(settings["subject_projects"])
    print(
        f"Wrote {FINDING_RECORDS_PATH}: {len(records):,} findings in "
        f"{records['function_id'].nunique():,} functions"
    )


if __name__ == "__main__":
    main()
