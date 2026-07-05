# FeesPay - School and College Fees Payment Management System

A professional, multi-institution fees payment platform built with Python Flask, HTML, CSS, JavaScript, and MySQL.

## Features

- **Multi-Institution Support**: Multiple schools and colleges can register and manage their own data.
- **Role-Based Access Control**:
  - **Super Admin**: Monitor all institutions, approve/block them, and view platform-wide stats.
  - **Institution Admin**: Manage students, fee categories, assign fees, and record payments.
  - **Staff**: Manage day-to-day operations based on permissions.
- **Student Management**: Add, edit, and track student profiles.
- **Fee Management**: Create custom fee categories (Tuition, Exam, Transport, etc.) and assign them to students.
- **Payment Processing**: Record partial or full payments with multiple payment methods (UPI, Cash, Card, etc.).
- **Receipt Generation**: Automatically generate unique, printable receipts for every transaction.
- **Financial Reports**: Real-time insights into collections, pending fees, and status summaries.
- **Responsive Design**: Modern UI that works on desktop, tablet, and mobile.

## Tech Stack

- **Backend**: Python Flask
- **Frontend**: HTML5, CSS3 (Bootstrap 5), JavaScript (jQuery)
- **Database**: MySQL
- **Security**: Password hashing (Werkzeug), Session management, SQL injection protection.

## Setup Instructions

### 1. Prerequisites
- Python 3.8+ installed
- MySQL Server installed and running

### 2. Database Setup
1. Open your MySQL terminal or a tool like phpMyAdmin/MySQL Workbench.
2. Run the commands provided in `database.sql` to create the database and required tables.
3. (Optional) Update the default Super Admin password if needed.

### 3. Installation
1. Clone the project or navigate to the project directory:
   ```bash
   cd fees_payment_app
   ```
2. Install the required Python packages:
   ```bash
   pip install -r requirements.txt
   ```

### 4. Configuration
1. Open `config.py`.
2. Update the database credentials (`DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`) to match your MySQL setup.
3. Change the `SECRET_KEY` to a secure random string for production.

### 5. Running the Application
1. Start the Flask server:
   ```bash
   python app.py
   ```
2. Open your web browser and go to: `http://127.0.0.1:5000`

## Default Login
- **Super Admin**: 
  - Username: `superadmin`
  - Password: `admin123` (As configured in `database.sql`)

## Project Structure
- `app.py`: Main application logic and routes.
- `config.py`: Configuration settings.
- `database.sql`: MySQL database schema.
- `templates/`: HTML templates.
- `static/`: CSS, JS, and image assets.
