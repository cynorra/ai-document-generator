import sys
import os

# Add src directory to python path so we can import modules
project_root = os.path.dirname(os.path.abspath(__file__))
src_path = os.path.join(project_root, 'src')
sys.path.append(src_path)

from services.db_service import get_db_service
from sqlalchemy import text

try:
    print("Attempting to connect to database...")
    db = get_db_service()
    
    # Test connection
    with db.SessionLocal() as session:
        print("Executing test query (SELECT 1)...")
        result = session.execute(text("SELECT 1"))
        val = result.scalar()
        print(f"Query executed successfully! Returned value: {val}")
        
    print("✅ SUCCESS: Backend is successfully connected to the PostgreSQL database!")

except Exception as e:
    print(f"❌ ERROR: Connection failed: {e}")
    # Write error to file for agent to read
    with open("db_test_error_log.txt", "w") as f:
        f.write(str(e))
    sys.exit(1)
