import os
import zipfile

def create_submission_zip():
    base_dir = os.path.abspath(os.path.dirname(__file__))
    zip_filename = "examination_management_portal_submission.zip"
    zip_path = os.path.join(base_dir, zip_filename)

    excluded_dirs = {".git", ".venv", "__pycache__", ".pytest_cache", ".vscode", "instance", "docs"}
    excluded_files = {".DS_Store", zip_filename, "package_submission.py"}

    folder_name = "Examination Management System"

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(base_dir):
            dirs[:] = [d for d in dirs if d not in excluded_dirs]
            for file in files:
                if file in excluded_files or file.endswith(".pyc") or file.endswith(".swp"):
                    continue
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, base_dir)
                archive_path = os.path.join(folder_name, rel_path)
                zf.write(full_path, archive_path)

    print(f"Successfully generated: {zip_path}")
    print(f"Archive size: {os.path.getsize(zip_path) / 1024:.2f} KB")

if __name__ == "__main__":
    create_submission_zip()
