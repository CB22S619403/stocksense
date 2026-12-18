# StockSense AI - Smart Inventory Predictor (SDKS Store)

Frontend: HTML + CSS + JavaScript. Backend: Python Flask + SQLite.

## Folder structure
```
stocksense/
  app.py                 backend: API, database, forecast, owner alerts
  requirements.txt
  templates/index.html   page
  static/style.css       design
  static/script.js       frontend logic (calls the API)
  static/logo.png        store logo
```

## Run
```
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## Optional: automatic alert emails
Set these before running (Gmail needs an App Password):
```
export SMTP_HOST=smtp.gmail.com
export SMTP_USER=yourshop@gmail.com
export SMTP_PASS=your-app-password
```
Then enter the owner email on the page. An email is sent when an item becomes urgent, or when you press "Send alert email now". On Windows use `set` instead of `export`.

## API
GET /api/items, POST /api/items, POST /api/items/<id>/sales, POST /api/items/<id>/receive,
GET /api/alerts, GET/POST /api/owner, POST /api/alerts/send, POST /api/reset
