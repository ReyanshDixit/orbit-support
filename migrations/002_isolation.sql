CREATE FUNCTION visible_ticket(workspace text, customer bigint) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT workspace = current_setting('orbit.tenant', true)
       AND (current_setting('orbit.role', true) = 'staff'
            OR customer::text = current_setting('orbit.account', true))
$$;
ALTER TABLE tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE tickets FORCE ROW LEVEL SECURITY;
CREATE POLICY ticket_scope ON tickets USING (visible_ticket(tenant,owner)) WITH CHECK (visible_ticket(tenant,owner));
ALTER TABLE replies ENABLE ROW LEVEL SECURITY;
ALTER TABLE replies FORCE ROW LEVEL SECURITY;
CREATE POLICY reply_scope ON replies USING (visible_ticket(tenant,owner)) WITH CHECK (visible_ticket(tenant,owner));
