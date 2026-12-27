-- Copyright © Devin B. Royal. All Rights Reserved.
-- Compliance Reminder Platform Initial Migration
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS compliance_items (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT, category TEXT DEFAULT 'general', owner_id INTEGER REFERENCES users(id), created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS schedules (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER REFERENCES compliance_items(id), due_date DATE NOT NULL, recurrence TEXT DEFAULT 'none');
CREATE TABLE IF NOT EXISTS completions (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER REFERENCES compliance_items(id), completed_by INTEGER REFERENCES users(id), completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, notes TEXT, evidence_note TEXT);
CREATE TABLE IF NOT EXISTS attachments (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER REFERENCES compliance_items(id), filename TEXT NOT NULL, uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
-- Copyright © Devin B. Royal. All Rights Reserved.
