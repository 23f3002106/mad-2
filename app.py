from flask import Flask, render_template, request, redirect
import os
from models import db, User, Role, Patient
from flask_security import Security, SQLAlchemyUserDatastore, login_user, login_required, roles_required, current_user, logout_user
from flask_security.utils import hash_password, verify_password

app = Flask(__name__)
basedir = os.path.abspath(os.path.dirname(__file__))

app.config['SECRET_KEY'] = 'super-secret'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'hospital.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECURITY_PASSWORD_SALT'] = 'salt'
app.config['SECURITY_LOGIN_URL'] = '/security-login-disabled'
app.config['SECURITY_REGISTER_URL'] = '/security-register-disabled'
app.config['SECURITY_USERNAME_ENABLE'] = True
app.config['SECURITY_EMAIL_ENABLE'] = False
db.init_app(app)

user_datastore = SQLAlchemyUserDatastore(db, User, Role)
security = Security(app, user_datastore)

with app.app_context():
    db.create_all()
    if not user_datastore.find_role('Admin'):
        user_datastore.create_role(name='Admin')
        user_datastore.create_role(name='Doctor')
        user_datastore.create_role(name='Patient')
        db.session.commit()

    if not user_datastore.find_user(username='admin'):
        user_datastore.create_user(
            username='admin',
            email='admin@gmail.com',
            password=hash_password('admin123'),
            roles=['Admin'],
            active=True
        )
        db.session.commit()
        print("Admin created: admin/admin123")

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        user = user_datastore.find_user(username=username)
        if user and verify_password(password, user.password):
            login_user(user)

            if user.has_role('Admin'):
                return redirect('/admin')
            elif user.has_role('Doctor'):
                return redirect('/doctor')
            elif user.has_role('Patient'):
                return redirect('/patient')

        return "Invalid Username or Password"

    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        contact = request.form['contact']
        address = request.form['address']
        email = request.form['email']

        user = user_datastore.create_user(
            username=username,
            email=email,
            password=hash_password(password),
            roles=['Patient'],
            active=True
        )
        db.session.commit()

        patient = Patient(user_id=user.id, contact=contact, address=address)
        db.session.add(patient)
        db.session.commit()

        return redirect('/login')

    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect('/login')

@app.route('/admin')
@login_required
@roles_required('Admin')
def admin_dashboard():
    return render_template('admin_dashboard.html')

@app.route('/doctor')
@login_required
@roles_required('Doctor')
def doctor_dashboard():
    return render_template('doctor_dashboard.html')

@app.route('/patient')
@login_required
@roles_required('Patient')
def patient_dashboard():
    return render_template('patient_dashboard.html')

@app.route('/')
def home():
    if current_user.is_authenticated:
        if current_user.has_role('Admin'):
            return redirect('/admin')
        elif current_user.has_role('Doctor'):
            return redirect('/doctor')
        elif current_user.has_role('Patient'):
            return redirect('/patient')
    return redirect('/login')

if __name__ == "__main__":
    app.run(debug=True)