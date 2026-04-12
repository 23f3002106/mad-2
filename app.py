from flask import Flask, render_template, request, redirect, send_file, jsonify, make_response
import os, uuid
from sqlalchemy import or_, func, extract
from models import db, User, Role, Patient, Doctor, Appointment, Treatment, Availability, Payment, Department
from flask_security import Security, SQLAlchemyUserDatastore, login_user, login_required, roles_required, current_user, logout_user
from flask_security.utils import hash_password, verify_password
from datetime import date, timedelta, datetime
from flask_mail import Mail
from flask_caching import Cache
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
import io
import calendar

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

    # Seed default departments
    default_departments = [
        ('Cardiology',       'Heart and cardiovascular care'),
        ('Neurology',        'Brain and nervous system care'),
        ('Orthopedics',      'Bone and joint care'),
        ('Pediatrics',       'Child healthcare'),
        ('Dermatology',      'Skin care'),
        ('General Medicine', 'General outpatient care'),
        ('ENT',              'Ear, nose and throat'),
        ('Ophthalmology',    'Eye care'),
    ]
    for name, desc in default_departments:
        if not Department.query.filter_by(name=name).first():
            db.session.add(Department(name=name, description=desc))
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


# ─── Auth ─────────────────────────────────────────────────────────────────────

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
        username = request.form['username'].strip()
        password = request.form['password']
        contact  = request.form['contact'].strip()
        address  = request.form['address'].strip()
        email    = request.form['email'].strip().lower()

        # Duplicate checks before touching the DB
        if user_datastore.find_user(username=username):
            return "Username already taken", 400
        if user_datastore.find_user(email=email):
            return "Email already registered", 400

        try:
            user = user_datastore.create_user(
                username=username, email=email,
                password=hash_password(password),
                roles=['Patient'], active=True
            )
            db.session.commit()
            patient = Patient(user_id=user.id, contact=contact, address=address)
            db.session.add(patient)
            db.session.commit()
            return redirect('/login')
        except Exception as e:
            db.session.rollback()
            return f"Registration failed: {str(e)}", 400

    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect('/login')


# ─── Page Routes (render only, no Jinja vars) ─────────────────────────────────

@app.route('/')
def home():
    if current_user.is_authenticated:
        if current_user.has_role('Admin'):   return redirect('/admin')
        elif current_user.has_role('Doctor'): return redirect('/doctor')
        elif current_user.has_role('Patient'):return redirect('/patient')
    return redirect('/login')

@app.route('/admin')
@login_required
@roles_required('Admin')
def admin_dashboard():
    return render_template("admin_dashboard.html")

@app.route('/doctor')
@login_required
@roles_required('Doctor')
def doctor_dashboard():
    return render_template("doctor_dashboard.html")

@app.route('/patient')
@login_required
@roles_required('Patient')
def patient_dashboard():
    return render_template("patient_dashboard.html")

@app.route('/add_doctor')
@login_required
@roles_required('Admin')
def add_doctor():
    return render_template("add_doctor.html")

@app.route('/view_doctors')
@login_required
@roles_required('Admin')
def view_doctors():
    return render_template("view_doctors.html")

@app.route('/view_patients')
@login_required
@roles_required('Admin')
def view_patients():
    return render_template("view_patients.html")

@app.route('/search_doctor')
@login_required
@roles_required('Admin')
def search_doctor():
    return render_template("search_doctor.html")

@app.route('/search_patient')
@login_required
@roles_required('Admin')
def search_patient():
    return render_template("search_patient.html")

@app.route('/update_doctor/<int:id>')
@login_required
@roles_required('Admin')
def update_doctor(id):
    return render_template('update_doctor.html')

@app.route('/availability')
@login_required
@roles_required('Doctor')
def availability():
    return render_template("availability.html")

@app.route('/my_patients')
@login_required
@roles_required('Doctor')
def my_patients():
    return render_template("my_patients.html")

@app.route('/patient_history/<int:patient_id>')
@login_required
@roles_required('Doctor')
def patient_history(patient_id):
    return render_template("patient_history.html")

@app.route('/update_profile')
@login_required
@roles_required('Patient')
def update_profile():
    return render_template("update_profile.html")

@app.route('/search_doctors')
@login_required
@roles_required('Patient')
def search_doctors():
    return render_template("search_doctors.html")

@app.route('/doctor_slots/<int:doctor_id>')
@login_required
@roles_required('Patient')
def doctor_slots(doctor_id):
    return render_template("doctor_slots.html")

@app.route('/reschedule/<int:id>')
@login_required
@roles_required('Patient')
def reschedule(id):
    return render_template("reschedule.html")

@app.route('/appointments')
@login_required
@roles_required('Admin')
def view_appointments():
    return render_template("appointments.html")

@app.route('/add_treatment/<int:id>')
@login_required
@roles_required('Doctor')
def add_treatment(id):
    return render_template('add_treatment.html')

@app.route('/payment/<int:appointment_id>')
@login_required
@roles_required('Patient')
def payment_page(appointment_id):
    return render_template('payment.html')

@app.route('/analytics')
@login_required
@roles_required('Admin')
def analytics():
    return render_template('analytics.html')

@app.route('/reports')
@login_required
@roles_required('Admin')
def reports():
    return render_template('reports.html')

@app.route('/departments')
@login_required
@roles_required('Admin')
def departments():
    return render_template('departments.html')


# ─── Admin API ────────────────────────────────────────────────────────────────

@app.route('/api/admin/stats')
@login_required
@roles_required('Admin')
def api_admin_stats():
    return jsonify({
        "doctors":      Doctor.query.count(),
        "patients":     Patient.query.count(),
        "appointments": Appointment.query.count()
    })

@app.route('/api/add_doctor', methods=['POST'])
@login_required
@roles_required('Admin')
def api_add_doctor():
    data = request.json
    user = user_datastore.create_user(
        username=data['username'], email=data['email'],
        password=hash_password(data['password']),
        roles=['Doctor'], active=True
    )
    db.session.commit()
    doctor = Doctor(user_id=user.id, specialization=data['specialization'], experience=data['experience'], dept_id=data.get('dept_id'))
    db.session.add(doctor)
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Doctor added successfully"})

@app.route('/api/doctors')
@login_required
def api_doctors():
    doctors = Doctor.query.all()
    return jsonify([
        {
            "id": d.id,
            "username": d.user.username,
            "specialization": d.specialization,
            "experience": d.experience,
            "dept_id": d.dept_id,
            "department": d.department.name if d.department else "—"
        }
        for d in doctors
    ])

@app.route('/api/doctor/<int:id>')
@login_required
@roles_required('Admin')
def api_get_doctor(id):
    doctor = Doctor.query.get(id)
    return jsonify({
        "specialization": doctor.specialization,
        "experience": doctor.experience,
        "dept_id": doctor.dept_id
    })

@app.route('/api/update_doctor/<int:id>', methods=['POST'])
@login_required
@roles_required('Admin')
def api_update_doctor(id):
    data = request.json
    doctor = Doctor.query.get(id)
    doctor.specialization = data['specialization']
    doctor.experience = data['experience']
    doctor.dept_id = data.get('dept_id', doctor.dept_id)
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Doctor updated"})

@app.route('/api/remove_doctor/<int:id>')
@login_required
@roles_required('Admin')
def api_remove_doctor(id):
    doctor = Doctor.query.get(id)
    for appt in doctor.appointments:
        if appt.payment:
            db.session.delete(appt.payment)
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
    return jsonify({"message": "Doctor removed"})

@app.route('/api/blacklist_doctor/<int:id>')
@login_required
@roles_required('Admin')
def api_blacklist_doctor(id):
    doctor = Doctor.query.get(id)
    doctor.blacklisted = True
    db.session.commit()
    return jsonify({"message": "Doctor blacklisted"})

@app.route('/api/patients')
@login_required
@roles_required('Admin')
def api_patients():
    patients = db.session.query(Patient, User).join(User).all()
    return jsonify([
        {"id": p.id, "username": u.username, "contact": p.contact,
         "address": p.address, "blacklisted": p.blacklisted}
        for p, u in patients
    ])

@app.route('/api/remove_patient/<int:id>')
@login_required
@roles_required('Admin')
def api_remove_patient(id):
    patient = Patient.query.get(id)
    for appt in patient.appointments:
        if appt.payment:
            db.session.delete(appt.payment)
        if appt.treatment:
            db.session.delete(appt.treatment)
        db.session.delete(appt)
    user = User.query.get(patient.user_id)
    db.session.delete(patient)
    db.session.delete(user)
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Patient removed"})

@app.route('/api/blacklist_patient/<int:id>')
@login_required
@roles_required('Admin')
def api_blacklist_patient(id):
    patient = Patient.query.get(id)
    patient.blacklisted = True
    db.session.commit()
    return jsonify({"message": "Patient blacklisted"})

@app.route('/api/appointments')
@login_required
@roles_required('Admin')
def api_appointments():
    appointments = Appointment.query.all()
    return jsonify([
        {
            "id": a.id,
            "patient": a.patient.user.username,
            "doctor":  a.doctor.user.username,
            "date":    str(a.date),
            "time":    a.time_slot,
            "status":  a.status,
            "treatment": {
                "diagnosis":    a.treatment.diagnosis,
                "prescription": a.treatment.prescription,
                "notes":        a.treatment.notes
            } if a.treatment else None
        } for a in appointments
    ])

@app.route('/api/search_doctor', methods=['POST'])
@login_required
@roles_required('Admin')
def api_search_doctor():
    search = request.json.get("search", "")
    doctors = Doctor.query.filter(
        or_(Doctor.specialization.contains(search),
            Doctor.user.has(User.username.contains(search)))
    ).all()
    return jsonify([
        {"id": d.id, "username": d.user.username, "specialization": d.specialization}
        for d in doctors
    ])

@app.route('/api/search_patient', methods=['POST'])
@login_required
@roles_required('Admin')
def api_search_patient():
    search = request.json.get("search", "").lower()
    return jsonify(search_patient_cached(search))

@cache.memoize(timeout=300)
def search_patient_cached(search):
    patients = db.session.query(Patient.id, Patient.contact, User.username).join(User).filter(
        or_(
            Patient.contact.ilike(f"%{search}%"),
            User.username.ilike(f"%{search}%"),
            Patient.id.cast(db.String).ilike(f"%{search}%")
        )
    ).all()
    return [{"id": p.id, "contact": p.contact, "username": p.username} for p in patients]


# ─── Doctor API ───────────────────────────────────────────────────────────────

@app.route('/api/doctor/appointments')
@login_required
@roles_required('Doctor')
def api_doctor_dashboard():
    doctor = current_user.doctor
    today  = date.today()
    week   = today + timedelta(days=7)

    today_data = Appointment.query.filter_by(doctor_id=doctor.id, date=today).all()
    week_data  = Appointment.query.filter(
        Appointment.doctor_id == doctor.id,
        Appointment.date >= today,
        Appointment.date <= week
    ).all()

    def fmt(a):
        return {"id": a.id, "patient": a.patient.user.username,
                "patient_id": a.patient_id, "date": str(a.date),
                "time": a.time_slot, "status": a.status}

    return jsonify({"today": [fmt(a) for a in today_data],
                    "week":  [fmt(a) for a in week_data]})

@app.route('/api/update_status/<int:id>/<string:status>')
@login_required
@roles_required('Doctor')
def api_update_status(id, status):
    appointment = Appointment.query.get(id)
    if appointment.status != "Booked":
        return jsonify({"error": "Cannot change status"})
    appointment.status = status
    db.session.commit()
    return jsonify({"message": "Status updated"})

@app.route('/api/add_treatment/<int:id>', methods=['POST'])
@login_required
@roles_required('Doctor')
def api_add_treatment(id):
    data = request.json
    treatment = Treatment(
        appointment_id=id,
        diagnosis=data['diagnosis'],
        prescription=data['prescription'],
        notes=data['notes']
    )
    db.session.add(treatment)
    db.session.commit()
    return jsonify({"message": "Treatment added successfully"})

@app.route('/api/my_patients')
@login_required
@roles_required('Doctor')
def api_my_patients():
    doctor = current_user.doctor
    appointments = Appointment.query.filter_by(doctor_id=doctor.id).all()
    patient_ids, patients = set(), []
    for a in appointments:
        if a.patient_id not in patient_ids:
            patient_ids.add(a.patient_id)
            patients.append(a.patient)
    return jsonify([
        {"id": p.id, "username": p.user.username,
         "contact": p.contact, "address": p.address}
        for p in patients
    ])

@app.route('/api/patient_history/<int:patient_id>')
@login_required
@roles_required('Doctor')
def api_patient_history(patient_id):
    appointments = Appointment.query.filter_by(patient_id=patient_id).all()
    return jsonify([
        {
            "id": a.id, "date": str(a.date), "status": a.status,
            "treatment": {
                "diagnosis":    a.treatment.diagnosis,
                "prescription": a.treatment.prescription,
                "notes":        a.treatment.notes
            } if a.treatment else None
        } for a in appointments
    ])

@app.route('/api/availability', methods=['GET', 'POST'])
@login_required
@roles_required('Doctor')
def api_availability():
    doctor = current_user.doctor
    if request.method == 'POST':
        data = request.json
        selected_date = datetime.strptime(data['date'], "%Y-%m-%d").date()
        time_slot = data['time']

        if selected_date < date.today() or selected_date > date.today() + timedelta(days=7):
            return jsonify({"error": "Only next 7 days allowed"})

        # Prevent duplicate availability slots for the same doctor/date/time
        existing_slot = Availability.query.filter_by(
            doctor_id=doctor.id, date=selected_date, time_slot=time_slot
        ).first()
        if existing_slot:
            return jsonify({"error": "Slot already exists for this date and time"})

        # Prevent adding a slot that already has a booked/completed appointment
        existing_appt = Appointment.query.filter(
            Appointment.doctor_id == doctor.id,
            Appointment.date == selected_date,
            Appointment.time_slot == time_slot,
            Appointment.status.in_(["Booked", "Completed"])
        ).first()
        if existing_appt:
            return jsonify({"error": "You already have an appointment at this time"})

        avail = Availability(doctor_id=doctor.id, date=selected_date, time_slot=time_slot)
        db.session.add(avail)
        db.session.commit()
        cache.clear()
        return jsonify({"message": "Slot added"})
    slots = Availability.query.filter_by(doctor_id=doctor.id).all()
    return jsonify([
        {"id": s.id, "date": str(s.date), "time_slot": s.time_slot}
        for s in slots
    ])

@app.route('/api/delete_slot/<int:id>')
@login_required
@roles_required('Doctor')
def api_delete_slot(id):
    slot = Availability.query.get(id)
    db.session.delete(slot)
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Deleted"})


# ─── Patient API ──────────────────────────────────────────────────────────────

@app.route('/api/patient/dashboard')
@login_required
@roles_required('Patient')
def api_patient_dashboard():
    patient = current_user.patient
    upcoming = Appointment.query.filter(
        Appointment.patient_id == patient.id,
        Appointment.date >= date.today()
    ).all()
    past = Appointment.query.filter(
        Appointment.patient_id == patient.id,
        Appointment.date < date.today()
    ).all()

    def fmt(a):
        return {
            "id":     a.id,
            "doctor": a.doctor.user.username,
            "date":   str(a.date),
            "time":   a.time_slot,
            "status": a.status,
            "payment_status": "Paid" if a.payment else "Unpaid",
            "treatment": {
                "diagnosis":    a.treatment.diagnosis,
                "prescription": a.treatment.prescription,
                "notes":        a.treatment.notes
            } if a.treatment else None
        }

    return jsonify({"upcoming": [fmt(a) for a in upcoming],
                    "past":     [fmt(a) for a in past]})

@app.route('/api/profile')
@login_required
@roles_required('Patient')
def api_profile():
    patient = current_user.patient
    return jsonify({"contact": patient.contact, "address": patient.address})

@app.route('/api/update_profile', methods=['POST'])
@login_required
@roles_required('Patient')
def api_update_profile():
    data = request.json
    patient = current_user.patient
    patient.contact = data['contact']
    patient.address = data['address']
    db.session.commit()
    return jsonify({"message": "Profile updated"})

@app.route('/api/search_doctors', methods=['POST'])
@login_required
def api_search_doctors():
    search = request.json.get("search", "")
    doctors = Doctor.query.join(User).filter(
        (User.username.contains(search)) |
        (Doctor.specialization.contains(search))
    ).all()
    return jsonify([
        {
            "id": d.id,
            "username": d.user.username,
            "specialization": d.specialization,
            "department": d.department.name if d.department else "—"
        }
        for d in doctors
    ])

@app.route('/api/doctor_slots/<int:doctor_id>')
@login_required
@roles_required('Patient')
def api_doctor_slots(doctor_id):
    slots = Availability.query.filter_by(doctor_id=doctor_id).all()
    return jsonify([
        {"id": s.id, "date": str(s.date), "time_slot": s.time_slot}
        for s in slots
    ])

@app.route('/api/book_slot/<int:slot_id>')
@login_required
@roles_required('Patient')
def api_book_slot(slot_id):
    slot    = Availability.query.get(slot_id)
    patient = current_user.patient

    # Doctor conflict: already has a Booked or Completed appointment at this time
    doctor_conflict = Appointment.query.filter(
        Appointment.doctor_id == slot.doctor_id,
        Appointment.date == slot.date,
        Appointment.time_slot == slot.time_slot,
        Appointment.status.in_(["Booked", "Completed"])
    ).first()
    if doctor_conflict:
        return jsonify({"error": "Doctor is not available at this time"})

    # Patient conflict: patient already has a Booked appointment at this time (any doctor)
    patient_conflict = Appointment.query.filter(
        Appointment.patient_id == patient.id,
        Appointment.date == slot.date,
        Appointment.time_slot == slot.time_slot,
        Appointment.status == "Booked"
    ).first()
    if patient_conflict:
        return jsonify({"error": "You already have an appointment at this time"})

    appt = Appointment(doctor_id=slot.doctor_id, patient_id=patient.id,
                       date=slot.date, time_slot=slot.time_slot, status="Booked")
    db.session.add(appt)
    db.session.delete(slot)
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Booked successfully"})

@app.route('/api/cancel/<int:id>')
@login_required
@roles_required('Patient')
def api_cancel(id):
    appt = Appointment.query.get(id)
    slot = Availability(doctor_id=appt.doctor_id, date=appt.date, time_slot=appt.time_slot)
    db.session.add(slot)
    appt.status = "Cancelled"
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Cancelled"})

@app.route('/api/reschedule/<int:appt_id>')
@login_required
@roles_required('Patient')
def api_reschedule_slots(appt_id):
    appt  = Appointment.query.get(appt_id)
    slots = Availability.query.filter_by(doctor_id=appt.doctor_id).all()
    return jsonify([
        {"id": s.id, "date": str(s.date), "time_slot": s.time_slot}
        for s in slots
    ])

@app.route('/api/reschedule_confirm/<int:appt_id>/<int:slot_id>')
@login_required
@roles_required('Patient')
def api_reschedule_confirm(appt_id, slot_id):
    appt = Appointment.query.get(appt_id)
    slot = Availability.query.get(slot_id)
    # Doctor conflict at new slot time (excluding the current appointment being rescheduled)
    doctor_conflict = Appointment.query.filter(
        Appointment.doctor_id == appt.doctor_id,
        Appointment.date == slot.date,
        Appointment.time_slot == slot.time_slot,
        Appointment.status.in_(["Booked", "Completed"]),
        Appointment.id != appt.id
    ).first()
    if doctor_conflict:
        return jsonify({"error": "Doctor is not available at this time"})

    # Patient conflict at new slot time (excluding the current appointment)
    patient_conflict = Appointment.query.filter(
        Appointment.patient_id == appt.patient_id,
        Appointment.date == slot.date,
        Appointment.time_slot == slot.time_slot,
        Appointment.status == "Booked",
        Appointment.id != appt.id
    ).first()
    if patient_conflict:
        return jsonify({"error": "You already have an appointment at this time"})

    old_slot = Availability(doctor_id=appt.doctor_id, date=appt.date, time_slot=appt.time_slot)
    db.session.add(old_slot)
    appt.date      = slot.date
    appt.time_slot = slot.time_slot
    db.session.delete(slot)
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Rescheduled successfully"})


# ─── Payment API ──────────────────────────────────────────────────────────────

CONSULTATION_FEE = 500.0

@app.route('/api/payment/<int:appointment_id>')
@login_required
@roles_required('Patient')
def api_payment_details(appointment_id):
    appt = Appointment.query.get(appointment_id)
    if not appt:
        return jsonify({"error": "Appointment not found"}), 404
    existing = Payment.query.filter_by(appointment_id=appointment_id).first()
    if existing:
        return jsonify({
            "paid": True,
            "amount":         existing.amount,
            "transaction_id": existing.transaction_id,
            "paid_on":        str(existing.paid_on),
            "doctor":         appt.doctor.user.username,
            "date":           str(appt.date),
            "diagnosis":      appt.treatment.diagnosis if appt.treatment else None
        })
    return jsonify({
        "paid":      False,
        "amount":    CONSULTATION_FEE,
        "doctor":    appt.doctor.user.username,
        "date":      str(appt.date),
        "diagnosis": appt.treatment.diagnosis if appt.treatment else None
    })

@app.route('/api/pay/<int:appointment_id>', methods=['POST'])
@login_required
@roles_required('Patient')
def api_pay(appointment_id):
    appt = Appointment.query.get(appointment_id)
    if not appt:
        return jsonify({"error": "Appointment not found"}), 404
    existing = Payment.query.filter_by(appointment_id=appointment_id).first()
    if existing:
        return jsonify({"error": "Already paid", "transaction_id": existing.transaction_id})
    txn_id  = "TXN-" + uuid.uuid4().hex[:12].upper()
    payment = Payment(appointment_id=appointment_id, amount=CONSULTATION_FEE,
                      transaction_id=txn_id, paid_on=date.today())
    db.session.add(payment)
    db.session.commit()
    return jsonify({"message": "Payment successful", "transaction_id": txn_id})


# ─── Department API ──────────────────────────────────────────────────────────

@app.route('/api/departments')
@login_required
def api_departments():
    departments = Department.query.all()
    return jsonify([
        {"id": d.id, "name": d.name, "description": d.description,
         "doctor_count": len(d.doctors)}
        for d in departments
    ])

@app.route('/api/add_department', methods=['POST'])
@login_required
@roles_required('Admin')
def api_add_department():
    data = request.json
    if Department.query.filter_by(name=data['name']).first():
        return jsonify({"error": "Department already exists"})
    dept = Department(name=data['name'], description=data.get('description', ''))
    db.session.add(dept)
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Department added", "id": dept.id})

@app.route('/api/update_department/<int:id>', methods=['POST'])
@login_required
@roles_required('Admin')
def api_update_department(id):
    data = request.json
    dept = Department.query.get(id)
    if not dept:
        return jsonify({"error": "Department not found"}), 404
    dept.name = data.get('name', dept.name)
    dept.description = data.get('description', dept.description)
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Department updated"})

@app.route('/api/delete_department/<int:id>')
@login_required
@roles_required('Admin')
def api_delete_department(id):
    dept = Department.query.get(id)
    if not dept:
        return jsonify({"error": "Department not found"}), 404
    if dept.doctors:
        return jsonify({"error": "Cannot delete department with assigned doctors"})
    db.session.delete(dept)
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Department deleted"})

@app.route('/api/department/<int:id>/doctors')
@login_required
def api_department_doctors(id):
    dept = Department.query.get(id)
    if not dept:
        return jsonify({"error": "Department not found"}), 404
    return jsonify([
        {
            "id": d.id,
            "username": d.user.username,
            "specialization": d.specialization,
            "experience": d.experience
        } for d in dept.doctors
    ])

# ─── Analytics API ────────────────────────────────────────────────────────────

@app.route('/api/analytics')
@login_required
@roles_required('Admin')
def api_analytics():
    year_arg = request.args.get('year', type=int)
    month_arg = request.args.get('month', type=int)

    if year_arg and month_arg:
        start_date = date(year_arg, month_arg, 1)
        last_day = calendar.monthrange(year_arg, month_arg)[1]
        end_date = date(year_arg, month_arg, last_day)

        total     = Appointment.query.filter(Appointment.date >= start_date, Appointment.date <= end_date).count()
        completed = Appointment.query.filter(Appointment.date >= start_date, Appointment.date <= end_date, Appointment.status == 'Completed').count()
        cancelled = Appointment.query.filter(Appointment.date >= start_date, Appointment.date <= end_date, Appointment.status == 'Cancelled').count()
        revenue   = db.session.query(func.sum(Payment.amount)).join(Appointment).filter(Appointment.date >= start_date, Appointment.date <= end_date).scalar() or 0

        spec_rows = db.session.query(
            Doctor.specialization, func.count(Appointment.id).label('count')
        ).join(Appointment, Appointment.doctor_id == Doctor.id) \
         .filter(Appointment.date >= start_date, Appointment.date <= end_date) \
         .group_by(Doctor.specialization).all()

        status_rows = db.session.query(
            Appointment.status, func.count(Appointment.id).label('count')
        ).filter(Appointment.date >= start_date, Appointment.date <= end_date).group_by(Appointment.status).all()

        doctor_rows = db.session.query(
            User.username, func.count(Appointment.id).label('count')
        ).join(Doctor, Doctor.user_id == User.id) \
         .join(Appointment, Appointment.doctor_id == Doctor.id) \
         .filter(Appointment.date >= start_date, Appointment.date <= end_date) \
         .group_by(User.username) \
         .order_by(func.count(Appointment.id).desc()).limit(5).all()
        
        today = date(year_arg, month_arg, 1)

    else:
        total     = Appointment.query.count()
        completed = Appointment.query.filter_by(status='Completed').count()
        cancelled = Appointment.query.filter_by(status='Cancelled').count()
        revenue   = db.session.query(func.sum(Payment.amount)).scalar() or 0

        spec_rows = db.session.query(
            Doctor.specialization, func.count(Appointment.id).label('count')
        ).join(Appointment, Appointment.doctor_id == Doctor.id) \
         .group_by(Doctor.specialization).all()

        status_rows = db.session.query(
            Appointment.status, func.count(Appointment.id).label('count')
        ).group_by(Appointment.status).all()

        doctor_rows = db.session.query(
            User.username, func.count(Appointment.id).label('count')
        ).join(Doctor, Doctor.user_id == User.id) \
         .join(Appointment, Appointment.doctor_id == Doctor.id) \
         .group_by(User.username) \
         .order_by(func.count(Appointment.id).desc()).limit(5).all()
        
        today = date.today()

    trend = []
    for i in range(5, -1, -1):
        m = today.month - i
        y = today.year
        while m <= 0:
            m += 12
            y -= 1
        start_date = date(y, m, 1)
        last_day = calendar.monthrange(y, m)[1]
        end_date = date(y, m, last_day)

        count = Appointment.query.filter(
            Appointment.date >= start_date,
            Appointment.date <= end_date
        ).count()
        trend.append({"month": start_date.strftime('%b %Y'), "count": count})

    return jsonify({
        "summary": {
            "total_appointments": total,
            "completed":   completed,
            "cancelled":   cancelled,
            "total_revenue": round(revenue, 2)
        },
        "trend":            trend,
        "specializations":  [{"specialization": r.specialization, "count": r.count} for r in spec_rows],
        "status_breakdown": [{"status": r.status, "count": r.count} for r in status_rows],
        "top_doctors":      [{"name": r.username, "count": r.count} for r in doctor_rows]
    })


# ─── Reports API ──────────────────────────────────────────────────────────────

@app.route('/api/report/<int:year>/<int:month>')
@login_required
@roles_required('Admin')
def api_report(year, month):
    start_date = date(year, month, 1)
    last_day = calendar.monthrange(year, month)[1]
    end_date = date(year, month, last_day)

    appts     = Appointment.query.filter(
        Appointment.date >= start_date,
        Appointment.date <= end_date
    ).all()
    completed = sum(1 for a in appts if a.status == 'Completed')
    cancelled = sum(1 for a in appts if a.status == 'Cancelled')
    revenue   = sum(a.payment.amount for a in appts if a.payment)
    return jsonify({
        "total_appointments": len(appts),
        "completed": completed,
        "cancelled": cancelled,
        "revenue":   round(revenue, 2),
        "appointments": [
            {
                "patient": a.patient.user.username,
                "doctor":  a.doctor.user.username,
                "date":    str(a.date),
                "status":  a.status,
                "payment": a.payment.amount if a.payment else None
            } for a in appts
        ]
    })

@app.route('/api/report/pdf/<int:year>/<int:month>')
@login_required
@roles_required('Admin')
def api_report_pdf(year, month):
    import calendar
    start_date = date(year, month, 1)
    last_day = calendar.monthrange(year, month)[1]
    end_date = date(year, month, last_day)
    
    appts      = Appointment.query.filter(
        Appointment.date >= start_date,
        Appointment.date <= end_date
    ).all()
    completed  = sum(1 for a in appts if a.status == 'Completed')
    cancelled  = sum(1 for a in appts if a.status == 'Cancelled')
    revenue    = sum(a.payment.amount for a in appts if a.payment)
    month_name = calendar.month_name[month]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=2*cm, rightMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    elems  = []

    elems.append(Paragraph(f"Hospital Monthly Report — {month_name} {year}", styles['Title']))
    elems.append(Spacer(1, 0.4*cm))
    elems.append(Paragraph(f"Generated on {date.today().strftime('%d %B %Y')}", styles['Normal']))
    elems.append(Spacer(1, 0.6*cm))

    summary_data = [
        ['Metric', 'Value'],
        ['Total Appointments', str(len(appts))],
        ['Completed',          str(completed)],
        ['Cancelled',          str(cancelled)],
        ['Booked',             str(len(appts) - completed - cancelled)],
        ['Total Revenue',      f'Rs. {round(revenue, 2)}'],
    ]
    summary_table = Table(summary_data, colWidths=[8*cm, 6*cm])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND',    (0,0), (-1,0), colors.HexColor('#0d6efd')),
        ('TEXTCOLOR',     (0,0), (-1,0), colors.white),
        ('FONTNAME',      (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE',      (0,0), (-1,-1), 10),
        ('ROWBACKGROUNDS',(0,1), (-1,-1), [colors.whitesmoke, colors.white]),
        ('GRID',          (0,0), (-1,-1), 0.5, colors.grey),
        ('PADDING',       (0,0), (-1,-1), 6),
    ]))
    elems.append(summary_table)
    elems.append(Spacer(1, 0.8*cm))

    elems.append(Paragraph("Appointment Details", styles['Heading2']))
    elems.append(Spacer(1, 0.3*cm))

    rows = [['#', 'Patient', 'Doctor', 'Date', 'Status', 'Payment']]
    for i, a in enumerate(appts, 1):
        rows.append([
            str(i),
            a.patient.user.username,
            'Dr. ' + a.doctor.user.username,
            str(a.date), a.status,
            f"Rs.{a.payment.amount}" if a.payment else "Unpaid"
        ])
    if not appts:
        rows.append(['-', 'No appointments this month', '', '', '', ''])

    appt_table = Table(rows, colWidths=[1*cm, 4*cm, 4*cm, 3*cm, 2.5*cm, 2.5*cm])
    appt_table.setStyle(TableStyle([
        ('BACKGROUND',    (0,0), (-1,0), colors.HexColor('#343a40')),
        ('TEXTCOLOR',     (0,0), (-1,0), colors.white),
        ('FONTNAME',      (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE',      (0,0), (-1,-1), 8),
        ('ROWBACKGROUNDS',(0,1), (-1,-1), [colors.whitesmoke, colors.white]),
        ('GRID',          (0,0), (-1,-1), 0.4, colors.lightgrey),
        ('PADDING',       (0,0), (-1,-1), 5),
        ('ALIGN',         (0,0), (0,-1), 'CENTER'),
    ]))
    elems.append(appt_table)
    doc.build(elems)
    buf.seek(0)

    response = make_response(buf.read())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'attachment; filename=report_{year}_{month:02d}.pdf'
    return response


# ─── CSV Export ───────────────────────────────────────────────────────────────

@app.route("/export_csv")
@login_required
def export_csv_route():
    from tasks import export_csv
    patient = Patient.query.filter_by(user_id=current_user.id).first()
    export_csv.delay(patient.id, current_user.email)
    return "CSV export started. You will receive email once completed."

@app.route("/download_csv")
@login_required
def download_csv():
    filename = f"exports/treatment_{current_user.username}.csv"
    if os.path.exists(filename):
        return send_file(filename, as_attachment=True)
    return "CSV not generated yet. Please export first."


# ─── PWA ──────────────────────────────────────────────────────────────────────

@app.route('/manifest.json')
def manifest():
    return send_file('manifest.json', mimetype='application/manifest+json')

@app.route('/service-worker.js')
def service_worker():
    response = send_file('service-worker.js', mimetype='application/javascript')
    response.headers['Service-Worker-Allowed'] = '/'
    return response


if __name__ == "__main__":
    app.run(debug=True)