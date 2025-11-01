import http.server
import socketserver
import sqlite3
import json
import os
from urllib.parse import parse_qs, urlparse
import threading

# Database setup
def init_db():
    conn = sqlite3.connect('arvd_admission.db')
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS classes
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  class_name TEXT UNIQUE,
                  available_seats INTEGER)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS students
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT,
                  class TEXT,
                  phone TEXT,
                  email TEXT)''')
    
    c.execute("INSERT OR IGNORE INTO classes (class_name, available_seats) VALUES (?, ?)", 
              ('Class 1', 30))
    c.execute("INSERT OR IGNORE INTO classes (class_name, available_seats) VALUES (?, ?)", 
              ('Class 2', 25))
    c.execute("INSERT OR IGNORE INTO classes (class_name, available_seats) VALUES (?, ?)", 
              ('Class 3', 20))
    
    conn.commit()
    conn.close()

init_db()

# HTML templates
def get_home_page():
    conn = sqlite3.connect('arvd_admission.db')
    c = conn.cursor()
    c.execute("SELECT class_name, available_seats FROM classes")
    classes = c.fetchall()
    conn.close()
    
    class_rows = ""
    for cls in classes:
        class_rows += f"<tr><td>{cls[0]}</td><td>{cls[1]}</td></tr>"
    
    return f"""<!DOCTYPE html><html><head><title>ARVD ADMISSION</title><style>
        body {{
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 0;
            background-color: #f4f4f9;
        }}
        .header {{
            background-color: #4CAF50;
            color: white;
            padding: 20px;
            text-align: center;
        }}
        .container {{
            width: 80%;
            margin: auto;
            overflow: hidden;
            padding: 20px;
            text-align: center;
        }}
        .btn {{
            display: inline-block;
            background: #4CAF50;
            color: white;
            padding: 10px 20px;
            text-decoration: none;
            border-radius: 5px;
            margin: 10px;
            border: none;
            cursor: pointer;
        }}
        .btn:hover {{
            background: #45a049;
        }}
        .dashboard-btn {{
            position: absolute;
            top: 20px;
            right: 20px;
            background: #333;
        }}
        .dashboard-btn:hover {{
            background: #555;
        }}
        .admission-table {{
            width: 60%;
            margin: 20px auto;
            border-collapse: collapse;
        }}
        .admission-table th, .admission-table td {{
            padding: 12px;
            text-align: left;
            border: 1px solid #ddd;
        }}
        .admission-table th {{
            background-color: #4CAF50;
            color: white;
        }}
        .admission-table tr:nth-child(even) {{
            background-color: #f2f2f2;
        }}
    </style></head><body>
    <div class="header">
        <h1>ARVD ADMISSION</h1>
        <a href="/dashboard-login" class="btn dashboard-btn">Dashboard</a>
    </div>
    <div class="container">
        <h2>Welcome to ARVD Admission Portal</h2>
        <a href="/apply" class="btn">Apply for Admission</a>
        
        <h3>Current Admission Availability</h3>
        <table class="admission-table">
            <thead>
                <tr>
                    <th>Classes</th>
                    <th>Available Admissions</th>
                </tr>
            </thead>
            <tbody>
                {class_rows}
            </tbody>
        </table>
    </div>
    </body></html>"""

def get_dashboard_login_page(error=False):
    error_msg = '<div class="error" style="color:red;">Invalid username or password</div>' if error else ''
    return f"""<!DOCTYPE html><html><head><title>Dashboard Login</title><style>body {{font-family: Arial, sans-serif;background-color: #f4f4f9;margin: 0;padding: 0;}}.login-container {{width: 300px;margin: 100px auto;padding: 20px;background: white;border-radius: 5px;box-shadow: 0 0 10px rgba(0,0,0,0.1);text-align: center;}}.login-container h2 {{margin-top: 0;color: #333;}}.login-container input {{width: 100%;padding: 10px;margin: 10px 0;border: 1px solid #ddd;border-radius: 5px;}}.login-container button {{width: 100%;padding: 10px;background: #4CAF50;color: white;border: none;border-radius: 5px;cursor: pointer;}}.login-container button:hover {{background: #45a049;}}.back-btn {{display: block;margin-top: 10px;text-align: center;color: #4CAF50;text-decoration: none;}}</style></head><body><div class="login-container"><h2>Dashboard Login</h2>{error_msg}<form action="/dashboard" method="post"><input type="text" name="username" placeholder="Username" required><input type="password" name="password" placeholder="Password" required><button type="submit">Login</button></form><a href="/" class="back-btn">Back to Home</a></div></body></html>"""

def get_dashboard_page():
    return """<!DOCTYPE html><html><head><title>Dashboard</title><style>body {font-family: Arial, sans-serif;margin: 0;padding: 0;background-color: #f4f4f9;}.header {background-color: #333;color: white;padding: 20px;text-align: center;}.container {width: 80%;margin: auto;overflow: hidden;padding: 20px;text-align: center;}.btn {display: inline-block;background: #4CAF50;color: white;padding: 10px 20px;text-decoration: none;border-radius: 5px;margin: 10px;border: none;cursor: pointer;}.btn:hover {background: #45a049;}.logout-btn {background: #f44336;}.logout-btn:hover {background: #d32f2f;}</style></head><body><div class="header"><h1>Dashboard</h1></div><div class="container"><a href="/update-classes" class="btn">Update Classes</a><a href="/registration-data" class="btn">Registration Data</a><a href="/" class="btn logout-btn">Logout</a></div></body></html>"""

def get_update_classes_page():
    conn = sqlite3.connect('arvd_admission.db')
    c = conn.cursor()
    c.execute("SELECT * FROM classes")
    classes = c.fetchall()
    conn.close()
    
    rows = ""
    for cls in classes:
        rows += f"""<tr><td><input type="text" name="class_name_{cls[0]}" value="{cls[1]}" required></td><td><input type="number" name="available_seats_{cls[0]}" value="{cls[2]}" required></td><td><button type="button" onclick="deleteRow({cls[0]})">Delete</button></td></tr>"""
    
    return f"""<!DOCTYPE html><html><head><title>Update Classes</title><style>body {{font-family: Arial, sans-serif;margin: 0;padding: 0;background-color: #f4f4f9;}}.header {{background-color: #333;color: white;padding: 20px;text-align: center;}}.container {{width: 80%;margin: auto;overflow: hidden;padding: 20px;}}table {{width: 100%;border-collapse: collapse;margin: 20px 0;}}table, th, td {{border: 1px solid #ddd;}}th, td {{padding: 12px;text-align: left;}}th {{background-color: #4CAF50;color: white;}}tr:nth-child(even) {{background-color: #f2f2f2;}}input[type="text"], input[type="number"] {{width: 90%;padding: 8px;border: 1px solid #ddd;border-radius: 4px;}}button, .btn {{background: #4CAF50;color: white;padding: 8px 16px;border: none;border-radius: 4px;cursor: pointer;text-decoration: none;}}button:hover, .btn:hover {{background: #45a049;}}.add-row-btn {{margin-bottom: 20px;}}.success-message {{color: green;margin: 20px 0;}}.back-btn {{display: inline-block;margin-top: 20px;background: #333;}}.back-btn:hover {{background: #555;}}</style><script>function addRow() {{var table = document.getElementById("classesTable");var rowCount = table.rows.length;var row = table.insertRow(rowCount);var cell1 = row.insertCell(0);var cell2 = row.insertCell(1);var cell3 = row.insertCell(2);cell1.innerHTML = '<input type="text" name="new_class_name[]" required>';cell2.innerHTML = '<input type="number" name="new_available_seats[]" required>';cell3.innerHTML = '<button type="button" onclick="deleteRow(-1)">Delete</button>';}}function deleteRow(id) {{if (id !== -1) {{if (confirm("Are you sure you want to delete this class?")) {{window.location.href = '/delete-class?id=' + id;}}}} else {{var row = this.parentNode.parentNode;row.parentNode.removeChild(row);}}}}</script></head><body><div class="header"><h1>Update Classes</h1></div><div class="container"><button type="button" class="add-row-btn" onclick="addRow()">Add New Class</button><form action="/update-classes" method="post"><table id="classesTable"><thead><tr><th>Admission Available for Classes</th><th>Number of Admissions Available</th><th>Action</th></tr></thead><tbody>{rows}</tbody></table><button type="submit">Update</button></form><a href="/dashboard" class="btn back-btn">Back to Dashboard</a></div></body></html>"""

def get_registration_data_page():
    conn = sqlite3.connect('arvd_admission.db')
    c = conn.cursor()
    c.execute("SELECT id, name, class, phone, email FROM students ORDER BY class, name")
    students = c.fetchall()
    conn.close()
    
    students_html = ""
    for student in students:
        students_html += f"""
        <div class="student-item">
            <div class="student-header" onclick="toggleDetails('details-{student[0]}')">
                <span>{student[1]} - {student[2]}</span>
                <div>
                    <span class="arrow">▼</span>
                    <button class="delete-btn" onclick="deleteStudent({student[0]}, event)">Delete</button>
                </div>
            </div>
            <div class="student-details" id="details-{student[0]}" style="display:none;">
                <p><strong>Name:</strong> {student[1]}</p>
                <p><strong>Class:</strong> {student[2]}</p>
                <p><strong>Phone:</strong> {student[3]}</p>
                <p><strong>Email:</strong> {student[4]}</p>
            </div>
        </div>
        """
    
    return f"""<!DOCTYPE html><html><head><title>Registration Data</title><style>
        body {{
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 0;
            background-color: #f4f4f9;
        }}
        .header {{
            background-color: #333;
            color: white;
            padding: 20px;
            text-align: center;
        }}
        .container {{
            width: 80%;
            margin: auto;
            overflow: hidden;
            padding: 20px;
        }}
        .student-item {{
            margin-bottom: 10px;
            background: white;
            border-radius: 5px;
            box-shadow: 0 0 5px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        .student-header {{
            padding: 15px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            cursor: pointer;
            background-color: #f8f8f8;
            border-bottom: 1px solid #eee;
        }}
        .student-header:hover {{
            background-color: #eee;
        }}
        .arrow {{
            font-size: 12px;
            transition: transform 0.3s;
            margin-right: 10px;
        }}
        .student-details {{
            padding: 15px;
            background-color: white;
        }}
        .student-details p {{
            margin: 8px 0;
            padding: 8px;
            background: #f9f9f9;
            border-radius: 4px;
        }}
        .delete-btn {{
            background: #f44336;
            color: white;
            border: none;
            padding: 5px 10px;
            border-radius: 4px;
            cursor: pointer;
        }}
        .delete-btn:hover {{
            background: #d32f2f;
        }}
        .back-btn {{
            display: inline-block;
            margin-top: 20px;
            background: #333;
            color: white;
            padding: 10px 20px;
            text-decoration: none;
            border-radius: 4px;
        }}
        .back-btn:hover {{
            background: #555;
        }}
    </style>
    <script>
        function toggleDetails(id) {{
            var element = document.getElementById(id);
            var arrow = element.previousElementSibling.querySelector('.arrow');
            if (element.style.display === 'none') {{
                element.style.display = 'block';
                arrow.textContent = '▲';
            }} else {{
                element.style.display = 'none';
                arrow.textContent = '▼';
            }}
        }}
        
        function deleteStudent(id, event) {{
            event.stopPropagation();
            if (confirm("Are you sure you want to delete this student?")) {{
                window.location.href = '/delete-student?id=' + id;
            }}
        }}
    </script>
    </head>
    <body>
        <div class="header">
            <h1>Registration Data</h1>
        </div>
        <div class="container">
            {students_html}
            <a href="/dashboard" class="back-btn">Back to Dashboard</a>
        </div>
    </body>
    </html>"""

def get_student_details_page(student_id):
    conn = sqlite3.connect('arvd_admission.db')
    c = conn.cursor()
    c.execute("SELECT * FROM students WHERE id=?", (student_id,))
    student = c.fetchone()
    conn.close()
    
    if not student:
        return "<h1>Student not found</h1>"
    
    return f"""<!DOCTYPE html><html><head><title>Student Details</title><style>body {{font-family: Arial, sans-serif;margin: 0;padding: 0;background-color: #f4f4f9;}}.header {{background-color: #333;color: white;padding: 20px;text-align: center;}}.container {{width: 80%;margin: auto;overflow: hidden;padding: 20px;background: white;border-radius: 5px;box-shadow: 0 0 10px rgba(0,0,0,0.1);margin-top: 20px;}}.student-details {{margin-bottom: 20px;}}.student-details p {{margin: 10px 0;padding: 8px;background: #f9f9f9;border-radius: 4px;}}.student-details strong {{display: inline-block;width: 150px;}}.btn {{display: inline-block;background: #4CAF50;color: white;padding: 10px 20px;text-decoration: none;border-radius: 5px;margin-right: 10px;}}.btn:hover {{background: #45a049;}}.back-btn {{background: #333;}}.back-btn:hover {{background: #555;}}</style></head><body><div class="header"><h1>Student Details</h1></div><div class="container"><div class="student-details"><p><strong>Name:</strong> {student[1]}</p><p><strong>Class:</strong> {student[2]}</p><p><strong>Phone:</strong> {student[3]}</p><p><strong>Email:</strong> {student[4]}</p></div><a href="/registration-data" class="btn back-btn">Back to Registration Data</a></div></body></html>"""

def get_apply_page():
    conn = sqlite3.connect('arvd_admission.db')
    c = conn.cursor()
    c.execute("SELECT class_name FROM classes WHERE available_seats > 0")
    classes = c.fetchall()
    conn.close()
    
    class_options = ""
    for cls in classes:
        class_options += f'<option value="{cls[0]}">{cls[0]}</option>'
    
    return f"""<!DOCTYPE html><html><head><title>Apply for Admission</title><style>body {{font-family: Arial, sans-serif;margin: 0;padding: 0;background-color: #f4f4f9;}}.header {{background-color: #4CAF50;color: white;padding: 20px;text-align: center;}}.container {{width: 50%;margin: auto;overflow: hidden;padding: 20px;background: white;border-radius: 5px;box-shadow: 0 0 10px rgba(0,0,0,0.1);margin-top: 20px;}}.form-group {{margin-bottom: 20px;}}.form-group label {{display: block;margin-bottom: 5px;font-weight: bold;}}.form-group input, .form-group select {{width: 100%;padding: 10px;border: 1px solid #ddd;border-radius: 4px;}}.btn {{display: inline-block;background: #4CAF50;color: white;padding: 10px 20px;text-decoration: none;border-radius: 5px;border: none;cursor: pointer;}}.btn:hover {{background: #45a049;}}.success-message {{color: green;margin: 20px 0;text-align: center;}}.back-btn {{display: block;text-align: center;margin-top: 20px;color: #4CAF50;text-decoration: none;}}.back-btn:hover {{text-decoration: underline;}}</style></head><body><div class="header"><h1>Apply for Admission</h1></div><div class="container"><form action="/apply" method="post"><div class="form-group"><label for="name">Student Name:</label><input type="text" id="name" name="name" required></div><div class="form-group"><label for="class">Class:</label><select id="class" name="class" required><option value="">Select a class</option>{class_options}</select></div><div class="form-group"><label for="phone">Phone Number:</label><input type="tel" id="phone" name="phone" required></div><div class="form-group"><label for="email">Email:</label><input type="email" id="email" name="email" required></div><button type="submit" class="btn">Apply</button></form><a href="/" class="back-btn">Back to Home</a></div></body></html>"""

def get_success_page(message, back_url):
    return f"""<!DOCTYPE html><html><head><title>Success</title><style>body {{font-family: Arial, sans-serif;margin: 0;padding: 0;background-color: #f4f4f9;}}.header {{background-color: #4CAF50;color: white;padding: 20px;text-align: center;}}.container {{width: 50%;margin: 50px auto;padding: 20px;background: white;border-radius: 5px;box-shadow: 0 0 10px rgba(0,0,0,0.1);text-align: center;}}.success-message {{color: green;font-size: 18px;margin-bottom: 20px;}}.btn {{display: inline-block;background: #4CAF50;color: white;padding: 10px 20px;text-decoration: none;border-radius: 5px;}}.btn:hover {{background: #45a049;}}</style></head><body><div class="header"><h1>Success</h1></div><div class="container"><div class="success-message">{message}</div><a href="{back_url}" class="btn">Continue</a></div></body></html>"""

class ARVDRequestHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        
        if path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(get_home_page().encode())
        
        elif path == '/dashboard-login':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(get_dashboard_login_page().encode())
        
        elif path == '/dashboard':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(get_dashboard_page().encode())
        
        elif path == '/update-classes':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(get_update_classes_page().encode())
        
        elif path == '/registration-data':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(get_registration_data_page().encode())
        
        elif path == '/student-details':
            query = parse_qs(parsed_path.query)
            student_id = query.get('id', [None])[0]
            if student_id:
                self.send_response(200)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                self.wfile.write(get_student_details_page(student_id).encode())
            else:
                self.send_error(404, "Student ID not provided")
        
        elif path == '/delete-class':
            query = parse_qs(parsed_path.query)
            class_id = query.get('id', [None])[0]
            
            if class_id:
                conn = sqlite3.connect('arvd_admission.db')
                c = conn.cursor()
                c.execute("DELETE FROM classes WHERE id=?", (class_id,))
                conn.commit()
                conn.close()
                
                # Redirect back to update-classes page after deletion
                self.send_response(302)
                self.send_header('Location', '/update-classes')
                self.end_headers()
            else:
                self.send_error(400, "Class ID not provided")
        
        elif path == '/delete-student':
            query = parse_qs(parsed_path.query)
            student_id = query.get('id', [None])[0]
            
            if student_id:
                conn = sqlite3.connect('arvd_admission.db')
                c = conn.cursor()
                
                # Get student class before deletion to update available seats
                c.execute("SELECT class FROM students WHERE id=?", (student_id,))
                student = c.fetchone()
                
                if student:
                    class_name = student[0]
                    # Delete student
                    c.execute("DELETE FROM students WHERE id=?", (student_id,))
                    # Increment available seats
                    c.execute("UPDATE classes SET available_seats = available_seats + 1 WHERE class_name=?", (class_name,))
                    conn.commit()
                    conn.close()
                    
                    # Redirect back to registration data page after deletion
                    self.send_response(302)
                    self.send_header('Location', '/registration-data')
                    self.end_headers()
                else:
                    conn.close()
                    self.send_error(404, "Student not found")
            else:
                self.send_error(400, "Student ID not provided")
        
        elif path == '/apply':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(get_apply_page().encode())
        
        else:
            self.send_error(404, "Page not found")
    
    def do_POST(self):
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length).decode('utf-8')
        post_params = parse_qs(post_data)
        
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        
        if path == '/dashboard':
            username = post_params.get('username', [''])[0]
            password = post_params.get('password', [''])[0]
            
            if username == 'Thaneesh' and password == '13122009':
                self.send_response(200)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                self.wfile.write(get_dashboard_page().encode())
            else:
                self.send_response(200)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                self.wfile.write(get_dashboard_login_page(error=True).encode())
        
        elif path == '/update-classes':
            conn = sqlite3.connect('arvd_admission.db')
            c = conn.cursor()
            
            c.execute("SELECT id FROM classes")
            existing_ids = [row[0] for row in c.fetchall()]
            
            for id in existing_ids:
                class_name = post_params.get(f'class_name_{id}', [''])[0]
                available_seats = post_params.get(f'available_seats_{id}', ['0'])[0]
                
                if class_name and available_seats:
                    c.execute("UPDATE classes SET class_name=?, available_seats=? WHERE id=?", 
                             (class_name, available_seats, id))
            
            new_class_names = post_params.get('new_class_name[]', [])
            new_available_seats = post_params.get('new_available_seats[]', [])
            
            for i in range(len(new_class_names)):
                class_name = new_class_names[i]
                available_seats = new_available_seats[i] if i < len(new_available_seats) else 0
                
                if class_name:
                    c.execute("INSERT INTO classes (class_name, available_seats) VALUES (?, ?)", 
                             (class_name, available_seats))
            
            conn.commit()
            conn.close()
            
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(get_success_page("Classes updated successfully!", "/update-classes").encode())
        
        elif path == '/apply':
            name = post_params.get('name', [''])[0]
            class_name = post_params.get('class', [''])[0]
            phone = post_params.get('phone', [''])[0]
            email = post_params.get('email', [''])[0]
            
            if name and class_name and phone and email:
                conn = sqlite3.connect('arvd_admission.db')
                c = conn.cursor()
                
                c.execute("SELECT available_seats FROM classes WHERE class_name=?", (class_name,))
                result = c.fetchone()
                
                if result and result[0] > 0:
                    c.execute("INSERT INTO students (name, class, phone, email) VALUES (?, ?, ?, ?)", 
                             (name, class_name, phone, email))
                    
                    c.execute("UPDATE classes SET available_seats = available_seats - 1 WHERE class_name=?", 
                             (class_name,))
                    
                    conn.commit()
                    conn.close()
                    
                    self.send_response(200)
                    self.send_header('Content-type', 'text/html')
                    self.end_headers()
                    self.wfile.write(get_success_page("Applied successfully!", "/").encode())
                else:
                    conn.close()
                    self.send_error(400, "No available seats in this class")
            else:
                self.send_error(400, "All fields are required")
        
        else:
            self.send_error(404, "Page not found")

def run_server():
    PORT = 8000
    with socketserver.TCPServer(("", PORT), ARVDRequestHandler) as httpd:
        print(f"Serving at port {PORT}")
        print(f"Access the application at: http://localhost:{PORT}")
        
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server...")
            httpd.server_close()

if __name__ == '__main__':
    run_server()