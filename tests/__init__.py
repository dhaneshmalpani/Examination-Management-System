import os
import tempfile

# Ensure all tests execute against an isolated temporary database
test_db = os.path.join(tempfile.gettempdir(), "emp_test_isolated.db")
os.environ["DATABASE_URI"] = "sqlite:///" + test_db
