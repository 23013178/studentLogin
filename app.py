from flask import Flask, render_template, redirect, url_for, flash, request, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///student_portal.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

# Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'student', 'lecturer', 'admin'
    
    # Relationships
    student_profile = db.relationship('StudentProfile', backref='user', uselist=False)
    lecturer_profile = db.relationship('LecturerProfile', backref='user', uselist=False)

class StudentProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True)
    student_id = db.Column(db.String(20), unique=True)
    enrollments = db.relationship('Enrollment', backref='student', lazy=True)

class LecturerProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True)
    staff_id = db.Column(db.String(20), unique=True)
    courses = db.relationship('Course', backref='lecturer', lazy=True)

class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    credits = db.Column(db.Integer)
    lecturer_id = db.Column(db.Integer, db.ForeignKey('lecturer_profile.id'))
    enrollments = db.relationship('Enrollment', backref='course', lazy=True)

class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student_profile.id'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)
    marks = db.Column(db.Float)
    __table_args__ = (db.UniqueConstraint('student_id', 'course_id', name='unique_enrollment'),)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Role-based access control decorators
def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('login'))
            if current_user.role not in roles:
                flash('You do not have permission to access this page.', 'danger')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# Routes - Authentication
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        role = request.form.get('role')
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return redirect(url_for('register'))
        
        password_hash = generate_password_hash(password)
        user = User(username=username, email=email, password_hash=password_hash, role=role)
        db.session.add(user)
        db.session.commit()
        
        if role == 'student':
            student_id = f"STU{user.id:04d}"
            student_profile = StudentProfile(user_id=user.id, student_id=student_id)
            db.session.add(student_profile)
            db.session.commit()
        elif role == 'lecturer':
            staff_id = f"LEC{user.id:04d}"
            lecturer_profile = LecturerProfile(user_id=user.id, staff_id=staff_id)
            db.session.add(lecturer_profile)
            db.session.commit()
        
        flash('Account created successfully! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            next_page = request.args.get('next')
            flash('Login successful!', 'success')
            return redirect(next_page) if next_page else redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password.', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

# Dashboard
@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'student':
        student_profile = StudentProfile.query.filter_by(user_id=current_user.id).first()
        enrolled_courses = []
        if student_profile:
            enrollments = Enrollment.query.filter_by(student_id=student_profile.id).all()
            enrolled_courses = [enrollment.course for enrollment in enrollments]
        all_courses = Course.query.all()
        return render_template('dashboard_student.html', enrolled_courses=enrolled_courses, all_courses=all_courses)
    
    elif current_user.role == 'lecturer':
        lecturer_profile = LecturerProfile.query.filter_by(user_id=current_user.id).first()
        courses = []
        if lecturer_profile:
            courses = Course.query.filter_by(lecturer_id=lecturer_profile.id).all()
        return render_template('dashboard_lecturer.html', courses=courses)
    
    elif current_user.role == 'admin':
        users = User.query.all()
        courses = Course.query.all()
        students = StudentProfile.query.all()
        lecturers = LecturerProfile.query.all()
        return render_template('dashboard_admin.html', users=users, courses=courses, students=students, lecturers=lecturers)
    
    return redirect(url_for('login'))

# Student Routes
@app.route('/enroll/<int:course_id>', methods=['POST'])
@login_required
@role_required('student')
def enroll_course(course_id):
    student_profile = StudentProfile.query.filter_by(user_id=current_user.id).first()
    if not student_profile:
        flash('Student profile not found.', 'danger')
        return redirect(url_for('dashboard'))
    
    course = Course.query.get_or_404(course_id)
    
    existing_enrollment = Enrollment.query.filter_by(
        student_id=student_profile.id, 
        course_id=course_id
    ).first()
    
    if existing_enrollment:
        flash('You are already enrolled in this course.', 'warning')
    else:
        enrollment = Enrollment(student_id=student_profile.id, course_id=course_id)
        db.session.add(enrollment)
        db.session.commit()
        flash(f'Successfully enrolled in {course.code}', 'success')
    
    return redirect(url_for('dashboard'))

@app.route('/drop/<int:course_id>', methods=['POST'])
@login_required
@role_required('student')
def drop_course(course_id):
    student_profile = StudentProfile.query.filter_by(user_id=current_user.id).first()
    if not student_profile:
        flash('Student profile not found.', 'danger')
        return redirect(url_for('dashboard'))
    
    enrollment = Enrollment.query.filter_by(
        student_id=student_profile.id, 
        course_id=course_id
    ).first()
    
    if enrollment:
        db.session.delete(enrollment)
        db.session.commit()
        flash('Course dropped successfully.', 'success')
    else:
        flash('You are not enrolled in this course.', 'warning')
    
    return redirect(url_for('dashboard'))

# Lecturer Routes
@app.route('/lecturer/courses')
@login_required
@role_required('lecturer')
def lecturer_courses():
    lecturer_profile = LecturerProfile.query.filter_by(user_id=current_user.id).first()
    if not lecturer_profile:
        flash('Lecturer profile not found.', 'danger')
        return redirect(url_for('dashboard'))
    
    courses = Course.query.filter_by(lecturer_id=lecturer_profile.id).all()
    return render_template('lecturer_courses.html', courses=courses)

@app.route('/lecturer/course/<int:course_id>/students')
@login_required
@role_required('lecturer')
def course_students(course_id):
    lecturer_profile = LecturerProfile.query.filter_by(user_id=current_user.id).first()
    course = Course.query.get_or_404(course_id)
    
    if course.lecturer_id != lecturer_profile.id:
        flash('You do not have access to this course.', 'danger')
        return redirect(url_for('lecturer_courses'))
    
    enrollments = Enrollment.query.filter_by(course_id=course_id).all()
    return render_template('course_students.html', course=course, enrollments=enrollments)

@app.route('/lecturer/marks/<int:enrollment_id>', methods=['POST'])
@login_required
@role_required('lecturer')
def allocate_marks(enrollment_id):
    lecturer_profile = LecturerProfile.query.filter_by(user_id=current_user.id).first()
    enrollment = Enrollment.query.get_or_404(enrollment_id)
    course = Course.query.get(enrollment.course_id)
    
    if course.lecturer_id != lecturer_profile.id:
        flash('You do not have permission to allocate marks for this course.', 'danger')
        return redirect(url_for('lecturer_courses'))
    
    marks = request.form.get('marks')
    try:
        marks = float(marks)
        if marks < 0 or marks > 100:
            raise ValueError("Marks must be between 0 and 100")
        enrollment.marks = marks
        db.session.commit()
        flash('Marks allocated successfully.', 'success')
    except ValueError as e:
        flash(f'Invalid marks: {str(e)}', 'danger')
    
    return redirect(url_for('course_students', course_id=course.id))

@app.route('/lecturer/course/create', methods=['GET', 'POST'])
@login_required
@role_required('lecturer')
def create_course():
    if request.method == 'POST':
        code = request.form.get('code')
        name = request.form.get('name')
        description = request.form.get('description')
        credits = request.form.get('credits')
        
        if Course.query.filter_by(code=code).first():
            flash('Course code already exists.', 'danger')
            return redirect(url_for('create_course'))
        
        lecturer_profile = LecturerProfile.query.filter_by(user_id=current_user.id).first()
        course = Course(
            code=code,
            name=name,
            description=description,
            credits=int(credits) if credits else 3,
            lecturer_id=lecturer_profile.id
        )
        db.session.add(course)
        db.session.commit()
        flash('Course created successfully.', 'success')
        return redirect(url_for('lecturer_courses'))
    
    return render_template('create_course.html')

# Admin Routes
@app.route('/admin/users')
@login_required
@role_required('admin')
def admin_users():
    users = User.query.all()
    return render_template('admin_users.html', users=users)

@app.route('/admin/courses')
@login_required
@role_required('admin')
def admin_courses():
    courses = Course.query.all()
    lecturers = LecturerProfile.query.all()
    return render_template('admin_courses.html', courses=courses, lecturers=lecturers)

@app.route('/admin/course/create', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def admin_create_course():
    if request.method == 'POST':
        code = request.form.get('code')
        name = request.form.get('name')
        description = request.form.get('description')
        credits = request.form.get('credits')
        lecturer_id = request.form.get('lecturer_id')
        
        if Course.query.filter_by(code=code).first():
            flash('Course code already exists.', 'danger')
            return redirect(url_for('admin_create_course'))
        
        course = Course(
            code=code,
            name=name,
            description=description,
            credits=int(credits) if credits else 3,
            lecturer_id=int(lecturer_id) if lecturer_id else None
        )
        db.session.add(course)
        db.session.commit()
        flash('Course created successfully.', 'success')
        return redirect(url_for('admin_courses'))
    
    lecturers = LecturerProfile.query.all()
    return render_template('admin_create_course.html', lecturers=lecturers)

@app.route('/admin/course/<int:course_id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def admin_edit_course(course_id):
    course = Course.query.get_or_404(course_id)
    lecturers = LecturerProfile.query.all()
    
    if request.method == 'POST':
        course.code = request.form.get('code')
        course.name = request.form.get('name')
        course.description = request.form.get('description')
        course.credits = int(request.form.get('credits')) if request.form.get('credits') else 3
        lecturer_id = request.form.get('lecturer_id')
        course.lecturer_id = int(lecturer_id) if lecturer_id else None
        
        db.session.commit()
        flash('Course updated successfully.', 'success')
        return redirect(url_for('admin_courses'))
    
    return render_template('admin_edit_course.html', course=course, lecturers=lecturers)

@app.route('/admin/course/<int:course_id>/delete', methods=['POST'])
@login_required
@role_required('admin')
def admin_delete_course(course_id):
    course = Course.query.get_or_404(course_id)
    db.session.delete(course)
    db.session.commit()
    flash('Course deleted successfully.', 'success')
    return redirect(url_for('admin_courses'))

@app.route('/admin/user/<int:user_id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def admin_edit_user(user_id):
    user = User.query.get_or_404(user_id)
    
    if request.method == 'POST':
        user.username = request.form.get('username')
        user.email = request.form.get('email')
        new_password = request.form.get('password')
        if new_password:
            user.password_hash = generate_password_hash(new_password)
        user.role = request.form.get('role')
        
        db.session.commit()
        flash('User updated successfully.', 'success')
        return redirect(url_for('admin_users'))
    
    return render_template('admin_edit_user.html', user=user)

@app.route('/admin/user/<int:user_id>/delete', methods=['POST'])
@login_required
@role_required('admin')
def admin_delete_user(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash('You cannot delete your own account.', 'danger')
        return redirect(url_for('admin_users'))
    
    db.session.delete(user)
    db.session.commit()
    flash('User deleted successfully.', 'success')
    return redirect(url_for('admin_users'))

# Initialize database and create sample data
def init_db():
    with app.app_context():
        db.create_all()
        
        # Create admin user if not exists
        if not User.query.filter_by(username='admin').first():
            admin = User(
                username='admin',
                email='admin@portal.com',
                password_hash=generate_password_hash('admin123'),
                role='admin'
            )
            db.session.add(admin)
            db.session.commit()
            print("Admin user created: username=admin, password=admin123")
        
        # Create sample courses if not exists
        if Course.query.count() == 0:
            courses_data = [
                {'code': 'CS101', 'name': 'Introduction to Programming', 'description': 'Learn programming basics', 'credits': 3},
                {'code': 'CS201', 'name': 'Data Structures', 'description': 'Advanced data structures and algorithms', 'credits': 4},
                {'code': 'CS301', 'name': 'Database Systems', 'description': 'Database design and management', 'credits': 4},
                {'code': 'CS401', 'name': 'Web Development', 'description': 'Modern web development techniques', 'credits': 3},
                {'code': 'MATH101', 'name': 'Calculus I', 'description': 'Introduction to calculus', 'credits': 4},
            ]
            
            for course_data in courses_data:
                course = Course(**course_data)
                db.session.add(course)
            
            db.session.commit()
            print("Sample courses created")

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
