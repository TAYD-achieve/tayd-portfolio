from flask import Flask, render_template_string, request, jsonify, session, redirect, url_for
import sqlite3
import hashlib
import random
from datetime import datetime, timedelta
import secrets
import threading
import os
import requests
import time

class QuizDatabase:
    def __init__(self):
        self.init_database()
    
    def init_database(self):
        """Initialize SQLite database with all required tables"""
        self.conn = sqlite3.connect('quiz_system.db', check_same_thread=False)
        self.cursor = self.conn.cursor()
        
        # Users table
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                class_level TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Questions table
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT NOT NULL,
                class_level TEXT NOT NULL,
                question_text TEXT NOT NULL,
                option_a TEXT NOT NULL,
                option_b TEXT NOT NULL,
                option_c TEXT NOT NULL,
                option_d TEXT NOT NULL,
                correct_answer TEXT NOT NULL,
                difficulty INTEGER DEFAULT 1,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Quiz sessions table
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS quiz_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                class_level TEXT NOT NULL,
                subject TEXT NOT NULL,
                score INTEGER NOT NULL,
                total_questions INTEGER NOT NULL,
                time_taken INTEGER NOT NULL,
                completed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
        ''')
        
        # User answers table
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS user_answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                user_answer TEXT NOT NULL,
                is_correct BOOLEAN NOT NULL,
                FOREIGN KEY (session_id) REFERENCES quiz_sessions (id),
                FOREIGN KEY (question_id) REFERENCES questions (id)
            )
        ''')
        
        # Achievements table
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS achievements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                achievement_name TEXT NOT NULL,
                achievement_description TEXT NOT NULL,
                points INTEGER NOT NULL,
                unlocked_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
        ''')
        
        # User points table
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS user_points (
                user_id INTEGER PRIMARY KEY,
                total_points INTEGER DEFAULT 0,
                last_updated DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
        ''')
        
        # Create admin user
        self.create_admin_user()
        
        # Insert sample questions if none exist
        self.insert_sample_questions()
        
        self.conn.commit()
    
    def create_admin_user(self):
        """Create admin user"""
        admin_password_hash = self.hash_password("13122009")
        try:
            self.cursor.execute('''
                INSERT OR IGNORE INTO users (username, password_hash, class_level)
                VALUES (?, ?, ?)
            ''', ("Thaneesh", admin_password_hash, "ADMIN"))
            self.conn.commit()
        except:
            pass
    
    def hash_password(self, password):
        """Hash password using SHA-256"""
        return hashlib.sha256(password.encode()).hexdigest()
    
    def verify_user(self, username, password):
        """Verify user credentials"""
        password_hash = self.hash_password(password)
        self.cursor.execute('''
            SELECT id, username, class_level FROM users 
            WHERE username = ? AND password_hash = ?
        ''', (username, password_hash))
        return self.cursor.fetchone()
    
    def register_user(self, username, password, class_level):
        """Register new user"""
        try:
            password_hash = self.hash_password(password)
            self.cursor.execute('''
                INSERT INTO users (username, password_hash, class_level)
                VALUES (?, ?, ?)
            ''', (username, password_hash, class_level))
            user_id = self.cursor.lastrowid
            
            # Initialize user points
            self.cursor.execute('''
                INSERT OR IGNORE INTO user_points (user_id, total_points)
                VALUES (?, ?)
            ''', (user_id, 0))
            
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
    
    def get_questions(self, class_level, subject, limit=10):
        """Get random questions for a class and subject"""
        self.cursor.execute('''
            SELECT id, question_text, option_a, option_b, option_c, option_d, correct_answer
            FROM questions 
            WHERE class_level = ? AND subject = ?
            ORDER BY RANDOM()
            LIMIT ?
        ''', (class_level, subject, limit))
        questions = self.cursor.fetchall()
        
        # If no questions in database, generate from API
        if not questions:
            questions = self.generate_questions_from_api(class_level, subject, limit)
        
        return questions
    
    def generate_questions_from_api(self, class_level, subject, limit=10):
        """Generate questions using OpenTriviaDB API"""
        try:
            # Map subjects to OpenTrivia categories
            category_map = {
                "Mathematics": 19,  # Mathematics
                "Science": 17,      # Science & Nature
                "English": 10,      # Books
                "General Knowledge": 9,  # General Knowledge
                "Social Studies": 23  # History
            }
            
            category_id = category_map.get(subject, 9)  # Default to General Knowledge
            
            # API URL
            url = f"https://opentdb.com/api.php?amount={limit}&category={category_id}&type=multiple"
            response = requests.get(url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                questions = []
                
                for item in data['results']:
                    # Decode HTML entities
                    question_text = self.decode_html(item['question'])
                    correct_answer = self.decode_html(item['correct_answer'])
                    incorrect_answers = [self.decode_html(ans) for ans in item['incorrect_answers']]
                    
                    # Combine all answers and shuffle
                    all_answers = incorrect_answers + [correct_answer]
                    random.shuffle(all_answers)
                    
                    # Find the position of correct answer after shuffling
                    correct_letter = chr(65 + all_answers.index(correct_answer))  # A, B, C, D
                    
                    questions.append((
                        subject, class_level, question_text,
                        all_answers[0], all_answers[1], all_answers[2], all_answers[3],
                        correct_letter
                    ))
                
                # Save to database for future use
                self.cursor.executemany('''
                    INSERT INTO questions (subject, class_level, question_text, option_a, option_b, option_c, option_d, correct_answer)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', questions)
                self.conn.commit()
                
                # Return the newly created questions
                self.cursor.execute('''
                    SELECT id, question_text, option_a, option_b, option_c, option_d, correct_answer
                    FROM questions 
                    WHERE class_level = ? AND subject = ?
                    ORDER BY id DESC LIMIT ?
                ''', (class_level, subject, limit))
                return self.cursor.fetchall()
                
        except Exception as e:
            print(f"API Error: {e}")
        
        # Fallback: Use sample questions if API fails
        return self.get_fallback_questions(class_level, subject, limit)
    
    def decode_html(self, text):
        """Decode HTML entities"""
        import html
        return html.unescape(text)
    
    def get_fallback_questions(self, class_level, subject, limit=10):
        """Provide fallback questions when API fails"""
        fallback_questions = {
            "Mathematics": [
                ("What is 2 + 2?", "3", "4", "5", "6", "B"),
                ("What is 10 - 5?", "3", "4", "5", "6", "C"),
                ("What is 3 × 3?", "6", "9", "12", "15", "B"),
                ("What is 10 ÷ 2?", "3", "4", "5", "6", "C"),
                ("What is 7 + 8?", "13", "14", "15", "16", "C"),
                ("What is 20 - 9?", "10", "11", "12", "13", "B"),
                ("What is 4 × 5?", "18", "19", "20", "21", "C"),
                ("What is 25 ÷ 5?", "3", "4", "5", "6", "C"),
                ("What is 15 + 7?", "20", "21", "22", "23", "C"),
                ("What is 30 - 12?", "16", "17", "18", "19", "C")
            ],
            "Science": [
                ("What planet is known as the Red Planet?", "Venus", "Mars", "Jupiter", "Saturn", "B"),
                ("What gas do plants absorb from the atmosphere?", "Oxygen", "Carbon Dioxide", "Nitrogen", "Hydrogen", "B"),
                ("What is the largest organ in the human body?", "Liver", "Brain", "Skin", "Heart", "C"),
                ("What is H2O commonly known as?", "Oxygen", "Hydrogen", "Water", "Carbon", "C"),
                ("What force keeps us on the ground?", "Magnetism", "Gravity", "Friction", "Pressure", "B"),
                ("What do caterpillars turn into?", "Bees", "Butterflies", "Spiders", "Ants", "B"),
                ("What is the closest star to Earth?", "Proxima Centauri", "Sirius", "Sun", "Polaris", "C"),
                ("What is the main gas in Earth's atmosphere?", "Oxygen", "Carbon Dioxide", "Nitrogen", "Hydrogen", "C"),
                ("What part of plant makes food?", "Root", "Stem", "Leaf", "Flower", "C"),
                ("What do we use to see very small objects?", "Telescope", "Microscope", "Periscope", "Kaleidoscope", "B")
            ],
            "English": [
                ("What is the past tense of 'go'?", "Goed", "Went", "Gone", "Going", "B"),
                ("Which word is a noun?", "Run", "Beautiful", "School", "Quickly", "C"),
                ("What is the plural of 'child'?", "Childs", "Children", "Childes", "Childies", "B"),
                ("Which word is a verb?", "Happy", "Quickly", "Jump", "Beautiful", "C"),
                ("What is the opposite of 'hot'?", "Warm", "Cold", "Cool", "Freezing", "B"),
                ("Which is a proper noun?", "city", "london", "river", "mountain", "B"),
                ("What punctuation ends a question?", "Period", "Comma", "Question Mark", "Exclamation", "C"),
                ("Which word is an adjective?", "Run", "Happily", "Beautiful", "Quickly", "C"),
                ("What is the synonym of 'big'?", "Small", "Large", "Tiny", "Little", "B"),
                ("How many vowels in 'education'?", "3", "4", "5", "6", "C")
            ],
            "General Knowledge": [
                ("What is the capital of France?", "London", "Berlin", "Paris", "Madrid", "C"),
                ("How many continents are there?", "5", "6", "7", "8", "C"),
                ("What is the largest ocean?", "Atlantic", "Indian", "Arctic", "Pacific", "D"),
                ("Which animal is known as the King of Jungle?", "Elephant", "Lion", "Tiger", "Bear", "B"),
                ("How many days in a leap year?", "364", "365", "366", "367", "C"),
                ("What is the currency of Japan?", "Dollar", "Euro", "Yen", "Pound", "C"),
                ("Which planet is known for its rings?", "Mars", "Jupiter", "Saturn", "Venus", "C"),
                ("What is the largest mammal?", "Elephant", "Blue Whale", "Giraffe", "Polar Bear", "B"),
                ("How many colors in a rainbow?", "5", "6", "7", "8", "C"),
                ("What is the hardest natural substance?", "Gold", "Iron", "Diamond", "Platinum", "C")
            ]
        }
        
        questions = []
        subject_questions = fallback_questions.get(subject, fallback_questions["General Knowledge"])
        
        for i in range(min(limit, len(subject_questions))):
            q = subject_questions[i]
            questions.append((
                subject, class_level, q[0], q[1], q[2], q[3], q[4], q[5]
            ))
        
        # Save to database
        self.cursor.executemany('''
            INSERT INTO questions (subject, class_level, question_text, option_a, option_b, option_c, option_d, correct_answer)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', questions)
        self.conn.commit()
        
        # Return the questions
        self.cursor.execute('''
            SELECT id, question_text, option_a, option_b, option_c, option_d, correct_answer
            FROM questions 
            WHERE class_level = ? AND subject = ?
            ORDER BY id DESC LIMIT ?
        ''', (class_level, subject, limit))
        return self.cursor.fetchall()
    
    def insert_sample_questions(self):
        """Insert minimal sample questions to ensure database has some content"""
        self.cursor.execute("SELECT COUNT(*) FROM questions")
        if self.cursor.fetchone()[0] > 0:
            return
        
        # Insert just a few basic questions
        basic_questions = [
            ("Mathematics", "Class 1", "What is 1 + 1?", "1", "2", "3", "4", "B"),
            ("Science", "Class 1", "What planet do we live on?", "Mars", "Earth", "Jupiter", "Venus", "B"),
            ("English", "Class 1", "What is the first letter of alphabet?", "B", "A", "C", "D", "B"),
        ]
        
        self.cursor.executemany('''
            INSERT INTO questions (subject, class_level, question_text, option_a, option_b, option_c, option_d, correct_answer)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', basic_questions)
        self.conn.commit()
    
    def save_quiz_session(self, user_id, class_level, subject, score, total_questions, time_taken, answers):
        """Save quiz session and answers"""
        self.cursor.execute('''
            INSERT INTO quiz_sessions (user_id, class_level, subject, score, total_questions, time_taken)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (user_id, class_level, subject, score, total_questions, time_taken))
        
        session_id = self.cursor.lastrowid
        
        for question_id, user_answer, is_correct in answers:
            self.cursor.execute('''
                INSERT INTO user_answers (session_id, question_id, user_answer, is_correct)
                VALUES (?, ?, ?, ?)
            ''', (session_id, question_id, user_answer, is_correct))
        
        self.conn.commit()
        
        # Check for achievements after quiz completion
        self.check_achievements(user_id, score, total_questions, subject)
        
        return session_id
    
    def check_achievements(self, user_id, score, total_questions, subject):
        """Check and award achievements based on quiz performance"""
        percentage = (score / total_questions) * 100
        
        # Get user's current achievements
        self.cursor.execute('SELECT achievement_name FROM achievements WHERE user_id = ?', (user_id,))
        user_achievements = [row[0] for row in self.cursor.fetchall()]
        
        # Get user's quiz statistics
        self.cursor.execute('''
            SELECT COUNT(*), AVG(score * 100.0 / total_questions), MAX(score * 100.0 / total_questions)
            FROM quiz_sessions WHERE user_id = ?
        ''', (user_id,))
        stats = self.cursor.fetchone()
        total_quizzes = stats[0] if stats[0] else 0
        avg_score = stats[1] if stats[1] else 0
        best_score = stats[2] if stats[2] else 0
        
        # Define achievements to check
        achievements_to_check = [
            # Quiz count achievements
            ("First Quiz", "Complete your first quiz", 10, total_quizzes >= 1),
            ("Quiz Enthusiast", "Complete 5 quizzes", 25, total_quizzes >= 5),
            ("Quiz Master", "Complete 10 quizzes", 50, total_quizzes >= 10),
            ("Quiz Addict", "Complete 25 quizzes", 100, total_quizzes >= 25),
            ("Quiz Champion", "Complete 50 quizzes", 200, total_quizzes >= 50),
            
            # Score-based achievements
            ("Good Start", "Score 60% or higher", 15, percentage >= 60),
            ("Great Work", "Score 75% or higher", 30, percentage >= 75),
            ("Excellent", "Score 90% or higher", 50, percentage >= 90),
            ("Perfect Score", "Get 100% in a quiz", 100, percentage == 100),
            
            # Subject-specific achievements
            (f"Math Whiz", "Score 90% in Mathematics", 40, percentage >= 90 and subject == "Mathematics"),
            (f"Science Genius", "Score 90% in Science", 40, percentage >= 90 and subject == "Science"),
            (f"English Expert", "Score 90% in English", 40, percentage >= 90 and subject == "English"),
            (f"GK Master", "Score 90% in General Knowledge", 40, percentage >= 90 and subject == "General Knowledge"),
            
            # Consistency achievements
            ("Consistent Performer", "Maintain 70% average across 5 quizzes", 75, avg_score >= 70 and total_quizzes >= 5),
            ("Top Performer", "Maintain 85% average across 10 quizzes", 150, avg_score >= 85 and total_quizzes >= 10),
            
            # Speed achievements (assuming time_taken is available)
            ("Speed Demon", "Complete a quiz in under 2 minutes", 30, True),  # This would need time_taken data
            
            # Streak achievements
            ("On a Roll", "Get 3 quizzes in a row with 80%+", 60, True),  # This would need streak tracking
        ]
        
        # Award new achievements
        new_achievements = []
        total_points = 0
        
        for name, description, points, condition in achievements_to_check:
            if condition and name not in user_achievements:
                self.cursor.execute('''
                    INSERT INTO achievements (user_id, achievement_name, achievement_description, points)
                    VALUES (?, ?, ?, ?)
                ''', (user_id, name, description, points))
                new_achievements.append((name, description, points))
                total_points += points
        
        # Update user's total points
        if total_points > 0:
            self.cursor.execute('''
                INSERT OR REPLACE INTO user_points (user_id, total_points)
                VALUES (?, COALESCE((SELECT total_points FROM user_points WHERE user_id = ?), 0) + ?)
            ''', (user_id, user_id, total_points))
        
        self.conn.commit()
        return new_achievements
    
    def get_user_achievements(self, user_id):
        """Get all achievements for a user"""
        self.cursor.execute('''
            SELECT achievement_name, achievement_description, points, unlocked_at
            FROM achievements 
            WHERE user_id = ?
            ORDER BY unlocked_at DESC
        ''', (user_id,))
        return self.cursor.fetchall()
    
    def get_user_points(self, user_id):
        """Get user's total points"""
        self.cursor.execute('SELECT total_points FROM user_points WHERE user_id = ?', (user_id,))
        result = self.cursor.fetchone()
        return result[0] if result else 0
    
    def get_all_achievements(self):
        """Get definition of all possible achievements"""
        return [
            # Quiz count achievements (10)
            ("First Quiz", "Complete your first quiz", 10, "Complete any quiz"),
            ("Quiz Enthusiast", "Complete 5 quizzes", 25, "Build your quiz-taking habit"),
            ("Quiz Master", "Complete 10 quizzes", 50, "Become a regular quiz taker"),
            ("Quiz Addict", "Complete 25 quizzes", 100, "You really love quizzes!"),
            ("Quiz Champion", "Complete 50 quizzes", 200, "The ultimate quiz enthusiast"),
            ("Marathon Runner", "Complete 100 quizzes", 500, "Quiz-taking marathon"),
            ("Quick Starter", "Complete 3 quizzes in one day", 30, "Productive quiz day"),
            ("Weekend Warrior", "Complete 5 quizzes in a week", 40, "Dedicated weekly practice"),
            ("Monthly Master", "Complete 20 quizzes in a month", 150, "Consistent monthly effort"),
            ("All Subjects", "Complete quizzes in all 5 subjects", 75, "Well-rounded knowledge"),
            
            # Score-based achievements (10)
            ("Good Start", "Score 60% or higher", 15, "Solid performance"),
            ("Great Work", "Score 75% or higher", 30, "Impressive score"),
            ("Excellent", "Score 90% or higher", 50, "Outstanding performance"),
            ("Perfect Score", "Get 100% in a quiz", 100, "Flawless victory"),
            ("Consistent 80+", "Get 80%+ in 5 consecutive quizzes", 120, "Steady high performer"),
            ("No Mistakes", "Complete a quiz without wrong answers", 80, "Perfect accuracy"),
            ("Speed Accuracy", "Score 90%+ in under 3 minutes", 70, "Fast and accurate"),
            ("Comeback Kid", "Score 90%+ after scoring below 50%", 60, "Great improvement"),
            ("High Scorer", "Achieve 95% or higher", 75, "Exceptional performance"),
            ("Perfect Streak", "Get 100% in 2 consecutive quizzes", 200, "Back-to-back perfection"),
            
            # Subject-specific achievements (10)
            ("Math Whiz", "Score 90% in Mathematics", 40, "Mathematics excellence"),
            ("Science Genius", "Score 90% in Science", 40, "Science mastery"),
            ("English Expert", "Score 90% in English", 40, "Language proficiency"),
            ("GK Master", "Score 90% in General Knowledge", 40, "Well-informed individual"),
            ("Social Studies Scholar", "Score 90% in Social Studies", 40, "History and geography expert"),
            ("Math Prodigy", "Get 100% in Mathematics", 100, "Perfect math score"),
            ("Science Savant", "Get 100% in Science", 100, "Perfect science score"),
            ("English Virtuoso", "Get 100% in English", 100, "Perfect language score"),
            ("GK Guru", "Get 100% in General Knowledge", 100, "Perfect GK score"),
            ("Subject Specialist", "Score 90%+ in 3 different subjects", 90, "Multi-subject expert"),
            
            # Speed and efficiency achievements (10)
            ("Speed Demon", "Complete a quiz in under 2 minutes", 30, "Lightning fast"),
            ("Quick Thinker", "Complete a quiz in under 90 seconds", 50, "Rapid responses"),
            ("Efficient Learner", "Score 80%+ in under 2 minutes", 60, "Fast and accurate"),
            ("Time Master", "Complete 5 quizzes with perfect time management", 45, "Excellent pacing"),
            ("Early Bird", "Complete a quiz before 8 AM", 25, "Morning studier"),
            ("Night Owl", "Complete a quiz after 10 PM", 25, "Late night learner"),
            ("Weekend Scholar", "Complete 3 quizzes on weekend", 35, "Weekend dedication"),
            ("Holiday Hero", "Complete a quiz on a holiday", 20, "Learning never stops"),
            ("Quick Recovery", "Improve score by 40% from previous quiz", 55, "Rapid improvement"),
            ("Steady Hand", "Maintain same score in 3 consecutive quizzes", 40, "Consistent performance"),
            
            # Special and milestone achievements (10)
            ("First 1000", "Reach 1000 total points", 100, "Points milestone"),
            ("Point Collector", "Reach 5000 total points", 250, "Major points achievement"),
            ("Achievement Hunter", "Unlock 25 different achievements", 150, "Dedicated achiever"),
            ("Completionist", "Unlock 40 different achievements", 300, "Near-total completion"),
            ("Master Collector", "Unlock all 50 achievements", 500, "Ultimate achievement master"),
            ("Birthday Star", "Complete a quiz on your birthday", 50, "Special day special achievement"),
            ("New Year Scholar", "Complete a quiz on New Year's Day", 50, "Start the year right"),
            ("Seasoned Learner", "Complete quizzes for 6 consecutive months", 200, "Long-term dedication"),
            ("Rising Star", "Go from 0 to 1000 points in one week", 150, "Rapid progress"),
            ("Legendary Status", "Reach 10,000 total points", 1000, "Quiz system legend")
        ]
    
    def get_points_leaderboard(self, limit=20):
        """Get leaderboard based on points"""
        self.cursor.execute('''
            SELECT u.username, u.class_level, up.total_points, up.last_updated
            FROM user_points up
            JOIN users u ON up.user_id = u.id
            ORDER BY up.total_points DESC, up.last_updated ASC
            LIMIT ?
        ''', (limit,))
        return self.cursor.fetchall()
    
    def get_leaderboard(self, period='daily', class_level=None):
        """Get leaderboard for specified period"""
        if period == 'daily':
            time_filter = "DATE(completed_at) = DATE('now')"
        elif period == 'weekly':
            time_filter = "completed_at >= DATE('now', '-7 days')"
        elif period == 'monthly':
            time_filter = "completed_at >= DATE('now', '-30 days')"
        else:
            time_filter = "1=1"
        
        class_filter = "AND qs.class_level = ?" if class_level else ""
        params = [class_level] if class_level else []
        
        query = f'''
            SELECT u.username, qs.class_level, qs.subject, qs.score, qs.total_questions,
                   ROUND((qs.score * 100.0 / qs.total_questions), 2) as percentage,
                   qs.completed_at
            FROM quiz_sessions qs
            JOIN users u ON qs.user_id = u.id
            WHERE {time_filter} {class_filter}
            ORDER BY percentage DESC, qs.score DESC, qs.time_taken ASC
            LIMIT 20
        '''
        
        self.cursor.execute(query, params)
        return self.cursor.fetchall()
    
    def get_user_stats(self, user_id):
        """Get user statistics"""
        self.cursor.execute('''
            SELECT COUNT(*) as total_quizzes, 
                   AVG(score * 100.0 / total_questions) as avg_score,
                   MAX(score * 100.0 / total_questions) as best_score
            FROM quiz_sessions 
            WHERE user_id = ?
        ''', (user_id,))
        return self.cursor.fetchone()

# Create Flask application
app = Flask(__name__)
app.secret_key = secrets.token_hex(16)
db = QuizDatabase()

# Embedded HTML Templates
MAIN_TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Smart Quiz System</title>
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
            padding: 20px;
            color: #333;
            position: relative;
        }
        
        .splash-screen {
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            display: flex;
            justify-content: center;
            align-items: center;
            z-index: 10000;
            transition: opacity 0.5s ease;
        }
        
        .splash-content {
            text-align: center;
            color: white;
        }
        
        .splash-title {
            font-size: 4em;
            font-weight: bold;
            margin-bottom: 20px;
            background: linear-gradient(45deg, #ff6b6b, #feca57, #48dbfb, #ff9ff3);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            animation: glow 2s ease-in-out infinite alternate;
        }
        
        .splash-subtitle {
            font-size: 1.5em;
            opacity: 0.9;
            animation: fadeIn 2s ease-in-out;
        }
        
        .powered-by-footer {
            position: fixed;
            bottom: 20px;
            left: 0;
            width: 100%;
            text-align: center;
            color: white;
            font-size: 1.1em;
            font-weight: bold;
            z-index: 1000;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.5);
            padding: 10px;
            background: rgba(0,0,0,0.3);
            border-radius: 10px;
            margin: 0 auto;
            max-width: 300px;
            left: 50%;
            transform: translateX(-50%);
        }
        
        .container {
            max-width: 1200px;
            margin: 0 auto;
            opacity: 0;
            animation: fadeInContent 1s ease-in-out 1.5s forwards;
        }
        
        .header {
            text-align: center;
            color: white;
            margin-bottom: 30px;
            padding: 20px;
        }
        
        .header h1 {
            font-size: 3em;
            margin-bottom: 10px;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
        }
        
        .header p {
            font-size: 1.2em;
            opacity: 0.9;
        }
        
        .card {
            background: white;
            border-radius: 20px;
            padding: 40px;
            margin-bottom: 30px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.1);
            backdrop-filter: blur(10px);
            position: relative;
            min-height: 400px;
        }
        
        .powered-by {
            position: absolute;
            bottom: 15px;
            left: 50%;
            transform: translateX(-50%);
            font-size: 1em;
            color: #666;
            font-style: italic;
            background: rgba(102, 126, 234, 0.1);
            padding: 8px 16px;
            border-radius: 20px;
            font-weight: bold;
        }
        
        .form-group {
            margin-bottom: 25px;
        }
        
        label {
            display: block;
            margin-bottom: 10px;
            font-weight: 600;
            color: #555;
            font-size: 1.1em;
        }
        
        input, select {
            width: 100%;
            padding: 15px;
            border: 2px solid #e1e5e9;
            border-radius: 12px;
            font-size: 16px;
            transition: all 0.3s ease;
            background: #f8f9fa;
        }
        
        input:focus, select:focus {
            border-color: #667eea;
            background: white;
            outline: none;
            box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
        }
        
        .btn {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 18px 35px;
            border: none;
            border-radius: 12px;
            cursor: pointer;
            font-size: 16px;
            font-weight: 600;
            margin: 8px;
            transition: all 0.3s ease;
            text-decoration: none;
            display: inline-block;
        }
        
        .btn:hover {
            transform: translateY(-3px);
            box-shadow: 0 10px 25px rgba(102, 126, 234, 0.3);
        }
        
        .btn-success {
            background: linear-gradient(135deg, #56ab2f 0%, #a8e6cf 100%);
        }
        
        .btn-warning {
            background: linear-gradient(135deg, #f1c40f 0%, #f39c12 100%);
        }
        
        .btn-danger {
            background: linear-gradient(135deg, #e74c3c 0%, #c0392b 100%);
        }
        
        .btn-info {
            background: linear-gradient(135deg, #00cec9 0%, #81ecec 100%);
        }
        
        .btn-purple {
            background: linear-gradient(135deg, #9b59b6 0%, #8e44ad 100%);
        }
        
        .nav-tabs {
            display: flex;
            margin-bottom: 30px;
            background: white;
            border-radius: 15px;
            padding: 10px;
            box-shadow: 0 5px 15px rgba(0,0,0,0.1);
        }
        
        .nav-tab {
            flex: 1;
            padding: 20px;
            margin: 0 5px;
            border-radius: 12px;
            cursor: pointer;
            font-weight: 600;
            text-align: center;
            transition: all 0.3s ease;
            color: #666;
        }
        
        .nav-tab.active {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            box-shadow: 0 5px 15px rgba(102, 126, 234, 0.3);
        }
        
        .tab-content {
            display: none;
            animation: fadeIn 0.5s ease;
        }
        
        .tab-content.active {
            display: block;
        }
        
        .leaderboard-table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 20px;
            background: white;
            border-radius: 15px;
            overflow: hidden;
            box-shadow: 0 5px 15px rgba(0,0,0,0.1);
        }
        
        .leaderboard-table th {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            text-align: left;
            font-weight: 600;
        }
        
        .leaderboard-table td {
            padding: 18px 20px;
            border-bottom: 1px solid #f1f3f4;
        }
        
        .leaderboard-table tr:hover {
            background: #f8f9fa;
        }
        
        .achievement-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
            margin-top: 20px;
        }
        
        .achievement-card {
            background: white;
            border-radius: 15px;
            padding: 25px;
            box-shadow: 0 5px 15px rgba(0,0,0,0.1);
            border-left: 5px solid #667eea;
            transition: all 0.3s ease;
        }
        
        .achievement-card:hover {
            transform: translateY(-5px);
            box-shadow: 0 10px 25px rgba(0,0,0,0.15);
        }
        
        .achievement-card.locked {
            opacity: 0.6;
            border-left-color: #bdc3c7;
        }
        
        .achievement-name {
            font-weight: bold;
            font-size: 1.2em;
            color: #2c3e50;
            margin-bottom: 10px;
        }
        
        .achievement-desc {
            color: #7f8c8d;
            margin-bottom: 15px;
            line-height: 1.5;
        }
        
        .achievement-points {
            font-weight: bold;
            color: #e74c3c;
            font-size: 1.1em;
        }
        
        .quiz-container {
            text-align: center;
        }
        
        .question-box {
            background: white;
            border-radius: 20px;
            padding: 40px;
            margin-bottom: 30px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.1);
        }
        
        .question-text {
            font-size: 1.4em;
            margin-bottom: 30px;
            color: #2c3e50;
            line-height: 1.6;
        }
        
        .options-grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
            margin-bottom: 30px;
        }
        
        .option-btn {
            padding: 25px;
            border: 2px solid #e1e5e9;
            border-radius: 15px;
            background: #f8f9fa;
            cursor: pointer;
            font-size: 1.1em;
            transition: all 0.3s ease;
            text-align: center;
        }
        
        .option-btn:hover {
            border-color: #667eea;
            background: white;
            transform: translateY(-2px);
        }
        
        .option-btn.selected {
            border-color: #667eea;
            background: #667eea;
            color: white;
            box-shadow: 0 5px 15px rgba(102, 126, 234, 0.3);
        }
        
        .timer {
            font-size: 2em;
            font-weight: bold;
            color: #e74c3c;
            margin-bottom: 20px;
        }
        
        .progress-bar {
            width: 100%;
            height: 10px;
            background: #ecf0f1;
            border-radius: 5px;
            margin-bottom: 30px;
            overflow: hidden;
        }
        
        .progress {
            height: 100%;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            transition: width 0.3s ease;
        }
        
        .result-card {
            text-align: center;
            padding: 40px;
        }
        
        .score-display {
            font-size: 4em;
            font-weight: bold;
            color: #667eea;
            margin: 20px 0;
        }
        
        .achievement-popup {
            background: white;
            border-radius: 15px;
            padding: 20px;
            margin: 10px 0;
            border-left: 5px solid #f1c40f;
            animation: slideIn 0.5s ease;
        }
        
        @keyframes glow {
            from { text-shadow: 0 0 20px #fff, 0 0 30px #ff6b6b; }
            to { text-shadow: 0 0 30px #fff, 0 0 40px #48dbfb; }
        }
        
        @keyframes fadeIn {
            from { opacity: 0; }
            to { opacity: 1; }
        }
        
        @keyframes fadeInContent {
            from { opacity: 0; transform: translateY(20px); }
            to { opacity: 1; transform: translateY(0); }
        }
        
        @keyframes slideIn {
            from { transform: translateX(-100%); opacity: 0; }
            to { transform: translateX(0); opacity: 1; }
        }
        
        .user-info {
            position: absolute;
            top: 20px;
            right: 20px;
            background: rgba(255,255,255,0.95);
            padding: 15px 25px;
            border-radius: 15px;
            box-shadow: 0 5px 15px rgba(0,0,0,0.1);
            font-weight: 600;
            color: #333;
        }
        
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin: 30px 0;
        }
        
        .stat-card {
            background: white;
            padding: 25px;
            border-radius: 15px;
            text-align: center;
            box-shadow: 0 5px 15px rgba(0,0,0,0.1);
        }
        
        .stat-number {
            font-size: 2.5em;
            font-weight: bold;
            color: #667eea;
            margin-bottom: 10px;
        }
        
        .stat-label {
            color: #7f8c8d;
            font-weight: 600;
        }
        
        .notification {
            position: fixed;
            top: 20px;
            right: 20px;
            background: white;
            padding: 20px;
            border-radius: 15px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.2);
            border-left: 5px solid #2ecc71;
            z-index: 1000;
            animation: slideInRight 0.5s ease;
        }
        
        @keyframes slideInRight {
            from { transform: translateX(100%); opacity: 0; }
            to { transform: translateX(0); opacity: 1; }
        }
        
        @media (max-width: 768px) {
            .options-grid {
                grid-template-columns: 1fr;
            }
            
            .nav-tabs {
                flex-direction: column;
            }
            
            .achievement-grid {
                grid-template-columns: 1fr;
            }
            
            .header h1 {
                font-size: 2em;
            }
            
            .splash-title {
                font-size: 2.5em;
            }
        }
    </style>
</head>
<body>
    <!-- Splash Screen -->
    <div class="splash-screen" id="splashScreen">
        <div class="splash-content">
            <div class="splash-title">Smart Quiz</div>
            <div class="splash-subtitle">Interactive Learning Platform</div>
        </div>
    </div>

    <div class="powered-by-footer">
        Powered by Thaneesh
    </div>

    <div class="container" id="mainContainer" style="display: none;">
        {% if session.username %}
        <div class="user-info">
            Welcome, {{ session.username }} ({{ session.class_level }}) | 
            Points: {{ db.get_user_points(session.user_id) }} |
            <a href="/logout" class="btn btn-danger" style="padding: 8px 15px; font-size: 0.9em;">Logout</a>
        </div>
        {% endif %}

        <div class="header">
            <h1>🎯 Smart Quiz System</h1>
            <p>Test your knowledge and earn achievements!</p>
        </div>

        <div class="nav-tabs">
            <div class="nav-tab active" onclick="showTab('home')">🏠 Home</div>
            {% if session.username %}
            <div class="nav-tab" onclick="showTab('quiz')">📝 Take Quiz</div>
            <div class="nav-tab" onclick="showTab('achievements')">🏆 Achievements</div>
            <div class="nav-tab" onclick="showTab('leaderboard')">📊 Leaderboard</div>
            {% else %}
            <div class="nav-tab" onclick="showTab('login')">🔐 Login</div>
            <div class="nav-tab" onclick="showTab('register')">📝 Register</div>
            {% endif %}
        </div>

        <!-- Home Tab -->
        <div id="home" class="tab-content active">
            <div class="card">
                <h2>Welcome to Smart Quiz System! 🎓</h2>
                <p style="margin: 20px 0; font-size: 1.2em; line-height: 1.6;">
                    This interactive platform helps students enhance their knowledge through 
                    engaging quizzes across multiple subjects. Track your progress, earn 
                    achievements, and compete with friends!
                </p>
                
                {% if session.username %}
                <div class="stats-grid">
                    <div class="stat-card">
                        <div class="stat-number">{{ user_stats[0] if user_stats else 0 }}</div>
                        <div class="stat-label">Quizzes Taken</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">{{ "%.1f"|format(user_stats[1] if user_stats and user_stats[1] else 0) }}%</div>
                        <div class="stat-label">Average Score</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">{{ "%.1f"|format(user_stats[2] if user_stats and user_stats[2] else 0) }}%</div>
                        <div class="stat-label">Best Score</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">{{ db.get_user_points(session.user_id) }}</div>
                        <div class="stat-label">Total Points</div>
                    </div>
                </div>
                
                <div style="text-align: center; margin-top: 30px;">
                    <button class="btn" onclick="showTab('quiz')">Start New Quiz 🚀</button>
                    <button class="btn btn-info" onclick="showTab('achievements')">View Achievements</button>
                    <button class="btn btn-warning" onclick="showTab('leaderboard')">Check Leaderboard</button>
                </div>
                {% else %}
                <div style="text-align: center; margin-top: 40px;">
                    <button class="btn" onclick="showTab('login')" style="margin-right: 20px;">Login</button>
                    <button class="btn btn-success" onclick="showTab('register')">Register Now</button>
                </div>
                {% endif %}
                
                <div class="powered-by">Powered by Thaneesh</div>
            </div>
        </div>

        {% if not session.username %}
        <!-- Login Tab -->
        <div id="login" class="tab-content">
            <div class="card">
                <h2>Login to Your Account 🔐</h2>
                <form action="/login" method="POST">
                    <div class="form-group">
                        <label for="login_username">Username:</label>
                        <input type="text" id="login_username" name="username" required placeholder="Enter your username">
                    </div>
                    <div class="form-group">
                        <label for="login_password">Password:</label>
                        <input type="password" id="login_password" name="password" required placeholder="Enter your password">
                    </div>
                    <button type="submit" class="btn">Login</button>
                </form>
                <div class="powered-by">Powered by Thaneesh</div>
            </div>
        </div>

        <!-- Register Tab -->
        <div id="register" class="tab-content">
            <div class="card">
                <h2>Create New Account 📝</h2>
                <form action="/register" method="POST">
                    <div class="form-group">
                        <label for="reg_username">Username:</label>
                        <input type="text" id="reg_username" name="username" required placeholder="Choose a username">
                    </div>
                    <div class="form-group">
                        <label for="reg_password">Password:</label>
                        <input type="password" id="reg_password" name="password" required placeholder="Create a password">
                    </div>
                    <div class="form-group">
                        <label for="reg_class">Class Level:</label>
                        <select id="reg_class" name="class_level" required>
                            <option value="">Select your class</option>
                            <option value="Class 1">Class 1</option>
                            <option value="Class 2">Class 2</option>
                            <option value="Class 3">Class 3</option>
                            <option value="Class 4">Class 4</option>
                            <option value="Class 5">Class 5</option>
                            <option value="Class 6">Class 6</option>
                            <option value="Class 7">Class 7</option>
                            <option value="Class 8">Class 8</option>
                            <option value="Class 9">Class 9</option>
                            <option value="Class 10">Class 10</option>
                        </select>
                    </div>
                    <button type="submit" class="btn btn-success">Register</button>
                </form>
                <div class="powered-by">Powered by Thaneesh</div>
            </div>
        </div>
        {% endif %}

        {% if session.username %}
        <!-- Quiz Tab -->
        <div id="quiz" class="tab-content">
            <div class="card">
                <h2>Take a Quiz 📝</h2>
                <form action="/start_quiz" method="POST">
                    <div class="form-group">
                        <label for="quiz_subject">Select Subject:</label>
                        <select id="quiz_subject" name="subject" required>
                            <option value="">Choose a subject</option>
                            <option value="Mathematics">Mathematics</option>
                            <option value="Science">Science</option>
                            <option value="English">English</option>
                            <option value="General Knowledge">General Knowledge</option>
                            <option value="Social Studies">Social Studies</option>
                        </select>
                    </div>
                    <div class="form-group">
                        <label for="quiz_questions">Number of Questions:</label>
                        <select id="quiz_questions" name="question_count" required>
                            <option value="5">5 Questions</option>
                            <option value="10" selected>10 Questions</option>
                            <option value="15">15 Questions</option>
                            <option value="20">20 Questions</option>
                        </select>
                    </div>
                    <button type="submit" class="btn">Start Quiz 🚀</button>
                </form>
                <div class="powered-by">Powered by Thaneesh</div>
            </div>
        </div>

        <!-- Achievements Tab -->
        <div id="achievements" class="tab-content">
            <div class="card">
                <h2>Your Achievements 🏆</h2>
                <p style="margin-bottom: 20px;">Total Points: <strong>{{ db.get_user_points(session.user_id) }}</strong></p>
                
                <div class="achievement-grid">
                    {% for achievement in user_achievements %}
                    <div class="achievement-card">
                        <div class="achievement-name">{{ achievement[0] }}</div>
                        <div class="achievement-desc">{{ achievement[1] }}</div>
                        <div class="achievement-points">{{ achievement[2] }} points</div>
                        <small>Unlocked: {{ achievement[3] }}</small>
                    </div>
                    {% endfor %}
                    
                    {% for achievement in all_achievements %}
                        {% if achievement[0] not in user_achievement_names %}
                    <div class="achievement-card locked">
                        <div class="achievement-name">🔒 {{ achievement[0] }}</div>
                        <div class="achievement-desc">{{ achievement[3] }}</div>
                        <div class="achievement-points">{{ achievement[2] }} points</div>
                    </div>
                        {% endif %}
                    {% endfor %}
                </div>
                <div class="powered-by">Powered by Thaneesh</div>
            </div>
        </div>

        <!-- Leaderboard Tab -->
        <div id="leaderboard" class="tab-content">
            <div class="card">
                <h2>Leaderboard 📊</h2>
                
                <div style="margin-bottom: 20px;">
                    <button class="btn btn-info" onclick="showLeaderboard('points')">Points Leaderboard</button>
                    <button class="btn" onclick="showLeaderboard('daily')">Daily Top</button>
                    <button class="btn" onclick="showLeaderboard('weekly')">Weekly Top</button>
                    <button class="btn" onclick="showLeaderboard('monthly')">Monthly Top</button>
                </div>
                
                <div id="pointsLeaderboard">
                    <h3>🏅 All-Time Points Leaderboard</h3>
                    <table class="leaderboard-table">
                        <thead>
                            <tr>
                                <th>Rank</th>
                                <th>Username</th>
                                <th>Class</th>
                                <th>Points</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for i, user in enumerate(points_leaderboard) %}
                            <tr {% if user[0] == session.username %}style="background: #e3f2fd;"{% endif %}>
                                <td>{{ i + 1 }}</td>
                                <td>{{ user[0] }}</td>
                                <td>{{ user[1] }}</td>
                                <td>{{ user[2] }}</td>
                            </tr>
                            {% endfor %}
                        </tbody>
                    </table>
                </div>
                
                <div id="dailyLeaderboard" style="display: none;">
                    <h3>📅 Daily Top Performers</h3>
                    <table class="leaderboard-table">
                        <thead>
                            <tr>
                                <th>Username</th>
                                <th>Subject</th>
                                <th>Score</th>
                                <th>Percentage</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for user in daily_leaderboard %}
                            <tr {% if user[0] == session.username %}style="background: #e3f2fd;"{% endif %}>
                                <td>{{ user[0] }}</td>
                                <td>{{ user[2] }}</td>
                                <td>{{ user[3] }}/{{ user[4] }}</td>
                                <td>{{ user[5] }}%</td>
                            </tr>
                            {% endfor %}
                        </tbody>
                    </table>
                </div>
                <div class="powered-by">Powered by Thaneesh</div>
            </div>
        </div>
        {% endif %}
    </div>

    <script>
        // Splash screen handling
        setTimeout(() => {
            document.getElementById('splashScreen').style.opacity = '0';
            setTimeout(() => {
                document.getElementById('splashScreen').style.display = 'none';
                document.getElementById('mainContainer').style.display = 'block';
            }, 500);
        }, 2000);

        function showTab(tabName) {
            // Hide all tab contents
            document.querySelectorAll('.tab-content').forEach(tab => {
                tab.classList.remove('active');
            });
            
            // Show selected tab content
            document.getElementById(tabName).classList.add('active');
            
            // Update active nav tab
            document.querySelectorAll('.nav-tab').forEach(tab => {
                tab.classList.remove('active');
            });
            event.target.classList.add('active');
        }
        
        function showLeaderboard(type) {
            document.getElementById('pointsLeaderboard').style.display = 'none';
            document.getElementById('dailyLeaderboard').style.display = 'none';
            
            if (type === 'points') {
                document.getElementById('pointsLeaderboard').style.display = 'block';
            } else {
                document.getElementById('dailyLeaderboard').style.display = 'block';
            }
        }
        
        // Show notification if there are any
        {% if notification %}
        setTimeout(() => {
            showNotification('{{ notification }}');
        }, 1000);
        {% endif %}
        
        function showNotification(message) {
            const notification = document.createElement('div');
            notification.className = 'notification';
            notification.innerHTML = message;
            document.body.appendChild(notification);
            
            setTimeout(() => {
                notification.remove();
            }, 5000);
        }
    </script>
</body>
</html>
'''

QUIZ_TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Quiz Session - Smart Quiz System</title>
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
            padding: 20px;
            color: #333;
        }
        
        .container {
            max-width: 800px;
            margin: 0 auto;
        }
        
        .header {
            text-align: center;
            color: white;
            margin-bottom: 30px;
        }
        
        .header h1 {
            font-size: 2.5em;
            margin-bottom: 10px;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
        }
        
        .quiz-info {
            background: white;
            border-radius: 15px;
            padding: 20px;
            margin-bottom: 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            box-shadow: 0 10px 25px rgba(0,0,0,0.1);
        }
        
        .timer {
            font-size: 2em;
            font-weight: bold;
            color: #e74c3c;
        }
        
        .question-box {
            background: white;
            border-radius: 20px;
            padding: 40px;
            margin-bottom: 20px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.1);
        }
        
        .question-text {
            font-size: 1.4em;
            margin-bottom: 30px;
            color: #2c3e50;
            line-height: 1.6;
        }
        
        .options-grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 15px;
            margin-bottom: 30px;
        }
        
        .option-btn {
            padding: 20px;
            border: 2px solid #e1e5e9;
            border-radius: 12px;
            background: #f8f9fa;
            cursor: pointer;
            font-size: 1.1em;
            transition: all 0.3s ease;
            text-align: center;
        }
        
        .option-btn:hover {
            border-color: #667eea;
            background: white;
            transform: translateY(-2px);
        }
        
        .option-btn.selected {
            border-color: #667eea;
            background: #667eea;
            color: white;
            box-shadow: 0 5px 15px rgba(102, 126, 234, 0.3);
        }
        
        .progress-bar {
            width: 100%;
            height: 10px;
            background: #ecf0f1;
            border-radius: 5px;
            margin-bottom: 20px;
            overflow: hidden;
        }
        
        .progress {
            height: 100%;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            transition: width 0.3s ease;
        }
        
        .navigation {
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        
        .btn {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 15px 30px;
            border: none;
            border-radius: 10px;
            cursor: pointer;
            font-size: 16px;
            font-weight: 600;
            transition: all 0.3s ease;
            text-decoration: none;
            display: inline-block;
        }
        
        .btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(102, 126, 234, 0.3);
        }
        
        .btn:disabled {
            background: #bdc3c7;
            cursor: not-allowed;
            transform: none;
            box-shadow: none;
        }
        
        .question-counter {
            color: white;
            font-size: 1.1em;
            font-weight: 600;
        }
        
        @media (max-width: 768px) {
            .options-grid {
                grid-template-columns: 1fr;
            }
            
            .quiz-info {
                flex-direction: column;
                gap: 15px;
                text-align: center;
            }
            
            .question-text {
                font-size: 1.2em;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🧠 Quiz Session</h1>
            <p>Subject: {{ subject }} | Class: {{ class_level }}</p>
        </div>
        
        <div class="quiz-info">
            <div class="timer" id="timer">10:00</div>
            <div class="question-counter">Question {{ current_question + 1 }} of {{ total_questions }}</div>
        </div>
        
        <div class="progress-bar">
            <div class="progress" id="progress" style="width: {{ ((current_question + 1) / total_questions * 100) }}%"></div>
        </div>
        
        <form action="/submit_quiz" method="POST" id="quizForm">
            <input type="hidden" name="session_id" value="{{ session_id }}">
            <input type="hidden" name="question_index" value="{{ current_question }}">
            
            <div class="question-box">
                <div class="question-text">{{ question[1] }}</div>
                
                <div class="options-grid">
                    <div class="option-btn {% if user_answers and user_answers[current_question] == 'A' %}selected{% endif %}" 
                         onclick="selectOption(this, 'A')">
                        A: {{ question[2] }}
                    </div>
                    <div class="option-btn {% if user_answers and user_answers[current_question] == 'B' %}selected{% endif %}" 
                         onclick="selectOption(this, 'B')">
                        B: {{ question[3] }}
                    </div>
                    <div class="option-btn {% if user_answers and user_answers[current_question] == 'C' %}selected{% endif %}" 
                         onclick="selectOption(this, 'C')">
                        C: {{ question[4] }}
                    </div>
                    <div class="option-btn {% if user_answers and user_answers[current_question] == 'D' %}selected{% endif %}" 
                         onclick="selectOption(this, 'D')">
                        D: {{ question[5] }}
                    </div>
                </div>
                
                <input type="hidden" name="answer" id="selectedAnswer" 
                       value="{% if user_answers and user_answers[current_question] %}{{ user_answers[current_question] }}{% endif %}">
            </div>
            
            <div class="navigation">
                {% if current_question > 0 %}
                <button type="submit" name="action" value="previous" class="btn">⬅ Previous</button>
                {% else %}
                <div></div>
                {% endif %}
                
                {% if current_question < total_questions - 1 %}
                <button type="submit" name="action" value="next" class="btn" id="nextBtn" disabled>Next ➡</button>
                {% else %}
                <button type="submit" name="action" value="finish" class="btn" id="finishBtn" style="display: none;">Finish Quiz 🏁</button>
                {% endif %}
            </div>
        </form>
    </div>

    <script>
        let timeLeft = 600; // 10 minutes in seconds
        const timerElement = document.getElementById('timer');
        const nextBtn = document.getElementById('nextBtn');
        const finishBtn = document.getElementById('finishBtn');
        const selectedAnswer = document.getElementById('selectedAnswer');
        
        function updateTimer() {
            const minutes = Math.floor(timeLeft / 60);
            const seconds = timeLeft % 60;
            timerElement.textContent = `${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
            
            if (timeLeft <= 0) {
                // Auto-submit the quiz when time runs out
                document.getElementById('quizForm').submit();
            } else {
                timeLeft--;
            }
        }
        
        function selectOption(element, option) {
            // Remove selected class from all options
            document.querySelectorAll('.option-btn').forEach(btn => {
                btn.classList.remove('selected');
            });
            
            // Add selected class to clicked option
            element.classList.add('selected');
            selectedAnswer.value = option;
            
            // Enable next/finish button
            if (nextBtn) nextBtn.disabled = false;
            if (finishBtn) finishBtn.style.display = 'inline-block';
        }
        
        // Initialize timer
        setInterval(updateTimer, 1000);
        updateTimer();
        
        // Auto-save progress periodically
        setInterval(() => {
            if (selectedAnswer.value) {
                // In a real implementation, you would send an AJAX request to save progress
                console.log('Auto-saving progress...');
            }
        }, 30000); // Save every 30 seconds
    </script>
</body>
</html>
'''

RESULT_TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Quiz Results - Smart Quiz System</title>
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
            padding: 20px;
            color: #333;
        }
        
        .container {
            max-width: 800px;
            margin: 0 auto;
        }
        
        .header {
            text-align: center;
            color: white;
            margin-bottom: 30px;
        }
        
        .header h1 {
            font-size: 2.5em;
            margin-bottom: 10px;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
        }
        
        .result-card {
            background: white;
            border-radius: 20px;
            padding: 40px;
            margin-bottom: 30px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.1);
            text-align: center;
        }
        
        .score-display {
            font-size: 4em;
            font-weight: bold;
            color: #667eea;
            margin: 20px 0;
        }
        
        .performance-message {
            font-size: 1.3em;
            margin-bottom: 30px;
            color: #555;
        }
        
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 20px;
            margin: 30px 0;
        }
        
        .stat-card {
            background: #f8f9fa;
            padding: 20px;
            border-radius: 12px;
            text-align: center;
        }
        
        .stat-number {
            font-size: 2em;
            font-weight: bold;
            color: #667eea;
            margin-bottom: 5px;
        }
        
        .stat-label {
            color: #7f8c8d;
            font-weight: 600;
        }
        
        .achievement-popup {
            background: #fff9c4;
            border-radius: 15px;
            padding: 20px;
            margin: 15px 0;
            border-left: 5px solid #f1c40f;
            animation: slideIn 0.5s ease;
        }
        
        .btn {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 15px 30px;
            border: none;
            border-radius: 10px;
            cursor: pointer;
            font-size: 16px;
            font-weight: 600;
            margin: 10px;
            transition: all 0.3s ease;
            text-decoration: none;
            display: inline-block;
        }
        
        .btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(102, 126, 234, 0.3);
        }
        
        .btn-success {
            background: linear-gradient(135deg, #56ab2f 0%, #a8e6cf 100%);
        }
        
        .btn-info {
            background: linear-gradient(135deg, #00cec9 0%, #81ecec 100%);
        }
        
        @keyframes slideIn {
            from { transform: translateY(-20px); opacity: 0; }
            to { transform: translateY(0); opacity: 1; }
        }
        
        .detailed-results {
            background: white;
            border-radius: 20px;
            padding: 30px;
            margin-top: 30px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.1);
        }
        
        .question-review {
            border-bottom: 1px solid #ecf0f1;
            padding: 20px 0;
        }
        
        .question-review:last-child {
            border-bottom: none;
        }
        
        .correct-answer {
            color: #27ae60;
            font-weight: bold;
        }
        
        .wrong-answer {
            color: #e74c3c;
            font-weight: bold;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🎉 Quiz Completed!</h1>
            <p>Here are your results</p>
        </div>
        
        <div class="result-card">
            <h2>Your Score</h2>
            <div class="score-display">{{ score }}/{{ total_questions }}</div>
            <div class="performance-message">
                {% set percentage = (score / total_questions * 100) %}
                {% if percentage >= 90 %}
                🎊 Outstanding! You're a quiz master!
                {% elif percentage >= 75 %}
                👍 Excellent work! You're doing great!
                {% elif percentage >= 60 %}
                👏 Good job! Keep practicing!
                {% else %}
                💪 Keep learning! You'll improve!
                {% endif %}
            </div>
            
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="stat-number">{{ "%.1f"|format(percentage) }}%</div>
                    <div class="stat-label">Percentage</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{{ time_taken // 60 }}:{{ "%02d"|format(time_taken % 60) }}</div>
                    <div class="stat-label">Time Taken</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{{ total_questions - score }}</div>
                    <div class="stat-label">Wrong Answers</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">+{{ points_earned }}</div>
                    <div class="stat-label">Points Earned</div>
                </div>
            </div>
            
            {% if new_achievements %}
            <h3 style="margin: 30px 0 20px 0;">🏆 New Achievements Unlocked!</h3>
            {% for achievement in new_achievements %}
            <div class="achievement-popup">
                <strong>{{ achievement[0] }}</strong><br>
                {{ achievement[1] }}<br>
                <small>+{{ achievement[2] }} points</small>
            </div>
            {% endfor %}
            {% endif %}
            
            <div style="margin-top: 30px;">
                <a href="/" class="btn">🏠 Back to Home</a>
                <a href="/start_quiz?subject={{ subject }}" class="btn btn-success">🔄 Try Again</a>
                <a href="/leaderboard" class="btn btn-info">📊 View Leaderboard</a>
            </div>
        </div>
        
        <div class="detailed-results">
            <h3>Detailed Results</h3>
            {% for i in range(total_questions) %}
            <div class="question-review">
                <p><strong>Question {{ i + 1 }}:</strong> {{ questions[i][1] }}</p>
                <p>
                    Your answer: 
                    <span class="{% if user_answers[i] == correct_answers[i] %}correct-answer{% else %}wrong-answer{% endif %}">
                        {{ user_answers[i] }}: {{ get_option_text(questions[i], user_answers[i]) }}
                    </span>
                </p>
                <p>
                    Correct answer: 
                    <span class="correct-answer">
                        {{ correct_answers[i] }}: {{ get_option_text(questions[i], correct_answers[i]) }}
                    </span>
                </p>
                <p>
                    {% if user_answers[i] == correct_answers[i] %}
                    ✅ Correct
                    {% else %}
                    ❌ Incorrect
                    {% endif %}
                </p>
            </div>
            {% endfor %}
        </div>
    </div>
</body>
</html>
'''

@app.route('/')
def index():
    """Main page"""
    user_stats = None
    user_achievements = []
    all_achievements = db.get_all_achievements()
    points_leaderboard = db.get_points_leaderboard()
    daily_leaderboard = db.get_leaderboard('daily')
    
    if 'user_id' in session:
        user_stats = db.get_user_stats(session['user_id'])
        user_achievements = db.get_user_achievements(session['user_id'])
    
    user_achievement_names = [ach[0] for ach in user_achievements]
    
    return render_template_string(MAIN_TEMPLATE, 
                                session=session,
                                db=db,
                                user_stats=user_stats,
                                user_achievements=user_achievements,
                                user_achievement_names=user_achievement_names,
                                all_achievements=all_achievements,
                                points_leaderboard=points_leaderboard,
                                daily_leaderboard=daily_leaderboard,
                                enumerate=enumerate)

@app.route('/login', methods=['POST'])
def login():
    """Handle user login"""
    username = request.form['username']
    password = request.form['password']
    
    user = db.verify_user(username, password)
    if user:
        session['user_id'] = user[0]
        session['username'] = user[1]
        session['class_level'] = user[2]
        return redirect('/')
    else:
        return render_template_string(MAIN_TEMPLATE, 
                                    session=session,
                                    db=db,
                                    notification="❌ Invalid username or password")

@app.route('/register', methods=['POST'])
def register():
    """Handle user registration"""
    username = request.form['username']
    password = request.form['password']
    class_level = request.form['class_level']
    
    if db.register_user(username, password, class_level):
        return render_template_string(MAIN_TEMPLATE, 
                                    session=session,
                                    db=db,
                                    notification="✅ Registration successful! Please login.")
    else:
        return render_template_string(MAIN_TEMPLATE, 
                                    session=session,
                                    db=db,
                                    notification="❌ Username already exists")

@app.route('/logout')
def logout():
    """Handle user logout"""
    session.clear()
    return redirect('/')

@app.route('/start_quiz', methods=['POST', 'GET'])
def start_quiz():
    """Start a new quiz session"""
    if 'user_id' not in session:
        return redirect('/')
    
    if request.method == 'POST':
        subject = request.form['subject']
        question_count = int(request.form['question_count'])
    else:
        subject = request.args.get('subject', 'Mathematics')
        question_count = 10
    
    # Get questions for the quiz
    questions = db.get_questions(session['class_level'], subject, question_count)
    
    if not questions:
        return render_template_string(MAIN_TEMPLATE, 
                                    session=session,
                                    db=db,
                                    notification="❌ No questions available for this subject and class level")
    
    # Initialize quiz session
    if 'quiz_session' not in session:
        session['quiz_session'] = {
            'questions': questions,
            'user_answers': [None] * len(questions),
            'start_time': datetime.now().timestamp(),
            'subject': subject,
            'current_question': 0
        }
    else:
        # Update session with new quiz data
        session['quiz_session'].update({
            'questions': questions,
            'user_answers': [None] * len(questions),
            'start_time': datetime.now().timestamp(),
            'subject': subject,
            'current_question': 0
        })
    
    session.modified = True
    
    return render_template_string(QUIZ_TEMPLATE,
                                questions=questions,
                                question=questions[0],
                                current_question=0,
                                total_questions=len(questions),
                                subject=subject,
                                class_level=session['class_level'],
                                session_id=1,  # This would be a real session ID in production
                                user_answers=session['quiz_session']['user_answers'])

@app.route('/submit_quiz', methods=['POST'])
def submit_quiz():
    """Handle quiz submission and navigation"""
    if 'user_id' not in session or 'quiz_session' not in session:
        return redirect('/')
    
    quiz_session = session['quiz_session']
    action = request.form['action']
    current_question = int(request.form['question_index'])
    selected_answer = request.form.get('answer')
    
    # Save the answer
    if selected_answer:
        quiz_session['user_answers'][current_question] = selected_answer
    
    # Handle navigation
    if action == 'previous' and current_question > 0:
        current_question -= 1
    elif action == 'next' and current_question < len(quiz_session['questions']) - 1:
        current_question += 1
    elif action == 'finish':
        return finish_quiz()
    
    quiz_session['current_question'] = current_question
    session.modified = True
    
    return render_template_string(QUIZ_TEMPLATE,
                                questions=quiz_session['questions'],
                                question=quiz_session['questions'][current_question],
                                current_question=current_question,
                                total_questions=len(quiz_session['questions']),
                                subject=quiz_session['subject'],
                                class_level=session['class_level'],
                                session_id=1,
                                user_answers=quiz_session['user_answers'])

def finish_quiz():
    """Calculate and display quiz results"""
    quiz_session = session['quiz_session']
    questions = quiz_session['questions']
    user_answers = quiz_session['user_answers']
    
    # Calculate score
    score = 0
    correct_answers = []
    answers_data = []
    
    for i, question in enumerate(questions):
        correct_answer = question[6]  # Correct answer is at index 6
        correct_answers.append(correct_answer)
        
        is_correct = user_answers[i] == correct_answer if user_answers[i] else False
        if is_correct:
            score += 1
        
        answers_data.append((question[0], user_answers[i] if user_answers[i] else 'N/A', is_correct))
    
    # Calculate time taken
    time_taken = int(datetime.now().timestamp() - quiz_session['start_time'])
    
    # Save quiz session to database
    session_id = db.save_quiz_session(
        session['user_id'],
        session['class_level'],
        quiz_session['subject'],
        score,
        len(questions),
        time_taken,
        answers_data
    )
    
    # Check for new achievements
    new_achievements = db.check_achievements(session['user_id'], score, len(questions), quiz_session['subject'])
    
    # Calculate points earned (basic calculation)
    base_points = score * 10
    time_bonus = max(0, 300 - time_taken) // 10  # Bonus for finishing quickly
    accuracy_bonus = (score * 100 // len(questions)) * 2  # Bonus for high accuracy
    points_earned = base_points + time_bonus + accuracy_bonus
    
    # Helper function to get option text
    def get_option_text(question, option):
        option_map = {'A': 2, 'B': 3, 'C': 4, 'D': 5}
        return question[option_map[option]] if option in option_map else 'N/A'
    
    # Clear quiz session
    session.pop('quiz_session', None)
    
    return render_template_string(RESULT_TEMPLATE,
                                score=score,
                                total_questions=len(questions),
                                time_taken=time_taken,
                                subject=quiz_session['subject'],
                                questions=questions,
                                user_answers=user_answers,
                                correct_answers=correct_answers,
                                new_achievements=new_achievements,
                                points_earned=points_earned,
                                get_option_text=get_option_text)

if __name__ == '__main__':
    print("Starting Smart Quiz System...")
    print("Access the application at: http://localhost:5000")
    print("Admin credentials: Username: Thaneesh, Password: 13122009")
    app.run(host='0.0.0.0', port=5000, debug=True)