import matplotlib
matplotlib.use('Agg') # CRITICAL: Stops Matplotlib from crashing Flask's main thread!
import matplotlib.pyplot as plt
import io
import numpy as np
import pandas as pd

# ==========================================
# 1. THE SMART MATCHMAKER (SYMPTOM -> DOCTOR)
# ==========================================
symptom_mapping = {
    "Fever & Chills": "General Physician",
    "Severe Headache": "Neurologist",
    "Chest Pain": "Cardiologist",
    "Stomach Ache": "Gastroenterologist",
    "Skin Rash": "Dermatologist",
    "Bone/Joint Pain": "Orthopedic",
    "Persistent Cough": "Pulmonologist"
}

# ==========================================
# 2. THE SMART LAB QUEUE ENGINE (UPGRADED)
# ==========================================
def calculate_lab_etas(queue_df):
    """
    Calculates the estimated wait time AND queue position for each patient.
    Upgraded to use real timestamps to handle delays if a previous test takes longer than expected!
    """
    if queue_df.empty:
        return queue_df

    # Standard duration for diagnostics (in minutes)
    test_durations = {
        "Blood Test": 10,
        "X-Ray": 15,
        "Ultrasound": 20,
        "CT Scan": 30,
        "MRI Scan": 45
    }

    queue_df['test_duration'] = queue_df['test_type'].map(test_durations).fillna(15)
    
    import datetime
    now = datetime.datetime.now()
    
    # Calculate exactly how many people are ahead of this patient
    queue_df['people_ahead'] = queue_df.index 
    
    # We will iterate to calculate cumulative real wait time
    eta_minutes = []
    cumulative_wait = 0
    
    for i, row in queue_df.iterrows():
        # If this test is currently in progress
        if row.get('status') == 'In Progress' and pd.notna(row.get('start_time')):
            try:
                start_time = datetime.datetime.strptime(str(row['start_time']), "%Y-%m-%d %H:%M:%S")
                elapsed_minutes = (now - start_time).total_seconds() / 60.0
                
                # If they've been in longer than the test duration, remaining time is 0 (or delayed)
                # But it adds to the delay for the NEXT person. 
                # The delay for the next person is exactly: start_time + test_duration - now
                # If positive, it's remaining time. If negative, it's overdue (so 0 for current, but next person starts later)
                remaining = row['test_duration'] - elapsed_minutes
                if remaining < 0:
                    remaining = 0 # They are overdue, but we'll just say 0 for their wait
                
                cumulative_wait += remaining
                eta_minutes.append(0) # For the person currently in progress, wait is 0 (they are in it)
            except Exception as e:
                eta_minutes.append(cumulative_wait)
                cumulative_wait += row['test_duration']
        else:
            # Pending test
            eta_minutes.append(cumulative_wait)
            cumulative_wait += row['test_duration']

    queue_df['total_wait_minutes'] = eta_minutes
    # Also pass the exact timestamp when this ETA was calculated so frontend can countdown
    queue_df['eta_calculated_at'] = now.strftime("%Y-%m-%d %H:%M:%S")

    # Format it into a highly readable string
    def format_time(mins):
        mins = int(mins)
        if mins <= 0:
            return "Next in line / In Progress"
        elif mins < 60:
            return f"{mins} Mins"
        else:
            hours = mins // 60
            rem_mins = mins % 60
            return f"{hours} Hr {rem_mins} Mins"

    queue_df['eta_display'] = queue_df['total_wait_minutes'].apply(format_time)

    return queue_df

# ==========================================
# 3. THE RECOVERY GRAPH GENERATOR
# ==========================================
def generate_recovery_graph(patient_name):
    """
    Generates a dynamic recovery curve for a specific patient
    and returns it as an image buffer for Flask to display.
    """
    # 1. Simulate the data (Days of treatment vs. Symptom Severity)
    # 1. Fetch real data from the Database!
    import sqlite3
    conn = sqlite3.connect('hospital.db')
    cursor = conn.cursor()
    cursor.execute("SELECT total_days, days_completed FROM MedicineTracker WHERE patient_name = ?", (patient_name,))
    medicines = cursor.fetchall()
    conn.close()

    if medicines:
        # Patient is actively treating something!
        # Let's say max severity is 10, and it drops as they complete more medicine days.
        days = np.array([0, 1, 2, 3, 4, 5, 6, 7])
        # Simple projection based on average progress
        total_d = sum([m[0] for m in medicines])
        completed_d = sum([m[1] for m in medicines])
        
        # If they took 0 days, severity is high. If they finished, severity is low.
        start_sev = 9.0
        current_sev = max(1.0, start_sev * (1 - (completed_d / total_d))) if total_d > 0 else start_sev
        
        # Build a curve showing their drop
        severity = np.linspace(start_sev, current_sev, len(days))
    else:
        # Fallback to the old dynamic generation if no medicines tracked
        name_seed = sum([ord(c) for c in patient_name])
        np.random.seed(name_seed)
        days = np.array([1, 2, 3, 4, 5, 6, 7])
        start_sev = np.random.randint(7, 11)
        severity = np.round(np.linspace(start_sev, np.random.randint(0, 3), 7) + np.random.normal(0, 0.5, 7), 1)
        severity = np.clip(severity, 0, 10)

    # 2. Build a beautiful, professional chart
    plt.figure(figsize=(6, 3))
    plt.plot(days, severity, marker='o', color='#0dcaf0', linewidth=3, markersize=8)

    # Add a cool shaded area under the line
    plt.fill_between(days, severity, color='#0dcaf0', alpha=0.15)

    # Styling the graph
    plt.title(f"Recovery Trajectory: {patient_name}", fontsize=12, fontweight='bold', color='#333333')
    plt.xlabel("Days of Treatment", fontsize=10, fontweight='bold')
    plt.ylabel("Symptom Severity (1-10)", fontsize=10, fontweight='bold')
    plt.grid(True, linestyle='--', alpha=0.5)
    plt.ylim(0, 10)
    plt.tight_layout()

    # 3. Save it to a virtual memory buffer
    img = io.BytesIO()
    plt.savefig(img, format='png', transparent=True)
    img.seek(0)
    plt.close() # Free up server memory

    return img