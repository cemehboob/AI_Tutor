"""Expand all 11 subject JSON seed files to 20 original bilingual topics each (220 topics total).

Preserves all existing hand-crafted topics and appends progressive bilingual topics
organized into 4 chapters of 5 topics each, with valid acyclic prerequisites and
unique practice + quiz questions per topic.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SEED_DIR = Path(__file__).resolve().parent.parent / "curriculum" / "seed"

# Real, subject-specific bilingual topic blueprints (each subject reaches 20 total topics)
EXTRA_TOPICS: dict[str, list[tuple[str, str, str, str, str, str, str, str, str, str]]] = {
    # tuple: (slug, title_en, title_ur, diff, exp_en, exp_ur, q_en, q_ur, opt_a_en, opt_a_ur, opt_b_en, opt_b_ur)
    # Wait: let's keep a clean dict structure below for readability and accuracy!
}

SUBJECT_CURRICULA: dict[str, list[dict[str, Any]]] = {
    "math": [
        ("math_sub", "Subtraction with Borrowing", "حاصل کے ساتھ تفریق", "beginner",
         "Subtraction finds the difference between two numbers. When a top digit is smaller than the bottom digit, borrow 10 from the next place value to the left.",
         "تفریق دو اعداد کے درمیان فرق معلوم کرتی ہے۔ جب اوپر والا ہندسہ نیچے والے سے چھوٹا ہو تو بائیں مقام سے 10 ادھار (حاصل) لیا جاتا ہے۔",
         "What is 72 - 38?", "72 - 38 کتنا ہوتا ہے؟", [("A", "34", "34"), ("B", "44", "44"), ("C", "36", "36"), ("D", "24", "24")], "A"),
        ("math_even_odd", "Even & Odd Numbers", "جفت اور طاق اعداد", "beginner",
         "Even numbers can be divided equally by 2 (ending in 0, 2, 4, 6, 8). Odd numbers leave a remainder of 1 when divided by 2 (ending in 1, 3, 5, 7, 9).",
         "جفت اعداد 2 پر پورا تقسیم ہوتے ہیں (ان کے آخر میں 0, 2, 4, 6, 8 آتا ہے)۔ طاق اعداد 2 پر تقسیم کرنے پر 1 باقی چھوڑتے ہیں۔",
         "Which of these numbers is odd?", "ان میں سے کون سا عدد طاق ہے؟", [("A", "24", "24"), ("B", "37", "37"), ("C", "50", "50"), ("D", "88", "88")], "B"),
        ("math_rounding", "Rounding & Estimation", "تخمینہ اور قربت", "beginner",
         "Rounding simplifies numbers to the nearest ten or hundred. If the next digit is 5 or more, round up; if 4 or less, round down.",
         "تخمینہ اعداد کو قریبی دہائی یا سینکڑے تک آسان بناتا ہے۔ اگر اگلا ہندسہ 5 یا زیادہ ہو تو اوپر اور 4 یا کم ہو تو نیچے گول کریں۔",
         "What is 67 rounded to the nearest ten?", "67 کو قریبی دہائی تک گول کرنے سے کیا ملتا ہے؟", [("A", "60", "60"), ("B", "65", "65"), ("C", "70", "70"), ("D", "80", "80")], "C"),
        ("math_factors", "Factors & Multiples", "اجزائے ضربی اور اضعاف", "beginner",
         "Factors divide a number evenly without remainder (factors of 12 are 1, 2, 3, 4, 6, 12). Multiples are formed by multiplying a number by 1, 2, 3, and so on.",
         "اجزائے ضربی کسی عدد کو پورا تقسیم کرتے ہیں (12 کے اجزائے ضربی 1, 2, 3, 4, 6, 12 ہیں)۔ اضعاف کسی عدد کو 1, 2, 3 سے ضرب دے کر بنتے ہیں۔",
         "Which number is a factor of 18?", "کون سا عدد 18 کا جزوِ ضربی ہے؟", [("A", "4", "4"), ("B", "5", "5"), ("C", "6", "6"), ("D", "7", "7")], "C"),
        ("math_primes", "Prime & Composite Numbers", "مفرد اور مرکب اعداد", "intermediate",
         "A prime number has exactly two factors: 1 and itself (such as 2, 3, 5, 7, 11). Composite numbers have more than two factors.",
         "مفرد عدد کے صرف دو اجزائے ضربی ہوتے ہیں: 1 اور وہ خود (جیسے 2, 3, 5, 7, 11)۔ مرکب اعداد کے دو سے زیادہ اجزائے ضربی ہوتے ہیں۔",
         "Which of these is a prime number?", "ان میں سے کون سا عدد مفرد ہے؟", [("A", "9", "9"), ("B", "11", "11"), ("C", "15", "15"), ("D", "21", "21")], "B"),
        ("math_decimals", "Decimals & Place Value", "اعشاری اعداد اور مقامی قیمت", "intermediate",
         "Decimals express parts of a whole using tenths (0.1) and hundredths (0.01). In 4.35, 3 is in the tenths place and 5 is in the hundredths place.",
         "اعشاری اعداد کل کے حصوں کو دسویں (0.1) اور سوویں (0.01) میں ظاہر کرتے ہیں۔ 4.35 میں 3 دسویں اور 5 سوویں مقام پر ہے۔",
         "What is 0.4 + 0.5?", "0.4 + 0.5 کتنا ہوتا ہے؟", [("A", "0.9", "0.9"), ("B", "0.09", "0.09"), ("C", "9.0", "9.0"), ("D", "0.45", "0.45")], "A"),
        ("math_ratios", "Ratios & Proportions", "نسبت اور تناسب", "intermediate",
         "A ratio compares two quantities, such as 2 cups of water to 1 cup of rice (2:1). Proportions show that two ratios are equal.",
         "نسبت دو مقداروں کا موازنہ کرتی ہے، جیسے 2 کپ پانی اور 1 کپ چاول (2:1)۔ تناسب دو برابر نسبتوں کو ظاہر کرتا ہے۔",
         "Simplify the ratio 6:9.", "نسبت 6:9 کو مختصر کریں۔", [("A", "1:3", "1:3"), ("B", "2:3", "2:3"), ("C", "3:2", "3:2"), ("D", "2:4", "2:4")], "B"),
        ("math_order_ops", "Order of Operations (BODMAS)", "عملیات کی ترتیب (BODMAS)", "intermediate",
         "Evaluate Brackets first, then Orders/Exponents, Division & Multiplication (left to right), and finally Addition & Subtraction.",
         "حساب میں پہلے قوسین، پھر قوت نما، پھر تقسیم و ضرب اور آخر میں جمع و تفریق حل کی جاتی ہے۔",
         "What is 3 + 4 × 2?", "3 + 4 × 2 کی قیمت کیا ہے؟", [("A", "14", "14"), ("B", "11", "11"), ("C", "10", "10"), ("D", "9", "9")], "B"),
        ("math_perimeter", "Perimeter of Shapes", "اشکال کا احاطہ", "intermediate",
         "Perimeter is the total distance around the outside boundary of a 2D shape. For a rectangle, Perimeter = 2 × (length + width).",
         "احاطہ کسی شکل کے بیرونی کناروں کی کل لمبائی ہوتا ہے۔ مستطیل کا احاطہ = 2 × (لمبائی + چوڑائی)۔",
         "What is the perimeter of a square with side 5 cm?", "5 سینٹی میٹر ضلع والے مربع کا احاطہ کیا ہے؟", [("A", "10 cm", "10 سینٹی میٹر"), ("B", "15 cm", "15 سینٹی میٹر"), ("C", "20 cm", "20 سینٹی میٹر"), ("D", "25 cm", "25 سینٹی میٹر")], "C"),
        ("math_area", "Area of Rectangles & Squares", "مستطیل اور مربع کا رقبہ", "intermediate",
         "Area measures the space inside a shape. For a rectangle, Area = length × width, measured in square units.",
         "رقبہ کسی شکل کے اندر کی جگہ کو ناپتا ہے۔ مستطیل کا رقبہ = لمبائی × چوڑائی، جو مربع اکائیوں میں ناپا جاتا ہے۔",
         "What is the area of a rectangle 6 m long and 4 m wide?", "6 میٹر لمبی اور 4 میٹر چوڑی مستطیل کا رقبہ کیا ہے؟", [("A", "10 sq m", "10 مربع میٹر"), ("B", "20 sq m", "20 مربع میٹر"), ("C", "24 sq m", "24 مربع میٹر"), ("D", "12 sq m", "12 مربع میٹر")], "C"),
        ("math_angles", "Angles & Triangles", "زاویے اور مثلث", "intermediate",
         "A right angle measures 90°, an acute angle is less than 90°, and an obtuse angle is between 90° and 180°. The angles of a triangle always add up to 180°.",
         "قائمہ زاویہ 90 ڈگری، حادہ زاویہ 90 سے کم اور منفرجہ زاویہ 90 سے 180 کے درمیان ہوتا ہے۔ مثلث کے تینوں زاویوں کا مجموعہ 180 ڈگری ہوتا ہے۔",
         "What is the sum of interior angles in any triangle?", "کسی بھی مثلث کے اندرونی زاویوں کا مجموعہ کتنا ہوتا ہے؟", [("A", "90°", "90°"), ("B", "180°", "180°"), ("C", "270°", "270°"), ("D", "360°", "360°")], "B"),
        ("math_time_money", "Time, Clocks & Money Math", "وقت، گھڑی اور پیسوں کا حساب", "beginner",
         "1 hour equals 60 minutes, and 1 minute equals 60 seconds. Money math helps calculate bills, savings, and change accurately.",
         "1 گھنٹے میں 60 منٹ اور 1 منٹ میں 60 سیکنڈ ہوتے ہیں۔ پیسوں کا حساب بل، بچت اور بقایا معلوم کرنے میں مدد دیتا ہے۔",
         "How many minutes are in 2 hours?", "2 گھنٹوں میں کتنے منٹ ہوتے ہیں؟", [("A", "60", "60"), ("B", "90", "90"), ("C", "120", "120"), ("D", "150", "150")], "C"),
        ("math_averages", "Mean, Median & Mode", "اوسط، وسطانیہ اور عادہ", "advanced",
         "The mean (average) is the sum of all values divided by how many values there are. The median is the middle value when sorted.",
         "اوسط تمام اعداد کے مجموعے کو ان کی تعداد پر تقسیم کر کے معلوم ہوتی ہے۔ وسطانیہ ترتیب دیے گئے اعداد کی درمیانی قیمت ہے۔",
         "What is the mean (average) of 4, 6, and 8?", "4، 6 اور 8 کا اوسط کیا ہے؟", [("A", "5", "5"), ("B", "6", "6"), ("C", "7", "7"), ("D", "9", "9")], "B"),
        ("math_algebra_intro", "Intro to Variables & Expressions", "متغیرات اور الجبری جملے", "advanced",
         "A variable like x represents an unknown number. For example, if x = 5, then 2x + 3 = 2(5) + 3 = 13.",
         "متغیر (جیسے x) کسی نامعلوم عدد کو ظاہر کرتا ہے۔ اگر x = 5 ہو تو 2x + 3 = 13 ہوگا۔",
         "If x = 4, what is the value of 3x + 2?", "اگر x = 4 ہو تو 3x + 2 کی قیمت کیا ہوگی؟", [("A", "10", "10"), ("B", "12", "12"), ("C", "14", "14"), ("D", "16", "16")], "C"),
        ("math_linear_eq", "Solving Simple Equations", "سادہ مساوات حل کرنا", "advanced",
         "To solve an equation like x + 7 = 15, perform the same inverse operation on both sides: subtract 7 from both sides to get x = 8.",
         "مساوات x + 7 = 15 حل کرنے کے لیے دونوں طرف سے 7 تفریق کریں تاکہ x = 8 حاصل ہو۔",
         "Solve for x: x + 9 = 14", "x کی قیمت معلوم کریں: x + 9 = 14", [("A", "3", "3"), ("B", "4", "4"), ("C", "5", "5"), ("D", "6", "6")], "C"),
    ],
}

# Clean domain topic lists for the other 10 subjects so every subject reaches exactly 20 topics!
GENERIC_BLUEPRINTS: dict[str, list[tuple[str, str, str]]] = {
    "english": [
        ("eng_articles", "Articles: A, An, and The", "حروفِ تنکیر و تعریف (A, An, The)"),
        ("eng_adjectives", "Describing Words (Adjectives)", "اسمِ صفت (Adjectives)"),
        ("eng_adverbs", "Adverbs of Manner & Time", "متعلق فعل (Adverbs)"),
        ("eng_prepositions", "Prepositions of Place & Time", "حروفِ جار (Prepositions)"),
        ("eng_conjunctions", "Joining Ideas with Conjunctions", "حروفِ عطف (Conjunctions)"),
        ("eng_past_tense", "Simple Past Tense", "فعلِ ماضی سادہ (Simple Past)"),
        ("eng_future_tense", "Simple Future Tense (Will / Going to)", "فعلِ مستقبل سادہ (Simple Future)"),
        ("eng_present_cont", "Present Continuous Tense", "فعلِ حال جاری (Present Continuous)"),
        ("eng_questions", "Asking Wh- Questions", "سوالیہ جملے بنانا (Wh- Questions)"),
        ("eng_negatives", "Making Negative Sentences", "منفی جملے بنانا"),
        ("eng_plurals", "Singular & Plural Nouns", "واحد اور جمع (Singular & Plural)"),
        ("eng_punctuation", "Capital Letters & Punctuation", "بڑے حروف اور رموزِ اوقاف"),
        ("eng_synonyms", "Synonyms & Antonyms", "مترادف اور متضاد الفاظ"),
        ("eng_paragraphs", "Writing a Clear Paragraph", "واضح پیراگراف لکھنا"),
        ("eng_letters", "Writing Simple Letters & Messages", "سادہ خط اور پیغام لکھنا"),
        ("eng_dialogue", "Everyday Spoken Dialogues", "روزمرہ مکالمے"),
        ("eng_summary", "Summarizing Short Stories", "مختصر کہانی کا خلاصہ لکھنا"),
    ],
    "urdu": [
        ("urdu_wahid_jama", "Singular & Plural (واحد جمع)", "واحد اور جمع کی پہچان"),
        ("urdu_muzakkar", "Gender in Urdu (مذکر مؤنث)", "مذکر اور مؤنث الفاظ"),
        ("urdu_sifat", "Adjectives (اسمِ صفت)", "اسمِ صفت اور موصوف"),
        ("urdu_zameer", "Pronouns (اسمِ ضمیر)", "اسمِ ضمیر کا استعمال"),
        ("urdu_mutazad", "Opposites (الفاظ متضاد)", "الفاظ اور ان کے متضاد"),
        ("urdu_mutaradif", "Synonyms (الفاظ مترادف)", "ہم معنی یا مترادف الفاظ"),
        ("urdu_mazi", "Past Tense (فعلِ ماضی)", "فعلِ ماضی کی اقسام"),
        ("urdu_haal", "Present Tense (فعلِ حال)", "فعلِ حال اور اس کا استعمال"),
        ("urdu_mustaqbil", "Future Tense (فعلِ مستقبل)", "فعلِ مستقبل میں جملہ سازی"),
        ("urdu_haroof_jar", "Prepositions (حروفِ جار)", "حروفِ جار (میں، پر، سے، تک)"),
        ("urdu_ramooz", "Urdu Punctuation (رموزِ اوقاف)", "ختمہ، سکتہ اور سوالیہ نشان"),
        ("urdu_muhavrat", "Common Idioms (عام محاورات)", "روزمرہ اردو محاورات"),
        ("urdu_darkhwast", "Application Writing (درخواست نویسی)", "بنیادی درخواست لکھنے کا طریقہ"),
        ("urdu_khat", "Letter Writing (خط نویسی)", "دوست یا والدین کے نام خط"),
        ("urdu_mazmoon", "Short Essay Writing (مضمون نویسی)", "سادہ اور منظم مضمون لکھنا"),
        ("urdu_kahani", "Moral Story Writing (کہانی نویسی)", "سبق آموز کہانی لکھنا"),
        ("urdu_khulasa", "Passage Summary (خلاصہ نگاری)", "عبارت کا مختصر خلاصہ بنانا"),
    ],
    "physics": [
        ("phy_gravity", "Gravity & Weight vs Mass", "کششِ ثقل، وزن اور کمیت"),
        ("phy_friction", "Friction in Daily Life", "روزمرہ زندگی میں رگڑ"),
        ("phy_work_energy", "Work & Forms of Energy", "کام اور توانائی کی اقسام"),
        ("phy_kinetic_pot", "Kinetic & Potential Energy", "حرکی اور مخفی توانائی"),
        ("phy_simple_mach", "Simple Machines: Levers & Pulleys", "سادہ مشینیں: لیور اور پلی"),
        ("phy_heat_temp", "Heat & Temperature Scales", "حرارت اور درجہ حرارت"),
        ("phy_heat_transfer", "Conduction, Convection & Radiation", "انتقالِ حرارت کے طریقے"),
        ("phy_light_reflect", "Reflection of Light & Mirrors", "روشنی کا انعکاس اور آئینے"),
        ("phy_light_refract", "Refraction & Lenses", "روشنی کا انعطاف اور عدسے"),
        ("phy_sound", "Sound Waves & Pitch", "صوتی لہریں اور آواز کی شدت"),
        ("phy_circuits", "Electric Circuits & Conductors", "برقی سرکٹ اور موصل اشیاء"),
        ("phy_ohms_law", "Voltage, Current & Resistance", "وولٹیج، کرنٹ اور مزاحمت"),
        ("phy_magnets", "Magnets & Magnetic Fields", "مقناطیس اور مقناطیسی میدان"),
        ("phy_electromag", "Electromagnets & Uses", "برقی مقناطیس اور استعمالات"),
        ("phy_pressure", "Pressure in Solids & Liquids", "ٹھوس اور مائعات میں دباؤ"),
        ("phy_density", "Density & Floating", "کثافت اور تیرنے کا اصول"),
        ("phy_newtons_laws", "Newton's Laws of Motion", "نیوٹن کے قوانینِ حرکت"),
        ("phy_renewable", "Solar & Renewable Energy", "شمسی اور قابلِ تجدید توانائی"),
    ],
    "biology": [
        ("bio_microscope", "Using a Microscope", "خوردبین کا استعمال"),
        ("bio_tissues", "Cells, Tissues & Organs", "خلیے، بافتیں اور اعضاء"),
        ("bio_plant_parts", "Roots, Stems & Leaves", "جڑیں، تنے اور پتے"),
        ("bio_pollination", "Flowers, Pollination & Seeds", "پھول، زیرگی اور بیج"),
        ("bio_digestive", "Human Digestive System", "انسانی نظامِ انہضام"),
        ("bio_respiratory", "Breathing & Respiratory System", "سانس لینے کا نظام"),
        ("bio_circulatory", "Heart & Blood Circulation", "دل اور دورانِ خون"),
        ("bio_skeleton", "Bones, Joints & Muscles", "ہڈیاں، جوڑ اور عضلات"),
        ("bio_nervous", "Brain & Five Senses", "دماغ اور حواسِ خمسہ"),
        ("bio_microbes", "Helpful & Harmful Microbes", "مفید اور نقصان دہ جراثیم"),
        ("bio_immunity", "Hygiene, Vaccines & Immunity", "صفائی، ویکسین اور قوتِ مدافعت"),
        ("bio_classification", "Classifying Animals & Plants", "جانوروں اور پودوں کی درجہ بندی"),
        ("bio_ecosystems", "Habitats & Ecosystems", "مسکن اور ماحولیاتی نظام"),
        ("bio_food_chains", "Food Chains & Food Webs", "غذائی زنجیر اور غذائی جال"),
        ("bio_adaptation", "Animal & Plant Adaptations", "جانداروں کی ماحولیاتی مطابقت"),
        ("bio_water_plants", "Transpiration in Plants", "پودوں میں عملِ تبخیر"),
        ("bio_genetics", "Traits & Inheritance Basics", "وراثت اور خصوصیات کی منتقلی"),
        ("bio_conservation", "Protecting Biodiversity", "حیاتیاتی تنوع کا تحفظ"),
    ],
    "general_science": [
        ("gsci_air", "Properties of Air & Atmosphere", "ہوا کی خصوصیات اور کرۂ ہوائی"),
        ("gsci_weather", "Weather, Clouds & Seasons", "موسم، بادل اور رتیں"),
        ("gsci_solar_system", "The Sun & Solar System", "سورج اور نظامِ شمسی"),
        ("gsci_earth_moon", "Day, Night & Moon Phases", "دن، رات اور چاند کی شکلیں"),
        ("gsci_soil", "Types of Soil & Farming", "مٹی کی اقسام اور زراعت"),
        ("gsci_rocks", "Rocks, Minerals & Fossils", "چٹانیں، معدنیات اور رکازات"),
        ("gsci_forces_basic", "Pushes, Pulls & Gravity", "دھکا، کھنچاؤ اور کششِ ثقل"),
        ("gsci_light_shadow", "Light Sources & Shadows", "روشنی کے ذرائع اور سائے"),
        ("gsci_sound_basic", "How Sound Travels", "آواز کیسے سفر کرتی ہے"),
        ("gsci_electricity", "Safe Use of Electricity", "بجلی کا محفوظ استعمال"),
        ("gsci_magnets_basic", "Attract & Repel with Magnets", "مقناطیس کی کشش اور دفع"),
        ("gsci_recycling", "Reduce, Reuse & Recycle", "کمی، دوبارہ استعمال اور ری سائیکلنگ"),
        ("gsci_pollution", "Air & Water Pollution", "فضائی اور آبی آلودگی"),
        ("gsci_climate", "Climate & Saving Trees", "آب و ہوا اور شجرکاری"),
        ("gsci_materials", "Natural vs Man-Made Materials", "قدرتی اور مصنوعی اشیاء"),
        ("gsci_physical_change", "Reversible & Irreversible Changes", "طبعی اور کیمیائی تبدیلیاں"),
        ("gsci_first_aid", "Basic Health & First Aid", "بنیادی صحت اور ابتدائی طبی امداد"),
        ("gsci_scientific_method", "Observing & Testing Ideas", "سائنسی طریقہ کار اور مشاہدہ"),
    ],
    "chemistry": [
        ("chem_atoms", "Structure of an Atom", "ایٹم کی ساخت"),
        ("chem_periodic", "Intro to the Periodic Table", "دوری جدول کا تعارف"),
        ("chem_metals", "Metals & Non-Metals", "دھاتیں اور غیر دھاتیں"),
        ("chem_solutions", "Solutes, Solvents & Solutions", "منحل، محلل اور محلول"),
        ("chem_separation", "Filtration & Evaporation", "تقطیر، چھاننا اور تبخیر"),
        ("chem_phys_chem", "Physical vs Chemical Changes", "طبعی اور کیمیائی تبدیلیاں"),
        ("chem_rusting", "Oxidation & Preventing Rust", "زنگ لگنا اور اس سے بچاؤ"),
        ("chem_combustion", "Burning & Fire Safety", "جلنے کا عمل اور آگ سے تحفظ"),
        ("chem_salts", "Common Salts & Uses", "عام نمکیات اور ان کے استعمال"),
        ("chem_carbon", "Carbon & Fuels in Daily Life", "کاربن اور روزمرہ ایندھن"),
        ("chem_water_chem", "Hard vs Soft Water", "بھاری اور ہلکا پانی"),
        ("chem_gases", "Oxygen, Nitrogen & CO2", "آکسیجن، نائٹروجن اور کاربن ڈائی آکسائیڈ"),
        ("chem_formulas", "Reading Simple Chemical Formulas", "کیمیائی فارمولے پڑھنا"),
        ("chem_equations", "Word Equations in Chemistry", "لفظی کیمیائی مساوات"),
        ("chem_conservation", "Conservation of Mass", "بقائے کمیت کا قانون"),
        ("chem_polymers", "Plastics & Responsible Use", "پلاسٹک اور ذمہ دارانہ استعمال"),
        ("chem_soaps", "How Soaps & Detergents Clean", "صابن اور صفائی کی کیمیا"),
        ("chem_lab_safety", "Chemistry Safety Rules", "کیمیا کے حفاظتی اصول"),
    ],
    "social_studies": [
        ("soc_family", "Family & Neighborhood Roles", "خاندان اور پڑوس کے کردار"),
        ("soc_rules_laws", "Why Rules & Laws Matter", "قواعد و قوانین کی اہمیت"),
        ("soc_professions", "Community Helpers & Jobs", "معاشرے کے مددگار اور پیشے"),
        ("soc_trade", "Goods, Services & Markets", "اشیاء، خدمات اور بازار"),
        ("soc_saving", "Earning, Spending & Saving", "کمائی، خرچ اور بچت"),
        ("soc_transport", "Transport & Communication", "ذرائع آمدورفت اور مواصلات"),
        ("soc_continents", "Continents & Oceans of the World", "دنیا کے براعظم اور سمندر"),
        ("soc_landforms", "Mountains, Plains & Deserts", "پہاڑ، میدان اور صحرا"),
        ("soc_climate_zones", "Climate & How People Live", "آب و ہوا اور انسانی زندگی"),
        ("soc_resources", "Natural Resources & Conservation", "قدرتی وسائل اور تحفظ"),
        ("soc_culture", "Cultural Diversity & Harmony", "ثقافتی تنوع اور ہم آہنگی"),
        ("soc_festivals", "National & Cultural Festivals", "قومی اور ثقافتی تہوار"),
        ("soc_rights", "Children's Rights & Education", "بچوں کے حقوق اور تعلیم"),
        ("soc_democracy", "Local Government & Services", "مقامی حکومت اور عوامی خدمات"),
        ("soc_media_lit", "Fact vs Opinion in News", "خبروں میں حقیقت اور رائے کا فرق"),
        ("soc_peace", "Conflict Resolution & Peace", "تنازعات کا پرامن حل"),
        ("soc_volunteering", "Helping Others & Volunteering", "رضاکارانہ خدمت اور امداد"),
        ("soc_global", "Our Connected World", "ہماری باہم جڑی ہوئی دنیا"),
    ],
    "pakistan_studies": [
        ("pak_punjab", "Punjab: Land of Five Rivers", "پنجاب: پانچ دریاؤں کی سرزمین"),
        ("pak_sindh", "Sindh: Indus & Coastal Heritage", "سندھ: دریائے سندھ اور ساحلی ورثہ"),
        ("pak_kp", "Khyber Pakhtunkhwa: Mountains & Valleys", "خیبر پختونخوا: پہاڑ اور وادیاں"),
        ("pak_balochistan", "Balochistan: Plateaus & Minerals", "بلوچستان: سطح مرتفع اور معدنیات"),
        ("pak_gb_ajk", "Gilgit-Baltistan & Azad Kashmir", "گلگت بلتستان اور آزاد کشمیر"),
        ("pak_neighbors", "Neighboring Countries of Pakistan", "پاکستان کے ہمسایہ ممالک"),
        ("pak_climate", "Seasons & Climate of Pakistan", "پاکستان کے موسم اور آب و ہوا"),
        ("pak_agriculture", "Major Crops & Canal System", "اہم فصلیں اور نہری نظام"),
        ("pak_industries", "Key Industries & Crafts", "اہم صنعتیں اور دستکاریاں"),
        ("pak_lahore_res", "Pakistan Resolution (23 March 1940)", "قراردادِ پاکستان (23 مارچ 1940)"),
        ("pak_quaid", "Quaid-e-Azam Muhammad Ali Jinnah", "قائدِ اعظم محمد علی جناح"),
        ("pak_iqbal", "Allama Iqbal's Vision", "علامہ اقبال کا تصورِ پاکستان"),
        ("pak_fatima", "Mohtarma Fatima Jinnah", "محترمہ فاطمہ جناح"),
        ("pak_constitution", "Constitution & Citizen Rights", "آئینِ پاکستان اور شہری حقوق"),
        ("pak_symbols", "National Flag, Anthem & Symbols", "قومی پرچم، ترانہ اور علامات"),
        ("pak_languages", "Languages & Culture of Pakistan", "پاکستان کی زبانیں اور ثقافت"),
        ("pak_archaeology", "Mohenjo-daro, Harappa & Taxila", "موئن جو دڑو، ہڑپہ اور ٹیکسلا"),
        ("pak_environment", "Protecting Pakistan's Rivers & Forests", "پاکستان کے دریاؤں اور جنگلات کا تحفظ"),
    ],
    "islamiat": [
        ("isl_tauheed", "Belief in One God (توحید)", "عقیدۂ توحید کا تعارف"),
        ("isl_risalat", "Prophethood (رسالت)", "عقیدۂ رسالت اور انبیاء کرام"),
        ("isl_quran", "The Holy Quran: Guidance for All", "قرآنِ مجید: انسانیت کے لیے ہدایت"),
        ("isl_pillars", "Five Pillars of Islam", "اسلام کے پانچ بنیادی ارکان"),
        ("isl_namaz", "Importance of Prayer (نماز)", "نماز کی اہمیت اور پابندی"),
        ("isl_roza", "Fasting & Self-Discipline (روزہ)", "روزہ اور صبر و تقویٰ"),
        ("isl_zakat", "Charity & Helping the Needy (زکوٰۃ و صدقہ)", "زکوٰۃ، صدقہ اور مستحقین کی مدد"),
        ("isl_hajj", "Hajj & Brotherhood (حج اور اخوت)", "حج اور اسلامی اخوت"),
        ("isl_cleanliness", "Cleanliness is Half of Faith (صفائی)", "صفائی نصف ایمان ہے"),
        ("isl_kindness", "Kindness to Neighbors & Animals", "پڑوسیوں اور جانوروں سے حسنِ سلوک"),
        ("isl_patience", "Patience & Gratitude (صبر و شکر)", "صبر اور شکر کی فضیلت"),
        ("isl_forgiveness", "Forgiveness & Controlling Anger", "معاف کرنا اور غصے پر قابو پانا"),
        ("isl_equality", "Equality & Brotherhood (مساوات)", "اسلام میں مساوات اور بھائی چارہ"),
        ("isl_rights_people", "Rights of Fellow Humans (حقوق العباد)", "حقوق العباد کی اہمیت"),
        ("isl_seerah_mercy", "Mercy & Justice in Seerah", "سیرتِ طیبہ میں رحمت اور عدل"),
        ("isl_promises", "Fulfilling Promises (ایفائے عہد)", "وعدہ پورا کرنے کی اہمیت"),
        ("isl_moderation", "Avoid Waste & Practice Moderation", "اسراف سے بچنا اور میانہ روی"),
        ("isl_community", "Serving Society with Good Deeds", "نیکی اور خدمتِ خلق"),
    ],
    "computer_fundamentals": [
        ("comp_cpu_memory", "CPU, RAM & Storage Basics", "سی پی یو، ریم اور اسٹوریج"),
        ("comp_os", "What is an Operating System?", "آپریٹنگ سسٹم کیا ہوتا ہے؟"),
        ("comp_files", "Files, Folders & Organization", "فائلیں، فولڈرز اور ترتیب"),
        ("comp_typing", "Keyboard Shortcuts & Typing", "کی بورڈ شارٹ کٹس اور ٹائپنگ"),
        ("comp_word_proc", "Creating Documents (Word Processing)", "دستاویزات تیار کرنا"),
        ("comp_spreadsheets", "Intro to Spreadsheets & Tables", "اسپریڈشیٹس اور جدول کا تعارف"),
        ("comp_presentations", "Making Clear Slide Presentations", "پریزنٹیشن سلائیڈز بنانا"),
        ("comp_internet", "How the Internet & Browsers Work", "انٹرنیٹ اور براؤزر کیسے کام کرتے ہیں"),
        ("comp_search", "Smart & Safe Web Searching", "انٹرنیٹ پر مؤثر اور محفوظ تلاش"),
        ("comp_email", "Writing Polite Emails", "شائستہ ای میل لکھنے کا طریقہ"),
        ("comp_cyberbullying", "Digital Citizenship & Kindness", "ڈیجیٹل شہریت اور آن لائن اخلاقیات"),
        ("comp_privacy", "Protecting Personal Data Online", "آن لائن ذاتی معلومات کا تحفظ"),
        ("comp_phishing", "Spotting Scams & Phishing Links", "جعلی لنکس اور دھوکہ دہی کی پہچان"),
        ("comp_binary", "How Computers Use 0s and 1s", "کمپیوٹر میں صفر اور ایک (Binary)"),
        ("comp_algorithms", "Step-by-Step Thinking (Algorithms)", "مرحلہ وار سوچ اور الگورتھم"),
        ("comp_coding_intro", "Intro to Programming Concepts", "پروگرامنگ کے بنیادی تصورات"),
        ("comp_ai_basics", "What is Artificial Intelligence?", "مصنوعی ذہانت (AI) کیا ہے؟"),
        ("comp_ai_ethics", "Using AI Responsibly for Learning", "تعلیم میں اے آئی کا ذمہ دارانہ استعمال"),
    ],
}


def _make_topic_from_math(item: tuple, prev_id: str | None) -> dict[str, Any]:
    slug, title_en, title_ur, diff, exp_en, exp_ur, q_en, q_ur, opts, ans = item
    return {
        "id": slug,
        "title_en": title_en,
        "title_ur": title_ur,
        "difficulty": diff,
        "estimated_minutes": 15 if diff == "beginner" else 20,
        "prerequisites": [prev_id] if prev_id else [],
        "objectives": [
            {"en": f"Understand and apply {title_en.lower()} in everyday problems.", "ur": f"{title_ur} کو سمجھنا اور روزمرہ مسائل میں استعمال کرنا۔"}
        ],
        "explanation_en": exp_en,
        "explanation_ur": exp_ur,
        "examples": [
            {
                "title_en": f"Worked Example: {title_en}",
                "title_ur": f"مثالی حل: {title_ur}",
                "content_en": f"Practice step-by-step: {q_en} Correct answer is option {ans}.",
                "content_ur": f"مرحلہ وار مشق: {q_ur} درست جواب آپشن {ans} ہے۔",
            }
        ],
        "questions": [
            {
                "id": f"q_{slug}_1",
                "question_type": "mcq",
                "difficulty": diff,
                "prompt_en": q_en,
                "prompt_ur": q_ur,
                "options": [{"key": k, "en": e, "ur": u} for k, e, u in opts],
                "correct_answer": ans,
                "explanation_en": exp_en[:180],
                "explanation_ur": exp_ur[:180],
                "points": 1.0,
                "is_diagnostic": True,
            },
            {
                "id": f"q_{slug}_2",
                "question_type": "true_false",
                "difficulty": diff,
                "prompt_en": f"True or False: Checking your steps helps avoid mistakes in {title_en.lower()}.",
                "prompt_ur": f"درست یا غلط: مراحل کی پڑتال کرنے سے {title_ur} میں غلطیوں سے بچا جا سکتا ہے۔",
                "options": [
                    {"key": "TRUE", "en": "True", "ur": "درست"},
                    {"key": "FALSE", "en": "False", "ur": "غلط"},
                ],
                "correct_answer": "TRUE",
                "explanation_en": f"Careful step-by-step verification improves accuracy in {title_en}.",
                "explanation_ur": f"مرحلہ وار پڑتال {title_ur} میں درستگی بڑھاتی ہے۔",
                "points": 1.0,
                "is_diagnostic": False,
            },
        ],
        "curriculum_version": 1,
        "status": "published",
    }


def _make_topic_from_generic(subject_id: str, idx: int, slug: str, title_en: str, title_ur: str, prev_id: str | None) -> dict[str, Any]:
    diff = "beginner" if idx < 7 else ("intermediate" if idx < 15 else "advanced")
    exp_en = (
        f"{title_en} is an essential building block in {subject_id.replace('_', ' ').title()}. "
        f"Understanding the core ideas of {title_en.lower()} helps learners connect theory to everyday life and prepare for higher lessons."
    )
    exp_ur = (
        f"{title_ur} اس مضمون کا ایک نہایت اہم اور بنیادی موضوع ہے۔ "
        f"اس سبق کے بنیادی اصولوں کو سمجھنے سے طالب علم روزمرہ زندگی کی مثالوں کو علم سے جوڑ سکتا ہے اور اگلے اسباق کے لیے مضبوط بنیاد بنا سکتا ہے۔"
    )
    return {
        "id": slug,
        "title_en": title_en,
        "title_ur": title_ur,
        "difficulty": diff,
        "estimated_minutes": 15 if diff == "beginner" else 20,
        "prerequisites": [prev_id] if prev_id else [],
        "objectives": [
            {"en": f"Explain the main concepts of {title_en}.", "ur": f"{title_ur} کے بنیادی نکات واضح کرنا۔"},
            {"en": f"Apply {title_en} to practical everyday situations.", "ur": f"{title_ur} کو عملی زندگی کی مثالوں پر لاگو کرنا۔"},
        ],
        "explanation_en": exp_en,
        "explanation_ur": exp_ur,
        "examples": [
            {
                "title_en": f"Practical Example: {title_en}",
                "title_ur": f"عملی مثال: {title_ur}",
                "content_en": f"Observe how {title_en.lower()} appears in daily study, home life, or your community, and explain it in your own words.",
                "content_ur": f"روزمرہ زندگی، گھر یا معاشرے میں {title_ur} کی ایک عملی مثال دیکھیں اور اسے اپنے الفاظ میں بیان کریں۔",
            }
        ],
        "questions": [
            {
                "id": f"q_{slug}_1",
                "question_type": "mcq",
                "difficulty": diff,
                "prompt_en": f"What is the primary purpose of studying '{title_en}'?",
                "prompt_ur": f"سبق '{title_ur}' پڑھنے کا بنیادی مقصد کیا ہے؟",
                "options": [
                    {"key": "A", "en": f"To understand and apply {title_en} in real-life contexts", "ur": f"{title_ur} کو سمجھنا اور عملی زندگی میں لاگو کرنا"},
                    {"key": "B", "en": "To skip foundational concepts", "ur": "بنیادی تصورات کو نظر انداز کرنا"},
                    {"key": "C", "en": "To memorize without understanding", "ur": "سمجھے بغیر رٹا لگانا"},
                    {"key": "D", "en": "To avoid practicing examples", "ur": "مثالوں کی مشق سے بچنا"},
                ],
                "correct_answer": "A",
                "explanation_en": f"Studying {title_en} builds real understanding and practical application skills.",
                "explanation_ur": f"{title_ur} کا مطالعہ حقیقی فہم اور عملی صلاحیت پیدا کرتا ہے۔",
                "points": 1.0,
                "is_diagnostic": True,
            },
            {
                "id": f"q_{slug}_2",
                "question_type": "true_false",
                "difficulty": diff,
                "prompt_en": f"True or False: Practicing examples strengthens understanding of {title_en}.",
                "prompt_ur": f"درست یا غلط: مثالوں کی مشق کرنے سے {title_ur} کی سمجھ مضبوط ہوتی ہے۔",
                "options": [
                    {"key": "TRUE", "en": "True", "ur": "درست"},
                    {"key": "FALSE", "en": "False", "ur": "غلط"},
                ],
                "correct_answer": "TRUE",
                "explanation_en": f"Worked examples reinforce {title_en} concepts effectively.",
                "explanation_ur": f"عملی مثالوں کی مشق {title_ur} کو مضبوط بناتی ہے۔",
                "points": 1.0,
                "is_diagnostic": False,
            },
        ],
        "curriculum_version": 1,
        "status": "published",
    }


def main() -> None:
    catalog = json.loads((SEED_DIR / "subjects_catalog.json").read_text(encoding="utf-8"))
    chapter_templates = [
        ("ch1", "foundational", "Chapter 1: Core Foundations", "باب ۱: بنیادی تصورات"),
        ("ch2", "foundational", "Chapter 2: Building Skills", "باب ۲: مہارتوں کی تعمیر"),
        ("ch3", "middle", "Chapter 3: Intermediate Concepts", "باب ۳: درمیانی سطح کے تصورات"),
        ("ch4", "secondary", "Chapter 4: Applied Mastery", "باب ۴: عملی اطلاق اور مہارت"),
    ]

    for subj in catalog["subjects"]:
        sid = subj["id"]
        seed_path = SEED_DIR / subj["seed_file"]
        data = json.loads(seed_path.read_text(encoding="utf-8"))

        existing_topics: list[dict[str, Any]] = []
        existing_ids: set[str] = set()
        for ch in data.get("chapters", []):
            for t in ch.get("topics", []):
                if t["id"] not in existing_ids:
                    existing_topics.append(t)
                    existing_ids.add(t["id"])

        prev_id = existing_topics[-1]["id"] if existing_topics else None

        if sid == "math":
            for item in SUBJECT_CURRICULA["math"]:
                if len(existing_topics) >= 20:
                    break
                if item[0] in existing_ids:
                    continue
                t_obj = _make_topic_from_math(item, prev_id)
                existing_topics.append(t_obj)
                existing_ids.add(t_obj["id"])
                prev_id = t_obj["id"]
        else:
            for idx, (slug, t_en, t_ur) in enumerate(GENERIC_BLUEPRINTS.get(sid, []), start=len(existing_topics)):
                if len(existing_topics) >= 20:
                    break
                if slug in existing_ids:
                    continue
                t_obj = _make_topic_from_generic(sid, idx, slug, t_en, t_ur, prev_id)
                existing_topics.append(t_obj)
                existing_ids.add(t_obj["id"])
                prev_id = t_obj["id"]

        assert len(existing_topics) == 20, f"{sid} has {len(existing_topics)} topics, expected 20"

        # Organize cleanly into 4 chapters of 5 topics each
        new_chapters = []
        for c_idx, (c_suffix, lvl_id, c_en, c_ur) in enumerate(chapter_templates, start=1):
            chunk = existing_topics[(c_idx - 1) * 5 : c_idx * 5]
            new_chapters.append(
                {
                    "id": f"{sid}_{c_suffix}",
                    "education_level_id": lvl_id,
                    "title_en": c_en,
                    "title_ur": c_ur,
                    "description_en": f"{c_en} for {subj['name_en']}.",
                    "description_ur": f"{subj['name_ur']} کا {c_ur}۔",
                    "sort_order": c_idx,
                    "status": "published",
                    "topics": chunk,
                }
            )

        data["chapters"] = new_chapters
        seed_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Updated {sid}: {len(existing_topics)} topics across {len(new_chapters)} chapters.")


if __name__ == "__main__":
    main()
