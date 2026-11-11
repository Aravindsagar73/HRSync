# HRSync — Transforming Human Resource Management

Final-year B.Tech project (Computer Science and Engineering), K L Deemed to be University, Hyderabad, 2024–2025.

HRSync is the design of a Human Resource Management System (HRMS) for small and medium-sized businesses. It brings employee records, attendance, leave, payroll, recruitment, onboarding and performance tracking into one web platform, with analytics to support HR decisions.

> **About this repository:** it holds the project report and documentation. The source code isn't included.
>
> 📄 **Full report:** [docs/HRSync_Project_Report.pdf](docs/HRSync_Project_Report.pdf)

---

## The problem

Many organisations still run HR on spreadsheets, email and paper. This causes:

- **Wasted time:** record-keeping, attendance and payroll are done by hand.
- **Errors:** manual entry leads to wrong salaries, leave balances and records.
- **Scattered data:** with no central system, information is hard to find and analyse.
- **Compliance risk:** labour-law and tax deadlines are tracked manually.
- **Poor employee experience:** onboarding, approvals and feedback are slow.

## Objectives

- Keep all employee data in one place.
- Automate attendance, payroll and leave management.
- Give HR real-time reports and analytics.
- Offer employees a self-service portal.
- Protect data with role-based access, encryption and audit trails.
- Scale as the organisation grows.

## Modules

| Module | What it does |
|---|---|
| **Employee Data Management** | Employee profiles, document storage, input validation, search and filters, CSV/Excel/PDF export |
| **Attendance & Leave** | Tracks attendance and work hours; handles leave requests and approvals according to policy |
| **Payroll** | Calculates salary, deductions and bonuses; generates payslips |
| **Recruitment & Onboarding** | Job postings, candidate applications, interview scheduling, onboarding checklists |
| **Performance Management** | Goal setting, periodic reviews, feedback and appraisals |
| **Employee Self-Service** | Employees can view their profile, apply for leave, download payslips and send feedback |
| **Admin Dashboard & Reports** | HR metrics, analytics and report generation |
| **Security** | Role-based access control (RBAC), audit trails, encryption |

## Architecture

```
┌───────────────────────────────────────────────┐
│ Client layer   – Web (React) / Mobile         │
├───────────────────────────────────────────────┤
│ Application    – REST API + business logic    │
│ layer            (payroll, leave, reviews …)  │
├───────────────────────────────────────────────┤
│ Data layer     – SQL (employee, payroll,      │
│                  attendance) + NoSQL          │
│                  (feedback, reviews)          │
├───────────────────────────────────────────────┤
│ Cloud layer    – AWS / Azure / GCP, Docker    │
└───────────────────────────────────────────────┘
```

### Tech stack (as described in the report)

- **Frontend:** HTML5, CSS3/Sass, JavaScript, React, TypeScript
- **Backend:** Node.js/Express, Python (Flask) for analytics services
- **Database:** MySQL/PostgreSQL, MongoDB
- **Analytics / ML:** Pandas, NumPy, scikit-learn (regression, decision trees, random forests)
- **Tools:** VS Code, Postman

### Sample database tables

| Table | Fields |
|---|---|
| Employee | `emp_id`, `name`, `email`, `department`, `joining_date` |
| Attendance | `emp_id`, `date`, `status` |
| Leave | `leave_id`, `emp_id`, `leave_type`, `from_date`, `to_date`, `status` |

## Employee onboarding flow

1. **Registration:** HR enters the new hire's details; the system creates an employee ID and profile.
2. **Documents:** the employee uploads ID proof, tax forms and contracts through a secure portal.
3. **Access setup:** a welcome email is sent with links to email, tools and the intranet.
4. **Training:** the employee is enrolled in onboarding courses and progress is tracked.
5. **Mentor:** an experienced employee is assigned as mentor.
6. **Checklist:** a personal checklist is tracked until every item is done.
7. **Goals:** performance goals are set and review meetings are scheduled.
8. **Feedback:** a survey on the onboarding experience closes the process.

## Analytics

| Type | Example in HRSync |
|---|---|
| Descriptive | Attendance and leave trends over the last 12 months |
| Diagnostic | Correlating attendance with performance to explain a drop in scores |
| Predictive | Predicting which employees may leave (logistic regression, random forests) |
| Prescriptive | Suggesting hiring numbers per department, or when to run reviews |

## Results (from testing reported in the report)

- **Data accuracy:** 99.8% on validated data entry
- **Query response time:** under 3 seconds on average
- **Payroll:** about 5 minutes for 1,000 employees
- **Scalability:** up to 10,000 concurrent users without significant slowdown

### Traditional HR vs automated HR

| Aspect | Traditional HR | Automated (HRSync) |
|---|---|---|
| Data entry | Paper forms / spreadsheets | Central database |
| Efficiency | Repetitive manual work | Streamlined workflows |
| Error rate | High | Low, thanks to validation |
| Reporting | Little or none in real time | Real-time, customisable |
| Self-service | Not available | Web and mobile portal |
| Scalability | Hard to scale | Modular and scalable |

## Future work

- AI-driven turnover and performance prediction
- NLP analysis of employee feedback
- HR chatbot for common questions
- Multi-language and multi-currency payroll
- Blockchain-based document verification
- Wellness and engagement tracking

## Team

- Ponnana Varahala Naidu
- Aravind Sagar
- Gaddam Avinash Reddy
- Rohith Yadav
- Goutham Kothpally

**Project guide:** Mr. Vinod Kumar · **HOD:** Dr. Arpita Gupta
Department of Computer Science and Engineering, K L Deemed to be University, Hyderabad.
