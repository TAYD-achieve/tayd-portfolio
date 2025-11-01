from http.server import BaseHTTPRequestHandler, HTTPServer
import sqlite3
from datetime import datetime
from fpdf import FPDF
import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# Database setup
def init_db():
    conn = sqlite3.connect('inventory.db')
    c = conn.cursor()
    
    c.execute('''
    CREATE TABLE IF NOT EXISTS vendors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        phone TEXT,
        location TEXT,
        products TEXT,
        delivered_to TEXT,
        budget REAL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    
    c.execute('''
    CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        vendor_id INTEGER,
        vendor_name TEXT NOT NULL,
        fixed_location TEXT,
        delivery_date TEXT,
        delivered_to TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (vendor_id) REFERENCES vendors (id)
    )''')
    
    conn.commit()
    return conn

# PDF generation with ASCII encoding
def generate_pdf(data):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    
    pdf.set_font("Arial", 'B', 16)
    pdf.cell(200, 10, txt="Vendor Delivery Details", ln=True, align='C')
    pdf.ln(10)
    
    pdf.set_font("Arial", size=12)
    pdf.cell(200, 10, txt=f"Vendor Name: {data['vendor_name']}", ln=True)
    pdf.cell(200, 10, txt=f"Vendor Phone: {data['vendor_phone']}", ln=True)
    pdf.cell(200, 10, txt=f"Location: {data['location']}", ln=True)
    pdf.cell(200, 10, txt=f"Products: {data['products']}", ln=True)
    pdf.cell(200, 10, txt=f"Total Budget: {data['budget']}", ln=True)  # Removed ₹ symbol
    pdf.cell(200, 10, txt=f"Product Location: {data['fixed_location']}", ln=True)
    pdf.cell(200, 10, txt=f"Date of Delivery: {data['delivery_date']}", ln=True)
    pdf.cell(200, 10, txt=f"Delivered To: {data['delivered_to']}", ln=True)
    
    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)
    filename = f"vendor_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    filepath = output_dir / filename
    pdf.output(str(filepath))
    return filepath

# HTML Templates (unchanged except for removing ₹ symbol)
HOME_PAGE = """<!DOCTYPE html>
<html>
<head><title>Inventory Management</title></head>
<body>
<div style="max-width:800px;margin:0 auto;text-align:center">
<h1>Inventory Management System</h1>
<p>Select an option to proceed:</p>
<a href="/vendor" style="display:inline-block;padding:10px 20px;margin:10px;background:#4CAF50;color:white;text-decoration:none;border-radius:5px">Vendor Data</a>
<a href="/customer" style="display:inline-block;padding:10px 20px;margin:10px;background:#4CAF50;color:white;text-decoration:none;border-radius:5px">Customer Data</a>
</div>
</body>
</html>"""

VENDOR_FORM = """<!DOCTYPE html>
<html>
<head><title>Vendor Data</title></head>
<body>
<div style="max-width:600px;margin:0 auto">
<h1 style="text-align:center">Vendor Data Entry</h1>
<form action="/submit_vendor" method="post">
<label style="font-weight:bold">Vendor Name*</label><br>
<input type="text" name="name" required style="padding:8px;width:100%;box-sizing:border-box"><br>

<label style="font-weight:bold">Vendor Phone</label><br>
<input type="text" name="phone" style="padding:8px;width:100%;box-sizing:border-box"><br>

<label style="font-weight:bold">Location</label><br>
<input type="text" name="location" style="padding:8px;width:100%;box-sizing:border-box"><br>

<label style="font-weight:bold">Type of Product*</label><br>
<div style="display:grid;grid-template-columns:repeat(2,1fr);gap:10px">
<label><input type="checkbox" name="products" value="Monitor"> Monitor</label>
<label><input type="checkbox" name="products" value="CPU"> CPU</label>
<label><input type="checkbox" name="products" value="Keyboard"> Keyboard</label>
<label><input type="checkbox" name="products" value="Mouse"> Mouse</label>
<label><input type="checkbox" name="products" value="IFB Panel"> IFB Panel</label>
<label><input type="checkbox" name="products" value="Printer"> Printer</label>
<label><input type="checkbox" name="products" value="Networking"> Networking</label>
</div><br>

<label style="font-weight:bold">Delivered To*</label><br>
<select name="delivered_to" required style="padding:8px;width:100%;box-sizing:border-box">
<option value="ARVD INCHARGE">ARVD INCHARGE</option>
<option value="Admin">Admin</option>
<option value="Principal">Principal</option>
</select><br>

<label style="font-weight:bold">Total Budget</label><br>
<input type="number" name="budget" min="0" step="1000" style="padding:8px;width:100%;box-sizing:border-box"><br>

<div style="display:flex;justify-content:center;gap:10px;margin-top:20px">
<button type="submit" style="padding:10px 20px;background:#4CAF50;color:white;border:none;border-radius:5px;cursor:pointer">Submit Vendor Data</button>
<a href="/" style="padding:10px 20px;background:#f44336;color:white;text-decoration:none;border-radius:5px">Back to Home</a>
</div>
</form>
</div>
</body>
</html>"""

CUSTOMER_FORM = """<!DOCTYPE html>
<html>
<head><title>Customer Entry</title></head>
<body>
<div style="max-width:600px;margin:0 auto">
<h1 style="text-align:center">Customer Entry</h1>
<form action="/submit_customer" method="post">
<label style="font-weight:bold">Vendor Name*</label><br>
<select name="vendor_name" required style="padding:8px;width:100%;box-sizing:border-box">
{vendor_options}
</select><br>

<label style="font-weight:bold">Fixed Product Location*</label><br>
<select name="fixed_location" required style="padding:8px;width:100%;box-sizing:border-box">
<option value="Computer Lab">Computer Lab</option>
<option value="Classroom">Classroom</option>
</select><br>

<label style="font-weight:bold">Date of Delivery*</label><br>
<input type="date" name="delivery_date" required style="padding:8px;width:100%;box-sizing:border-box"><br>

<label style="font-weight:bold">Delivered To*</label><br>
<select name="delivered_to" required style="padding:8px;width:100%;box-sizing:border-box">
<option value="ARVD INCHARGE">ARVD INCHARGE</option>
<option value="Admin">Admin</option>
<option value="Principal">Principal</option>
</select><br>

<div style="display:flex;justify-content:center;gap:10px;margin-top:20px">
<button type="submit" style="padding:10px 20px;background:#4CAF50;color:white;border:none;border-radius:5px;cursor:pointer">Submit Customer Data</button>
<a href="/" style="padding:10px 20px;background:#f44336;color:white;text-decoration:none;border-radius:5px">Back to Home</a>
</div>
</form>
</div>
</body>
</html>"""

SUCCESS_PAGE = """<!DOCTYPE html>
<html>
<head><title>Success</title></head>
<body>
<div style="max-width:600px;margin:0 auto;text-align:center">
<div style="color:#4CAF50;font-size:24px">✓ {message}</div>
<a href="/" style="display:inline-block;padding:10px 20px;margin-top:20px;background:#4CAF50;color:white;text-decoration:none;border-radius:5px">Back to Home</a>
{pdf_link}
</div>
</body>
</html>"""

class RequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        conn = init_db()
        
        if self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(HOME_PAGE.encode('utf-8'))
            
        elif self.path == '/vendor':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(VENDOR_FORM.encode('utf-8'))
            
        elif self.path == '/customer':
            c = conn.cursor()
            vendors = c.execute("SELECT DISTINCT name FROM vendors").fetchall()
            vendor_options = ""
            for vendor in vendors:
                vendor_options += f'<option value="{vendor[0]}">{vendor[0]}</option>'
            
            customer_form = CUSTOMER_FORM.format(vendor_options=vendor_options)
            
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(customer_form.encode('utf-8'))
            
        elif self.path.startswith('/output/'):
            try:
                filename = self.path.split('/')[-1]
                filepath = Path("output") / filename
                
                if filepath.exists():
                    with open(filepath, 'rb') as f:
                        self.send_response(200)
                        self.send_header('Content-type', 'application/pdf')
                        self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
                        self.end_headers()
                        self.wfile.write(f.read())
                else:
                    self.send_error(404, "File not found")
            except Exception as e:
                self.send_error(500, f"Error serving file: {str(e)}")
            
        else:
            self.send_error(404, "Page Not Found")
            
        conn.close()

    def do_POST(self):
        conn = init_db()
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length).decode('utf-8')
        data = parse_qs(post_data)
        
        if self.path == '/submit_vendor':
            try:
                name = data['name'][0]
                phone = data.get('phone', [''])[0]
                location = data.get('location', [''])[0]
                products = ', '.join(data.get('products', []))
                delivered_to = data['delivered_to'][0]
                budget = float(data.get('budget', ['0'])[0])
                
                c = conn.cursor()
                c.execute(
                    "INSERT INTO vendors (name, phone, location, products, delivered_to, budget) VALUES (?, ?, ?, ?, ?, ?)",
                    (name, phone, location, products, delivered_to, budget)
                )
                conn.commit()
                
                self.send_response(200)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                self.wfile.write(SUCCESS_PAGE.format(
                    message="Vendor data saved successfully!",
                    pdf_link=""
                ).encode('utf-8'))
                
            except Exception as e:
                self.send_error(500, f"Error saving vendor data: {str(e)}")
                
        elif self.path == '/submit_customer':
            try:
                vendor_name = data['vendor_name'][0]
                fixed_location = data['fixed_location'][0]
                delivery_date = data['delivery_date'][0]
                delivered_to = data['delivered_to'][0]
                
                c = conn.cursor()
                vendor = c.execute(
                    "SELECT phone, location, products, budget FROM vendors WHERE name = ? LIMIT 1",
                    (vendor_name,)
                ).fetchone()
                
                if not vendor:
                    raise ValueError("Vendor not found")
                
                vendor_phone, vendor_location, vendor_products, vendor_budget = vendor
                
                c.execute(
                    "INSERT INTO customers (vendor_name, fixed_location, delivery_date, delivered_to) VALUES (?, ?, ?, ?)",
                    (vendor_name, fixed_location, delivery_date, delivered_to)
                )
                conn.commit()
                
                pdf_data = {
                    "vendor_name": vendor_name,
                    "vendor_phone": vendor_phone,
                    "location": vendor_location,
                    "products": vendor_products,
                    "budget": vendor_budget,
                    "fixed_location": fixed_location,
                    "delivery_date": delivery_date,
                    "delivered_to": delivered_to
                }
                pdf_path = generate_pdf(pdf_data)
                pdf_filename = os.path.basename(pdf_path)
                pdf_link = f'<a href="/output/{pdf_filename}" style="display:inline-block;padding:10px 20px;margin-top:20px;background:#4CAF50;color:white;text-decoration:none;border-radius:5px" download>Download PDF</a>'
                
                self.send_response(200)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                self.wfile.write(SUCCESS_PAGE.format(
                    message="Customer data saved successfully!",
                    pdf_link=pdf_link
                ).encode('utf-8'))
                
            except Exception as e:
                self.send_error(500, f"Error saving customer data: {str(e)}")
                
        else:
            self.send_error(404, "Page Not Found")
            
        conn.close()

def run(server_class=HTTPServer, handler_class=RequestHandler, port=8000):
    server_address = ('', port)
    httpd = server_class(server_address, handler_class)
    print(f"Starting server on port {port}...")
    
    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)
    
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        httpd.server_close()

if __name__ == '__main__':
    run()