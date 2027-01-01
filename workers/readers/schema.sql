CREATE TABLE submissions (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('memory', 'improve')),
  reason TEXT CHECK (reason IN ('wrong', 'source', 'missing')),
  story TEXT NOT NULL,
  message TEXT NOT NULL,
  public_text TEXT,
  name TEXT,
  place TEXT,
  email TEXT,
  link TEXT,
  flags TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting', 'approved', 'done')),
  created_at TEXT NOT NULL,
  decided_at TEXT
);
CREATE INDEX by_story ON submissions (story, kind, status);
CREATE INDEX by_status ON submissions (status, created_at);

CREATE TABLE senders (
  sender TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX by_sender ON senders (sender, created_at);
