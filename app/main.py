import base64
import json
import mimetypes
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import flet as ft
from dotenv import load_dotenv

from app.profile_photo import crop_profile_photo, load_profile_photo

load_dotenv()
API_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000/api").rstrip("/")
BLUE = "#F8F9FA"
BLUE_LIGHT = "#F8F9FA"
BLUE_TINT = "#1B263B"
BUTTON_TEXT = "#1B263B"
ORANGE = "#F59E0B"
ORANGE_TINT = "#332515"
ERROR_TEXT = "#FCA5A5"
ERROR_BACKGROUND = "#351C24"
WARNING_TEXT = "#F6C177"
SUCCESS_TEXT = "#55D6A4"
SUCCESS_BACKGROUND = "#0E2A24"
INK = "#F8F9FA"
MUTED = "#CED4DA"
SURFACE = "#212529"
SURFACE_RAISED = "#495057"
BACKGROUND = "#343A40"
BORDER = "#495057"
JOB_CATEGORIES = (
    "Programming Help",
    "Poster Design",
    "Video Editing",
    "Tutoring",
    "Event Assistance",
)


class ApiClient:
    def __init__(self):
        self.token = None

    def call(self, method, path, payload=None, query=None):
        url = f"{API_URL}/{path.lstrip('/')}"
        if query:
            url += "?" + urlencode(query)
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = Request(url, data=body, headers=headers, method=method)
        try:
            with urlopen(request, timeout=8) as response:
                content = response.read()
                return json.loads(content) if content else {}
        except HTTPError as exc:
            try:
                error = json.loads(exc.read().decode())
            except (ValueError, UnicodeDecodeError):
                error = {}
            raise RuntimeError(error.get("message") or error.get("detail") or
                               f"Request failed ({exc.code}).") from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError("Cannot reach the API. Start Django and MongoDB, then retry.") from exc


def money(amount):
    return f"PKR {float(amount or 0):,.0f}"


def main(page: ft.Page):
    api = ApiClient()
    photo_picker = ft.FilePicker()
    attachment_picker = ft.FilePicker()
    resume_picker = ft.FilePicker()
    page.services.append(photo_picker)
    page.services.append(attachment_picker)
    page.services.append(resume_picker)
    state = {
        "user": None, "profile": None, "section": "Dashboard", "search": "",
        "notifications": [], "notification_error": None, "theme": "DARK",
    }
    page.title = "Job Connects | Campus Marketplace"
    page.padding = 0
    page.window_min_width = 375

    def apply_theme(mode):
        global BLUE, BLUE_LIGHT, BLUE_TINT, BUTTON_TEXT, ORANGE, ORANGE_TINT
        global ERROR_TEXT, ERROR_BACKGROUND, WARNING_TEXT
        global SUCCESS_TEXT, SUCCESS_BACKGROUND
        global INK, MUTED, SURFACE, SURFACE_RAISED, BACKGROUND, BORDER
        state["theme"] = mode
        if mode == "LIGHT":
            BLUE, BUTTON_TEXT = "#1B263B", "#F8F9FA"
            BLUE_LIGHT, BLUE_TINT = "#1B263B", "#DEE2E6"
            ORANGE, ORANGE_TINT = "#9A5A00", "#FFF1D6"
            ERROR_TEXT, ERROR_BACKGROUND = "#B42318", "#FCE8E6"
            WARNING_TEXT = "#8A4B08"
            SUCCESS_TEXT, SUCCESS_BACKGROUND = "#136C46", "#DDF3E8"
            INK, MUTED = "#212529", "#495057"
            SURFACE, SURFACE_RAISED = "#F8F9FA", "#E9ECEF"
            BACKGROUND, BORDER = "#F8F9FA", "#DEE2E6"
            page.theme_mode = ft.ThemeMode.LIGHT
        else:
            BLUE, BUTTON_TEXT = "#F8F9FA", "#1B263B"
            BLUE_LIGHT, BLUE_TINT = "#F8F9FA", "#1B263B"
            ORANGE, ORANGE_TINT = "#F59E0B", "#332515"
            ERROR_TEXT, ERROR_BACKGROUND = "#FCA5A5", "#351C24"
            WARNING_TEXT = "#F6C177"
            SUCCESS_TEXT, SUCCESS_BACKGROUND = "#55D6A4", "#0E2A24"
            INK, MUTED = "#F8F9FA", "#CED4DA"
            SURFACE, SURFACE_RAISED = "#212529", "#495057"
            BACKGROUND, BORDER = "#343A40", "#495057"
            page.theme_mode = ft.ThemeMode.DARK
        page.bgcolor = BACKGROUND
        input_theme = ft.InputDecorationTheme(
            filled=True,
            fill_color=SURFACE_RAISED,
            label_style=ft.TextStyle(color=MUTED),
            floating_label_style=ft.TextStyle(color=BLUE),
            hint_style=ft.TextStyle(color=MUTED),
            prefix_icon_color=MUTED,
            suffix_icon_color=MUTED,
        )
        page.theme = ft.Theme(
            color_scheme_seed=BLUE, use_material3=True,
            input_decoration_theme=input_theme,
        )
        page.dark_theme = page.theme

    def toggle_theme(_=None):
        next_mode = "LIGHT" if state["theme"] == "DARK" else "DARK"
        apply_theme(next_mode)
        page.session.store.set("job_connects_theme", next_mode)
        render()

    apply_theme("DARK")

    def show_error(error):
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Something went wrong", weight=ft.FontWeight.BOLD),
            content=ft.Text(str(error)),
            actions=[ft.TextButton("Close", on_click=lambda _: page.pop_dialog())],
            shape=ft.RoundedRectangleBorder(radius=16),
        )
        page.show_dialog(dialog)

    def notify(message):
        page.show_dialog(ft.SnackBar(ft.Text(message)))

    def navigate(section):
        state["section"] = section
        render()

    def submit_search(value):
        state["search"] = str(value or "").strip()
        state["section"] = "Search"
        render()

    def card(content, padding=20, expand=False):
        return ft.Container(
            content=content, padding=padding, bgcolor=SURFACE,
            border=ft.Border.all(1, BORDER), border_radius=18,
            shadow=ft.BoxShadow(blur_radius=24, color="#00000040", offset=ft.Offset(0, 8)),
            expand=expand,
        )

    def dialog_width(maximum, minimum=280):
        width = getattr(page, "width", None)
        if isinstance(width, (int, float)):
            return max(minimum, min(maximum, width - 40))
        return maximum

    def heading(title, subtitle="", action=None):
        return ft.Row(
            controls=[
                ft.Column(
                    [ft.Text(title, size=26, weight=ft.FontWeight.BOLD, color=INK,
                             font_family="Georgia"),
                     ft.Text(subtitle, size=13, color=MUTED) if subtitle else ft.Container()],
                    spacing=4, expand=True,
                ),
                action if action else ft.Container(),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def hero(title, subtitle, action=None):
        hero_background = ["#212529", "#343A40"] if state["theme"] == "DARK" else [
            "#E9ECEF", "#DEE2E6",
        ]
        return ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Container(width=24, height=2, bgcolor=ORANGE, border_radius=2),
                    ft.Text("CAMPUS MARKETPLACE", size=10, weight=ft.FontWeight.W_600,
                            color=BLUE_LIGHT),
                ], spacing=8),
                ft.Text(title, size=23, weight=ft.FontWeight.BOLD, color=INK,
                        font_family="Georgia"),
                ft.Text(subtitle, size=12, color=MUTED),
                action if action else ft.Container(),
            ], spacing=8),
            gradient=ft.LinearGradient(
                begin=ft.Alignment.TOP_LEFT,
                end=ft.Alignment.BOTTOM_RIGHT,
                colors=hero_background,
            ),
            border_radius=20,
            border=ft.Border.all(1, BORDER),
            padding=22,
        )

    def pill(text, color=None, background=None):
        color = color if color is not None else BLUE_LIGHT
        background = background if background is not None else BLUE_TINT
        return ft.Container(
            ft.Text(text, size=11, weight=ft.FontWeight.W_600, color=color),
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            bgcolor=background, border_radius=20,
        )

    def stat_card(label, value, note, icon):
        return card(ft.Column([
            ft.Row([ft.Text(label, size=12, color=MUTED, expand=True),
                    ft.Container(
                        ft.Icon(icon, color=BLUE, size=18),
                        width=36, height=36, alignment=ft.Alignment.CENTER,
                        bgcolor=BLUE_TINT, border_radius=12,
                    )]),
            ft.Text(str(value), size=25, weight=ft.FontWeight.BOLD, color=INK),
            ft.Text(note, size=11, color=MUTED),
        ], spacing=9), padding=18, expand=True)

    def themed_field(**properties):
        options = {
            "border_radius": 12,
            "border_color": BORDER,
            "focused_border_color": BLUE,
            "cursor_color": BLUE,
            "color": INK,
            "filled": True,
            "fill_color": SURFACE_RAISED,
            "label_style": ft.TextStyle(color=MUTED),
            "hint_style": ft.TextStyle(color=MUTED),
        }
        options.update(properties)
        return ft.TextField(**options)

    def open_form(title, fields, submit_label, submit):
        controls = {}
        for field in fields:
            key, label, default = field[:3]
            if len(field) == 4:
                controls[key] = ft.Dropdown(
                    label=label,
                    value=default,
                    options=[ft.dropdown.Option(option) for option in field[3]],
                    border_radius=10,
                    filled=True,
                    bgcolor=SURFACE_RAISED,
                    fill_color=SURFACE_RAISED,
                    border_color=BORDER,
                    focused_border_color=BLUE,
                    color=INK,
                    label_style=ft.TextStyle(color=MUTED),
                )
            else:
                controls[key] = themed_field(
                    label=label, value=default, border_radius=10,
                    text_size=13, filled=True, bgcolor=SURFACE_RAISED,
                )
        def save(_):
            try:
                submit({name: control.value for name, control in controls.items()})
                page.pop_dialog()
                render()
                notify("Your changes have been saved.")
            except Exception as exc:
                show_error(exc)
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(title, weight=ft.FontWeight.BOLD),
            content=ft.Container(
                ft.Column(list(controls.values()), tight=True, spacing=12),
                width=dialog_width(440), padding=ft.Padding.only(top=12),
            ),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
                ft.FilledButton(submit_label, on_click=save, style=ft.ButtonStyle(
                    bgcolor=BLUE, color=BUTTON_TEXT,
                )),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
            shape=ft.RoundedRectangleBorder(radius=18),
        )
        page.show_dialog(dialog)

    def open_job_form(job=None):
        try:
            if job:
                job = fetch(f"jobs/{job['id']}")["job"]
            skills = fetch("skills")
        except Exception as exc:
            show_error(exc)
            return
        title = themed_field(label="Job title", value=(job or {}).get("title", ""))
        category = ft.Dropdown(
            label="Category", value=(job or {}).get("category", JOB_CATEGORIES[0]),
            options=[ft.dropdown.Option(item) for item in JOB_CATEGORIES],
            filled=True, bgcolor=SURFACE_RAISED, fill_color=SURFACE_RAISED,
            border_color=BORDER, focused_border_color=BLUE, color=INK,
        )
        description = themed_field(
            label="Description", value=(job or {}).get("description", ""),
            multiline=True, min_lines=3, max_lines=6,
        )
        selected_skills = set((job or {}).get("requiredSkillIds", []))
        required_skills = {
            skill["id"]: ft.Checkbox(label=skill["name"],
                                     value=skill["id"] in selected_skills)
            for skill in skills
        }
        experience = ft.Dropdown(
            label="Experience level", value=(job or {}).get("experienceLevel", "ENTRY"),
            options=[
                ft.dropdown.Option("ENTRY", "Entry level"),
                ft.dropdown.Option("INTERMEDIATE", "Intermediate"),
                ft.dropdown.Option("EXPERT", "Expert"),
            ],
            filled=True, bgcolor=SURFACE_RAISED, fill_color=SURFACE_RAISED,
            border_color=BORDER, focused_border_color=BLUE, color=INK,
        )
        qualifications = themed_field(
            label="Qualifications", value=(job or {}).get("qualifications", ""),
            multiline=True, min_lines=2, max_lines=4,
        )
        responsibilities = themed_field(
            label="Responsibilities", value=(job or {}).get("responsibilities", ""),
            multiline=True, min_lines=2, max_lines=4,
        )
        deliverables = themed_field(
            label="Deliverables", value=(job or {}).get("deliverables", ""),
            multiline=True, min_lines=2, max_lines=4,
        )
        complexity = ft.Dropdown(
            label="Project complexity", value=(job or {}).get("complexity", "MEDIUM"),
            options=[
                ft.dropdown.Option("LOW", "Simple"),
                ft.dropdown.Option("MEDIUM", "Medium"),
                ft.dropdown.Option("HIGH", "Complex"),
            ],
            filled=True, bgcolor=SURFACE_RAISED, fill_color=SURFACE_RAISED,
            border_color=BORDER, focused_border_color=BLUE, color=INK,
        )
        payment_type = ft.Dropdown(
            label="Payment type", value=(job or {}).get("paymentType", "FIXED"),
            options=[
                ft.dropdown.Option("FIXED", "Fixed-price"),
                ft.dropdown.Option("HOURLY", "Hourly rate"),
                ft.dropdown.Option("MONTHLY", "Monthly rate"),
            ],
            filled=True, bgcolor=SURFACE_RAISED, fill_color=SURFACE_RAISED,
            border_color=BORDER, focused_border_color=BLUE, color=INK,
        )
        budget = themed_field(label="Budget or rate (PKR)",
                              value=str((job or {}).get("budget", "")),
                              keyboard_type=ft.KeyboardType.NUMBER)
        start_date = themed_field(label="Start date (YYYY-MM-DD)",
                                  value=(job or {}).get("startDate", ""))
        deadline = themed_field(label="Project deadline (YYYY-MM-DD)",
                                value=(job or {}).get("deadline", ""))
        duration = themed_field(label="Expected duration",
                                value=(job or {}).get("expectedDuration", ""))
        application_deadline = themed_field(
            label="Last day to apply (YYYY-MM-DD)",
            value=(job or {}).get("applicationDeadline", ""),
        )
        keywords = themed_field(
            label="Keywords (comma separated)",
            value=", ".join((job or {}).get("keywords", [])),
        )
        scope = themed_field(
            label="Scope summary", value=(job or {}).get("scope", ""),
            multiline=True, min_lines=2, max_lines=4,
        )
        questions = themed_field(
            label="Screening questions (one question per line)",
            value="\n".join((job or {}).get("screeningQuestions", [])),
            multiline=True, min_lines=2, max_lines=6,
        )
        attachment_state = list((job or {}).get("attachments", []))
        attachment_label = ft.Text(
            ", ".join(item.get("name", "Reference file") for item in attachment_state)
            if attachment_state else "No reference files selected.",
            color=MUTED, size=12,
        )

        async def choose_attachments(_):
            try:
                files = await attachment_picker.pick_files(
                    dialog_title="Attach job references",
                    file_type=ft.FilePickerFileType.CUSTOM,
                    allowed_extensions=["png", "jpg", "jpeg", "pdf", "docx", "zip"],
                    allow_multiple=True,
                    with_data=True,
                )
                if not files:
                    return
                total_size = sum(file.size for file in files)
                if total_size > 4.5 * 1024 * 1024:
                    raise RuntimeError("Keep all reference files under 4.5 MB total.")
                attachments = []
                for selected in files:
                    if not selected.bytes:
                        raise RuntimeError(f"{selected.name} could not be read.")
                    mime_type = mimetypes.guess_type(selected.name)[0]
                    if selected.name.lower().endswith(".docx"):
                        mime_type = (
                            "application/vnd.openxmlformats-officedocument."
                            "wordprocessingml.document"
                        )
                    if not mime_type:
                        raise RuntimeError(f"Unsupported file type: {selected.name}.")
                    attachments.append({
                        "name": selected.name,
                        "size": selected.size,
                        "mimeType": mime_type,
                        "dataUrl": "data:" + mime_type + ";base64," +
                                   base64.b64encode(selected.bytes).decode("ascii"),
                    })
                attachment_state[:] = attachments
                attachment_label.value = ", ".join(item["name"] for item in attachments)
                attachment_label.update()
            except Exception as exc:
                show_error(exc)

        def save_job(status):
            try:
                payload = {
                    "title": title.value,
                    "category": category.value,
                    "description": description.value,
                    "requiredSkillIds": [
                        skill_id for skill_id, control in required_skills.items()
                        if control.value
                    ],
                    "experienceLevel": experience.value,
                    "qualifications": qualifications.value,
                    "responsibilities": responsibilities.value,
                    "deliverables": deliverables.value,
                    "complexity": complexity.value,
                    "scope": scope.value,
                    "paymentType": payment_type.value,
                    "budget": budget.value,
                    "startDate": start_date.value,
                    "deadline": deadline.value,
                    "expectedDuration": duration.value,
                    "applicationDeadline": application_deadline.value,
                    "keywords": [item.strip() for item in keywords.value.split(",")
                                 if item.strip()],
                    "screeningQuestions": [item.strip() for item in questions.value.splitlines()
                                           if item.strip()],
                    "attachments": attachment_state,
                    "status": status,
                }
                if job:
                    fetch(f"jobs/{job['id']}", "PUT", payload)
                    if status and status != job.get("status"):
                        fetch(f"jobs/{job['id']}/status", "PUT", {"status": status})
                else:
                    fetch("jobs", "POST", payload)
                page.pop_dialog()
                render()
                notify(
                    "Job published." if status == "OPEN"
                    else "Job saved as a draft." if status == "DRAFT"
                    else "Job details saved."
                )
            except Exception as exc:
                show_error(exc)

        form_controls = [
            ft.Text("Basic details", weight=ft.FontWeight.BOLD, color=INK),
            title, category, description,
            ft.Text("Requirements", weight=ft.FontWeight.BOLD, color=INK),
            ft.Text("Required skills", size=12, color=MUTED),
            ft.Column(list(required_skills.values()), spacing=2)
            if required_skills else ft.Text("No skills are available yet.", color=MUTED),
            experience, qualifications,
            ft.Text("Scope", weight=ft.FontWeight.BOLD, color=INK),
            scope, responsibilities, deliverables, complexity,
            ft.Text("Payment", weight=ft.FontWeight.BOLD, color=INK),
            payment_type, budget,
            ft.Text("Timeline and hiring", weight=ft.FontWeight.BOLD, color=INK),
            start_date, deadline, duration, application_deadline,
            keywords,
            ft.Text("Attachments", weight=ft.FontWeight.BOLD, color=INK),
            ft.Row([
                ft.OutlinedButton("Add reference files", icon=ft.Icons.ATTACH_FILE,
                                  on_click=choose_attachments),
                attachment_label,
            ], spacing=10),
            ft.Text("Screening", weight=ft.FontWeight.BOLD, color=INK),
            questions,
        ]
        form_actions: list[ft.Control] = [
            ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
        ]
        if job and job.get("status") != "DRAFT":
            form_actions.append(ft.FilledButton(
                "Save changes", on_click=lambda _: save_job(None),
                style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
            ))
        else:
            form_actions.extend([
                ft.OutlinedButton("Save draft", on_click=lambda _: save_job("DRAFT")),
                ft.FilledButton(
                    "Publish job", on_click=lambda _: save_job("OPEN"),
                    style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                ),
            ])
        page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text("Edit job opportunity" if job else "Create a job opportunity",
                          weight=ft.FontWeight.BOLD),
            content=ft.Container(
                ft.Column(form_controls, spacing=11, scroll=ft.ScrollMode.AUTO),
                width=dialog_width(620),
                height=min(620, max(350, (getattr(page, "height", None) or 800) - 140)),
                padding=ft.Padding.only(top=10),
            ),
            actions=form_actions,
            actions_alignment=ft.MainAxisAlignment.END,
            shape=ft.RoundedRectangleBorder(radius=18),
        ))

    def show_login(error_message=None, register=False, company=False):
        email = themed_field(label="Company email" if company else "University email", value="",
                             prefix_icon=ft.Icons.MAIL_OUTLINE)
        password = themed_field(label="Password", password=True, can_reveal_password=True,
                                prefix_icon=ft.Icons.LOCK_OUTLINE)
        name = themed_field(label="Contact person" if company else "Full name")
        department = themed_field(label="Department")
        semester = themed_field(label="Semester")
        confirm = themed_field(label="Confirm password", password=True)
        company_name = themed_field(label="Company name")
        company_type = themed_field(label="Company type")
        contact_phone = themed_field(label="Contact phone")
        website = themed_field(label="Website (optional)")
        address = themed_field(label="Business address")
        company_description = themed_field(label="What does your company do?",
                                           multiline=True, min_lines=2, max_lines=4)
        role = ft.Dropdown(
            label="I want to", value="FREELANCER",
            options=[ft.dropdown.Option("CLIENT", "Hire campus talent"),
                     ft.dropdown.Option("FREELANCER", "Offer my skills")],
            border_radius=12, filled=True, bgcolor=SURFACE_RAISED,
            fill_color=SURFACE_RAISED, border_color=BORDER,
            focused_border_color=BLUE, color=INK,
            label_style=ft.TextStyle(color=MUTED),
        )
        banner = ft.Text(error_message or "", color=ERROR_TEXT, size=12)

        def login(_=None, demo_role=None):
            try:
                email_address = email.value
                secret = password.value
                if demo_role:
                    email_address = {
                        "CLIENT": "client@student.bahria.edu.pk",
                        "FREELANCER": "freelancer@student.bahria.edu.pk",
                        "ADMIN": "admin@student.bahria.edu.pk",
                        "COMPANY": "company@example.com",
                    }[demo_role]
                    secret = "CampusDemo123!"
                if register:
                    registration = {
                        "fullName": name.value, "email": email.value,
                        "password": password.value, "confirmPassword": confirm.value,
                        "role": "COMPANY" if company else role.value,
                    }
                    if company:
                        registration.update({
                            "companyName": company_name.value,
                            "companyType": company_type.value,
                            "contactPhone": contact_phone.value,
                            "website": website.value,
                            "address": address.value,
                            "companyDescription": company_description.value,
                        })
                    else:
                        registration.update({
                            "department": department.value, "semester": semester.value,
                        })
                    result = api.call("POST", "auth/register", registration)
                else:
                    result = api.call("POST", "auth/login", {
                        "email": email_address, "password": secret,
                    })
                api.token = result["token"]
                page.session.store.set("job_connects_token", api.token)
                state["user"], state["profile"] = result["user"], result["profile"]
                state["section"] = "Dashboard"
                render()
            except Exception as exc:
                banner.value = str(exc)
                page.update()

        demo_accounts = (
            ("CLIENT", "Client", ft.Icons.WORK_OUTLINE),
            ("COMPANY", "Company", ft.Icons.BUSINESS_OUTLINED),
            ("FREELANCER", "Freelancer", ft.Icons.PERSON_SEARCH_OUTLINED),
            ("ADMIN", "Admin", ft.Icons.SHIELD_OUTLINED),
        )
        demo_buttons = ft.Column([
            ft.Row([
                ft.OutlinedButton(
                    label, icon=icon, on_click=lambda _, r=role: login(demo_role=r),
                )
                for role, label, icon in demo_accounts[:3]
            ], spacing=8, wrap=True),
            ft.Row([
                ft.OutlinedButton(
                    label, icon=icon, on_click=lambda _, r=role: login(demo_role=r),
                )
                for role, label, icon in demo_accounts[3:]
            ], spacing=8),
        ], spacing=8)
        page_width = getattr(page, "width", None)
        headline_size = (
            min(42, max(32, page_width * 0.036))
            if isinstance(page_width, (int, float)) else 42
        )
        auth_fields = ([company_name, company_type, name, email, contact_phone, website,
                        address, company_description, password, confirm]
                       if register and company else
                       [name, email, department, semester, role, password, confirm]
                       if register else [email, password])
        feature_rows = [
            ("Software & development", "Build web, mobile, and automation projects.",
             "Python · Django · React", ft.Icons.CODE),
            ("Design & creative", "Shape interfaces, brands, and visual stories.",
             "Figma · UI/UX · Graphic design", ft.Icons.PALETTE_OUTLINED),
            ("Media & communication", "Create content and share ideas clearly.",
             "Video · Writing · Events", ft.Icons.PLAY_CIRCLE_OUTLINE),
        ]
        page.controls.clear()
        page.add(ft.Container(
            content=ft.Row([
                ft.Container(
                    content=ft.Column([
                        ft.Row([
                            ft.Container(
                                ft.Image(src="/job-connects-mark.png", width=34, height=34,
                                         fit=ft.BoxFit.CONTAIN),
                                width=44, height=44, alignment=ft.Alignment.CENTER,
                                bgcolor=ft.Colors.WHITE, border_radius=12,
                                border=ft.Border.all(1, BORDER),
                            ),
                            ft.Text("Job Connects", size=17, weight=ft.FontWeight.BOLD,
                                    color=INK),
                        ], spacing=12),
                        ft.Text("STUDENT MARKETPLACE", size=10, color=MUTED,
                                weight=ft.FontWeight.W_600),
                        ft.Text(
                            "Skills of your campus,\none tap away.",
                            size=headline_size, weight=ft.FontWeight.BOLD, color=INK,
                            font_family="serif",
                        ),
                        ft.Text(
                            "Discover student talent. Build real experience.",
                            size=16, color=MUTED,
                        ),
                        ft.Container(height=8),
                        *[
                            ft.Container(
                                ft.Row([
                                    ft.Container(
                                        ft.Icon(icon, color=INK, size=20),
                                        width=42, height=42, alignment=ft.Alignment.CENTER,
                                        bgcolor=SURFACE_RAISED, border_radius=12,
                                    ),
                                    ft.Column([
                                        ft.Text(title, color=INK, weight=ft.FontWeight.W_600),
                                        ft.Text(subtitle, color=MUTED, size=12),
                                    ], spacing=3, expand=True),
                                    ft.Text(tags, color=MUTED, size=11),
                                ], spacing=12),
                                padding=ft.Padding.symmetric(vertical=12),
                                border=ft.Border.only(bottom=ft.BorderSide(1, BORDER)),
                            )
                            for title, subtitle, tags, icon in feature_rows
                        ],
                    ], alignment=ft.MainAxisAlignment.CENTER, spacing=14,
                       scroll=ft.ScrollMode.AUTO),
                    expand=1, padding=ft.Padding.symmetric(horizontal=48, vertical=32),
                    gradient=ft.LinearGradient(
                        begin=ft.Alignment.TOP_LEFT, end=ft.Alignment.BOTTOM_RIGHT,
                        colors=(["#343A40", "#212529"] if state["theme"] == "DARK"
                                else ["#F8F9FA", "#F8F9FA"]),
                    ),
                ),
                ft.Container(
                    content=ft.Column([
                        ft.Row([
                            ft.Container(
                                content=ft.Row([
                                    ft.Icon(ft.Icons.SCHOOL_OUTLINED, color=BLUE_LIGHT, size=17),
                                    ft.Text("STUDENT MARKETPLACE", size=10, color=BLUE_LIGHT,
                                            weight=ft.FontWeight.W_600),
                                ], spacing=8),
                                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                                bgcolor=BLUE_TINT, border_radius=18,
                            ),
                            ft.IconButton(
                                ft.Icons.LIGHT_MODE if state["theme"] == "DARK"
                                else ft.Icons.DARK_MODE,
                                tooltip="Switch to light theme" if state["theme"] == "DARK"
                                else "Switch to dark theme",
                                on_click=toggle_theme,
                            ),
                        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                        ft.Text(
                                ("Register your company" if company else "Create your account")
                                if register else
                                ("Company sign in" if company else "Welcome back"),
                                size=32, weight=ft.FontWeight.BOLD, color=INK,
                                font_family="serif"),
                        ft.Text(
                            "Submit your company details for admin review." if register and company
                            else "Join your university marketplace." if register
                            else "Sign in to manage campus projects." if company
                            else "Sign in to your campus workspace.",
                            size=13, color=MUTED),
                        ft.Row([
                            ft.FilledButton(
                                "Student", icon=ft.Icons.SCHOOL_OUTLINED,
                                on_click=lambda _: show_login(register=register, company=False),
                                style=ft.ButtonStyle(
                                    bgcolor=BLUE if not company else SURFACE_RAISED,
                                    color=BUTTON_TEXT if not company else MUTED,
                                ),
                            ),
                            ft.FilledButton(
                                "Company", icon=ft.Icons.BUSINESS_OUTLINED,
                                on_click=lambda _: show_login(register=register, company=True),
                                style=ft.ButtonStyle(
                                    bgcolor=BLUE if company else SURFACE_RAISED,
                                    color=BUTTON_TEXT if company else MUTED,
                                ),
                            ),
                        ], spacing=8),
                        ft.Container(height=10),
                        *auth_fields, banner,
                        ft.FilledButton(
                                        ("Submit for approval" if company else "Create account")
                                        if register else "Sign in",
                                        icon=ft.Icons.ARROW_FORWARD,
                                        on_click=login, width=400,
                                        style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT)),
                        ft.TextButton("Back to sign in" if register else
                                      "New to Job Connects? Create an account",
                                      on_click=lambda _: show_login(
                                          register=not register, company=company)),
                        ft.TextButton(
                            "Already registered? Sign in" if register and company else
                            "Register as a company" if not company else "Register as a student",
                            on_click=lambda _: show_login(register=False, company=True)
                            if register and company else
                            show_login(register=True, company=not company),
                        ),
                        ft.Container(
                            ft.Column([
                                ft.Text("QUICK DEMO ACCESS", size=11, color=MUTED,
                                        weight=ft.FontWeight.W_600),
                                demo_buttons,
                                ft.Text("Sandbox accounts. Payments are simulated and no real money moves.",
                                        size=10, color=MUTED),
                            ], spacing=8),
                            visible=not register, bgcolor=SURFACE_RAISED,
                            padding=14, border_radius=14,
                        ),
                    ], spacing=7, alignment=ft.MainAxisAlignment.CENTER,
                       horizontal_alignment=ft.CrossAxisAlignment.START,
                       scroll=ft.ScrollMode.AUTO, expand=True),
                    width=420, bgcolor=SURFACE, border=ft.Border.all(1, BORDER),
                    border_radius=24,
                    padding=ft.Padding.symmetric(horizontal=24, vertical=18),
                    margin=ft.Margin.symmetric(horizontal=12, vertical=12),
                ),
            ], spacing=0, expand=True),
            expand=True, bgcolor=BACKGROUND,
        ))
        page.update()

    def fetch(path, method="GET", body=None, query=None):
        return api.call(method, path, body, query)

    def dashboard():
        user = state["user"]
        role = user["role"]
        profile = state["profile"] or {}
        is_client = role in ("CLIENT", "COMPANY")
        if role == "ADMIN":
            stats = fetch("admin/stats")
            return ft.Column([
                hero(f"Welcome back, {profile.get('fullName', 'Admin')}",
                     "A clear view of your campus marketplace."),
                ft.Row([
                    stat_card("Total members", stats["totalUsers"], "Across all campus roles",
                              ft.Icons.GROUP_OUTLINED),
                    stat_card("Active members", stats["activeUsers"], "Currently enabled accounts",
                              ft.Icons.VERIFIED_USER_OUTLINED),
                    stat_card("Marketplace jobs", stats["totalJobs"], "Posted by students",
                              ft.Icons.WORK_OUTLINE),
                    stat_card("Contracts", stats["totalContracts"], "Marketplace agreements",
                              ft.Icons.DESCRIPTION_OUTLINED),
                ], spacing=14),
                card(ft.Column([
                    ft.Text("Marketplace activity", size=16, weight=ft.FontWeight.BOLD, color=INK),
                    ft.Text("User and job totals are refreshed from the live database.",
                            color=MUTED, size=13),
                    ft.Row([pill(f"{item['role'].title()}: {item['count']}", BLUE_LIGHT)
                            for item in stats["usersByRole"]], wrap=True),
                ], spacing=14)),
            ], spacing=18, scroll=ft.ScrollMode.AUTO)

        if role == "COMPANY" and user.get("companyApprovalStatus") != "APPROVED":
            status = user.get("companyApprovalStatus", "PENDING")
            return ft.Column([
                hero(f"Welcome, {profile.get('companyName', profile.get('fullName', 'Company'))}",
                     "Your company workspace is ready."),
                card(ft.Column([
                    ft.Icon(
                        ft.Icons.PENDING_ACTIONS_OUTLINED if status == "PENDING"
                        else ft.Icons.INFO_OUTLINE,
                        color=ORANGE if status == "PENDING" else BLUE, size=34,
                    ),
                    ft.Text(
                        "Your company is awaiting admin review." if status == "PENDING"
                        else "Your company application was not approved. Please contact the marketplace admin.",
                        color=INK, size=15, weight=ft.FontWeight.W_600,
                    ),
                    ft.Text(
                        "You can update your profile while review is pending. Job posting unlocks after approval.",
                        color=MUTED, size=12,
                    ),
                    ft.FilledButton("Review company profile", on_click=lambda _: navigate("Profile")),
                ], spacing=12), padding=22),
            ], spacing=18, scroll=ft.ScrollMode.AUTO, expand=True)

        jobs = fetch("jobs/mine") if is_client else fetch("matching/recommended")
        contracts = fetch("contracts")
        proposals = [] if is_client else fetch("proposals/mine")
        if is_client:
            posted = len(jobs)
            pending = sum(job.get("pendingProposalCount", 0) for job in jobs)
            active = sum(row["contract"]["status"] in ("ACTIVE", "SUBMITTED") for row in contracts)
            released = sum((row.get("payment") or {}).get("status") == "RELEASED"
                           for row in contracts)
            total = sum(row["contract"]["agreedAmount"] for row in contracts
                        if (row.get("payment") or {}).get("status") == "RELEASED")
            greeting = "Track your posted campus tasks, bids, and milestones."
            stats_row = [
                stat_card("Posted jobs", posted, "Your campus listings", ft.Icons.WORK_OUTLINE),
                stat_card("Active contracts", active, "In progress or submitted", ft.Icons.DESCRIPTION_OUTLINED),
                stat_card("Pending proposals", pending, "Waiting for your review", ft.Icons.INBOX_OUTLINED),
                stat_card("Released spend", money(total), f"{released} completed payments", ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED),
            ]
            recent = jobs[:4]
        else:
            open_jobs = [row for row in jobs if row.get("job", {}).get("status") == "OPEN"]
            pending = sum(item.get("status") == "PENDING" for item in proposals)
            earnings = sum(row["contract"]["agreedAmount"] for row in contracts
                           if row["contract"]["status"] == "COMPLETED")
            greeting = "Find your next campus opportunity and grow your portfolio."
            stats_row = [
                stat_card("Recommended jobs", len(open_jobs), "Matched to your skills", ft.Icons.AUTO_AWESOME_OUTLINED),
                stat_card("My proposals", len(proposals), f"{pending} awaiting a response", ft.Icons.SEND_OUTLINED),
                stat_card("Active contracts", sum(row["contract"]["status"] in ("ACTIVE", "SUBMITTED") for row in contracts),
                          "Current commitments", ft.Icons.DESCRIPTION_OUTLINED),
                stat_card("Earned", money(earnings), "Completed contracts", ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED),
            ]
            recent = open_jobs[:4]

        recent_controls = []
        for item in recent:
            job = item if is_client else item.get("job", {})
            if not job:
                continue
            recent_controls.append(ft.Container(
                ft.Row([
                    ft.Column([
                        ft.Text(job.get("title", "Marketplace job"), weight=ft.FontWeight.W_600, color=INK),
                        ft.Text(f"{job.get('category', '')}  ·  {money(job.get('budget'))}",
                                color=MUTED, size=12),
                    ], expand=True, spacing=4),
                    pill(job.get("status", "OPEN").replace("_", " ").title(),
                         SUCCESS_TEXT if job.get("status") == "OPEN" else ORANGE,
                         SUCCESS_BACKGROUND if job.get("status") == "OPEN" else ORANGE_TINT),
                ]),
                padding=13,
                border=ft.Border.only(bottom=ft.BorderSide(1, BORDER)),
            ))
        return ft.Column([
            hero(f"Welcome back, {profile.get('fullName', 'Student')}", greeting,
                    ft.FilledButton(
                        "Post a job" if is_client else "Browse jobs",
                        icon=ft.Icons.ADD if is_client else ft.Icons.SEARCH,
                        on_click=(lambda _: open_job_form()) if is_client else (lambda _: navigate("Jobs")),
                        style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                    ),
            ),
            ft.Row(stats_row, spacing=14),
            card(ft.Column([
                ft.Row([
                    ft.Column([
                        ft.Text("Recent opportunities" if not is_client else "Your recent jobs",
                                size=16, weight=ft.FontWeight.BOLD, color=INK),
                        ft.Text("A quick look at activity in your workspace.", size=12, color=MUTED),
                    ], expand=True),
                    ft.TextButton("View all", on_click=lambda _: navigate("Jobs")),
                ]),
                *(recent_controls or [ft.Text("Nothing here yet. Browse or post your first campus job.",
                                               color=MUTED, size=13)]),
            ], spacing=8)),
            card(ft.Row([
                ft.Icon(ft.Icons.INFO_OUTLINE, color=BLUE),
                ft.Text("Payments are simulated; no real money moves through this platform.",
                        color=MUTED, size=12),
            ], spacing=10), padding=14),
        ], spacing=18, scroll=ft.ScrollMode.AUTO)

    def job_card(job, score=None, client_mode=False, skill_map=None):
        if skill_map is None:
            skill_map = {skill["id"]: skill["name"] for skill in fetch("skills")}
        tags = [pill(skill_map.get(identity, "Skill"), MUTED, SURFACE_RAISED)
                for identity in job.get("requiredSkillIds", [])[:4]]
        tags += [pill(keyword, MUTED, SURFACE_RAISED)
                 for keyword in job.get("keywords", [])[:4]]
        payment_label = {
            "FIXED": "Fixed-price",
            "HOURLY": "Hourly",
            "MONTHLY": "Monthly",
        }.get(job.get("paymentType", "FIXED"), "Fixed-price")
        metadata = ft.Row([
            ft.Icon(ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED, size=15, color=MUTED),
            ft.Text(f"{payment_label} · {money(job.get('budget'))}",
                    size=12, color=INK, weight=ft.FontWeight.W_600),
            ft.Container(width=12),
            ft.Icon(ft.Icons.CALENDAR_TODAY_OUTLINED, size=14, color=MUTED),
            ft.Text(job.get("deadline", "Flexible")[:10], size=12, color=MUTED),
            ft.Container(expand=True),
            pill(f"{score:.0f}% match" if score is not None else job.get("status", "OPEN").title(),
                 SUCCESS_TEXT if score is not None or job.get("status") == "OPEN" else ORANGE,
                 SUCCESS_BACKGROUND if score is not None or job.get("status") == "OPEN"
                 else ORANGE_TINT),
        ])
        buttons = []
        if client_mode:
            status = job.get("status", "OPEN")
            if status in ("DRAFT", "OPEN", "PAUSED"):
                buttons.append(ft.TextButton(
                    "Edit", on_click=lambda _, j=job: open_job_form(j),
                ))
            buttons.append(ft.OutlinedButton(
                "View applicants", icon=ft.Icons.INBOX_OUTLINED,
                on_click=lambda _, j=job: show_proposals(j),
            ) if status in ("OPEN", "PAUSED") else ft.Container())
            if status == "OPEN":
                buttons.extend([
                    ft.TextButton(
                        "Pause", on_click=lambda _, j=job: set_job_status(j, "PAUSED"),
                    ),
                    ft.TextButton("Close", on_click=lambda _, j=job: set_job_status(j, "CLOSED")),
                ])
            elif status == "PAUSED":
                buttons.extend([
                    ft.TextButton(
                        "Resume", on_click=lambda _, j=job: set_job_status(j, "OPEN"),
                    ),
                    ft.TextButton("Close", on_click=lambda _, j=job: set_job_status(j, "CLOSED")),
                ])
            elif status == "DRAFT":
                buttons.append(ft.FilledButton(
                    "Publish", on_click=lambda _, j=job: set_job_status(j, "OPEN"),
                    style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                ))
        elif state["user"]["role"] == "FREELANCER" and not client_mode:
            if job.get("status") == "OPEN":
                buttons.append(ft.FilledButton(
                    "Apply", icon=ft.Icons.SEND_OUTLINED,
                    on_click=lambda _, j=job: proposal_form(j),
                    style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                ))
        buttons.append(ft.OutlinedButton(
            "Job details", icon=ft.Icons.INFO_OUTLINE,
            on_click=lambda _, j=job, sm=skill_map: show_job_details(j, sm),
        ))
        return card(ft.Column([
            ft.Row([
                ft.Column([
                    ft.Text(job.get("title", "Campus job"), size=16,
                            weight=ft.FontWeight.BOLD, color=INK),
                    ft.Text(job.get("category", ""), size=12, color=MUTED),
                ], spacing=4, expand=True),
                pill(job.get("category", "Job"), BLUE_LIGHT),
            ]),
            ft.Text(job.get("description", ""), size=13, color=MUTED,
                    max_lines=3, overflow=ft.TextOverflow.ELLIPSIS),
            metadata,
            ft.Row(tags, wrap=True, spacing=6),
            ft.Row(buttons, spacing=8) if buttons else ft.Container(),
        ], spacing=13), padding=18)

    def show_job_details(job, skill_map=None):
        try:
            job = fetch(f"jobs/{job['id']}")["job"]
            if skill_map is None:
                skill_map = {skill["id"]: skill["name"] for skill in fetch("skills")}
        except Exception as exc:
            show_error(exc)
            return

        def detail(label, value):
            if not value:
                return ft.Container()
            return ft.Column([
                ft.Text(label, size=11, color=MUTED, weight=ft.FontWeight.W_600),
                ft.Text(str(value), size=13, color=INK),
            ], spacing=3)

        skills = [skill_map.get(identity, "Skill")
                  for identity in job.get("requiredSkillIds", [])]
        async def download_reference(item):
            try:
                data_url = item.get("dataUrl", "")
                if not data_url or "," not in data_url:
                    raise RuntimeError("The reference file is unavailable.")
                await attachment_picker.save_file(
                    dialog_title="Save reference file",
                    file_name=item.get("name", "reference-file"),
                    src_bytes=base64.b64decode(data_url.split(",", 1)[1], validate=True),
                )
            except Exception as exc:
                show_error(exc)

        attachments = [
            ft.TextButton(
                item.get("name", "Reference file"),
                icon=ft.Icons.DOWNLOAD_OUTLINED,
                on_click=lambda _, attachment=item: download_reference(attachment),
            )
            for item in job.get("attachments", [])
        ]
        questions = [
            ft.Text(f"{index}. {question}", size=12, color=INK)
            for index, question in enumerate(job.get("screeningQuestions", []), 1)
        ]
        payment_label = {
            "FIXED": "Fixed-price",
            "HOURLY": "Hourly rate",
            "MONTHLY": "Monthly rate",
        }.get(job.get("paymentType", "FIXED"), "Fixed-price")
        controls = [
            detail("Description", job.get("description")),
            detail("Payment", f"{payment_label} · {money(job.get('budget'))}"),
            detail("Required skills", ", ".join(skills)),
            detail("Experience level", job.get("experienceLevel", "ENTRY").title()),
            detail("Qualifications", job.get("qualifications")),
            detail("Project complexity", job.get("complexity", "MEDIUM").title()),
            detail("Scope", job.get("scope")),
            detail("Responsibilities", job.get("responsibilities")),
            detail("Deliverables", job.get("deliverables")),
            detail("Start date", job.get("startDate")),
            detail("Project deadline", job.get("deadline")),
            detail("Expected duration", job.get("expectedDuration")),
            detail("Last day to apply", job.get("applicationDeadline")),
            detail("Keywords", ", ".join(job.get("keywords", []))),
        ]
        if attachments:
            controls.extend([
                ft.Text("Reference files", size=11, color=MUTED, weight=ft.FontWeight.W_600),
                *attachments,
            ])
        if questions:
            controls.extend([
                ft.Text("Screening questions", size=11, color=MUTED,
                        weight=ft.FontWeight.W_600),
                *questions,
            ])
        page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text(job.get("title", "Job opportunity"), weight=ft.FontWeight.BOLD),
            content=ft.Container(
                ft.Column(controls, spacing=12, scroll=ft.ScrollMode.AUTO),
                width=dialog_width(560), height=440,
            ),
            actions=[ft.TextButton("Close", on_click=lambda _: page.pop_dialog())],
            shape=ft.RoundedRectangleBorder(radius=18),
        ))

    def set_job_status(job, status):
        try:
            fetch(f"jobs/{job['id']}/status", "PUT", {"status": status})
            render()
            notify(f"Job {status.lower()}.")
        except Exception as exc:
            show_error(exc)

    def proposal_form(job, proposal=None):
        resume = proposal.get("resume") if proposal else None
        existing_answers = {
            item.get("question", ""): item.get("answer", "")
            for item in (proposal or {}).get("screeningAnswers", [])
        }
        cover = themed_field(
            label="Proposal and relevant experience",
            multiline=True,
            min_lines=4,
            value=proposal.get("coverLetter", "") if proposal else "",
        )
        approach = themed_field(
            label="How will you approach this work?",
            multiline=True, min_lines=3,
            value=proposal.get("proposedApproach", "") if proposal else "",
        )
        payment_label = {
            "FIXED": "Your fixed-price offer (PKR)",
            "HOURLY": "Your hourly rate (PKR)",
            "MONTHLY": "Your monthly rate (PKR)",
        }.get(job.get("paymentType", "FIXED"), "Your proposed amount (PKR)")
        bid = themed_field(
            label=payment_label,
            value=str(proposal.get("bidAmount", "")) if proposal else "",
        )
        days = themed_field(
            label="Expected delivery time in days",
            value=str(proposal.get("deliveryDays", "5")) if proposal else "5",
        )
        screening_fields = [
            (question, themed_field(
                label=question, multiline=True, min_lines=2,
                value=existing_answers.get(question, ""),
            ))
            for question in job.get("screeningQuestions", [])
        ]
        resume_state = {"file": resume}
        resume_label = ft.Text(
            resume.get("name", "Resume attached") if resume else "No resume attached",
            size=12,
            color=MUTED,
        )

        async def choose_resume(_):
            try:
                files = await resume_picker.pick_files(
                    dialog_title="Attach resume",
                    file_type=ft.FilePickerFileType.CUSTOM,
                    allowed_extensions=["pdf", "docx"],
                    allow_multiple=False,
                    with_data=True,
                )
                if not files:
                    return
                selected = files[0]
                if selected.size > 5 * 1024 * 1024:
                    raise RuntimeError("Choose a resume smaller than 5 MB.")
                if not selected.bytes:
                    raise RuntimeError("The selected resume could not be read.")
                mime = ("application/pdf" if selected.name.lower().endswith(".pdf")
                        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                resume_state["file"] = {
                    "name": selected.name,
                    "mimeType": mime,
                    "dataUrl": "data:" + mime + ";base64," +
                               base64.b64encode(selected.bytes).decode("ascii"),
                }
                resume_label.value = selected.name
                resume_label.update()
            except Exception as exc:
                show_error(exc)

        def send(_):
            try:
                payload = {
                    "jobId": job["id"], "coverLetter": cover.value,
                    "bidAmount": float(bid.value), "deliveryDays": int(days.value),
                    "proposedApproach": approach.value,
                    "screeningAnswers": [
                        {"question": question, "answer": field.value}
                        for question, field in screening_fields
                    ],
                }
                if resume_state["file"]:
                    payload["resume"] = resume_state["file"]
                if proposal:
                    fetch(f"proposals/{proposal['id']}/resubmit", "POST", payload)
                else:
                    fetch("proposals", "POST", payload)
                page.pop_dialog()
                render()
                notify("Proposal resubmitted." if proposal else "Proposal sent.")
            except Exception as exc:
                show_error(exc)

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Resubmit your proposal" if proposal else "Send your proposal"),
            content=ft.Container(ft.Column([
                cover, approach, bid, days,
                *(field for _, field in screening_fields),
                ft.Row([
                    ft.OutlinedButton("Attach resume", icon=ft.Icons.UPLOAD_FILE,
                                      on_click=choose_resume),
                    resume_label,
                ], spacing=10),
            ], spacing=12, tight=True), width=dialog_width(480)),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
                ft.FilledButton("Resubmit proposal" if proposal else "Send proposal", on_click=send,
                                style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT)),
            ],
            shape=ft.RoundedRectangleBorder(radius=18),
        )
        page.show_dialog(dialog)

    def show_proposals(job):
        try:
            proposals = fetch(f"jobs/{job['id']}/proposals")
            controls = []
            for item in proposals:
                profile = item.get("freelancerProfile") or {}
                actions = []
                if item["status"] == "PENDING":
                    actions.extend([
                        ft.OutlinedButton(
                            "Shortlist",
                            on_click=lambda _, p=item: review_proposal(p, "shortlist"),
                        ),
                        ft.OutlinedButton(
                            "Interview",
                            on_click=lambda _, p=item: review_proposal(p, "interview"),
                        ),
                        ft.TextButton("Reject", on_click=lambda _, p=item: reject_proposal(p)),
                    ])
                elif item["status"] == "SHORTLISTED":
                    actions.extend([
                        ft.OutlinedButton(
                            "Invite to interview",
                            on_click=lambda _, p=item: review_proposal(p, "interview"),
                        ),
                        ft.FilledButton(
                            "Send offer", on_click=lambda _, p=item: offer_form(job, p),
                            style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                        ),
                        ft.TextButton("Reject", on_click=lambda _, p=item: reject_proposal(p)),
                    ])
                elif item["status"] == "INTERVIEW":
                    actions.extend([
                        ft.FilledButton(
                            "Send offer", on_click=lambda _, p=item: offer_form(job, p),
                            style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                        ),
                        ft.TextButton("Reject", on_click=lambda _, p=item: reject_proposal(p)),
                    ])
                elif item["status"] == "OFFERED":
                    actions.append(ft.Text("Offer sent · awaiting response", color=BLUE_LIGHT))
                if profile.get("userId"):
                    actions.append(ft.TextButton(
                        "View student profile",
                        on_click=lambda _, uid=profile["userId"]: show_public_profile(uid),
                    ))
                answer_controls = [
                    ft.Column([
                        ft.Text(answer.get("question", ""), size=11, color=MUTED),
                        ft.Text(answer.get("answer", ""), size=12, color=INK),
                    ], spacing=3)
                    for answer in item.get("screeningAnswers", [])
                ]
                controls.append(card(ft.Column([
                    ft.Row([
                        ft.Column([
                            ft.Text(profile.get("fullName", "Freelancer"), weight=ft.FontWeight.BOLD, color=INK),
                            ft.Text(
                                f"{money(item['bidAmount'])} · {item['deliveryDays']} days",
                                color=MUTED, size=12,
                            ),
                        ], expand=True),
                        pill(item["status"].replace("_", " ").title()),
                    ]),
                    ft.Text(item.get("coverLetter", ""), size=13, color=MUTED),
                    ft.Text(item.get("proposedApproach", ""), size=12, color=MUTED,
                            visible=bool(item.get("proposedApproach"))),
                    ft.Column(answer_controls, spacing=8) if answer_controls else ft.Container(),
                    ft.Container(
                        ft.Row([
                            ft.Icon(ft.Icons.ATTACH_FILE, size=14, color=BLUE),
                            ft.Text((item.get("resume") or {}).get("name", "Resume attached"),
                                    size=12, color=BLUE_LIGHT),
                        ]),
                        visible=bool(item.get("resume")),
                        padding=8, bgcolor=BLUE_TINT, border_radius=8,
                    ),
                    ft.Row(actions, wrap=True, spacing=8),
                ], spacing=10), padding=14))
            dialog = ft.AlertDialog(
                modal=True, title=ft.Text(f"Proposals · {job['title']}"),
                content=ft.Container(
                    ft.Column(controls or [ft.Text("No proposals yet.", color=MUTED)],
                              scroll=ft.ScrollMode.AUTO, spacing=10),
                    width=dialog_width(560), height=440,
                ),
                actions=[ft.TextButton("Done", on_click=lambda _: page.pop_dialog())],
                shape=ft.RoundedRectangleBorder(radius=18),
            )
            page.show_dialog(dialog)
        except Exception as exc:
            show_error(exc)

    def review_proposal(proposal, action):
        try:
            page.pop_dialog()
            fetch(f"proposals/{proposal['id']}/{action}", "POST", {})
            render()
            notify("Applicant shortlisted." if action == "shortlist"
                   else "Applicant invited to interview.")
        except Exception as exc:
            show_error(exc)

    def reject_proposal(proposal):
        try:
            page.pop_dialog()
            fetch(f"proposals/{proposal['id']}/reject", "POST", {})
            render()
            notify("Proposal rejected.")
        except Exception as exc:
            show_error(exc)

    def offer_form(job, proposal):
        amount = themed_field(
            label="Agreed amount or rate (PKR)", value=str(proposal.get("bidAmount", "")),
        )
        payment_type = ft.Dropdown(
            label="Payment type", value=job.get("paymentType", "FIXED"),
            options=[
                ft.dropdown.Option("FIXED", "Fixed-price"),
                ft.dropdown.Option("HOURLY", "Hourly rate"),
                ft.dropdown.Option("MONTHLY", "Monthly rate"),
            ],
            filled=True, bgcolor=SURFACE_RAISED, fill_color=SURFACE_RAISED,
            border_color=BORDER, focused_border_color=BLUE, color=INK,
        )
        scope = themed_field(
            label="Agreed project scope",
            value=job.get("scope") or job.get("responsibilities") or job.get("description", ""),
            multiline=True, min_lines=2, max_lines=4,
        )
        deliverables = themed_field(
            label="Deliverables", value=job.get("deliverables", ""),
            multiline=True, min_lines=2, max_lines=4,
        )
        milestones = themed_field(
            label="Milestones (one per line)", multiline=True, min_lines=2, max_lines=4,
        )
        start = themed_field(
            label="Start date (YYYY-MM-DD)", value=job.get("startDate", ""),
        )
        end = themed_field(label="End date (YYYY-MM-DD)", value=job.get("deadline", ""))
        schedule = themed_field(
            label="Payment schedule", value="Payment after approved milestones.",
        )
        revisions = themed_field(
            label="Revision terms", value="Up to two revision requests.",
        )

        def send(_):
            try:
                fetch(f"proposals/{proposal['id']}/offer", "POST", {
                    "agreedAmount": float(amount.value),
                    "paymentType": payment_type.value,
                    "scope": scope.value,
                    "deliverables": deliverables.value,
                    "milestones": milestones.value.splitlines(),
                    "startDate": start.value,
                    "endDate": end.value,
                    "paymentSchedule": schedule.value,
                    "revisionTerms": revisions.value,
                })
                page.pop_dialog()
                render()
                notify("Private offer sent. No contract exists until the student accepts.")
            except Exception as exc:
                show_error(exc)

        page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text("Send a private offer", weight=ft.FontWeight.BOLD),
            content=ft.Container(
                ft.Column([
                    amount, payment_type, scope, deliverables, milestones,
                    start, end, schedule, revisions,
                ], spacing=10, scroll=ft.ScrollMode.AUTO),
                width=dialog_width(540), height=440,
            ),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
                ft.FilledButton(
                    "Send offer", on_click=send,
                    style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                ),
            ],
            shape=ft.RoundedRectangleBorder(radius=18),
        ))

    def jobs_page():
        user = state["user"]
        client_mode = user["role"] in ("CLIENT", "COMPANY")
        matching_fallback = False
        if client_mode:
            jobs = fetch("jobs/mine")
            rows = [{"job": item, "score": None} for item in jobs]
        else:
            try:
                recommended = fetch("matching/recommended")
            except Exception:
                matching_fallback = True
                recommended = []
            all_jobs = fetch("jobs")
            recommended_ids = {item["job"]["id"] for item in recommended}
            rows = [
                *recommended,
                *[
                    {"job": job, "score": None}
                    for job in all_jobs
                    if job["id"] not in recommended_ids
                ],
            ]
        skills = fetch("skills")
        skill_map = {skill["id"]: skill["name"] for skill in skills}
        query = state["search"].strip().casefold()
        rows = [item for item in rows if query in " ".join([
            item["job"].get("title", ""), item["job"].get("description", ""),
            item["job"].get("category", ""),
            *(item["job"].get("keywords", [])),
            *(skill_map.get(identity, "") for identity in item["job"].get("requiredSkillIds", [])),
        ]).casefold()]
        cards = [job_card(item["job"], item.get("score"), client_mode, skill_map) for item in rows]
        return ft.Column([
            heading("My jobs" if client_mode else "Jobs",
                    "Browse student opportunities and discover your next project.",
                    ft.FilledButton("Post a job", icon=ft.Icons.ADD,
                                    on_click=lambda _: open_job_form()) if client_mode else None),
            ft.Container(
                ft.Text("Matching is temporarily unavailable; showing all open jobs.",
                        size=12, color=WARNING_TEXT),
                padding=12, bgcolor=ORANGE_TINT, border_radius=10,
            ) if matching_fallback else ft.Container(),
            themed_field(
                label="Search jobs or skills", prefix_icon=ft.Icons.SEARCH,
                value=state["search"],
                on_change=lambda e: state.update({"search": e.control.value}),
                on_submit=lambda e: submit_search(e.control.value),
                border_radius=12, filled=True, bgcolor=SURFACE_RAISED,
            ),
            ft.Text(f"{len(rows)} opportunities", size=12, color=MUTED),
            *(cards or [card(ft.Text("No matching jobs found. Try another search.", color=MUTED))]),
        ], spacing=16, scroll=ft.ScrollMode.AUTO)

    def search_results_page():
        query = state["search"].strip().casefold()
        if not query:
            return ft.Column([
                heading("Search the marketplace",
                        "Find campus jobs, skilled freelancers, and listed skills."),
                card(ft.Row([
                    ft.Icon(ft.Icons.SEARCH, color=BLUE),
                    ft.Text("Enter a keyword in the search bar above to get started.",
                            color=MUTED, size=13),
                ], spacing=10)),
            ], spacing=16)

        user = state["user"]
        skills = fetch("skills")
        skill_map = {skill["id"]: skill["name"] for skill in skills}
        jobs = fetch("jobs/mine") if user["role"] == "CLIENT" else fetch("jobs")
        matching_jobs = [
            job for job in jobs
            if query in " ".join([
                job.get("title", ""), job.get("description", ""), job.get("category", ""),
                *(skill_map.get(identity, "") for identity in job.get("requiredSkillIds", [])),
            ]).casefold()
        ]
        profiles = fetch("profiles")
        matching_freelancers = []
        for item in profiles:
            profile = item.get("profile") or {}
            if (item.get("user") or {}).get("role") != "FREELANCER":
                continue
            profile_skills = [
                skill_map[identity] for identity in profile.get("skillIds", [])
                if identity in skill_map
            ]
            searchable = " ".join([
                str(profile.get("fullName", "")), str(profile.get("department", "")),
                str(profile.get("bio", "")), *profile_skills,
            ]).casefold()
            if query in searchable:
                matching_freelancers.append((profile, profile_skills))
        matching_skills = [
            skill for skill in skills
            if query in f"{skill.get('name', '')} {skill.get('category', '')}".casefold()
        ]

        job_cards = [
            job_card(
                job, client_mode=(user["role"] == "CLIENT" and job.get("clientId") == user["id"]),
                skill_map=skill_map,
            )
            for job in matching_jobs
        ]
        freelancer_cards = [
            card(ft.Column([
                ft.Row([
                    ft.Container(ft.Icon(ft.Icons.PERSON_OUTLINE, color=BLUE),
                                 padding=11, bgcolor=BLUE_TINT, border_radius=24),
                    ft.Column([
                        ft.Text(profile.get("fullName", "Student"),
                                weight=ft.FontWeight.BOLD, color=INK),
                        ft.Text(profile.get("department", ""), color=MUTED, size=12),
                    ], expand=True),
                    pill(f"{profile.get('avgRating', 0)} ★", ORANGE, ORANGE_TINT),
                ]),
                ft.Row([pill(name, MUTED, SURFACE_RAISED) for name in profile_skills[:5]],
                       wrap=True, spacing=6) if profile_skills else
                ft.Text("Building a campus profile", color=MUTED, size=11),
            ], spacing=9), padding=15)
            for profile, profile_skills in matching_freelancers
        ]
        skill_cards = [
            card(ft.Row([
                ft.Container(ft.Icon(ft.Icons.HUB_OUTLINED, color=BLUE),
                             padding=10, bgcolor=BLUE_TINT, border_radius=12),
                ft.Column([
                    ft.Text(skill.get("name", "Skill"),
                            weight=ft.FontWeight.W_600, color=INK),
                    ft.Text(skill.get("category", ""), color=MUTED, size=11),
                ], expand=True),
            ], spacing=10), padding=13)
            for skill in matching_skills
        ]

        groups = [
            ("Jobs", job_cards),
            ("Campus talent", freelancer_cards),
            ("Skills", skill_cards),
        ]
        controls = [heading("Search results", f'Results for "{state["search"]}"')]
        for label, results in groups:
            if results:
                controls.append(ft.Row([
                    ft.Text(label, size=16, weight=ft.FontWeight.BOLD, color=INK, expand=True),
                    pill(str(len(results))),
                ]))
                controls.extend(results[:8])
        if len(controls) == 1:
            controls.append(card(ft.Text(
                "No jobs, freelancers, or skills match that search. Try another keyword.",
                color=MUTED,
            )))
        return ft.Column(controls, spacing=14, scroll=ft.ScrollMode.AUTO)

    def contracts_page():
        contracts = fetch("contracts")
        controls = []
        for row in contracts:
            contract, job, payment = row["contract"], row.get("job") or {}, row.get("payment") or {}
            actions = []
            if contract["status"] in ("ACTIVE", "SUBMITTED", "COMPLETED"):
                peer_id = (
                    contract["clientId"]
                    if state["user"]["id"] == contract["freelancerId"]
                    else contract["freelancerId"]
                )
                actions.append(ft.OutlinedButton(
                    "Message", icon=ft.Icons.CHAT_BUBBLE_OUTLINE,
                    on_click=lambda _, c=contract, p=peer_id, j=job: thread_dialog({
                        "jobId": c["jobId"], "peerId": p, "job": j,
                    }),
                ))
            if (contract["status"] == "PENDING"
                    and state["user"]["id"] == contract["clientId"]):
                actions.append(ft.FilledButton(
                    "Accept agreement & start",
                    on_click=lambda _, c=contract: contract_action(c, "activate"),
                    style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                ))
            elif contract["status"] == "PENDING":
                actions.append(ft.Text(
                    "Waiting for the client to confirm the agreement.",
                    size=12, color=MUTED,
                ))
            if contract["status"] == "ACTIVE" and state["user"]["id"] == contract["freelancerId"]:
                actions.append(ft.OutlinedButton("Submit work", icon=ft.Icons.UPLOAD_FILE,
                    on_click=lambda _, c=contract: work_form(c)))
            if contract["status"] == "SUBMITTED" and state["user"]["id"] == contract["clientId"]:
                actions.append(ft.FilledButton("Approve", icon=ft.Icons.CHECK_CIRCLE_OUTLINE,
                    on_click=lambda _, c=contract: contract_action(c, "approve")))
                actions.append(ft.TextButton("Request revision",
                    on_click=lambda _, c=contract: contract_action(c, "revision")))
            if contract["status"] in ("PENDING", "ACTIVE", "SUBMITTED"):
                actions.append(ft.TextButton("Cancel", on_click=lambda _, c=contract: contract_action(c, "cancel")))
            if contract["status"] == "COMPLETED":
                actions.append(ft.OutlinedButton(
                    "Leave a review", icon=ft.Icons.STAR_OUTLINE,
                    on_click=lambda _, c=contract: review_form(c),
                ))
            controls.append(card(ft.Column([
                ft.Row([
                    ft.Column([
                        ft.Text(job.get("title", "Marketplace contract"), size=15,
                                weight=ft.FontWeight.BOLD, color=INK),
                        ft.Text(
                            f"{contract.get('paymentType', 'FIXED').title()} · "
                            f"{money(contract['agreedAmount'])} · "
                            f"{'Started' if contract.get('startedAt') else 'Created'} "
                            f"{(contract.get('startedAt') or contract.get('createdAt', ''))[:10]}",
                                color=MUTED, size=12),
                    ], expand=True),
                    pill(contract["status"].title(),
                         SUCCESS_TEXT if contract["status"] == "COMPLETED" else ORANGE,
                         SUCCESS_BACKGROUND if contract["status"] == "COMPLETED" else ORANGE_TINT),
                ]),
                ft.Row([
                    ft.Column([
                        ft.Icon(
                            ft.Icons.CHECK_CIRCLE if step["status"] == "COMPLETE"
                            else ft.Icons.CANCEL if step["status"] == "CANCELLED"
                            else ft.Icons.RADIO_BUTTON_CHECKED if step["status"] == "ACTIVE"
                            else ft.Icons.RADIO_BUTTON_UNCHECKED,
                            size=16,
                            color=SUCCESS_TEXT if step["status"] == "COMPLETE"
                            else "#DC2626" if step["status"] == "CANCELLED"
                            else BLUE if step["status"] == "ACTIVE" else MUTED,
                        ),
                        ft.Text(step["label"], size=10, color=INK),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=5, expand=True)
                    for step in (contract.get("workflow") or [
                        {"label": "Contract started", "status": "ACTIVE"},
                        {"label": "Work submitted", "status": "PENDING"},
                        {"label": "Client review", "status": "PENDING"},
                        {"label": "Payment", "status": "PENDING"},
                    ])
                ], spacing=4),
                ft.Text(f"Scope: {contract.get('scope', '')}", size=12, color=INK,
                        visible=bool(contract.get("scope"))),
                ft.Text(f"Deliverables: {contract.get('deliverables', '')}",
                        size=12, color=INK,
                        visible=bool(contract.get("deliverables"))),
                ft.Text(
                    "Milestones: " + " · ".join(contract.get("milestones", [])),
                    size=12, color=MUTED, visible=bool(contract.get("milestones")),
                ),
                ft.Text(
                    f"Dates: {contract.get('startDate', '')} – {contract.get('endDate', '')}",
                    size=12, color=MUTED,
                    visible=bool(contract.get("startDate") or contract.get("endDate")),
                ),
                ft.Text(f"Payment schedule: {contract.get('paymentSchedule', '')}",
                        size=12, color=MUTED,
                        visible=bool(contract.get("paymentSchedule"))),
                ft.Text(f"Revision terms: {contract.get('revisionTerms', '')}",
                        size=12, color=MUTED,
                        visible=bool(contract.get("revisionTerms"))),
                ft.Row([
                    ft.Icon(ft.Icons.PAYMENTS_OUTLINED, size=15, color=MUTED),
                    ft.Text(
                        f"Simulated payment · {payment.get('status', 'not held yet')}"
                        if payment else "Payment is created when both parties activate the agreement.",
                        color=MUTED, size=11,
                    ),
                ]),
                ft.Row(actions, wrap=True, spacing=8),
            ], spacing=12), padding=17))
        return ft.Column([
            heading("Contracts", "Follow your milestones and simulated payments."),
            card(ft.Row([
                ft.Icon(ft.Icons.INFO_OUTLINE, color=BLUE),
                ft.Text("Payments are simulated; no real money is transferred.", size=12, color=MUTED),
            ], spacing=10), padding=14),
            *(controls or [card(ft.Text("No contracts yet. Accepted proposals appear here.", color=MUTED))]),
        ], spacing=16, scroll=ft.ScrollMode.AUTO)

    def work_form(contract):
        open_form("Submit completed work", [
            ("note", "Completion note", ""), ("link", "Work link (optional)", ""),
        ], "Submit work", lambda values: fetch(
            f"contracts/{contract['id']}/submit", "POST", values,
        ))

    def contract_action(contract, action):
        try:
            payload = {"reason": "Please revise the submitted work."} if action == "revision" else {}
            fetch(f"contracts/{contract['id']}/{action}", "POST", payload)
            render()
            notify("Agreement active. Work can begin." if action == "activate"
                   else "Contract updated.")
        except Exception as exc:
            show_error(exc)

    def review_form(contract):
        open_form("Rate this collaboration", [
            ("rating", "Rating (1–5)", "5"),
            ("comment", "Your feedback (optional)", ""),
        ], "Submit review", lambda values: fetch("reviews", "POST", {
            "contractId": contract["id"], "rating": int(values["rating"]),
            "comment": values["comment"],
        }))

    def proposals_page():
        proposals = fetch("proposals/mine")
        controls = []
        for proposal in proposals:
            job = proposal.get("job") or {}
            can_withdraw = proposal["status"] in ("PENDING", "SHORTLISTED", "INTERVIEW")
            controls.append(card(ft.Row([
                ft.Column([
                    ft.Text(job.get("title", "Campus job"), weight=ft.FontWeight.BOLD, color=INK),
                    ft.Text(
                        f"{money(proposal['bidAmount'])} · "
                        f"{proposal.get('deliveryDays', 0)} days · "
                        f"{proposal.get('paymentType', job.get('paymentType', 'FIXED')).title()}",
                            color=MUTED, size=12),
                ], expand=True),
                pill(proposal["status"].replace("_", " ").title()),
                ft.TextButton("Withdraw", on_click=lambda _, p=proposal: withdraw(p))
                if can_withdraw else ft.FilledButton(
                    "Resubmit proposal",
                    on_click=lambda _, p=proposal: proposal_form(p["job"], p),
                    style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                ) if proposal["status"] == "WITHDRAWN" else ft.Container(),
            ]), padding=16))
        return ft.Column([
            heading("My proposals", "Keep track of bids sent to campus clients."),
            *(controls or [card(ft.Text("You haven't sent a proposal yet.", color=MUTED))]),
        ], spacing=15, scroll=ft.ScrollMode.AUTO)

    def offers_page():
        offers = fetch("offers/mine")
        controls = []
        for offer in offers:
            job = offer.get("job") or {}
            actions = []
            if offer.get("status") == "PENDING":
                actions.extend([
                    ft.FilledButton(
                        "Accept offer",
                        on_click=lambda _, item=offer: respond_to_offer(item, "ACCEPT"),
                        style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                    ),
                    ft.TextButton(
                        "Decline", on_click=lambda _, item=offer: respond_to_offer(item, "DECLINE"),
                    ),
                ])
            milestones = offer.get("milestones", [])
            controls.append(card(ft.Column([
                ft.Row([
                    ft.Column([
                        ft.Text(job.get("title", "Job opportunity"),
                                weight=ft.FontWeight.BOLD, color=INK),
                        ft.Text(
                            f"{offer.get('paymentType', 'FIXED').title()} · "
                            f"{money(offer.get('agreedAmount'))} · "
                            f"{offer.get('startDate', '')} to {offer.get('endDate', '')}",
                            color=MUTED, size=12,
                        ),
                    ], expand=True),
                    pill(offer.get("status", "PENDING").title()),
                ]),
                ft.Text(f"Scope: {offer.get('scope', '')}", size=12, color=INK),
                ft.Text(f"Deliverables: {offer.get('deliverables', '')}",
                        size=12, color=INK),
                ft.Text("Milestones: " + " · ".join(milestones),
                        size=12, color=MUTED, visible=bool(milestones)),
                ft.Text(f"Payment schedule: {offer.get('paymentSchedule', '')}",
                        size=12, color=MUTED),
                ft.Text(f"Revision terms: {offer.get('revisionTerms', '')}",
                        size=12, color=MUTED),
                ft.Row(actions, spacing=8),
            ], spacing=10), padding=17))
        return ft.Column([
            heading("Offers", "Review the private terms before accepting or declining."),
            *(controls or [card(ft.Text("No offers yet.", color=MUTED))]),
        ], spacing=15, scroll=ft.ScrollMode.AUTO)

    def respond_to_offer(offer, decision):
        try:
            fetch(f"offers/{offer['id']}/respond", "POST", {"decision": decision})
            if decision == "ACCEPT":
                state["section"] = "Contracts"
                render()
                notify("Offer accepted. A pending agreement was created for client confirmation.")
            else:
                render()
                notify("Offer declined.")
        except Exception as exc:
            show_error(exc)

    def withdraw(proposal):
        try:
            fetch(f"proposals/{proposal['id']}/withdraw", "POST", {})
            render()
        except Exception as exc:
            show_error(exc)

    def profile_page():
        profile = fetch("profiles/me")
        user = state["user"]
        name_field = themed_field(label="Full name", value=profile.get("fullName", ""))
        department_field = themed_field(
            label="Company type" if user["role"] == "COMPANY" else "Department",
            value=(profile.get("companyType") if user["role"] == "COMPANY"
                   else profile.get("department", "")),
        )
        semester_field = themed_field(
            label="Semester",
            value=profile.get("semester", ""),
            visible=user["role"] in ("CLIENT", "FREELANCER"),
        )
        title_field = themed_field(
            label="Professional title",
            value=profile.get("title", ""),
            visible=user["role"] == "FREELANCER",
        )
        location_field = themed_field(
            label="Location",
            value=profile.get("location", ""),
        )
        bio_field = themed_field(
            label="About / company description",
            value=(profile.get("companyDescription") if user["role"] == "COMPANY"
                   else profile.get("bio", "")),
            multiline=True, min_lines=3,
        )
        starting_rate_field = themed_field(
            label="Starting rate (PKR)",
            value=str(profile.get("startingRate", 0)),
            visible=user["role"] == "FREELANCER",
        )
        experience_field = themed_field(
            label="Experience",
            value=profile.get("experience", ""),
            multiline=True, min_lines=3,
            visible=user["role"] == "FREELANCER",
        )
        education_field = themed_field(
            label="Education",
            value=profile.get("education", ""),
            multiline=True, min_lines=2,
            visible=user["role"] == "FREELANCER",
        )
        linkedin_field = themed_field(
            label="LinkedIn profile",
            value=profile.get("linkedin", ""),
            visible=user["role"] == "FREELANCER",
        )
        website_field = themed_field(
            label="Website",
            value=(profile.get("website") or profile.get("companyWebsite", "")),
            visible=user["role"] in ("COMPANY", "FREELANCER"),
        )
        profile_fields = [
            name_field, department_field, semester_field, title_field, location_field,
            bio_field, starting_rate_field, experience_field, education_field,
            linkedin_field, website_field,
        ]
        content = [
            heading("Your profile", "Show campus clients what you can bring to a project."),
            card(ft.Column([
                ft.Row([
                    profile_avatar(profile, 64),
                    ft.Column([
                        ft.Text("Profile photo", color=INK, weight=ft.FontWeight.W_600),
                        ft.Text("PNG or JPG, up to 5 MB.", color=MUTED, size=12),
                    ], expand=True),
                    ft.OutlinedButton("Upload photo", icon=ft.Icons.PHOTO_CAMERA_OUTLINED,
                                      on_click=choose_profile_photo),
                ], spacing=14),
                *profile_fields,
                ft.FilledButton("Save profile", icon=ft.Icons.SAVE_OUTLINED,
                                on_click=lambda e: save_profile(e, profile, profile_fields)),
            ], spacing=13), padding=20),
        ]
        if state["user"]["role"] == "FREELANCER":
            skill_controls = [
                ft.Checkbox(label=skill["name"], value=skill["id"] in profile.get("skillIds", []))
                for skill in fetch("skills")
            ]
            strategy = ft.Dropdown(
                label="Job matching algorithm",
                value=fetch("matching/strategy").get("type", "WEIGHTED"),
                options=[ft.dropdown.Option("WEIGHTED", "Weighted fit"),
                         ft.dropdown.Option("SKILL", "Skill overlap")],
                border_radius=10, filled=True, bgcolor=SURFACE_RAISED,
                fill_color=SURFACE_RAISED, border_color=BORDER,
                focused_border_color=BLUE, color=INK,
                label_style=ft.TextStyle(color=MUTED),
            )
            content.append(card(ft.Column([
                ft.Text("Skills", size=16, weight=ft.FontWeight.BOLD, color=INK),
                ft.Text("Choose the skills that best describe your work.", size=12, color=MUTED),
                ft.Row(skill_controls, wrap=True, spacing=4, run_spacing=2),
                ft.FilledButton("Save skills", on_click=lambda _: save_skills(skill_controls)),
                ft.Divider(),
                strategy,
                ft.OutlinedButton("Save matching preference",
                                  on_click=lambda _: save_strategy(strategy.value)),
            ], spacing=9)))
            resume_label = ft.Text(
                profile.get("resume", {}).get("name", "No resume uploaded")
                if isinstance(profile.get("resume"), dict) else "No resume uploaded",
                color=MUTED, size=12,
            )

            async def choose_resume(_):
                try:
                    files = await resume_picker.pick_files(
                        dialog_title="Upload resume",
                        file_type=ft.FilePickerFileType.CUSTOM,
                        allowed_extensions=["pdf", "docx"],
                        allow_multiple=False,
                        with_data=True,
                    )
                    if not files:
                        return
                    selected = files[0]
                    mime = ("application/pdf" if selected.name.lower().endswith(".pdf")
                            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                    if selected.size > 5 * 1024 * 1024:
                        raise RuntimeError("Choose a resume smaller than 5 MB.")
                    resume = {
                        "name": selected.name,
                        "mimeType": mime,
                        "dataUrl": "data:" + mime + ";base64," +
                                   base64.b64encode(selected.bytes).decode("ascii"),
                    }
                    updated = fetch("profiles/me", "PUT", {"resume": resume})
                    state["profile"] = updated
                    resume_label.value = selected.name
                    resume_label.update()
                    notify("Resume uploaded.")
                except Exception as exc:
                    show_error(exc)

            content.append(card(ft.Row([
                ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, color=BLUE),
                ft.Column([
                    ft.Text("Resume", size=16, weight=ft.FontWeight.BOLD, color=INK),
                    resume_label,
                ], expand=True),
                ft.OutlinedButton("Upload resume", icon=ft.Icons.UPLOAD_FILE,
                                  on_click=choose_resume),
            ], spacing=12), padding=16))
            portfolio = profile.get("portfolio", [])
            portfolio_rows = [
                ft.Row([
                    ft.Column([
                        ft.Text(item.get("title", "Portfolio item"),
                                weight=ft.FontWeight.W_600, color=INK),
                        ft.Text(item.get("description", ""), size=11, color=MUTED),
                    ], expand=True),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color="#DC2626",
                                  on_click=lambda _, p=item: delete_portfolio(p)),
                ]) for item in portfolio
            ]
            content.append(card(ft.Column([
                ft.Row([
                    ft.Text("Portfolio", size=16, weight=ft.FontWeight.BOLD, color=INK,
                            expand=True),
                    ft.OutlinedButton("Add item", icon=ft.Icons.ADD,
                                      on_click=lambda _: open_form(
                                          "Add portfolio item",
                                          [("title", "Title", ""), ("description", "Description", ""),
                                           ("link", "Project link", "")],
                                          "Save item", lambda values: fetch(
                                              "profiles/me/portfolio", "POST", values,
                                          ),
                                      )),
                ]),
                *(portfolio_rows or [ft.Text("Add a project to showcase your work.", color=MUTED, size=12)]),
            ], spacing=10)))
        return ft.Column(content, spacing=16, scroll=ft.ScrollMode.AUTO)

    def profile_avatar(profile, size):
        picture = profile.get("profilePicture")
        if picture:
            border_radius = size / 2 if profile.get(
                "profilePictureShape", "CIRCLE"
            ) == "CIRCLE" else 8
            return ft.Image(
                src=picture, width=size, height=size, fit=ft.BoxFit.COVER,
                border_radius=border_radius,
            )
        return ft.Container(
            content=ft.Icon(ft.Icons.PERSON_OUTLINE, color=BLUE_LIGHT, size=size * 0.55),
            width=size, height=size, alignment=ft.Alignment.CENTER,
            bgcolor=BLUE_TINT, border_radius=size / 2,
        )

    async def choose_profile_photo(_):
        try:
            files = await photo_picker.pick_files(
                dialog_title="Choose a profile photo",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["png", "jpg", "jpeg"],
                allow_multiple=False,
                with_data=True,
            )
            if not files:
                return
            selected = files[0]
            if selected.size > 5 * 1024 * 1024:
                raise RuntimeError("Choose an image smaller than 5 MB.")
            if not selected.bytes:
                raise RuntimeError("The selected image could not be read.")
            source = load_profile_photo(selected.bytes)
            image_width, image_height = source.size
            frame_size = 240
            crop_position = {"x": image_width / 2, "y": image_height / 2}
            crop_state = {"zoom": 1.0, "fraction": 0.8, "shape": "CIRCLE"}

            def preview_data_url():
                image_bytes = crop_profile_photo(
                    source, crop_position["x"], crop_position["y"],
                    crop_state["zoom"], crop_state["fraction"],
                    output_size=frame_size,
                )
                return "data:image/jpeg;base64," + base64.b64encode(
                    image_bytes
                ).decode("ascii")

            preview = ft.Image(
                src=preview_data_url(),
                width=frame_size * crop_state["fraction"],
                height=frame_size * crop_state["fraction"],
                fit=ft.BoxFit.COVER,
            )

            def refresh_preview(_=None):
                crop_side = (
                    min(image_width, image_height) * crop_state["fraction"]
                    / crop_state["zoom"]
                )
                crop_position["x"] = min(
                    max(crop_position["x"], crop_side / 2),
                    image_width - crop_side / 2,
                )
                crop_position["y"] = min(
                    max(crop_position["y"], crop_side / 2),
                    image_height - crop_side / 2,
                )
                preview.src = preview_data_url()
                box_size = frame_size * crop_state["fraction"]
                preview.width = box_size
                preview.height = box_size
                preview_box.width = box_size
                preview_box.height = box_size
                preview_box.border_radius = (
                    box_size / 2 if crop_state["shape"] == "CIRCLE" else 12
                )
                preview_box.update()

            def move_photo(event):
                delta = event.local_delta
                if delta is None:
                    return
                crop_side = (
                    min(image_width, image_height) * crop_state["fraction"]
                    / crop_state["zoom"]
                )
                box_size = frame_size * crop_state["fraction"]
                crop_position["x"] = min(
                    max(crop_position["x"] - delta.x * crop_side / box_size,
                        crop_side / 2),
                    image_width - crop_side / 2,
                )
                crop_position["y"] = min(
                    max(crop_position["y"] - delta.y * crop_side / box_size,
                        crop_side / 2),
                    image_height - crop_side / 2,
                )
                refresh_preview()

            def change_zoom(event):
                crop_state["zoom"] = float(event.control.value)
                refresh_preview()

            def change_crop_size(event):
                crop_state["fraction"] = float(event.control.value) / 100
                refresh_preview()

            def change_crop_shape(event):
                crop_state["shape"] = event.control.value
                refresh_preview()

            def reset_crop(_):
                crop_position.update({"x": image_width / 2, "y": image_height / 2})
                crop_state.update({"zoom": 1.0, "fraction": 0.8, "shape": "CIRCLE"})
                zoom_slider.value = 1
                crop_size_slider.value = 80
                shape_dropdown.value = "CIRCLE"
                refresh_preview()
                zoom_slider.update()
                crop_size_slider.update()
                shape_dropdown.update()

            preview_box = ft.Container(
                content=ft.GestureDetector(
                    content=preview,
                    on_pan_update=move_photo,
                    mouse_cursor=ft.MouseCursor.GRAB,
                ),
                width=frame_size * crop_state["fraction"],
                height=frame_size * crop_state["fraction"],
                border=ft.Border.all(2, BLUE),
                border_radius=frame_size * crop_state["fraction"] / 2,
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
            )
            crop_stage = ft.Container(
                content=preview_box,
                width=frame_size, height=frame_size,
                alignment=ft.Alignment.CENTER,
                bgcolor=SURFACE_RAISED,
                border_radius=16,
            )
            zoom_slider = ft.Slider(
                min=1, max=3, value=1, divisions=20, label="{value}x",
                active_color=BLUE, on_change=change_zoom,
            )
            crop_size_slider = ft.Slider(
                min=50, max=100, value=80, divisions=10, label="{value}%",
                active_color=BLUE, on_change=change_crop_size,
            )
            shape_dropdown = ft.Dropdown(
                label="Crop shape", value="CIRCLE",
                options=[
                    ft.dropdown.Option("CIRCLE", "Circle"),
                    ft.dropdown.Option("SQUARE", "Square"),
                ],
                border_radius=10, filled=True, bgcolor=SURFACE_RAISED,
                fill_color=SURFACE_RAISED, border_color=BORDER,
                focused_border_color=BLUE, color=INK,
                on_select=change_crop_shape,
            )
            dialog = ft.AlertDialog(
                modal=True,
                title=ft.Text("Adjust profile photo"),
                content=ft.Container(
                    ft.Column([
                        ft.Text(
                            "Drag to position your face. Adjust the crop size and zoom.",
                            color=MUTED, size=12,
                        ),
                        ft.Container(crop_stage, alignment=ft.Alignment.CENTER, padding=8),
                        shape_dropdown,
                        ft.Text("Zoom", color=INK, size=12),
                        ft.Row([
                            ft.Icon(ft.Icons.ZOOM_OUT, color=MUTED, size=18),
                            zoom_slider,
                            ft.Icon(ft.Icons.ZOOM_IN, color=MUTED, size=18),
                        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ft.Text("Crop box size", color=INK, size=12),
                        crop_size_slider,
                        ft.TextButton(
                            "Reset crop", icon=ft.Icons.RESTART_ALT,
                            on_click=reset_crop,
                        ),
                    ], tight=True, spacing=10, scroll=ft.ScrollMode.AUTO),
                    width=dialog_width(400),
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
                    ft.FilledButton(
                        "Use photo",
                        on_click=lambda _: save_profile_photo(
                            source, crop_position, crop_state,
                        ),
                        style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                    ),
                ],
                shape=ft.RoundedRectangleBorder(radius=18),
            )
            page.show_dialog(dialog)
        except Exception as exc:
            show_error(exc)

    def save_profile_photo(source, crop_position, crop_state):
        try:
            image_bytes = crop_profile_photo(
                source, crop_position["x"], crop_position["y"],
                crop_state["zoom"], crop_state["fraction"],
            )
            data_url = "data:image/jpeg;base64," + base64.b64encode(
                image_bytes
            ).decode("ascii")
            state["profile"] = fetch(
                "profiles/me", "PUT", {
                    "profilePicture": data_url,
                    "profilePictureShape": crop_state["shape"],
                },
            )
            page.pop_dialog()
            render()
            notify("Profile photo updated.")
        except Exception as exc:
            show_error(exc)

    def save_profile(event, initial, fields=None):
        try:
            values = {}
            for control in fields or []:
                if not isinstance(control, ft.TextField):
                    continue
                label = str(control.label or "").casefold()
                if label == "full name":
                    values["fullName"] = control.value
                elif label == "department":
                    values["department"] = control.value
                elif label == "company type":
                    values["department"] = control.value
                elif label == "semester":
                    values["semester"] = control.value
                elif label == "professional title":
                    values["title"] = control.value
                elif label == "location":
                    values["location"] = control.value
                elif label in ("about / company description", "bio"):
                    values["bio"] = control.value
                    if state["user"]["role"] == "COMPANY":
                        values["companyDescription"] = control.value
                elif label == "starting rate (pkr)":
                    values["startingRate"] = float(control.value or 0)
                elif label == "experience":
                    values["experience"] = control.value
                elif label == "education":
                    values["education"] = control.value
                elif label == "linkedin profile":
                    values["linkedin"] = control.value
                elif label == "website":
                    values["website"] = control.value
            updated = fetch("profiles/me", "PUT", values)
            state["profile"] = updated
            notify("Profile saved.")
        except Exception as exc:
            show_error(exc)

    def save_skills(controls):
        try:
            skill_ids = [skill["id"] for skill, control in zip(fetch("skills"), controls)
                         if control.value]
            fetch("profiles/me/skills", "PUT", {"skillIds": skill_ids})
            notify("Skills updated.")
        except Exception as exc:
            show_error(exc)

    def save_strategy(strategy):
        try:
            fetch("matching/strategy", "PUT", {"type": strategy})
            notify("Job-matching preference updated.")
        except Exception as exc:
            show_error(exc)

    def delete_portfolio(item):
        try:
            fetch(f"profiles/me/portfolio/{item['id']}", "DELETE")
            render()
            notify("Portfolio item removed.")
        except Exception as exc:
            show_error(exc)

    def messages_page():
        conversations = fetch("messages/conversations")
        controls = []
        for conversation in conversations:
            msg = conversation["lastMessage"]
            controls.append(card(ft.Column([
                ft.Row([
                    ft.Column([
                        ft.Text(conversation.get("job", {}).get("title", "Campus conversation"),
                                weight=ft.FontWeight.BOLD, color=INK),
                        ft.Text(msg.get("content", ""), color=MUTED, size=12),
                    ], expand=True),
                    ft.Text(msg.get("createdAt", "")[:16].replace("T", " "), size=10, color=MUTED),
                ]),
                ft.OutlinedButton("Open conversation",
                    on_click=lambda _, c=conversation: thread_dialog(c)),
            ], spacing=9), padding=16))
        return ft.Column([
            heading("Messages", "Stay in sync with clients and freelancers."),
            *(controls or [card(ft.Text("Your conversations will appear here.", color=MUTED))]),
        ], spacing=14, scroll=ft.ScrollMode.AUTO)

    def thread_dialog(conversation):
        job_id, peer_id = conversation["jobId"], conversation["peerId"]
        try:
            messages = fetch("messages/thread", query={"jobId": job_id, "peerId": peer_id})
            field = themed_field(label="Write a message", expand=True, border_radius=10)
            selected_attachments = {"items": []}
            attachment_label = ft.Text("No attachment", size=11, color=MUTED)

            async def choose_attachment(_):
                try:
                    files = await attachment_picker.pick_files(
                        dialog_title="Attach pictures or files",
                        allow_multiple=True,
                        with_data=True,
                    )
                    if not files:
                        return
                    items = []
                    for selected in files:
                        if selected.size > 5 * 1024 * 1024:
                            raise RuntimeError(f"{selected.name} is larger than 5 MB.")
                        if not selected.bytes:
                            continue
                        mime = {
                            "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                            "pdf": "application/pdf",
                            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            "zip": "application/zip",
                        }.get(selected.name.rsplit(".", 1)[-1].lower())
                        if not mime:
                            raise RuntimeError("Attach PNG, JPG, PDF, DOCX, or ZIP files.")
                        items.append({
                            "name": selected.name, "mimeType": mime, "size": selected.size,
                            "dataUrl": "data:" + mime + ";base64," +
                                       base64.b64encode(selected.bytes).decode("ascii"),
                        })
                    selected_attachments["items"] = items
                    attachment_label.value = f"{len(items)} attachment(s) selected"
                    attachment_label.update()
                except Exception as exc:
                    show_error(exc)

            def message_bubble(message):
                mine = message["senderId"] == state["user"]["id"]
                attachment_controls = []
                for attachment in message.get("attachments", []):
                    mime = attachment.get("mimeType", "")
                    if mime.startswith("image/"):
                        attachment_controls.append(ft.Image(
                            src=attachment["dataUrl"], width=220, height=150,
                            fit=ft.BoxFit.COVER, border_radius=10,
                        ))
                    else:
                        attachment_controls.append(ft.Container(
                            ft.Row([
                                ft.Icon(ft.Icons.INSERT_DRIVE_FILE_OUTLINED, size=16, color=BLUE),
                                ft.Text(attachment["name"], size=11, color=BLUE_LIGHT),
                            ], spacing=6),
                            padding=8, bgcolor=SURFACE_RAISED, border_radius=8,
                        ))
                bubble_content = ft.Column([
                    ft.Text(message["content"], color=INK, size=12)
                    if message.get("content") else ft.Container(),
                    *attachment_controls,
                ], spacing=7, tight=True)
                bubble = ft.Container(
                    content=bubble_content,
                    padding=10,
                    bgcolor=BLUE_TINT if mine else SURFACE_RAISED,
                    border_radius=12,
                )
                return ft.Row(
                    [bubble],
                    alignment=ft.MainAxisAlignment.END if mine
                    else ft.MainAxisAlignment.START,
                )
            empty_state = ft.Text(
                "Say hello to start your conversation.", color=MUTED, size=12,
            )
            thread_messages = list(messages)

            def message_controls():
                return [message_bubble(message) for message in thread_messages] or [empty_state]

            body = ft.Column(
                message_controls(), scroll=ft.ScrollMode.AUTO,
                auto_scroll=True, height=300, spacing=6,
            )

            def refresh_thread(_=None):
                try:
                    thread_messages[:] = fetch(
                        "messages/thread", query={"jobId": job_id, "peerId": peer_id},
                    )
                    body.controls = message_controls()
                    page.update(body)
                except Exception as exc:
                    show_error(exc)

            def send(_):
                try:
                    content = str(field.value or "").strip()
                    if not content and not selected_attachments["items"]:
                        return
                    sent_message = fetch("messages", "POST", {
                        "jobId": job_id, "receiverId": peer_id, "content": content,
                        "attachments": selected_attachments["items"],
                    })
                    field.value = ""
                    selected_attachments["items"] = []
                    attachment_label.value = "No attachment"
                    try:
                        thread_messages[:] = fetch(
                            "messages/thread", query={"jobId": job_id, "peerId": peer_id},
                        )
                        if not any(item.get("id") == sent_message["id"]
                                   for item in thread_messages):
                            thread_messages.append(sent_message)
                    except Exception as refresh_error:
                        thread_messages.append(sent_message)
                        body.controls = message_controls()
                        page.update(body, field)
                        show_error(
                            f"Message sent, but the conversation could not refresh: {refresh_error}"
                        )
                        return
                    body.controls = message_controls()
                    page.update(body, field)
                except Exception as exc:
                    show_error(exc)

            def close_thread(_):
                page.pop_dialog()
                render()

            dialog = ft.AlertDialog(
                title=ft.Text(conversation.get("job", {}).get("title", "Conversation")),
                content=ft.Container(ft.Column([body, attachment_label, ft.Row([
                    ft.IconButton(ft.Icons.ATTACH_FILE, tooltip="Attach picture or file",
                                  on_click=choose_attachment, icon_color=BLUE),
                    field,
                    ft.IconButton(ft.Icons.SEND, on_click=send, icon_color=BLUE),
                ])]), width=dialog_width(520)),
                actions=[
                    ft.TextButton("Refresh", on_click=refresh_thread),
                    ft.TextButton("Close", on_click=close_thread),
                ],
                shape=ft.RoundedRectangleBorder(radius=16),
            )
            page.show_dialog(dialog)
        except Exception as exc:
            show_error(exc)

    def admin_users_page():
        users = fetch("admin/users")
        entries = []
        for entry in users:
            user = entry["user"]
            entries.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text((entry.get("profile") or {}).get("fullName", user["email"]))),
                ft.DataCell(ft.Text(user["role"].title())),
                ft.DataCell(pill("Active" if user.get("isActive") else "Inactive",
                                 SUCCESS_TEXT if user.get("isActive") else ERROR_TEXT,
                                 SUCCESS_BACKGROUND if user.get("isActive")
                                 else ERROR_BACKGROUND)),
                ft.DataCell(ft.TextButton(
                    "Deactivate" if user.get("isActive") else "Activate",
                    on_click=lambda _, u=user: toggle_user(u),
                )),
            ]))
        return ft.Column([
            heading("People", "Manage access for the campus marketplace."),
            card(ft.DataTable(
                columns=[ft.DataColumn(ft.Text("Name")), ft.DataColumn(ft.Text("Role")),
                         ft.DataColumn(ft.Text("Status")), ft.DataColumn(ft.Text("Action"))],
                rows=entries, column_spacing=22,
            ), padding=8),
        ], spacing=16, scroll=ft.ScrollMode.AUTO)

    def admin_companies_page():
        companies = fetch("admin/companies")
        cards = []
        for entry in companies:
            user, profile = entry["user"], entry.get("profile") or {}
            status = user.get("companyApprovalStatus", "PENDING")
            actions = []
            if status == "PENDING":
                actions = [
                    ft.OutlinedButton(
                        "Reject", icon=ft.Icons.CLOSE,
                        on_click=lambda _, u=user: review_company(u, "reject"),
                    ),
                    ft.FilledButton(
                        "Approve", icon=ft.Icons.CHECK,
                        on_click=lambda _, u=user: review_company(u, "approve"),
                        style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT),
                    ),
                ]
            cards.append(card(ft.Column([
                ft.Row([
                    ft.Column([
                        ft.Text(profile.get("companyName", "Company"),
                                size=16, weight=ft.FontWeight.BOLD, color=INK),
                        ft.Text(
                            f"{profile.get('companyType', 'Company')} · {user.get('email', '')}",
                            size=12, color=MUTED,
                        ),
                    ], expand=True),
                    pill(status.title(), ORANGE if status == "PENDING" else BLUE_LIGHT),
                ]),
                ft.Text(f"Contact: {profile.get('fullName', '—')} · "
                        f"{profile.get('contactPhone', '—')}", size=12, color=INK),
                ft.Text(f"Address: {profile.get('address', '—')}", size=12, color=MUTED),
                ft.Text(f"Website: {profile.get('website') or 'Not provided'}",
                        size=12, color=MUTED),
                ft.Text(profile.get("companyDescription", ""),
                        size=12, color=MUTED),
                ft.Row(actions, alignment=ft.MainAxisAlignment.END) if actions else ft.Container(),
            ], spacing=9), padding=18))
        return ft.Column([
            heading("Company approvals", "Review company details before allowing job posts."),
            *(cards or [card(ft.Text("No company applications yet.", color=MUTED))]),
        ], spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)

    def toggle_user(user):
        try:
            fetch(f"admin/users/{user['id']}/toggle", "POST", {})
            render()
        except Exception as exc:
            show_error(exc)

    def admin_settings_page():
        settings = fetch("public/settings")
        return ft.Column([
            heading("Administration", "Configure the marketplace for your campus."),
            card(ft.Column([
                ft.Text("University email domain", size=16, weight=ft.FontWeight.BOLD, color=INK),
                ft.Text("Only students with an approved campus email can register.",
                        size=12, color=MUTED),
                themed_field(label="Allowed email domain",
                             value=settings.get("allowedEmailDomain", "@student.bahria.edu.pk"),
                             border_radius=10),
                ft.FilledButton("Save domain", on_click=lambda e: save_domain(e),
                                style=ft.ButtonStyle(bgcolor=BLUE, color=BUTTON_TEXT)),
            ], spacing=13)),
        ], spacing=16)

    def show_notifications(_=None):
        try:
            items = fetch("notifications")
            rows = [
                ft.Container(
                    ft.Row([
                        ft.Container(
                            width=8, height=8, bgcolor=ORANGE, border_radius=8,
                            visible=not item.get("isRead", bool(item.get("readAt"))),
                        ),
                        ft.Column([
                            ft.Text(item.get("summary", "Marketplace update"),
                                    size=13, weight=ft.FontWeight.W_600, color=INK),
                            ft.Text(item.get("createdAt", "")[:16].replace("T", " "),
                                    size=10, color=MUTED),
                        ], spacing=4, expand=True),
                    ], spacing=10),
                    padding=12, border=ft.Border.only(bottom=ft.BorderSide(1, BORDER)),
                ) for item in items
            ]
            fetch("notifications/read", "POST", {})
            state["notifications"] = [{**item, "isRead": True} for item in items]
            state["notification_error"] = None
            dialog = ft.AlertDialog(
                title=ft.Text("Notifications"),
                content=ft.Container(
                    ft.Column(rows or [ft.Text("You're all caught up.", color=MUTED)],
                              scroll=ft.ScrollMode.AUTO, spacing=0),
                    width=dialog_width(420), height=360,
                ),
                actions=[ft.TextButton("Done", on_click=lambda _: page.pop_dialog())],
                shape=ft.RoundedRectangleBorder(radius=16),
            )
            render()
            page.show_dialog(dialog)
        except Exception as exc:
            show_error(exc)

    def save_domain(event):
        field = event.control.parent.controls[2]
        try:
            fetch("admin/settings/domain", "PUT", {"domain": field.value})
            notify("Email domain updated.")
        except Exception as exc:
            show_error(exc)

    def nav_items():
        role = state["user"]["role"]
        if role == "CLIENT":
            return ["Dashboard", "My jobs", "Post a job", "Campus talent", "Matched freelancers", "Contracts", "Messages", "Profile"]
        if role == "COMPANY":
            if state["user"].get("companyApprovalStatus") == "APPROVED":
                return ["Dashboard", "My jobs", "Post a job", "Campus talent", "Matched freelancers", "Contracts", "Messages", "Profile"]
            return ["Dashboard", "Profile"]
        if role == "FREELANCER":
            return ["Dashboard", "Jobs", "My proposals", "Offers", "Campus talent",
                    "Contracts", "Messages", "Profile"]
        return [
            "Dashboard", "People", "Company approvals", "Skill catalogue",
            "Job moderation", "Settings",
        ]

    def show_public_profile(user_id):
        try:
            public = fetch(f"profiles/{user_id}")
            profile = public["profile"]
            user = public["user"]
            controls = [
                ft.Row([
                    profile_avatar(profile, 72),
                    ft.Column([
                        ft.Text(profile.get("fullName", "Marketplace member"),
                                size=20, weight=ft.FontWeight.BOLD, color=INK),
                        ft.Text(profile.get("title", profile.get("department", "")),
                                color=BLUE_LIGHT, size=12),
                        ft.Text(profile.get("location", ""), color=MUTED, size=12),
                    ], expand=True),
                    pill(user["role"].title()),
                ], spacing=12),
                ft.Text(profile.get("bio") or profile.get("companyDescription", ""),
                        color=MUTED, size=13),
            ]
            if user["role"] == "FREELANCER":
                controls.extend([
                    ft.Text("Experience", weight=ft.FontWeight.BOLD, color=INK),
                    ft.Text(profile.get("experience", "No experience added yet."),
                            color=MUTED, size=12),
                    ft.Text("Education", weight=ft.FontWeight.BOLD, color=INK),
                    ft.Text(profile.get("education", "No education added yet."),
                            color=MUTED, size=12),
                    ft.Row([
                        pill(skill["name"], MUTED, SURFACE_RAISED)
                        for skill in public.get("skills", [])
                    ], wrap=True),
                    ft.Text(f"{money(profile.get('startingRate'))} starting rate",
                            color=INK, size=12),
                ])
                resume = profile.get("resume") or {}
                controls.extend([
                    ft.Text("Resume", weight=ft.FontWeight.BOLD, color=INK),
                    ft.Row([
                        ft.Text(resume.get("name", "No resume uploaded"),
                                size=12, color=MUTED, expand=True),
                        ft.OutlinedButton(
                            "Open resume", icon=ft.Icons.OPEN_IN_NEW,
                            action=ft.OpenUrl(
                                url=resume["dataUrl"], target=ft.UrlTarget.BLANK,
                            ),
                        ) if resume.get("dataUrl") else ft.Container(),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ft.Text("Portfolio", weight=ft.FontWeight.BOLD, color=INK),
                ])
                portfolio = profile.get("portfolio") or []
                if portfolio:
                    for item in portfolio:
                        project_controls = [
                            ft.Text(item.get("title", "Portfolio project"),
                                    weight=ft.FontWeight.W_600, color=INK),
                        ]
                        if item.get("description"):
                            project_controls.append(ft.Text(
                                item["description"], size=12, color=MUTED,
                            ))
                        project_actions = []
                        project_link = str(item.get("link") or "")
                        if project_link.startswith(("https://", "http://")):
                            project_actions.append(ft.TextButton(
                                "Visit project", icon=ft.Icons.OPEN_IN_NEW,
                                action=ft.OpenUrl(
                                    url=project_link, target=ft.UrlTarget.BLANK,
                                ),
                            ))
                        if item.get("fileDataUrl"):
                            project_actions.append(ft.TextButton(
                                f"View {item.get('fileName', 'attachment')}",
                                icon=ft.Icons.ATTACH_FILE,
                                action=ft.OpenUrl(
                                    url=item["fileDataUrl"], target=ft.UrlTarget.BLANK,
                                ),
                            ))
                        if project_actions:
                            project_controls.append(ft.Row(
                                project_actions, wrap=True,
                            ))
                        controls.append(card(
                            ft.Column(project_controls, spacing=8), padding=14,
                        ))
                else:
                    controls.append(ft.Text(
                        "No portfolio projects added yet.", size=12, color=MUTED,
                    ))
            if profile.get("companyName"):
                controls.extend([
                    ft.Text(profile.get("companyName", ""), weight=ft.FontWeight.BOLD, color=INK),
                    ft.Text(profile.get("companyType", ""), color=MUTED, size=12),
                    ft.Text(profile.get("address", ""), color=MUTED, size=12),
                ])
            dialog = ft.AlertDialog(
                title=ft.Text("Public profile"),
                content=ft.Container(
                    ft.Column(controls, spacing=11, scroll=ft.ScrollMode.AUTO),
                    width=dialog_width(520), height=440,
                ),
                actions=[ft.TextButton("Close", on_click=lambda _: page.pop_dialog())],
                shape=ft.RoundedRectangleBorder(radius=18),
            )
            page.show_dialog(dialog)
        except Exception as exc:
            show_error(exc)

    def section_content():
        section = state["section"]
        if section == "Dashboard":
            return dashboard()
        if section == "Search":
            return search_results_page()
        if section in ("Jobs", "My jobs"):
            return jobs_page()
        if section == "My proposals":
            return proposals_page()
        if section == "Offers":
            return offers_page()
        if section == "Contracts":
            return contracts_page()
        if section == "Messages":
            return messages_page()
        if section == "Profile":
            return profile_page()
        if section == "Matched freelancers":
            matches = fetch("matching/freelancers")
            rows = []
            for match in matches:
                profile = match["profile"]
                user = profile.get("user") or {}
                rows.append(ft.Container(
                    content=ft.Row([
                        profile_avatar(profile, 54),
                        ft.Column([
                            ft.Text(profile.get("fullName", "Freelancer"),
                                    weight=ft.FontWeight.BOLD, color=INK),
                            ft.Text(profile.get("title", profile.get("department", "")),
                                    color=MUTED, size=12),
                            ft.Text(profile.get("location", "Campus talent"),
                                    color=MUTED, size=11),
                        ], expand=True),
                        pill(f"{match.get('score', 0):.0f}% match"),
                    ], spacing=12),
                    on_click=lambda _, uid=user.get("id"): show_public_profile(uid),
                    padding=14, border=ft.Border.all(1, BORDER),
                    border_radius=14, bgcolor=SURFACE,
                ))
            return ft.Column([
                heading("Matched freelancers", "Freelancers ranked for your client profile."),
                *(rows or [card(ft.Text("Add skills to your profile to improve matches.", color=MUTED))]),
            ], spacing=14, scroll=ft.ScrollMode.AUTO)
        if section == "People":
            return admin_users_page()
        if section == "Company approvals":
            return admin_companies_page()
        if section == "Settings":
            return admin_settings_page()
        if section == "Campus talent":
            profiles = fetch("profiles")
            freelancers = [item for item in profiles
                           if (item.get("user") or {}).get("role") == "FREELANCER"]
            return ft.Column([
                heading("Campus talent", "Meet skilled freelancers from your university."),
                *(ft.Container(
                    content=ft.Row([
                        profile_avatar(item.get("profile") or {}, 54),
                        ft.Column([
                            ft.Text((item.get("profile") or {}).get("fullName", "Student"),
                                    weight=ft.FontWeight.BOLD, color=INK),
                            ft.Text((item.get("profile") or {}).get("title",
                                    (item.get("profile") or {}).get("department", "")),
                                    color=MUTED, size=12),
                        ], expand=True),
                        pill(f"{(item.get('profile') or {}).get('avgRating', 0)} ★", ORANGE, ORANGE_TINT),
                    ]),
                    on_click=lambda _, uid=(item.get("user") or {}).get("id"): show_public_profile(uid),
                    padding=15, border=ft.Border.all(1, BORDER),
                    border_radius=14, bgcolor=SURFACE,
                ) for item in freelancers),
            ], spacing=14, scroll=ft.ScrollMode.AUTO)
        if section == "Skill catalogue":
            skills = fetch("skills")
            rows = [
                ft.Row([
                    ft.Column([
                        ft.Text(skill["name"], weight=ft.FontWeight.W_600, color=INK),
                        ft.Text(skill.get("category", ""), size=11, color=MUTED),
                    ], expand=True),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color="#DC2626",
                                  on_click=lambda _, s=skill: delete_skill(s)),
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER)
                for skill in skills
            ]
            return ft.Column([
                heading("Skill catalogue", "Maintain the campus marketplace skill list.",
                        ft.FilledButton("Add skill", icon=ft.Icons.ADD,
                                        on_click=lambda _: open_form(
                                            "Add a skill",
                                            [("name", "Skill name", ""), ("category", "Category", "")],
                                            "Add skill", lambda values: fetch("admin/skills", "POST", values),
                                        ))),
                card(ft.Column(rows or [ft.Text("No skills yet.", color=MUTED)], spacing=4)),
            ], spacing=15, scroll=ft.ScrollMode.AUTO, expand=True)
        if section == "Job moderation":
            all_jobs = fetch("jobs")
            return ft.Column([
                heading("Job moderation", "Review and remove inappropriate marketplace posts."),
                *(card(ft.Row([
                    ft.Column([
                        ft.Text(job["title"], weight=ft.FontWeight.BOLD, color=INK),
                        ft.Text(f"{job['category']} · {money(job['budget'])}",
                                color=MUTED, size=12),
                    ], expand=True),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color="#DC2626",
                                  on_click=lambda _, j=job: remove_job(j)),
                ]), padding=14) for job in all_jobs),
            ], spacing=13, scroll=ft.ScrollMode.AUTO)
        return card(ft.Text("Select an item from the navigation.", color=MUTED))

    def delete_skill(skill):
        try:
            fetch(f"admin/skills/{skill['id']}", "DELETE")
            render()
            notify("Skill removed.")
        except Exception as exc:
            show_error(exc)

    def review_company(user, decision):
        try:
            fetch(f"admin/companies/{user['id']}/{decision}", "POST", {})
            render()
            notify("Company application approved." if decision == "approve"
                   else "Company application rejected.")
        except Exception as exc:
            show_error(exc)

    def remove_job(job):
        try:
            fetch(f"admin/jobs/{job['id']}", "DELETE")
            render()
            notify("Job removed.")
        except Exception as exc:
            show_error(exc)

    def render():
        if not state["user"]:
            show_login()
            return
        role_items = nav_items()
        try:
            state["notifications"] = fetch("notifications")
            state["notification_error"] = None
        except Exception as exc:
            state["notification_error"] = str(exc)
        menu = ft.Column([
            ft.Container(
                content=ft.Row([
                    ft.Container(ft.Image(src="/job-connects-mark.png",
                                          width=38, height=38, fit=ft.BoxFit.CONTAIN),
                                 bgcolor=ft.Colors.WHITE, padding=6, border_radius=12,
                                 border=ft.Border.all(1, "#D5DCE7")),
                    ft.Column([
                        ft.Text("Job Connects", size=15, weight=ft.FontWeight.BOLD, color=INK),
                        ft.Text("CAMPUS MARKETPLACE", size=9, color=MUTED, weight=ft.FontWeight.W_600),
                    ], spacing=2),
                ], spacing=10),
                padding=ft.Padding.symmetric(horizontal=18, vertical=20),
            ),
            ft.Container(
                content=ft.Column([
                    ft.Text(
                        state["profile"].get(
                            "companyName", state["profile"].get("fullName", "Student")
                        ), size=13,
                            weight=ft.FontWeight.W_600, color=INK),
                    ft.Text(state["user"]["role"].title() + " workspace", size=11, color=MUTED),
                ], spacing=4),
                margin=ft.Margin.symmetric(horizontal=13, vertical=10),
                padding=13, bgcolor=SURFACE_RAISED, border_radius=13,
            ),
            ft.Container(
                ft.Text("WORKSPACE", size=10, color=MUTED,
                        weight=ft.FontWeight.W_600),
                padding=ft.Padding.only(left=20, top=13, bottom=4),
            ),
            *[ft.Container(
                content=ft.Row([
                    ft.Icon(
                        {"Dashboard": ft.Icons.DASHBOARD_OUTLINED, "My jobs": ft.Icons.WORK_OUTLINE,
                         "Post a job": ft.Icons.ADD_CIRCLE_OUTLINE, "Jobs": ft.Icons.SEARCH,
                         "My proposals": ft.Icons.FORMAT_LIST_BULLETED,
                         "Offers": ft.Icons.PAYMENTS_OUTLINED,
                         "Campus talent": ft.Icons.GROUP_OUTLINED, "Contracts": ft.Icons.DESCRIPTION_OUTLINED,
                         "Messages": ft.Icons.CHAT_BUBBLE_OUTLINE, "Profile": ft.Icons.PERSON_OUTLINE,
                         "People": ft.Icons.GROUP_OUTLINED, "Skill catalogue": ft.Icons.HUB_OUTLINED,
                         "Company approvals": ft.Icons.BUSINESS_OUTLINED,
                         "Job moderation": ft.Icons.SHIELD_OUTLINED, "Settings": ft.Icons.SETTINGS_OUTLINED}.get(item, ft.Icons.CIRCLE_OUTLINED),
                        size=18, color=BLUE if state["section"] == item else MUTED,
                    ),
                    ft.Text(item, size=12, weight=ft.FontWeight.W_600 if state["section"] == item else ft.FontWeight.NORMAL,
                            color=BLUE_LIGHT if state["section"] == item else MUTED),
                ], spacing=12),
                on_click=lambda _, label=item: (
                    open_job_form() if label == "Post a job" else navigate(label)
                ),
                padding=ft.Padding.symmetric(horizontal=14, vertical=11),
                margin=ft.Margin.symmetric(horizontal=10, vertical=2),
                border_radius=10,
                bgcolor=BLUE_TINT if state["section"] == item else None,
            ) for item in role_items],
            ft.Container(expand=True),
            ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.ACCOUNT_CIRCLE_OUTLINED, color=MUTED),
                    ft.Text("Sign out", color=MUTED, size=12, expand=True),
                    ft.Icon(ft.Icons.LOGOUT, color=MUTED, size=17),
                ], spacing=10),
                on_click=logout,
                padding=ft.Padding.symmetric(horizontal=15, vertical=14),
                border=ft.Border.only(top=ft.BorderSide(1, BORDER)),
            ),
        ], spacing=2, expand=True, scroll=ft.ScrollMode.AUTO)
        try:
            content = section_content()
        except Exception as exc:
            content = card(ft.Column([
                ft.Text("We couldn't load this workspace.", size=16,
                        weight=ft.FontWeight.BOLD, color=INK),
                ft.Text(str(exc), size=12, color=MUTED),
                ft.OutlinedButton("Retry", icon=ft.Icons.REFRESH, on_click=lambda _: render()),
            ], spacing=12))
        page_width = getattr(page, "width", None)
        compact = isinstance(page_width, (int, float)) and page_width < 860
        compact_menu = ft.PopupMenuButton(
            icon=ft.Icons.MENU,
            items=[
                ft.PopupMenuItem(
                    content=item,
                    on_click=lambda _, label=item: (
                        open_job_form() if label == "Post a job" else navigate(label)
                    ),
                ) for item in role_items
            ],
        )
        sidebar = ft.Container(
            menu, width=248, bgcolor=SURFACE,
            border=ft.Border.only(right=ft.BorderSide(1, BORDER)),
            expand=False,
        ) if not compact else ft.Container()
        has_unread = any(
            not item.get("isRead", bool(item.get("readAt")))
            for item in state["notifications"]
        )
        notification_button = ft.Stack(
            controls=[
                ft.IconButton(
                    ft.Icons.NOTIFICATIONS_OUTLINED,
                    tooltip=state["notification_error"] or "Notifications",
                    on_click=show_notifications,
                ),
                ft.Container(
                    width=9, height=9, top=7, right=7, bgcolor=ORANGE,
                    border=ft.Border.all(1, SURFACE), border_radius=9,
                    visible=has_unread,
                ),
            ],
            width=44,
            height=44,
        )
        search_field = themed_field(
            hint_text="Search jobs, skills, or campus talent",
            value=state["search"],
            on_change=lambda e: state.update({"search": e.control.value}),
            on_submit=lambda e: submit_search(e.control.value),
            border=ft.InputBorder.NONE, text_size=13,
            width=70 if compact else 250,
            content_padding=ft.Padding.symmetric(vertical=4),
        )
        search_box = ft.Container(
            content=ft.Row([
                ft.Icon(ft.Icons.SEARCH, color=MUTED, size=17),
                search_field,
                ft.IconButton(
                    ft.Icons.ARROW_FORWARD, tooltip="Search",
                    icon_color=BLUE, on_click=lambda _: submit_search(search_field.value),
                ),
            ], spacing=4),
            width=148 if compact else 340,
            padding=ft.Padding.symmetric(horizontal=8, vertical=3),
            bgcolor=SURFACE_RAISED, border=ft.Border.all(1, BORDER), border_radius=14,
        )
        page.controls.clear()
        page.add(ft.Row([
            sidebar,
            ft.Column([
                ft.Container(
                    ft.Row([
                        compact_menu if compact else ft.Container(),
                        search_box,
                        ft.Row([
                            ft.IconButton(
                                ft.Icons.LIGHT_MODE if state["theme"] == "DARK"
                                else ft.Icons.DARK_MODE,
                                tooltip="Switch theme", on_click=toggle_theme,
                            ),
                            notification_button,
                            pill(state["user"]["role"].title(), BLUE_LIGHT),
                            ft.Container(
                                content=profile_avatar(state["profile"], 40),
                                on_click=lambda _: navigate("Profile"),
                                border_radius=24,
                            ),
                        ], spacing=8),
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    bgcolor=SURFACE,
                    border=ft.Border.only(bottom=ft.BorderSide(1, BORDER)),
                    padding=ft.Padding.symmetric(horizontal=14 if compact else 28, vertical=12),
                ),
                ft.Container(content=content, padding=14 if compact else 28, expand=True),
            ], spacing=0, expand=True),
        ], spacing=0, expand=True))
        page.update()

    def logout(_=None):
        try:
            fetch("auth/logout", "POST", {})
        except Exception:
            notify("You were signed out locally; the server could not be reached.")
        api.token = None
        page.session.store.remove("job_connects_token")
        state.update({"user": None, "profile": None})
        render()

    def start():
        preferred_theme = page.session.store.get("job_connects_theme")
        if preferred_theme in ("LIGHT", "DARK"):
            apply_theme(preferred_theme)
        token = page.session.store.get("job_connects_token")
        if token:
            api.token = token
            try:
                session = fetch("auth/session")
                state["user"], state["profile"] = session["user"], session["profile"]
                render()
                return
            except Exception:
                page.session.store.remove("job_connects_token")
                api.token = None
        show_login()

    start()
    page.on_resize = lambda _: render()


if __name__ == "__main__":
    ft.run(main, host="127.0.0.1", port=8550, view=ft.AppView.WEB_BROWSER)
