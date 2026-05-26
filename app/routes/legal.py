from flask import Blueprint, render_template

legal_bp = Blueprint("legal", __name__)


@legal_bp.get("/faq")
def faq():
    faqs = [
        {
            "category": "General",
            "icon": "ti-info-circle",
            "questions": [
                {
                    "q": "What is EcoTrack and how does it work?",
                    "a": "EcoTrack uses AI to analyze your daily activities - travel, energy use, food choices - and calculates your carbon footprint in real time. It then gives you personalized recommendations to reduce your environmental impact.",
                },
                {
                    "q": "Is EcoTrack free to use?",
                    "a": "Yes. EcoTrack offers a free forever plan with core tracking features. Premium plans unlock advanced AI insights, unlimited history, and team collaboration features.",
                },
                {
                    "q": "Is my personal data private and secure?",
                    "a": "Your data is encrypted in transit and at rest using AES-256. We never sell your personal data to third parties. You can export or permanently delete everything at any time from your account settings.",
                },
                {
                    "q": "Which devices and browsers does EcoTrack support?",
                    "a": "EcoTrack works on all modern browsers (Chrome, Firefox, Safari, Edge) and is fully responsive on mobile and tablet devices.",
                },
            ],
        },
        {
            "category": "Carbon Tracking",
            "icon": "ti-leaf",
            "questions": [
                {
                    "q": "Which activities does EcoTrack measure?",
                    "a": "EcoTrack tracks transport (car, flights, public transit), home energy consumption, food and diet choices, shopping habits, and digital usage - all in one unified dashboard.",
                },
                {
                    "q": "How accurate are the carbon estimates?",
                    "a": "Estimates are based on internationally recognized emission factors from the IPCC and EPA. While exact figures vary by region, our AI models continuously improve accuracy as they learn your personal habits.",
                },
                {
                    "q": "Can I connect smart home or vehicle apps?",
                    "a": "Yes. EcoTrack integrates with Google Home, Tesla, Nest, and other smart devices via our Connections settings to automatically pull real usage data.",
                },
                {
                    "q": "How does EcoTrack calculate my flight emissions?",
                    "a": "We use flight distance, aircraft type, cabin class, and seat occupancy rate to calculate per-passenger CO2 equivalent emissions following the ICAO Carbon Emissions Calculator methodology.",
                },
            ],
        },
        {
            "category": "Account",
            "icon": "ti-user-circle",
            "questions": [
                {
                    "q": "How do I delete my account?",
                    "a": "Go to Settings -> Account -> Delete account. This permanently removes all your personal data within 30 days. We recommend exporting your data first if you'd like to keep a record.",
                },
                {
                    "q": "Can I export my carbon data?",
                    "a": "Yes - navigate to Settings -> Data -> Export. You'll receive a CSV file containing your full activity history, emissions breakdown, and EcoPoints balance.",
                },
                {
                    "q": "How do I change my email or password?",
                    "a": "Go to Settings -> Profile to update your email address. For password changes, use Settings -> Security -> Change password. You'll need to confirm your current password first.",
                },
                {
                    "q": "Can I have multiple accounts?",
                    "a": "Each email address may be associated with one account. For team or household tracking, use our Groups feature available on the Pro plan.",
                },
            ],
        },
        {
            "category": "Impact & Rewards",
            "icon": "ti-trophy",
            "questions": [
                {
                    "q": "How does EcoTrack compare my footprint to others?",
                    "a": "We compare your emissions against national and global averages for your demographic profile. You'll see a live percentile ranking and a breakdown of which categories contribute most to your footprint.",
                },
                {
                    "q": "What are EcoPoints and how do I earn them?",
                    "a": "EcoPoints are earned by logging activities consistently, hitting monthly reduction milestones, completing green challenges, and referring friends. Redeem them for discounts on sustainable products from our partners.",
                },
                {
                    "q": "What is a carbon offset and can I purchase one?",
                    "a": "Carbon offsets fund verified environmental projects (reforestation, renewable energy) that remove CO2 equivalent to your footprint. You can purchase certified offsets directly from your EcoTrack dashboard.",
                },
                {
                    "q": "How do I set a carbon reduction goal?",
                    "a": "From your Dashboard, click 'Set a Goal', choose a reduction target (e.g. 20% less than last month), and EcoTrack's AI will build a personalized action plan to help you reach it.",
                },
            ],
        },
    ]
    return render_template("legal/faq.html", faqs=faqs)


@legal_bp.get("/privacy")
def privacy():
    return render_template("legal/privacy.html")


@legal_bp.get("/terms")
def terms():
    return render_template("legal/terms.html")


@legal_bp.get("/cookies")
def cookies():
    return render_template("legal/cookies.html")
