# Smart WMS 5G

**Hệ thống dự báo điểm nghẽn và điều phối nhân lực thông minh trong kho thương mại điện tử ứng dụng 5G**

Đề tài dự thi **REV WIC 2026** · Trường Đại học Giao thông vận tải TP.HCM

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.69%2B-FF4B4B?logo=streamlit&logoColor=white)
![LightGBM](https://img.shields.io/badge/LightGBM-B2-9ACD32)
![OR-Tools](https://img.shields.io/badge/OR--Tools-CP--SAT-4285F4)
![SimPy](https://img.shields.io/badge/SimPy-S1-6C8EBF)
![pytest](https://img.shields.io/badge/test-pytest-0A9EDC)

![Kiến trúc 4 lớp của Smart WMS 5G](docs/hinh-1-kien-truc-4-lop-smart-wms-5g.png)

## Giới thiệu

Smart WMS 5G biến dữ liệu vận hành kho rời rạc thành **dự báo điểm nghẽn trước 15 phút** và **đề xuất điều phối nhân lực** cho 5 khu nối tiếp: Nhận hàng → Cất hàng → Lấy hàng → Đóng hàng → Xuất hàng.

- **Dự báo:** B2 LightGBM dự đoán hàng chờ và xác suất nghẽn theo chân trời 5–30 phút, tự lùi về B1/B0 khi thiếu mô hình hoặc dữ liệu cũ.
- **Điều phối:** OR-Tools CP-SAT chọn phương án chuyển người thỏa mãn kỹ năng, khoảng cách và giới hạn an toàn; trưởng ca duyệt trước khi thực thi.
- **Mạng:** mô phỏng từng giây cho 5 profile 5G SA / 5G NSA / Wi-Fi 6 / 4G / OUTAGE, kèm ngân sách băng thông camera 4MP H.265 và độ tươi dữ liệu 1 s.
- **Web app:** giao diện Streamlit **chạy mô phỏng thật** mỗi lần bấm chạy — gọi trực tiếp engine S0–S9 (`python -m wms_sim.run`), không phải dữ liệu tính sẵn.

> **Lưu ý về số liệu:** mọi kết quả trong repo là **kết quả mô phỏng** theo giả định có ghi nguồn trong `sim/configs/*.yaml`, không phải số đo thực địa tại kho. Quyết định điều phối chạy ở **chế độ chạy bóng** (shadow mode), không thay đổi nhân lực thực tế.

## Giao diện web (live simulation)

App dùng bộ nhận diện **REV WIC 2026** (navy `#0A1E4A`, blue `#1D5BFF`, cyan `#22C3E6`, font Be Vietnam Pro) với logo chính thức từ [revwic.vn](https://revwic.vn/).

Mỗi lần chạy, app gọi:

```bash
python -m wms_sim.run --scenario <scenario> --network <network> --seed <seed> --out <thư mục tạm>
```

Engine S0–S9 chạy trong thư mục tạm (~8 giây), app đọc `ground_truth.parquet`, `metrics.json`, `recommendation.json`, `traffic_summary.json`, `traffic_budget.json`, `run_manifest.json`, `summary.md` rồi xoá thư mục tạm — không ghi vào `sim/outputs/`. Kết quả được cache theo `(kịch bản, mạng, seed)` để đổi tab không phải chạy lại; đổi thiết lập ở thanh bên rồi bấm **Chạy mô phỏng** để áp dụng cấu hình mới.

### Thanh bên

- Chọn **kịch bản**: `Cao điểm 11.11 · 4,5× tải nền` hoặc `Ngày thường`.
- Chọn **mạng**: `5G SA + MEC nội hạt`, `5G NSA`, `Wi-Fi 6`, `4G`, `OUTAGE`.
- Đặt **seed mô phỏng** và bấm **Chạy mô phỏng**.

### 4 tab nội dung

| Tab | Nội dung |
|---|---|
| **Tổng quan vận hành** | 4 KPI (MAE B2 @15′, tỉ lệ phát hiện nghẽn sớm, năng lực uplink, số đề xuất CP-SAT), biểu đồ hàng chờ 5 khu theo thời gian kèm vạch thời điểm đề xuất, thẻ đề xuất điều phối và phân bố mức cảnh báo theo khu |
| **Dự báo & mô hình** | So sánh B0 / B1 / B2 @15′, biểu đồ MAE theo chân trời 10–60 phút, thẻ cảnh báo sớm và chất lượng dữ liệu telemetry |
| **Mạng 5G & băng thông** | Đánh giá profile mạng, biểu đồ thanh nhu cầu – năng lực uplink, phân rã băng thông theo cấu phần, tỉ lệ nhận đủ và độ trễ video |
| **Nhật ký & nguồn** | Nhật ký 10 phase S0–S9 của lần chạy, danh sách artifact, thông tin mô phỏng, tải `summary.md` / `recommendation.json` |

Ảnh chụp giao diện (kịch bản 11.11, mạng 5G SA, seed 7):

- [`docs/screenshots/01-tong-quan.png`](docs/screenshots/01-tong-quan.png) — hero, thiết lập, KPI và biểu đồ hàng chờ
- [`docs/screenshots/02-de-xuat-va-canh-bao.png`](docs/screenshots/02-de-xuat-va-canh-bao.png) — đề xuất CP-SAT và phân bố cảnh báo theo khu
- [`docs/screenshots/03-du-bao-mo-hinh.png`](docs/screenshots/03-du-bao-mo-hinh.png) — so sánh B0/B1/B2, MAE theo chân trời, cảnh báo sớm và chất lượng dữ liệu
- [`docs/screenshots/04-mang-5g-bang-thong.png`](docs/screenshots/04-mang-5g-bang-thong.png) — đánh giá profile mạng, ngân sách uplink và chất lượng truyền tải
- [`docs/screenshots/05-nhat-ky-nguon.png`](docs/screenshots/05-nhat-ky-nguon.png) — nhật ký S0–S9, artifact, thông tin lần chạy và nút tải báo cáo

## Cấu trúc dự án

```text
.
├── streamlit_app.py              # App Streamlit live simulation (entrypoint deploy)
├── web/
│   ├── sim_runner.py             # Gọi engine S0–S9 qua subprocess, đọc artifact
│   ├── components.py             # Các khối HTML (hero, KPI, thẻ đề xuất, ...)
│   ├── charts.py                 # Biểu đồ Altair
│   └── theme.py                  # CSS + font REV WIC 2026
├── static/
│   ├── fonts/                    # Be Vietnam Pro (woff2, Vietnamese + Latin)
│   └── brand/                    # logo-dark.svg, logo-light.svg, favicon
├── requirements.txt              # Thư viện Python cho app + engine
├── packages.txt                  # libgomp1 (LightGBM trên Linux / Streamlit Cloud)
├── .streamlit/config.toml        # Theme sáng REV WIC + static serving
├── docs/
│   ├── smart-wms-5g-dashboard.html          # Dashboard 5 tab tĩnh (bản bổ trợ)
│   ├── pipeline-live.html                   # Sơ đồ chạy live standalone
│   ├── pipeline-smart-wms-5g.html           # Tài liệu pipeline kỹ thuật S0–S9
│   ├── hinh-1-kien-truc-4-lop-smart-wms-5g.png
│   ├── screenshots/                         # Ảnh chụp giao diện web app (5 ảnh)
│   └── de-xuat-y-tuong-vong-1.pdf           # Bản đề xuất vòng 1 (5 trang, gồm bìa)
├── notebooks/
│   ├── colab-smart-wms.ipynb     # Notebook Colab 23 ô (bản v7)
│   └── build_colab_notebook.py   # Script sinh lại notebook
├── sim/
│   ├── configs/                  # warehouse.yaml, network_profiles.yaml, policy.yaml
│   ├── models/                   # Mô hình B2 LightGBM đã huấn luyện sẵn
│   ├── wms_sim/                  # Mã nguồn pipeline S0–S9
│   ├── tests/                    # Kiểm thử pytest
│   ├── README.md                 # Tài liệu kỹ thuật khung mô phỏng
│   ├── pyproject.toml
│   └── requirements.txt
├── sim.zip                       # Gói sim/ rút gọn để upload lên Colab
└── .gitignore
```

Các thư mục sinh ra khi chạy (`sim/data/`, `sim/outputs/`), cache Python và file secrets đã được ignore.

## Chạy nhanh

### 1. Chạy web app (Streamlit)

Yêu cầu Python 3.12 (khuyến nghị tạo virtualenv).

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Mở `http://localhost:8501`. App không gọi mạng ngoài, không cần API key hay database; toàn bộ mô phỏng chạy cục bộ.

- Trên Linux, LightGBM cần `libgomp1` (`sudo apt-get install libgomp1`); file `packages.txt` khai báo sẵn cho Streamlit Community Cloud.
- App đọc cấu hình và mô hình trong `sim/configs/`, `sim/models/`; nếu thiếu mô hình, S5 tự lùi về B2 công thức và app vẫn chạy.

### 2. Chạy khung mô phỏng S0–S9

```bash
cd sim
pip install -e ".[full,dev]"

# Một kịch bản: 11.11 trên 5G SA, seed 7
python -m wms_sim.run --scenario 11.11 --network 5G_SA --seed 7

# So sánh cả 5 profile mạng
python -m wms_sim.run --scenario 11.11 --all-networks --seed 7

# Chạy kiểm thử
pytest

# (Tuỳ chọn) sinh dữ liệu và huấn luyện lại B2 LightGBM
python -m wms_sim.train
```

Kết quả mặc định nằm ở `sim/outputs/<scenario>__<network>__seed<seed>/`. Khi không có mô hình trong `sim/models/`, S5 vẫn chạy bằng B2 công thức (fallback B1/B0).

### 3. Chạy notebook trên Google Colab

1. Mở `notebooks/colab-smart-wms.ipynb` bằng Colab (hoặc upload lên Colab).
2. Upload `sim.zip` ở thư mục gốc repo khi được hỏi (hoặc để sẵn trong `/content`).
3. Chọn **Runtime → Run all**. Phần sinh dữ liệu và huấn luyện lại ở mục 7 là tuỳ chọn, mặc định bỏ qua (`RUN_TRAIN = False`).

## Deploy

Repo đã sẵn sàng để deploy dưới dạng Streamlit app (entrypoint `streamlit_app.py`):

- **Streamlit Community Cloud:** tạo app từ repo, chọn nhánh `main`, entrypoint `streamlit_app.py`, Python 3.12. Streamlit Cloud tự đọc `requirements.txt` và `packages.txt` (`libgomp1` cho LightGBM).
- **Render:** tạo Web Service từ repo, cài đặt:
  - Build command: `pip install -r requirements.txt`
  - Start command: `streamlit run streamlit_app.py --server.port $PORT --server.address 0.0.0.0`
  - Nếu môi trường build không có `libgomp1`, thêm bước cài `apt-get` hoặc dùng Docker base image có sẵn thư viện này.

Không cần biến môi trường hay dịch vụ phụ trợ. Lần chạy đầu tiên mất thêm ~8 giây để engine sinh kết quả; các lần sau trong cùng phiên được cache.

## Công nghệ

| Thành phần | Vai trò |
|---|---|
| Python 3.12 | Runtime chung cho app, mô phỏng và notebook |
| Streamlit | Web app, điều khiển thiết lập, cache kết quả, tải báo cáo |
| Altair | Biểu đồ hàng chờ và MAE theo chân trời |
| HTML/CSS + font Be Vietnam Pro | Giao diện theo bộ nhận diện REV WIC 2026 |
| SimPy | Sinh sự kiện kho ở S1 |
| NumPy, pandas, PyArrow | Mô phỏng mạng, xử lý Parquet, tính chỉ số |
| LightGBM, scikit-learn | Học phần dư B2 và tính PR-AUC |
| OR-Tools CP-SAT | Tối ưu điều phối nhân lực ở S6 |
| PyYAML | Cấu hình tham số kho, mạng, chính sách |
| pytest | Kiểm thử chặn lỗi pipeline |

## Tài liệu

- [`docs/de-xuat-y-tuong-vong-1.pdf`](docs/de-xuat-y-tuong-vong-1.pdf) — bản đề xuất ý tưởng vòng 1 (5 trang, gồm bìa).
- [`docs/smart-wms-5g-dashboard.html`](docs/smart-wms-5g-dashboard.html) — dashboard 5 tab tĩnh (mở trực tiếp bằng trình duyệt).
- [`docs/pipeline-live.html`](docs/pipeline-live.html) — sơ đồ mô phỏng live standalone.
- [`docs/pipeline-smart-wms-5g.html`](docs/pipeline-smart-wms-5g.html) — tài liệu kỹ thuật 10 bước S0–S9.
- [`sim/README.md`](sim/README.md) — tech stack, cấu trúc, hợp đồng dữ liệu, kết quả mẫu và giới hạn.

## Giả định & phạm vi

- Các con số băng thông (4MP H.265, 22 Mbps/khu, 110 Mbps cho 5 khu, cần 135,2 Mbps → 169,0 Mbps UL), độ tươi dữ liệu 1 s và kết quả 5 mạng là **giả định mô phỏng có nguồn** trong YAML.
- Trong 5 profile mạng, chỉ **5G SA** đạt ngân sách băng thông; các profile còn lại dùng làm đối chứng.
- AI trong phạm vi mô phỏng gồm **B2 LightGBM + OR-Tools CP-SAT + chỉ số cảnh báo**; không có thị giác máy tính/YOLO, không đếm hàng chờ bằng camera và không gọi LLM/API AI bên ngoài.
- Web app chạy engine trên dữ liệu giả định của repo (không kết nối WMS thật); đề xuất điều phối được duyệt trong mô phỏng ở chế độ chạy bóng. Dashboard tĩnh trong `docs/` là bản bổ trợ, dùng dữ liệu tính sẵn.
- Bộ nhận diện (màu, logo, favicon) và font Be Vietnam Pro trong `static/` thuộc REV WIC / Google Fonts (SIL Open Font License).
