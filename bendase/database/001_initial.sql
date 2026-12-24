-- Schema v1. Migrator wraps this script and PRAGMA user_version in one transaction.
CREATE TABLE roles (
    role_code TEXT PRIMARY KEY CHECK (role_code IN ('STUDENT','LECTURER','OFFICER','ADMIN')),
    label TEXT NOT NULL
) STRICT;
CREATE TABLE users (
    user_id INTEGER PRIMARY KEY,
    role_code TEXT NOT NULL REFERENCES roles,
    login_id TEXT NOT NULL UNIQUE CHECK (length(trim(login_id))>0),
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL CHECK (length(password_hash)>0),
    program_code TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))
) STRICT;
CREATE TABLE categories (
    category_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))
) STRICT;
CREATE TABLE services (
    service_id INTEGER PRIMARY KEY,
    category_id INTEGER NOT NULL REFERENCES categories,
    role_code TEXT NOT NULL REFERENCES roles CHECK (role_code IN ('STUDENT','LECTURER')),
    name TEXT NOT NULL,
    default_priority TEXT NOT NULL CHECK (default_priority IN ('LOW','MEDIUM','HIGH')),
    spm_minutes INTEGER NOT NULL CHECK (spm_minutes>0),
    difficulty TEXT NOT NULL,
    success_criteria TEXT NOT NULL,
    form_schema TEXT NOT NULL CHECK (json_valid(form_schema) AND json_type(form_schema)='array'),
    requires_officer INTEGER NOT NULL DEFAULT 0 CHECK (requires_officer IN (0,1)),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))
) STRICT;
CREATE TABLE knowledge_base (
    kb_id INTEGER PRIMARY KEY,
    service_id INTEGER NOT NULL REFERENCES services,
    title TEXT NOT NULL,
    source_ref TEXT NOT NULL,
    content TEXT NOT NULL,
    answer_template TEXT,
    revision INTEGER NOT NULL CHECK (revision>0),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    UNIQUE(service_id,source_ref,revision)
) STRICT;
CREATE TRIGGER immutable_revision BEFORE UPDATE OF service_id,title,source_ref,content,answer_template,revision ON knowledge_base
BEGIN SELECT RAISE(ABORT,'FIXED_REVISION'); END;

CREATE TABLE tickets (
    ticket_id INTEGER PRIMARY KEY,
    ticket_number TEXT NOT NULL UNIQUE CHECK (ticket_number GLOB '[ABC][0-9][0-9][0-9]*'
        AND substr(ticket_number,2) NOT GLOB '*[^0-9]*'),
    user_id INTEGER NOT NULL REFERENCES users,
    service_id INTEGER NOT NULL REFERENCES services,
    program_code TEXT NOT NULL,
    description TEXT NOT NULL,
    form_data TEXT NOT NULL CHECK (json_valid(form_data) AND json_type(form_data)='object'),
    initial_priority TEXT NOT NULL CHECK (initial_priority IN ('LOW','MEDIUM','HIGH')),
    current_priority TEXT NOT NULL CHECK (current_priority IN ('LOW','MEDIUM','HIGH')),
    status TEXT NOT NULL CHECK (status IN ('WAITING','AI_PROCESSING','AI_RESPONDED',
        'ESCALATED','HUMAN_PROCESSING','COMPLETED','CANCELLED')),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version>0),
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    cancelled_at TEXT,
    UNIQUE(ticket_id,user_id),
    CHECK (substr(ticket_number,1,1)=CASE initial_priority WHEN 'HIGH' THEN 'A' WHEN 'MEDIUM' THEN 'B' ELSE 'C' END)
) STRICT;
CREATE INDEX user_tickets ON tickets(user_id,status,service_id);
CREATE INDEX priority_tickets ON tickets(status,current_priority);
CREATE UNIQUE INDEX one_active_service ON tickets(user_id,service_id)
    WHERE status NOT IN ('COMPLETED','CANCELLED');
CREATE TRIGGER freeze_service BEFORE UPDATE OF category_id,role_code ON services
WHEN (NEW.category_id<>OLD.category_id OR NEW.role_code<>OLD.role_code)
    AND EXISTS (SELECT 1 FROM tickets WHERE service_id=OLD.service_id)
BEGIN SELECT RAISE(ABORT,'SERVICE_IN_USE'); END;
CREATE TRIGGER fixed_ticket BEFORE UPDATE OF ticket_number,initial_priority,user_id,service_id,program_code ON tickets
WHEN NEW.ticket_number<>OLD.ticket_number OR NEW.initial_priority<>OLD.initial_priority
    OR NEW.user_id<>OLD.user_id OR NEW.service_id<>OLD.service_id OR NEW.program_code<>OLD.program_code
BEGIN SELECT RAISE(ABORT,'FIXED_TICKET'); END;
CREATE TRIGGER version_check BEFORE UPDATE OF status,current_priority ON tickets
WHEN (OLD.status<>NEW.status OR OLD.current_priority<>NEW.current_priority) AND NEW.version<>OLD.version+1
BEGIN SELECT RAISE(ABORT,'STALE_VERSION'); END;
CREATE TRIGGER quota_insert BEFORE INSERT ON tickets
WHEN NEW.status NOT IN ('COMPLETED','CANCELLED') AND
    (SELECT count(*) FROM tickets WHERE user_id=NEW.user_id AND status NOT IN ('COMPLETED','CANCELLED'))>=3
BEGIN SELECT RAISE(ABORT,'QUOTA_FULL'); END;
CREATE TRIGGER quota_reopen BEFORE UPDATE OF status ON tickets
WHEN OLD.status IN ('COMPLETED','CANCELLED') AND NEW.status NOT IN ('COMPLETED','CANCELLED') AND
    (SELECT count(*) FROM tickets WHERE user_id=NEW.user_id AND status NOT IN ('COMPLETED','CANCELLED'))>=3
BEGIN SELECT RAISE(ABORT,'QUOTA_FULL'); END;
CREATE TABLE queues (
    ticket_id INTEGER PRIMARY KEY REFERENCES tickets,
    queue_entered_at TEXT NOT NULL,
    aging_started_at TEXT NOT NULL,
    entry_seq INTEGER NOT NULL UNIQUE CHECK (entry_seq>0),
    estimated_wait INTEGER CHECK (estimated_wait>=0)
) STRICT;
CREATE INDEX aging ON queues(aging_started_at);
CREATE TRIGGER only_waiting BEFORE INSERT ON queues
WHEN (SELECT status FROM tickets WHERE ticket_id=NEW.ticket_id)<>'WAITING'
BEGIN SELECT RAISE(ABORT,'INVALID_STATE'); END;

CREATE TABLE ai_agents (
    agent_id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    home_priority TEXT NOT NULL CHECK (home_priority IN ('LOW','MEDIUM','HIGH')),
    status TEXT NOT NULL CHECK (status IN ('AVAILABLE','BUSY','INACTIVE','ERROR')),
    enabled INTEGER NOT NULL CHECK (enabled IN (0,1))
) STRICT;
CREATE TABLE assignments (
    assignment_id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets,
    agent_id INTEGER REFERENCES ai_agents,
    officer_id INTEGER REFERENCES users,
    assigned_at TEXT NOT NULL,
    started_at TEXT,
    ended_at TEXT,
    outcome TEXT,
    reason TEXT,
    CHECK ((agent_id IS NULL)<>(officer_id IS NULL)),
    UNIQUE(assignment_id,ticket_id)
) STRICT;
CREATE UNIQUE INDEX open_ticket ON assignments(ticket_id) WHERE ended_at IS NULL;
CREATE UNIQUE INDEX open_agent ON assignments(agent_id) WHERE ended_at IS NULL AND agent_id IS NOT NULL;
CREATE INDEX officer_tasks ON assignments(officer_id,ended_at);
CREATE TRIGGER check_officer BEFORE INSERT ON assignments
WHEN NEW.officer_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM users u JOIN tickets t ON t.ticket_id=NEW.ticket_id
    WHERE u.user_id=NEW.officer_id AND u.role_code='OFFICER'
    AND (NEW.ended_at IS NOT NULL OR (u.is_active=1 AND u.program_code=t.program_code)))
BEGIN SELECT RAISE(ABORT,'INVALID_OFFICER'); END;
CREATE TRIGGER fixed_assignment BEFORE UPDATE OF agent_id,officer_id,ticket_id ON assignments
WHEN NEW.agent_id IS NOT OLD.agent_id OR NEW.officer_id IS NOT OLD.officer_id OR NEW.ticket_id<>OLD.ticket_id
BEGIN SELECT RAISE(ABORT,'FIXED_ASSIGNMENT'); END;
CREATE TRIGGER check_agent BEFORE INSERT ON assignments
WHEN NEW.agent_id IS NOT NULL AND NEW.ended_at IS NULL
    AND NOT EXISTS (SELECT 1 FROM ai_agents WHERE agent_id=NEW.agent_id AND enabled=1 AND status IN ('AVAILABLE','BUSY'))
BEGIN SELECT RAISE(ABORT,'INVALID_AGENT'); END;
CREATE TRIGGER finish_disabled AFTER UPDATE OF ended_at ON assignments
WHEN NEW.ended_at IS NOT NULL AND OLD.ended_at IS NULL AND NEW.agent_id IS NOT NULL
BEGIN UPDATE ai_agents SET status='INACTIVE' WHERE agent_id=NEW.agent_id AND enabled=0; END;
CREATE TRIGGER keep_disabled AFTER UPDATE OF status ON ai_agents
WHEN NEW.status='AVAILABLE' AND NEW.enabled=0
BEGIN UPDATE ai_agents SET status='INACTIVE' WHERE agent_id=NEW.agent_id; END;

CREATE TABLE operational_hours (
    schedule_id INTEGER PRIMARY KEY,
    weekday INTEGER CHECK (weekday BETWEEN 1 AND 7),
    specific_date TEXT CHECK (date(specific_date) IS specific_date),
    opens_at TEXT,
    closes_at TEXT,
    is_closed INTEGER NOT NULL CHECK (is_closed IN (0,1)),
    updated_by INTEGER NOT NULL REFERENCES users,
    CHECK ((weekday IS NULL)<>(specific_date IS NULL)),
    CHECK ((is_closed=1 AND opens_at IS NULL AND closes_at IS NULL) OR
        (is_closed=0 AND opens_at IS NOT NULL AND closes_at IS NOT NULL AND opens_at<closes_at
        AND time(opens_at) IS NOT NULL AND time(closes_at) IS NOT NULL))
) STRICT;
CREATE TRIGGER no_overlap_insert BEFORE INSERT ON operational_hours
WHEN EXISTS (SELECT 1 FROM operational_hours WHERE weekday IS NEW.weekday AND specific_date IS NEW.specific_date
    AND (is_closed OR NEW.is_closed OR (opens_at<NEW.closes_at AND closes_at>NEW.opens_at)))
BEGIN SELECT RAISE(ABORT,'SCHEDULE_OVERLAP'); END;
CREATE TRIGGER no_overlap_update BEFORE UPDATE ON operational_hours
WHEN EXISTS (SELECT 1 FROM operational_hours WHERE schedule_id<>OLD.schedule_id
    AND weekday IS NEW.weekday AND specific_date IS NEW.specific_date
    AND (is_closed OR NEW.is_closed OR (opens_at<NEW.closes_at AND closes_at>NEW.opens_at)))
BEGIN SELECT RAISE(ABORT,'SCHEDULE_OVERLAP'); END;
CREATE TABLE settings (
    setting_key TEXT PRIMARY KEY,
    setting_value TEXT NOT NULL CHECK (json_valid(setting_value)),
    updated_by INTEGER NOT NULL REFERENCES users,
    updated_at TEXT NOT NULL
) STRICT;
CREATE TABLE messages (
    message_id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets,
    sender_id INTEGER REFERENCES users,
    assignment_id INTEGER REFERENCES assignments,
    kb_id INTEGER REFERENCES knowledge_base,
    source TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(assignment_id,ticket_id) REFERENCES assignments(assignment_id,ticket_id),
    CHECK ((source IN ('AI','TEMPLATE') AND sender_id IS NULL AND assignment_id IS NOT NULL AND kb_id IS NOT NULL)
        OR (source NOT IN ('AI','TEMPLATE') AND sender_id IS NOT NULL AND kb_id IS NULL))
) STRICT;
CREATE UNIQUE INDEX one_answer ON messages(ticket_id) WHERE source IN ('AI','TEMPLATE');
CREATE INDEX conversation ON messages(ticket_id,created_at);
CREATE TRIGGER check_answer BEFORE INSERT ON messages
WHEN NEW.source IN ('AI','TEMPLATE') AND NOT EXISTS (
    SELECT 1 FROM tickets t JOIN knowledge_base k ON k.service_id=t.service_id
    JOIN assignments a ON a.ticket_id=t.ticket_id WHERE t.ticket_id=NEW.ticket_id
    AND k.kb_id=NEW.kb_id AND k.is_active=1 AND a.assignment_id=NEW.assignment_id AND a.agent_id IS NOT NULL)
BEGIN SELECT RAISE(ABORT,'INVALID_REFERENCE'); END;
CREATE TABLE attachments (
    attachment_id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets,
    uploaded_by INTEGER NOT NULL REFERENCES users,
    storage_key TEXT NOT NULL UNIQUE,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL CHECK (size_bytes>=0),
    created_at TEXT NOT NULL
) STRICT;
CREATE TABLE notifications (
    notification_id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users,
    ticket_id INTEGER NOT NULL REFERENCES tickets,
    event_type TEXT NOT NULL,
    created_at TEXT NOT NULL,
    read_at TEXT
) STRICT;
CREATE INDEX inbox ON notifications(user_id,created_at);
CREATE TABLE ratings (
    ticket_id INTEGER PRIMARY KEY REFERENCES tickets,
    user_id INTEGER NOT NULL REFERENCES users,
    score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
    comment TEXT,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(ticket_id,user_id) REFERENCES tickets(ticket_id,user_id)
) STRICT;
CREATE TABLE activity_logs (
    log_id INTEGER PRIMARY KEY,
    actor_id INTEGER REFERENCES users,
    ticket_id INTEGER REFERENCES tickets,
    action TEXT NOT NULL,
    changes TEXT NOT NULL CHECK (json_valid(changes) AND json_type(changes)='object'),
    created_at TEXT NOT NULL
) STRICT;
CREATE INDEX history ON activity_logs(ticket_id,created_at);
CREATE INDEX actor_history ON activity_logs(actor_id,created_at);

-- References must remain valid even when a module bypasses the HTTP layer.
CREATE TRIGGER valid_applicant BEFORE INSERT ON tickets
WHEN NOT EXISTS (SELECT 1 FROM users u JOIN services s ON s.role_code=u.role_code
    WHERE u.user_id=NEW.user_id AND s.service_id=NEW.service_id)
BEGIN SELECT RAISE(ABORT,'INVALID_APPLICANT'); END;
CREATE TRIGGER schedule_admin_insert BEFORE INSERT ON operational_hours
WHEN (SELECT role_code FROM users WHERE user_id=NEW.updated_by)<>'ADMIN'
BEGIN SELECT RAISE(ABORT,'ADMIN_REQUIRED'); END;
CREATE TRIGGER schedule_admin_update BEFORE UPDATE ON operational_hours
WHEN (SELECT role_code FROM users WHERE user_id=NEW.updated_by)<>'ADMIN'
BEGIN SELECT RAISE(ABORT,'ADMIN_REQUIRED'); END;
CREATE TRIGGER settings_admin_insert BEFORE INSERT ON settings
WHEN (SELECT role_code FROM users WHERE user_id=NEW.updated_by)<>'ADMIN'
BEGIN SELECT RAISE(ABORT,'ADMIN_REQUIRED'); END;
CREATE TRIGGER settings_admin_update BEFORE UPDATE ON settings
WHEN (SELECT role_code FROM users WHERE user_id=NEW.updated_by)<>'ADMIN'
BEGIN SELECT RAISE(ABORT,'ADMIN_REQUIRED'); END;
