"""Bounded CirceR and strict Capr diagnostics without executing generated R."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from study_agent_core.circe_policy_comparison import compare_concept_policies
from study_agent_core.circe_review_contract import artifact_digest

from ._common import with_meta
from .circe_structure_profile import inspect_structure
from .phenotype_make_computable_validate import (
    _R_VALIDATION_LOCK,
    _r_library_path,
    _r_script_path,
    _r_subprocess_env,
)

# Fixed code only: the submitted JSON is read as data. Converter output is never
# evaluated, sourced, or substituted for the input expression.
_RUNNER = r'''
args <- commandArgs(TRUE)
versions <- list(r = R.version.string, platform = R.version$platform)
for (pkg in c("CirceR", "Capr", "SqlRender")) {
  versions[[pkg]] <- if (requireNamespace(pkg, quietly = TRUE)) as.character(utils::packageVersion(pkg)) else "not_installed"
}
result <- list(versions = versions)
raw <- paste(readLines(args[1], warn = FALSE, encoding = "UTF-8"), collapse = "\n")
result$circe <- tryCatch({
  expression <- CirceR::cohortExpressionFromJson(raw)
  sql <- CirceR::buildCohortQuery(expression, CirceR::createGenerateOptions(generateStats = FALSE))
  if (!is.character(sql) || length(sql) != 1L || !nzchar(sql)) stop("circe_sql_empty")
  list(status = "passed")
}, error = function(e) list(status = "failed", message = substr(conditionMessage(e), 1L, 2000L)))
warnings <- character()
result$capr <- tryCatch(withCallingHandlers({
  converted <- Capr::jsonToCapr(args[1], mode = "strict", returnSkipped = TRUE)
  if (length(converted$skipped)) stop("strict_conversion_reported_skipped_items")
  if (length(converted$emptyGroupWarnings)) {
    warnings <- c(warnings, vapply(converted$emptyGroupWarnings, function(w) substr(paste(w, collapse = " "), 1L, 1000L), ""))
  }
  code <- paste(converted$lines, collapse = "\n")
  if (!nzchar(code)) stop("capr_conversion_empty")
  if (nchar(code, type = "bytes") > 1000000L) stop("capr_conversion_too_large")
  list(status = "available", code = code, warnings = as.list(head(warnings, 20L)))
}, warning = function(w) {
  warnings <<- c(warnings, substr(conditionMessage(w), 1L, 1000L))
  invokeRestart("muffleWarning")
}), error = function(e) list(status = "capr_unavailable", message = substr(conditionMessage(e), 1L, 2000L), warnings = as.list(head(warnings, 20L))))
jsonlite::write_json(result, args[2], auto_unbox = TRUE, null = "null")
'''


def diagnose_circe(
    expression: dict[str, Any], timeout_seconds: int = 60, concept_policies: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run diagnostics only; unknown fields and semantics remain unverified."""
    try:
        digest = artifact_digest(expression)
    except ValueError as exc:
        return {"status": "invalid_input", "error": str(exc)}
    response: dict[str, Any] = {
        "status": "unverified",
        "circe_expression": expression,
        "expression_digest": digest,
        "canonicalization_version": "study-agent-json-1",
        "structure": inspect_structure(expression),
        "circe": {"status": "not_run"},
        "capr": {"status": "not_run"},
        "policy_comparison": {"status": "not_run"},
    }
    if concept_policies is not None:
        response["policy_comparison"] = compare_concept_policies(concept_policies, expression)
    library = _r_library_path()
    if not library:
        response["error"] = "r_library_not_found"
        return response
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int):
        response["error"] = "invalid_timeout"
        return response
    with _R_VALIDATION_LOCK, tempfile.TemporaryDirectory(prefix="study-agent-circe-") as directory:
        root = Path(directory)
        source, result_file = root / "expression.json", root / "result.json"
        source.write_text(json.dumps(expression, ensure_ascii=True, allow_nan=False), encoding="utf-8")
        env = _r_subprocess_env(library)
        # Bound R's vector heap and the JVM heap in addition to the wall timeout.
        # This is not a replacement for an OS sandbox or a total-memory limit.
        env["R_MAX_VSIZE"] = "2Gb"
        env["JAVA_TOOL_OPTIONS"] = (env.get("JAVA_TOOL_OPTIONS", "").strip() + " -Xmx512m").strip()
        try:
            process = subprocess.run(
                [_r_script_path(), "--vanilla", "-e", _RUNNER, str(source), str(result_file)],
                cwd=root, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=max(1, min(timeout_seconds, 120)), check=False,
            )
        except subprocess.TimeoutExpired:
            response["error"] = "r_diagnostic_timeout"
            return response
        except OSError:
            response["error"] = "r_diagnostic_launch_failed"
            return response
        if process.returncode != 0 or not result_file.is_file():
            response["error"] = "r_diagnostic_failed"
            return response
        if result_file.stat().st_size > 1_100_000:
            response["error"] = "r_diagnostic_output_too_large"
            return response
        try:
            result = json.loads(result_file.read_text(encoding="utf-8"))
            response.update({key: result[key] for key in ("circe", "capr", "versions")})
        except (OSError, ValueError, KeyError, TypeError):
            response["error"] = "r_diagnostic_output_invalid"
    return response


def register(mcp: object) -> None:
    @mcp.tool(name="circe_review_diagnostics")
    def circe_review_diagnostics_tool(
        expression: dict[str, Any], timeout_seconds: int = 60, concept_policies: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return with_meta(diagnose_circe(expression, timeout_seconds, concept_policies), "circe_review_diagnostics")
