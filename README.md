# 🌿 PlantDense — Plantation Density Analysis System

**GEE + Prithvi + SAM** — An industry-grade satellite imagery analysis platform for measuring plantation and canopy density anywhere on Earth.

![Architecture](plantation_density_architecture.png)

---

## 🎯 What It Does

Select an area on a map (draw a polygon or search a place name), and PlantDense delivers:

- **Canopy Cover %** — Percentage of area covered by vegetation canopy
- **Density Classification** — Very Sparse → Sparse → Moderate → Dense → Very Dense
- **Planting Regularity Score** — Detects plantation row/grid patterns vs natural forest (0–1 scale)
- **Stocking Density** — Trees per hectare (when high-resolution imagery is available)
- **Land Cover Classification** — Plantation vs natural vegetation vs bare/built-up (via Prithvi)
- **Exportable Reports** — GeoTIFF heatmap, GeoJSON zones, professional PDF report

### Two-Tier Design (Resolution-Honest)

| Tier | Source | Resolution | Capability |
|------|--------|-----------|------------|
| **Tier 1** (always available, global) | Sentinel-2 + Sentinel-1 + Dynamic World | 10 m | Canopy cover %, vegetation health, regularity index |
| **Tier 2** (where high-res exists) | NAIP (US) or user upload | 0.6–1 m | Individual tree/crown count, crown diameter, stocking density |

> ⚠️ **Resolution Honesty**: At 10 m resolution, individual trees cannot be counted reliably. Tier 1 reports canopy cover percentages, not tree counts. Tier 2 activates only when sub-meter imagery is available.

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| **Satellite Data** | Google Earth Engine Python API (free research tier) |
| **Backend** | FastAPI (Python 3.11+) |
| **AI Models** | SAM/MobileSAM (Meta) + Prithvi-EO-2.0 (IBM/NASA) via Hugging Face |
| **Frontend** | React 18 + Vite + Leaflet |
| **Task Queue** | FastAPI BackgroundTasks |
| **Exports** | rasterio (GeoTIFF), geopandas (GeoJSON), reportlab (PDF) |

---

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Node.js 20+
- Google Earth Engine service account ([setup guide](#gee-setup))

### 1. Clone & Configure

```bash
git clone <repo-url>
cd fp-satellite-image
cp .env.example .env
# Edit .env with your GEE credentials
```

### 2. Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate       # Windows
# source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

---

## 🔑 GEE Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project and enable the Earth Engine API
3. Create a service account and download the JSON key file
4. Register the service account at [Earth Engine Registration](https://signup.earthengine.google.com/#!/service_accounts)
5. Set environment variables in `.env`:

```env
GEE_SERVICE_ACCOUNT_EMAIL=your-sa@project.iam.gserviceaccount.com
GEE_SERVICE_ACCOUNT_KEY_PATH=path/to/key.json
GEE_PROJECT_ID=your-project-id
```

> ⚠️ **Licensing**: GEE's free tier is for research, education, and nonprofit use. Commercial deployment requires [Earth Engine's commercial licensing](https://earthengine.google.com/commercial/).

---

## 📊 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/aoi` | Submit an AOI polygon |
| `GET` | `/api/v1/aoi/{id}` | Retrieve stored AOI |
| `GET` | `/api/v1/aoi/{id}/preview` | Quick RGB thumbnail |
| `POST` | `/api/v1/analyze` | Start analysis job |
| `GET` | `/api/v1/jobs/{id}` | Poll job status |
| `GET` | `/api/v1/jobs/{id}/results` | Full analysis results |
| `GET` | `/api/v1/export/{id}?format=geotiff` | Export results |
| `GET` | `/api/v1/health` | Health check |

---

## 📁 Project Structure

```
fp-satellite-image/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app entry
│   │   ├── core/                # Config, GEE auth
│   │   ├── models/              # Pydantic schemas
│   │   ├── routers/             # API endpoints
│   │   ├── services/            # Business logic
│   │   └── tests/               # Unit tests
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/          # React components
│   │   ├── api/                 # API client
│   │   ├── App.jsx
│   │   └── index.css            # Design system
│   └── package.json
├── ml/                          # ML utilities & notebooks
├── infra/                       # Docker configs
└── docs/                        # Documentation
```

---

## ⚠️ Known Limitations

- **Resolution**: Individual tree counting only works with sub-meter imagery (NAIP in US, or user-uploaded drone data)
- **Cloud Cover**: Sentinel-2 composites need cloud-free windows (30–90 days); very cloudy regions need SAR fallback
- **GEE Licensing**: Free tier is research/nonprofit only
- **Compute**: SAM and Prithvi benefit from GPU; MobileSAM/FastSAM provide CPU fallback
- **Fine-tuning Data**: Prithvi classifier improves with labeled polygons — Dynamic World provides weak-label bootstrap

---

## 📄 License

This project is for research and educational purposes. See GEE licensing terms for commercial use.
