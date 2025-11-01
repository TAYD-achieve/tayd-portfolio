# app.py
from flask import Flask, render_template_string, request, redirect, url_for, session, jsonify, send_file
from flask_socketio import SocketIO, emit, join_room, leave_room
import sqlite3
import hashlib
import os
import uuid
from datetime import datetime, timedelta
import threading
import time
import base64
import random
import string
import io

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here-change-in-production'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

socketio = SocketIO(app, cors_allowed_origins="*")

# Database initialization
def init_db():
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    
    # Drop existing tables to recreate with correct schema
    c.execute('DROP TABLE IF EXISTS scheduled_messages')
    c.execute('DROP TABLE IF EXISTS group_members')
    c.execute('DROP TABLE IF EXISTS messages')
    c.execute('DROP TABLE IF EXISTS groups')
    c.execute('DROP TABLE IF EXISTS users')
    
    # Users table
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  username TEXT UNIQUE NOT NULL,
                  password TEXT NOT NULL,
                  user_code TEXT UNIQUE NOT NULL,
                  profile_pic BLOB,
                  profile_pic_type TEXT,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Messages table
    c.execute('''CREATE TABLE IF NOT EXISTS messages
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  sender_id INTEGER NOT NULL,
                  receiver_id INTEGER,
                  group_id INTEGER,
                  message TEXT,
                  file_name TEXT,
                  file_data BLOB,
                  file_size INTEGER,
                  file_type TEXT,
                  message_type TEXT DEFAULT 'text',
                  is_edited BOOLEAN DEFAULT 0,
                  edited_at TIMESTAMP,
                  is_deleted BOOLEAN DEFAULT 0,
                  timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (sender_id) REFERENCES users (id),
                  FOREIGN KEY (receiver_id) REFERENCES users (id))''')
    
    # Groups table
    c.execute('''CREATE TABLE IF NOT EXISTS groups
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT NOT NULL,
                  group_code TEXT UNIQUE NOT NULL,
                  group_pic BLOB,
                  group_pic_type TEXT,
                  created_by INTEGER NOT NULL,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (created_by) REFERENCES users (id))''')
    
    # Group members table
    c.execute('''CREATE TABLE IF NOT EXISTS group_members
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  group_id INTEGER NOT NULL,
                  user_id INTEGER NOT NULL,
                  joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (group_id) REFERENCES groups (id),
                  FOREIGN KEY (user_id) REFERENCES users (id))''')
    
    # Scheduled messages table
    c.execute('''CREATE TABLE IF NOT EXISTS scheduled_messages
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  sender_id INTEGER NOT NULL,
                  receiver_id INTEGER,
                  group_id INTEGER,
                  message TEXT,
                  file_name TEXT,
                  file_data BLOB,
                  file_size INTEGER,
                  file_type TEXT,
                  message_type TEXT DEFAULT 'text',
                  scheduled_time TIMESTAMP NOT NULL,
                  is_sent BOOLEAN DEFAULT 0,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (sender_id) REFERENCES users (id))''')
    
    conn.commit()
    conn.close()
    print("Database initialized with correct schema")

def generate_user_code():
    """Generate a unique 6-digit user code"""
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    
    while True:
        code = ''.join(random.choices(string.digits, k=6))
        c.execute('SELECT id FROM users WHERE user_code = ?', (code,))
        if not c.fetchone():
            conn.close()
            return code
    conn.close()

def generate_group_code():
    """Generate a unique 6-digit group code"""
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    
    while True:
        code = ''.join(random.choices(string.digits, k=6))
        c.execute('SELECT id FROM groups WHERE group_code = ?', (code,))
        if not c.fetchone():
            conn.close()
            return code
    conn.close()

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def allowed_file(filename, file_type='any'):
    ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif', 'doc', 'docx', 'zip', 'rar'}
    IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
    
    if '.' not in filename:
        return False
    
    ext = filename.rsplit('.', 1)[1].lower()
    
    if file_type == 'image':
        return ext in IMAGE_EXTENSIONS
    elif file_type == 'any':
        return ext in ALLOWED_EXTENSIONS
    
    return False

def get_file_size(file_data):
    return len(file_data) if file_data else 0

def get_image_data_url(image_data, image_type):
    """Convert image BLOB data to base64 data URL"""
    if image_data:
        try:
            base64_data = base64.b64encode(image_data).decode('utf-8')
            return f"data:{image_type};base64,{base64_data}"
        except:
            return None
    return None

def check_scheduled_messages():
    """Check and send scheduled messages"""
    while True:
        try:
            conn = sqlite3.connect('chat_app.db', check_same_thread=False)
            c = conn.cursor()
            
            current_time = datetime.now()
            c.execute('''SELECT * FROM scheduled_messages 
                         WHERE scheduled_time <= ? AND is_sent = 0''', 
                     (current_time,))
            
            scheduled_messages = c.fetchall()
            
            for msg in scheduled_messages:
                msg_id, sender_id, receiver_id, group_id, message, file_name, file_data, file_size, file_type, message_type, scheduled_time, is_sent, created_at = msg
                
                # Insert into messages table
                if group_id:
                    c.execute('''INSERT INTO messages (sender_id, group_id, message, file_name, file_data, file_size, file_type, message_type) 
                                 VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                              (sender_id, group_id, message, file_name, file_data, file_size, file_type, message_type))
                else:
                    c.execute('''INSERT INTO messages (sender_id, receiver_id, message, file_name, file_data, file_size, file_type, message_type) 
                                 VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                              (sender_id, receiver_id, message, file_name, file_data, file_size, file_type, message_type))
                
                # Mark as sent
                c.execute('UPDATE scheduled_messages SET is_sent = 1 WHERE id = ?', (msg_id,))
                
                conn.commit()
                
                # Get the inserted message
                c.execute('SELECT m.*, u.username as sender_name FROM messages m JOIN users u ON m.sender_id = u.id WHERE m.id = ?', (c.lastrowid,))
                row = c.fetchone()
                
                message_data = {
                    'id': row[0],
                    'sender_id': row[1],
                    'receiver_id': row[2],
                    'group_id': row[3],
                    'message': row[4],
                    'file_name': row[5],
                    'file_data': row[6],
                    'file_size': row[7],
                    'file_type': row[8],
                    'message_type': row[9],
                    'timestamp': row[13],
                    'sender_name': row[14]
                }
                
                # Send via socket
                if group_id:
                    # Send to all group members who are online
                    c.execute('SELECT user_id FROM group_members WHERE group_id = ?', (group_id,))
                    members = c.fetchall()
                    
                    for member in members:
                        member_id = member[0]
                        if member_id in connected_users:
                            socketio.emit('message', message_data, room=connected_users[member_id]['sid'])
                else:
                    # Send to receiver if online
                    if receiver_id in connected_users:
                        socketio.emit('message', message_data, room=connected_users[receiver_id]['sid'])
            
            conn.close()
        except Exception as e:
            print(f"Error processing scheduled messages: {e}")
        
        time.sleep(30)  # Check every 30 seconds

# Start scheduled messages checker
scheduled_checker_thread = threading.Thread(target=check_scheduled_messages, daemon=True)
scheduled_checker_thread.start()

# Embedded HTML Templates
LOGIN_TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Chat App - Login</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { 
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; 
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            height: 100vh; 
            display: flex; 
            align-items: center; 
            justify-content: center;
            flex-direction: column;
        }
        .container { 
            background: white; 
            padding: 2rem; 
            border-radius: 10px; 
            box-shadow: 0 10px 25px rgba(0,0,0,0.2);
            width: 100%;
            max-width: 400px;
        }
        h1 { 
            text-align: center; 
            margin-bottom: 1.5rem; 
            color: #333;
        }
        .form-group { 
            margin-bottom: 1rem; 
        }
        label { 
            display: block; 
            margin-bottom: 0.5rem; 
            color: #555;
        }
        input { 
            width: 100%; 
            padding: 0.75rem; 
            border: 1px solid #ddd; 
            border-radius: 5px; 
            font-size: 1rem;
        }
        button { 
            width: 100%; 
            padding: 0.75rem; 
            background: #667eea; 
            color: white; 
            border: none; 
            border-radius: 5px; 
            font-size: 1rem; 
            cursor: pointer;
            transition: background 0.3s;
        }
        button:hover { 
            background: #5a6fd8; 
        }
        .switch-form { 
            text-align: center; 
            margin-top: 1rem;
        }
        .error { 
            color: #e74c3c; 
            text-align: center; 
            margin-bottom: 1rem;
        }
        .success { 
            color: #27ae60; 
            text-align: center; 
            margin-bottom: 1rem;
        }
        .user-code-display {
            background: #f8f9fa;
            border: 2px dashed #667eea;
            padding: 1rem;
            border-radius: 5px;
            text-align: center;
            margin-bottom: 1rem;
        }
        .user-code {
            font-family: monospace;
            font-size: 1.5rem;
            font-weight: bold;
            color: #667eea;
        }
        .code-info {
            font-size: 0.9rem;
            color: #666;
            margin-top: 0.5rem;
        }
        .footer {
            margin-top: 2rem;
            text-align: center;
            color: white;
            font-size: 0.9rem;
            opacity: 0.8;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>{% if is_signup %}Create Account{% else %}Login{% endif %}</h1>
        
        {% with messages = get_flashed_messages(with_categories=true) %}
            {% if messages %}
                {% for category, message in messages %}
                    <div class="{{ category }}">{{ message }}</div>
                {% endfor %}
            {% endif %}
        {% endwith %}
        
        {% if is_signup and user_code %}
        <div class="user-code-display">
            <div>Your Unique Code:</div>
            <div class="user-code">{{ user_code }}</div>
            <div class="code-info">Share this code with others to connect</div>
        </div>
        {% endif %}
        
        <form method="POST" enctype="multipart/form-data">
            <div class="form-group">
                <label for="username">Username:</label>
                <input type="text" id="username" name="username" required>
            </div>
            <div class="form-group">
                <label for="password">Password:</label>
                <input type="password" id="password" name="password" required>
            </div>
            {% if is_signup %}
            <div class="form-group">
                <label for="confirm_password">Confirm Password:</label>
                <input type="password" id="confirm_password" name="confirm_password" required>
            </div>
            <div class="form-group">
                <label for="profile_pic">Profile Picture (Optional):</label>
                <input type="file" id="profile_pic" name="profile_pic" accept="image/*">
            </div>
            {% endif %}
            <button type="submit">{% if is_signup %}Sign Up{% else %}Login{% endif %}</button>
        </form>
        
        <div class="switch-form">
            {% if is_signup %}
                <p>Already have an account? <a href="{{ url_for('login') }}">Login here</a></p>
            {% else %}
                <p>Don't have an account? <a href="{{ url_for('signup') }}">Sign up here</a></p>
            {% endif %}
        </div>
    </div>
    <div class="footer">
        Powered By THANEESH
    </div>
</body>
</html>
'''

CHAT_TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Chat App</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { 
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; 
            background: #f0f2f5;
            height: 100vh;
            display: flex;
            flex-direction: column;
        }
        .container { 
            display: flex; 
            flex: 1;
            height: calc(100vh - 40px);
        }
        .sidebar { 
            width: 300px; 
            background: white; 
            border-right: 1px solid #e0e0e0;
            display: flex;
            flex-direction: column;
        }
        .header { 
            padding: 1rem; 
            background: #667eea; 
            color: white;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .tabs { 
            display: flex; 
            background: #f8f9fa; 
            border-bottom: 1px solid #e0e0e0;
        }
        .tab { 
            flex: 1; 
            padding: 1rem; 
            text-align: center; 
            cursor: pointer; 
            border-bottom: 3px solid transparent;
            transition: all 0.3s;
        }
        .tab.active { 
            background: white; 
            border-bottom-color: #667eea; 
            font-weight: bold;
        }
        .tab-content { 
            display: none; 
            flex: 1; 
            overflow-y: auto;
        }
        .tab-content.active { 
            display: flex; 
            flex-direction: column;
        }
        .search-container { 
            padding: 1rem; 
            border-bottom: 1px solid #e0e0e0;
        }
        #search-input { 
            width: 100%; 
            padding: 0.5rem; 
            border: 1px solid #ddd; 
            border-radius: 20px;
        }
        .users-list, .groups-list { 
            flex: 1; 
            overflow-y: auto;
        }
        .user-item, .group-item { 
            padding: 1rem; 
            border-bottom: 1px solid #e0e0e0; 
            cursor: pointer;
            transition: background 0.3s;
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }
        .user-item:hover, .group-item:hover { 
            background: #f5f5f5; 
        }
        .user-item.active, .group-item.active { 
            background: #e3f2fd; 
        }
        .avatar {
            width: 40px;
            height: 40px;
            border-radius: 50%;
            object-fit: cover;
            border: 2px solid #e0e0e0;
        }
        .default-avatar {
            width: 40px;
            height: 40px;
            border-radius: 50%;
            background: #667eea;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: bold;
            font-size: 1.2rem;
        }
        .user-info, .group-info {
            flex: 1;
        }
        .user-name, .group-name {
            font-weight: bold;
            margin-bottom: 0.25rem;
        }
        .user-code, .group-code {
            font-size: 0.8rem;
            color: #666;
        }
        .status-indicator {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #95a5a6;
        }
        .status-indicator.online {
            background: #27ae60;
        }
        .chat-area { 
            flex: 1; 
            display: flex; 
            flex-direction: column;
        }
        .chat-header { 
            padding: 1rem; 
            background: white; 
            border-bottom: 1px solid #e0e0e0;
            display: flex;
            justify-content: space-between;
            align-items: center;
            cursor: pointer;
        }
        .chat-header-info {
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }
        .header-avatar {
            width: 40px;
            height: 40px;
            border-radius: 50%;
            object-fit: cover;
        }
        .header-default-avatar {
            width: 40px;
            height: 40px;
            border-radius: 50%;
            background: #667eea;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: bold;
        }
        .messages-container { 
            flex: 1; 
            padding: 1rem; 
            overflow-y: auto; 
            background: #fafafa;
        }
        .message { 
            margin-bottom: 1rem; 
            padding: 0.75rem; 
            border-radius: 10px; 
            max-width: 70%;
            animation: fadeIn 0.3s ease-in;
            position: relative;
        }
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(10px); }
            to { opacity: 1; transform: translateY(0); }
        }
        .message.sent { 
            background: #667eea; 
            color: white; 
            margin-left: auto;
        }
        .message.received { 
            background: white; 
            border: 1px solid #e0e0e0;
        }
        .message.deleted {
            opacity: 0.6;
            font-style: italic;
        }
        .message-actions {
            position: absolute;
            top: -10px;
            right: 10px;
            background: white;
            border: 1px solid #e0e0e0;
            border-radius: 5px;
            padding: 0.25rem;
            display: none;
            gap: 0.25rem;
            box-shadow: 0 2px 5px rgba(0,0,0,0.1);
        }
        .message:hover .message-actions {
            display: flex;
        }
        .message-action-btn {
            background: none;
            border: none;
            cursor: pointer;
            padding: 0.25rem;
            border-radius: 3px;
            font-size: 0.8rem;
        }
        .message-action-btn:hover {
            background: #f0f0f0;
        }
        .message-input-container { 
            padding: 1rem; 
            background: white; 
            border-top: 1px solid #e0e0e0;
            display: flex;
            align-items: flex-end;
        }
        #message-input { 
            flex: 1; 
            padding: 1rem; 
            border: 1px solid #ddd; 
            border-radius: 20px;
            margin-right: 0.5rem;
            resize: none;
            height: auto;
            min-height: 60px;
            max-height: 200px;
            font-family: inherit;
            font-size: 1rem;
        }
        #send-button { 
            padding: 0.75rem 1.5rem; 
            background: #27ae60; 
            color: white; 
            border: none; 
            border-radius: 20px; 
            cursor: pointer;
            transition: all 0.3s ease;
            font-weight: bold;
            position: relative;
            overflow: hidden;
        }
        #send-button:hover:not(:disabled) { 
            background: #219653; 
            transform: translateY(-1px);
        }
        #send-button:disabled { 
            background: #95a5a6 !important; 
            cursor: not-allowed;
            transform: none;
        }
        #send-button:active { 
            background: #1e8449 !important; 
            transform: translateY(0);
        }
        #send-button.sending::after {
            content: '';
            position: absolute;
            top: 0;
            left: -100%;
            width: 100%;
            height: 100%;
            background: linear-gradient(90deg, transparent, rgba(255,255,255,0.3), transparent);
            animation: sending 1.5s infinite;
        }
        @keyframes sending {
            0% { left: -100%; }
            100% { left: 100%; }
        }
        .logout-btn, .account-btn {
            background: rgba(255,255,255,0.2);
            border: 1px solid rgba(255,255,255,0.3);
            color: white;
            padding: 0.5rem 1rem;
            border-radius: 5px;
            cursor: pointer;
            margin-left: 0.5rem;
        }
        .timestamp {
            font-size: 0.8rem;
            opacity: 0.7;
            margin-top: 0.25rem;
        }
        .edited-badge {
            font-size: 0.7rem;
            opacity: 0.7;
            margin-left: 0.5rem;
            font-style: italic;
        }
        .notification {
            background: #e74c3c;
            color: white;
            border-radius: 50%;
            width: 20px;
            height: 20px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-size: 0.8rem;
            margin-left: 10px;
        }
        .file-message {
            background: rgba(255,255,255,0.1);
            border-radius: 8px;
            padding: 0.75rem;
            margin-top: 0.5rem;
            border: 1px solid rgba(255,255,255,0.2);
        }
        .file-info {
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }
        .file-icon {
            font-size: 1.5rem;
        }
        .file-details {
            flex: 1;
        }
        .file-name {
            font-weight: bold;
            word-break: break-word;
        }
        .file-size {
            font-size: 0.8rem;
            opacity: 0.8;
        }
        .download-btn {
            background: rgba(255,255,255,0.2);
            border: none;
            color: white;
            padding: 0.25rem 0.5rem;
            border-radius: 4px;
            cursor: pointer;
            text-decoration: none;
            font-size: 0.8rem;
        }
        .file-upload-container {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            margin-bottom: 0.5rem;
        }
        .file-input {
            display: none;
        }
        .file-label {
            background: #3498db;
            color: white;
            padding: 0.5rem 1rem;
            border-radius: 20px;
            cursor: pointer;
            font-size: 0.9rem;
            transition: background 0.3s;
        }
        .file-label:hover {
            background: #2980b9;
        }
        .selected-file {
            background: #ecf0f1;
            padding: 0.5rem;
            border-radius: 5px;
            font-size: 0.8rem;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }
        .remove-file {
            background: #e74c3c;
            color: white;
            border: none;
            border-radius: 50%;
            width: 20px;
            height: 20px;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .message-status {
            font-size: 0.7rem;
            opacity: 0.7;
            margin-top: 0.25rem;
            text-align: right;
        }
        .typing-indicator {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            color: #666;
            font-style: italic;
            padding: 0.5rem 1rem;
        }
        .typing-dots {
            display: flex;
            gap: 2px;
        }
        .typing-dot {
            width: 4px;
            height: 4px;
            background: #666;
            border-radius: 50%;
            animation: typingAnimation 1.4s infinite ease-in-out;
        }
        .typing-dot:nth-child(1) { animation-delay: -0.32s; }
        .typing-dot:nth-child(2) { animation-delay: -0.16s; }
        @keyframes typingAnimation {
            0%, 80%, 100% { transform: scale(0); }
            40% { transform: scale(1); }
        }
        .modal {
            display: none;
            position: fixed;
            z-index: 1000;
            left: 0;
            top: 0;
            width: 100%;
            height: 100%;
            background-color: rgba(0,0,0,0.5);
        }
        .modal-content {
            background-color: white;
            margin: 5% auto;
            padding: 2rem;
            border-radius: 10px;
            width: 90%;
            max-width: 500px;
            max-height: 80vh;
            overflow-y: auto;
        }
        .modal-header {
            display: flex;
            justify-content: between;
            align-items: center;
            margin-bottom: 1rem;
        }
        .close {
            color: #aaa;
            float: right;
            font-size: 28px;
            font-weight: bold;
            cursor: pointer;
        }
        .close:hover {
            color: black;
        }
        .form-group {
            margin-bottom: 1rem;
        }
        .form-group label {
            display: block;
            margin-bottom: 0.5rem;
            font-weight: bold;
        }
        .code-input {
            font-family: monospace;
            font-size: 1.2rem;
            letter-spacing: 0.5rem;
            text-align: center;
        }
        .group-creation {
            padding: 1rem;
        }
        .group-member {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            padding: 0.5rem;
            background: #f8f9fa;
            border-radius: 5px;
            margin-bottom: 0.5rem;
        }
        .account-info {
            padding: 1rem;
        }
        .account-avatar {
            width: 100px;
            height: 100px;
            border-radius: 50%;
            object-fit: cover;
            margin: 0 auto 1rem;
            display: block;
            border: 3px solid #667eea;
        }
        .account-default-avatar {
            width: 100px;
            height: 100px;
            border-radius: 50%;
            background: #667eea;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-size: 2rem;
            font-weight: bold;
            margin: 0 auto 1rem;
            border: 3px solid #667eea;
        }
        .user-code-large {
            font-family: monospace;
            font-size: 1.5rem;
            text-align: center;
            background: #f8f9fa;
            padding: 1rem;
            border-radius: 5px;
            margin: 1rem 0;
        }
        .member-list {
            max-height: 300px;
            overflow-y: auto;
            margin-top: 1rem;
        }
        .member-item {
            display: flex;
            align-items: center;
            gap: 0.75rem;
            padding: 0.75rem;
            border-bottom: 1px solid #f0f0f0;
        }
        .member-avatar {
            width: 40px;
            height: 40px;
            border-radius: 50%;
            object-fit: cover;
        }
        .member-default-avatar {
            width: 40px;
            height: 40px;
            border-radius: 50%;
            background: #667eea;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: bold;
        }
        .member-info {
            flex: 1;
        }
        .member-name {
            font-weight: bold;
        }
        .member-code {
            font-size: 0.8rem;
            color: #666;
        }
        .schedule-options {
            display: flex;
            gap: 0.5rem;
            margin-top: 0.5rem;
        }
        .schedule-btn {
            background: #f39c12;
            color: white;
            border: none;
            padding: 0.5rem 1rem;
            border-radius: 20px;
            cursor: pointer;
            font-size: 0.9rem;
        }
        .schedule-btn:hover {
            background: #e67e22;
        }
        .schedule-modal {
            max-width: 400px;
        }
        .datetime-input {
            width: 100%;
            padding: 0.75rem;
            border: 1px solid #ddd;
            border-radius: 5px;
            font-size: 1rem;
        }
        .footer {
            background: #667eea;
            color: white;
            text-align: center;
            padding: 0.5rem;
            font-size: 0.9rem;
        }
        .edit-input {
            width: 100%;
            padding: 0.5rem;
            border: 1px solid #ddd;
            border-radius: 5px;
            font-size: 1rem;
            background: rgba(255,255,255,0.9);
            color: #333;
        }
    </style>
</head>
<body>
    <!-- Account Modal -->
    <div id="accountModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">
                <h2>Account Settings</h2>
                <span class="close" onclick="closeModal('accountModal')">&times;</span>
            </div>
            <div class="account-info">
                {% if profile_pic_url %}
                <img id="accountAvatar" class="account-avatar" src="{{ profile_pic_url }}" alt="Profile Picture">
                {% else %}
                <div class="account-default-avatar" id="accountDefaultAvatar">
                    {{ session.username[0].upper() if session.username else 'U' }}
                </div>
                {% endif %}
                <div style="text-align: center; margin-bottom: 1rem;">
                    <strong>{{ session.username }}</strong>
                </div>
                <div class="user-code-large" id="accountUserCode">{{ user_code }}</div>
                <div class="form-group">
                    <label for="newProfilePic">Change Profile Picture:</label>
                    <input type="file" id="newProfilePic" name="newProfilePic" accept="image/*">
                    <button onclick="updateProfilePicture()" style="margin-top: 0.5rem;">Update Picture</button>
                </div>
            </div>
        </div>
    </div>

    <!-- Add User Modal -->
    <div id="addUserModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">
                <h2>Add User by Code</h2>
                <span class="close" onclick="closeModal('addUserModal')">&times;</span>
            </div>
            <div class="form-group">
                <label for="userCodeInput">Enter 6-digit User Code:</label>
                <input type="text" id="userCodeInput" class="code-input" maxlength="6" placeholder="000000">
                <button onclick="addUserByCode()" style="margin-top: 1rem; width: 100%;">Add User</button>
            </div>
        </div>
    </div>

    <!-- Create Group Modal -->
    <div id="createGroupModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">
                <h2>Create New Group</h2>
                <span class="close" onclick="closeModal('createGroupModal')">&times;</span>
            </div>
            <div class="group-creation">
                <div class="form-group">
                    <label for="groupName">Group Name:</label>
                    <input type="text" id="groupName" placeholder="Enter group name">
                </div>
                <div class="form-group">
                    <label for="groupPic">Group Picture (Optional):</label>
                    <input type="file" id="groupPic" accept="image/*">
                </div>
                <div class="form-group">
                    <label>Group Code: <span id="groupCodeDisplay" style="font-family: monospace; color: #667eea;"></span></label>
                    <div style="font-size: 0.8rem; color: #666;">Share this code to add members</div>
                </div>
                <button onclick="createGroup()" style="width: 100%;">Create Group</button>
            </div>
        </div>
    </div>

    <!-- Join Group Modal -->
    <div id="joinGroupModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">
                <h2>Join Group</h2>
                <span class="close" onclick="closeModal('joinGroupModal')">&times;</span>
            </div>
            <div class="form-group">
                <label for="groupCodeInput">Enter 6-digit Group Code:</label>
                <input type="text" id="groupCodeInput" class="code-input" maxlength="6" placeholder="000000">
                <button onclick="joinGroup()" style="margin-top: 1rem; width: 100%;">Join Group</button>
            </div>
        </div>
    </div>

    <!-- Schedule Message Modal -->
    <div id="scheduleModal" class="modal">
        <div class="modal-content schedule-modal">
            <div class="modal-header">
                <h2>Schedule Message</h2>
                <span class="close" onclick="closeModal('scheduleModal')">&times;</span>
            </div>
            <div class="form-group">
                <label for="scheduleDateTime">Schedule Date & Time:</label>
                <input type="datetime-local" id="scheduleDateTime" class="datetime-input" min="{{ min_datetime }}">
            </div>
            <button onclick="scheduleMessage()" style="width: 100%; background: #f39c12;">Schedule Message</button>
        </div>
    </div>

    <!-- Chat Info Modal -->
    <div id="chatInfoModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">
                <h2 id="chatInfoTitle">Chat Information</h2>
                <span class="close" onclick="closeModal('chatInfoModal')">&times;</span>
            </div>
            <div id="chatInfoContent">
                <!-- Content will be populated by JavaScript -->
            </div>
        </div>
    </div>

    <div class="container">
        <!-- Sidebar -->
        <div class="sidebar">
            <div class="header">
                <h2>Chat App</h2>
                <div>
                    <button class="account-btn" onclick="openModal('accountModal')">Account</button>
                    <button class="logout-btn" onclick="logout()">Logout</button>
                </div>
            </div>
            
            <!-- Tabs -->
            <div class="tabs">
                <div class="tab active" onclick="switchTab('users')">Users</div>
                <div class="tab" onclick="switchTab('groups')">Groups</div>
            </div>
            
            <!-- Users Tab -->
            <div class="tab-content active" id="users-tab">
                <div class="search-container">
                    <input type="text" id="search-input" placeholder="Search users..." onkeyup="searchUsers()">
                    <button onclick="openModal('addUserModal')" style="width: 100%; margin-top: 0.5rem; background: #3498db;">Add User by Code</button>
                </div>
                <div class="users-list" id="users-list">
                    <!-- Users will be populated by JavaScript -->
                </div>
            </div>
            
            <!-- Groups Tab -->
            <div class="tab-content" id="groups-tab">
                <div class="search-container">
                    <input type="text" id="group-search-input" placeholder="Search groups..." onkeyup="searchGroups()">
                    <div style="display: flex; gap: 0.5rem; margin-top: 0.5rem;">
                        <button onclick="openModal('createGroupModal')" style="flex: 1; background: #27ae60;">Create Group</button>
                        <button onclick="openModal('joinGroupModal')" style="flex: 1; background: #3498db;">Join Group</button>
                    </div>
                </div>
                <div class="groups-list" id="groups-list">
                    <!-- Groups will be populated by JavaScript -->
                </div>
            </div>
        </div>
        
        <!-- Chat Area -->
        <div class="chat-area">
            <div class="chat-header" onclick="showChatInfo()">
                <div class="chat-header-info">
                    <div id="header-avatar-container">
                        <!-- Avatar will be populated by JavaScript -->
                    </div>
                    <div>
                        <h3 id="current-chat-name">Select a user or group to start chatting</h3>
                        <div id="chat-type" style="font-size: 0.8rem; color: #666;"></div>
                    </div>
                </div>
                <div class="typing-indicator" id="typing-indicator" style="display: none;">
                    <span id="typing-user"></span>
                    <div class="typing-dots">
                        <div class="typing-dot"></div>
                        <div class="typing-dot"></div>
                        <div class="typing-dot"></div>
                    </div>
                </div>
            </div>
            
            <div class="messages-container" id="messages-container">
                <!-- Messages will be populated by JavaScript -->
            </div>
            
            <div class="message-input-container">
                <div style="flex: 1;">
                    <!-- File Upload Section -->
                    <div class="file-upload-container" id="file-upload-container" style="display: none;">
                        <div class="selected-file" id="selected-file">
                            <span id="file-name"></span>
                            <span id="file-size"></span>
                            <button class="remove-file" onclick="removeFile()">×</button>
                        </div>
                    </div>
                    
                    <!-- Message Input -->
                    <textarea 
                        id="message-input" 
                        placeholder="Type a message or attach a file..." 
                        disabled 
                        onkeyup="handleTyping(event)" 
                        onkeypress="handleEnterKey(event)"
                        oninput="autoResize(this)"
                    ></textarea>
                </div>
                
                <!-- Action Buttons -->
                <div style="display: flex; flex-direction: column; gap: 0.5rem;">
                    <input type="file" id="file-input" class="file-input" onchange="handleFileSelect(event)">
                    <label for="file-input" class="file-label" title="Attach file">📎</label>
                    <div class="schedule-options">
                        <button class="schedule-btn" onclick="openScheduleModal()" disabled>Schedule</button>
                    </div>
                    <button id="send-button" onclick="sendMessage()" disabled>Send</button>
                </div>
            </div>
        </div>
    </div>

    <div class="footer">
        Powered By THANEESH
    </div>

    <script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.0.1/socket.io.js"></script>
    <script>
        const socket = io();
        let currentChat = null;
        let currentChatName = null;
        let currentChatType = null; // 'user' or 'group'
        let currentChatAvatar = null;
        let typingTimer = null;
        let selectedFile = null;
        let userCode = '{{ user_code }}';
        let isSending = false;
        let editMessageId = null;

        // Socket event handlers
        socket.on('connect', function() {
            console.log('Connected to server');
        });

        socket.on('message', function(data) {
            if (currentChatType === 'user' && currentChat && data.sender_id == currentChat) {
                addMessage(data, 'received');
                removeNotification(currentChat);
            } else if (currentChatType === 'group' && currentChat && data.group_id == currentChat) {
                addMessage(data, 'received');
                removeGroupNotification(currentChat);
            } else if (data.sender_id !== currentChat) {
                if (data.group_id) {
                    addGroupNotification(data.group_id);
                } else {
                    addNotification(data.sender_id);
                }
            }
            updateChatList();
        });

        socket.on('message_updated', function(data) {
            updateMessageInUI(data);
        });

        socket.on('message_deleted', function(data) {
            deleteMessageInUI(data.message_id);
        });

        socket.on('user_status', function(data) {
            updateChatList();
        });

        socket.on('typing', function(data) {
            if (currentChatType === 'user' && currentChat && data.sender_id === currentChat && data.typing) {
                document.getElementById('typing-user').textContent = data.username;
                document.getElementById('typing-indicator').style.display = 'flex';
            }
        });

        socket.on('stop_typing', function(data) {
            if (currentChatType === 'user' && currentChat && data.sender_id === currentChat) {
                document.getElementById('typing-indicator').style.display = 'none';
            }
        });

        // Load data on page load
        window.onload = function() {
            loadUsers();
            loadGroups();
            generateGroupCode();
            // Set min datetime for schedule input
            const now = new Date();
            const minDatetime = now.toISOString().slice(0, 16);
            document.getElementById('scheduleDateTime').min = minDatetime;
            // Set default to 5 minutes from now
            const defaultTime = new Date(now.getTime() + 5 * 60000);
            document.getElementById('scheduleDateTime').value = defaultTime.toISOString().slice(0, 16);
        };

        function loadUsers() {
            fetch('/api/users')
                .then(response => response.json())
                .then(users => {
                    displayUsers(users);
                });
        }

        function loadGroups() {
            fetch('/api/groups')
                .then(response => response.json())
                .then(groups => {
                    displayGroups(groups);
                });
        }

        function displayUsers(users) {
            const usersList = document.getElementById('users-list');
            usersList.innerHTML = '';
            
            if (users.length === 0) {
                usersList.innerHTML = '<div style="padding: 1rem; text-align: center; color: #666;">No users found. Add users by their code.</div>';
                return;
            }
            
            users.forEach(user => {
                const userElement = document.createElement('div');
                userElement.className = 'user-item';
                userElement.id = `user-${user.id}`;
                
                let avatarHtml = '';
                if (user.profile_pic_url) {
                    avatarHtml = `<img src="${user.profile_pic_url}" class="avatar" alt="${user.username}">`;
                } else {
                    avatarHtml = `<div class="default-avatar">${user.username[0].toUpperCase()}</div>`;
                }
                
                userElement.innerHTML = `
                    ${avatarHtml}
                    <div class="user-info">
                        <div class="user-name">${user.username}</div>
                        <div class="user-code">Code: ${user.user_code}</div>
                    </div>
                    <div class="status-indicator ${user.online ? 'online' : ''}"></div>
                    <span id="notification-${user.id}" class="notification" style="display: none;"></span>
                `;
                userElement.onclick = () => selectUser(user.id, user.username, user.profile_pic_url);
                usersList.appendChild(userElement);
            });
        }

        function displayGroups(groups) {
            const groupsList = document.getElementById('groups-list');
            groupsList.innerHTML = '';
            
            if (groups.length === 0) {
                groupsList.innerHTML = '<div style="padding: 1rem; text-align: center; color: #666;">No groups found. Create or join a group.</div>';
                return;
            }
            
            groups.forEach(group => {
                const groupElement = document.createElement('div');
                groupElement.className = 'group-item';
                groupElement.id = `group-${group.id}`;
                
                let avatarHtml = '';
                if (group.group_pic_url) {
                    avatarHtml = `<img src="${group.group_pic_url}" class="avatar" alt="${group.name}">`;
                } else {
                    avatarHtml = `<div class="default-avatar">${group.name[0].toUpperCase()}</div>`;
                }
                
                groupElement.innerHTML = `
                    ${avatarHtml}
                    <div class="group-info">
                        <div class="group-name">${group.name}</div>
                        <div class="group-code">Code: ${group.group_code} • Members: ${group.member_count}</div>
                    </div>
                    <span id="group-notification-${group.id}" class="notification" style="display: none;"></span>
                `;
                groupElement.onclick = () => selectGroup(group.id, group.name, group.group_pic_url);
                groupsList.appendChild(groupElement);
            });
        }

        function switchTab(tabName) {
            document.querySelectorAll('.tab').forEach(tab => tab.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(content => content.classList.remove('active'));
            
            document.querySelector(`.tab:nth-child(${tabName === 'users' ? 1 : 2})`).classList.add('active');
            document.getElementById(`${tabName}-tab`).classList.add('active');
        }

        function searchUsers() {
            const query = document.getElementById('search-input').value.toLowerCase();
            const userItems = document.querySelectorAll('.user-item');
            
            userItems.forEach(item => {
                const username = item.querySelector('.user-name').textContent.toLowerCase();
                item.style.display = username.includes(query) ? 'flex' : 'none';
            });
        }

        function searchGroups() {
            const query = document.getElementById('group-search-input').value.toLowerCase();
            const groupItems = document.querySelectorAll('.group-item');
            
            groupItems.forEach(item => {
                const groupName = item.querySelector('.group-name').textContent.toLowerCase();
                item.style.display = groupName.includes(query) ? 'flex' : 'none';
            });
        }

        function selectUser(userId, username, avatar) {
            currentChat = userId;
            currentChatName = username;
            currentChatType = 'user';
            currentChatAvatar = avatar;
            
            updateChatUI(username, avatar, 'User');
            loadMessages(userId, 'user');
        }

        function selectGroup(groupId, groupName, avatar) {
            currentChat = groupId;
            currentChatName = groupName;
            currentChatType = 'group';
            currentChatAvatar = avatar;
            
            updateChatUI(groupName, avatar, 'Group');
            loadMessages(groupId, 'group');
        }

        function updateChatUI(name, avatar, type) {
            document.getElementById('current-chat-name').textContent = name;
            
            const avatarContainer = document.getElementById('header-avatar-container');
            if (avatar) {
                avatarContainer.innerHTML = `<img src="${avatar}" class="header-avatar" alt="${name}">`;
            } else {
                avatarContainer.innerHTML = `<div class="header-default-avatar">${name[0].toUpperCase()}</div>`;
            }
            
            document.getElementById('chat-type').textContent = type;
            document.getElementById('message-input').disabled = false;
            document.getElementById('send-button').disabled = false;
            document.querySelector('.schedule-btn').disabled = false;
            document.getElementById('typing-indicator').style.display = 'none';
            
            // Highlight selected chat
            document.querySelectorAll('.user-item, .group-item').forEach(item => {
                item.classList.remove('active');
            });
            const chatElement = document.getElementById(`${currentChatType}-${currentChat}`);
            if (chatElement) {
                chatElement.classList.add('active');
            }
            
            // Remove notification
            if (currentChatType === 'user') {
                removeNotification(currentChat);
            } else {
                removeGroupNotification(currentChat);
            }
        }

        function loadMessages(chatId, chatType) {
            const endpoint = chatType === 'user' ? `/api/messages/user/${chatId}` : `/api/messages/group/${chatId}`;
            fetch(endpoint)
                .then(response => response.json())
                .then(messages => {
                    displayMessages(messages);
                });
        }

        function displayMessages(messages) {
            const container = document.getElementById('messages-container');
            container.innerHTML = '';
            
            if (messages.length === 0) {
                container.innerHTML = '<div style="text-align: center; color: #666; margin-top: 2rem;">No messages yet. Start a conversation!</div>';
                return;
            }
            
            messages.forEach(message => {
                const isSent = message.sender_id === parseInt('{{ session.user_id }}');
                addMessage(message, isSent ? 'sent' : 'received');
            });
        }

        function addMessage(message, type) {
            const container = document.getElementById('messages-container');
            const messageDiv = document.createElement('div');
            messageDiv.className = `message ${type} ${message.is_deleted ? 'deleted' : ''}`;
            messageDiv.id = `message-${message.id}`;
            
            const timestamp = new Date(message.timestamp);
            const timeString = timestamp.toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
            
            let messageContent = '';
            let senderInfo = '';
            
            if (currentChatType === 'group' && type === 'received') {
                senderInfo = `<div style="font-size: 0.8rem; opacity: 0.7; margin-bottom: 0.25rem;">${message.sender_name}</div>`;
            }
            
            if (message.is_deleted) {
                messageContent = `<div><em>This message was deleted</em></div>`;
            } else if (message.message_type === 'file') {
                messageContent = `
                    <div class="file-message">
                        <div class="file-info">
                            <div class="file-icon">📎</div>
                            <div class="file-details">
                                <div class="file-name">${escapeHtml(message.file_name)}</div>
                                <div class="file-size">${formatFileSize(message.file_size)}</div>
                            </div>
                            <a href="/download/${message.id}" class="download-btn" download>Download</a>
                        </div>
                    </div>
                `;
            } else {
                messageContent = `<div>${escapeHtml(message.message)}</div>`;
            }
            
            let editedBadge = '';
            if (message.is_edited) {
                const editedTime = new Date(message.edited_at).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
                editedBadge = `<span class="edited-badge">(edited at ${editedTime})</span>`;
            }
            
            let messageActions = '';
            if (type === 'sent' && !message.is_deleted) {
                messageActions = `
                    <div class="message-actions">
                        <button class="message-action-btn" onclick="editMessage(${message.id})" title="Edit">✏️</button>
                        <button class="message-action-btn" onclick="deleteMessage(${message.id})" title="Delete">🗑️</button>
                    </div>
                `;
            }
            
            messageDiv.innerHTML = `
                ${senderInfo}
                ${messageContent}
                <div class="timestamp">
                    ${timeString}
                    ${editedBadge}
                </div>
                <div class="message-status">${type === 'sent' ? '✓ Delivered' : ''}</div>
                ${messageActions}
            `;
            
            container.appendChild(messageDiv);
            container.scrollTop = container.scrollHeight;
        }

        function sendMessage() {
            if (isSending) return;
            
            const input = document.getElementById('message-input');
            const message = input.value.trim();
            
            if ((message || selectedFile) && currentChat) {
                isSending = true;
                const sendButton = document.getElementById('send-button');
                sendButton.disabled = true;
                sendButton.classList.add('sending');
                
                const formData = new FormData();
                formData.append('chat_id', currentChat);
                formData.append('chat_type', currentChatType);
                if (message) formData.append('message', message);
                if (selectedFile) formData.append('file', selectedFile);
                
                fetch('/api/send-message', {
                    method: 'POST',
                    body: formData
                })
                .then(response => response.json())
                .then(data => {
                    if (data.success) {
                        input.value = '';
                        removeFile();
                        
                        // Add message to UI immediately
                        const tempMessage = {
                            id: 'temp-' + Date.now(),
                            message: message,
                            message_type: selectedFile ? 'file' : 'text',
                            file_name: selectedFile ? selectedFile.name : null,
                            file_size: selectedFile ? selectedFile.size : null,
                            timestamp: new Date().toISOString(),
                            sender_id: null
                        };
                        addMessage(tempMessage, 'sent');
                    }
                })
                .catch(error => {
                    console.error('Error sending message:', error);
                    alert('Error sending message. Please try again.');
                })
                .finally(() => {
                    setTimeout(() => {
                        isSending = false;
                        sendButton.disabled = false;
                        sendButton.classList.remove('sending');
                        sendButton.style.background = '#27ae60';
                    }, 1000);
                });
                
                if (currentChatType === 'user') {
                    socket.emit('stop_typing', {receiver_id: currentChat});
                }
            }
        }

        function scheduleMessage() {
            const input = document.getElementById('message-input');
            const message = input.value.trim();
            const scheduleDateTime = document.getElementById('scheduleDateTime').value;
            
            if ((message || selectedFile) && currentChat && scheduleDateTime) {
                const formData = new FormData();
                formData.append('chat_id', currentChat);
                formData.append('chat_type', currentChatType);
                formData.append('scheduled_time', scheduleDateTime);
                if (message) formData.append('message', message);
                if (selectedFile) formData.append('file', selectedFile);
                
                fetch('/api/schedule-message', {
                    method: 'POST',
                    body: formData
                })
                .then(response => response.json())
                .then(data => {
                    if (data.success) {
                        input.value = '';
                        removeFile();
                        closeModal('scheduleModal');
                        alert('Message scheduled successfully!');
                    } else {
                        alert(data.error || 'Error scheduling message');
                    }
                })
                .catch(error => {
                    console.error('Error scheduling message:', error);
                    alert('Error scheduling message. Please try again.');
                });
            }
        }

        function editMessage(messageId) {
            const messageElement = document.getElementById(`message-${messageId}`);
            const messageContent = messageElement.querySelector('div:first-child');
            const currentText = messageContent.textContent;
            
            // Replace message content with input field
            messageContent.innerHTML = `
                <input type="text" class="edit-input" value="${escapeHtml(currentText)}" 
                       onkeypress="handleEditKey(event, ${messageId})"
                       onblur="cancelEdit(${messageId})">
            `;
            
            const input = messageContent.querySelector('input');
            input.focus();
            input.select();
            
            editMessageId = messageId;
        }

        function handleEditKey(event, messageId) {
            if (event.key === 'Enter') {
                event.preventDefault();
                saveEdit(messageId);
            } else if (event.key === 'Escape') {
                cancelEdit(messageId);
            }
        }

        function saveEdit(messageId) {
            const messageElement = document.getElementById(`message-${messageId}`);
            const input = messageElement.querySelector('.edit-input');
            const newText = input.value.trim();
            
            if (newText) {
                fetch('/api/edit-message', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        message_id: messageId,
                        new_message: newText
                    })
                })
                .then(response => response.json())
                .then(data => {
                    if (data.success) {
                        // Message will be updated via socket
                        editMessageId = null;
                    } else {
                        alert(data.error || 'Error editing message');
                        cancelEdit(messageId);
                    }
                })
                .catch(error => {
                    console.error('Error editing message:', error);
                    alert('Error editing message. Please try again.');
                    cancelEdit(messageId);
                });
            } else {
                cancelEdit(messageId);
            }
        }

        function cancelEdit(messageId) {
            // Reload messages to reset the UI
            loadMessages(currentChat, currentChatType);
            editMessageId = null;
        }

        function deleteMessage(messageId) {
            if (confirm('Are you sure you want to delete this message?')) {
                fetch('/api/delete-message', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        message_id: messageId
                    })
                })
                .then(response => response.json())
                .then(data => {
                    if (!data.success) {
                        alert(data.error || 'Error deleting message');
                    }
                })
                .catch(error => {
                    console.error('Error deleting message:', error);
                    alert('Error deleting message. Please try again.');
                });
            }
        }

        function updateMessageInUI(data) {
            const messageElement = document.getElementById(`message-${data.id}`);
            if (messageElement) {
                const messageContent = messageElement.querySelector('div:first-child');
                const timestamp = messageElement.querySelector('.timestamp');
                
                messageContent.innerHTML = escapeHtml(data.message);
                
                if (data.is_edited) {
                    const editedTime = new Date(data.edited_at).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
                    if (!timestamp.querySelector('.edited-badge')) {
                        timestamp.innerHTML += ` <span class="edited-badge">(edited at ${editedTime})</span>`;
                    }
                }
            }
        }

        function deleteMessageInUI(messageId) {
            const messageElement = document.getElementById(`message-${messageId}`);
            if (messageElement) {
                messageElement.classList.add('deleted');
                const messageContent = messageElement.querySelector('div:first-child');
                const messageActions = messageElement.querySelector('.message-actions');
                
                messageContent.innerHTML = '<em>This message was deleted</em>';
                if (messageActions) {
                    messageActions.remove();
                }
            }
        }

        function handleFileSelect(event) {
            const file = event.target.files[0];
            if (file) {
                if (file.size > 16 * 1024 * 1024) {
                    alert('File size must be less than 16MB');
                    return;
                }
                
                selectedFile = file;
                document.getElementById('file-name').textContent = file.name;
                document.getElementById('file-size').textContent = formatFileSize(file.size);
                document.getElementById('file-upload-container').style.display = 'flex';
                updateSendButton();
            }
        }

        function removeFile() {
            selectedFile = null;
            document.getElementById('file-input').value = '';
            document.getElementById('file-upload-container').style.display = 'none';
            updateSendButton();
        }

        function updateSendButton() {
            const input = document.getElementById('message-input');
            const hasContent = input.value.trim().length > 0 || selectedFile;
            const sendButton = document.getElementById('send-button');
            
            sendButton.disabled = !hasContent || isSending;
            sendButton.style.background = (hasContent && !isSending) ? '#27ae60' : '#95a5a6';
        }

        function handleEnterKey(event) {
            if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                if (!isSending) {
                    sendMessage();
                }
            }
        }

        function handleTyping(event) {
            if (!currentChat || currentChatType !== 'user') return;
            
            updateSendButton();
            
            if (typingTimer) clearTimeout(typingTimer);
            
            if (event.target.value.trim().length > 0) {
                socket.emit('typing', {receiver_id: currentChat});
            } else {
                socket.emit('stop_typing', {receiver_id: currentChat});
            }
            
            typingTimer = setTimeout(() => {
                socket.emit('stop_typing', {receiver_id: currentChat});
            }, 1000);
        }

        function autoResize(textarea) {
            textarea.style.height = 'auto';
            textarea.style.height = Math.min(textarea.scrollHeight, 200) + 'px';
        }

        function addNotification(userId) {
            const notification = document.getElementById(`notification-${userId}`);
            if (notification) notification.style.display = 'inline-flex';
        }

        function removeNotification(userId) {
            const notification = document.getElementById(`notification-${userId}`);
            if (notification) notification.style.display = 'none';
        }

        function addGroupNotification(groupId) {
            const notification = document.getElementById(`group-notification-${groupId}`);
            if (notification) notification.style.display = 'inline-flex';
        }

        function removeGroupNotification(groupId) {
            const notification = document.getElementById(`group-notification-${groupId}`);
            if (notification) notification.style.display = 'none';
        }

        function formatFileSize(bytes) {
            if (bytes === 0) return '0 B';
            const k = 1024;
            const sizes = ['B', 'KB', 'MB', 'GB'];
            const i = Math.floor(Math.log(bytes) / Math.log(k));
            return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
        }

        function escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }

        function openModal(modalId) {
            document.getElementById(modalId).style.display = 'block';
            if (modalId === 'createGroupModal') {
                generateGroupCode();
            }
        }

        function closeModal(modalId) {
            document.getElementById(modalId).style.display = 'none';
        }

        function openScheduleModal() {
            openModal('scheduleModal');
        }

        function generateGroupCode() {
            fetch('/api/generate-group-code')
                .then(response => response.json())
                .then(data => {
                    document.getElementById('groupCodeDisplay').textContent = data.group_code;
                });
        }

        function addUserByCode() {
            const userCode = document.getElementById('userCodeInput').value;
            if (userCode.length !== 6) {
                alert('Please enter a valid 6-digit code');
                return;
            }

            fetch('/api/add-user-by-code', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ user_code: userCode })
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    alert('User added successfully!');
                    closeModal('addUserModal');
                    loadUsers();
                    document.getElementById('userCodeInput').value = '';
                } else {
                    alert(data.error || 'Error adding user');
                }
            });
        }

        function createGroup() {
            const groupName = document.getElementById('groupName').value;
            const groupPic = document.getElementById('groupPic').files[0];
            const groupCode = document.getElementById('groupCodeDisplay').textContent;

            if (!groupName) {
                alert('Please enter a group name');
                return;
            }

            const formData = new FormData();
            formData.append('name', groupName);
            formData.append('group_code', groupCode);
            if (groupPic) formData.append('group_pic', groupPic);

            fetch('/api/create-group', {
                method: 'POST',
                body: formData
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    alert('Group created successfully!');
                    closeModal('createGroupModal');
                    loadGroups();
                    document.getElementById('groupName').value = '';
                    document.getElementById('groupPic').value = '';
                } else {
                    alert(data.error || 'Error creating group');
                }
            });
        }

        function joinGroup() {
            const groupCode = document.getElementById('groupCodeInput').value;
            if (groupCode.length !== 6) {
                alert('Please enter a valid 6-digit code');
                return;
            }

            fetch('/api/join-group', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ group_code: groupCode })
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    alert('Joined group successfully!');
                    closeModal('joinGroupModal');
                    loadGroups();
                    document.getElementById('groupCodeInput').value = '';
                } else {
                    alert(data.error || 'Error joining group');
                }
            });
        }

        function updateProfilePicture() {
            const newProfilePic = document.getElementById('newProfilePic').files[0];
            if (!newProfilePic) {
                alert('Please select a new profile picture');
                return;
            }

            const formData = new FormData();
            formData.append('profile_pic', newProfilePic);

            fetch('/api/update-profile-pic', {
                method: 'POST',
                body: formData
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    alert('Profile picture updated successfully!');
                    if (data.profile_pic_url) {
                        document.getElementById('accountAvatar').src = data.profile_pic_url;
                        document.getElementById('accountDefaultAvatar').style.display = 'none';
                        document.getElementById('accountAvatar').style.display = 'block';
                    }
                    document.getElementById('newProfilePic').value = '';
                    location.reload(); // Refresh to update avatars everywhere
                } else {
                    alert(data.error || 'Error updating profile picture');
                }
            });
        }

        function showChatInfo() {
            if (!currentChat) return;
            
            if (currentChatType === 'user') {
                fetch(`/api/user-info/${currentChat}`)
                    .then(response => response.json())
                    .then(data => {
                        if (data.success) {
                            document.getElementById('chatInfoTitle').textContent = 'User Information';
                            let avatarHtml = data.profile_pic_url ? 
                                `<img src="${data.profile_pic_url}" class="account-avatar" alt="${data.username}">` :
                                `<div class="account-default-avatar">${data.username[0].toUpperCase()}</div>`;
                            
                            document.getElementById('chatInfoContent').innerHTML = `
                                <div style="text-align: center;">
                                    ${avatarHtml}
                                    <h3>${data.username}</h3>
                                    <div class="user-code-large">${data.user_code}</div>
                                    <div style="color: #666;">
                                        <div>Member since: ${new Date(data.created_at).toLocaleDateString()}</div>
                                        <div>Status: <span style="color: ${data.online ? '#27ae60' : '#95a5a6'}">${data.online ? 'Online' : 'Offline'}</span></div>
                                    </div>
                                </div>
                            `;
                            openModal('chatInfoModal');
                        }
                    });
            } else {
                fetch(`/api/group-info/${currentChat}`)
                    .then(response => response.json())
                    .then(data => {
                        if (data.success) {
                            document.getElementById('chatInfoTitle').textContent = 'Group Information';
                            let avatarHtml = data.group_pic_url ? 
                                `<img src="${data.group_pic_url}" class="account-avatar" alt="${data.name}">` :
                                `<div class="account-default-avatar">${data.name[0].toUpperCase()}</div>`;
                            
                            let membersHtml = '';
                            data.members.forEach(member => {
                                let memberAvatar = member.profile_pic_url ?
                                    `<img src="${member.profile_pic_url}" class="member-avatar" alt="${member.username}">` :
                                    `<div class="member-default-avatar">${member.username[0].toUpperCase()}</div>`;
                                
                                membersHtml += `
                                    <div class="member-item">
                                        ${memberAvatar}
                                        <div class="member-info">
                                            <div class="member-name">${member.username}</div>
                                            <div class="member-code">Code: ${member.user_code}</div>
                                        </div>
                                        <div class="status-indicator ${member.online ? 'online' : ''}"></div>
                                    </div>
                                `;
                            });
                            
                            document.getElementById('chatInfoContent').innerHTML = `
                                <div style="text-align: center; margin-bottom: 1rem;">
                                    ${avatarHtml}
                                    <h3>${data.name}</h3>
                                    <div class="user-code-large">${data.group_code}</div>
                                    <div style="color: #666;">
                                        <div>Created: ${new Date(data.created_at).toLocaleDateString()}</div>
                                        <div>Members: ${data.member_count}</div>
                                    </div>
                                </div>
                                <div class="member-list">
                                    <h4>Group Members</h4>
                                    ${membersHtml}
                                </div>
                            `;
                            openModal('chatInfoModal');
                        }
                    });
            }
        }

        function updateChatList() {
            if (document.getElementById('users-tab').classList.contains('active')) {
                loadUsers();
            } else {
                loadGroups();
            }
        }

        function logout() {
            if (confirm('Are you sure you want to logout?')) {
                window.location.href = '/logout';
            }
        }

        // Close modal when clicking outside
        window.onclick = function(event) {
            document.querySelectorAll('.modal').forEach(modal => {
                if (event.target === modal) {
                    modal.style.display = 'none';
                }
            });
        }

        // Initialize send button state
        document.getElementById('message-input').addEventListener('input', updateSendButton);
    </script>
</body>
</html>
'''

# Routes
@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('chat'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('chat'))
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = sqlite3.connect('chat_app.db', check_same_thread=False)
        c = conn.cursor()
        c.execute('SELECT * FROM users WHERE username = ? AND password = ?', 
                 (username, hash_password(password)))
        user = c.fetchone()
        conn.close()
        
        if user:
            session['user_id'] = user[0]
            session['username'] = user[1]
            return redirect(url_for('chat'))
        else:
            return render_template_string(LOGIN_TEMPLATE, is_signup=False, error="Invalid credentials")
    
    return render_template_string(LOGIN_TEMPLATE, is_signup=False)

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if 'user_id' in session:
        return redirect(url_for('chat'))
    
    user_code = None
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        profile_pic = request.files.get('profile_pic')
        
        if len(username) < 3:
            return render_template_string(LOGIN_TEMPLATE, is_signup=True, error="Username must be at least 3 characters long")
        
        if len(password) < 6:
            return render_template_string(LOGIN_TEMPLATE, is_signup=True, error="Password must be at least 6 characters long")
        
        if password != confirm_password:
            return render_template_string(LOGIN_TEMPLATE, is_signup=True, error="Passwords don't match")
        
        # Generate unique user code
        user_code = generate_user_code()
        
        conn = sqlite3.connect('chat_app.db', check_same_thread=False)
        c = conn.cursor()
        
        profile_pic_data = None
        profile_pic_type = None
        
        if profile_pic and allowed_file(profile_pic.filename, 'image'):
            # Read profile picture data
            profile_pic_data = profile_pic.read()
            profile_pic_type = profile_pic.content_type
        
        try:
            c.execute('INSERT INTO users (username, password, user_code, profile_pic, profile_pic_type) VALUES (?, ?, ?, ?, ?)',
                     (username, hash_password(password), user_code, profile_pic_data, profile_pic_type))
            conn.commit()
            conn.close()
            return render_template_string(LOGIN_TEMPLATE, is_signup=True, user_code=user_code, success="Account created successfully! You can now login.")
        except sqlite3.IntegrityError as e:
            conn.close()
            if 'username' in str(e):
                return render_template_string(LOGIN_TEMPLATE, is_signup=True, error="Username already exists")
            else:
                return render_template_string(LOGIN_TEMPLATE, is_signup=True, error="Error creating account. Please try again.")
        except Exception as e:
            conn.close()
            return render_template_string(LOGIN_TEMPLATE, is_signup=True, error=f"Error creating account: {str(e)}")
    
    return render_template_string(LOGIN_TEMPLATE, is_signup=True, user_code=user_code)

@app.route('/chat')
def chat():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # Get user code and profile pic for the account modal
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('SELECT user_code, profile_pic, profile_pic_type FROM users WHERE id = ?', (session['user_id'],))
    user = c.fetchone()
    conn.close()
    
    user_code = user[0] if user else 'Unknown'
    profile_pic_url = get_image_data_url(user[1], user[2]) if user and user[1] else None
    
    # Calculate minimum datetime for schedule input (current time)
    min_datetime = datetime.now().strftime('%Y-%m-%dT%H:%M')
    
    return render_template_string(CHAT_TEMPLATE, user_code=user_code, profile_pic_url=profile_pic_url, min_datetime=min_datetime)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/download/<int:message_id>')
def download_file(message_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''SELECT m.*, g.created_by as group_creator 
                 FROM messages m 
                 LEFT JOIN groups g ON m.group_id = g.id
                 WHERE m.id = ? AND 
                 (m.sender_id = ? OR m.receiver_id = ? OR 
                  (m.group_id IS NOT NULL AND EXISTS 
                   (SELECT 1 FROM group_members gm WHERE gm.group_id = m.group_id AND gm.user_id = ?)))''', 
              (message_id, session['user_id'], session['user_id'], session['user_id']))
    message = c.fetchone()
    conn.close()
    
    if message and message[6]:  # file_data exists
        file_data = message[6]
        file_name = message[5]
        file_type = message[8] or 'application/octet-stream'
        
        return send_file(
            io.BytesIO(file_data),
            as_attachment=True,
            download_name=file_name,
            mimetype=file_type
        )
    
    return "File not found", 404

# API Routes
@app.route('/api/users')
def api_users():
    if 'user_id' not in session:
        return jsonify([])
    
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    
    # Get users that the current user has chatted with or added
    c.execute('''
        SELECT DISTINCT u.id, u.username, u.user_code, u.profile_pic, u.profile_pic_type,
               (SELECT m.message FROM messages m 
                WHERE (m.sender_id = u.id AND m.receiver_id = ?) 
                   OR (m.sender_id = ? AND m.receiver_id = u.id) 
                ORDER BY m.timestamp DESC LIMIT 1) as last_message
        FROM users u 
        WHERE u.id != ? AND EXISTS (
            SELECT 1 FROM messages m 
            WHERE (m.sender_id = u.id AND m.receiver_id = ?) 
               OR (m.sender_id = ? AND m.receiver_id = u.id)
        )
        ORDER BY u.username
    ''', (session['user_id'], session['user_id'], session['user_id'], session['user_id'], session['user_id']))
    
    users = []
    for row in c.fetchall():
        users.append({
            'id': row[0],
            'username': row[1],
            'user_code': row[2],
            'profile_pic_url': get_image_data_url(row[3], row[4]),
            'last_message': row[5][:50] + '...' if row[5] and len(row[5]) > 50 else row[5] if row[5] else None,
            'online': row[0] in connected_users
        })
    
    conn.close()
    return jsonify(users)

@app.route('/api/groups')
def api_groups():
    if 'user_id' not in session:
        return jsonify([])
    
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    
    c.execute('''
        SELECT g.id, g.name, g.group_code, g.group_pic, g.group_pic_type,
               COUNT(gm.user_id) as member_count
        FROM groups g
        JOIN group_members gm ON g.id = gm.group_id
        WHERE gm.user_id = ?
        GROUP BY g.id
        ORDER BY g.name
    ''', (session['user_id'],))
    
    groups = []
    for row in c.fetchall():
        groups.append({
            'id': row[0],
            'name': row[1],
            'group_code': row[2],
            'group_pic_url': get_image_data_url(row[3], row[4]),
            'member_count': row[5]
        })
    
    conn.close()
    return jsonify(groups)

@app.route('/api/messages/user/<int:user_id>')
def api_messages_user(user_id):
    if 'user_id' not in session:
        return jsonify([])
    
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''SELECT m.*, u.username as sender_name 
                 FROM messages m 
                 JOIN users u ON m.sender_id = u.id
                 WHERE (m.sender_id = ? AND m.receiver_id = ?) OR (m.sender_id = ? AND m.receiver_id = ?)
                 ORDER BY m.timestamp''',
              (session['user_id'], user_id, user_id, session['user_id']))
    
    messages = []
    for row in c.fetchall():
        messages.append({
            'id': row[0],
            'sender_id': row[1],
            'receiver_id': row[2],
            'group_id': row[3],
            'message': row[4],
            'file_name': row[5],
            'file_data': row[6],
            'file_size': row[7],
            'file_type': row[8],
            'message_type': row[9],
            'is_edited': bool(row[10]),
            'edited_at': row[11],
            'is_deleted': bool(row[12]),
            'timestamp': row[13],
            'sender_name': row[14]
        })
    
    conn.close()
    return jsonify(messages)

@app.route('/api/messages/group/<int:group_id>')
def api_messages_group(group_id):
    if 'user_id' not in session:
        return jsonify([])
    
    # Verify user is member of the group
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?', 
              (group_id, session['user_id']))
    if not c.fetchone():
        conn.close()
        return jsonify([])
    
    c.execute('''SELECT m.*, u.username as sender_name 
                 FROM messages m 
                 JOIN users u ON m.sender_id = u.id
                 WHERE m.group_id = ?
                 ORDER BY m.timestamp''', (group_id,))
    
    messages = []
    for row in c.fetchall():
        messages.append({
            'id': row[0],
            'sender_id': row[1],
            'receiver_id': row[2],
            'group_id': row[3],
            'message': row[4],
            'file_name': row[5],
            'file_data': row[6],
            'file_size': row[7],
            'file_type': row[8],
            'message_type': row[9],
            'is_edited': bool(row[10]),
            'edited_at': row[11],
            'is_deleted': bool(row[12]),
            'timestamp': row[13],
            'sender_name': row[14]
        })
    
    conn.close()
    return jsonify(messages)

@app.route('/api/send-message', methods=['POST'])
def api_send_message():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not authenticated'})
    
    try:
        chat_id = request.form.get('chat_id')
        chat_type = request.form.get('chat_type')
        message_text = request.form.get('message', '')
        file = request.files.get('file')
        
        if not chat_id or not chat_type:
            return jsonify({'success': False, 'error': 'Invalid chat parameters'})
        
        if not message_text and not file:
            return jsonify({'success': False, 'error': 'No message content'})
        
        conn = sqlite3.connect('chat_app.db', check_same_thread=False)
        c = conn.cursor()
        
        file_name = None
        file_data = None
        file_size = 0
        file_type = None
        message_type = 'text'
        
        if file and allowed_file(file.filename):
            # Read file data
            file_data = file.read()
            file_name = file.filename
            file_size = len(file_data)
            file_type = file.content_type
            message_type = 'file'
        
        # Insert message into database
        if chat_type == 'user':
            c.execute('''INSERT INTO messages (sender_id, receiver_id, message, file_name, file_data, file_size, file_type, message_type) 
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                      (session['user_id'], chat_id, message_text, file_name, file_data, file_size, file_type, message_type))
        else:  # group
            c.execute('''INSERT INTO messages (sender_id, group_id, message, file_name, file_data, file_size, file_type, message_type) 
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                      (session['user_id'], chat_id, message_text, file_name, file_data, file_size, file_type, message_type))
        
        conn.commit()
        
        # Get the inserted message
        c.execute('SELECT m.*, u.username as sender_name FROM messages m JOIN users u ON m.sender_id = u.id WHERE m.id = ?', (c.lastrowid,))
        row = c.fetchone()
        conn.close()
        
        message_data = {
            'id': row[0],
            'sender_id': row[1],
            'receiver_id': row[2],
            'group_id': row[3],
            'message': row[4],
            'file_name': row[5],
            'file_data': row[6],
            'file_size': row[7],
            'file_type': row[8],
            'message_type': row[9],
            'is_edited': bool(row[10]),
            'edited_at': row[11],
            'is_deleted': bool(row[12]),
            'timestamp': row[13],
            'sender_name': row[14]
        }
        
        # Send via socket
        if chat_type == 'user':
            if int(chat_id) in connected_users:
                socketio.emit('message', message_data, room=connected_users[int(chat_id)]['sid'])
        else:  # group
            # Send to all group members who are online
            conn = sqlite3.connect('chat_app.db', check_same_thread=False)
            c = conn.cursor()
            c.execute('SELECT user_id FROM group_members WHERE group_id = ?', (chat_id,))
            members = c.fetchall()
            conn.close()
            
            for member in members:
                member_id = member[0]
                if member_id in connected_users and member_id != session['user_id']:
                    socketio.emit('message', message_data, room=connected_users[member_id]['sid'])
        
        return jsonify({'success': True, 'message': message_data})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/schedule-message', methods=['POST'])
def api_schedule_message():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not authenticated'})
    
    try:
        chat_id = request.form.get('chat_id')
        chat_type = request.form.get('chat_type')
        message_text = request.form.get('message', '')
        file = request.files.get('file')
        scheduled_time = request.form.get('scheduled_time')
        
        if not chat_id or not chat_type or not scheduled_time:
            return jsonify({'success': False, 'error': 'Invalid parameters'})
        
        if not message_text and not file:
            return jsonify({'success': False, 'error': 'No message content'})
        
        # Parse scheduled time
        scheduled_datetime = datetime.fromisoformat(scheduled_time)
        if scheduled_datetime <= datetime.now():
            return jsonify({'success': False, 'error': 'Scheduled time must be in the future'})
        
        conn = sqlite3.connect('chat_app.db', check_same_thread=False)
        c = conn.cursor()
        
        file_name = None
        file_data = None
        file_size = 0
        file_type = None
        message_type = 'text'
        
        if file and allowed_file(file.filename):
            # Read file data
            file_data = file.read()
            file_name = file.filename
            file_size = len(file_data)
            file_type = file.content_type
            message_type = 'file'
        
        # Insert into scheduled messages
        if chat_type == 'user':
            c.execute('''INSERT INTO scheduled_messages (sender_id, receiver_id, message, file_name, file_data, file_size, file_type, message_type, scheduled_time) 
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                      (session['user_id'], chat_id, message_text, file_name, file_data, file_size, file_type, message_type, scheduled_datetime))
        else:  # group
            c.execute('''INSERT INTO scheduled_messages (sender_id, group_id, message, file_name, file_data, file_size, file_type, message_type, scheduled_time) 
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                      (session['user_id'], chat_id, message_text, file_name, file_data, file_size, file_type, message_type, scheduled_datetime))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/edit-message', methods=['POST'])
def api_edit_message():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not authenticated'})
    
    try:
        data = request.get_json()
        message_id = data.get('message_id')
        new_message = data.get('new_message')
        
        if not message_id or not new_message:
            return jsonify({'success': False, 'error': 'Invalid parameters'})
        
        conn = sqlite3.connect('chat_app.db', check_same_thread=False)
        c = conn.cursor()
        
        # Check if user owns the message
        c.execute('SELECT sender_id FROM messages WHERE id = ?', (message_id,))
        message = c.fetchone()
        
        if not message or message[0] != session['user_id']:
            conn.close()
            return jsonify({'success': False, 'error': 'You can only edit your own messages'})
        
        # Update message
        c.execute('UPDATE messages SET message = ?, is_edited = 1, edited_at = CURRENT_TIMESTAMP WHERE id = ?',
                  (new_message, message_id))
        conn.commit()
        
        # Get updated message
        c.execute('SELECT m.*, u.username as sender_name FROM messages m JOIN users u ON m.sender_id = u.id WHERE m.id = ?', (message_id,))
        row = c.fetchone()
        conn.close()
        
        message_data = {
            'id': row[0],
            'sender_id': row[1],
            'receiver_id': row[2],
            'group_id': row[3],
            'message': row[4],
            'file_name': row[5],
            'file_data': row[6],
            'file_size': row[7],
            'file_type': row[8],
            'message_type': row[9],
            'is_edited': bool(row[10]),
            'edited_at': row[11],
            'is_deleted': bool(row[12]),
            'timestamp': row[13],
            'sender_name': row[14]
        }
        
        # Broadcast update
        if message_data['group_id']:
            # Send to all group members
            conn = sqlite3.connect('chat_app.db', check_same_thread=False)
            c = conn.cursor()
            c.execute('SELECT user_id FROM group_members WHERE group_id = ?', (message_data['group_id'],))
            members = c.fetchall()
            conn.close()
            
            for member in members:
                member_id = member[0]
                if member_id in connected_users:
                    socketio.emit('message_updated', message_data, room=connected_users[member_id]['sid'])
        else:
            # Send to both sender and receiver
            socketio.emit('message_updated', message_data, room=connected_users[session['user_id']]['sid'])
            if message_data['receiver_id'] in connected_users:
                socketio.emit('message_updated', message_data, room=connected_users[message_data['receiver_id']]['sid'])
        
        return jsonify({'success': True})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/delete-message', methods=['POST'])
def api_delete_message():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not authenticated'})
    
    try:
        data = request.get_json()
        message_id = data.get('message_id')
        
        if not message_id:
            return jsonify({'success': False, 'error': 'Invalid parameters'})
        
        conn = sqlite3.connect('chat_app.db', check_same_thread=False)
        c = conn.cursor()
        
        # Check if user owns the message
        c.execute('SELECT sender_id, receiver_id, group_id FROM messages WHERE id = ?', (message_id,))
        message = c.fetchone()
        
        if not message or message[0] != session['user_id']:
            conn.close()
            return jsonify({'success': False, 'error': 'You can only delete your own messages'})
        
        # Soft delete message
        c.execute('UPDATE messages SET is_deleted = 1 WHERE id = ?', (message_id,))
        conn.commit()
        conn.close()
        
        # Broadcast deletion
        socketio.emit('message_deleted', {'message_id': message_id}, broadcast=True)
        
        return jsonify({'success': True})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/user-info/<int:user_id>')
def api_user_info(user_id):
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not authenticated'})
    
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('SELECT username, user_code, profile_pic, profile_pic_type, created_at FROM users WHERE id = ?', (user_id,))
    user = c.fetchone()
    conn.close()
    
    if user:
        return jsonify({
            'success': True,
            'username': user[0],
            'user_code': user[1],
            'profile_pic_url': get_image_data_url(user[2], user[3]),
            'created_at': user[4],
            'online': user_id in connected_users
        })
    else:
        return jsonify({'success': False, 'error': 'User not found'})

@app.route('/api/group-info/<int:group_id>')
def api_group_info(group_id):
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not authenticated'})
    
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    
    # Get group info
    c.execute('SELECT name, group_code, group_pic, group_pic_type, created_at FROM groups WHERE id = ?', (group_id,))
    group = c.fetchone()
    
    if not group:
        conn.close()
        return jsonify({'success': False, 'error': 'Group not found'})
    
    # Get group members
    c.execute('''SELECT u.id, u.username, u.user_code, u.profile_pic, u.profile_pic_type 
                 FROM users u 
                 JOIN group_members gm ON u.id = gm.user_id 
                 WHERE gm.group_id = ?''', (group_id,))
    members = c.fetchall()
    
    conn.close()
    
    member_list = []
    for member in members:
        member_list.append({
            'id': member[0],
            'username': member[1],
            'user_code': member[2],
            'profile_pic_url': get_image_data_url(member[3], member[4]),
            'online': member[0] in connected_users
        })
    
    return jsonify({
        'success': True,
        'name': group[0],
        'group_code': group[1],
        'group_pic_url': get_image_data_url(group[2], group[3]),
        'created_at': group[4],
        'member_count': len(member_list),
        'members': member_list
    })

@app.route('/api/add-user-by-code', methods=['POST'])
def api_add_user_by_code():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not authenticated'})
    
    data = request.get_json()
    user_code = data.get('user_code')
    
    if not user_code or len(user_code) != 6:
        return jsonify({'success': False, 'error': 'Invalid user code'})
    
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    
    # Find user by code
    c.execute('SELECT id, username FROM users WHERE user_code = ? AND id != ?', (user_code, session['user_id']))
    user = c.fetchone()
    
    if not user:
        conn.close()
        return jsonify({'success': False, 'error': 'User not found'})
    
    # Check if there's already a conversation
    c.execute('''SELECT 1 FROM messages 
                 WHERE (sender_id = ? AND receiver_id = ?) OR (sender_id = ? AND receiver_id = ?) 
                 LIMIT 1''',
              (session['user_id'], user[0], user[0], session['user_id']))
    
    if not c.fetchone():
        # Create a welcome message to start the conversation
        c.execute('INSERT INTO messages (sender_id, receiver_id, message) VALUES (?, ?, ?)',
                  (session['user_id'], user[0], 'Hello! I added you using your code.'))
        conn.commit()
    
    conn.close()
    return jsonify({'success': True, 'username': user[1]})

@app.route('/api/generate-group-code')
def api_generate_group_code():
    return jsonify({'group_code': generate_group_code()})

@app.route('/api/create-group', methods=['POST'])
def api_create_group():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not authenticated'})
    
    name = request.form.get('name')
    group_code = request.form.get('group_code')
    group_pic = request.files.get('group_pic')
    
    if not name or not group_code:
        return jsonify({'success': False, 'error': 'Group name and code are required'})
    
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    
    group_pic_data = None
    group_pic_type = None
    
    if group_pic and allowed_file(group_pic.filename, 'image'):
        group_pic_data = group_pic.read()
        group_pic_type = group_pic.content_type
    
    try:
        c.execute('INSERT INTO groups (name, group_code, group_pic, group_pic_type, created_by) VALUES (?, ?, ?, ?, ?)',
                  (name, group_code, group_pic_data, group_pic_type, session['user_id']))
        group_id = c.lastrowid
        
        # Add creator as group member
        c.execute('INSERT INTO group_members (group_id, user_id) VALUES (?, ?)',
                  (group_id, session['user_id']))
        
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'group_id': group_id})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'success': False, 'error': 'Group code already exists'})

@app.route('/api/join-group', methods=['POST'])
def api_join_group():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not authenticated'})
    
    data = request.get_json()
    group_code = data.get('group_code')
    
    if not group_code or len(group_code) != 6:
        return jsonify({'success': False, 'error': 'Invalid group code'})
    
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    
    # Find group by code
    c.execute('SELECT id, name FROM groups WHERE group_code = ?', (group_code,))
    group = c.fetchone()
    
    if not group:
        conn.close()
        return jsonify({'success': False, 'error': 'Group not found'})
    
    # Check if user is already a member
    c.execute('SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?', (group[0], session['user_id']))
    if c.fetchone():
        conn.close()
        return jsonify({'success': False, 'error': 'You are already a member of this group'})
    
    # Add user to group
    c.execute('INSERT INTO group_members (group_id, user_id) VALUES (?, ?)',
              (group[0], session['user_id']))
    
    # Add welcome message
    c.execute('INSERT INTO messages (sender_id, group_id, message) VALUES (?, ?, ?)',
              (session['user_id'], group[0], 'Hello everyone! I just joined the group.'))
    
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'group_name': group[1]})

@app.route('/api/update-profile-pic', methods=['POST'])
def api_update_profile_pic():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not authenticated'})
    
    profile_pic = request.files.get('profile_pic')
    
    if not profile_pic or not allowed_file(profile_pic.filename, 'image'):
        return jsonify({'success': False, 'error': 'Invalid profile picture'})
    
    # Read new profile picture data
    profile_pic_data = profile_pic.read()
    profile_pic_type = profile_pic.content_type
    
    # Update database
    conn = sqlite3.connect('chat_app.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('UPDATE users SET profile_pic = ?, profile_pic_type = ? WHERE id = ?', 
              (profile_pic_data, profile_pic_type, session['user_id']))
    conn.commit()
    conn.close()
    
    profile_pic_url = get_image_data_url(profile_pic_data, profile_pic_type)
    return jsonify({'success': True, 'profile_pic_url': profile_pic_url})

# SocketIO Events
connected_users = {}
user_sids = {}

@socketio.on('connect')
def handle_connect():
    if 'user_id' in session:
        user_id = session['user_id']
        username = session['username']
        connected_users[user_id] = {
            'sid': request.sid,
            'username': username,
            'online': True
        }
        user_sids[request.sid] = user_id
        
        emit('user_status', {'user_id': user_id, 'online': True, 'username': username}, broadcast=True)
        print(f"User {username} connected. Total users online: {len(connected_users)}")

@socketio.on('disconnect')
def handle_disconnect():
    user_id = user_sids.get(request.sid)
    if user_id and user_id in connected_users:
        username = connected_users[user_id]['username']
        del connected_users[user_id]
        if request.sid in user_sids:
            del user_sids[request.sid]
        emit('user_status', {'user_id': user_id, 'online': False, 'username': username}, broadcast=True)
        print(f"User {username} disconnected. Total users online: {len(connected_users)}")

@socketio.on('typing')
def handle_typing(data):
    if 'user_id' not in session:
        return
    
    receiver_id = data['receiver_id']
    if receiver_id in connected_users:
        emit('typing', {
            'sender_id': session['user_id'],
            'username': session['username'],
            'typing': True
        }, room=connected_users[receiver_id]['sid'])

@socketio.on('stop_typing')
def handle_stop_typing(data):
    if 'user_id' not in session:
        return
    
    receiver_id = data['receiver_id']
    if receiver_id in connected_users:
        emit('stop_typing', {
            'sender_id': session['user_id'],
            'username': session['username'],
            'typing': False
        }, room=connected_users[receiver_id]['sid'])

if __name__ == '__main__':
    # Initialize database with proper schema
    init_db()
    
    print("=== Advanced Chat Application with Enhanced Features ===")
    print("\n=== Application Starting ===")
    print("Local access: http://localhost:5000")
    print("Press Ctrl+C to stop the application\n")
    
    try:
        socketio.run(app, debug=False, host='0.0.0.0', port=5000, allow_unsafe_werkzeug=True)
    except KeyboardInterrupt:
        print("\n=== Shutting down ===")
        print("Application stopped.")