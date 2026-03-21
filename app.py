from flask import Flask
import os
from models import db, User

app = Flask(__name__)
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SECRET_KEY'] = 'secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'hospital.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(app)

with app.app_context():
    db.create_all()
    admin = User.query.filter_by(role='Admin').first()
    if not admin:
        admin = User(username='admin', password='admin123', role='Admin')
        db.session.add(admin)
        db.session.commit()
        print("Admin created!")
    else:
        print("Admin already exists!")

@app.route('/')
def home():
    return "<h1>Hospital Management System</h1>"

if __name__ == "__main__":
    app.run(debug=True)