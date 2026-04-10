from flask import Flask, render_template, request, redirect, send_file, jsonify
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
    return render_template("admin_dashboard.html")

@app.route('/doctor')
@login_required
@roles_required('Doctor')
def doctor_dashboard():
    return render_template("doctor_dashboard.html")

@app.route('/add_doctor')
@login_required
@roles_required('Admin')
def add_doctor():
    return render_template("add_doctor.html")

@app.route('/api/add_doctor', methods=['POST'])
@login_required
@roles_required('Admin')
def api_add_doctor():
    data = request.json
    user = user_datastore.create_user(
        username=data['username'],
        email=data['email'],
        password=hash_password(data['password']),
        roles=['Doctor'],
        active=True
    )
    db.session.commit()
    doctor = Doctor(user_id=user.id, specialization=data['specialization'], experience=data['experience'])
    db.session.add(doctor)
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Doctor added successfully"})

@app.route('/view_doctors')
@login_required
@roles_required('Admin')
@cache.cached(timeout=300)
def view_doctors():
    print("Fetching doctors from DB")
    doctors = Doctor.query.all()
    return render_template("view_doctors.html", doctors=doctors)

@app.route('/search_doctor')
@login_required
@roles_required('Admin')
def search_doctor():
    return render_template("search_doctor.html")

@app.route('/update_doctor/<int:id>')
@login_required
@roles_required('Admin')
def update_doctor(id):
    return render_template('update_doctor.html')

@app.route('/api/doctor/<int:id>')
@login_required
@roles_required('Admin')
def api_get_doctor(id):
    doctor = Doctor.query.get(id)
    return jsonify({
        "specialization": doctor.specialization,
        "experience": doctor.experience
    })

@app.route('/api/update_doctor/<int:id>', methods=['POST'])
@login_required
@roles_required('Admin')
def api_update_doctor(id):
    data = request.json
    doctor = Doctor.query.get(id)
    doctor.specialization = data['specialization']
    doctor.experience = data['experience']
    db.session.commit()
    cache.clear()
    return jsonify({"message": "Doctor updated"})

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

@app.route('/availability')
@login_required
@roles_required('Doctor')
def availability():
    return render_template("availability.html")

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
    return render_template("my_patients.html")

@app.route('/api/my_patients')
@login_required
@roles_required('Doctor')
def api_my_patients():
    doctor = current_user.doctor
    appointments = Appointment.query.filter_by(doctor_id=doctor.id).all()
    patient_ids = set()
    patients = []
    for a in appointments:
        if a.patient_id not in patient_ids:
            patient_ids.add(a.patient_id)
            patients.append(a.patient)
    return jsonify([
        {
            "id": p.id,
            "username": p.user.username,
            "contact": p.contact,
            "address": p.address
        } for p in patients
    ])

@app.route('/patient')
@login_required
@roles_required('Patient')
def patient_dashboard():
    return render_template("patient_dashboard.html")

@app.route('/update_profile')
@login_required
@roles_required('Patient')
def update_profile():
    return render_template("update_profile.html")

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

@app.route('/search_patient')
@login_required
@roles_required('Admin')
def search_patient():
    return render_template("search_patient.html")

@app.route('/patient_history/<int:patient_id>')
@login_required
@roles_required('Doctor')
def patient_history(patient_id):
    return render_template("patient_history.html")

@app.route('/api/patient_history/<int:patient_id>')
@login_required
@roles_required('Doctor')
def api_patient_history(patient_id):
    appointments = Appointment.query.filter_by(patient_id=patient_id).all()
    return jsonify([
        {
            "id": a.id,
            "date": str(a.date),
            "status": a.status,
            "treatment": {
                "diagnosis": a.treatment.diagnosis,
                "prescription": a.treatment.prescription,
                "notes": a.treatment.notes
            } if a.treatment else None
        } for a in appointments
    ])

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

@app.route('/api/doctor_slots/<int:doctor_id>')
@login_required
@roles_required('Patient')
def api_doctor_slots(doctor_id):
    slots = Availability.query.filter_by(doctor_id=doctor_id).all()
    return jsonify([
        {"id": s.id, "date": str(s.date), "time_slot": s.time_slot}
        for s in slots
    ])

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
    return render_template("reschedule.html")

@app.route('/api/reschedule/<int:appt_id>')
@login_required
@roles_required('Patient')
def api_reschedule_slots(appt_id):
    appt = Appointment.query.get(appt_id)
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
    return jsonify({"message": "Rescheduled successfully"})

@app.route('/delete_slot/<int:id>')
@login_required
@roles_required('Doctor')
def delete_slot(id):
    slot = Availability.query.get(id)
    db.session.delete(slot)
    db.session.commit()
    cache.clear()
    return redirect('/availability')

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

@app.route('/add_treatment/<int:id>')
@login_required
@roles_required('Doctor')
def add_treatment(id):
    return render_template('add_treatment.html')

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

@app.route('/view_patients')
@login_required
@roles_required('Admin')
def view_patients():
    return render_template("view_patients.html")

@app.route('/api/patients')
@login_required
@roles_required('Admin')
def api_patients():
    patients = db.session.query(Patient, User).join(User).all()
    return jsonify([
        {
            "id": p.id,
            "username": u.username,
            "contact": p.contact,
            "address": p.address,
            "blacklisted": p.blacklisted
        } for p, u in patients
    ])

@app.route('/api/remove_patient/<int:id>')
@login_required
@roles_required('Admin')
def api_remove_patient(id):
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
    return jsonify({"message": "Patient removed"})

@app.route('/api/blacklist_patient/<int:id>')
@login_required
@roles_required('Admin')
def api_blacklist_patient(id):
    patient = Patient.query.get(id)
    patient.blacklisted = True
    db.session.commit()
    return jsonify({"message": "Patient blacklisted"})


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
    else:
        return "CSV not generated yet. Please export first."

@app.route('/api/admin/stats')
@login_required
@roles_required('Admin')
def api_admin_stats():
    return jsonify({
        "doctors": Doctor.query.count(),
        "patients": Patient.query.count(),
        "appointments": Appointment.query.count()
    })

@app.route('/api/doctors')
@login_required
def api_doctors():
    doctors = Doctor.query.all()
    return jsonify([
        {
            "id": d.id,
            "username": d.user.username,
            "specialization": d.specialization,
            "experience": d.experience
        } for d in doctors
    ])

@app.route('/api/appointments')
@login_required
def api_appointments():
    appointments = Appointment.query.all()

    data = []
    for a in appointments:
        data.append({
            "id": a.id,
            "patient": a.patient.user.username,
            "doctor": a.doctor.user.username,
            "date": str(a.date),
            "time": a.time_slot,
            "status": a.status,
            "treatment": {
                "diagnosis": a.treatment.diagnosis,
                "prescription": a.treatment.prescription,
                "notes": a.treatment.notes
            } if a.treatment else None
        })

    return jsonify(data)

@app.route('/api/doctor/appointments')
@login_required
@roles_required('Doctor')
def api_doctor_dashboard():
    doctor = current_user.doctor

    today = date.today()
    week = today + timedelta(days=7)

    today_data = Appointment.query.filter_by(
        doctor_id=doctor.id, date=today
    ).all()

    week_data = Appointment.query.filter(
        Appointment.doctor_id == doctor.id,
        Appointment.date >= today,
        Appointment.date <= week
    ).all()

    def format_data(a):
        return {
            "id": a.id,
            "patient": a.patient.user.username,
            "patient_id": a.patient_id,
            "date": str(a.date),
            "time": a.time_slot,
            "status": a.status
        }

    return jsonify({
        "today": [format_data(a) for a in today_data],
        "week": [format_data(a) for a in week_data]
    })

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

    def format_data(a):
        return {
            "id": a.id,
            "doctor": a.doctor.user.username,
            "date": str(a.date),
            "time": a.time_slot,
            "status": a.status,
            "treatment": {
                "diagnosis": a.treatment.diagnosis,
                "prescription": a.treatment.prescription,
                "notes": a.treatment.notes
            } if a.treatment else None
        }

    return jsonify({
        "upcoming": [format_data(a) for a in upcoming],
        "past": [format_data(a) for a in past]
    })

@app.route('/api/search_doctor', methods=['POST'])
@login_required
def api_search_doctor():
    search = request.json.get("search", "")

    doctors = Doctor.query.filter(
        or_(
            Doctor.specialization.contains(search),
            Doctor.user.has(User.username.contains(search))
        )
    ).all()

    return jsonify([
        {
            "id": d.id,
            "username": d.user.username,
            "specialization": d.specialization
        } for d in doctors
    ])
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
            "specialization": d.specialization
        } for d in doctors
    ])
@app.route('/api/search_patient', methods=['POST'])
@login_required
def api_search_patient():
    search = request.json.get("search", "").lower()
    return jsonify(search_patient_cached(search))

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
        
        avail = Availability(
            doctor_id=doctor.id,
            date=selected_date,
            time_slot=time_slot
        )

        db.session.add(avail)
        db.session.commit()
        cache.clear()

        return jsonify({"message": "Slot added"})

    slots = Availability.query.filter_by(doctor_id=doctor.id).all()

    return jsonify([
        {
            "id": s.id,
            "date": str(s.date),
            "time_slot": s.time_slot
        } for s in slots
    ])

@app.route('/api/book_slot/<int:slot_id>')
@login_required
def api_book_slot(slot_id):
    slot = Availability.query.get(slot_id)
    patient = current_user.patient

    doctor_conflict = Appointment.query.filter_by(
        doctor_id=slot.doctor_id,
        date=slot.date,
        time_slot=slot.time_slot,
        status="Booked"
    ).first()

    if doctor_conflict:
        return jsonify({"error": "Doctor already booked"})

    patient_conflict = Appointment.query.filter_by(
        patient_id=patient.id,
        date=slot.date,
        time_slot=slot.time_slot,
        status="Booked"
    ).first()

    if patient_conflict:
        return jsonify({"error": "Already booked"})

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

    return jsonify({"message": "Booked successfully"})

@app.route('/api/cancel/<int:id>')
@login_required
def api_cancel(id):
    appt = Appointment.query.get(id)

    slot = Availability(
        doctor_id=appt.doctor_id,
        date=appt.date,
        time_slot=appt.time_slot
    )

    db.session.add(slot)
    appt.status = "Cancelled"
    db.session.commit()
    cache.clear()

    return jsonify({"message": "Cancelled"})

@app.route('/api/delete_slot/<int:id>')
@login_required
def api_delete_slot(id):
    slot = Availability.query.get(id)
    db.session.delete(slot)
    db.session.commit()
    cache.clear()

    return jsonify({"message": "Deleted"})

@app.route('/manifest.json')
def manifest():
    return send_file('manifest.json', mimetype='application/manifest+json')

@app.route('/service-worker.js')
def service_worker():
    response = send_file('service-worker.js', mimetype='application/javascript')
    response.headers['Service-Worker-Allowed'] = '/'
    return response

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