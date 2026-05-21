"""Remove duplicated _session_factory() from 13 service files."""
import re

files = [
    r"d:\project\yj\server\app\services\analytics_repository.py",
    r"d:\project\yj\server\app\services\channel_feed_repository.py",
    r"d:\project\yj\server\app\services\channel_feed_service.py",
    r"d:\project\yj\server\app\services\character_tools.py",
    r"d:\project\yj\server\app\services\character_runtime.py",
    r"d:\project\yj\server\app\services\npc_definition_repository.py",
    r"d:\project\yj\server\app\services\npc_definition_service.py",
    r"d:\project\yj\server\app\services\recommendation_service.py",
    r"d:\project\yj\server\app\services\shake_service.py",
    r"d:\project\yj\server\app\services\user_profile_service.py",
    r"d:\project\yj\server\app\services\scheduled_action_repository.py",
    r"d:\project\yj\server\app\services\discovery_tracking_repository.py",
    r"d:\project\yj\server\app\services\admin_channel_service.py",
]

factory_pattern = re.compile(
    r"\n\ndef _session_factory\(\):\n"
    r"    current_factory = db_core\.session_factory\n"
    r"    if current_factory is None:\n"
    r"        db_core\.init_db\(\)\n"
    r"        current_factory = db_core\.session_factory\n"
    r"    if current_factory is None:\n"
    r'        raise RuntimeError\("Database session factory is not initialized\."\)\n'
    r"    return current_factory\n",
    re.MULTILINE,
)

for filepath in files:
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    if not factory_pattern.search(content):
        print(f"SKIP (pattern not found): {filepath}")
        continue

    new_content = factory_pattern.sub("\n", content)
    new_content = new_content.replace("_session_factory()", "db_core.get_session_factory()")

    if "from app.core import db as db_core" not in new_content:
        if "from app.core" not in new_content:
            new_content = "from app.core import db as db_core\n" + new_content

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(new_content)

    print(f"OK: {filepath}")
