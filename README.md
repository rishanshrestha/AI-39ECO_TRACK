# 🌍 EcoTrack — Personal & Industrial Carbon Footprint Tracker

EcoTrack is a full-stack carbon emissions tracking platform built for both **individual users** and **industrial/business users**. It combines live emission calculators, an interactive analytics dashboard, AI-generated eco-tips, and ML-based forecasting to help people and companies understand, monitor, and reduce their carbon footprint — with a built-in focus on Nepal's local context (grid factors, AQI for Kathmandu, regional benchmarks).

---

## ✨ Key Features

### 🧮 Core Emission Tracking
- Unified daily log for **transport, food, and electricity** emissions in one form
- Travel CO₂ calculator across 9 transport modes (car, bus, train, flight, bike, walk, etc.)
- Electricity CO₂ calculator using country-specific grid factors (defaults to Nepal's hydro-powered 0.038 kg/kWh)
- Diet/meal CO₂ logging across 12 food items, with a one-click vegan toggle
- Live, client-side CO₂ total that updates instantly as users fill in the form

### 📊 Dashboard & Visualisation
- Single dashboard with 4 animated stat cards: Today's CO₂, Sustainability Score, vs. Global Average, and Streak
- 3 embedded charts: 30-day trend (animated gradient area chart), source-breakdown doughnut, and benchmark bar chart
- Personalized **0–100 Sustainability Score**, displayed via an animated SVG gauge
- Auto-refreshing dashboard after every log — no page reloads required
- Comparison against the global average (13.7 kg/day) and Nepal's average (1.4 kg/day)

### 🤖 AI & Machine Learning
- AI-generated, source-specific eco-tips (GPT-4o-mini), cached per user for 24 hours
- Pattern-based recommendations (e.g., transport > 40% → suggests cycling/transit)
- ML emission forecasting via a `LinearRegression` model trained on 36,000 synthetic rows, 10 features, served through `/api/forecast`
- 6-month rolling carbon forecast chart with historical vs. predicted split
- Z-score based anomaly detection (`|z| > 2.0`) on the last 30 days, surfaced via `/api/anomalies`
- "Mark Done" tip tracking so completed tips are excluded from future AI suggestions
- Floating AI sustainability chat assistant with real-time streaming (Flask SSE) and typewriter-style responses

### 🏭 Industrial Emission Module
- Fuel-type emission logging (diesel, petrol, natural gas, coal, LPG) with production volume
- Multi-fuel-type logging in a single session
- Compliance threshold monitoring with a color-coded SVG gauge (Safe / Warning / Danger)
- CO₂-per-unit-of-production efficiency metric
- Automated PDF compliance reports generated via ReportLab

### 🎨 UX, Accessibility & Extras
- Fully responsive design (sidebar → bottom tab bar below 768px, 44px touch targets)
- Dark/light mode toggle with persisted preference and instant theme switching
- Daily CO₂ reduction goal-setting with streaks and badges
- Real-time Kathmandu AQI display (AQICN API) with PM2.5, PM10, O₃, NO₂ mini-gauges
- "What-if" habit simulator — sliders for transport, diet, and electricity changes with live projected savings
- AI-suggested smart reduction goals based on the user's last 30 days of activity

---

## 🛠️ Tech Stack (inferred from feature set)

| Layer | Technology |
|---|---|
| Backend | Flask (Python), Server-Sent Events for AI chat streaming |
| ML/Forecasting | scikit-learn (`LinearRegression`), model persisted as `.pkl` |
| AI Tips & Chat | OpenAI GPT-4o-mini |
| Charts | Chart.js 4.x |
| Reporting | ReportLab (PDF generation) |
| External Data | AQICN API (Kathmandu air quality) |
| Frontend | Responsive HTML/CSS/JS, dark/light theming via CSS variables, `localStorage` for preferences |

---

## 📋 Project Scope

- **32 user stories** across **5 epics**: Core Emission Tracking, Dashboard & Visualisation, AI & Machine Learning, Industrial Emission Module, and UX/Accessibility & Extras
- **5 sprints**, 1 week each (19 May – 20 Jun 2026), 1 story point = 6 hours
- **312 total estimated hours / 52 story points**

| Sprint | Focus | Window |
|---|---|---|
| Sprint 1 | Landing page, authentication, core tracking | 19–23 May 2026 |
| Sprint 2 | Electricity/diet inputs, unified dashboard | 26–30 May 2026 |
| Sprint 3 | AI eco-tips, sustainability score, industrial core, responsive UI | 02–06 Jun 2026 |
| Sprint 4 | ML forecasting, advanced analytics, goal tracking | 09–13 Jun 2026 |
| Sprint 5 | Polish, UX extras, low-priority features | 16–20 Jun 2026 |

---

## 👥 Team

| Member | Primary Areas |
|---|---|
| Kabiraj Rana | Frontend, Backend, AI features (eco-tips, chat, recommendations) |
| Opendra Prasad Jaishi | Frontend, Backend, Authentication, Theming |
| Binod Bajgai | Frontend, Backend, Sustainability score, Anomaly detection |
| Risan Shrestha | Frontend, Backend, Dashboard, Industrial module |

---

## 📈 Methodology

Built using Agile/Scrum: a prioritized user story backlog (High/Medium/Low), a user story map organized by epic and release, a 5-sprint release plan, and per-sprint backlogs with daily effort burndown tracked per task (Frontend/Backend/Database/Testing/Validation).

---

## 🚀 Getting Started

> Update this section with your actual setup steps once the codebase is finalized.

```bash
# Clone the repository
git clone <repo-url>
cd ecotrack

# Backend setup
pip install -r requirements.txt
python app.py

# Frontend
# (add build/run instructions here)
```

### Environment Variables
```
OPENAI_API_KEY=
AQICN_API_TOKEN=
```

---

## 📄 License

Add your license here.
