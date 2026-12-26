from fastapi import HTTPException

from database import scope, visitor
from retrieval import index_lesson, index_project, withdraw_lesson_chunks, withdraw_project_chunks


def with_scope(db, user):
    scope(db, user or visitor())


def lesson_card(row):
    return {
        "id": row["id"],
        "slug": row["slug"],
        "title": row["title"],
        "workspace": row["workspace"],
        "version": row["version"],
        "status": row["status"],
        "published_version_id": row["published_version_id"],
    }


def project_card(row):
    count = row["rating_count"] or 0
    average = round(row["rating_sum"] / count, 2) if count else None
    return {
        "id": row["id"],
        "slug": row["slug"],
        "title": row["title"],
        "summary": row["summary"],
        "lesson_id": row["lesson_id"],
        "github_url": row["github_url"],
        "commit_sha": row["commit_sha"],
        "license": row["license"],
        "required_skills": list(row["required_skills"] or []),
        "memory_mb": row["memory_mb"],
        "estimated_minutes": row["estimated_minutes"],
        "setup_steps": row["setup_steps"],
        "review_status": row["review_status"],
        "last_reviewed_at": row["last_reviewed_at"].isoformat()
        if row["last_reviewed_at"]
        else None,
        "average_score": average,
        "vote_count": count,
        "common_problems": row["common_problems"],
    }


def published_lessons(db, user):
    with_scope(db, user)
    return [
        lesson_card(row)
        for row in db.execute(
            """
            SELECT l.id, l.slug, l.title, l.workspace, l.published_version_id,
                   v.version, v.status
            FROM lessons l
            JOIN lesson_versions v ON v.id = l.published_version_id
            WHERE v.status = 'published'
            ORDER BY l.title
            """
        )
    ]


def lesson_by_slug(db, user, slug):
    with_scope(db, user)
    row = db.execute(
        """
        SELECT l.id, l.slug, l.title, l.workspace, l.published_version_id, l.author_id,
               v.id AS version_id, v.version, v.status, v.body, v.title AS version_title
        FROM lessons l
        JOIN lesson_versions v ON v.lesson_id = l.id
        WHERE l.slug=%s AND v.status='published'
        ORDER BY v.version DESC
        LIMIT 1
        """,
        (slug,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Lesson not found")
    projects = [
        project_card(item)
        for item in db.execute(
            "SELECT * FROM projects WHERE lesson_id=%s AND review_status='approved' ORDER BY id",
            (row["id"],),
        )
    ]
    return {
        **lesson_card(row),
        "body": row["body"],
        "version_id": row["version_id"],
        "projects": projects,
    }


def approved_projects(db, user):
    with_scope(db, user)
    return [
        project_card(row)
        for row in db.execute(
            "SELECT * FROM projects WHERE review_status='approved' ORDER BY title"
        )
    ]


def project_by_slug(db, user, slug):
    with_scope(db, user)
    row = db.execute(
        "SELECT * FROM projects WHERE slug=%s AND review_status='approved'",
        (slug,),
    ).fetchone()
    if not row and slug.isdigit():
        row = db.execute(
            "SELECT * FROM projects WHERE id=%s AND review_status='approved'",
            (int(slug),),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Project not found")
    lesson = None
    if row["lesson_id"]:
        lesson = db.execute(
            "SELECT slug, title FROM lessons WHERE id=%s", (row["lesson_id"],)
        ).fetchone()
    return {**project_card(row), "lesson": lesson}


def search(db, user, text):
    with_scope(db, user)
    query = text.strip()
    if len(query) < 2:
        return {"lessons": [], "projects": []}
    like = f"%{query}%"
    lessons = [
        lesson_card(row)
        for row in db.execute(
            """
            SELECT l.id, l.slug, l.title, l.workspace, l.published_version_id,
                   v.version, v.status
            FROM lessons l
            JOIN lesson_versions v ON v.id = l.published_version_id
            WHERE v.status='published' AND (l.title ILIKE %s OR v.body ILIKE %s)
            ORDER BY l.title
            """,
            (like, like),
        )
    ]
    projects = [
        project_card(row)
        for row in db.execute(
            """
            SELECT * FROM projects
            WHERE review_status='approved'
              AND (title ILIKE %s OR summary ILIKE %s OR setup_steps ILIKE %s)
            ORDER BY title
            """,
            (like, like, like),
        )
    ]
    return {"lessons": lessons, "projects": projects}


def save_lesson(db, user, slug):
    with_scope(db, user)
    lesson = db.execute(
        "SELECT id FROM lessons WHERE slug=%s AND published_version_id IS NOT NULL",
        (slug,),
    ).fetchone()
    if not lesson:
        raise HTTPException(404, "Lesson not found")
    db.execute(
        """
        INSERT INTO saved_lessons(account_id, lesson_id, workspace)
        VALUES (%s,%s,%s)
        ON CONFLICT DO NOTHING
        """,
        (user["id"], lesson["id"], user["workspace"]),
    )
    return {"saved": True}


def rate_project(db, user, slug, score):
    with_scope(db, user)
    project = db.execute(
        "SELECT id, rating_sum, rating_count FROM projects WHERE slug=%s AND review_status='approved' FOR UPDATE",
        (slug,),
    ).fetchone()
    if not project:
        raise HTTPException(404, "Project not found")
    previous = db.execute(
        "SELECT score FROM ratings WHERE project_id=%s AND account_id=%s",
        (project["id"], user["id"]),
    ).fetchone()
    db.execute(
        """
        INSERT INTO ratings(project_id, account_id, workspace, score)
        VALUES (%s,%s,%s,%s)
        ON CONFLICT (project_id, account_id)
        DO UPDATE SET score=EXCLUDED.score, updated=now()
        """,
        (project["id"], user["id"], user["workspace"], score),
    )
    scope(db, {"id": 0, "workspace": user["workspace"], "role": "operator"})
    stats = db.execute(
        """
        SELECT coalesce(sum(score),0) AS rating_sum, count(*) AS rating_count
        FROM ratings WHERE project_id=%s
        """,
        (project["id"],),
    ).fetchone()
    db.execute(
        "UPDATE projects SET rating_sum=%s, rating_count=%s WHERE id=%s",
        (stats["rating_sum"], stats["rating_count"], project["id"]),
    )
    scope(db, user)
    count = stats["rating_count"]
    return {
        "score": score,
        "average_score": round(stats["rating_sum"] / count, 2) if count else None,
        "vote_count": count,
        "updated": bool(previous),
    }


def create_report(db, user, kind, body, project_slug=None, lesson_slug=None):
    with_scope(db, user)
    project_id = None
    lesson_id = None
    if project_slug:
        project = db.execute(
            "SELECT id FROM projects WHERE slug=%s", (project_slug,)
        ).fetchone()
        if not project:
            raise HTTPException(404, "Project not found")
        project_id = project["id"]
    if lesson_slug:
        lesson = db.execute(
            "SELECT id FROM lessons WHERE slug=%s", (lesson_slug,)
        ).fetchone()
        if not lesson:
            raise HTTPException(404, "Lesson not found")
        lesson_id = lesson["id"]
    row = db.execute(
        """
        INSERT INTO reports(workspace, account_id, project_id, lesson_id, kind, body)
        VALUES (%s,%s,%s,%s,%s,%s)
        RETURNING id, status, created
        """,
        (user["workspace"], user["id"], project_id, lesson_id, kind, body),
    ).fetchone()
    return {"id": row["id"], "status": row["status"]}


def review_queue(db, user):
    with_scope(db, user)
    lessons = db.execute(
        """
        SELECT l.slug, v.id, v.title, v.version, v.status, v.body
        FROM lesson_versions v
        JOIN lessons l ON l.id = v.lesson_id
        WHERE v.status IN ('draft', 'in_review')
        ORDER BY v.created
        """
    ).fetchall()
    projects = db.execute(
        "SELECT * FROM projects WHERE review_status IN ('draft', 'in_review') ORDER BY created"
    ).fetchall()
    return {
        "lessons": lessons,
        "projects": [project_card(row) | {"id": row["id"], "slug": row["slug"]} for row in projects],
    }


def decide_lesson(db, user, version_id, decision, reason):
    with_scope(db, user)
    version = db.execute(
        "SELECT * FROM lesson_versions WHERE id=%s FOR UPDATE", (version_id,)
    ).fetchone()
    if not version:
        raise HTTPException(404, "Lesson version not found")
    lesson = db.execute(
        "SELECT * FROM lessons WHERE id=%s FOR UPDATE", (version["lesson_id"],)
    ).fetchone()
    status = {
        "approved": "published",
        "rejected": "draft",
        "changes_requested": "draft",
        "withdrawn": "withdrawn",
    }.get(decision)
    if not status:
        raise HTTPException(422, "Invalid request fields")
    db.execute(
        """
        UPDATE lesson_versions
        SET status=%s, reviewed_at=now(), reviewer_id=%s, review_reason=%s
        WHERE id=%s
        """,
        (status, user["id"], reason, version_id),
    )
    version = dict(version)
    version["status"] = status
    if status == "published":
        db.execute(
            "UPDATE lessons SET published_version_id=%s, title=%s WHERE id=%s",
            (version_id, version["title"], lesson["id"]),
        )
        index_lesson(db, lesson, version)
    elif status == "withdrawn":
        db.execute(
            "UPDATE lessons SET published_version_id=NULL WHERE id=%s AND published_version_id=%s",
            (lesson["id"], version_id),
        )
        withdraw_lesson_chunks(db, lesson["id"])
    return {"status": status, "slug": lesson["slug"]}


def decide_project(db, user, slug, decision, reason, appeal_notes=None):
    with_scope(db, user)
    project = db.execute(
        "SELECT * FROM projects WHERE slug=%s FOR UPDATE", (slug,)
    ).fetchone()
    if not project:
        raise HTTPException(404, "Project not found")
    status = {
        "approved": "approved",
        "rejected": "rejected",
        "changes_requested": "draft",
        "withdrawn": "withdrawn",
    }.get(decision)
    if not status:
        raise HTTPException(422, "Invalid request fields")
    db.execute(
        """
        UPDATE projects
        SET review_status=%s, last_reviewed_at=now()
        WHERE id=%s
        """,
        (status, project["id"]),
    )
    db.execute(
        """
        INSERT INTO project_reviews(project_id, reviewer_id, decision, reason, appeal_notes)
        VALUES (%s,%s,%s,%s,%s)
        """,
        (project["id"], user["id"], decision, reason, appeal_notes),
    )
    project = dict(project)
    project["review_status"] = status
    if status == "approved":
        index_project(db, project)
    else:
        withdraw_project_chunks(db, project["id"])
    return {"status": status, "slug": slug}


def moderation_queue(db, user):
    with_scope(db, user)
    return db.execute(
        """
        SELECT r.*, a.username
        FROM reports r
        JOIN accounts a ON a.id = r.account_id
        WHERE r.workspace=%s
        ORDER BY r.created DESC
        """,
        (user["workspace"],),
    ).fetchall()


def resolve_report(db, user, report_id, status, resolution):
    with_scope(db, user)
    row = db.execute(
        """
        UPDATE reports
        SET status=%s, moderator_id=%s, resolution=%s
        WHERE id=%s AND workspace=%s
        RETURNING id, status
        """,
        (status, user["id"], resolution, report_id, user["workspace"]),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Report not found")
    return row


def submit_lesson(db, user, slug, title, body):
    with_scope(db, user)
    lesson = db.execute("SELECT * FROM lessons WHERE slug=%s", (slug,)).fetchone()
    if not lesson:
        lesson = db.execute(
            """
            INSERT INTO lessons(slug, workspace, author_id, title)
            VALUES (%s,%s,%s,%s)
            RETURNING *
            """,
            (slug, user["workspace"], user["id"], title),
        ).fetchone()
    current = db.execute(
        "SELECT coalesce(max(version),0) AS version FROM lesson_versions WHERE lesson_id=%s",
        (lesson["id"],),
    ).fetchone()["version"]
    version = db.execute(
        """
        INSERT INTO lesson_versions(lesson_id, version, title, body, status)
        VALUES (%s,%s,%s,%s,'in_review')
        RETURNING *
        """,
        (lesson["id"], current + 1, title, body),
    ).fetchone()
    return {"slug": slug, "version_id": version["id"], "status": "in_review"}


def submit_project(db, user, payload, meta):
    with_scope(db, user)
    lesson_id = None
    if payload.lesson_slug:
        lesson = db.execute(
            "SELECT id FROM lessons WHERE slug=%s", (payload.lesson_slug,)
        ).fetchone()
        if not lesson:
            raise HTTPException(404, "Lesson not found")
        lesson_id = lesson["id"]
    row = db.execute(
        """
        INSERT INTO projects(
            lesson_id, workspace, owner_id, slug, title, summary, github_url, commit_sha,
            license, required_skills, memory_mb, estimated_minutes, setup_steps,
            review_status, common_problems
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'in_review',%s)
        RETURNING *
        """,
        (
            lesson_id,
            user["workspace"],
            user["id"],
            payload.slug,
            payload.title,
            payload.summary,
            meta["github_url"],
            meta["commit_sha"],
            meta["license"],
            payload.required_skills,
            payload.memory_mb,
            payload.estimated_minutes,
            payload.setup_steps,
            payload.common_problems,
        ),
    ).fetchone()
    return project_card(row)
