from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import os
from datetime import datetime
import json

# Database: use PostgreSQL if DATABASE_URL is set, otherwise SQLite
DATABASE_URL = os.environ.get('DATABASE_URL')

if DATABASE_URL:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    # Render/Neon sometimes use postgres:// instead of postgresql://
    if DATABASE_URL.startswith('postgres://'):
        DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql://', 1)
else:
    import sqlite3

# Timetable configuration - 30분 단위, 기타 제외
DAYS = ['월', '화', '수', '목', '금', '토']
TIME_SLOTS = [
    '09:00 ~ 09:30', '09:30 ~ 10:00',
    '10:00 ~ 10:30', '10:30 ~ 11:00',
    '11:00 ~ 11:30', '11:30 ~ 12:00',
    '12:00 ~ 12:30', '12:30 ~ 13:00',
    '13:00 ~ 13:30', '13:30 ~ 14:00',
    '14:00 ~ 14:30', '14:30 ~ 15:00',
    '15:00 ~ 15:30', '15:30 ~ 16:00',
    '16:00 ~ 16:30', '16:30 ~ 17:00',
    '17:00 ~ 17:30', '17:30 ~ 18:00',
    '18:00 ~ 18:30', '18:30 ~ 19:00',
    '19:00 ~ 19:30', '19:30 ~ 20:00'
]

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'gwacheon_welfare_2027_secret_key_change_in_prod')

def get_db():
    if DATABASE_URL:
        conn = psycopg2.connect(DATABASE_URL)
        return conn
    else:
        DB_PATH = os.path.join(os.path.dirname(__file__), 'welfare.db')
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn

def get_cursor(conn):
    if DATABASE_URL:
        return conn.cursor(cursor_factory=RealDictCursor)
    else:
        return conn.cursor()

def init_db():
    conn = get_db()
    c = get_cursor(conn)
    
    if DATABASE_URL:
        c.execute('''CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            plain_password TEXT,
            is_admin INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS rooms (
            id SERIAL PRIMARY KEY,
            name TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS entries (
            id SERIAL PRIMARY KEY,
            room_id INTEGER NOT NULL REFERENCES rooms(id),
            user_id INTEGER NOT NULL REFERENCES users(id),
            data TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(room_id, user_id)
        )''')
    else:
        c.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            plain_password TEXT,
            is_admin INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        try:
            c.execute('ALTER TABLE users ADD COLUMN plain_password TEXT')
        except:
            pass
        c.execute('''CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            data TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (room_id) REFERENCES rooms(id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            UNIQUE(room_id, user_id)
        )''')
    
    # Create admin if not exists
    c.execute('SELECT id FROM users WHERE username = %s' if DATABASE_URL else 'SELECT id FROM users WHERE username = ?', ('admin',))
    if not c.fetchone():
        pw_hash = generate_password_hash('1234')
        if DATABASE_URL:
            c.execute('INSERT INTO users (username, password_hash, plain_password, is_admin) VALUES (%s, %s, %s, 1)', 
                      ('admin', pw_hash, '1234'))
        else:
            c.execute('INSERT INTO users (username, password_hash, plain_password, is_admin) VALUES (?, ?, ?, 1)', 
                      ('admin', pw_hash, '1234'))
    conn.commit()
    conn.close()

init_db()

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session or not session.get('is_admin'):
            flash('관리자만 접근할 수 있습니다.', 'error')
            return redirect(url_for('main'))
        return f(*args, **kwargs)
    return decorated

def execute(conn, query, params=None):
    c = get_cursor(conn)
    if DATABASE_URL:
        query = query.replace('?', '%s')
    if params:
        c.execute(query, params)
    else:
        c.execute(query)
    return c

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('main'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    conn = get_db()
    c = execute(conn, 'SELECT username FROM users ORDER BY username')
    users = c.fetchall()
    usernames = [u['username'] for u in users]
    conn.close()
    
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        conn = get_db()
        c = execute(conn, 'SELECT * FROM users WHERE username = ?', (username,))
        user = c.fetchone()
        conn.close()
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['is_admin'] = bool(user['is_admin'])
            flash(f'{username}님, 로그인되었습니다.', 'success')
            return redirect(url_for('main'))
        else:
            flash('아이디 또는 비밀번호가 올바르지 않습니다.', 'error')
    return render_template('login.html', usernames=usernames)

@app.route('/logout')
def logout():
    session.clear()
    flash('로그아웃되었습니다.', 'info')
    return redirect(url_for('login'))

@app.route('/main')
@login_required
def main():
    conn = get_db()
    c = execute(conn, 'SELECT * FROM rooms ORDER BY name')
    rooms = c.fetchall()
    conn.close()
    return render_template('main.html', rooms=rooms)

@app.route('/room/<int:room_id>', methods=['GET', 'POST'])
@login_required
def room_form(room_id):
    conn = get_db()
    c = execute(conn, 'SELECT * FROM rooms WHERE id = ?', (room_id,))
    room = c.fetchone()
    if not room:
        flash('존재하지 않는 프로그램실입니다.', 'error')
        conn.close()
        return redirect(url_for('main'))
    
    user_id = session['user_id']
    username = session['username']
    is_admin = session.get('is_admin', False)
    
    c = execute(conn, '''
        SELECT e.*, u.username 
        FROM entries e 
        JOIN users u ON e.user_id = u.id 
        WHERE e.room_id = ?
    ''', (room_id,))
    all_entries = c.fetchall()
    
    combined = {t: {d: [] for d in DAYS} for t in TIME_SLOTS}
    my_data = {t: {d: '' for d in DAYS} for t in TIME_SLOTS}
    my_notes = ''
    
    for e in all_entries:
        try:
            data = json.loads(e['data'])
            tt = data.get('timetable', {})
            for t in TIME_SLOTS:
                for d in DAYS:
                    val = tt.get(t, {}).get(d, '').strip()
                    if val:
                        combined[t][d].append({'text': val, 'user': e['username'], 'user_id': e['user_id']})
                        if e['user_id'] == user_id:
                            my_data[t][d] = val
            if e['user_id'] == user_id:
                my_notes = data.get('notes', '')
        except:
            pass
    
    if request.method == 'POST':
        timetable = {}
        for time in TIME_SLOTS:
            timetable[time] = {}
            for day in DAYS:
                key = f"slot_{time.replace(' ', '').replace('~', '_')}_{day}"
                raw = request.form.get(key, '').strip()
                if raw.endswith(f' ({username})'):
                    raw = raw[:-len(f' ({username})')].strip()
                timetable[time][day] = raw
        
        notes = request.form.get('notes', '').strip()
        data = {'timetable': timetable, 'notes': notes}
        data_json = json.dumps(data, ensure_ascii=False)
        
        c = execute(conn, 'SELECT id FROM entries WHERE room_id = ? AND user_id = ?', (room_id, user_id))
        existing = c.fetchone()
        if existing:
            execute(conn, 'UPDATE entries SET data = ?, updated_at = CURRENT_TIMESTAMP WHERE room_id = ? AND user_id = ?',
                    (data_json, room_id, user_id))
        else:
            execute(conn, 'INSERT INTO entries (room_id, user_id, data) VALUES (?, ?, ?)',
                    (room_id, user_id, data_json))
        conn.commit()
        flash('사용 계획이 저장되었습니다.', 'success')
        conn.close()
        return redirect(url_for('room_form', room_id=room_id))
    
    conn.close()
    return render_template('room_form.html', room=room, combined=combined, my_data=my_data,
                           my_notes=my_notes, days=DAYS, time_slots=TIME_SLOTS, username=username, is_admin=is_admin)

@app.route('/admin')
@login_required
@admin_required
def admin():
    conn = get_db()
    c = execute(conn, 'SELECT id, username, is_admin, plain_password, created_at FROM users ORDER BY created_at')
    users = c.fetchall()
    c = execute(conn, 'SELECT * FROM rooms ORDER BY name')
    rooms = c.fetchall()
    conn.close()
    return render_template('admin.html', users=users, rooms=rooms)

@app.route('/admin/add_user', methods=['POST'])
@login_required
@admin_required
def add_user():
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    if not username or not password:
        flash('아이디와 비밀번호를 입력해주세요.', 'error')
        return redirect(url_for('admin'))
    conn = get_db()
    try:
        pw_hash = generate_password_hash(password)
        execute(conn, 'INSERT INTO users (username, password_hash, plain_password, is_admin) VALUES (?, ?, ?, 0)', 
                (username, pw_hash, password))
        conn.commit()
        flash(f'계정 {username}이(가) 생성되었습니다.', 'success')
    except Exception:
        flash('이미 존재하는 아이디입니다.', 'error')
    finally:
        conn.close()
    return redirect(url_for('admin'))

@app.route('/admin/delete_user/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def delete_user(user_id):
    conn = get_db()
    c = execute(conn, 'SELECT username, is_admin FROM users WHERE id = ?', (user_id,))
    user = c.fetchone()
    if not user or user['is_admin']:
        flash('관리자 계정은 삭제할 수 없습니다.', 'error')
        conn.close()
        return redirect(url_for('admin'))
    execute(conn, 'DELETE FROM entries WHERE user_id = ?', (user_id,))
    execute(conn, 'DELETE FROM users WHERE id = ?', (user_id,))
    conn.commit()
    conn.close()
    flash(f'계정 {user["username"]}이(가) 삭제되었습니다.', 'info')
    return redirect(url_for('admin'))

@app.route('/admin/add_room', methods=['POST'])
@login_required
@admin_required
def add_room():
    name = request.form.get('name', '').strip()
    if not name:
        flash('프로그램실 이름을 입력해주세요.', 'error')
        return redirect(url_for('admin'))
    conn = get_db()
    try:
        execute(conn, 'INSERT INTO rooms (name) VALUES (?)', (name,))
        conn.commit()
        flash(f'프로그램실 "{name}"이(가) 등록되었습니다.', 'success')
    except Exception:
        flash('이미 존재하는 프로그램실 이름입니다.', 'error')
    finally:
        conn.close()
    return redirect(url_for('admin'))

@app.route('/admin/delete_room/<int:room_id>', methods=['POST'])
@login_required
@admin_required
def delete_room(room_id):
    conn = get_db()
    execute(conn, 'DELETE FROM entries WHERE room_id = ?', (room_id,))
    execute(conn, 'DELETE FROM rooms WHERE id = ?', (room_id,))
    conn.commit()
    conn.close()
    flash('프로그램실이 삭제되었습니다.', 'info')
    return redirect(url_for('admin'))

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=False, host='0.0.0.0', port=port)
