# EstateVoice AI — Gemini Live & Meridian MMM Command Center

Voice-Native Autonomous Real Estate Marketing Co-Pilot built with **Google Gemini Live (Speech-to-Speech)**, **Google Meridian-aligned MMM**, and **Time-Series Forecasting**.

## Phase 1 Features (Implemented)
- **Gemini Live Voice Agent (`/ws/voice`)**: Real-time 16kHz PCM audio streaming with 24kHz native voice output, Hinglish/English/Telugu-English code-switching, mid-sentence interruption (barge-in), and a client-side **Site-Visit Noise Filter** (WebRTC noise suppression + 120Hz high-pass filter).
- **2-Year Synthetic Meridian Dataset (`data/marketing_data.db`)**: 104 weeks × 4 synthetic real estate projects (*Meridian Heights Bachupally*, *Skyline Vista Kokapet*, *Emerald Enclave Rajendranagar*, *Aurora Plotted Kompally*) across 5 paid channels (`Meta_Ads`, `Google_Search`, `YouTube_Video`, `Portal_99acres`, `WhatsApp_Outreach`).
- **Meridian MMM & Budget Optimization**: Computes $R^2$, MAPE, Baseline vs. Incremental Marketing Lift, Average ROI, Marginal ROI (mROI), and zero-extra-spend budget reallocation.
- **Time-Series Forecasting**: 52-week Fourier seasonality + trend decomposition with 95% confidence bands.
- **Auto-Report Engine**: Generates multi-tab `.xlsx` reports on voice command with 1-click download.

## Quick Start
1. Copy `.env.example` to `.env` and set your `GEMINI_API_KEY`:
   ```powershell
   copy .env.example .env
   ```
2. Install dependencies (if not already installed):
   ```powershell
   pip install -r requirements.txt
   ```
3. Start the server:
   ```powershell
   uvicorn backend.main:app --reload --port 8000
   ```
4. Open `http://localhost:8000` in Chrome/Edge.
