import logging
import os
from datetime import date

import joblib
import warnings

import numpy as np
from flask import Flask, jsonify, render_template, request

import assistant

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "car_price_model.pkl")
ENCODER_PATHS = {
    "fuel_type": os.path.join(BASE_DIR, "fuel_encoder.pkl"),
    "seller_type": os.path.join(BASE_DIR, "seller_encoder.pkl"),
    "transmission": os.path.join(BASE_DIR, "trans_encoder.pkl"),
}

app = Flask(__name__, static_folder=os.path.join(BASE_DIR, "public", "static"), static_url_path="/static")
log = logging.getLogger("carpriceiq")

# --------------------------------------------------------------------------
# Load model (+ label encoders when the model needs them)
# --------------------------------------------------------------------------
model = joblib.load(MODEL_PATH)

# A model trained by train_model.py is a full Pipeline that takes raw text
# categories. The original RandomForest needs the three LabelEncoders.
IS_PIPELINE = hasattr(model, "named_steps")
encoders = {} if IS_PIPELINE else {k: joblib.load(p) for k, p in ENCODER_PATHS.items()}

FEATURE_COLUMNS = ["Year", "Present_Price", "Kms_Driven", "Fuel_Type",
                   "Seller_Type", "Transmission", "Owner"]
FORM_TO_COLUMN = dict(zip(assistant.FIELD_ORDER, FEATURE_COLUMNS))
# (year, present_price, kms_driven, fuel_type, seller_type, transmission, owner)
# is also the exact column order the original model was trained on.

LIMITS = {
    "year": (1990, date.today().year + 1),
    "present_price": (0.1, 200.0),
    "kms_driven": (0, 1_000_000),
    "owner": (0, 3),
}
LABELS = {
    "year": "Year", "present_price": "Showroom price", "kms_driven": "Kilometres driven",
    "fuel_type": "Fuel type", "seller_type": "Seller type",
    "transmission": "Transmission", "owner": "Previous owners",
}


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------
def coerce_field(name, value):
    """Return a clean, typed value for one field or raise ValueError."""
    if value is None or str(value).strip() == "":
        raise ValueError(f"{LABELS[name]} is required.")
    if name in assistant.CHOICES and name != "owner":
        text = str(value).strip().lower()
        for option in assistant.CHOICES[name]:
            if option.lower() == text:
                return option
        raise ValueError(f"{LABELS[name]} must be one of: {', '.join(assistant.CHOICES[name])}.")
    try:
        number = float(str(value).replace(",", ""))
    except ValueError:
        raise ValueError(f"{LABELS[name]} must be a number.") from None
    low, high = LIMITS[name]
    if not (low <= number <= high):
        raise ValueError(f"{LABELS[name]} must be between {low:g} and {high:g}.")
    if name == "present_price":
        return round(number, 2)
    return int(number)


def clean_values(raw):
    return {name: coerce_field(name, raw.get(name)) for name in assistant.FIELD_ORDER}


def clean_slots(raw):
    """Keep only valid, known slots (used for the chat state sent by the browser)."""
    slots = {}
    if isinstance(raw, dict):
        for name in assistant.FIELD_ORDER:
            if name in raw:
                try:
                    slots[name] = coerce_field(name, raw[name])
                except ValueError:
                    pass
    return slots


# --------------------------------------------------------------------------
# Prediction
# --------------------------------------------------------------------------
def build_frame(values):
    """Return the model input. Plain numpy for the Random Forest, a DataFrame for a Pipeline."""
    row = {FORM_TO_COLUMN[k]: v for k, v in values.items()}
    if not IS_PIPELINE:
        for key, enc in encoders.items():
            row[FORM_TO_COLUMN[key]] = int(enc.transform([values[key]])[0])
        order = list(getattr(model, "feature_names_in_", FEATURE_COLUMNS))
        return np.array([[row[c] for c in order]], dtype=float)
    import pandas as pd  # only needed for a Pipeline model made by train_model.py
    frame = pd.DataFrame([row])
    wanted = getattr(model, "feature_names_in_", None)
    return frame[list(wanted)] if wanted is not None else frame[FEATURE_COLUMNS]


def run_prediction(values):
    frame = build_frame(values)
    price = max(float(model.predict(frame)[0]), 0.0)

    low = high = None
    trees = getattr(model, "estimators_", None)
    if trees is not None and len(trees) > 1 and not IS_PIPELINE:
        try:
            per_tree = np.array([t.predict(frame)[0] for t in trees])
            low, high = (max(float(x), 0.0) for x in np.percentile(per_tree, [10, 90]))
            low, high = min(low, price), max(high, price)
        except Exception:  # the range is a bonus; never fail the prediction for it
            low = high = None

    present = values["present_price"]
    return {
        "inputs": values,
        "price_lakhs": round(price, 2),
        "price_inr": int(round(price * 100_000)),
        "price_text": assistant.format_inr(price * 100_000),
        "low_lakhs": None if low is None else round(low, 2),
        "high_lakhs": None if high is None else round(high, 2),
        "low_text": None if low is None else assistant.format_inr(low * 100_000),
        "high_text": None if high is None else assistant.format_inr(high * 100_000),
        "present_text": assistant.format_inr(present * 100_000),
        "retained_pct": int(round(min(price / present, 1.5) * 100)) if present else None,
        "loss_lakhs": round(present - price, 2),
    }


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
def page(submitted=None, result=None, error=None, status=200):
    return render_template(
        "index.html",
        choices=assistant.CHOICES,
        limits=LIMITS,
        submitted=submitted or {},
        result=result,
        error=error,
    ), status


@app.route("/")
def home():
    return page()


@app.route("/health")
def health():
    return {"status": "ok"}, 200


@app.route("/predict", methods=["POST"])
def predict():
    """Classic form post (kept as a fallback). The page itself uses /api/predict."""
    try:
        values = clean_values(request.form)
        return page(submitted=values, result=run_prediction(values))
    except ValueError as e:
        return page(submitted=request.form.to_dict(), error=str(e), status=400)
    except Exception:
        log.exception("prediction failed")
        return page(submitted=request.form.to_dict(), error="Something went wrong while predicting.", status=500)


@app.post("/api/predict")
def api_predict():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify(ok=True, result=run_prediction(clean_values(data)))
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400
    except Exception:
        log.exception("prediction failed")
        return jsonify(ok=False, error="Something went wrong while predicting."), 500


@app.post("/chat")
def chat():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", ""))[:300]
    slots = clean_slots(data.get("slots"))
    awaiting = data.get("awaiting")
    if awaiting not in assistant.FIELD_ORDER:
        awaiting = None

    turn = assistant.handle(message, slots, awaiting)
    result = None
    if turn["predict"]:
        try:
            result = run_prediction(clean_values(turn["slots"]))
            turn["reply"] = (turn["ack"] + " " + assistant.describe_result(result)).strip()
        except ValueError as e:
            turn["reply"] = f"I could not estimate that. {e}"
        except Exception:
            log.exception("chat prediction failed")
            turn["reply"] = "Sorry, something went wrong while estimating the price."

    return jsonify(
        reply=turn["reply"],
        slots=turn["slots"],
        awaiting=turn["awaiting"],
        reset=turn["reset"],
        end=turn["end"],
        result=result,
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5001"))
    print(f"\nOpen this in your browser: http://127.0.0.1:{port}\n")
    app.run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG", "1") == "1")
