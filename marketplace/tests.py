import base64
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from .errors import AuthorizationError, BusinessRuleError, ValidationError
from .file_validation import validate_attachment
from .matching import SkillMatchStrategy, WeightedMatchStrategy
from .services import (
    AdminService, AuditService, AuthService, ContractService, JobService, MessageService, PaymentService,
    ProfileService, ProposalService, ReviewService,
)
from .views import dispatch


class MemoryRepository:
    def __init__(self, items=()):
        self.items = list(items)

    def get(self, identity):
        return next((item for item in self.items if item.get("id") == identity), None)

    def first(self, query):
        return next((item for item in self.items if all(
            item.get(key) == value for key, value in query.items()
        )), None)

    def find(self, query=None, **_kwargs):
        query = query or {}
        return [item for item in self.items if all(
            item.get(key) == value for key, value in query.items()
        )]

    def count(self, query=None, **_kwargs):
        return len(self.find(query))

    def insert(self, item, session=None):
        stored = {"id": str(len(self.items) + 1), **item}
        self.items.append(stored)
        return stored

    def update(self, query, changes, **_kwargs):
        item = self.first(query)
        if not item:
            return None
        item.update(changes)
        return item

    def atomic_update(self, query, changes, session=None):
        return self.update(query, changes)

    def delete(self, query, **_kwargs):
        item = self.first(query)
        if not item:
            return False
        self.items.remove(item)
        return True


class AuditAndMessagingTests(SimpleTestCase):
    def test_mark_read_updates_only_unread_notifications_for_user(self):
        repository = MemoryRepository([
            {"id": "unread", "targetUserId": "user-1"},
            {"id": "read", "targetUserId": "user-1", "readAt": "2026-01-01"},
            {"id": "other-user", "targetUserId": "user-2"},
        ])
        service = AuditService(repository)

        self.assertEqual(service.mark_read("user-1"), 1)
        self.assertEqual(service.mark_read("user-1"), 0)
        notifications = {item["id"]: item for item in service.for_user("user-1")}
        self.assertTrue(notifications["unread"]["isRead"])
        self.assertTrue(notifications["read"]["isRead"])
        self.assertNotIn("readAt", repository.get("other-user"))

    def test_both_contract_participants_can_start_a_conversation(self):
        job = {"id": "job-1", "clientId": "client-1"}
        contract = {"jobId": "job-1", "clientId": "client-1", "freelancerId": "freelancer-1"}
        messages = MemoryRepository()
        service = MessageService(
            MemoryRepository([job]),
            MemoryRepository(),
            MemoryRepository([contract]),
            messages,
            AuditService(MemoryRepository()),
        )

        sent_by_freelancer = service.send(
            {"id": "freelancer-1", "role": "FREELANCER"},
            {"jobId": "job-1", "receiverId": "client-1", "content": "Hello"},
        )
        sent_by_client = service.send(
            {"id": "client-1", "role": "CLIENT"},
            {"jobId": "job-1", "receiverId": "freelancer-1", "content": "Welcome"},
        )

        self.assertEqual(sent_by_freelancer["receiverId"], "client-1")
        self.assertEqual(sent_by_client["receiverId"], "freelancer-1")
        freelancer_thread = service.thread(
            {"id": "freelancer-1", "role": "FREELANCER"}, "job-1", "client-1"
        )
        self.assertCountEqual(
            [message["content"] for message in freelancer_thread],
            ["Hello", "Welcome"],
        )


class MatchingStrategyTests(SimpleTestCase):
    def setUp(self):
        self.strategy = SkillMatchStrategy()

    def test_skill_match_empty_requirements_is_zero(self):
        self.assertEqual(self.strategy.calculate_score({"skillIds": ["python"]}, {}), 0)

    def test_skill_match_no_shared_skills_is_zero(self):
        self.assertEqual(self.strategy.calculate_score(
            {"skillIds": ["python"]}, {"requiredSkillIds": ["django"]}
        ), 0)

    def test_skill_match_partial_overlap(self):
        self.assertEqual(self.strategy.calculate_score(
            {"skillIds": ["python", "django"]},
            {"requiredSkillIds": ["python", "django", "mongo"]},
        ), 66.7)

    def test_skill_match_full_overlap(self):
        self.assertEqual(self.strategy.calculate_score(
            {"skillIds": ["python", "django"]},
            {"requiredSkillIds": ["python", "django"]},
        ), 100)

    def test_skill_match_deduplicates_ids(self):
        self.assertEqual(self.strategy.calculate_score(
            {"skillIds": ["python", "python"]},
            {"requiredSkillIds": ["python", "python", "django"]},
        ), 50)

    def test_weighted_match_uses_configured_weights(self):
        strategy = WeightedMatchStrategy({"skill": 0.7, "rate": 0.2, "rating": 0.1})
        score = strategy.calculate_score(
            {"skillIds": ["python"], "startingRate": 100, "avgRating": 5},
            {"requiredSkillIds": ["python"], "budget": 100},
        )
        self.assertEqual(score, 100)

    def test_weighted_match_score_is_bounded(self):
        strategy = WeightedMatchStrategy()
        score = strategy.calculate_score(
            {"skillIds": [], "startingRate": 100000, "avgRating": 5},
            {"requiredSkillIds": ["python"], "budget": 1},
        )
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 100)

    def test_weights_must_sum_to_one(self):
        with self.assertRaises(ValueError):
            WeightedMatchStrategy({"skill": 0.5, "rate": 0.2, "rating": 0.1})

    def test_weights_cannot_be_negative(self):
        with self.assertRaises(ValueError):
            WeightedMatchStrategy({"skill": 1.1, "rate": -0.1, "rating": 0})

    def test_weighted_match_empty_job_skills_is_finite(self):
        score = WeightedMatchStrategy().calculate_score(
            {"skillIds": [], "startingRate": 0, "avgRating": 0},
            {"requiredSkillIds": [], "budget": 100},
        )
        self.assertEqual(score, 14)


class MarketplaceRuleTests(SimpleTestCase):
    def test_job_creation_persists_requirements_scope_and_screening(self):
        service = JobService(
            MemoryRepository(), MemoryRepository(), MemoryRepository(),
            MemoryRepository([{"id": "skill-1"}]),
        )
        job = service.create({"id": "client-1", "role": "CLIENT"}, {
            "title": "Design a poster", "description": "Create a campaign poster.",
            "category": "Poster Design", "budget": 1200, "paymentType": "HOURLY",
            "deadline": (date.today() + timedelta(days=14)).isoformat(),
            "applicationDeadline": (date.today() + timedelta(days=5)).isoformat(),
            "startDate": (date.today() + timedelta(days=7)).isoformat(),
            "expectedDuration": "Two weeks", "requiredSkillIds": ["skill-1"],
            "experienceLevel": "INTERMEDIATE", "qualifications": "Figma experience",
            "responsibilities": "Create and revise designs",
            "deliverables": "Print-ready PDF", "complexity": "MEDIUM",
            "screeningQuestions": ["Share a design sample."], "status": "DRAFT",
        })

        self.assertEqual(job["status"], "DRAFT")
        self.assertEqual(job["paymentType"], "HOURLY")
        self.assertEqual(job["requiredSkillIds"], ["skill-1"])
        self.assertEqual(job["screeningQuestions"], ["Share a design sample."])
        self.assertEqual(job["deliverables"], "Print-ready PDF")

    def test_job_status_lifecycle_draft_open_paused_closed(self):
        jobs = MemoryRepository([{
            "id": "job-1", "clientId": "client-1", "status": "DRAFT",
            "title": "Campus task", "description": "Complete a campus task.",
            "budget": 100, "deadline": (date.today() + timedelta(days=7)).isoformat(),
        }])
        service = JobService(jobs, MemoryRepository(), MemoryRepository(), MemoryRepository())
        actor = {"id": "client-1", "role": "CLIENT"}

        service.set_status(actor, "job-1", "OPEN")
        service.set_status(actor, "job-1", "PAUSED")
        service.set_status(actor, "job-1", "OPEN")
        service.close(actor, "job-1")

        self.assertEqual(jobs.get("job-1")["status"], "CLOSED")
        self.assertEqual(
            [entry["status"] for entry in jobs.get("job-1")["statusHistory"]],
            ["OPEN", "PAUSED", "OPEN", "CLOSED"],
        )

    def test_incomplete_draft_can_be_completed_before_publishing(self):
        jobs = MemoryRepository()
        service = JobService(jobs, MemoryRepository(), MemoryRepository(), MemoryRepository())
        actor = {"id": "client-1", "role": "CLIENT"}
        draft = service.create(actor, {"status": "DRAFT"})

        service.update(actor, draft["id"], {
            "title": "Campus task", "description": "Complete a campus task.",
            "budget": 100,
            "deadline": (date.today() + timedelta(days=7)).isoformat(),
        })
        published = service.set_status(actor, draft["id"], "OPEN")

        self.assertEqual(published["status"], "OPEN")
        self.assertEqual(published["title"], "Campus task")

    def test_only_client_roles_can_edit_jobs(self):
        service = JobService(
            MemoryRepository([{"id": "job-1", "clientId": "student-1", "status": "DRAFT"}]),
            MemoryRepository(), MemoryRepository(), MemoryRepository(),
        )
        with self.assertRaises(AuthorizationError):
            service.update({"id": "student-1", "role": "FREELANCER"}, "job-1", {})

    def test_mine_includes_total_and_pending_proposal_counts(self):
        jobs = MemoryRepository([
            {"id": "job-1", "clientId": "client-1"},
            {"id": "job-2", "clientId": "client-1"},
            {"id": "other-job", "clientId": "client-2"},
        ])
        proposals = MemoryRepository([
            {"jobId": "job-1", "status": "PENDING"},
            {"jobId": "job-1", "status": "ACCEPTED"},
            {"jobId": "job-1", "status": "PENDING"},
            {"jobId": "job-2", "status": "REJECTED"},
        ])
        service = JobService(jobs, proposals, MemoryRepository(), MemoryRepository())

        result = service.mine({"id": "client-1", "role": "CLIENT"})

        self.assertEqual(
            [(job["proposalCount"], job["pendingProposalCount"]) for job in result],
            [(3, 2), (1, 0)],
        )

    def test_job_listing_omits_file_contents_but_detail_keeps_them(self):
        stored_job = {
            "id": "job-1", "clientId": "client-1", "status": "OPEN",
            "attachments": [{
                "name": "reference.pdf", "size": 4,
                "mimeType": "application/pdf", "dataUrl": "data:application/pdf;base64,JVBER",
            }],
        }
        service = JobService(
            MemoryRepository([stored_job]), MemoryRepository(),
            MemoryRepository(), MemoryRepository(),
        )

        listed_job = service.list({"id": "student-1", "role": "FREELANCER"})[0]
        detailed_job = service.get("job-1")

        self.assertNotIn("dataUrl", listed_job["attachments"][0])
        self.assertEqual(listed_job["attachments"][0]["name"], "reference.pdf")
        self.assertEqual(detailed_job["attachments"][0]["dataUrl"],
                         "data:application/pdf;base64,JVBER")

    def test_job_rejects_reference_files_over_combined_size_limit(self):
        service = JobService(
            MemoryRepository(), MemoryRepository(), MemoryRepository(), MemoryRepository(),
        )
        data = {
            "title": "Design a poster", "description": "Create a campaign poster.",
            "budget": 1200, "deadline": (date.today() + timedelta(days=14)).isoformat(),
            "requiredSkillIds": [], "attachments": [{}, {}],
        }
        with patch("marketplace.services.validate_attachment", side_effect=[
            {"size": 2_500_000}, {"size": 2_500_000},
        ]), self.assertRaises(ValidationError):
            service.create({"id": "client-1", "role": "CLIENT"}, data)

    def test_client_can_create_valid_job(self):
        service = JobService(
            MemoryRepository(), MemoryRepository(), MemoryRepository(), MemoryRepository()
        )
        job = service.create({"id": "client", "role": "CLIENT"}, {
            "title": "Design a poster", "description": "Create a campus event poster.",
            "category": "Poster Design", "budget": 2500,
            "deadline": (date.today() + timedelta(days=3)).isoformat(),
            "requiredSkillIds": [],
        })
        self.assertEqual(job["status"], "OPEN")
        self.assertEqual(job["budget"], 2500)

    def test_job_posting_requires_client_role(self):
        service = JobService(MemoryRepository(), MemoryRepository(),
                             MemoryRepository(), MemoryRepository())
        with self.assertRaises(AuthorizationError):
            service.create({"id": "freelancer", "role": "FREELANCER"}, {})

    def test_company_cannot_post_until_approved(self):
        service = JobService(MemoryRepository(), MemoryRepository(),
                             MemoryRepository(), MemoryRepository())
        with self.assertRaises(AuthorizationError):
            service.create({"id": "company", "role": "COMPANY",
                            "companyApprovalStatus": "PENDING"}, {})

    def test_approved_company_can_post_a_job(self):
        service = JobService(MemoryRepository(), MemoryRepository(),
                             MemoryRepository(), MemoryRepository())
        job = service.create({"id": "company", "role": "COMPANY",
                              "companyApprovalStatus": "APPROVED"}, {
            "title": "Design a poster", "description": "Create a campus event poster.",
            "category": "Poster Design", "budget": 2500,
            "deadline": (date.today() + timedelta(days=3)).isoformat(),
            "requiredSkillIds": [],
        })
        self.assertEqual(job["clientId"], "company")

    def test_job_posting_rejects_non_positive_budget(self):
        service = JobService(MemoryRepository(), MemoryRepository(),
                             MemoryRepository(), MemoryRepository())
        with self.assertRaises(ValidationError):
            service.create(
                {"id": "client", "role": "CLIENT"},
                {"title": "Task", "description": "Work", "budget": 0,
                 "deadline": "2027-01-30"},
            )

    def test_job_posting_rejects_unknown_category(self):
        service = JobService(MemoryRepository(), MemoryRepository(),
                             MemoryRepository(), MemoryRepository())
        with self.assertRaises(ValidationError):
            service.create(
                {"id": "client", "role": "CLIENT"},
                {"title": "Task", "description": "Work", "budget": 100,
                 "deadline": (date.today() + timedelta(days=3)).isoformat(),
                 "category": "Other"},
            )

    def test_freelancer_cannot_bid_on_own_job(self):
        job = {"id": "job1", "clientId": "client1", "status": "OPEN"}
        service = ProposalService(
            MemoryRepository([job]), MemoryRepository(),
            MemoryRepository(), MemoryRepository(), MemoryRepository(),
        )
        with self.assertRaises(AuthorizationError):
            service.submit({"id": "client1", "role": "FREELANCER"}, {
                "jobId": "job1", "coverLetter": "I can do this",
                "bidAmount": 100, "deliveryDays": 2,
            })

    def test_freelancer_cannot_bid_twice_for_same_job(self):
        job = {"id": "job1", "clientId": "client1", "status": "OPEN"}
        existing = {"id": "proposal1", "jobId": "job1", "freelancerId": "talent1"}
        service = ProposalService(
            MemoryRepository([job]), MemoryRepository([existing]),
            MemoryRepository(), MemoryRepository(), MemoryRepository(),
        )
        with self.assertRaises(BusinessRuleError):
            service.submit({"id": "talent1", "role": "FREELANCER"}, {
                "jobId": "job1", "coverLetter": "I can do this",
                "bidAmount": 100, "deliveryDays": 2,
            })

    def test_freelancer_cannot_bid_on_closed_job(self):
        job = {"id": "job1", "clientId": "client1", "status": "CLOSED"}
        service = ProposalService(
            MemoryRepository([job]), MemoryRepository(),
            MemoryRepository(), MemoryRepository(), MemoryRepository(),
        )
        with self.assertRaises(BusinessRuleError):
            service.submit({"id": "talent1", "role": "FREELANCER"}, {
                "jobId": "job1", "coverLetter": "I can do this",
                "bidAmount": 100, "deliveryDays": 2,
            })

    def test_proposal_requires_answers_to_all_job_screening_questions(self):
        job = {
            "id": "job-1", "clientId": "client-1", "title": "Campus site", "status": "OPEN",
            "screeningQuestions": ["What relevant experience do you have?"],
        }
        service = ProposalService(
            MemoryRepository([job]), MemoryRepository(),
            MemoryRepository(), MemoryRepository(), AuditService(MemoryRepository()),
        )

        with self.assertRaises(ValidationError):
            service.submit({"id": "student-1", "role": "FREELANCER"}, {
                "jobId": "job-1", "coverLetter": "I can do this",
                "bidAmount": 100, "deliveryDays": 2,
            })

        proposal = service.submit({"id": "student-2", "role": "FREELANCER"}, {
            "jobId": "job-1", "coverLetter": "I can do this",
            "bidAmount": 100, "deliveryDays": 2,
            "screeningAnswers": [{
                "question": "What relevant experience do you have?",
                "answer": "I have completed two campus projects.",
            }],
        })
        self.assertEqual(proposal["screeningAnswers"][0]["answer"],
                         "I have completed two campus projects.")

    def test_client_can_shortlist_and_invite_an_applicant_to_interview(self):
        job = {"id": "job-1", "clientId": "client-1", "title": "Design", "status": "OPEN"}
        proposal = {
            "id": "proposal-1", "jobId": "job-1", "freelancerId": "student-1",
            "status": "PENDING",
        }
        proposals = MemoryRepository([proposal])
        service = ProposalService(
            MemoryRepository([job]), proposals, MemoryRepository(),
            MemoryRepository(), AuditService(MemoryRepository()),
        )
        actor = {"id": "client-1", "role": "CLIENT"}

        self.assertEqual(service.review(actor, "proposal-1", "shortlist")["status"],
                         "SHORTLISTED")
        self.assertEqual(service.review(actor, "proposal-1", "interview")["status"],
                         "INTERVIEW")

    def test_freelancer_can_resubmit_withdrawn_proposal(self):
        job = {"id": "job1", "clientId": "client1", "status": "OPEN", "title": "Campus task"}
        proposal = {
            "id": "proposal1",
            "jobId": "job1",
            "freelancerId": "talent1",
            "status": "WITHDRAWN",
        }
        proposals = MemoryRepository([proposal])
        service = ProposalService(
            MemoryRepository([job]), proposals,
            MemoryRepository(), MemoryRepository(), AuditService(MemoryRepository()),
        )

        updated = service.resubmit({"id": "talent1", "role": "FREELANCER"}, "proposal1", {
            "coverLetter": "Updated proposal",
            "bidAmount": 150,
            "deliveryDays": 3,
        })

        self.assertEqual(updated["status"], "PENDING")
        self.assertEqual(updated["bidAmount"], 150)
        self.assertEqual(proposals.first({"jobId": "job1", "freelancerId": "talent1"})["status"],
                         "PENDING")

    def test_freelancer_cannot_resubmit_pending_proposal(self):
        job = {"id": "job1", "clientId": "client1", "status": "OPEN"}
        proposal = {
            "id": "proposal1",
            "jobId": "job1",
            "freelancerId": "talent1",
            "status": "PENDING",
        }
        service = ProposalService(
            MemoryRepository([job]), MemoryRepository([proposal]),
            MemoryRepository(), MemoryRepository(), AuditService(MemoryRepository()),
        )

        with self.assertRaises(BusinessRuleError):
            service.resubmit({"id": "talent1", "role": "FREELANCER"}, "proposal1", {
                "coverLetter": "Updated proposal",
                "bidAmount": 150,
                "deliveryDays": 3,
            })


class PaymentAndReviewTests(SimpleTestCase):
    def test_declining_an_offer_keeps_job_open_and_creates_no_contract(self):
        job = {
            "id": "job-1", "clientId": "client-1", "title": "Campus site",
            "description": "Build a small campus website.", "status": "OPEN",
            "deadline": (date.today() + timedelta(days=14)).isoformat(),
            "paymentType": "FIXED", "budget": 1200,
        }
        proposal = {
            "id": "proposal-1", "jobId": "job-1", "freelancerId": "student-1",
            "status": "SHORTLISTED", "bidAmount": 1000,
        }
        jobs, proposals = MemoryRepository([job]), MemoryRepository([proposal])
        offers, contracts, payments = MemoryRepository(), MemoryRepository(), MemoryRepository()
        audit = AuditService(MemoryRepository())
        service = ContractService(
            jobs, proposals, offers, contracts, payments, MemoryRepository(),
            PaymentService(payments, audit), audit,
        )
        client = {"id": "client-1", "role": "CLIENT"}
        student = {"id": "student-1", "role": "FREELANCER"}
        offer = service.send_offer(client, "proposal-1", {})

        declined = service.respond_to_offer(student, offer["id"], "DECLINE")

        self.assertEqual(declined["status"], "DECLINED")
        self.assertEqual(proposals.get("proposal-1")["status"], "SHORTLISTED")
        self.assertEqual(jobs.get("job-1")["status"], "OPEN")
        self.assertEqual(contracts.items, [])
        self.assertEqual(payments.items, [])

    def test_contract_is_created_only_after_offer_acceptance(self):
        job = {
            "id": "job-1", "clientId": "client-1", "title": "Campus site",
            "description": "Build a small campus website.", "status": "OPEN",
            "deadline": (date.today() + timedelta(days=14)).isoformat(),
            "paymentType": "FIXED", "budget": 1200,
            "responsibilities": "Build and test the site",
            "deliverables": "A working website",
        }
        proposal = {
            "id": "proposal-1", "jobId": "job-1", "freelancerId": "student-1",
            "status": "SHORTLISTED", "bidAmount": 1000, "deliveryDays": 10,
        }
        jobs, proposals = MemoryRepository([job]), MemoryRepository([proposal])
        offers, contracts, payments = MemoryRepository(), MemoryRepository(), MemoryRepository()
        jobs.collection = contracts.collection = object()
        audit = AuditService(MemoryRepository())
        service = ContractService(
            jobs, proposals, offers, contracts, payments, MemoryRepository(),
            PaymentService(payments, audit), audit,
        )
        client = {"id": "client-1", "role": "CLIENT"}
        student = {"id": "student-1", "role": "FREELANCER"}

        offer = service.send_offer(client, "proposal-1", {
            "agreedAmount": 1100, "paymentType": "FIXED",
            "milestones": ["Design", "Delivery"],
        })

        self.assertEqual(offer["status"], "PENDING")
        self.assertEqual(contracts.items, [])
        self.assertEqual(payments.items, [])

        with patch("marketplace.services.run_transaction",
                   side_effect=lambda _collection, operation: operation(None)):
            contract = service.respond_to_offer(student, offer["id"], "ACCEPT")

        self.assertEqual(contract["status"], "PENDING")
        self.assertEqual(contract["agreedAmount"], 1100)
        self.assertEqual(contract["milestones"], ["Design", "Delivery"])
        self.assertEqual(jobs.get("job-1")["status"], "CLOSED")
        self.assertEqual(payments.items, [])

        with patch("marketplace.services.run_transaction",
                   side_effect=lambda _collection, operation: operation(None)):
            active_contract = service.activate(client, contract["id"])

        self.assertEqual(active_contract["status"], "ACTIVE")
        self.assertEqual(len(payments.items), 1)
        self.assertEqual(payments.items[0]["amount"], 1100)

    def test_held_payment_can_be_released(self):
        payment = {"id": "payment1", "contractId": "contract1", "status": "HELD"}
        payments = MemoryRepository([payment])
        service = PaymentService(payments, AuditService(MemoryRepository()))
        self.assertEqual(service.transition(payment, "RELEASED", "client1", "freelancer1")["status"],
                         "RELEASED")

    def test_released_payment_cannot_be_refunded(self):
        payment = {"id": "payment1", "contractId": "contract1", "status": "RELEASED"}
        service = PaymentService(MemoryRepository([payment]), AuditService(MemoryRepository()))
        with self.assertRaises(BusinessRuleError):
            service.transition(payment, "REFUNDED", "client1", "freelancer1")

    def test_review_rating_must_be_between_one_and_five(self):
        contract = {
            "id": "contract1", "clientId": "client1", "freelancerId": "talent1",
            "status": "COMPLETED",
        }
        service = ReviewService(
            MemoryRepository([contract]), MemoryRepository(),
            MemoryRepository([{"id": "profile1", "userId": "talent1"}]),
            AuditService(MemoryRepository()),
        )
        with self.assertRaises(ValidationError):
            service.submit({"id": "client1"}, {"contractId": "contract1", "rating": 6})

    def test_review_requires_completed_contract(self):
        contract = {
            "id": "contract1", "clientId": "client1", "freelancerId": "talent1",
            "status": "ACTIVE",
        }
        service = ReviewService(
            MemoryRepository([contract]), MemoryRepository(), MemoryRepository(),
            AuditService(MemoryRepository()),
        )
        with self.assertRaises(BusinessRuleError):
            service.submit({"id": "client1"}, {"contractId": "contract1", "rating": 5})


class RegistrationAndFileTests(SimpleTestCase):
    def setUp(self):
        self.auth = AuthService(
            MemoryRepository(), MemoryRepository(), MemoryRepository(), MemoryRepository()
        )
        self.registration = {
            "fullName": "Campus Student", "email": "student@student.bahria.edu.pk",
            "password": "CampusDemo123!", "confirmPassword": "CampusDemo123!",
            "department": "Computing", "semester": "7", "role": "FREELANCER",
        }

    def test_public_registration_rejects_admin_role(self):
        data = {**self.registration, "role": "ADMIN"}
        with self.assertRaises(ValidationError):
            self.auth.register(data)

    def test_registration_requires_matching_password_confirmation(self):
        data = {**self.registration, "confirmPassword": "incorrect"}
        with self.assertRaises(ValidationError):
            self.auth.register(data)

    def test_company_registration_creates_a_pending_company_profile(self):
        data = {
            "role": "COMPANY", "email": "contact@example.com",
            "password": "CompanyDemo123!", "confirmPassword": "CompanyDemo123!",
            "fullName": "Campus Contact", "companyName": "Campus Studio",
            "companyType": "Design Agency", "contactPhone": "+92 300 1234567",
            "website": "https://example.com", "address": "Islamabad",
            "companyDescription": "A student-focused design studio.",
        }
        with patch.object(self.auth.users, "collection", object(), create=True), \
                patch("marketplace.services.run_transaction",
                      side_effect=lambda _collection, operation: operation(None)):
            result = self.auth.register(data)

        self.assertEqual(result["user"]["role"], "COMPANY")
        self.assertEqual(result["user"]["companyApprovalStatus"], "PENDING")
        self.assertEqual(result["profile"]["companyName"], "Campus Studio")

    def test_admin_can_approve_company(self):
        user = {"id": "company-1", "role": "COMPANY", "companyApprovalStatus": "PENDING"}
        audit = AuditService(MemoryRepository())
        service = AdminService(
            MemoryRepository([user]), MemoryRepository(), MemoryRepository(),
            MemoryRepository(), MemoryRepository(), MemoryRepository(), audit,
        )

        result = service.review_company({"id": "admin-1", "role": "ADMIN"},
                                        "company-1", "APPROVED")

        self.assertEqual(result["companyApprovalStatus"], "APPROVED")
        self.assertEqual(len(audit.repository.items), 1)

    def test_admin_companies_api_route_returns_registered_companies(self):
        company = {"user": {"id": "company-1"}, "profile": {"companyName": "Campus Studio"}}
        admin = SimpleNamespace(list_companies=lambda _actor: [company])
        request = SimpleNamespace(
            method="GET", data={}, user={"id": "admin-1", "role": "ADMIN"},
        )

        with patch("marketplace.views.container", return_value=SimpleNamespace(admin=admin)):
            response = dispatch(request, ["admin", "companies"])

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [company])

    def test_profile_listing_omits_large_attachments(self):
        users = MemoryRepository([{"id": "freelancer-1", "role": "FREELANCER"}])
        profiles = MemoryRepository([{
            "id": "profile-1", "userId": "freelancer-1",
            "resume": {"dataUrl": "large resume"},
            "portfolio": [{"fileDataUrl": "large project"}],
        }])
        request = SimpleNamespace(
            method="GET", data={}, user={"id": "client-1", "role": "CLIENT"},
        )

        with patch("marketplace.views.container", return_value=SimpleNamespace(
            users=users, profiles=profiles,
        )):
            response = dispatch(request, ["profiles"])

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("resume", response.data[0]["profile"])
        self.assertNotIn("portfolio", response.data[0]["profile"])

    def test_public_profile_includes_resume_and_portfolio_attachments(self):
        resume = {"name": "resume.pdf", "dataUrl": "data:application/pdf;base64,JVBER"}
        portfolio = [{
            "id": "project-1", "title": "Campus project",
            "fileName": "project.pdf", "fileDataUrl": "data:application/pdf;base64,JVBER",
        }]
        users = MemoryRepository([{
            "id": "freelancer-1", "role": "FREELANCER", "passwordHash": "private",
        }])
        profiles = MemoryRepository([{
            "id": "profile-1", "userId": "freelancer-1",
            "resume": resume, "portfolio": portfolio,
        }])
        service = ProfileService(users, profiles, MemoryRepository(), MemoryRepository())

        result = service.public_profile("freelancer-1")

        self.assertEqual(result["profile"]["resume"], resume)
        self.assertEqual(result["profile"]["portfolio"], portfolio)

    def test_profile_photo_shape_is_limited_to_circle_or_square(self):
        profile = {"id": "profile-1", "userId": "student-1"}
        service = ProfileService(
            MemoryRepository(), MemoryRepository([profile]),
            MemoryRepository(), MemoryRepository(),
        )

        updated = service.update(
            {"id": "student-1"}, {"profilePictureShape": "SQUARE"}
        )

        self.assertEqual(updated["profilePictureShape"], "SQUARE")
        with self.assertRaises(ValidationError):
            service.update({"id": "student-1"}, {"profilePictureShape": "TRIANGLE"})

    def test_file_type_must_match_data_url(self):
        encoded = base64.b64encode(b"not a pdf").decode()
        with self.assertRaises(ValidationError):
            validate_attachment({
                "name": "document.pdf", "mimeType": "application/pdf",
                "dataUrl": f"data:image/png;base64,{encoded}",
            })
