"""Quick DB check script."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

from src.core.config import get_settings
s = get_settings()
db_url = s.database_url.replace("postgresql+asyncpg://", "postgresql://")
print("DB URL:", db_url[:50], "...")

from langchain_community.utilities import SQLDatabase
db = SQLDatabase.from_uri(db_url)
print("Tables:", db.get_usable_table_names())
print("documents:", db.run("SELECT COUNT(*) FROM documents"))
print("document_types:", db.run("SELECT COUNT(*) FROM document_types"))
print("departments:", db.run("SELECT COUNT(*) FROM departments"))
print("users:", db.run("SELECT COUNT(*) FROM users"))

# Check row filter issue — what does staff see?
print("\nDocuments with dept_id=1:")
print(db.run("SELECT COUNT(*) FROM documents WHERE dept_id = '00000000-0000-0000-0000-000000000001'"))
print("\nAll dept_ids in documents:")
print(db.run("SELECT DISTINCT dept_id FROM documents LIMIT 5"))
