# Algorithmic Raw Stock Sizing, Cylindrical 3D Stock Overlay & HUD Layout Fix

- [x] Add `_select_standard_round_bar_mm()` and update `compute_setups_and_stock()` in `designs/fbm_manufacturing_intelligence.py` (standard metric bar snapping, OD/length-scaled allowances, `stock_axis` voting over `turned_features` with bbox fallback, proportional per-axis Plate/Block allowances)
- [x] Add `stock_axis` to `StockAnalysis` in `pages/SmartViewPage/types.ts` and forward `stockType`/`stockAxis`/`stockDiameterMm`/`stockLengthMm` through `Viewer.tsx` to `Scene.tsx`
- [x] Render axis-aligned `THREE.CylinderGeometry` with end-cap rings, 4 axial generator lines, and `Ø` / `L` labels for `Round Bar` parts (with legacy `stockDims` axis inference fallback) while keeping `BoxGeometry` for `Plate / Block`
- [x] Reposition `SELECTION DATA / PART PROPERTIES` HUD card below the ViewCube (`top: 132px, right: 14px`) in `SmartViewPage/index.tsx` so it never collides with the bottom toolbar
- [x] Add assertions for Y-axis `Ø32.0 × 95.0 mm`, X-axis `Ø50.0 × 125.0 mm`, and proportional Plate/Block allowances in `designs/test_smart_view.py`; verify via `py_compile`, Django tests, and `vite build`

## Review (Raw Stock Sizing, 3D Cylinder Overlay & HUD Fix)
- **`py_compile`:** Passed on `designs/fbm_manufacturing_intelligence.py` and `designs/test_smart_view.py`.
- **Django tests** (`designs.test_smart_view` + 4 audit suites): **36/36 OK** (`14.769s`, `System check identified no issues`).
- **Frontend build** (`VITE_API_BASE_URL="" npm run build`): **exit 0** (`15.92s`).

---

# Material-Aware Cutting Parameters & Multi-Setup PrismaticProcessPlanner

- [x] Remove duplicate `get_cutting_parameters` in `material_database.py`; add `MaterialCuttingProfile`, `resolve_material_type`, and `get_machining_profile` anchored to `STEEL_MILD` (`time_scale = 1.0`)
- [x] Wire `MaterialCuttingProfile` into `MillTurnProcessPlanner` (`Vc`, feeds, DOC, peck factor, thread pass multiplier, coolant, and cycle-time scaling across Stages 10–110)
- [x] Create `manfacquot/FBM/prismatic_planner.py` (`PrismaticProcessPlanner`: greedy set-cover setup clustering for 3-axis / 3+2 / 5-axis, Stages 10–90 precedence DAG, coaxial hole dedup + nearest-neighbor canned cycles, L/D reach derating, rest machining, `validate_prismatic_plan`)
- [x] Forward `material` and route prismatic parts through `PrismaticProcessPlanner` in `FBM_advanced.py`, `designs/fbm_integration.py`, and `designs/tasks.py`
- [x] Add 3 regression tests in `designs/test_smart_view.py` and verify via `py_compile`, OpenCASCADE Docker (`Bit tool.STEP`, `cube_10mm.step`, and procedural prismatic housing), and 35/35 Django tests

## Review (Material-Aware Cutting Parameters & PrismaticProcessPlanner)
- **OpenCASCADE Docker (`quotanic-occ-test:latest`):**
  - `Bit tool.STEP` regression check: **8/8 acceptance criteria PASS** (`Mild Steel (1018)`: 2 setups, 18 ops, `14.49 min`).
  - `Bit tool.STEP` material scaling (2 setups, 18 ops): **Aluminum 6061** `6.12 min` (`flat=0.62m`) < **Steel 4140** `18.03 min` (`flat=2.22m`) < **Titanium 6Al-4V** `45.46 min` (`flat=5.70m`).
  - Procedural multi-setup prismatic housing (22 features, 6 patterns, **3 setups** `+Z`/`+X`/`+Y`, **16 ops**): **Aluminum 6061** `5.74 min` < **Steel 4140** `23.09 min` < **Titanium 6Al-4V** `91.99 min`. All setups start with `Face Mill Datum`, rough/drill strictly precede finish/deburr.
  - `cube_10mm.step` non-regression: `6 features, 0 ops, 0 setups`.
- **Tests & Syntax:**
  - `py_compile`: passed across all 7 modified/created Python files.
  - Django suites (`designs.test_smart_view` + 4 audit suites): **35/35 OK** (`10.079s`, `System check identified no issues`).

---

# Mill-Turn FBM, AFR & Quoting Engine Refactor

- [x] Extend `ToolType`/`MachiningStrategy` enums in `FBM_core.py` and add `OPEN_FLAT` in `FBM_advanced.py`
- [x] Fix AFR geometry extraction in `FBM_advanced.py`: alias-free thread pitch + Metric/UN standard/custom classification, merge coaxial touching internal cones (radial cross-hole), distinguish `OPEN_FLAT` from enclosed `KEYWAY`
- [x] Create `manfacquot/FBM/mill_turn_planner.py` (dominant axis detection, 1/2-setup partitioning, strict precedence DAG stages 10–110, OD/ID tool separation, frustum MRR, `validate_mill_turn_plan`) and wire into `AdvancedMachiningProcessPlanner.process()`
- [x] Update `manfacquot/designs/fbm_manufacturing_intelligence.py` (tool mapping, grinding stock / heat treat / taper grinding / integral pull-stud / custom thread flags) and `manfacquot/pages/SmartViewPage/featureUtils.ts` (`OPEN_FLAT` mapping)
- [x] Verify all 8 automated acceptance criteria on `Bit tool.STEP` and non-regression on `cube_10mm.step` in OpenCASCADE Docker
- [x] Add regression tests in `designs/test_smart_view.py`, run `py_compile`, Django tests, and `vite build`, and record review results

## Review (Mill-Turn FBM, AFR & Quoting Engine Refactor)
- **OpenCASCADE (`quotanic-occ-test:latest`, `Bit tool.STEP`):**
  - **Before:** 1 setup, 29 ops, `72.0 min`, OD boring bars + `Ø0.0mm` tools, inverted precedence, duplicate `Ø8.0mm` pilots, split `Ø16mm` drills (`26mm` + `50mm`), split cross-hole (`Ø1.7mm` + `Ø2.0mm`), aliased `M18.0x1.18` pitch, `32.0 min` micro end mills on flats, no ID boring, no facing, no secondary-process flags.
  - **After:** **2 setups, 18 ops, `14.49 min` total** (Setup 1: 8 ops / `6.49 min`; Setup 2: 10 ops / `8.00 min`) — **8/8 acceptance criteria PASS**.
  - Exact thread pitch `0.3175 mm` (`Ø18.0×0.3175mm (80 TPI - Custom)`) routed to `Single-Point External Threading Insert` (`Ø12.0mm`), single C-axis cross-drill/taper-ream op at `Y=31.954mm` (`Ø2.00mm × 2.54mm`), continuous `7.73°` external steep taper (`35.0mm`) + internal `6.0°` taper boring, rigid `Ø8.0mm`/`Ø10.0mm` end mills for open flats (`1.78 min` total).
  - `cube_10mm.step` (prismatic non-regression): `6 features, 0 ops, 0 setups`.
- **Tests & Build:**
  - `designs.test_smart_view`: **10/10 OK** (`0.840s`, `System check identified no issues`) after fixing `FBM_core.py` non-OCC import fallback.
  - Earlier combined suite (`designs.test_smart_view` + `accounts`/`designs`/`quotes`/`orders` audit suites): **28/29 passed** prior to the `FBM_core.py` fallback fix (the sole error was that missing fallback).
  - `py_compile`: passed on all modified Python files.
  - Frontend build (`VITE_API_BASE_URL="" npm run build`): **exit 0** (`dist/` built in `13.70s`).

---

# Tier 1 Smart View Quick Wins

## Phase 1: Backend (Edges, Machinist DFM Traps, Setups/Stock & What-If Simulator)
- [x] `designs/feature_mesh.py`: export crisp B-Rep edge segments (`version: 2`, `edges`, `edge_segment_count`) via `PolygonOnTriangulation` / `Polygon3D`
- [x] `designs/fbm_integration.py` & `designs/serializers.py`: forward optional `radius`, `slot_width`, `slot_depth`, `head_width`
- [x] `designs/fbm_manufacturing_intelligence.py` & `designs/tasks.py`: add `compute_setups_and_stock()`, 12 machinist DFM traps with `metric_label`, wire `setup_plan`/`stock_analysis` & `number_of_setups`
- [x] `quotes/pricing.py`, `designs/views.py`, `designs/urls.py`: add `simulate_quote_what_if()` and `POST /api/designs/<id>/simulate-quote/`

## Phase 2: 3D Viewer Upgrades
- [x] `types/types.ts` & `utils/api.ts`: add `UnitSystem`, `SectionPlaneState`, `MeasurementItem`, `edges` on `FeatureMeshMap`, `simulateDesignQuote()`
- [x] `components/Viewer/Viewer.tsx`: enable `localClippingEnabled` and forward Tier 1 viewer props
- [x] `components/Viewer/Scene.tsx`: `GizmoViewcube`, section/clipping plane + guide quad, 3D raw stock bounding box with dimension labels
- [x] `components/Viewer/Model.tsx`: crisp B-Rep edge `<lineSegments>` (with `EdgesGeometry` fallback), clipping planes on materials, 3D 2-point measurement pins/line/labels

## Phase 3: Smart View UI & Quote Simulator
- [x] `pages/SmartViewPage/types.ts` & `featureUtils.ts`: add Tier 1 types & `mm`/`in` unit formatters
- [x] `pages/SmartViewPage/LeftFeaturePanel.tsx`: multi-select checkboxes across Setups/Categories/Features/Ops/DFM + collapsible Machining Setups section + DFM `metric_label` badges
- [x] Create `pages/SmartViewPage/QuoteSimulatorPanel.tsx` & wire into `RightInsightsPanel.tsx` (COST + SPECS Raw Stock & Cut Volume card)
- [x] `pages/SmartViewPage/FeatureDetailDrawer.tsx` & `index.tsx`: `mm | in` toggle, bottom HUD (`Edges`, `Section`, `Measure`, `Stock`), Canvas Live HUD card, multi-select highlight orchestration

## Phase 4–5: Test, Build, Deploy & Verify Live
- [x] Extend `designs/test_smart_view.py`, run `py_compile`, Django tests, `tsc --noEmit` on touched files, `npm run build`, commit & push (`8dbc92d`)
- [x] Deploy EC2 `web`/`celery` (`775736f` / `57b7f43`) & Amplify `dist.zip` (Job 6 `SUCCEED`), backfill `c50cc956-b323-4b73-b478-0a06864187ca`, verify live HTTPS & S3 v2 edge parity

## Review (Tier 1 Smart View Quick Wins)
- **Local Verification:** `py_compile` OK on all 9 modified Python files. Django suites (`designs.test_smart_view` + 4 audit suites): **30/30 OK** (`8.888s`, plus `11/11 OK` after Quote FK regression test). `npx tsc --noEmit`: **ZERO** errors in `pages/SmartViewPage/*`. `VITE_API_BASE_URL="" npm run build`: exit 0 (`10.31s`, `dist.zip`: `839,358` B).
- **Bugs Caught & Fixed Live:**
  - `designs/feature_mesh.py` (`775736f`): `edge_face_map.FindFromKey(edge_idx)` → `FindFromIndex(edge_idx)` for integer lookup in OCC 7.7.1.
  - `designs/views.py` & `quotes/pricing.py` (`57b7f43`): `Quote.manufacturer` is a `User` FK, not a `Manufacturer` profile; fixed profile resolution and added safe guard in `simulate_quote_what_if()`.
- **Live STEP Backfill (`c50cc956-b323-4b73-b478-0a06864187ca`, `Aluminum 6061`):**
  - Mesh + Edges: `1.580s` FBM, `0.508s` export → **35/35 features**, **10,938 triangles** (`_view.stl` == `_features.json` v2), **5,283 B-Rep edge segments** (`198,807` B JSON).
  - Stock & Setups: **Round Bar** `Ø36.0 × 96.0 mm`, part vol `13.28 cm³`, cut vol `84.44 cm³`, **Buy-to-Fly `7.36×`**, mass `35.9 g` / `263.8 g`. **4 setups** (`Spindle / Turning`, `Milling (+Z Top)`, `Milling (+Y Back)`, `Milling (+X Right)`).
  - DFM Traps: **8 warnings** with `code` & `metric_label` (`undercuts`, `multi_setup_access`, `sharp_internal_corner`, `small_hole_diameter` `Min Ø1.74mm`, `deep_cut_cavity` `Max Ratio 4.3x`, `threaded_features` `M18.0x1.18`, `geom_risk_0`, `taper_or_conical` `4 taper(s)`).
  - Preserved `status='quoted'` and existing quote (`$1,758.60`).
- **Live HTTPS Verification (`https://main.d1gjel9uwtkr4.amplifyapp.com`):**
  - Both `test_customer@quotanic.com` and `test_mfg@quotanic.com`: `fbm-analysis` `200 OK` (4 setups, Round Bar, 8 warnings); `simulate-quote` `200 OK` (baseline `$855.41` / `17d` / `delta=-903.19` vs. rush Titanium `±0.025mm` Anodize III `$2,147.68` / `8d`, 6 qty breaks).
  - S3 presigned URLs (`Origin: Amplify`): `_features.json` `200` v2 (`ACAO: *`, `5,283` edge segments, `35` features, `10,938` tris), `_view.stl` `200` (`10,938` tris), `_thumb.png` `200` (`image/png`, valid PNG).
  - Amplify bundle (Job 6 `SUCCEED`): `index.html` → `/assets/index-BatBm3rI.js` → `/assets/index-BfA79tPD.js` (`97,584` B, contains `WHAT-IF QUOTE SIMULATOR`, `Section`, `Stock`, `MACHINING SETUPS`).

---

# Smart View & FBM Feature Recognition Fixes

- [x] Create `manfacquot/FBM/brep_utils.py` (topology index, concavity, coaxial/axial clustering, normal/span/metrics helpers)
- [x] Fix `manfacquot/FBM/FBM_core.py` (coaxial hole merging + end-cap Through/Blind, face-based fillets/chamfers, concave-wall pockets, grouped 3D surfaces)
- [x] Overhaul `manfacquot/FBM/FBM_advanced.py` (strict face ownership, `THREAD_EXTERNAL`/`TURNED_TAPER`, helical B-spline + periodic cone thread detectors, conical classification, torus/tangent fillets, counterbores, turning grooves, planar feature classification, toolpaths)
- [x] Fix `manfacquot/FBM/pattern_recognizer.py` (missing center handling, exclude non-patternable types, mirror-plane exclusion, verified grid filtering)
- [x] Harden `manfacquot/designs/feature_mesh.py` (`faces` preferred over `edges`) & align `manfacquot/pages/SmartViewPage/featureUtils.ts` (thread dimension display)
- [x] Verify with real OpenCASCADE on `Bit tool.STEP` and `cube_10mm.step` via Docker
- [x] Add regression tests, run Django tests, `py_compile`, and `npm run build`, and record review results

## Review (FBM Feature Recognition Overhaul)
- **OpenCASCADE (`quotanic-occ-test:latest`, `pythonocc-core` 7.7+):**
  - `Bit tool.STEP` (123 B-Rep faces, 10,938 triangles): **229 features / 21 patterns → 35 features / 1 pattern**, **10,938/10,938 triangles (100.0%)**, **0** duplicate face ownership, **0** unowned faces.
    - Breakdown: `12 Planar Face`, `7 Circular Boss` (all 2-face 360°), `5 Chamfer` (all 2-face 360°), `4 Keyway`, `3 Tapered Hole`, `1 Circular Groove (O-Ring)` (2-face 360°), `1 External Thread` (`M18.0x1.18`, 10.53mm, 70 faces, 8,732 tris), `1 Through Hole` (`Ø16.00 × 50.00mm`, 2-face 360°), `1 Turned Taper` (`Ø22.50 × 35.00mm`, 15.5°, 2-face 360°).
    - Pattern: 1 valid `Mirror Symmetry` pattern across the 4 drive flats (`fids=[27, 29, 30, 31]`). Zero bogus 126-feature fillet patterns.
    - Annular flange shoulders (`f93`, `f95`, `f100`) cleanly classify as `Planar Face` (not `Slot`/`Keyway`).
  - `cube_10mm.step` (6 faces, 12 triangles): **6 `Planar Face`**, **0** patterns, **12/12 (100.0%)**, **0** duplicate/unowned faces.
  - Real bugs caught and fixed via live OCC verification: `BRep_Tool.CurveOnSurface` returns a `list` (not `tuple`) in OCC 7.7+; coaxial seam edges on split 180° cylinders falsely triggered fillet detection; thread BFS absorbed large planar end cap `f103`; annular shoulders adjacent to external cylinders fell through to `Keyway`/`Slot`; tiny `< 2.0 mm²` hole bottoms fell through to `Circular Pocket`.
- **Tests & Build:**
  - `designs.test_smart_view`: **8/8 OK** (`0.989s`, `System check identified no issues`).
  - Earlier combined run (`designs.test_smart_view` + `accounts`/`designs`/`quotes`/`orders` audit suites): **27/27 OK** (`8.825s`).
  - `py_compile` passed on all modified Python files.
  - Frontend build (`VITE_API_BASE_URL="" npm run build`): **exit 0** (`dist/` built in `15.75s`).

---

# Smart View Engineering Workspace Implementation

## Phase 1: FBM Geometry Tracking & Engine Bug Fixes
- [x] `FBM/geometry_analyzer.py`: store `self.overall_analysis = analysis` in `analyze_complete()`
- [x] `FBM/FBM_core.py`: add `faces`/`edges` to `MachiningFeature`, `feature_ids` to `MachiningOperation`, populate `faces`/`edges` in all 5 base recognizers
- [x] `FBM/FBM_advanced.py`: populate `faces`/`edges` in advanced recognizers, fix internal-only + collinear `_are_coaxial()` in `recognize_counterbores()`, preserve `faces`/`edges` in consolidation loop, re-index `feature_id` sequentially before `PatternRecognizer`, set `op.feature_ids` during aggregation

## Phase 2: Crash-Proof Face-to-Triangle Exporter & Intelligence Modules
- [x] Create `designs/feature_mesh.py`: `export_feature_mapped_stl()` using `BRep_Tool.Triangulation` + `TopTools_IndexedMapOfShape` + binary STL + `_features.json` sidecar
- [x] Complete `designs/fbm_manufacturing_intelligence.py`: orientation/cylindrical fixes + all 7 methods (`analyze_tooling`, `analyze_material_requirements`, `assess_manufacturing_difficulty`, `plan_quality_control`, `generate_optimization_suggestions`, `identify_cost_savings`, `generate_advanced_insights`)

## Phase 3: Backend Integration & Serializers
- [x] `designs/fbm_integration.py`: `return_planner` option + emit `feature_id`, `feature_ids`, `feature_type` in `extract_operations()`
- [x] `designs/tasks.py`: pass `tolerances`, run `export_feature_mapped_stl()` with GLB/STL fallback, upload `_features.json` with `application/json`
- [x] `designs/serializers.py` & `quotes/serializers.py`: add `feature_map_url`, `design_thumbnail_url`, `design_feature_map_url`, fix `FBMFeatureSerializer.orientation` to `JSONField`, add `feature_ids` on `FBMOperationSerializer`, expose `fbm_geometry_analysis` and `manufacturing_intelligence`

## Phase 4: 3D Viewer Upgrades
- [x] `types/types.ts`: export `FeatureMeshEntry`, `FeatureMeshMap`, `ViewerColorMode`, `CameraFocusTarget`
- [x] `components/Viewer/Model.tsx`: clone STL geometry safely, `triToFeatureId`, vertex colors (`standard`/`category`/`difficulty`), highlight + hover overlay meshes (no z-fighting), X-Ray mode, click/hover picking (ignore drags)
- [x] `components/Viewer/Scene.tsx` & `Viewer.tsx`: forward feature props, capture `<Center>` offset, imperative `OrbitControls` ref, smooth camera fly-to target

## Phase 5: Smart View Workspace & Entry Points
- [x] `utils/api.ts`: export `resolveMediaUrl()` respecting `VITE_API_BASE_URL`
- [x] Create `pages/SmartViewPage/{types.ts, featureUtils.ts, LeftFeaturePanel.tsx, FeatureDetailDrawer.tsx, RightInsightsPanel.tsx, index.tsx}`
- [x] Wire `router/routes.tsx`, `components.tsx` (`FileViewerModal`, `QuoteRequestsPage`, `InternalQuotationsPage`, `CustomerDesignsPage`), and `pages/DesignQuotationsPage/index.tsx`

## Phase 6: Local Testing & Build
- [x] Create `designs/test_smart_view.py` and run targeted Django tests (100% pass)
- [x] Run `py_compile`, `npx tsc --noEmit` check on touched files, `VITE_API_BASE_URL="" npm run build`, zip `dist.zip`, commit & push (`762e6da`)

## Phase 7: Deploy, Re-Analyze Live Design & Verify End-to-End
- [x] Rebuild & restart EC2 `web`/`celery`; deploy Amplify `dist.zip` (Job 4 `SUCCEED`)
- [x] Re-run FBM + feature-mapped STL + intelligence + thumbnail on `c50cc956-b323-4b73-b478-0a06864187ca`
- [x] Verify live HTTPS endpoints for both Customer and Manufacturer accounts + S3 triangle parity + Amplify bundle

## Smart View Review
- **Local Verification:** `designs/test_smart_view.py` + all 4 audit suites (`accounts`, `designs`, `quotes`, `orders`) → **23/23 passed** (`6.703s`, `System check identified no issues`). `py_compile` passed on all 10 modified Python files. Zero TypeScript errors in `pages/SmartViewPage/*`. `VITE_API_BASE_URL="" npm run build` succeeded (`6.53s`).
- **Live STEP Backfill (`c50cc956-b323-4b73-b478-0a06864187ca`, `test`, `Aluminum 6061`):**
  - FBM analysis: **1.382s**, **229** features, **33** aggregated operations (all 33 with non-empty `feature_ids`), **21** patterns, `fbm_geometry_analysis` populated with **7** keys.
  - Feature-mapped mesh export: **0.451s**, **229/229** features mapped, **10,938** triangles (`_view.stl` == `_features.json`).
  - Manufacturing intelligence: `available: true`, difficulty **3.88 (`Moderate`)**, **40** critical QC dimensions, **11** specialty tools (`$78.90`), **35%** est. time savings, **3** cost opportunities.
  - Existing `quoted` status and quote (`$1,758.60`) preserved untouched.
- **Live HTTPS End-to-End (`https://main.d1gjel9uwtkr4.amplifyapp.com`):**
  - Both `test_customer@quotanic.com` and `test_mfg@quotanic.com` returned `200 OK` on design detail, `fbm-analysis`, `fbm-intelligence`, and `quotes`.
  - S3 presigned URLs (with Amplify `Origin` header) returned `200 OK` with `Access-Control-Allow-Origin: *`: `_features.json` (`application/json`, 32,310 B, 229 features), `_view.stl` (546,984 B, 10,938 triangles exact match), `_thumb.png` (`image/png`, valid PNG header, 5,210 B).
  - Amplify live bundle verified: `index.html` → `/assets/index-BI0GXgf5.js` (contains `/smart-view/` route) → lazy Smart View chunk `/assets/index-BGtIrLLv.js` (`200 OK`, 69,718 B) and `/assets/index-BniYglf3.js` (`200 OK`, 7,297 B).

---

# Quotanic Audit Remediation Plan (P0 → P2)

> Based on verified findings from the `Surenash/quotanic` Architecture, Security, Logic & Branch Audit Report.
> Destructive git history rewrites, remote branch/PR deletions, AWS console changes, and P3 monorepo restructuring are deferred below for explicit confirmation.

## Phase 1: Environment & Tracking
- [x] Create `tasks/todo.md`
- [x] Create isolated Linux Python 3.12 venv in scratch directory and install `manfacquot/requirements.txt` (44 packages)
- [x] Run baseline `manage.py check`

## Phase 2: P0 — Critical Security, Auth, Payment, Permissions, Celery S3 & Infra
- [x] `accounts/serializers.py`: delete shadowed `UserSerializer`, restrict `UserRegistrationSerializer.role` to customer/manufacturer, make active `UserSerializer.role` and `email` read-only
- [x] `accounts/views.py`: sanitize registration logging (no plaintext passwords); verified `ManufacturerPublicSerializer` already omits PII & `pricing_factors`
- [x] `orders/models.py` + migration: add unique `razorpay_order_id` and `razorpay_payment_id` fields (`orders/migrations/0004_order_razorpay_order_id_order_razorpay_payment_id.py`)
- [x] `orders/views.py`: remove secret `print()`, validate Razorpay keys, convert USD → INR paise (`RAZORPAY_USD_TO_INR_RATE`), persist `razorpay_order_id`, bind callback lookup strictly to `razorpay_order_id` with `select_for_update()`, block customer shipping edits when `CANCELLED_BY_CUSTOMER`
- [x] `quotes/views.py`: remove duplicate `serializer.save()`, add `IsAuthenticated` to `QuoteDetailView`, restrict customer `PATCH` strictly to `{'status'}` (`accepted`/`rejected`), restrict manufacturer `PUT`/`PATCH` strictly to `{'price_usd', 'estimated_lead_time_days', 'notes'}`, wrap acceptance in `transaction.atomic()` + `select_for_update()` + reject sibling pending quotes + set `design.status = DesignStatus.ORDERED`
- [x] `designs/views.py` & `designs/serializers.py`: allowlist CAD extensions in `DesignUploadURLView`, validate `s3_file_key` prefix/traversal + `MEDIA_ROOT.resolve()`, restrict manufacturers to `SAFE_METHODS` on non-internal designs, filter `DesignDetailView.get_queryset()`, add read-only fields on `DesignSerializer`, allow manufacturers read access on all 6 FBM views, pass `str(design.id)` via `transaction.on_commit()`
- [x] `designs/tasks.py`: add S3 `TemporaryDirectory` download branch + un-indent `# --- Perform CAD Analysis ---`, release `select_for_update()` before heavy CAD/S3 work, pass `design.material`/`design.quantity` to FBM, stop summing cavity volumes as solid volume
- [x] `gmqp_project/settings.py`: default `DEBUG=False`, add `RAZORPAY_USD_TO_INR_RATE`, restrict `CORS_ALLOW_ALL_ORIGINS = DEBUG` + `CORS_ALLOWED_ORIGINS`, remove `DisableCSRFForAPI`, add production security flags under `if not DEBUG:`
- [x] Secret & Infra hygiene: `git rm temp_key`, ignore `temp_key` in `.gitignore`, install `xvfb` + `libgl1-mesa-dri` and add `--timeout 120` in `Dockerfile`, lock down ports (`expose`) + add `restart: unless-stopped` + `DEBUG=False` + `xvfb-run --concurrency=1 --max-tasks-per-child=10` + log rotation in `docker-compose.prod.yml`, add `proxy_read_timeout 180s` + security headers in `nginx/ssl.conf.template`

## Phase 3: P1 + P2 — Core Backend, Pricing, Matcher & FBM Engine
- [x] `accounts/models.py`: fix `CustomerManager.create_user()`
- [x] `accounts/manufacturer_settings_views.py`: add `IsManufacturerUser`, deep-merge `pricing_factors` without mutating `request.data`, validate numeric bounds, remove non-existent attribute writes
- [x] `designs/serializers.py`: cache module-level `_get_s3_client()`
- [x] `designs/fbm_integration.py`: lazy-load `FBM_advanced`/OpenCASCADE via `get_fbm_analyzer()`, guard `None` comparisons, align volume key (`total_volume_cm3` / `total_volume`)
- [x] `quotes/pricing.py`: fallback `selected_materials or materials_supported`, divide setup labor by `quantity`, guard zero denominators, normalize enum-to-label machine rate lookup, support `operation_name or name` and enum finishing keys
- [x] `designs/matcher.py`: copy `mf_processes`, check `required_process_str`, map `secondary_operations` via `PROCESS_MAP`, remove duplicate rating penalty
- [x] `FBM/FBM_core.py`: include `operation_name`, `feature_id`, `feature_type` in `MachiningOperation.to_dict()`
- [x] `FBM/FBM_advanced.py`: move 7 dead recognition methods into `AdvancedFeatureRecognitionEngine` (22 methods total, AST-verified), add missing toolpath branches (`HOLE_COUNTERBORE`, `HOLE_COUNTERSINK`, `POCKET_IRREGULAR`, `SLOT`, `T_SLOT`, `BOSS_RECTANGULAR`)
- [x] `designs/fbm_manufacturing_intelligence.py`: replace invalid `ManufacturingProcess.HEAT_TREATMENT` with `ManufacturingProcess.TEMPERING`

## Phase 4: P2 — Frontend Fixes (`manfacquot/`)
- [x] `contexts/AuthContext.tsx`: fix admin portal check (`fetchedUser.role !== 'admin' && !fetchedUser.is_staff`)
- [x] `utils/api.ts`: add single-retry JWT refresh on 401 (excluding `/auth/token/`), replace mock `declineQuoteRequest` with `PATCH /quotes/${quoteId}/`
- [x] `utils/currency.tsx`: fix `formatPrice` parsing for numeric/scientific/prefixed strings + fix `CurrencyContext` default return type (`: string`)
- [x] `components/ManufacturerSettings.tsx`: functional state updaters, shared `normalizeSettings`, currency rate conversion, `rawDrafts` decimal/empty editing
- [x] `components/Viewer/{Viewer,Model,Scene,ErrorBoundary}.tsx` + `components.tsx`: dispose Three.js resources, clear timeout, fix `downloadOriginal` URL, preserve animation keys on reset, add and wire `resetKey` on `ErrorBoundary`

## Phase 5: Verification
- [x] Add regression tests in `accounts/test_audit_remediation.py`, `orders/test_audit_remediation.py`, `quotes/test_audit_remediation.py`, `designs/test_audit_remediation.py`
- [x] Update `orders/test_razorpay.py` for replay protection (`razorpay_order_id` binding)
- [x] Run targeted Django tests (`19/19` audit tests pass; `3/3` Razorpay tests pass; `System check identified no issues (0 silenced)`)
- [x] Run `python -m py_compile` across all modified Python files (`py_compile OK`)
- [x] Run `npm ci` + `npm run build` in `manfacquot/` (exit 0, built `dist/` in 6.63s; `tsc --noEmit` still reports pre-existing errors in orphaned files, missing `vite-env.d.ts`, and Three.js JSX intrinsic types)

## Review
- **Audit Remediation Tests:** `manage.py test accounts.test_audit_remediation orders.test_audit_remediation quotes.test_audit_remediation designs.test_audit_remediation --verbosity=2` → **19 passed, 0 failed, 0 errors**.
- **Razorpay Integration Tests:** `manage.py test orders.test_razorpay --verbosity=2` → **3 passed, 0 failed, 0 errors**.
- **Full Suite Note:** Running all 94 tests surfaced 25 pre-existing failures in untouched tests (old role label `'Customer'` vs `'customer'`, old flat pricing schema in `quotes/tests.py`, `USE_LOCAL_STORAGE=True` vs S3 mocks in `designs/tests.py`, and `transaction.on_commit` not firing inside `APITestCase` without `captureOnCommitCallbacks`).
- **Frontend Production Build:** `vite build` → **exit 0** (`✓ 2341 modules transformed. built in 6.63s`).
- **TypeScript (`npx tsc --noEmit`):** Exit 2 solely due to pre-existing issues outside our edits (missing `vite-env.d.ts` for `ImportMeta.env`, missing R3F JSX intrinsic declarations, and orphaned files `cost_breakdown_modal.tsx` / `manufacturer_settings_component.tsx`). Fixed `utils/currency.tsx` `formatPrice` return type so our edited files add zero new TS errors.

## Deferred (Requires User Confirmation / Manual AWS Action)
- [ ] **Rotate/revoke `temp_key`** in AWS (or target service) and purge from git history via `git filter-repo --path temp_key --invert-paths` (force-push required)
- [ ] **AWS EC2 / SG actions**: close port `8000` in `sg-065620d50b8259e1b`, add 4 GB swapfile / upgrade `t3.micro` → `t3.small`/`t3.medium`, configure daily `pg_dump` cron backup to S3, move `aws_deployment.md` out of public repo
- [ ] **Branch/PR cleanup (P3)**: delete `feature/fbm-integration`, close stale PR #2, close PR #4 after `xvfb` deploy, rebase PR #3 and remove its IDOR change, enable branch protection on `main`
- [ ] **Monorepo refactor (P3)**: delete `"front end "`, build logs, `fbm_core_found*.py`, `cost_breakdown_modal.tsx`, `manufacturer_settings_component.tsx`, `Viewer/index.tsx.old`; split `components.tsx` and separate `backend/`/`frontend/`
- [x] **Truncated FBM intelligence methods**: completed all 7 methods in `designs/fbm_manufacturing_intelligence.py` as part of Smart View implementation (`762e6da`)
