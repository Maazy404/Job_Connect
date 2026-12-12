# Job Connects

**A Campus-Exclusive Student Freelance & Micro-Job Marketplace for Bahria University Islamabad**

Job Connects is a campus-exclusive platform designed to connect students with freelance opportunities and short-term jobs. It provides a structured marketplace where clients can post jobs, freelancers can submit proposals, and companies can access student talent.

The application is built using **Flet, Django REST Framework, and MongoDB**, following a layered architecture with constructor-injected repositories and domain services. Job recommendations are powered by the **Strategy Design Pattern**, supporting skill-based and weighted ranking strategies.

---

## Table of Contents

1. [Features](#features)
2. [Technology Stack](#technology-stack)
3. [Requirements](#requirements)
4. [Installation & Setup](#installation--setup)
5. [Running the Application](#running-the-application)
6. [Demo Accounts](#demo-accounts)
7. [Company Registration & Approval](#company-registration--approval)
8. [System Architecture](#system-architecture)
9. [Database & Data Management](#database--data-management)
10. [Testing](#testing)
11. [Important Notes](#important-notes)

---

## Features

- Campus-exclusive student freelance marketplace.
- Separate Client, Freelancer, Company, and Admin roles.
- Job posting and proposal management.
- Skill-based and weighted job recommendation strategies.
- Company registration and administrator approval.
- Messaging between marketplace users.
- Student and freelancer profiles.
- Profile photo upload with adjustable cropping and zoom.
- Circular and square profile photo previews.
- Simulated contract and payment management.
- MongoDB transaction support for proposal acceptance.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | Flet |
| Backend | Django REST Framework |
| Database | MongoDB |
| Database Driver | PyMongo |
| API Communication | JSON over HTTP |
| Authentication | Bearer Session Token |
| Architecture | Layered Architecture |
| Design Patterns | Strategy, Repository, Dependency Injection |
| Deployment Support | Docker Compose |

## Requirements

Before running the application, make sure you have installed:

- Python 3.11 or newer
- Docker Desktop (or a MongoDB replica set)
- Git (if cloning the repository)

Install the required Python dependencies using:

```powershell
python -m pip install -r requirements.txt
```

---

## Installation & Setup

### 1. Create a Virtual Environment

Open PowerShell in the project directory and run:

```powershell
py -3.11 -m venv .venv
.\\.venv\Scripts\Activate.ps1
```

### 2. Install Dependencies

```powershell
python -m pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` and rename the copy to `.env`.

Configure the required environment variables, including:

- `DJANGO_SECRET_KEY`
- `MONGO_URI`
- `MONGO_DATABASE`
- `API_BASE_URL`

**Important:** Generate a unique `DJANGO_SECRET_KEY` before sharing or deploying the application.

### 4. Start MongoDB

Start the MongoDB replica set using Docker Compose:

```powershell
docker compose up -d
```

### 5. Initialize Demo Data

Run the following command to create sample users and job listings:

```powershell
python manage.py seed_demo
```

---

## Running the Application

The application consists of two main components: the Django REST API and the Flet frontend.

### 1. Start the Backend API

Open a PowerShell terminal and run:

```powershell
python manage.py runserver 127.0.0.1:8000
```

The API will be available at:

`http://127.0.0.1:8000`

### 2. Start the Frontend

Open another terminal in the project directory and run:

```powershell
python run_client.py
```

The Flet application will launch in a browser.

If the API is running on a different host or port, update `API_BASE_URL` in the `.env` file.

---

## Quick Start for Presentations

The project includes a **Job Connects Desktop Shortcut** for convenient application startup.

1. Double-click the **Job Connects** shortcut on your Desktop.
2. The launcher starts MongoDB if required.
3. It starts the Django API and Flet frontend if they are not already running.
4. The application opens automatically in your browser.

Application URL:

`http://127.0.0.1:8550`

The demo database is already seeded, so there is no need to execute the seed command again for every presentation.

### Manual Launch

If the desktop shortcut is unavailable, open PowerShell in the project directory and execute:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\launch_job_connects.ps1
```

---

## Demo Accounts

All demo accounts use the following password:

**Password:** `CampusDemo123!`

| Role | Email |
|---|---|
| Client | `client@student.bahria.edu.pk` |
| Freelancer | `freelancer@student.bahria.edu.pk` |
| Admin | `admin@student.bahria.edu.pk` |
| Company | `company@example.com` |

These accounts are provided for demonstration and testing purposes.

---

## Company Registration & Approval

Job Connects supports public registration for:

- Student Client accounts
- Student Freelancer accounts
- Company accounts

Company representatives must select the **Company** option on the sign-in screen to register or access their accounts.

Company registration collects:

- Company type
- Contact person's name
- Email address
- Phone number
- Website
- Business address
- Company description

Newly registered companies can sign in and check their account status. However, they must be approved by an administrator before they can publish jobs.

Administrators can review and approve company registrations through the **Company Approvals** section.

Admin accounts cannot be created through public registration. They must be created by an administrator or through the trusted demo seed process.

---

## System Architecture

The application follows a layered architecture that separates presentation, API handling, business logic, and database operations.

```text
              Flet Presentation Layer
                     (app/)
                        |
                 JSON over HTTP
                        |
              Django REST Framework
                (marketplace/views.py)
                        |
               Injected Service Container
                        |
                 Business Services
                (marketplace/services.py)
                        |
              Collection Repository Adapters
                        |
                     MongoDB
                    (PyMongo)
```

### Design Patterns

**1. Repository Pattern**

Database operations are handled through repository adapters instead of directly accessing MongoDB from business logic.

**2. Dependency Injection**

Repositories and domain services are injected into the application components, reducing coupling and improving maintainability.

**3. Strategy Pattern**

The job recommendation system supports multiple ranking strategies:

- Skill-only ranking
- Weighted skill, rate, and rating ranking

This allows the recommendation logic to be changed without modifying the core application workflow.

---

## Database & Data Management

Job Connects uses MongoDB through PyMongo repositories rather than Django ORM models.

All application records are stored in the database configured by `MONGO_DATABASE`.

The default database name is:

`job_connects`

The database stores:

- User accounts
- Company details and approval status
- Student and freelancer profiles
- Job listings
- Proposals
- Contracts
- Payment records
- Messages
- Uploaded profile photos

### Proposal Acceptance & Transactions

When a client accepts a proposal, the application performs the following operations:

1. Updates the job status.
2. Creates a contract.
3. Creates a held simulated payment record.
4. Accepts the selected proposal.
5. Rejects the remaining proposals.

On MongoDB replica sets, these operations are performed within a MongoDB transaction to maintain data consistency.

Standalone MongoDB is also supported through an atomic job claim and compensating rollback mechanism.

**Note:** The included Docker configuration uses a single-node replica set to support full transaction semantics.

If you already have a standalone MongoDB instance running on port `27017`, configure:

```env
MONGO_URI=mongodb://localhost:27017
```

In this case, do not start the Docker MongoDB service on the same port.

### Profile Photo Management

Users can upload profile photos and customize them before saving.

Available options include:

- Pan and zoom
- Resize the crop area
- Circular preview
- Square preview

Uploaded photos are validated and stored as data URLs within MongoDB profile documents.

---

## Testing

Run the following commands to verify the application.

### Django System Check

```powershell
python manage.py check
```

### Marketplace Tests

```powershell
python manage.py test marketplace
```

### API Health Check

Send a GET request to:

`http://127.0.0.1:8000/api/health`

This endpoint reports API and database availability.

---

## Important Notes

- Payment records are simulated.
- No real money is transferred.
- Demo credentials are intended for local testing and presentations only.
- Admin accounts require trusted creation.
- A MongoDB replica set is recommended for full transaction support.
- Configure secure environment variables before deployment or public sharing.

---

**Job Connects**  
*Connecting Campus Talent with Opportunities.*
