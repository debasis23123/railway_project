# RailFlow RMS — Railway Management & e-Ticketing System

A full-stack **Railway Management System (RailFlow RMS)** built with **Django REST Framework** and a decoupled **IRCTC-style responsive frontend**. It supports dynamic distance- and class-based fare calculation, 10-character alphanumeric PNR generation, QR-embedded Electronic Reservation Slip (ERS) PDF generation, automated Gmail SMTP ticket dispatch, JWT authentication, and an integrated Gemini AI railway assistant.

## Project Architecture

- **railway_project/**: Django 6 + DRF Backend & REST API (models, DRF API views, JWT auth, PDF/Email notifications)
- **railway_frontend/**: Decoupled HTML5 / Tailwind CSS / Vanilla JS Frontend (index.html, book.html, dashboard.html, login.html, register.html, js/api.js)

## Key Features

- **Dynamic Distance & Class-Wise Fare Engine**: Calculates route distance across intermediate stops with class multipliers (SL: 0.5x, 3A: 1.0x, 2A: 2.0x, 1A: 3.0x).
- **Instant PNR & ERS PDF Dispatch**: Generates a 10-character PNR, assigns coach/berth numbers, builds an ERS PDF, and emails it automatically via Gmail SMTP (SSL Port 465).
- **Live PNR Enquiry**: Public PNR status lookup displaying train details, journey date, coach/seat allocation, and passenger status.
- **JWT-Secured Passenger Dashboard**: View bookings, download ERS PDFs, or cancel tickets with automatic seat inventory restoration.
- **RailFlow AI Assistant**: Integrated Google Gemini (gemini-2.5-flash) endpoint (/api/chat/) for railway queries.

## Tech Stack

- **Backend**: Python 3.14, Django 6, Django REST Framework, SimpleJWT
- **Database**: MySQL (Railway1) / SQLite
- **Frontend**: HTML5, Tailwind CSS, JavaScript (ES6+ Fetch API)
- **Notifications & AI**: ReportLab PDF, Gmail SMTP (SSL/465), Google GenAI SDK

## Local Setup & Installation

1. Clone the repository: git clone https://github.com/debasis23123/railway_project.git
2. Navigate to railway_project/railway_project and create a virtual environment.
3. Install dependencies: pip install django djangorestframework djangorestframework-simplejwt django-cors-headers mysqlclient reportlab qrcode google-genai python-dotenv
4. Configure .env with SECRET_KEY, DB credentials, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, and GEMINI_API_KEY.
5. Run python manage.py migrate and python manage.py runserver 8000.
