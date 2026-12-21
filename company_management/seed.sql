USE super_admin_dev;
INSERT IGNORE INTO companies(company_id,name) VALUES ('demo','Northwind Studio');
INSERT IGNORE INTO company_settings(company_id,description,email,address,logo,date_format) VALUES ('demo','','owner@example.com','','','ISO');
