# Alumni Connect backend

Website, member portal and management portal for Alumni Connect.

## Run on this computer (Windows, Python 3.14)

```
cd "D:\newvolumed\Django Projects\alumniconnect\alumniconnect_backend"
py -3.14 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py setup_defaults
python manage.py seed_demo
python manage.py build_assets
python manage.py createsuperuser
python manage.py runserver
```

- Website: http://127.0.0.1:8000/
- Management: http://127.0.0.1:8000/management/

`seed_demo` adds sample members, events and stories for testing. It refuses to run when DEBUG is false, so it never touches the live site.

Staff sign in sends a 6 digit code by email. On this computer the email is printed in the terminal that runs the server.

## After changing CSS or JavaScript

Edit the files in `assets_src/` and run `python manage.py build_assets`. The minified files go to `static/`.

## Production

Switch on the lines marked PRODUCTION in `.env` and comment out the development line above each one.

AzamPay calls this address when a payment finishes. Enter it in the AzamPay merchant portal:

```
https://alumniconnect.co.tz/give/azampay/callback/<AZAMPAY_CALLBACK_TOKEN from .env>/
```
