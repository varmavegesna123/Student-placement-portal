from flask import Flask, render_template, redirect, url_for, flash, request, abort
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
from datetime import datetime

from config import Config
from models import db, User, Student, Company, Job, Application
from forms import LoginForm, StudentRegisterForm, CompanyRegisterForm, StudentProfileForm, JobForm

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- Routes ---

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and check_password_hash(user.password, form.password.data):
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Login Unsuccessful. Please check email and password', 'danger')
    return render_template('login.html', form=form)

@app.route('/register/student', methods=['GET', 'POST'])
def register_student():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    form = StudentRegisterForm()
    if form.validate_on_submit():
        hashed_pw = generate_password_hash(form.password.data)
        user = User(email=form.email.data, password=hashed_pw, role='student')
        db.session.add(user)
        db.session.commit()
        
        student = Student(user_id=user.id, name=form.name.data)
        db.session.add(student)
        db.session.commit()
        
        flash('Account created! You can now login.', 'success')
        return redirect(url_for('login'))
    return render_template('register_student.html', form=form)

@app.route('/register/company', methods=['GET', 'POST'])
def register_company():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    form = CompanyRegisterForm()
    if form.validate_on_submit():
        hashed_pw = generate_password_hash(form.password.data)
        user = User(email=form.email.data, password=hashed_pw, role='company')
        db.session.add(user)
        db.session.commit()
        
        company = Company(user_id=user.id, company_name=form.company_name.data)
        db.session.add(company)
        db.session.commit()
        
        flash('Account created! Please wait for admin approval.', 'info')
        return redirect(url_for('login'))
    return render_template('register_company.html', form=form)

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'student':
        return render_template('student_dashboard.html', student=current_user.student_profile)
    elif current_user.role == 'company':
        if not current_user.company_profile.approved:
            flash('Your company is not yet approved by the admin.', 'warning')
            return render_template('pending_approval.html')
        return render_template('company_dashboard.html', company=current_user.company_profile)
    elif current_user.role == 'admin':
        return render_template('admin_dashboard.html')
    return redirect(url_for('index'))

# --- Student Features ---

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if current_user.role != 'student':
        abort(403)
    form = StudentProfileForm()
    student = current_user.student_profile
    if form.validate_on_submit():
        student.branch = form.branch.data
        student.cgpa = form.cgpa.data
        student.skills = form.skills.data
        if form.resume.data:
            filename = secure_filename(f"{student.id}_{form.resume.data.filename}")
            form.resume.data.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            student.resume = filename
        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('profile'))
    elif request.method == 'GET':
        form.branch.data = student.branch
        form.cgpa.data = student.cgpa
        form.skills.data = student.skills
    return render_template('profile.html', form=form, student=student)

@app.route('/jobs')
@login_required
def jobs():
    search_query = request.args.get('q', '').strip()
    query = Job.query.join(Company)
    
    if search_query:
        query = query.filter(
            (Job.title.ilike(f'%{search_query}%')) | 
            (Company.company_name.ilike(f'%{search_query}%'))
        )
        
    job_list = query.order_by(Job.date_posted.desc()).all()
    return render_template('job_listings.html', jobs=job_list, search_query=search_query)

@app.route('/apply/<int:job_id>')
@login_required
def apply(job_id):
    if current_user.role != 'student':
        abort(403)
    job = Job.query.get_or_404(job_id)
    existing = Application.query.filter_by(job_id=job_id, student_id=current_user.student_profile.id).first()
    if existing:
        flash('You have already applied for this job.', 'info')
    else:
        new_app = Application(job_id=job_id, student_id=current_user.student_profile.id)
        db.session.add(new_app)
        db.session.commit()
        flash('Application submitted successfully!', 'success')
    return redirect(url_for('jobs'))

# --- Company Features ---

@app.route('/post-job', methods=['GET', 'POST'])
@login_required
def post_job():
    if current_user.role != 'company':
        abort(403)
    form = JobForm()
    if form.validate_on_submit():
        job = Job(company_id=current_user.company_profile.id,
                  title=form.title.data,
                  description=form.description.data,
                  salary=form.salary.data,
                  requirements=form.requirements.data)
        db.session.add(job)
        db.session.commit()
        flash('Job posted successfully!', 'success')
        return redirect(url_for('dashboard'))
    return render_template('post_job.html', form=form)

@app.route('/applicants/<int:job_id>')
@login_required
def view_applicants(job_id):
    if current_user.role != 'company':
        abort(403)
    job = Job.query.get_or_404(job_id)
    if job.company_id != current_user.company_profile.id:
        abort(403)
    return render_template('applicants.html', job=job)

@app.route('/update-status/<int:app_id>/<string:status>')
@login_required
def update_status(app_id, status):
    if current_user.role != 'company':
        abort(403)
    application = Application.query.get_or_404(app_id)
    if application.job.company_id != current_user.company_profile.id:
        abort(403)
    application.status = status
    db.session.commit()
    flash(f'Status updated to {status}', 'success')
    return redirect(url_for('view_applicants', job_id=application.job_id))

# --- Admin Features ---

@app.route('/admin/approve-companies')
@login_required
def approve_companies():
    if current_user.role != 'admin':
        abort(403)
    pending = Company.query.filter_by(approved=False).all()
    return render_template('admin_approve.html', companies=pending)

@app.route('/admin/approve/<int:company_id>')
@login_required
def approve_action(company_id):
    if current_user.role != 'admin':
        abort(403)
    company = Company.query.get_or_404(company_id)
    company.approved = True
    db.session.commit()
    flash(f'Approved {company.company_name}', 'success')
    return redirect(url_for('approve_companies'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Create default admin if not exists
        if not User.query.filter_by(role='admin').first():
            admin_pw = generate_password_hash('admin123')
            admin = User(email='admin@placement.com', password=admin_pw, role='admin')
            db.session.add(admin)
            db.session.commit()
            
        # Create a mock company and job to test search if database is empty
        if not Company.query.first():
            mock_comp_user = User(email='hr@technova.com', password=generate_password_hash('pass123'), role='company')
            db.session.add(mock_comp_user)
            db.session.commit()
            
            mock_comp = Company(user_id=mock_comp_user.id, company_name='TechNova Corp', description='A leading tech firm', approved=True)
            db.session.add(mock_comp)
            db.session.commit()
            
            mock_job = Job(
                company_id=mock_comp.id, 
                title='Software Engineer', 
                description='Looking for fresh graduates with strong knowledge in Python and React.',
                salary='8 LPA',
                requirements='Python, React, SQL'
            )
            db.session.add(mock_job)
            db.session.commit()
            
            mock_job2 = Job(
                company_id=mock_comp.id, 
                title='Data Consultant', 
                description='Seeking analytical minds for deep data research. SQL and Pandas skills preferred.',
                salary='7 LPA',
                requirements='SQL, Pandas, Python'
            )
            db.session.add(mock_job2)
            db.session.commit()

    app.run(debug=True)
