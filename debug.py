import os
from srht.app import app
from srht.common import validate_storage_directory
from srht.config import _cfgi
from manage import apply_migrations

app.static_folder = os.path.join(os.getcwd(), "static")

print(f"Static folder is {app.static_folder}")
validate_storage_directory()
if __name__ == "__main__":
    auto_migrate = os.environ.get("AUTO_MIGRATE_ON_STARTUP", "true").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    if auto_migrate:
        with app.app_context():
            apply_migrations()
    app.run(host="0.0.0.0", port=_cfgi("port"), debug=True)
