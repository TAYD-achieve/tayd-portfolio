import http.server, socketserver, urllib.parse, sqlite3, csv, threading

# ===== USERS & ADMIN =====
USERS = {
    'Abhishek': '11-A-1', 'Arjun': '11-A-2', 'Cherith Tej': '11-A-3',
    'Dheerendra Karthik': '11-A-4', 'Jaidheer': '11-A-5', 'Jaivanth': '11-A-6',
    'Prithvi Raj': '11-A-7', 'Thaneesh': '11-A-8', 'Yatheesh chowdari': '11-A-9',
    'Yogi Krishna': '11-A-10', 'Hema Kumar': '11-B-1', 'Joel': '11-B-2', 'Poojith': '1-B-3'
}
ADMIN_USERNAME = "Thaneesh"
ADMIN_PASSWORD = "11-A-1"
DB_FILE = "votes.db"
CSV_FILE = "voting_results.csv"

POSITIONS = {
    "Head Boy": ["Bilal Ahmed", "Poojith", "Charan Tej Reddy"],
    "Head Girl": ["Rishitha", "Saranya", "Gayatri"],
    "Deputy Head Boy": ["Deepak", "Sesidhar"],
    "Deputy Head Girl": ["a", "b", "c"]
}

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS voted_users (username TEXT PRIMARY KEY)")
    for position, candidates in POSITIONS.items():
        table = f"votes_{position.replace(' ', '_')}"
        c.execute(f"CREATE TABLE IF NOT EXISTS {table} (candidate TEXT PRIMARY KEY, count INTEGER)")
        for candidate in candidates:
            c.execute(f"INSERT OR IGNORE INTO {table} (candidate, count) VALUES (?, 0)", (candidate,))
    conn.commit()
    conn.close()

def has_voted(user):
    conn = sqlite3.connect(DB_FILE)
    voted = conn.execute("SELECT 1 FROM voted_users WHERE username = ?", (user,)).fetchone() is not None
    conn.close()
    return voted

def record_vote(user, form):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    for position in POSITIONS:
        sel = form.get(position.replace(' ', '_'))
        if sel:
            c.execute(f"UPDATE votes_{position.replace(' ', '_')} SET count = count + 1 WHERE candidate = ?", (sel,))
    c.execute("INSERT INTO voted_users (username) VALUES (?)", (user,))
    conn.commit()
    conn.close()

def get_all_results():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    out = {}
    for position in POSITIONS:
        rows = c.execute(f"SELECT candidate, count FROM votes_{position.replace(' ', '_')}").fetchall()
        out[position] = rows
    conn.close()
    return out

def reset_all_data():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM voted_users")
    for position, candidates in POSITIONS.items():
        table = f"votes_{position.replace(' ', '_')}"
        c.execute(f"DELETE FROM {table}")
        for candidate in candidates:
            c.execute(f"INSERT OR IGNORE INTO {table} (candidate, count) VALUES (?, 0)", (candidate,))
    conn.commit()
    conn.close()

def export_csv():
    with open(CSV_FILE, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(["Position", "Candidate", "Votes"])
        for pos, data in get_all_results().items():
            for cand, cnt in data:
                w.writerow([pos, cand, cnt])

STYLE = """<style>body{font-family:Arial;text-align:center;padding:40px;}form{display:inline-block;padding:20px;background:#f9f9f9;border-radius:10px;}input,button{margin:10px;padding:10px;width:220px;}button{background:#007bff;color:white;border:none;border-radius:5px;cursor:pointer;}button:hover{background:#0056b3;}fieldset{margin:15px 0;padding:15px;border-radius:8px;border:1px solid #ccc;text-align:left;}legend{font-weight:bold;}.radio-group{display:flex;gap:30px;padding-left:20px;}.radio-group label{display:flex;align-items:center;gap:8px;font-size:16px;}</style>"""

def login_page(error=""):
    return f"<html><head>{STYLE}</head><body><h2>Login</h2><form method='POST'><input name='username' placeholder='Username' required><br><input type='password' name='password' placeholder='Password' required><br><button>Login</button></form>{f'<p style=color:red>{error}</p>' if error else ''}<a href='/admin'>Admin Login</a></body></html>"

def vote_page(user):
    if has_voted(user):
        return f"<html><head>{STYLE}</head><body><h2>{user}, you have already voted.</h2><a href='/'>Logout</a></body></html>"
    html = f"<html><head>{STYLE}</head><body><h2>Welcome {user}</h2><form method='POST'><input type='hidden' name='user' value='{user}'>"
    for pos, candidates in POSITIONS.items():
        html += f"<fieldset><legend>{pos}</legend><div class='radio-group'>"
        for c in candidates:
            html += f"<label><input type='radio' name='{pos.replace(' ', '_')}' value='{c}' required> {c}</label>"
        html += "</div></fieldset>"
    html += "<button>Submit Vote</button></form><a href='/'>Logout</a></body></html>"
    return html

def admin_login_page(error=""):
    return f"<html><head>{STYLE}</head><body><h2>Admin Login</h2><form method='POST' action='/admin'><input name='admin_user' placeholder='Admin Username'><br><input type='password' name='admin_pass' placeholder='Admin Password'><br><button>Login</button></form>{f'<p style=color:red>{error}</p>' if error else ''}<a href='/'>Back</a></body></html>"

def results_page():
    html = f"<html><head>{STYLE}</head><body><h2>Voting Results</h2>"
    for pos, data in get_all_results().items():
        html += f"<h3>{pos}</h3><ul style='list-style:none;'>"
        for cand, cnt in data:
            html += f"<li><b>{cand}</b>: {cnt}</li>"
        html += "</ul>"
    html += "<form method='POST' action='/download'><button>Download CSV</button></form><form method='POST' action='/reset'><button style='background:red;'>Reset All Data</button></form><a href='/'>Logout</a></body></html>"
    return html

def download_success():
    return f"<html><head>{STYLE}</head><body><h2>CSV Saved as {CSV_FILE}</h2><a href='/admin'>Back to admin</a></body></html>"

class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/admin":
            self.respond(admin_login_page())
        else:
            self.respond(login_page())

    def do_POST(self):
        length = int(self.headers['Content-Length'])
        data = urllib.parse.parse_qs(self.rfile.read(length).decode())
        if self.path == "/admin":
            u, p = data.get("admin_user",[""])[0], data.get("admin_pass",[""])[0]
            if u == ADMIN_USERNAME and p == ADMIN_PASSWORD:
                self.respond(results_page())
            else:
                self.respond(admin_login_page("Invalid credentials"), 403)
        elif self.path == "/reset":
            reset_all_data()
            self.respond(results_page())
        elif self.path == "/download":
            export_csv()
            self.respond(download_success())
        elif "user" in data:
            u = data["user"][0]
            if not has_voted(u):
                record_vote(u, {k:v[0] for k,v in data.items()})
            self.respond(vote_page(u))
        else:
            u, p = data.get("username",[""])[0], data.get("password",[""])[0]
            if USERS.get(u) == p:
                self.respond(vote_page(u))
            else:
                self.respond(login_page("Invalid credentials"), 403)

    def respond(self, html, status=200):
        self.send_response(status); self.send_header("Content-Type","text/html"); self.end_headers()
        self.wfile.write(html.encode())

def main():
    init_db()
    PORT = 8080
    HandlerClass = Handler
    httpd = socketserver.TCPServer(("0.0.0.0", PORT), HandlerClass)
    print(f"✅ Voting server is live! Open in browser: http://localhost:{PORT}")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    httpd.serve_forever()

if __name__ == "__main__":
    main()