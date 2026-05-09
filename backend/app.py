from flask import Flask, request, jsonify, session, send_file
from flask_cors import CORS
import sqlite3
import hashlib
import os
from datetime import datetime, timedelta

app = Flask(__name__)
CORS(app, supports_credentials=True)
app.secret_key = 'library_management_system_secret_key_2024'

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'frontend')

DATABASE = os.path.join(os.path.dirname(__file__), 'library.db')


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user'
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            isbn TEXT UNIQUE NOT NULL,
            stock INTEGER NOT NULL DEFAULT 0
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS borrow_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            book_id INTEGER NOT NULL,
            borrow_date TEXT NOT NULL,
            return_date TEXT,
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (book_id) REFERENCES books (id)
        )
    ''')
    
    cursor.execute('SELECT * FROM users WHERE username = ?', ('admin',))
    if not cursor.fetchone():
        hashed_pw = hashlib.sha256('admin123'.encode()).hexdigest()
        cursor.execute(
            'INSERT INTO users (username, password, role) VALUES (?, ?, ?)',
            ('admin', hashed_pw, 'admin')
        )
    
    conn.commit()
    conn.close()


@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({'error': '用户名和密码不能为空'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
    if cursor.fetchone():
        conn.close()
        return jsonify({'error': '用户名已存在'}), 400
    
    hashed_pw = hashlib.sha256(password.encode()).hexdigest()
    cursor.execute(
        'INSERT INTO users (username, password, role) VALUES (?, ?, ?)',
        (username, hashed_pw, 'user')
    )
    conn.commit()
    conn.close()
    
    return jsonify({'message': '注册成功'})


@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({'error': '用户名和密码不能为空'}), 400
    
    hashed_pw = hashlib.sha256(password.encode()).hexdigest()
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        'SELECT * FROM users WHERE username = ? AND password = ?',
        (username, hashed_pw)
    )
    user = cursor.fetchone()
    conn.close()
    
    if not user:
        return jsonify({'error': '用户名或密码错误'}), 401
    
    session['user_id'] = user['id']
    session['username'] = user['username']
    session['role'] = user['role']
    
    return jsonify({
        'id': user['id'],
        'username': user['username'],
        'role': user['role']
    })


@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': '已退出登录'})


@app.route('/api/me', methods=['GET'])
def get_me():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    return jsonify({
        'id': session['user_id'],
        'username': session['username'],
        'role': session['role']
    })


@app.route('/api/books', methods=['GET'])
def get_books():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    keyword = request.args.get('keyword', '').strip()
    
    conn = get_db()
    cursor = conn.cursor()
    
    if keyword:
        cursor.execute(
            '''SELECT * FROM books WHERE title LIKE ? OR author LIKE ?''',
            (f'%{keyword}%', f'%{keyword}%')
        )
    else:
        cursor.execute('SELECT * FROM books')
    
    books = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return jsonify(books)


@app.route('/api/books', methods=['POST'])
def add_book():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    if session['role'] != 'admin':
        return jsonify({'error': '无权限操作'}), 403
    
    data = request.json
    title = data.get('title')
    author = data.get('author')
    isbn = data.get('isbn')
    stock = data.get('stock', 0)
    
    if not all([title, author, isbn]):
        return jsonify({'error': '书名、作者、ISBN不能为空'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute(
            '''INSERT INTO books (title, author, isbn, stock) VALUES (?, ?, ?, ?)''',
            (title, author, isbn, stock)
        )
        conn.commit()
        book_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'error': 'ISBN已存在'}), 400
    
    conn.close()
    return jsonify({'id': book_id, 'message': '添加成功'})


@app.route('/api/books/<int:book_id>', methods=['PUT'])
def update_book(book_id):
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    if session['role'] != 'admin':
        return jsonify({'error': '无权限操作'}), 403
    
    data = request.json
    title = data.get('title')
    author = data.get('author')
    isbn = data.get('isbn')
    stock = data.get('stock')
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM books WHERE id = ?', (book_id,))
    if not cursor.fetchone():
        conn.close()
        return jsonify({'error': '图书不存在'}), 404
    
    cursor.execute(
        '''UPDATE books SET title = ?, author = ?, isbn = ?, stock = ? WHERE id = ?''',
        (title, author, isbn, stock, book_id)
    )
    conn.commit()
    conn.close()
    
    return jsonify({'message': '更新成功'})


@app.route('/api/books/<int:book_id>', methods=['DELETE'])
def delete_book(book_id):
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    if session['role'] != 'admin':
        return jsonify({'error': '无权限操作'}), 403
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM books WHERE id = ?', (book_id,))
    if not cursor.fetchone():
        conn.close()
        return jsonify({'error': '图书不存在'}), 404
    
    cursor.execute(
        'SELECT COUNT(*) as cnt FROM borrow_records WHERE book_id = ? AND return_date IS NULL',
        (book_id,)
    )
    result = cursor.fetchone()
    if result['cnt'] > 0:
        conn.close()
        return jsonify({'error': '该图书有未归还的借阅记录，无法删除'}), 400
    
    cursor.execute('DELETE FROM borrow_records WHERE book_id = ?', (book_id,))
    cursor.execute('DELETE FROM books WHERE id = ?', (book_id,))
    conn.commit()
    conn.close()
    
    return jsonify({'message': '删除成功'})


@app.route('/api/borrow/<int:book_id>', methods=['POST'])
def borrow_book(book_id):
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM books WHERE id = ?', (book_id,))
    book = cursor.fetchone()
    
    if not book:
        conn.close()
        return jsonify({'error': '图书不存在'}), 404
    
    if book['stock'] <= 0:
        conn.close()
        return jsonify({'error': '库存不足'}), 400
    
    cursor.execute(
        '''SELECT * FROM borrow_records WHERE book_id = ? AND user_id = ? AND return_date IS NULL''',
        (book_id, user_id)
    )
    if cursor.fetchone():
        conn.close()
        return jsonify({'error': '您已借阅此书，尚未归还'}), 400
    
    borrow_date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cursor.execute(
        '''INSERT INTO borrow_records (user_id, book_id, borrow_date) VALUES (?, ?, ?)''',
        (user_id, book_id, borrow_date)
    )
    cursor.execute('UPDATE books SET stock = stock - 1 WHERE id = ?', (book_id,))
    conn.commit()
    conn.close()
    
    return jsonify({'message': '借阅成功'})


@app.route('/api/return/<int:record_id>', methods=['POST'])
def return_book(record_id):
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    is_admin = session.get('role') == 'admin'
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM borrow_records WHERE id = ?', (record_id,))
    record = cursor.fetchone()
    
    if not record:
        conn.close()
        return jsonify({'error': '借阅记录不存在'}), 404
    
    if record['user_id'] != user_id and not is_admin:
        conn.close()
        return jsonify({'error': '无权限操作'}), 403
    
    if record['return_date']:
        conn.close()
        return jsonify({'error': '此书已归还'}), 400
    
    return_date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cursor.execute(
        '''UPDATE borrow_records SET return_date = ? WHERE id = ?''',
        (return_date, record_id)
    )
    cursor.execute('UPDATE books SET stock = stock + 1 WHERE id = ?', (record['book_id'],))
    conn.commit()
    conn.close()
    
    return jsonify({'message': '归还成功'})


@app.route('/api/my-borrows', methods=['GET'])
def get_my_borrows():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    is_admin = session.get('role') == 'admin'
    conn = get_db()
    cursor = conn.cursor()
    
    if is_admin:
        cursor.execute('''
            SELECT br.*, u.username, b.title, b.author, b.isbn
            FROM borrow_records br
            JOIN users u ON br.user_id = u.id
            JOIN books b ON br.book_id = b.id
            ORDER BY br.borrow_date DESC
        ''')
    else:
        cursor.execute('''
            SELECT br.*, b.title, b.author, b.isbn
            FROM borrow_records br
            JOIN books b ON br.book_id = b.id
            WHERE br.user_id = ?
            ORDER BY br.borrow_date DESC
        ''', (user_id,))
    
    records = []
    for row in cursor.fetchall():
        record = dict(row)
        borrow_date = datetime.strptime(record['borrow_date'], '%Y-%m-%d %H:%M:%S')
        if not record['return_date']:
            overdue_days = (datetime.now() - borrow_date).days
            record['overdue_days'] = overdue_days
            record['is_overdue'] = overdue_days > 30
        else:
            record['is_overdue'] = False
        records.append(record)
    
    conn.close()
    return jsonify(records)


@app.route('/api/overdue', methods=['GET'])
def get_overdue():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT br.*, u.username, b.title, b.author
        FROM borrow_records br
        JOIN users u ON br.user_id = u.id
        JOIN books b ON br.book_id = b.id
        WHERE br.return_date IS NULL
    ''')
    
    records = []
    for row in cursor.fetchall():
        record = dict(row)
        borrow_date = datetime.strptime(record['borrow_date'], '%Y-%m-%d %H:%M:%S')
        overdue_days = (datetime.now() - borrow_date).days
        if overdue_days > 30:
            record['overdue_days'] = overdue_days
            records.append(record)
    
    conn.close()
    return jsonify(records)


@app.route('/')
def index():
    return send_file(os.path.join(FRONTEND_DIR, 'index.html'))


if __name__ == '__main__':
    init_db()
    print('数据库初始化完成')
    print('默认管理员账号: admin, 密码: admin123')
    app.run(host='0.0.0.0', port=5000, debug=True)
