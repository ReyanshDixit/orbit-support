from database import provision, scope
from retrieval import index_lesson, index_project

LESSON_BODY = """A large language model, or LLM, learns patterns from text. It uses those patterns to predict what may come next in a sentence.

## Tokens and prediction
The model reads tokens, which are pieces of words. At each step it estimates the next token. That prediction is how a chatbot continues a reply.

## Running on a CPU
You can run this chatbot without a graphics card. Choose CPU mode in the settings. A graphics card is optional. The project needs 2048 MB of memory and about 45 minutes.

## Missing packages
If the program stops because a small piece of software is missing, install the packages listed in the project setup steps with pip. Then run the chatbot again.

## Asking for help
If the guide does not answer the question, a student can send a private ticket to the workspace support team. Moderators handle broken links and unsafe content. Support agents handle setup problems.
"""

SETUP = """Install Python 3.12.
Create a virtual environment.
Run pip install -r requirements.txt.
Start the chatbot with python chatbot.py --cpu.
"""


def operator(db):
    scope(db, {"id": 0, "workspace": "", "role": "operator"})


def ensure_account(db, workspace, username, role, password):
    exists = db.execute(
        "SELECT id FROM accounts WHERE workspace=%s AND username=%s",
        (workspace, username),
    ).fetchone()
    if not exists:
        provision(db, workspace, username, role, password)


def seed_demo(db, password):
    operator(db)
    for workspace, name in (("northridge", "Northridge College"), ("lakeside", "Lakeside College")):
        db.execute(
            """
            INSERT INTO workspaces(slug, name) VALUES(%s,%s)
            ON CONFLICT (slug) DO UPDATE SET name=EXCLUDED.name
            """,
            (workspace, name),
        )
        for username, role in (
            ("asha", "student"),
            ("reviewer", "reviewer"),
            ("agent", "support_agent"),
            ("moderator", "moderator"),
        ):
            ensure_account(db, workspace, username, role, password)
    operator(db)
    lesson = db.execute(
        "SELECT * FROM lessons WHERE slug=%s", ("how-a-language-model-works",)
    ).fetchone()
    if not lesson:
        author = db.execute(
            "SELECT id FROM accounts WHERE workspace='northridge' AND username='reviewer'"
        ).fetchone()
        lesson = db.execute(
            """
            INSERT INTO lessons(slug, workspace, author_id, title)
            VALUES ('how-a-language-model-works', NULL, %s, 'How a language model works')
            RETURNING *
            """,
            (author["id"],),
        ).fetchone()
        version = db.execute(
            """
            INSERT INTO lesson_versions(lesson_id, version, title, body, status, reviewed_at)
            VALUES (%s, 1, 'How a language model works', %s, 'published', now())
            RETURNING *
            """,
            (lesson["id"], LESSON_BODY),
        ).fetchone()
        db.execute(
            "UPDATE lessons SET published_version_id=%s WHERE id=%s",
            (version["id"], lesson["id"]),
        )
        lesson = db.execute(
            "SELECT * FROM lessons WHERE id=%s", (lesson["id"],)
        ).fetchone()
        index_lesson(db, lesson, version)
    withdrawn = db.execute(
        "SELECT id FROM lessons WHERE slug='withdrawn-lab-notes'"
    ).fetchone()
    if not withdrawn:
        author = db.execute(
            "SELECT id FROM accounts WHERE workspace='northridge' AND username='reviewer'"
        ).fetchone()
        lesson_row = db.execute(
            """
            INSERT INTO lessons(slug, workspace, author_id, title)
            VALUES ('withdrawn-lab-notes', NULL, %s, 'Withdrawn lab notes')
            RETURNING *
            """,
            (author["id"],),
        ).fetchone()
        version = db.execute(
            """
            INSERT INTO lesson_versions(lesson_id, version, title, body, status, reviewed_at)
            VALUES (%s, 1, 'Withdrawn lab notes',
                    'Secret GPU cluster instructions that must never appear in search.',
                    'withdrawn', now())
            RETURNING *
            """,
            (lesson_row["id"],),
        ).fetchone()
        db.execute(
            """
            INSERT INTO knowledge_chunks(
                lesson_id, lesson_version_id, title, body, source_path, version_label, approved
            ) VALUES (%s,%s,%s,%s,%s,%s,false)
            """,
            (
                lesson_row["id"],
                version["id"],
                "Withdrawn lab notes",
                "Secret GPU cluster instructions that must never appear in search.",
                "/lessons/withdrawn-lab-notes#section-1",
                "v1",
            ),
        )
    project = db.execute(
        "SELECT * FROM projects WHERE slug='first-chatbot'"
    ).fetchone()
    if not project:
        owner = db.execute(
            "SELECT id FROM accounts WHERE workspace='northridge' AND username='asha'"
        ).fetchone()
        lesson = db.execute(
            "SELECT id FROM lessons WHERE slug='how-a-language-model-works'"
        ).fetchone()
        reviewer = db.execute(
            "SELECT id FROM accounts WHERE workspace='northridge' AND username='reviewer'"
        ).fetchone()
        project = db.execute(
            """
            INSERT INTO projects(
                lesson_id, workspace, owner_id, slug, title, summary, github_url, commit_sha,
                license, required_skills, memory_mb, estimated_minutes, setup_steps,
                review_status, last_reviewed_at, common_problems
            ) VALUES (
                %s, NULL, %s, 'first-chatbot', 'First chatbot',
                'Build a small chatbot that continues a sentence from a prompt.',
                'https://github.com/example/first-chatbot',
                'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',
                'MIT', ARRAY['Python','command line'], 2048, 45, %s,
                'approved', now(),
                'The program stops when a package is missing. Install the setup requirements, then retry.'
            )
            RETURNING *
            """,
            (lesson["id"], owner["id"], SETUP),
        ).fetchone()
        db.execute(
            """
            INSERT INTO project_reviews(project_id, reviewer_id, decision, reason)
            VALUES (%s,%s,'approved','License allows sharing and the setup steps match the lesson.')
            """,
            (project["id"], reviewer["id"]),
        )
        index_project(db, project)
    return True
