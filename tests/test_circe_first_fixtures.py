"""Execute synthetic Circe fixtures when the R test dependencies are present."""

import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent / "fixtures" / "circe_first"


def test_synthetic_circe_cohort_rows():
    rscript = shutil.which("Rscript")
    if rscript is None:
        pytest.skip("Rscript is not installed")
    dependencies = 'c("DBI", "duckdb", "CirceR", "Capr", "SqlRender", "jsonlite")'
    probe = subprocess.run(
        [rscript, "--vanilla", "-e", f'quit(status=if(all(vapply({dependencies}, requireNamespace, logical(1), quietly=TRUE))) 0 else 1)'],
        capture_output=True, text=True, check=False,
    )
    if probe.returncode:
        pytest.skip("Circe fixture R dependencies are not installed")
    result = subprocess.run(
        [rscript, "--vanilla", "-e", 'source("run_synthetic.R"); run_circe_first_fixtures("."); source("run_combined.R"); run_combined_circe_fixture("."); source("run_policy_flags.R"); run_circe_policy_fixtures(".")'],
        cwd=ROOT, capture_output=True, text=True, check=False, timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
