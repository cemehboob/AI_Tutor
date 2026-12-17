"""English and Urdu localization helpers."""

from __future__ import annotations

TRANSLATIONS: dict[str, dict[str, str]] = {
    "app_title": {"en": "AI Tutor", "ur": "اے آئی ٹیوٹر"},
    "app_tagline": {
        "en": "Free Bilingual Self-Learning Platform (English & Urdu)",
        "ur": "مفت دو لسانی خود تعلیمی پلیٹ فارم (انگریزی اور اردو)",
    },
    "nav_welcome": {"en": "Welcome", "ur": "خوش آمدید"},
    "nav_dashboard": {"en": "Dashboard", "ur": "ڈیش بورڈ"},
    "nav_onboarding": {"en": "Onboarding & Profile", "ur": "تعارف اور پروفائل"},
    "nav_subjects": {"en": "Subjects & Lessons", "ur": "مضامین اور اسباق"},
    "nav_diagnostic": {"en": "Diagnostic Assessment", "ur": "تشخیصی جائزہ"},
    "nav_plan": {"en": "Learning Plan", "ur": "تعلیمی منصوبہ"},
    "nav_tutor": {"en": "AI Tutor", "ur": "اے آئی استاد"},
    "nav_assessments": {"en": "Practice & Quizzes", "ur": "مشق اور کوئز"},
    "nav_progress": {"en": "Progress & History", "ur": "پیشرفت اور ریکارڈ"},
    "nav_knowledge_map": {"en": "Knowledge & Skills Map", "ur": "علم اور مہارتوں کا نقشہ"},
    "nav_mentor": {"en": "AI Learning Mentor", "ur": "اے آئی تعلیمی رہنما"},
    "nav_admin": {"en": "Admin Curriculum Panel", "ur": "ایڈمن نصاب پینل"},
    "login": {"en": "Log In", "ur": "لاگ ان"},
    "signup": {"en": "Sign Up", "ur": "رجسٹر کریں"},
    "logout": {"en": "Log Out", "ur": "لاگ آؤٹ"},
    "guest_mode": {"en": "Continue as Guest", "ur": "بطور مہمان جاری رکھیں"},
    "student_led": {"en": "Student-Led Learning", "ur": "طالب علم کی رہنمائی میں تعلیم"},
    "ai_led": {"en": "AI-Led Learning", "ur": "اے آئی کی رہنمائی میں تعلیم"},
    "privacy_notice": {
        "en": "Privacy & Safety: We collect only learning preferences needed to guide your study. Your private learning records are never shared with other learners.",
        "ur": "رازداری اور تحفظ: ہم صرف آپ کی تعلیم کے لیے ضروری معلومات محفوظ کرتے ہیں۔ آپ کا ذاتی تعلیمی ریکارڈ کسی دوسرے طالب علم کے ساتھ شیئر نہیں کیا جاتا۔",
    },
    "guest_banner": {
        "en": "Guest Mode: You can explore published lessons and try practice quizzes, but progress is not saved permanently. Sign up to save your learning plan and mastery.",
        "ur": "مہمان موڈ: آپ شائع شدہ اسباق پڑھ سکتے ہیں اور مشق کر سکتے ہیں، لیکن آپ کی پیشرفت مستقل طور پر محفوظ نہیں ہوگی۔ ریکارڈ محفوظ کرنے کے لیے اکاؤنٹ بنائیں۔",
    },
    "advisory_warning": {
        "en": "Advisory AI Feedback: This open-ended feedback is generated to help you improve and may be imperfect. It is not an official grade and never changes objective scores.",
        "ur": "مشورتی اے آئی رائے: یہ رائے آپ کی بہتری کے لیے ہے اور اس میں غلطی ہو سکتی ہے۔ یہ سرکاری نمبر نہیں ہے اور معروضی نمبروں کو تبدیل نہیں کرتی۔",
    },
    "status_not_started": {"en": "Not Started", "ur": "شروع نہیں کیا گیا"},
    "status_current": {"en": "Current", "ur": "جاری"},
    "status_developing": {"en": "Developing", "ur": "بہتری کی طرف"},
    "status_needs_revision": {"en": "Needs Revision", "ur": "دہرائی کی ضرورت"},
    "status_mastered": {"en": "Mastered", "ur": "مہارت حاصل"},
}


URDU_SCRIPT_SUBJECTS = {"urdu", "pakistan_studies", "islamiat"}


def subject_content_lang(subject_id: str | None, ui_lang: str = "en") -> str:
    """Urdu, Pakistan Studies, and Islamiat always render in Urdu script (RTL);
    other subjects follow the learner's UI language (English by default)."""
    if subject_id in URDU_SCRIPT_SUBJECTS:
        return "ur"
    return "en" if ui_lang != "ur" else "ur"


def is_rtl_subject(subject_id: str | None, ui_lang: str = "en") -> bool:
    return subject_content_lang(subject_id, ui_lang) == "ur"


def t(key: str, lang: str = "en") -> str:
    entry = TRANSLATIONS.get(key)
    if not entry:
        return key
    return entry.get(lang, entry.get("en", key))


def pick_lang(obj: dict, field_prefix: str, lang: str = "en") -> str:
    """Pick '<prefix>_ur' or '<prefix>_en' from a bilingual dictionary."""
    preferred = f"{field_prefix}_ur" if lang == "ur" else f"{field_prefix}_en"
    fallback = f"{field_prefix}_en"
    return str(obj.get(preferred) or obj.get(fallback) or "")
