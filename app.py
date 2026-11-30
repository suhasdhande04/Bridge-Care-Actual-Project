from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import pandas as pd

# Importing Suhas's Analytics Engine


app = Flask(__name__)
# ==========================================
# THE TRAFFIC COP (Root URL Redirect)
# ==========================================
@app.route('/')
def home():
    from flask import redirect, url_for, session
    # If they are already logged in, send them straight to the dashboard
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    # Otherwise, send them to the login screen
    return redirect(url_for('login'))
# A secret key is required by Flask to keep login sessions secure
app.secret_key = "bridgecare_super_secret" 

# --- HELPER FUNCTION: Get DB Connection ---
def get_db_connection():
    conn = sqlite3.connect('hospital.db')
    conn.row_factory = sqlite3.Row
    return conn

# ==========================================
# SHIVAM'S DOMAIN: AUTHENTICATION ROUTES
# ==========================================

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role'] # 'Doctor' or 'Patient'
        
        conn = get_db_connection()
        
        # Check if the username is already taken
        existing_user = conn.execute('SELECT * FROM Users WHERE username = ?', (username,)).fetchone()
        
        if existing_user:
            from flask import flash # Make sure flash is imported at the top of your file!
            flash('That username is already taken! Try another one.', 'danger')
        else:
            # Save the brand new user to the database!
            conn.execute('INSERT INTO Users (username, password, role) VALUES (?, ?, ?)', (username, password, role))
            conn.commit()
            conn.close()
            
            from flask import flash
            flash('Account created successfully! You can now log in.', 'success')
            from flask import redirect, url_for
            return redirect(url_for('login'))
            
        conn.close()
        
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        # Check the database to see if the user exists
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM Users WHERE username = ? AND password = ?', (username, password)).fetchone()
        conn.close()
        
        if user:
            # Login successful! Save their identity in the session
            from flask import session, redirect, url_for
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            return redirect(url_for('dashboard'))
        else:
            from flask import flash
            flash('Invalid credentials. Please try again!', 'danger')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    from flask import session, redirect, url_for
    session.clear() # Wipe the session clean
    return redirect(url_for('login'))

# ==========================================
# PHASE 5: THE LIVE DOCTOR DASHBOARD
# ==========================================
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db_connection()
    role = session['role']
    username = session['username']

    if role == 'Lab Technician':
        return redirect(url_for('lab_dashboard'))
        
    elif role == 'Doctor':
        # Get pending appointments
        my_patients = conn.execute('SELECT rowid as id, * FROM Appointments WHERE doctor_name = ? AND status = "Scheduled" ORDER BY id', (username,)).fetchall()
        # Get history
        history = conn.execute('SELECT rowid as id, * FROM Appointments WHERE doctor_name = ? AND status = "Completed" ORDER BY id DESC', (username,)).fetchall()
        
        # We can still fetch the pending lab queue for the side panel
        import pandas as pd
        queue_df = pd.read_sql("SELECT rowid as id, patient_name, test_type, status, joined_at, start_time FROM LabQueue WHERE status != 'Completed'", conn)
        from analytics_engine import calculate_lab_etas
        processed_queue = calculate_lab_etas(queue_df).to_dict(orient='records')
        
        conn.close()
        return render_template('dashboard.html', 
                               current_user=username, 
                               patients=my_patients,
                               history=history,
                               lab_queue=processed_queue)
                               
    elif role == 'Patient':
        # Find this specific patient's medical record
        patient_record = conn.execute('SELECT * FROM Patients WHERE name = ?', (username,)).fetchone()
        # Fetch their appointment history
        history = conn.execute('SELECT rowid as id, * FROM Appointments WHERE patient_name = ? AND status = "Completed" ORDER BY id DESC', (username,)).fetchall()
        conn.close()
        
        return render_template('patient_dashboard.html', 
                               current_user=username,
                               record=patient_record,
                               history=history)
# ==========================================
# PHASE 4: GAMIFIED MEDICINE TRACKER
# ==========================================
@app.route('/health_profile', methods=['GET', 'POST'])
def health_profile():
    # Security: Only logged-in patients can see this
    if 'user_id' not in session or session['role'] != 'Patient':
        return redirect(url_for('login'))

    conn = get_db_connection()

    # If the patient is adding a new medicine to their routine
    if request.method == 'POST':
        med_name = request.form['medicine_name']
        instructions = request.form['instructions']
        total_days = request.form['total_days']
        
        conn.execute('INSERT INTO MedicineTracker (patient_name, medicine_name, instructions, total_days) VALUES (?, ?, ?, ?)', 
                     (session['username'], med_name, instructions, total_days))
        conn.commit()
        flash(f'Added {med_name} to your daily routine!', 'success')

    # Fetch all medicines for this specific patient
    my_medicines = conn.execute('SELECT * FROM MedicineTracker WHERE patient_name = ?', (session['username'],)).fetchall()
    conn.close()

    return render_template('health_profile.html', current_user=session['username'], medicines=my_medicines)

@app.route('/take_medicine/<int:med_id>')
def take_medicine(med_id):
    # This route handles the "Ticking it off" logic
    conn = get_db_connection()
    # Add 1 to the days_completed
    conn.execute('UPDATE MedicineTracker SET days_completed = days_completed + 1 WHERE id = ?', (med_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('health_profile'))
# ==========================================
# PHASE 3: MATCHMAKER & BOOKING ENGINE
# ==========================================
@app.route('/find_care')
def find_care():
    if 'user_id' not in session or session['role'] != 'Patient':
        return redirect(url_for('login'))

    conn = get_db_connection()
    # Fetch all users who registered as a 'Doctor'
    doctors = conn.execute('SELECT username FROM Users WHERE role = "Doctor"').fetchall()
    conn.close()

    # Pass Suhas's original symptom mapping to the frontend for the Smart Matcher!
    from analytics_engine import symptom_mapping

    return render_template('find_care.html', 
                           current_user=session['username'], 
                           doctors=doctors,
                           symptom_mapping=symptom_mapping)

@app.route('/book_appointment', methods=['POST'])
def book_appointment():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    doctor_name = request.form['doctor_name']
    symptom = request.form['symptom']
    date = request.form['appointment_date']
    
    conn = get_db_connection()
    # Save the appointment and mark it as Paid!
    conn.execute('''
        INSERT INTO Appointments (patient_name, doctor_name, symptom, appointment_date, payment_status) 
        VALUES (?, ?, ?, ?, 'Paid ₹500')
    ''', (session['username'], doctor_name, symptom, date))
    conn.commit()
    conn.close()

    flash(f'✅ Appointment successfully booked with Dr. {doctor_name} for {date}!', 'success')
    return redirect(url_for('dashboard'))
# ==========================================
# YOUR CORE CAPSTONE DOMAIN: SMART LAB QUEUE
# ==========================================
@app.route('/lab_queue', methods=['GET', 'POST'])
def lab_queue():
    if 'user_id' not in session or session['role'] != 'Patient':
        return redirect(url_for('login'))

    conn = get_db_connection()
    
    # 1. Safety check: Ensure your LabQueue table exists so the app never crashes
    conn.execute('''CREATE TABLE IF NOT EXISTS LabQueue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    patient_name TEXT,
                    test_type TEXT
                )''')
    
    # 2. If the patient clicks "Join Queue"
    if request.method == 'POST':
        test_type = request.form['test_type']
        conn.execute('INSERT INTO LabQueue (patient_name, test_type) VALUES (?, ?)', 
                     (session['username'], test_type))
        conn.commit()
        flash(f'✅ Successfully joined the queue for a {test_type}!', 'success')
        
    # 3. Fetch the pending queue to calculate the ETA for THIS specific patient
    import pandas as pd
    queue_df = pd.read_sql("SELECT rowid as id, patient_name, test_type FROM LabQueue WHERE status = 'Pending'", conn)
    conn.close()
    
    # 4. Run YOUR Analytics Engine
    from analytics_engine import calculate_lab_etas
    
    my_ticket = None
    if not queue_df.empty:
        processed_queue = calculate_lab_etas(queue_df).to_dict(orient='records')
        # Search the queue to find this exact patient's wait time
        for q in processed_queue:
            if q['patient_name'] == session['username']:
                my_ticket = q
                break # Found their ticket!

    return render_template('lab_queue.html', current_user=session['username'], my_ticket=my_ticket)
# ==========================================
# CAPSTONE REQUIREMENT: MATPLOTLIB GRAPHING
# ==========================================
@app.route('/recovery_graph/<patient_name>')
def recovery_graph(patient_name):
    # This route returns a live image instead of an HTML page!
    from analytics_engine import generate_recovery_graph
    from flask import send_file
    
    img_buffer = generate_recovery_graph(patient_name)
    return send_file(img_buffer, mimetype='image/png')

@app.route('/complete_appointment/<int:app_id>')
def complete_appointment(app_id):
    if 'user_id' not in session or session['role'] != 'Doctor':
        return redirect(url_for('login'))
    conn = get_db_connection()
    conn.execute('UPDATE Appointments SET status = "Completed" WHERE rowid = ?', (app_id,))
    conn.commit()
    conn.close()
    flash('Appointment marked as completed.', 'success')
    return redirect(url_for('dashboard'))

@app.route('/complete_lab/<int:queue_id>')
def complete_lab(queue_id):
    if 'user_id' not in session or session['role'] not in ['Doctor', 'Lab Technician']:
        return redirect(url_for('login'))
    conn = get_db_connection()
    conn.execute('UPDATE LabQueue SET status = "Completed" WHERE rowid = ?', (queue_id,))
    conn.commit()
    conn.close()
    flash('Lab test marked as completed.', 'success')
    return redirect(url_for('dashboard'))

@app.route('/lab_dashboard')
def lab_dashboard():
    if 'user_id' not in session or session['role'] != 'Lab Technician':
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    import pandas as pd
    queue_df = pd.read_sql("SELECT rowid as id, patient_name, test_type, status, joined_at, start_time FROM LabQueue WHERE status != 'Completed'", conn)
    from analytics_engine import calculate_lab_etas
    processed_queue = calculate_lab_etas(queue_df).to_dict(orient='records')
    conn.close()
    
    return render_template('lab_technician.html', current_user=session['username'], lab_queue=processed_queue)

@app.route('/start_lab/<int:queue_id>')
def start_lab(queue_id):
    if 'user_id' not in session or session['role'] not in ['Doctor', 'Lab Technician']:
        return redirect(url_for('login'))
    import datetime
    conn = get_db_connection()
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute('UPDATE LabQueue SET status = "In Progress", start_time = ? WHERE rowid = ?', (now_str, queue_id))
    conn.commit()
    conn.close()
    flash('Lab test started!', 'success')
    return redirect(url_for('dashboard'))

@app.route('/recommend_lab', methods=['POST'])
def recommend_lab():
    if 'user_id' not in session or session['role'] != 'Doctor':
        return redirect(url_for('login'))
        
    patient_name = request.form['patient_name']
    test_type = request.form['test_type']
    
    conn = get_db_connection()
    import datetime
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute('INSERT INTO LabQueue (patient_name, test_type, status, joined_at) VALUES (?, ?, "Pending", ?)', 
                 (patient_name, test_type, now_str))
    conn.commit()
    conn.close()
    flash(f'Recommended {test_type} for {patient_name}.', 'success')
    return redirect(url_for('dashboard'))

@app.route('/book_reappointment', methods=['POST'])
def book_reappointment():
    if 'user_id' not in session or session['role'] != 'Doctor':
        return redirect(url_for('login'))
        
    patient_name = request.form['patient_name']
    date = request.form['appointment_date']
    symptom = request.form.get('symptom', 'Follow-up')
    
    conn = get_db_connection()
    conn.execute('''
        INSERT INTO Appointments (patient_name, doctor_name, symptom, appointment_date, payment_status, status) 
        VALUES (?, ?, ?, ?, 'Unpaid', 'Scheduled')
    ''', (patient_name, session['username'], symptom, date))
    conn.commit()
    conn.close()
    flash(f'Reappointment booked for {patient_name} on {date}.', 'success')
    return redirect(url_for('dashboard'))

if __name__ == '__main__':
    app.run(debug=True)