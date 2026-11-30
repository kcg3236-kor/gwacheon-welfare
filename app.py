from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
from datetime import datetime
# Timetable configuration based on 2026 HWP form
DAYS = ['월', '화', '수', '목', '금', '토', '기타']
TIME_SLOTS = [
    '09:00 ~ 10:00',
    '10:00 ~ 11:00',
    '11:00 ~ 12:00',
    '12:00 ~ 13:00',
    '13:00 ~ 14:00',
    '14:00 ~ 15:00',
    '15:00 ~ 16:00',
    '16:00 ~ 17:00',
    '17:00 ~ 18:00',
    '18:00 ~ 19:00',
    '18:00 ~ 20:00',
    '19:00 ~ 20:00'
]

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'gwacheon_welfare_2027_secret_key_change_in_prod')

DB_PATH = os.path.join(os.path.dirname(__file__), 'welfare.db')

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        is_admin INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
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
    c.execute('SELECT id FROM users WHERE username = ?', ('admin',))
    if not c.fetchone():
        pw_hash = generate_password_hash('1234')
        c.execute('INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, 1)', ('admin', pw_hash))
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

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('main'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    conn = get_db()
    users = conn.execute('SELECT username FROM users ORDER BY username').fetchall()
    usernames = [u['username'] for u in users]
    conn.close()
    
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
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
    rooms = conn.execute('SELECT * FROM rooms ORDER BY name').fetchall()
    conn.close()
    return render_template('main.html', rooms=rooms)

@app.route('/room/<int:room_id>', methods=['GET', 'POST'])
@login_required
def room_form(room_id):
    conn = get_db()
    room = conn.execute('SELECT * FROM rooms WHERE id = ?', (room_id,)).fetchone()
    if not room:
        flash('존재하지 않는 프로그램실입니다.', 'error')
        conn.close()
        return redirect(url_for('main'))
    
    user_id = session['user_id']
    is_admin = session.get('is_admin', False)
    
    # Get existing entry for this user
    entry = conn.execute('SELECT * FROM entries WHERE room_id = ? AND user_id = ?', (room_id, user_id)).fetchone()
    
    # For admin, get all entries
    all_entries = []
    if is_admin:
        all_entries = conn.execute('''
            SELECT e.*, u.username 
            FROM entries e 
            JOIN users u ON e.user_id = u.id 
            WHERE e.room_id = ? 
            ORDER BY e.updated_at DESC
        ''', (room_id,)).fetchall()
    
    if request.method == 'POST':
        # Collect timetable data
        timetable = {}
        for time in TIME_SLOTS:
            timetable[time] = {}
            for day in DAYS:
                key = f"slot_{time.replace(' ', '').replace('~', '_')}_{day}"
                timetable[time][day] = request.form.get(key, '').strip()
        
        data = {
            'main_dept': request.form.get('main_dept', '').strip(),
            'sub_dept': request.form.get('sub_dept', '').strip(),
            'contact': request.form.get('contact', '').strip(),
            'notes': request.form.get('notes', '').strip(),
            'timetable': timetable
        }
        data_json = json.dumps(data, ensure_ascii=False)
        
        if entry:
            conn.execute('''
                UPDATE entries SET data = ?, updated_at = CURRENT_TIMESTAMP 
                WHERE room_id = ? AND user_id = ?
            ''', (data_json, room_id, user_id))
            flash('사용 계획이 수정되었습니다.', 'success')
        else:
            conn.execute('''
                INSERT INTO entries (room_id, user_id, data) VALUES (?, ?, ?)
            ''', (room_id, user_id, data_json))
            flash('사용 계획이 등록되었습니다.', 'success')
        conn.commit()
        conn.close()
        return redirect(url_for('room_form', room_id=room_id))
    
    # Load data for form
    form_data = {'timetable': {t: {d: '' for d in DAYS} for t in TIME_SLOTS}}
    if entry:
        loaded = json.loads(entry['data'])
        form_data.update(loaded)
        # Ensure timetable structure
        if 'timetable' not in form_data:
            form_data['timetable'] = {t: {d: '' for d in DAYS} for t in TIME_SLOTS}
    
    conn.close()
    return render_template('room_form.html', room=room, form_data=form_data, 
                           all_entries=all_entries, is_admin=is_admin,
                           days=DAYS, time_slots=TIME_SLOTS)

@app.route('/admin/edit_entry/<int:entry_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_edit_entry(entry_id):
    conn = get_db()
    entry = conn.execute('''
        SELECT e.*, r.name as room_name, u.username 
        FROM entries e 
        JOIN rooms r ON e.room_id = r.id 
        JOIN users u ON e.user_id = u.id 
        WHERE e.id = ?
    ''', (entry_id,)).fetchone()
    if not entry:
        flash('존재하지 않는 항목입니다.', 'error')
        conn.close()
        return redirect(url_for('main'))
    
    if request.method == 'POST':
        timetable = {}
        for time in TIME_SLOTS:
            timetable[time] = {}
            for day in DAYS:
                key = f"slot_{time.replace(' ', '').replace('~', '_')}_{day}"
                timetable[time][day] = request.form.get(key, '').strip()
        
        data = {
            'main_dept': request.form.get('main_dept', '').strip(),
            'sub_dept': request.form.get('sub_dept', '').strip(),
            'contact': request.form.get('contact', '').strip(),
            'notes': request.form.get('notes', '').strip(),
            'timetable': timetable
        }
        data_json = json.dumps(data, ensure_ascii=False)
        conn.execute('UPDATE entries SET data = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?', 
                     (data_json, entry_id))
        conn.commit()
        flash('항목이 수정되었습니다.', 'success')
        conn.close()
        return redirect(url_for('room_form', room_id=entry['room_id']))
    
    form_data = {'timetable': {t: {d: '' for d in DAYS} for t in TIME_SLOTS}}
    if entry:
        loaded = json.loads(entry['data'])
        form_data.update(loaded)
        if 'timetable' not in form_data:
            form_data['timetable'] = {t: {d: '' for d in DAYS} for t in TIME_SLOTS}
    conn.close()
    return render_template('admin_edit.html', entry=entry, form_data=form_data,
                           days=DAYS, time_slots=TIME_SLOTS)

@app.route('/admin')
@login_required
@admin_required
def admin():
    conn = get_db()
    users = conn.execute('SELECT id, username, is_admin, created_at FROM users ORDER BY created_at').fetchall()
    rooms = conn.execute('SELECT * FROM rooms ORDER BY name').fetchall()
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
        conn.execute('INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, 0)', 
                     (username, pw_hash))
        conn.commit()
        flash(f'계정 {username}이(가) 생성되었습니다.', 'success')
    except sqlite3.IntegrityError:
        flash('이미 존재하는 아이디입니다.', 'error')
    finally:
        conn.close()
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
        conn.execute('INSERT INTO rooms (name) VALUES (?)', (name,))
        conn.commit()
        flash(f'프로그램실 "{name}"이(가) 등록되었습니다.', 'success')
    except sqlite3.IntegrityError:
        flash('이미 존재하는 프로그램실 이름입니다.', 'error')
    finally:
        conn.close()
    return redirect(url_for('admin'))

@app.route('/admin/delete_room/<int:room_id>', methods=['POST'])
@login_required
@admin_required
def delete_room(room_id):
    conn = get_db()
    # Also delete related entries
    conn.execute('DELETE FROM entries WHERE room_id = ?', (room_id,))
    conn.execute('DELETE FROM rooms WHERE id = ?', (room_id,))
    conn.commit()
    conn.close()
    flash('프로그램실이 삭제되었습니다.', 'info')
    return redirect(url_for('admin'))

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=False, host='0.0.0.0', port=port)
