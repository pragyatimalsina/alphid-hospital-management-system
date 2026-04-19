Alphid Hospital Management System 🏥
Alphid is a professional-grade medical dashboard designed for Bharatpur City Hospital. It features a high-end UI with glassmorphism effects, real-time data visualization, and a robust Django-based backend to manage clinical operations efficiently.

📸 Dashboard Preview
Professional UI featuring Subject Registry Flux Analysis and Operational Throughput.

🛠 Technical Stack
Backend: Python 3.x / Django Framework

Frontend: * UI Style: Custom Glassmorphism (Glass-card design with rgba blur effects).

Charts: Chart.js / ApexCharts for "Operational Throughput" and "Revenue Distribution."

Typography: Modern sans-serif with custom letter-spacing (1px) for high readability.

Environment: Localhost development on Port 8000.

✨ Key Features
1. Business Intelligence Overview
Live Counters: Tracks Total Patients, On-Duty Doctors, and Staff on Registry.

Operational Throughput: A dynamic registry flux analysis showing a +14.2% YTD growth.

Revenue Analytics: Visual breakdown of income from Pharmacy, Labs, and OPD/Consultations.

2. Resource & Ward Management
Staff Presence: Vertical bar charts monitoring attendance across OPD, IPD, LAB, and PHA departments.

Bed Occupancy: Real-time monitoring of General Ward Registry (e.g., 38/50 beds occupied).

Inventory Tracking: Radial gauges for medical stock levels (currently at 72%).

3. Medical Modules
Appointments (APPTS): Scheduling and queue management.

Lab Management (LABS): Secure portal for medical reports.

Pharmacy (PHARMACY): Integrated billing and medicine inventory

## 🗄️ Database Logic
The system utilizes a relational database to maintain integrity between:
* **User Profiles:** Role-based access (Admin, Doctor, Staff).
* **Patient Records:** Centralized data for history and current status.
* **Financial Transactions:** Tracking revenue from different departments.

## 📂 Directory Structure
```text
├── config/             # Project settings & URL routing
├── core/               # Main app logic (Views, Models, Forms)
├── static/             # CSS (Glassmorphism), JS (Charts), Images
├── templates/          # HTML Templates with Base Inheritance
└── manage.py           # Django management script

## 🎨 UI/UX Design Philosophy
* **Glassmorphism:** Leveraging `backdrop-filter: blur()` and semi-transparent white backgrounds for a clean, modern aesthetic.
* **Color Palette:** High-contrast professional red (`#0F172A` text and `#F8FAFC` backgrounds).

