import sqlite3

def migrate():
    conn = sqlite3.connect('hospital.db')
    cursor = conn.cursor()
    
    print("Migrating Database for Phase 2...")
    
    # 1. Add joined_at and start_time to LabQueue
    try:
        cursor.execute("ALTER TABLE LabQueue ADD COLUMN joined_at TIMESTAMP DEFAULT '2026-05-21 00:00:00'")
        print("Added joined_at to LabQueue")
    except sqlite3.OperationalError as e:
        print(f"LabQueue already has joined_at: {e}")
        
    try:
        cursor.execute("ALTER TABLE LabQueue ADD COLUMN start_time TIMESTAMP")
        print("Added start_time to LabQueue")
    except sqlite3.OperationalError as e:
        print(f"LabQueue already has start_time: {e}")
        
    conn.commit()
    conn.close()
    print("Migration complete.")

if __name__ == '__main__':
    migrate()
