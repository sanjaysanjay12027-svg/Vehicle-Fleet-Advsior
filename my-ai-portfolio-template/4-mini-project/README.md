# Vehicle Fleet Maintenance Advisor — AI-39

A Streamlit dashboard using Pandas for maintenance rules and Groq for optional AI-written notes, cost commentary, and a weekly schedule.

## Dataset
`data/fleet_service.csv` is a synthetic sample with 100 records and these columns: `vehicle_id`, `vehicle_type`, `service_date`, `odometer_km`, `current_km`, `service_type`, `cost`.

Allowed vehicle types: Bus, Van, Car. Allowed service types: Oil change, Brake, Tyre, General. Costs are INR.

## Maintenance rules
Pandas alone decides whether a vehicle is due:
- Distance due: `current_km - odometer_km >= 10000`
- Time due: service date is at least 180 days old
- Overall: distance due OR time due

Groq cannot add or remove vehicles from the coded due list. The weekly schedule is checked against the due IDs before it is displayed for download.

## Setup on Windows / VS Code
1. Extract the ZIP file.
2. Open the folder `vehicle_fleet_maintenance_advisor` in VS Code (the folder containing `app.py`).
3. Open **Terminal → New Terminal**.
4. Create a virtual environment:
   ```bat
   py -m venv .venv
   ```
5. Activate it (Command Prompt):
   ```bat
   .venv\\Scripts\\activate.bat
   ```
   PowerShell alternative: `.venv\\Scripts\\Activate.ps1`
6. Install packages:
   ```bat
   python -m pip install -r requirements.txt
   ```
7. Copy `.env.example` to `.env` in the same folder as `app.py`.
8. Open `.env` and replace the placeholder with a **new, active** Groq key:
   ```env
   GROQ_API_KEY=your_new_key_here
   GROQ_MODEL=llama-3.3-70b-versatile
   ```
9. Start the dashboard:
   ```bat
   python -m streamlit run app.py
   ```
10. Open the local URL printed in the terminal (usually `http://localhost:8501`).

### Alternative: Streamlit Secrets
Instead of `.env`, copy `.streamlit\\secrets.toml.example` to `.streamlit\\secrets.toml` and put your key in quotes. Do not use both unless you know which value takes priority. Never share `.env` or `secrets.toml`.

## AI features
- AI cost insights: describes the cost summary already calculated by Pandas.
- AI maintenance notes: generates a short reminder for each coded-due vehicle.
- Weekly schedule: asks Groq for a Monday–Friday schedule, validates that every due vehicle appears exactly once, and only then enables JSON download.

The Pandas dashboard and CSV downloads work without an API key. AI features require a valid Groq API key and an available model. If the configured model is unavailable, set `GROQ_MODEL` in `.env` to a model currently available in your Groq account.

## Tests
Run:
```bat
python -m unittest discover -s tests -v
```

## Security and responsible use
- Never hardcode or share API keys. Keep `.env` and `.streamlit/secrets.toml` local; both are ignored by Git.
- Only the minimum relevant vehicle fields are sent to Groq; the full CSV is not sent.
- AI does not diagnose mechanical faults. Maintenance status is determined by the coded Pandas rules.
- The included dataset is synthetic. Do not upload confidential fleet or personal data.
