from flask import Flask, request, redirect, url_for, jsonify, send_file
import sqlite3
import datetime
import os
import webbrowser
import threading
import time
import json
import tempfile

app = Flask(__name__)
app.secret_key = 'billing-system-secret-key-2024'

# ==================== DATABASE SETUP ====================
def init_db():
    conn = sqlite3.connect('billing_system.db', check_same_thread=False)
    c = conn.cursor()
   
    # Items table
    c.execute('''
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            price REAL NOT NULL,
            quantity_available INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
   
    # Bills table
    c.execute('''
        CREATE TABLE IF NOT EXISTS bills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_number TEXT UNIQUE,
            total_amount REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            items_data TEXT NOT NULL
        )
    ''')
   
    # Insert sample data if empty
    items_count = c.execute('SELECT COUNT(*) FROM items').fetchone()[0]
    if items_count == 0:
        sample_items = [
            ('Apple', 50.0, 100),
            ('Banana', 30.0, 50),
            ('Orange', 40.0, 75),
            ('Mango', 60.0, 25),
            ('Grapes', 80.0, 30),
            ('Pineapple', 120.0, 15)
        ]
        c.executemany('INSERT INTO items (name, price, quantity_available) VALUES (?, ?, ?)', sample_items)
   
    conn.commit()
    conn.close()
    print("✅ Database initialized successfully!")

init_db()

def get_db_connection():
    conn = sqlite3.connect('billing_system.db', check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def generate_bill_number():
    return f"BILL-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}"

def open_browser():
    """Open browser after 3 seconds when server starts"""
    time.sleep(3)
    webbrowser.open('http://localhost:5000')

# ==================== ROUTES ====================

# ==================== HOME PAGE ====================
@app.route('/')
def home():
    return '''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Store Billing System</title>
        <style>
            * {
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }
            body {
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                min-height: 100vh;
                display: flex;
                align-items: center;
                justify-content: center;
                padding: 20px;
            }
            .container {
                background: white;
                padding: 50px;
                border-radius: 25px;
                box-shadow: 0 25px 50px rgba(0,0,0,0.15);
                text-align: center;
                max-width: 600px;
                width: 100%;
                backdrop-filter: blur(10px);
            }
            h1 {
                color: #2c3e50;
                margin-bottom: 10px;
                font-size: 3em;
                font-weight: 700;
                background: linear-gradient(45deg, #667eea, #764ba2);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
            }
            .subtitle {
                color: #7f8c8d;
                margin-bottom: 40px;
                font-size: 1.2em;
            }
            .button-grid {
                display: grid;
                gap: 25px;
                margin-top: 40px;
            }
            .btn {
                padding: 20px 40px;
                font-size: 1.3em;
                border: none;
                border-radius: 15px;
                cursor: pointer;
                transition: all 0.4s ease;
                text-decoration: none;
                display: flex;
                align-items: center;
                justify-content: center;
                gap: 15px;
                color: white;
                font-weight: 600;
                position: relative;
                overflow: hidden;
            }
            .btn::before {
                content: '';
                position: absolute;
                top: 0;
                left: -100%;
                width: 100%;
                height: 100%;
                background: linear-gradient(90deg, transparent, rgba(255,255,255,0.2), transparent);
                transition: 0.5s;
            }
            .btn:hover::before {
                left: 100%;
            }
            .btn-add {
                background: linear-gradient(45deg, #4CAF50, #45a049);
                box-shadow: 0 10px 25px rgba(76, 175, 80, 0.3);
            }
            .btn-generate {
                background: linear-gradient(45deg, #2196F3, #1976D2);
                box-shadow: 0 10px 25px rgba(33, 150, 243, 0.3);
            }
            .btn-history {
                background: linear-gradient(45deg, #FF9800, #F57C00);
                box-shadow: 0 10px 25px rgba(255, 152, 0, 0.3);
            }
            .btn:hover {
                transform: translateY(-5px) scale(1.02);
                box-shadow: 0 15px 35px rgba(0,0,0,0.2);
            }
            .logo {
                font-size: 4em;
                margin-bottom: 20px;
                background: linear-gradient(45deg, #667eea, #764ba2);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
            }
            .status {
                background: linear-gradient(45deg, #28a745, #20c997);
                color: white;
                padding: 12px 25px;
                border-radius: 50px;
                margin-bottom: 30px;
                display: inline-block;
                font-weight: 600;
                box-shadow: 0 5px 15px rgba(40, 167, 69, 0.3);
            }
            .feature-icon {
                font-size: 1.5em;
            }
            .stats {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 20px;
                margin-top: 30px;
                padding: 20px;
                background: #f8f9fa;
                border-radius: 15px;
            }
            .stat-item {
                text-align: center;
            }
            .stat-number {
                font-size: 2em;
                font-weight: bold;
                color: #667eea;
            }
            .stat-label {
                color: #6c757d;
                font-size: 0.9em;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="logo">🧾</div>
            <div class="status">✅ System Running Perfectly</div>
            <h1>Store Billing System</h1>
            <div class="subtitle">Complete Inventory & Billing Management Solution</div>
           
            <div class="button-grid">
                <a href="/add_items" class="btn btn-add">
                    <span class="feature-icon">📦</span>
                    Manage Items
                </a>
                <a href="/generate_bill" class="btn btn-generate">
                    <span class="feature-icon">🧾</span>
                    Generate Bill
                </a>
                <a href="/history" class="btn btn-history">
                    <span class="feature-icon">📊</span>
                    Bill History
                </a>
            </div>
           
            <div class="stats">
                <div class="stat-item">
                    <div class="stat-number" id="itemsCount">0</div>
                    <div class="stat-label">Total Items</div>
                </div>
                <div class="stat-item">
                    <div class="stat-number" id="billsCount">0</div>
                    <div class="stat-label">Bills Generated</div>
                </div>
            </div>
        </div>

        <script>
            // Load stats
            fetch('/get_stats')
                .then(response => response.json())
                .then(data => {
                    document.getElementById('itemsCount').textContent = data.items_count;
                    document.getElementById('billsCount').textContent = data.bills_count;
                });
        </script>
    </body>
    </html>
    '''

# ==================== MANAGE ITEMS PAGE ====================
@app.route('/add_items')
def add_items():
    conn = get_db_connection()
    items = conn.execute('SELECT * FROM items ORDER BY name').fetchall()
    conn.close()
   
    items_html = ''
    for item in items:
        items_html += f'''
        <div class="item-card">
            <div class="item-details">
                <input type="text" class="item-name" value="{item['name']}" data-id="{item['id']}" placeholder="Item Name">
                <input type="number" class="item-price" value="{item['price']}" step="0.01" data-id="{item['id']}" placeholder="Price">
                <input type="number" class="item-quantity" value="{item['quantity_available']}" data-id="{item['id']}" placeholder="Quantity">
            </div>
            <button class="btn-delete" onclick="deleteItem({item['id']})">
                🗑️ Delete
            </button>
        </div>
        '''
   
    return f'''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Manage Items - Store Billing</title>
        <style>
            * {{
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }}
            body {{
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%);
                min-height: 100vh;
                padding: 20px;
            }}
            .container {{
                max-width: 1200px;
                margin: 0 auto;
                background: white;
                border-radius: 20px;
                overflow: hidden;
                box-shadow: 0 20px 40px rgba(0,0,0,0.1);
            }}
            .header {{
                background: linear-gradient(45deg, #4CAF50, #45a049);
                color: white;
                padding: 40px;
                text-align: center;
            }}
            .header h1 {{
                font-size: 2.8em;
                margin-bottom: 10px;
                font-weight: 700;
            }}
            .header p {{
                font-size: 1.2em;
                opacity: 0.9;
            }}
            .content {{
                display: grid;
                grid-template-columns: 1fr 300px;
                min-height: 600px;
            }}
            .items-section {{
                padding: 40px;
                border-right: 2px solid #f0f0f0;
            }}
            .items-list {{
                max-height: 500px;
                overflow-y: auto;
                margin-top: 20px;
            }}
            .item-card {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                padding: 20px;
                border: 2px solid #e3f2fd;
                border-radius: 15px;
                margin-bottom: 15px;
                background: #f8f9fa;
                transition: all 0.3s ease;
            }}
            .item-card:hover {{
                border-color: #4CAF50;
                transform: translateX(5px);
                box-shadow: 0 5px 15px rgba(0,0,0,0.1);
            }}
            .item-details {{
                display: grid;
                grid-template-columns: 2fr 1fr 1fr;
                gap: 15px;
                flex: 1;
            }}
            .item-details input {{
                padding: 12px;
                border: 2px solid #e0e0e0;
                border-radius: 8px;
                font-size: 16px;
                transition: border-color 0.3s ease;
            }}
            .item-details input:focus {{
                outline: none;
                border-color: #4CAF50;
                box-shadow: 0 0 0 3px rgba(76, 175, 80, 0.1);
            }}
            .btn-delete {{
                background: linear-gradient(45deg, #ff4444, #cc0000);
                color: white;
                border: none;
                padding: 12px 20px;
                border-radius: 8px;
                cursor: pointer;
                font-weight: 600;
                transition: all 0.3s ease;
            }}
            .btn-delete:hover {{
                transform: scale(1.05);
                box-shadow: 0 5px 15px rgba(255, 68, 68, 0.3);
            }}
            .actions-section {{
                padding: 40px;
                background: #f8f9fa;
                display: flex;
                flex-direction: column;
                gap: 20px;
            }}
            .btn {{
                padding: 18px;
                border: none;
                border-radius: 12px;
                cursor: pointer;
                font-size: 1.1em;
                font-weight: 600;
                transition: all 0.3s ease;
                text-decoration: none;
                text-align: center;
                color: white;
                display: flex;
                align-items: center;
                justify-content: center;
                gap: 10px;
            }}
            .btn-add {{
                background: linear-gradient(45deg, #2196F3, #1976D2);
                box-shadow: 0 5px 15px rgba(33, 150, 243, 0.3);
            }}
            .btn-home {{
                background: linear-gradient(45deg, #FF9800, #F57C00);
                box-shadow: 0 5px 15px rgba(255, 152, 0, 0.3);
            }}
            .btn-save {{
                background: linear-gradient(45deg, #4CAF50, #45a049);
                box-shadow: 0 5px 15px rgba(76, 175, 80, 0.3);
            }}
            .btn:hover {{
                transform: translateY(-3px);
                box-shadow: 0 8px 25px rgba(0,0,0,0.2);
            }}
            .section-title {{
                color: #2c3e50;
                margin-bottom: 20px;
                font-size: 1.5em;
                font-weight: 600;
            }}
            .empty-state {{
                text-align: center;
                padding: 60px 20px;
                color: #7f8c8d;
            }}
            .empty-state .icon {{
                font-size: 4em;
                margin-bottom: 20px;
                opacity: 0.5;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>📦 Manage Inventory</h1>
                <p>Add, edit, and manage your store items</p>
            </div>
            <div class="content">
                <div class="items-section">
                    <h2 class="section-title">Current Items</h2>
                    <div class="items-list" id="itemsList">
                        {items_html if items_html else '''
                        <div class="empty-state">
                            <div class="icon">📦</div>
                            <h3>No Items Added Yet</h3>
                            <p>Start by adding your first item to the inventory</p>
                        </div>
                        '''}
                    </div>
                </div>
                <div class="actions-section">
                    <a href="/add_new_item" class="btn btn-add">
                        ➕ Add New Item
                    </a>
                    <button class="btn btn-save" onclick="saveChanges()">
                        💾 Save Changes
                    </button>
                    <a href="/" class="btn btn-home">
                        🏠 Back to Home
                    </a>
                </div>
            </div>
        </div>

        <script>
            function saveChanges() {{
                const items = [];
                document.querySelectorAll('.item-card').forEach(card => {{
                    const name = card.querySelector('.item-name').value;
                    const price = card.querySelector('.item-price').value;
                    const quantity = card.querySelector('.item-quantity').value;
                    const id = card.querySelector('.item-name').dataset.id;
                   
                    if (name && price) {{
                        items.push({{
                            id: id,
                            name: name,
                            price: parseFloat(price),
                            quantity_available: parseInt(quantity)
                        }});
                    }}
                }});
               
                fetch('/update_items', {{
                    method: 'POST',
                    headers: {{
                        'Content-Type': 'application/json',
                    }},
                    body: JSON.stringify({{items: items}})
                }})
                .then(response => response.json())
                .then(data => {{
                    if (data.success) {{
                        alert('✅ Changes saved successfully!');
                    }} else {{
                        alert('❌ Error saving changes: ' + data.error);
                    }}
                }});
            }}
           
            function deleteItem(id) {{
                if (confirm('🗑️ Are you sure you want to delete this item?')) {{
                    fetch('/delete_item/' + id, {{
                        method: 'DELETE'
                    }})
                    .then(response => response.json())
                    .then(data => {{
                        if (data.success) {{
                            location.reload();
                        }} else {{
                            alert('❌ Error deleting item: ' + data.error);
                        }}
                    }});
                }}
            }}
        </script>
    </body>
    </html>
    '''

# ==================== ADD NEW ITEM PAGE ====================
@app.route('/add_new_item')
def add_new_item():
    return '''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Add New Item - Store Billing</title>
        <style>
            * {
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }
            body {
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                min-height: 100vh;
                display: flex;
                align-items: center;
                justify-content: center;
                padding: 20px;
            }
            .container {
                background: white;
                padding: 50px;
                border-radius: 20px;
                box-shadow: 0 20px 40px rgba(0,0,0,0.1);
                max-width: 500px;
                width: 100%;
            }
            h1 {
                color: #333;
                margin-bottom: 30px;
                text-align: center;
                font-size: 2.5em;
                background: linear-gradient(45deg, #4CAF50, #45a049);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
            }
            .form-group {
                margin-bottom: 25px;
            }
            label {
                display: block;
                margin-bottom: 8px;
                font-weight: 600;
                color: #555;
                font-size: 1.1em;
            }
            input {
                width: 100%;
                padding: 15px;
                border: 2px solid #e0e0e0;
                border-radius: 10px;
                font-size: 16px;
                transition: all 0.3s ease;
            }
            input:focus {
                outline: none;
                border-color: #4CAF50;
                box-shadow: 0 0 0 3px rgba(76, 175, 80, 0.1);
                transform: translateY(-2px);
            }
            .button-group {
                display: grid;
                gap: 15px;
                margin-top: 30px;
            }
            .btn {
                padding: 18px;
                border: none;
                border-radius: 10px;
                cursor: pointer;
                font-size: 1.1em;
                font-weight: 600;
                transition: all 0.3s ease;
                text-decoration: none;
                text-align: center;
            }
            .btn-add {
                background: linear-gradient(45deg, #4CAF50, #45a049);
                color: white;
                box-shadow: 0 5px 15px rgba(76, 175, 80, 0.3);
            }
            .btn-cancel {
                background: linear-gradient(45deg, #ff4444, #cc0000);
                color: white;
                box-shadow: 0 5px 15px rgba(255, 68, 68, 0.3);
            }
            .btn:hover {
                transform: translateY(-3px);
                box-shadow: 0 8px 25px rgba(0,0,0,0.2);
            }
            .form-icon {
                text-align: center;
                font-size: 4em;
                margin-bottom: 20px;
                color: #4CAF50;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="form-icon">➕</div>
            <h1>Add New Item</h1>
            <form id="addItemForm" action="/save_item" method="POST">
                <div class="form-group">
                    <label for="name">📝 Item Name:</label>
                    <input type="text" id="name" name="name" required placeholder="Enter item name">
                </div>
                <div class="form-group">
                    <label for="price">💰 Price:</label>
                    <input type="number" id="price" name="price" step="0.01" min="0" required placeholder="0.00">
                </div>
                <div class="form-group">
                    <label for="quantity">📦 Quantity Available:</label>
                    <input type="number" id="quantity" name="quantity" min="0" value="0" required placeholder="0">
                </div>
                <div class="button-group">
                    <button type="submit" class="btn btn-add">✅ Add Item</button>
                    <a href="/add_items" class="btn btn-cancel">❌ Cancel</a>
                </div>
            </form>
        </div>
    </body>
    </html>
    '''

# ==================== GENERATE BILL PAGE ====================
@app.route('/generate_bill')
def generate_bill():
    return '''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Generate Bill - Store Billing</title>
        <style>
            * {
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }
            body {
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%);
                min-height: 100vh;
                padding: 20px;
            }
            .container {
                max-width: 1400px;
                margin: 0 auto;
                background: white;
                border-radius: 20px;
                overflow: hidden;
                box-shadow: 0 20px 40px rgba(0,0,0,0.1);
            }
            .header {
                background: linear-gradient(45deg, #2196F3, #1976D2);
                color: white;
                padding: 40px;
                text-align: center;
            }
            .header h1 {
                font-size: 2.8em;
                margin-bottom: 10px;
                font-weight: 700;
            }
            .header p {
                font-size: 1.2em;
                opacity: 0.9;
            }
            .content {
                padding: 40px;
            }
            .bill-table {
                width: 100%;
                border-collapse: collapse;
                margin-bottom: 30px;
                background: white;
                border-radius: 15px;
                overflow: hidden;
                box-shadow: 0 5px 15px rgba(0,0,0,0.1);
            }
            .bill-table th,
            .bill-table td {
                border: 1px solid #e0e0e0;
                padding: 15px;
                text-align: left;
            }
            .bill-table th {
                background: linear-gradient(45deg, #f8f9fa, #e9ecef);
                font-weight: 600;
                color: #2c3e50;
                font-size: 1.1em;
            }
            .bill-table input, .bill-table select {
                width: 100%;
                padding: 12px;
                border: 2px solid #e0e0e0;
                border-radius: 8px;
                font-size: 14px;
                transition: all 0.3s ease;
            }
            .bill-table input:focus, .bill-table select:focus {
                outline: none;
                border-color: #2196F3;
                box-shadow: 0 0 0 3px rgba(33, 150, 243, 0.1);
            }
            .autocomplete {
                position: relative;
            }
            .autocomplete-items {
                position: absolute;
                border: 2px solid #e0e0e0;
                border-top: none;
                z-index: 99;
                top: 100%;
                left: 0;
                right: 0;
                background: white;
                max-height: 200px;
                overflow-y: auto;
                border-radius: 0 0 8px 8px;
                box-shadow: 0 5px 15px rgba(0,0,0,0.1);
            }
            .autocomplete-item {
                padding: 12px;
                cursor: pointer;
                border-bottom: 1px solid #f0f0f0;
                transition: background 0.2s ease;
            }
            .autocomplete-item:hover {
                background: #f8f9fa;
            }
            .autocomplete-item:last-child {
                border-bottom: none;
            }
            .total-section {
                text-align: right;
                margin-bottom: 30px;
                font-size: 1.8em;
                font-weight: 700;
                color: #2c3e50;
                background: linear-gradient(45deg, #f8f9fa, #e9ecef);
                padding: 25px;
                border-radius: 15px;
                box-shadow: 0 5px 15px rgba(0,0,0,0.1);
            }
            .actions {
                display: flex;
                gap: 20px;
                justify-content: center;
                flex-wrap: wrap;
            }
            .btn {
                padding: 18px 35px;
                border: none;
                border-radius: 12px;
                cursor: pointer;
                font-size: 1.1em;
                font-weight: 600;
                transition: all 0.3s ease;
                text-decoration: none;
                color: white;
                display: flex;
                align-items: center;
                gap: 10px;
                min-width: 200px;
                justify-content: center;
            }
            .btn-add-row {
                background: linear-gradient(45deg, #4CAF50, #45a049);
                box-shadow: 0 5px 15px rgba(76, 175, 80, 0.3);
            }
            .btn-print {
                background: linear-gradient(45deg, #2196F3, #1976D2);
                box-shadow: 0 5px 15px rgba(33, 150, 243, 0.3);
            }
            .btn-home {
                background: linear-gradient(45deg, #FF9800, #F57C00);
                box-shadow: 0 5px 15px rgba(255, 152, 0, 0.3);
            }
            .btn:hover {
                transform: translateY(-3px);
                box-shadow: 0 8px 25px rgba(0,0,0,0.2);
            }
            .delete-row {
                background: linear-gradient(45deg, #ff4444, #cc0000);
                color: white;
                border: none;
                padding: 10px 15px;
                border-radius: 8px;
                cursor: pointer;
                font-weight: 600;
                transition: all 0.3s ease;
            }
            .delete-row:hover {
                transform: scale(1.05);
                box-shadow: 0 3px 10px rgba(255, 68, 68, 0.3);
            }
            .suggestion-highlight {
                color: #2196F3;
                font-weight: 600;
            }
            .item-select {
                width: 100%;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>🧾 Generate Bill</h1>
                <p>Create new bills with automatic calculations</p>
            </div>
            <div class="content">
                <table class="bill-table" id="billTable">
                    <thead>
                        <tr>
                            <th width="5%">S.NO</th>
                            <th width="35%">ITEM NAME</th>
                            <th width="15%">QUANTITY</th>
                            <th width="15%">PRICE (₹)</th>
                            <th width="15%">TOTAL PRICE (₹)</th>
                            <th width="15%">ACTION</th>
                        </tr>
                    </thead>
                    <tbody id="billRows">
                        <tr>
                            <td>1</td>
                            <td>
                                <select class="item-select" onchange="onItemSelect(this)">
                                    <option value="">Select an item...</option>
                                </select>
                            </td>
                            <td><input type="number" class="quantity" min="1" value="1" onchange="calculateRow(this)" placeholder="Qty"></td>
                            <td><input type="number" class="price" step="0.01" readonly placeholder="Auto-filled"></td>
                            <td><input type="number" class="total-price" step="0.01" readonly placeholder="Auto-calculated"></td>
                            <td><button class="delete-row" onclick="deleteRow(this)">🗑️ Delete</button></td>
                        </tr>
                    </tbody>
                </table>
               
                <button class="btn btn-add-row" onclick="addRow()">
                    ➕ Add New Row
                </button>
               
                <div class="total-section">
                    💰 Total Amount: ₹<span id="totalAmount">0.00</span>
                </div>
               
                <div class="actions">
                    <button class="btn btn-print" onclick="generateBill()">
                        🖨️ Generate & Save Bill
                    </button>
                    <a href="/" class="btn btn-home">
                        🏠 Back to Home
                    </a>
                </div>
            </div>
        </div>
       
        <script>
            let items = [];
           
            // Load items when page loads
            document.addEventListener('DOMContentLoaded', function() {
                loadItems();
            });
           
            function loadItems() {
                fetch('/get_available_items')
                    .then(response => response.json())
                    .then(data => {
                        items = data.items;
                        populateItemDropdowns();
                    });
            }
           
            function populateItemDropdowns() {
                const selects = document.querySelectorAll('.item-select');
                selects.forEach(select => {
                    const currentValue = select.value;
                    select.innerHTML = '<option value="">Select an item...</option>';
                   
                    items.forEach(item => {
                        const option = document.createElement('option');
                        option.value = item.name;
                        option.textContent = `${item.name} - ₹${item.price} (Stock: ${item.quantity_available})`;
                        option.setAttribute('data-price', item.price);
                        option.setAttribute('data-stock', item.quantity_available);
                        select.appendChild(option);
                    });
                   
                    // Restore previous selection if any
                    if (currentValue) {
                        select.value = currentValue;
                    }
                });
            }
           
            function onItemSelect(select) {
                const selectedOption = select.options[select.selectedIndex];
                const price = selectedOption.getAttribute('data-price');
                const row = select.closest('tr');
               
                if (price) {
                    row.querySelector('.price').value = price;
                    calculateRow(select);
                } else {
                    row.querySelector('.price').value = '';
                    row.querySelector('.total-price').value = '';
                    updateTotal();
                }
            }
           
            function calculateRow(element) {
                const row = element.closest('tr');
                const quantity = parseFloat(row.querySelector('.quantity').value) || 0;
                const price = parseFloat(row.querySelector('.price').value) || 0;
                const total = quantity * price;
               
                row.querySelector('.total-price').value = total.toFixed(2);
                updateTotal();
            }
           
            function updateTotal() {
                let total = 0;
                document.querySelectorAll('.total-price').forEach(input => {
                    total += parseFloat(input.value) || 0;
                });
                document.getElementById('totalAmount').textContent = total.toFixed(2);
            }
           
            function addRow() {
                const tbody = document.getElementById('billRows');
                const rows = tbody.querySelectorAll('tr');
                const newRow = document.createElement('tr');
                newRow.innerHTML = `
                    <td>${rows.length + 1}</td>
                    <td>
                        <select class="item-select" onchange="onItemSelect(this)">
                            <option value="">Select an item...</option>
                        </select>
                    </td>
                    <td><input type="number" class="quantity" min="1" value="1" onchange="calculateRow(this)" placeholder="Qty"></td>
                    <td><input type="number" class="price" step="0.01" readonly placeholder="Auto-filled"></td>
                    <td><input type="number" class="total-price" step="0.01" readonly placeholder="Auto-calculated"></td>
                    <td><button class="delete-row" onclick="deleteRow(this)">🗑️ Delete</button></td>
                `;
                tbody.appendChild(newRow);
                populateItemDropdowns();
                updateRowNumbers();
            }
           
            function deleteRow(button) {
                const row = button.closest('tr');
                if (document.querySelectorAll('#billRows tr').length > 1) {
                    row.remove();
                    updateRowNumbers();
                    updateTotal();
                } else {
                    alert('⚠️ At least one row is required!');
                }
            }
           
            function updateRowNumbers() {
                document.querySelectorAll('#billRows tr').forEach((row, index) => {
                    row.cells[0].textContent = index + 1;
                });
            }
           
            function generateBill() {
                const billData = [];
                let isValid = true;
                let errorMessage = '';
               
                document.querySelectorAll('#billRows tr').forEach((row, index) => {
                    const itemSelect = row.querySelector('.item-select');
                    const itemName = itemSelect.value;
                    const quantity = parseFloat(row.querySelector('.quantity').value) || 0;
                    const price = parseFloat(row.querySelector('.price').value) || 0;
                    const total = parseFloat(row.querySelector('.total-price').value) || 0;
                   
                    if (!itemName) {
                        isValid = false;
                        errorMessage = `Please select an item for row ${index + 1}`;
                        row.style.backgroundColor = '#ffe6e6';
                        return;
                    } else {
                        row.style.backgroundColor = '';
                    }
                   
                    if (quantity <= 0) {
                        isValid = false;
                        errorMessage = `Please enter a valid quantity for ${itemName}`;
                        row.style.backgroundColor = '#ffe6e6';
                        return;
                    }
                   
                    // Check stock availability
                    const selectedOption = itemSelect.options[itemSelect.selectedIndex];
                    const stock = parseInt(selectedOption.getAttribute('data-stock'));
                   
                    if (quantity > stock) {
                        isValid = false;
                        errorMessage = `Insufficient stock! Only ${stock} ${itemName} available.`;
                        row.style.backgroundColor = '#ffe6e6';
                        return;
                    }
                   
                    billData.push({
                        name: itemName,
                        quantity: quantity,
                        price: price,
                        total: total
                    });
                });
               
                if (!isValid) {
                    alert('❌ ' + errorMessage);
                    return;
                }
               
                if (billData.length === 0) {
                    alert('❌ Please add at least one item to generate bill!');
                    return;
                }
               
                const totalAmount = parseFloat(document.getElementById('totalAmount').textContent);
               
                fetch('/save_bill', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        items: billData,
                        total_amount: totalAmount
                    })
                })
                .then(response => response.json())
                .then(data => {
                    if (data.success) {
                        alert('✅ Bill generated successfully!\\nBill Number: ' + data.bill_number);
                        // Clear the form
                        document.getElementById('billRows').innerHTML = `
                            <tr>
                                <td>1</td>
                                <td>
                                    <select class="item-select" onchange="onItemSelect(this)">
                                        <option value="">Select an item...</option>
                                    </select>
                                </td>
                                <td><input type="number" class="quantity" min="1" value="1" onchange="calculateRow(this)" placeholder="Qty"></td>
                                <td><input type="number" class="price" step="0.01" readonly placeholder="Auto-filled"></td>
                                <td><input type="number" class="total-price" step="0.01" readonly placeholder="Auto-calculated"></td>
                                <td><button class="delete-row" onclick="deleteRow(this)">🗑️ Delete</button></td>
                            </tr>
                        `;
                        populateItemDropdowns();
                        updateTotal();
                    } else {
                        alert('❌ Error generating bill: ' + data.error);
                    }
                })
                .catch(error => {
                    alert('❌ Network error: ' + error);
                });
            }
        </script>
    </body>
    </html>
    '''

# ==================== BILL HISTORY PAGE ====================
@app.route('/history')
def history():
    conn = get_db_connection()
    bills = conn.execute('SELECT * FROM bills ORDER BY created_at DESC').fetchall()
    conn.close()
   
    bills_html = ''
    for bill in bills:
        try:
            items_data = json.loads(bill['items_data'])
            items_html = ''.join([f'<li>📦 {item["name"]} - {item["quantity"]} x ₹{item["price"]} = ₹{item["total"]}</li>'
                                for item in items_data])
        except:
            items_html = '<li>❌ Error loading items</li>'
       
        bills_html += f'''
        <div class="bill-card">
            <div class="bill-header">
                <div class="bill-info">
                    <h3>🧾 {bill['bill_number']}</h3>
                    <span class="bill-date">📅 {bill['created_at']}</span>
                </div>
                <div class="bill-amount">
                    ₹{bill['total_amount']}
                </div>
            </div>
            <div class="bill-details">
                <ul>{items_html}</ul>
            </div>
            <div class="bill-actions">
                <button class="btn btn-view" onclick="viewBill({bill['id']})">
                    👁️ View Details
                </button>
            </div>
        </div>
        '''
   
    return f'''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Bill History - Store Billing</title>
        <style>
            * {{
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }}
            body {{
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%);
                min-height: 100vh;
                padding: 20px;
            }}
            .container {{
                max-width: 1000px;
                margin: 0 auto;
            }}
            .header {{
                background: linear-gradient(45deg, #FF9800, #F57C00);
                color: white;
                padding: 40px;
                border-radius: 20px 20px 0 0;
                text-align: center;
                margin-bottom: 0;
                box-shadow: 0 10px 30px rgba(255, 152, 0, 0.2);
            }}
            .header h1 {{
                font-size: 2.8em;
                margin-bottom: 10px;
                font-weight: 700;
            }}
            .header p {{
                font-size: 1.2em;
                opacity: 0.9;
            }}
            .bills-container {{
                background: white;
                padding: 40px;
                border-radius: 0 0 20px 20px;
                box-shadow: 0 20px 40px rgba(0,0,0,0.1);
            }}
            .bill-card {{
                border: 2px solid #e3f2fd;
                border-radius: 15px;
                padding: 25px;
                margin-bottom: 25px;
                background: #f8f9fa;
                transition: all 0.3s ease;
            }}
            .bill-card:hover {{
                border-color: #FF9800;
                transform: translateY(-5px);
                box-shadow: 0 10px 25px rgba(0,0,0,0.1);
            }}
            .bill-header {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                margin-bottom: 20px;
                padding-bottom: 15px;
                border-bottom: 2px solid #e0e0e0;
            }}
            .bill-info h3 {{
                color: #2c3e50;
                margin-bottom: 5px;
                font-size: 1.4em;
            }}
            .bill-date {{
                color: #7f8c8d;
                font-size: 0.9em;
            }}
            .bill-amount {{
                font-size: 2em;
                font-weight: 700;
                color: #27ae60;
                background: linear-gradient(45deg, #27ae60, #2ecc71);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
            }}
            .bill-details ul {{
                list-style: none;
                margin-bottom: 20px;
            }}
            .bill-details li {{
                padding: 8px 0;
                border-bottom: 1px solid #eee;
                color: #555;
            }}
            .bill-actions {{
                text-align: right;
            }}
            .btn {{
                padding: 12px 25px;
                border: none;
                border-radius: 8px;
                cursor: pointer;
                text-decoration: none;
                color: white;
                font-weight: 600;
                transition: all 0.3s ease;
            }}
            .btn-view {{
                background: linear-gradient(45deg, #2196F3, #1976D2);
                box-shadow: 0 3px 10px rgba(33, 150, 243, 0.3);
            }}
            .btn-view:hover {{
                transform: translateY(-2px);
                box-shadow: 0 5px 15px rgba(33, 150, 243, 0.4);
            }}
            .btn-home {{
                background: linear-gradient(45deg, #6c757d, #5a6268);
                padding: 15px 30px;
                display: inline-block;
                margin-bottom: 30px;
                border-radius: 10px;
                box-shadow: 0 5px 15px rgba(108, 117, 125, 0.3);
            }}
            .btn-home:hover {{
                transform: translateY(-2px);
                box-shadow: 0 8px 20px rgba(108, 117, 125, 0.4);
            }}
            .empty-state {{
                text-align: center;
                padding: 80px 20px;
                color: #7f8c8d;
            }}
            .empty-state .icon {{
                font-size: 5em;
                margin-bottom: 20px;
                opacity: 0.5;
            }}
            .empty-state h3 {{
                font-size: 1.8em;
                margin-bottom: 10px;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <a href="/" class="btn btn-home">🏠 Back to Home</a>
            <div class="header">
                <h1>📊 Bill History</h1>
                <p>Complete history of all generated bills</p>
            </div>
            <div class="bills-container">
                {bills_html if bills_html else '''
                <div class="empty-state">
                    <div class="icon">📊</div>
                    <h3>No Bills Generated Yet</h3>
                    <p>Generate your first bill to see it here</p>
                </div>
                '''}
            </div>
        </div>

        <script>
            function viewBill(billId) {{
                alert('Bill ID: ' + billId + '\\nThis would show detailed bill view in a real application.');
                // In a real app, you might open a modal or new page with bill details
            }}
        </script>
    </body>
    </html>
    '''

# ==================== API ROUTES ====================

@app.route('/get_stats')
def get_stats():
    conn = get_db_connection()
    items_count = conn.execute('SELECT COUNT(*) FROM items').fetchone()[0]
    bills_count = conn.execute('SELECT COUNT(*) FROM bills').fetchone()[0]
    conn.close()
   
    return jsonify({
        'items_count': items_count,
        'bills_count': bills_count
    })

@app.route('/get_available_items')
def get_available_items():
    conn = get_db_connection()
    items = conn.execute('SELECT * FROM items WHERE quantity_available > 0 ORDER BY name').fetchall()
    conn.close()
   
    return jsonify({
        'items': [dict(item) for item in items]
    })

@app.route('/save_item', methods=['POST'])
def save_item():
    name = request.form['name']
    price = float(request.form['price'])
    quantity = int(request.form['quantity'])
   
    conn = get_db_connection()
    try:
        conn.execute('INSERT INTO items (name, price, quantity_available) VALUES (?, ?, ?)',
                    (name, price, quantity))
        conn.commit()
    except sqlite3.IntegrityError:
        return '''
        <script>
            alert("❌ Item with this name already exists!");
            window.history.back();
        </script>
        '''
    finally:
        conn.close()
   
    return redirect('/add_items')

@app.route('/update_items', methods=['POST'])
def update_items():
    data = request.get_json()
    items = data['items']
   
    conn = get_db_connection()
    try:
        for item in items:
            conn.execute('UPDATE items SET name = ?, price = ?, quantity_available = ? WHERE id = ?',
                        (item['name'], item['price'], item['quantity_available'], item['id']))
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})
    finally:
        conn.close()

@app.route('/delete_item/<int:item_id>', methods=['DELETE'])
def delete_item(item_id):
    conn = get_db_connection()
    try:
        conn.execute('DELETE FROM items WHERE id = ?', (item_id,))
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})
    finally:
        conn.close()

@app.route('/save_bill', methods=['POST'])
def save_bill():
    data = request.get_json()
    items = data['items']
    total_amount = data['total_amount']
   
    conn = get_db_connection()
    try:
        # Update quantities
        for item in items:
            conn.execute('UPDATE items SET quantity_available = quantity_available - ? WHERE name = ?',
                        (item['quantity'], item['name']))
       
        bill_number = generate_bill_number()
        items_data = json.dumps(items)
       
        conn.execute('INSERT INTO bills (bill_number, total_amount, items_data) VALUES (?, ?, ?)',
                    (bill_number, total_amount, items_data))
       
        conn.commit()
       
        return jsonify({'success': True, 'bill_number': bill_number})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})
    finally:
        conn.close()

# ==================== MAIN EXECUTION ====================
if __name__ == '__main__':
    print("🚀 Starting Store Billing System...")
    print("=" * 50)
    print("📱 Access URL: http://localhost:5000")
    print("💾 Database: billing_system.db")
    print("🛠️  Features: Inventory Management, Bill Generation, History")
    print("=" * 50)
    print("⏳ Starting server... Please wait!")
   
    # Start browser automatically
    threading.Thread(target=open_browser, daemon=True).start()
   
    try:
        app.run(host='0.0.0.0', port=5000, debug=False)
    except Exception as e:
        print(f"❌ Error starting server: {e}")
        print("\n💡 Troubleshooting Tips:")
        print("1. Close other applications using port 5000")
        print("2. Run Command Prompt as Administrator")
        print("3. Check if Python and Flask are properly installed")
        print("4. Try alternative port: Change 'port=5000' to 'port=8000'")
        input("\nPress Enter to exit...")
