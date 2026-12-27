# Compliance Reminder

Created by Devin B. Royal

Copyright © 2026 Devin B. Royal. All Rights Reserved.

## Proprietary source snapshot

This repository contains proprietary JAVA1KIND™ source code created by Devin B. Royal. Publication of this source does not grant a licence to use, copy, modify, distribute, or create derivative works, except where a separate licence file in this repository expressly grants those rights.

Repository visibility at publication: **public**.

### Included source components

- `.` — source component `portfolio-completion-20261211/MS08-COMPLIANCE-REMINDER` (33 files)

Runtime state, credentials, private keys, environment files, dependency directories, databases, logs, backups, and generated build caches were excluded from this snapshot.

---

## Project README

# Copyright © 2026 Devin B. Royal. All Rights Reserved.
# Compliance Reminder Platform (J1K-MS-CRP-008)

White-label micro-SaaS (included in the White-Label Micro-SaaS Collection).
Track compliance items with due dates and optional recurrence
(weekly/monthly/quarterly/yearly — completing a recurring item schedules the
next occurrence), mark completions with evidence notes and file attachments
(10 MB cap, stored under the data directory), edit/delete items, and review
an audit report (completions, last completed, next due, overdue/open status).
The dashboard counts only open (not-yet-completed) schedules as overdue or
due soon. All forms are CSRF-protected; the app binds 127.0.0.1 by default
(HOST env widens it).

Honest scope: reminders are dashboard-only — no email/SMS notifications are
sent. It helps track obligations; it is not legal or regulatory advice.

## Run (no Docker required)
```bash
./install.sh   # venv under ~/.java1kind/J1K-MS-CRP-008 (DATA_DIR overridable)
./start.sh     # http://127.0.0.1:5108 (PORT overridable)
```
First run creates the administrator account at `/setup`. Set BRAND_NAME for
white-label branding.

## Tests
```bash
python -m pytest tests/ -q
```

# Copyright © 2026 Devin B. Royal. All Rights Reserved.

---

Created by Devin B. Royal

Copyright © 2026 Devin B. Royal. All Rights Reserved.
