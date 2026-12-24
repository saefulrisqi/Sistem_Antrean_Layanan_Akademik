-- v2 adds cross-module guards without rebuilding tables or changing existing rows.
CREATE TRIGGER valid_transition BEFORE UPDATE OF status ON tickets
WHEN NEW.status<>OLD.status AND NOT (
    (OLD.status='WAITING' AND NEW.status IN ('AI_PROCESSING','CANCELLED')) OR
    (OLD.status='AI_PROCESSING' AND NEW.status IN ('AI_RESPONDED','ESCALATED')) OR
    (OLD.status='AI_RESPONDED' AND NEW.status IN ('COMPLETED','ESCALATED')) OR
    (OLD.status='ESCALATED' AND NEW.status='HUMAN_PROCESSING') OR
    (OLD.status='HUMAN_PROCESSING' AND NEW.status IN ('ESCALATED','COMPLETED')) OR
    (OLD.status='COMPLETED' AND NEW.status='ESCALATED'))
BEGIN SELECT RAISE(ABORT,'INVALID_STATE'); END;
CREATE TRIGGER priority_only_waiting BEFORE UPDATE OF current_priority ON tickets
WHEN OLD.current_priority<>NEW.current_priority AND (OLD.status<>'WAITING' OR NEW.status<>'WAITING')
BEGIN SELECT RAISE(ABORT,'INVALID_STATE'); END;

CREATE TRIGGER release_before_disable BEFORE UPDATE OF is_active,program_code,role_code ON users
WHEN OLD.role_code='OFFICER' AND
    (NEW.is_active=0 OR NEW.program_code<>OLD.program_code OR NEW.role_code<>'OFFICER')
    AND EXISTS(SELECT 1 FROM assignments WHERE officer_id=OLD.user_id AND ended_at IS NULL)
BEGIN SELECT RAISE(ABORT,'INVALID_STATE'); END;

CREATE TRIGGER message_origin BEFORE INSERT ON messages
WHEN NEW.source NOT IN ('USER','OFFICER','AI','TEMPLATE')
    OR (NEW.source='USER' AND NOT EXISTS (
        SELECT 1 FROM tickets WHERE ticket_id=NEW.ticket_id AND user_id=NEW.sender_id
        AND status='HUMAN_PROCESSING'))
    OR (NEW.source='OFFICER' AND NOT EXISTS (
        SELECT 1 FROM assignments WHERE assignment_id=NEW.assignment_id
        AND ticket_id=NEW.ticket_id AND officer_id=NEW.sender_id
        AND started_at IS NOT NULL AND ended_at IS NULL))
    OR (NEW.source IN ('AI','TEMPLATE') AND NOT EXISTS (
        SELECT 1 FROM assignments WHERE assignment_id=NEW.assignment_id AND ended_at IS NULL
        AND ticket_id=NEW.ticket_id AND agent_id IS NOT NULL))
BEGIN SELECT RAISE(ABORT,'INVALID_STATE'); END;

CREATE TRIGGER attachment_owner BEFORE INSERT ON attachments
WHEN NEW.size_bytes<=0 OR NOT EXISTS (
    SELECT 1 FROM tickets WHERE ticket_id=NEW.ticket_id AND user_id=NEW.uploaded_by
    AND status='WAITING')
BEGIN SELECT RAISE(ABORT,'INVALID_STATE'); END;

CREATE INDEX escalation_list ON tickets(status,created_at,ticket_id);
CREATE INDEX assignment_samples ON assignments(outcome,ended_at) WHERE agent_id IS NOT NULL;
CREATE INDEX attachment_ticket ON attachments(ticket_id,created_at);
