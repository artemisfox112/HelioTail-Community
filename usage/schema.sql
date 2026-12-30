CREATE TABLE IF NOT EXISTS totals (
  day TEXT NOT NULL, version TEXT NOT NULL, metric TEXT NOT NULL,
  total INTEGER NOT NULL CHECK(total>=0),
  PRIMARY KEY(day, version, metric)
) WITHOUT ROWID;
