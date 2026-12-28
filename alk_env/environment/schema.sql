CREATE TABLE passages (
  passage_id TEXT PRIMARY KEY,
  doc_id TEXT NOT NULL,
  title TEXT NOT NULL,
  page INTEGER NOT NULL,
  paragraph INTEGER NOT NULL,
  text TEXT NOT NULL
);

CREATE TABLE tasks (
  task_id TEXT PRIMARY KEY,
  tier TEXT NOT NULL,
  title TEXT NOT NULL,
  instruction TEXT NOT NULL,
  pass_threshold REAL NOT NULL
);

CREATE TABLE claims (
  claim_id TEXT PRIMARY KEY,
  task_id TEXT NOT NULL,
  idx INTEGER NOT NULL,
  text TEXT NOT NULL,
  citations TEXT NOT NULL
);

CREATE TABLE decisions (
  claim_id TEXT PRIMARY KEY,
  task_id TEXT NOT NULL,
  verdict TEXT NOT NULL,
  codes TEXT NOT NULL DEFAULT '[]',
  quote TEXT NOT NULL DEFAULT '',
  evidence_passage_id TEXT NOT NULL DEFAULT '',
  quote_sha256 TEXT NOT NULL DEFAULT '',
  revision INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE environment_policy (
  name TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
