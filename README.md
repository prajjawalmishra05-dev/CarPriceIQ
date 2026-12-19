# CarPriceIQ: Car Price Prediction with a Voice Assistant (Vercel)

Flask app with a Random Forest model and AutoBot, a voice/text assistant.

## Deploy on Vercel
1. Upload every file in this folder to the **root** of a GitHub repository (keep the four `.pkl` files).
2. On vercel.com choose **Add New > Project**, import the repository.
3. Leave Framework Preset as **Flask / Other**, do not set any build or output command, then **Deploy**.

Vercel detects `app.py` (which exposes `app`), installs `requirements.txt`, and serves `public/` at the site root.

## Run locally
```
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5001

## Notes
- `scikit-learn==1.9.0` is pinned because the model was saved with it. Python is set to 3.12 in `.python-version`.
- Voice input needs Chrome, Edge or Safari and an https site (Vercel gives you one).
- `train_model.py` is optional (local use only, needs pandas) and overwrites `car_price_model.pkl`; keep a backup.
