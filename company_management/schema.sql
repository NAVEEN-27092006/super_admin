CREATE DATABASE IF NOT EXISTS super_admin_dev;
USE super_admin_dev;
CREATE TABLE IF NOT EXISTS `companies` (
  company_id VARCHAR(36) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  name VARCHAR(120) NOT NULL,
  PRIMARY KEY(company_id)
);
CREATE TABLE IF NOT EXISTS `company_settings` (
  company_id VARCHAR(36) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  description TEXT NOT NULL, email VARCHAR(254) NOT NULL, address TEXT NOT NULL, logo VARCHAR(500) NOT NULL, date_format VARCHAR(16) NOT NULL,
  PRIMARY KEY(company_id),
  FOREIGN KEY(company_id) REFERENCES companies(company_id)
);
CREATE TABLE IF NOT EXISTS `employees` (
  company_id VARCHAR(36) NOT NULL,
  id VARCHAR(36) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  name VARCHAR(120) NOT NULL, email VARCHAR(254) NOT NULL, status VARCHAR(16) NOT NULL, restricted INT NOT NULL DEFAULT 0, UNIQUE(company_id,email),
  PRIMARY KEY(company_id,id),
  FOREIGN KEY(company_id) REFERENCES companies(company_id)
);
CREATE TABLE IF NOT EXISTS `groups` (
  company_id VARCHAR(36) NOT NULL,
  id VARCHAR(36) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  name VARCHAR(120) NOT NULL, UNIQUE(company_id,name),
  PRIMARY KEY(company_id,id),
  FOREIGN KEY(company_id) REFERENCES companies(company_id)
);
CREATE TABLE IF NOT EXISTS `invitations` (
  company_id VARCHAR(36) NOT NULL,
  id VARCHAR(36) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  email VARCHAR(254) NOT NULL, pending_email VARCHAR(254), status VARCHAR(16) NOT NULL, expires_at DATETIME NOT NULL, UNIQUE(company_id,pending_email),
  PRIMARY KEY(company_id,id),
  FOREIGN KEY(company_id) REFERENCES companies(company_id)
);
CREATE TABLE IF NOT EXISTS `employee_groups` (
  company_id VARCHAR(36) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  employee_id VARCHAR(36) NOT NULL,
  group_id VARCHAR(36) NOT NULL,
  PRIMARY KEY(company_id,employee_id,group_id),
  FOREIGN KEY(company_id,employee_id) REFERENCES `employees`(company_id,id),
  FOREIGN KEY(company_id,group_id) REFERENCES `groups`(company_id,id)
);
CREATE TABLE IF NOT EXISTS `invitation_groups` (
  company_id VARCHAR(36) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  invitation_id VARCHAR(36) NOT NULL,
  group_id VARCHAR(36) NOT NULL,
  PRIMARY KEY(company_id,invitation_id,group_id),
  FOREIGN KEY(company_id,invitation_id) REFERENCES `invitations`(company_id,id),
  FOREIGN KEY(company_id,group_id) REFERENCES `groups`(company_id,id)
);
CREATE TABLE IF NOT EXISTS `group_permissions` (
  company_id VARCHAR(36) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  group_id VARCHAR(36) NOT NULL,
  resource_id VARCHAR(80) NOT NULL,
  operation_id VARCHAR(80) NOT NULL,
  PRIMARY KEY(company_id,group_id,resource_id,operation_id),
  FOREIGN KEY(company_id,group_id) REFERENCES `groups`(company_id,id)
);
CREATE TABLE IF NOT EXISTS `employee_permission_restrictions` (
  company_id VARCHAR(36) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  employee_id VARCHAR(36) NOT NULL,
  resource_id VARCHAR(80) NOT NULL,
  operation_id VARCHAR(80) NOT NULL,
  PRIMARY KEY(company_id,employee_id,resource_id,operation_id),
  FOREIGN KEY(company_id,employee_id) REFERENCES `employees`(company_id,id)
);
CREATE INDEX IF NOT EXISTS employee_status ON employees(company_id,status);
CREATE INDEX IF NOT EXISTS members ON employee_groups(company_id,group_id);
CREATE INDEX IF NOT EXISTS expiry ON invitations(company_id,status,expires_at);
CREATE INDEX IF NOT EXISTS invited_groups ON invitation_groups(company_id,group_id);
