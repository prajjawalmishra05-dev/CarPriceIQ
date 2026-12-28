# CarPriceIQ — Used Car Price Prediction

**Estimate a used car's resale value from its key specifications.**

[![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Backend-Flask-black?logo=flask)](https://flask.palletsprojects.com/)

## Overview

CarPriceIQ is a web-based used-car price prediction project. Users enter vehicle details such as model year, showroom price, kilometres driven, fuel type, seller type, transmission and previous-owner count. The Flask application passes the validated inputs to a trained machine-learning model and displays an estimated resale price.

The project also includes **AutoBot**, a voice/text assistant that helps users understand the vehicle information required by the prediction form.

## Project Features

- Used-car resale price estimation from vehicle specifications.
- Input validation for numeric ranges and supported vehicle categories.
- Machine-learning prediction using the saved model.
- Estimated price displayed in Indian rupees and lakhs.
- Optional prediction range when supported by the loaded Random Forest model.
- AutoBot voice/text assistant.
- Health-check endpoint for deployment monitoring.

## Technology Stack

| Area | Tools |
|---|---|
| Language | Python, JavaScript |
| Backend | Flask |
| Machine learning | Scikit-learn |
| Model loading | Joblib |
| Numerical processing | NumPy |
| Front end | HTML, CSS, JavaScript |
| Deployment configuration | Vercel |

## Model and Inputs

The prediction workflow uses these vehicle features:

- Year
- Present/showroom price
- Kilometres driven
- Fuel type
- Seller type
- Transmission
- Previous-owner count

The repository includes a serialized model and encoder files used by the application. The prediction result is an estimate, not a guaranteed market selling price.

## Run Locally

### 1. Clone the repository

```bash
git clone https://github.com/prajjawalmishra05-dev/CarPriceIQ.git
cd CarPriceIQ
```

### 2. Use Python 3.12

The repository specifies Python 3.12 in `.python-version`.

### 3. Install dependencies

```bash
python -m venv .venv
```

**Windows PowerShell**
```powershell
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux**
```bash
source .venv/bin/activate
```

Then install and run:

```bash
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5001** in your browser.

## Deployment

The repository contains Vercel deployment configuration. A public live application URL has not been confirmed, so no live-demo link is listed here yet.

- Source code: [CarPriceIQ on GitHub](https://github.com/prajjawalmishra05-dev/CarPriceIQ)

## Screenshots

Real application screenshots are not included in this repository yet. Capture the running prediction form, prediction result and assistant interface, place the image files in a `screenshots/` folder, and embed them here. Avoid screenshots containing API keys or personal information.

<!-- Suggested screenshot files:
screenshots/home.png
screenshots/prediction-result.png
screenshots/autobot-assistant.png
-->

## Notes

- Keep the model and encoder files in the expected project paths.
- The serialized model must be loaded with a compatible scikit-learn version.
- The optional `train_model.py` script can retrain the model and overwrite the saved model file; back up existing model files before running it.
- A predicted value is an estimate and should be compared with current local market listings.

## Author

**Prajjawal Mishra**

- GitHub: [@prajjawalmishra05-dev](https://github.com/prajjawalmishra05-dev)
- Project: [CarPriceIQ](https://github.com/prajjawalmishra05-dev/CarPriceIQ)
