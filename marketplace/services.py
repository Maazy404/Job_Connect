import hashlib
import math
import secrets
from datetime import date, datetime, timezone

from django.contrib.auth.hashers import check_password, make_password

from .repositories import Repository

from .errors import (
    AuthenticationError,
    AuthorizationError,
    BusinessRuleError,
    NotFoundError,
    ValidationError,
)
from .file_validation import validate_attachment
from .matching import SkillMatchStrategy, WeightedMatchStrategy


def now():
    return datetime.now(timezone.utc).isoformat()


def run_transaction(collection, operation):
    client = collection.database.client
    topology = client.admin.command("hello")
    if not topology.get("setName") and topology.get("msg") != "isdbgrid":
        return operation(None)
    with client.start_session() as session:
        with session.start_transaction():
            return operation(session)


def public_user(user):
    return {key: value for key, value in user.items() if key != "passwordHash"}


def require_role(actor, *roles):
    if actor.get("role") not in roles:
        raise AuthorizationError("You do not have permission to perform this action.")


class AuditService:
    def __init__(self, repository):
        self.repository = repository

    def record(self, action, actor_id, entity_id, summary, target_user_id=None, session=None):
        return self.repository.insert({
            "action": action, "actorId": actor_id, "targetUserId": target_user_id,
            "entityId": entity_id, "summary": summary, "createdAt": now(),
        }, session=session)

    def for_user(self, user_id):
        rows = self.repository.find(
            {"targetUserId": user_id}, sort=[("createdAt", -1)], limit=50
        )
        return [{**row, "isRead": bool(row.get("readAt"))} for row in rows]

    def mark_read(self, user_id):
        rows = self.repository.find({"targetUserId": user_id})
        unread = [row for row in rows if not row.get("readAt")]
        read_at = now()
        for row in unread:
            self.repository.update({"id": row["id"]}, {"readAt": read_at})
        return len(unread)


class AuthService:
    def __init__(self, users, profiles, sessions, settings):
        self.users, self.profiles, self.sessions, self.settings = users, profiles, sessions, settings

    def register(self, data):
        required = ("email", "password", "confirmPassword", "role")
        if any(not str(data.get(key, "")).strip() for key in required):
            raise ValidationError("Complete all required fields.")
        role = data["role"]
        if role not in ("CLIENT", "FREELANCER", "COMPANY"):
            raise ValidationError("Choose Student or Company.", "role")
        email = data["email"].strip().lower()
        if role == "COMPANY":
            company_required = (
                "fullName", "companyName", "companyType", "contactPhone", "address",
                "companyDescription",
            )
            if any(not str(data.get(key, "")).strip() for key in company_required):
                raise ValidationError("Complete all required company details.")
            if email.count("@") != 1 or "." not in email.rsplit("@", 1)[-1]:
                raise ValidationError("Enter a valid company email address.", "email")
        else:
            student_required = ("fullName", "department", "semester")
            if any(not str(data.get(key, "")).strip() for key in student_required):
                raise ValidationError("Complete all required fields.")
            settings = self.settings.first({"id": "app"}) or {
                "allowedEmailDomain": "@student.bahria.edu.pk"
            }
            domain = settings["allowedEmailDomain"].lower()
            if not email.endswith(domain) or email.count("@") != 1:
                raise ValidationError(f"Use your university email ending in {domain}.", "email")
        if len(data["password"]) < 8:
            raise ValidationError("Password must contain at least 8 characters.", "password")
        if data["password"] != data["confirmPassword"]:
            raise ValidationError("Passwords do not match.", "confirmPassword")
        if self.users.first({"email": email}):
            raise BusinessRuleError("An account with this email already exists.", "email")
        token = secrets.token_urlsafe(32)

        def create(session):
            user = None
            try:
                user = self.users.insert({
                    "username": email.split("@")[0],
                    "email": email,
                    "passwordHash": make_password(data["password"]),
                    "role": role,
                    "isActive": True,
                    **({"companyApprovalStatus": "PENDING"} if role == "COMPANY" else {}),
                    "createdAt": now(),
                }, session=session)
                profile = self.profiles.insert({
                    "userId": user["id"], "fullName": data["fullName"].strip(),
                    "department": str(data.get("department", data.get("companyType", ""))).strip(),
                    "semester": str(data.get("semester", "")),
                    "bio": "", "startingRate": 0, "skillIds": [], "portfolio": [],
                    "avgRating": 0, "completedJobs": 0,
                    **({
                        "companyName": str(data["companyName"]).strip(),
                        "companyType": str(data["companyType"]).strip(),
                        "contactPhone": str(data["contactPhone"]).strip(),
                        "website": str(data.get("website", "")).strip(),
                        "address": str(data["address"]).strip(),
                        "companyDescription": str(data["companyDescription"]).strip(),
                    } if role == "COMPANY" else {}),
                }, session=session)
                self.sessions.insert({
                    "tokenHash": hashlib.sha256(token.encode()).hexdigest(),
                    "userId": user["id"], "createdAt": now(),
                }, session=session)
            except Exception:
                if session is None and user:
                    self.profiles.delete({"userId": user["id"]})
                    self.sessions.delete({
                        "tokenHash": hashlib.sha256(token.encode()).hexdigest()
                    })
                    self.users.delete({"id": user["id"]})
                raise
            return user, profile

        user, profile = run_transaction(self.users.collection, create)
        return {"token": token, "user": public_user(user), "profile": profile}

    def login(self, email, password):
        user = self.users.first({"email": str(email).strip().lower()})
        if not user or not check_password(password, user.get("passwordHash", "")):
            raise AuthenticationError("Email or password is incorrect.")
        if not user.get("isActive", True):
            raise AuthorizationError("Your account is inactive.")
        profile = self.profiles.first({"userId": user["id"]})
        if not profile:
            raise NotFoundError("The user profile could not be found.")
        return self._issue(user, profile)

    def _issue(self, user, profile):
        token = secrets.token_urlsafe(32)
        self.sessions.insert({
            "tokenHash": hashlib.sha256(token.encode()).hexdigest(),
            "userId": user["id"], "createdAt": now(),
        })
        return {"token": token, "user": public_user(user), "profile": profile}

    def authenticate(self, token):
        if not token:
            raise AuthenticationError("Sign in to continue.")
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        session = self.sessions.first({"tokenHash": token_hash})
        user = self.users.get(session["userId"]) if session else None
        if not user or not user.get("isActive", True):
            raise AuthenticationError("Your session has expired. Sign in again.")
        return public_user(user)

    def logout(self, token):
        if token:
            self.sessions.delete({"tokenHash": hashlib.sha256(token.encode()).hexdigest()})


class ProfileService:
    def __init__(self, users, profiles, skills, reviews):
        self.users, self.profiles, self.skills, self.reviews = users, profiles, skills, reviews

    def get(self, user_id):
        profile = self.profiles.first({"userId": user_id})
        if not profile:
            raise NotFoundError("Profile not found.")
        return profile

    def update(self, actor, data):
        profile = self.get(actor["id"])
        changes = {key: data[key] for key in (
            "fullName", "department", "semester", "bio", "startingRate",
            "profilePicture", "profilePictureShape", "title", "location",
            "website", "linkedin", "experience", "education", "resume",
        ) if key in data}
        if "fullName" in changes and not str(changes["fullName"]).strip():
            raise ValidationError("Full name is required.", "fullName")
        if "startingRate" in changes:
            try:
                rate = float(changes["startingRate"])
            except (TypeError, ValueError) as exc:
                raise ValidationError("Enter a valid rate.", "startingRate") from exc
            if not math.isfinite(rate):
                raise ValidationError("Enter a valid rate.", "startingRate")
            changes["startingRate"] = max(0, rate)
        if "resume" in changes and changes["resume"]:
            resume = changes["resume"]
            changes["resume"] = validate_attachment({
                "name": resume.get("name", "resume.pdf"),
                "mimeType": resume.get("mimeType"),
                "dataUrl": resume.get("dataUrl"),
            })
        if "profilePicture" in changes and changes["profilePicture"]:
            profile_picture = changes["profilePicture"]
            declared_type = profile_picture[5:].split(";", 1)[0] if profile_picture.startswith("data:") else ""
            extension = "jpg" if declared_type == "image/jpeg" else "png"
            changes["profilePicture"] = validate_attachment({
                "name": f"profile.{extension}", "mimeType": declared_type,
                "dataUrl": profile_picture,
            }, image_only=True)["dataUrl"]
        if ("profilePictureShape" in changes
                and changes["profilePictureShape"] not in ("CIRCLE", "SQUARE")):
            raise ValidationError("Choose a circular or square photo crop.", "profilePictureShape")
        self.profiles.update({"userId": actor["id"]}, changes)
        return {**profile, **changes}

    def update_skills(self, actor, skill_ids):
        require_role(actor, "FREELANCER")
        known = {skill["id"] for skill in self.skills.find()}
        if not set(skill_ids).issubset(known):
            raise ValidationError("One or more selected skills are unavailable.", "skillIds")
        self.profiles.update({"userId": actor["id"]}, {"skillIds": list(dict.fromkeys(skill_ids))})
        return self.get(actor["id"])

    def upsert_portfolio(self, actor, data):
        require_role(actor, "FREELANCER")
        profile = self.get(actor["id"])
        items = list(profile.get("portfolio", []))
        item_id = data.get("id")
        item = {
            "id": item_id or secrets.token_hex(12),
            "title": str(data.get("title", "")).strip(),
            "description": str(data.get("description", "")).strip(),
            "link": str(data.get("link", "")).strip(),
        }
        if not item["title"]:
            raise ValidationError("Portfolio title is required.", "title")
        if data.get("fileDataUrl"):
            attachment = validate_attachment({
                "name": data.get("fileName", "portfolio.pdf"),
                "fileDataUrl": data["fileDataUrl"],
            })
            item["fileName"] = attachment["name"]
            item["fileDataUrl"] = attachment["dataUrl"]
        items = [existing for existing in items if existing.get("id") != item_id]
        items.append(item)
        self.profiles.update({"userId": actor["id"]}, {"portfolio": items})
        return {**profile, "portfolio": items}

    def delete_portfolio(self, actor, item_id):
        require_role(actor, "FREELANCER")
        profile = self.get(actor["id"])
        items = [item for item in profile.get("portfolio", []) if item.get("id") != item_id]
        if len(items) == len(profile.get("portfolio", [])):
            raise NotFoundError("Portfolio item not found.")
        self.profiles.update({"userId": actor["id"]}, {"portfolio": items})
        return {**profile, "portfolio": items}

    def public_profile(self, user_id):
        user = self.users.get(user_id)
        if not user:
            raise NotFoundError("Profile not found.")
        profile = self.get(user_id)
        reviews = self.reviews.find({"revieweeId": user_id}, sort=[("createdAt", -1)])
        return {
            "user": public_user(user), "profile": profile,
            "skills": [skill for skill in self.skills.find()
                       if skill["id"] in profile.get("skillIds", [])],
            "reviews": reviews,
        }


class JobService:
    def __init__(self, jobs, proposals, profiles, skills):
        self.jobs, self.proposals, self.profiles, self.skills = jobs, proposals, profiles, skills

    def list(self, actor):
        jobs = self.jobs.find()
        if actor.get("role") == "FREELANCER":
            jobs = [job for job in jobs if job.get("status") == "OPEN"]
        return jobs

    def get(self, job_id):
        job = self.jobs.get(job_id)
        if not job:
            raise NotFoundError("Job not found.")
        return job

    def mine(self, actor):
        return [{
            **job, "proposalCount": self.proposals.count({"jobId": job["id"]})
        } for job in self.jobs.find({"clientId": actor["id"]}, sort=[("createdAt", -1)])]

    def create(self, actor, data):
        require_role(actor, "CLIENT", "COMPANY")
        if (actor["role"] == "COMPANY"
                and actor.get("companyApprovalStatus") != "APPROVED"):
            raise AuthorizationError("Your company must be approved before posting jobs.")
        title, description = str(data.get("title", "")).strip(), str(data.get("description", "")).strip()
        if not title or not description:
            raise ValidationError("Title and description are required.")
        try:
            budget = float(data.get("budget", 0))
        except (TypeError, ValueError) as exc:
            raise ValidationError("Enter a valid positive budget.", "budget") from exc
        if not math.isfinite(budget) or budget <= 0:
            raise ValidationError("Budget must be greater than zero.", "budget")
        deadline = str(data.get("deadline", ""))
        try:
            deadline_date = date.fromisoformat(deadline[:10])
        except ValueError as exc:
            raise ValidationError("Choose a valid deadline.", "deadline") from exc
        if deadline_date <= date.today():
            raise ValidationError("Choose a deadline in the future.", "deadline")
        categories = {
            "Programming Help", "Poster Design", "Video Editing",
            "Tutoring", "Event Assistance",
        }
        category = data.get("category", "Programming Help")
        if category not in categories:
            raise ValidationError("Choose a valid job category.", "category")
        known_skills = {skill["id"] for skill in self.skills.find()}
        required_skills = data.get("requiredSkillIds", [])
        if not set(required_skills).issubset(known_skills):
            raise ValidationError("One or more required skills are unavailable.", "requiredSkillIds")
        attachments = [validate_attachment(item) for item in data.get("attachments", [])]
        keywords = [str(keyword).strip() for keyword in data.get("keywords", []) if str(keyword).strip()]
        return self.jobs.insert({
            "clientId": actor["id"], "title": title, "description": description,
            "category": category, "budget": budget,
            "deadline": deadline, "requiredSkillIds": required_skills, "keywords": list(dict.fromkeys(keywords)),
            "attachments": attachments, "status": "OPEN", "createdAt": now(),
        })

    def close(self, actor, job_id):
        job = self.get(job_id)
        if job["clientId"] != actor["id"]:
            raise AuthorizationError("You can only close your own jobs.")
        if job["status"] != "OPEN":
            raise BusinessRuleError("Only open jobs can be closed.")
        return self.jobs.update({"id": job_id}, {"status": "CLOSED"})

    def update(self, actor, job_id, data):
        job = self.get(job_id)
        if job["clientId"] != actor["id"]:
            raise AuthorizationError("You can only update your own jobs.")
        if job["status"] != "OPEN":
            raise BusinessRuleError("Only open jobs can be edited.")
        changes = {key: data[key] for key in (
            "title", "description", "category", "budget", "deadline",
            "requiredSkillIds", "attachments", "keywords",
        ) if key in data}
        if "budget" in changes:
            try:
                changes["budget"] = float(changes["budget"])
            except (TypeError, ValueError) as exc:
                raise ValidationError("Enter a valid positive budget.", "budget") from exc
            if not math.isfinite(changes["budget"]) or changes["budget"] <= 0:
                raise ValidationError("Budget must be greater than zero.", "budget")
        if "category" in changes and changes["category"] not in {
            "Programming Help", "Poster Design", "Video Editing", "Tutoring",
            "Event Assistance",
        }:
            raise ValidationError("Choose a valid job category.", "category")
        if "requiredSkillIds" in changes:
            known_skills = {skill["id"] for skill in self.skills.find()}
            if not set(changes["requiredSkillIds"]).issubset(known_skills):
                raise ValidationError(
                    "One or more required skills are unavailable.", "requiredSkillIds"
                )
        if "deadline" in changes:
            try:
                deadline_date = date.fromisoformat(str(changes["deadline"])[:10])
            except ValueError as exc:
                raise ValidationError("Choose a valid deadline.", "deadline") from exc
            if deadline_date <= date.today():
                raise ValidationError("Choose a deadline in the future.", "deadline")
        if "attachments" in changes:
            changes["attachments"] = [
                validate_attachment(item) for item in changes["attachments"]
            ]
        self.jobs.update({"id": job_id}, changes)
        return {**job, **changes}


class MatchingService:
    def __init__(self, settings):
        self.settings = settings

    def strategy(self):
        config = self.settings.first({"id": "app"}) or {}
        if config.get("matchingStrategy", "WEIGHTED") == "SKILL":
            return SkillMatchStrategy()
        return WeightedMatchStrategy(config.get("weightedConfig"))

    def set_strategy(self, actor, strategy):
        require_role(actor, "FREELANCER")
        if strategy not in ("SKILL", "WEIGHTED"):
            raise ValidationError("Choose a supported matching strategy.", "strategy")
        current = self.settings.first({"id": "app"})
        if current:
            self.settings.update({"id": "app"}, {"matchingStrategy": strategy})
        else:
            self.settings.insert({
                "id": "app", "allowedEmailDomain": "@student.bahria.edu.pk",
                "matchingStrategy": strategy,
                "weightedConfig": {"skill": 0.7, "rate": 0.2, "rating": 0.1},
            })
        return {"type": strategy}

    def rank(self, profile, jobs):
        strategy = self.strategy()
        return sorted(
            [{"job": job, "score": strategy.calculate_score(profile, job)} for job in jobs],
            key=lambda item: item["score"], reverse=True,
        )

    def freelancers_for_profile(self, profile, freelancers):
        required_ids = set(profile.get("skillIds", []))
        strategy = self.strategy()
        ranked = []
        for freelancer_profile in freelancers:
            synthetic_job = {
                "requiredSkillIds": list(required_ids),
                "budget": freelancer_profile.get("startingRate", 0),
            }
            ranked.append({
                "profile": freelancer_profile,
                "score": strategy.calculate_score(freelancer_profile, synthetic_job),
            })
        return sorted(ranked, key=lambda item: item["score"], reverse=True)


class ProposalService:
    def __init__(self, jobs, proposals, profiles, users, audit):
        self.jobs, self.proposals, self.profiles, self.users = jobs, proposals, profiles, users
        self.audit = audit

    def submit(self, actor, data):
        require_role(actor, "FREELANCER")
        job = self.jobs.get(data.get("jobId", ""))
        if not job or job.get("status") != "OPEN":
            raise BusinessRuleError("This job is no longer accepting proposals.")
        if job["clientId"] == actor["id"]:
            raise AuthorizationError("You cannot bid on your own job.")
        if self.proposals.first({"jobId": job["id"], "freelancerId": actor["id"]}):
            raise BusinessRuleError("You have already submitted a proposal for this job.")
        try:
            bid, days = float(data.get("bidAmount", 0)), int(data.get("deliveryDays", 0))
        except (TypeError, ValueError) as exc:
            raise ValidationError("Enter a valid bid and delivery time.") from exc
        if (not str(data.get("coverLetter", "")).strip() or not math.isfinite(bid)
                or bid <= 0 or days <= 0):
            raise ValidationError("Cover letter, positive bid, and delivery days are required.")
        resume = None
        if data.get("resume"):
            resume = validate_attachment({
                "name": data.get("resumeName", "resume.pdf"),
                "mimeType": data["resume"].get("mimeType"),
                "dataUrl": data["resume"].get("dataUrl"),
            })
        proposal = self.proposals.insert({
            "jobId": job["id"], "freelancerId": actor["id"],
            "coverLetter": str(data["coverLetter"]).strip(), "bidAmount": bid,
            "deliveryDays": days, "resume": resume,
            "status": "PENDING", "createdAt": now(),
        })
        audit_entry = self.audit.record(
            "PROPOSAL_RECEIVED", actor["id"], proposal["id"],
            f"New proposal received for {job['title']}.", job["clientId"],
        )
        return proposal

    def list_for_job(self, actor, job_id):
        job = self.jobs.get(job_id)
        if not job:
            raise NotFoundError("Job not found.")
        if actor["id"] != job["clientId"] and actor["role"] != "ADMIN":
            raise AuthorizationError("Only the job owner can view proposals.")
        result = []
        for proposal in self.proposals.find({"jobId": job_id}, sort=[("createdAt", -1)]):
            result.append({**proposal, "freelancerProfile": self.profiles.first(
                {"userId": proposal["freelancerId"]}
            )})
        return result

    def mine(self, actor):
        result = []
        for proposal in self.proposals.find({"freelancerId": actor["id"]}, sort=[("createdAt", -1)]):
            result.append({**proposal, "job": self.jobs.get(proposal["jobId"])})
        return result

    def withdraw(self, actor, proposal_id):
        proposal = self.proposals.get(proposal_id)
        if not proposal or proposal["freelancerId"] != actor["id"]:
            raise NotFoundError("Proposal not found.")
        if proposal["status"] != "PENDING":
            raise BusinessRuleError("Only pending proposals can be withdrawn.")
        return self.proposals.update({"id": proposal_id}, {"status": "WITHDRAWN"})

    def reject(self, actor, proposal_id):
        proposal = self.proposals.get(proposal_id)
        job = self.jobs.get(proposal["jobId"]) if proposal else None
        if not proposal or not job:
            raise NotFoundError("Proposal not found.")
        require_role(actor, "CLIENT", "COMPANY")
        if job["clientId"] != actor["id"]:
            raise AuthorizationError("You can only manage proposals on your own jobs.")
        if proposal["status"] != "PENDING":
            raise BusinessRuleError("Only pending proposals can be rejected.")
        updated = self.proposals.update({"id": proposal_id}, {"status": "REJECTED"})
        self.audit.record(
            "PROPOSAL_REJECTED", actor["id"], proposal_id,
            f"Your proposal for {job['title']} was declined.", proposal["freelancerId"],
        )
        return updated


class ContractService:
    def __init__(self, jobs, proposals, contracts, payments, profiles,
                 payment_service, audit):
        self.jobs, self.proposals = jobs, proposals
        self.contracts, self.payments, self.profiles = contracts, payments, profiles
        self.payment_service = payment_service
        self.audit = audit

    def accept(self, actor, proposal_id):
        proposal = self.proposals.get(proposal_id)
        job = self.jobs.get(proposal["jobId"]) if proposal else None
        if not proposal or not job:
            raise NotFoundError("Proposal not found.")
        require_role(actor, "CLIENT", "COMPANY")
        if actor["id"] != job["clientId"]:
            raise AuthorizationError("Only the job owner can accept proposals.")
        if proposal["status"] != "PENDING":
            raise BusinessRuleError("This proposal is no longer pending.")
        def accept(session):
            contract = None
            payment = None
            claimed = None
            audit_entry = None
            rejected_ids = []
            try:
                claimed = self.jobs.atomic_update(
                    {"id": job["id"], "status": "OPEN"}, {"status": "IN_PROGRESS"},
                    session=session,
                )
                if not claimed:
                    raise BusinessRuleError(
                        "Another proposal has already been accepted for this job."
                    )
                contract = self.contracts.insert({
                    "proposalId": proposal_id, "jobId": job["id"], "clientId": actor["id"],
                    "freelancerId": proposal["freelancerId"],
                    "agreedAmount": proposal["bidAmount"], "status": "ACTIVE",
                    "startedAt": now(),
                    "workflow": [
                        {"key": "proposal", "label": "Proposal accepted", "status": "COMPLETE", "at": now()},
                        {"key": "work", "label": "Work in progress", "status": "ACTIVE", "at": now()},
                        {"key": "review", "label": "Client review", "status": "PENDING", "at": None},
                        {"key": "payment", "label": "Payment released", "status": "PENDING", "at": None},
                    ],
                }, session=session)
                payment = self.payments.insert({
                    "contractId": contract["id"], "amount": proposal["bidAmount"],
                    "status": "HELD", "createdAt": now(), "updatedAt": now(),
                }, session=session)
                self.proposals.update(
                    {"id": proposal_id}, {"status": "ACCEPTED"}, session=session
                )
                self.audit.record(
                    "PROPOSAL_ACCEPTED", actor["id"], proposal_id,
                    f"Your proposal for {job['title']} was accepted.",
                    proposal["freelancerId"], session=session,
                )
                for other in self.proposals.find(
                    {"jobId": job["id"], "status": "PENDING"}, session=session
                ):
                    if other["id"] != proposal_id:
                        rejected_ids.append(other["id"])
                        self.proposals.update(
                            {"id": other["id"]}, {"status": "REJECTED"}, session=session
                        )
                return contract
            except Exception:
                if session is None and claimed:
                    if payment:
                        self.payments.delete({"id": payment["id"]})
                    if contract:
                        self.contracts.delete({"id": contract["id"]})
                    if audit_entry:
                        self.audit.repository.delete({"id": audit_entry["id"]})
                    self.proposals.update({"id": proposal_id}, {"status": "PENDING"})
                    for other_id in rejected_ids:
                        self.proposals.update({"id": other_id}, {"status": "PENDING"})
                    self.jobs.update({"id": job["id"]}, {"status": "OPEN"})
                raise

        return run_transaction(self.jobs.collection, accept)

    def _authorized(self, actor, contract_id):
        contract = self.contracts.get(contract_id)
        if not contract:
            raise NotFoundError("Contract not found.")
        if actor["id"] not in (contract["clientId"], contract["freelancerId"]) and actor["role"] != "ADMIN":
            raise AuthorizationError("Only the contract participants can access this contract.")
        return contract

    def list_mine(self, actor):
        contracts = self.contracts.find({
            "$or": [{"clientId": actor["id"]}, {"freelancerId": actor["id"]}]
        }, sort=[("startedAt", -1)])
        return [{
            "contract": item, "job": self.jobs.get(item["jobId"]),
            "payment": self.payments.first({"contractId": item["id"]}),
        } for item in contracts]

    def details(self, actor, contract_id):
        contract = self._authorized(actor, contract_id)
        return {
            "contract": contract, "job": self.jobs.get(contract["jobId"]),
            "payment": self.payments.first({"contractId": contract_id}),
        }

    def submit_work(self, actor, contract_id, data):
        contract = self._authorized(actor, contract_id)
        if actor["id"] != contract["freelancerId"]:
            raise AuthorizationError("Only the freelancer can submit work.")
        if contract["status"] != "ACTIVE":
            raise BusinessRuleError("Work can only be submitted for an active contract.")
        submission = {key: data[key] for key in ("note", "link", "fileName", "fileDataUrl") if data.get(key)}
        if not submission:
            raise ValidationError("Provide a note, link, or file.")
        if submission.get("fileDataUrl"):
            attachment = validate_attachment({
                "name": submission.get("fileName", "submission.pdf"),
                "fileDataUrl": submission["fileDataUrl"],
            })
            submission["fileName"] = attachment["name"]
            submission["fileDataUrl"] = attachment["dataUrl"]
        submission["submittedAt"] = now()
        updated = self.contracts.update({"id": contract_id}, {
            "status": "SUBMITTED", "submission": submission, "submittedAt": now(),
            "workflow": [
                {"key": "proposal", "label": "Proposal accepted", "status": "COMPLETE", "at": contract.get("startedAt")},
                {"key": "work", "label": "Work submitted", "status": "COMPLETE", "at": submission["submittedAt"]},
                {"key": "review", "label": "Client review", "status": "ACTIVE", "at": submission["submittedAt"]},
                {"key": "payment", "label": "Payment released", "status": "PENDING", "at": None},
            ],
        })
        self.audit.record(
            "WORK_SUBMITTED", actor["id"], contract_id,
            "Freelancer submitted work for review.", contract["clientId"],
        )
        return updated

    def approve(self, actor, contract_id):
        contract = self._authorized(actor, contract_id)
        if actor["id"] != contract["clientId"]:
            raise AuthorizationError("Only the client can approve submitted work.")
        if contract["status"] != "SUBMITTED":
            raise BusinessRuleError("Only submitted work can be approved.")
        def approve(session):
                payment = self.payments.first({"contractId": contract_id}, session=session)
                if not payment:
                    raise BusinessRuleError("The held payment could not be released.")
                self.payment_service.transition(
                    payment, "RELEASED", actor["id"], contract["freelancerId"],
                    session=session,
                )
                self.jobs.update(
                    {"id": contract["jobId"]}, {"status": "COMPLETED"}, session=session
                )
                profile = self.profiles.first(
                    {"userId": contract["freelancerId"]}, session=session
                ) or {}
                self.profiles.update({"userId": contract["freelancerId"]}, {
                    "completedJobs": int(profile.get("completedJobs", 0)) + 1
                }, session=session)
                return self.contracts.update(
                    {"id": contract_id}, {
                        "status": "COMPLETED", "completedAt": now(),
                        "workflow": [
                            {"key": "proposal", "label": "Proposal accepted", "status": "COMPLETE", "at": contract.get("startedAt")},
                            {"key": "work", "label": "Work submitted", "status": "COMPLETE", "at": contract.get("submittedAt")},
                            {"key": "review", "label": "Client approval", "status": "COMPLETE", "at": now()},
                            {"key": "payment", "label": "Payment released", "status": "COMPLETE", "at": now()},
                        ],
                    },
                    session=session,
                )

        return run_transaction(self.contracts.collection, approve)

    def revision(self, actor, contract_id, reason=""):
        contract = self._authorized(actor, contract_id)
        if actor["id"] != contract["clientId"]:
            raise AuthorizationError("Only the client can request a revision.")
        if contract["status"] != "SUBMITTED":
            raise BusinessRuleError("A revision can only be requested for submitted work.")
        updated = self.contracts.update({"id": contract_id}, {
            "status": "ACTIVE", "revisionReason": str(reason), "submission": None,
            "workflow": [
                {"key": "proposal", "label": "Proposal accepted", "status": "COMPLETE", "at": contract.get("startedAt")},
                {"key": "work", "label": "Revision requested", "status": "ACTIVE", "at": now()},
                {"key": "review", "label": "Client review", "status": "PENDING", "at": None},
                {"key": "payment", "label": "Payment released", "status": "PENDING", "at": None},
            ],
        })
        self.audit.record(
            "REVISION_REQUESTED", actor["id"], contract_id,
            "The client requested a revision.", contract["freelancerId"],
        )
        return updated

    def cancel(self, actor, contract_id):
        contract = self._authorized(actor, contract_id)
        if contract["status"] in ("COMPLETED", "CANCELLED"):
            raise BusinessRuleError("This contract can no longer be cancelled.")
        other_party = contract["freelancerId"] if actor["id"] == contract["clientId"] else contract["clientId"]
        def cancel(session):
                payment = self.payments.first({"contractId": contract_id}, session=session)
                if payment and payment["status"] == "HELD":
                    self.payment_service.transition(
                        payment, "REFUNDED", actor["id"], other_party, session=session,
                    )
                self.jobs.update(
                    {"id": contract["jobId"]}, {"status": "CLOSED"}, session=session
                )
                updated = self.contracts.update({"id": contract_id}, {
                    "status": "CANCELLED", "cancelledAt": now(),
                    "workflow": [
                        {"key": "proposal", "label": "Proposal accepted", "status": "COMPLETE", "at": contract.get("startedAt")},
                        {"key": "work", "label": "Contract cancelled", "status": "COMPLETE", "at": now()},
                        {"key": "review", "label": "Client review", "status": "CANCELLED", "at": None},
                        {"key": "payment", "label": "Payment refunded", "status": "COMPLETE", "at": now()},
                    ],
                }, session=session)
                self.audit.record(
                    "CONTRACT_CANCELLED", actor["id"], contract_id,
                    "A contract was cancelled.", other_party, session=session,
                )
                return updated

        return run_transaction(self.contracts.collection, cancel)


class PaymentService:
    def __init__(self, payments, audit):
        self.payments, self.audit = payments, audit

    def transition(self, payment, next_status, actor_id, target_user_id, session=None):
        if next_status not in ("RELEASED", "REFUNDED") or payment.get("status") != "HELD":
            raise BusinessRuleError("Payment status can only move from Held to Released or Refunded.")
        updated = self.payments.atomic_update(
            {"id": payment["id"], "status": "HELD"},
            {"status": next_status, "updatedAt": now()}, session=session,
        )
        if not updated:
            raise BusinessRuleError("This payment has already changed.")
        self.audit.record(
            "PAYMENT_STATUS_CHANGED", actor_id, payment["contractId"],
            f"Simulated payment status changed to {next_status.title()}.", target_user_id,
            session=session,
        )
        return updated


class MessageService:
    def __init__(self, jobs, proposals, contracts, messages, audit):
        self.jobs, self.proposals, self.contracts, self.messages = jobs, proposals, contracts, messages
        self.audit = audit

    def _can_access(self, actor, job_id):
        job = self.jobs.get(job_id)
        if not job:
            raise NotFoundError("Job not found.")
        participant = actor["id"] == job["clientId"] or self.proposals.first({
            "jobId": job_id, "freelancerId": actor["id"]
        }) or self.contracts.first({
            "jobId": job_id, "freelancerId": actor["id"]
        })
        if not participant:
            raise AuthorizationError("Only participants can access this conversation.")
        return job

    def send(self, actor, data):
        job = self._can_access(actor, data.get("jobId", ""))
        receiver_id = data.get("receiverId")
        if actor["id"] == job["clientId"]:
            valid_peer = (
                self.proposals.first({"jobId": job["id"], "freelancerId": receiver_id})
                or self.contracts.first({"jobId": job["id"], "freelancerId": receiver_id})
            )
        else:
            valid_peer = receiver_id == job["clientId"]
        content = str(data.get("content", "")).strip()
        attachments = [validate_attachment(item) for item in data.get("attachments", [])]
        if not valid_peer or (not content and not attachments):
            raise ValidationError("Choose a valid participant and enter a message or attachment.")
        message = self.messages.insert({
            "jobId": job["id"], "senderId": actor["id"], "receiverId": receiver_id,
            "content": content, "attachments": attachments,
            "isRead": False, "createdAt": now(),
        })
        self.audit.record(
            "NEW_MESSAGE", actor["id"], job["id"], "You received a new message.", receiver_id,
        )
        return message

    def thread(self, actor, job_id, peer_id):
        self._can_access(actor, job_id)
        rows = self.messages.find({"jobId": job_id}, sort=[("createdAt", 1)])
        rows = [row for row in rows if {row["senderId"], row["receiverId"]} == {actor["id"], peer_id}]
        for row in rows:
            if row["receiverId"] == actor["id"] and not row["isRead"]:
                self.messages.update({"id": row["id"]}, {"isRead": True})
                row["isRead"] = True
        return rows

    def unread_count(self, actor):
        return self.messages.count({"receiverId": actor["id"], "isRead": False})


class ReviewService:
    def __init__(self, contracts, reviews, profiles, audit):
        self.contracts, self.reviews, self.profiles = contracts, reviews, profiles
        self.audit = audit

    def submit(self, actor, data):
        contract = self.contracts.get(data.get("contractId", ""))
        if not contract or contract["status"] != "COMPLETED":
            raise BusinessRuleError("Reviews are available after a contract is completed.")
        if actor["id"] == contract["clientId"]:
            reviewee = contract["freelancerId"]
        elif actor["id"] == contract["freelancerId"]:
            reviewee = contract["clientId"]
        else:
            raise AuthorizationError("Only contract participants can leave reviews.")
        if self.reviews.first({"contractId": contract["id"], "reviewerId": actor["id"]}):
            raise BusinessRuleError("You have already reviewed this contract.")
        try:
            rating = int(data.get("rating"))
        except (TypeError, ValueError) as exc:
            raise ValidationError("Choose a rating from 1 to 5.", "rating") from exc
        if rating < 1 or rating > 5:
            raise ValidationError("Choose a rating from 1 to 5.", "rating")
        review = self.reviews.insert({
            "contractId": contract["id"], "reviewerId": actor["id"], "revieweeId": reviewee,
            "rating": rating, "comment": str(data.get("comment", ""))[:1000], "createdAt": now(),
        })
        existing = self.reviews.find({"revieweeId": reviewee})
        self.profiles.update({"userId": reviewee}, {
            "avgRating": round(sum(item["rating"] for item in existing) / len(existing), 2)
        })
        self.audit.record(
            "REVIEW_POSTED", actor["id"], contract["id"],
            "You received a new review.", reviewee,
        )
        return review


class AdminService:
    def __init__(self, users, jobs, skills, profiles, settings, contracts, audit):
        self.users, self.jobs, self.skills = users, jobs, skills
        self.profiles, self.settings, self.contracts = profiles, settings, contracts
        self.audit = audit

    def require_admin(self, actor):
        require_role(actor, "ADMIN")

    def list_users(self, actor):
        self.require_admin(actor)
        return [{
            "user": public_user(user),
            "profile": self.profiles.first({"userId": user["id"]}),
        } for user in self.users.find()]

    def list_companies(self, actor):
        self.require_admin(actor)
        return [{
            "user": public_user(user),
            "profile": self.profiles.first({"userId": user["id"]}),
        } for user in self.users.find({"role": "COMPANY"})]

    def review_company(self, actor, user_id, decision):
        self.require_admin(actor)
        if decision not in ("APPROVED", "REJECTED"):
            raise ValidationError("Choose an approval decision.")
        company = self.users.get(user_id)
        if not company or company.get("role") != "COMPANY":
            raise NotFoundError("Company account not found.")
        updated = self.users.update({"id": user_id}, {"companyApprovalStatus": decision})
        self.audit.record(
            "COMPANY_REVIEWED", actor["id"], user_id,
            f"Company account {decision.lower()}.", user_id,
        )
        return public_user(updated)

    def create_skill(self, actor, name, category):
        self.require_admin(actor)
        name, category = str(name).strip(), str(category).strip()
        if not name or not category:
            raise ValidationError("Skill name and category are required.")
        if any(skill.get("name", "").casefold() == name.casefold() for skill in self.skills.find()):
            raise BusinessRuleError("A skill with this name already exists.", "name")
        return self.skills.insert({
            "name": name, "nameNormalized": name.casefold(), "category": category,
        })

    def update_skill(self, actor, skill_id, name, category):
        self.require_admin(actor)
        existing = self.skills.get(skill_id)
        if not existing:
            raise NotFoundError("Skill not found.")
        name, category = str(name).strip(), str(category).strip()
        if not name or not category:
            raise ValidationError("Skill name and category are required.")
        if any(skill["id"] != skill_id and skill.get("name", "").casefold() == name.casefold()
               for skill in self.skills.find()):
            raise BusinessRuleError("A skill with this name already exists.", "name")
        return self.skills.update({"id": skill_id}, {
            "name": name, "nameNormalized": name.casefold(), "category": category,
        })

    def delete_skill(self, actor, skill_id):
        self.require_admin(actor)
        if not self.skills.delete({"id": skill_id}):
            raise NotFoundError("Skill not found.")
        return {"ok": True}

    def stats(self, actor):
        self.require_admin(actor)
        users, jobs = self.users.find(), self.jobs.find()
        return {
            "totalUsers": len(users), "activeUsers": sum(bool(u.get("isActive")) for u in users),
            "usersByRole": [{"role": role, "count": sum(u["role"] == role for u in users)}
                            for role in ("CLIENT", "FREELANCER", "COMPANY", "ADMIN")],
            "totalJobs": len(jobs),
            "jobsByStatus": [{"status": status, "count": sum(j["status"] == status for j in jobs)}
                             for status in ("OPEN", "IN_PROGRESS", "COMPLETED", "CLOSED")],
            "totalContracts": self.contracts.count(),
        }

    def toggle_user(self, actor, user_id):
        self.require_admin(actor)
        if actor["id"] == user_id:
            raise BusinessRuleError("You cannot deactivate your own account.")
        user = self.users.get(user_id)
        if not user:
            raise NotFoundError("User not found.")
        updated = self.users.update({"id": user_id}, {"isActive": not user.get("isActive", True)})
        self.audit.record(
            "USER_STATUS_CHANGED", actor["id"], user_id,
            f"Account {'activated' if updated['isActive'] else 'deactivated'}.", user_id,
        )
        return public_user(updated)

    def audit_logs(self, actor):
        self.require_admin(actor)
        return self.audit.repository.find(sort=[("createdAt", -1)], limit=200)

    def remove_job(self, actor, job_id):
        self.require_admin(actor)
        job = self.jobs.get(job_id)
        if not job:
            raise NotFoundError("Job not found.")
        self.jobs.delete({"id": job_id})
        self.audit.record("JOB_REMOVED", actor["id"], job_id, f"Job removed: {job['title']}.")
        return {"ok": True}

    def set_domain(self, actor, domain):
        self.require_admin(actor)
        domain = str(domain).strip().lower()
        if not domain.startswith("@") or "." not in domain:
            raise ValidationError("Enter a valid email domain, including @.")
        current = self.settings.first({"id": "app"})
        if current:
            self.settings.update({"id": "app"}, {"allowedEmailDomain": domain})
        else:
            self.settings.insert({
                "id": "app", "allowedEmailDomain": domain,
                "matchingStrategy": "WEIGHTED",
                "weightedConfig": {"skill": 0.7, "rate": 0.2, "rating": 0.1},
            })
        return self.settings.first({"id": "app"})


class ServiceContainer:
    """Composition root; all repositories and strategies are constructor-injected."""

    def __init__(self, db):
        self.users = users = Repository(db["users"])
        self.profiles = profiles = Repository(db["profiles"])
        self.skills = skills = Repository(db["skills"])
        self.jobs = jobs = Repository(db["jobs"])
        self.proposals = proposals = Repository(db["proposals"])
        self.contracts = contracts = Repository(db["contracts"])
        self.payments = payments = Repository(db["payments"])
        self.messages = messages = Repository(db["messages"])
        self.reviews = reviews = Repository(db["reviews"])
        self.audit_repository = Repository(db["audit_logs"])
        self.sessions = sessions = Repository(db["sessions"])
        self.settings = settings = Repository(db["settings"])
        self.audit = AuditService(self.audit_repository)
        self.auth = AuthService(users, profiles, sessions, settings)
        self.profile = ProfileService(users, profiles, skills, reviews)
        self.job = JobService(jobs, proposals, profiles, skills)
        self.matching = MatchingService(settings)
        self.proposal = ProposalService(jobs, proposals, profiles, users, self.audit)
        self.payment = PaymentService(payments, self.audit)
        self.contract = ContractService(
            jobs, proposals, contracts, payments, profiles, self.payment, self.audit
        )
        self.message = MessageService(jobs, proposals, contracts, messages, self.audit)
        self.review = ReviewService(contracts, reviews, profiles, self.audit)
        self.admin = AdminService(
            users, jobs, skills, profiles, settings, contracts, self.audit
        )
