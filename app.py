import base64
import os
import sqlite3
from datetime import datetime
from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from PIL import Image

# ---------------------------------------------------------------- Konfigurasi
DB_PATH = Path(__file__).parent / "kas.db"
IURAN_PER_MINGGU = 5000
JUMLAH_MINGGU = 4
PIN_BENDAHARA = os.environ.get("KAS_PIN", "bendahara123")  # ganti lewat env var
NAMA_BULAN = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

LOGO_PATH = Path(__file__).parent / "assets" / "logo.png"


def logo_base64() -> str:
    if LOGO_PATH.exists():
        return base64.b64encode(LOGO_PATH.read_bytes()).decode()
    return ""


try:
    _icon = Image.open(LOGO_PATH) if LOGO_PATH.exists() else None
except Exception:
    _icon = None

st.set_page_config(page_title="Kas Kelas STT Cipasung", page_icon=_icon, layout="wide")

CSS = """
<style>
:root {
    --hijau-gelap: #064e3b;
    --hijau-tua: #047857;
    --hijau: #10b981;
    --hijau-muda: #d1fae5;
    --hijau-pucat: #ecfdf5;
    --merah: #b91c1c;
    --teks: #0f2a22;
    --radius: 14px;
    --bayangan: 0 6px 18px rgba(6, 78, 59, 0.14);
}

/* Latar belakang halaman: gradasi hijau + pola segitiga halus */
.stApp {
    background-color: var(--hijau-pucat);
    background-image:
        linear-gradient(60deg, rgba(4,120,87,0.06) 25%, transparent 25%),
        linear-gradient(120deg, rgba(4,120,87,0.06) 25%, transparent 25%),
        linear-gradient(165deg, #f0fdf4 0%, #d1fae5 48%, #a7f3d0 100%);
    background-size: 64px 110px, 64px 110px, 100% 100%;
    background-attachment: fixed;
    color: var(--teks);
}
header[data-testid="stHeader"] { background: transparent; }

/* Panel isi utama */
.block-container {
    background: rgba(255, 255, 255, 0.90);
    border-radius: 20px;
    padding: 2rem 2.2rem 2.5rem 2.2rem;
    margin-top: 1rem;
    box-shadow: var(--bayangan);
    border: 1px solid rgba(4, 120, 87, 0.15);
    max-width: 1200px;
}

/* Sidebar */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, var(--hijau-gelap) 0%, var(--hijau-tua) 100%);
}
section[data-testid="stSidebar"] * { color: #ffffff; }
.sidebar-logo { text-align: center; margin-bottom: 14px; }
.sidebar-logo img { width: 130px; border-radius: 12px; border: 2px solid rgba(255,255,255,0.35); }
.sidebar-logo div { font-weight: 700; margin-top: 8px; letter-spacing: 0.04em; }

/* Header */
.header-box {
    display: flex; align-items: center; gap: 20px;
    background: linear-gradient(135deg, var(--hijau-gelap) 0%, var(--hijau-tua) 100%);
    padding: 18px 24px; border-radius: var(--radius); margin-bottom: 20px;
    box-shadow: var(--bayangan);
}
.header-box img { height: 84px; border-radius: 10px; border: 2px solid rgba(255,255,255,0.4); }
.header-box h1 { color: #ffffff; margin: 0; font-size: 1.8rem; line-height: 1.2; }
.header-box p { color: #a7f3d0; margin: 4px 0 0 0; font-size: 0.95rem; }

/* Kartu ringkasan */
.kartu-wrap { display: flex; gap: 14px; flex-wrap: wrap; margin-bottom: 20px; }
.kartu {
    flex: 1 1 220px; border-radius: var(--radius); padding: 18px 20px; color: #ffffff;
    box-shadow: var(--bayangan);
}
.kartu .label { font-size: 0.82rem; opacity: 0.92; letter-spacing: 0.05em; text-transform: uppercase; }
.kartu .nilai { font-size: 1.85rem; font-weight: 700; margin-top: 6px; }
.kartu .ket { font-size: 0.8rem; opacity: 0.92; margin-top: 4px; }
.kartu.hijau { background: linear-gradient(135deg, #047857, #10b981); }
.kartu.merah { background: linear-gradient(135deg, #991b1b, #ef4444); }
.kartu.biru  { background: linear-gradient(135deg, #064e3b, #0f766e); }

/* Teks bantu */
.teks-saldo { color: var(--hijau-gelap); font-size: 1.05rem; }
.teks-saldo b { color: var(--hijau-tua); }
.judul-merah { color: var(--merah); }

/* Tombol */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
    background: linear-gradient(135deg, var(--hijau-tua), var(--hijau));
    color: #ffffff; border: none; border-radius: 10px;
    padding: 0.5rem 1.3rem; font-weight: 600;
    box-shadow: 0 2px 6px rgba(4, 120, 87, 0.35);
}
.stButton > button:hover, .stDownloadButton > button:hover, .stFormSubmitButton > button:hover {
    background: linear-gradient(135deg, var(--hijau-gelap), var(--hijau-tua)); color: #ffffff;
}
section[data-testid="stSidebar"] .stButton > button,
section[data-testid="stSidebar"] .stDownloadButton > button {
    background: rgba(255,255,255,0.16); border: 1px solid rgba(255,255,255,0.45); box-shadow: none;
}

/* Tab */
button[data-baseweb="tab"] { font-weight: 600; color: var(--hijau-gelap); }
button[data-baseweb="tab"][aria-selected="true"] { color: var(--hijau-tua); }
div[data-baseweb="tab-highlight"] { background-color: var(--hijau-tua); }

/* Input, tabel, metric */
div[data-baseweb="input"], div[data-baseweb="select"] > div, textarea {
    border-radius: 10px !important;
}
div[data-testid="stDataFrame"], div[data-testid="stDataEditor"] {
    border-radius: 12px; overflow: hidden; border: 1px solid rgba(4,120,87,0.25);
}
div[data-testid="stMetric"] {
    background: var(--hijau-pucat); border: 1px solid var(--hijau-muda);
    border-left: 5px solid var(--hijau-tua); border-radius: 12px; padding: 12px 16px;
}
h2, h3, h4 { color: var(--hijau-gelap); }
</style>
"""


def rupiah(n) -> str:
    return "Rp {:,.0f}".format(n).replace(",", ".")


def header_html(subtitle: str) -> str:
    b64 = logo_base64()
    img = f'<img src="data:image/png;base64,{b64}" alt="Logo STT Cipasung">' if b64 else ""
    return (
        f'<div class="header-box">{img}<div><h1>Kas Kelas STT Cipasung</h1>'
        f"<p>{subtitle}</p></div></div>"
    )


# ------------------------------------------------------------------ Database
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS mahasiswa (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nama TEXT NOT NULL UNIQUE
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS pembayaran (
                mahasiswa_id INTEGER NOT NULL,
                tahun INTEGER NOT NULL,
                bulan INTEGER NOT NULL,
                minggu INTEGER NOT NULL,
                lunas INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (mahasiswa_id, tahun, bulan, minggu),
                FOREIGN KEY (mahasiswa_id) REFERENCES mahasiswa(id) ON DELETE CASCADE
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS pengambilan (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tanggal TEXT NOT NULL,
                jumlah INTEGER NOT NULL,
                alasan TEXT NOT NULL
            )"""
        )


def daftar_mahasiswa() -> pd.DataFrame:
    with get_conn() as conn:
        return pd.read_sql_query(
            "SELECT id, nama FROM mahasiswa ORDER BY nama COLLATE NOCASE, id", conn
        )


def tambah_mahasiswa(nama: str) -> bool:
    try:
        with get_conn() as conn:
            conn.execute("INSERT INTO mahasiswa (nama) VALUES (?)", (nama.strip(),))
        return True
    except sqlite3.IntegrityError:
        return False


def hapus_mahasiswa(mid: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM mahasiswa WHERE id = ?", (mid,))


def muat_pembayaran(tahun: int, bulan: int) -> pd.DataFrame:
    mhs = daftar_mahasiswa()
    with get_conn() as conn:
        bayar = pd.read_sql_query(
            "SELECT mahasiswa_id, minggu, lunas FROM pembayaran WHERE tahun=? AND bulan=?",
            conn, params=(tahun, bulan),
        )
    status = {(r.mahasiswa_id, r.minggu): bool(r.lunas) for r in bayar.itertuples()}
    df = pd.DataFrame({"id": mhs["id"], "Nama": mhs["nama"]})
    for w in range(1, JUMLAH_MINGGU + 1):
        df[f"Minggu {w}"] = [status.get((mid, w), False) for mid in mhs["id"]]
    return df


def simpan_pembayaran(tahun: int, bulan: int, df: pd.DataFrame) -> None:
    rows = []
    for r in df.itertuples(index=False):
        for w in range(1, JUMLAH_MINGGU + 1):
            rows.append((int(r.id), tahun, bulan, w, int(bool(getattr(r, f"Minggu_{w}")))))
    with get_conn() as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO pembayaran (mahasiswa_id, tahun, bulan, minggu, lunas) VALUES (?,?,?,?,?)",
            rows,
        )


def rekap_tahunan(tahun: int) -> pd.DataFrame:
    mhs = daftar_mahasiswa()
    with get_conn() as conn:
        bayar = pd.read_sql_query(
            "SELECT mahasiswa_id, bulan, SUM(lunas) AS n FROM pembayaran WHERE tahun=? GROUP BY mahasiswa_id, bulan",
            conn, params=(tahun,),
        )
    ids = mhs["id"].tolist()
    df = pd.DataFrame({"Nama": mhs["nama"].tolist()})
    for i, nama in enumerate(NAMA_BULAN, start=1):
        s = bayar[bayar["bulan"] == i].set_index("mahasiswa_id")["n"]
        df[nama] = (s.reindex(ids).fillna(0).astype(int) * IURAN_PER_MINGGU).tolist()
    df["Total"] = df[NAMA_BULAN].sum(axis=1)
    return df.reset_index(drop=True)


def rekap_tahunan_tampil(tahun: int) -> pd.DataFrame:
    """Rekap tahunan + baris TOTAL KAS, siap untuk ditampilkan/diekspor."""
    df = rekap_tahunan(tahun)
    if df.empty:
        return df
    total_row = {"Nama": "TOTAL KAS"}
    total_row.update({c: int(df[c].sum()) for c in NAMA_BULAN + ["Total"]})
    return pd.concat([df, pd.DataFrame([total_row])], ignore_index=True)


def rekap_bulanan(tahun: int) -> pd.DataFrame:
    """Rekap detail per mahasiswa per bulan, terurut nama lalu bulan."""
    kolom = (
        ["Nama", "Bulan"]
        + [f"Minggu {w}" for w in range(1, JUMLAH_MINGGU + 1)]
        + ["Minggu Lunas", "Total (Rp)"]
    )
    mhs = daftar_mahasiswa()
    if mhs.empty:
        return pd.DataFrame(columns=kolom)

    with get_conn() as conn:
        bayar = pd.read_sql_query(
            "SELECT mahasiswa_id, bulan, minggu, lunas FROM pembayaran WHERE tahun=?",
            conn, params=(tahun,),
        )
    status = {
        (int(r.mahasiswa_id), int(r.bulan), int(r.minggu)): bool(r.lunas)
        for r in bayar.itertuples()
    }

    rows = []
    for mid, nama in mhs[["id", "nama"]].itertuples(index=False):
        for no_bulan, nama_bulan in enumerate(NAMA_BULAN, start=1):
            lunas = [
                status.get((int(mid), no_bulan, w), False)
                for w in range(1, JUMLAH_MINGGU + 1)
            ]
            jumlah = sum(lunas)
            baris = {"Nama": nama, "Bulan": nama_bulan}
            for w, status_lunas in enumerate(lunas, start=1):
                baris[f"Minggu {w}"] = "Lunas" if status_lunas else "Belum"
            baris["Minggu Lunas"] = jumlah
            baris["Total (Rp)"] = jumlah * IURAN_PER_MINGGU
            rows.append(baris)
    return pd.DataFrame(rows, columns=kolom)


def riwayat_pengambilan_tahun(tahun: int) -> pd.DataFrame:
    with get_conn() as conn:
        return pd.read_sql_query(
            """SELECT tanggal AS Tanggal, jumlah AS Jumlah, alasan AS Alasan
               FROM pengambilan
               WHERE substr(tanggal, 1, 4) = ?
               ORDER BY tanggal ASC, id ASC""",
            conn, params=(str(tahun),),
        )


# ------------------------------------------------------------- Ekspor laporan
KOLOM_UANG = set(NAMA_BULAN) | {"Total", "Total (Rp)", "Jumlah"}
FILL_HEADER = PatternFill("solid", fgColor="047857")
FILL_ZEBRA = PatternFill("solid", fgColor="ECFDF5")
FILL_TOTAL = PatternFill("solid", fgColor="D1FAE5")
SIDE_TIPIS = Side(style="thin", color="A7F3D0")
SIDE_TOTAL = Side(style="double", color="047857")
BORDER_TIPIS = Border(left=SIDE_TIPIS, right=SIDE_TIPIS, top=SIDE_TIPIS, bottom=SIDE_TIPIS)


def buat_csv(df: pd.DataFrame) -> bytes:
    # utf-8-sig agar karakter terbaca benar saat dibuka di Excel
    return df.to_csv(index=False, lineterminator="\n").encode("utf-8-sig")


def format_rupiah_tampil(df: pd.DataFrame, kolom_uang) -> pd.DataFrame:
    hasil = df.copy()
    for c in kolom_uang:
        if c in hasil.columns:
            hasil[c] = hasil[c].map(lambda v: rupiah(int(v)) if pd.notna(v) else "")
    return hasil


def _tulis_lembar_excel(ws, df: pd.DataFrame, judul: str, tahun: int) -> None:
    jumlah_kolom = max(len(df.columns), 1)
    now = datetime.now()

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=jumlah_kolom)
    sel_judul = ws.cell(row=1, column=1, value=f"{judul} — Tahun {tahun}")
    sel_judul.font = Font(bold=True, size=14, color="064E3B")
    sel_judul.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 24

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=jumlah_kolom)
    sel_sub = ws.cell(
        row=2, column=1,
        value=f"Kas Kelas STT Cipasung  |  Diunduh: {now:%d-%m-%Y %H:%M}",
    )
    sel_sub.font = Font(size=10, italic=True, color="047857")
    sel_sub.alignment = Alignment(horizontal="left", vertical="center")

    # Header tabel di baris 4
    for j, nama_kolom in enumerate(df.columns, start=1):
        sel = ws.cell(row=4, column=j, value=str(nama_kolom))
        sel.font = Font(bold=True, color="FFFFFF")
        sel.fill = FILL_HEADER
        sel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        sel.border = BORDER_TIPIS
    ws.row_dimensions[4].height = 24

    lebar = {j: len(str(kolom)) + 2 for j, kolom in enumerate(df.columns, start=1)}
    baris_terakhir_data = 4
    baris_total = None

    for i, (_, baris) in enumerate(df.iterrows()):
        r = 5 + i
        baris_terakhir_data = r
        is_total = str(baris.iloc[0]).strip().upper() == "TOTAL KAS"
        if is_total:
            baris_total = r
        for j, kolom in enumerate(df.columns, start=1):
            nilai = baris.iloc[j - 1]
            if nilai is None or (not isinstance(nilai, str) and pd.isna(nilai)):
                nilai = None
            elif hasattr(nilai, "item"):
                nilai = nilai.item()

            sel = ws.cell(row=r, column=j, value=nilai)
            if isinstance(nilai, (int, float)) and not isinstance(nilai, bool):
                if kolom in KOLOM_UANG:
                    sel.number_format = '"Rp" #,##0'
                    teks = f"Rp {nilai:,.0f}"
                else:
                    sel.number_format = "#,##0"
                    teks = f"{nilai:,.0f}"
                sel.alignment = Alignment(horizontal="right", vertical="center")
            else:
                teks = "" if nilai is None else str(nilai)
                sel.alignment = Alignment(horizontal="left", vertical="center")

            if is_total:
                sel.font = Font(bold=True, color="064E3B")
                sel.fill = FILL_TOTAL
                sel.border = Border(
                    left=SIDE_TIPIS, right=SIDE_TIPIS,
                    top=SIDE_TOTAL, bottom=SIDE_TIPIS,
                )
            else:
                sel.border = BORDER_TIPIS
                if i % 2 == 1:
                    sel.fill = FILL_ZEBRA

            lebar[j] = max(lebar[j], len(teks) + 2, len(str(kolom)) + 2)

    for j, w in lebar.items():
        ws.column_dimensions[get_column_letter(j)].width = min(max(w, 10), 42)

    ws.freeze_panes = "A5"
    batas_filter = (baris_total - 1) if baris_total else baris_terakhir_data
    if batas_filter >= 5:
        ws.auto_filter.ref = f"A4:{get_column_letter(jumlah_kolom)}{batas_filter}"


def buat_excel_laporan(tahun: int, rekap_df: pd.DataFrame | None = None) -> bytes:
    """Workbook Excel berisi 3 lembar rekap yang sudah terurut dan berformat."""
    if rekap_df is None:
        rekap_df = rekap_tahunan_tampil(tahun)
    lembar = [
        ("Rekap Tahunan", rekap_df, "Rekap Tahunan Kas"),
        ("Rekap Bulanan", rekap_bulanan(tahun), "Rekap Bulanan (Detail Mingguan)"),
        ("Riwayat Pengambilan", riwayat_pengambilan_tahun(tahun), "Riwayat Pengambilan Kas"),
    ]
    wb = Workbook()
    wb.remove(wb.active)
    for nama_lembar, df, judul in lembar:
        ws = wb.create_sheet(title=nama_lembar[:31])
        _tulis_lembar_excel(ws, df, judul, tahun)
    output = BytesIO()
    wb.save(output)
    return output.getvalue()


# ------------------------------------------------------- Total & pengambilan
def total_terkumpul(live=None) -> int:
    """Total seluruh uang terkumpul (semua bulan & tahun).
    live = (tahun, bulan, jumlah_minggu_lunas) dari centang yang belum disimpan,
    supaya total langsung berubah saat bendahara mencentang."""
    with get_conn() as conn:
        total = conn.execute("SELECT COALESCE(SUM(lunas), 0) FROM pembayaran").fetchone()[0]
        if live:
            t, b, n = live
            tersimpan = conn.execute(
                "SELECT COALESCE(SUM(lunas), 0) FROM pembayaran WHERE tahun=? AND bulan=?", (t, b)
            ).fetchone()[0]
            total = total - tersimpan + n
    return int(total) * IURAN_PER_MINGGU


def total_diambil() -> int:
    with get_conn() as conn:
        return int(conn.execute("SELECT COALESCE(SUM(jumlah), 0) FROM pengambilan").fetchone()[0])


def catat_pengambilan(tanggal: str, jumlah: int, alasan: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO pengambilan (tanggal, jumlah, alasan) VALUES (?,?,?)",
            (tanggal, int(jumlah), alasan.strip()),
        )


def riwayat_pengambilan() -> pd.DataFrame:
    with get_conn() as conn:
        return pd.read_sql_query(
            "SELECT tanggal AS Tanggal, jumlah AS Jumlah, alasan AS Alasan FROM pengambilan ORDER BY id DESC",
            conn,
        )


def tampilkan_ringkasan(wadah, live=None) -> None:
    masuk = total_terkumpul(live)
    keluar = total_diambil()
    saldo = masuk - keluar
    wadah.markdown(
        f"""
        <div class="kartu-wrap">
          <div class="kartu hijau">
            <div class="label">Total Uang Terkumpul</div>
            <div class="nilai">{rupiah(masuk)}</div>
            <div class="ket">Seluruh pembayaran semua bulan</div>
          </div>
          <div class="kartu merah">
            <div class="label">Total Uang Diambil</div>
            <div class="nilai">{rupiah(keluar)}</div>
            <div class="ket">Seluruh pengambilan oleh bendahara</div>
          </div>
          <div class="kartu biru">
            <div class="label">Saldo Kas Saat Ini</div>
            <div class="nilai">{rupiah(saldo)}</div>
            <div class="ket">Terkumpul dikurangi diambil</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------- Login
def cek_login() -> bool:
    if st.session_state.get("login"):
        return True
    st.markdown(header_html("Login Bendahara"), unsafe_allow_html=True)
    pin = st.text_input("PIN", type="password")
    if st.button("Masuk"):
        if pin == PIN_BENDAHARA:
            st.session_state["login"] = True
            st.rerun()
        else:
            st.error("PIN salah.")
    return False


# ------------------------------------------------------------------- Halaman
def tab_pembayaran():
    sekarang = pd.Timestamp.now()
    c1, c2 = st.columns(2)
    tahun = int(c1.number_input("Tahun", 2020, 2100, int(sekarang.year), key="thn_bayar"))
    bulan_nama = c2.selectbox("Bulan", NAMA_BULAN, index=int(sekarang.month) - 1, key="bln_bayar")
    bulan = NAMA_BULAN.index(bulan_nama) + 1

    df = muat_pembayaran(tahun, bulan)
    if df.empty:
        st.info("Belum ada mahasiswa. Tambahkan dulu di tab Kelola Mahasiswa.")
        return None

    st.caption(f"Centang = lunas. Iuran {rupiah(IURAN_PER_MINGGU)} per minggu.")
    kolom_minggu = [f"Minggu {w}" for w in range(1, JUMLAH_MINGGU + 1)]
    edited = st.data_editor(
        df,
        hide_index=True,
        use_container_width=True,
        column_order=["Nama"] + kolom_minggu,
        disabled=["Nama"],
        column_config={k: st.column_config.CheckboxColumn(k) for k in kolom_minggu},
        key=f"editor_{tahun}_{bulan}",
    )

    jumlah_lunas = int(edited[kolom_minggu].sum().sum())
    terkumpul = jumlah_lunas * IURAN_PER_MINGGU
    target = len(edited) * JUMLAH_MINGGU * IURAN_PER_MINGGU
    m1, m2, m3 = st.columns(3)
    m1.metric(f"Terkumpul {bulan_nama}", rupiah(terkumpul))
    m2.metric("Belum dibayar", rupiah(target - terkumpul))
    m3.metric("Target bulan ini", rupiah(target))

    ringkas = pd.DataFrame({
        "Nama": edited["Nama"],
        "Minggu lunas": edited[kolom_minggu].sum(axis=1).astype(int),
        "Total bayar": (edited[kolom_minggu].sum(axis=1).astype(int) * IURAN_PER_MINGGU).map(rupiah),
    })
    with st.expander("Total per mahasiswa"):
        st.dataframe(ringkas, hide_index=True, use_container_width=True)

    if st.button("Simpan Pembayaran"):
        to_save = edited.rename(columns={k: k.replace(" ", "_") for k in kolom_minggu})
        simpan_pembayaran(tahun, bulan, to_save)
        st.success("Data tersimpan.")

    return (tahun, bulan, jumlah_lunas)


def tab_pengambilan() -> None:
    saldo = total_terkumpul() - total_diambil()
    st.markdown(
        f'<p class="teks-saldo">Saldo yang dapat diambil: <b>{rupiah(saldo)}</b></p>',
        unsafe_allow_html=True,
    )

    with st.form("form_ambil", clear_on_submit=True):
        tanggal = st.date_input("Tanggal pengambilan", value=pd.Timestamp.now().date())
        jumlah = st.number_input("Jumlah uang diambil (Rp)", min_value=0, step=1000, value=0)
        alasan = st.text_area("Alasan pengambilan", placeholder="Contoh: Beli spidol dan penghapus papan tulis")
        kirim = st.form_submit_button("Catat Pengambilan")

    if kirim:
        if jumlah <= 0:
            st.error("Jumlah harus lebih dari 0.")
        elif not alasan.strip():
            st.error("Alasan pengambilan wajib diisi.")
        elif jumlah > saldo:
            st.error(f"Jumlah melebihi saldo kas ({rupiah(saldo)}).")
        else:
            catat_pengambilan(str(tanggal), int(jumlah), alasan)
            st.success(f"Pengambilan {rupiah(jumlah)} berhasil dicatat.")

    st.markdown('<h4 class="judul-merah">Riwayat Pengambilan</h4>', unsafe_allow_html=True)
    riw = riwayat_pengambilan()
    if riw.empty:
        st.info("Belum ada pengambilan uang.")
    else:
        riw["Jumlah"] = riw["Jumlah"].map(rupiah)
        st.dataframe(riw, hide_index=True, use_container_width=True)


def tab_mahasiswa() -> None:
    with st.form("form_tambah", clear_on_submit=True):
        nama = st.text_input("Nama mahasiswa")
        kirim = st.form_submit_button("Tambah")
    if kirim:
        if not nama.strip():
            st.warning("Nama tidak boleh kosong.")
        elif tambah_mahasiswa(nama):
            st.success(f"{nama.strip()} ditambahkan.")
        else:
            st.error("Nama sudah ada.")

    mhs = daftar_mahasiswa()
    st.write(f"**Daftar mahasiswa ({len(mhs)})**")
    st.dataframe(mhs[["nama"]].rename(columns={"nama": "Nama"}), hide_index=True, use_container_width=True)

    if not mhs.empty:
        with st.expander("Hapus mahasiswa"):
            pilih = st.selectbox("Pilih nama", mhs["nama"])
            yakin = st.checkbox("Saya yakin, data pembayarannya ikut terhapus")
            if st.button("Hapus") and yakin:
                hapus_mahasiswa(int(mhs.loc[mhs["nama"] == pilih, "id"].iloc[0]))
                st.rerun()


def tab_rekap() -> None:
    tahun = st.number_input("Tahun", 2020, 2100, int(pd.Timestamp.now().year), key="thn_rekap")
    df = rekap_tahunan_tampil(int(tahun))
    if df.empty:
        st.info("Belum ada data.")
        return

    st.metric(f"Total kas {int(tahun)}", rupiah(int(df["Total"].sum())))
    fmt = format_rupiah_tampil(df, NAMA_BULAN + ["Total"])
    st.dataframe(fmt, hide_index=True, use_container_width=True)

    st.write("**Kas terkumpul per bulan**")
    st.bar_chart(
        pd.Series({b: int(df.loc[df["Nama"] != "TOTAL KAS", b].sum()) for b in NAMA_BULAN}),
        color="#047857",
    )

    unduh_csv, unduh_excel = st.columns(2)
    with unduh_csv:
        st.download_button(
            "Unduh Rekap (CSV)",
            buat_csv(df),
            file_name=f"rekap_kas_{int(tahun)}.csv",
            mime="text/csv",
            use_container_width=True,
            key="rekap_csv",
        )
    with unduh_excel:
        st.download_button(
            "Unduh Rekap (Excel)",
            buat_excel_laporan(int(tahun), df),
            file_name=f"rekap_kas_{int(tahun)}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key="rekap_xlsx",
        )


def tab_download() -> None:
    st.markdown("### Pusat Unduhan Rekap")
    st.caption(
        "Data sudah tersusun rapi dan terurut: nama mahasiswa A–Z, bulan Januari–Desember, "
        "dan tanggal pengambilan dari yang paling awal."
    )

    tahun = int(
        st.number_input(
            "Tahun rekap", 2020, 2100, int(pd.Timestamp.now().year), key="thn_download"
        )
    )
    rekap_df = rekap_tahunan_tampil(tahun)
    bulanan_df = rekap_bulanan(tahun)
    ambil_df = riwayat_pengambilan_tahun(tahun)

    jenis = st.radio(
        "Data untuk file CSV",
        ["Rekap Tahunan", "Rekap Bulanan (Detail)", "Riwayat Pengambilan"],
        horizontal=True,
        key="jenis_download",
    )
    if jenis == "Rekap Tahunan":
        data_csv = rekap_df
        kolom_uang = NAMA_BULAN + ["Total"]
        nama_file = f"rekap_kas_tahunan_{tahun}"
    elif jenis == "Rekap Bulanan (Detail)":
        data_csv = bulanan_df
        kolom_uang = ["Total (Rp)"]
        nama_file = f"rekap_kas_bulanan_{tahun}"
    else:
        data_csv = ambil_df
        kolom_uang = ["Jumlah"]
        nama_file = f"riwayat_pengambilan_{tahun}"

    if data_csv.empty:
        st.info("Belum ada data untuk pilihan ini.")
    else:
        st.write(f"**Pratinjau — {jenis}**")
        st.dataframe(
            format_rupiah_tampil(data_csv, kolom_uang),
            hide_index=True,
            use_container_width=True,
        )

    unduh_csv, unduh_excel = st.columns(2)
    with unduh_csv:
        st.download_button(
            "⬇️ Unduh CSV (.csv)",
            buat_csv(data_csv),
            file_name=f"{nama_file}.csv",
            mime="text/csv",
            use_container_width=True,
            disabled=data_csv.empty,
            key="download_csv",
        )
    with unduh_excel:
        st.download_button(
            "⬇️ Unduh Excel (.xlsx)",
            buat_excel_laporan(tahun, rekap_df),
            file_name=f"rekap_kas_lengkap_{tahun}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key="download_excel",
        )

    st.caption(
        "File Excel berisi 3 lembar sekaligus: **Rekap Tahunan**, "
        "**Rekap Bulanan (Detail Mingguan)**, dan **Riwayat Pengambilan**."
    )


# ---------------------------------------------------------------------- Main
def main() -> None:
    init_db()
    st.markdown(CSS, unsafe_allow_html=True)
    if not cek_login():
        return

    st.markdown(header_html("Sistem pencatatan uang kas mingguan oleh bendahara"), unsafe_allow_html=True)
    ringkasan = st.empty()  # diisi setelah tab diproses agar angkanya selalu terbaru

    with st.sidebar:
        b64 = logo_base64()
        if b64:
            st.markdown(
                f'<div class="sidebar-logo"><img src="data:image/png;base64,{b64}">'
                f"<div>STT CIPASUNG</div></div>",
                unsafe_allow_html=True,
            )
        st.write("Login sebagai **Bendahara**")
        if st.button("Keluar"):
            st.session_state["login"] = False
            st.rerun()
        if DB_PATH.exists():
            st.download_button("Backup database", DB_PATH.read_bytes(), file_name="kas_backup.db")

    t1, t2, t3, t4, t5 = st.tabs(
        ["Pembayaran", "Pengambilan Uang", "Kelola Mahasiswa", "Rekap", "Unduh Data"]
    )
    with t1:
        live = tab_pembayaran()
    with t2:
        tab_pengambilan()
    with t3:
        tab_mahasiswa()
    with t4:
        tab_rekap()
    with t5:
        tab_download()

    tampilkan_ringkasan(ringkasan, live)


main()
