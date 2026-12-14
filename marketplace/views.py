from django.http import JsonResponse
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from pymongo.errors import PyMongoError

from .container import container
from .db import database
from .errors import (
    AppError, AuthenticationError, AuthorizationError, BusinessRuleError, NotFoundError,
)
from .services import public_user


def current_actor(request):
    actor = getattr(request, "user", None)
    if not isinstance(actor, dict):
        raise AuthenticationError("Sign in to continue.")
    return actor


def response_data(value, status=200):
    return Response(value, status=status)


@api_view(["GET", "POST", "PUT", "DELETE"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    try:
        database().client.admin.command("ping")
        return JsonResponse({"ok": True, "database": "connected"})
    except Exception:
        return JsonResponse(
            {"ok": False, "database": "unavailable"},
            status=503,
        )


@api_view(["GET", "POST", "PUT", "DELETE"])
@permission_classes([AllowAny])
def api(request, route=""):
    try:
        return dispatch(request, route.strip("/").split("/"))
    except AppError as exc:
        return Response(exc.as_dict(), status=exc.status_code)
    except Exception as exc:
        if isinstance(exc, PyMongoError):
            return Response(
                {"message": "The database is temporarily unavailable.", "code": "data_access_error"},
                status=503,
            )
        raise


def dispatch(request, parts):
    c = container()
    method = request.method
    data = request.data if method in ("POST", "PUT", "PATCH") else {}
    route = "/".join(parts)
    actor = lambda: current_actor(request)

    if route == "auth/register" and method == "POST":
        return response_data(c.auth.register(data), 201)
    if route == "auth/login" and method == "POST":
        return response_data(c.auth.login(data.get("email", ""), data.get("password", "")))
    if route == "auth/logout" and method == "POST":
        token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        c.auth.logout(token)
        return response_data({"ok": True})
    if route == "auth/session" and method == "GET":
        user = actor()
        return response_data({"user": user, "profile": c.profile.get(user["id"])})
    if route == "public/settings" and method == "GET":
        return response_data(c.settings.first({"id": "app"}) or {
            "allowedEmailDomain": "@student.bahria.edu.pk",
            "matchingStrategy": "WEIGHTED",
            "weightedConfig": {"skill": 0.7, "rate": 0.2, "rating": 0.1},
        })
    if route == "health":
        return response_data({"ok": True})
    if route == "skills" and method == "GET":
        return response_data(c.skills.find(sort=[("name", 1)]))
    if route == "profiles" and method == "GET":
        actor()
        users = {u["id"]: public_user(u) for u in c.users.find()}
        return response_data([{
            "profile": {key: value for key, value in profile.items()
                        if key not in ("resume", "portfolio")},
            "user": users.get(profile["userId"]),
        }
                              for profile in c.profiles.find()])
    if route == "profiles/me" and method == "GET":
        user = actor()
        return response_data(c.profile.get(user["id"]))
    if route == "profiles/me" and method == "PUT":
        return response_data(c.profile.update(actor(), data))
    if route == "profiles/me/skills" and method == "PUT":
        return response_data(c.profile.update_skills(actor(), data.get("skillIds", [])))
    if route == "profiles/me/portfolio" and method == "POST":
        return response_data(c.profile.upsert_portfolio(actor(), data))
    if len(parts) == 4 and parts[:3] == ["profiles", "me", "portfolio"] and method == "DELETE":
        return response_data(c.profile.delete_portfolio(actor(), parts[3]))
    if route.startswith("profiles/") and method == "GET":
        actor()
        user_id = route.split("/", 1)[1]
        return response_data(c.profile.public_profile(user_id))

    if route == "jobs" and method == "GET":
        return response_data(c.job.list(actor()))
    if route == "jobs" and method == "POST":
        return response_data(c.job.create(actor(), data), 201)
    if route == "jobs/mine" and method == "GET":
        return response_data(c.job.mine(actor()))
    if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "status" and method == "PUT":
        return response_data(c.job.set_status(actor(), parts[1], data.get("status", "")))
    if len(parts) == 2 and parts[0] == "jobs" and method == "GET":
        job = c.job.get(parts[1])
        profile = c.profile.profiles.first({"userId": job["clientId"]})
        return response_data({
            "job": job, "clientProfile": profile,
            "proposalCount": c.proposals.count({"jobId": job["id"]}),
        })
    if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "close" and method == "POST":
        return response_data(c.job.close(actor(), parts[1]))
    if len(parts) == 2 and parts[0] == "jobs" and method == "PUT":
        return response_data(c.job.update(actor(), parts[1], data))
    if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "proposals" and method == "GET":
        return response_data(c.proposal.list_for_job(actor(), parts[1]))

    if route == "matching/strategy" and method == "GET":
        user = actor()
        return response_data({"type": (c.settings.first({"id": "app"}) or {}).get(
            "matchingStrategy", "WEIGHTED"
        )})
    if route == "matching/strategy" and method == "PUT":
        return response_data(c.matching.set_strategy(actor(), data.get("type")))
    if route == "matching/recommended" and method == "GET":
        user = actor()
        if user["role"] != "FREELANCER":
            raise AuthorizationError("Recommendations are only available to freelancers.")
        return response_data(c.matching.rank(c.profile.get(user["id"]), c.job.list(user)))
    if len(parts) == 3 and parts[:2] == ["matching", "score"] and method == "GET":
        user = actor()
        if user["role"] != "FREELANCER":
            raise AuthorizationError("Job match scores are only available to freelancers.")
        job = c.job.get(parts[2])
        return response_data({"score": c.matching.strategy().calculate_score(
            c.profile.get(user["id"]), job
        )})
    if route == "matching/freelancers" and method == "GET":
        user = actor()
        if user["role"] not in ("CLIENT", "COMPANY"):
            raise AuthorizationError("Freelancer matches are available to client profiles.")
        profile = c.profile.get(user["id"])
        freelancers = []
        for user_row in c.users.find({"role": "FREELANCER"}):
            freelancer_profile = c.profiles.first({"userId": user_row["id"]})
            if freelancer_profile:
                freelancers.append({**freelancer_profile, "user": public_user(user_row)})
        return response_data(c.matching.freelancers_for_profile(profile, freelancers))

    if route == "proposals" and method == "POST":
        return response_data(c.proposal.submit(actor(), data), 201)
    if route == "proposals/mine" and method == "GET":
        return response_data(c.proposal.mine(actor()))
    if route == "offers/mine" and method == "GET":
        return response_data(c.contract.list_offers(actor()))
    if len(parts) == 3 and parts[0] == "offers" and parts[2] == "respond" and method == "POST":
        return response_data(
            c.contract.respond_to_offer(actor(), parts[1], data.get("decision", ""))
        )
    if len(parts) == 3 and parts[0] == "proposals" and method == "POST":
        action, proposal_id = parts[2], parts[1]
        if action == "withdraw":
            return response_data(c.proposal.withdraw(actor(), proposal_id))
        if action == "resubmit":
            return response_data(c.proposal.resubmit(actor(), proposal_id, data))
        if action == "reject":
            return response_data(c.proposal.reject(actor(), proposal_id))
        if action in ("shortlist", "interview"):
            return response_data(c.proposal.review(actor(), proposal_id, action))
        if action == "offer":
            return response_data(c.contract.send_offer(actor(), proposal_id, data), 201)
        if action == "accept":
            raise BusinessRuleError(
                "A client must send an offer, and the student must accept it, before a contract is created."
            )

    if route == "contracts" and method == "GET":
        return response_data(c.contract.list_mine(actor()))
    if len(parts) == 2 and parts[0] == "contracts" and method == "GET":
        return response_data(c.contract.details(actor(), parts[1]))
    if len(parts) == 3 and parts[0] == "contracts" and parts[2] == "reviews" and method == "GET":
        c.contract.details(actor(), parts[1])
        return response_data(c.reviews.find({"contractId": parts[1]}))
    if len(parts) == 3 and parts[0] == "contracts" and method == "POST":
        contract_id, action = parts[1], parts[2]
        if action == "activate":
            return response_data(c.contract.activate(actor(), contract_id))
        if action == "submit":
            return response_data(c.contract.submit_work(actor(), contract_id, data))
        if action == "approve":
            return response_data(c.contract.approve(actor(), contract_id))
        if action == "revision":
            return response_data(c.contract.revision(actor(), contract_id, data.get("reason", "")))
        if action == "cancel":
            return response_data(c.contract.cancel(actor(), contract_id))

    if route == "messages/unread-count" and method == "GET":
        return response_data({"count": c.message.unread_count(actor())})
    if route == "messages" and method == "POST":
        return response_data(c.message.send(actor(), data), 201)
    if route == "messages/thread" and method == "GET":
        return response_data(c.message.thread(actor(), request.query_params.get("jobId", ""),
                                               request.query_params.get("peerId", "")))
    if route == "messages/conversations" and method == "GET":
        user = actor()
        all_messages = c.messages.find({"$or": [{"senderId": user["id"]}, {"receiverId": user["id"]}]},
                                       sort=[("createdAt", -1)])
        seen, result = set(), []
        for message in all_messages:
            peer = message["receiverId"] if message["senderId"] == user["id"] else message["senderId"]
            key = (message["jobId"], peer)
            if key not in seen:
                seen.add(key)
                result.append({"jobId": key[0], "peerId": key[1],
                               "job": c.jobs.get(key[0]), "lastMessage": message})
        return response_data(result)
    if route == "reviews" and method == "POST":
        return response_data(c.review.submit(actor(), data), 201)

    if route == "admin/users" and method == "GET":
        return response_data(c.admin.list_users(actor()))
    if route == "admin/companies" and method == "GET":
        return response_data(c.admin.list_companies(actor()))
    if len(parts) == 4 and parts[:2] == ["admin", "companies"] and method == "POST":
        if parts[3] not in ("approve", "reject"):
            raise NotFoundError("API endpoint not found.")
        decision = "APPROVED" if parts[3] == "approve" else "REJECTED"
        return response_data(c.admin.review_company(actor(), parts[2], decision))
    if len(parts) == 4 and parts[:2] == ["admin", "users"] and parts[3] == "toggle" and method == "POST":
        return response_data(c.admin.toggle_user(actor(), parts[2]))
    if route == "admin/stats" and method == "GET":
        return response_data(c.admin.stats(actor()))
    if route == "admin/settings/domain" and method == "PUT":
        return response_data(c.admin.set_domain(actor(), data.get("domain", "")))
    if route == "admin/audit-logs" and method == "GET":
        return response_data(c.admin.audit_logs(actor()))
    if route == "notifications" and method == "GET":
        return response_data(c.audit.for_user(actor()["id"]))
    if route == "notifications/read" and method == "POST":
        return response_data({"updated": c.audit.mark_read(actor()["id"])})
    if route.startswith("admin/skills") and method == "GET":
        c.admin.require_admin(actor())
        return response_data(c.skills.find())
    if route == "admin/skills" and method == "POST":
        return response_data(
            c.admin.create_skill(actor(), data.get("name", ""), data.get("category", "")), 201
        )
    if len(parts) == 3 and parts[:2] == ["admin", "skills"]:
        c.admin.require_admin(actor())
        if method == "DELETE":
            return response_data(c.admin.delete_skill(actor(), parts[2]))
        if method == "PUT":
            return response_data(c.admin.update_skill(
                actor(), parts[2], data.get("name", ""), data.get("category", "")
            ))
    if len(parts) == 3 and parts[:2] == ["admin", "jobs"] and method == "DELETE":
        return response_data(c.admin.remove_job(actor(), parts[2]))
    raise NotFoundError("API endpoint not found.")
