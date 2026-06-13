# database.py
import sqlite3
from config import get_connection_string, DATABASE_NAME

class DBConnection:
    """Manages the connection lifecycle to the user database."""
    def __init__(self):
        self.conn_str = get_connection_string()
        self.connection = None

    def connect(self):
        """Establishes connection to SQLite file."""
        print(f"Connecting to database at {DATABASE_NAME}...")
        self.connection = sqlite3.connect(DATABASE_NAME)
        return self.connection

    def close(self):
        """Disconnects connection safely."""
        if self.connection:
            self.connection.close()
            print("Database connection closed.")
