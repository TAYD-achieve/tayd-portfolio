import os
import threading
import sqlite3
from datetime import datetime
import pyttsx3
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import pygame
from flask import Flask, render_template_string, request, jsonify, send_file
import threading
import tempfile

class TTSDatabase:
    def __init__(self):
        self.init_database()
    
    def init_database(self):
        """Initialize SQLite database"""
        self.conn = sqlite3.connect('tts_history.db', check_same_thread=False)
        self.cursor = self.conn.cursor()
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS tts_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text_content TEXT NOT NULL,
                voice_type TEXT,
                speed REAL,
                output_file TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS audio_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT UNIQUE,
                file_path TEXT,
                file_size INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        self.conn.commit()
    
    def save_conversion(self, text, voice_type, speed, output_file=None):
        """Save conversion to database"""
        self.cursor.execute('''
            INSERT INTO tts_history (text_content, voice_type, speed, output_file)
            VALUES (?, ?, ?, ?)
        ''', (text, voice_type, speed, output_file))
        self.conn.commit()
        return self.cursor.lastrowid
    
    def save_audio_file(self, filename, file_path, file_size):
        """Save audio file metadata"""
        self.cursor.execute('''
            INSERT OR REPLACE INTO audio_files (filename, file_path, file_size)
            VALUES (?, ?, ?)
        ''', (filename, file_path, file_size))
        self.conn.commit()
    
    def get_history(self, limit=50):
        """Get conversion history"""
        self.cursor.execute('''
            SELECT id, text_content, voice_type, speed, output_file, created_at
            FROM tts_history 
            ORDER BY created_at DESC 
            LIMIT ?
        ''', (limit,))
        return self.cursor.fetchall()
    
    def get_audio_files(self):
        """Get all saved audio files"""
        self.cursor.execute('''
            SELECT id, filename, file_size, created_at 
            FROM audio_files 
            ORDER BY created_at DESC
        ''')
        return self.cursor.fetchall()

class TextToSpeechApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Advanced Text-to-Speech Converter")
        self.root.geometry("900x700")
        self.root.configure(bg='#2c3e50')
        
        # Initialize components
        self.db = TTSDatabase()
        self.engine = pyttsx3.init()
        pygame.mixer.init()
        
        # Voice settings
        self.voices = self.engine.getProperty('voices')
        self.current_voice = 0
        self.rate = self.engine.getProperty('rate')
        
        # Web server
        self.web_app = None
        
        self.setup_ui()
        self.setup_web_server()
    
    def setup_ui(self):
        """Setup modern UI with tabs"""
        style = ttk.Style()
        style.theme_use('clam')
        
        # Configure colors
        style.configure('TNotebook', background='#34495e')
        style.configure('TNotebook.Tab', background='#34495e', foreground='white')
        style.configure('TFrame', background='#2c3e50')
        style.configure('TButton', background='#3498db', foreground='white')
        style.configure('TLabel', background='#2c3e50', foreground='white')
        
        # Create notebook for tabs
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill='both', expand=True, padx=10, pady=10)
        
        # TTS Converter Tab
        self.setup_tts_tab(notebook)
        
        # History Tab
        self.setup_history_tab(notebook)
        
        # Web Interface Tab
        self.setup_web_tab(notebook)
    
    def setup_tts_tab(self, notebook):
        """Setup TTS converter tab"""
        tts_frame = ttk.Frame(notebook)
        notebook.add(tts_frame, text="TTS Converter")
        
        # Title
        title_label = tk.Label(tts_frame, text="Text-to-Speech Converter", 
                              font=('Arial', 20, 'bold'), 
                              bg='#2c3e50', fg='#ecf0f1')
        title_label.pack(pady=20)
        
        # Text input area
        input_frame = tk.Frame(tts_frame, bg='#2c3e50')
        input_frame.pack(fill='x', padx=20, pady=10)
        
        tk.Label(input_frame, text="Enter Text:", 
                font=('Arial', 12, 'bold'), 
                bg='#2c3e50', fg='#ecf0f1').pack(anchor='w')
        
        self.text_input = scrolledtext.ScrolledText(input_frame, 
                                                   height=8, 
                                                   font=('Arial', 11),
                                                   bg='#34495e', 
                                                   fg='white',
                                                   insertbackground='white')
        self.text_input.pack(fill='x', pady=5)
        
        # Controls frame
        controls_frame = tk.Frame(tts_frame, bg='#2c3e50')
        controls_frame.pack(fill='x', padx=20, pady=10)
        
        # Voice selection
        voice_frame = tk.Frame(controls_frame, bg='#2c3e50')
        voice_frame.pack(fill='x', pady=5)
        
        tk.Label(voice_frame, text="Voice:", 
                bg='#2c3e50', fg='#ecf0f1').pack(side='left')
        
        self.voice_var = tk.StringVar()
        voice_names = [voice.name for voice in self.voices]
        self.voice_combo = ttk.Combobox(voice_frame, 
                                       textvariable=self.voice_var,
                                       values=voice_names,
                                       state="readonly")
        self.voice_combo.set(voice_names[0])
        self.voice_combo.pack(side='left', padx=10)
        
        # Speed control
        speed_frame = tk.Frame(controls_frame, bg='#2c3e50')
        speed_frame.pack(fill='x', pady=5)
        
        tk.Label(speed_frame, text="Speed:", 
                bg='#2c3e50', fg='#ecf0f1').pack(side='left')
        
        self.speed_scale = tk.Scale(speed_frame, from_=50, to=300, 
                                   orient='horizontal',
                                   bg='#2c3e50', fg='#ecf0f1',
                                   highlightbackground='#2c3e50')
        self.speed_scale.set(150)
        self.speed_scale.pack(side='left', padx=10, fill='x', expand=True)
        
        # Buttons frame
        button_frame = tk.Frame(tts_frame, bg='#2c3e50')
        button_frame.pack(pady=20)
        
        ttk.Button(button_frame, text="Speak", 
                  command=self.speak_text).pack(side='left', padx=5)
        
        ttk.Button(button_frame, text="Save as MP3", 
                  command=self.save_audio).pack(side='left', padx=5)
        
        ttk.Button(button_frame, text="Stop", 
                  command=self.stop_audio).pack(side='left', padx=5)
        
        ttk.Button(button_frame, text="Clear", 
                  command=self.clear_text).pack(side='left', padx=5)
        
        # Status label
        self.status_label = tk.Label(tts_frame, text="Ready", 
                                    font=('Arial', 10), 
                                    bg='#2c3e50', fg='#bdc3c7')
        self.status_label.pack(pady=10)
    
    def setup_history_tab(self, notebook):
        """Setup history tab"""
        history_frame = ttk.Frame(notebook)
        notebook.add(history_frame, text="History")
        
        # Title
        tk.Label(history_frame, text="Conversion History", 
                font=('Arial', 16, 'bold'), 
                bg='#2c3e50', fg='#ecf0f1').pack(pady=10)
        
        # Treeview for history
        columns = ('ID', 'Text', 'Voice', 'Speed', 'File', 'Date')
        self.history_tree = ttk.Treeview(history_frame, columns=columns, show='headings')
        
        for col in columns:
            self.history_tree.heading(col, text=col)
            self.history_tree.column(col, width=100)
        
        self.history_tree.column('Text', width=200)
        self.history_tree.column('Date', width=150)
        
        # Scrollbar
        scrollbar = ttk.Scrollbar(history_frame, orient='vertical', 
                                 command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=scrollbar.set)
        
        self.history_tree.pack(side='left', fill='both', expand=True, padx=10, pady=10)
        scrollbar.pack(side='right', fill='y', pady=10)
        
        # Refresh button
        ttk.Button(history_frame, text="Refresh", 
                  command=self.load_history).pack(pady=10)
        
        self.load_history()
    
    def setup_web_tab(self, notebook):
        """Setup web interface tab"""
        web_frame = ttk.Frame(notebook)
        notebook.add(web_frame, text="Web Interface")
        
        # Title
        tk.Label(web_frame, text="Web Server Control", 
                font=('Arial', 16, 'bold'), 
                bg='#2c3e50', fg='#ecf0f1').pack(pady=10)
        
        # Server controls
        control_frame = tk.Frame(web_frame, bg='#2c3e50')
        control_frame.pack(pady=20)
        
        ttk.Button(control_frame, text="Start Web Server", 
                  command=self.start_web_server).pack(pady=5)
        
        ttk.Button(control_frame, text="Stop Web Server", 
                  command=self.stop_web_server).pack(pady=5)
        
        # Status
        self.web_status = tk.Label(web_frame, text="Web Server: Stopped", 
                                  font=('Arial', 12), 
                                  bg='#2c3e50', fg='#e74c3c')
        self.web_status.pack(pady=10)
        
        # URL display
        self.url_label = tk.Label(web_frame, text="", 
                                 font=('Arial', 10), 
                                 bg='#2c3e50', fg='#3498db')
        self.url_label.pack(pady=5)
    
    def speak_text(self):
        """Convert text to speech and play"""
        text = self.text_input.get('1.0', tk.END).strip()
        if not text:
            messagebox.showwarning("Warning", "Please enter some text")
            return
        
        try:
            # Configure engine
            self.engine.setProperty('rate', self.speed_scale.get())
            self.engine.setProperty('voice', self.voices[self.voice_combo.current()].id)
            
            # Speak
            self.engine.say(text)
            self.engine.runAndWait()
            
            # Save to history
            self.db.save_conversion(text, self.voice_var.get(), self.speed_scale.get())
            self.update_status("Text spoken successfully")
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to speak text: {str(e)}")
    
    def save_audio(self):
        """Save speech as audio file"""
        text = self.text_input.get('1.0', tk.END).strip()
        if not text:
            messagebox.showwarning("Warning", "Please enter some text")
            return
        
        try:
            # Create temp file
            temp_dir = tempfile.gettempdir()
            filename = f"tts_output_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp3"
            filepath = os.path.join(temp_dir, filename)
            
            # Save audio
            self.engine.setProperty('rate', self.speed_scale.get())
            self.engine.setProperty('voice', self.voices[self.voice_combo.current()].id)
            self.engine.save_to_file(text, filepath)
            self.engine.runAndWait()
            
            # Save to database
            file_size = os.path.getsize(filepath)
            self.db.save_audio_file(filename, filepath, file_size)
            self.db.save_conversion(text, self.voice_var.get(), self.speed_scale.get(), filename)
            
            self.update_status(f"Audio saved as: {filename}")
            messagebox.showinfo("Success", f"Audio saved successfully!\nFile: {filename}")
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save audio: {str(e)}")
    
    def stop_audio(self):
        """Stop audio playback"""
        try:
            self.engine.stop()
            pygame.mixer.music.stop()
            self.update_status("Audio stopped")
        except:
            pass
    
    def clear_text(self):
        """Clear text input"""
        self.text_input.delete('1.0', tk.END)
        self.update_status("Text cleared")
    
    def load_history(self):
        """Load conversion history"""
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)
        
        history = self.db.get_history()
        for item in history:
            self.history_tree.insert('', 'end', values=item)
    
    def update_status(self, message):
        """Update status label"""
        self.status_label.config(text=message)
        self.root.after(5000, lambda: self.status_label.config(text="Ready"))
    
    def setup_web_server(self):
        """Setup Flask web server with embedded templates"""
        self.web_app = Flask(__name__)
        
        # Embedded HTML Templates
        MAIN_TEMPLATE = '''
        <!DOCTYPE html>
        <html>
        <head>
            <title>Advanced TTS Converter</title>
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <style>
                body { 
                    font-family: Arial, sans-serif; 
                    margin: 0; 
                    padding: 20px; 
                    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    min-height: 100vh;
                }
                .container { 
                    max-width: 800px; 
                    margin: 0 auto; 
                    background: white; 
                    padding: 30px; 
                    border-radius: 10px; 
                    box-shadow: 0 10px 30px rgba(0,0,0,0.2);
                }
                h1 { 
                    color: #333; 
                    text-align: center; 
                    margin-bottom: 30px;
                }
                .form-group { 
                    margin-bottom: 20px; 
                }
                label { 
                    display: block; 
                    margin-bottom: 5px; 
                    font-weight: bold;
                    color: #555;
                }
                textarea, select, input { 
                    width: 100%; 
                    padding: 10px; 
                    border: 2px solid #ddd; 
                    border-radius: 5px; 
                    font-size: 16px;
                }
                textarea { 
                    height: 150px; 
                    resize: vertical;
                }
                .btn { 
                    background: #4CAF50; 
                    color: white; 
                    padding: 12px 24px; 
                    border: none; 
                    border-radius: 5px; 
                    cursor: pointer; 
                    font-size: 16px; 
                    margin: 5px;
                    transition: background 0.3s;
                }
                .btn:hover { 
                    background: #45a049; 
                }
                .btn-danger { 
                    background: #f44336; 
                }
                .btn-danger:hover { 
                    background: #da190b; 
                }
                .controls { 
                    text-align: center; 
                    margin: 20px 0;
                }
                .status { 
                    padding: 10px; 
                    margin: 10px 0; 
                    border-radius: 5px; 
                    text-align: center;
                }
                .success { 
                    background: #d4edda; 
                    color: #155724; 
                    border: 1px solid #c3e6cb;
                }
                .error { 
                    background: #f8d7da; 
                    color: #721c24; 
                    border: 1px solid #f5c6cb;
                }
            </style>
        </head>
        <body>
            <div class="container">
                <h1>🎤 Advanced TTS Converter</h1>
                
                <form id="ttsForm">
                    <div class="form-group">
                        <label for="text">Enter Text:</label>
                        <textarea id="text" name="text" placeholder="Type your text here..." required></textarea>
                    </div>
                    
                    <div class="form-group">
                        <label for="voice">Select Voice:</label>
                        <select id="voice" name="voice">
                            {% for voice in voices %}
                            <option value="{{ loop.index0 }}">{{ voice.name }}</option>
                            {% endfor %}
                        </select>
                    </div>
                    
                    <div class="form-group">
                        <label for="speed">Speech Speed: <span id="speedValue">150</span></label>
                        <input type="range" id="speed" name="speed" min="50" max="300" value="150">
                    </div>
                    
                    <div class="controls">
                        <button type="button" class="btn" onclick="speakText()">🔊 Speak</button>
                        <button type="button" class="btn" onclick="saveAudio()">💾 Save as MP3</button>
                        <button type="button" class="btn btn-danger" onclick="stopAudio()">⏹️ Stop</button>
                    </div>
                </form>
                
                <div id="status"></div>
                
                <div style="margin-top: 30px; text-align: center;">
                    <h3>Recent Conversions</h3>
                    <div id="history"></div>
                </div>
            </div>

            <script>
                // Update speed value display
                document.getElementById('speed').addEventListener('input', function() {
                    document.getElementById('speedValue').textContent = this.value;
                });

                async function speakText() {
                    const formData = new FormData(document.getElementById('ttsForm'));
                    await fetch('/api/speak', {
                        method: 'POST',
                        body: formData
                    });
                    showStatus('Text spoken successfully!', 'success');
                }

                async function saveAudio() {
                    const formData = new FormData(document.getElementById('ttsForm'));
                    const response = await fetch('/api/save', {
                        method: 'POST',
                        body: formData
                    });
                    const result = await response.json();
                    if (result.success) {
                        showStatus('Audio saved successfully!', 'success');
                    } else {
                        showStatus('Error: ' + result.error, 'error');
                    }
                }

                async function stopAudio() {
                    await fetch('/api/stop');
                    showStatus('Audio stopped', 'success');
                }

                function showStatus(message, type) {
                    const statusDiv = document.getElementById('status');
                    statusDiv.innerHTML = `<div class="status ${type}">${message}</div>`;
                    setTimeout(() => statusDiv.innerHTML = '', 5000);
                }

                // Load history
                async function loadHistory() {
                    const response = await fetch('/api/history');
                    const history = await response.json();
                    const historyDiv = document.getElementById('history');
                    historyDiv.innerHTML = history.map(item => `
                        <div style="border: 1px solid #ddd; padding: 10px; margin: 5px; border-radius: 5px;">
                            <strong>${item.text.substring(0, 50)}...</strong><br>
                            <small>Voice: ${item.voice} | Speed: ${item.speed} | Date: ${item.date}</small>
                        </div>
                    `).join('');
                }

                loadHistory();
                setInterval(loadHistory, 10000); // Refresh every 10 seconds
            </script>
        </body>
        </html>
        '''
        
        @self.web_app.route('/')
        def index():
            return render_template_string(MAIN_TEMPLATE, voices=self.voices)
        
        @self.web_app.route('/api/speak', methods=['POST'])
        def api_speak():
            text = request.form.get('text')
            voice_index = int(request.form.get('voice', 0))
            speed = int(request.form.get('speed', 150))
            
            try:
                self.engine.setProperty('rate', speed)
                self.engine.setProperty('voice', self.voices[voice_index].id)
                self.engine.say(text)
                self.engine.runAndWait()
                
                self.db.save_conversion(text, self.voices[voice_index].name, speed)
                return jsonify({'success': True})
            except Exception as e:
                return jsonify({'success': False, 'error': str(e)})
        
        @self.web_app.route('/api/save', methods=['POST'])
        def api_save():
            text = request.form.get('text')
            voice_index = int(request.form.get('voice', 0))
            speed = int(request.form.get('speed', 150))
            
            try:
                temp_dir = tempfile.gettempdir()
                filename = f"tts_web_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp3"
                filepath = os.path.join(temp_dir, filename)
                
                self.engine.setProperty('rate', speed)
                self.engine.setProperty('voice', self.voices[voice_index].id)
                self.engine.save_to_file(text, filepath)
                self.engine.runAndWait()
                
                file_size = os.path.getsize(filepath)
                self.db.save_audio_file(filename, filepath, file_size)
                self.db.save_conversion(text, self.voices[voice_index].name, speed, filename)
                
                return jsonify({'success': True, 'filename': filename})
            except Exception as e:
                return jsonify({'success': False, 'error': str(e)})
        
        @self.web_app.route('/api/stop', methods=['POST'])
        def api_stop():
            self.engine.stop()
            return jsonify({'success': True})
        
        @self.web_app.route('/api/history')
        def api_history():
            history = self.db.get_history(limit=10)
            return jsonify([{
                'text': item[1],
                'voice': item[2],
                'speed': item[3],
                'file': item[4],
                'date': item[5]
            } for item in history])
    
    def start_web_server(self):
        """Start the web server"""
        if self.web_app:
            def run_server():
                self.web_app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
            
            server_thread = threading.Thread(target=run_server, daemon=True)
            server_thread.start()
            
            self.web_status.config(text="Web Server: Running on http://localhost:5000", fg='#2ecc71')
            self.url_label.config(text="Local: http://localhost:5000")
    
    def stop_web_server(self):
        """Stop the web server"""
        # Note: Flask development server doesn't have a clean shutdown
        self.web_status.config(text="Web Server: Stopped", fg='#e74c3c')
        self.url_label.config(text="")

def main():
    """Main function"""
    root = tk.Tk()
    app = TextToSpeechApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()