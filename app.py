import os
import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

# ---------------------------------------------------------------- Konfigurasi
DB_PATH = Path(__file__).parent / "kas.db"
IURAN_PER_MINGGU = 5000
JUMLAH_MINGGU = 4
PIN_BENDAHARA = os.environ.get("KAS_PIN", "bendahara123")  # ganti lewat env var
NAMA_BULAN = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

st.set_page_config(page_title="Kas Kelas", layout="wide")

CSS = """
<style>
.header-box {
    background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 100%);
    color: #ffffff; padding: 22px 26px; border-radius: 14px; margin-bottom: 18px;
}
.header-box h1 { color: #ffffff; margin: 0; font-size: 1.9rem; }
.header-box p { color: #dbeafe; margin: 4px 0 0 0; font-size: 0.95rem; }

.kartu-wrap { display: flex; gap: 14px; flex-wrap: wrap; margin-bottom: 20px; }
.kartu {
    flex: 1 1 220px; border-radius: 14px; padding: 18px 20px; color: #ffffff;
    box-shadow: 0 4px 12px rgba(0,0,0,0.15);
}
.kartu .label { font-size: 0.85rem; opacity: 0.92; letter-spacing: 0.04em; text-transform: uppercase; }
.kartu .nilai { font-size: 1.9rem; font-weight: 700; margin-top: 6px; }
.kartu .ket { font-size: 0.8rem; opacity: 0.9; margin-top: 4px; }
.kartu.hijau { background: linear-gradient(135deg, #15803d, #22c55e); }
.kartu.merah { background: linear-gradient(135deg, #b91c1c, #ef4444); }
.kartu.biru  { background: linear-gradient(135deg, #1d4ed8, #3b82f6); }

.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
    background-color: #1d4ed8; color: #ffffff; border: none; border-radius: 8px;
    padding: 0.5rem 1.2rem; font-weight: 600;
}
.stButton > button:hover, .stDownloadButton > button:hover, .stFormSubmitButton > button:hover {
    background-color: #1e40af; color: #ffffff;
}
button[data-baseweb="tab"] { font-weight: 600; }
button[data-baseweb="tab"][aria-selected="true"] { color: #1d4ed8; }
</style>
"""


def rupiah(n) -> str:
    return "Rp {:,.0f}".format(n).replace(",", ".")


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
        return pd.read_sql_query("SELECT id, nama FROM mahasiswa ORDER BY nama COLLATE NOCASE", conn)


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
    df = pd.DataFrame({"Nama": mhs["nama"]}, index=mhs["id"])
    for i, nama in enumerate(NAMA_BULAN, start=1):
        s = bayar[bayar["bulan"] == i].set_index("mahasiswa_id")["n"]
        df[nama] = (s.reindex(mhs["id"]).fillna(0).astype(int) * IURAN_PER_MINGGU).values
    df["Total"] = df[NAMA_BULAN].sum(axis=1)
    return df.reset_index(drop=True)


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
    st.markdown(
        '<div class="header-box"><h1>Kas Kelas</h1><p>Login Bendahara</p></div>',
        unsafe_allow_html=True,
    )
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
        f'<p style="color:#1e3a8a;font-size:1.05rem;">Saldo yang dapat diambil: '
        f'<b style="color:#15803d;">{rupiah(saldo)}</b></p>',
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

    st.markdown('<h4 style="color:#b91c1c;">Riwayat Pengambilan</h4>', unsafe_allow_html=True)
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
    df = rekap_tahunan(int(tahun))
    if df.empty:
        st.info("Belum ada data.")
        return

    total_row = {"Nama": "TOTAL KAS"}
    total_row.update({c: int(df[c].sum()) for c in NAMA_BULAN + ["Total"]})
    tampil = pd.concat([df, pd.DataFrame([total_row])], ignore_index=True)

    st.metric(f"Total kas {int(tahun)}", rupiah(int(df["Total"].sum())))
    fmt = tampil.copy()
    for c in NAMA_BULAN + ["Total"]:
        fmt[c] = fmt[c].map(rupiah)
    st.dataframe(fmt, hide_index=True, use_container_width=True)

    st.write("**Kas terkumpul per bulan**")
    st.bar_chart(pd.Series({b: int(df[b].sum()) for b in NAMA_BULAN}), color="#2563eb")

    st.download_button(
        "Unduh rekap (CSV)",
        tampil.to_csv(index=False).encode("utf-8"),
        file_name=f"rekap_kas_{int(tahun)}.csv",
        mime="text/csv",
    )


# ---------------------------------------------------------------------- Main
def main() -> None:
    init_db()
    st.markdown(CSS, unsafe_allow_html=True)
    if not cek_login():
        return

    st.markdown(
        '<div class="header-box"><h1>Kas Kelas</h1>'
        '<p>Sistem pencatatan uang kas mingguan oleh bendahara</p></div>',
        unsafe_allow_html=True,
    )
    ringkasan = st.empty()  # diisi setelah tab diproses agar angkanya selalu terbaru

    with st.sidebar:
        st.write("Login sebagai **Bendahara**")
        if st.button("Keluar"):
            st.session_state["login"] = False
            st.rerun()
        if DB_PATH.exists():
            st.download_button("Backup database", DB_PATH.read_bytes(), file_name="kas_backup.db")

    t1, t2, t3, t4 = st.tabs(["Pembayaran", "Pengambilan Uang", "Kelola Mahasiswa", "Rekap"])
    with t1:
        live = tab_pembayaran()
    with t2:
        tab_pengambilan()
    with t3:
        tab_mahasiswa()
    with t4:
        tab_rekap()

    tampilkan_ringkasan(ringkasan, live)


main()
