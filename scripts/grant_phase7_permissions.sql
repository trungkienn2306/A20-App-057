-- Phase 7.3 — Grant the chatbot DB role the permissions it needs to
-- (a) insert audit log rows and (b) update session counters after each turn.
--
-- Run AFTER the 0006 migration creates the chat_audit_logs table.
-- The role name ``chatbot_reader`` matches the read-only role provisioned by
-- the ai-worker DSN.

GRANT INSERT ON chat_audit_logs TO chatbot_reader;
GRANT UPDATE ON chat_sessions   TO chatbot_reader;

-- If the role uses a sequence for the UUID default, also grant usage.
-- Safe to run even when the table defaults to gen_random_uuid().
-- (No-op for UUID defaults; guarded against missing sequence.)
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.sequences
        WHERE sequence_name = 'chat_audit_logs_id_seq'
    ) THEN
        EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE chat_audit_logs_id_seq TO chatbot_reader';
    END IF;
END $$;
