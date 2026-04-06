from flask import Flask, render_template, request, redirect
import os
from sqlalchemy import or_
from models import db, User, Role, Patient ,Doctor , Appointment ,Treatment , Availability
from flask_security import Security, SQLAlchemyUserDatastore, login_user, login_required, roles_required, current_user, logout_user
from flask_security.utils import hash_password, verify_password
from datetime import date, timedelta , datetime
from flask_mail import Mail
from flask_caching import Cache

mail = Mail()
cache = Cache()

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

app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = '23f3002106@ds.study.iitm.ac.in'
app.config['MAIL_PASSWORD'] = 'apqootrgawouvyep'
app.config['MAIL_DEFAULT_SENDER'] = '23f3002106@ds.study.iitm.ac.in'

app.config['CACHE_TYPE'] = 'RedisCache'
app.config['CACHE_REDIS_URL'] = 'redis://localhost:6379/1'
app.config['CACHE_DEFAULT_TIMEOUT'] = 300

mail.init_app(app)
cache.init_app(app)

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
            if user.doctor and user.doctor.blacklisted:
                return "Doctor is blacklisted"
            if user.patient and user.patient.blacklisted:
                return "Patient is blacklisted"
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
    total_doctors = Doctor.query.count()
    total_patients = Patient.query.count()
    total_appointments = Appointment.query.count()

    return render_template("admin_dashboard.html",doctors=total_doctors,patients=total_patients,appointments=total_appointments)

@app.route('/doctor')
@login_required
@roles_required('Doctor')
def doctor_dashboard():
    doctor = current_user.doctor

    today = date.today()
    week = today + timedelta(days=7)

    today_appointments = Appointment.query.filter(Appointment.doctor_id == doctor.id,Appointment.date == today).all()

    week_appointments = Appointment.query.filter(Appointment.doctor_id == doctor.id,Appointment.date >= today,Appointment.date <= week).all()

    return render_template("doctor_dashboard.html",today_appointments=today_appointments,week_appointments=week_appointments)

@app.route('/add_doctor', methods=['GET', 'POST'])
@login_required
@roles_required('Admin')
def add_doctor():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        specialization = request.form['specialization']
        experience = request.form['experience']
        email = request.form['email']

        user = user_datastore.create_user(
            username=username,
            email=email,
            password=hash_password(password),
            roles=['Doctor'],
            active=True
        )
        db.session.commit()
        doctor = Doctor(user_id=user.id,specialization=specialization,experience=experience)
        db.session.add(doctor)
        db.session.commit()
        cache.clear()
        return redirect('/admin')
    return render_template("add_doctor.html")

@app.route('/view_doctors')
@login_required
@roles_required('Admin')
@cache.cached(timeout=300)
def view_doctors():
    print("Fetching doctors from DB")
    doctors = Doctor.query.all()
    return render_template("view_doctors.html", doctors=doctors)

@app.route('/search_doctor', methods=['GET', 'POST'])
@login_required
@roles_required('Admin')
def search_doctor():
    if request.method == 'POST':
        search = request.form['search']
        doctors = Doctor.query.filter(
            or_(
                Doctor.specialization.contains(search),
                Doctor.user.has(User.username.contains(search))
            )
        ).all()
        return render_template("view_doctors.html", doctors=doctors)
    return render_template("search_doctor.html")

@app.route('/update_doctor/<int:id>', methods=['GET', 'POST'])
@login_required
@roles_required('Admin')
def update_doctor(id):
    doctor = Doctor.query.get(id)

    if request.method == 'POST':
        doctor.specialization = request.form['specialization']
        doctor.experience = request.form['experience']
        db.session.commit()
        cache.clear()
        return redirect('/view_doctors')
    return render_template('update_doctor.html', doctor=doctor)

@app.route('/remove_doctor/<int:id>')
@login_required
@roles_required('Admin')
def remove_doctor(id):
    doctor = Doctor.query.get(id)
    for appt in doctor.appointments:
        if appt.treatment:
            db.session.delete(appt.treatment)
        db.session.delete(appt)

    for avail in doctor.availability:
        db.session.delete(avail)

    user = User.query.get(doctor.user_id)
    db.session.delete(doctor)
    db.session.delete(user)
    db.session.commit()
    cache.clear()
    return redirect('/view_doctors')

@app.route('/availability', methods=['GET', 'POST'])
@login_required
@roles_required('Doctor')
def availability():
    doctor = current_user.doctor

    if request.method == 'POST':
        selected_date = datetime.strptime(request.form['date'], "%Y-%m-%d").date()
        time_slot = request.form['time']
        if selected_date < date.today() or selected_date > date.today() + timedelta(days=7):
            return "You can only add availability for next 7 days"
        
        existing = Availability.query.filter_by(
            doctor_id=doctor.id,
            date=selected_date,
            time_slot=time_slot
        ).first()

        if existing:
            return "Slot already exists!"
        
        avail = Availability(doctor_id=doctor.id,date=selected_date,time_slot=time_slot)
        db.session.add(avail)
        db.session.commit()
        cache.clear()
        return redirect('/availability')
    slots = Availability.query.filter_by(doctor_id=doctor.id).all()

    return render_template("availability.html", slots=slots)

@app.route('/blacklist_doctor/<int:id>')
@login_required
@roles_required('Admin')
def blacklist_doctor(id):
    doctor = Doctor.query.get(id)
    doctor.blacklisted = True
    db.session.commit()
    return redirect('/view_doctors')

@app.route('/my_patients')
@login_required
@roles_required('Doctor')
def my_patients():
    doctor = current_user.doctor
    appointments = Appointment.query.filter_by(doctor_id=doctor.id).all()
    patient_ids = set()
    patients = []
    for a in appointments:
        if a.patient_id not in patient_ids:
            patient_ids.add(a.patient_id)
            patients.append(a.patient)
    return render_template("my_patients.html", patients=patients)

@app.route('/patient')
@login_required
@roles_required('Patient')
def patient_dashboard():
    patient = current_user.patient

    upcoming = Appointment.query.filter(
        Appointment.patient_id == patient.id,
        Appointment.date >= date.today()
    ).all()

    past = Appointment.query.filter(
        Appointment.patient_id == patient.id,
        Appointment.date < date.today()
    ).all()

    return render_template(
        "patient_dashboard.html",
        upcoming=upcoming,
        past=past
    )

@app.route('/update_profile', methods=['GET', 'POST'])
@login_required
@roles_required('Patient')
def update_profile():
    patient = current_user.patient

    if request.method == 'POST':
        patient.contact = request.form['contact']
        patient.address = request.form['address']
        db.session.commit()
        return redirect('/patient')

    return render_template("update_profile.html", patient=patient)

@cache.memoize(timeout=300)
def search_patient_cached(search):
    print("Fetching patients from DB")
    patients = db.session.query(
        Patient.id,
        Patient.contact,
        User.username
    ).join(User).filter(
        or_(
            Patient.contact.ilike(f"%{search}%"),
            User.username.ilike(f"%{search}%"),
            Patient.id.cast(db.String).ilike(f"%{search}%")
        )
    ).all()
    result = []
    for p in patients:
        result.append({
            "id": p.id,
            "contact": p.contact,
            "username": p.username
        })
    return result

@app.route('/search_patient', methods=['GET', 'POST'])
@login_required
@roles_required('Admin')
def search_patient():
    if request.method == 'POST':
        search = request.form['search'].strip().lower()
        patients = search_patient_cached(search)
        return render_template("view_patients.html", patients=patients)
    return render_template("search_patient.html")

@app.route('/patient_history/<int:patient_id>')
@login_required
@roles_required('Doctor')
def patient_history(patient_id):
    appointments = Appointment.query.filter_by(
        patient_id=patient_id
    ).all()

    return render_template("patient_history.html", appointments=appointments)

@app.route('/search_doctors', methods=['GET', 'POST'])
@login_required
@roles_required('Patient')
def search_doctors():
    if request.method == 'POST':
        search = request.form['search']

        doctors = Doctor.query.join(User).filter(
            (User.username.contains(search)) |
            (Doctor.specialization.contains(search))
        ).all()
    else:
        doctors = Doctor.query.all()

    return render_template("search_doctors.html", doctors=doctors)

@app.route('/doctor_slots/<int:doctor_id>')
@login_required
@roles_required('Patient')
@cache.cached(timeout=300)
def doctor_slots(doctor_id):
    print("Fetching slots from DB")
    slots = Availability.query.filter_by(doctor_id=doctor_id).all()
    return render_template("doctor_slots.html", slots=slots)

@app.route('/book_slot/<int:slot_id>')
@login_required
@roles_required('Patient')
def book_slot(slot_id):
    slot = Availability.query.get(slot_id)
    patient = current_user.patient

    doctor_conflict = Appointment.query.filter_by(
        doctor_id=slot.doctor_id,
        date=slot.date,
        time_slot=slot.time_slot,
        status="Booked"
    ).first()

    if doctor_conflict:
        return "Doctor already booked for this slot"

    patient_conflict = Appointment.query.filter_by(
        patient_id=patient.id,
        date=slot.date,
        time_slot=slot.time_slot,
        status="Booked"
    ).first()

    if patient_conflict:
        return "You already have appointment at this time"

    appt = Appointment(
        doctor_id=slot.doctor_id,
        patient_id=patient.id,
        date=slot.date,
        time_slot=slot.time_slot,
        status="Booked"
    )

    db.session.add(appt)
    db.session.delete(slot)
    db.session.commit()
    cache.clear()
    return redirect('/patient')

@app.route('/appointments')
@login_required
@roles_required('Admin')
def view_appointments():
    appointments = Appointment.query.all()
    return render_template("appointments.html", appointments=appointments)

@app.route('/cancel/<int:id>')
@login_required
@roles_required('Patient')
def cancel(id):
    appt = Appointment.query.get(id)
    slot = Availability(doctor_id=appt.doctor_id,date=appt.date,time_slot=appt.time_slot)
    db.session.add(slot)
    appt.status = "Cancelled"
    db.session.commit()
    cache.clear()
    return redirect('/patient')

@app.route('/reschedule/<int:id>')
@login_required
@roles_required('Patient')
def reschedule(id):
    appt = Appointment.query.get(id)
    slots = Availability.query.filter_by(doctor_id=appt.doctor_id).all()
    return render_template("reschedule.html", slots=slots, appt_id=id)

@app.route('/reschedule_confirm/<int:appt_id>/<int:slot_id>')
@login_required
@roles_required('Patient')
def reschedule_confirm(appt_id, slot_id):
    appt = Appointment.query.get(appt_id)
    slot = Availability.query.get(slot_id)

    old_slot = Availability(
        doctor_id=appt.doctor_id,
        date=appt.date,
        time_slot=appt.time_slot
    )
    db.session.add(old_slot)
    appt.date = slot.date
    appt.time_slot = slot.time_slot

    db.session.delete(slot)
    db.session.commit()
    cache.clear()
    return redirect('/patient')

@app.route('/delete_slot/<int:id>')
@login_required
@roles_required('Doctor')
def delete_slot(id):
    slot = Availability.query.get(id)
    db.session.delete(slot)
    db.session.commit()
    cache.clear()
    return redirect('/availability')

@app.route('/update_status/<int:id>/<string:status>')
@login_required
@roles_required('Doctor')
def update_status(id, status):
    appointment = Appointment.query.get(id)
    if appointment.status != "Booked":
        return "Cannot change status"
    appointment.status = status
    db.session.commit()
    return redirect('/doctor')

@app.route('/add_treatment/<int:id>', methods=['GET', 'POST'])
@login_required
@roles_required('Doctor')
def add_treatment(id):
    appointment = Appointment.query.get(id)

    if request.method == 'POST':
        diagnosis = request.form['diagnosis']
        prescription = request.form['prescription']
        notes = request.form['notes']

        treatment = Treatment(
            appointment_id=id,
            diagnosis=diagnosis,
            prescription=prescription,
            notes=notes
        )
        db.session.add(treatment)
        db.session.commit()
        return redirect('/doctor')

    return render_template('add_treatment.html', appointment=appointment)

@app.route('/remove_patient/<int:id>')
@login_required
@roles_required('Admin')
def remove_patient(id):
    patient = Patient.query.get(id)
    for appt in patient.appointments:
        if appt.treatment:
            db.session.delete(appt.treatment)
        db.session.delete(appt)
    user = User.query.get(patient.user_id)
    db.session.delete(patient)
    db.session.delete(user)
    db.session.commit()
    cache.clear()
    return redirect('/admin')

@app.route('/blacklist_patient/<int:id>')
@login_required
@roles_required('Admin')
def blacklist_patient(id):
    patient = Patient.query.get(id)
    patient.blacklisted = True
    db.session.commit()
    return redirect('/admin')


@app.route("/export_csv")
@login_required
def export_csv_route():
    from tasks import export_csv
    patient = Patient.query.filter_by(user_id=current_user.id).first()
    export_csv.delay(patient.id, current_user.email)
    return "CSV export started. You will receive email once completed."

from flask import send_file
import os

@app.route("/download_csv")
@login_required
def download_csv():
    filename = f"exports/treatment_{current_user.username}.csv"
    
    if os.path.exists(filename):
        return send_file(filename, as_attachment=True)
    else:
        return "CSV not generated yet. Please export first."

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