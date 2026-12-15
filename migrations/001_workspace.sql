CREATE TABLE courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            code TEXT DEFAULT '',
            color TEXT DEFAULT '#64748b',
            created_at TEXT NOT NULL
        );
CREATE TABLE tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            due_at TEXT,
            status TEXT NOT NULL DEFAULT 'todo',
            source TEXT NOT NULL DEFAULT 'manual',
            source_ref TEXT UNIQUE,
            created_at TEXT NOT NULL
        );
CREATE TABLE materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'other',
            filename TEXT NOT NULL,
            stored_name TEXT NOT NULL UNIQUE,
            mime TEXT DEFAULT 'application/octet-stream',
            size INTEGER NOT NULL DEFAULT 0,
            extracted_text TEXT DEFAULT '',
            uploaded_at TEXT NOT NULL
        );
CREATE TABLE notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'note',
            content TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        );
CREATE TABLE inbox (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            platform TEXT NOT NULL,
            chat_id TEXT NOT NULL,
            chat_title TEXT DEFAULT '',
            sender TEXT DEFAULT '',
            message_id TEXT NOT NULL,
            text TEXT NOT NULL,
            message_at TEXT,
            important INTEGER NOT NULL DEFAULT 0,
            reviewed INTEGER NOT NULL DEFAULT 0,
            raw_json TEXT DEFAULT '{}',
            created_at TEXT NOT NULL,
            UNIQUE(platform, chat_id, message_id)
        );
CREATE TABLE settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
CREATE TABLE course_resources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'resource',
            url TEXT NOT NULL,
            source_ref TEXT NOT NULL UNIQUE,
            updated_at TEXT NOT NULL
        );
CREATE TABLE task_attachments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            source_ref TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL
        );
CREATE TABLE schedule_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
            day_of_week INTEGER NOT NULL CHECK(day_of_week BETWEEN 0 AND 6),
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            instructor TEXT DEFAULT '',
            location TEXT DEFAULT '',
            session_type TEXT NOT NULL DEFAULT 'normal',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );
CREATE TABLE calendar_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            starts_at TEXT NOT NULL,
            ends_at TEXT NOT NULL,
            location TEXT DEFAULT '',
            recurrence TEXT NOT NULL DEFAULT 'none',
            recurrence_until TEXT,
            color TEXT DEFAULT '#8b80f8',
            created_at TEXT NOT NULL
        );
CREATE TABLE task_reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            due_at TEXT NOT NULL,
            days_before INTEGER NOT NULL,
            reminder_date TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL,
            read_at TEXT,
            desktop_sent_at TEXT,
            UNIQUE(task_id, due_at, days_before, reminder_date)
        );
CREATE TABLE food_menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_ref TEXT NOT NULL UNIQUE,
            service_date TEXT NOT NULL,
            meal_type TEXT NOT NULL CHECK(meal_type IN ('lunch','dinner')),
            restaurant_key TEXT NOT NULL,
            restaurant_name TEXT NOT NULL,
            meal_site TEXT DEFAULT '',
            restaurant_id TEXT NOT NULL,
            food_name TEXT NOT NULL,
            price_value INTEGER NOT NULL DEFAULT 0,
            price_label TEXT DEFAULT '',
            is_reserved INTEGER NOT NULL DEFAULT 0,
            is_selectable INTEGER NOT NULL DEFAULT 0,
            synced_at TEXT NOT NULL,
            reservation_id TEXT DEFAULT '',
            data_precount INTEGER DEFAULT 0,
            data_food_options TEXT DEFAULT '',
            diet_food_id TEXT DEFAULT '',
            person_group_id TEXT DEFAULT '',
            wallet_id TEXT DEFAULT '1'
        );
CREATE TABLE food_selections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_date TEXT NOT NULL,
            meal_type TEXT NOT NULL CHECK(meal_type IN ('lunch','dinner')),
            item_ref TEXT NOT NULL,
            restaurant_key TEXT NOT NULL,
            restaurant_name TEXT NOT NULL,
            meal_site TEXT DEFAULT '',
            food_name TEXT NOT NULL,
            price_value INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'planned' CHECK(status IN ('planned','reserved')),
            is_official_reserved INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            registration_message TEXT DEFAULT '',
            registered_at TEXT DEFAULT '',
            UNIQUE(service_date, meal_type)
        );
CREATE TABLE food_changes (
            service_date TEXT NOT NULL, meal_type TEXT NOT NULL,
            original_ref TEXT NOT NULL, item_ref TEXT NOT NULL,
            food_name TEXT NOT NULL, restaurant_name TEXT NOT NULL, price_value INTEGER NOT NULL,
            PRIMARY KEY(service_date,meal_type)
        );
CREATE TABLE food_sync_status (
            restaurant_key TEXT PRIMARY KEY,
            synced_at TEXT NOT NULL,
            range_start TEXT DEFAULT '',
            range_end TEXT DEFAULT '',
            menu_count INTEGER NOT NULL DEFAULT 0,
            error TEXT DEFAULT ''
        );
CREATE INDEX idx_calendar_events_start ON calendar_events(starts_at);
CREATE INDEX idx_tasks_due ON tasks(due_at);
CREATE INDEX idx_task_attachments_task ON task_attachments(task_id);
CREATE INDEX idx_inbox_new ON inbox(reviewed, message_at);
CREATE INDEX idx_food_menu_date ON food_menu_items(service_date, meal_type);
CREATE INDEX idx_food_menu_vendor ON food_menu_items(restaurant_key, service_date);
CREATE INDEX idx_food_selections_date ON food_selections(service_date, meal_type);
CREATE UNIQUE INDEX idx_tasks_source_ref ON tasks(source_ref);
CREATE UNIQUE INDEX idx_course_resources_source_ref ON course_resources(source_ref);
CREATE UNIQUE INDEX idx_task_attachments_source_ref ON task_attachments(source_ref);
CREATE UNIQUE INDEX idx_food_menu_source_ref ON food_menu_items(source_ref);
CREATE UNIQUE INDEX idx_food_selection_unique_meal ON food_selections(service_date, meal_type);
CREATE UNIQUE INDEX idx_task_reminders_unique ON task_reminders(task_id, due_at, days_before, reminder_date);
INSERT INTO settings(key,value) VALUES('reminder_offsets','7,3,1,0');
