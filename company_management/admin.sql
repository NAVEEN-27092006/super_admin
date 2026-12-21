CREATE TABLE IF NOT EXISTS company_administrators (
  company_id VARCHAR(36) NOT NULL PRIMARY KEY,
  username VARCHAR(80) NOT NULL,
  salt VARBINARY(16) NOT NULL,
  password_hash VARBINARY(32) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (company_id) REFERENCES companies(company_id)
);
