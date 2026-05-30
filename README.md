# ADigital Portal Automation

Playwright automation for `https://app.adigital.tv/Login`.

Planned flow (per your instructions):
1. Login
2. Capture **Available balance**
3. Click **Subscribers**
4. Search subscriber (username/phone)
5. Extract customer details: **status**, **customer name**, **renew status**
6. If status is **Deactive**, enable renew and open the **Complete Renew** popup
   - Keep automation **up to** the “Complete Renew” button
   - Do **not** click “Complete Renew” (no renew during testing)

## Setup
1. Create `.env` in this folder (do not commit it):
   - `ADIGITAL_EMAIL=...`
   - `ADIGITAL_PASSWORD=...`
2. Install:
   - `pip install -r requirements.txt`
   - `playwright install chromium`
3. Run:
   - `python main.py --subscriber "KRUPASAGAR" --headless`

