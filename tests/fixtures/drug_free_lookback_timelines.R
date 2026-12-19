args <- commandArgs(trailingOnly = TRUE)
if (!requireNamespace("duckdb", quietly = TRUE)) { cat("SKIP: duckdb unavailable\n"); quit(status = 0L) }
library(DBI)
source(args[[1]])
definition <- phenotype_make_computable_definition()
cohort_json <- tempfile(fileext = ".json")
Capr::writeCohort(definition, cohort_json)
expression <- CirceR::cohortExpressionFromJson(paste(readLines(cohort_json, warn = FALSE), collapse = "\n"))
sql <- CirceR::buildCohortQuery(expression, CirceR::createGenerateOptions(generateStats = FALSE))
sql <- SqlRender::render(sql, cdm_database_schema = "main", vocabulary_database_schema = "main", results_database_schema = "main", target_database_schema = "main", target_cohort_table = "cohort", target_cohort_id = 1)
sql <- SqlRender::translate(sql, targetDialect = "duckdb")
con <- dbConnect(duckdb::duckdb(), dbdir = ":memory:")
on.exit(dbDisconnect(con, shutdown = TRUE))
dbExecute(con, "create table concept(concept_id bigint)")
dbExecute(con, "insert into concept values (19073877)")
dbExecute(con, "create table drug_exposure(person_id bigint, drug_exposure_id bigint, drug_concept_id bigint, visit_occurrence_id bigint, days_supply integer, quantity integer, refills integer, drug_exposure_start_date date, drug_exposure_end_date date)")
dbExecute(con, "insert into drug_exposure values
 (1,1,19073877,NULL,1,1,0,'2020-04-10','2020-04-11'),(1,2,19073877,NULL,1,1,0,'2021-02-04','2021-02-05'),(1,3,19073877,NULL,1,1,0,'2022-03-11','2022-03-12'),
 (2,4,19073877,NULL,1,1,0,'2021-02-04','2021-02-05'),(2,5,19073877,NULL,1,1,0,'2022-03-11','2022-03-12'),
 (3,6,19073877,NULL,1,1,0,'2019-12-30','2020-06-01'),(3,7,19073877,NULL,1,1,0,'2021-01-10','2021-01-11'),
 (4,8,19073877,NULL,1,1,0,'2018-05-01','2018-05-02'),(4,9,19073877,NULL,1,1,0,'2021-02-04','2021-02-05'),
 (5,10,19073877,NULL,1,1,0,'2020-01-02','2020-01-03'),(5,11,19073877,NULL,1,1,0,'2021-01-01','2021-01-02'),
 (6,12,19073877,NULL,1,1,0,'2020-12-31','2021-01-01'),(6,13,19073877,NULL,1,1,0,'2021-01-01','2021-01-02'),
 (7,14,19073877,NULL,1,1,0,'2021-01-01','2021-01-02'),(7,15,19073877,NULL,1,1,0,'2021-01-01','2021-01-02')")
dbExecute(con, "create table observation_period(person_id bigint, observation_period_start_date date, observation_period_end_date date)")
dbExecute(con, "insert into observation_period select i,'2020-01-01','2023-01-01' from range(1,8) t(i)")
dbExecute(con, "insert into observation_period values (4,'2018-01-01','2018-12-31')")
dbExecute(con, "create table cohort(cohort_definition_id integer, subject_id bigint, cohort_start_date date, cohort_end_date date)")
for (statement in SqlRender::splitSql(sql)) {
  if (grepl("DELETE FROM qualified_events", statement, fixed = TRUE)) break
  dbExecute(con, statement)
}
rows <- dbGetQuery(con, "select person_id, start_date from qualified_events order by person_id, start_date")
got <- paste(rows$person_id, as.character(rows$start_date), sep = ":")
expected <- c("1:2022-03-11", "2:2021-02-04", if (args[[3]] == "All") "2:2022-03-11", if (args[[2]] == "starts") "3:2021-01-10", "4:2021-02-04", "6:2020-12-31", "7:2021-01-01", if (args[[3]] == "All") "7:2021-01-01")
if (!identical(got, expected)) stop(sprintf("Timeline mismatch: got [%s]; expected [%s]", paste(got, collapse = ", "), paste(expected, collapse = ", ")))
cat("Synthetic timelines passed\n")
