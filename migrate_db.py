import sqlite3

def migrate():
    conn = sqlite3.connect('hospital.db')
    cursor = conn.cursor()
    
    print("Migrating Database...")
    try:
        cursor.execute("ALTER TABLE LabQueue ADD COLUMN status TEXT DEFAULT 'Pending'")
        print("Added status to LabQueue")
    except sqlite3.OperationalError as e:
        print(f"LabQueue already has status: {e}")
        
    try:
        cursor.execute("ALTER TABLE Appointments ADD COLUMN status TEXT DEFAULT 'Scheduled'")
        print("Added status to Appointments")
    except sqlite3.OperationalError as e:
        print(f"Appointments already has status: {e}")
        
    conn.commit()
    conn.close()
    print("Migration complete.")

if __name__ == '__main__':
    migrate()
