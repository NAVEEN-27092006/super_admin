ALTER TABLE company_administrators ADD COLUMN IF NOT EXISTS id VARCHAR(36) NULL;
UPDATE company_administrators SET id=company_id WHERE id IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS admin_identity ON company_administrators(company_id,id);
ALTER TABLE company_administrators ADD COLUMN IF NOT EXISTS email VARCHAR(254) NULL;
CREATE UNIQUE INDEX IF NOT EXISTS admin_email ON company_administrators(email);
ALTER TABLE company_administrators ADD COLUMN IF NOT EXISTS full_name VARCHAR(120) NULL;
ALTER TABLE company_administrators ADD COLUMN IF NOT EXISTS email_verified INT NOT NULL DEFAULT 0;
ALTER TABLE company_administrators ADD COLUMN IF NOT EXISTS is_owner INT NOT NULL DEFAULT 1;
ALTER TABLE companies ADD COLUMN IF NOT EXISTS approved_operations TEXT NULL;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS is_owner INT NOT NULL DEFAULT 0;
ALTER TABLE invitations ADD COLUMN IF NOT EXISTS operation_ids TEXT NULL;
ALTER TABLE company_settings ADD COLUMN IF NOT EXISTS timezone VARCHAR(80) NULL;
ALTER TABLE company_settings ADD COLUMN IF NOT EXISTS subscription TEXT NULL;
CREATE TABLE IF NOT EXISTS user_sessions (
  id VARCHAR(36) PRIMARY KEY,
  company_id VARCHAR(36) NOT NULL,
  admin_id VARCHAR(36) NOT NULL,
  token_hash CHAR(64) NOT NULL UNIQUE,
  remember_me INT NOT NULL,
  expires_at DATETIME NOT NULL,
  revoked_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (company_id,admin_id) REFERENCES company_administrators(company_id,id)
);
CREATE TABLE IF NOT EXISTS email_verification_tokens (
  id VARCHAR(36) PRIMARY KEY,
  company_id VARCHAR(36) NOT NULL,
  admin_id VARCHAR(36) NOT NULL,
  token_hash CHAR(64) NOT NULL UNIQUE,
  expires_at DATETIME NOT NULL,
  used_at DATETIME NULL,
  FOREIGN KEY (company_id,admin_id) REFERENCES company_administrators(company_id,id)
);
CREATE TABLE IF NOT EXISTS password_reset_tokens (
  id VARCHAR(36) PRIMARY KEY,
  company_id VARCHAR(36) NOT NULL,
  admin_id VARCHAR(36) NOT NULL,
  token_hash CHAR(64) NOT NULL UNIQUE,
  expires_at DATETIME NOT NULL,
  used_at DATETIME NULL,
  FOREIGN KEY (company_id,admin_id) REFERENCES company_administrators(company_id,id)
);
CREATE TABLE IF NOT EXISTS audit_logs (
  id VARCHAR(36) PRIMARY KEY,
  company_id VARCHAR(36) NOT NULL,
  actor_id VARCHAR(36) NOT NULL,
  action VARCHAR(80) NOT NULL,
  resource VARCHAR(80) NOT NULL,
  operation_id VARCHAR(160) NULL,
  status VARCHAR(24) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (company_id) REFERENCES companies(company_id)
);
CREATE INDEX IF NOT EXISTS company_audit_time ON audit_logs(company_id,created_at);
ALTER TABLE invitations ADD COLUMN IF NOT EXISTS invite_token_hash CHAR(64) NULL;
CREATE UNIQUE INDEX IF NOT EXISTS invitation_token ON invitations(invite_token_hash);
ALTER TABLE employees ADD COLUMN IF NOT EXISTS salt VARBINARY(16) NULL;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS password_hash VARBINARY(32) NULL;
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS target_id VARCHAR(36) NULL;
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS employee_id VARCHAR(36) NULL;
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS group_ids TEXT NULL;
CREATE INDEX IF NOT EXISTS audit_employee ON audit_logs(company_id,employee_id,created_at);
