# -*- coding: utf-8 -*-
"""Sinh notebook Colab cho Smart WMS 5G — v7 (trình bày theo lối kể chuyện).

Chạy: python notebooks/build_colab_notebook.py
Ghi:  notebooks/colab-smart-wms.ipynb

Thiết kế theo notebook tham chiếu `smart-wms-giam-khao.ipynb`:
  - ít ô, mạch chuyện rõ: Vấn đề → Giải pháp → 5 bước → từng câu hỏi lớn;
  - mỗi ô code là một form (Colab bấm Run mới thấy code), output là biểu đồ + bảng + 1–3 gạch đầu dòng;
  - chi tiết kỹ thuật dài (S0–S9, công thức S6, băng thông, thư viện, nguồn dữ liệu) đưa xuống phụ lục.

Thứ tự chạy vẫn giữ đúng các nguyên tắc cũ:
  1. nạp `sim.zip` (input duy nhất), chạy demo 11.11 / 5G_SA / seed 7 bằng mô hình kèm sẵn — KHÔNG train;
  2. đọc kết quả, so 5 mạng, so B2 công thức với B2 LightGBM, soi 3 khối AI 1–3;
  3. mục 7 là tuỳ chọn (mặc định RUN_TRAIN=False → Run all không tốn thời gian train);
     bật True mới sinh dữ liệu + huấn luyện lại; mô hình gốc luôn được sao lưu và khôi phục;
  4. chạy pytest và in tổng hợp kết quả cuối ngay trong notebook (không cần tải zip).
"""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "colab-smart-wms.ipynb"
BUILD = (
    "2026-12-23 · v7 · 5G SA + băng thông 5 cụm camera/AGV + 1 s · "
    "S6 đồng bộ W + ánh xạ AI 1–3"
)


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(True)}


def code(text: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": text.strip("\n").splitlines(True),
    }


cells = [
    # ------------------------------------------------------------------ bìa
    md(r"""
# Smart WMS 5G
### Dự báo điểm nghẽn và đề xuất điều phối nhân lực trong kho thương mại điện tử

**Vấn đề:** ngày cao điểm như 11.11, đơn dồn về, một khâu bị ứ làm cả kho chậm theo. Nhìn thấy hàng đã ứ mới điều người thì đã muộn.

**Giải pháp:** nhìn trước **15 phút**, cảnh báo khu sắp nghẽn và đề xuất chuyển người.

| 1. Thu dữ liệu | 2. Dự báo | 3. Cảnh báo | 4. Điều phối | 5. Người duyệt |
|:-:|:-:|:-:|:-:|:-:|
| Trạng thái 5 khu qua mạng 5G | **AI 1** · LightGBM | **AI 2** · xác suất nghẽn & tỷ lệ tải | **AI 3** · tối ưu CP-SAT | Trưởng ca quyết định |

5 khu: Nhận hàng → Cất hàng → Lấy hàng → Đóng gói & phân loại → Xuất hàng

> Toàn bộ số liệu dưới đây đến từ **mô phỏng**, chưa phải đo tại kho thật.
"""),
    # ------------------------------------------------------------------ chuẩn bị
    md(
        "## Chuẩn bị\n"
        "Bấm **Runtime → Run all**, rồi chọn file `sim.zip` khi được hỏi. "
        "Ô dưới tự cài thư viện còn thiếu, chạy demo và so sánh 5 mạng — khoảng **2–3 phút** trên Colab CPU, không cần GPU.\n\n"
        "**Bản:** " + BUILD + " — ô đầu tiên in đúng nhãn này là bản mới.\n\n"
        "> Mục 7 *(sinh dữ liệu + huấn luyện lại)* là **tuỳ chọn**, mặc định `RUN_TRAIN = False` nên Run all sẽ bỏ qua. "
        "Muốn chạy, bật `True` trong ô 7a."
    ),
    # ------------------------------------------------------------------ setup
    code(r'''
#@title Nạp mô phỏng và chạy { display-mode: "form" }
import glob, html, importlib.util, json, os, pathlib, platform, shutil, subprocess, sys, tempfile, time, zipfile
from IPython.display import display, Markdown, HTML
import matplotlib
import matplotlib.pyplot as plt

NOTEBOOK_BUILD = "2026-12-23 · v7 · 5G SA + băng thông 5 cụm camera/AGV + 1 s · S6 đồng bộ W + ánh xạ AI 1–3"
T0 = time.time()
COLAB = "google.colab" in sys.modules or bool(os.environ.get("COLAB_RELEASE_TAG"))
ROOT = pathlib.Path(os.environ.get("WMS_ROOT") or ("/content" if COLAB else tempfile.mkdtemp(prefix="smart-wms-"))).resolve()
ROOT.mkdir(parents=True, exist_ok=True)

# 1) Thư viện — chỉ cài thứ còn thiếu
NEED = {
    "simpy": "simpy>=4.1",
    "ortools": "ortools>=9.8",
    "pyarrow": "pyarrow>=14",
    "lightgbm": "lightgbm>=4.0",
    "sklearn": "scikit-learn>=1.4",
    "pytest": "pytest>=8",
    "jinja2": "jinja2>=3.1",
}
missing = [pkg for mod, pkg in NEED.items() if importlib.util.find_spec(mod) is None]
if missing:
    print("Đang cài thư viện còn thiếu:", ", ".join(missing))
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", *missing], check=True)

import numpy as np
import pandas as pd
import yaml

plt.rcParams.update({
    "font.size": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.dpi": 110,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
})

# 2) Input duy nhất của notebook: sim.zip
def _find_zip():
    cand = []
    if os.environ.get("SIM_ZIP"):
        cand.append(pathlib.Path(os.environ["SIM_ZIP"]))
    for folder in (pathlib.Path.cwd(), ROOT, pathlib.Path("/content")):
        if folder.exists():
            cand.extend(sorted(folder.glob("sim*.zip")))
    for p in cand:
        if p.exists():
            return p
    from google.colab import files
    return pathlib.Path(next(iter(files.upload())))

ZIP = _find_zip()
CODE = ROOT / "code"
if CODE.exists():
    os.chdir(ROOT)
    shutil.rmtree(CODE)
CODE.mkdir(parents=True)
with zipfile.ZipFile(ZIP) as zf:
    zf.extractall(CODE)
found = sorted(CODE.rglob("wms_sim/run.py"))
assert found, "Không thấy wms_sim/run.py trong sim.zip — kiểm tra lại cấu trúc zip"
SIM_DIR = found[0].parents[1]
os.chdir(SIM_DIR)
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

WH = yaml.safe_load(open(SIM_DIR / "configs/warehouse.yaml", encoding="utf-8"))
NET = yaml.safe_load(open(SIM_DIR / "configs/network_profiles.yaml", encoding="utf-8"))
POL = yaml.safe_load(open(SIM_DIR / "configs/policy.yaml", encoding="utf-8"))

ZONE_IDS = [z["id"] for z in WH["zones"]]
ZNAME = {z["id"]: z["name"] for z in WH["zones"]}
BUF = {z["id"]: z["stations"] * z["buffer_per_station"] for z in WH["zones"]}
PROD_MIN = {z["id"]: float(z["units_per_staff_hour"]["value"]) / 60.0 for z in WH["zones"]}
_h0, _m0 = (int(v) for v in str(WH["sim"]["start_clock"]).split(":"))

def clock(t):
    m = _h0 * 60 + _m0 + int(round(t))
    return f"{m // 60:02d}:{m % 60:02d}"

from wms_sim.core.alerts import LABELS

OUT = ROOT / "out" / "11.11__5G_SA__seed7"
COMP = ROOT / "out" / "comparison"

# 3) Chạy một lệnh wms_sim và báo lỗi rõ ràng nếu có
def wms_run(args, out_dir, label="lệnh"):
    t = time.time()
    r = subprocess.run(
        [sys.executable, "-m", *args, "--out", str(out_dir)],
        cwd=SIM_DIR, capture_output=True, text=True,
    )
    if r.returncode:
        print(r.stdout[-1500:])
        print(r.stderr[-1500:])
        raise RuntimeError(f"{label} lỗi (mã thoát {r.returncode})")
    return time.time() - t

def b2_summary(run_dir, h=15):
    m = json.load(open(pathlib.Path(run_dir) / "metrics.json", encoding="utf-8"))
    r = m["models"]["B2"][str(h)]
    e = m["early_warning"]
    return {
        "mae": r["mae"], "rmse": r["rmse"], "f1": r["f1"], "pr_auc": r["pr_auc"],
        "alerts": r["alerts"], "lead": e["mean_lead_min"], "detected": e["detection_rate"],
        "onsets": e["onsets"], "hits": e["detected"],
    }

# 4) Demo 11.11 / 5G_SA / seed 7 — dùng mô hình kèm sẵn, KHÔNG train
demo_sec = wms_run(
    ["wms_sim.run", "--scenario", "11.11", "--network", "5G_SA", "--seed", "7"],
    OUT, "demo 11.11 / 5G_SA / seed 7",
)
# 5) Cùng ngày 11.11 / seed 7 qua 5 profile mạng
comp_sec = wms_run(
    ["wms_sim.run", "--scenario", "11.11", "--all-networks", "--seed", "7"],
    COMP, "so sánh 5 mạng",
)

fm = json.load(open(OUT / "forecast_meta.json", encoding="utf-8"))
mm = json.load(open(OUT / "metrics.json", encoding="utf-8"))
budget = json.load(open(OUT / "traffic_budget.json", encoding="utf-8"))
ew0 = mm["early_warning"]
_nfiles = sum(1 for p in CODE.rglob("*") if p.is_file())

print(NOTEBOOK_BUILD)
print(f"   Python {platform.python_version()} · {'Colab' if COLAB else 'Jupyter/local'} · {ZIP.name} ({_nfiles} file) · tổng {time.time() - T0:.0f}s")
print(f"   Demo 11.11 / 5G_SA / seed 7: {demo_sec:.0f}s · B2 = {fm['b2_source']} · F1@15′ = {mm['models']['B2']['15']['f1']:.3f} · cảnh báo sớm {ew0['detected']}/{ew0['onsets']} đợt")
print(f"   So sánh 5 mạng: {comp_sec:.0f}s · {len(pd.read_csv(COMP / 'comparison.csv'))} profile")
print(f"   Giả định: telemetry {WH['sim']['telemetry_period_s']} s · H = {WH['sim']['horizons_min']}′ · cần {budget['required_uplink_mbps']:.1f} Mbps UL · τ = {POL['forecast']['alert_threshold']['value']}")
print(f"   Kết quả: {ROOT / 'out'} · code đã ẩn dạng form (bấm Run để xem nếu cần)")
'''),
    # ------------------------------------------------------------------ 1
    md(r"""
## 1. Một tình huống cụ thể
Hệ thống nhìn thấy gì, dự báo gì và đề xuất gì ở **11:05** — lúc Lấy hàng bắt đầu quá tải.
"""),
    code(r'''
#@title Xem tình huống lúc 11:05 { display-mode: "form" }
H = int(mm["primary_horizon"])
TAU = float(POL["forecast"]["alert_threshold"]["value"])
truth = pd.read_parquet(OUT / "ground_truth.parquet")
feat = pd.read_parquet(OUT / "features.parquet")
fc = pd.read_parquet(OUT / "forecast.parquet")
rec_doc = json.load(open(OUT / "recommendation.json", encoding="utf-8"))
recs = rec_doc["recommendations"]
T = int(recs[0]["tick_min"])

now = feat[(feat.H == H) & (feat.tick_min == T)].set_index("zone")["queue_now"]
f15 = fc[(fc.model == "B2") & (fc.H == H) & (fc.tick_min == T)].set_index("zone")
later = truth[truth.tick_min == T + H].set_index("zone")

rows = []
for z in ZONE_IDS:
    rows.append({
        "Khu": ZNAME[z],
        f"Đang chờ lúc {clock(T)}": int(round(now[z])),
        f"AI dự báo lúc {clock(T + H)}": round(float(f15.loc[z, "queue_pred"]), 1),
        "Nguy cơ nghẽn": float(f15.loc[z, "p_congested"]),
        f"Thực tế lúc {clock(T + H)}": int(round(later.loc[z, "queue_len"])),
        "Ngưỡng nghẽn": int(BUF[z]),
    })
tab = pd.DataFrame(rows)
display(
    tab.style.hide(axis="index")
    .format({
        f"Đang chờ lúc {clock(T)}": "{:.0f}",
        f"AI dự báo lúc {clock(T + H)}": "{:.1f}",
        f"Thực tế lúc {clock(T + H)}": "{:.0f}",
        "Nguy cơ nghẽn": "{:.0%}",
        "Ngưỡng nghẽn": "{:.0f}",
    })
    .background_gradient(subset=["Nguy cơ nghẽn"], cmap="OrRd", vmin=0, vmax=1)
    .set_properties(subset=["Nguy cơ nghẽn"], **{"font-weight": "bold"})
)

for r in recs:
    mlines = "\n".join(
        f"> ### Chuyển **{m['count']} người** từ **{ZNAME[m['from']]}** sang **{ZNAME[m['to']]}** (đi bộ {m['walk_min']:.0f} phút)"
        for m in r["moves"]
    )
    display(Markdown(f"**Đề xuất lúc {r['clock']}:**\n\n{mlines}"))
display(Markdown(
    f"Cột *Thực tế* là diễn biến khi **chưa** chuyển người, dùng để kiểm tra dự báo. "
    f"Nguy cơ nghẽn là xác suất AI 1 dự báo vượt ngưỡng đệm trong {H} phút tới."
))
'''),
    # ------------------------------------------------------------------ 2
    md(r"""
## 2. Diễn biến cả ngày ở hai khu hay nghẽn
Đường xanh là hàng chờ thật; đường đứt đỏ là ngưỡng nghẽn. Tam giác cam là lúc AI 1 báo nguy cơ nghẽn cho 15 phút sau.
"""),
    code(r'''
#@title Vẽ biểu đồ cả ngày { display-mode: "form" }
truth = pd.read_parquet(OUT / "ground_truth.parquet")
fc = pd.read_parquet(OUT / "forecast.parquet")
H = 15
fc_b2 = fc[(fc.model == "B2") & (fc.H == H)]

fig, axes = plt.subplots(2, 1, figsize=(11, 6.2), sharex=True)
for ax, z in zip(axes, ["picking", "packing"]):
    g = truth[truth.zone == z].sort_values("tick_min")
    for a, b in WH["orders"]["peak_windows_min"]:
        ax.axvspan(a, b, color="#f4d03f", alpha=0.12, lw=0)
    ax.plot(g.tick_min, g.queue_len, lw=1.8, color="#1f5fa8", label="Hàng đang chờ (thực tế)")
    ax.axhline(BUF[z], color="#c0392b", ls="--", lw=1.3, label=f"Ngưỡng nghẽn = {BUF[z]} đơn")
    al = fc_b2[(fc_b2.zone == z) & (fc_b2.p_congested >= TAU)]
    ymax = max(float(g.queue_len.max()), BUF[z])
    ax.plot(al.tick_min, np.full(len(al), -0.07 * ymax), "^", color="#e67e22", ms=5,
            label=f"Cảnh báo B2 (p ≥ {TAU:.0%})")
    ax.set_ylim(-0.10 * ymax, ymax * 1.10)
    ax.set_title(ZNAME[z])
    ax.set_ylabel("Số đơn chờ")
    ax.grid(axis="y", alpha=0.2)
axes[0].legend(frameon=False, ncol=3, fontsize=9, loc="upper left")
axes[1].set_xticks(range(0, 721, 60), [clock(x) for x in range(0, 721, 60)])
axes[1].set_xlabel("Giờ trong ngày mô phỏng (08:00–20:00) — vùng vàng nhạt là 2 cửa sổ cao điểm")
plt.tight_layout()
plt.show()

n_pick = int(((truth.zone == "picking") & truth.congested).sum())
n_pack = int(((truth.zone == "packing") & truth.congested).sum())
a_pick = len(fc_b2[(fc_b2.zone == "picking") & (fc_b2.p_congested >= TAU)])
a_pack = len(fc_b2[(fc_b2.zone == "packing") & (fc_b2.p_congested >= TAU)])
print(f"→ Nghẽn thật (hàng chờ ≥ ngưỡng): Lấy hàng {n_pick}/721 tick, Đóng gói {n_pack}/721 tick. "
      f"Cảnh báo B2: {a_pick} và {a_pack} tick; 3 khu còn lại không nghẽn.")
'''),
    # ------------------------------------------------------------------ 3
    md(r"""
## 3. AI có tốt hơn cách tính thông thường không?
So ba mức trên cùng ngày demo 11.11 / 5G SA / seed 7: **B0** giữ nguyên, **B1** công thức chất lỏng, **B2** AI (LightGBM học phần dư của B1).
"""),
    code(r'''
#@title So sánh độ chính xác { display-mode: "form" }
H = int(mm["primary_horizon"])
models = ("B0", "B1", "B2")
colors = {"B0": "#b8b8b8", "B1": "#8a9bb0", "B2": "#1f8a5f"}
hs = sorted(int(x) for x in mm["models"]["B2"])
x = np.arange(len(hs))
w = 0.26

fig, axes = plt.subplots(1, 2, figsize=(12.4, 3.9))
for i, k in enumerate(models):
    mae = [mm["models"][k][str(h)]["mae"] for h in hs]
    f1 = [mm["models"][k][str(h)]["f1"] for h in hs]
    axes[0].bar(x + (i - 1) * w, mae, w, label=k, color=colors[k])
    axes[1].bar(x + (i - 1) * w, f1, w, label=k, color=colors[k])
axes[0].set_title("Sai số hàng chờ — MAE (càng thấp càng tốt)")
axes[0].set_ylabel("Số đơn chờ")
axes[0].set_ylim(0, max(mm["models"][k][str(h)]["mae"] for k in models for h in hs) * 1.25)
axes[1].set_title("Phân loại nghẽn — F1 (càng cao càng tốt)")
axes[1].set_ylabel("F1")
axes[1].set_ylim(0, 1)
for ax in axes:
    ax.set_xticks(x, [f"{h}′" for h in hs])
    ax.set_xlabel("Chân trời dự báo H (phút)")
    ax.grid(axis="y", alpha=0.2)
    ax.legend(frameon=False, ncol=3, fontsize=9, loc="upper right")
plt.tight_layout()
plt.show()

b = {k: mm["models"][k][str(H)] for k in models}
e = mm["early_warning"]
target = float(POL["evaluation"]["early_warning_target_min"])
rows = [
    f"| Mức tại H = {H}′ | MAE | RMSE | F1 | PR-AUC | Số báo động |",
    "|---|---:|---:|---:|---:|---:|",
    f"| B0 · giữ nguyên | {b['B0']['mae']:.3f} | {b['B0']['rmse']:.3f} | {b['B0']['f1']:.3f} | {b['B0']['pr_auc']:.3f} | {b['B0']['alerts']} |",
    f"| B1 · công thức chất lỏng | {b['B1']['mae']:.3f} | {b['B1']['rmse']:.3f} | {b['B1']['f1']:.3f} | {b['B1']['pr_auc']:.3f} | {b['B1']['alerts']} |",
    f"| **B2 · AI (LightGBM)** | **{b['B2']['mae']:.3f}** | **{b['B2']['rmse']:.3f}** | **{b['B2']['f1']:.3f}** | **{b['B2']['pr_auc']:.3f}** | **{b['B2']['alerts']}** |",
]
verdict = "đạt" if e["mean_lead_min"] >= target else "chưa đạt"
display(Markdown(
    "\n".join(rows) + "\n\n"
    f"- AI giảm MAE **{1 - b['B2']['mae'] / b['B0']['mae']:.0%}** so với giữ nguyên (B0) và **{1 - b['B2']['mae'] / b['B1']['mae']:.0%}** so với công thức (B1).\n"
    f"- Bắt được **{e['detected']}/{e['onsets']} đợt nghẽn = {e['detection_rate']:.1%}**, báo trước trung bình **{e['mean_lead_min']:.1f} phút** "
    f"(trung vị {e['median_lead_min']:.1f}′, nhỏ nhất {e['min_lead_min']:.1f}′) — mục tiêu {target:.0f}′: **{verdict}**.\n"
    f"- Seed 7 không nằm trong tập train (8–27) hay test (28–37) của mô hình kèm sẵn."
))
'''),
    # ------------------------------------------------------------------ 4
    md(r"""
## 4. Vì sao chọn 4MP H.265 trên 5G?

**Hệ thống được ràng buộc chạy trên 5G SA + MEC.** 25 camera IP **4MP H.265** (5 cụm × 5 camera) là nguồn băng thông chiều lên lớn nhất:

- Mỗi camera **4 Mbps** (H.265 tiết kiệm ~40–50% bitrate so với H.264 cùng chất lượng; 4MP đủ chi tiết cho ghi hình/phân tích tại MEC mà không đội bitrate như 4K). Cộng 10% overhead → **4,4 Mbps/camera**.
- Mỗi cụm 5 camera: **22 Mbps**; toàn kho 25 camera: **110 Mbps**.
- Cộng video AGV 16 + metadata AI tại MEC 2,5 + điều khiển AGV 1,6 + telemetry khu 0,1 + PDA/máy quét/cảm biến 5,0 → **135,2 Mbps**; dự phòng 1,25× → **cần 169,0 Mbps chiều lên**.

Vì sao mạng khác không thay thế được (kết quả mô phỏng seed 7, **giả định**, không phải số đo thực địa):

- **5G SA + MEC**: 400 Mbps, có slicing eMBB + URLLC riêng 30 Mbps → **ĐẠT** (video nhận 100%, on-time 100%, tuổi dữ liệu p95 1 s).
- **5G NSA**: 120 Mbps < 169 Mbps, thiếu slicing/URLLC → video nhận 88,2%, on-time 88,8% → KHÔNG ĐẠT.
- **4G**: 20 Mbps → video 10,35%, on-time 14,79% → KHÔNG ĐẠT.
- **Wi-Fi 6**: 150 Mbps khi tốt nhưng chỉ còn 8 Mbps khi kênh xấu (Gilbert–Elliott, mất gói theo cụm) → on-time 91,8%, tuổi dữ liệu p95 12 s, max 73 s → KHÔNG ĐẠT.
- **OUTAGE 10 phút**: tuổi dữ liệu max 601 s dù năng lực trung bình 394,4 Mbps → KHÔNG ĐẠT.

Camera không chạy CV/YOLO/đếm hàng chờ: hàng chờ lấy từ WMS/SimPy 1 s/lần; camera gửi video H.265 4 Mbps về MEC, còn AI tại MEC sinh metadata (~0,1 Mbps/camera) được tính trong nhóm video/eMBB của ngân sách chiều lên. **GPON/Metro** chỉ là backhaul có dây/dự phòng (giả định triển khai), không phải một profile mô phỏng.

Ô dưới đọc `traffic_budget.json`, in lại phép tính ngân sách và so 5 mạng:
"""),
    code(r'''
#@title Ngân sách 4MP H.265 + so 5 mạng { display-mode: "form" }
comp = pd.read_csv(COMP / "comparison.csv").set_index("network")
budget = json.load(open(OUT / "traffic_budget.json", encoding="utf-8"))
a, cls, d = budget["assumptions"], budget["classes_mbps"], budget["demand_mbps"]
required = float(budget["required_uplink_mbps"])
per_cam = a["camera_mbps"] * a["camera_overhead_factor"]
per_cluster = budget["per_cluster_camera_mbps"]
labels = {
    "camera_video": "Camera IP 4MP H.265 (+10% overhead)",
    "agv_video": "Video AGV",
    "ai_metadata": "Metadata AI tại MEC",
    "agv_control": "Điều khiển AGV",
    "zone_telemetry": "Telemetry khu",
    "other_endpoints": "PDA/máy quét/cảm biến",
}
rows = [
    "| Hạng mục | Cách tính | Mbps |",
    "|---|---|---:|",
    f"| 1 camera 4MP H.265 | {a['camera_mbps']:.1f} × {a['camera_overhead_factor']:.2f} overhead | **{per_cam:.1f}** |",
    f"| 1 cụm 5 camera | 5 × {per_cam:.1f} | **{per_cluster:.1f}** |",
    f"| {a['cameras_total']} camera toàn kho | {a['cameras_total']} × {per_cam:.1f} | **{cls['camera_video']:.1f}** |",
]
for key, lab in labels.items():
    if key != "camera_video":
        rows.append(f"| {lab} | — | {cls[key]:.1f} |")
rows += [
    f"| **Tổng nhu cầu** | video/eMBB {d['video_embb']:.1f} + realtime/URLLC {d['realtime_urllc']:.1f} | **{d['total']:.1f}** |",
    f"| **Cần cho vận hành** | × dự phòng {a['design_headroom_factor']:.2f} | **{required:.1f}** |",
]
display(Markdown("\n".join(rows)))

s = budget["sensitivity_high_res"]
display(Markdown(
    f"- **4MP H.265** đủ chi tiết cho ghi hình/phân tích tại MEC mà không đội bitrate như 4K; H.265 tiết kiệm ~40–50% so với H.264. "
    f"Camera AI nhúng vẫn cần luồng 4 Mbps về MEC. Seed 7: 5G SA 400 Mbps ≥ {required:.1f} Mbps.\n"
    f"- Kịch bản biên 8 Mbps/camera (4K/8MP): camera {s['camera_video_mbps']:.1f} → tổng {s['total_demand_mbps']:.1f} → cần {s['required_uplink_mbps']:.1f} Mbps; "
    "chỉ kiểm tra biên năng lực, không chạy lại chuỗi video.\n"
    "- **Ràng buộc hệ thống:** chỉ 5G SA + MEC có slicing eMBB/URLLC và đủ UL; 4G/Wi-Fi 6/5G NSA chỉ là đối chứng hoặc dự phòng. "
    "GPON/Metro là backhaul có dây (giả định triển khai), không phải profile mô phỏng."
))

nets = list(comp.index)
colors = ["#1f8a5f" if v == "ĐẠT" else "#c96a5a" for v in comp["traffic_verdict"]]

fig, axes = plt.subplots(1, 2, figsize=(12.4, 3.9))
bars = axes[0].bar(nets, comp["capacity_mbps"], color=colors)
axes[0].bar_label(bars, fmt="%.0f", padding=2)
axes[0].axhline(required, color="black", ls="--", lw=1.2, label=f"Cần {required:.0f} Mbps")
axes[0].set_title("Năng lực tải lên (Mbps) theo profile mạng")
axes[0].set_ylabel("Mbps")
axes[0].set_ylim(0, max(comp["capacity_mbps"].max(), required) * 1.30)
axes[0].legend(frameon=False, fontsize=9, loc="upper right")

xx = np.arange(len(nets))
ww = 0.36
axes[1].bar(xx - ww / 2, comp["video_carry_share"] * 100, ww, color="#2e86c1", label="Video nhận được")
axes[1].bar(xx + ww / 2, comp["on_time_share"] * 100, ww, color="#f39c12", label="Video on-time ≤ 1 s")
axes[1].axhline(99, color="black", ls="--", lw=1.2, label="Ngưỡng 99%")
axes[1].set_title("Tỷ lệ video nhận / on-time (%)")
axes[1].set_ylabel("%")
axes[1].set_ylim(0, 125)
axes[1].set_xticks(xx, nets)
axes[1].legend(frameon=False, ncol=3, fontsize=8.5, loc="upper right")
for ax in axes:
    ax.grid(axis="y", alpha=0.2)
plt.tight_layout()
plt.show()

rows = [
    "| Mạng | Năng lực UL (Mbps) | Video nhận | On-time 1 s | Trễ video p95 (s) | Tuổi dữ liệu p95 / max (s) | Kết luận |",
    "|---|---:|---:|---:|---:|---:|---|",
]
for n, r in comp.iterrows():
    verdict = f"**{r['traffic_verdict']}**" if r["traffic_verdict"] == "ĐẠT" else r["traffic_verdict"]
    rows.append(
        f"| {n} | {r['capacity_mbps']:.1f} | {r['video_carry_share']:.2%} | {r['on_time_share']:.2%} | "
        f"{r['traffic_delay_p95_s']:.3f} | {r['data_age_p95_s']:.1f} / {r['data_age_max_s']:.0f} | {verdict} |"
    )
display(Markdown("\n".join(rows)))
nsa, g4, wifi, out = (comp.loc[k] for k in ("5G_NSA", "4G", "WIFI6", "OUTAGE"))
display(Markdown(
    f"- **5G SA là cấu hình duy nhất ĐẠT** (UL 400 Mbps ≥ {required:.0f} Mbps, video nhận 100%, on-time 100%, trễ p95 0,022 s).\n"
    f"- **5G NSA** {nsa['capacity_mbps']:.0f} Mbps < {required:.0f} Mbps, thiếu slicing/URLLC → video {nsa['video_carry_share']:.1%}, on-time {nsa['on_time_share']:.1%}: KHÔNG ĐẠT.\n"
    f"- **4G** {g4['capacity_mbps']:.0f} Mbps → video {g4['video_carry_share']:.2%}, on-time {g4['on_time_share']:.2%}: KHÔNG ĐẠT.\n"
    f"- **Wi-Fi 6** {wifi['capacity_mbps']:.1f} Mbps trung bình nhưng 150/8 Mbps theo kênh (Gilbert–Elliott) → on-time {wifi['on_time_share']:.1%}, "
    f"tuổi dữ liệu p95 {wifi['data_age_p95_s']:.1f} s / max {wifi['data_age_max_s']:.0f} s: KHÔNG ĐẠT.\n"
    f"- **OUTAGE 10′** → tuổi dữ liệu max {out['data_age_max_s']:.0f} s dù năng lực trung bình {out['capacity_mbps']:.1f} Mbps: KHÔNG ĐẠT.\n"
    "- **Vì sao mạng khác không thay thế được:** thiếu UL (169 Mbps) và/hoặc thiếu slicing/URLLC, hoặc mất ổn định theo cụm (Wi-Fi 6) làm video trễ >1 s và dữ liệu stale."
))
'''),
    # ------------------------------------------------------------------ 5
    md(r"""
## 5. AI nằm ở đâu?
| Việc | Công cụ | Loại | Phase |
|---|---|---|---|
| **AI 1 · Dự báo khối lượng công việc** (hàng chờ, nguy cơ nghẽn) | LightGBM (B2: phần dư B1 + classifier) | Học máy | S5 |
| **AI 2 · Phát hiện điểm nghẽn** | `p_congested` + `ρ̂ = W / (C × H)`, thang 4 mức | Công thức + luật | S5, S9 |
| **AI 3 · Điều phối nhân lực** | CP-SAT (OR-Tools) | Tối ưu ràng buộc nguyên | S6 |
| **5. Chốt phương án** | Trưởng ca (mô phỏng 72% duyệt / 15% sửa / 13% từ chối) | Con người | S7 |

**Chỉ B2 là mô hình học máy.** AI 2 không phải mạng phát hiện bất thường riêng; AI 3 không phải LP/GA. Không có LLM hay API AI bên ngoài, không dùng một mô hình AI duy nhất cho mọi việc.
"""),
    code(r'''
#@title Ba khối AI trên kết quả demo (11:05) { display-mode: "form" }
from wms_sim.core.alerts import classify, load_ratio, queue_wait_min, staff_needed, workload

H = int(mm["primary_horizon"])
T = int(recs[0]["tick_min"])
b2 = fc[(fc.model == "B2") & (fc.H == H) & (fc.tick_min == T)][["zone", "p_congested", "queue_pred"]]
cur = feat[(feat.H == H) & (feat.tick_min == T)][
    ["zone", "queue_now", "arrival_rate_5m", "capacity_per_min"]
].merge(b2, on="zone", how="left")
tier_cfg = dict(POL["alerts"]["tiers"])
tier_cfg["guard"] = POL["alerts"]["guard"]

pred_col = f"AI 1 · dự báo +{H}′"
rows = []
for _, r in cur.iterrows():
    z = r["zone"]
    w = workload(r["queue_now"], r["arrival_rate_5m"], H)
    rho = load_ratio(r["queue_now"], r["arrival_rate_5m"], r["capacity_per_min"], H)
    wait = queue_wait_min(r["queue_now"], r["arrival_rate_5m"])
    tier = LABELS[classify(rho, r["queue_now"], wait, tier_cfg)]
    need = max(1, int(staff_needed(r["queue_now"], r["arrival_rate_5m"], H, PROD_MIN[z])))
    rows.append({
        "Khu": ZNAME[z],
        "Hàng chờ": int(round(r["queue_now"])),
        pred_col: round(float(r["queue_pred"]), 1),
        "AI 1 · p(nghẽn)": float(r["p_congested"]),
        "AI 2 · W": round(w, 1),
        "AI 2 · ρ̂": round(rho, 2),
        "AI 2 · mức": tier,
        "AI 3 · nhu cầu": need,
    })
ai_tab = pd.DataFrame(rows).sort_values("AI 1 · p(nghẽn)", ascending=False)
display(
    ai_tab.style.hide(axis="index")
    .format({pred_col: "{:.1f}", "AI 1 · p(nghẽn)": "{:.1%}", "AI 2 · W": "{:.1f}", "AI 2 · ρ̂": "{:.2f}"})
    .background_gradient(subset=["AI 1 · p(nghẽn)"], cmap="OrRd", vmin=0, vmax=1)
)

al, ew, ac = mm["alerts"], mm["early_warning"], mm["actions"]
counts_txt = " · ".join(f"{LABELS[k]} {v}" for k, v in al["counts"].items())
lines = "\n".join(f"- {r['explain_text']}" for r in recs)
guard = POL["alerts"]["guard"]
display(Markdown(
    f"**AI 2 · toàn ngày ({al['rows']} tick-khu):** {counts_txt}. Có {al['guard_downgrades']} lần hạ mức vì chốt chặn tải ngắn "
    f"(hàng chờ < {guard['min_backlog_units']} đơn hoặc non hơn {guard['min_wait_min']}′ — ví dụ Đóng gói tại 11:05 có ρ̂ ≈ 0,98 nhưng hàng chờ 0).  \n"
    f"**AI 2 · cảnh báo sớm B2:** phát hiện {ew['detected']}/{ew['onsets']} đợt ({ew['detection_rate']:.1%}), báo trước TB {ew['mean_lead_min']:.1f}′.  \n"
    f"**AI 3 · CP-SAT · H = {rec_doc['horizon_min']}′:** {len(recs)} đề xuất, {rec_doc['total_moves']} lượt chuyển người — "
    f"`nhu cầu` là mục tiêu cho solver, không phải số người cuối cùng:\n\n{lines}\n\n"
    f"**S7 · trưởng ca (mô phỏng):** duyệt {ac['decisions'].get('approve', 0)}/{ac['proposals']} đề xuất ({ac['approval_rate']:.0%}), "
    f"trễ TB {ac['avg_latency_min']:.1f}′; chế độ chạy bóng nên chưa đổi nhân lực thật."
))
'''),
    # ------------------------------------------------------------------ 6
    md(r"""
## 6. B2: công thức hay học máy?
Muốn biết mô hình đóng góp bao nhiêu thì tắt nó đi rồi chạy lại **cùng seed 7**. Bản công thức trộn B1/B0 theo độ tin cậy dữ liệu; bản LightGBM học phần dư `y − B1`.
"""),
    code(r'''
#@title Bật/tắt LightGBM trên cùng ngày { display-mode: "form" }
cfg_dir = pathlib.Path(tempfile.mkdtemp(prefix="cfg-formula-"))
for f in (SIM_DIR / "configs").glob("*.yaml"):
    (cfg_dir / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
pol_path = cfg_dir / "policy.yaml"
pol_path.write_text(
    pol_path.read_text(encoding="utf-8").replace("use_learned: true", "use_learned: false"),
    encoding="utf-8",
)
OUT_FORMULA = ROOT / "out" / "11.11__5G_SA__seed7_formula"
wms_run(
    ["wms_sim.run", "--config", str(cfg_dir), "--scenario", "11.11", "--network", "5G_SA", "--seed", "7"],
    OUT_FORMULA, "B2 công thức",
)

b0, b1 = mm["models"]["B0"]["15"], mm["models"]["B1"]["15"]
ct, lgb = b2_summary(OUT_FORMULA), b2_summary(OUT)
rows = [
    "| Mức B2 tại H = 15′ | MAE | RMSE | F1 | PR-AUC | Cảnh báo sớm |",
    "|---|---:|---:|---:|---:|---|",
    f"| B0 · giữ nguyên (tham chiếu) | {b0['mae']:.3f} | {b0['rmse']:.3f} | {b0['f1']:.3f} | {b0['pr_auc']:.3f} | — |",
    f"| B1 · chất lỏng (tham chiếu) | {b1['mae']:.3f} | {b1['rmse']:.3f} | {b1['f1']:.3f} | {b1['pr_auc']:.3f} | — |",
    f"| B2 · **công thức** (tắt học máy) | {ct['mae']:.3f} | {ct['rmse']:.3f} | {ct['f1']:.3f} | {ct['pr_auc']:.3f} | {ct['hits']}/{ct['onsets']} đợt · {ct['lead']:.1f}′ |",
    f"| **B2 · LightGBM** (mô hình kèm sẵn) | **{lgb['mae']:.3f}** | **{lgb['rmse']:.3f}** | **{lgb['f1']:.3f}** | **{lgb['pr_auc']:.3f}** | {lgb['hits']}/{lgb['onsets']} đợt · {lgb['lead']:.1f}′ |",
]
display(Markdown("\n".join(rows)))
display(Markdown(
    f"- LightGBM giảm MAE **{1 - lgb['mae'] / ct['mae']:.1%}** so với B2 công thức, tăng F1 **{ct['f1']:.3f} → {lgb['f1']:.3f}**, "
    f"PR-AUC **{ct['pr_auc']:.3f} → {lgb['pr_auc']:.3f}** và giảm báo động **{ct['alerts']} → {lgb['alerts']}**.\n"
    f"- Bản công thức bắt **{ct['hits']}/{ct['onsets']}** đợt với lead TB **{ct['lead']:.1f}′** (LightGBM {lgb['hits']}/{lgb['onsets']}, {lgb['lead']:.1f}′) "
    "nhưng báo động nhiều hơn và xếp hạng rủi ro kém tin cậy hơn.\n"
    "- Vì vậy B2 **LightGBM** được chọn làm mô hình chính; công thức vẫn là đường lùi khi thiếu mô hình."
))
'''),
    # ------------------------------------------------------------------ 7
    md(r"""
## 7. *(Tuỳ chọn)* Sinh dữ liệu & huấn luyện lại
Phần này trả lời: *dữ liệu tự sinh trông thế nào trước khi train, và sau khi train ra sao?* Mọi dòng sinh từ **cùng một bộ luật** trong `configs/warehouse.yaml` (không thêm nhiễu nhân tạo): hồ sơ tải đến ~150 đơn/h, 2 cửa sổ cao điểm 11:00–12:00 và 18:00–19:00, hệ số đỉnh `normal` 1,6× / `11.11` 4,5×, 5 khu nối tiếp, thời gian phục vụ LogNormal (σ = 0,30), telemetry 1 s/lần và mô phỏng băng thông từng giây.

Mặc định `policy.yaml`: train seed **8–27**, test seed **28–37**, 2 kịch bản × 2 mạng = **120 lần chạy**, ~**418.800 dòng** (279.200 train / 139.600 test) — mất khoảng **7–12 phút CPU** (Colab có thể lâu hơn). Train hẹp hơn vẫn chạy nhưng kém hơn rõ rệt, nên muốn số đúng hồ sơ hãy dùng mặc định.

> Bật `RUN_TRAIN = True` ở ô 7a rồi chạy ô 7a và 7b. Mô hình gốc luôn được sao lưu ra `/content/models_goc` và **tự khôi phục** sau khi so sánh xong.
"""),
    code(r'''
#@title 7a. Sinh dữ liệu theo luật (tuỳ chọn) { display-mode: "form" }
RUN_TRAIN = False #@param {type:"boolean"}
DATA_DIR = ROOT / "data"

if not RUN_TRAIN:
    print("Bỏ qua phần tuỳ chọn (RUN_TRAIN = False).")
    print("   Muốn sinh dữ liệu + huấn luyện lại: đổi RUN_TRAIN = True ở ô này rồi chạy lại ô 7a và 7b.")
else:
    t = time.time()
    r = subprocess.run(
        [sys.executable, "-m", "wms_sim.train", "--data-only", "--data", str(DATA_DIR)],
        cwd=SIM_DIR, capture_output=True, text=True,
    )
    if r.returncode:
        print(r.stdout[-2000:])
        print(r.stderr[-2000:])
        raise RuntimeError(f"sinh dữ liệu lỗi (mã {r.returncode})")
    print(f"Sinh dữ liệu xong trong {time.time() - t:.0f}s → {DATA_DIR}")

    meta = json.load(open(DATA_DIR / "dataset_meta.json", encoding="utf-8"))
    print(f"   {meta['rows']:,} dòng · train {meta['splits']['train']:,} / test {meta['splits']['test']:,} · "
          f"train seed {meta['train_seeds']} · test seed {meta['test_seeds']} · hash {meta['config_hash']}")
    df = pd.read_parquet(DATA_DIR / "dataset.parquet")
    print(f"   Kịch bản {meta['scenarios']} × mạng {meta['networks']} × H {WH['sim']['horizons_min']}′")

    t1 = df.groupby(["scenario", "split"]).size().rename("rows").reset_index()
    t1["% nghẽn thật"] = (df.groupby(["scenario", "split"])["y_congested"].mean().values * 100).round(1)
    print("\nSố dòng theo kịch bản × split:")
    display(t1.style.hide(axis="index").format({"rows": "{:,}", "% nghẽn thật": "{:.1f}%"}))

    p = df.groupby(["scenario", "H"])["y_congested"].mean().mul(100).round(1).unstack()
    p.columns = [f"H={int(c)}′" for c in p.columns]
    print("\nTỉ lệ dòng có nhãn nghẽn thật (%) theo kịch bản × chân trời H:")
    display(p.style.format("{:.1f}%"))

    print("\n8 dòng đầu của dataset.parquet:")
    display(df[["seed", "scenario", "network", "tick_min", "zone", "H", "queue_now", "y_queue", "y_congested", "split"]].head(8))

    ex_path = DATA_DIR / "generation_examples.md"
    if ex_path.exists():
        ex_html = html.escape(ex_path.read_text(encoding="utf-8"))
        display(HTML(
            "<details><summary><b>Mở rộng: 7 ví dụ cụ thể cách sinh dữ liệu</b> "
            "(ngân sách băng thông → mạng từng giây → sự kiện S1/S2 → trạng thái S3 → đặc trưng S4 → gắn nhãn)</summary>"
            f"<pre style='white-space:pre-wrap;font-size:12px;line-height:1.35'>{ex_html}</pre></details>"
        ))
'''),
    code(r'''
#@title 7b. Huấn luyện lại + chạy lại demo (tuỳ chọn) { display-mode: "form" }
if not globals().get("RUN_TRAIN", False) or not (ROOT / "data" / "dataset.parquet").exists():
    print("Bỏ qua: chưa bật RUN_TRAIN hoặc chưa có dataset.parquet (chạy ô 7a trước).")
else:
    models = SIM_DIR / "models"
    backup = ROOT / "models_goc"
    DATA_DIR = ROOT / "data"
    if not backup.exists():
        shutil.copytree(models, backup)
        print("Đã sao lưu mô hình kèm sẵn →", backup)
    try:
        t = time.time()
        r = subprocess.run(
            [sys.executable, "-m", "wms_sim.train", "--reuse", "--data", str(DATA_DIR), "--quiet"],
            cwd=SIM_DIR, capture_output=True, text=True,
        )
        if r.returncode:
            print(r.stdout[-2000:])
            print(r.stderr[-2000:])
            raise RuntimeError(f"huấn luyện lỗi (mã {r.returncode})")
        print(f"Huấn luyện lại xong trong {time.time() - t:.0f}s")

        rep = json.load(open(DATA_DIR / "report.json", encoding="utf-8"))
        meta = rep["meta"]
        print(f"   test seed {meta['test_seeds']} · {meta['rows_train']:,} dòng train / {meta['rows_test']:,} dòng test · hash {meta['config_hash']}")
        rows = [
            "| H | MAE B1 | MAE B2 công thức | MAE B2 LightGBM | F1 B2 công thức | F1 B2 LightGBM | PR-AUC B2 LightGBM |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for hh in sorted(rep["per_horizon"], key=int):
            e = rep["per_horizon"][hh]
            rows.append(
                f"| {int(hh)}′ | {e['B1']['mae']:.3f} | {e['B2_formula']['mae']:.3f} | {e['B2_lightgbm']['mae']:.3f} | "
                f"{e['B2_formula']['f1']:.3f} | {e['B2_lightgbm']['f1']:.3f} | {e['B2_lightgbm']['pr_auc']:.3f} |"
            )
        display(Markdown("**Báo cáo trên seed test (mô hình vừa train):**\n\n" + "\n".join(rows)))

        OUT_RETRAIN = ROOT / "out" / "11.11__5G_SA__seed7_retrain"
        wms_run(
            ["wms_sim.run", "--scenario", "11.11", "--network", "5G_SA", "--seed", "7"],
            OUT_RETRAIN, "demo với mô hình vừa train",
        )
        formula_dir = globals().get("OUT_FORMULA", ROOT / "out" / "11.11__5G_SA__seed7_formula")
        sources = [
            ("B2 công thức", formula_dir),
            ("B2 LightGBM kèm sẵn", OUT),
            ("B2 LightGBM vừa train", OUT_RETRAIN),
        ]
        rows = [
            "| Nguồn B2 tại H = 15′ | MAE | F1 | PR-AUC | Lead TB | Phát hiện |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for label, d in sources:
            if not (d / "metrics.json").exists():
                continue
            s = b2_summary(d)
            lead = f"{s['lead']:.1f}′" if s["lead"] is not None else "—"
            rows.append(
                f"| {label} | {s['mae']:.3f} | {s['f1']:.3f} | {s['pr_auc']:.3f} | {lead} | {s['detected']:.1%} |"
            )
        display(Markdown("**Cùng ngày demo 11.11 / 5G_SA / seed 7:**\n\n" + "\n".join(rows)))
        print("→ Nếu train đúng phạm vi mặc định, dòng 'vừa train' phải xấp xỉ 'kèm sẵn'; train hẹp hơn sẽ tệ đi rõ rệt.")
    finally:
        if backup.exists():
            shutil.rmtree(models)
            shutil.copytree(backup, models)
            print("Đã khôi phục mô hình kèm sẵn trong sim/models — các ô sau dùng lại đúng số gốc.")
'''),
    # ------------------------------------------------------------------ 8
    md(r"""
## 8. Kiểm thử & tổng hợp
Bộ **9 test chặn** trong `tests/test_pipeline.py`: công thức S6 (`W`/`N`), hợp đồng artifact, nghẽn chỉ cao điểm, tái lập seed, không rò rỉ tương lai, suy giảm dữ liệu theo mạng, độ tươi 1 s + traffic 5G, ngân sách băng thông & verdict 5 mạng, mô hình LightGBM tuỳ chọn.
"""),
    code(r'''
#@title Chạy bộ kiểm thử { display-mode: "form" }
r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=SIM_DIR)
print("Mã thoát pytest:", r.returncode, "(0 = tất cả test đạt)")
'''),
    code(r'''
#@title Tổng hợp kết quả cuối { display-mode: "form" }
print("═" * 78)
print("TỔNG HỢP KẾT QUẢ ·", NOTEBOOK_BUILD)
print("═" * 78)

m = json.load(open(OUT / "metrics.json", encoding="utf-8"))
h = str(m["primary_horizon"])
r = m["models"]["B2"][h]
e, ac, dq = m["early_warning"], m["actions"], m["data_quality"]
fm = json.load(open(OUT / "forecast_meta.json", encoding="utf-8"))
mi = fm.get("model", {})
print(f"\n[1] DEMO 11.11 / 5G_SA / seed 7 · H = {h}′ · B2 = {fm['b2_source']} (train {mi.get('train_seeds', '?')}, test {mi.get('test_seeds', '?')})")
print(f"    B2: MAE {r['mae']:.3f} · RMSE {r['rmse']:.3f} · F1 {r['f1']:.3f} · PR-AUC {r['pr_auc']:.3f} · alerts {r['alerts']}")
print(f"    Cảnh báo sớm: {e['detected']}/{e['onsets']} đợt ({e['detection_rate']:.1%}) · lead TB {e['mean_lead_min']:.1f}′")
print(f"    Tải (B2@15′): " + " · ".join(f"{LABELS[k]} {v}" for k, v in m["alerts"]["counts"].items()))
print(f"    Dữ liệu: mất gói {dq['drop_rate']:.2%} · tuổi p95 {dq['data_age_p95_s']:.1f} s · stale {dq['stale_share']:.1%} · {dq['events_total']:,} sự kiện")
print(f"    Hành động: {ac['proposals']} đề xuất · duyệt {ac['approval_rate']:.0%} · sửa {ac['modify_rate']:.0%} · từ chối {ac['reject_rate']:.0%} · trễ TB {ac['avg_latency_min']:.1f}′")

print("\n[2] 5 MẠNG (11.11 / seed 7)")
comp = pd.read_csv(COMP / "comparison.csv")
for _, rr in comp.iterrows():
    print(f"    {rr['network']:7s}: UL {rr['capacity_mbps']:5.1f} Mbps · video {rr['video_carry_share']:.1%} · "
          f"on-time {rr['on_time_share']:.1%} · tuổi p95 {rr['data_age_p95_s']:.1f} s → {rr['traffic_verdict']}")

print("\n[3] B2 THEO NGUỒN (cùng demo, H = 15′)")
for label, d in (
    ("công thức", OUT_FORMULA),
    ("LightGBM kèm sẵn", OUT),
    ("LightGBM vừa train", ROOT / "out" / "11.11__5G_SA__seed7_retrain"),
):
    if (d / "metrics.json").exists():
        s = b2_summary(d)
        lead = f"{s['lead']:.1f}′" if s["lead"] is not None else "—"
        print(f"    {label:18s}: MAE {s['mae']:.3f} · F1 {s['f1']:.3f} · PR-AUC {s['pr_auc']:.3f} · lead {lead} · phát hiện {s['detected']:.1%}")

data_meta = ROOT / "data" / "dataset_meta.json"
if data_meta.exists():
    dm = json.load(open(data_meta, encoding="utf-8"))
    print(f"\n[4] DỮ LIỆU TỰ SINH: {dm['rows']:,} dòng · train {dm['splits']['train']:,} / test {dm['splits']['test']:,} · hash {dm['config_hash']}")
    rep_path = ROOT / "data" / "report.json"
    if rep_path.exists():
        rep = json.load(open(rep_path, encoding="utf-8"))
        print(f"    Mô hình vừa train lúc {rep['meta']['trained_at']} · test seed {rep['meta']['test_seeds']}")
else:
    print("\n[4] Dữ liệu tự sinh: chưa chạy (mục 7 tuỳ chọn).")

print(f"\n[5] Thư mục kết quả: {ROOT / 'out'}")
for p in sorted((ROOT / "out").glob("*")):
    if p.is_dir():
        print(f"    • {p.name:34s} {sum(1 for _ in p.iterdir()):2d} file")
print("\nKhông cần tải zip: mọi bảng/số liệu chính đã in trong notebook.")
'''),
    # ------------------------------------------------------------------ phụ lục A
    md(r"""
## Phụ lục kỹ thuật

### A. Pipeline S0–S9 gồm những gì
Một lần chạy `python -m wms_sim.run` đi qua 10 phase S0 → S9 cho **một bộ** (kịch bản, mạng, seed). `--all-networks` chạy 5 mạng rồi gộp bảng; `python -m wms_sim.train` chạy S0–S4 nhiều seed để sinh dữ liệu rồi học B2.

| Phase | Tên | Làm gì | Công cụ | Artifact chính |
|---|---|---|---|---|
| **S0** | Cấu hình & hiệu chỉnh | Đọc 3 YAML; kiểm tra mỗi tham số có `value / range / source / confidence`; chụp cấu hình để truy vết | PyYAML | `s0_bundle.json` |
| **S1** | Sinh sự kiện | Mô phỏng rời rạc 5 khu nối tiếp: nhân viên là tiến trình phục vụ, hàng chờ `Store` hữu hạn → nghẽn tự sinh; thời gian phục vụ LogNormal; hồ sơ tải đến có cao điểm. Telemetry phát **1 s/lần** | SimPy | `events`, `ground_truth` |
| **S2** | Mô phỏng mạng | Cùng dòng sự kiện qua 5 profile: `5G_SA`, `5G_NSA`, `WIFI6` (mất gói theo cụm Gilbert–Elliott + năng lực tụt khi kênh xấu), `4G`, `OUTAGE` (mất 10′ lúc 13:00–13:10). Đồng thời mô phỏng **băng thông từng giây**: camera, AGV, AI metadata, telemetry/PDA; video xếp hàng deadline 1 s → verdict ĐẠT/KHÔNG ĐẠT | numpy | `events_net`, `traffic_budget`, `traffic_series`, `traffic_summary` |
| **S3** | Thu nhận & trạng thái | Gom trạng thái mỗi 5′; tách `ts_emit` và `ts_arrive` → tuổi dữ liệu; cờ dữ liệu cũ (`stale_after_s = 2 s`) | pandas | `zone_state` |
| **S4** | Đặc trưng | Mỗi dòng là `(tick, khu, H)`; chỉ dùng dữ liệu đã tới tại tick — không có cột tương lai | pandas, numpy | `features` |
| **S5** | Dự báo nghẽn | Ba mức: B0 giữ nguyên, B1 chất lỏng, B2 lai (công thức **hoặc** LightGBM học phần dư) → hàng chờ dự báo + xác suất nghẽn cho `H ∈ {10, 15, 20, 30, 60}`′ | **LightGBM**, scikit-learn | `forecast` |
| **S6** | Tối ưu điều phối | CP-SAT chọn số người mỗi khu mỗi 5′: ràng buộc kỹ năng, ngân sách chuyển người, mục tiêu giảm thiếu hụt rủi ro. Nhu cầu mục tiêu từ `W = queue_now + λ̂ × H` (cùng định nghĩa `alerts.py`, **không** cộng trùng `queue_pred`) | **OR-Tools CP-SAT** | `recommendation.json` |
| **S7** | Duyệt & thực thi | Mô phỏng trưởng ca: duyệt 72% / sửa 15% / từ chối 13% kèm lý do; chế độ chạy bóng (shadow, không thật sự đổi người) | numpy (RNG có seed) | `action_log` |
| **S8** | Phản hồi & học lại | Ghi kết quả thật nếu đề xuất được thực thi — nhưng đánh dấu `executed=False` (chưa vòng kín) | pandas | `feedback` |
| **S9** | Đánh giá | MAE/RMSE hàng chờ + precision/recall/F1/PR-AUC lớp nghẽn của B0/B1/B2 trên cùng chân lý; cảnh báo sớm; thang cảnh báo; tỉ lệ duyệt; chất lượng dữ liệu | numpy, scikit-learn | `metrics.json`, `summary.md` |

**Phân loại trung thực:** chỉ **S5/B2 (dạng LightGBM)** là mô hình học máy. S6 là tối ưu CP-SAT; ngưỡng cảnh báo/chốt chặn là luật; S7 là mô phỏng duyệt; S8 chưa vòng kín. Không có LLM hay API AI bên ngoài.

### B. Công thức B0/B1/B2 và S6 (đồng bộ `core/alerts.py`)

**Ba mức dự báo hàng chờ tại `t + H`** (`core/baselines.py`, `ml.py`):

| Mức | Công thức | Vai trò |
|---|---|---|
| **B0** | `q̂ = q(t)` — hàng chờ hiện tại, không đổi | Nền thấp nhất: “không dự báo gì” |
| **B1** | `q̂ = clamp(q(t) + (λ̂ − μ)·H, 0, hard_buffer)` — dòng ròng `λ̂ − μ` bị chặn ±2× năng lực; `μ` = năng lực phục vụ/phút | Nền vật lý: chỉ dùng tốc độ đến và năng lực hiện tại |
| **B2 · công thức** | `rel = 2^(−tuổi_dữ_liệu / 2′)`; `q̂ = rel·B1 + (1 − rel)·B0` | Đường lùi khi không có mô hình |
| **B2 · LightGBM** | `q̂ = B1 + phần dư (y − B1)` do `LGBMRegressor` học (objective L1); `p_congested` từ `LGBMClassifier` | Mô hình chính dùng trong hồ sơ |

**Công thức nhân lực của S6:**
```
W(z)    = max(0, queue_now(z)) + max(0, λ̂(z)) × H          # H tính bằng phút
need(z) = clamp(ceil(W(z) / (prod_per_min(z) × H)), 1, max_staff(z) × 2)
prod_per_min(z) = units_per_staff_hour(z) / 60
```
`need(z)` là **nhu cầu mục tiêu** cho CP-SAT (bị chặn `[1, max_staff × 2]`), không phải số người cuối cùng được phân bổ. Không dùng `queue_pred(t+H)` trong `W` vì B2 đã dự báo hàng chờ tại `t+H` (đã gồm phần đơn đến ròng).

### C. Ánh xạ 3 khối AI 1–3 → phase / file / bằng chứng

| Khối | Phase / file | Đầu ra / bằng chứng | Ghi chú trung thực |
|---|---|---|---|
| **AI 1 — Dự báo khối lượng công việc** | **S5** · `phases/s5_forecast.py`, `core/baselines.py`, `ml.py` | `forecast.parquet`: `queue_pred(t+H)`, `p_congested(t+H)`; 5 khu, tick 5′, H ∈ 10/15/20/30/60′ | B2 LightGBM là mô hình học duy nhất; B0/B1 là nền công thức |
| **AI 2 — Phát hiện điểm nghẽn** | **S5** (`p_congested`) + **S9** `_alert_ladder`, `core/alerts.py` | `metrics.json → alerts, early_warning`: `W = queue_now + λ̂·H`, `ρ̂ = W / (capacity_per_min·H)`, thời gian chờ ước lượng `queue_now/λ̂`; 4 mức An toàn / Theo dõi / Cảnh báo / Quá tải; lead-time | Không phải mô hình ML phát hiện bất thường riêng; là lớp phân loại + ngưỡng + chốt chặn tất định trên dự báo |
| **AI 3 — Điều phối nhân lực** | **S6** · `phases/s6_optimize.py` (CP-SAT) + **S7** `s7_approve.py` | `recommendation.json`: `n[z]`, `moves` (from → to, count, walk_min), benefit/cost, explain_text; S7 mô phỏng người duyệt | Tối ưu ràng buộc nguyên (CP-SAT), không phải LP/GA, không dùng LLM |

- *“AI dự báo và phát hiện bất thường”*: AI 1 dùng LightGBM (S5/B2); AI 2 là lớp luật/cảnh báo dựa trên dự báo S5 + `alerts.py`.
- *“Thuật toán tối ưu như Linear Programming hoặc Genetic Algorithm”*: mô phỏng dùng **CP-SAT** (OR-Tools) — bộ giải ràng buộc nguyên, cùng họ tối ưu tổ hợp; **không dùng LP hay GA**.
- *“Không dùng một mô hình AI duy nhất cho tất cả”*: đúng — S5 (ML dự báo) → S6 (tối ưu phân bổ) → S7/S8 (mô phỏng duyệt/phản hồi) tách vai trò.
"""),
    # ------------------------------------------------------------------ phụ lục B
    md(r"""
### D. Thư viện: dùng cái gì cho việc gì

| Thư viện | Dùng để làm gì | Dùng ở đâu | Nếu thiếu |
|---|---|---|---|
| **`simpy`** | Mô phỏng **sự kiện rời rạc**: tiến trình nhân viên, hàng chờ hữu hạn (`simpy.Store`), sự kiện khách đến / phục vụ xong | S1 — `phases/s1_events.py` | Không chạy được S1 → phải cài |
| **`ortools`** (CP-SAT) | Tối ưu ràng buộc nguyên: phân bổ nhân lực mỗi 5′ theo kỹ năng, ngân sách chuyển người, mục tiêu rủi ro | S6 — `phases/s6_optimize.py` | Không chạy được S6 → phải cài |
| **`pyarrow`** | Ghi/đọc artifact Parquet (nhanh, gọn) | `core/artifacts.py` | Tự lùi sang CSV (vẫn chạy) |
| **`lightgbm`** | **B2 học máy**: `LGBMRegressor` (học phần dư hàng chờ so B1, objective L1) + `LGBMClassifier` (xác suất nghẽn) | S5, `ml.py`, `train.py` | B2 tự quay về dạng công thức (pipeline vẫn chạy, số khác hồ sơ) |
| **`scikit-learn`** | `average_precision_score` để tính PR-AUC + API phân loại mà LightGBM dựa vào | S9, `train.py` | PR-AUC = None; nên cài |
| **`pandas`, `numpy`** | Bảng thời gian, tính vector hoá, metric; RNG có seed | Hầu hết các phase | Bắt buộc (Colab có sẵn) |
| **`PyYAML`** | Đọc `configs/*.yaml` | S0, `core/config.py`, notebook | Bắt buộc (Colab có sẵn) |
| **`pytest`** | Chạy 9 test chặn | `tests/test_pipeline.py` | Mục 8 không chạy |
| Thư viện chuẩn (`argparse`, `json`, `hashlib`, `zipfile`, `tempfile`) | CLI, artifact JSON, hash cấu hình, nén/giải nén | `run.py`, `train.py`, notebook | Có sẵn |

Không dùng thư viện mô phỏng mạng chuyên dụng (ns-3/OMNeT++): S2 là mô hình xác suất gọn nhẹ (lognormal cho độ trễ, Bernoulli / Gilbert–Elliott cho mất gói) cộng mô hình băng thông từng giây (`core/traffic.py`).

### E. Ngân sách băng thông & độ tươi — **giả định, không phải số đo thực địa**

| Hạng mục | Cách tính (giả định) | Mbps UL |
|---|---|---:|
| Camera (5 cụm × 5 camera) | 25 camera × 4 Mbps × overhead 1,10 = 22 Mbps/cụm | 110,0 |
| AGV — điều khiển/telemetry | 8 AGV × 0,2 Mbps | 1,6 |
| AGV — video | 8 AGV × 2,0 Mbps | 16,0 |
| AI metadata (suy luận tại MEC) | 25 camera × 0,1 Mbps | 2,5 |
| Telemetry khu | 5 khu × 0,02 Mbps | 0,1 |
| PDA / cảm biến khác | 100 thiết bị × 0,05 Mbps | 5,0 |
| **Tổng nhu cầu** | video/eMBB **128,5** + realtime/URLLC **6,7** | **135,2** |
| **Cần cho vận hành (dự phòng ×1,25)** | 135,2 × 1,25 | **169,0** → thiết kế ~200 Mbps UL |
| **Kịch bản camera 8 Mbps (4K/8MP + AI)** | camera 25 × 8 × 1,10 = 220 → tổng 245,2; ×1,25 | **306,5** → thiết kế 300–500 Mbps UL |
| Lưu trữ thô (nếu ghi 24/7) | 25 camera × 4 Mbps (cơ bản) / 8 Mbps (cao) | 1,08 / 2,16 TB/ngày |

**Độ tươi dữ liệu:** telemetry phát **1 s/lần**, dữ liệu bị coi là cũ khi tuổi > **2 s**, video phải tới trong deadline **1 s**; mục tiêu tuổi dữ liệu p95 ≤ 1 s. Không thể đạt nếu telemetry 5 s/lần như cấu hình cũ.

**5 profile mạng (cùng một dòng sự kiện S1, mỗi giây 08:00–20:00 = 43.200 giây):**

| Profile | Vai trò | Năng lực UL giả định | Slicing / URLLC | Kết quả mô phỏng (seed 7) |
|---|---|---|---|---|
| `5G_SA` | **Cấu hình vận hành** — private 5G SA + UPF/MEC | 400 Mbps (dành riêng 30 Mbps URLLC) | Có / Có | **ĐẠT** — video nhận 100%, on-time 100%, p95 trễ video 0,022 s |
| `5G_NSA` | Đối chứng non-SA (neo EPC 4G) | 120 Mbps | Không / Không | KHÔNG ĐẠT — video nhận 88,2%, p95 trễ 1,045 s |
| `WIFI6` | Đối chứng Wi-Fi 6 (mất cụm, kênh xấu còn 8 Mbps) | 150 Mbps tốt / 8 Mbps xấu (TB ~137,6) | Không / Không | KHÔNG ĐẠT — video nhận 91,3%, p95 trễ 1,035 s, tuổi dữ liệu p95 12 s |
| `4G` | Đối chứng 4G LTE | 20 Mbps | Không / Không | KHÔNG ĐẠT — video nhận 10,35%, on-time 14,8% |
| `OUTAGE` | Sự cố mất kết nối 10′ (13:00–13:10), ngoài ra giống 5G SA | 0 Mbps trong cửa sổ, còn lại 400 | Có / Có | KHÔNG ĐẠT — on-time 98,6% (<99%) |

> **GPON / cáp quang** không phải profile vô tuyến vận hành: chỉ là phương án **backhaul có dây / dự phòng** cho camera cố định hoặc AP; không có mobility cho AGV và không có network slicing vô tuyến nên **không thay thế 5G SA** cho luồng điều khiển AGV. Kết luận: 5G SA là cấu hình duy nhất đạt đồng thời băng thông UL, slicing/URLLC và độ tươi ≤ 1 s.

### F. Input `sim.zip`, dữ liệu & giới hạn

- **Input duy nhất là `sim.zip`** (upload ở ô Chuẩn bị). Trong zip: `configs/` (3 YAML là toàn bộ tham số đầu vào), `models/` (LightGBM kèm sẵn: regressor + classifier + meta), `wms_sim/` (mã nguồn S0–S9), `tests/`, `README.md`, `requirements.txt`, `pyproject.toml`.
- Mọi thứ khác (`events`, parquet, metrics, dataset, …) do pipeline **tự sinh** ra `/content/out/` hoặc `/content/data/` — không phải input.
- **Nguồn dữ liệu:** nguồn Việt Nam duy nhất đã tải là **Tiki Books**, chỉ để tham khảo và **không được nạp** vào dataset hiện tại; Olist/UCI là tham chiếu ngoài Việt Nam. Mọi giá trị trong dataset hiện tại đều do mô phỏng sinh ra.
- **Giới hạn:** đề xuất chưa tác động vào mô phỏng (chạy bóng) nên chưa đo được mức giảm nghẽn; đề xuất số người, chưa chỉ đích danh nhân viên; việc duyệt của trưởng ca đang được giả lập. Muốn có ý nghĩa thực địa phải chạy với log kho thật và khảo sát lại băng thông/độ trễ.
- **Tái lập:** cùng `--seed` cho cùng `ground_truth`; mô hình có `random_state` cố định trong `policy.yaml`. Không cần GPU. Colab xoá ổ đĩa khi hết phiên — copy `/content/out`, `/content/data` sang Drive nếu cần giữ.
"""),
]

nb = {
    "cells": cells,
    "metadata": {
        "colab": {"provenance": [], "toc_visible": True},
        "kernelspec": {"display_name": "Python 3", "name": "python3"},
        "language_info": {"name": "python"},
    },
    "nbformat": 4,
    "nbformat_minor": 0,
}

OUT.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
print("OK ->", OUT, len(cells), "cells")
