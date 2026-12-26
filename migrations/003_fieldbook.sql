ALTER TABLE tenants RENAME TO workspaces;
ALTER TABLE workspaces ADD COLUMN name text;
UPDATE workspaces SET name = slug WHERE name IS NULL;
ALTER TABLE workspaces ALTER COLUMN name SET NOT NULL;
ALTER TABLE workspaces ADD COLUMN ai_request_limit integer NOT NULL DEFAULT 200;
ALTER TABLE workspaces ADD COLUMN ai_request_count integer NOT NULL DEFAULT 0;

ALTER TABLE accounts DROP CONSTRAINT accounts_role_check;
UPDATE accounts SET role = 'student' WHERE role = 'customer';
UPDATE accounts SET role = 'support_agent' WHERE role = 'staff';
ALTER TABLE accounts ADD CONSTRAINT accounts_role_check
    CHECK (role IN ('student', 'reviewer', 'support_agent', 'moderator'));
ALTER TABLE accounts RENAME COLUMN tenant TO workspace;

DROP POLICY ticket_scope ON tickets;
DROP POLICY reply_scope ON replies;
DROP FUNCTION visible_ticket(text, bigint);

ALTER TABLE tickets RENAME COLUMN tenant TO workspace;
ALTER TABLE tickets RENAME COLUMN owner TO account_id;
ALTER TABLE tickets ADD COLUMN project_id bigint;
ALTER TABLE tickets ADD COLUMN idempotency_key text;
ALTER TABLE tickets ADD COLUMN assigned_to bigint;
ALTER TABLE tickets ADD COLUMN category text;
ALTER TABLE tickets DROP CONSTRAINT tickets_status_check;
ALTER TABLE tickets ADD CONSTRAINT tickets_status_check
    CHECK (status IN ('open', 'assigned', 'answered', 'solved', 'closed'));
ALTER TABLE tickets ADD CONSTRAINT tickets_idempotency UNIQUE (account_id, idempotency_key);

ALTER TABLE replies RENAME TO ticket_replies;
ALTER TABLE ticket_replies RENAME COLUMN tenant TO workspace;
ALTER TABLE ticket_replies RENAME COLUMN owner TO account_id;

CREATE TABLE lessons (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slug text NOT NULL UNIQUE,
    workspace text REFERENCES workspaces(slug),
    author_id bigint REFERENCES accounts(id),
    title text NOT NULL,
    published_version_id bigint,
    created timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE lesson_versions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lesson_id bigint NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
    version integer NOT NULL,
    title text NOT NULL,
    body text NOT NULL,
    status text NOT NULL CHECK (status IN ('draft', 'in_review', 'published', 'withdrawn')),
    created timestamptz NOT NULL DEFAULT now(),
    reviewed_at timestamptz,
    reviewer_id bigint REFERENCES accounts(id),
    review_reason text,
    UNIQUE (lesson_id, version)
);
ALTER TABLE lessons
    ADD CONSTRAINT lessons_published_version
    FOREIGN KEY (published_version_id) REFERENCES lesson_versions(id);

CREATE TABLE projects (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lesson_id bigint REFERENCES lessons(id),
    workspace text REFERENCES workspaces(slug),
    owner_id bigint REFERENCES accounts(id),
    slug text NOT NULL UNIQUE,
    title text NOT NULL,
    summary text NOT NULL,
    github_url text NOT NULL,
    commit_sha text NOT NULL,
    license text NOT NULL,
    required_skills text[] NOT NULL DEFAULT '{}',
    memory_mb integer NOT NULL CHECK (memory_mb > 0),
    estimated_minutes integer NOT NULL CHECK (estimated_minutes > 0),
    setup_steps text NOT NULL,
    review_status text NOT NULL CHECK (
        review_status IN ('draft', 'in_review', 'approved', 'rejected', 'withdrawn')
    ),
    last_reviewed_at timestamptz,
    rating_sum integer NOT NULL DEFAULT 0,
    rating_count integer NOT NULL DEFAULT 0,
    common_problems text NOT NULL DEFAULT '',
    created timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE tickets
    ADD CONSTRAINT tickets_project FOREIGN KEY (project_id) REFERENCES projects(id);

CREATE TABLE project_reviews (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    reviewer_id bigint NOT NULL REFERENCES accounts(id),
    decision text NOT NULL CHECK (decision IN ('approved', 'rejected', 'changes_requested', 'withdrawn')),
    reason text NOT NULL,
    appeal_notes text,
    created timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE ratings (
    project_id bigint NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    account_id bigint NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    workspace text NOT NULL REFERENCES workspaces(slug),
    score integer NOT NULL CHECK (score BETWEEN 1 AND 5),
    updated timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (project_id, account_id)
);

CREATE TABLE reports (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace text NOT NULL REFERENCES workspaces(slug),
    account_id bigint NOT NULL REFERENCES accounts(id),
    project_id bigint REFERENCES projects(id),
    lesson_id bigint REFERENCES lessons(id),
    kind text NOT NULL CHECK (kind IN ('broken_link', 'unsafe_content', 'other')),
    body text NOT NULL,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved', 'dismissed')),
    moderator_id bigint REFERENCES accounts(id),
    resolution text,
    created timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX report_queue ON reports(workspace, status, created DESC);

CREATE TABLE saved_lessons (
    account_id bigint NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    lesson_id bigint NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
    workspace text NOT NULL REFERENCES workspaces(slug),
    created timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, lesson_id)
);

CREATE TABLE knowledge_chunks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace text REFERENCES workspaces(slug),
    lesson_id bigint REFERENCES lessons(id) ON DELETE CASCADE,
    lesson_version_id bigint REFERENCES lesson_versions(id) ON DELETE CASCADE,
    project_id bigint REFERENCES projects(id) ON DELETE CASCADE,
    title text NOT NULL,
    body text NOT NULL,
    source_path text NOT NULL,
    version_label text NOT NULL,
    approved boolean NOT NULL DEFAULT false,
    search tsvector GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(title, '') || ' ' || coalesce(body, ''))
    ) STORED
);
CREATE INDEX knowledge_search ON knowledge_chunks USING gin(search);
CREATE INDEX knowledge_visibility ON knowledge_chunks(approved, workspace);

CREATE FUNCTION orbit_role() RETURNS text
LANGUAGE sql STABLE AS $$
    SELECT coalesce(nullif(current_setting('orbit.role', true), ''), 'visitor')
$$;
CREATE FUNCTION orbit_workspace() RETURNS text
LANGUAGE sql STABLE AS $$
    SELECT coalesce(current_setting('orbit.workspace', true), '')
$$;
CREATE FUNCTION orbit_account() RETURNS text
LANGUAGE sql STABLE AS $$
    SELECT coalesce(current_setting('orbit.account', true), '')
$$;
CREATE FUNCTION visible_ticket(workspace text, account bigint) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT workspace = orbit_workspace()
       AND (
            orbit_role() IN ('support_agent', 'moderator')
            OR account::text = orbit_account()
       )
$$;
CREATE FUNCTION staff_catalog() RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT orbit_role() IN ('reviewer', 'moderator', 'support_agent')
$$;

ALTER TABLE tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE tickets FORCE ROW LEVEL SECURITY;
CREATE POLICY ticket_scope ON tickets
    USING (visible_ticket(workspace, account_id))
    WITH CHECK (visible_ticket(workspace, account_id));

ALTER TABLE ticket_replies ENABLE ROW LEVEL SECURITY;
ALTER TABLE ticket_replies FORCE ROW LEVEL SECURITY;
CREATE POLICY reply_scope ON ticket_replies
    USING (visible_ticket(workspace, account_id))
    WITH CHECK (visible_ticket(workspace, account_id));

ALTER TABLE ratings ENABLE ROW LEVEL SECURITY;
ALTER TABLE ratings FORCE ROW LEVEL SECURITY;
CREATE POLICY rating_scope ON ratings
    USING (
        account_id::text = orbit_account()
        OR orbit_role() IN ('reviewer', 'moderator', 'support_agent', 'operator')
    )
    WITH CHECK (
        account_id::text = orbit_account()
        AND workspace = orbit_workspace()
        AND orbit_role() = 'student'
    );

ALTER TABLE reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE reports FORCE ROW LEVEL SECURITY;
CREATE POLICY report_scope ON reports
    USING (
        account_id::text = orbit_account()
        OR (workspace = orbit_workspace() AND orbit_role() = 'moderator')
    )
    WITH CHECK (
        account_id::text = orbit_account()
        AND workspace = orbit_workspace()
    );

ALTER TABLE saved_lessons ENABLE ROW LEVEL SECURITY;
ALTER TABLE saved_lessons FORCE ROW LEVEL SECURITY;
CREATE POLICY saved_scope ON saved_lessons
    USING (account_id::text = orbit_account())
    WITH CHECK (account_id::text = orbit_account() AND workspace = orbit_workspace());

ALTER TABLE lessons ENABLE ROW LEVEL SECURITY;
ALTER TABLE lessons FORCE ROW LEVEL SECURITY;
CREATE POLICY lesson_read ON lessons FOR SELECT
    USING (
        published_version_id IS NOT NULL
        OR staff_catalog()
        OR author_id::text = orbit_account()
        OR orbit_role() = 'operator'
    );
CREATE POLICY lesson_write ON lessons FOR ALL
    USING (staff_catalog() OR author_id::text = orbit_account() OR orbit_role() = 'operator')
    WITH CHECK (staff_catalog() OR author_id::text = orbit_account() OR orbit_role() = 'operator');

ALTER TABLE lesson_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE lesson_versions FORCE ROW LEVEL SECURITY;
CREATE POLICY lesson_version_read ON lesson_versions FOR SELECT
    USING (
        status = 'published'
        OR staff_catalog()
        OR orbit_role() = 'operator'
        OR EXISTS (
            SELECT 1 FROM lessons l
            WHERE l.id = lesson_id AND l.author_id::text = orbit_account()
        )
    );
CREATE POLICY lesson_version_write ON lesson_versions FOR ALL
    USING (
        staff_catalog()
        OR orbit_role() = 'operator'
        OR EXISTS (
            SELECT 1 FROM lessons l
            WHERE l.id = lesson_id AND l.author_id::text = orbit_account()
        )
    )
    WITH CHECK (
        staff_catalog()
        OR orbit_role() = 'operator'
        OR EXISTS (
            SELECT 1 FROM lessons l
            WHERE l.id = lesson_id AND l.author_id::text = orbit_account()
        )
    );

ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE projects FORCE ROW LEVEL SECURITY;
CREATE POLICY project_read ON projects FOR SELECT
    USING (
        review_status = 'approved'
        OR staff_catalog()
        OR owner_id::text = orbit_account()
        OR orbit_role() = 'operator'
    );
CREATE POLICY project_write ON projects FOR ALL
    USING (staff_catalog() OR owner_id::text = orbit_account() OR orbit_role() = 'operator')
    WITH CHECK (staff_catalog() OR owner_id::text = orbit_account() OR orbit_role() = 'operator');
CREATE POLICY project_rating_stats ON projects FOR UPDATE
    USING (review_status = 'approved' AND orbit_role() IN ('student', 'operator'))
    WITH CHECK (review_status = 'approved' AND orbit_role() IN ('student', 'operator'));

ALTER TABLE project_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE project_reviews FORCE ROW LEVEL SECURITY;
CREATE POLICY project_review_read ON project_reviews FOR SELECT
    USING (staff_catalog() OR orbit_role() = 'operator');
CREATE POLICY project_review_write ON project_reviews FOR ALL
    USING (orbit_role() IN ('reviewer', 'moderator', 'operator'))
    WITH CHECK (orbit_role() IN ('reviewer', 'moderator', 'operator'));

ALTER TABLE knowledge_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_chunks FORCE ROW LEVEL SECURITY;
CREATE POLICY chunk_read ON knowledge_chunks FOR SELECT
    USING (
        (
            approved
            AND (workspace IS NULL OR workspace = orbit_workspace())
        )
        OR staff_catalog()
        OR orbit_role() = 'operator'
    );
CREATE POLICY chunk_write ON knowledge_chunks FOR ALL
    USING (staff_catalog() OR orbit_role() = 'operator')
    WITH CHECK (staff_catalog() OR orbit_role() = 'operator');
