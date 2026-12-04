# FinTrack - Personal Finance Management System

Aplikasi web untuk proyek Tugas 11 Komputasi Awan dan Terdistribusi, Kelompok VarioNugas.

## 1. Teknologi

- Backend: Python 3 + Flask
- Frontend: HTML, CSS, JavaScript
- Komunikasi: HTTP REST API
- Format pertukaran data: JSON
- Penyimpanan: file JSON lokal (tanpa database)
- Deployment: AWS EC2 Linux
- Production server: Gunicorn

## 2. Fitur aplikasi

- Register dan login pengguna
- Password disimpan dalam bentuk hash, bukan teks biasa
- Dashboard: saldo, pemasukan, pengeluaran, transaksi terbaru, ringkasan anggaran
- Pencatatan transaksi pemasukan dan pengeluaran (CRUD)
- Pengelolaan kategori (CRUD)
- Pengelolaan anggaran per kategori dan bulan (CRUD)
- Laporan pengeluaran per kategori
- Pengelolaan profil pengguna
- Data transaksi dan kategori dipisahkan berdasarkan akun pengguna
- Session cookie HttpOnly dan SameSite Lax
- CSRF token untuk request yang mengubah data

## 3. Menjalankan di Windows

Persyaratan:
- Python 3.10 atau lebih baru (disarankan Python 3.12)
- Browser modern

Periksa Python:

```powershell
py --version
```

Ekstrak ZIP, buka folder `FinTrack_Python`, lalu klik dua kali `run.bat`, atau jalankan dari PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
```

Jika PowerShell menolak aktivasi virtual environment, jalankan tanpa aktivasi:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Buka browser:

```text
http://127.0.0.1:5000
```

Buat akun melalui halaman Register. Tidak ada akun demo atau password bawaan.

## 4. Menjalankan di Linux/macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
```

Buka `http://127.0.0.1:5000`.

## 5. Lokasi penyimpanan data

Secara default data disimpan pada:

```text
./data/fintrack-data.json
```

Data tetap tersimpan setelah aplikasi dihentikan dan dijalankan kembali. Jangan menghapus folder `data` jika ingin mempertahankan data pengguna.

Untuk menentukan folder lain pada PowerShell:

```powershell
$env:FINTRACK_DATA_DIR="C:\FinTrackData"
python app.py
```

## 6. API utama

Semua endpoint API menggunakan prefix `/api`.

| Method | Endpoint | Fungsi |
|---|---|---|
| GET | `/api/health` | Pemeriksaan status aplikasi |
| GET | `/api/auth/csrf` | Mendapatkan CSRF token |
| POST | `/api/auth/register` | Registrasi |
| POST | `/api/auth/login` | Login |
| GET | `/api/auth/me` | Informasi pengguna aktif |
| POST | `/api/auth/logout` | Logout |
| GET | `/api/dashboard/summary` | Ringkasan dashboard |
| GET/POST | `/api/transactions` | Daftar/tambah transaksi |
| PUT/DELETE | `/api/transactions/{id}` | Ubah/hapus transaksi |
| GET/POST | `/api/categories` | Daftar/tambah kategori |
| PUT/DELETE | `/api/categories/{id}` | Ubah/hapus kategori |
| GET/POST | `/api/budgets` | Daftar/tambah anggaran |
| PUT/DELETE | `/api/budgets/{id}` | Ubah/hapus anggaran |
| GET | `/api/reports/expenses` | Laporan pengeluaran |
| PUT | `/api/profile` | Ubah profil |

Request POST, PUT, dan DELETE membutuhkan session cookie serta header `X-CSRF-TOKEN`. Frontend yang disediakan sudah menangani proses ini.

## 7. Deployment ke AWS EC2 Ubuntu

### A. Siapkan EC2

Gunakan Ubuntu Server 22.04 LTS atau 24.04 LTS. Buat Security Group:
- SSH TCP 22: batasi ke IP publik milik sendiri.
- Custom TCP 8080: batasi ke IP sendiri untuk pengujian awal.

Jangan membuka SSH ke seluruh internet.

### B. Salin project ke EC2

Dari PowerShell, sesuaikan nama file key pair dan IP EC2:

```powershell
scp -i "path\key-pair.pem" -r .\FinTrack_Python ubuntu@PUBLIC_IP_EC2:~/FinTrack_Python
```

Login:

```powershell
ssh -i "path\key-pair.pem" ubuntu@PUBLIC_IP_EC2
```

### C. Pasang aplikasi

```bash
cd ~/FinTrack_Python
chmod +x deploy-ec2.sh
./deploy-ec2.sh
```

Periksa service:

```bash
sudo systemctl status fintrack
sudo journalctl -u fintrack -f
```

Uji aplikasi melalui:

```text
http://PUBLIC_IP_EC2:8080
```

Untuk akses publik, pasang reverse proxy seperti Nginx dan sertifikat TLS/HTTPS. Setelah HTTPS aktif, ubah `SESSION_COOKIE_SECURE=true` di `/etc/fintrack.env`, kemudian restart service.

## 8. Docker (opsional)

Build image:

```bash
docker build -t fintrack:1.0 .
```

Jalankan:

```bash
docker run -d --name fintrack \
  -p 8080:8080 \
  -v fintrack-data:/app/data \
  fintrack:1.0
```

Volume menjaga file JSON tetap ada ketika container diganti.

## 9. Catatan arsitektur dan batasan

1. Aplikasi menggunakan file JSON agar tetap sesuai pendekatan penyimpanan tanpa database.
2. Penyimpanan JSON cocok untuk demonstrasi satu instance dan beban kecil, bukan sistem produksi multi-instance.
3. Gunakan satu Gunicorn worker untuk prototipe JSON ini. Beberapa worker atau beberapa EC2 dapat membuat salinan data berbeda dan menimbulkan konflik penulisan.
4. Jika aplikasi akan di-scale secara horizontal di belakang Load Balancer, penyimpanan perlu dipindahkan ke layanan data bersama. Hal ini dapat menjadi pembahasan solusi pada analisis arsitektur Tugas 11.
5. Password disimpan sebagai hash menggunakan Werkzeug.
6. Aplikasi ini merupakan prototipe akademik, bukan sistem keuangan produksi. Backup file data secara berkala dan gunakan HTTPS untuk akses publik.

## 10. Struktur folder

```text
FinTrack_Python/
├── app.py
├── wsgi.py
├── requirements.txt
├── run.bat
├── run.sh
├── Dockerfile
├── deploy-ec2.sh
├── README.md
├── templates/
│   └── index.html
├── static/
│   ├── css/styles.css
│   └── js/app.js
└── data/
    └── fintrack-data.json (dibuat otomatis saat aplikasi dijalankan)
```
