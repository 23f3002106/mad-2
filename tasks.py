from celery_worker import celery
from models import Appointment, Patient, Doctor, User , Treatment
from flask_mail import Message
from app import mail
from datetime import date
import os

@celery.task
def daily_reminder():
    print("DAILY REMINDER STARTED")

    today = date.today()
    appointments = Appointment.query.filter(Appointment.date == today).all()

    print("Appointments found:", len(appointments))

    for appt in appointments:
        patient = Patient.query.get(appt.patient_id)
        doctor = Doctor.query.get(appt.doctor_id)

        user = User.query.get(patient.user_id)
        doctor_user = User.query.get(doctor.user_id)

        msg = Message(
            subject="Appointment Reminder",
            recipients=[user.email]
        )

        msg.body = f"""
Hello {user.username},
You have an appointment today.

Doctor: Dr. {doctor_user.username}
Time: {appt.time_slot}
"""

        mail.send(msg)
        print("Mail sent to", user.email)


@celery.task
def monthly_report():
    print("MONTHLY REPORT STARTED")

    if not os.path.exists("reports"):
        os.makedirs("reports")

    doctors = Doctor.query.all()

    for doctor in doctors:
        doctor_user = User.query.get(doctor.user_id)

        filename = f"reports/doctor_{doctor.id}.html"

        with open(filename, "w") as f:
            f.write(f"<h1>Monthly Report - Dr. {doctor_user.username}</h1>")

        msg = Message(
            subject="Monthly Report",
            recipients=[doctor_user.email]
        )

        with open(filename, "r") as f:
            msg.html = f.read()

        mail.send(msg)
        print("Report sent to", doctor_user.email)

@celery.task
def export_csv(patient_id, email):
    print("CSV EXPORT STARTED")

    import csv, os
    from models import User, Patient, Doctor, Appointment, Treatment
    from flask_mail import Message
    from app import mail

    if not os.path.exists("exports"):
        os.makedirs("exports")

    patient = Patient.query.get(patient_id)
    user = User.query.get(patient.user_id)

    filename = f"exports/treatment_{user.username}.csv"

    treatments = Treatment.query.join(Appointment).filter(
        Appointment.patient_id == patient.id
    ).all()

    with open(filename, "w", newline="") as file:
        writer = csv.writer(file)

        writer.writerow([
            "User ID",
            "Username",
            "Doctor",
            "Appointment Date",
            "Diagnosis",
            "Prescription",
            "Notes"
        ])

        for t in treatments:
            appt = Appointment.query.get(t.appointment_id)
            doctor = Doctor.query.get(appt.doctor_id)
            doctor_user = User.query.get(doctor.user_id)

            writer.writerow([
                user.id,
                user.username,
                doctor_user.username,
                appt.date,
                t.diagnosis,
                t.prescription,
                t.notes
            ])

    print("CSV GENERATED")
    msg = Message(
        subject="CSV Export Ready",
        recipients=[email]
    )

    msg.body = f"""
Hello {user.username},

Your treatment history CSV has been generated successfully.
"""

    mail.send(msg)

    print("ALERT EMAIL SENT")