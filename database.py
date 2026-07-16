
import sqlite3
import os

DB_FILE = 'hydrafs.db'

def get_db_connection():
    """Create and return a database connection"""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def create_schema():
    """Create the necessary tables if they don't exist"""
    if os.path.exists(DB_FILE):
        return

    print("Creating database schema...")
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Datanodes table
    cursor.execute("""
    CREATE TABLE datanodes (
        id TEXT PRIMARY KEY,
        ip TEXT NOT NULL,
        port INTEGER NOT NULL,
        available_space INTEGER NOT NULL,
        registered_at TEXT NOT NULL
    )
    """)
    
    # Files table
    cursor.execute("""
    CREATE TABLE files (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        filename TEXT NOT NULL UNIQUE,
        filesize INTEGER NOT NULL,
        upload_time TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending'  -- pending, completed, failed
    )
    """)
    
    # Chunks table
    cursor.execute("""
    CREATE TABLE chunks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chunk_id TEXT NOT NULL UNIQUE,
        file_id INTEGER NOT NULL,
        datanode_id TEXT NOT NULL,
        sequence_order INTEGER NOT NULL,
        size INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending', -- pending, completed
        FOREIGN KEY (file_id) REFERENCES files (id),
        FOREIGN KEY (datanode_id) REFERENCES datanodes (id)
    )
    """)
    
    conn.commit()
    conn.close()
    print("Database schema created.")

if __name__ == '__main__':
    create_schema()
