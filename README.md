# Smart WMS 5G

**Hệ thống dự báo điểm nghẽn và điều phối nhân lực thông minh trong kho thương mại điện tử ứng dụng 5G**

Đề tài dự thi **WIC-2026** · Trường Đại học Giao thông vận tải TP.HCM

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
- **Demo:** giao diện Streamlit 5 tab, chạy hoàn toàn bằng dữ liệu tính sẵn ở phía trình duyệt — không cần backend hay database.

> **Lưu ý về số liệu:** mọi kết quả trong repo là **kết quả mô phỏng** theo giả định có ghi nguồn trong `sim/configs/*.yaml`, không phải số đo thực địa tại kho.

## Giao diện demo

App Streamlit bọc dashboard HTML trong một iframe toàn màn hình. Dashboard gồm 5 tab:

| Tab | Nội dung |
|---|---|
| **1. Mô tả đề tài & 5 giai đoạn kho** | Tổng quan đề tài và mục tiêu, điểm nghẽn tiềm ẩn, cách xử lý của từng giai đoạn Nhận – Cất – Lấy – Đóng – Xuất hàng |
| **2. Công nghệ & Mô hình toán học (ML)** | Mô hình dự báo tải, công thức ước tính nhân lực cần thiết, vai trò của ML (LightGBM + CP-SAT) |
| **3. Pipeline hệ thống (S0–S9)** | 10 bước kỹ thuật từ cấu hình, sinh sự kiện, mô phỏng mạng, dự báo, tối ưu đến phản hồi và đánh giá |
| **4. Sơ đồ chạy Live (5G vs Wi-Fi 6)** | Mô phỏng trực quan trên canvas: Play/Dừng, Đặt lại, tốc độ 1×/2×/4×, kịch bản Ngày thường/11.11, mạng 5G SA/Wi-Fi 6, HUD và nhật ký cảnh báo |
| **5. Dashboard & Ngưỡng cảnh báo** | Bảng phân loại cảnh báo 4 mức, mốc 15/60 phút, công thức hiển thị, chỉ số phụ trợ và KPI theo giai đoạn |

Ngoài app, `docs/pipeline-live.html` là sơ đồ chạy live standalone và `docs/pipeline-smart-wms-5g.html` là tài liệu pipeline kỹ thuật chi tiết.

## Cấu trúc dự án

```text
.
├── streamlit_app.py              # App Streamlit (entrypoint deploy)
├── requirements.txt              # Thư viện cho app demo
├── .streamlit/config.toml        # Theme tối cho Streamlit
├── docs/
│   ├── smart-wms-5g-dashboard.html          # Dashboard 5 tab (app dùng file này)
│   ├── pipeline-live.html                   # Sơ đồ chạy live standalone
│   ├── pipeline-smart-wms-5g.html           # Tài liệu pipeline kỹ thuật S0–S9
│   ├── hinh-1-kien-truc-4-lop-smart-wms-5g.png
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

### 1. Chạy giao diện demo (Streamlit)

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Mở `http://localhost:8501`. App không gọi mạng ngoài, không cần API key hay database.

### 2. Chạy khung mô phỏng S0–S9

Yêu cầu Python 3.12.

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

Repo đã sẵn sàng để deploy dưới dạng Streamlit app:

- **Streamlit Community Cloud:** tạo app từ repo, chọn nhánh `main`, entrypoint `streamlit_app.py`, Python 3.12.
- **Render:** tạo Web Service từ repo, cài đặt:
  - Build command: `pip install -r requirements.txt`
  - Start command: `streamlit run streamlit_app.py --server.port $PORT --server.address 0.0.0.0`

Không cần biến môi trường hay dịch vụ phụ trợ.

## Công nghệ

| Thành phần | Vai trò |
|---|---|
| Python 3.12 | Runtime chung cho app, mô phỏng và notebook |
| Streamlit | Bọc và phục vụ dashboard HTML |
| HTML/CSS/JavaScript (Canvas) | Giao diện 5 tab và sơ đồ chạy live |
| SimPy | Sinh sự kiện kho ở S1 |
| NumPy, pandas, PyArrow | Mô phỏng mạng, xử lý Parquet, tính chỉ số |
| LightGBM, scikit-learn | Học phần dư B2 và tính PR-AUC |
| OR-Tools CP-SAT | Tối ưu điều phối nhân lực ở S6 |
| PyYAML | Cấu hình tham số kho, mạng, chính sách |
| pytest | Kiểm thử chặn lỗi pipeline |

## Tài liệu

- [`docs/de-xuat-y-tuong-vong-1.pdf`](docs/de-xuat-y-tuong-vong-1.pdf) — bản đề xuất ý tưởng vòng 1 (5 trang, gồm bìa).
- [`docs/smart-wms-5g-dashboard.html`](docs/smart-wms-5g-dashboard.html) — dashboard 5 tab (mở trực tiếp bằng trình duyệt).
- [`docs/pipeline-live.html`](docs/pipeline-live.html) — sơ đồ mô phỏng live standalone.
- [`docs/pipeline-smart-wms-5g.html`](docs/pipeline-smart-wms-5g.html) — tài liệu kỹ thuật 10 bước S0–S9.
- [`sim/README.md`](sim/README.md) — tech stack, cấu trúc, hợp đồng dữ liệu, kết quả mẫu và giới hạn.

## Giả định & phạm vi

- Các con số băng thông (4MP H.265, 22 Mbps/khu, 110 Mbps cho 5 khu, cần 135,2 Mbps → 169,0 Mbps UL), độ tươi dữ liệu 1 s và kết quả 5 mạng là **giả định mô phỏng có nguồn** trong YAML.
- Trong 5 profile mạng, chỉ **5G SA** đạt ngân sách băng thông; các profile còn lại dùng làm đối chứng.
- AI trong phạm vi mô phỏng gồm **B2 LightGBM + OR-Tools CP-SAT + AI Insight theo mẫu**; không có thị giác máy tính/YOLO, không đếm hàng chờ bằng camera và không gọi LLM/API AI bên ngoài.
- Dashboard dùng dữ liệu tính sẵn; các nút Play/Dừng/Đặt lại điều khiển mô phỏng phía trình duyệt, không kết nối WMS thật.
