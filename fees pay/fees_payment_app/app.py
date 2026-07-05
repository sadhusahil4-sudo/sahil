from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file
from flask_session import Session as FlaskSession
from werkzeug.security import generate_password_hash, check_password_hash
try:
    import mysql.connector
    from mysql.connector import Error
    MYSQL_CONNECTOR_AVAILABLE = True
except ImportError:
    import pymysql
    import pymysql.cursors
    MYSQL_CONNECTOR_AVAILABLE = False
    class Error(Exception): pass

import os
import tempfile
from datetime import datetime
from decimal import Decimal
from config import Config
from functools import wraps
import pandas as pd
import io
try:
    import qrcode
    QRCODE_AVAILABLE = True
except ImportError:
    QRCODE_AVAILABLE = False

app = Flask(__name__)
app.config.from_object(Config)

# Initialize Session
try:
    FlaskSession(app)
except Exception as e:
    print(f"Warning: Could not initialize Flask-Session: {e}")
    print("Falling back to default session handling")

# Database Connection Helper
def get_db_connection(with_db=True):
    try:
        config = {
            'host': app.config['DB_HOST'],
            'user': app.config['DB_USER'],
            'password': app.config['DB_PASSWORD']
        }
        
        if MYSQL_CONNECTOR_AVAILABLE:
            if with_db:
                config['database'] = app.config['DB_NAME']
            connection = mysql.connector.connect(**config)
        else:
            if with_db:
                config['database'] = app.config['DB_NAME']
            connection = pymysql.connect(
                **config,
                cursorclass=pymysql.cursors.DictCursor
            )
        return connection
    except Exception as e:
        print(f"Error connecting to MySQL: {e}")
        return None

def get_cursor(conn, dictionary=True):
    if MYSQL_CONNECTOR_AVAILABLE:
        return conn.cursor(dictionary=dictionary)
    else:
        if dictionary:
            return conn.cursor(pymysql.cursors.DictCursor)
        else:
            return conn.cursor()

def init_db():
    conn = get_db_connection(with_db=False)
    if conn:
        cursor = get_cursor(conn, dictionary=False)
        try:
            # Create Database
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {app.config['DB_NAME']}")
            cursor.execute(f"USE {app.config['DB_NAME']}")
            
            # Migration: Check if student_id exists in users table
            try:
                cursor.execute("SHOW COLUMNS FROM users LIKE 'student_id'")
                if not cursor.fetchone():
                    print("Adding student_id column to users table...")
                    cursor.execute("ALTER TABLE users ADD COLUMN student_id INT UNIQUE AFTER institution_id")
                    cursor.execute("ALTER TABLE users ADD FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE")
                    conn.commit()
            except Exception as e:
                print(f"Migration error (student_id): {e}")
 
            # Migration: Check if installment_option exists in student_fees table
            try:
                cursor.execute("SHOW COLUMNS FROM student_fees LIKE 'installment_option'")
                if not cursor.fetchone():
                    print("Adding installment_option column to student_fees table...")
                    cursor.execute("ALTER TABLE student_fees ADD COLUMN installment_option ENUM('single', 'monthly', 'quarterly') DEFAULT 'single' AFTER academic_year")
                    conn.commit()
            except Exception as e:
                print(f"Migration error (installment_option): {e}")

            # Migration: New Portal Columns
            try:
                # students overhaul
                cursor.execute("SHOW COLUMNS FROM students LIKE 'admission_no'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE students ADD COLUMN admission_no VARCHAR(50) AFTER name")
                
                cursor.execute("SHOW COLUMNS FROM students LIKE 'class_name'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE students ADD COLUMN class_name VARCHAR(100) AFTER roll_number")
                
                cursor.execute("SHOW COLUMNS FROM students LIKE 'course_name'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE students ADD COLUMN course_name VARCHAR(100) AFTER class_name")
                
                cursor.execute("SHOW COLUMNS FROM students LIKE 'section'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE students ADD COLUMN section VARCHAR(50) AFTER course_name")
                
                cursor.execute("SHOW COLUMNS FROM students LIKE 'semester'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE students ADD COLUMN semester VARCHAR(50) AFTER section")
                
                cursor.execute("SHOW COLUMNS FROM students LIKE 'photo'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE students ADD COLUMN photo VARCHAR(255) AFTER dob")
                
                cursor.execute("SHOW COLUMNS FROM students LIKE 'status'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE students ADD COLUMN status ENUM('active', 'inactive') DEFAULT 'active' AFTER photo")

                # institutions overhaul
                cursor.execute("SHOW COLUMNS FROM institutions LIKE 'city'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE institutions ADD COLUMN city VARCHAR(100) AFTER type")
                
                # UPI fields for institutions
                cursor.execute("SHOW COLUMNS FROM institutions LIKE 'upi_id'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE institutions ADD COLUMN upi_id VARCHAR(100) AFTER city")
                cursor.execute("SHOW COLUMNS FROM institutions LIKE 'upi_name'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE institutions ADD COLUMN upi_name VARCHAR(255) AFTER upi_id")

                # student_fees overhaul
                cursor.execute("SHOW COLUMNS FROM student_fees LIKE 'paid_amount'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE student_fees ADD COLUMN paid_amount DECIMAL(10, 2) DEFAULT 0 AFTER amount")
                
                cursor.execute("SHOW COLUMNS FROM student_fees LIKE 'pending_amount'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE student_fees ADD COLUMN pending_amount DECIMAL(10, 2) AFTER paid_amount")

                # payments overhaul
                cursor.execute("SHOW COLUMNS FROM payments LIKE 'student_fee_id'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE payments CHANGE COLUMN fee_id student_fee_id INT")
                
                # Receipt upload fields
                cursor.execute("SHOW COLUMNS FROM payments LIKE 'receipt_file'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE payments ADD COLUMN receipt_file VARCHAR(255) AFTER receipt_number")
                cursor.execute("SHOW COLUMNS FROM payments LIKE 'payment_verified'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE payments ADD COLUMN payment_verified BOOLEAN DEFAULT FALSE AFTER receipt_file")
                
                # Institution Files table
                try:
                    cursor.execute("SHOW TABLES LIKE 'institution_files'")
                    if not cursor.fetchone():
                        print("Creating institution_files table...")
                        cursor.execute("""
                            CREATE TABLE institution_files (
                                id INT AUTO_INCREMENT PRIMARY KEY,
                                institution_id INT NOT NULL,
                                title VARCHAR(255) NOT NULL,
                                description TEXT,
                                file_path VARCHAR(255) NOT NULL,
                                file_type VARCHAR(50),
                                file_size BIGINT,
                                uploaded_by INT NOT NULL,
                                course_id INT,
                                student_id INT,
                                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                                FOREIGN KEY (institution_id) REFERENCES institutions(id) ON DELETE CASCADE,
                                FOREIGN KEY (uploaded_by) REFERENCES users(id) ON DELETE CASCADE,
                                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
                            )
                        """)
                        conn.commit()
                    else:
                        # Add course_id and student_id columns if they don't exist
                        cursor.execute("SHOW COLUMNS FROM institution_files LIKE 'course_id'")
                        if not cursor.fetchone():
                            print("Adding course_id column to institution_files table...")
                            cursor.execute("ALTER TABLE institution_files ADD COLUMN course_id INT AFTER uploaded_by")
                            conn.commit()
                        cursor.execute("SHOW COLUMNS FROM institution_files LIKE 'student_id'")
                        if not cursor.fetchone():
                            print("Adding student_id column to institution_files table...")
                            cursor.execute("ALTER TABLE institution_files ADD COLUMN student_id INT AFTER course_id")
                            cursor.execute("ALTER TABLE institution_files ADD FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE")
                            conn.commit()
                except Exception as e:
                    print(f"Migration error (institution_files): {e}")
                
                conn.commit()
            except Exception as e:
                print(f"Migration error (Portal Overhaul): {e}")

            # Read and execute database.sql
            sql_file_path = os.path.join(os.path.dirname(__file__), 'database.sql')
            if os.path.exists(sql_file_path):
                with open(sql_file_path, 'r') as f:
                    sql_content = f.read()
                    
                    if MYSQL_CONNECTOR_AVAILABLE:
                        for result in cursor.execute(sql_content, multi=True):
                            if result.with_rows:
                                result.fetchall()
                    else:
                        # PyMySQL doesn't support multi=True in execute
                        # We need to split by semicolon
                        for command in sql_content.split(';'):
                            if command.strip():
                                cursor.execute(command)
                conn.commit()
                print("Database initialized successfully!")
            else:
                print("database.sql file not found!")
        except Exception as e:
            print(f"Error initializing database: {e}")
        finally:
            cursor.close()
            conn.close()

# Decorator for Login Requirement
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Decorator for Role Check
def role_required(roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if session.get('role') not in roles:
                flash('You do not have permission to access this page.', 'danger')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# --- AUTHENTICATION ROUTES ---

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        inst_name = request.form['inst_name']
        inst_type = request.form['inst_type']
        inst_email = request.form['inst_email']
        inst_phone = request.form['inst_phone']
        inst_address = request.form['inst_address']
        
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        
        hashed_pw = generate_password_hash(password)
        
        conn = get_db_connection()
        if conn:
            cursor = get_cursor(conn, dictionary=False)
            try:
                # Insert Institution
                cursor.execute("""
                    INSERT INTO institutions (name, type, contact_email, contact_phone, address)
                    VALUES (%s, %s, %s, %s, %s)
                """, (inst_name, inst_type, inst_email, inst_phone, inst_address))
                inst_id = cursor.lastrowid
                
                # Insert User
                cursor.execute("""
                    INSERT INTO users (username, email, password, role, institution_id)
                    VALUES (%s, %s, %s, 'institution_admin', %s)
                """, (username, email, hashed_pw, inst_id))
                
                # Auto-create Standard Fee Categories
                standard_categories = ['Tuition Fee', 'Exam Fee', 'Transport Fee', 'Library Fee', 'Hostel Fee']
                for cat in standard_categories:
                    cursor.execute("INSERT INTO fee_categories (name, institution_id) VALUES (%s, %s)", (cat, inst_id))
                
                conn.commit()
                flash('Registration successful! Please wait for approval.', 'success')
                return redirect(url_for('login'))
            except Error as e:
                conn.rollback()
                flash(f'Error: {e}', 'danger')
            finally:
                cursor.close()
                conn.close()
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        identifier = request.form['identifier']
        password = request.form['password']
        
        conn = get_db_connection()
        if conn:
            cursor = get_cursor(conn, dictionary=True)
            # Exclude super_admin from standard login
            cursor.execute("SELECT * FROM users WHERE (username = %s OR email = %s) AND role != 'super_admin'", (identifier, identifier))
            user = cursor.fetchone()
            
            if user and check_password_hash(user['password'], password):
                session['user_id'] = user['id']
                session['username'] = user['username']
                session['role'] = user['role']
                session['inst_id'] = user['institution_id']
                session['student_id'] = user.get('student_id')
                
                flash(f'Welcome back, {user["username"]}!', 'success')
                return redirect(url_for('dashboard'))
            else:
                # Check if it was a super admin trying to login here
                cursor.execute("SELECT id FROM users WHERE (username = %s OR email = %s) AND role = 'super_admin'", (identifier, identifier))
                is_super = cursor.fetchone()
                if is_super:
                    flash('Super Admins must use the dedicated Super Admin Login page.', 'warning')
                    return redirect(url_for('super_login'))
                
                flash('Invalid credentials. Please try again.', 'danger')
            
            cursor.close()
            conn.close()
    return render_template('login.html')

@app.route('/setup-admin')
def setup_admin():
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=False)
        hashed_pw = generate_password_hash('admin123')
        try:
            # Check if superadmin exists
            cursor.execute("SELECT id FROM users WHERE username = 'superadmin'")
            user = cursor.fetchone()
            
            if user:
                cursor.execute("UPDATE users SET password = %s, role = 'super_admin' WHERE username = 'superadmin'", (hashed_pw,))
                message = "Super Admin password updated successfully!"
            else:
                cursor.execute("""
                    INSERT INTO users (username, email, password, role)
                    VALUES ('superadmin', 'admin@platform.com', %s, 'super_admin')
                """, (hashed_pw,))
                message = "Super Admin created successfully!"
            
            conn.commit()
            flash(f"{message} (User: superadmin, Pass: admin123)", "success")
        except Exception as e:
            conn.rollback()
            flash(f"Error setting up admin: {e}", "danger")
        finally:
            cursor.close()
            conn.close()
    return redirect(url_for('super_login'))

@app.route('/super-login', methods=['GET', 'POST'])
def super_login():
    if request.method == 'POST':
        identifier = request.form['identifier']
        password = request.form['password']
        
        conn = get_db_connection()
        if conn:
            cursor = get_cursor(conn, dictionary=True)
            cursor.execute("SELECT * FROM users WHERE (username = %s OR email = %s) AND role = 'super_admin'", (identifier, identifier))
            user = cursor.fetchone()
            
            if user and check_password_hash(user['password'], password):
                session['user_id'] = user['id']
                session['username'] = user['username']
                session['role'] = user['role']
                session['inst_id'] = user['institution_id']
                
                flash('Super Admin Login Successful!', 'success')
                return redirect(url_for('super_admin_dashboard'))
            else:
                flash('Invalid Super Admin credentials.', 'danger')
            
            cursor.close()
            conn.close()
    return render_template('super_login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    if session['role'] == 'super_admin':
        return redirect(url_for('super_admin_dashboard'))
    elif session['role'] == 'student':
        return redirect(url_for('student_dashboard'))
    else:
        return redirect(url_for('institution_dashboard'))

# --- SUPER ADMIN ROUTES ---

@app.route('/super-admin')
@login_required
@role_required(['super_admin'])
def super_admin_dashboard():
    conn = get_db_connection()
    stats = {
        'total_inst': 0,
        'total_students': 0,
        'total_collection': 0,
        'global_pending': 0
    }
    institutions = []
    global_reports = {'by_institution': []}
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        # Global Stats
        cursor.execute("SELECT COUNT(*) as count FROM institutions")
        stats['total_inst'] = cursor.fetchone()['count']
        cursor.execute("SELECT COUNT(*) as count FROM students")
        stats['total_students'] = cursor.fetchone()['count']
        cursor.execute("SELECT COALESCE(SUM(amount_paid), 0) as total FROM payments")
        stats['total_collection'] = cursor.fetchone()['total']
        cursor.execute("SELECT COALESCE(SUM(amount), 0) as total FROM student_fees WHERE status != 'paid'")
        stats['global_pending'] = cursor.fetchone()['total']
        
        # Institution List with their student counts and total collections
        cursor.execute("""
            SELECT i.*, 
                   (SELECT COUNT(*) FROM students s WHERE s.institution_id = i.id) as student_count,
                   (SELECT COALESCE(SUM(p.amount_paid), 0) FROM payments p WHERE p.institution_id = i.id) as collected
            FROM institutions i 
            ORDER BY i.created_at DESC
        """)
        institutions = cursor.fetchall()
        
        # Simple Global Report: Collection by Institution
        cursor.execute("""
            SELECT i.name, COALESCE(SUM(p.amount_paid), 0) as total 
            FROM institutions i
            LEFT JOIN payments p ON i.id = p.institution_id
            GROUP BY i.name
            LIMIT 5
        """)
        global_reports['by_institution'] = cursor.fetchall()
        
        cursor.close()
        conn.close()
    return render_template('super_admin_dashboard.html', stats=stats, institutions=institutions, reports=global_reports)

@app.route('/block-institution/<int:id>')
@login_required
@role_required(['super_admin'])
def block_institution(id):
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=False)
        cursor.execute("UPDATE institutions SET status = 'blocked' WHERE id = %s", (id,))
        conn.commit()
        cursor.close()
        conn.close()
        flash('Institution has been blocked.', 'warning')
    return redirect(url_for('super_admin_dashboard'))

@app.route('/platform-settings', methods=['GET', 'POST'])
@login_required
@role_required(['super_admin'])
def platform_settings():
    if request.method == 'POST':
        # Logic to save platform settings (e.g., to a new table or config file)
        flash('Platform settings updated successfully!', 'success')
        return redirect(url_for('platform_settings'))
    return render_template('platform_settings.html')

@app.route('/approve-institution/<int:id>')
@login_required
@role_required(['super_admin'])
def approve_institution(id):
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=False)
        cursor.execute("UPDATE institutions SET status = 'approved' WHERE id = %s", (id,))
        conn.commit()
        cursor.close()
        conn.close()
        flash('Institution approved!', 'success')
    return redirect(url_for('super_admin_dashboard'))

@app.route('/super-admin/students')
@login_required
@role_required(['super_admin'])
def super_admin_students():
    inst_id = request.args.get('inst_id')
    conn = get_db_connection()
    students_list = []
    institutions = {'school': [], 'college': []}
    selected_inst = None
    
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        
        # Get all institutions grouped by type
        cursor.execute("SELECT id, name, type FROM institutions WHERE status = 'approved'")
        all_insts = cursor.fetchall()
        for inst in all_insts:
            institutions[inst['type']].append(inst)
            
        if inst_id:
            # Get students for specific institution
            cursor.execute("SELECT * FROM institutions WHERE id = %s", (inst_id,))
            selected_inst = cursor.fetchone()
            
            cursor.execute("""
                SELECT s.*, i.name as institution_name 
                FROM students s 
                JOIN institutions i ON s.institution_id = i.id
                WHERE s.institution_id = %s
            """, (inst_id,))
            students_list = cursor.fetchall()
        else:
            # Default: Show all students (optional, or just show institution selector)
            cursor.execute("""
                SELECT s.*, i.name as institution_name 
                FROM students s 
                JOIN institutions i ON s.institution_id = i.id
            """)
            students_list = cursor.fetchall()
            
        cursor.close()
        conn.close()
    return render_template('super_admin_students.html', 
                           students=students_list, 
                           institutions=institutions, 
                           selected_inst=selected_inst)

@app.route('/super-admin/payments')
@login_required
@role_required(['super_admin'])
def super_admin_payments():
    conn = get_db_connection()
    payments_list = []
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("""
            SELECT p.*, s.name as student_name, i.name as institution_name, fc.name as category_name 
            FROM payments p 
            JOIN student_fees sf ON p.student_fee_id = sf.id 
            JOIN students s ON sf.student_id = s.id 
            JOIN institutions i ON p.institution_id = i.id 
            JOIN fee_categories fc ON sf.category_id = fc.id
            ORDER BY p.payment_date DESC
        """)
        payments_list = cursor.fetchall()
        cursor.close()
        conn.close()
    return render_template('super_admin_payments.html', payments=payments_list)

@app.route('/super-admin/fees')
@login_required
@role_required(['super_admin'])
def super_admin_fees():
    conn = get_db_connection()
    fees_list = []
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("""
            SELECT sf.*, s.name as student_name, i.name as institution_name, fc.name as category_name 
            FROM student_fees sf 
            JOIN students s ON sf.student_id = s.id 
            JOIN institutions i ON sf.institution_id = i.id 
            JOIN fee_categories fc ON sf.category_id = fc.id
        """)
        fees_list = cursor.fetchall()
        cursor.close()
        conn.close()
    return render_template('super_admin_fees.html', fees=fees_list)

# --- STUDENT PORTAL OVERHAULED ROUTES ---

@app.route('/student-portal')
def student_portal():
    return render_template('student_portal.html')

@app.route('/student-portal/institutions/<institution_type>')
def student_institutions(institution_type):
    conn = get_db_connection()
    insts = []
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("SELECT id, name, address, city FROM institutions WHERE type = %s AND status IN ('approved', 'pending')", (institution_type,))
        insts = cursor.fetchall()
        cursor.close()
        conn.close()
    return render_template('student_institutions.html', institutions=insts, type=institution_type)

@app.route('/student-portal/institution/<int:institution_id>/students')
def student_directory(institution_id):
    conn = get_db_connection()
    students_list = []
    inst = None
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("SELECT id, name FROM institutions WHERE id = %s", (institution_id,))
        inst = cursor.fetchone()
        
        # Check which columns exist in the students table
        cursor.execute("SHOW COLUMNS FROM students")
        columns = [col['Field'] for col in cursor.fetchall()]
        
        # Build query based on available columns
        select_cols = ['id', 'name', 'roll_number']
        if 'admission_no' in columns:
            select_cols.append('admission_no')
        if 'class_name' in columns:
            select_cols.append('class_name')
        elif 'class_course' in columns:
            select_cols.append('class_course as class_name')
        if 'course_name' in columns:
            select_cols.append('course_name')
        if 'section' in columns:
            select_cols.append('section')
        elif 'section_semester' in columns:
            select_cols.append('section_semester as section')
        if 'semester' in columns:
            select_cols.append('semester')
        if 'photo' in columns:
            select_cols.append('photo')
        
        status_condition = ''
        if 'status' in columns:
            status_condition = " AND status = 'active'"
        
        query = f"SELECT {', '.join(select_cols)} FROM students WHERE institution_id = %s{status_condition}"
        cursor.execute(query, (institution_id,))
        students_list = cursor.fetchall()
        cursor.close()
        conn.close()
    return render_template('student_directory.html', students=students_list, inst=inst)

@app.route('/student-portal/student/<int:student_id>/confirm')
def student_confirm(student_id):
    conn = get_db_connection()
    student_data = None
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("""
            SELECT s.*, i.name as inst_name 
            FROM students s 
            JOIN institutions i ON s.institution_id = i.id 
            WHERE s.id = %s
        """, (student_id,))
        student_data = cursor.fetchone()
        cursor.close()
        conn.close()
    return render_template('student_confirm.html', student=student_data)

@app.route('/student-portal/student/<int:student_id>/dashboard', methods=['GET', 'POST'])
def student_portal_dashboard(student_id):
    conn = get_db_connection()
    data = {}
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        
        # Optional Verification
        if request.method == 'POST':
            verify_val = request.form.get('verify_val')
            cursor.execute("SELECT id FROM students WHERE id = %s AND (mobile = %s OR dob = %s)", (student_id, verify_val, verify_val))
            if not cursor.fetchone():
                flash('Verification failed. Please enter correct Mobile Number or Date of Birth.', 'danger')
                return redirect(url_for('student_confirm', student_id=student_id))
            session[f'verified_student_{student_id}'] = True
            session['student_id'] = student_id
            session['role'] = 'student'

        # Check if verified (optional: can be skipped if not required)
        # For now, let's assume it's mandatory once they click through confirm
        if not session.get(f'verified_student_{student_id}'):
             return redirect(url_for('student_confirm', student_id=student_id))

        cursor.execute("""
            SELECT s.*, i.name as inst_name 
            FROM students s 
            JOIN institutions i ON s.institution_id = i.id 
            WHERE s.id = %s
        """, (student_id,))
        data['student'] = cursor.fetchone()
        
        cursor.execute("""
            SELECT sf.*, fc.name as category_name 
            FROM student_fees sf 
            JOIN fee_categories fc ON sf.category_id = fc.id 
            WHERE sf.student_id = %s
        """, (student_id,))
        data['fees'] = cursor.fetchall()
        
        # Calculate summary
        cursor.execute("""
            SELECT SUM(amount) as total, 
                   COALESCE((SELECT SUM(amount_paid) FROM payments WHERE student_id = %s), 0) as paid
            FROM student_fees WHERE student_id = %s
        """, (student_id, student_id))
        stats = cursor.fetchone()
        data['stats'] = stats
        data['stats']['pending'] = Decimal(stats['total'] or 0) - Decimal(stats['paid'] or 0)
        
        cursor.execute("""
            SELECT p.*, fc.name as category_name 
            FROM payments p 
            JOIN student_fees sf ON p.student_fee_id = sf.id 
            JOIN fee_categories fc ON sf.category_id = fc.id 
            WHERE p.student_id = %s 
            ORDER BY p.payment_date DESC
        """, (student_id,))
        data['payments'] = cursor.fetchall()
        
        # Get files for the student (both student-specific and course-specific)
        student = data['student']
        cursor.execute("""
            SELECT f.*, u.username as uploaded_by_name 
            FROM institution_files f 
            JOIN users u ON f.uploaded_by = u.id 
            WHERE f.institution_id = %s AND (f.student_id = %s OR f.course_id = %s OR (f.student_id IS NULL AND f.course_id IS NULL))
            ORDER BY f.created_at DESC
        """, (student['institution_id'], student_id, student['course_name']))
        data['files'] = cursor.fetchall()
        
        cursor.close()
        conn.close()
    return render_template('student_dashboard.html', **data)

@app.route('/student-portal/student/<int:student_id>/pay/<int:fee_id>')
def student_portal_pay_page(student_id, fee_id):
    if not session.get(f'verified_student_{student_id}'):
        return redirect(url_for('student_confirm', student_id=student_id))
        
    conn = get_db_connection()
    fee = None
    institution = None
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("""
            SELECT sf.*, fc.name as category_name, s.name as student_name, i.upi_id, i.upi_name, i.name as institution_name
            FROM student_fees sf 
            JOIN fee_categories fc ON sf.category_id = fc.id 
            JOIN students s ON sf.student_id = s.id
            JOIN institutions i ON sf.institution_id = i.id
            WHERE sf.id = %s AND sf.student_id = %s
        """, (fee_id, student_id))
        fee = cursor.fetchone()
        
        if fee:
            cursor.execute("SELECT SUM(amount_paid) as paid FROM payments WHERE student_fee_id = %s", (fee_id,))
            already_paid = cursor.fetchone()['paid'] or 0
            fee['remaining'] = Decimal(fee['amount']) - Decimal(already_paid)
            
        cursor.close()
        conn.close()
    return render_template('student_pay.html', fee=fee, student_id=student_id)

@app.route('/student-portal/payment/confirm', methods=['POST'])
def student_portal_payment_confirm():
    student_id = request.form.get('student_id')
    fee_id = request.form.get('fee_id')
    pay_amount = Decimal(request.form.get('amount'))
    method = request.form.get('method')
    tx_id = request.form.get('transaction_id')
    
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        try:
            cursor.execute("SELECT institution_id, amount FROM student_fees WHERE id = %s", (fee_id,))
            fee_info = cursor.fetchone()
            
            receipt_no = f"RCPT-{datetime.now().strftime('%Y%m%d')}-{os.urandom(3).hex().upper()}"
            cursor.execute("""
                INSERT INTO payments (student_fee_id, student_id, amount_paid, payment_method, transaction_id, receipt_number, institution_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (fee_id, student_id, pay_amount, method, tx_id, receipt_no, fee_info['institution_id']))
            payment_id = cursor.lastrowid
            
            # Update fee status
            cursor.execute("SELECT SUM(amount_paid) as total_paid FROM payments WHERE student_fee_id = %s", (fee_id,))
            total_paid = cursor.fetchone()['total_paid'] or 0
            pending_amount = Decimal(fee_info['amount']) - Decimal(total_paid)
            new_status = 'paid' if Decimal(total_paid) >= Decimal(fee_info['amount']) else 'partial'
            cursor.execute("UPDATE student_fees SET status = %s, paid_amount = %s, pending_amount = %s WHERE id = %s", (new_status, total_paid, pending_amount, fee_id))
            
            conn.commit()
            return redirect(url_for('student_portal_receipt', payment_id=payment_id))
        except Exception as e:
            conn.rollback()
            flash(f"Payment failed: {e}", "danger")
        finally:
            cursor.close()
            conn.close()
    return redirect(url_for('student_portal_dashboard', student_id=student_id))

@app.route('/student-portal/receipt/<int:payment_id>')
def student_portal_receipt(payment_id):
    conn = get_db_connection()
    data = {}
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("""
            SELECT p.*, s.name as student_name, s.roll_number, s.class_name, s.course_name,
                   i.name as inst_name, i.address as inst_address, i.contact_email,
                   sf.amount as total_fee, fc.name as category_name
            FROM payments p 
            JOIN students s ON p.student_id = s.id 
            JOIN institutions i ON p.institution_id = i.id 
            JOIN student_fees sf ON p.student_fee_id = sf.id
            JOIN fee_categories fc ON sf.category_id = fc.id
            WHERE p.id = %s
        """, (payment_id,))
        data = cursor.fetchone()
        
        if data:
            cursor.execute("SELECT SUM(amount_paid) as paid FROM payments WHERE student_fee_id = %s", (data['student_fee_id'],))
            total_paid = cursor.fetchone()['paid'] or 0
            data['remaining'] = Decimal(data['total_fee']) - Decimal(total_paid)
        
        cursor.close()
        conn.close()
    return render_template('student_receipt.html', data=data)

@app.route('/student-portal/chat', methods=['POST'])
def student_chat():
    data = request.get_json()
    user_message = data.get('message', '').lower()
    student_id = data.get('student_id')

    response = "I'm here to help! Please ask about your fees, payments, or institution."

    conn = get_db_connection()
    if conn and student_id:
        cursor = get_cursor(conn, dictionary=True)

        # Get student and institution info
        cursor.execute("""
            SELECT s.*, i.name as inst_name, i.address as inst_address, i.contact_email, i.contact_phone
            FROM students s 
            JOIN institutions i ON s.institution_id = i.id 
            WHERE s.id = %s
        """, (student_id,))
        student = cursor.fetchone()

        if student:
            # Check what the user is asking
            if any(keyword in user_message for keyword in ['fee', 'fees', 'pending', 'due', 'amount']):
                # Get fee info
                cursor.execute("""
                    SELECT sf.*, fc.name as category_name
                    FROM student_fees sf 
                    JOIN fee_categories fc ON sf.category_id = fc.id 
                    WHERE sf.student_id = %s
                """, (student_id,))
                fees = cursor.fetchall()

                if fees:
                    fee_info = []
                    total = Decimal(0)
                    paid = Decimal(0)
                    for fee in fees:
                        fee_info.append(f"- {fee['category_name']}: ₹{fee['amount']:.2f} ({fee['status']})")
                        total += Decimal(fee['amount'])
                        paid += Decimal(fee['paid_amount'] or 0)
                    pending = total - paid
                    response = f"Here's your fee information:\n{chr(10).join(fee_info)}\n\nTotal: ₹{total:.2f}\nPaid: ₹{paid:.2f}\nPending: ₹{pending:.2f}"
                else:
                    response = "No fees have been assigned to you yet."

            elif any(keyword in user_message for keyword in ['payment', 'payments', 'history', 'receipt']):
                # Get payment history
                cursor.execute("""
                    SELECT p.*, fc.name as category_name
                    FROM payments p 
                    JOIN student_fees sf ON p.student_fee_id = sf.id 
                    JOIN fee_categories fc ON sf.category_id = fc.id 
                    WHERE p.student_id = %s 
                    ORDER BY p.payment_date DESC
                """, (student_id,))
                payments = cursor.fetchall()

                if payments:
                    payment_info = []
                    for payment in payments[:5]:
                        payment_info.append(f"- {payment['category_name']}: ₹{payment['amount_paid']:.2f} on {payment['payment_date'].strftime('%Y-%m-%d')}")
                    response = f"Your recent payments:\n{chr(10).join(payment_info)}"
                else:
                    response = "No payment records found."

            elif any(keyword in user_message for keyword in ['institution', 'college', 'school', 'contact', 'address']):
                # Get institution info
                response = f"Your institution:\nName: {student['inst_name']}\nAddress: {student['inst_address']}\nEmail: {student['contact_email']}\nPhone: {student['contact_phone']}"

            elif any(keyword in user_message for keyword in ['document', 'documents', 'file', 'files']):
                # Get files
                cursor.execute("""
                    SELECT f.*
                    FROM institution_files f 
                    WHERE f.institution_id = %s AND (f.student_id = %s OR f.course_id = %s OR (f.student_id IS NULL AND f.course_id IS NULL))
                    ORDER BY f.created_at DESC
                """, (student['institution_id'], student_id, student['course_name']))
                files = cursor.fetchall()

                if files:
                    file_info = []
                    for file in files[:5]:
                        file_info.append(f"- {file['title']} ({file['file_type']})")
                    response = f"Available documents:\n{chr(10).join(file_info)}"
                else:
                    response = "No documents available yet."

            elif any(keyword in user_message for keyword in ['hello', 'hi', 'hey', 'how are you']):
                response = f"Hello {student['name']}! How can I help you today?"

        cursor.close()
        conn.close()

    return {'response': response}

# --- INSTITUTION ADMIN ROUTES ---

@app.route('/institution-dashboard')
@login_required
@role_required(['institution_admin', 'staff'])
def institution_dashboard():
    inst_id = session['inst_id']
    conn = get_db_connection()
    stats = {}
    recent_payments = []
    institution_files = []
    courses = []
    students = []
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        # Stats
        cursor.execute("SELECT COUNT(*) as count FROM students WHERE institution_id = %s", (inst_id,))
        stats['students'] = cursor.fetchone()['count']
        cursor.execute("SELECT COALESCE(SUM(amount_paid), 0) as total FROM payments WHERE institution_id = %s", (inst_id,))
        stats['collection'] = cursor.fetchone()['total']
        cursor.execute("SELECT COALESCE(SUM(amount), 0) as total FROM student_fees WHERE institution_id = %s AND status != 'paid'", (inst_id,))
        stats['pending'] = cursor.fetchone()['total']
        
        # Recent Payments
        cursor.execute("""
            SELECT p.*, s.name as student_name 
            FROM payments p 
            JOIN student_fees sf ON p.student_fee_id = sf.id 
            JOIN students s ON sf.student_id = s.id 
            WHERE p.institution_id = %s 
            ORDER BY p.payment_date DESC LIMIT 5
        """, (inst_id,))
        recent_payments = cursor.fetchall()
        
        # Institution Files
        cursor.execute("""
            SELECT f.*, u.username as uploaded_by_name, s.name as student_name 
            FROM institution_files f 
            JOIN users u ON f.uploaded_by = u.id 
            LEFT JOIN students s ON f.student_id = s.id 
            WHERE f.institution_id = %s 
            ORDER BY f.created_at DESC LIMIT 10
        """, (inst_id,))
        institution_files = cursor.fetchall()
        
        # Get courses and students for the form
        cursor.execute("SELECT DISTINCT course_name FROM students WHERE institution_id = %s AND course_name IS NOT NULL ORDER BY course_name", (inst_id,))
        courses = cursor.fetchall()
        cursor.execute("SELECT id, name, roll_number, course_name FROM students WHERE institution_id = %s AND status = 'active' ORDER BY name", (inst_id,))
        students = cursor.fetchall()
        
        cursor.close()
        conn.close()
    return render_template('institution_dashboard.html', stats=stats, recent_payments=recent_payments, institution_files=institution_files, courses=courses, students=students)

# --- STUDENT MANAGEMENT ---

@app.route('/students')
@login_required
@role_required(['institution_admin', 'staff'])
def students():
    inst_id = session['inst_id']
    conn = get_db_connection()
    students_list = []
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("SELECT * FROM students WHERE institution_id = %s", (inst_id,))
        students_list = cursor.fetchall()
        cursor.close()
        conn.close()
    return render_template('students.html', students=students_list)

@app.route('/upload-students-excel', methods=['GET', 'POST'])
@login_required
@role_required(['institution_admin', 'staff'])
def upload_students_excel():
    if request.method == 'POST':
        if 'excelFile' not in request.files:
            flash('No file part', 'danger')
            return redirect(request.url)
        file = request.files['excelFile']
        if file.filename == '':
            flash('No selected file', 'danger')
            return redirect(request.url)
        if file and (file.filename.endswith('.xlsx') or file.filename.endswith('.xls')):
            try:
                print("Starting Excel file processing...")
                print(f"File received: {file.filename}")
                
                # First, save the file to a temporary location to avoid issues with file-like objects
                import tempfile
                temp_path = os.path.join(tempfile.gettempdir(), f"temp_{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}")
                file.save(temp_path)
                print(f"Temporary file saved to: {temp_path}")
                
                # Now read from the temporary file
                df = pd.read_excel(temp_path, engine='openpyxl')
                print(f"Excel file read successfully! Number of rows: {len(df)}")
                print(f"Columns found: {list(df.columns)}")
                
                # Clean up temporary file
                try:
                    os.remove(temp_path)
                    print("Temporary file cleaned up")
                except:
                    pass
                
                # Define expected columns and their types for basic validation
                expected_columns = {
                    'name': str, 'roll_number': str, 'admission_no': str,
                    'class_name': str, 'course_name': str, 'section': str,
                    'semester': str, 'parent_name': str, 'mobile': str,
                    'email': str, 'address': str
                }
                
                # Check if all expected columns are present (or support old column names)
                # We'll support both old and new column names for backward compatibility
                if 'class_course' in df.columns and 'class_name' not in df.columns:
                    df['class_name'] = df['class_course']
                if 'section_semester' in df.columns and 'section' not in df.columns:
                    df['section'] = df['section_semester']
                if 'admission_no' not in df.columns:
                    df['admission_no'] = None
                if 'course_name' not in df.columns:
                    df['course_name'] = None
                if 'semester' not in df.columns:
                    df['semester'] = None
                
                # Check required columns
                required_cols = ['name', 'roll_number', 'parent_name', 'mobile']
                if not all(col in df.columns for col in required_cols):
                    flash('Missing one or more required columns in the Excel file. Required: {}'.format(', '.join(required_cols)), 'danger')
                    return redirect(url_for('students'))
                
                duplicate_action = request.form.get('duplicate_action', 'skip')
                inst_id = session['inst_id']
                conn = get_db_connection()
                if conn:
                    cursor = get_cursor(conn, dictionary=True)
                    inserted_count = 0
                    updated_count = 0
                    errors = []
                    
                    for index, row in df.iterrows():
                        try:
                            name = str(row['name']).strip()
                            roll = str(row['roll_number']).strip()
                            admission_no = str(row['admission_no']).strip() if pd.notna(row['admission_no']) else None
                            class_name = str(row['class_name']).strip() if pd.notna(row['class_name']) else None
                            course_name = str(row['course_name']).strip() if pd.notna(row['course_name']) else None
                            section = str(row['section']).strip() if pd.notna(row['section']) else None
                            semester = str(row['semester']).strip() if pd.notna(row['semester']) else None
                            parent = str(row['parent_name']).strip()
                            mobile = str(row['mobile']).strip()
                            email = str(row['email']).strip() if pd.notna(row['email']) else None
                            address = str(row['address']).strip() if pd.notna(row['address']) else None

                            # Basic data validation
                            if not all([name, roll, parent, mobile]):
                                errors.append(f"Row {index+2}: Missing required fields (Name, Roll Number, Parent Name, Mobile Number).")
                                continue
                            
                            # Check for existing student with same roll number and institution
                            cursor.execute("SELECT id FROM students WHERE roll_number = %s AND institution_id = %s", (roll, inst_id))
                            existing_student = cursor.fetchone()
                            
                            if existing_student:
                                if duplicate_action == 'update':
                                    # Update existing student
                                    student_id = existing_student['id']
                                    cursor.execute("""
                                        UPDATE students 
                                        SET name = %s, admission_no = %s, class_name = %s, course_name = %s, 
                                            section = %s, semester = %s, parent_name = %s, mobile = %s, 
                                            email = %s, address = %s
                                        WHERE id = %s AND institution_id = %s
                                    """, (name, admission_no, class_name, course_name, section, semester, parent, mobile, email, address, student_id, inst_id))
                                    
                                    # Update user account if needed
                                    username = f"{roll}_{inst_id}"
                                    cursor.execute("""
                                        UPDATE users 
                                        SET username = %s, email = %s, password = %s
                                        WHERE student_id = %s AND institution_id = %s
                                    """, (username, email, generate_password_hash(mobile), student_id, inst_id))
                                    
                                    updated_count += 1
                                    conn.commit()
                                else:
                                    # Skip duplicate (default behavior)
                                    errors.append(f"Row {index+2}: Student with Roll Number '{roll}' already exists in this institution (skipped).")
                                    continue
                            else:
                                # Insert new student
                                cursor.execute("""
                                    INSERT INTO students (name, roll_number, admission_no, class_name, course_name, section, semester, parent_name, mobile, email, address, institution_id, status)
                                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'active')
                                """, (name, roll, admission_no, class_name, course_name, section, semester, parent, mobile, email, address, inst_id))
                                student_id = cursor.lastrowid
                                
                                # Automatically create a user account for the student
                                username = f"{roll}_{inst_id}" # Make it unique per institution
                                hashed_pw = generate_password_hash(mobile)
                                
                                cursor.execute("""
                                    INSERT INTO users (username, email, password, role, institution_id, student_id)
                                    VALUES (%s, %s, %s, 'student', %s, %s)
                                """, (username, email, hashed_pw, inst_id, student_id))
                                
                                inserted_count += 1
                                conn.commit() # Commit each successful insertion
                        except Exception as e:
                            errors.append(f"Row {index+2}: Error processing student data - {e}")
                            conn.rollback() # Rollback only this failed insertion
                    
                    error_message = '; '.join(errors)
                    if not errors:
                        if updated_count > 0:
                            flash(f'Successfully added {inserted_count} new students and updated {updated_count} existing students from Excel.', 'success')
                        else:
                            flash(f'Successfully added {inserted_count} students from Excel.', 'success')
                    else:
                        message_parts = []
                        if inserted_count > 0:
                            message_parts.append(f'Added {inserted_count} new students')
                        if updated_count > 0:
                            message_parts.append(f'Updated {updated_count} existing students')
                        if message_parts:
                            base_msg = f'Successfully {", and ".join(message_parts)}. '
                        else:
                            base_msg = ''
                        flash(f'{base_msg}{len(errors)} issues encountered: {error_message}', 'warning')
                    
                    cursor.close()
                    conn.close()
                else:
                    flash('Database connection failed.', 'danger')
                return redirect(url_for('students'))
            except ImportError as e:
                print(f"ImportError: {e}")
                flash(f'Error: Missing required library. Please install openpyxl and pandas: pip install openpyxl pandas', 'danger')
            except Exception as e:
                import traceback
                print(f"Unexpected error: {e}")
                print(traceback.format_exc())
                flash(f'Error processing Excel file: {str(e)}', 'danger')
        else:
            flash('Invalid file type. Please upload an .xlsx or .xls file.', 'danger')
        return redirect(url_for('students'))
    return render_template('upload_students_excel.html')

@app.route('/download-sample-excel')
@login_required
@role_required(['institution_admin', 'staff'])
def download_sample_excel():
    sample_path = os.path.join(os.path.dirname(__file__), 'sample_students.xlsx')
    return send_file(sample_path, as_attachment=True, download_name='sample_students.xlsx')

@app.route('/add-student', methods=['GET', 'POST'])
@login_required
@role_required(['institution_admin', 'staff'])
def add_student():
    if request.method == 'POST':
        name = request.form['name']
        roll = request.form['roll']
        admission_no = request.form.get('admission_no', None)
        class_name = request.form['class']
        course_name = request.form.get('course_name', None)
        section = request.form['section']
        semester = request.form.get('semester', None)
        parent = request.form['parent']
        mobile = request.form['mobile']
        email = request.form['email'] or None
        address = request.form['address']
        inst_id = session['inst_id']
        
        conn = get_db_connection()
        if conn:
            cursor = get_cursor(conn, dictionary=True)
            try:
                # Insert Student (check which columns exist)
                cursor.execute("SHOW COLUMNS FROM students")
                columns = [col['Field'] for col in cursor.fetchall()]
                
                insert_cols = ['name', 'roll_number', 'parent_name', 'mobile', 'email', 'address', 'institution_id']
                insert_vals = [name, roll, parent, mobile, email, address, inst_id]
                
                if 'admission_no' in columns:
                    insert_cols.append('admission_no')
                    insert_vals.append(admission_no)
                if 'class_name' in columns:
                    insert_cols.append('class_name')
                    insert_vals.append(class_name)
                elif 'class_course' in columns:
                    insert_cols.append('class_course')
                    insert_vals.append(class_name)
                if 'course_name' in columns:
                    insert_cols.append('course_name')
                    insert_vals.append(course_name)
                if 'section' in columns:
                    insert_cols.append('section')
                    insert_vals.append(section)
                elif 'section_semester' in columns:
                    insert_cols.append('section_semester')
                    insert_vals.append(section)
                if 'semester' in columns:
                    insert_cols.append('semester')
                    insert_vals.append(semester)
                if 'status' in columns:
                    insert_cols.append('status')
                    insert_vals.append('active')
                
                placeholders = ', '.join(['%s'] * len(insert_vals))
                query = f"INSERT INTO students ({', '.join(insert_cols)}) VALUES ({placeholders})"
                cursor.execute(query, insert_vals)
                student_id = cursor.lastrowid
                
                # Automatically create a user account for the student
                # Username: Roll Number, Password: Mobile Number (Hashed)
                username = f"{roll}_{inst_id}" # Make it unique per institution
                hashed_pw = generate_password_hash(mobile)
                
                cursor.execute("""
                    INSERT INTO users (username, email, password, role, institution_id, student_id)
                    VALUES (%s, %s, %s, 'student', %s, %s)
                """, (username, email, hashed_pw, inst_id, student_id))
                
                conn.commit()
                flash(f'Student added and account created! Username: {username}', 'success')
                return redirect(url_for('students'))
            except Exception as e:
                conn.rollback()
                flash(f'Error: {e}', 'danger')
            finally:
                cursor.close()
                conn.close()
    return render_template('add_student.html')

@app.route('/edit-student/<int:id>', methods=['GET', 'POST'])
@login_required
@role_required(['institution_admin', 'staff'])
def edit_student(id):
    inst_id = session['inst_id']
    conn = get_db_connection()
    student = None
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        # Check if student belongs to this institution
        cursor.execute("SELECT * FROM students WHERE id = %s AND institution_id = %s", (id, inst_id))
        student = cursor.fetchone()
        
        if not student:
            flash('Student not found or unauthorized.', 'danger')
            return redirect(url_for('students'))
            
        if request.method == 'POST':
            name = request.form['name']
            roll = request.form['roll']
            admission_no = request.form.get('admission_no', None)
            class_name = request.form['class']
            course_name = request.form.get('course_name', None)
            section = request.form['section']
            semester = request.form.get('semester', None)
            parent = request.form['parent']
            mobile = request.form['mobile']
            email = request.form['email'] or None
            address = request.form['address']
            
            try:
                # Update Student (check which columns exist)
                cursor.execute("SHOW COLUMNS FROM students")
                columns = [col['Field'] for col in cursor.fetchall()]
                
                update_cols = ['name=%s', 'roll_number=%s', 'parent_name=%s', 'mobile=%s', 'email=%s', 'address=%s']
                update_vals = [name, roll, parent, mobile, email, address]
                
                if 'admission_no' in columns:
                    update_cols.append('admission_no=%s')
                    update_vals.append(admission_no)
                if 'class_name' in columns:
                    update_cols.append('class_name=%s')
                    update_vals.append(class_name)
                elif 'class_course' in columns:
                    update_cols.append('class_course=%s')
                    update_vals.append(class_name)
                if 'course_name' in columns:
                    update_cols.append('course_name=%s')
                    update_vals.append(course_name)
                if 'section' in columns:
                    update_cols.append('section=%s')
                    update_vals.append(section)
                elif 'section_semester' in columns:
                    update_cols.append('section_semester=%s')
                    update_vals.append(section)
                if 'semester' in columns:
                    update_cols.append('semester=%s')
                    update_vals.append(semester)
                
                update_vals.append(id)
                query = f"UPDATE students SET {', '.join(update_cols)} WHERE id=%s"
                cursor.execute(query, update_vals)
                
                # Also update user account if exists
                cursor.execute("UPDATE users SET email=%s WHERE student_id=%s", (email, id))
                
                conn.commit()
                flash('Student details updated successfully!', 'success')
                return redirect(url_for('students'))
            except Exception as e:
                conn.rollback()
                flash(f'Error updating student: {e}', 'danger')
        
        cursor.close()
        conn.close()
        
    return render_template('edit_student.html', student=student)

@app.route('/view-student/<int:id>')
@login_required
@role_required(['institution_admin', 'staff', 'super_admin'])
def view_student(id):
    inst_id = session.get('inst_id')
    role = session.get('role')
    conn = get_db_connection()
    student_data = None
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        # Super admin can view any student, others only from their institution
        if role == 'super_admin':
            cursor.execute("""
                SELECT s.*, i.name as institution_name 
                FROM students s 
                JOIN institutions i ON s.institution_id = i.id 
                WHERE s.id = %s
            """, (id,))
        else:
            cursor.execute("""
                SELECT s.*, i.name as institution_name 
                FROM students s 
                JOIN institutions i ON s.institution_id = i.id 
                WHERE s.id = %s AND s.institution_id = %s
            """, (id, inst_id))
            
        student_data = cursor.fetchone()
        
        if not student_data:
            flash('Student not found.', 'danger')
            return redirect(url_for('students'))
            
        # Get fee history
        cursor.execute("""
            SELECT sf.*, fc.name as category_name 
            FROM student_fees sf 
            JOIN fee_categories fc ON sf.category_id = fc.id 
            WHERE sf.student_id = %s
        """, (id,))
        fees = cursor.fetchall()
        
        # Get payment history
        cursor.execute("""
            SELECT p.*, fc.name as category_name 
            FROM payments p 
            JOIN student_fees sf ON p.fee_id = sf.id 
            JOIN fee_categories fc ON sf.category_id = fc.id 
            WHERE sf.student_id = %s
            ORDER BY p.payment_date DESC
        """, (id,))
        payments = cursor.fetchall()
        
        cursor.close()
        conn.close()
        return render_template('view_student.html', student=student_data, fees=fees, payments=payments)

@app.route('/delete-student/<int:id>')
@login_required
@role_required(['institution_admin'])
def delete_student(id):
    inst_id = session['inst_id']
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=False)
        try:
            # Check if student belongs to this institution
            cursor.execute("SELECT id FROM students WHERE id = %s AND institution_id = %s", (id, inst_id))
            if cursor.fetchone():
                cursor.execute("DELETE FROM students WHERE id = %s", (id,))
                conn.commit()
                flash('Student deleted successfully!', 'success')
            else:
                flash('Unauthorized action.', 'danger')
        except Exception as e:
            conn.rollback()
            flash(f'Error deleting student: {e}', 'danger')
        finally:
            cursor.close()
            conn.close()
    return redirect(url_for('students'))

# --- FEE MANAGEMENT ---

@app.route('/fees')
@login_required
@role_required(['institution_admin', 'staff'])
def fees():
    inst_id = session['inst_id']
    conn = get_db_connection()
    categories = []
    student_fees_list = []
    students_list = []
    class_names = []
    course_names = []
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("SELECT * FROM fee_categories WHERE institution_id = %s", (inst_id,))
        categories = cursor.fetchall()
        
        cursor.execute("""
            SELECT sf.*, s.name as student_name, s.roll_number, fc.name as category_name 
            FROM student_fees sf 
            JOIN students s ON sf.student_id = s.id 
            JOIN fee_categories fc ON sf.category_id = fc.id 
            WHERE sf.institution_id = %s
        """, (inst_id,))
        student_fees_list = cursor.fetchall()

        cursor.execute("SELECT id, name, roll_number, class_name, course_name, section FROM students WHERE institution_id = %s", (inst_id,))
        students_list = cursor.fetchall()
        
        # Get distinct class and course names for filtering
        cursor.execute("SELECT DISTINCT class_name FROM students WHERE institution_id = %s AND class_name IS NOT NULL ORDER BY class_name", (inst_id,))
        class_names = [row['class_name'] for row in cursor.fetchall()]
        
        cursor.execute("SELECT DISTINCT course_name FROM students WHERE institution_id = %s AND course_name IS NOT NULL ORDER BY course_name", (inst_id,))
        course_names = [row['course_name'] for row in cursor.fetchall()]
        
        cursor.close()
        conn.close()
    return render_template('fees.html', categories=categories, student_fees=student_fees_list, students_list=students_list, class_names=class_names, course_names=course_names)

@app.route('/add-fee-category', methods=['POST'])
@login_required
@role_required(['institution_admin'])
def add_fee_category():
    name = request.form['name']
    inst_id = session['inst_id']
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=False)
        cursor.execute("INSERT INTO fee_categories (name, institution_id) VALUES (%s, %s)", (name, inst_id))
        conn.commit()
        cursor.close()
        conn.close()
        flash('Fee category added!', 'success')
    return redirect(url_for('fees'))

@app.route('/assign-fee', methods=['POST'])
@login_required
@role_required(['institution_admin', 'staff'])
def assign_fee():
    student_ids = request.form.getlist('student_ids')
    category_id = request.form['category_id']
    try:
        amount = Decimal(request.form['amount'])
    except:
        flash('Invalid amount entered.', 'danger')
        return redirect(url_for('fees'))
        
    due_date = request.form['due_date']
    academic_year = request.form['academic_year']
    installment_option = request.form['installment_option']
    inst_id = session['inst_id']
    
    if not student_ids:
        flash('Please select at least one student.', 'danger')
        return redirect(url_for('fees'))
    
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        try:
            success_count = 0
            skip_count = 0
            
            for student_id in student_ids:
                try:
                    # Check if fee already assigned to this student
                    cursor.execute("""
                        SELECT id FROM student_fees 
                        WHERE student_id = %s AND category_id = %s AND academic_year = %s AND institution_id = %s
                    """, (student_id, category_id, academic_year, inst_id))
                    
                    if cursor.fetchone():
                        skip_count += 1
                        continue
                    
                    # Assign fee
                    cursor.execute("""
                        INSERT INTO student_fees (student_id, category_id, amount, due_date, academic_year, installment_option, institution_id)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """, (student_id, category_id, amount, due_date, academic_year, installment_option, inst_id))
                    success_count += 1
                except Exception as e:
                    print(f"Error assigning fee to student {student_id}: {e}")
                    continue
            
            conn.commit()
            
            if success_count > 0:
                message = f'Successfully assigned fee to {success_count} student(s)'
                if skip_count > 0:
                    message += f'. {skip_count} student(s) skipped (fee already assigned)'
                flash(message, 'success')
            else:
                if skip_count > 0:
                    flash(f'No fees assigned. {skip_count} student(s) already have this fee assigned.', 'warning')
                else:
                    flash('No fees assigned.', 'danger')
        except Exception as e:
            flash(f'Error assigning fees: {e}', 'danger')
        finally:
            cursor.close()
            conn.close()
    return redirect(url_for('fees'))

# --- PAYMENT MANAGEMENT ---

@app.route('/payments')
@login_required
@role_required(['institution_admin', 'staff'])
def payments():
    inst_id = session['inst_id']
    conn = get_db_connection()
    payments_list = []
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("""
            SELECT p.*, s.name as student_name, s.roll_number, fc.name as category_name 
            FROM payments p 
            JOIN student_fees sf ON p.student_fee_id = sf.id 
            JOIN students s ON sf.student_id = s.id 
            JOIN fee_categories fc ON sf.category_id = fc.id 
            WHERE p.institution_id = %s 
            ORDER BY p.payment_date DESC
        """, (inst_id,))
        payments_list = cursor.fetchall()
        cursor.close()
        conn.close()
    return render_template('payments.html', payments=payments_list)

@app.route('/record-payment', methods=['POST'])
@login_required
@role_required(['institution_admin', 'staff'])
def record_payment():
    fee_id = request.form['fee_id']
    try:
        amount = Decimal(request.form['amount'])
    except:
        flash('Invalid amount entered.', 'danger')
        return redirect(url_for('fees'))
        
    method = request.form['method']
    tx_id = request.form['transaction_id']
    inst_id = session['inst_id']
    
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        try:
            # Get fee details
            cursor.execute("SELECT amount, status FROM student_fees WHERE id = %s", (fee_id,))
            fee = cursor.fetchone()
            
            # Calculate total paid for this fee
            cursor.execute("SELECT SUM(amount_paid) as paid FROM payments WHERE student_fee_id = %s", (fee_id,))
            res = cursor.fetchone()
            already_paid = Decimal(res['paid'] or 0)
            
            new_total_paid = already_paid + amount
            
            if new_total_paid > Decimal(fee['amount']):
                flash(f'Payment exceeds fee amount! Total paid would be {new_total_paid}, but fee is {fee["amount"]}', 'danger')
                return redirect(url_for('fees'))
            
            # Record payment
            cursor.execute("""
                INSERT INTO payments (student_fee_id, amount_paid, payment_method, transaction_id, institution_id)
                VALUES (%s, %s, %s, %s, %s)
            """, (fee_id, amount, method, tx_id, inst_id))
            payment_id = cursor.lastrowid
            
            # Generate Receipt Number
            receipt_no = f"RCPT-{datetime.now().strftime('%Y%m%d')}-{payment_id}"
            cursor.execute("INSERT INTO receipts (payment_id, receipt_number) VALUES (%s, %s)", (payment_id, receipt_no))
            
            # Update Fee Status
            status = 'paid' if new_total_paid == Decimal(fee['amount']) else 'partial'
            cursor.execute("UPDATE student_fees SET status = %s WHERE id = %s", (status, fee_id))
            
            conn.commit()
            flash('Payment recorded and receipt generated!', 'success')
        except Exception as e:
            conn.rollback()
            flash(f'Error recording payment: {e}', 'danger')
        finally:
            cursor.close()
            conn.close()
    return redirect(url_for('payments'))

# --- REPORTS & RECEIPTS ---

@app.route('/receipt/<int:payment_id>')
@login_required
def receipt(payment_id):
    conn = get_db_connection()
    receipt_data = {}
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("""
            SELECT p.*, r.receipt_number, s.name as student_name, s.roll_number, 
                   COALESCE(s.class_name, s.class_course) as class_name, 
                   COALESCE(s.section, s.section_semester) as section_name, 
                   fc.name as category_name, 
                   i.name as inst_name, i.address as inst_address, i.contact_email, i.contact_phone,
                   sf.amount as total_fee_amount
            FROM payments p
            JOIN receipts r ON p.id = r.payment_id
            JOIN student_fees sf ON p.student_fee_id = sf.id
            JOIN students s ON sf.student_id = s.id
            JOIN fee_categories fc ON sf.category_id = fc.id
            JOIN institutions i ON p.institution_id = i.id
            WHERE p.id = %s
        """, (payment_id,))
        receipt_data = cursor.fetchone()
        
        if receipt_data:
            # Security check: Admin can only see their own inst receipts
            if session['role'] != 'super_admin' and receipt_data['institution_id'] != session['inst_id']:
                flash('Unauthorized access.', 'danger')
                return redirect(url_for('dashboard'))
                
            # Calculate remaining balance
            cursor.execute("SELECT SUM(amount_paid) as paid FROM payments WHERE student_fee_id = %s", (receipt_data['student_fee_id'],))
            res = cursor.fetchone()
            total_paid = Decimal(res['paid'] or 0)
            receipt_data['remaining'] = Decimal(receipt_data['total_fee_amount']) - total_paid
            
        cursor.close()
        conn.close()
    
    if not receipt_data:
        flash('Receipt not found.', 'danger')
        return redirect(url_for('dashboard'))
        
    return render_template('receipt.html', data=receipt_data)

# --- STUDENT ROUTES ---

@app.route('/student-dashboard')
@login_required
@role_required(['student'])
def student_dashboard():
    student_id = session['student_id']
    conn = get_db_connection()
    student_info = {}
    fees_data = []
    payments_history = []
    files_data = []
    
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        # Get student details
        cursor.execute("SELECT * FROM students WHERE id = %s", (student_id,))
        student_info = cursor.fetchone()
        
        # Get assigned fees
        cursor.execute("""
            SELECT sf.*, fc.name as category_name 
            FROM student_fees sf 
            JOIN fee_categories fc ON sf.category_id = fc.id 
            WHERE sf.student_id = %s
        """, (student_id,))
        fees_data = cursor.fetchall()
        
        # Get payment history
        cursor.execute("""
            SELECT p.*, fc.name as category_name 
            FROM payments p 
            JOIN student_fees sf ON p.fee_id = sf.id 
            JOIN fee_categories fc ON sf.category_id = fc.id 
            WHERE sf.student_id = %s 
            ORDER BY p.payment_date DESC
        """, (student_id,))
        payments_history = cursor.fetchall()
        
        # Get files for the student
        cursor.execute("""
            SELECT f.*, u.username as uploaded_by_name 
            FROM institution_files f 
            JOIN users u ON f.uploaded_by = u.id 
            WHERE f.institution_id = %s AND (f.student_id = %s OR f.course_id = %s OR (f.student_id IS NULL AND f.course_id IS NULL))
            ORDER BY f.created_at DESC
        """, (student_info['institution_id'], student_id, student_info['course_name']))
        files_data = cursor.fetchall()
        
        cursor.close()
        conn.close()
        
    return render_template('student_dashboard.html', student=student_info, fees=fees_data, payments=payments_history, files=files_data)

@app.route('/reports')
@login_required
@role_required(['institution_admin', 'staff'])
def reports():
    inst_id = session['inst_id']
    conn = get_db_connection()
    report_data = {}
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        
        # Collection by Category
        cursor.execute("""
            SELECT fc.name, COALESCE(SUM(p.amount_paid), 0) as total 
            FROM payments p 
            JOIN student_fees sf ON p.student_fee_id = sf.id 
            JOIN fee_categories fc ON sf.category_id = fc.id 
            WHERE p.institution_id = %s 
            GROUP BY fc.name
        """, (inst_id,))
        report_data['by_category'] = cursor.fetchall()
        
        # Payment Status counts
        cursor.execute("SELECT status, COUNT(*) as count FROM student_fees WHERE institution_id = %s GROUP BY status", (inst_id,))
        report_data['status_counts'] = cursor.fetchall()
        
        # Daily collection (last 7 days)
        cursor.execute("""
            SELECT DATE(payment_date) as date, COALESCE(SUM(amount_paid), 0) as total 
            FROM payments 
            WHERE institution_id = %s AND payment_date >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)
            GROUP BY DATE(payment_date) 
            ORDER BY date ASC
        """, (inst_id,))
        report_data['daily_collection'] = cursor.fetchall()
        
        cursor.close()
        conn.close()
    return render_template('reports.html', report_data=report_data)

@app.route('/settings', methods=['GET', 'POST'])
@login_required
@role_required(['institution_admin'])
def settings():
    inst_id = session['inst_id']
    conn = get_db_connection()
    institution = None
    
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("SELECT * FROM institutions WHERE id = %s", (inst_id,))
        institution = cursor.fetchone()
        
        if request.method == 'POST':
            upi_id = request.form.get('upi_id', '')
            upi_name = request.form.get('upi_name', '')
            
            cursor.execute("""
                UPDATE institutions 
                SET upi_id = %s, upi_name = %s 
                WHERE id = %s
            """, (upi_id, upi_name, inst_id))
            conn.commit()
            flash('UPI settings updated successfully!', 'success')
            return redirect(url_for('settings'))
        
        cursor.close()
        conn.close()
    
    return render_template('settings.html', institution=institution)

@app.route('/upi-qr')
def generate_upi_qr():
    try:
        import urllib.parse
        
        # Get parameters
        amount = request.args.get('amount')
        tn = request.args.get('tn', '')  # Transaction note/fee type
        pn = request.args.get('pn', '')  # Student name
        
        # Get institution ID
        inst_id = None
        upi_id = None
        merchant_name = None
        
        if session.get('role') == 'institution_admin':
            inst_id = session['inst_id']
        elif session.get('role') == 'student':
            student_id = session.get('student_id')
            if student_id:
                conn = get_db_connection()
                if conn:
                    cursor = get_cursor(conn, dictionary=True)
                    cursor.execute("SELECT institution_id FROM students WHERE id = %s", (student_id,))
                    student = cursor.fetchone()
                    if student:
                        inst_id = student['institution_id']
                    cursor.close()
                    conn.close()
        
        if not inst_id:
            return send_file(os.path.join(os.path.dirname(__file__), 'static', 'images', 'placeholder.png'), mimetype='image/png')
        
        # Get institution details
        conn = get_db_connection()
        if not conn:
            return send_file(os.path.join(os.path.dirname(__file__), 'static', 'images', 'placeholder.png'), mimetype='image/png')
        
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("SELECT upi_id, upi_name, name FROM institutions WHERE id = %s", (inst_id,))
        institution = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if not institution or not institution['upi_id']:
            return send_file(os.path.join(os.path.dirname(__file__), 'static', 'images', 'placeholder.png'), mimetype='image/png')
        
        if not QRCODE_AVAILABLE:
            return send_file(os.path.join(os.path.dirname(__file__), 'static', 'images', 'placeholder.png'), mimetype='image/png')
        
        # Build UPI URL with all parameters
        upi_id = institution['upi_id']
        merchant_name = institution['upi_name'] or institution['name']
        
        # URL encode all parameters
        params = {
            'pa': upi_id,
            'pn': merchant_name,
            'cu': 'INR'
        }
        
        if amount:
            params['am'] = str(amount)
        if tn:
            params['tn'] = tn
        if pn:
            params['pn'] = pn
        
        # Build final UPI URL
        upi_url = 'upi://pay?' + urllib.parse.urlencode(params)
        
        # Generate QR code
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=12,
            border=4,
        )
        qr.add_data(upi_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#000000", back_color="#FFFFFF")
        
        img_io = io.BytesIO()
        img.save(img_io, format='PNG')
        img_io.seek(0)
        
        # Check if download requested
        download = request.args.get('download')
        if download:
            return send_file(
                img_io, 
                mimetype='image/png', 
                as_attachment=True, 
                download_name=f'{merchant_name.replace(" ", "_")}_UPI_QR.png'
            )
        
        return send_file(img_io, mimetype='image/png')
        
    except Exception as e:
        print(f"QR generation error: {e}")
        return send_file(os.path.join(os.path.dirname(__file__), 'static', 'images', 'placeholder.png'), mimetype='image/png')

@app.route('/upi-payment-verification/<int:student_id>/<int:fee_id>', methods=['GET', 'POST'])
def upi_payment_verification(student_id, fee_id):
    if not session.get(f'verified_student_{student_id}'):
        return redirect(url_for('student_confirm', student_id=student_id))
    conn = get_db_connection()
    if not conn:
        flash('Database connection failed.', 'danger')
        return redirect(url_for('student_portal_dashboard', student_id=student_id))
    
    cursor = get_cursor(conn, dictionary=True)
    cursor.execute("""
        SELECT sf.*, fc.name as category_name, s.name as student_name, s.institution_id, i.upi_id, i.upi_name, i.name as institution_name
        FROM student_fees sf 
        JOIN fee_categories fc ON sf.category_id = fc.id 
        JOIN students s ON sf.student_id = s.id 
        JOIN institutions i ON sf.institution_id = i.id
        WHERE sf.id = %s AND sf.student_id = %s
    """, (fee_id, student_id))
    fee = cursor.fetchone()
    
    if fee:
        cursor.execute("SELECT SUM(amount_paid) as paid FROM payments WHERE student_fee_id = %s", (fee_id,))
        already_paid = cursor.fetchone()['paid'] or 0
        fee['remaining'] = Decimal(fee['amount']) - Decimal(already_paid)
    
    if not fee:
        flash('Fee not found.', 'danger')
        cursor.close()
        conn.close()
        return redirect(url_for('student_portal_dashboard', student_id=student_id))
    
    if request.method == 'POST':
        transaction_id = request.form.get('transaction_id')
        amount = Decimal(request.form.get('amount'))
        receipt_file = request.files.get('receipt')
        
        if not transaction_id or not amount:
            flash('Please enter transaction ID and amount.', 'danger')
            cursor.close()
            conn.close()
            return redirect(request.url)
        
        if not receipt_file or receipt_file.filename == '':
            flash('Please upload payment receipt.', 'danger')
            cursor.close()
            conn.close()
            return redirect(request.url)
        
        try:
            # Create uploads directory if it doesn't exist
            upload_dir = os.path.join(os.path.dirname(__file__), 'uploads', 'receipts')
            os.makedirs(upload_dir, exist_ok=True)
            
            # Generate unique filename
            filename = f"{student_id}_{fee_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}_{os.urandom(2).hex()}{os.path.splitext(receipt_file.filename)[1]}"
            filepath = os.path.join(upload_dir, filename)
            
            # Save file
            receipt_file.save(filepath)
            
            receipt_no = f"RCPT-{datetime.now().strftime('%Y%m%d')}-{os.urandom(3).hex().upper()}"
            cursor.execute("""
                INSERT INTO payments (student_fee_id, student_id, amount_paid, payment_method, transaction_id, receipt_number, receipt_file, payment_verified, institution_id)
                VALUES (%s, %s, %s, 'UPI', %s, %s, %s, TRUE, %s)
            """, (fee_id, student_id, amount, transaction_id, receipt_no, filename, fee['institution_id']))
            payment_id = cursor.lastrowid
            
            cursor.execute("SELECT SUM(amount_paid) as total_paid FROM payments WHERE student_fee_id = %s", (fee_id,))
            res = cursor.fetchone()
            total_paid = Decimal(res['total_paid'] or 0)
            pending_amount = Decimal(fee['amount']) - total_paid
            new_status = 'paid' if total_paid >= Decimal(fee['amount']) else 'partial'
            cursor.execute("UPDATE student_fees SET status = %s, paid_amount = %s, pending_amount = %s WHERE id = %s", (new_status, total_paid, pending_amount, fee_id))
            
            conn.commit()
            flash('Payment successful! Receipt generated.', 'success')
            cursor.close()
            conn.close()
            return redirect(url_for('student_portal_receipt', payment_id=payment_id))
        except Exception as e:
            conn.rollback()
            flash(f'Error recording payment: {e}', 'danger')
    
    cursor.close()
    conn.close()
    return render_template('upi_payment_verification.html', fee=fee, student_id=student_id)

@app.route('/uploads/receipts/<filename>')
@login_required
@role_required(['institution_admin', 'staff'])
def serve_receipt(filename):
    upload_dir = os.path.join(os.path.dirname(__file__), 'uploads', 'receipts')
    return send_file(os.path.join(upload_dir, filename))

@app.route('/payment-verifications')
@login_required
@role_required(['institution_admin', 'staff'])
def payment_verifications():
    inst_id = session['inst_id']
    conn = get_db_connection()
    payments = []
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("""
            SELECT p.*, s.name as student_name, s.roll_number, fc.name as category_name
            FROM payments p 
            JOIN students s ON p.student_id = s.id 
            JOIN student_fees sf ON p.student_fee_id = sf.id
            JOIN fee_categories fc ON sf.category_id = fc.id
            WHERE p.institution_id = %s AND p.receipt_file IS NOT NULL
            ORDER BY p.payment_date DESC
        """, (inst_id,))
        payments = cursor.fetchall()
        cursor.close()
        conn.close()
    return render_template('payment_verifications.html', payments=payments)

@app.route('/verify-payment/<int:payment_id>', methods=['POST'])
@login_required
@role_required(['institution_admin', 'staff'])
def verify_payment(payment_id):
    inst_id = session['inst_id']
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        try:
            cursor.execute("SELECT * FROM payments WHERE id = %s AND institution_id = %s", (payment_id, inst_id))
            payment = cursor.fetchone()
            if not payment:
                flash('Payment not found.', 'danger')
                return redirect(url_for('payment_verifications'))
            
            cursor.execute("UPDATE payments SET payment_verified = TRUE WHERE id = %s", (payment_id,))
            
            cursor.execute("SELECT SUM(amount_paid) as total_paid FROM payments WHERE student_fee_id = %s", (payment['student_fee_id'],))
            res = cursor.fetchone()
            total_paid = Decimal(res['total_paid'] or 0)
            cursor.execute("SELECT amount FROM student_fees WHERE id = %s", (payment['student_fee_id'],))
            fee = cursor.fetchone()
            pending_amount = Decimal(fee['amount']) - total_paid
            new_status = 'paid' if total_paid >= Decimal(fee['amount']) else 'partial'
            cursor.execute("UPDATE student_fees SET status = %s, paid_amount = %s, pending_amount = %s WHERE id = %s", (new_status, total_paid, pending_amount, payment['student_fee_id']))
            
            conn.commit()
            flash('Payment verified successfully!', 'success')
        except Exception as e:
            conn.rollback()
            flash(f'Error verifying payment: {e}', 'danger')
        finally:
            cursor.close()
            conn.close()
    return redirect(url_for('payment_verifications'))

@app.route('/reject-payment/<int:payment_id>', methods=['POST'])
@login_required
@role_required(['institution_admin', 'staff'])
def reject_payment(payment_id):
    inst_id = session['inst_id']
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        try:
            cursor.execute("SELECT * FROM payments WHERE id = %s AND institution_id = %s", (payment_id, inst_id))
            payment = cursor.fetchone()
            if not payment:
                flash('Payment not found.', 'danger')
                return redirect(url_for('payment_verifications'))
            
            cursor.execute("DELETE FROM payments WHERE id = %s", (payment_id,))
            
            cursor.execute("SELECT SUM(amount_paid) as total_paid FROM payments WHERE student_fee_id = %s", (payment['student_fee_id'],))
            res = cursor.fetchone()
            total_paid = Decimal(res['total_paid'] or 0)
            cursor.execute("SELECT amount FROM student_fees WHERE id = %s", (payment['student_fee_id'],))
            fee = cursor.fetchone()
            pending_amount = Decimal(fee['amount']) - total_paid
            new_status = 'paid' if total_paid >= Decimal(fee['amount']) else 'partial' if total_paid > 0 else 'unpaid'
            cursor.execute("UPDATE student_fees SET status = %s, paid_amount = %s, pending_amount = %s WHERE id = %s", (new_status, total_paid, pending_amount, payment['student_fee_id']))
            
            if payment['receipt_file']:
                upload_dir = os.path.join(os.path.dirname(__file__), 'uploads', 'receipts')
                filepath = os.path.join(upload_dir, payment['receipt_file'])
                if os.path.exists(filepath):
                    os.remove(filepath)
            
            conn.commit()
            flash('Payment rejected successfully!', 'warning')
        except Exception as e:
            conn.rollback()
            flash(f'Error rejecting payment: {e}', 'danger')
        finally:
            cursor.close()
            conn.close()
    return redirect(url_for('payment_verifications'))

# --- INSTITUTION FILE MANAGEMENT ---

@app.route('/upload-institution-file', methods=['GET', 'POST'])
@login_required
@role_required(['institution_admin', 'staff'])
def upload_institution_file():
    inst_id = session['inst_id']
    
    if request.method == 'POST':
        user_id = session['user_id']
        
        if 'file' not in request.files:
            flash('No file selected!', 'danger')
            return redirect(request.url)
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected!', 'danger')
            return redirect(request.url)
        
        title = request.form.get('title', file.filename)
        description = request.form.get('description', '')
        course_name = request.form.get('course_name', '')
        student_id = request.form.get('student_id', None)
        
        upload_dir = os.path.join(os.path.dirname(__file__), 'uploads', 'institution_files')
        os.makedirs(upload_dir, exist_ok=True)
        
        file_ext = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else ''
        new_filename = f"inst_{inst_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{file_ext}"
        filepath = os.path.join(upload_dir, new_filename)
        file.save(filepath)
        
        file_size = os.path.getsize(filepath)
        
        conn = get_db_connection()
        if conn:
            cursor = get_cursor(conn, dictionary=True)
            try:
                cursor.execute("""
                    INSERT INTO institution_files (institution_id, title, description, file_path, file_type, file_size, uploaded_by, course_id, student_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (inst_id, title, description, new_filename, file_ext, file_size, user_id, course_name if course_name else None, student_id if student_id else None))
                conn.commit()
                flash('File uploaded successfully!', 'success')
            except Exception as e:
                conn.rollback()
                os.remove(filepath)
                flash(f'Error uploading file: {e}', 'danger')
            finally:
                cursor.close()
                conn.close()
        
        return redirect(url_for('institution_dashboard'))
    
    # Get courses and students for the form
    conn = get_db_connection()
    courses = []
    students = []
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        cursor.execute("SELECT DISTINCT course_name FROM students WHERE institution_id = %s AND course_name IS NOT NULL ORDER BY course_name", (inst_id,))
        courses = cursor.fetchall()
        cursor.execute("SELECT id, name, roll_number, course_name FROM students WHERE institution_id = %s AND status = 'active' ORDER BY name", (inst_id,))
        students = cursor.fetchall()
        cursor.close()
        conn.close()
    
    return render_template('institution_dashboard.html', courses=courses, students=students)

@app.route('/download-institution-file/<int:file_id>')
@login_required
def download_institution_file(file_id):
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        
        # Check user role
        if session.get('role') in ['institution_admin', 'staff']:
            inst_id = session['inst_id']
            cursor.execute("SELECT * FROM institution_files WHERE id = %s AND institution_id = %s", (file_id, inst_id))
        elif session.get('role') == 'student':
            student_id = session.get('student_id')
            # Get student info
            cursor.execute("SELECT institution_id, course_name FROM students WHERE id = %s", (student_id,))
            student = cursor.fetchone()
            if student:
                # Student can download files that are:
                # - Assigned to them specifically
                # - Assigned to their course
                # - Public (no student/course assigned)
                cursor.execute("""
                    SELECT f.* FROM institution_files f 
                    WHERE f.id = %s AND f.institution_id = %s 
                    AND (f.student_id = %s OR f.course_id = %s OR (f.student_id IS NULL AND f.course_id IS NULL))
                """, (file_id, student['institution_id'], student_id, student['course_name']))
        else:
            file_record = None
        
        file_record = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if file_record:
            upload_dir = os.path.join(os.path.dirname(__file__), 'uploads', 'institution_files')
            filepath = os.path.join(upload_dir, file_record['file_path'])
            if os.path.exists(filepath):
                return send_file(filepath, as_attachment=True, download_name=file_record['title'])
    
    flash('File not found or unauthorized!', 'danger')
    if session.get('role') == 'student':
        return redirect(url_for('student_dashboard'))
    return redirect(url_for('institution_dashboard'))

@app.route('/delete-institution-file/<int:file_id>', methods=['POST'])
@login_required
@role_required(['institution_admin', 'staff'])
def delete_institution_file(file_id):
    inst_id = session['inst_id']
    conn = get_db_connection()
    if conn:
        cursor = get_cursor(conn, dictionary=True)
        try:
            cursor.execute("SELECT * FROM institution_files WHERE id = %s AND institution_id = %s", (file_id, inst_id))
            file_record = cursor.fetchone()
            
            if file_record:
                upload_dir = os.path.join(os.path.dirname(__file__), 'uploads', 'institution_files')
                filepath = os.path.join(upload_dir, file_record['file_path'])
                
                cursor.execute("DELETE FROM institution_files WHERE id = %s", (file_id,))
                conn.commit()
                
                if os.path.exists(filepath):
                    os.remove(filepath)
                
                flash('File deleted successfully!', 'success')
            else:
                flash('File not found!', 'danger')
        except Exception as e:
            conn.rollback()
            flash(f'Error deleting file: {e}', 'danger')
        finally:
            cursor.close()
            conn.close()
    
    return redirect(url_for('institution_dashboard'))

if __name__ == '__main__':
    with app.app_context():
        init_db()
    app.run(debug=True)
