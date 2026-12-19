from pathlib import Path
import json
import joblib
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "car_prediction_data.csv"
MODEL_PATH = BASE_DIR / "car_price_model.pkl"

TARGET = "Selling_Price"
NUMERIC_FEATURES = ["Year", "Present_Price", "Kms_Driven", "Owner"]
CATEGORICAL_FEATURES = ["Fuel_Type", "Seller_Type", "Transmission"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
REQUIRED = FEATURES + [TARGET]

def main():
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATA_PATH.name}. Put your cleaned CSV in this project folder."
        )

    df = pd.read_csv(DATA_PATH)
    missing = [col for col in REQUIRED if col not in df.columns]
    if missing:
        raise ValueError(
            "Dataset is missing required columns: " + ", ".join(missing) +
            ". Expected columns: " + ", ".join(REQUIRED)
        )

    df = df[REQUIRED].copy()
    for col in NUMERIC_FEATURES + [TARGET]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=[TARGET])
    df = df[df[TARGET] >= 0]

    if len(df) < 10:
        raise ValueError("At least 10 valid rows are required to train and evaluate the model.")

    X = df[FEATURES]
    y = df[TARGET]

    numeric_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    categorical_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("onehot", OneHotEncoder(handle_unknown="ignore")),
    ])
    preprocessor = ColumnTransformer([
        ("numeric", numeric_pipeline, NUMERIC_FEATURES),
        ("categorical", categorical_pipeline, CATEGORICAL_FEATURES),
    ])

    pipeline = Pipeline([
        ("preprocessor", preprocessor),
        ("regressor", LinearRegression()),
    ])

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42
    )
    pipeline.fit(X_train, y_train)
    predictions = pipeline.predict(X_test)

    metrics = {
        "algorithm": "Linear Regression",
        "rows_used": int(len(df)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "r2_score": float(r2_score(y_test, predictions)),
        "mae": float(mean_absolute_error(y_test, predictions)),
        "rmse": float(mean_squared_error(y_test, predictions) ** 0.5),
        "target_unit": "Lakhs (assuming Selling_Price is stored in lakhs)",
    }

    # Refit on all available rows for the deployed model after evaluation.
    pipeline.fit(X, y)
    joblib.dump(pipeline, MODEL_PATH)
    (BASE_DIR / "model_metrics.json").write_text(json.dumps(metrics, indent=4))

    print("\nModel training completed.")
    print(f"Saved model: {MODEL_PATH.name}")
    print(json.dumps(metrics, indent=4))

if __name__ == "__main__":
    main()
