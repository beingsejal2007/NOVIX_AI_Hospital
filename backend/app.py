import os, re, uuid, json
from datetime import datetime, date, time, timedelta
from functools import wraps
from io import BytesIO
from flask import Flask, request, jsonify, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

load_dotenv()
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-only-change-me')
app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY', 'dev-jwt-change-me')
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///novix_hospital.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 12 * 1024 * 1024
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
CORS(app, origins=os.getenv('FRONTEND_ORIGIN', 'http://localhost:5173').split(','), supports_credentials=True)
db = SQLAlchemy(app); jwt = JWTManager(app)

class User(db.Model):
    id=db.Column(db.Integer, primary_key=True); uid=db.Column(db.String(24), unique=True, default=lambda:'USR-'+uuid.uuid4().hex[:8].upper())
    name=db.Column(db.String(120), nullable=False); email=db.Column(db.String(180), unique=True, nullable=False)
    password=db.Column(db.String(255), nullable=False); role=db.Column(db.String(20), nullable=False, default='patient')
    phone=db.Column(db.String(30)); created_at=db.Column(db.DateTime, default=datetime.utcnow)
class Clinic(db.Model):
    id=db.Column(db.Integer, primary_key=True); uid=db.Column(db.String(24), unique=True, default=lambda:'CLN-'+uuid.uuid4().hex[:8].upper())
    name=db.Column(db.String(160), nullable=False); address=db.Column(db.String(300)); phone=db.Column(db.String(40)); email=db.Column(db.String(180)); emergency_enabled=db.Column(db.Boolean, default=False); emergency_phone=db.Column(db.String(40))
class Doctor(db.Model):
    id=db.Column(db.Integer, primary_key=True); uid=db.Column(db.String(24), unique=True, default=lambda:'DOC-'+uuid.uuid4().hex[:8].upper())
    user_id=db.Column(db.Integer, db.ForeignKey('user.id')); clinic_id=db.Column(db.Integer, db.ForeignKey('clinic.id'), nullable=False)
    name=db.Column(db.String(140), nullable=False); qualification=db.Column(db.String(180)); specialization=db.Column(db.String(80), nullable=False)
    experience=db.Column(db.Integer, default=1); fee=db.Column(db.Float, default=300); image_url=db.Column(db.String(500)); active=db.Column(db.Boolean, default=True)
    clinic=db.relationship('Clinic')
class Availability(db.Model):
    id=db.Column(db.Integer, primary_key=True); doctor_id=db.Column(db.Integer, db.ForeignKey('doctor.id'), nullable=False)
    day_of_week=db.Column(db.Integer, nullable=False); start_time=db.Column(db.String(5), default='09:00'); end_time=db.Column(db.String(5), default='17:00'); slot_minutes=db.Column(db.Integer, default=30); active=db.Column(db.Boolean, default=True)
class Appointment(db.Model):
    id=db.Column(db.Integer, primary_key=True); uid=db.Column(db.String(30), unique=True, default=lambda:'APT-'+uuid.uuid4().hex[:10].upper())
    patient_id=db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False); doctor_id=db.Column(db.Integer, db.ForeignKey('doctor.id'), nullable=False); clinic_id=db.Column(db.Integer, db.ForeignKey('clinic.id'), nullable=False)
    appt_date=db.Column(db.String(10), nullable=False); appt_time=db.Column(db.String(5), nullable=False); reason=db.Column(db.Text); consultation_type=db.Column(db.String(30), default='In-person')
    status=db.Column(db.String(20), default='Booked'); payment_status=db.Column(db.String(20), default='Pending'); created_at=db.Column(db.DateTime, default=datetime.utcnow)
    patient=db.relationship('User'); doctor=db.relationship('Doctor'); clinic=db.relationship('Clinic')
    __table_args__=(db.Index('uq_active_doctor_slot','doctor_id','appt_date','appt_time',unique=True,sqlite_where=db.text("status != 'Cancelled'")),)
class Consultation(db.Model):
    id=db.Column(db.Integer, primary_key=True); uid=db.Column(db.String(30), unique=True, default=lambda:'CON-'+uuid.uuid4().hex[:10].upper())
    appointment_id=db.Column(db.Integer, db.ForeignKey('appointment.id'), unique=True, nullable=False); patient_id=db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False); doctor_id=db.Column(db.Integer, db.ForeignKey('doctor.id'), nullable=False)
    symptoms=db.Column(db.Text); observations=db.Column(db.Text); notes=db.Column(db.Text); diagnosis=db.Column(db.Text); prescription=db.Column(db.Text); follow_up=db.Column(db.String(200)); created_at=db.Column(db.DateTime, default=datetime.utcnow)
class MedicalReport(db.Model):
    id=db.Column(db.Integer, primary_key=True); uid=db.Column(db.String(30), unique=True, default=lambda:'RPT-'+uuid.uuid4().hex[:10].upper())
    patient_id=db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False); consultation_id=db.Column(db.Integer, db.ForeignKey('consultation.id')); filename=db.Column(db.String(255)); stored_name=db.Column(db.String(255)); report_type=db.Column(db.String(80)); uploaded_at=db.Column(db.DateTime, default=datetime.utcnow)
class Invoice(db.Model):
    id=db.Column(db.Integer, primary_key=True); uid=db.Column(db.String(30), unique=True, default=lambda:'INV-'+uuid.uuid4().hex[:10].upper())
    appointment_id=db.Column(db.Integer, db.ForeignKey('appointment.id'), unique=True, nullable=False); patient_id=db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    consultation_fee=db.Column(db.Float, nullable=False); additional_charges=db.Column(db.Float, default=0); discount=db.Column(db.Float, default=0); total=db.Column(db.Float, nullable=False); payment_status=db.Column(db.String(20), default='Pending'); created_at=db.Column(db.DateTime, default=datetime.utcnow)

DEPARTMENTS=['General Medicine','Family Medicine','Cardiology','Dermatology','Pediatrics','Orthopedics','Gynecology','Neurology','ENT','Ophthalmology','Dental','Psychiatry','Gastroenterology','Pulmonology','Urology']
SYNONYMS={
 'General Medicine':['fever','cold','cough','weakness','body pain','headache','checkup','general','temperature','ಜ್ವರ','bukhar','feveru','జ్వరం','காய்ச்சல்','പനി'],
 'Cardiology':['chest pain','heart','palpitation','heartbeat','ಹೃದಯ','dil','छाती','గుండె','nenju'],
 'Dermatology':['skin','rash','itch','acne','pimple','hair fall','ನವೆ','त्वचा','చర్మం','thol'],
 'Pediatrics':['child','baby','kid','infant','ಮಗು','बच्चा','పిల్ల'],
 'Orthopedics':['hand pain','leg pain','knee','joint','bone','back pain','shoulder','wrist','ankle','kai novu','kaalu novu','ಕೈ ನೋವು','ಕಾಲು ನೋವು','हाथ दर्द','पैर दर्द','చేతి నొప్పి','கை வலி'],
 'Gynecology':['period','menstrual','pregnancy','women','ಗರ್ಭ','ಮಾಸಿಕ','पेट','ప్రెగ్నెన్సీ'],
 'Neurology':['migraine','seizure','numbness','dizziness','nerve','ತಲೆನೋವು','headache','thala vali','सिर दर्द','తలనొప్పి','தலை வலி'],
 'ENT':['ear','nose','throat','sinus','hearing','ಕಿವಿ','ಮೂಗು','காது','ముక్కు'],
 'Ophthalmology':['eye','vision','blur','red eye','ಕಣ್ಣು','आंख','కన్ను','கண்'],
 'Dental':['tooth','teeth','gum','दांत','ಹಲ್ಲು','పంటి','பல்'],
 'Psychiatry':['anxiety','stress','depression','sleep','panic','ಮಾನಸಿಕ','तनाव'],
 'Gastroenterology':['stomach','abdomen',' पेट','vomit','nausea','acidity','diarrhea','constipation','ಹೊಟ್ಟೆ ನೋವು','pet mein dard','kadupu noppi','வயிற்று வலி'],
 'Pulmonology':['breathing','asthma','lung','shortness of breath','wheezing','ಉಸಿರಾಟ','सांस','శ్వాస','மூச்சு'],
 'Urology':['urine','urinary','kidney','bladder','ಮೂತ್ರ','पेशाब','మూత్రం']}
URGENT=['severe chest pain','chest pressure','difficulty breathing','cannot breathe','shortness of breath','unconscious','not waking','severe bleeding','heavy bleeding','stroke','face drooping','one side weakness','ಉಸಿರಾಟ ಆಗುತ್ತಿಲ್ಲ','ಎದೆ ನೋವು','सांस नहीं','बेहोश','గుండె నొప్పి','மூச்சு விட முடியவில்லை']

def current_user():
    ident=get_jwt_identity(); return db.session.get(User, int(ident)) if ident else None
def role_required(*roles):
    def deco(fn):
        @wraps(fn)
        @jwt_required()
        def wrapped(*a,**kw):
            u=current_user()
            if not u or u.role not in roles: return jsonify(error='You are not authorized for this action.'),403
            return fn(*a,**kw)
        return wrapped
    return deco
def user_json(u): return {'id':u.uid,'name':u.name,'email':u.email,'role':u.role,'phone':u.phone}
def doctor_json(d, slots=False, day=None):
    out={'id':d.uid,'name':d.name,'qualification':d.qualification,'specialization':d.specialization,'experience':d.experience,'fee':d.fee,'image':d.image_url,'clinic':d.clinic.name,'clinicId':d.clinic.uid,'clinicAddress':d.clinic.address}
    if slots: out['availableSlots']=get_slots(d, day or date.today().isoformat())
    return out
def get_slots(d, day):
    try: dt=date.fromisoformat(day)
    except: return []
    av=Availability.query.filter_by(doctor_id=d.id,day_of_week=dt.weekday(),active=True).first()
    if not av: return []
    start=datetime.strptime(av.start_time,'%H:%M'); end=datetime.strptime(av.end_time,'%H:%M'); slots=[]; cur=start
    while cur+timedelta(minutes=av.slot_minutes)<=end:
        t=cur.strftime('%H:%M'); booked=Appointment.query.filter_by(doctor_id=d.id,appt_date=day,appt_time=t).filter(Appointment.status!='Cancelled').first()
        if not booked and (dt>date.today() or t>datetime.now().strftime('%H:%M')): slots.append(t)
        cur+=timedelta(minutes=av.slot_minutes)
    return slots

def make_invoice(appt):
    existing=Invoice.query.filter_by(appointment_id=appt.id).first()
    if existing:return existing
    fee=appt.doctor.fee; inv=Invoice(appointment_id=appt.id,patient_id=appt.patient_id,consultation_fee=fee,total=fee)
    db.session.add(inv); db.session.commit(); return inv

def invoice_json(i):
    a=db.session.get(Appointment,i.appointment_id)
    return {'id':i.uid,'appointmentId':a.uid,'patientId':a.patient.uid,'patientName':a.patient.name,'clinic':a.clinic.name,'clinicAddress':a.clinic.address,'doctor':a.doctor.name,'specialization':a.doctor.specialization,'date':a.appt_date,'time':a.appt_time,'fee':i.consultation_fee,'additionalCharges':i.additional_charges,'discount':i.discount,'total':i.total,'paymentStatus':i.payment_status}

@app.get('/api/health')
def health(): return jsonify(status='ok',service='NOVIX AI Hospital Appointment Booking')
@app.post('/api/auth/register')
def register():
    x=request.get_json() or {}; name=(x.get('name') or '').strip(); email=(x.get('email') or '').lower().strip(); pw=x.get('password') or ''
    if not name or not email or len(pw)<8:return jsonify(error='Enter your name, valid email and a password of at least 8 characters.'),400
    if User.query.filter_by(email=email).first():return jsonify(error='An account with this email already exists. Please sign in.'),409
    u=User(name=name,email=email,password=generate_password_hash(pw),role='patient',phone=x.get('phone'));db.session.add(u);db.session.commit()
    return jsonify(token=create_access_token(identity=str(u.id)),user=user_json(u)),201
@app.post('/api/auth/login')
def login():
    x=request.get_json() or {};u=User.query.filter_by(email=(x.get('email') or '').lower().strip()).first()
    if not u or not check_password_hash(u.password,x.get('password') or ''):return jsonify(error='Incorrect email or password.'),401
    return jsonify(token=create_access_token(identity=str(u.id)),user=user_json(u))
@app.get('/api/auth/me')
@jwt_required()
def me():
    u=current_user();return jsonify(user=user_json(u))

@app.get('/api/departments')
def departments():return jsonify(departments=DEPARTMENTS)
@app.get('/api/doctors')
def doctors():
    q=(request.args.get('q') or '').lower(); dep=request.args.get('department'); day=request.args.get('date') or date.today().isoformat()
    query=Doctor.query.filter_by(active=True)
    if dep:query=query.filter_by(specialization=dep)
    found=[]
    for d in query.order_by(Doctor.name).all():
        if q and q not in (d.name+' '+d.specialization+' '+(d.qualification or '')).lower():continue
        found.append(doctor_json(d,True,day))
    return jsonify(doctors=found)
@app.post('/api/assistant')
def assistant():
    x=request.get_json() or {}; msg=(x.get('message') or '').strip(); lang=x.get('language','English'); day=x.get('date') or date.today().isoformat()
    if not msg:return jsonify(error='Please describe what you are experiencing.'),400
    low=msg.lower(); urgent=any(s in low for s in URGENT)
    departments=[]; explanation=''
    # Optional LLM extraction. Local multilingual synonym model remains available when no API key is configured.
    key=os.getenv('OPENAI_API_KEY')
    if key:
        try:
            import requests
            prompt='Extract likely medical department(s) from this symptom text. Do not diagnose. Return JSON only: {"departments":[valid department names],"summary":"short neutral summary"}. Supported: '+', '.join(DEPARTMENTS)+'. User language: '+lang+'. Text: '+msg
            r=requests.post('https://api.openai.com/v1/chat/completions',headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},json={'model':os.getenv('OPENAI_MODEL','gpt-4o-mini'),'temperature':0,'messages':[{'role':'system','content':'You are a safe healthcare appointment routing assistant, not a clinician.'},{'role':'user','content':prompt}]},timeout=15)
            data=r.json()['choices'][0]['message']['content']; parsed=json.loads(re.search(r'\{.*\}',data,re.S).group())
            departments=[d for d in parsed.get('departments',[]) if d in DEPARTMENTS]; explanation=parsed.get('summary','')
        except Exception: pass
    if not departments:
        scored=[]
        for dep, words in SYNONYMS.items():
            score=sum(1 for w in words if w in low)
            if score:scored.append((score,dep))
        departments=[d for _,d in sorted(scored,reverse=True)[:3]]
    if not departments: departments=['General Medicine']
    results=[]
    for dep in departments:
        for d in Doctor.query.filter_by(active=True,specialization=dep).all():
            slots=get_slots(d,day)
            if slots: results.append({**doctor_json(d,False),'availableSlots':slots[:8]})
    response_text={'English':'I can help you find an appropriate doctor. This is appointment guidance, not a diagnosis.','Kannada':'ನಿಮಗೆ ಸೂಕ್ತ ವೈದ್ಯರನ್ನು ಹುಡುಕಲು ಸಹಾಯ ಮಾಡುತ್ತೇನೆ. ಇದು ರೋಗನಿರ್ಣಯವಲ್ಲ.','Hindi':'मैं उपयुक्त डॉक्टर खोजने में मदद कर सकता/सकती हूँ। यह निदान नहीं है।','Telugu':'మీకు సరైన వైద్యుడిని కనుగొనడంలో సహాయం చేస్తాను. ఇది వ్యాధి నిర్ధారణ కాదు.','Tamil':'உங்களுக்கு பொருத்தமான மருத்துவரைக் கண்டறிய உதவுகிறேன். இது நோயறிதல் அல்ல.','Malayalam':'അനുയോജ്യമായ ഡോക്ടറെ കണ്ടെത്താൻ സഹായിക്കാം. ഇത് രോഗനിർണയം അല്ല.'}.get(lang,'I can help find a suitable doctor. This is not a diagnosis.')
    return jsonify(urgent=urgent,message=('EMERGENCY: Call 112 now or go to the nearest emergency department. Do not wait for an online appointment. ' if urgent else '')+response_text,departments=departments,summary=explanation,doctors=results,notice='If symptoms are severe, rapidly worsening, or life-threatening, seek emergency care immediately.')

@app.post('/api/appointments')
@role_required('patient')
def book():
    x=request.get_json() or {};u=current_user(); d=Doctor.query.filter_by(uid=x.get('doctorId'),active=True).first()
    if not d:return jsonify(error='Doctor not found or not accepting appointments.'),404
    day=x.get('date');tm=x.get('time')
    try:dt=date.fromisoformat(day);datetime.strptime(tm,'%H:%M')
    except:return jsonify(error='Choose a valid appointment date and time.'),400
    if tm not in get_slots(d,day):return jsonify(error='That slot is no longer available. Please choose another time.'),409
    a=Appointment(patient_id=u.id,doctor_id=d.id,clinic_id=d.clinic_id,appt_date=day,appt_time=tm,reason=x.get('reason',''),consultation_type=x.get('consultationType','In-person'))
    db.session.add(a)
    try:db.session.commit()
    except Exception:db.session.rollback();return jsonify(error='This slot was just booked. Please choose another.'),409
    inv=make_invoice(a)
    return jsonify(appointment={'id':a.uid,'date':a.appt_date,'time':a.appt_time,'status':a.status,'doctor':d.name,'clinic':a.clinic.name},invoice=invoice_json(inv)),201
@app.get('/api/appointments/mine')
@role_required('patient')
def my_appointments():
    u=current_user(); rows=Appointment.query.filter_by(patient_id=u.id).order_by(Appointment.appt_date.desc(),Appointment.appt_time.desc()).all()
    return jsonify(appointments=[appt_json(a) for a in rows])
def appt_json(a):
    inv=Invoice.query.filter_by(appointment_id=a.id).first()
    return {'id':a.uid,'date':a.appt_date,'time':a.appt_time,'status':a.status,'paymentStatus':a.payment_status,'reason':a.reason,'consultationType':a.consultation_type,'doctor':doctor_json(a.doctor),'clinic':a.clinic.name,'invoice':invoice_json(inv) if inv else None}
@app.patch('/api/appointments/<uid>')
@jwt_required()
def update_appointment(uid):
    u=current_user();a=Appointment.query.filter_by(uid=uid).first_or_404()
    if u.role=='patient' and a.patient_id!=u.id:return jsonify(error='Not authorized.'),403
    if u.role=='doctor' and a.doctor.user_id!=u.id:return jsonify(error='Not authorized.'),403
    x=request.get_json() or {}
    if x.get('action')=='cancel':a.status='Cancelled'
    elif x.get('action')=='reschedule':
        day=x.get('date');tm=x.get('time')
        if tm not in get_slots(a.doctor,day):return jsonify(error='Selected slot is unavailable.'),409
        a.appt_date=day;a.appt_time=tm;a.status='Rescheduled'
    elif x.get('action')=='payment':
        if u.role!='patient':return jsonify(error='Only the patient can update demo payment.'),403
        if x.get('status') not in ['Paid','Pending','Pay at Clinic']:return jsonify(error='Invalid payment status.'),400
        a.payment_status=x['status'];inv=Invoice.query.filter_by(appointment_id=a.id).first();inv.payment_status=x['status']
    db.session.commit();return jsonify(appointment=appt_json(a))

@app.get('/api/dashboard/doctor')
@role_required('doctor')
def doctor_dashboard():
    u=current_user();d=Doctor.query.filter_by(user_id=u.id).first()
    if not d:return jsonify(error='No doctor profile is linked to this account.'),404
    rows=Appointment.query.filter_by(doctor_id=d.id).order_by(Appointment.appt_date,Appointment.appt_time).all()
    return jsonify(doctor=doctor_json(d),appointments=[{**appt_json(a),'patient':user_json(a.patient)} for a in rows])
@app.get('/api/patients/<uid>/history')
@jwt_required()
def patient_history(uid):
    u=current_user();p=User.query.filter_by(uid=uid,role='patient').first_or_404()
    if u.role=='patient' and p.id!=u.id:return jsonify(error='Not authorized.'),403
    if u.role=='doctor' and not Appointment.query.filter_by(patient_id=p.id,doctor_id=Doctor.query.filter_by(user_id=u.id).with_entities(Doctor.id).scalar()).first():return jsonify(error='No care relationship found.'),403
    appts=Appointment.query.filter_by(patient_id=p.id).order_by(Appointment.appt_date.desc()).all()
    cons_query=Consultation.query.filter_by(patient_id=p.id)
    if u.role=='doctor':
        own_doc=Doctor.query.filter_by(user_id=u.id).first()
        cons_query=cons_query.filter_by(doctor_id=own_doc.id)
    cons=cons_query.order_by(Consultation.created_at.desc()).all()
    reports=MedicalReport.query.filter_by(patient_id=p.id).order_by(MedicalReport.uploaded_at.desc()).all()
    return jsonify(patient={'id':p.uid,'name':p.name,'email':p.email,'phone':p.phone},appointments=[appt_json(a) for a in appts],consultations=[{'id':c.uid,'date':c.created_at.isoformat(),'doctor':db.session.get(Doctor,c.doctor_id).name,'symptoms':c.symptoms,'observations':c.observations,'notes':c.notes,'diagnosis':c.diagnosis,'prescription':c.prescription,'followUp':c.follow_up} for c in cons],reports=[{'id':r.uid,'filename':r.filename,'type':r.report_type,'uploadedAt':r.uploaded_at.isoformat()} for r in reports])
@app.post('/api/consultations')
@role_required('doctor')
def save_consultation():
    u=current_user();d=Doctor.query.filter_by(user_id=u.id).first();x=request.get_json() or {};a=Appointment.query.filter_by(uid=x.get('appointmentId'),doctor_id=d.id).first_or_404()
    c=Consultation.query.filter_by(appointment_id=a.id).first()
    if not c:c=Consultation(appointment_id=a.id,patient_id=a.patient_id,doctor_id=d.id);db.session.add(c)
    for key in ['symptoms','observations','notes','diagnosis','prescription']:setattr(c,key,x.get(key,''))
    c.follow_up=x.get('followUp','');a.status='Completed';db.session.commit();return jsonify(consultationId=c.uid,status=a.status)
@app.post('/api/reports')
@jwt_required()
def upload_report():
    u=current_user();f=request.files.get('file');patient_uid=request.form.get('patientId')
    if not f or not f.filename:return jsonify(error='Choose a report file.'),400
    if '.' not in f.filename or f.filename.rsplit('.',1)[1].lower() not in {'pdf','png','jpg','jpeg'}:return jsonify(error='Only PDF, PNG and JPG reports are accepted.'),400
    p=User.query.filter_by(uid=patient_uid,role='patient').first() if patient_uid else (u if u.role=='patient' else None)
    if not p:return jsonify(error='Patient not found.'),404
    if u.role=='patient' and p.id!=u.id:return jsonify(error='Not authorized.'),403
    if u.role=='doctor' and not Appointment.query.filter_by(patient_id=p.id,doctor_id=Doctor.query.filter_by(user_id=u.id).with_entities(Doctor.id).scalar()).first():return jsonify(error='No care relationship found.'),403
    safe=secure_filename(f.filename);stored=uuid.uuid4().hex+'_'+safe;f.save(os.path.join(app.config['UPLOAD_FOLDER'],stored))
    r=MedicalReport(patient_id=p.id,filename=safe,stored_name=stored,report_type=request.form.get('type','Medical report'));db.session.add(r);db.session.commit()
    return jsonify(id=r.uid,filename=r.filename),201
@app.get('/api/reports/<uid>/download')
@jwt_required()
def download_report(uid):
    u=current_user();r=MedicalReport.query.filter_by(uid=uid).first_or_404();p=db.session.get(User,r.patient_id)
    if u.role=='patient' and u.id!=p.id:return jsonify(error='Not authorized.'),403
    if u.role=='doctor':
        did=Doctor.query.filter_by(user_id=u.id).with_entities(Doctor.id).scalar()
        if not Appointment.query.filter_by(patient_id=p.id,doctor_id=did).first():return jsonify(error='Not authorized.'),403
    return send_file(os.path.join(app.config['UPLOAD_FOLDER'],r.stored_name),as_attachment=True,download_name=r.filename)
@app.get('/api/invoices/<uid>/pdf')
@jwt_required()
def invoice_pdf(uid):
    u=current_user();i=Invoice.query.filter_by(uid=uid).first_or_404();a=db.session.get(Appointment,i.appointment_id)
    if u.role=='patient' and a.patient_id!=u.id:return jsonify(error='Not authorized.'),403
    if u.role=='doctor' and a.doctor.user_id!=u.id:return jsonify(error='Not authorized.'),403
    buff=BytesIO();c=canvas.Canvas(buff,pagesize=A4);c.setTitle('Invoice '+i.uid);c.setFont('Helvetica-Bold',20);c.drawString(48,790,'NOVIX  |  AI Hospital Appointment Booking');c.setFont('Helvetica',11)
    lines=[('Invoice number',i.uid),('Clinic',a.clinic.name),('Clinic address',a.clinic.address or '—'),('Patient',a.patient.name+' ('+a.patient.uid+')'),('Doctor',a.doctor.name+' — '+a.doctor.specialization),('Appointment ID',a.uid),('Date & time',a.appt_date+' '+a.appt_time),('Consultation fee',f'INR {i.consultation_fee:.2f}'),('Additional charges',f'INR {i.additional_charges:.2f}'),('Discount',f'INR {i.discount:.2f}'),('Total',f'INR {i.total:.2f}'),('Payment status',i.payment_status)]
    y=745
    for label,val in lines:c.setFont('Helvetica-Bold',10);c.drawString(55,y,label);c.setFont('Helvetica',10);c.drawString(210,y,str(val)[:85]);y-=34
    c.setFont('Helvetica-Oblique',9);c.drawString(55,80,'Demo invoice for hackathon prototype. Please verify billing details with the clinic.');c.save();buff.seek(0)
    return send_file(buff,mimetype='application/pdf',as_attachment=True,download_name=i.uid+'.pdf')
@app.get('/api/invoices/mine')
@role_required('patient')
def my_invoices():
    u=current_user();return jsonify(invoices=[invoice_json(i) for i in Invoice.query.filter_by(patient_id=u.id).order_by(Invoice.created_at.desc()).all()])

# Clinic plug-and-play administration. Clinic admins can manage their clinic and doctor roster.
@app.post('/api/admin/clinics')
@role_required('admin')
def create_clinic():
    x=request.get_json() or {};c=Clinic(name=x.get('name','').strip(),address=x.get('address',''),phone=x.get('phone',''),email=x.get('email',''),emergency_enabled=bool(x.get('emergencyEnabled')),emergency_phone=x.get('emergencyPhone',''))
    if not c.name:return jsonify(error='Clinic name is required.'),400
    db.session.add(c);db.session.commit();return jsonify(id=c.uid,name=c.name),201
@app.get('/api/admin/clinics')
@role_required('admin')
def admin_clinics():return jsonify(clinics=[{'id':c.uid,'name':c.name,'address':c.address,'phone':c.phone,'emergencyEnabled':c.emergency_enabled,'emergencyPhone':c.emergency_phone} for c in Clinic.query.all()])
@app.post('/api/admin/doctors')
@role_required('admin')
def add_doctor():
    x=request.get_json() or {};cl=Clinic.query.filter_by(uid=x.get('clinicId')).first()
    if not cl:return jsonify(error='Choose a valid clinic.'),400
    if x.get('specialization') not in DEPARTMENTS:return jsonify(error='Choose a supported department.'),400
    d=Doctor(clinic_id=cl.id,name=x.get('name',''),qualification=x.get('qualification',''),specialization=x['specialization'],experience=int(x.get('experience',1)),fee=float(x.get('fee',300)),image_url=x.get('image',''))
    db.session.add(d);db.session.flush()
    for dow in range(6):db.session.add(Availability(doctor_id=d.id,day_of_week=dow,start_time=x.get('startTime','09:00'),end_time=x.get('endTime','17:00'),slot_minutes=int(x.get('slotMinutes',30))))
    db.session.commit();return jsonify(doctor=doctor_json(d)),201
@app.patch('/api/admin/doctors/<uid>')
@role_required('admin')
def edit_doctor(uid):
    d=Doctor.query.filter_by(uid=uid).first_or_404();x=request.get_json() or {}
    for key,field in [('name','name'),('qualification','qualification'),('specialization','specialization'),('experience','experience'),('fee','fee'),('image','image_url'),('active','active')]:
        if key in x:setattr(d,field,x[key])
    db.session.commit();return jsonify(doctor=doctor_json(d))
@app.get('/api/admin/appointments')
@role_required('admin')
def admin_appointments():return jsonify(appointments=[{**appt_json(a),'patient':user_json(a.patient)} for a in Appointment.query.order_by(Appointment.created_at.desc()).all()])
@app.post('/api/admin/demo-doctor-user')
@role_required('admin')
def create_doctor_login():
    x=request.get_json() or {};d=Doctor.query.filter_by(uid=x.get('doctorId')).first_or_404();email=x.get('email','').lower().strip()
    if User.query.filter_by(email=email).first():return jsonify(error='Email already exists.'),409
    u=User(name=d.name,email=email,password=generate_password_hash(x.get('password','demo12345')),role='doctor');db.session.add(u);db.session.flush();d.user_id=u.id;db.session.commit();return jsonify(user=user_json(u)),201

@app.post('/api/admin/demo-account')
def demo_account():
    # Convenient local-only demo setup. Remove or protect this endpoint before production deployment.
    x=request.get_json() or {};role=x.get('role','admin');email=x.get('email','').lower().strip();pw=x.get('password','')
    if role not in ['admin','doctor'] or not email or len(pw)<8:return jsonify(error='Provide admin/doctor role, email and password (8+ characters).'),400
    if User.query.filter_by(email=email).first():return jsonify(error='Account already exists.'),409
    u=User(name=x.get('name','NOVIX Demo Admin'),email=email,password=generate_password_hash(pw),role=role);db.session.add(u);db.session.commit();return jsonify(user=user_json(u),token=create_access_token(identity=str(u.id))),201

@app.get('/api/emergency')
def emergency_info():
    return jsonify(nationalEmergencyNumber='112',message='For life-threatening symptoms, call India’s emergency number 112 or go to the nearest emergency department. Do not wait for an online appointment.',clinics=[{'name':c.name,'phone':c.emergency_phone,'verified':c.emergency_enabled} for c in Clinic.query.filter_by(emergency_enabled=True).all()])

@app.cli.command('seed')
def seed():
    if Clinic.query.first():print('Seed data already exists.');return
    cl=Clinic(name='NOVIX Demo Multispeciality Clinic',address='Demo address, Bengaluru, Karnataka',phone='+91 80 0000 0000',email='demo@novix.health',emergency_enabled=False)
    db.session.add(cl);db.session.flush()
    names={'General Medicine':['Dr. Asha Rao','Dr. Kiran Shetty'],'Family Medicine':['Dr. Nandita Rao','Dr. Harish Gowda'],'Cardiology':['Dr. Vivek Menon','Dr. Meera Nair'],'Dermatology':['Dr. Ritu Sharma','Dr. Arjun Das'],'Pediatrics':['Dr. Ananya Iyer','Dr. Rahul Bhat'],'Orthopedics':['Dr. Nikhil Rao','Dr. Sana Khan'],'Gynecology':['Dr. Priya Menon','Dr. Kavya Reddy'],'Neurology':['Dr. Sameer Kulkarni','Dr. Neha Joshi'],'ENT':['Dr. Akash Pai','Dr. Divya Krishnan'],'Ophthalmology':['Dr. Farah Ali','Dr. Rohit Jain'],'Dental':['Dr. Sneha Rao','Dr. Ajay Kumar'],'Psychiatry':['Dr. Maya Thomas','Dr. Aditya Bose'],'Gastroenterology':['Dr. Suresh Nair','Dr. Isha Gupta'],'Pulmonology':['Dr. Varun Shah','Dr. Pooja Hegde'],'Urology':['Dr. Ramesh Pillai','Dr. Zoya Khan']}
    for dep_idx,(dep,docs) in enumerate(names.items()):
        for idx,n in enumerate(docs):
            d=Doctor(clinic_id=cl.id,name=n,qualification='MBBS, MD '+dep, specialization=dep,experience=5+idx*3,fee=400+idx*150,image_url=f'https://i.pravatar.cc/160?img={12+dep_idx*2+idx}');db.session.add(d);db.session.flush()
            for dow in range(6):db.session.add(Availability(doctor_id=d.id,day_of_week=dow,start_time='09:00' if idx==0 else '10:00',end_time='17:00',slot_minutes=30))
    admin=User(name='NOVIX Demo Admin',email='admin@novix.demo',password=generate_password_hash('Admin@12345'),role='admin');db.session.add(admin)
    pat=User(name='Demo Patient',email='patient@novix.demo',password=generate_password_hash('Patient@12345'),role='patient',phone='+91 90000 00000');db.session.add(pat)
    db.session.commit();print('Seeded clinic, 28 demo doctors, admin and patient.')

with app.app_context():db.create_all()
if __name__=='__main__':app.run(host='0.0.0.0',port=5000,debug=True)
