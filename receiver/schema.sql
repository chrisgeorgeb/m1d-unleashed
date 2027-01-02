-- Only totals, and for each different fault the log messages of one report. There is no column for an address, a name or a time of day.
-- printers: which faults came with the random number that a printer picked. Fault '' is any report
CREATE TABLE IF NOT EXISTS faults (id TEXT PRIMARY KEY, cause TEXT NOT NULL, step TEXT, error TEXT, places TEXT NOT NULL,
  first TEXT NOT NULL, last TEXT NOT NULL, reports INTEGER NOT NULL DEFAULT 0, issue INTEGER, shown INTEGER NOT NULL DEFAULT 0,
  log TEXT NOT NULL DEFAULT '[]', log_version TEXT NOT NULL DEFAULT '') WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS seen (id TEXT NOT NULL, day TEXT NOT NULL, version TEXT NOT NULL, firmware TEXT NOT NULL,
  places TEXT NOT NULL, reports INTEGER NOT NULL, times INTEGER NOT NULL,
  PRIMARY KEY (id, day, version, firmware, places)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS counts (day TEXT NOT NULL, version TEXT NOT NULL, name TEXT NOT NULL, n INTEGER NOT NULL,
  PRIMARY KEY (day, version, name)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS printers (number TEXT NOT NULL, fault TEXT NOT NULL, last TEXT NOT NULL, PRIMARY KEY (number, fault)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS printers_fault ON printers (fault);
CREATE TABLE IF NOT EXISTS notes (name TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
-- logs: what an owner sent with a touch on Send. summary can be read at once, body is all of it, packed with gzip. secret lets that printer delete it
CREATE TABLE IF NOT EXISTS logs (code TEXT PRIMARY KEY, day TEXT NOT NULL, version TEXT NOT NULL, secret TEXT NOT NULL, summary TEXT NOT NULL, body BLOB NOT NULL);
CREATE INDEX IF NOT EXISTS logs_day ON logs (day);
