import re

from database import scope, visitor


def terms(text):
    return [term for term in re.findall(r"[a-z0-9]+", text.lower()) if len(term) > 2]


def query_string(text):
    found = terms(text)
    if not found:
        return ""
    return " | ".join(found)


def retrieve(db, user, question, project_id=None, limit=6):
    scope(db, user or visitor())
    query = query_string(question)
    if not query:
        return []
    rows = db.execute(
        """
        SELECT id, title, body, source_path, version_label, lesson_id, lesson_version_id,
               project_id, workspace,
               ts_rank(search, to_tsquery('english', %s)) AS rank
        FROM knowledge_chunks
        WHERE approved
          AND search @@ to_tsquery('english', %s)
          AND (%s::bigint IS NULL OR project_id IS NULL OR project_id=%s)
        ORDER BY rank DESC, id
        LIMIT %s
        """,
        (query, query, project_id, project_id, limit),
    ).fetchall()
    if rows:
        return rows
    like = "%" + "%".join(terms(question)[:4]) + "%"
    if like == "%%":
        return []
    return db.execute(
        """
        SELECT id, title, body, source_path, version_label, lesson_id, lesson_version_id,
               project_id, workspace, 0.0 AS rank
        FROM knowledge_chunks
        WHERE approved
          AND (title ILIKE %s OR body ILIKE %s)
          AND (%s::bigint IS NULL OR project_id IS NULL OR project_id=%s)
        ORDER BY id
        LIMIT %s
        """,
        (like, like, project_id, project_id, limit),
    ).fetchall()


def approved_source(db, path):
    return db.execute(
        """
        SELECT id, source_path, version_label, title
        FROM knowledge_chunks
        WHERE approved AND source_path=%s
        """,
        (path,),
    ).fetchone()


def chunk_public(chunk):
    return {
        "id": chunk["id"],
        "title": chunk["title"],
        "body": chunk["body"],
        "source": chunk["source_path"],
        "version": chunk["version_label"],
    }


def index_lesson(db, lesson, version):
    db.execute(
        "DELETE FROM knowledge_chunks WHERE lesson_version_id=%s",
        (version["id"],),
    )
    sections = split_sections(version["title"], version["body"])
    path_root = f"/lessons/{lesson['slug']}"
    for index, (title, body) in enumerate(sections, start=1):
        db.execute(
            """
            INSERT INTO knowledge_chunks(
                workspace, lesson_id, lesson_version_id, title, body,
                source_path, version_label, approved
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (
                lesson["workspace"],
                lesson["id"],
                version["id"],
                title,
                body,
                f"{path_root}#section-{index}",
                f"v{version['version']}",
                version["status"] == "published",
            ),
        )


def index_project(db, project):
    db.execute("DELETE FROM knowledge_chunks WHERE project_id=%s", (project["id"],))
    approved = project["review_status"] == "approved"
    body = "\n".join(
        [
            project["summary"],
            "Skills: " + ", ".join(project["required_skills"]),
            f"Memory: {project['memory_mb']} MB",
            f"Estimated time: {project['estimated_minutes']} minutes",
            "Setup: " + project["setup_steps"],
            "Common problems: " + (project["common_problems"] or "None listed."),
            f"License: {project['license']}",
        ]
    )
    db.execute(
        """
        INSERT INTO knowledge_chunks(
            workspace, lesson_id, project_id, title, body,
            source_path, version_label, approved
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        (
            project["workspace"],
            project["lesson_id"],
            project["id"],
            project["title"],
            body,
            f"/projects/{project['slug']}",
            project["commit_sha"][:12],
            approved,
        ),
    )


def split_sections(title, body):
    parts = re.split(r"\n(?=## )", body.strip())
    sections = []
    for part in parts:
        lines = part.strip().splitlines()
        if not lines:
            continue
        if lines[0].startswith("## "):
            sections.append((lines[0][3:].strip(), "\n".join(lines[1:]).strip() or lines[0]))
        else:
            sections.append((title, part.strip()))
    return sections or [(title, body)]


def withdraw_lesson_chunks(db, lesson_id):
    db.execute(
        "UPDATE knowledge_chunks SET approved=false WHERE lesson_id=%s",
        (lesson_id,),
    )


def withdraw_project_chunks(db, project_id):
    db.execute(
        "UPDATE knowledge_chunks SET approved=false WHERE project_id=%s",
        (project_id,),
    )
