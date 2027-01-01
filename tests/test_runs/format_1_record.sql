-- What the tool of format 1, before it kept file times, wrote for one red run of 90 seconds of a suite "old".
-- Taken once from a real run on a fictitious project: never regenerate it with the current tool.
PRAGMA user_version = 1;
CREATE TABLE failing_test (suite_run_id INTEGER, test TEXT, exception TEXT);
CREATE TABLE "pass" (id TEXT PRIMARY KEY, project TEXT, launcher TEXT, kind TEXT, "trigger" TEXT, ticket TEXT, branch TEXT, commit_id TEXT, changes TEXT, sandbox TEXT, pid INTEGER, pid_started TEXT, started INTEGER, seconds REAL, result TEXT, not_recorded INTEGER, waited_seconds REAL);
INSERT INTO "pass" VALUES('p1','demo','other',NULL,NULL,NULL,'feature-a','f5e45e93b4cf1763c5b1c770bc636eeb23450c66','none',NULL,NULL,NULL,1798712559,NULL,NULL,NULL,NULL);
CREATE TABLE suite_run (id INTEGER PRIMARY KEY, pass_id TEXT, suite TEXT, attempt INTEGER, pid INTEGER, pid_started TEXT, started INTEGER, seconds REAL, result TEXT, cause TEXT, cause_before TEXT, code INTEGER, time_limit INTEGER, parallel INTEGER, tests INTEGER, skipped INTEGER, silent_seconds INTEGER, test_in_progress TEXT, test_seconds REAL, interpreter TEXT, measured TEXT, other_passes INTEGER, load_start REAL, load_end REAL, cores INTEGER, output_file TEXT);
INSERT INTO "suite_run" VALUES(1,'p1','old',1,NULL,NULL,1798712469,90.0,'red','unknown',NULL,1,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'suite',0,NULL,4.55,14,NULL);
