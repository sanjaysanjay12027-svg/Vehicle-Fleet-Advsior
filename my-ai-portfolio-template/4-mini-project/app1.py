import os
import json
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

st.set_page_config(page_title="Vehicle Fleet Maintenance Advisor", page_icon="🚍", layout="wide")

# These columns and categories come directly from the AI-39 assignment PDF.
REQUIRED_COLUMNS = [
    "vehicle_id", "vehicle_type", "service_date", "odometer_km",
    "current_km", "service_type", "cost"
]
VALID_VEHICLE_TYPES = {"Bus", "Van", "Car"}
VALID_SERVICE_TYPES = {"Oil change", "Brake", "Tyre", "General"}
DISTANCE_INTERVAL_KM = 10_000
TIME_INTERVAL_DAYS = 180
MODEL_NAME = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")


def get_api_key():
    """Read the key from Streamlit Secrets or local .env; never hardcode it."""
    secret_key = ""
    try:
        secret_key = st.secrets.get("GROQ_API_KEY", "")
    except (FileNotFoundError, RuntimeError, KeyError):
        # Streamlit raises when no secrets.toml exists; .env remains supported.
        pass
    return str(secret_key or os.getenv("GROQ_API_KEY", "")).strip()


def validate_data(source_df):
    """Validate the PDF's required CSV columns and flag invalid records."""
    if source_df is None or source_df.empty:
        raise ValueError("The uploaded CSV is empty.")

    missing = [column for column in REQUIRED_COLUMNS if column not in source_df.columns]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))

    df = source_df[REQUIRED_COLUMNS].copy()
    df["vehicle_id"] = df["vehicle_id"].astype("string").str.strip()
    df["vehicle_type"] = df["vehicle_type"].astype("string").str.strip()
    df["service_type"] = df["service_type"].astype("string").str.strip()
    df["service_date"] = pd.to_datetime(df["service_date"], errors="coerce").dt.date

    for column in ["odometer_km", "current_km", "cost"]:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    problems = []
    invalid = []
    for index, row in df.iterrows():
        issues = []
        if pd.isna(row["vehicle_id"]) or not str(row["vehicle_id"]).strip():
            issues.append("missing vehicle_id")
        if pd.isna(row["service_date"]):
            issues.append("missing/invalid service_date (service history unavailable)")
        if pd.isna(row["odometer_km"]) or pd.isna(row["current_km"]):
            issues.append("odometer values must be numeric")
        elif row["current_km"] < row["odometer_km"]:
            issues.append("current_km is lower than odometer_km at service")
        if pd.isna(row["cost"]) or row["cost"] < 0:
            issues.append("cost must be a non-negative number")
        if row["vehicle_type"] not in VALID_VEHICLE_TYPES:
            issues.append("vehicle_type must be Bus, Van, or Car")
        if row["service_type"] not in VALID_SERVICE_TYPES:
            issues.append("service_type must be Oil change, Brake, Tyre, or General")
        if issues:
            invalid.append(index)
            problems.append(f"CSV row {index + 2}: " + "; ".join(issues))

    valid = df.drop(index=invalid).copy()
    duplicate_ids = valid.loc[valid["vehicle_id"].duplicated(keep=False), "vehicle_id"].tolist()
    if duplicate_ids:
        problems.append("Duplicate vehicle_id values found: " + ", ".join(sorted(set(duplicate_ids))))
        valid = valid.drop_duplicates(subset=["vehicle_id"], keep=False)

    if valid.empty:
        raise ValueError("No valid records remain. Correct the CSV and upload it again.")
    return valid.reset_index(drop=True), problems


def identify_due_vehicles(df, as_of=None):
    """Pandas alone determines due status: distance rule OR time rule."""
    as_of = as_of or date.today()
    result = df.copy()
    result["days_since_service"] = result["service_date"].apply(lambda d: (as_of - d).days)
    result["km_since_service"] = result["current_km"] - result["odometer_km"]
    result["distance_due"] = result["km_since_service"] >= DISTANCE_INTERVAL_KM
    result["time_due"] = result["days_since_service"] >= TIME_INTERVAL_DAYS
    result["is_due"] = result["distance_due"] | result["time_due"]
    result["due_reason"] = result.apply(
        lambda r: "Distance and time" if r["distance_due"] and r["time_due"]
        else "Distance" if r["distance_due"]
        else "Time" if r["time_due"] else "Not due", axis=1
    )
    result["status"] = result["is_due"].map({True: "DUE", False: "Not due"})
    return result


def groq_response(prompt, temperature=0.2):
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError(
            "Groq API key not found. Add GROQ_API_KEY to the project's .env file "
            "or to .streamlit/secrets.toml, then restart Streamlit."
        )
    try:
        client = Groq(api_key=api_key, timeout=45.0, max_retries=2)
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": (
                    "You are a fleet maintenance planning assistant. Do not diagnose mechanical faults. "
                    "Never change coded due status. Follow the requested output format."
                )},
                {"role": "user", "content": prompt}
            ],
            temperature=temperature
        )
        content = response.choices[0].message.content
        if not content or not content.strip():
            raise RuntimeError("Groq returned an empty response. Please try again.")
        return content.strip()
    except RuntimeError:
        raise
    except Exception as exc:
        message = str(exc)
        if "401" in message or "authentication" in message.lower():
            raise RuntimeError("Groq rejected the API key. Check that the key is valid and active.") from exc
        if "model" in message.lower() and ("decommission" in message.lower() or "not found" in message.lower()):
            raise RuntimeError(
                f"Groq model '{MODEL_NAME}' is unavailable. Set GROQ_MODEL in .env to a model "
                "currently enabled in your Groq account."
            ) from exc
        raise RuntimeError(f"Groq request failed: {message}") from exc


def generate_maintenance_note(row):
    # Only one vehicle's relevant fields are sent, never the entire CSV.
    vehicle = {
        "vehicle_id": str(row["vehicle_id"]),
        "vehicle_type": str(row["vehicle_type"]),
        "service_date": str(row["service_date"]),
        "days_since_service": int(row["days_since_service"]),
        "km_since_service": int(row["km_since_service"]),
        "distance_due": bool(row["distance_due"]),
        "time_due": bool(row["time_due"]),
        "due_reason": str(row["due_reason"]),
        "last_service_type": str(row["service_type"])
    }
    prompt = (
        "Write a 2-4 sentence maintenance reminder. Explain only why the coded rules say this "
        "vehicle is due. Do not diagnose a fault or claim a part is damaged. Suggest a qualified "
        "technician review. Vehicle data:\n" + json.dumps(vehicle)
    )
    return groq_response(prompt)


def generate_cost_summary(df):
    # Pandas computes every count, total and average; AI only describes these results.
    summary = df.groupby("vehicle_type")["cost"].agg(
        record_count="count", total_cost="sum", average_cost="mean"
    ).reset_index()
    prompt = (
        "Summarise these already-calculated service cost trends by vehicle type in 3-5 bullets. "
        "Do not recalculate or invent values. Currency is INR:\n"
        + json.dumps(summary.round(2).to_dict(orient="records"))
    )
    return summary, groq_response(prompt)


def generate_weekly_schedule(due_df):
    due_ids = due_df["vehicle_id"].astype(str).tolist()
    if not due_ids:
        return {"schedule": [], "vehicle_ids": []}

    # Only due vehicle rows and relevant columns are sent to Groq.
    fields = ["vehicle_id", "vehicle_type", "due_reason", "days_since_service",
              "km_since_service", "service_type"]
    prompt = (
        "Return valid JSON only using this structure: "
        '{"schedule":[{"day":"Monday","vehicle_id":"VH-001",'
        '"task":"Maintenance review","reason":"Distance"}],"vehicle_ids":["VH-001"]}. '
        "Distribute vehicles Monday-Friday. Include every supplied ID exactly once, no others. "
        "Do not diagnose faults. The vehicle_ids list and schedule row IDs must match exactly. "
        "Due vehicles:\n" + json.dumps(due_df[fields].to_dict(orient="records"))
    )
    raw = groq_response(prompt, temperature=0)
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError("Groq returned invalid JSON. Please generate the schedule again.") from exc

    if not isinstance(result, dict) or not isinstance(result.get("schedule"), list) or not isinstance(result.get("vehicle_ids"), list):
        raise ValueError("Groq schedule has an invalid JSON structure.")

    returned_ids = [str(x) for x in result["vehicle_ids"]]
    row_ids = [
        str(item.get("vehicle_id", "")) for item in result["schedule"]
        if isinstance(item, dict)
    ]
    if (sorted(returned_ids) != sorted(due_ids)
            or sorted(row_ids) != sorted(due_ids)
            or len(returned_ids) != len(set(returned_ids))
            or len(row_ids) != len(set(row_ids))):
        raise ValueError("Schedule rejected: its vehicle IDs do not exactly match the coded due list.")
    return result


st.title("🚍 Vehicle Fleet Maintenance Advisor")
st.caption("AI-39 | Streamlit • Groq API • Pandas")
st.write("Upload fleet service records to identify vehicles due for maintenance, analyse service costs and prepare a weekly schedule.")

with st.sidebar:
    st.header("Maintenance rules")
    st.metric("Distance interval", "10,000 km")
    st.metric("Time interval", "180 days")
    st.caption("A vehicle is due when either rule is met.")
    st.caption(f"Date used: {date.today().isoformat()}")

uploaded = st.file_uploader("Upload fleet_service.csv", type=["csv"])
if uploaded is not None:
    try:
        raw_df = pd.read_csv(uploaded)
    except Exception as exc:
        st.error(f"Unable to read CSV: {exc}")
        st.stop()
else:
    sample_file = Path(__file__).parent / "data" / "fleet_service.csv"
    if not sample_file.exists():
        st.info("Upload your fleet_service.csv file to begin.")
        st.stop()
    st.info("Using the included synthetic sample dataset. Upload another CSV above to replace it.")
    raw_df = pd.read_csv(sample_file)

st.subheader("1. CSV data preview")
st.write(f"Records uploaded: **{len(raw_df)}**")
st.dataframe(raw_df.head(20), use_container_width=True)

try:
    clean_df, issues = validate_data(raw_df)
except ValueError as exc:
    st.error(str(exc))
    st.stop()

if issues:
    st.warning("Data issues were found. Invalid records were excluded; correct the CSV before relying on results.")
    for issue in issues:
        st.write("• " + issue)
st.success(f"{len(clean_df)} valid vehicle record(s) ready.")

analysis_df = identify_due_vehicles(clean_df)
due_df = analysis_df[analysis_df["is_due"]].copy()
not_due = len(analysis_df) - len(due_df)

st.subheader("2. Fleet overview")
a, b, c, d = st.columns(4)
a.metric("Valid vehicles", len(analysis_df))
b.metric("Vehicles due", len(due_df))
c.metric("Not due", not_due)
d.metric("Total service cost", f"₹{analysis_df['cost'].sum():,.0f}")

st.subheader("3. Maintenance due list")
if due_df.empty:
    st.success("No vehicles are due under the 10,000 km / 180-day rules.")
else:
    cols = ["vehicle_id", "vehicle_type", "service_date", "service_type",
            "odometer_km", "current_km", "km_since_service",
            "days_since_service", "due_reason", "status"]
    def highlight_due(row):
        if row["status"] == "DUE":
            return ["background-color: #ffe0e0; color: #7a1010"] * len(row)
        return [""] * len(row)
    st.dataframe(due_df[cols].style.apply(highlight_due, axis=1), use_container_width=True)
    st.caption("Red rows are due. The due decision is made by Python/Pandas.")

st.subheader("4. Cost summary by vehicle type")
cost_summary = analysis_df.groupby("vehicle_type")["cost"].agg(
    record_count="count", total_cost="sum", average_cost="mean"
).reset_index()
cost_summary["average_cost"] = cost_summary["average_cost"].round(2)
st.dataframe(cost_summary, use_container_width=True)
st.bar_chart(cost_summary.set_index("vehicle_type")[["total_cost"]])
st.caption("All counts, totals and averages are calculated with Pandas.")

st.subheader("5. AI cost insights")
if st.button("Generate AI cost summary"):
    try:
        _, cost_insight = generate_cost_summary(analysis_df)
        st.markdown(cost_insight)
    except Exception as exc:
        st.error(f"Could not generate cost summary: {exc}")

st.subheader("6. AI maintenance notes")
if due_df.empty:
    st.info("No due vehicles require a maintenance note.")
elif st.button("Generate maintenance notes"):
    for _, vehicle in due_df.iterrows():
        with st.expander(f"{vehicle['vehicle_id']} — {vehicle['due_reason']}", expanded=True):
            try:
                st.write(generate_maintenance_note(vehicle))
            except Exception as exc:
                st.error(f"Could not generate note: {exc}")

st.subheader("7. Weekly maintenance schedule (JSON)")
if due_df.empty:
    st.info("No due vehicles are available to schedule.")
elif st.button("Generate weekly schedule"):
    try:
        schedule = generate_weekly_schedule(due_df)
        st.success("Schedule validated: its vehicle IDs exactly match the due list.")
        st.json(schedule)
        st.download_button(
            "Download weekly_schedule.json",
            json.dumps(schedule, indent=2),
            file_name="weekly_schedule.json",
            mime="application/json"
        )
    except Exception as exc:
        st.error(str(exc))
        st.info("The invalid schedule is not available for download.")

st.subheader("8. Download due list")
st.download_button(
    "Download due_vehicles.csv",
    due_df.to_csv(index=False).encode("utf-8"),
    file_name="due_vehicles.csv",
    mime="text/csv"
)

with st.expander("Responsible AI and data checks"):
    st.markdown(
        "- The AI does not diagnose mechanical faults.\n"
        "- Missing service history and odometer inconsistencies are flagged, not guessed.\n"
        "- The full CSV is never sent to Groq.\n"
        "- The coded Pandas rules alone determine due status.\n"
        "- Do not upload real personal or confidential fleet data."
    )
