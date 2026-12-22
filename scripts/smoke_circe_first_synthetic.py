"""Synthetic R shell -> ACP -> managed MCP smoke; no real vocabulary or patients."""

import argparse
import os
import sqlite3
import subprocess
import tempfile
import threading
from pathlib import Path
from http.server import HTTPServer
from study_agent_acp.server import ACPRequestHandler
from study_agent_acp.agent import StudyAgent
from study_agent_acp.mcp_client import StdioMCPClient, StdioMCPClientConfig

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--r-shell", required=True, type=Path, help="Strategus assistant source directory"
)
parser.add_argument(
    "--client-library",
    required=True,
    type=Path,
    help="Isolated R library containing the updated ACP client",
)
parser.add_argument(
    "--r-library", required=True, type=Path, help="Project HADES R library"
)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
lib = str(args.r_library.resolve())
shell = str(args.r_shell.resolve())
client_lib = str(args.client_library.resolve())
with tempfile.TemporaryDirectory(prefix="circe-protocol-") as temp:
    path = Path(temp)
    db = path / "vocabulary.sqlite"
    with sqlite3.connect(db) as con:
        con.execute(
            "create table concept(concept_id integer, concept_name text, vocabulary_id text, domain_id text, concept_class_id text, standard_concept text, invalid_reason text)"
        )
        con.executemany(
            "insert into concept values (?,?,?,?,?,?,?)",
            [
                (
                    300001,
                    "Synthetic drug",
                    "Synthetic",
                    "Drug",
                    "Ingredient",
                    "S",
                    None,
                ),
                (
                    300002,
                    "Synthetic condition",
                    "Synthetic",
                    "Condition",
                    "Clinical Finding",
                    "S",
                    None,
                ),
            ],
        )
    config = path / "config.yaml"
    config.write_text(
        f"version: 1\nmcp:\n  transport: stdio\n  r:\n    rscript: /usr/bin/Rscript\n    library: {lib}\nkeeper:\n  vocabulary:\n    search_provider: db\n    database_schema: main\n    concept_table: concept\n"
    )
    env = os.environ.copy()
    env["OMOP_DB_ENGINE"] = f"sqlite:///{db}"
    env["R_LIBS_USER"] = lib
    env["R_PROFILE_USER"] = "/dev/null"
    env["R_ENVIRON_USER"] = "/dev/null"
    mcp = StdioMCPClient(
        StdioMCPClientConfig(
            command="uv",
            args=[
                "run",
                "--project",
                str(root),
                "study-agent-mcp",
                "--config",
                str(config),
            ],
            env=env,
            cwd=str(path),
        )
    )

    class Handler(ACPRequestHandler):
        agent = StudyAgent(mcp_client=mcp)
        mcp_client = mcp
        debug = False

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    r = """pkgload::load_all(Sys.getenv("CIRCE_SHELL_DIR"), quiet=TRUE)
client <- slashOhdsiAcpClient::acp_client(Sys.getenv("CIRCE_TEST_URL"),check=FALSE)
root <- tempfile("circe-e2e-"); dir.create(root); imports <- file.path(root,"imports"); dir.create(imports)
answers <- function(values) { i <- 0L; function(prompt) {i <<- i + 1L; if(i>length(values)) stop(paste("unexpected prompt",prompt)); values[[i]]} }
first <- .studyAgentSlashCreateComputableRoleSelectionFresh("target","New users of Synthetic drug",client,root,imports,TRUE,
 answers(c("circe","","Synthetic drug","Synthetic condition","18","365","180","-365","0","30","0","20","complete","approve scope","later")),function(x) FALSE)
stopifnot(identical(first$action,"retry"))
reviewroot <- file.path(root,"phenotype-make-computable","target","circe-first")
state <- .studyAgentSlashCirceLoadCheckpoint(reviewroot)
frame <- utils::read.csv(state$candidate_csv,colClasses="character",na.strings=character())
stopifnot(nrow(frame)==2L)
frame$selected <- "yes"; frame$excluded <- "no"; frame$descendants <- "no"; frame$mapped <- "no"; utils::write.csv(frame,state$candidate_csv,row.names=FALSE,na="")
second <- .studyAgentSlashCreateComputableRoleSelectionFresh("target","New users of Synthetic drug",client,root,imports,TRUE,
 answers(c("circe","resume","reviewed","approve policies","approve expression","defer")),function(x) FALSE)
stopifnot(identical(second$action,"handled"),file.exists(second$imported[[1]]$cache_path))
final <- .studyAgentSlashCirceLoadCheckpoint(reviewroot); dir <- dirname(attr(final,"checkpoint_path"))
stopifnot(identical(final$stage,"approved"),identical(final$approved$clinical_review,"not_assessed"),identical(final$clinical_review$status,"not_assessed"),identical(final$approved$technical_check$technical_validation,"passed"),identical(final$approved$cohort_execution_authorized,FALSE))
stopifnot(all(file.exists(file.path(dir,c("approved-circe.json","approved-concept-policies.json","reviewed-requirements.json","technical-check.json","attestations.json","approved-candidate-review.csv","clinical-review.json")))))
cat("REAL STDIO MCP + SYNTHETIC VOCABULARY SHELL SMOKE PASSED\\n")"""
    env["CIRCE_TEST_URL"] = f"http://127.0.0.1:{srv.server_port}"
    env["R_LIBS"] = client_lib + os.pathsep + lib
    env["CIRCE_SHELL_DIR"] = shell
    try:
        p = subprocess.run(
            ["Rscript", "--vanilla", "-e", r],
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        print(p.stdout[-2000:], p.stderr[-3000:])
        if p.returncode:
            raise SystemExit(p.returncode)
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join()
        mcp.close()
