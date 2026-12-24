# Khung mô phỏng Smart WMS 5G — S0…S9

Package Python chạy được **end-to-end** cho pipeline 10 bước. Mỗi phase có hợp đồng vào/ra;
phần chưa làm được đánh dấu `TODO` ngay trong code.

## Chạy nhanh

```powershell
cd D:\REVWIC\sim
python -m wms_sim.run --scenario 11.11 --network 5G_SA --seed 7
python -m wms_sim.run --scenario normal --network 5G_SA
python -m wms_sim.run --scenario 11.11 --all-networks
python -m wms_sim.run --only S0,S1,S2      # chạy một nhóm phase
```

Kết quả mặc định ở `sim/outputs/<scenario>__<network>__seed<seed>/`.

```powershell
Get-Content sim\outputs\11.11__5G_SA__seed7\summary.md -Encoding utf8
```

## Chạy trên Colab

Có notebook dựng sẵn: `notebooks/colab-smart-wms.ipynb`, sinh ra bằng
`python notebooks/build_colab_notebook.py` (mở bằng Colab → Upload notebook).

Notebook (**v7, 23 ô**, trình bày theo lối kể chuyện: ít ô, mỗi bước một biểu đồ + bảng, code ẩn dạng form, chi tiết kỹ thuật gom vào phụ lục) đi theo thứ tự:
một tình huống cụ thể lúc 11:05 → diễn biến cả ngày ở 2 khu hay nghẽn → AI dự báo có tốt hơn B0/B1 không
→ vì sao chọn 5G (so 5 mạng, băng thông camera/AGV, tuổi dữ liệu 1 s) → AI nằm ở đâu (ánh xạ 3 khối AI 1–3
trên cùng tick demo) → B2 công thức với B2 LightGBM → *(tuỳ chọn, mặc định bỏ qua)* sinh dữ liệu theo luật
(in ví dụ chi tiết cách sinh) rồi huấn luyện lại → kiểm thử → tổng hợp kết quả cuối ngay trong notebook
(không cần tải zip). Phụ lục kỹ thuật có bảng S0–S9, công thức S6 `W = queue_now + λ̂H`, băng thông & thư viện.

Ô huấn luyện nằm sau các mục trên là cố ý: nó **ghi đè** `sim/models/`, nên luôn sao lưu mô hình gốc
ra `/content/models_goc` trước rồi **tự khôi phục** sau khi so sánh xong. Mặc định `RUN_TRAIN = False` nên
Run all không tốn thời gian train; muốn chạy, bật `RUN_TRAIN = True` trong ô 7a.

Không cần GPU. Chạy hết notebook (trừ ô huấn luyện lại): khoảng 2 phút (telemetry 1 s sinh ~219 nghìn
sự kiện/ngày; 5 mạng ~25–40 s); riêng mục 7 (sinh dữ liệu 120 lần chạy × ~3,5 s + huấn luyện) thêm
khoảng 8–15 phút nếu chọn chạy.

Nếu muốn làm tay trong một cell:

```python
!pip install -q simpy ortools pyarrow
!unzip -q sim.zip -d /content && cd /content/sim && python -m wms_sim.run --scenario 11.11 --all-networks
```

Lưu ý khi chạy Colab: dùng `--out /content/out/...` để kết quả không lẫn vào `sim/outputs`.
Notebook v7 in kết quả ngay trong notebook (không có ô tải zip); Colab xoá ổ đĩa khi hết phiên,
nên nếu cần giữ file thì copy `/content/out`, `/content/data` sang Drive trước khi đóng tab.

## Tech stack

### Đang dùng

| Thành phần | Vai trò | Vì sao chọn |
|---|---|---|
| **Python 3.12** | runtime | Cùng hệ với các script `docs/` hiện có |
| **SimPy 4** | S1 — mô phỏng sự kiện rời rạc | Đệm hữu hạn, chặn cứng, lan truyền ngược, LogNormal |
| **OR-Tools CP-SAT** | S6 — tối ưu điều phối | Quy hoạch nguyên có ràng buộc kỹ năng/tổng người/ngân sách chuyển |
| **PyArrow + pandas** | artifact Parquet | ~219k sự kiện/ngày (telemetry 1 s/lần), đọc/ghi nhanh, giữ đúng hợp đồng |
| **NumPy** | tính toán vector | Dự báo, metrics, mô phỏng mạng, mô phỏng băng thông từng giây |
| **PyYAML** | cấu hình S0 | Tách số khỏi code; `value/range/source/confidence` |
| **pytest** | kiểm thử chặn lỗi | 9 test: hợp đồng, nghẽn, tái lập, rò rỉ tương lai, mạng, độ tươi 1 s, ngân sách băng thông + verdict 5 mạng, mô hình LightGBM tuỳ chọn, công thức W/N của S6 |
| **scikit-learn** | PR-AUC | `average_precision_score` trong S9 và báo cáo huấn luyện |
| **LightGBM** | B2 học phần dư của B1 | Huấn luyện bằng `python -m wms_sim.train`; không có mô hình thì B2 tự về công thức |
| **matplotlib** | hình báo cáo | Đã dùng cho 4 hình trong `docs/` |

### Cần cài khi lên bản đầy đủ

| Thành phần | Vai trò | Ghi chú |
|---|---|---|
| **DuckDB** | truy vấn log nhiều ngày | Đọc Parquet nhanh, không cần server |
| **Pydantic v2 / pandera** | schema artifact | Nâng `require_columns` thành kiểu dữ liệu tường minh |
| **FastAPI + Uvicorn** | API vận hành | Nếu tách S3–S8 thành service |
| **Streamlit hoặc Plotly** | dashboard động | Nối vào `smart-wms-5g-dashboard.html` |
| **Ruff + mypy** | lint/type | Giữ 3 người làm song song không vỡ hợp đồng |

Cài bản đầy đủ:

```powershell
pip install -e ".[full,dev]"
```

## Cấu trúc

```
sim/
├── configs/
│   ├── warehouse.yaml          # khu, nhân sự, năng suất, walk matrix, kịch bản, traffic (camera/AGV/metadata, 1 s)
│   ├── network_profiles.yaml   # 5G_SA / 5G_NSA / WIFI6 / 4G / OUTAGE (+ uplink, slicing, URLLC)
│   └── policy.yaml             # ngưỡng, trọng số, tỉ lệ duyệt
├── wms_sim/
│   ├── core/
│   │   ├── config.py           # YAML + Param(value/range/source/confidence)
│   │   ├── artifacts.py        # Store, ContractError, require_columns
│   │   ├── baselines.py        # B0/B1/B2 công thức — dùng chung S5 + train
│   │   ├── traffic.py          # ngân sách băng thông + mô phỏng từng giây + verdict (dùng S2, train, notebook)
│   │   ├── context.py          # Context dùng chung
│   │   ├── rng.py              # RNG tách theo phase
│   │   ├── alerts.py           # thang 4 mức theo ρ̂
│   │   └── timeutil.py
│   ├── ml.py                   # ma trận đặc trưng + nạp LightGBM
│   ├── train.py                # sinh dữ liệu theo luật + in ví dụ + huấn luyện B2
│   ├── phases/
│   │   ├── s0_config.py        # S0 cấu hình & hiệu chỉnh
│   │   ├── s1_events.py        # S1 sinh sự kiện (SimPy) + chân lý (telemetry 1 s/lần)
│   │   ├── s2_network.py       # S2 mô phỏng mạng + băng thông/độ tươi
│   │   ├── s3_ingest.py        # S3 thu nhận & trạng thái
│   │   ├── s4_features.py      # S4 đặc trưng
│   │   ├── s5_forecast.py      # S5 dự báo B0/B1/B2
│   │   ├── s6_optimize.py      # S6 tối ưu điều phối (CP-SAT)
│   │   ├── s7_approve.py       # S7 duyệt & thực thi
│   │   ├── s8_feedback.py      # S8 phản hồi
│   │   └── s9_evaluate.py      # S9 đánh giá
│   └── run.py                  # CLI + runner + so sánh mạng
├── models/                     # B2 LightGBM (sinh bởi train.py; thiếu cũng chạy)
├── data/                       # dataset.parquet, generation_examples.md, report.md (gitignore)
└── tests/
    └── test_pipeline.py
```

Ngoài `sim/`:

```
notebooks/
└── colab-smart-wms.ipynb       # notebook chạy pipeline trên Colab
```

## Pipeline và hợp đồng dữ liệu

| Phase | Vào | Ra | Bản khung làm gì |
|---|---|---|---|
| **S0** Cấu hình | 3 file YAML | `s0_bundle.json` | kiểm nguồn tham số, zone, walk matrix, tổng 45 người |
| **S1** Sinh sự kiện | `warehouse.yaml` | `events`, `ground_truth` | SimPy: 5 khu, đệm hữu hạn, `staff` tiến trình/khu, LogNormal |
| **S2** Mạng | `events` + profile | `events_net`, `traffic_budget`, `traffic_series`, `traffic_summary` | trễ lognormal; Wi-Fi mất cụm Gilbert–Elliott; outage; mô phỏng băng thông từng giây: 5 cụm × 5 camera × 4 Mbps × 1,1 + AGV + AI metadata + telemetry/PDA → cần 169 Mbps UL (dự phòng ×1,25); hàng đợi video deadline 1 s; dành riêng 30 Mbps URLLC nếu slicing → verdict ĐẠT/KHÔNG ĐẠT |
| **S3** Thu nhận | `events_net` | `zone_state` | gom theo `ts_emit`, tuổi dữ liệu theo `ts_arrive` |
| **S4** Đặc trưng | `zone_state` | `features` | lag 5/15′, slope, arrival rate, tuổi dữ liệu, loss rate; **không cột tương lai** |
| **S5** Dự báo | `features` | `forecast`, `forecast_meta` | B0 giữ nguyên · B1 chất lỏng · B2 = công thức co theo độ tin cậy, hoặc LightGBM học phần dư nếu có `sim/models/` |
| **S6** Điều phối | `forecast` + `features` | `recommendation` | CP-SAT: biến số người/khu, ràng buộc kỹ năng + ngân sách chuyển |
| **S7** Duyệt | `recommendation` | `action_log` | duyệt / sửa / từ chối + độ trễ; chạy bóng |
| **S8** Phản hồi | `action_log` + truth | `feedback` | đối chiếu dự báo với kết quả thật, `executed=False` |
| **S9** Đánh giá | `forecast` + truth + log | `metrics.json`, `summary.md` | MAE/RMSE, F1, PR-AUC, cảnh báo sớm, chất lượng dữ liệu |

**Bất biến:** mỗi phase chỉ đọc artifact của phase trước. `ground_truth` chỉ được đọc ở S8/S9
(nơi chân lý là đầu vào hợp lệ để đo).

## Điểm đã cài đúng theo đặc tả

- **S1 là DES thật**: đệm `simpy.Store` hữu hạn → nghẽn tự sinh; khi đầy, `put` chặn cứng và
  lan truyền ngược lên khu trước; dịch vụ LogNormal, không phải hằng số.
- **Hai mốc thời gian tách tuyệt đối**: gom trạng thái theo `ts_emit`, tuổi dữ liệu theo `ts_arrive`.
- **Nghẽn theo ngưỡng vận hành**: báo nghẽn ở `stations × 6` đơn; đệm vật lý lớn hơn để quan sát
  hàng chờ tăng trước khi chặn hoàn toàn.
- **Ba mức nền B0/B1/B2** trên cùng chân lý; B2 có thêm dạng **LightGBM học phần dư** khi có mô hình.
- **M1 — mô hình biết mình đang mù**: B2 co về B0 theo `data_age_s` (dạng công thức) và kéo xác suất
  về 0,5 khi dữ liệu cũ (cả hai dạng).
- **Dữ liệu huấn luyện sinh theo luật**: `python -m wms_sim.train` chạy S0–S4 trên nhiều seed, gắn
  nhãn `q(t+H)`, chia train/test theo seed, huấn luyện trên phần dư của B1.
- **Mạng là biến của mô hình**: `data_age_s`, `loss_rate_1m`, `is_stale` nằm trong features.
- **Độ tươi 1 s**: `sim.telemetry_period_s = 1`, `sim.stale_after_s = 2`; S3 tính `data_age_s` theo `ts_emit` của bản ghi mới nhất đã tới, nên telemetry 1 s cho tuổi p95 = 1 s (thay vì 5 s như cấu hình cũ).
- **Băng thông là ràng buộc vận hành, không chỉ độ trễ**: `core/traffic.py` mô phỏng từng giây (43.200 s/ngày) cho 5 cụm × 5 camera × 4 Mbps × 1,1 + AGV control/video + AI metadata + telemetry/PDA; realtime/URLLC được ưu tiên (30 Mbps dành riêng nếu có slicing), video xếp hàng có deadline 1 s; verdict chỉ ĐẠT khi đủ băng thông UL (có dự phòng ×1,25), có slicing + URLLC, video/realtime nhận ≥ 99% / 99,99%, trễ video p95 ≤ 1 s và không mất kết nối.
- **S6 là quy hoạch nguyên**: CP-SAT giữ tổng người theo nhóm kỹ năng, ngân sách chuyển/tick và
  cả lần chạy, rồi ghép cặp đi/đến theo khoảng cách gần nhất.
- **Phân loại cảnh báo 4 mức theo tỷ lệ tải** `ρ̂ = (hàng chờ + tải đến·H)/(năng lực·H)`: An toàn <70%,
  Theo dõi 70–85%, Cảnh báo 85–100%, Quá tải >100%; kèm chốt chặn "tải ngắn" (hàng chờ <5 đơn hoặc
  non hơn 10′) hạ mức Cảnh báo xuống Theo dõi. S6 chỉ hành động từ mức Cảnh báo trở lên.
- **Tái lập**: RNG tách theo `(seed, phase)`; cùng seed cho cùng `ground_truth` và cùng quyết định.

## Băng thông & độ tươi dữ liệu (giả định mô phỏng có nguồn)

Toàn bộ số dưới đây là **giả định thiết kế** có `value/range/source/confidence` trong
`configs/warehouse.yaml → traffic` và `configs/network_profiles.yaml → uplink`, **không phải số đo thực địa**.

| Hạng mục | Cách tính | Mbps UL |
|---|---|---:|
| Camera (5 cụm × 5 camera) | 25 camera × 4 Mbps × overhead 1,10 = 22 Mbps/cụm | 110,0 |
| AGV — điều khiển/telemetry | 8 AGV × 0,2 Mbps | 1,6 |
| AGV — video | 8 AGV × 2,0 Mbps | 16,0 |
| AI metadata (suy luận tại MEC) | 25 camera × 0,1 Mbps | 2,5 |
| Telemetry khu | 5 khu × 0,02 Mbps | 0,1 |
| PDA / cảm biến khác | 100 thiết bị × 0,05 Mbps | 5,0 |
| **Tổng nhu cầu** | video/eMBB 128,5 + realtime/URLLC 6,7 | **135,2** |
| **Cần cho vận hành** | × dự phòng 1,25 | **169,0** → thiết kế ~200 Mbps UL |
| **Kịch bản camera 8 Mbps (4K)** | camera 25 × 8 × 1,10 = 220 → tổng 245,2; ×1,25 | **306,5** → thiết kế 300–500 Mbps UL |
| Lưu trữ thô (ghi 24/7) | 25 camera × 4 / 8 Mbps | 1,08 / 2,16 TB/ngày |

- **5G SA** (private 5G + UPF/MEC, UL 400 Mbps, dành riêng 30 Mbps URLLC): **ĐẠT** — video nhận 100%,
  on-time 1 s 100%, trễ video p95 0,022 s.
- **5G NSA** (neo EPC 4G, UL 120 Mbps, không slicing/URLLC): **KHÔNG ĐẠT** — thiếu UL so với 169 Mbps,
  video chỉ nhận 88,2%, trễ p95 1,045 s; cũng không đạt kịch bản camera 8 Mbps.
- **Wi-Fi 6** (150 Mbps kênh tốt, 8 Mbps kênh xấu theo chuỗi Gilbert–Elliott; TB ~137,6 Mbps): **KHÔNG ĐẠT** —
  video nhận 91,3%, on-time 91,8%, trễ video p95 1,035 s, tuổi dữ liệu p95 12 s.
- **4G LTE** (UL 20 Mbps): **KHÔNG ĐẠT** — video chỉ nhận 10,35%, on-time 14,8%.
- **OUTAGE** (mất kết nối 10′ lúc 13:00–13:10): **KHÔNG ĐẠT** — on-time 98,6% (<99%).
- **GPON / cáp quang**: chỉ là **backhaul có dây / dự phòng** cho camera cố định hoặc AP; không có
  mobility cho AGV, không có network slicing vô tuyến nên **không thay thế 5G SA** cho luồng điều khiển AGV.

Kết luận: trong 5 profile, **chỉ 5G SA** đạt đồng thời băng thông UL, slicing/URLLC và độ tươi ≤ 1 s.

## Kết quả chạy mẫu (11.11 / 5G / seed 7)

Đây là **số mô phỏng**, không phải kết quả thực địa.

| Chỉ số @15′ | B0 | B1 | B2 công thức | B2 LightGBM |
|---|---|---|---|---|
| MAE hàng chờ | 2,04 | 1,71 | 1,70 | **0,81** |
| F1 lớp nghẽn | 0,66 | 0,75 | 0,75 | **0,81** |
| PR-AUC | 0,72 | 0,82 | 0,84 | **0,95** |

- B2 LightGBM giảm MAE **60,3%** so với B0 và **52,6%** so với B1 — vượt mốc 20%. B2 công thức
  (chưa có mô hình) chỉ đạt 16,4% so với B0, tức **chưa đạt** mốc; đây chính là lý do phải huấn luyện.
- Cảnh báo sớm trung bình **4,0 phút**, phát hiện **68,8%** onset. Con số 6,4′/100% của B2 công thức
  dài hơn nhưng là **ảo**: công thức cho xác suất gần 1 rất lâu trước khi nghẽn nên "cảnh báo sớm"
  dài mà PR-AUC lại thấp (0,84 so với 0,95). Mô hình học hiệu chuẩn xác suất nên báo muộn hơn nhưng
  đúng hơn. Mốc 12′ **chưa đạt** ở mọi τ đã quét.
- Wi-Fi 6 so với 5G: tuổi dữ liệu p95 **12 s** vs **1 s**, max **73 s** vs **1 s**, mất **9,9%** gói,
  cờ `is_stale` bật **9,9%** so với **0,69%** số dòng. Chỉ số dự báo gần như **không đổi**
  (MAE 0,820 vs 0,808; F1 0,842 vs 0,807; PR-AUC 0,947 vs 0,950) — nghĩa là ở mức tải này mô hình còn chịu được, **chưa**
  phải bằng chứng về biên an toàn. 4G gần hệt 5G về dự báo nhưng tuổi dữ liệu max **2 s**, mất **0,21%** gói
  và **băng thông** chỉ nhận 10,4% video; OUTAGE có tuổi dữ liệu max **601 s**, stale **2,07%** và PR-AUC 0,936.
  5G NSA giống 5G SA về dự báo/tuổi dữ liệu nhưng **không đạt băng thông** (video nhận 88,2%, on-time 88,8%).
  Đây là chỗ phải nói đúng: khác biệt giữa các mạng thể hiện rõ nhất ở **băng thông/độ tươi**, không phải ở chất lượng dự báo.
- Mất kết nối 10 phút: cờ `is_stale` bật, B2 kéo xác suất về 0,5 thay vì tự tin sai.

### Quét ngưỡng cảnh báo τ (trung bình seed 7, 28, 29 — 11.11 / 5G SA, có mô hình)

| τ | MAE@15 | F1@15 | Cảnh báo sớm (′) | Phát hiện onset |
|---|---|---|---|---|
| 0,35 | 0,83 | 0,79 | 6,7 | 92% |
| 0,45 | 0,83 | 0,79 | 4,1 | 83% |
| 0,55 | 0,83 | 0,86 | 4,3 | 81% |
| **0,60** | 0,83 | **0,84** | 3,8 | 73% |
| 0,70 | 0,83 | 0,87 | 8,5 | 70% |

τ = 0,60 là mặc định theo chi phí FN:FP = 5:1 (cân bằng F1 và độ phủ cảnh báo); hạ τ thì cảnh
báo sớm hơn nhưng thêm báo động giả, nâng τ thì ít cảnh báo hơn. MAE không phụ thuộc τ — τ chỉ
chặn điều phối S6 và cách chấm cảnh báo.

### Trên seed test của mô hình (28–37, cả `normal` và `11.11`, 5G SA + Wi-Fi 6)

Kết quả chạy lại toàn bộ `python -m wms_sim.train` trên cấu hình telemetry 1 s (120 lần chạy:
20 train seed × 10 test seed × 2 kịch bản × 2 mạng; 279.200 dòng train / 139.600 dòng test):

| H (′) | B0 | B1 | B2 công thức | B2 LightGBM |
|---|---|---|---|---|
| 10 | 0,69 | 0,59 | 0,59 | **0,36** |
| 15 | 0,96 | 0,86 | 0,86 | **0,42** |
| 30 | 1,67 | 1,75 | 1,75 | **0,66** |
| 60 | 2,70 | 3,56 | 3,55 | **1,23** |

MAE ở đây thấp hơn bản demo vì tập test có cả ngày thường (tải thấp), không chỉ 11.11. Ở H=15′,
LightGBM đạt F1 0,85 / PR-AUC 0,94 so với công thức 0,73 / 0,78. Mô hình kèm sẵn trong `sim/models/`
là checkpoint cũ vẫn cho kết quả demo ổn định trên đặc trưng 1 s; sau khi chạy `train`, `sim/models/`
được cập nhật bằng mô hình vừa huấn luyện. Bảng đầy đủ (F1, PR-AUC, số dòng) ở `sim/data/report.md`.

## Huấn luyện B2 (LightGBM)

B2 có hai dạng, cùng tên và cùng hợp đồng artifact:

| Dạng | Khi nào | Công thức |
|---|---|---|
| **công thức** | chưa có `sim/models/b2_lightgbm.txt` | `rel·B1 + (1−rel)·B0`, `rel` giảm theo tuổi dữ liệu |
| **học** | có mô hình | `B1 + LightGBM(phần dư)`; xác suất nghẽn lấy từ mô hình phân loại |

Nghĩa là: **thiếu mô hình thì pipeline vẫn chạy đủ**, chỉ khác là B2 không học. Không có nhánh
nào bắt buộc phải có LightGBM mới chạy được.

### Sinh dữ liệu theo quy tắc

Không có log kho thật, nên dữ liệu huấn luyện được sinh bằng **cùng một bộ luật**, chỉ đổi seed:

| Thành phần | Luật sinh |
|---|---|
| Hình dạng tải đến, cửa sổ cao điểm | `warehouse.yaml → orders` (hồ sơ giờ, đỉnh 11:00–12:00 và 18:00–19:00) |
| Hệ số đỉnh | `orders.scenarios` — `normal` 1,6× · `11.11` 4,5× |
| Thời gian phục vụ | LogNormal, `sim.service_sigma` |
| Đệm hữu hạn + chặn ngược | `zones.stations × buffer_per_station`, `sim.hard_buffer_factor` |
| Tuổi dữ liệu, mất gói, mất kết nối | `network_profiles.yaml` |
| Ngẫu nhiên | **chỉ** seed của mô phỏng, không thêm nhiễu nhân tạo |

`sim/data/dataset_meta.json` chụp lại toàn bộ luật trên + hash 3 file cấu hình, nên một dòng dữ
liệu luôn truy được về đúng bộ luật đã sinh ra nó.

### Lệnh

```powershell
cd D:\REVWIC\sim

# mặc định: ml.* trong configs/policy.yaml (train 8-27, test 28-37, 2 kịch bản × 2 mạng)
python -m wms_sim.train

# bản nhanh để thử
python -m wms_sim.train --train-seeds 8-9 --test-seeds 10-11 --scenarios 11.11 --networks 5G_SA

# chỉ sinh dữ liệu + meta, chưa huấn luyện (xem trước khi train)
python -m wms_sim.train --data-only

# dùng lại dataset đã sinh, chỉ huấn luyện lại
python -m wms_sim.train --reuse
```

Ghi ra:

```
sim/data/dataset.parquet       dữ liệu đã gắn nhãn y_queue (q tại t+H) và y_congested
sim/data/dataset_sample.csv    1.000 dòng đầu để xem nhanh
sim/data/dataset_meta.json     luật sinh + hash cấu hình + khoảng seed
sim/data/generation_examples.md ví dụ chi tiết cách sinh từng giá trị (cũng in ra khi chạy)
sim/data/report.md/.json       so bốn mức B0 / B1 / B2 công thức / B2 LightGBM trên seed test
sim/models/b2_lightgbm.txt     mô hình hồi quy phần dư  (S5 tự nạp)
sim/models/b2_lightgbm_clf.txt mô hình phân loại nghẽn
sim/models/b2_lightgbm_meta.json  metadata mô hình (seed train/test, rows, hash cấu hình)
```

### Chia tập

| Tập | Seed | Vai trò |
|---|---|---|
| train | 8–27 | học |
| test | 28–37 | đo, **không** dùng để học |
| demo | 7 | bản chạy trong hồ sơ — cố ý nằm ngoài cả hai |

Test là **ngày chưa thấy**, nên chênh lệch giữa B1 và B2 LightGBM phản ánh khả năng ngoại suy,
không phải học thuộc.

### Vì sao học phần dư

B1 sai **có hệ thống**: nó tuyến tính, bỏ qua hình dạng đến/đi và độ trễ của hàng chờ. LightGBM
học `q_thật − B1` từ đặc trưng quan sát được tại tick `t`, nên giữ B1 làm xương sống và chỉ sửa
chỗ B1 lệch. Cách này an toàn hơn học thẳng `q_thật`: nếu mô hình hỏng, kết quả tụt về B1 chứ
không tụt về 0.

## Giới hạn của bản khung (ghi rõ để không đọc quá số liệu)

1. S1 dùng **đệm vật lý = 10 × ngưỡng nghẽn**; ngưỡng 6 đơn/trạm vẫn là ngưỡng báo nghẽn, còn
   chặn cứng chỉ xảy ra ở mức cao. Hệ số này là giả định, cần quét độ nhạy.
2. B2 có hai dạng: **công thức** (khi thiếu mô hình) và **LightGBM học phần dư**. Mô hình học trên
   dữ liệu **mô phỏng cùng bộ luật, khác seed** — chưa có log kho thật. Khi có log thật phải huấn
   luyện lại, giữ nguyên cách chia tập và cách học phần dư.
3. S6 tối ưu theo **khu**, chưa theo từng danh tính: chưa ràng buộc dwell 30′ và ≤ 3 lần đổi/người/ca;
   hiện chỉ có trần chuyển theo khu và theo tick.
4. S8 chạy bóng, quyết định **không** quay lại trạng thái S3 — vòng kín thật còn TODO.
5. Cảnh báo sớm 4,0′ (τ=0,60, seed 7, mô hình kèm sẵn) < mốc 12′. Muốn đạt 12′ phải tăng độ phân giải
   dự báo (chân trời ngắn hơn, telemetry dày hơn hoặc đặc trưng tốt hơn) chứ không phải hạ ngưỡng. Phải ghi đúng trong báo cáo.
6. Với seed mặc định, cửa sổ mất kết nối không trùng onset nghẽn nên F1 của OUTAGE gần bằng 5G; tuổi dữ liệu
   max (601 s), stale và PR-AUC mới là chỗ khác biệt.
7. Mô hình băng thông là **xấp xỉ theo từng giây**: mỗi profile có một năng lực UL trung bình (hoặc hai mức
   tốt/xấu cho Wi-Fi 6), chưa mô phỏng điều chế vô tuyến, tầng TCP, nhiều cell hay roaming theo từng AGV.
   Các số 4 Mbps/camera, 8 Mbps/camera, 0,2 + 2,0 Mbps/AGV, 0,1 Mbps metadata, 0,05 Mbps/PDA, 100 thiết bị
   khác, dự phòng ×1,25, UL 400/120/150/20 Mbps và 30 Mbps URLLC dành riêng đều là **giả định có nguồn**,
   phải khảo sát thực địa trước khi dùng làm cam kết. GPON/cáp quang chỉ là backhaul/dự phòng, không nằm
   trong 5 profile mô phỏng.

## Hiệu chỉnh nhanh

| Muốn đổi | Sửa ở |
|---|---|
| Tải nền, đỉnh, ramp, cửa sổ flash sale | `configs/warehouse.yaml` → `orders` |
| Số người, năng suất, đệm | `configs/warehouse.yaml` → `zones` |
| Đệm vật lý, sigma dịch vụ, chu kỳ telemetry (1 s), ngưỡng stale (2 s) | `configs/warehouse.yaml` → `sim` |
| Camera/AGV/AI metadata/PDA, overhead, dự phòng ×1,25, deadline video | `configs/warehouse.yaml` → `traffic` |
| Năng lực UL, băng thông dành riêng URLLC, slicing/URLLC, trễ/mất gói từng profile | `configs/network_profiles.yaml` → `profiles.*` |
| Ngưỡng cảnh báo, trọng số điều phối, ngân sách chuyển | `configs/policy.yaml` → `forecast`, `optimize` |

## Kiểm thử

```powershell
cd D:\REVWIC\sim
pytest
```

Tám test chặn lỗi tương ứng mục 7.2 và 5.6 của bản mô tả:

1. hợp đồng artifact (16 artifact, gồm 3 artifact băng thông) + khoá duy nhất;
2. nghẽn chỉ xuất hiện trên ngày cao điểm;
3. cùng seed ⇒ cùng chân lý (kể cả quyết định CP-SAT);
4. features không chứa dữ liệu tương lai;
5. Wi-Fi làm tuổi dữ liệu p95 tăng so với 5G;
6. telemetry 1 s ⇒ tuổi dữ liệu p95 ≤ 1,1 s, stale < 5%, 5G SA verdict ĐẠT;
7. ngân sách băng thông 135,2 Mbps → cần 169,0 Mbps UL; 5G SA ĐẠT (kể cả kịch bản camera 8 Mbps → 306,5 Mbps); 5G NSA/4G/WiFi 6/OUTAGE đều KHÔNG ĐẠT;
8. mô hình LightGBM là **tuỳ chọn**: thiếu tệp hoặc thiếu thư viện thì S5 vẫn chạy bằng B2 công thức.

## Ánh xạ 90 ngày

| Giai đoạn | Dùng khung này để |
|---|---|
| Ngày 1–30 | SimPy đã chạy; hoàn thiện kiểm thử chặn lỗi, quét độ nhạy đệm/năng suất |
| Ngày 31–60 | **Đã xong** phần LightGBM (sinh dữ liệu theo luật + học phần dư). Còn: ràng buộc dwell/churn theo danh tính ở S6, quét 4×4×10 seed, thay `features` bằng log kho thật |
| Ngày 61–90 | Nối S8 vòng kín, chạy bóng trên log thật, hiệu chỉnh ngưỡng τ theo chi phí và viết báo cáo |
