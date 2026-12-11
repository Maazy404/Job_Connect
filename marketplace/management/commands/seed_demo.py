from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand

from marketplace.container import container
from marketplace.services import now


class Command(BaseCommand):
    help = "Create the campus marketplace demo accounts and starter catalogue."

    def handle(self, *args, **options):
        c = container()
        accounts = (
            ("admin@student.bahria.edu.pk", "ADMIN", "Ayesha Admin", "Demo Admin"),
            ("client@student.bahria.edu.pk", "CLIENT", "Hassan Client", "Demo Client"),
            ("freelancer@student.bahria.edu.pk", "FREELANCER", "Sara Freelancer", "Demo Freelancer"),
            ("company@example.com", "COMPANY", "Ali Company", "Technology"),
        )
        for email, role, name, department in accounts:
            if c.users.first({"email": email}):
                continue
            user = c.users.insert({
                "username": email.split("@")[0], "email": email,
                "passwordHash": make_password("CampusDemo123!"),
                "role": role, "isActive": True, "createdAt": now(),
                **({"companyApprovalStatus": "APPROVED"} if role == "COMPANY" else {}),
            })
            c.profiles.insert({
                "userId": user["id"], "fullName": name, "department": department,
                "semester": "7th", "bio": "A member of the Bahria University student community.",
                "startingRate": 2500 if role == "FREELANCER" else 0,
                "skillIds": [], "portfolio": [], "avgRating": 4.8, "completedJobs": 2,
                "title": "Campus Creative & Developer" if role == "FREELANCER" else "",
                "location": "Bahria University Islamabad",
                "experience": "Student projects, society events, and freelance campus work.",
                "education": "Bahria University - Bachelor's degree",
                "linkedin": "", "website": "",
                **({
                    "companyName": "Shark Campus Services",
                    "companyType": "Technology",
                    "contactPhone": "+92-300-0000000",
                    "address": "Islamabad",
                    "companyDescription": "A demo enterprise offering campus technology services.",
                } if role == "COMPANY" else {}),
            })
        skills = (
            ("Python", "Programming"), ("Django", "Programming"),
            ("React", "Programming"), ("MongoDB", "Programming"),
            ("Figma", "Design"), ("Graphic Design", "Design"),
            ("Video Editing", "Video"), ("Premiere Pro", "Video"),
            ("Calculus Tutoring", "Tutoring"), ("Physics Tutoring", "Tutoring"),
            ("Event Management", "Events"), ("Technical Writing", "Writing"),
        )
        inserted_skills = {}
        for name, category in skills:
            skill = c.skills.first({"nameNormalized": name.casefold()})
            if not skill:
                skill = c.skills.first({"name": name})
            if skill:
                c.skills.update({"id": skill["id"]}, {
                    "name": name, "nameNormalized": name.casefold(), "category": category,
                })
                skill.update({"name": name, "nameNormalized": name.casefold(), "category": category})
            else:
                skill = c.skills.insert({
                    "name": name, "nameNormalized": name.casefold(), "category": category,
                })
            inserted_skills[name] = skill["id"]
        freelancer = c.users.first({"email": "freelancer@student.bahria.edu.pk"})
        if freelancer:
            c.profiles.update({"userId": freelancer["id"]}, {
                "skillIds": [
                    inserted_skills["Figma"], inserted_skills["Graphic Design"],
                    inserted_skills["Python"], inserted_skills["Django"],
                ]
            })
        settings = {
            "id": "app",
            "allowedEmailDomain": "@student.bahria.edu.pk",
            "matchingStrategy": "WEIGHTED",
            "weightedConfig": {"skill": 0.7, "rate": 0.2, "rating": 0.1},
        }
        if c.settings.first({"id": "app"}):
            c.settings.update({"id": "app"}, settings)
        else:
            c.settings.insert(settings)
        client = c.users.first({"email": "client@student.bahria.edu.pk"})
        if client and not c.jobs.count():
            c.jobs.insert({
                "clientId": client["id"],
                "title": "Build a student society event poster",
                "description": "Create a polished, print-ready poster for an upcoming campus event.",
                "category": "Poster Design", "budget": 6000,
                "deadline": "2027-01-30", "requiredSkillIds": [
                    inserted_skills["Figma"], inserted_skills["Graphic Design"],
                ],
                "attachments": [], "status": "OPEN", "createdAt": now(),
            })
        self.stdout.write(self.style.SUCCESS(
            "Demo data is ready. Password for each demo account: CampusDemo123!"
        ))
