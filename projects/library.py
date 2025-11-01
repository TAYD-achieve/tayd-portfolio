import os
import sqlite3
import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import cv2
import numpy as np
from werkzeug.security import generate_password_hash, check_password_hash
import base64
from io import BytesIO
from PIL import Image
import json
import time
import threading
import hashlib

app = Flask(__name__)
app.secret_key = 'amara-raja-vidyalayam-library-2024'

# Database initialization with connection pooling
def get_db_connection():
    """Get database connection with retry logic to handle locks"""
    max_retries = 5
    retry_delay = 0.1
    
    for attempt in range(max_retries):
        try:
            conn = sqlite3.connect('library.db', timeout=30)
            conn.row_factory = sqlite3.Row
            # Enable WAL mode for better concurrency
            conn.execute('PRAGMA journal_mode=WAL')
            conn.execute('PRAGMA busy_timeout=5000')
            return conn
        except sqlite3.OperationalError as e:
            if 'locked' in str(e) and attempt < max_retries - 1:
                time.sleep(retry_delay)
                retry_delay *= 2
            else:
                raise e
    return None

def init_db():
    conn = get_db_connection()
    c = conn.cursor()
    
    # Students table with password authentication
    c.execute('''CREATE TABLE IF NOT EXISTS students
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  student_id TEXT UNIQUE,
                  name TEXT NOT NULL,
                  class TEXT NOT NULL,
                  section TEXT NOT NULL,
                  password_hash TEXT,
                  created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Books table
    c.execute('''CREATE TABLE IF NOT EXISTS books
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  title TEXT NOT NULL,
                  author TEXT,
                  isbn TEXT,
                  quantity INTEGER DEFAULT 1,
                  available INTEGER DEFAULT 1)''')
    
    # Transactions table
    c.execute('''CREATE TABLE IF NOT EXISTS transactions
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  student_id TEXT NOT NULL,
                  book_title TEXT NOT NULL,
                  issue_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  due_date TIMESTAMP,
                  return_date TIMESTAMP,
                  status TEXT DEFAULT 'issued',
                  FOREIGN KEY (student_id) REFERENCES students (student_id))''')
    
    # Admin table
    c.execute('''CREATE TABLE IF NOT EXISTS admin
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  username TEXT UNIQUE,
                  password_hash TEXT)''')
    
    # Insert default admin if not exists
    c.execute("SELECT * FROM admin WHERE username = 'Thaneesh'")
    if not c.fetchone():
        password_hash = generate_password_hash('13122009')
        c.execute("INSERT INTO admin (username, password_hash) VALUES (?, ?)", 
                 ('Thaneesh', password_hash))
    
    # Insert sample books
    c.execute("SELECT COUNT(*) FROM books")
    if c.fetchone()[0] == 0:
        sample_books = [
            ('Mathematics Class 10', 'NCERT', '9788174508144', 10),
            ('Science Class 9', 'NCERT', '9788174508137', 8),
            ('English Literature', 'Oxford Press', '9780198060855', 5),
            ('History of India', 'R.S. Sharma', '9780143431247', 3),
            ('Computer Fundamentals', 'P.K. Sinha', '9788176567527', 7),
            ('Physics Class 11', 'NCERT', '9788174508151', 6),
            ('Chemistry Class 12', 'NCERT', '9788174508168', 4),
            ('Biology Class 10', 'NCERT', '9788174508175', 5)
        ]
        c.executemany('INSERT INTO books (title, author, isbn, quantity) VALUES (?, ?, ?, ?)', sample_books)
    
    # Check if password_hash column exists in students table, if not add it
    try:
        c.execute("SELECT password_hash FROM students LIMIT 1")
    except sqlite3.OperationalError:
        # Column doesn't exist, add it
        c.execute("ALTER TABLE students ADD COLUMN password_hash TEXT")
    
    conn.commit()
    conn.close()

init_db()

def parse_datetime(datetime_str):
    """Safely parse datetime string with multiple format support"""
    if not datetime_str:
        return None
    
    # Remove microseconds if present
    if '.' in datetime_str:
        datetime_str = datetime_str.split('.')[0]
    
    # Try different datetime formats
    formats = [
        '%Y-%m-%d %H:%M:%S',
        '%Y-%m-%d %H:%M',
        '%Y-%m-%d'
    ]
    
    for fmt in formats:
        try:
            return datetime.datetime.strptime(datetime_str, fmt)
        except ValueError:
            continue
    
    # If all formats fail, return current date as fallback
    return datetime.datetime.now()

def print_startup_message():
    """Print startup message with URLs"""
    print("\n" + "="*70)
    print("🚀 LIBRARY MANAGEMENT SYSTEM IS RUNNING!")
    print("="*70)
    print("📖 Amara Raja Vidyalayam, Diguvamagham")
    
    print("💻 Local Access: http://127.0.0.1:5000")
    print("🌐 Network Access: http://[YOUR-IP]:5000")
    print("   ↳ Replace [YOUR-IP] with your computer's IP address")
    
    print("🔑 Admin Login: Username 'Thaneesh', Password '13122009'")
    print("🔑 Student Login: Use Student ID and Password (set by admin)")
    print("="*70)
    
    print("\nTo access from other devices:")
    print("1. Find your IP address (ipconfig on Windows, ifconfig on Mac/Linux)")
    print("2. Replace [YOUR-IP] with your actual IP address")
    print("3. Access via: http://YOUR-ACTUAL-IP:5000")
    print("="*70)
    
    print("\n")

# Routes
@app.route('/')
def home():
    return '''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Amara Raja Vidyalayam Library</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
        <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
        <style>
            body {
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                min-height: 100vh;
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            }
            .library-card {
                background: rgba(255, 255, 255, 0.95);
                border-radius: 20px;
                box-shadow: 0 15px 35px rgba(0, 0, 0, 0.1);
                backdrop-filter: blur(10px);
                border: 1px solid rgba(255, 255, 255, 0.2);
            }
            .title-main {
                font-size: 3rem;
                font-weight: bold;
                color: #2c3e50;
                text-shadow: 2px 2px 4px rgba(0,0,0,0.1);
            }
            .title-sub {
                font-size: 1.8rem;
                color: #34495e;
                font-style: italic;
            }
            .title-system {
                font-size: 2.2rem;
                color: #e74c3c;
                font-weight: 300;
                letter-spacing: 2px;
            }
            .btn-custom {
                background: linear-gradient(45deg, #667eea, #764ba2);
                border: none;
                border-radius: 25px;
                padding: 12px 30px;
                font-weight: 600;
                transition: all 0.3s ease;
            }
            .btn-custom:hover {
                transform: translateY(-2px);
                box-shadow: 0 5px 15px rgba(0,0,0,0.2);
            }
            .admin-btn {
                position: absolute;
                top: 20px;
                right: 20px;
            }
        </style>
    </head>
    <body class="d-flex align-items-center">
        <div class="container">
            <a href="/admin_login" class="btn btn-light admin-btn">
                <i class="fas fa-user-shield"></i> Admin Login
            </a>
            
            <div class="row justify-content-center">
                <div class="col-md-8">
                    <div class="library-card p-5 text-center">
                        <div class="mb-5">
                            <h1 class="title-main mb-2">Amara Raja Vidyalayam</h1>
                            <h2 class="title-sub mb-3">Diguvamagham</h2>
                            <h3 class="title-system mb-4">Library Management System</h3>
                        </div>
                        
                        <div class="row justify-content-center">
                            <div class="col-md-6">
                                <form action="/student_login" method="POST" class="mb-4">
                                    <div class="mb-3">
                                        <label for="student_id" class="form-label">Student ID</label>
                                        <input type="text" class="form-control form-control-lg" id="student_id" 
                                               name="student_id" placeholder="Enter your Student ID" required>
                                    </div>
                                    <div class="mb-3">
                                        <label for="password" class="form-label">Password</label>
                                        <input type="password" class="form-control form-control-lg" id="password" 
                                               name="password" placeholder="Enter your password" required>
                                    </div>
                                    <button type="submit" class="btn btn-custom btn-lg w-100 text-white">
                                        <i class="fas fa-sign-in-alt"></i> Student Login
                                    </button>
                                </form>
                            </div>
                        </div>
                        
                        <div class="mt-4">
                            <p class="text-muted">
                                <i class="fas fa-info-circle"></i>
                                Enter your Student ID and Password to access the library system
                            </p>
                        </div>
                    </div>
                </div>
            </div>
        </div>
        
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
    </body>
    </html>
    '''

@app.route('/student_login', methods=['POST'])
def student_login():
    student_id = request.form['student_id']
    password = request.form['password']
    
    # Check if student exists and verify password
    conn = get_db_connection()
    student = conn.execute('SELECT * FROM students WHERE student_id = ?', (student_id,)).fetchone()
    conn.close()
    
    if not student:
        flash('Student ID not found. Please check your ID or contact administrator.', 'error')
        return redirect('/')
    
    # Check if password is set and verify
    if not student['password_hash']:
        flash('Password not set for this student. Please contact administrator.', 'error')
        return redirect('/')
    
    if not check_password_hash(student['password_hash'], password):
        flash('Invalid password. Please try again.', 'error')
        return redirect('/')
    
    # Login successful
    session['student_logged_in'] = True
    session['student_id'] = student_id
    session['student_name'] = student['name']
    
    return redirect(url_for('student_dashboard'))

@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        admin = conn.execute('SELECT * FROM admin WHERE username = ?', (username,)).fetchone()
        conn.close()
        
        if admin and check_password_hash(admin['password_hash'], password):
            session['admin_logged_in'] = True
            session['admin_username'] = username
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid username or password', 'error')
    
    return '''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Admin Login - Amara Raja Vidyalayam</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
        <style>
            body {
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                min-height: 100vh;
                display: flex;
                align-items: center;
            }
            .login-card {
                background: white;
                border-radius: 15px;
                box-shadow: 0 15px 35px rgba(0,0,0,0.1);
                max-width: 400px;
                margin: 0 auto;
            }
            .school-header {
                text-align: center;
                margin-bottom: 2rem;
            }
            .school-name {
                font-size: 1.5rem;
                font-weight: bold;
                color: #2c3e50;
            }
            .school-location {
                font-size: 1rem;
                color: #7f8c8d;
                font-style: italic;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="login-card p-4">
                <div class="school-header">
                    <div class="school-name">Amara Raja Vidyalayam</div>
                    <div class="school-location">Diguvamagham</div>
                </div>
                <h2 class="text-center mb-4">Admin Login</h2>
                <form method="POST">
                    <div class="mb-3">
                        <label for="username" class="form-label">Username</label>
                        <input type="text" class="form-control" id="username" name="username" required>
                    </div>
                    <div class="mb-3">
                        <label for="password" class="form-label">Password</label>
                        <input type="password" class="form-control" id="password" name="password" required>
                    </div>
                    <button type="submit" class="btn btn-primary w-100">Login</button>
                </form>
                <div class="text-center mt-3">
                    <a href="/" class="text-decoration-none">← Back to Home</a>
                </div>
            </div>
        </div>
    </body>
    </html>
    '''

@app.route('/admin/dashboard')
def admin_dashboard():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    # Get stats for dashboard
    conn = get_db_connection()
    total_students = conn.execute('SELECT COUNT(*) FROM students').fetchone()[0]
    total_books = conn.execute('SELECT COUNT(*) FROM books WHERE quantity > 0').fetchone()[0]
    issued_books = conn.execute("SELECT COUNT(*) FROM transactions WHERE status = 'issued'").fetchone()[0]
    due_books = conn.execute("SELECT COUNT(*) FROM transactions WHERE status = 'issued' AND due_date < datetime('now')").fetchone()[0]
    conn.close()
    
    return f'''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Admin Dashboard</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
        <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
        <style>
            body {{
                background: #f8f9fa;
            }}
            .dashboard-card {{
                background: white;
                border-radius: 15px;
                box-shadow: 0 5px 15px rgba(0,0,0,0.1);
                transition: transform 0.3s ease;
                border: none;
                height: 100%;
            }}
            .dashboard-card:hover {{
                transform: translateY(-5px);
            }}
            .stat-number {{
                font-size: 2.5rem;
                font-weight: bold;
            }}
        </style>
    </head>
    <body>
        <nav class="navbar navbar-dark bg-dark">
            <div class="container">
                <span class="navbar-brand mb-0 h1">
                    <i class="fas fa-user-shield"></i> Admin Dashboard
                </span>
                <div>
                    <span class="text-light me-3">Welcome, {session.get('admin_username', 'Admin')}</span>
                    <a href="/admin/logout" class="btn btn-outline-light btn-sm">Logout</a>
                </div>
            </div>
        </nav>
        
        <div class="container mt-5">
            <div class="row g-4 mb-5">
                <div class="col-md-3">
                    <div class="dashboard-card p-4 text-center">
                        <i class="fas fa-users fa-2x text-primary mb-3"></i>
                        <h5>Total Students</h5>
                        <div class="stat-number text-primary">{total_students}</div>
                    </div>
                </div>
                <div class="col-md-3">
                    <div class="dashboard-card p-4 text-center">
                        <i class="fas fa-book fa-2x text-success mb-3"></i>
                        <h5>Total Books</h5>
                        <div class="stat-number text-success">{total_books}</div>
                    </div>
                </div>
                <div class="col-md-3">
                    <div class="dashboard-card p-4 text-center">
                        <i class="fas fa-book-reader fa-2x text-info mb-3"></i>
                        <h5>Issued Books</h5>
                        <div class="stat-number text-info">{issued_books}</div>
                    </div>
                </div>
                <div class="col-md-3">
                    <div class="dashboard-card p-4 text-center">
                        <i class="fas fa-exclamation-triangle fa-2x text-warning mb-3"></i>
                        <h5>Due Books</h5>
                        <div class="stat-number text-warning">{due_books}</div>
                    </div>
                </div>
            </div>
            
            <div class="row g-4">
                <div class="col-md-4">
                    <div class="dashboard-card p-4 text-center">
                        <i class="fas fa-users fa-3x text-primary mb-3"></i>
                        <h4>Students Management</h4>
                        <p class="text-muted">Manage student records and passwords</p>
                        <a href="/admin/students" class="btn btn-primary">Manage Students</a>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="dashboard-card p-4 text-center">
                        <i class="fas fa-book fa-3x text-success mb-3"></i>
                        <h4>Books Management</h4>
                        <p class="text-muted">Manage book inventory</p>
                        <a href="/admin/books" class="btn btn-success">Manage Books</a>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="dashboard-card p-4 text-center">
                        <i class="fas fa-history fa-3x text-info mb-3"></i>
                        <h4>Transaction History</h4>
                        <p class="text-muted">View all book transactions</p>
                        <a href="/admin/history" class="btn btn-info">View History</a>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="dashboard-card p-4 text-center">
                        <i class="fas fa-exclamation-triangle fa-3x text-warning mb-3"></i>
                        <h4>Due Books</h4>
                        <p class="text-muted">Check overdue books</p>
                        <a href="/admin/due_books" class="btn btn-warning">Check Dues</a>
                    </div>
                </div>
            </div>
        </div>
        
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
    </body>
    </html>
    '''

@app.route('/admin/students')
def manage_students():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    page = request.args.get('page', 1, type=int)
    per_page = 10
    offset = (page - 1) * per_page
    
    conn = get_db_connection()
    
    # Get total count
    total = conn.execute('SELECT COUNT(*) FROM students').fetchone()[0]
    
    # Get students with pagination
    students = conn.execute('''
        SELECT * FROM students 
        ORDER BY created_date DESC 
        LIMIT ? OFFSET ?
    ''', (per_page, offset)).fetchall()
    
    conn.close()
    
    total_pages = (total + per_page - 1) // per_page
    
    students_html = ''
    for student in students:
        # Safely check for password_hash column
        has_password = 'No'
        try:
            if 'password_hash' in student.keys() and student['password_hash']:
                has_password = 'Yes'
        except:
            pass
        
        students_html += f'''
        <tr>
            <td>{student['student_id']}</td>
            <td>{student['name']}</td>
            <td>{student['class']}</td>
            <td>{student['section']}</td>
            <td>{student['created_date'][:10] if student['created_date'] else 'N/A'}</td>
            <td>{has_password}</td>
            <td>
                <button class="btn btn-sm btn-warning" onclick="editStudent('{student['student_id']}')">
                    <i class="fas fa-edit"></i> Edit
                </button>
                <button class="btn btn-sm btn-danger" onclick="deleteStudent('{student['student_id']}')">
                    <i class="fas fa-trash"></i> Delete
                </button>
            </td>
        </tr>
        '''
    
    pagination_html = ''
    if total_pages > 1:
        for p in range(1, total_pages + 1):
            active = 'active' if p == page else ''
            pagination_html += f'<li class="page-item {active}"><a class="page-link" href="?page={p}">{p}</a></li>'
    
    return f'''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Manage Students</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
        <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
    </head>
    <body>
        <nav class="navbar navbar-dark bg-dark">
            <div class="container">
                <span class="navbar-brand mb-0 h1">
                    <i class="fas fa-users"></i> Manage Students
                </span>
                <div>
                    <a href="/admin/dashboard" class="btn btn-outline-light btn-sm me-2">Dashboard</a>
                    <a href="/admin/logout" class="btn btn-outline-light btn-sm">Logout</a>
                </div>
            </div>
        </nav>
        
        <div class="container mt-4">
            <div class="d-flex justify-content-between align-items-center mb-4">
                <h2>Student Records</h2>
                <button class="btn btn-primary" data-bs-toggle="modal" data-bs-target="#addStudentModal">
                    <i class="fas fa-plus"></i> Add New Student
                </button>
            </div>
            
            <div class="card">
                <div class="card-body">
                    <div class="table-responsive">
                        <table class="table table-striped">
                            <thead>
                                <tr>
                                    <th>Student ID</th>
                                    <th>Name</th>
                                    <th>Class</th>
                                    <th>Section</th>
                                    <th>Registration Date</th>
                                    <th>Password Set</th>
                                    <th>Actions</th>
                                </tr>
                            </thead>
                            <tbody>
                                {students_html if students_html else '<tr><td colspan="7" class="text-center">No students found</td></tr>'}
                            </tbody>
                        </table>
                    </div>
                    
                    {f'<nav><ul class="pagination justify-content-center">{pagination_html}</ul></nav>' if pagination_html else ''}
                </div>
            </div>
        </div>
        
        <!-- Add Student Modal -->
        <div class="modal fade" id="addStudentModal" tabindex="-1">
            <div class="modal-dialog">
                <div class="modal-content">
                    <div class="modal-header">
                        <h5 class="modal-title">Add New Student</h5>
                        <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                    </div>
                    <div class="modal-body">
                        <form id="addStudentForm">
                            <div class="mb-3">
                                <label class="form-label">Student ID *</label>
                                <input type="text" class="form-control" name="student_id" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Full Name *</label>
                                <input type="text" class="form-control" name="name" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Class *</label>
                                <input type="text" class="form-control" name="class" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Section *</label>
                                <input type="text" class="form-control" name="section" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Password *</label>
                                <input type="password" class="form-control" name="password" required>
                                <div class="form-text">Default password for student login</div>
                            </div>
                        </form>
                    </div>
                    <div class="modal-footer">
                        <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
                        <button type="button" class="btn btn-primary" onclick="addStudent()">Add Student</button>
                    </div>
                </div>
            </div>
        </div>

        <!-- Edit Student Modal -->
        <div class="modal fade" id="editStudentModal" tabindex="-1">
            <div class="modal-dialog">
                <div class="modal-content">
                    <div class="modal-header">
                        <h5 class="modal-title">Edit Student</h5>
                        <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                    </div>
                    <div class="modal-body" id="editStudentModalBody">
                        <!-- Content will be loaded dynamically -->
                    </div>
                </div>
            </div>
        </div>
        
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
        <script>
            function addStudent() {{
                const form = document.getElementById('addStudentForm');
                const formData = new FormData(form);
                
                const studentData = {{
                    student_id: formData.get('student_id'),
                    name: formData.get('name'),
                    class: formData.get('class'),
                    section: formData.get('section'),
                    password: formData.get('password')
                }};
                
                // Basic validation
                if (!studentData.student_id || !studentData.name || !studentData.class || !studentData.section || !studentData.password) {{
                    alert('Please fill all required fields');
                    return;
                }}
                
                fetch('/api/add_student', {{
                    method: 'POST',
                    headers: {{
                        'Content-Type': 'application/json',
                    }},
                    body: JSON.stringify(studentData)
                }})
                .then(response => response.json())
                .then(data => {{
                    if (data.success) {{
                        alert('Student added successfully!');
                        location.reload();
                    }} else {{
                        alert('Error: ' + data.message);
                    }}
                }})
                .catch(error => {{
                    console.error('Error:', error);
                    alert('Error adding student');
                }});
            }}
            
            function editStudent(studentId) {{
                fetch('/api/get_student/' + studentId)
                .then(response => response.json())
                .then(data => {{
                    if (data.success) {{
                        const student = data.student;
                        const modalBody = document.getElementById('editStudentModalBody');
                        modalBody.innerHTML = `
                            <form id="editStudentForm">
                                <div class="mb-3">
                                    <label class="form-label">Student ID</label>
                                    <input type="text" class="form-control" name="student_id" value="${{student.student_id}}" readonly>
                                </div>
                                <div class="mb-3">
                                    <label class="form-label">Full Name *</label>
                                    <input type="text" class="form-control" name="name" value="${{student.name}}" required>
                                </div>
                                <div class="mb-3">
                                    <label class="form-label">Class *</label>
                                    <input type="text" class="form-control" name="class" value="${{student.class}}" required>
                                </div>
                                <div class="mb-3">
                                    <label class="form-label">Section *</label>
                                    <input type="text" class="form-control" name="section" value="${{student.section}}" required>
                                </div>
                                <div class="mb-3">
                                    <label class="form-label">New Password</label>
                                    <input type="password" class="form-control" name="password" placeholder="Leave blank to keep current password">
                                    <div class="form-text">Leave blank if you don't want to change the password</div>
                                </div>
                                <div class="modal-footer">
                                    <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
                                    <button type="button" class="btn btn-primary" onclick="updateStudent('${{student.student_id}}')">Update Student</button>
                                </div>
                            </form>
                        `;
                        
                        const editModal = new bootstrap.Modal(document.getElementById('editStudentModal'));
                        editModal.show();
                    }} else {{
                        alert('Error loading student data');
                    }}
                }});
            }}
            
            function updateStudent(studentId) {{
                const form = document.getElementById('editStudentForm');
                const formData = new FormData(form);
                
                const studentData = {{
                    name: formData.get('name'),
                    class: formData.get('class'),
                    section: formData.get('section'),
                    password: formData.get('password') || null
                }};
                
                fetch('/api/update_student/' + studentId, {{
                    method: 'PUT',
                    headers: {{
                        'Content-Type': 'application/json',
                    }},
                    body: JSON.stringify(studentData)
                }})
                .then(response => response.json())
                .then(data => {{
                    if (data.success) {{
                        alert('Student updated successfully!');
                        location.reload();
                    }} else {{
                        alert('Error: ' + data.message);
                    }}
                }});
            }}
            
            function deleteStudent(studentId) {{
                if (confirm('Are you sure you want to delete this student? This action cannot be undone.')) {{
                    fetch('/api/delete_student/' + studentId, {{
                        method: 'DELETE'
                    }})
                    .then(response => response.json())
                    .then(data => {{
                        if (data.success) {{
                            alert('Student deleted successfully!');
                            location.reload();
                        }} else {{
                            alert('Error: ' + data.message);
                        }}
                    }});
                }}
            }}
        </script>
    </body>
    </html>
    '''

@app.route('/admin/books')
def manage_books():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    page = request.args.get('page', 1, type=int)
    per_page = 10
    offset = (page - 1) * per_page
    
    conn = get_db_connection()
    
    # Get total count
    total = conn.execute('SELECT COUNT(*) FROM books').fetchone()[0]
    
    # Get books with pagination
    books = conn.execute('''
        SELECT * FROM books 
        ORDER BY title 
        LIMIT ? OFFSET ?
    ''', (per_page, offset)).fetchall()
    
    conn.close()
    
    total_pages = (total + per_page - 1) // per_page
    
    books_html = ''
    for book in books:
        available_status = 'Available' if book['quantity'] > 0 else 'Out of Stock'
        status_class = 'success' if book['quantity'] > 0 else 'danger'
        books_html += f'''
        <tr>
            <td>{book['title']}</td>
            <td>{book['author'] or 'N/A'}</td>
            <td>{book['isbn'] or 'N/A'}</td>
            <td>{book['quantity']}</td>
            <td><span class="badge bg-{status_class}">{available_status}</span></td>
            <td>
                <button class="btn btn-sm btn-warning" onclick="editBook({book['id']})">
                    <i class="fas fa-edit"></i> Edit
                </button>
                <button class="btn btn-sm btn-danger" onclick="deleteBook({book['id']})">
                    <i class="fas fa-trash"></i> Delete
                </button>
            </td>
        </tr>
        '''
    
    pagination_html = ''
    if total_pages > 1:
        for p in range(1, total_pages + 1):
            active = 'active' if p == page else ''
            pagination_html += f'<li class="page-item {active}"><a class="page-link" href="?page={p}">{p}</a></li>'
    
    return f'''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Manage Books</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
        <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
    </head>
    <body>
        <nav class="navbar navbar-dark bg-dark">
            <div class="container">
                <span class="navbar-brand mb-0 h1">
                    <i class="fas fa-book"></i> Manage Books
                </span>
                <div>
                    <a href="/admin/dashboard" class="btn btn-outline-light btn-sm me-2">Dashboard</a>
                    <a href="/admin/logout" class="btn btn-outline-light btn-sm">Logout</a>
                </div>
            </div>
        </nav>
        
        <div class="container mt-4">
            <div class="d-flex justify-content-between align-items-center mb-4">
                <h2>Book Inventory</h2>
                <button class="btn btn-primary" data-bs-toggle="modal" data-bs-target="#addBookModal">
                    <i class="fas fa-plus"></i> Add New Book
                </button>
            </div>
            
            <div class="card">
                <div class="card-body">
                    <div class="table-responsive">
                        <table class="table table-striped">
                            <thead>
                                <tr>
                                    <th>Title</th>
                                    <th>Author</th>
                                    <th>ISBN</th>
                                    <th>Quantity</th>
                                    <th>Status</th>
                                    <th>Actions</th>
                                </tr>
                            </thead>
                            <tbody>
                                {books_html if books_html else '<tr><td colspan="6" class="text-center">No books found</td></tr>'}
                            </tbody>
                        </table>
                    </div>
                    
                    {f'<nav><ul class="pagination justify-content-center">{pagination_html}</ul></nav>' if pagination_html else ''}
                </div>
            </div>
        </div>
        
        <!-- Add Book Modal -->
        <div class="modal fade" id="addBookModal" tabindex="-1">
            <div class="modal-dialog">
                <div class="modal-content">
                    <div class="modal-header">
                        <h5 class="modal-title">Add New Book</h5>
                        <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                    </div>
                    <div class="modal-body">
                        <form id="addBookForm">
                            <div class="mb-3">
                                <label class="form-label">Title *</label>
                                <input type="text" class="form-control" name="title" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Author</label>
                                <input type="text" class="form-control" name="author">
                            </div>
                            <div class="mb-3">
                                <label class="form-label">ISBN</label>
                                <input type="text" class="form-control" name="isbn">
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Quantity *</label>
                                <input type="number" class="form-control" name="quantity" value="1" min="1" required>
                            </div>
                        </form>
                    </div>
                    <div class="modal-footer">
                        <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
                        <button type="button" class="btn btn-primary" onclick="addBook()">Add Book</button>
                    </div>
                </div>
            </div>
        </div>

        <!-- Edit Book Modal -->
        <div class="modal fade" id="editBookModal" tabindex="-1">
            <div class="modal-dialog">
                <div class="modal-content">
                    <div class="modal-header">
                        <h5 class="modal-title">Edit Book</h5>
                        <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                    </div>
                    <div class="modal-body" id="editBookModalBody">
                        <!-- Content will be loaded dynamically -->
                    </div>
                </div>
            </div>
        </div>
        
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
        <script>
            function addBook() {{
                const form = document.getElementById('addBookForm');
                const formData = new FormData(form);
                
                const bookData = {{
                    title: formData.get('title'),
                    author: formData.get('author'),
                    isbn: formData.get('isbn'),
                    quantity: parseInt(formData.get('quantity'))
                }};
                
                if (!bookData.title || !bookData.quantity) {{
                    alert('Please fill all required fields');
                    return;
                }}
                
                fetch('/api/add_book', {{
                    method: 'POST',
                    headers: {{
                        'Content-Type': 'application/json',
                    }},
                    body: JSON.stringify(bookData)
                }})
                .then(response => response.json())
                .then(data => {{
                    if (data.success) {{
                        alert('Book added successfully!');
                        location.reload();
                    }} else {{
                        alert('Error: ' + data.message);
                    }}
                }});
            }}
            
            function editBook(bookId) {{
                fetch('/api/get_book/' + bookId)
                .then(response => response.json())
                .then(data => {{
                    if (data.success) {{
                        const book = data.book;
                        const modalBody = document.getElementById('editBookModalBody');
                        modalBody.innerHTML = `
                            <form id="editBookForm">
                                <div class="mb-3">
                                    <label class="form-label">Title *</label>
                                    <input type="text" class="form-control" name="title" value="${{book.title}}" required>
                                </div>
                                <div class="mb-3">
                                    <label class="form-label">Author</label>
                                    <input type="text" class="form-control" name="author" value="${{book.author || ''}}">
                                </div>
                                <div class="mb-3">
                                    <label class="form-label">ISBN</label>
                                    <input type="text" class="form-control" name="isbn" value="${{book.isbn || ''}}">
                                </div>
                                <div class="mb-3">
                                    <label class="form-label">Quantity *</label>
                                    <input type="number" class="form-control" name="quantity" value="${{book.quantity}}" min="0" required>
                                </div>
                                <div class="modal-footer">
                                    <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
                                    <button type="button" class="btn btn-primary" onclick="updateBook(${{book.id}})">Update Book</button>
                                </div>
                            </form>
                        `;
                        
                        const editModal = new bootstrap.Modal(document.getElementById('editBookModal'));
                        editModal.show();
                    }} else {{
                        alert('Error loading book data');
                    }}
                }});
            }}
            
            function updateBook(bookId) {{
                const form = document.getElementById('editBookForm');
                const formData = new FormData(form);
                
                const bookData = {{
                    title: formData.get('title'),
                    author: formData.get('author'),
                    isbn: formData.get('isbn'),
                    quantity: parseInt(formData.get('quantity'))
                }};
                
                fetch('/api/update_book/' + bookId, {{
                    method: 'PUT',
                    headers: {{
                        'Content-Type': 'application/json',
                    }},
                    body: JSON.stringify(bookData)
                }})
                .then(response => response.json())
                .then(data => {{
                    if (data.success) {{
                        alert('Book updated successfully!');
                        location.reload();
                    }} else {{
                        alert('Error: ' + data.message);
                    }}
                }});
            }}
            
            function deleteBook(bookId) {{
                if (confirm('Are you sure you want to delete this book?')) {{
                    fetch('/api/delete_book/' + bookId, {{
                        method: 'DELETE'
                    }})
                    .then(response => response.json())
                    .then(data => {{
                        if (data.success) {{
                            alert('Book deleted successfully!');
                            location.reload();
                        }} else {{
                            alert('Error: ' + data.message);
                        }}
                    }});
                }}
            }}
        </script>
    </body>
    </html>
    '''

@app.route('/student/dashboard')
def student_dashboard():
    if not session.get('student_logged_in'):
        return redirect('/')
    
    student_id = session['student_id']
    student_name = session['student_name']
    
    # Get student's current issued books
    conn = get_db_connection()
    issued_books = conn.execute('''
        SELECT * FROM transactions 
        WHERE student_id = ? AND status = 'issued'
        ORDER BY issue_date DESC
    ''', (student_id,)).fetchall()
    conn.close()
    
    issued_books_html = ''
    for book in issued_books:
        # Use safe datetime parsing
        due_date = parse_datetime(book['due_date'])
        current_date = datetime.datetime.now()
        
        if due_date:
            days_remaining = (due_date - current_date).days
            status_color = 'warning' if days_remaining <= 2 else 'success'
            status_text = f'{days_remaining} days remaining' if days_remaining > 0 else 'Due today'
            if days_remaining < 0:
                status_color = 'danger'
                status_text = f'{-days_remaining} days overdue'
        else:
            status_color = 'secondary'
            status_text = 'Date not set'
        
        # Format dates for display
        issue_date_display = book['issue_date'][:10] if book['issue_date'] else 'N/A'
        due_date_display = book['due_date'][:10] if book['due_date'] else 'N/A'
        
        issued_books_html += f'''
        <tr>
            <td>{book['book_title']}</td>
            <td>{issue_date_display}</td>
            <td>{due_date_display}</td>
            <td><span class="badge bg-{status_color}">{status_text}</span></td>
        </tr>
        '''
    
    return f'''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Student Dashboard</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
        <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
        <style>
            .book-card {{
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: white;
                border-radius: 15px;
            }}
            .suggestion-list {{
                position: absolute;
                z-index: 1000;
                width: 100%;
                max-height: 200px;
                overflow-y: auto;
                background: white;
                border: 1px solid #ddd;
                border-radius: 4px;
                display: none;
            }}
            .suggestion-item {{
                padding: 8px 12px;
                cursor: pointer;
                border-bottom: 1px solid #eee;
            }}
            .suggestion-item:hover {{
                background: #f8f9fa;
            }}
        </style>
    </head>
    <body>
        <nav class="navbar navbar-dark bg-primary">
            <div class="container">
                <span class="navbar-brand mb-0 h1">
                    <i class="fas fa-user-graduate"></i> Student Dashboard
                </span>
                <div>
                    <span class="text-light me-3">Welcome, {student_name}</span>
                    <a href="/student/logout" class="btn btn-outline-light btn-sm">Logout</a>
                </div>
            </div>
        </nav>
        
        <div class="container mt-4">
            <div class="row">
                <div class="col-md-8">
                    <div class="card">
                        <div class="card-header">
                            <h4 class="mb-0"><i class="fas fa-book"></i> Issue New Book</h4>
                        </div>
                        <div class="card-body">
                            <form id="issueBookForm">
                                <div class="mb-3">
                                    <label for="book_title" class="form-label">Book Title *</label>
                                    <input type="text" class="form-control" id="book_title" name="book_title" 
                                           placeholder="Start typing book title..." required
                                           oninput="searchBooks(this.value)">
                                    <div id="bookSuggestions" class="suggestion-list"></div>
                                </div>
                                <button type="submit" class="btn btn-success btn-lg w-100">
                                    <i class="fas fa-book"></i> Issue Book
                                </button>
                            </form>
                        </div>
                    </div>
                    
                    <div id="issueResult" class="mt-4"></div>
                </div>
                
                <div class="col-md-4">
                    <div class="book-card p-3 mb-4">
                        <h5><i class="fas fa-id-card"></i> Student Info</h5>
                        <p><strong>ID:</strong> {student_id}</p>
                        <p><strong>Name:</strong> {student_name}</p>
                    </div>
                    
                    <div class="card">
                        <div class="card-header">
                            <h5 class="mb-0"><i class="fas fa-list"></i> Currently Issued Books</h5>
                        </div>
                        <div class="card-body">
                            {f'<div class="table-responsive"><table class="table table-sm"><thead><tr><th>Book</th><th>Issued</th><th>Due</th><th>Status</th></tr></thead><tbody>{issued_books_html}</tbody></table></div>' if issued_books_html else '<p class="text-muted">No books currently issued.</p>'}
                        </div>
                    </div>
                </div>
            </div>
        </div>
        
        <script>
            function searchBooks(query) {{
                if (query.length < 2) {{
                    document.getElementById('bookSuggestions').style.display = 'none';
                    return;
                }}
                
                fetch('/api/search_books?q=' + encodeURIComponent(query))
                .then(response => response.json())
                .then(data => {{
                    const suggestions = document.getElementById('bookSuggestions');
                    suggestions.innerHTML = '';
                    
                    if (data.books && data.books.length > 0) {{
                        data.books.forEach(book => {{
                            const item = document.createElement('div');
                            item.className = 'suggestion-item';
                            item.textContent = book.title + (book.author ? ' by ' + book.author : '');
                            item.onclick = function() {{
                                document.getElementById('book_title').value = book.title;
                                suggestions.style.display = 'none';
                            }};
                            suggestions.appendChild(item);
                        }});
                        suggestions.style.display = 'block';
                    }} else {{
                        suggestions.style.display = 'none';
                    }}
                }});
            }}
            
            // Hide suggestions when clicking outside
            document.addEventListener('click', function(e) {{
                if (!e.target.matches('#book_title')) {{
                    document.getElementById('bookSuggestions').style.display = 'none';
                }}
            }});
            
            document.getElementById('issueBookForm').addEventListener('submit', function(e) {{
                e.preventDefault();
                
                const bookTitle = document.getElementById('book_title').value;
                
                if (!bookTitle) {{
                    alert('Please enter book title');
                    return;
                }}
                
                fetch('/api/issue_book', {{
                    method: 'POST',
                    headers: {{
                        'Content-Type': 'application/json',
                    }},
                    body: JSON.stringify({{
                        book_title: bookTitle
                    }})
                }})
                .then(response => response.json())
                .then(data => {{
                    const resultDiv = document.getElementById('issueResult');
                    if (data.success) {{
                        resultDiv.innerHTML = `
                            <div class="alert alert-success">
                                <h5><i class="fas fa-check-circle"></i> Book Issued Successfully!</h5>
                                <p><strong>Student:</strong> {student_name}</p>
                                <p><strong>Book:</strong> ${{bookTitle}}</p>
                                <p><strong>Due Date:</strong> ${{data.due_date}}</p>
                                <p class="mb-0"><strong>Note:</strong> Please return the book before due date to avoid penalties.</p>
                            </div>
                        `;
                        document.getElementById('issueBookForm').reset();
                        // Reload page after 2 seconds to update issued books list
                        setTimeout(() => location.reload(), 2000);
                    }} else {{
                        resultDiv.innerHTML = `
                            <div class="alert alert-danger">
                                <i class="fas fa-exclamation-triangle"></i> Error: ${{data.message}}
                            </div>
                        `;
                    }}
                }})
                .catch(error => {{
                    console.error('Error:', error);
                    document.getElementById('issueResult').innerHTML = `
                        <div class="alert alert-danger">
                            <i class="fas fa-exclamation-triangle"></i> Error issuing book. Please try again.
                        </div>
                    `;
                }});
            }});
        </script>
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
    </body>
    </html>
    '''

# API Routes
@app.route('/api/add_student', methods=['POST'])
def api_add_student():
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    data = request.json
    student_id = data.get('student_id')
    name = data.get('name')
    class_name = data.get('class')
    section = data.get('section')
    password = data.get('password')
    
    try:
        conn = get_db_connection()
        
        # Check if student ID already exists
        existing = conn.execute('SELECT * FROM students WHERE student_id = ?', (student_id,)).fetchone()
        if existing:
            conn.close()
            return jsonify({'success': False, 'message': 'Student ID already exists'})
        
        # Hash password
        password_hash = generate_password_hash(password)
        
        # Insert student
        conn.execute('''
            INSERT INTO students (student_id, name, class, section, password_hash)
            VALUES (?, ?, ?, ?, ?)
        ''', (student_id, name, class_name, section, password_hash))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Student added successfully'})
    
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/get_student/<student_id>')
def api_get_student(student_id):
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    try:
        conn = get_db_connection()
        student = conn.execute('SELECT * FROM students WHERE student_id = ?', (student_id,)).fetchone()
        conn.close()
        
        if student:
            return jsonify({
                'success': True, 
                'student': {
                    'student_id': student['student_id'],
                    'name': student['name'],
                    'class': student['class'],
                    'section': student['section']
                }
            })
        else:
            return jsonify({'success': False, 'message': 'Student not found'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/update_student/<student_id>', methods=['PUT'])
def api_update_student(student_id):
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    data = request.json
    name = data.get('name')
    class_name = data.get('class')
    section = data.get('section')
    password = data.get('password')
    
    try:
        conn = get_db_connection()
        
        if password:
            # Update student with new password
            password_hash = generate_password_hash(password)
            conn.execute('''
                UPDATE students 
                SET name = ?, class = ?, section = ?, password_hash = ?
                WHERE student_id = ?
            ''', (name, class_name, section, password_hash, student_id))
        else:
            # Update student without changing password
            conn.execute('''
                UPDATE students 
                SET name = ?, class = ?, section = ?
                WHERE student_id = ?
            ''', (name, class_name, section, student_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Student updated successfully'})
    
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/delete_student/<student_id>', methods=['DELETE'])
def api_delete_student(student_id):
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    try:
        conn = get_db_connection()
        conn.execute('DELETE FROM students WHERE student_id = ?', (student_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'Student deleted successfully'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/add_book', methods=['POST'])
def api_add_book():
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    data = request.json
    title = data.get('title')
    author = data.get('author', '')
    isbn = data.get('isbn', '')
    quantity = data.get('quantity', 1)
    
    try:
        conn = get_db_connection()
        
        # Check if book already exists
        existing = conn.execute('SELECT * FROM books WHERE title = ?', (title,)).fetchone()
        if existing:
            conn.close()
            return jsonify({'success': False, 'message': 'Book with this title already exists'})
        
        # Insert book
        conn.execute('''
            INSERT INTO books (title, author, isbn, quantity)
            VALUES (?, ?, ?, ?)
        ''', (title, author, isbn, quantity))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Book added successfully'})
    
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/get_book/<int:book_id>')
def api_get_book(book_id):
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    try:
        conn = get_db_connection()
        book = conn.execute('SELECT * FROM books WHERE id = ?', (book_id,)).fetchone()
        conn.close()
        
        if book:
            return jsonify({
                'success': True, 
                'book': {
                    'id': book['id'],
                    'title': book['title'],
                    'author': book['author'],
                    'isbn': book['isbn'],
                    'quantity': book['quantity']
                }
            })
        else:
            return jsonify({'success': False, 'message': 'Book not found'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/update_book/<int:book_id>', methods=['PUT'])
def api_update_book(book_id):
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    data = request.json
    title = data.get('title')
    author = data.get('author', '')
    isbn = data.get('isbn', '')
    quantity = data.get('quantity', 1)
    
    try:
        conn = get_db_connection()
        
        # Update book
        conn.execute('''
            UPDATE books 
            SET title = ?, author = ?, isbn = ?, quantity = ?
            WHERE id = ?
        ''', (title, author, isbn, quantity, book_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Book updated successfully'})
    
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/delete_book/<int:book_id>', methods=['DELETE'])
def api_delete_book(book_id):
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    try:
        conn = get_db_connection()
        conn.execute('DELETE FROM books WHERE id = ?', (book_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'Book deleted successfully'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/search_books')
def api_search_books():
    query = request.args.get('q', '')
    
    if not query or len(query) < 2:
        return jsonify({'books': []})
    
    try:
        conn = get_db_connection()
        books = conn.execute('''
            SELECT title, author FROM books 
            WHERE title LIKE ? AND quantity > 0
            ORDER BY title
            LIMIT 10
        ''', (f'%{query}%',)).fetchall()
        conn.close()
        
        books_list = [dict(book) for book in books]
        return jsonify({'books': books_list})
    except Exception as e:
        return jsonify({'books': []})

@app.route('/api/issue_book', methods=['POST'])
def api_issue_book():
    if not session.get('student_logged_in'):
        return jsonify({'success': False, 'message': 'Not logged in'})
    
    student_id = session['student_id']
    book_title = request.json.get('book_title')
    
    if not book_title:
        return jsonify({'success': False, 'message': 'Book title is required'})
    
    try:
        conn = get_db_connection()
        
        # Check if book exists and is available
        book = conn.execute('SELECT * FROM books WHERE title = ? AND quantity > 0', (book_title,)).fetchone()
        if not book:
            conn.close()
            return jsonify({'success': False, 'message': 'Book not available or out of stock'})
        
        # Get student name
        student = conn.execute('SELECT name FROM students WHERE student_id = ?', (student_id,)).fetchone()
        if not student:
            conn.close()
            return jsonify({'success': False, 'message': 'Student not found'})
        
        # Calculate due date (7 days from now)
        issue_date = datetime.datetime.now()
        due_date = issue_date + datetime.timedelta(days=7)
        
        # Insert transaction
        conn.execute('''
            INSERT INTO transactions (student_id, book_title, issue_date, due_date, status)
            VALUES (?, ?, ?, ?, 'issued')
        ''', (student_id, book_title, issue_date, due_date))
        
        # Decrease book quantity
        conn.execute('UPDATE books SET quantity = quantity - 1 WHERE title = ?', (book_title,))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Book issued successfully',
            'due_date': due_date.strftime('%Y-%m-%d')
        })
    
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/return_book/<int:transaction_id>', methods=['POST'])
def api_return_book(transaction_id):
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    try:
        conn = get_db_connection()
        
        # Get transaction details
        transaction = conn.execute('SELECT * FROM transactions WHERE id = ?', (transaction_id,)).fetchone()
        if not transaction:
            conn.close()
            return jsonify({'success': False, 'message': 'Transaction not found'})
        
        if transaction['status'] == 'returned':
            conn.close()
            return jsonify({'success': False, 'message': 'Book already returned'})
        
        # Update transaction status and set return date
        return_date = datetime.datetime.now()
        conn.execute('''
            UPDATE transactions 
            SET status = 'returned', return_date = ?
            WHERE id = ?
        ''', (return_date, transaction_id))
        
        # Increase book quantity
        conn.execute('UPDATE books SET quantity = quantity + 1 WHERE title = ?', (transaction['book_title'],))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Book returned successfully',
            'return_date': return_date.strftime('%Y-%m-%d %H:%M:%S')
        })
    
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/admin/history')
def admin_history():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    per_page = 10
    offset = (page - 1) * per_page
    
    conn = get_db_connection()
    
    # Build query based on search
    query = '''
        SELECT t.*, s.name as student_name 
        FROM transactions t
        LEFT JOIN students s ON t.student_id = s.student_id
    '''
    count_query = 'SELECT COUNT(*) FROM transactions t LEFT JOIN students s ON t.student_id = s.student_id'
    
    params = []
    if search:
        query += ' WHERE t.book_title LIKE ? OR s.name LIKE ? OR t.student_id LIKE ?'
        count_query += ' WHERE t.book_title LIKE ? OR s.name LIKE ? OR t.student_id LIKE ?'
        search_term = f'%{search}%'
        params = [search_term, search_term, search_term]
    
    query += ' ORDER BY t.issue_date DESC LIMIT ? OFFSET ?'
    params.extend([per_page, offset])
    
    # Get total count
    total = conn.execute(count_query, params[:3] if search else []).fetchone()[0]
    
    # Get transactions
    transactions = conn.execute(query, params).fetchall()
    
    conn.close()
    
    total_pages = (total + per_page - 1) // per_page
    
    transactions_html = ''
    for trans in transactions:
        status_badge = 'success' if trans['status'] == 'returned' else 'primary'
        
        # Use safe datetime parsing for due date check
        due_date = parse_datetime(trans['due_date'])
        is_overdue = trans['status'] == 'issued' and due_date and due_date < datetime.datetime.now()
        
        status_display = trans['status']
        if is_overdue:
            status_display = 'overdue'
            status_badge = 'danger'
        
        # Add return button only for issued books
        return_button = ''
        if trans['status'] == 'issued':
            return_button = f'''
            <button class="btn btn-sm btn-success" onclick="returnBook({trans['id']})">
                <i class="fas fa-undo"></i> Mark Returned
            </button>
            '''
        
        transactions_html += f'''
        <tr>
            <td>{trans['student_id']}</td>
            <td>{trans['student_name']}</td>
            <td>{trans['book_title']}</td>
            <td>{trans['issue_date'][:16] if trans['issue_date'] else 'N/A'}</td>
            <td>{trans['due_date'][:10] if trans['due_date'] else 'N/A'}</td>
            <td>{trans['return_date'][:16] if trans['return_date'] else 'Not returned'}</td>
            <td><span class="badge bg-{status_badge}">{status_display}</span></td>
            <td>
                {return_button}
            </td>
        </tr>
        '''
    
    pagination_html = ''
    if total_pages > 1:
        for p in range(1, total_pages + 1):
            active = 'active' if p == page else ''
            search_param = f'&search={search}' if search else ''
            pagination_html += f'<li class="page-item {active}"><a class="page-link" href="?page={p}{search_param}">{p}</a></li>'
    
    return f'''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Transaction History</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
        <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
    </head>
    <body>
        <nav class="navbar navbar-dark bg-dark">
            <div class="container">
                <span class="navbar-brand mb-0 h1">Transaction History</span>
                <div>
                    <a href="/admin/dashboard" class="btn btn-outline-light btn-sm me-2">Dashboard</a>
                    <a href="/admin/logout" class="btn btn-outline-light btn-sm">Logout</a>
                </div>
            </div>
        </nav>
        
        <div class="container mt-4">
            <div class="card">
                <div class="card-header">
                    <div class="row">
                        <div class="col-md-6">
                            <h4 class="mb-0">All Transactions</h4>
                        </div>
                        <div class="col-md-6">
                            <form method="GET" class="d-flex">
                                <input type="text" name="search" class="form-control me-2" placeholder="Search by book, student name or ID" value="{search}">
                                <button type="submit" class="btn btn-primary">Search</button>
                            </form>
                        </div>
                    </div>
                </div>
                <div class="card-body">
                    <div class="table-responsive">
                        <table class="table table-striped">
                            <thead>
                                <tr>
                                    <th>Student ID</th>
                                    <th>Student Name</th>
                                    <th>Book Title</th>
                                    <th>Issue Date</th>
                                    <th>Due Date</th>
                                    <th>Return Date</th>
                                    <th>Status</th>
                                    <th>Actions</th>
                                </tr>
                            </thead>
                            <tbody>
                                {transactions_html if transactions_html else '<tr><td colspan="8" class="text-center">No transactions found</td></tr>'}
                            </tbody>
                        </table>
                    </div>
                    
                    {f'<nav><ul class="pagination justify-content-center">{pagination_html}</ul></nav>' if pagination_html else ''}
                </div>
            </div>
        </div>
        
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
        <script>
            function returnBook(transactionId) {{
                if (confirm('Are you sure you want to mark this book as returned? This will add the book back to stock.')) {{
                    fetch('/api/return_book/' + transactionId, {{
                        method: 'POST',
                        headers: {{
                            'Content-Type': 'application/json',
                        }}
                    }})
                    .then(response => response.json())
                    .then(data => {{
                        if (data.success) {{
                            alert('Book marked as returned successfully!');
                            location.reload();
                        }} else {{
                            alert('Error: ' + data.message);
                        }}
                    }})
                    .catch(error => {{
                        console.error('Error:', error);
                        alert('Error returning book');
                    }});
                }}
            }}
        </script>
    </body>
    </html>
    '''

@app.route('/admin/due_books')
def admin_due_books():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    conn = get_db_connection()
    
    # Get due books (books not returned and past due date)
    due_books = conn.execute('''
        SELECT t.*, s.name as student_name 
        FROM transactions t
        LEFT JOIN students s ON t.student_id = s.student_id
        WHERE t.status = 'issued' AND t.due_date < datetime('now')
        ORDER BY t.due_date
    ''').fetchall()
    
    conn.close()
    
    due_books_html = ''
    for book in due_books:
        due_date = parse_datetime(book['due_date'])
        if due_date:
            days_overdue = (datetime.datetime.now() - due_date).days
        else:
            days_overdue = 0
            
        due_books_html += f'''
        <tr>
            <td>{book['student_id']}</td>
            <td>{book['student_name']}</td>
            <td>{book['book_title']}</td>
            <td>{book['issue_date'][:10] if book['issue_date'] else 'N/A'}</td>
            <td>{book['due_date'][:10] if book['due_date'] else 'N/A'}</td>
            <td><span class="badge bg-danger">{days_overdue} days overdue</span></td>
            <td>
                <button class="btn btn-sm btn-success" onclick="returnBook({book['id']})">
                    <i class="fas fa-undo"></i> Mark Returned
                </button>
            </td>
        </tr>
        '''
    
    return f'''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Due Books</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
        <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
    </head>
    <body>
        <nav class="navbar navbar-dark bg-warning">
            <div class="container">
                <span class="navbar-brand mb-0 h1">Due Books</span>
                <div>
                    <a href="/admin/dashboard" class="btn btn-outline-dark btn-sm me-2">Dashboard</a>
                    <a href="/admin/logout" class="btn btn-outline-dark btn-sm">Logout</a>
                </div>
            </div>
        </nav>
        
        <div class="container mt-4">
            <div class="card">
                <div class="card-header">
                    <h4 class="mb-0 text-warning">
                        <i class="fas fa-exclamation-triangle"></i> Overdue Books
                    </h4>
                </div>
                <div class="card-body">
                    <div class="table-responsive">
                        <table class="table table-striped">
                            <thead>
                                <tr>
                                    <th>Student ID</th>
                                    <th>Student Name</th>
                                    <th>Book Title</th>
                                    <th>Issue Date</th>
                                    <th>Due Date</th>
                                    <th>Status</th>
                                    <th>Actions</th>
                                </tr>
                            </thead>
                            <tbody>
                                {due_books_html if due_books_html else '<tr><td colspan="7" class="text-center">No due books found</td></tr>'}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>
        
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
        <script>
            function returnBook(transactionId) {{
                if (confirm('Are you sure you want to mark this book as returned? This will add the book back to stock.')) {{
                    fetch('/api/return_book/' + transactionId, {{
                        method: 'POST',
                        headers: {{
                            'Content-Type': 'application/json',
                        }}
                    }})
                    .then(response => response.json())
                    .then(data => {{
                        if (data.success) {{
                            alert('Book marked as returned successfully!');
                            location.reload();
                        }} else {{
                            alert('Error: ' + data.message);
                        }}
                    }})
                    .catch(error => {{
                        console.error('Error:', error);
                        alert('Error returning book');
                    }});
                }}
            }}
        </script>
    </body>
    </html>
    '''

@app.route('/admin/logout')
def admin_logout():
    session.clear()
    return redirect('/')

@app.route('/student/logout')
def student_logout():
    session.clear()
    return redirect('/')

if __name__ == '__main__':
    # Print startup message
    print_startup_message()
    
    # Run the application
    app.run(host='0.0.0.0', port=5000, debug=False)