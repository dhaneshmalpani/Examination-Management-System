import os
import tempfile

test_db = os.path.join(tempfile.gettempdir(), "emp_test_isolated.db")
os.environ["DATABASE_URI"] = "sqlite:///" + test_db
