# Plantation Density Analysis System
### GEE + Prithvi + SAM — Implementation Plan & Google Antigravity Prompt

---

## 1. What this system does

A user selects an area on a map (draw a polygon, search a place name, or drop a pin + radius). The system:

1. Pulls free satellite imagery for that area from Google Earth Engine (GEE).
2. Runs two complementary analysis tiers to measure vegetation/plantation density.
3. Fuses the results into a single, explainable density score, a classification (sparse → very dense), a heatmap, and a downloadable report (GeoTIFF/GeoJSON/PDF).

**Honesty check before we build:** at Sentinel-2's free 10 m resolution, you cannot reliably count individual trees — a tree crown is typically 3–15 m. So an "industry-grade" system should not pretend to give per-tree counts everywhere. Instead it uses a **two-tier design**:

- **Tier 1 (always available, global, free):** Sentinel-2/Sentinel-1 + Dynamic World → canopy cover %, vegetation health, and a *planting-regularity index* (rows/grids are the signature of a plantation vs. natural forest, detected via 2D autocorrelation/FFT on the NDVI grid).
- **Tier 2 (available where high-res imagery exists, or via user upload):** NAIP (US, 0.6–1 m, free via GEE) or user-uploaded drone/UAV imagery → SAM instance segmentation → actual tree/crown count, crown diameter, stocking density (trees/ha).

Prithvi is used as a **temporal/land-cover backbone**, not a per-tree counter: it classifies plantation vs. natural vegetation vs. bare/degraded land across time and flags change (new planting, clearing), using its pretrained HLS (Harmonized Landsat-Sentinel) embeddings, optionally fine-tuned on weak labels bootstrapped from ESA WorldCover / Dynamic World.

This tiered, honest design is what makes it "industry grade" rather than a demo that silently fails outside the US or on 10 m imagery.

---

## 2. Data sources (all free)

| Source | GEE collection ID | Resolution | Use |
|---|---|---|---|
| Sentinel-2 L2A | `COPERNICUS/S2_SR_HARMONIZED` | 10 m | NDVI/EVI, RGB composite, cloud masking |
| Sentinel-1 SAR | `COPERNICUS/S1_GRD` | 10 m | Cloud-independent structure/backscatter proxy |
| Dynamic World | `GOOGLE/DYNAMICWORLD/V1` | 10 m | Near-real-time "trees" class probability (weak label source) |
| ESA WorldCover | `ESA/WorldCover/v200` | 10 m | Global land-cover baseline, weak-label source |
| NAIP | `USDA/NAIP/DOQQ` | 0.6–1 m | US-only high-res RGB(+NIR) for Tier 2 SAM |
| HLS (for Prithvi) | via `NASA_HLS` products / GEE export | 30 m | Input format Prithvi was pretrained on |

> **Licensing note:** GEE's no-cost tier is for research, education, and nonprofit use per Google's terms; production/commercial deployment needs Earth Engine's commercial licensing path. Flag this explicitly in the product if you plan to monetize it.

---

## 3. Model strategy

### SAM (Segment Anything, Meta)
- Use `SAM` or `FastSAM`/`MobileSAM` (faster, free weights) in **automatic mask generator** mode on RGB tiles.
- On Sentinel-2 (10 m): segments texture/canopy *patches*, not individual trees — use it to refine canopy-cover boundaries and to measure gap fraction between clusters.
- On NAIP or user-uploaded drone imagery (sub-meter): segments individual crowns — count instances, compute crown diameter distribution, and derive **stocking density (trees/ha)**.
- Weights: `facebook/sam-vit-base` (or MobileSAM for CPU-only inference) via Hugging Face, free.

### Prithvi (IBM/NASA geospatial foundation model)
- `ibm-nasa-geospatial/Prithvi-EO-2.0-300M` (or the 100M variant) on Hugging Face, free weights.
- Pretrained on HLS multitemporal data via masked autoencoding — good backbone for land-cover/crop classification and change detection, not for per-object counting.
- Use it to: (a) classify AOI pixels into plantation / natural forest / bare-soil / built-up, (b) detect temporal change (new clearing or new planting) across a stack of HLS scenes, (c) optionally fine-tune a lightweight segmentation head using weak labels from Dynamic World's "trees" probability layer if you want a plantation-specific classifier — a few hundred labeled polygons is enough to fine-tune the head only (freeze the backbone).

### Fusion logic
```
canopy_cover_pct   = blend(NDVI-threshold mask, Dynamic World tree-prob, SAM mask area)   # Tier 1
regularity_index   = normalized FFT peak strength on NDVI grid (0 = natural/random, 1 = grid-planted)
plantation_class    = Prithvi land-cover head (plantation vs natural vs bare vs built-up)
stocking_density    = SAM instance count / AOI area in ha                                  # Tier 2, if high-res available
density_score        = weighted_avg(canopy_cover_pct, regularity_index, stocking_density_norm)
density_class         = classify(density_score)  # Very Sparse / Sparse / Moderate / Dense / Very Dense
```
Default classification thresholds (make these configurable, not hardcoded gospel):
- Very sparse: canopy cover < 25%
- Sparse: 25–40%
- Moderate: 40–60%
- Dense: 60–80%
- Very dense: > 80%

---

## 4. System architecture

```
[Frontend: React + Leaflet/MapLibre]
     ↓ AOI polygon / place search
[Backend API: FastAPI]
     ↓
[GEE Service] → composite, cloud-mask, NDVI/EVI, export tile
     ↓
   ┌───────────────┴────────────────┐
[Tier 1: Spectral Engine]     [Tier 2: SAM + Prithvi Engine]
 NDVI/EVI thresholds            SAM automatic mask generator
 Dynamic World tree-prob        Prithvi land-cover/change head
 FFT regularity index           Instance count → stocking density
   └───────────────┬────────────────┘
              [Fusion & Density Scoring]
                    ↓
       [Report Service: map overlay, GeoTIFF/GeoJSON export, PDF]
                    ↓
              [Frontend: results UI]
```

---

## 5. Tech stack (100% free-tier)

| Layer | Choice | Why free |
|---|---|---|
| Satellite data | Google Earth Engine Python API | Free for research/nonprofit |
| Backend | FastAPI (Python) | Open source |
| Model inference | Hugging Face weights (SAM, Prithvi) run via Colab (free GPU) or HF Spaces (free GPU quota) | No paid API needed |
| Task queue | FastAPI `BackgroundTasks` for MVP; Celery + Upstash Redis free tier for scale | Free tiers |
| Database | Supabase Postgres + PostGIS (free tier, 500 MB) | Geospatial-native, free |
| Object storage | Google Cloud Storage free tier / Hugging Face Datasets | 5 GB free |
| Frontend hosting | Vercel or Netlify free tier | Free |
| Backend hosting | Render.com free web service, or Hugging Face Spaces (Docker) | Free |
| Frontend map | Leaflet + `leaflet-draw`, or MapLibre GL | Open source |
| Auth to GEE | Service account JSON key (free to register) | Free |

---

## 6. Repository structure

```
plantation-density-analyzer/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── routers/          aoi.py, analysis.py, export.py
│   │   ├── services/         gee_service.py, sam_service.py,
│   │   │                     prithvi_service.py, density_engine.py,
│   │   │                     report_service.py
│   │   ├── models/           pydantic schemas
│   │   ├── core/             config.py, gee_auth.py
│   │   └── tests/
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/       MapCanvas, AOIDraw, ResultsPanel, DensityHeatmap
│   │   ├── App.jsx
│   │   └── api/client.js
│   └── package.json
├── ml/
│   ├── notebooks/            Colab fine-tuning notebooks
│   ├── sam_inference.py
│   ├── prithvi_finetune.py
│   └── weights/               (gitignored, downloaded at runtime)
├── infra/
│   ├── docker-compose.yml
│   └── deploy/
├── docs/
└── README.md
```

---

## 7. Milestones (feed this to Antigravity as the task breakdown)

- **M0 — Setup:** repo scaffolding, GEE service account + auth, env config, CI skeleton.
- **M1 — AOI selection frontend:** Leaflet map, draw-polygon tool, place search/geocoding, area size limit + validation.
- **M2 — GEE data pipeline:** fetch least-cloud Sentinel-2 composite, Sentinel-1, Dynamic World for AOI; cloud masking; compute NDVI/EVI; export as GeoTIFF thumbnail for the AOI.
- **M3 — Tier 1 density engine:** canopy cover % from NDVI threshold + Dynamic World probability; 2D FFT/autocorrelation regularity index; density classification.
- **M4 — Prithvi integration:** load pretrained HLS embeddings, land-cover/plantation classification head, temporal change detection across 2+ dates.
- **M5 — Tier 2 high-res path:** conditional on NAIP availability or user-uploaded high-res image; run SAM automatic mask generator; compute instance count, crown diameter stats, stocking density.
- **M6 — Fusion & scoring:** combine Tier 1 + Tier 2 (+ Prithvi classification) into one density score, class label, and confidence/uncertainty flag when only Tier 1 is available.
- **M7 — API layer:** async job endpoints (`POST /aoi`, `POST /analyze`, `GET /jobs/{id}`, `GET /export/{id}`), caching of GEE results by AOI hash.
- **M8 — Results UI:** density heatmap overlay on the map, density gauge/score card, downloadable GeoTIFF/GeoJSON/PDF report.
- **M9 — Deployment:** Dockerize backend, deploy to Render/HF Spaces, deploy frontend to Vercel, secrets management for the GEE service account.
- **M10 — Validation:** unit tests, a handful of known plantation AOIs (e.g. published oil palm or tea estate boundaries) as sanity-check ground truth, document expected accuracy/limitations.
- **M11 — Docs & demo:** README, architecture doc, example AOIs, short walkthrough.

---

## 8. Copy-paste prompt for Google Antigravity

Paste the block below into a new Antigravity task (Plan mode recommended so it produces an Implementation Plan artifact before writing code; start in "agent-assisted" or "review-driven" mode given this touches external APIs and paid-tier risk):

```
Build "PlantDense" — a plantation density analysis web app.

GOAL
Let a user select an area on a map (draw polygon or search a place name) and
receive a plantation/canopy density analysis: canopy cover %, a density
classification (very sparse to very dense), a planting-regularity score, and
where high-resolution imagery is available, an estimated stocking density
(trees/hectare). Output a map heatmap overlay plus a downloadable GeoTIFF/
GeoJSON/PDF report.

CONSTRAINTS
- Use only free-tier services: Google Earth Engine (free/research tier),
  Hugging Face model weights run locally or via free Spaces/Colab compute,
  Supabase free Postgres+PostGIS, free hosting (Render/Vercel/HF Spaces).
  Do not introduce any paid API dependency.
- Two-tier analysis design (do not skip this — it's core to the product's
  honesty about resolution limits):
  Tier 1 (always on, global): Sentinel-2 (COPERNICUS/S2_SR_HARMONIZED) +
  Sentinel-1 (COPERNICUS/S1_GRD) + Dynamic World (GOOGLE/DYNAMICWORLD/V1)
  → NDVI/EVI canopy-cover %, 2D FFT/autocorrelation planting-regularity
  index, and a density classification.
  Tier 2 (conditional): NAIP (USDA/NAIP/DOQQ, US only) or a user-uploaded
  high-res image → run SAM (facebook/sam-vit-base or MobileSAM) in
  automatic-mask-generator mode → instance count, crown diameter stats,
  stocking density (trees/ha). Skip gracefully with a clear message when
  no high-res source is available for the AOI.
- Use Prithvi (ibm-nasa-geospatial/Prithvi-EO-2.0-300M, Hugging Face) as
  the land-cover/temporal-change backbone: classify AOI as plantation vs.
  natural vegetation vs. bare/built-up, and flag change across two dates
  where imagery allows. This is a classifier, not a per-tree counter.
- Fuse Tier 1 + Tier 2 (+ Prithvi classification) into one density score
  and class label with an explicit confidence flag when only Tier 1 data
  is available.

STACK
Backend: FastAPI (Python), earthengine-api, geemap, background task queue
(FastAPI BackgroundTasks for MVP).
Frontend: React + Vite, Leaflet + leaflet-draw for AOI selection.
DB: Supabase Postgres + PostGIS free tier.
Model serving: Hugging Face transformers/SAM run in the backend process or
a separate Colab/HF Spaces worker; document GPU vs CPU inference paths
(MobileSAM/FastSAM for CPU fallback).
Deployment: Dockerized backend on Render or Hugging Face Spaces; frontend
on Vercel.

DELIVERABLES
1. Repo scaffolding matching this structure:
   backend/app/{routers,services,models,core,tests}, frontend/src/
   {components,api}, ml/{notebooks,weights}, infra/, docs/.
2. GEE auth via service account, documented setup steps in README
   (including the free-tier vs. commercial licensing caveat).
3. AOI selection UI (draw polygon, search place, area-size cap).
4. GEE data service: cloud-masked Sentinel-2 composite, Sentinel-1,
   Dynamic World fetch for an AOI; NDVI/EVI computation.
5. Tier 1 density engine with configurable classification thresholds
   (default: <25% very sparse, 25-40% sparse, 40-60% moderate,
   60-80% dense, >80% very dense).
6. Prithvi land-cover/change classification service.
7. Tier 2 SAM service with NAIP/upload conditional logic.
8. Fusion + scoring service producing a single JSON result: density_score,
   density_class, canopy_cover_pct, regularity_index, stocking_density
   (nullable), plantation_class, confidence.
9. FastAPI endpoints: POST /aoi, POST /analyze, GET /jobs/{id},
   GET /export/{id} (GeoTIFF/GeoJSON/PDF).
10. Frontend results view: heatmap overlay, density score card, export
    buttons.
11. Docker + deployment configs for the stated free-tier hosts.
12. Tests against 2-3 known plantation AOIs with documented expected
    ranges, plus a written limitations section (resolution limits,
    cloud-cover gaps, free-tier rate limits, GEE licensing terms).

Work in Plan mode: produce the Implementation Plan artifact first, wait
for my review, then proceed milestone by milestone (M0 through M11 as
outlined), producing a Task Plan artifact and a Walkthrough after each
milestone so I can verify before you continue.
```

---

## 9. Known limitations to design around (not hide)

- **Resolution:** individual-tree counting only works where sub-meter imagery exists (NAIP in the US, or user-uploaded drone data). Outside that, report canopy cover %, not tree counts.
- **Cloud cover:** Sentinel-2 composites need a cloud-free lookback window (often 30–90 days); very cloudy regions will need longer windows or SAR fallback.
- **GEE licensing:** the free tier is for research/nonprofit use; commercial deployment needs Earth Engine's commercial program.
- **Fine-tuning data:** Prithvi's plantation classifier improves a lot with even a few hundred labeled polygons — budget for a small labeling pass using Dynamic World/WorldCover as weak-label bootstrap, refined by hand.
- **Compute:** SAM and Prithvi inference are GPU-friendly but can run on CPU (slower) via MobileSAM/FastSAM and the smaller Prithvi-100M checkpoint — useful for a fully free-tier CPU-only deployment.

---

## 10. Extension roadmap (post-MVP)

- Time-series monitoring: recurring analysis of saved AOIs, alerting on canopy-cover drops (deforestation/harvest detection).
- Species-level classification by fine-tuning Prithvi further with labeled crop-type data.
- Drone-upload pipeline for smallholders to get Tier-2-quality analysis anywhere in the world, not just NAIP coverage.
- Multi-AOI portfolio dashboard for plantation management companies.
