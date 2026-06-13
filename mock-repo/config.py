# config.py
# Application configuration settings

DATABASE_NAME = "users_db.sqlite"
PORT = 8080
DEBUG_MODE = True
SECRET_KEY = "super_secret_onboarding_key"

def get_connection_string():
    """Returns sqlite connection URL."""
    return f"sqlite:///{DATABASE_NAME}"
